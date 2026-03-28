from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from decision_twin.app.policies.heuristics import (
    CONTINUITY_KEYWORDS,
    SPEED_KEYWORDS,
    TRANSFORMATION_KEYWORDS,
)
from decision_twin.app.schemas.decision import (
    AdaptedCompetencyWeight,
    AdaptedRoleOutput,
    CandidateEvaluationNarrative,
    CandidateEvaluationOutput,
    CandidateProfileInput,
    CandidateScoreBreakdown,
    DecisionConstraints,
    DeterministicCandidateScoreCard,
    RankedCandidate,
    ScenarioAnalysisOutput,
    SpeedQualityBalance,
    SpeedQualityTradeoff,
)

def _clamp(value: float, minimum: float = 0.0, maximum: float = 100.0) -> float:
    return max(minimum, min(maximum, round(value, 2)))


def _safe_average(values: Iterable[float]) -> float:
    items = list(values)
    if not items:
        return 0.0
    return sum(items) / len(items)


def _normalize_weights(weights: dict[str, float]) -> dict[str, float]:
    cleaned = {key: max(0.0, value) for key, value in weights.items() if key.strip()}
    total = sum(cleaned.values())
    if total <= 0:
        if not cleaned:
            return {}
        equal = 1.0 / len(cleaned)
        return {key: equal for key in cleaned}
    return {key: value / total for key, value in cleaned.items()}


def _flatten_to_strings(values: Iterable[Any]) -> list[str]:
    flattened: list[str] = []
    for value in values:
        if value is None:
            continue
        if isinstance(value, str):
            flattened.append(value)
            continue
        if isinstance(value, (list, tuple, set)):
            flattened.extend(_flatten_to_strings(value))
            continue
        flattened.append(str(value))
    return flattened


def _tokenize(*values: Any) -> set[str]:
    text = " ".join(_flatten_to_strings(values)).lower()
    for char in ",.;:/\\|()[]{}!?+-_":
        text = text.replace(char, " ")
    return {token for token in text.split() if len(token) > 2}


class CandidateScoringService:
    """Deterministic candidate scoring for the Decision Twin workflow."""

    def build_score_cards(
        self,
        *,
        candidates: list[CandidateProfileInput],
        adapted_role: AdaptedRoleOutput,
        scenario_analysis: ScenarioAnalysisOutput,
        constraints: DecisionConstraints | None,
    ) -> list[DeterministicCandidateScoreCard]:
        competency_weights = self._build_competency_weight_map(adapted_role)
        score_cards: list[DeterministicCandidateScoreCard] = []

        for candidate in candidates:
            candidate_tokens = _tokenize(
                candidate.headline,
                candidate.title,
                candidate.domain_experience,
                candidate.regions_exposed,
                candidate.notable_projects,
                candidate.strengths,
                candidate.profile_summary,
            )

            role_alignment = self._weighted_competency_match(
                candidate_tokens, competency_weights
            )
            leadership_relevance = _clamp(
                candidate.leadership_experience * 11.5
                + min(candidate.years_experience, 18) * 1.25
                + (6 if candidate.title and "director" in candidate.title.lower() else 0)
            )
            domain_relevance = self._domain_relevance(candidate_tokens, adapted_role)
            execution_speed = self._execution_speed(candidate)
            continuity_value = self._continuity_value(candidate)
            evidence_quality = self._evidence_quality(candidate)
            scenario_readiness = self._scenario_readiness(
                candidate, candidate_tokens, scenario_analysis
            )

            total_weights = self._derive_total_score_weights(scenario_analysis)
            weighted_total = (
                role_alignment * total_weights["role_alignment"]
                + leadership_relevance * total_weights["leadership_relevance"]
                + domain_relevance * total_weights["domain_relevance"]
                + scenario_readiness * total_weights["scenario_readiness"]
                + execution_speed * total_weights["execution_speed"]
                + continuity_value * total_weights["continuity_value"]
                + evidence_quality * total_weights["evidence_quality"]
            )

            concerns_penalty = min(10.0, len(candidate.concerns) * 2.5)
            mandatory_penalty = self._mandatory_competency_penalty(
                candidate_tokens, constraints
            )
            regional_penalty = self._regional_penalty(candidate, constraints)
            fit_score = _clamp(weighted_total - concerns_penalty - mandatory_penalty - regional_penalty)

            balance = self._speed_quality_balance(
                fit_score=fit_score,
                execution_speed=execution_speed,
                evidence_quality=evidence_quality,
            )
            evidence_signals = self._evidence_signals(candidate)

            score_cards.append(
                DeterministicCandidateScoreCard(
                    candidate_id=candidate.id,
                    candidate_name=candidate.name,
                    source=candidate.source,
                    fit_score=fit_score,
                    score_breakdown=CandidateScoreBreakdown(
                        role_alignment=role_alignment,
                        leadership_relevance=leadership_relevance,
                        domain_relevance=domain_relevance,
                        scenario_readiness=scenario_readiness,
                        execution_speed=execution_speed,
                        continuity_value=continuity_value,
                        evidence_quality=evidence_quality,
                    ),
                    speed_quality_balance=balance,
                    evidence_signals=evidence_signals,
                )
            )

        return sorted(score_cards, key=lambda item: item.fit_score, reverse=True)

    def merge_candidate_evaluations(
        self,
        *,
        score_cards: list[DeterministicCandidateScoreCard],
        narratives: list[CandidateEvaluationNarrative],
    ) -> list[CandidateEvaluationOutput]:
        narrative_map = {item.candidate_id: item for item in narratives}
        evaluations: list[CandidateEvaluationOutput] = []

        for card in score_cards:
            narrative = narrative_map.get(card.candidate_id)
            quality_score = _clamp(
                _safe_average(
                    [
                        card.fit_score,
                        card.score_breakdown.role_alignment,
                        card.score_breakdown.evidence_quality,
                    ]
                )
            )
            evaluations.append(
                CandidateEvaluationOutput(
                    candidate_id=card.candidate_id,
                    candidate_name=card.candidate_name,
                    source=card.source,
                    fit_score=card.fit_score,
                    score_breakdown=card.score_breakdown,
                    strengths=(
                        narrative.strengths
                        if narrative and narrative.strengths
                        else card.evidence_signals[:3]
                    ),
                    risks_or_gaps=(
                        narrative.risks_or_gaps
                        if narrative and narrative.risks_or_gaps
                        else ["Needs further interview calibration on role-specific depth."]
                    ),
                    evidence_summary=(
                        narrative.evidence_summary
                        if narrative
                        else f"Structured profile evidence supports the score through: {', '.join(card.evidence_signals[:3])}."
                    ),
                    speed_vs_quality=SpeedQualityTradeoff(
                        orientation=card.speed_quality_balance,
                        speed_score=card.score_breakdown.execution_speed,
                        quality_score=quality_score,
                        summary=(
                            narrative.speed_vs_quality_tradeoff
                            if narrative
                            else self._default_tradeoff_summary(card.speed_quality_balance)
                        ),
                    ),
                    decision_note=(
                        narrative.decision_note
                        if narrative
                        else "Use this profile as a calibrated data point in the final shortlist discussion."
                    ),
                )
            )

        return evaluations

    def build_ranking(
        self,
        *,
        evaluations: list[CandidateEvaluationOutput],
        ranking_rationales: dict[str, str],
    ) -> list[RankedCandidate]:
        ranking: list[RankedCandidate] = []
        for index, evaluation in enumerate(evaluations, start=1):
            ranking.append(
                RankedCandidate(
                    rank=index,
                    candidate_id=evaluation.candidate_id,
                    candidate_name=evaluation.candidate_name,
                    fit_score=evaluation.fit_score,
                    rationale=ranking_rationales.get(
                        evaluation.candidate_id,
                        evaluation.evidence_summary,
                    ),
                )
            )
        return ranking

    def normalize_adapted_role(
        self,
        *,
        adapted_role: AdaptedRoleOutput,
        role_summary: str,
        fallback_competencies: list[str],
    ) -> AdaptedRoleOutput:
        raw_weights = {
            item.competency: item.weight for item in adapted_role.competency_weights
        }
        if not raw_weights:
            raw_weights = {
                competency: 1.0 for competency in fallback_competencies if competency.strip()
            }
        normalized = _normalize_weights(raw_weights)
        weights = [
            AdaptedCompetencyWeight(
                competency=competency,
                weight=weight,
                rationale="Normalized for deterministic scoring compatibility.",
            )
            for competency, weight in normalized.items()
        ]
        return AdaptedRoleOutput(
            adapted_role_summary=adapted_role.adapted_role_summary or role_summary,
            adapted_priorities=adapted_role.adapted_priorities,
            competency_weights=weights,
            changes_summary=adapted_role.changes_summary,
        )

    def _build_competency_weight_map(
        self, adapted_role: AdaptedRoleOutput
    ) -> dict[str, float]:
        raw = {item.competency: item.weight for item in adapted_role.competency_weights}
        return _normalize_weights(raw)

    def _weighted_competency_match(
        self, candidate_tokens: set[str], competency_weights: dict[str, float]
    ) -> float:
        if not competency_weights:
            return 50.0
        matched_weight = 0.0
        for competency, weight in competency_weights.items():
            competency_tokens = _tokenize(competency)
            if not competency_tokens:
                continue
            overlap_ratio = len(candidate_tokens & competency_tokens) / len(competency_tokens)
            if overlap_ratio > 0:
                matched_weight += weight * min(1.0, overlap_ratio + 0.25)
        return _clamp((matched_weight / max(sum(competency_weights.values()), 1e-9)) * 100)

    def _domain_relevance(
        self, candidate_tokens: set[str], adapted_role: AdaptedRoleOutput
    ) -> float:
        role_tokens = _tokenize(
            adapted_role.adapted_role_summary,
            adapted_role.adapted_priorities,
            [item.competency for item in adapted_role.competency_weights],
        )
        if not role_tokens:
            return 50.0
        overlap = len(candidate_tokens & role_tokens)
        return _clamp((overlap / len(role_tokens)) * 130)

    def _execution_speed(self, candidate: CandidateProfileInput) -> float:
        base = 72.0 if candidate.source.value == "internal" else 52.0
        project_bonus = min(14.0, len(candidate.notable_projects) * 3.5)
        experience_bonus = min(10.0, candidate.years_experience * 0.8)
        concern_penalty = min(14.0, len(candidate.concerns) * 3.5)
        speed_keyword_bonus = min(
            8.0,
            len(_tokenize(candidate.strengths, candidate.profile_summary) & SPEED_KEYWORDS) * 3.0,
        )
        return _clamp(base + project_bonus + experience_bonus + speed_keyword_bonus - concern_penalty)

    def _continuity_value(self, candidate: CandidateProfileInput) -> float:
        base = 78.0 if candidate.source.value == "internal" else 38.0
        leadership_bonus = min(10.0, candidate.leadership_experience * 1.5)
        tenure_bonus = min(12.0, candidate.years_experience * 0.7)
        continuity_bonus = min(
            8.0,
            len(_tokenize(candidate.profile_summary, candidate.strengths) & CONTINUITY_KEYWORDS) * 2.5,
        )
        return _clamp(base + leadership_bonus + tenure_bonus + continuity_bonus)

    def _evidence_quality(self, candidate: CandidateProfileInput) -> float:
        filled_sections = sum(
            bool(value)
            for value in [
                candidate.headline,
                candidate.title,
                candidate.domain_experience,
                candidate.regions_exposed,
                candidate.notable_projects,
                candidate.strengths,
                candidate.profile_summary,
            ]
        )
        section_score = (filled_sections / 7.0) * 70.0
        project_bonus = min(20.0, len(candidate.notable_projects) * 4.0)
        concern_penalty = min(10.0, len(candidate.concerns) * 1.5)
        return _clamp(section_score + project_bonus - concern_penalty)

    def _scenario_readiness(
        self,
        candidate: CandidateProfileInput,
        candidate_tokens: set[str],
        scenario_analysis: ScenarioAnalysisOutput,
    ) -> float:
        signals = scenario_analysis.signals
        transformation_match = min(
            1.0, len(candidate_tokens & TRANSFORMATION_KEYWORDS) / max(len(TRANSFORMATION_KEYWORDS) / 4, 1)
        )
        continuity_match = min(
            1.0, len(candidate_tokens & CONTINUITY_KEYWORDS) / max(len(CONTINUITY_KEYWORDS) / 4, 1)
        )
        regional_readiness = min(1.0, len(candidate.regions_exposed) / 4.0)
        speed_readiness = self._execution_speed(candidate) / 100.0

        weight_sum = (
            signals.transformation_pressure
            + signals.continuity_need
            + signals.operational_risk
            + signals.regional_complexity
            + signals.speed_priority
            + signals.urgency
        )
        if weight_sum <= 0:
            return 50.0
        weighted = (
            signals.transformation_pressure * transformation_match
            + signals.continuity_need * continuity_match
            + signals.operational_risk * continuity_match
            + signals.regional_complexity * regional_readiness
            + signals.speed_priority * speed_readiness
            + signals.urgency * speed_readiness
        )
        return _clamp((weighted / weight_sum) * 100.0)

    def _derive_total_score_weights(
        self, scenario_analysis: ScenarioAnalysisOutput
    ) -> dict[str, float]:
        signals = scenario_analysis.signals
        raw_weights = {
            "role_alignment": 0.24,
            "leadership_relevance": 0.15 + (signals.transformation_pressure * 0.05),
            "domain_relevance": 0.13,
            "scenario_readiness": 0.16 + (signals.transformation_pressure * 0.05),
            "execution_speed": 0.11 + (signals.speed_priority * 0.08),
            "continuity_value": 0.11 + (signals.continuity_need * 0.08),
            "evidence_quality": 0.10 + (signals.operational_risk * 0.04),
        }
        total = sum(raw_weights.values())
        return {key: value / total for key, value in raw_weights.items()}

    def _mandatory_competency_penalty(
        self, candidate_tokens: set[str], constraints: DecisionConstraints | None
    ) -> float:
        if not constraints or not constraints.mandatory_competencies:
            return 0.0
        misses = 0
        for competency in constraints.mandatory_competencies:
            competency_tokens = _tokenize(competency)
            if competency_tokens and not (candidate_tokens & competency_tokens):
                misses += 1
        return min(14.0, misses * 5.0)

    def _regional_penalty(
        self, candidate: CandidateProfileInput, constraints: DecisionConstraints | None
    ) -> float:
        if not constraints or not constraints.require_regional_experience:
            return 0.0
        required = {region.lower() for region in constraints.require_regional_experience}
        exposed = {region.lower() for region in candidate.regions_exposed}
        if required & exposed:
            return 0.0
        return 6.0

    def _speed_quality_balance(
        self, *, fit_score: float, execution_speed: float, evidence_quality: float
    ) -> SpeedQualityBalance:
        quality_proxy = _safe_average([fit_score, evidence_quality])
        delta = execution_speed - quality_proxy
        if delta >= 8:
            return SpeedQualityBalance.speed_leaning
        if delta <= -8:
            return SpeedQualityBalance.quality_leaning
        return SpeedQualityBalance.balanced

    def _evidence_signals(self, candidate: CandidateProfileInput) -> list[str]:
        signals: list[str] = []
        if candidate.source.value == "internal":
            signals.append("internal context familiarity")
        if candidate.domain_experience:
            signals.append(f"domain exposure in {candidate.domain_experience[0]}")
        if candidate.regions_exposed:
            signals.append(f"regional exposure across {len(candidate.regions_exposed)} geographies")
        if candidate.notable_projects:
            signals.append("track record of visible initiatives")
        if candidate.strengths:
            signals.append(candidate.strengths[0])
        return signals[:4] or ["structured evidence present in profile"]

    def _default_tradeoff_summary(self, balance: SpeedQualityBalance) -> str:
        if balance == SpeedQualityBalance.speed_leaning:
            return "This profile offers quicker mobilization than long-horizon depth."
        if balance == SpeedQualityBalance.quality_leaning:
            return "This profile favors durable fit and evidence depth over immediate speed."
        return "This profile is relatively balanced between near-term speed and longer-term fit."
