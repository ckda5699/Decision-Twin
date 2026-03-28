from __future__ import annotations

from abc import ABC, abstractmethod

from decision_twin.app.core.config import Settings
from decision_twin.app.services.candidate_catalog import CandidateCatalogService
from decision_twin.app.services.persistence import DecisionRepository
from decision_twin.app.schemas.decision import (
    DecisionRunListResponse,
    DecisionRunRequest,
    StoredDecisionRunResponse,
    WorkflowExecutionResult,
)


class DecisionWorkflowRunner(ABC):
    """Contract for the multi-agent execution backend."""

    @abstractmethod
    async def execute(
        self, *, run_id: str, request: DecisionRunRequest
    ) -> WorkflowExecutionResult:
        raise NotImplementedError


class DecisionService:
    """Coordinates workflow execution and persistence."""

    def __init__(
        self,
        *,
        settings: Settings,
        repository: DecisionRepository,
        workflow_runner: DecisionWorkflowRunner,
        candidate_catalog_service: CandidateCatalogService,
    ) -> None:
        self._settings = settings
        self._repository = repository
        self._workflow_runner = workflow_runner
        self._candidate_catalog_service = candidate_catalog_service

    async def run_decision(self, *, run_id: str, request: DecisionRunRequest):
        hydrated_request = await self._candidate_catalog_service.hydrate_run_request(request)
        await self._repository.create_run(
            run_id=run_id,
            request=hydrated_request,
            workflow_version=self._settings.workflow_version,
            model_name=self._settings.openrouter_model,
        )
        try:
            execution = await self._workflow_runner.execute(run_id=run_id, request=hydrated_request)
            await self._repository.save_output(
                run_id=run_id,
                response=execution.response,
                trace_events=execution.trace_events,
            )
            return execution.response
        except Exception as exc:
            await self._repository.mark_run_failed(run_id=run_id, error_message=str(exc))
            raise

    async def get_run(self, *, run_id: str) -> StoredDecisionRunResponse:
        return await self._repository.get_run(run_id)

    async def list_runs(self, *, limit: int = 20) -> DecisionRunListResponse:
        return await self._repository.list_runs(limit=limit)
