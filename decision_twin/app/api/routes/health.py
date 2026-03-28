from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends

from decision_twin.app.core.config import Settings
from decision_twin.app.core.dependencies import get_settings
from decision_twin.app.schemas.decision import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def health(settings: Settings = Depends(get_settings)) -> HealthResponse:
    """Simple health endpoint for Cloud Run and demo reliability."""

    return HealthResponse(
        status="ok",
        version=settings.app_version,
        timestamp=datetime.now(timezone.utc),
    )
