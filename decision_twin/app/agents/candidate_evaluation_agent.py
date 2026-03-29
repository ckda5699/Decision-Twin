from __future__ import annotations

import json
from typing import Any, AsyncGenerator

from google.adk.agents import BaseAgent
from google.adk.agents.invocation_context import InvocationContext
from google.adk.events.event import Event
from google.adk.events.event_actions import EventActions
from google.adk.utils.context_utils import Aclosing
from typing_extensions import override

from decision_twin.app.agents.instructions import (
    STATE_CANDIDATE_EVAL_EXPECTED_COUNT,
    STATE_CANDIDATE_EVAL_FALLBACK_USED,
    STATE_CANDIDATE_EVAL_OBSERVED_COUNT,
    STATE_CANDIDATE_EVAL_REPAIR_TRIGGERED,
    STATE_CANDIDATE_EVAL_RETRY_COUNT,
    STATE_CANDIDATE_EVAL_RETRY_TRIGGERED,
    STATE_CANDIDATE_NARRATIVES,
    STATE_CANDIDATE_NARRATIVES_PARTIAL,
    STATE_SCORE_CARDS,
)
from decision_twin.app.schemas.decision import (
    CandidateEvaluationNarrativeBatch,
    DeterministicCandidateScoreCard,
)
from decision_twin.app.services.scoring import CandidateScoringService


class RetryableCandidateEvaluationAgent(BaseAgent):
    """Runs candidate evaluation, repairs partial output, and falls back deterministically."""

    delegate_agent: BaseAgent
    repair_agent: BaseAgent
    scoring_service: CandidateScoringService
    output_key: str = STATE_CANDIDATE_NARRATIVES

    def model_post_init(self, __context: Any) -> None:
        self.delegate_agent.parent_agent = self
        self.repair_agent.parent_agent = self

    @override
    async def _run_async_impl(
        self, ctx: InvocationContext
    ) -> AsyncGenerator[Event, None]:
        expected_cards = self._score_cards(ctx)
        expected_ids = [card.candidate_id for card in expected_cards]
        expected_count = len(expected_ids)

        ctx.session.state[STATE_CANDIDATE_EVAL_EXPECTED_COUNT] = expected_count
        ctx.session.state[STATE_CANDIDATE_EVAL_RETRY_COUNT] = 0
        ctx.session.state[STATE_CANDIDATE_EVAL_RETRY_TRIGGERED] = False
        ctx.session.state[STATE_CANDIDATE_EVAL_REPAIR_TRIGGERED] = False
        ctx.session.state[STATE_CANDIDATE_EVAL_FALLBACK_USED] = False
        ctx.session.state[STATE_CANDIDATE_EVAL_OBSERVED_COUNT] = 0

        primary_events, primary_payload, primary_error = await self._run_child_agent(
            ctx, self.delegate_agent
        )
        for event in primary_events:
            yield event
        parsed_primary = self._validate_payload(primary_payload, expected_ids)
        if parsed_primary is not None:
            observed_count = len(parsed_primary.narratives)
            ctx.session.state[STATE_CANDIDATE_EVAL_OBSERVED_COUNT] = observed_count
            yield self._metadata_event(
                ctx,
                expected_count=expected_count,
                observed_count=observed_count,
                retry_count=0,
                retry_triggered=False,
                repair_triggered=False,
                fallback_used=False,
            )
            return

        ctx.session.state[STATE_CANDIDATE_EVAL_RETRY_COUNT] = 1
        ctx.session.state[STATE_CANDIDATE_EVAL_RETRY_TRIGGERED] = True
        ctx.session.state[STATE_CANDIDATE_EVAL_REPAIR_TRIGGERED] = True
        ctx.session.state[STATE_CANDIDATE_NARRATIVES_PARTIAL] = (
            primary_payload if isinstance(primary_payload, dict) else {"narratives": []}
        )
        yield self._metadata_event(
            ctx,
            expected_count=expected_count,
            observed_count=self._observed_count(primary_payload),
            retry_count=1,
            retry_triggered=True,
            repair_triggered=True,
            fallback_used=False,
        )

        repair_events, repair_payload, repair_error = await self._run_child_agent(
            ctx, self.repair_agent
        )
        for event in repair_events:
            yield event
        parsed_repair = self._validate_payload(repair_payload, expected_ids)
        if parsed_repair is not None:
            observed_count = len(parsed_repair.narratives)
            ctx.session.state[STATE_CANDIDATE_EVAL_OBSERVED_COUNT] = observed_count
            yield self._metadata_event(
                ctx,
                expected_count=expected_count,
                observed_count=observed_count,
                retry_count=1,
                retry_triggered=True,
                repair_triggered=True,
                fallback_used=False,
            )
            return

        fallback_batch = self.scoring_service.build_fallback_candidate_narratives(
            score_cards=expected_cards
        )
        fallback_payload = fallback_batch.model_dump(mode="json")
        ctx.session.state[STATE_CANDIDATE_EVAL_FALLBACK_USED] = True
        ctx.session.state[STATE_CANDIDATE_EVAL_OBSERVED_COUNT] = len(fallback_batch.narratives)
        yield Event(
            invocation_id=ctx.invocation_id,
            author=self.name,
            branch=ctx.branch,
            actions=EventActions(
                state_delta={
                    self.output_key: fallback_payload,
                    STATE_CANDIDATE_NARRATIVES_PARTIAL: (
                        repair_payload
                        if isinstance(repair_payload, dict)
                        else (
                            primary_payload
                            if isinstance(primary_payload, dict)
                            else {"narratives": []}
                        )
                    ),
                    STATE_CANDIDATE_EVAL_EXPECTED_COUNT: expected_count,
                    STATE_CANDIDATE_EVAL_OBSERVED_COUNT: len(fallback_batch.narratives),
                    STATE_CANDIDATE_EVAL_RETRY_COUNT: 1,
                    STATE_CANDIDATE_EVAL_RETRY_TRIGGERED: True,
                    STATE_CANDIDATE_EVAL_REPAIR_TRIGGERED: True,
                    STATE_CANDIDATE_EVAL_FALLBACK_USED: True,
                    "candidate_evaluation_recovery_errors": [
                        error
                        for error in [primary_error, repair_error]
                        if error
                    ],
                }
            ),
        )

    async def _run_child_agent(
        self, ctx: InvocationContext, agent: BaseAgent
    ) -> tuple[list[Event], Any, str | None]:
        collected_events: list[Event] = []
        last_payload: Any = None
        last_text: str | None = None
        error_message: str | None = None

        ctx.set_agent_state(agent.name)
        try:
            async with Aclosing(agent.run_async(ctx)) as agen:
                async for event in agen:
                    collected_events.append(event)
                    if event.author == agent.name:
                        text = self._event_text(event)
                        if text:
                            last_text = text
                        if (
                            event.actions
                            and event.actions.state_delta
                            and self.output_key in event.actions.state_delta
                        ):
                            last_payload = event.actions.state_delta[self.output_key]
        except Exception as exc:  # pragma: no cover
            error_message = str(exc)

        if last_payload is None and last_text:
            try:
                last_payload = json.loads(last_text)
            except json.JSONDecodeError:
                pass
        return collected_events, last_payload, error_message

    def _event_text(self, event: Event) -> str | None:
        content = getattr(event, "content", None)
        parts = getattr(content, "parts", None) or []
        text_parts = [
            part.text
            for part in parts
            if getattr(part, "text", None) and not getattr(part, "thought", False)
        ]
        if not text_parts:
            return None
        return "\n".join(text_parts).strip()

    def _score_cards(self, ctx: InvocationContext) -> list[DeterministicCandidateScoreCard]:
        raw_cards = ctx.session.state.get(STATE_SCORE_CARDS, [])
        if not isinstance(raw_cards, list):
            return []
        cards: list[DeterministicCandidateScoreCard] = []
        for item in raw_cards:
            try:
                cards.append(DeterministicCandidateScoreCard.model_validate(item))
            except Exception:
                continue
        return cards

    def _validate_payload(
        self, payload: Any, expected_ids: list[str]
    ) -> CandidateEvaluationNarrativeBatch | None:
        try:
            batch = CandidateEvaluationNarrativeBatch.model_validate(payload)
        except Exception:
            return None

        candidate_ids = [item.candidate_id for item in batch.narratives]
        if len(candidate_ids) != len(expected_ids):
            return None
        if len(candidate_ids) != len(set(candidate_ids)):
            return None
        if set(candidate_ids) != set(expected_ids):
            return None
        return batch

    def _observed_count(self, payload: Any) -> int:
        parsed = self._validate_payload(
            payload,
            [item.get("candidate_id") for item in self._extract_narratives(payload)],
        )
        if parsed is not None:
            return len(parsed.narratives)
        return len(self._extract_narratives(payload))

    def _extract_narratives(self, payload: Any) -> list[dict[str, Any]]:
        if payload is None:
            return []
        if isinstance(payload, dict):
            narratives = payload.get("narratives", [])
            return narratives if isinstance(narratives, list) else []
        if isinstance(payload, list):
            return payload
        return []

    def _metadata_event(
        self,
        ctx: InvocationContext,
        *,
        expected_count: int,
        observed_count: int,
        retry_count: int,
        retry_triggered: bool,
        repair_triggered: bool,
        fallback_used: bool,
    ) -> Event:
        return Event(
            invocation_id=ctx.invocation_id,
            author=self.name,
            branch=ctx.branch,
            actions=EventActions(
                state_delta={
                    STATE_CANDIDATE_EVAL_EXPECTED_COUNT: expected_count,
                    STATE_CANDIDATE_EVAL_OBSERVED_COUNT: observed_count,
                    STATE_CANDIDATE_EVAL_RETRY_COUNT: retry_count,
                    STATE_CANDIDATE_EVAL_RETRY_TRIGGERED: retry_triggered,
                    STATE_CANDIDATE_EVAL_REPAIR_TRIGGERED: repair_triggered,
                    STATE_CANDIDATE_EVAL_FALLBACK_USED: fallback_used,
                }
            ),
        )
