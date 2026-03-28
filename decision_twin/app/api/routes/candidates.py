from __future__ import annotations

from fastapi import APIRouter, Depends

from decision_twin.app.core.dependencies import get_candidate_catalog_service
from decision_twin.app.schemas.decision import (
    CandidateCatalogListResponse,
    CandidateProfileInput,
)
from decision_twin.app.services.candidate_catalog import CandidateCatalogService

router = APIRouter(prefix="/api/v1/candidates", tags=["candidates"])


@router.get("", response_model=CandidateCatalogListResponse)
async def list_candidates(
    limit: int = 50,
    source: str | None = None,
    region: str | None = None,
    q: str | None = None,
    candidate_catalog_service: CandidateCatalogService = Depends(get_candidate_catalog_service),
) -> CandidateCatalogListResponse:
    """Lists candidate catalog entries from the backend store."""

    safe_limit = max(1, min(limit, 1000))
    return await candidate_catalog_service.list_candidates(
        limit=safe_limit,
        source=source,
        region=region,
        q=q,
    )


@router.get("/{candidate_id}", response_model=CandidateProfileInput)
async def get_candidate(
    candidate_id: str,
    candidate_catalog_service: CandidateCatalogService = Depends(get_candidate_catalog_service),
) -> CandidateProfileInput:
    """Fetches a single candidate catalog record."""

    return await candidate_catalog_service.get_candidate(candidate_id)
