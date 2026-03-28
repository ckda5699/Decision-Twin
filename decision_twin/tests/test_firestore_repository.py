from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from decision_twin.app.schemas.decision import (
    AdaptedCompetencyWeight,
    AdaptedRoleOutput,
    CandidateEvaluationOutput,
    CandidateProfileInput,
    CandidateScoreBreakdown,
    CandidateSource,
    DecisionRunRequest,
    DecisionRunResponse,
    RankedCandidate,
    RoleInput,
    RunStatus,
    ScenarioAnalysisOutput,
    ScenarioInput,
    ScenarioSignals,
    SourcingOptionAssessment,
    SourcingStrategyChannel,
    SourcingStrategyOutput,
    SpeedQualityBalance,
    SpeedQualityTradeoff,
    TeamContextInput,
    TraceEvent,
    TraceMetadata,
)
from decision_twin.app.services.persistence import FirestoreDecisionRepository


@dataclass
class FakeSnapshot:
    data: dict | None

    @property
    def exists(self) -> bool:
        return self.data is not None

    def to_dict(self) -> dict:
        if self.data is None:
            raise RuntimeError("Snapshot has no data.")
        return self.data


class FakeDocumentRef:
    def __init__(self, client: "FakeFirestoreClient", path: tuple[str, ...]) -> None:
        self._client = client
        self._path = path

    def set(self, data: dict, merge: bool = False) -> None:
        existing = self._client._docs.get(self._path, {}) if merge else {}
        merged = dict(existing)
        merged.update(data)
        self._client._docs[self._path] = merged

    def update(self, data: dict) -> None:
        self.set(data, merge=True)

    def get(self) -> FakeSnapshot:
        return FakeSnapshot(self._client._docs.get(self._path))

    def collection(self, name: str) -> "FakeCollectionRef":
        return FakeCollectionRef(self._client, self._path + (name,))


class FakeCollectionRef:
    def __init__(
        self,
        client: "FakeFirestoreClient",
        path: tuple[str, ...],
        *,
        order_field: str | None = None,
        descending: bool = False,
        limit_count: int | None = None,
    ) -> None:
        self._client = client
        self._path = path
        self._order_field = order_field
        self._descending = descending
        self._limit_count = limit_count

    def document(self, document_id: str) -> FakeDocumentRef:
        return FakeDocumentRef(self._client, self._path + (document_id,))

    def order_by(self, field: str, direction: str | None = None) -> "FakeCollectionRef":
        return FakeCollectionRef(
            self._client,
            self._path,
            order_field=field,
            descending=(direction == "DESCENDING"),
            limit_count=self._limit_count,
        )

    def limit(self, count: int) -> "FakeCollectionRef":
        return FakeCollectionRef(
            self._client,
            self._path,
            order_field=self._order_field,
            descending=self._descending,
            limit_count=count,
        )

    def stream(self) -> list[FakeSnapshot]:
        target_depth = len(self._path) + 1
        rows = [
            FakeSnapshot(data)
            for path, data in self._client._docs.items()
            if path[: len(self._path)] == self._path and len(path) == target_depth
        ]
        if self._order_field:
            rows.sort(
                key=lambda item: item.to_dict().get(self._order_field),
                reverse=self._descending,
            )
        if self._limit_count is not None:
            rows = rows[: self._limit_count]
        return rows


class FakeBatch:
    def __init__(self) -> None:
        self._ops: list[tuple[str, FakeDocumentRef, dict]] = []

    def set(self, doc_ref: FakeDocumentRef, data: dict) -> None:
        self._ops.append(("set", doc_ref, data))

    def update(self, doc_ref: FakeDocumentRef, data: dict) -> None:
        self._ops.append(("update", doc_ref, data))

    def commit(self) -> None:
        for op, doc_ref, data in self._ops:
            if op == "set":
                doc_ref.set(data)
            else:
                doc_ref.update(data)


class FakeFirestoreClient:
    def __init__(self) -> None:
        self._docs: dict[tuple[str, ...], dict] = {}

    def collection(self, name: str) -> FakeCollectionRef:
        return FakeCollectionRef(self, (name,))

    def batch(self) -> FakeBatch:
        return FakeBatch()


def _sample_request() -> DecisionRunRequest:
    return DecisionRunRequest(
        role=RoleInput(
            title="VP Manufacturing",
            base_role_summary=(
                "Lead a manufacturing transformation program with operational stability "
                "constraints across EMEA plants."
            ),
            must_have_competencies=["plant operations", "stakeholder management"],
        ),
        scenario=ScenarioInput(
            title="Restructuring push",
            business_scenario=(
                "The business needs faster restructuring execution while protecting plant "
                "continuity and labor-sensitive operations."
            ),
        ),
        candidates=[
            CandidateProfileInput(
                id="cand-001",
                name="Anna Keller",
                source=CandidateSource.internal,
                headline="Operations leader",
                title="Director",
                years_experience=15,
                domain_experience=["automotive manufacturing"],
                leadership_experience=8,
                regions_exposed=["Germany"],
                notable_projects=["Plant turnaround"],
                strengths=["stakeholder management"],
                concerns=["less digital depth"],
                profile_summary=(
                    "Internal manufacturing leader with strong plant and stakeholder "
                    "credibility."
                ),
            )
        ],
        team_context=TeamContextInput(team_summary="Strong operations team."),
    )


def _sample_response(run_id: str) -> DecisionRunResponse:
    timestamp = datetime.now(timezone.utc)
    return DecisionRunResponse(
        run_id=run_id,
        status=RunStatus.completed,
        scenario_analysis=ScenarioAnalysisOutput(
            summary="High urgency with continuity risk.",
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
                )
            ],
            changes_summary="Role shifts toward faster execution while keeping continuity protected.",
        ),
        sourcing_strategy=SourcingStrategyOutput(
            recommended_strategy=SourcingStrategyChannel.internal,
            recommendation_label="Internal-first sourcing",
            summary="Internal-first sourcing is recommended.",
            recommendation_rationale="Continuity and speed favor internal.",
            recommended_next_step="Run an internal shortlist.",
            contingency_plan="Open an external hedge if needed.",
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
                    top_candidate_ids=["cand-001"],
                    rationale="Internal channel is strongest.",
                    watchouts=["Pipeline depth is thin."],
                )
            ],
            trigger_conditions=["High urgency increases the value of fast-start options."],
        ),
        candidate_evaluations=[
            CandidateEvaluationOutput(
                candidate_id="cand-001",
                candidate_name="Anna Keller",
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
                candidate_id="cand-001",
                candidate_name="Anna Keller",
                fit_score=81.4,
                rationale="Best overall blend of speed and continuity.",
            )
        ],
        tradeoffs=[],
        final_recommendation="Recommend the internal candidate.",
        explanation_summary="Internal continuity plus speed wins this scenario.",
        shortlisted_candidate_ids=["cand-001"],
        trace_events=[
            TraceEvent(
                stage="scenario_analysis",
                event_type="stage_output",
                timestamp=timestamp,
                payload={"summary": "High urgency with continuity risk."},
            )
        ],
        trace_metadata=TraceMetadata(
            workflow_version="decision_twin_mvp_v1",
            model="fake-model",
            persistence_backend="firestore",
            agent_order=["scenario_agent", "decision_agent"],
            run_started_at=timestamp,
            run_completed_at=timestamp,
            event_count=1,
        ),
    )


def test_firestore_repository_roundtrips_run_details() -> None:
    client = FakeFirestoreClient()
    repo = FirestoreDecisionRepository(client, collection_prefix="tests")
    request = _sample_request()
    response = _sample_response("run-123")

    async def _exercise() -> None:
        await repo.create_run(
            run_id="run-123",
            request=request,
            workflow_version="decision_twin_mvp_v1",
            model_name="fake-model",
        )
        await repo.save_output(
            run_id="run-123",
            response=response,
            trace_events=response.trace_events,
        )
        stored = await repo.get_run("run-123")
        listing = await repo.list_runs(limit=10)

        assert stored.run.persistence_backend == "firestore"
        assert stored.output_payload is not None
        assert stored.output_payload.final_recommendation == "Recommend the internal candidate."
        assert stored.trace_events[0].stage == "scenario_analysis"
        assert listing.runs[0].run_id == "run-123"
        assert listing.runs[0].persistence_backend == "firestore"

    import asyncio

    asyncio.run(_exercise())
