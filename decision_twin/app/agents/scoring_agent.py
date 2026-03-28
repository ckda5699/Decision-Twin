from __future__ import annotations

from typing import AsyncGenerator

from google.adk.agents import BaseAgent
from google.adk.agents.invocation_context import InvocationContext
from google.adk.events.event import Event
from google.adk.events.event_actions import EventActions
from google.genai import types
from typing_extensions import override

from decision_twin.app.agents.instructions import (
    STATE_ADAPTED_ROLE,
    STATE_CANDIDATES,
    STATE_CONSTRAINTS,
    STATE_SCORE_CARDS,
    STATE_SCENARIO_ANALYSIS,
)
from decision_twin.app.schemas.decision import (
    AdaptedRoleOutput,
    CandidateProfileInput,
    DecisionConstraints,
    ScenarioAnalysisOutput,
)
from decision_twin.app.services.scoring import CandidateScoringService


class DeterministicScoringAgent(BaseAgent):
    """Custom ADK agent for deterministic candidate scoring."""

    scoring_service: CandidateScoringService
    output_key: str = STATE_SCORE_CARDS

    @override
    async def _run_async_impl(
        self, ctx: InvocationContext
    ) -> AsyncGenerator[Event, None]:
        scenario_analysis = ScenarioAnalysisOutput.model_validate(
            ctx.session.state[STATE_SCENARIO_ANALYSIS]
        )
        adapted_role = AdaptedRoleOutput.model_validate(ctx.session.state[STATE_ADAPTED_ROLE])
        candidates = [
            CandidateProfileInput.model_validate(item)
            for item in ctx.session.state[STATE_CANDIDATES]
        ]
        constraints_value = ctx.session.state.get(STATE_CONSTRAINTS)
        constraints = (
            DecisionConstraints.model_validate(constraints_value)
            if constraints_value
            else None
        )

        score_cards = self.scoring_service.build_score_cards(
            candidates=candidates,
            adapted_role=adapted_role,
            scenario_analysis=scenario_analysis,
            constraints=constraints,
        )
        payload = [item.model_dump(mode="json") for item in score_cards]

        yield Event(
            invocation_id=ctx.invocation_id,
            author=self.name,
            branch=ctx.branch,
            content=types.Content(
                role="model",
                parts=[
                    types.Part(
                        text=f"Deterministic scoring completed for {len(payload)} candidates."
                    )
                ],
            ),
            actions=EventActions(state_delta={self.output_key: payload}),
        )
