from __future__ import annotations

from typing import AsyncGenerator

from google.adk.agents import BaseAgent
from google.adk.agents.invocation_context import InvocationContext
from google.adk.events.event import Event
from google.adk.events.event_actions import EventActions
from google.genai import types
from typing_extensions import override

from decision_twin.app.agents.instructions import (
    STATE_CANDIDATES,
    STATE_CONSTRAINTS,
    STATE_INTAKE_DRAFT,
    STATE_INTAKE_DEFAULTS_APPLIED,
    STATE_INTAKE_MISSING_FIELDS,
    STATE_INTAKE_READY,
    STATE_ROLE,
    STATE_RUN_REQUEST,
    STATE_SCENARIO,
    STATE_TEAM_CONTEXT,
)
from decision_twin.app.schemas.decision import DecisionRunRequest
from decision_twin.app.utils.serialization import extract_json_object


class DecisionTwinInputGatewayAgent(BaseAgent):
    """Handles the JSON fast-path before the conversational intake agent runs."""

    @override
    async def _run_async_impl(
        self, ctx: InvocationContext
    ) -> AsyncGenerator[Event, None]:
        text = self._user_text(ctx)
        if not text:
            return

        try:
            request = DecisionRunRequest.model_validate_json(extract_json_object(text))
        except Exception:
            return

        payload = request.model_dump(mode="json")
        yield Event(
            invocation_id=ctx.invocation_id,
            author=self.name,
            branch=ctx.branch,
            content=types.Content(
                role="model",
                parts=[
                    types.Part(
                        text=(
                            "Structured Decision Twin request detected. "
                            "Using it directly and running the workflow."
                        )
                    )
                ],
            ),
            actions=EventActions(
                state_delta={
                    STATE_RUN_REQUEST: payload,
                    STATE_ROLE: payload["role"],
                    STATE_SCENARIO: payload["scenario"],
                    STATE_CANDIDATES: payload["candidates"],
                    STATE_CONSTRAINTS: payload["constraints"] or {},
                    STATE_TEAM_CONTEXT: payload["team_context"] or {},
                    STATE_INTAKE_DRAFT: payload,
                    STATE_INTAKE_DEFAULTS_APPLIED: [],
                    STATE_INTAKE_READY: True,
                    STATE_INTAKE_MISSING_FIELDS: [],
                }
            ),
        )

    def _user_text(self, ctx: InvocationContext) -> str:
        parts = ctx.user_content.parts if ctx.user_content and ctx.user_content.parts else []
        text_parts = [part.text for part in parts if part.text]
        return "\n".join(text_parts).strip()
