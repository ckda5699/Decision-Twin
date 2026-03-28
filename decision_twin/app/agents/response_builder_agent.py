from __future__ import annotations

from typing import AsyncGenerator

from google.adk.agents import BaseAgent
from google.adk.agents.invocation_context import InvocationContext
from google.adk.events.event import Event
from google.adk.events.event_actions import EventActions
from google.genai import types
from typing_extensions import override

from decision_twin.app.agents.instructions import STATE_RUN_REQUEST
from decision_twin.app.orchestration.result_assembler import DecisionResultAssembler
from decision_twin.app.schemas.decision import DecisionRunRequest
from decision_twin.app.utils.serialization import to_pretty_json

STATE_WEB_RESULT = "decision_twin_result"


class DecisionTwinResponseBuilderAgent(BaseAgent):
    """Infrastructure formatter that builds the final Decision Twin JSON payload."""

    assembler: DecisionResultAssembler

    @override
    async def _run_async_impl(
        self, ctx: InvocationContext
    ) -> AsyncGenerator[Event, None]:
        try:
            request = DecisionRunRequest.model_validate(ctx.session.state[STATE_RUN_REQUEST])
            current_events = [
                event
                for event in ctx.session.events
                if event.invocation_id == ctx.invocation_id
            ]
            response = self.assembler.build_response(
                run_id=ctx.invocation_id,
                request=request,
                session_state=ctx.session.state,
                session_events=current_events,
            )
            payload = response.model_dump(mode="json")
        except Exception as exc:
            ctx.end_invocation = True
            yield Event(
                invocation_id=ctx.invocation_id,
                author=self.name,
                branch=ctx.branch,
                content=types.Content(
                    role="model",
                    parts=[
                        types.Part(
                            text=(
                                "Decision Twin response assembly failed.\n\n"
                                f"Details: {exc}"
                            )
                        )
                    ],
                ),
            )
            return

        yield Event(
            invocation_id=ctx.invocation_id,
            author=self.name,
            branch=ctx.branch,
            content=types.Content(
                role="model",
                parts=[types.Part(text=to_pretty_json(payload))],
            ),
            actions=EventActions(state_delta={STATE_WEB_RESULT: payload}),
        )
