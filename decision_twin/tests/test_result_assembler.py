from __future__ import annotations

from datetime import datetime, timezone

from decision_twin.app.agents.instructions import (
    STATE_ADAPTED_ROLE,
    STATE_CANDIDATE_NARRATIVES,
    STATE_DECISION_NARRATIVE,
    STATE_SCENARIO_ANALYSIS,
    STATE_SCORE_CARDS,
    STATE_SOURCING_STRATEGY,
)
from decision_twin.app.core.config import Settings
from decision_twin.app.orchestration.result_assembler import DecisionResultAssembler
from decision_twin.app.schemas.decision import (
    AdaptedCompetencyWeight,
    AdaptedRoleOutput,
    DecisionNarrativeOutput,
    DecisionRunRequest,
    DecisionTradeoffItem,
    RankingRationaleItem,
    ScenarioAnalysisOutput,
    ScenarioInput,
    ScenarioSignals,
    RoleInput,
    CandidateProfileInput,
    CandidateSource,
)
from decision_twin.app.services.scoring import CandidateScoringService
from decision_twin.app.services.sourcing import SourcingStrategyService


def test_result_assembler_marks_empty_candidate_narratives_as_degraded() -> None:
    scoring_service = CandidateScoringService()
    settings = Settings()

    request = DecisionRunRequest(
        role=RoleInput(
            title="VP Manufacturing Transformation",
            base_role_summary=(
                "Lead an urgent EMEA manufacturing turnaround while preserving continuity "
                "across delayed plants."
            ),
            must_have_competencies=["transformation", "operations"],
        ),
        scenario=ScenarioInput(
            title="Urgent restructuring",
            business_scenario=(
                "BMW needs faster plant restructuring execution while protecting operational "
                "stability and labor-sensitive continuity."
            ),
        ),
        candidates=[
            CandidateProfileInput(
                id="anna_keller",
                name="Anna Keller",
                source=CandidateSource.internal,
                headline="Plant turnaround leader",
                title="Director",
                years_experience=14,
                domain_experience=["manufacturing", "operations"],
                leadership_experience=8,
                regions_exposed=["Germany", "Poland"],
                notable_projects=["Plant turnaround"],
                strengths=["operational excellence"],
                concerns=["limited digital depth"],
                profile_summary="Internal plant leader with strong turnaround credibility.",
            )
        ],
    )

    scenario_analysis = ScenarioAnalysisOutput(
        summary="High urgency with meaningful continuity risk.",
        extracted_factors=["restructuring pressure", "continuity risk"],
        signals=ScenarioSignals(
            urgency=0.9,
            transformation_pressure=0.85,
            continuity_need=0.8,
            operational_risk=0.78,
            regional_complexity=0.72,
            speed_priority=0.88,
        ),
    )
    adapted_role = AdaptedRoleOutput(
        adapted_role_summary="Transformation-heavy manufacturing leadership role.",
        adapted_priorities=["execute quickly", "protect continuity"],
        competency_weights=[
            AdaptedCompetencyWeight(
                competency="transformation",
                weight=0.6,
                rationale="Urgency raises transformation pressure.",
            ),
            AdaptedCompetencyWeight(
                competency="operations",
                weight=0.4,
                rationale="Continuity risk keeps operations central.",
            ),
        ],
        changes_summary="Shifted toward transformation speed while retaining operational stability.",
    )
    score_cards = scoring_service.build_score_cards(
        candidates=request.candidates,
        adapted_role=adapted_role,
        scenario_analysis=scenario_analysis,
        constraints=request.constraints,
    )

    session_state = {
        STATE_SCENARIO_ANALYSIS: scenario_analysis.model_dump(mode="json"),
        STATE_ADAPTED_ROLE: adapted_role.model_dump(mode="json"),
        STATE_SCORE_CARDS: [item.model_dump(mode="json") for item in score_cards],
        STATE_SOURCING_STRATEGY: SourcingStrategyService().recommend(
            candidates=request.candidates,
            score_cards=score_cards,
            scenario_analysis=scenario_analysis,
            constraints=request.constraints,
            team_context=request.team_context,
        ).model_dump(mode="json"),
        STATE_CANDIDATE_NARRATIVES: {"narratives": []},
        STATE_DECISION_NARRATIVE: DecisionNarrativeOutput(
            recommended_candidate_id="anna_keller",
            shortlist_candidate_ids=["anna_keller"],
            shortlist_summary="Single strong internal candidate for the scenario.",
            tradeoffs=[
                DecisionTradeoffItem(
                    title="Speed vs continuity",
                    summary="The internal profile trades breadth for faster execution and continuity.",
                )
            ],
            ranking_rationale=[
                RankingRationaleItem(
                    candidate_id="anna_keller",
                    rationale="Best overall blend of urgency fit and continuity.",
                )
            ],
            final_recommendation="Advance Anna Keller.",
            explanation_summary="Anna Keller best fits the urgent continuity-sensitive scenario.",
        ).model_dump(mode="json"),
    }

    assembler = DecisionResultAssembler(
        settings=settings,
        scoring_service=scoring_service,
        sourcing_service=SourcingStrategyService(),
    )
    response = assembler.build_response(
        run_id="run-123",
        request=request,
        session_state=session_state,
        session_events=[],
        started_at=datetime.now(timezone.utc),
        completed_at=datetime.now(timezone.utc),
    )

    assert response.sourcing_strategy.recommended_strategy.value == "internal"
    assert response.candidate_evaluations[0].strengths
    assert response.candidate_evaluations[0].evidence_summary
    sourcing_trace = next(
        item for item in response.trace_events if item.stage == "sourcing_strategy"
    )
    assert sourcing_trace.payload["_stage_health"] == "healthy"
    candidate_trace = next(
        item for item in response.trace_events if item.stage == "candidate_evaluation"
    )
    assert candidate_trace.payload["_stage_health"] == "healthy"
    assert candidate_trace.payload["_actual_narrative_count"] == 1
    assert candidate_trace.payload["_fallback_used"] is True
    assert candidate_trace.payload["_resolution"] == "fallback"


def test_result_assembler_defaults_shortlist_size_to_five() -> None:
    scoring_service = CandidateScoringService()
    settings = Settings()

    candidates = [
        CandidateProfileInput(
            id=f"cand-{index:03d}",
            name=f"Candidate {index}",
            source=CandidateSource.internal if index % 2 else CandidateSource.external,
            headline="Transformation leader",
            title="Director",
            years_experience=10 + index,
            domain_experience=["manufacturing", "operations"],
            leadership_experience=5 + (index % 3),
            regions_exposed=["Germany", "Poland"],
            notable_projects=["Regional transformation program"],
            strengths=["operational excellence"],
            concerns=["limited digital depth"],
            profile_summary=f"Candidate {index} has credible transformation and operations experience.",
        )
        for index in range(1, 7)
    ]

    request = DecisionRunRequest(
        role=RoleInput(
            title="VP Manufacturing Transformation",
            base_role_summary=(
                "Lead an urgent EMEA manufacturing turnaround while preserving continuity "
                "across delayed plants."
            ),
            must_have_competencies=["transformation", "operations"],
        ),
        scenario=ScenarioInput(
            title="Urgent restructuring",
            business_scenario=(
                "BMW needs faster plant restructuring execution while protecting operational "
                "stability and labor-sensitive continuity."
            ),
        ),
        candidates=candidates,
    )

    scenario_analysis = ScenarioAnalysisOutput(
        summary="High urgency with meaningful continuity risk.",
        extracted_factors=["restructuring pressure", "continuity risk"],
        signals=ScenarioSignals(
            urgency=0.9,
            transformation_pressure=0.85,
            continuity_need=0.8,
            operational_risk=0.78,
            regional_complexity=0.72,
            speed_priority=0.88,
        ),
    )
    adapted_role = AdaptedRoleOutput(
        adapted_role_summary="Transformation-heavy manufacturing leadership role.",
        adapted_priorities=["execute quickly", "protect continuity"],
        competency_weights=[
            AdaptedCompetencyWeight(
                competency="transformation",
                weight=0.6,
                rationale="Urgency raises transformation pressure.",
            ),
            AdaptedCompetencyWeight(
                competency="operations",
                weight=0.4,
                rationale="Continuity risk keeps operations central.",
            ),
        ],
        changes_summary="Shifted toward transformation speed while retaining operational stability.",
    )
    score_cards = scoring_service.build_score_cards(
        candidates=request.candidates,
        adapted_role=adapted_role,
        scenario_analysis=scenario_analysis,
        constraints=request.constraints,
    )

    session_state = {
        STATE_SCENARIO_ANALYSIS: scenario_analysis.model_dump(mode="json"),
        STATE_ADAPTED_ROLE: adapted_role.model_dump(mode="json"),
        STATE_SCORE_CARDS: [item.model_dump(mode="json") for item in score_cards],
        STATE_SOURCING_STRATEGY: SourcingStrategyService().recommend(
            candidates=request.candidates,
            score_cards=score_cards,
            scenario_analysis=scenario_analysis,
            constraints=request.constraints,
            team_context=request.team_context,
        ).model_dump(mode="json"),
        STATE_CANDIDATE_NARRATIVES: {"narratives": []},
        STATE_DECISION_NARRATIVE: DecisionNarrativeOutput(
            recommended_candidate_id="cand-001",
            shortlist_candidate_ids=["cand-001", "cand-002", "cand-003", "cand-004", "cand-005"],
            shortlist_summary="Top five candidates remain in the default shortlist.",
            tradeoffs=[
                DecisionTradeoffItem(
                    title="Speed vs continuity",
                    summary="The shortlist balances fast mobilization with continuity coverage.",
                )
            ],
            ranking_rationale=[
                RankingRationaleItem(
                    candidate_id=item.candidate_id,
                    rationale=f"{item.candidate_name} remains in the ranked shortlist."
                )
                for item in score_cards
            ],
            final_recommendation="Advance the top-ranked internal candidate.",
            explanation_summary="The scenario favors the highest-fit continuity-aware operators.",
        ).model_dump(mode="json"),
    }

    assembler = DecisionResultAssembler(
        settings=settings,
        scoring_service=scoring_service,
        sourcing_service=SourcingStrategyService(),
    )
    response = assembler.build_response(
        run_id="run-456",
        request=request,
        session_state=session_state,
        session_events=[],
        started_at=datetime.now(timezone.utc),
        completed_at=datetime.now(timezone.utc),
    )

    assert settings.default_shortlist_size == 5
    assert len(response.shortlisted_candidate_ids) == 5


def test_result_assembler_recovers_blank_decision_with_fallback() -> None:
    scoring_service = CandidateScoringService()
    settings = Settings()

    request = DecisionRunRequest(
        role=RoleInput(
            title="SVP Battery JV Integration",
            base_role_summary=(
                "Lead a battery JV integration program while balancing governance, launch "
                "readiness, and operational continuity across Europe."
            ),
            must_have_competencies=["governance", "integration", "operations"],
        ),
        scenario=ScenarioInput(
            title="Battery JV integration",
            business_scenario=(
                "A politically sensitive battery JV requires fast cross-border integration "
                "without breaking launch readiness or continuity."
            ),
        ),
        candidates=[
            CandidateProfileInput(
                id="cand-001",
                name="Nora Weiss",
                source=CandidateSource.internal,
                headline="JV governance leader",
                title="VP",
                years_experience=16,
                domain_experience=["battery integration", "governance"],
                leadership_experience=9,
                regions_exposed=["Germany", "Poland", "Hungary"],
                notable_projects=["Battery JV governance reset"],
                strengths=["partner governance"],
                concerns=["less launch-speed depth"],
                profile_summary="Internal integration leader with strong governance credibility.",
            ),
            CandidateProfileInput(
                id="cand-002",
                name="Adrian Vale",
                source=CandidateSource.external,
                headline="Battery launch operator",
                title="SVP",
                years_experience=18,
                domain_experience=["battery operations", "launch ramp"],
                leadership_experience=10,
                regions_exposed=["Germany", "France", "Spain"],
                notable_projects=["Battery ramp-up"],
                strengths=["launch execution"],
                concerns=["higher transition risk"],
                profile_summary="External battery operator with strong launch and ramp-up execution.",
            ),
        ],
    )

    scenario_analysis = ScenarioAnalysisOutput(
        summary="High urgency with governance and continuity pressure.",
        extracted_factors=["JV governance risk", "launch pressure"],
        signals=ScenarioSignals(
            urgency=0.92,
            transformation_pressure=0.88,
            continuity_need=0.78,
            operational_risk=0.8,
            regional_complexity=0.84,
            speed_priority=0.9,
        ),
    )
    adapted_role = AdaptedRoleOutput(
        adapted_role_summary="Lead battery JV integration across Europe with governance-heavy execution.",
        adapted_priorities=["protect continuity", "speed launch readiness"],
        competency_weights=[
            AdaptedCompetencyWeight(
                competency="governance",
                weight=0.4,
                rationale="Governance is central to the scenario.",
            ),
            AdaptedCompetencyWeight(
                competency="integration",
                weight=0.35,
                rationale="Cross-border integration is essential.",
            ),
            AdaptedCompetencyWeight(
                competency="operations",
                weight=0.25,
                rationale="Continuity still matters.",
            ),
        ],
        changes_summary="Raised governance and integration weighting.",
    )
    score_cards = scoring_service.build_score_cards(
        candidates=request.candidates,
        adapted_role=adapted_role,
        scenario_analysis=scenario_analysis,
        constraints=request.constraints,
    )

    session_state = {
        STATE_SCENARIO_ANALYSIS: scenario_analysis.model_dump(mode="json"),
        STATE_ADAPTED_ROLE: adapted_role.model_dump(mode="json"),
        STATE_SCORE_CARDS: [item.model_dump(mode="json") for item in score_cards],
        STATE_SOURCING_STRATEGY: SourcingStrategyService().recommend(
            candidates=request.candidates,
            score_cards=score_cards,
            scenario_analysis=scenario_analysis,
            constraints=request.constraints,
            team_context=request.team_context,
        ).model_dump(mode="json"),
        STATE_CANDIDATE_NARRATIVES: {"narratives": []},
        STATE_DECISION_NARRATIVE: {
            "recommended_candidate_id": "",
            "shortlist_candidate_ids": [],
            "shortlist_summary": "",
            "tradeoffs": [],
            "ranking_rationale": [],
            "final_recommendation": "",
            "explanation_summary": "",
        },
    }

    assembler = DecisionResultAssembler(
        settings=settings,
        scoring_service=scoring_service,
        sourcing_service=SourcingStrategyService(),
    )
    response = assembler.build_response(
        run_id="run-789",
        request=request,
        session_state=session_state,
        session_events=[],
        started_at=datetime.now(timezone.utc),
        completed_at=datetime.now(timezone.utc),
    )

    assert response.final_recommendation
    assert response.explanation_summary
    assert response.shortlisted_candidate_ids
    decision_trace = next(item for item in response.trace_events if item.stage == "decision")
    assert decision_trace.payload["_stage_health"] == "healthy"
    assert decision_trace.payload["_fallback_used"] is True
    assert decision_trace.payload["_resolution"] == "fallback"
