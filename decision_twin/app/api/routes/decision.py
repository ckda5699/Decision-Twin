from __future__ import annotations

from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException

from decision_twin.app.core.dependencies import (
    get_comparison_service,
    get_decision_service,
    get_natural_language_decision_service,
    get_presentation_service,
)
from decision_twin.app.schemas.decision import (
    DashboardTraceResponse,
    DecisionCompareRequest,
    DecisionCompareResponse,
    DecisionBriefingResponse,
    DecisionRunListResponse,
    DecisionRunRequest,
    DecisionRunResponse,
    NaturalLanguageDecisionRequest,
    NaturalLanguageDecisionResponse,
    StoredDecisionRunResponse,
)
from decision_twin.app.services.compare_service import ComparisonService
from decision_twin.app.services.decision_service import DecisionService
from decision_twin.app.services.natural_language import NaturalLanguageDecisionService
from decision_twin.app.services.presentation import DecisionPresentationService

router = APIRouter(prefix="/api/v1/decision", tags=["decision"])


@router.post("/run", response_model=DecisionRunResponse)
async def run_decision(
    request: DecisionRunRequest,
    decision_service: DecisionService = Depends(get_decision_service),
) -> DecisionRunResponse:
    """Executes the main Decision Twin workflow."""

    return await decision_service.run_decision(run_id=str(uuid4()), request=request)


@router.post("/preview-natural-language", response_model=NaturalLanguageDecisionResponse)
async def preview_decision_from_natural_language(
    request: NaturalLanguageDecisionRequest,
    natural_language_service: NaturalLanguageDecisionService = Depends(
        get_natural_language_decision_service
    ),
) -> NaturalLanguageDecisionResponse:
    """Accepts natural language and returns a structured request preview."""

    return await natural_language_service.preview_from_message(request)


@router.post("/run-natural-language", response_model=DecisionRunResponse)
async def run_decision_from_natural_language(
    request: NaturalLanguageDecisionRequest,
    natural_language_service: NaturalLanguageDecisionService = Depends(
        get_natural_language_decision_service
    ),
) -> DecisionRunResponse:
    """Accepts natural language and returns the same full response shape as /run."""

    preview = await natural_language_service.preview_from_message(request)
    if not preview.ready_to_run or preview.request_preview is None:
        raise HTTPException(
            status_code=422,
            detail={
                "message": preview.assistant_message,
                "missing_information": preview.missing_information,
                "defaults_applied": preview.defaults_applied,
                "request_preview": (
                    preview.request_preview.model_dump(mode="json")
                    if preview.request_preview is not None
                    else None
                ),
            },
        )
    return await natural_language_service.run_from_preview(preview.request_preview)


@router.get("/runs", response_model=DecisionRunListResponse)
async def list_decision_runs(
    limit: int = 20,
    decision_service: DecisionService = Depends(get_decision_service),
) -> DecisionRunListResponse:
    """Lists recent stored decision runs."""

    safe_limit = max(1, min(limit, 100))
    return await decision_service.list_runs(limit=safe_limit)


@router.get("/run/{run_id}", response_model=StoredDecisionRunResponse)
async def get_decision_run(
    run_id: str,
    decision_service: DecisionService = Depends(get_decision_service),
) -> StoredDecisionRunResponse:
    """Fetches a stored decision run."""

    return await decision_service.get_run(run_id=run_id)


@router.get("/run/{run_id}/briefing", response_model=DecisionBriefingResponse)
async def get_decision_briefing(
    run_id: str,
    decision_service: DecisionService = Depends(get_decision_service),
    presentation_service: DecisionPresentationService = Depends(get_presentation_service),
) -> DecisionBriefingResponse:
    """Builds a natural-language executive briefing for a stored run."""

    stored = await decision_service.get_run(run_id=run_id)
    if stored.output_payload is None:
        raise HTTPException(status_code=409, detail="Run output is not available yet.")
    return presentation_service.build_briefing(stored)


@router.get("/run/{run_id}/trace", response_model=DashboardTraceResponse)
async def get_decision_trace(
    run_id: str,
    decision_service: DecisionService = Depends(get_decision_service),
    presentation_service: DecisionPresentationService = Depends(get_presentation_service),
) -> DashboardTraceResponse:
    """Builds a dashboard-friendly JSON trace for a stored run."""

    stored = await decision_service.get_run(run_id=run_id)
    return presentation_service.build_dashboard_trace(stored)


@router.post("/compare", response_model=DecisionCompareResponse)
async def compare_scenarios(
    request: DecisionCompareRequest,
    comparison_service: ComparisonService = Depends(get_comparison_service),
) -> DecisionCompareResponse:
    """Compares multiple scenarios against the same role and candidate pool."""

    return await comparison_service.compare(request)
