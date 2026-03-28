from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from decision_twin.app.agents.instructions import (
    STATE_CANDIDATES,
    STATE_CONSTRAINTS,
    STATE_ROLE,
    STATE_RUN_REQUEST,
    STATE_SCENARIO,
    STATE_TEAM_CONTEXT,
)
from decision_twin.app.agents.workflow import DecisionTwinWorkflowFactory
from decision_twin.app.core.config import Settings
from decision_twin.app.core.errors import ConfigurationError, WorkflowExecutionError
from decision_twin.app.orchestration.result_assembler import DecisionResultAssembler
from decision_twin.app.schemas.decision import DecisionRunRequest, WorkflowExecutionResult
from decision_twin.app.services.decision_service import DecisionWorkflowRunner
from decision_twin.app.services.scoring import CandidateScoringService
from decision_twin.app.services.sourcing import SourcingStrategyService


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class AdkDecisionWorkflowRunner(DecisionWorkflowRunner):
    """ADK-backed orchestration runner for the Decision Twin MVP."""

    def __init__(
        self,
        *,
        settings: Settings,
        scoring_service: CandidateScoringService,
        sourcing_service: SourcingStrategyService,
    ) -> None:
        self._settings = settings
        self._scoring_service = scoring_service
        self._sourcing_service = sourcing_service

    async def execute(
        self, *, run_id: str, request: DecisionRunRequest
    ) -> WorkflowExecutionResult:
        if not self._settings.llm_enabled:
            raise ConfigurationError(
                "OpenRouter credentials are missing. Set OPENROUTER_API_KEY before "
                "calling /api/v1/decision/run."
            )

        session_service = InMemorySessionService()
        started_at = _utcnow()
        workflow = DecisionTwinWorkflowFactory(
            settings=self._settings,
            scoring_service=self._scoring_service,
            sourcing_service=self._sourcing_service,
        ).build_analysis_team()
        runner = Runner(
            app_name=self._settings.adk_app_name,
            agent=workflow,
            session_service=session_service,
        )

        await session_service.create_session(
            app_name=self._settings.adk_app_name,
            user_id="decision-twin-api",
            session_id=run_id,
            state=self._initial_state(request),
        )

        kickoff = types.Content(
            role="user",
            parts=[
                types.Part(
                    text=(
                        "Run the Decision Twin workflow for this session and store "
                        "the structured output of each stage in session state."
                    )
                )
            ],
        )

        try:
            async for _event in runner.run_async(
                user_id="decision-twin-api",
                session_id=run_id,
                new_message=kickoff,
            ):
                pass
        except Exception as exc:  # pragma: no cover
            raise WorkflowExecutionError(f"Decision workflow execution failed: {exc}") from exc

        session = await session_service.get_session(
            app_name=self._settings.adk_app_name,
            user_id="decision-twin-api",
            session_id=run_id,
        )
        if session is None:
            raise WorkflowExecutionError("ADK session was not available after execution.")

        completed_at = _utcnow()
        current_events = list(session.events)
        response = DecisionResultAssembler(
            settings=self._settings,
            scoring_service=self._scoring_service,
            sourcing_service=self._sourcing_service,
        ).build_response(
            run_id=run_id,
            request=request,
            session_state=session.state,
            session_events=current_events,
            started_at=started_at,
            completed_at=completed_at,
        )
        return WorkflowExecutionResult(response=response, trace_events=response.trace_events)

    def _initial_state(self, request: DecisionRunRequest) -> dict[str, Any]:
        return {
            STATE_RUN_REQUEST: request.model_dump(mode="json"),
            STATE_ROLE: request.role.model_dump(mode="json"),
            STATE_SCENARIO: request.scenario.model_dump(mode="json"),
            STATE_CANDIDATES: [item.model_dump(mode="json") for item in request.candidates],
            STATE_CONSTRAINTS: (
                request.constraints.model_dump(mode="json") if request.constraints else {}
            ),
            STATE_TEAM_CONTEXT: (
                request.team_context.model_dump(mode="json") if request.team_context else {}
            ),
        }
