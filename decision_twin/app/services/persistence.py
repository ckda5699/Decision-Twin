from __future__ import annotations

import asyncio
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from typing import Any

from fastapi.encoders import jsonable_encoder
from supabase import Client

from decision_twin.app.core.errors import PersistenceError, ResourceNotFoundError
from decision_twin.app.schemas.decision import (
    DecisionRunRecord,
    DecisionRunRequest,
    DecisionRunResponse,
    RunStatus,
    StoredDecisionRunResponse,
    TraceEvent,
)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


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


class SupabaseDecisionRepository(DecisionRepository):
    """Supabase-backed repository for durable persistence."""

    def __init__(self, client: Client) -> None:
        self._client = client

    async def create_run(
        self,
        *,
        run_id: str,
        request: DecisionRunRequest,
        workflow_version: str,
        model_name: str,
    ) -> None:
        timestamp = _utcnow().isoformat()
        run_row = {
            "id": run_id,
            "status": RunStatus.running.value,
            "workflow_version": workflow_version,
            "model_name": model_name,
            "role_title": request.role.title,
            "scenario_title": request.scenario.title,
            "created_at": timestamp,
            "updated_at": timestamp,
        }
        input_row = {
            "run_id": run_id,
            "payload": jsonable_encoder(request.model_dump(mode="json")),
        }
        await self._execute(lambda: self._client.table("decision_runs").insert(run_row).execute())
        await self._execute(lambda: self._client.table("decision_inputs").insert(input_row).execute())

    async def save_output(
        self,
        *,
        run_id: str,
        response: DecisionRunResponse,
        trace_events: list[TraceEvent],
    ) -> None:
        output_row = {
            "run_id": run_id,
            "payload": jsonable_encoder(response.model_dump(mode="json")),
        }
        trace_rows = [
            {
                "run_id": run_id,
                "stage": trace.stage,
                "event_type": trace.event_type,
                "payload": jsonable_encoder(trace.payload),
                "created_at": trace.timestamp.isoformat(),
            }
            for trace in trace_events
        ]
        await self._execute(
            lambda: self._client.table("decision_outputs").upsert(
                output_row, on_conflict="run_id"
            ).execute()
        )
        if trace_rows:
            await self._execute(
                lambda: self._client.table("decision_trace_events").insert(trace_rows).execute()
            )
        await self._update_run(run_id=run_id, status=RunStatus.completed, error_message=None)

    async def mark_run_failed(self, *, run_id: str, error_message: str) -> None:
        await self._update_run(
            run_id=run_id,
            status=RunStatus.failed,
            error_message=error_message,
        )

    async def get_run(self, run_id: str) -> StoredDecisionRunResponse:
        run_response = await self._execute(
            lambda: self._client.table("decision_runs").select("*").eq("id", run_id).single().execute()
        )
        if not run_response.data:
            raise ResourceNotFoundError(f"Decision run '{run_id}' was not found.")

        input_response = await self._execute(
            lambda: self._client.table("decision_inputs").select("*").eq("run_id", run_id).single().execute()
        )
        output_response = await self._execute(
            lambda: self._client.table("decision_outputs").select("*").eq("run_id", run_id).limit(1).execute()
        )
        trace_response = await self._execute(
            lambda: self._client.table("decision_trace_events").select("*").eq("run_id", run_id).order("created_at").execute()
        )

        run_row = run_response.data
        output_row = output_response.data[0] if output_response.data else None
        output_payload = (
            DecisionRunResponse.model_validate(output_row["payload"])
            if output_row
            else None
        )
        trace_events = [
            TraceEvent(
                stage=item["stage"],
                event_type=item["event_type"],
                timestamp=datetime.fromisoformat(item["created_at"]),
                payload=item["payload"],
            )
            for item in trace_response.data or []
        ]

        return StoredDecisionRunResponse(
            run=DecisionRunRecord(
                run_id=run_row["id"],
                status=RunStatus(run_row["status"]),
                workflow_version=run_row["workflow_version"],
                model_name=run_row["model_name"],
                role_title=run_row["role_title"],
                scenario_title=run_row.get("scenario_title"),
                error_message=run_row.get("error_message"),
                created_at=datetime.fromisoformat(run_row["created_at"]),
                updated_at=datetime.fromisoformat(run_row["updated_at"]),
            ),
            input_payload=DecisionRunRequest.model_validate(input_response.data["payload"]),
            output_payload=output_payload,
            trace_events=trace_events,
        )

    async def _update_run(
        self,
        *,
        run_id: str,
        status: RunStatus,
        error_message: str | None,
    ) -> None:
        payload = {
            "status": status.value,
            "error_message": error_message,
            "updated_at": _utcnow().isoformat(),
        }
        await self._execute(
            lambda: self._client.table("decision_runs").update(payload).eq("id", run_id).execute()
        )

    async def _execute(self, operation: Any) -> Any:
        try:
            return await asyncio.to_thread(operation)
        except Exception as exc:  # pragma: no cover
            raise PersistenceError(f"Supabase persistence failed: {exc}") from exc
