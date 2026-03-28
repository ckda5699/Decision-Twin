from __future__ import annotations

from typing import AsyncGenerator

from google.adk.agents import BaseAgent
from google.adk.agents.invocation_context import InvocationContext
from google.adk.events.event import Event
from typing_extensions import override

from decision_twin.app.agents.instructions import STATE_INTAKE_READY


class DecisionRunReadinessGateAgent(BaseAgent):
    """Infrastructure gate that stops the workflow until the intake draft is runnable."""

    @override
    async def _run_async_impl(
        self, ctx: InvocationContext
    ) -> AsyncGenerator[Event, None]:
        if not bool(ctx.session.state.get(STATE_INTAKE_READY, False)):
            ctx.end_invocation = True
            return
        if False:  # pragma: no cover
            yield
