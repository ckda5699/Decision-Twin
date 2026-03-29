from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from types import SimpleNamespace

from decision_twin.app.orchestration.natural_language_intake import NaturalLanguageIntakeResult
from decision_twin.app.schemas.decision import (
    AdaptedRoleOutput,
    CandidateProfileInput,
    DecisionRunRequest,
    DecisionRunResponse,
    RunStatus,
    ScenarioAnalysisOutput,
    ScenarioSignals,
    SourcingStrategyOutput,
    SourcingStrategyChannel,
    TraceMetadata,
)
from decision_twin.app.services.candidate_catalog import (
    CandidateCatalogService,
    InMemoryCandidateCatalogRepository,
)
from decision_twin.app.services.natural_language import NaturalLanguageDecisionService


class FakeIntakeRunner:
    def __init__(self) -> None:
        self.build_request_calls = 0

    async def build_request(self, *, message: str) -> NaturalLanguageIntakeResult:
        self.build_request_calls += 1
        request = DecisionRunRequest.model_validate(
            {
                "role": {
                    "title": "VP Manufacturing",
                    "base_role_summary": "Lead a manufacturing transformation program with operational stability constraints.",
                },
                "scenario": {
                    "business_scenario": "The business needs faster restructuring execution while protecting plant continuity.",
                },
                "candidates": [
                    {
                        "id": "cand-001",
                        "name": "Anna Keller",
                        "source": "internal",
                        "years_experience": 15,
                        "leadership_experience": 8,
                        "profile_summary": "Internal manufacturing leader with strong plant credibility.",
                    }
                ],
            }
        )
        return NaturalLanguageIntakeResult(
            ready_to_run=True,
            assistant_message=f"raw assistant output for: {message}",
            missing_information=[],
            defaults_applied=[],
            request_preview=request,
            draft_snapshot=None,
        )


class FakeIntakeRunnerMissingCandidates:
    async def build_request(self, *, message: str) -> NaturalLanguageIntakeResult:
        return NaturalLanguageIntakeResult(
            ready_to_run=False,
            assistant_message="Please share candidate names.",
            missing_information=[
                "Provide at least one candidate with a name and a short profile summary."
            ],
            defaults_applied=[],
            request_preview=None,
            draft_snapshot={
                "role": {
                    "title": "SVP Production",
                    "base_role_summary": "Lead production continuity and crisis response for a new leadership opening in India.",
                    "location": "India",
                    "department": "Production",
                },
                "scenario": {
                    "business_scenario": "Regional conflict and supply instability are creating execution and continuity risk, so the business needs a production leader for India who can stabilize operations quickly.",
                    "region": "India",
                    "business_unit": "Production",
                },
                "constraints": {
                    "shortlist_size": 5,
                    "prioritize_internal_candidates": True,
                },
                "team_context": {
                    "team_summary": "The current team is solid in plant execution but weaker in crisis orchestration and regional escalation.",
                    "leadership_gaps": ["crisis orchestration", "regional escalation"],
                    "current_priorities": ["continuity", "speed", "stability"],
                    "regions_covered": ["India", "Germany"],
                },
                "candidates": [],
            },
        )


class FakeIntakeRunnerReadyButInventedCandidates:
    async def build_request(self, *, message: str) -> NaturalLanguageIntakeResult:
        request = DecisionRunRequest.model_validate(
            {
                "role": {
                    "title": "SVP Production",
                    "base_role_summary": "Lead production continuity and crisis response for a new leadership opening in India.",
                    "location": "India",
                    "department": "Production",
                },
                "scenario": {
                    "business_scenario": "Regional conflict and supply instability are creating execution and continuity risk, so the business needs a production leader for India who can stabilize operations quickly.",
                    "region": "India",
                    "business_unit": "Production",
                },
                "candidates": [
                    {
                        "id": "cand-invented-001",
                        "name": "Invented Candidate",
                        "source": "external",
                        "years_experience": 14,
                        "leadership_experience": 6,
                        "profile_summary": "Placeholder candidate produced by intake.",
                    }
                ],
                "constraints": {
                    "shortlist_size": 5,
                    "prioritize_internal_candidates": True,
                },
            }
        )
        return NaturalLanguageIntakeResult(
            ready_to_run=True,
            assistant_message="I have enough context and built a runnable request preview.",
            missing_information=[],
            defaults_applied=[],
            request_preview=request,
            draft_snapshot=request.model_dump(mode="json"),
        )


class FakeDecisionService:
    async def run_decision(self, *, run_id: str, request: DecisionRunRequest) -> DecisionRunResponse:
        timestamp = datetime.now(timezone.utc)
        return DecisionRunResponse(
            run_id=run_id,
            status=RunStatus.completed,
            scenario_analysis=ScenarioAnalysisOutput(
                summary="Urgent scenario.",
                extracted_factors=[],
                signals=ScenarioSignals(
                    urgency=0.8,
                    transformation_pressure=0.8,
                    continuity_need=0.7,
                    operational_risk=0.7,
                    regional_complexity=0.6,
                    speed_priority=0.8,
                ),
            ),
            adapted_role=AdaptedRoleOutput(
                adapted_role_summary=request.role.base_role_summary,
                adapted_priorities=[],
                competency_weights=[],
                changes_summary="No-op",
            ),
            sourcing_strategy=SourcingStrategyOutput(
                recommended_strategy=SourcingStrategyChannel.internal,
                recommendation_label="Internal-first",
                summary="Internal-first",
                recommendation_rationale="Continuity wins.",
                recommended_next_step="Proceed internally.",
                contingency_plan="Keep external hedge.",
                option_scorecards=[],
                trigger_conditions=[],
            ),
            candidate_evaluations=[],
            ranking=[],
            tradeoffs=[],
            final_recommendation="Recommend Anna Keller.",
            explanation_summary="Internal fit wins.",
            shortlisted_candidate_ids=[],
            trace_events=[],
            trace_metadata=TraceMetadata(
                workflow_version="decision_twin_mvp_v1",
                model="fake-model",
                agent_order=[],
                run_started_at=timestamp,
                run_completed_at=timestamp,
                event_count=0,
            ),
        )


def test_natural_language_service_preview_and_run_are_split() -> None:
    intake_runner = FakeIntakeRunner()
    service = NaturalLanguageDecisionService(
        intake_runner=intake_runner,
        decision_service=FakeDecisionService(),
        candidate_catalog_service=CandidateCatalogService(
            InMemoryCandidateCatalogRepository(seed_candidates=[])
        ),
    )

    preview = asyncio.run(
        service.preview_from_message(
            SimpleNamespace(
                message="Run a natural language decision request.",
                run_if_ready=True,
            )
        )
    )

    assert preview.ready_to_run is True
    assert preview.result is None
    assert preview.assistant_message == (
        "I have enough context and built a runnable request preview."
    )
    assert intake_runner.build_request_calls == 1

    result = asyncio.run(
        service.run_from_message(
            SimpleNamespace(
                message="Run a natural language decision request.",
                run_if_ready=True,
            )
        )
    )

    assert result.run_id
    assert result.final_recommendation == "Recommend Anna Keller."
    assert intake_runner.build_request_calls == 2


def test_natural_language_service_discovers_candidates_from_catalog_when_prompt_is_open_ended() -> None:
    seed_candidates = [
        CandidateProfileInput(
            id="cand-001",
            name="Rohan Iyer",
            source="internal",
            headline="Production continuity leader",
            title="Vice President Production",
            years_experience=18,
            domain_experience=["automotive manufacturing", "production operations"],
            leadership_experience=9,
            regions_exposed=["India", "Germany"],
            notable_projects=["Ran supplier resilience war room"],
            strengths=["crisis orchestration", "operational stability"],
            concerns=[],
            profile_summary="Internal production leader with strong India continuity experience and crisis orchestration depth.",
        ),
        CandidateProfileInput(
            id="cand-002",
            name="Marta Kovac",
            source="external",
            headline="Supply chain disruption specialist",
            title="Senior Vice President",
            years_experience=17,
            domain_experience=["supply chain transformation"],
            leadership_experience=8,
            regions_exposed=["Poland", "Hungary"],
            notable_projects=["Led regional disruption reset"],
            strengths=["supplier escalation"],
            concerns=[],
            profile_summary="External disruption specialist with strong supplier escalation experience but less India exposure.",
        ),
    ]
    service = NaturalLanguageDecisionService(
        intake_runner=FakeIntakeRunnerMissingCandidates(),
        decision_service=FakeDecisionService(),
        candidate_catalog_service=CandidateCatalogService(
            InMemoryCandidateCatalogRepository(seed_candidates=seed_candidates)
        ),
    )

    preview = asyncio.run(
        service.preview_from_message(
            SimpleNamespace(
                message="We have middle east war and a new position for SVP Production in India. Who is the best fit from the pool and why?",
                run_if_ready=True,
            )
        )
    )

    assert preview.ready_to_run is True
    assert preview.request_preview is not None
    assert preview.request_preview.candidates
    assert preview.request_preview.candidates[0].name == "Rohan Iyer"
    assert not preview.missing_information
    assert "candidate pool" in preview.assistant_message.lower()


def test_natural_language_service_prefers_catalog_search_for_explicit_pool_queries() -> None:
    seed_candidates = [
        CandidateProfileInput(
            id="cand-001",
            name="Rohan Iyer",
            source="internal",
            headline="Production continuity leader",
            title="Vice President Production",
            years_experience=18,
            domain_experience=["automotive manufacturing", "production operations"],
            leadership_experience=9,
            regions_exposed=["India", "Germany"],
            notable_projects=["Ran supplier resilience war room"],
            strengths=["crisis orchestration", "operational stability"],
            concerns=[],
            profile_summary="Internal production leader with strong India continuity experience and crisis orchestration depth.",
        )
    ]
    service = NaturalLanguageDecisionService(
        intake_runner=FakeIntakeRunnerReadyButInventedCandidates(),
        decision_service=FakeDecisionService(),
        candidate_catalog_service=CandidateCatalogService(
            InMemoryCandidateCatalogRepository(seed_candidates=seed_candidates)
        ),
    )

    preview = asyncio.run(
        service.preview_from_message(
            SimpleNamespace(
                message="Can you suggest from the entire available candidate pool and tell me the best suited candidate for SVP Production in India?",
                run_if_ready=True,
            )
        )
    )

    assert preview.ready_to_run is True
    assert preview.request_preview is not None
    assert preview.request_preview.candidates[0].name == "Rohan Iyer"
    assert all(
        candidate.name != "Invented Candidate"
        for candidate in preview.request_preview.candidates
    )


def test_natural_language_service_rejects_out_of_domain_requests_before_intake() -> None:
    intake_runner = FakeIntakeRunner()
    service = NaturalLanguageDecisionService(
        intake_runner=intake_runner,
        decision_service=FakeDecisionService(),
        candidate_catalog_service=CandidateCatalogService(
            InMemoryCandidateCatalogRepository(seed_candidates=[])
        ),
    )

    preview = asyncio.run(
        service.preview_from_message(
            SimpleNamespace(
                message="Build me a python function that sorts a list of numbers.",
                run_if_ready=True,
            )
        )
    )

    assert preview.ready_to_run is False
    assert "Decision Twin only handles leadership hiring" in preview.assistant_message
    assert intake_runner.build_request_calls == 0
