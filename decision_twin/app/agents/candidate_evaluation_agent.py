from __future__ import annotations

from typing import Any, AsyncGenerator

from google.adk.agents import BaseAgent
from google.adk.agents.invocation_context import InvocationContext
from google.adk.events.event import Event
from google.adk.events.event_actions import EventActions
from google.adk.utils.context_utils import Aclosing
from typing_extensions import override

from decision_twin.app.agents.instructions import (
    STATE_CANDIDATE_EVAL_EXPECTED_COUNT,
    STATE_CANDIDATE_EVAL_OBSERVED_COUNT,
    STATE_CANDIDATE_EVAL_RETRY_COUNT,
    STATE_CANDIDATE_EVAL_RETRY_TRIGGERED,
    STATE_CANDIDATE_NARRATIVES,
    STATE_SCORE_CARDS,
)


class RetryableCandidateEvaluationAgent(BaseAgent):
    """Runs candidate evaluation and retries once when narrative coverage is incomplete."""

    delegate_agent: BaseAgent
    output_key: str = STATE_CANDIDATE_NARRATIVES
    max_attempts: int = 2

    def model_post_init(self, __context: Any) -> None:
        self.delegate_agent.parent_agent = self

    @override
    async def _run_async_impl(
        self, ctx: InvocationContext
    ) -> AsyncGenerator[Event, None]:
        expected_count = self._expected_candidate_count(ctx)
        ctx.session.state[STATE_CANDIDATE_EVAL_EXPECTED_COUNT] = expected_count
        ctx.session.state.setdefault(STATE_CANDIDATE_EVAL_RETRY_COUNT, 0)
        ctx.session.state.setdefault(STATE_CANDIDATE_EVAL_RETRY_TRIGGERED, False)

        observed_count = 0

        for attempt in range(1, self.max_attempts + 1):
            ctx.session.state[STATE_CANDIDATE_EVAL_RETRY_COUNT] = attempt - 1
            ctx.set_agent_state(self.delegate_agent.name)
            last_payload: Any = None

            async with Aclosing(self.delegate_agent.run_async(ctx)) as agen:
                async for event in agen:
                    if (
                        event.author == self.delegate_agent.name
                        and event.actions
                        and event.actions.state_delta
                        and self.output_key in event.actions.state_delta
                    ):
                        last_payload = event.actions.state_delta[self.output_key]
                    yield event

            observed_count = len(self._extract_narratives(last_payload))
            ctx.session.state[STATE_CANDIDATE_EVAL_OBSERVED_COUNT] = observed_count
            if observed_count >= expected_count or expected_count == 0:
                break

            if attempt < self.max_attempts:
                ctx.session.state[STATE_CANDIDATE_EVAL_RETRY_TRIGGERED] = True
                yield Event(
                    invocation_id=ctx.invocation_id,
                    author=self.name,
                    branch=ctx.branch,
                    actions=EventActions(
                        state_delta={
                            STATE_CANDIDATE_EVAL_EXPECTED_COUNT: expected_count,
                            STATE_CANDIDATE_EVAL_OBSERVED_COUNT: observed_count,
                            STATE_CANDIDATE_EVAL_RETRY_COUNT: attempt,
                            STATE_CANDIDATE_EVAL_RETRY_TRIGGERED: True,
                        }
                    ),
                )

        ctx.session.state[STATE_CANDIDATE_EVAL_RETRY_COUNT] = max(
            0, min(self.max_attempts - 1, int(ctx.session.state.get(STATE_CANDIDATE_EVAL_RETRY_COUNT, 0)))
        )
        ctx.session.state[STATE_CANDIDATE_EVAL_OBSERVED_COUNT] = observed_count
        yield Event(
            invocation_id=ctx.invocation_id,
            author=self.name,
            branch=ctx.branch,
            actions=EventActions(
                state_delta={
                    STATE_CANDIDATE_EVAL_EXPECTED_COUNT: expected_count,
                    STATE_CANDIDATE_EVAL_OBSERVED_COUNT: observed_count,
                    STATE_CANDIDATE_EVAL_RETRY_COUNT: int(
                        ctx.session.state.get(STATE_CANDIDATE_EVAL_RETRY_COUNT, 0)
                    ),
                    STATE_CANDIDATE_EVAL_RETRY_TRIGGERED: bool(
                        ctx.session.state.get(STATE_CANDIDATE_EVAL_RETRY_TRIGGERED, False)
                    ),
                }
            ),
        )

    def _expected_candidate_count(self, ctx: InvocationContext) -> int:
        score_cards = ctx.session.state.get(STATE_SCORE_CARDS, [])
        return len(score_cards) if isinstance(score_cards, list) else 0

    def _extract_narratives(self, payload: Any) -> list[dict[str, Any]]:
        if payload is None:
            return []
        if isinstance(payload, dict):
            narratives = payload.get("narratives", [])
            return narratives if isinstance(narratives, list) else []
        if isinstance(payload, list):
            return payload
        return []
