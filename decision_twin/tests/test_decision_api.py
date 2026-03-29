from __future__ import annotations

from datetime import datetime, timezone

from fastapi.testclient import TestClient

from decision_twin.app.core.config import get_settings
from decision_twin.app.core.dependencies import (
    get_candidate_catalog_service,
    get_decision_service,
    get_natural_language_decision_service,
)
from decision_twin.app.main import app
from decision_twin.app.schemas.decision import (
    AdaptedCompetencyWeight,
    AdaptedRoleOutput,
    DashboardTraceResponse,
    CandidateEvaluationOutput,
    CandidateScoreBreakdown,
    CandidateSource,
    DecisionBriefingResponse,
    NaturalLanguageDecisionResponse,
    DecisionRunRequest,
    DecisionRunResponse,
    RankedCandidate,
    RunStatus,
    ScenarioAnalysisOutput,
    ScenarioSignals,
    SourcingOptionAssessment,
    SourcingStrategyChannel,
    SourcingStrategyOutput,
    SpeedQualityBalance,
    SpeedQualityTradeoff,
    TraceEvent,
    TraceMetadata,
    WorkflowExecutionResult,
)
from decision_twin.app.services.candidate_catalog import (
    CandidateCatalogService,
    InMemoryCandidateCatalogRepository,
)
from decision_twin.app.services.decision_service import DecisionService, DecisionWorkflowRunner
from decision_twin.app.services.persistence import InMemoryDecisionRepository


class FakeWorkflowRunner(DecisionWorkflowRunner):
    async def execute(
        self, *, run_id: str, request: DecisionRunRequest
    ) -> WorkflowExecutionResult:
        timestamp = datetime.now(timezone.utc)
        response = DecisionRunResponse(
            run_id=run_id,
            status=RunStatus.completed,
            scenario_analysis=ScenarioAnalysisOutput(
                summary="High urgency with meaningful continuity risk.",
                extracted_factors=["execution pressure", "continuity risk"],
                signals=ScenarioSignals(
                    urgency=0.8,
                    transformation_pressure=0.75,
                    continuity_need=0.7,
                    operational_risk=0.72,
                    regional_complexity=0.68,
                    speed_priority=0.77,
                ),
            ),
            adapted_role=AdaptedRoleOutput(
                adapted_role_summary="Transformation-heavy manufacturing leadership role.",
                adapted_priorities=["execute faster", "protect continuity"],
                competency_weights=[
                    AdaptedCompetencyWeight(
                        competency="plant operations",
                        weight=0.5,
                        rationale="Operational stability matters.",
                    ),
                    AdaptedCompetencyWeight(
                        competency="transformation leadership",
                        weight=0.5,
                        rationale="Speed and change delivery both matter.",
                    ),
                ],
                changes_summary="Role shifts toward faster execution while keeping continuity protected.",
            ),
            sourcing_strategy=SourcingStrategyOutput(
                recommended_strategy=SourcingStrategyChannel.internal,
                recommendation_label="Internal-first sourcing",
                summary="Internal-first sourcing is recommended because it best balances speed, cost, risk, and pipeline strength.",
                recommendation_rationale="Continuity and speed favor an internal-first move.",
                recommended_next_step="Run an internal-first shortlist immediately.",
                contingency_plan="Open an external hedge if the internal slate weakens.",
                option_scorecards=[
                    SourcingOptionAssessment(
                        channel=SourcingStrategyChannel.internal,
                        speed_score=84,
                        cost_score=81,
                        risk_score=86,
                        pipeline_strength=78,
                        overall_score=82,
                        candidate_count=1,
                        avg_top_fit_score=81.4,
                        top_candidate_ids=[request.candidates[0].id],
                        rationale="Internal channel is strongest on continuity and speed.",
                        watchouts=["Pipeline depth is thin for this source channel."],
                    )
                ],
                trigger_conditions=["High urgency increases the value of fast-start options."],
            ),
            candidate_evaluations=[
                CandidateEvaluationOutput(
                    candidate_id=request.candidates[0].id,
                    candidate_name=request.candidates[0].name,
                    source=CandidateSource.internal,
                    fit_score=81.4,
                    score_breakdown=CandidateScoreBreakdown(
                        role_alignment=82,
                        leadership_relevance=79,
                        domain_relevance=80,
                        scenario_readiness=84,
                        execution_speed=85,
                        continuity_value=88,
                        evidence_quality=76,
                    ),
                    strengths=["Strong internal context"],
                    risks_or_gaps=["Needs more digital depth validation"],
                    evidence_summary="Evidence supports strong continuity and execution readiness.",
                    speed_vs_quality=SpeedQualityTradeoff(
                        orientation=SpeedQualityBalance.balanced,
                        speed_score=85,
                        quality_score=80,
                        summary="Balanced profile.",
                    ),
                    decision_note="Keep on the final shortlist.",
                )
            ],
            ranking=[
                RankedCandidate(
                    rank=1,
                    candidate_id=request.candidates[0].id,
                    candidate_name=request.candidates[0].name,
                    fit_score=81.4,
                    rationale="Best overall blend of speed and continuity.",
                )
            ],
            tradeoffs=[],
            final_recommendation="Recommend the internal candidate.",
            explanation_summary="Internal continuity plus speed wins this scenario.",
            shortlisted_candidate_ids=[request.candidates[0].id],
            trace_events=[
                TraceEvent(
                    stage="scenario_analysis",
                    event_type="stage_output",
                    timestamp=timestamp,
                    payload={"summary": "High urgency with continuity risk."},
                ),
                TraceEvent(
                    stage="sourcing_strategy",
                    event_type="stage_output",
                    timestamp=timestamp,
                    payload={"recommended_strategy": "internal", "_stage_health": "healthy"},
                )
            ],
            trace_metadata=TraceMetadata(
                workflow_version="decision_twin_mvp_v1",
                model="fake-model",
                agent_order=["scenario_agent", "sourcing_strategy_agent", "decision_agent"],
                run_started_at=timestamp,
                run_completed_at=timestamp,
                event_count=3,
            ),
        )
        return WorkflowExecutionResult(response=response, trace_events=response.trace_events)


class FakeNaturalLanguageDecisionService:
    def __init__(self) -> None:
        self.preview_calls = 0
        self.run_from_preview_calls = 0

    async def preview_from_message(
        self, _request
    ) -> NaturalLanguageDecisionResponse:
        self.preview_calls += 1
        preview = DecisionRunRequest.model_validate(_sample_payload())
        return NaturalLanguageDecisionResponse(
            ready_to_run=True,
            assistant_message="I have enough context and built a runnable request preview.",
            missing_information=[],
            defaults_applied=[],
            request_preview=preview,
            result=None,
        )

    async def run_from_preview(self, preview: DecisionRunRequest) -> DecisionRunResponse:
        self.run_from_preview_calls += 1
        result = await FakeWorkflowRunner().execute(run_id="nl-run-001", request=preview)
        return result.response


def _sample_payload() -> dict:
    return {
        "role": {
            "title": "VP Manufacturing",
            "base_role_summary": "Lead a manufacturing transformation program with operational stability constraints.",
            "must_have_competencies": ["plant operations", "transformation leadership"],
        },
        "scenario": {
            "business_scenario": "The business needs faster restructuring execution while protecting plant continuity.",
            "title": "Restructuring push",
        },
        "candidates": [
            {
                "id": "cand-001",
                "name": "Anna Keller",
                "source": "internal",
                "headline": "Operations leader",
                "title": "Director",
                "years_experience": 15,
                "domain_experience": ["automotive manufacturing"],
                "leadership_experience": 8,
                "regions_exposed": ["Germany"],
                "notable_projects": ["Plant turnaround"],
                "strengths": ["stakeholder management"],
                "concerns": ["less digital depth"],
                "profile_summary": "Internal manufacturing leader with strong plant and stakeholder credibility.",
            }
        ],
    }


def test_decision_run_endpoint_uses_workflow_and_persists_result() -> None:
    settings = get_settings()
    candidate_catalog_service = CandidateCatalogService(
        InMemoryCandidateCatalogRepository(seed_candidates=[])
    )
    service = DecisionService(
        settings=settings,
        repository=InMemoryDecisionRepository(),
        workflow_runner=FakeWorkflowRunner(),
        candidate_catalog_service=candidate_catalog_service,
    )
    app.dependency_overrides[get_decision_service] = lambda: service
    client = TestClient(app)

    response = client.post("/api/v1/decision/run", json=_sample_payload())

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "completed"
    assert body["sourcing_strategy"]["recommended_strategy"] == "internal"
    assert body["ranking"][0]["candidate_id"] == "cand-001"

    run_id = body["run_id"]
    get_response = client.get(f"/api/v1/decision/run/{run_id}")
    assert get_response.status_code == 200
    stored = get_response.json()
    assert stored["run"]["status"] == "completed"
    assert stored["run"]["persistence_backend"] == "memory"
    assert stored["output_payload"]["final_recommendation"] == "Recommend the internal candidate."
    assert stored["output_payload"]["sourcing_strategy"]["recommendation_label"] == "Internal-first sourcing"

    list_response = client.get("/api/v1/decision/runs")
    assert list_response.status_code == 200
    listing = list_response.json()
    assert listing["runs"][0]["run_id"] == run_id
    assert listing["runs"][0]["persistence_backend"] == "memory"

    briefing_response = client.get(f"/api/v1/decision/run/{run_id}/briefing")
    assert briefing_response.status_code == 200
    briefing = DecisionBriefingResponse.model_validate(briefing_response.json())
    assert "internal-first sourcing" in briefing.executive_brief.lower()

    trace_response = client.get(f"/api/v1/decision/run/{run_id}/trace")
    assert trace_response.status_code == 200
    trace = DashboardTraceResponse.model_validate(trace_response.json())
    assert any(stage.stage == "sourcing_strategy" for stage in trace.stage_summaries)

    app.dependency_overrides.clear()


def test_candidate_catalog_endpoints_and_catalog_backed_run() -> None:
    settings = get_settings()
    seeded_candidate = DecisionRunRequest.model_validate(_sample_payload()).candidates[0]
    candidate_catalog_service = CandidateCatalogService(
        InMemoryCandidateCatalogRepository(seed_candidates=[seeded_candidate])
    )
    service = DecisionService(
        settings=settings,
        repository=InMemoryDecisionRepository(),
        workflow_runner=FakeWorkflowRunner(),
        candidate_catalog_service=candidate_catalog_service,
    )
    app.dependency_overrides[get_decision_service] = lambda: service
    app.dependency_overrides[get_candidate_catalog_service] = lambda: candidate_catalog_service
    client = TestClient(app)

    list_response = client.get("/api/v1/candidates")
    assert list_response.status_code == 200
    listing = list_response.json()
    assert listing["returned_count"] == 1
    assert listing["candidates"][0]["id"] == "cand-001"

    get_response = client.get("/api/v1/candidates/cand-001")
    assert get_response.status_code == 200
    assert get_response.json()["name"] == "Anna Keller"

    catalog_run_response = client.post(
        "/api/v1/decision/run",
        json={
            "role": _sample_payload()["role"],
            "scenario": _sample_payload()["scenario"],
            "candidate_ids": ["cand-001"],
        },
    )
    assert catalog_run_response.status_code == 200
    body = catalog_run_response.json()
    assert body["ranking"][0]["candidate_id"] == "cand-001"

    stored = client.get(f"/api/v1/decision/run/{body['run_id']}").json()
    assert stored["input_payload"]["candidate_ids"] == ["cand-001"]
    assert stored["input_payload"]["candidates"][0]["name"] == "Anna Keller"

    app.dependency_overrides.clear()


def test_natural_language_preview_endpoint_returns_preview() -> None:
    fake_service = FakeNaturalLanguageDecisionService()
    app.dependency_overrides[get_natural_language_decision_service] = lambda: fake_service
    client = TestClient(app)

    response = client.post(
        "/api/v1/decision/preview-natural-language",
        json={
            "message": (
                "We need a VP Manufacturing leader for an urgent restructuring move, "
                "starting with Anna Keller."
            ),
            "run_if_ready": True,
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["ready_to_run"] is True
    assert body["request_preview"]["role"]["title"] == "VP Manufacturing"
    assert body["result"] is None
    assert fake_service.preview_calls == 1
    assert fake_service.run_from_preview_calls == 0

    app.dependency_overrides.clear()


def test_natural_language_run_endpoint_returns_full_decision_response() -> None:
    fake_service = FakeNaturalLanguageDecisionService()
    app.dependency_overrides[get_natural_language_decision_service] = lambda: fake_service
    client = TestClient(app)

    response = client.post(
        "/api/v1/decision/run-natural-language",
        json={
            "message": (
                "We need a VP Manufacturing leader for an urgent restructuring move, "
                "starting with Anna Keller."
            ),
            "run_if_ready": True,
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["run_id"] == "nl-run-001"
    assert body["ranking"][0]["candidate_id"] == "cand-001"
    assert fake_service.preview_calls == 1
    assert fake_service.run_from_preview_calls == 1

    app.dependency_overrides.clear()
