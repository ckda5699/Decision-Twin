from __future__ import annotations

from collections.abc import Iterable

from decision_twin.app.schemas.decision import (
    CandidateProfileInput,
    DecisionConstraints,
    DeterministicCandidateScoreCard,
    ScenarioAnalysisOutput,
    SourcingOptionAssessment,
    SourcingStrategyChannel,
    SourcingStrategyOutput,
    TeamContextInput,
)


def _clamp(value: float, minimum: float = 0.0, maximum: float = 100.0) -> float:
    return max(minimum, min(maximum, round(float(value), 2)))


def _average(values: Iterable[float]) -> float:
    items = list(values)
    if not items:
        return 0.0
    return sum(items) / len(items)


class SourcingStrategyService:
    """Builds a deterministic sourcing-strategy recommendation across source channels."""

    def recommend(
        self,
        *,
        candidates: list[CandidateProfileInput],
        score_cards: list[DeterministicCandidateScoreCard],
        scenario_analysis: ScenarioAnalysisOutput,
        constraints: DecisionConstraints | None,
        team_context: TeamContextInput | None,
    ) -> SourcingStrategyOutput:
        cards_by_source = {
            SourcingStrategyChannel.internal: [
                card for card in score_cards if card.source.value == "internal"
            ],
            SourcingStrategyChannel.external: [
                card for card in score_cards if card.source.value == "external"
            ],
        }

        assessments = [
            self._build_assessment(
                channel=SourcingStrategyChannel.internal,
                cards=cards_by_source[SourcingStrategyChannel.internal],
                scenario_analysis=scenario_analysis,
                constraints=constraints,
                team_context=team_context,
            ),
            self._build_assessment(
                channel=SourcingStrategyChannel.external,
                cards=cards_by_source[SourcingStrategyChannel.external],
                scenario_analysis=scenario_analysis,
                constraints=constraints,
                team_context=team_context,
            ),
            self._build_blended_assessment(
                internal_cards=cards_by_source[SourcingStrategyChannel.internal],
                external_cards=cards_by_source[SourcingStrategyChannel.external],
                scenario_analysis=scenario_analysis,
                constraints=constraints,
                team_context=team_context,
            ),
        ]

        recommended_channel = self._select_recommended_channel(
            assessments=assessments,
            constraints=constraints,
        )
        recommended = next(
            item for item in assessments if item.channel == recommended_channel
        )
        summary = self._build_summary(recommended, assessments)
        rationale = self._build_rationale(recommended, scenario_analysis)
        next_step, contingency = self._build_execution_guidance(
            recommended_channel, constraints
        )

        return SourcingStrategyOutput(
            recommended_strategy=recommended_channel,
            recommendation_label=self._recommendation_label(recommended_channel),
            summary=summary,
            recommendation_rationale=rationale,
            recommended_next_step=next_step,
            contingency_plan=contingency,
            option_scorecards=assessments,
            trigger_conditions=self._trigger_conditions(
                scenario_analysis=scenario_analysis,
                constraints=constraints,
                candidates=candidates,
            ),
        )

    def _build_assessment(
        self,
        *,
        channel: SourcingStrategyChannel,
        cards: list[DeterministicCandidateScoreCard],
        scenario_analysis: ScenarioAnalysisOutput,
        constraints: DecisionConstraints | None,
        team_context: TeamContextInput | None,
    ) -> SourcingOptionAssessment:
        if not cards:
            return SourcingOptionAssessment(
                channel=channel,
                speed_score=12.0,
                cost_score=18.0,
                risk_score=10.0,
                pipeline_strength=0.0,
                overall_score=10.0,
                candidate_count=0,
                avg_top_fit_score=0.0,
                top_candidate_ids=[],
                rationale=(
                    f"{self._recommendation_label(channel)} is not currently supported by a viable candidate pipeline."
                ),
                watchouts=["No viable candidates currently exist in this source channel."],
            )
        pipeline_strength = self._pipeline_strength(cards)
        speed_score = self._speed_score(
            channel=channel,
            pipeline_strength=pipeline_strength,
            scenario_analysis=scenario_analysis,
            constraints=constraints,
        )
        cost_score = self._cost_score(
            channel=channel,
            pipeline_strength=pipeline_strength,
            constraints=constraints,
        )
        risk_score = self._risk_score(
            channel=channel,
            pipeline_strength=pipeline_strength,
            scenario_analysis=scenario_analysis,
            team_context=team_context,
        )
        overall_score = self._overall_score(
            speed_score=speed_score,
            cost_score=cost_score,
            risk_score=risk_score,
            pipeline_strength=pipeline_strength,
            scenario_analysis=scenario_analysis,
        )
        return SourcingOptionAssessment(
            channel=channel,
            speed_score=speed_score,
            cost_score=cost_score,
            risk_score=risk_score,
            pipeline_strength=pipeline_strength,
            overall_score=overall_score,
            candidate_count=len(cards),
            avg_top_fit_score=self._avg_top_fit(cards),
            top_candidate_ids=[card.candidate_id for card in cards[:3]],
            rationale=self._assessment_rationale(
                channel=channel,
                speed_score=speed_score,
                cost_score=cost_score,
                risk_score=risk_score,
                pipeline_strength=pipeline_strength,
            ),
            watchouts=self._assessment_watchouts(
                channel=channel,
                cards=cards,
                pipeline_strength=pipeline_strength,
                scenario_analysis=scenario_analysis,
            ),
        )

    def _build_blended_assessment(
        self,
        *,
        internal_cards: list[DeterministicCandidateScoreCard],
        external_cards: list[DeterministicCandidateScoreCard],
        scenario_analysis: ScenarioAnalysisOutput,
        constraints: DecisionConstraints | None,
        team_context: TeamContextInput | None,
    ) -> SourcingOptionAssessment:
        top_internal = internal_cards[:2]
        top_external = external_cards[:2]
        blended_cards = sorted(
            top_internal + top_external,
            key=lambda item: item.fit_score,
            reverse=True,
        )
        assessment = self._build_assessment(
            channel=SourcingStrategyChannel.blended,
            cards=blended_cards,
            scenario_analysis=scenario_analysis,
            constraints=constraints,
            team_context=team_context,
        )
        watchouts = list(assessment.watchouts)
        if not top_internal or not top_external:
            watchouts.append(
                "A true blended strategy is weaker here because one side of the pipeline is shallow."
            )
        assessment.watchouts = watchouts[:3]
        return assessment

    def _pipeline_strength(self, cards: list[DeterministicCandidateScoreCard]) -> float:
        if not cards:
            return 0.0
        top_cards = cards[: min(3, len(cards))]
        avg_fit = _average(card.fit_score for card in top_cards)
        avg_readiness = _average(
            card.score_breakdown.scenario_readiness for card in top_cards
        )
        avg_evidence = _average(
            card.score_breakdown.evidence_quality for card in top_cards
        )
        depth_bonus = min(22.0, len(cards) * 5.5)
        return _clamp((avg_fit * 0.46) + (avg_readiness * 0.22) + (avg_evidence * 0.16) + depth_bonus)

    def _speed_score(
        self,
        *,
        channel: SourcingStrategyChannel,
        pipeline_strength: float,
        scenario_analysis: ScenarioAnalysisOutput,
        constraints: DecisionConstraints | None,
    ) -> float:
        speed_pressure = (
            scenario_analysis.signals.urgency + scenario_analysis.signals.speed_priority
        ) / 2.0
        target_start_days = constraints.target_start_days if constraints else None
        timing_adjustment = 0.0
        if target_start_days is not None and target_start_days <= 75:
            timing_adjustment = 8.0

        base_by_channel = {
            SourcingStrategyChannel.internal: 80.0,
            SourcingStrategyChannel.external: 57.0,
            SourcingStrategyChannel.blended: 68.0,
        }
        pressure_adjustment = {
            SourcingStrategyChannel.internal: 10.0,
            SourcingStrategyChannel.external: -4.0,
            SourcingStrategyChannel.blended: 4.0,
        }
        timing_modifier = {
            SourcingStrategyChannel.internal: timing_adjustment,
            SourcingStrategyChannel.external: -timing_adjustment,
            SourcingStrategyChannel.blended: timing_adjustment / 3.0,
        }
        return _clamp(
            base_by_channel[channel]
            + ((pipeline_strength - 50.0) * 0.28)
            + (speed_pressure * pressure_adjustment[channel])
            + timing_modifier[channel]
        )

    def _cost_score(
        self,
        *,
        channel: SourcingStrategyChannel,
        pipeline_strength: float,
        constraints: DecisionConstraints | None,
    ) -> float:
        shortlist_size = constraints.shortlist_size if constraints else 5
        depth_penalty = 0.0 if pipeline_strength >= 55 else (55 - pipeline_strength) * 0.35
        shortlist_penalty = max(0, shortlist_size - 3) * 2.0
        base_by_channel = {
            SourcingStrategyChannel.internal: 84.0,
            SourcingStrategyChannel.external: 44.0,
            SourcingStrategyChannel.blended: 62.0,
        }
        return _clamp(
            base_by_channel[channel]
            + ((pipeline_strength - 50.0) * 0.12)
            - depth_penalty
            - shortlist_penalty
        )

    def _risk_score(
        self,
        *,
        channel: SourcingStrategyChannel,
        pipeline_strength: float,
        scenario_analysis: ScenarioAnalysisOutput,
        team_context: TeamContextInput | None,
    ) -> float:
        signals = scenario_analysis.signals
        continuity_pressure = (signals.continuity_need + signals.operational_risk) / 2.0
        transformation_pressure = signals.transformation_pressure
        governance_gap = 0.0
        if team_context and team_context.leadership_gaps:
            governance_gap = min(8.0, len(team_context.leadership_gaps) * 1.5)

        base_by_channel = {
            SourcingStrategyChannel.internal: 77.0,
            SourcingStrategyChannel.external: 53.0,
            SourcingStrategyChannel.blended: 68.0,
        }
        continuity_adjustment = {
            SourcingStrategyChannel.internal: 14.0,
            SourcingStrategyChannel.external: -8.0,
            SourcingStrategyChannel.blended: 5.0,
        }
        transformation_adjustment = {
            SourcingStrategyChannel.internal: -4.0,
            SourcingStrategyChannel.external: 8.0,
            SourcingStrategyChannel.blended: 5.0,
        }
        score = (
            base_by_channel[channel]
            + ((pipeline_strength - 50.0) * 0.18)
            + (continuity_pressure * continuity_adjustment[channel])
            + (transformation_pressure * transformation_adjustment[channel])
            + governance_gap
        )
        return _clamp(score)

    def _overall_score(
        self,
        *,
        speed_score: float,
        cost_score: float,
        risk_score: float,
        pipeline_strength: float,
        scenario_analysis: ScenarioAnalysisOutput,
    ) -> float:
        signals = scenario_analysis.signals
        raw_weights = {
            "speed": 0.23 + (signals.urgency * 0.08) + (signals.speed_priority * 0.08),
            "cost": 0.14,
            "risk": 0.25 + (signals.continuity_need * 0.10) + (signals.operational_risk * 0.05),
            "pipeline": 0.38 + (signals.transformation_pressure * 0.08),
        }
        total = sum(raw_weights.values())
        normalized = {key: value / total for key, value in raw_weights.items()}
        return _clamp(
            (speed_score * normalized["speed"])
            + (cost_score * normalized["cost"])
            + (risk_score * normalized["risk"])
            + (pipeline_strength * normalized["pipeline"])
        )

    def _select_recommended_channel(
        self,
        *,
        assessments: list[SourcingOptionAssessment],
        constraints: DecisionConstraints | None,
    ) -> SourcingStrategyChannel:
        ranked = sorted(assessments, key=lambda item: item.overall_score, reverse=True)
        top = ranked[0]
        internal = next(
            (item for item in ranked if item.channel == SourcingStrategyChannel.internal),
            None,
        )
        external = next(
            (item for item in ranked if item.channel == SourcingStrategyChannel.external),
            None,
        )
        blended = next(
            (item for item in ranked if item.channel == SourcingStrategyChannel.blended),
            None,
        )
        if (
            blended is not None
            and internal is not None
            and external is not None
            and (internal.candidate_count == 0 or external.candidate_count == 0)
            and top.channel == SourcingStrategyChannel.blended
        ):
            fallback = external if external.candidate_count > 0 else internal
            return fallback.channel if fallback is not None else top.channel
        if constraints and constraints.prioritize_internal_candidates:
            if internal and (top.overall_score - internal.overall_score) <= 2.5:
                return SourcingStrategyChannel.internal
        if (
            len(ranked) >= 3
            and internal is not None
            and external is not None
            and blended is not None
            and internal.candidate_count > 0
            and external.candidate_count > 0
            and ranked[0].overall_score - ranked[1].overall_score <= 1.5
            and ranked[0].channel != SourcingStrategyChannel.blended
        ):
            if blended.overall_score >= ranked[1].overall_score - 1.0:
                return SourcingStrategyChannel.blended
        return top.channel

    def _avg_top_fit(self, cards: list[DeterministicCandidateScoreCard]) -> float:
        if not cards:
            return 0.0
        return _clamp(_average(card.fit_score for card in cards[: min(3, len(cards))]))

    def _assessment_rationale(
        self,
        *,
        channel: SourcingStrategyChannel,
        speed_score: float,
        cost_score: float,
        risk_score: float,
        pipeline_strength: float,
    ) -> str:
        return (
            f"{self._recommendation_label(channel)} scores "
            f"{round(speed_score)} on speed, {round(cost_score)} on cost efficiency, "
            f"{round(risk_score)} on risk control, and {round(pipeline_strength)} on pipeline strength."
        )

    def _assessment_watchouts(
        self,
        *,
        channel: SourcingStrategyChannel,
        cards: list[DeterministicCandidateScoreCard],
        pipeline_strength: float,
        scenario_analysis: ScenarioAnalysisOutput,
    ) -> list[str]:
        watchouts: list[str] = []
        if len(cards) < 2:
            watchouts.append("Pipeline depth is thin for this source channel.")
        if channel == SourcingStrategyChannel.external and scenario_analysis.signals.continuity_need >= 0.7:
            watchouts.append("External onboarding may raise continuity and stakeholder transition risk.")
        if channel == SourcingStrategyChannel.internal and scenario_analysis.signals.transformation_pressure >= 0.75:
            watchouts.append("Internal-only sourcing may limit the transformation leap if the bench is too familiar.")
        if channel == SourcingStrategyChannel.blended and pipeline_strength < 60:
            watchouts.append("Blended strategy adds process overhead without a very strong combined bench.")
        return watchouts[:3]

    def _build_summary(
        self,
        recommended: SourcingOptionAssessment,
        assessments: list[SourcingOptionAssessment],
    ) -> str:
        second = sorted(assessments, key=lambda item: item.overall_score, reverse=True)[1]
        return (
            f"{self._recommendation_label(recommended.channel)} is recommended because it "
            f"delivers the best overall balance of speed, cost, risk, and pipeline strength "
            f"({recommended.overall_score} overall) versus the next-best option at {second.overall_score}."
        )

    def _build_rationale(
        self,
        recommended: SourcingOptionAssessment,
        scenario_analysis: ScenarioAnalysisOutput,
    ) -> str:
        signals = scenario_analysis.signals
        if recommended.channel == SourcingStrategyChannel.internal:
            return (
                "The current scenario rewards fast mobilization, continuity, and lower transition risk. "
                "The internal bench is strong enough that an internal-first move is more defensible than opening a full external search."
            )
        if recommended.channel == SourcingStrategyChannel.external:
            return (
                "The scenario needs a sharper outside transformation injection than the current internal bench can confidently supply. "
                "External sourcing is justified despite higher cost and onboarding risk."
            )
        if signals.speed_priority >= 0.7 or signals.transformation_pressure >= 0.7:
            return (
                "The scenario benefits from preserving internal continuity while keeping external optionality alive. "
                "A blended path reduces single-channel risk and protects decision flexibility."
            )
        return (
            "A blended strategy is the safest way to preserve optionality while the organization clarifies whether continuity or transformation should dominate the final call."
        )

    def _build_execution_guidance(
        self,
        channel: SourcingStrategyChannel,
        constraints: DecisionConstraints | None,
    ) -> tuple[str, str]:
        target_start_days = constraints.target_start_days if constraints else None
        if channel == SourcingStrategyChannel.internal:
            next_step = (
                "Run an internal-first slate review and executive calibration immediately, "
                "with a final sponsor decision checkpoint scheduled inside the next two weeks."
            )
            contingency = (
                "If the internal slate falls below the required bar or offer acceptance stalls, "
                "open a narrow external hedge search rather than restarting from scratch."
            )
            return next_step, contingency
        if channel == SourcingStrategyChannel.external:
            next_step = (
                "Launch an external-led search now, anchored on the scenario-critical competencies and the top risk factors from this run."
            )
            contingency = (
                "Keep one internal finalist warm as a fallback if external cycle time threatens the hiring window."
            )
            return next_step, contingency
        next_step = (
            "Run an internal-first decision sprint while opening a parallel external market scan focused on the top transformation gaps."
        )
        if target_start_days is not None and target_start_days <= 75:
            contingency = (
                "Set a hard checkpoint in 10 business days: if neither channel is clearly outperforming, "
                "promote the faster viable internal option and preserve the external slate as risk insurance."
            )
        else:
            contingency = (
                "If internal finalists stay competitive after the first calibration round, "
                "de-scope the external lane to a targeted hedge instead of a full parallel search."
            )
        return next_step, contingency

    def _trigger_conditions(
        self,
        *,
        scenario_analysis: ScenarioAnalysisOutput,
        constraints: DecisionConstraints | None,
        candidates: list[CandidateProfileInput],
    ) -> list[str]:
        signals = scenario_analysis.signals
        triggers: list[str] = []
        if signals.urgency >= 0.75 or signals.speed_priority >= 0.75:
            triggers.append("High urgency increases the value of fast-start options.")
        if signals.continuity_need >= 0.7 or signals.operational_risk >= 0.7:
            triggers.append("Continuity and operational-risk pressure favor lower-transition-risk candidates.")
        if signals.transformation_pressure >= 0.7:
            triggers.append("Transformation pressure rewards deeper change-leadership coverage.")
        internal_count = sum(1 for candidate in candidates if candidate.source.value == "internal")
        external_count = sum(1 for candidate in candidates if candidate.source.value == "external")
        triggers.append(
            f"Current pipeline mix: {internal_count} internal and {external_count} external profiles."
        )
        if constraints and constraints.prioritize_internal_candidates:
            triggers.append("Business rule: prefer internal candidates when fit is close.")
        return triggers[:5]

    def _recommendation_label(self, channel: SourcingStrategyChannel) -> str:
        mapping = {
            SourcingStrategyChannel.internal: "Internal-first sourcing",
            SourcingStrategyChannel.external: "External-led sourcing",
            SourcingStrategyChannel.blended: "Blended sourcing",
        }
        return mapping[channel]
