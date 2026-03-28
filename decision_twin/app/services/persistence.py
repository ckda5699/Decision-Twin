from __future__ import annotations

import asyncio
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from typing import Any

from fastapi.encoders import jsonable_encoder
from google.cloud import firestore
from google.cloud.firestore import Client as FirestoreClient

from decision_twin.app.core.errors import PersistenceError, ResourceNotFoundError
from decision_twin.app.schemas.decision import (
    DecisionRunListResponse,
    DecisionRunRecord,
    DecisionRunRequest,
    DecisionRunResponse,
    RunStatus,
    StoredDecisionRunResponse,
    TraceEvent,
)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _coerce_datetime(value: Any) -> datetime:
    if isinstance(value, datetime):
        return value
    if isinstance(value, str):
        return datetime.fromisoformat(value)
    raise TypeError(f"Unsupported datetime value: {value!r}")


class DecisionRepository(ABC):
    """Persistence contract for decision runs."""

    @abstractmethod
    async def create_run(
        self,
        *,
        run_id: str,
        request: DecisionRunRequest,
        workflow_version: str,
        model_name: str,
    ) -> None:
        raise NotImplementedError

    @abstractmethod
    async def save_output(
        self,
        *,
        run_id: str,
        response: DecisionRunResponse,
        trace_events: list[TraceEvent],
    ) -> None:
        raise NotImplementedError

    @abstractmethod
    async def mark_run_failed(self, *, run_id: str, error_message: str) -> None:
        raise NotImplementedError

    @abstractmethod
    async def get_run(self, run_id: str) -> StoredDecisionRunResponse:
        raise NotImplementedError

    @abstractmethod
    async def list_runs(self, *, limit: int = 20) -> DecisionRunListResponse:
        raise NotImplementedError


class InMemoryDecisionRepository(DecisionRepository):
    """In-memory fallback repository for local development and tests."""

    def __init__(self) -> None:
        self._runs: dict[str, StoredDecisionRunResponse] = {}

    async def create_run(
        self,
        *,
        run_id: str,
        request: DecisionRunRequest,
        workflow_version: str,
        model_name: str,
    ) -> None:
        timestamp = _utcnow()
        self._runs[run_id] = StoredDecisionRunResponse(
            run=DecisionRunRecord(
                run_id=run_id,
                status=RunStatus.running,
                workflow_version=workflow_version,
                model_name=model_name,
                persistence_backend="memory",
                role_title=request.role.title,
                scenario_title=request.scenario.title,
                created_at=timestamp,
                updated_at=timestamp,
            ),
            input_payload=request,
            output_payload=None,
            trace_events=[],
        )

    async def save_output(
        self,
        *,
        run_id: str,
        response: DecisionRunResponse,
        trace_events: list[TraceEvent],
    ) -> None:
        stored = self._runs.get(run_id)
        if not stored:
            raise ResourceNotFoundError(f"Decision run '{run_id}' was not found.")
        stored.run.status = RunStatus.completed
        stored.run.updated_at = _utcnow()
        stored.output_payload = response
        stored.trace_events = trace_events

    async def mark_run_failed(self, *, run_id: str, error_message: str) -> None:
        stored = self._runs.get(run_id)
        if not stored:
            return
        stored.run.status = RunStatus.failed
        stored.run.updated_at = _utcnow()
        stored.run.error_message = error_message

    async def get_run(self, run_id: str) -> StoredDecisionRunResponse:
        stored = self._runs.get(run_id)
        if not stored:
            raise ResourceNotFoundError(f"Decision run '{run_id}' was not found.")
        return stored

    async def list_runs(self, *, limit: int = 20) -> DecisionRunListResponse:
        ordered = sorted(
            (item.run for item in self._runs.values()),
            key=lambda run: run.created_at,
            reverse=True,
        )
        return DecisionRunListResponse(runs=ordered[:limit])


class FirestoreDecisionRepository(DecisionRepository):
    """Firestore-backed repository for durable run storage on GCP."""

    def __init__(
        self,
        client: FirestoreClient,
        *,
        collection_prefix: str = "decision_twin",
    ) -> None:
        self._client = client
        self._runs = self._client.collection(f"{collection_prefix}_decision_runs")

    async def create_run(
        self,
        *,
        run_id: str,
        request: DecisionRunRequest,
        workflow_version: str,
        model_name: str,
    ) -> None:
        timestamp = _utcnow()
        run_ref = self._run_ref(run_id)
        metadata = {
            "id": run_id,
            "status": RunStatus.running.value,
            "workflow_version": workflow_version,
            "model_name": model_name,
            "persistence_backend": "firestore",
            "role_title": request.role.title,
            "scenario_title": request.scenario.title,
            "candidate_count": len(request.candidates),
            "created_at": timestamp,
            "updated_at": timestamp,
            "error_message": None,
        }
        input_doc = {
            "payload": jsonable_encoder(request.model_dump(mode="json")),
            "saved_at": timestamp,
        }
        await self._execute(lambda: run_ref.set(metadata))
        await self._execute(
            lambda: run_ref.collection("artifacts").document("input_payload").set(input_doc)
        )

    async def save_output(
        self,
        *,
        run_id: str,
        response: DecisionRunResponse,
        trace_events: list[TraceEvent],
    ) -> None:
        timestamp = _utcnow()
        run_ref = self._run_ref(run_id)
        output_doc = {
            "payload": jsonable_encoder(response.model_dump(mode="json")),
            "saved_at": timestamp,
        }
        trace_metadata_doc = {
            "payload": jsonable_encoder(response.trace_metadata.model_dump(mode="json")),
            "saved_at": timestamp,
        }

        def _write_output() -> None:
            run_ref.collection("artifacts").document("output_payload").set(output_doc)
            run_ref.collection("artifacts").document("trace_metadata").set(trace_metadata_doc)
            batch = self._client.batch()
            for index, trace in enumerate(trace_events):
                trace_ref = run_ref.collection("trace_events").document(f"{index:04d}")
                batch.set(
                    trace_ref,
                    {
                        "event_index": index,
                        "stage": trace.stage,
                        "event_type": trace.event_type,
                        "timestamp": trace.timestamp,
                        "payload": jsonable_encoder(trace.payload),
                    },
                )
            batch.update(
                run_ref,
                {
                    "status": RunStatus.completed.value,
                    "updated_at": timestamp,
                    "error_message": None,
                    "recommended_candidate_id": response.ranking[0].candidate_id
                    if response.ranking
                    else None,
                    "shortlisted_candidate_ids": response.shortlisted_candidate_ids,
                    "trace_event_count": len(trace_events),
                },
            )
            batch.commit()

        await self._execute(_write_output)

    async def mark_run_failed(self, *, run_id: str, error_message: str) -> None:
        timestamp = _utcnow()
        run_ref = self._run_ref(run_id)
        await self._execute(
            lambda: run_ref.set(
                {
                    "status": RunStatus.failed.value,
                    "error_message": error_message,
                    "updated_at": timestamp,
                },
                merge=True,
            )
        )

    async def get_run(self, run_id: str) -> StoredDecisionRunResponse:
        run_ref = self._run_ref(run_id)

        def _read() -> tuple[Any, Any, Any, list[Any]]:
            run_snapshot = run_ref.get()
            input_snapshot = run_ref.collection("artifacts").document("input_payload").get()
            output_snapshot = run_ref.collection("artifacts").document("output_payload").get()
            trace_stream = list(
                run_ref.collection("trace_events").order_by("event_index").stream()
            )
            return run_snapshot, input_snapshot, output_snapshot, trace_stream

        run_snapshot, input_snapshot, output_snapshot, trace_stream = await self._execute(
            _read
        )
        if not run_snapshot.exists:
            raise ResourceNotFoundError(f"Decision run '{run_id}' was not found.")
        if not input_snapshot.exists:
            raise ResourceNotFoundError(
                f"Decision run '{run_id}' is missing its stored input payload."
            )

        run_row = run_snapshot.to_dict()
        input_row = input_snapshot.to_dict()
        output_row = output_snapshot.to_dict() if output_snapshot.exists else None

        trace_events = [
            TraceEvent(
                stage=item.to_dict()["stage"],
                event_type=item.to_dict()["event_type"],
                timestamp=_coerce_datetime(item.to_dict()["timestamp"]),
                payload=item.to_dict()["payload"],
            )
            for item in trace_stream
        ]

        return StoredDecisionRunResponse(
            run=DecisionRunRecord(
                run_id=run_row["id"],
                status=RunStatus(run_row["status"]),
                workflow_version=run_row["workflow_version"],
                model_name=run_row["model_name"],
                persistence_backend=run_row.get("persistence_backend", "firestore"),
                role_title=run_row["role_title"],
                scenario_title=run_row.get("scenario_title"),
                error_message=run_row.get("error_message"),
                created_at=_coerce_datetime(run_row["created_at"]),
                updated_at=_coerce_datetime(run_row["updated_at"]),
            ),
            input_payload=DecisionRunRequest.model_validate(input_row["payload"]),
            output_payload=(
                DecisionRunResponse.model_validate(output_row["payload"])
                if output_row
                else None
            ),
            trace_events=trace_events,
        )

    async def list_runs(self, *, limit: int = 20) -> DecisionRunListResponse:
        def _query() -> list[Any]:
            return list(
                self._runs.order_by(
                    "created_at", direction=firestore.Query.DESCENDING
                ).limit(limit).stream()
            )

        snapshots = await self._execute(_query)
        runs = [
            DecisionRunRecord(
                run_id=item.to_dict()["id"],
                status=RunStatus(item.to_dict()["status"]),
                workflow_version=item.to_dict()["workflow_version"],
                model_name=item.to_dict()["model_name"],
                persistence_backend=item.to_dict().get("persistence_backend", "firestore"),
                role_title=item.to_dict()["role_title"],
                scenario_title=item.to_dict().get("scenario_title"),
                error_message=item.to_dict().get("error_message"),
                created_at=_coerce_datetime(item.to_dict()["created_at"]),
                updated_at=_coerce_datetime(item.to_dict()["updated_at"]),
            )
            for item in snapshots
        ]
        return DecisionRunListResponse(runs=runs)

    def _run_ref(self, run_id: str) -> Any:
        return self._runs.document(run_id)

    async def _execute(self, operation: Any) -> Any:
        try:
            return await asyncio.to_thread(operation)
        except Exception as exc:  # pragma: no cover
            raise PersistenceError(f"Firestore persistence failed: {exc}") from exc
