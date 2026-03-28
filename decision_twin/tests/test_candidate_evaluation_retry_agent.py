from __future__ import annotations

import asyncio

from google.adk.agents import BaseAgent
from google.adk.agents.invocation_context import InvocationContext
from google.adk.events.event import Event
from google.adk.events.event_actions import EventActions
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types
from typing_extensions import override

from decision_twin.app.agents.candidate_evaluation_agent import (
    RetryableCandidateEvaluationAgent,
)
from decision_twin.app.agents.instructions import (
    STATE_CANDIDATE_EVAL_OBSERVED_COUNT,
    STATE_CANDIDATE_EVAL_RETRY_COUNT,
    STATE_CANDIDATE_EVAL_RETRY_TRIGGERED,
    STATE_CANDIDATE_NARRATIVES,
    STATE_SCORE_CARDS,
)


class FakeCandidateNarrativeAgent(BaseAgent):
    """Returns an empty batch on first attempt and a complete batch on retry."""

    @override
    async def _run_async_impl(self, ctx: InvocationContext):
        attempt = int(ctx.session.state.get("fake_candidate_eval_attempt", 0)) + 1
        ctx.session.state["fake_candidate_eval_attempt"] = attempt
        payload = (
            {"narratives": []}
            if attempt == 1
            else {
                "narratives": [
                    {
                        "candidate_id": "cand-001",
                        "strengths": ["Strong operational credibility"],
                        "risks_or_gaps": ["Needs deeper digital calibration"],
                        "evidence_summary": "Evidence supports stable turnaround execution.",
                        "speed_vs_quality_tradeoff": "Balanced near-term speed and execution depth.",
                        "decision_note": "Keep on the final shortlist.",
                    }
                ]
            }
        )
        yield Event(
            invocation_id=ctx.invocation_id,
            author=self.name,
            branch=ctx.branch,
            content=types.Content(
                role="model",
                parts=[types.Part(text=str(payload))],
            ),
            actions=EventActions(state_delta={STATE_CANDIDATE_NARRATIVES: payload}),
        )


def test_retryable_candidate_evaluation_agent_retries_once() -> None:
    async def _run() -> None:
        session_service = InMemorySessionService()
        root_agent = RetryableCandidateEvaluationAgent(
            name="candidate_evaluation_supervisor_agent",
            description="Retries candidate narrative generation when output is incomplete.",
            delegate_agent=FakeCandidateNarrativeAgent(
                name="candidate_evaluation_agent",
                description="Fake candidate evaluator for retry testing.",
            ),
        )
        runner = Runner(
            app_name="decision-twin-test",
            agent=root_agent,
            session_service=session_service,
        )

        await session_service.create_session(
            app_name="decision-twin-test",
            user_id="test-user",
            session_id="session-1",
            state={
                STATE_SCORE_CARDS: [
                    {
                        "candidate_id": "cand-001",
                        "candidate_name": "Anna Keller",
                    }
                ]
            },
        )

        async for _ in runner.run_async(
            user_id="test-user",
            session_id="session-1",
            new_message=types.Content(role="user", parts=[types.Part(text="run")]),
        ):
            pass

        session = await session_service.get_session(
            app_name="decision-twin-test",
            user_id="test-user",
            session_id="session-1",
        )
        assert session is not None
        assert len(session.state[STATE_CANDIDATE_NARRATIVES]["narratives"]) == 1
        assert session.state[STATE_CANDIDATE_EVAL_RETRY_TRIGGERED] is True
        assert session.state[STATE_CANDIDATE_EVAL_RETRY_COUNT] == 1
        assert session.state[STATE_CANDIDATE_EVAL_OBSERVED_COUNT] == 1

    asyncio.run(_run())
