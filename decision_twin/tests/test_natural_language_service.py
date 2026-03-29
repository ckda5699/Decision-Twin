from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from types import SimpleNamespace

from decision_twin.app.orchestration.natural_language_intake import NaturalLanguageIntakeResult
from decision_twin.app.schemas.decision import (
    AdaptedRoleOutput,
    DecisionRunRequest,
    DecisionRunResponse,
    RunStatus,
    ScenarioAnalysisOutput,
    ScenarioSignals,
    SourcingStrategyOutput,
    SourcingStrategyChannel,
    TraceMetadata,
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
