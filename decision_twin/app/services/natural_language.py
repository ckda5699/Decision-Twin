from __future__ import annotations

from uuid import uuid4

from decision_twin.app.orchestration.natural_language_intake import (
    AdkNaturalLanguageIntakeRunner,
)
from decision_twin.app.schemas.decision import (
    DecisionRunResponse,
    DecisionRunRequest,
    NaturalLanguageDecisionRequest,
    NaturalLanguageDecisionResponse,
)
from decision_twin.app.services.decision_service import DecisionService


class NaturalLanguageDecisionService:
    """Accepts natural-language prompts and optionally runs the full decision flow."""

    def __init__(
        self,
        *,
        intake_runner: AdkNaturalLanguageIntakeRunner,
        decision_service: DecisionService,
    ) -> None:
        self._intake_runner = intake_runner
        self._decision_service = decision_service

    async def preview_from_message(
        self, request: NaturalLanguageDecisionRequest
    ) -> NaturalLanguageDecisionResponse:
        intake_result = await self._intake_runner.build_request(message=request.message)

        return NaturalLanguageDecisionResponse(
            ready_to_run=intake_result.ready_to_run,
            assistant_message=(
                "I have enough context and built a runnable request preview."
                if intake_result.ready_to_run
                else intake_result.assistant_message
            ),
            missing_information=intake_result.missing_information,
            defaults_applied=intake_result.defaults_applied,
            request_preview=intake_result.request_preview,
            result=None,
        )

    async def run_from_message(
        self, request: NaturalLanguageDecisionRequest
    ) -> DecisionRunResponse:
        preview = await self.preview_from_message(request)
        if preview.request_preview is None:
            raise ValueError("A runnable request preview was not available.")

        return await self.run_from_preview(preview.request_preview)

    async def run_from_preview(
        self, request_preview: DecisionRunRequest
    ) -> DecisionRunResponse:
        return await self._decision_service.run_decision(
            run_id=str(uuid4()),
            request=request_preview,
        )
