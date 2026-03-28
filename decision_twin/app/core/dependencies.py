from __future__ import annotations

from functools import lru_cache

from decision_twin.app.core.config import Settings, get_settings
from decision_twin.app.db.supabase import create_supabase_client
from decision_twin.app.orchestration.decision_twin import AdkDecisionWorkflowRunner
from decision_twin.app.services.compare_service import ComparisonService
from decision_twin.app.services.decision_service import DecisionService
from decision_twin.app.services.persistence import (
    DecisionRepository,
    InMemoryDecisionRepository,
    SupabaseDecisionRepository,
)
from decision_twin.app.services.presentation import DecisionPresentationService
from decision_twin.app.services.scoring import CandidateScoringService
from decision_twin.app.services.sourcing import SourcingStrategyService


@lru_cache
def get_scoring_service() -> CandidateScoringService:
    return CandidateScoringService()


@lru_cache
def get_sourcing_service() -> SourcingStrategyService:
    return SourcingStrategyService()


@lru_cache
def get_repository() -> DecisionRepository:
    settings = get_settings()
    if settings.persistence_enabled:
        return SupabaseDecisionRepository(client=create_supabase_client(settings))
    return InMemoryDecisionRepository()


@lru_cache
def get_workflow_runner() -> AdkDecisionWorkflowRunner:
    settings = get_settings()
    return AdkDecisionWorkflowRunner(
        settings=settings,
        scoring_service=get_scoring_service(),
        sourcing_service=get_sourcing_service(),
    )


@lru_cache
def get_decision_service() -> DecisionService:
    settings: Settings = get_settings()
    return DecisionService(
        settings=settings,
        repository=get_repository(),
        workflow_runner=get_workflow_runner(),
    )


@lru_cache
def get_comparison_service() -> ComparisonService:
    return ComparisonService(get_decision_service())


@lru_cache
def get_presentation_service() -> DecisionPresentationService:
    return DecisionPresentationService()
