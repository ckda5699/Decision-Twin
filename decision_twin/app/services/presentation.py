from __future__ import annotations

from datetime import datetime, timezone

from decision_twin.app.schemas.decision import (
    BriefingSection,
    DashboardTraceResponse,
    DashboardTraceStage,
    DecisionBriefingResponse,
    StoredDecisionRunResponse,
)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class DecisionPresentationService:
    """Builds human-readable and dashboard-friendly views from stored runs."""

    def build_briefing(self, stored_run: StoredDecisionRunResponse) -> DecisionBriefingResponse:
        if stored_run.output_payload is None:
            raise ValueError("A completed output payload is required to build a briefing.")

        output = stored_run.output_payload
        top_rank = output.ranking[0] if output.ranking else None
        sourcing = output.sourcing_strategy
        shortlist_preview = ", ".join(
            f"{item.candidate_name} ({item.fit_score})" for item in output.ranking[:3]
        )
        executive_brief = (
            f"For {stored_run.run.role_title}, {sourcing.recommendation_label.lower()} is the recommended "
            f"sourcing posture. {output.final_recommendation} The top-ranked candidate is "
            f"{top_rank.candidate_name if top_rank else 'not available'}."
        )

        sections = [
            BriefingSection(
                title="Scenario",
                content=(
                    f"{output.scenario_analysis.summary} Signals show urgency at "
                    f"{round(output.scenario_analysis.signals.urgency * 100)} and continuity need at "
                    f"{round(output.scenario_analysis.signals.continuity_need * 100)}."
                ),
            ),
            BriefingSection(
                title="Sourcing Strategy",
                content=(
                    f"{sourcing.summary} Next step: {sourcing.recommended_next_step} "
                    f"Contingency: {sourcing.contingency_plan}"
                ),
            ),
            BriefingSection(
                title="Shortlist",
                content=(
                    f"{output.explanation_summary} Top shortlist snapshot: {shortlist_preview}."
                ),
            ),
            BriefingSection(
                title="Trade-offs",
                content=" ".join(item.summary for item in output.tradeoffs[:3]) or output.final_recommendation,
            ),
        ]

        return DecisionBriefingResponse(
            run_id=stored_run.run.run_id,
            status=stored_run.run.status,
            generated_at=_utcnow(),
            executive_brief=executive_brief,
            sections=sections,
        )

    def build_dashboard_trace(
        self, stored_run: StoredDecisionRunResponse
    ) -> DashboardTraceResponse:
        trace_events = stored_run.trace_events or (
            stored_run.output_payload.trace_events if stored_run.output_payload else []
        )
        stage_summaries = [
            DashboardTraceStage(
                stage=event.stage,
                status=str(event.payload.get("_stage_health", "unknown")),
                timestamp=event.timestamp,
                highlights=self._build_highlights(event.stage, event.payload),
                payload=event.payload,
            )
            for event in trace_events
        ]

        return DashboardTraceResponse(
            run_id=stored_run.run.run_id,
            status=stored_run.run.status,
            generated_at=_utcnow(),
            stage_summaries=stage_summaries,
            ranking_snapshot=(
                stored_run.output_payload.ranking[:5] if stored_run.output_payload else []
            ),
            sourcing_strategy=(
                stored_run.output_payload.sourcing_strategy
                if stored_run.output_payload
                else None
            ),
            trace_events=trace_events,
        )

    def _build_highlights(self, stage: str, payload: dict[str, object]) -> list[str]:
        if stage == "scenario_analysis":
            signals = payload.get("signals", {})
            if isinstance(signals, dict):
                return [
                    f"urgency={signals.get('urgency')}",
                    f"continuity_need={signals.get('continuity_need')}",
                    f"speed_priority={signals.get('speed_priority')}",
                ]
        if stage == "sourcing_strategy":
            return [
                f"recommended={payload.get('recommended_strategy')}",
                f"label={payload.get('recommendation_label')}",
            ]
        if stage == "candidate_evaluation":
            return [
                f"expected={payload.get('_expected_candidate_count')}",
                f"actual={payload.get('_actual_narrative_count')}",
                f"retry_count={payload.get('_retry_count')}",
                f"resolution={payload.get('_resolution')}",
            ]
        if stage == "decision":
            return [
                f"recommended_candidate={payload.get('recommended_candidate_id')}",
                f"shortlist_size={len(payload.get('shortlist_candidate_ids', [])) if isinstance(payload.get('shortlist_candidate_ids'), list) else 0}",
                f"resolution={payload.get('_resolution')}",
            ]
        return [f"status={payload.get('_stage_health', 'unknown')}"]
