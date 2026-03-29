from __future__ import annotations

from functools import lru_cache

from decision_twin.app.core.config import Settings, get_settings
from decision_twin.app.db.firestore import create_firestore_client
from decision_twin.app.orchestration.decision_twin import AdkDecisionWorkflowRunner
from decision_twin.app.orchestration.natural_language_intake import (
    AdkNaturalLanguageIntakeRunner,
)
from decision_twin.app.services.candidate_catalog import (
    CandidateCatalogService,
    FirestoreCandidateCatalogRepository,
    InMemoryCandidateCatalogRepository,
)
from decision_twin.app.services.compare_service import ComparisonService
from decision_twin.app.services.decision_service import DecisionService
from decision_twin.app.services.natural_language import NaturalLanguageDecisionService
from decision_twin.app.services.open_roles import (
    FirestoreOpenRoleRepository,
    InMemoryOpenRoleRepository,
    OpenRoleService,
)
from decision_twin.app.services.persistence import (
    DecisionRepository,
    FirestoreDecisionRepository,
    InMemoryDecisionRepository,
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
def get_firestore_client():
    return create_firestore_client(get_settings())


@lru_cache
def get_repository() -> DecisionRepository:
    settings = get_settings()
    if settings.persistence_backend == "firestore":
        return FirestoreDecisionRepository(
            client=get_firestore_client(),
            collection_prefix=settings.firestore_collection_prefix,
        )
    return InMemoryDecisionRepository()


@lru_cache
def get_candidate_catalog_service() -> CandidateCatalogService:
    settings = get_settings()
    if settings.persistence_backend == "firestore":
        repository = FirestoreCandidateCatalogRepository(
            client=get_firestore_client(),
            collection_prefix=settings.firestore_collection_prefix,
        )
    else:
        repository = InMemoryCandidateCatalogRepository()
    return CandidateCatalogService(repository)


@lru_cache
def get_open_role_service() -> OpenRoleService:
    settings = get_settings()
    if settings.persistence_backend == "firestore":
        repository = FirestoreOpenRoleRepository(
            client=get_firestore_client(),
            collection_prefix=settings.firestore_collection_prefix,
        )
    else:
        repository = InMemoryOpenRoleRepository()
    return OpenRoleService(repository)


@lru_cache
def get_workflow_runner() -> AdkDecisionWorkflowRunner:
    settings = get_settings()
    return AdkDecisionWorkflowRunner(
        settings=settings,
        scoring_service=get_scoring_service(),
        sourcing_service=get_sourcing_service(),
    )


@lru_cache
def get_natural_language_intake_runner() -> AdkNaturalLanguageIntakeRunner:
    settings = get_settings()
    return AdkNaturalLanguageIntakeRunner(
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
        candidate_catalog_service=get_candidate_catalog_service(),
    )


@lru_cache
def get_comparison_service() -> ComparisonService:
    return ComparisonService(
        decision_service=get_decision_service(),
        candidate_catalog_service=get_candidate_catalog_service(),
    )


@lru_cache
def get_presentation_service() -> DecisionPresentationService:
    return DecisionPresentationService()


@lru_cache
def get_natural_language_decision_service() -> NaturalLanguageDecisionService:
    return NaturalLanguageDecisionService(
        intake_runner=get_natural_language_intake_runner(),
        decision_service=get_decision_service(),
        candidate_catalog_service=get_candidate_catalog_service(),
    )
