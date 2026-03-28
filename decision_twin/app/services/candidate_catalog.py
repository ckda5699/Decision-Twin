from __future__ import annotations

import asyncio
from abc import ABC, abstractmethod
from pathlib import Path

from google.cloud import firestore
from google.cloud.firestore import Client as FirestoreClient

from decision_twin.app.core.errors import PersistenceError, ResourceNotFoundError
from decision_twin.app.schemas.decision import (
    CandidateCatalogListResponse,
    CandidateProfileInput,
    DecisionCompareRequest,
    DecisionRunRequest,
)

CATALOG_FIXTURE_PATH = (
    Path(__file__).resolve().parents[2] / "examples" / "benchmark" / "candidate_catalog_540.json"
)


class CandidateCatalogRepository(ABC):
    """Contract for candidate catalog storage and retrieval."""

    @abstractmethod
    async def list_candidates(
        self,
        *,
        limit: int = 50,
        source: str | None = None,
        region: str | None = None,
        q: str | None = None,
    ) -> CandidateCatalogListResponse:
        raise NotImplementedError

    @abstractmethod
    async def get_candidate(self, candidate_id: str) -> CandidateProfileInput:
        raise NotImplementedError

    @abstractmethod
    async def get_candidates(self, candidate_ids: list[str]) -> list[CandidateProfileInput]:
        raise NotImplementedError

    @abstractmethod
    async def upsert_candidates(self, candidates: list[CandidateProfileInput]) -> int:
        raise NotImplementedError


class InMemoryCandidateCatalogRepository(CandidateCatalogRepository):
    """Local/dev candidate catalog backed by the benchmark fixture file."""

    def __init__(self, seed_candidates: list[CandidateProfileInput] | None = None) -> None:
        candidates = _load_fixture_candidates() if seed_candidates is None else seed_candidates
        self._candidates = {candidate.id: candidate for candidate in candidates}

    async def list_candidates(
        self,
        *,
        limit: int = 50,
        source: str | None = None,
        region: str | None = None,
        q: str | None = None,
    ) -> CandidateCatalogListResponse:
        filtered = _filter_candidates(
            list(self._candidates.values()),
            source=source,
            region=region,
            q=q,
        )
        returned = filtered[:limit]
        return CandidateCatalogListResponse(
            total_candidates=len(filtered),
            returned_count=len(returned),
            candidates=returned,
        )

    async def get_candidate(self, candidate_id: str) -> CandidateProfileInput:
        candidate = self._candidates.get(candidate_id)
        if candidate is None:
            raise ResourceNotFoundError(f"Candidate '{candidate_id}' was not found.")
        return candidate

    async def get_candidates(self, candidate_ids: list[str]) -> list[CandidateProfileInput]:
        missing = [candidate_id for candidate_id in candidate_ids if candidate_id not in self._candidates]
        if missing:
            raise ResourceNotFoundError(
                f"Candidate ids not found in catalog: {', '.join(missing)}."
            )
        return [self._candidates[candidate_id] for candidate_id in candidate_ids]

    async def upsert_candidates(self, candidates: list[CandidateProfileInput]) -> int:
        for candidate in candidates:
            self._candidates[candidate.id] = candidate
        return len(candidates)


class FirestoreCandidateCatalogRepository(CandidateCatalogRepository):
    """Firestore-backed candidate catalog."""

    def __init__(
        self,
        client: FirestoreClient,
        *,
        collection_prefix: str = "decision_twin",
    ) -> None:
        self._client = client
        self._collection = client.collection(f"{collection_prefix}_candidate_catalog")

    async def list_candidates(
        self,
        *,
        limit: int = 50,
        source: str | None = None,
        region: str | None = None,
        q: str | None = None,
    ) -> CandidateCatalogListResponse:
        documents = await self._execute(
            lambda: list(
                self._collection.order_by(
                    "name", direction=firestore.Query.ASCENDING
                ).stream()
            )
        )
        candidates = [
            CandidateProfileInput.model_validate(document.to_dict()["candidate"])
            for document in documents
        ]
        filtered = _filter_candidates(candidates, source=source, region=region, q=q)
        returned = filtered[:limit]
        return CandidateCatalogListResponse(
            total_candidates=len(filtered),
            returned_count=len(returned),
            candidates=returned,
        )

    async def get_candidate(self, candidate_id: str) -> CandidateProfileInput:
        snapshot = await self._execute(lambda: self._collection.document(candidate_id).get())
        if not snapshot.exists:
            raise ResourceNotFoundError(f"Candidate '{candidate_id}' was not found.")
        payload = snapshot.to_dict()["candidate"]
        return CandidateProfileInput.model_validate(payload)

    async def get_candidates(self, candidate_ids: list[str]) -> list[CandidateProfileInput]:
        snapshots = await self._execute(
            lambda: [self._collection.document(candidate_id).get() for candidate_id in candidate_ids]
        )
        missing = [
            candidate_id
            for candidate_id, snapshot in zip(candidate_ids, snapshots, strict=False)
            if not snapshot.exists
        ]
        if missing:
            raise ResourceNotFoundError(
                f"Candidate ids not found in catalog: {', '.join(missing)}."
            )
        return [
            CandidateProfileInput.model_validate(snapshot.to_dict()["candidate"])
            for snapshot in snapshots
        ]

    async def upsert_candidates(self, candidates: list[CandidateProfileInput]) -> int:
        def _write() -> int:
            written = 0
            for start in range(0, len(candidates), 500):
                batch = self._client.batch()
                chunk = candidates[start : start + 500]
                for candidate in chunk:
                    batch.set(
                        self._collection.document(candidate.id),
                        {
                            "candidate": candidate.model_dump(mode="json"),
                            "id": candidate.id,
                            "name": candidate.name,
                            "source": candidate.source.value,
                            "regions_exposed": candidate.regions_exposed,
                            "domain_experience": candidate.domain_experience,
                        },
                    )
                batch.commit()
                written += len(chunk)
            return written

        return await self._execute(_write)

    async def _execute(self, operation):
        try:
            return await asyncio.to_thread(operation)
        except Exception as exc:  # pragma: no cover
            raise PersistenceError(f"Firestore candidate catalog failed: {exc}") from exc


class CandidateCatalogService:
    """Candidate catalog querying and request hydration."""

    def __init__(self, repository: CandidateCatalogRepository) -> None:
        self._repository = repository

    async def list_candidates(
        self,
        *,
        limit: int = 50,
        source: str | None = None,
        region: str | None = None,
        q: str | None = None,
    ) -> CandidateCatalogListResponse:
        return await self._repository.list_candidates(
            limit=limit,
            source=source,
            region=region,
            q=q,
        )

    async def get_candidate(self, candidate_id: str) -> CandidateProfileInput:
        return await self._repository.get_candidate(candidate_id)

    async def upsert_candidates(self, candidates: list[CandidateProfileInput]) -> int:
        return await self._repository.upsert_candidates(candidates)

    async def hydrate_run_request(self, request: DecisionRunRequest) -> DecisionRunRequest:
        resolved_candidates = await self._resolve_candidates(
            inline_candidates=request.candidates,
            candidate_ids=request.candidate_ids,
        )
        return request.model_copy(update={"candidates": resolved_candidates})

    async def hydrate_compare_request(
        self, request: DecisionCompareRequest
    ) -> DecisionCompareRequest:
        resolved_candidates = await self._resolve_candidates(
            inline_candidates=request.candidates,
            candidate_ids=request.candidate_ids,
        )
        return request.model_copy(update={"candidates": resolved_candidates})

    async def _resolve_candidates(
        self,
        *,
        inline_candidates: list[CandidateProfileInput],
        candidate_ids: list[str],
    ) -> list[CandidateProfileInput]:
        inline_by_id = {candidate.id: candidate for candidate in inline_candidates}
        fetched: list[CandidateProfileInput] = []
        ordered_ids: list[str] = []
        if candidate_ids:
            fetched = await self._repository.get_candidates(candidate_ids)
            ordered_ids = candidate_ids[:]
        merged_by_id = {candidate.id: candidate for candidate in fetched}
        merged_by_id.update(inline_by_id)

        resolved: list[CandidateProfileInput] = []
        for candidate_id in ordered_ids:
            if candidate_id in merged_by_id:
                resolved.append(merged_by_id.pop(candidate_id))
        for candidate in inline_candidates:
            if candidate.id in merged_by_id:
                resolved.append(merged_by_id.pop(candidate.id))
        if not resolved:
            resolved = inline_candidates or fetched
        if len(resolved) > 20:
            raise ResourceNotFoundError("Resolved candidate pool exceeds the 20-candidate run limit.")
        return resolved


def _load_fixture_candidates() -> list[CandidateProfileInput]:
    if not CATALOG_FIXTURE_PATH.exists():
        return []
    import json

    payload = json.loads(CATALOG_FIXTURE_PATH.read_text(encoding="utf-8"))
    return [CandidateProfileInput.model_validate(item) for item in payload]


def _filter_candidates(
    candidates: list[CandidateProfileInput],
    *,
    source: str | None,
    region: str | None,
    q: str | None,
) -> list[CandidateProfileInput]:
    normalized_source = source.strip().lower() if source else None
    normalized_region = region.strip().lower() if region else None
    normalized_q = q.strip().lower() if q else None

    def _matches(candidate: CandidateProfileInput) -> bool:
        if normalized_source and candidate.source.value != normalized_source:
            return False
        if normalized_region and normalized_region not in {
            item.lower() for item in candidate.regions_exposed
        }:
            return False
        if normalized_q:
            haystack = " ".join(
                [
                    candidate.name,
                    candidate.headline or "",
                    candidate.title or "",
                    candidate.profile_summary,
                    " ".join(candidate.domain_experience),
                    " ".join(candidate.strengths),
                ]
            ).lower()
            if normalized_q not in haystack:
                return False
        return True

    return sorted(
        (candidate for candidate in candidates if _matches(candidate)),
        key=lambda candidate: candidate.name.lower(),
    )
