from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from decision_twin.app.agents.instructions import (
    STATE_INTAKE_DRAFT,
    STATE_INTAKE_DEFAULTS_APPLIED,
    STATE_INTAKE_MISSING_FIELDS,
    STATE_INTAKE_READY,
    STATE_RUN_REQUEST,
)
from decision_twin.app.agents.workflow import DecisionTwinWorkflowFactory
from decision_twin.app.core.config import Settings
from decision_twin.app.core.errors import ConfigurationError, WorkflowExecutionError
from decision_twin.app.schemas.decision import DecisionRunRequest
from decision_twin.app.services.scoring import CandidateScoringService
from decision_twin.app.services.sourcing import SourcingStrategyService


@dataclass(slots=True)
class NaturalLanguageIntakeResult:
    ready_to_run: bool
    assistant_message: str
    missing_information: list[str]
    defaults_applied: list[str]
    request_preview: DecisionRunRequest | None
    draft_snapshot: dict[str, Any] | None = None


class AdkNaturalLanguageIntakeRunner:
    """Runs the conversational intake workflow and returns a structured preview."""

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

    async def build_request(self, *, message: str) -> NaturalLanguageIntakeResult:
        if not self._settings.llm_enabled:
            raise ConfigurationError(
                "OpenRouter credentials are missing. Set OPENROUTER_API_KEY before "
                "calling the natural-language intake endpoint."
            )

        session_service = InMemorySessionService()
        workflow = DecisionTwinWorkflowFactory(
            settings=self._settings,
            scoring_service=self._scoring_service,
            sourcing_service=self._sourcing_service,
        ).build_intake_workflow()
        runner = Runner(
            app_name=f"{self._settings.adk_app_name}-intake",
            agent=workflow,
            session_service=session_service,
        )
        session_id = "natural-language-intake"
        user_id = "decision-twin-nl-api"

        await session_service.create_session(
            app_name=f"{self._settings.adk_app_name}-intake",
            user_id=user_id,
            session_id=session_id,
            state={},
        )

        kickoff = types.Content(
            role="user",
            parts=[types.Part(text=message)],
        )

        try:
            async for _event in runner.run_async(
                user_id=user_id,
                session_id=session_id,
                new_message=kickoff,
            ):
                pass
        except Exception as exc:  # pragma: no cover
            raise WorkflowExecutionError(
                f"Natural-language intake failed: {exc}"
            ) from exc

        session = await session_service.get_session(
            app_name=f"{self._settings.adk_app_name}-intake",
            user_id=user_id,
            session_id=session_id,
        )
        if session is None:
            raise WorkflowExecutionError("ADK intake session was not available after execution.")

        state = session.state
        ready = bool(state.get(STATE_INTAKE_READY, False))
        missing_information = list(state.get(STATE_INTAKE_MISSING_FIELDS, []))
        defaults_applied = list(state.get(STATE_INTAKE_DEFAULTS_APPLIED, []))
        request_preview = None
        if isinstance(state.get(STATE_RUN_REQUEST), dict):
            preview_payload = state[STATE_RUN_REQUEST]
            request_preview = DecisionRunRequest.model_validate(preview_payload)

        assistant_message = self._latest_assistant_message(session.events)
        if not assistant_message:
            assistant_message = (
                "I have enough context and the analysis is about to run."
                if ready
                else (
                    "I need a bit more context before I can run the analysis."
                    if missing_information
                    else "I processed the intake request."
                )
            )

        return NaturalLanguageIntakeResult(
            ready_to_run=ready,
            assistant_message=assistant_message,
            missing_information=missing_information,
            defaults_applied=defaults_applied,
            request_preview=request_preview,
            draft_snapshot=(
                state.get(STATE_INTAKE_DRAFT)
                if isinstance(state.get(STATE_INTAKE_DRAFT), dict)
                else None
            ),
        )

    def _latest_assistant_message(self, events: list[Any]) -> str:
        for event in reversed(events):
            if getattr(event, "author", None) == "user":
                continue
            content = getattr(event, "content", None)
            parts = getattr(content, "parts", None) or []
            text_parts = [
                part.text
                for part in parts
                if getattr(part, "text", None) and not getattr(part, "thought", False)
            ]
            if text_parts:
                return "\n".join(text_parts).strip()
        return ""
