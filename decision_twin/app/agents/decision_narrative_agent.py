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
    STATE_CANDIDATE_NARRATIVES,
    STATE_DECISION_FALLBACK_USED,
    STATE_DECISION_NARRATIVE,
    STATE_DECISION_NARRATIVE_PARTIAL,
    STATE_DECISION_REPAIR_TRIGGERED,
    STATE_DECISION_RETRY_COUNT,
    STATE_RUN_REQUEST,
    STATE_SCORE_CARDS,
    STATE_SOURCING_STRATEGY,
)
from decision_twin.app.schemas.decision import (
    CandidateEvaluationNarrativeBatch,
    DecisionNarrativeOutput,
    DecisionRunRequest,
    DeterministicCandidateScoreCard,
    SourcingStrategyOutput,
)
from decision_twin.app.services.scoring import CandidateScoringService


class RepairableDecisionNarrativeAgent(BaseAgent):
    """Runs the decision narrative stage with repair and deterministic fallback."""

    delegate_agent: BaseAgent
    repair_agent: BaseAgent
    scoring_service: CandidateScoringService
    default_shortlist_size: int = 5
    output_key: str = STATE_DECISION_NARRATIVE

    def model_post_init(self, __context: Any) -> None:
        self.delegate_agent.parent_agent = self
        self.repair_agent.parent_agent = self

    @override
    async def _run_async_impl(
        self, ctx: InvocationContext
    ) -> AsyncGenerator[Event, None]:
        request = self._request(ctx)
        score_cards = self._score_cards(ctx)
        sourcing_strategy = self._sourcing_strategy(ctx)
        evaluations, ranking = self._evaluation_context(ctx, score_cards)
        shortlist_size = (
            request.constraints.shortlist_size
            if request.constraints
            else self.default_shortlist_size
        )
        ranking_ids = [item.candidate_id for item in ranking]

        ctx.session.state[STATE_DECISION_RETRY_COUNT] = 0
        ctx.session.state[STATE_DECISION_REPAIR_TRIGGERED] = False
        ctx.session.state[STATE_DECISION_FALLBACK_USED] = False

        primary_events, primary_payload, primary_error = await self._run_child_agent(
            ctx, self.delegate_agent
        )
        for event in primary_events:
            yield event
        parsed_primary = self._validate_payload(
            primary_payload,
            ranking_ids=ranking_ids,
            expected_shortlist_size=min(shortlist_size, len(ranking_ids)),
        )
        if parsed_primary is not None:
            yield self._metadata_event(
                ctx,
                retry_count=0,
                repair_triggered=False,
                fallback_used=False,
            )
            return

        ctx.session.state[STATE_DECISION_RETRY_COUNT] = 1
        ctx.session.state[STATE_DECISION_REPAIR_TRIGGERED] = True
        ctx.session.state[STATE_DECISION_NARRATIVE_PARTIAL] = (
            primary_payload if isinstance(primary_payload, dict) else {}
        )

        repair_events, repair_payload, repair_error = await self._run_child_agent(
            ctx, self.repair_agent
        )
        for event in repair_events:
            yield event
        parsed_repair = self._validate_payload(
            repair_payload,
            ranking_ids=ranking_ids,
            expected_shortlist_size=min(shortlist_size, len(ranking_ids)),
        )
        if parsed_repair is not None:
            yield self._metadata_event(
                ctx,
                retry_count=1,
                repair_triggered=True,
                fallback_used=False,
            )
            return

        fallback = self.scoring_service.build_fallback_decision_narrative(
            request=request,
            evaluations=evaluations,
            ranking=ranking,
            sourcing_strategy=sourcing_strategy,
            shortlist_size=shortlist_size,
        )
        ctx.session.state[STATE_DECISION_FALLBACK_USED] = True
        yield Event(
            invocation_id=ctx.invocation_id,
            author=self.name,
            branch=ctx.branch,
            actions=EventActions(
                state_delta={
                    self.output_key: fallback.model_dump(mode="json"),
                    STATE_DECISION_NARRATIVE_PARTIAL: (
                        repair_payload
                        if isinstance(repair_payload, dict)
                        else (primary_payload if isinstance(primary_payload, dict) else {})
                    ),
                    STATE_DECISION_RETRY_COUNT: 1,
                    STATE_DECISION_REPAIR_TRIGGERED: True,
                    STATE_DECISION_FALLBACK_USED: True,
                    "decision_recovery_errors": [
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

    def _request(self, ctx: InvocationContext) -> DecisionRunRequest:
        return DecisionRunRequest.model_validate(ctx.session.state.get(STATE_RUN_REQUEST, {}))

    def _score_cards(self, ctx: InvocationContext) -> list[DeterministicCandidateScoreCard]:
        raw_cards = ctx.session.state.get(STATE_SCORE_CARDS, [])
        cards: list[DeterministicCandidateScoreCard] = []
        if not isinstance(raw_cards, list):
            return cards
        for item in raw_cards:
            try:
                cards.append(DeterministicCandidateScoreCard.model_validate(item))
            except Exception:
                continue
        return cards

    def _sourcing_strategy(self, ctx: InvocationContext) -> SourcingStrategyOutput:
        return SourcingStrategyOutput.model_validate(ctx.session.state.get(STATE_SOURCING_STRATEGY, {}))

    def _evaluation_context(
        self,
        ctx: InvocationContext,
        score_cards: list[DeterministicCandidateScoreCard],
    ):
        raw_narratives = ctx.session.state.get(STATE_CANDIDATE_NARRATIVES, {"narratives": []})
        try:
            narratives = CandidateEvaluationNarrativeBatch.model_validate(raw_narratives).narratives
        except Exception:
            narratives = self.scoring_service.build_fallback_candidate_narratives(
                score_cards=score_cards
            ).narratives
        evaluations = self.scoring_service.merge_candidate_evaluations(
            score_cards=score_cards,
            narratives=narratives,
        )
        ranking = self.scoring_service.build_ranking(
            evaluations=evaluations,
            ranking_rationales={},
        )
        return evaluations, ranking

    def _validate_payload(
        self,
        payload: Any,
        *,
        ranking_ids: list[str],
        expected_shortlist_size: int,
    ) -> DecisionNarrativeOutput | None:
        try:
            parsed = DecisionNarrativeOutput.model_validate(payload)
        except Exception:
            return None

        if parsed.recommended_candidate_id not in ranking_ids:
            return None
        if len(parsed.shortlist_candidate_ids) < max(1, expected_shortlist_size):
            return None
        rationale_ids = {item.candidate_id for item in parsed.ranking_rationale}
        if set(ranking_ids) - rationale_ids:
            return None
        return parsed

    def _metadata_event(
        self,
        ctx: InvocationContext,
        *,
        retry_count: int,
        repair_triggered: bool,
        fallback_used: bool,
    ) -> Event:
        return Event(
            invocation_id=ctx.invocation_id,
            author=self.name,
            branch=ctx.branch,
            actions=EventActions(
                state_delta={
                    STATE_DECISION_RETRY_COUNT: retry_count,
                    STATE_DECISION_REPAIR_TRIGGERED: repair_triggered,
                    STATE_DECISION_FALLBACK_USED: fallback_used,
                }
            ),
        )
