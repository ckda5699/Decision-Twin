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
    STATE_SCORE_CARDS,
    STATE_SCENARIO_ANALYSIS,
    STATE_SOURCING_STRATEGY,
    STATE_TEAM_CONTEXT,
)
from decision_twin.app.schemas.decision import (
    CandidateProfileInput,
    DecisionConstraints,
    DeterministicCandidateScoreCard,
    ScenarioAnalysisOutput,
    TeamContextInput,
)
from decision_twin.app.services.sourcing import SourcingStrategyService


class DeterministicSourcingStrategyAgent(BaseAgent):
    """Custom ADK agent for deterministic internal-vs-external sourcing analysis."""

    sourcing_service: SourcingStrategyService
    output_key: str = STATE_SOURCING_STRATEGY

    @override
    async def _run_async_impl(
        self, ctx: InvocationContext
    ) -> AsyncGenerator[Event, None]:
        scenario_analysis = ScenarioAnalysisOutput.model_validate(
            ctx.session.state[STATE_SCENARIO_ANALYSIS]
        )
        candidates = [
            CandidateProfileInput.model_validate(item)
            for item in ctx.session.state[STATE_CANDIDATES]
        ]
        score_cards = [
            DeterministicCandidateScoreCard.model_validate(item)
            for item in ctx.session.state[STATE_SCORE_CARDS]
        ]
        constraints_value = ctx.session.state.get(STATE_CONSTRAINTS)
        constraints = (
            DecisionConstraints.model_validate(constraints_value)
            if constraints_value
            else None
        )
        team_context_value = ctx.session.state.get(STATE_TEAM_CONTEXT)
        team_context = (
            TeamContextInput.model_validate(team_context_value)
            if team_context_value
            else None
        )

        sourcing_strategy = self.sourcing_service.recommend(
            candidates=candidates,
            score_cards=score_cards,
            scenario_analysis=scenario_analysis,
            constraints=constraints,
            team_context=team_context,
        )
        payload = sourcing_strategy.model_dump(mode="json")

        yield Event(
            invocation_id=ctx.invocation_id,
            author=self.name,
            branch=ctx.branch,
            content=types.Content(
                role="model",
                parts=[
                    types.Part(
                        text=(
                            "Deterministic sourcing strategy completed with "
                            f"{payload['recommended_strategy']} recommended."
                        )
                    )
                ],
            ),
            actions=EventActions(state_delta={self.output_key: payload}),
        )
