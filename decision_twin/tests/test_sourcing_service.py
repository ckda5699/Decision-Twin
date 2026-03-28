from __future__ import annotations

from decision_twin.app.schemas.decision import (
    AdaptedCompetencyWeight,
    AdaptedRoleOutput,
    CandidateProfileInput,
    CandidateSource,
    DecisionConstraints,
    ScenarioAnalysisOutput,
    ScenarioSignals,
)
from decision_twin.app.services.scoring import CandidateScoringService
from decision_twin.app.services.sourcing import SourcingStrategyService


def _scenario(continuity_need: float, transformation_pressure: float) -> ScenarioAnalysisOutput:
    return ScenarioAnalysisOutput(
        summary="Scenario summary",
        extracted_factors=["urgency", "continuity"],
        signals=ScenarioSignals(
            urgency=0.82,
            transformation_pressure=transformation_pressure,
            continuity_need=continuity_need,
            operational_risk=0.76,
            regional_complexity=0.68,
            speed_priority=0.8,
        ),
    )


def _adapted_role() -> AdaptedRoleOutput:
    return AdaptedRoleOutput(
        adapted_role_summary="Transformation-heavy manufacturing leadership role.",
        adapted_priorities=["execute quickly", "protect continuity"],
        competency_weights=[
            AdaptedCompetencyWeight(
                competency="transformation",
                weight=0.55,
                rationale="Scenario raises change pressure.",
            ),
            AdaptedCompetencyWeight(
                competency="operations",
                weight=0.45,
                rationale="Continuity still matters.",
            ),
        ],
        changes_summary="Reweighted for urgency and continuity.",
    )


def test_sourcing_service_prefers_internal_when_continuity_pressure_is_high() -> None:
    candidates = [
        CandidateProfileInput(
            id="cand-1",
            name="Anna Keller",
            source=CandidateSource.internal,
            headline="Internal plant leader",
            title="Director",
            years_experience=16,
            domain_experience=["automotive manufacturing", "plant turnaround"],
            leadership_experience=9,
            regions_exposed=["Germany", "Poland"],
            notable_projects=["Plant turnaround"],
            strengths=["operational credibility", "stakeholder management"],
            concerns=[],
            profile_summary="Internal plant leader with strong continuity and turnaround credibility.",
        ),
        CandidateProfileInput(
            id="cand-2",
            name="Marc Dubois",
            source=CandidateSource.external,
            headline="External transformation executive",
            title="SVP Transformation",
            years_experience=20,
            domain_experience=["industrial transformation"],
            leadership_experience=12,
            regions_exposed=["France", "Germany"],
            notable_projects=["Multi-country restructuring office"],
            strengths=["transformation leadership"],
            concerns=["less internal-context familiarity"],
            profile_summary="External change leader with strong execution tempo.",
        ),
    ]
    scoring_service = CandidateScoringService()
    score_cards = scoring_service.build_score_cards(
        candidates=candidates,
        adapted_role=_adapted_role(),
        scenario_analysis=_scenario(continuity_need=0.85, transformation_pressure=0.72),
        constraints=DecisionConstraints(prioritize_internal_candidates=True),
    )

    sourcing = SourcingStrategyService().recommend(
        candidates=candidates,
        score_cards=score_cards,
        scenario_analysis=_scenario(continuity_need=0.85, transformation_pressure=0.72),
        constraints=DecisionConstraints(prioritize_internal_candidates=True),
        team_context=None,
    )

    assert sourcing.recommended_strategy.value == "internal"


def test_sourcing_service_can_recommend_external_when_internal_bench_is_absent() -> None:
    candidates = [
        CandidateProfileInput(
            id="cand-2",
            name="Marc Dubois",
            source=CandidateSource.external,
            headline="External transformation executive",
            title="SVP Transformation",
            years_experience=20,
            domain_experience=["industrial transformation", "digital operations"],
            leadership_experience=12,
            regions_exposed=["France", "Germany", "US"],
            notable_projects=["Multi-country restructuring office", "Digital operating model redesign"],
            strengths=["transformation leadership", "program governance"],
            concerns=[],
            profile_summary="External change leader with strong transformation depth and broad market exposure.",
        )
    ]
    scoring_service = CandidateScoringService()
    score_cards = scoring_service.build_score_cards(
        candidates=candidates,
        adapted_role=_adapted_role(),
        scenario_analysis=_scenario(continuity_need=0.35, transformation_pressure=0.9),
        constraints=DecisionConstraints(prioritize_internal_candidates=False),
    )

    sourcing = SourcingStrategyService().recommend(
        candidates=candidates,
        score_cards=score_cards,
        scenario_analysis=_scenario(continuity_need=0.35, transformation_pressure=0.9),
        constraints=DecisionConstraints(prioritize_internal_candidates=False),
        team_context=None,
    )

    assert sourcing.recommended_strategy.value == "external"
