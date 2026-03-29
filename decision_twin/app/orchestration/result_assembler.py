from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Mapping, Sequence

from decision_twin.app.agents.instructions import (
    STATE_ADAPTED_ROLE,
    STATE_CANDIDATE_EVAL_EXPECTED_COUNT,
    STATE_CANDIDATE_EVAL_FALLBACK_USED,
    STATE_CANDIDATE_EVAL_OBSERVED_COUNT,
    STATE_CANDIDATE_EVAL_REPAIR_TRIGGERED,
    STATE_CANDIDATE_EVAL_RETRY_COUNT,
    STATE_CANDIDATE_EVAL_RETRY_TRIGGERED,
    STATE_CANDIDATE_NARRATIVES,
    STATE_DECISION_NARRATIVE,
    STATE_DECISION_FALLBACK_USED,
    STATE_DECISION_REPAIR_TRIGGERED,
    STATE_DECISION_RETRY_COUNT,
    STATE_SCENARIO_ANALYSIS,
    STATE_SCORE_CARDS,
    STATE_SOURCING_STRATEGY,
)
from decision_twin.app.core.config import Settings
from decision_twin.app.core.errors import WorkflowExecutionError
from decision_twin.app.schemas.decision import (
    AdaptedRoleOutput,
    CandidateEvaluationNarrative,
    CandidateEvaluationNarrativeBatch,
    DecisionNarrativeOutput,
    DecisionRunRequest,
    DecisionRunResponse,
    RunStatus,
    ScenarioAnalysisOutput,
    SourcingStrategyOutput,
    TraceEvent,
    TraceMetadata,
)
from decision_twin.app.services.scoring import CandidateScoringService
from decision_twin.app.services.sourcing import SourcingStrategyService

AGENT_ORDER = [
    "scenario_agent",
    "jd_adaptation_agent",
    "deterministic_scoring_agent",
    "sourcing_strategy_agent",
    "candidate_evaluation_agent",
    "decision_agent",
]


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class DecisionResultAssembler:
    """Builds the final Decision Twin response from ADK session state."""

    def __init__(
        self,
        *,
        settings: Settings,
        scoring_service: CandidateScoringService,
        sourcing_service: SourcingStrategyService,
    ) -> None:
        self._settings = settings
        self._scoring_service = scoring_service
        self._sourcing_service = sourcing_service

    def build_response(
        self,
        *,
        run_id: str,
        request: DecisionRunRequest,
        session_state: Mapping[str, Any],
        session_events: Sequence[Any],
        started_at: datetime | None = None,
        completed_at: datetime | None = None,
    ) -> DecisionRunResponse:
        working_state = dict(session_state)
        try:
            scenario_analysis = ScenarioAnalysisOutput.model_validate(
                working_state[STATE_SCENARIO_ANALYSIS]
            )
            adapted_role_raw = AdaptedRoleOutput.model_validate(working_state[STATE_ADAPTED_ROLE])
            adapted_role = self._scoring_service.normalize_adapted_role(
                adapted_role=adapted_role_raw,
                role_summary=request.role.base_role_summary,
                fallback_competencies=(
                    request.role.must_have_competencies
                    + request.role.nice_to_have_competencies
                    + list(request.role.base_competency_weights.keys())
                ),
            )
            working_state[STATE_SCENARIO_ANALYSIS] = scenario_analysis.model_dump(mode="json")
            working_state[STATE_ADAPTED_ROLE] = adapted_role.model_dump(mode="json")
            score_cards = self._scoring_service.build_score_cards(
                candidates=request.candidates,
                adapted_role=adapted_role,
                scenario_analysis=scenario_analysis,
                constraints=request.constraints,
            )
            working_state[STATE_SCORE_CARDS] = [
                item.model_dump(mode="json") for item in score_cards
            ]
            computed_sourcing_strategy = self._sourcing_service.recommend(
                candidates=request.candidates,
                score_cards=score_cards,
                scenario_analysis=scenario_analysis,
                constraints=request.constraints,
                team_context=request.team_context,
            )
            sourcing_strategy = SourcingStrategyOutput.model_validate(
                working_state.get(
                    STATE_SOURCING_STRATEGY,
                    computed_sourcing_strategy.model_dump(mode="json"),
                )
            )
            working_state[STATE_SOURCING_STRATEGY] = sourcing_strategy.model_dump(mode="json")
        except Exception as exc:
            raise WorkflowExecutionError(
                f"Workflow output could not be validated: {exc}"
            ) from exc

        candidate_narratives = self._resolved_candidate_narratives(
            session_state=working_state,
            score_cards=score_cards,
        )
        evaluations = self._scoring_service.merge_candidate_evaluations(
            score_cards=score_cards,
            narratives=candidate_narratives,
        )
        shortlist_size = (
            request.constraints.shortlist_size
            if request.constraints
            else self._settings.default_shortlist_size
        )
        provisional_ranking = self._scoring_service.build_ranking(
            evaluations=evaluations,
            ranking_rationales={},
        )
        decision_narrative = self._resolved_decision_narrative(
            session_state=working_state,
            request=request,
            evaluations=evaluations,
            ranking=provisional_ranking,
            sourcing_strategy=sourcing_strategy,
            shortlist_size=shortlist_size,
        )
        rationale_map = {
            item.candidate_id: item.rationale for item in decision_narrative.ranking_rationale
        }
        ranking = self._scoring_service.build_ranking(
            evaluations=evaluations,
            ranking_rationales=rationale_map,
        )
        shortlisted_candidate_ids = (
            decision_narrative.shortlist_candidate_ids
            if decision_narrative.shortlist_candidate_ids
            else [item.candidate_id for item in ranking[:shortlist_size]]
        )

        run_started_at = started_at or self._infer_started_at(session_events)
        run_completed_at = completed_at or self._infer_completed_at(session_events)
        trace_events = self.build_trace_events(
            session_state=working_state,
            session_events=session_events,
        )
        trace_metadata = TraceMetadata(
            workflow_version=self._settings.workflow_version,
            model=self._settings.openrouter_model,
            persistence_backend=self._settings.persistence_backend,
            agent_order=AGENT_ORDER,
            run_started_at=run_started_at,
            run_completed_at=run_completed_at,
            event_count=len(session_events),
        )

        return DecisionRunResponse(
            run_id=run_id,
            status=RunStatus.completed,
            scenario_analysis=scenario_analysis,
            adapted_role=adapted_role,
            sourcing_strategy=sourcing_strategy,
            candidate_evaluations=evaluations,
            ranking=ranking,
            tradeoffs=decision_narrative.tradeoffs,
            final_recommendation=decision_narrative.final_recommendation,
            explanation_summary=decision_narrative.explanation_summary,
            shortlisted_candidate_ids=shortlisted_candidate_ids,
            trace_events=trace_events,
            trace_metadata=trace_metadata,
        )

    def build_trace_events(
        self,
        *,
        session_state: Mapping[str, Any],
        session_events: Sequence[Any],
    ) -> list[TraceEvent]:
        timestamps = self._stage_timestamps(session_events)
        scenario_payload = dict(session_state.get(STATE_SCENARIO_ANALYSIS, {}))
        adapted_role_payload = dict(session_state.get(STATE_ADAPTED_ROLE, {}))
        score_cards = session_state.get(STATE_SCORE_CARDS, [])
        if not isinstance(score_cards, list):
            score_cards = []
        sourcing_strategy_payload = session_state.get(STATE_SOURCING_STRATEGY, {})
        if not isinstance(sourcing_strategy_payload, dict):
            sourcing_strategy_payload = {}
        candidate_narratives_payload = session_state.get(
            STATE_CANDIDATE_NARRATIVES, {"narratives": []}
        )
        if isinstance(candidate_narratives_payload, list):
            candidate_narratives_payload = {"narratives": candidate_narratives_payload}
        candidate_narratives = candidate_narratives_payload.get("narratives", [])
        if not isinstance(candidate_narratives, list):
            candidate_narratives = []
        decision_payload = dict(session_state.get(STATE_DECISION_NARRATIVE, {}))

        expected_candidate_count = len(score_cards)
        narrative_count = len(candidate_narratives)
        retry_count = int(session_state.get(STATE_CANDIDATE_EVAL_RETRY_COUNT, 0) or 0)
        retry_triggered = bool(session_state.get(STATE_CANDIDATE_EVAL_RETRY_TRIGGERED, False))
        repair_triggered = bool(session_state.get(STATE_CANDIDATE_EVAL_REPAIR_TRIGGERED, False))
        fallback_used = bool(session_state.get(STATE_CANDIDATE_EVAL_FALLBACK_USED, False))
        observed_count = int(
            session_state.get(STATE_CANDIDATE_EVAL_OBSERVED_COUNT, narrative_count)
            or narrative_count
        )
        expected_from_state = int(
            session_state.get(STATE_CANDIDATE_EVAL_EXPECTED_COUNT, expected_candidate_count)
            or expected_candidate_count
        )
        decision_retry_count = int(session_state.get(STATE_DECISION_RETRY_COUNT, 0) or 0)
        decision_repair_triggered = bool(
            session_state.get(STATE_DECISION_REPAIR_TRIGGERED, False)
        )
        decision_fallback_used = bool(session_state.get(STATE_DECISION_FALLBACK_USED, False))

        scenario_payload["_stage_health"] = (
            "healthy" if scenario_payload.get("signals") else "degraded"
        )
        adapted_role_payload["_stage_health"] = (
            "healthy" if adapted_role_payload.get("adapted_role_summary") else "degraded"
        )
        scoring_payload = {
            "_stage_health": "healthy" if expected_candidate_count > 0 else "degraded",
            "_expected_candidate_count": expected_candidate_count,
            "_actual_score_card_count": expected_candidate_count,
            "score_cards": score_cards,
        }
        sourcing_strategy_payload["_stage_health"] = (
            "healthy"
            if sourcing_strategy_payload.get("recommended_strategy")
            else "degraded"
        )
        candidate_payload = dict(candidate_narratives_payload)
        candidate_payload["_expected_candidate_count"] = expected_from_state
        candidate_payload["_actual_narrative_count"] = narrative_count
        candidate_payload["_observed_narrative_count"] = observed_count
        candidate_payload["_retry_count"] = retry_count
        candidate_payload["_rerun_triggered"] = retry_triggered
        candidate_payload["_repair_triggered"] = repair_triggered
        candidate_payload["_fallback_used"] = fallback_used
        candidate_payload["_resolution"] = (
            "fallback" if fallback_used else "repair" if repair_triggered else "llm"
        )
        candidate_payload["_stage_health"] = (
            "healthy"
            if expected_from_state > 0 and narrative_count == expected_from_state
            else "degraded"
        )
        if narrative_count != expected_from_state:
            candidate_payload["_health_note"] = (
                "Narrative generation was partial or empty. Final evaluations were "
                "backfilled from deterministic scoring defaults."
            )
        decision_payload["_retry_count"] = decision_retry_count
        decision_payload["_repair_triggered"] = decision_repair_triggered
        decision_payload["_fallback_used"] = decision_fallback_used
        decision_payload["_resolution"] = (
            "fallback"
            if decision_fallback_used
            else "repair"
            if decision_repair_triggered
            else "llm"
        )
        decision_payload["_stage_health"] = (
            "healthy" if decision_payload.get("recommended_candidate_id") else "degraded"
        )
        if decision_fallback_used:
            decision_payload["_health_note"] = (
                "Decision contract was recovered with a deterministic fallback narrative."
            )

        return [
            TraceEvent(
                stage="scenario_analysis",
                event_type="stage_output",
                timestamp=timestamps.get("scenario_agent", _utcnow()),
                payload=scenario_payload,
            ),
            TraceEvent(
                stage="jd_adaptation",
                event_type="stage_output",
                timestamp=timestamps.get("jd_adaptation_agent", _utcnow()),
                payload=adapted_role_payload,
            ),
            TraceEvent(
                stage="deterministic_scoring",
                event_type="stage_output",
                timestamp=timestamps.get("deterministic_scoring_agent", _utcnow()),
                payload=scoring_payload,
            ),
            TraceEvent(
                stage="sourcing_strategy",
                event_type="stage_output",
                timestamp=timestamps.get("sourcing_strategy_agent", _utcnow()),
                payload=sourcing_strategy_payload,
            ),
            TraceEvent(
                stage="candidate_evaluation",
                event_type="stage_output",
                timestamp=timestamps.get("candidate_evaluation_agent", _utcnow()),
                payload=candidate_payload,
            ),
            TraceEvent(
                stage="decision",
                event_type="stage_output",
                timestamp=timestamps.get("decision_agent", _utcnow()),
                payload=decision_payload,
            ),
        ]

    def _resolved_candidate_narratives(
        self,
        *,
        session_state: dict[str, Any],
        score_cards: list[Any],
    ) -> list[CandidateEvaluationNarrative]:
        expected_ids = [item.candidate_id for item in score_cards]
        raw_payload = session_state.get(STATE_CANDIDATE_NARRATIVES, {"narratives": []})
        try:
            batch = CandidateEvaluationNarrativeBatch.model_validate(raw_payload)
            candidate_ids = [item.candidate_id for item in batch.narratives]
            if (
                len(candidate_ids) == len(expected_ids)
                and len(candidate_ids) == len(set(candidate_ids))
                and set(candidate_ids) == set(expected_ids)
            ):
                return batch.narratives
        except Exception:
            pass

        fallback = self._scoring_service.build_fallback_candidate_narratives(
            score_cards=score_cards
        )
        session_state[STATE_CANDIDATE_NARRATIVES] = fallback.model_dump(mode="json")
        session_state[STATE_CANDIDATE_EVAL_REPAIR_TRIGGERED] = bool(
            session_state.get(STATE_CANDIDATE_EVAL_REPAIR_TRIGGERED, False)
        )
        session_state[STATE_CANDIDATE_EVAL_FALLBACK_USED] = True
        session_state[STATE_CANDIDATE_EVAL_OBSERVED_COUNT] = len(fallback.narratives)
        session_state[STATE_CANDIDATE_EVAL_EXPECTED_COUNT] = len(expected_ids)
        return fallback.narratives

    def _resolved_decision_narrative(
        self,
        *,
        session_state: dict[str, Any],
        request: DecisionRunRequest,
        evaluations: list[Any],
        ranking: list[Any],
        sourcing_strategy: SourcingStrategyOutput,
        shortlist_size: int,
    ) -> DecisionNarrativeOutput:
        raw_payload = session_state.get(STATE_DECISION_NARRATIVE, {})
        try:
            return DecisionNarrativeOutput.model_validate(raw_payload)
        except Exception:
            fallback = self._scoring_service.build_fallback_decision_narrative(
                request=request,
                evaluations=evaluations,
                ranking=ranking,
                sourcing_strategy=sourcing_strategy,
                shortlist_size=shortlist_size,
            )
            session_state[STATE_DECISION_NARRATIVE] = fallback.model_dump(mode="json")
            session_state[STATE_DECISION_FALLBACK_USED] = True
            return fallback

    def _stage_timestamps(self, session_events: Sequence[Any]) -> dict[str, datetime]:
        timestamps: dict[str, datetime] = {}
        for event in session_events:
            author = getattr(event, "author", None)
            if author == "user" or author in timestamps:
                continue
            timestamps[author] = datetime.fromtimestamp(event.timestamp, tz=timezone.utc)
        return timestamps

    def _infer_started_at(self, session_events: Sequence[Any]) -> datetime:
        timestamps = [getattr(event, "timestamp", None) for event in session_events]
        valid = [value for value in timestamps if isinstance(value, (float, int))]
        if not valid:
            return _utcnow()
        return datetime.fromtimestamp(min(valid), tz=timezone.utc)

    def _infer_completed_at(self, session_events: Sequence[Any]) -> datetime:
        timestamps = [getattr(event, "timestamp", None) for event in session_events]
        valid = [value for value in timestamps if isinstance(value, (float, int))]
        if not valid:
            return _utcnow()
        return datetime.fromtimestamp(max(valid), tz=timezone.utc)
