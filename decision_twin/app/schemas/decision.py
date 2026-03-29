from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class StrictModel(BaseModel):
    """Base schema with strict field handling."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)


def _clamp(value: float, minimum: float, maximum: float) -> float:
    return max(minimum, min(maximum, round(float(value), 4)))


class CandidateSource(str, Enum):
    internal = "internal"
    external = "external"


class RunStatus(str, Enum):
    running = "running"
    completed = "completed"
    failed = "failed"


class SpeedQualityBalance(str, Enum):
    speed_leaning = "speed_leaning"
    balanced = "balanced"
    quality_leaning = "quality_leaning"


class SourcingStrategyChannel(str, Enum):
    internal = "internal"
    external = "external"
    blended = "blended"


class HealthResponse(StrictModel):
    status: str
    version: str
    timestamp: datetime


class RoleInput(StrictModel):
    role_id: str | None = None
    title: str = Field(min_length=2)
    level: str | None = None
    department: str | None = None
    location: str | None = None
    base_role_summary: str = Field(min_length=20)
    must_have_competencies: list[str] = Field(default_factory=list)
    nice_to_have_competencies: list[str] = Field(default_factory=list)
    base_competency_weights: dict[str, float] = Field(default_factory=dict)
    success_outcomes: list[str] = Field(default_factory=list)

    @field_validator("base_competency_weights")
    @classmethod
    def validate_competency_weights(
        cls, value: dict[str, float]
    ) -> dict[str, float]:
        for competency, weight in value.items():
            if weight < 0:
                raise ValueError(f"Weight for competency '{competency}' must be non-negative.")
        return value


class ScenarioInput(StrictModel):
    scenario_id: str | None = None
    title: str | None = None
    business_scenario: str = Field(min_length=20)
    business_unit: str | None = None
    region: str | None = None
    time_horizon: str | None = None


class DecisionConstraints(StrictModel):
    shortlist_size: int = Field(default=5, ge=1, le=10)
    hiring_window_days: int | None = Field(default=None, ge=1, le=365)
    target_start_days: int | None = Field(default=None, ge=1, le=365)
    prioritize_internal_candidates: bool = False
    mandatory_competencies: list[str] = Field(default_factory=list)
    require_regional_experience: list[str] = Field(default_factory=list)
    notes: str | None = None


class TeamContextInput(StrictModel):
    team_summary: str | None = None
    leadership_gaps: list[str] = Field(default_factory=list)
    current_priorities: list[str] = Field(default_factory=list)
    regions_covered: list[str] = Field(default_factory=list)
    constraints: list[str] = Field(default_factory=list)


class CandidateProfileInput(StrictModel):
    id: str = Field(min_length=1)
    name: str = Field(min_length=2)
    source: CandidateSource
    headline: str | None = None
    title: str | None = None
    years_experience: float = Field(ge=0, le=60)
    domain_experience: list[str] = Field(default_factory=list)
    leadership_experience: float = Field(default=0, ge=0, le=50)
    regions_exposed: list[str] = Field(default_factory=list)
    notable_projects: list[str] = Field(default_factory=list)
    strengths: list[str] = Field(default_factory=list)
    concerns: list[str] = Field(default_factory=list)
    profile_summary: str = Field(min_length=10)


class DecisionRunRequest(StrictModel):
    role: RoleInput
    scenario: ScenarioInput
    candidates: list[CandidateProfileInput] = Field(default_factory=list, max_length=20)
    candidate_ids: list[str] = Field(default_factory=list, max_length=20)
    constraints: DecisionConstraints | None = None
    team_context: TeamContextInput | None = None

    @model_validator(mode="after")
    def validate_candidate_input(self) -> "DecisionRunRequest":
        if not self.candidates and not self.candidate_ids:
            raise ValueError("Provide at least one inline candidate or candidate_id.")
        combined_count = len(self.candidates) + len(
            [candidate_id for candidate_id in self.candidate_ids if candidate_id]
        )
        if combined_count > 20:
            raise ValueError("A decision run can include at most 20 candidates in total.")
        return self


class ScenarioSignals(StrictModel):
    urgency: float = Field(ge=0, le=1)
    transformation_pressure: float = Field(ge=0, le=1)
    continuity_need: float = Field(ge=0, le=1)
    operational_risk: float = Field(ge=0, le=1)
    regional_complexity: float = Field(ge=0, le=1)
    speed_priority: float = Field(ge=0, le=1)

    @field_validator("*", mode="before")
    @classmethod
    def clamp_signal(cls, value: float) -> float:
        return _clamp(float(value), 0.0, 1.0)


class ScenarioAnalysisOutput(StrictModel):
    summary: str
    extracted_factors: list[str] = Field(default_factory=list)
    signals: ScenarioSignals


class AdaptedCompetencyWeight(StrictModel):
    competency: str
    weight: float = Field(ge=0, le=1)
    rationale: str

    @field_validator("weight", mode="before")
    @classmethod
    def clamp_weight(cls, value: float) -> float:
        return _clamp(float(value), 0.0, 1.0)


class AdaptedRoleOutput(StrictModel):
    adapted_role_summary: str
    adapted_priorities: list[str] = Field(default_factory=list)
    competency_weights: list[AdaptedCompetencyWeight] = Field(default_factory=list)
    changes_summary: str


class CandidateScoreBreakdown(StrictModel):
    role_alignment: float = Field(ge=0, le=100)
    leadership_relevance: float = Field(ge=0, le=100)
    domain_relevance: float = Field(ge=0, le=100)
    scenario_readiness: float = Field(ge=0, le=100)
    execution_speed: float = Field(ge=0, le=100)
    continuity_value: float = Field(ge=0, le=100)
    evidence_quality: float = Field(ge=0, le=100)

    @field_validator("*", mode="before")
    @classmethod
    def clamp_score(cls, value: float) -> float:
        return _clamp(float(value), 0.0, 100.0)


class DeterministicCandidateScoreCard(StrictModel):
    candidate_id: str
    candidate_name: str
    source: CandidateSource
    fit_score: float = Field(ge=0, le=100)
    score_breakdown: CandidateScoreBreakdown
    speed_quality_balance: SpeedQualityBalance
    evidence_signals: list[str] = Field(default_factory=list)

    @field_validator("fit_score", mode="before")
    @classmethod
    def clamp_fit_score(cls, value: float) -> float:
        return _clamp(float(value), 0.0, 100.0)


class CandidateEvaluationNarrative(StrictModel):
    candidate_id: str = Field(min_length=1)
    strengths: list[str] = Field(default_factory=list)
    risks_or_gaps: list[str] = Field(default_factory=list)
    evidence_summary: str = Field(min_length=1)
    speed_vs_quality_tradeoff: str = Field(min_length=1)
    decision_note: str = Field(min_length=1)


class CandidateEvaluationNarrativeBatch(StrictModel):
    narratives: list[CandidateEvaluationNarrative] = Field(default_factory=list)


class SpeedQualityTradeoff(StrictModel):
    orientation: SpeedQualityBalance
    speed_score: float = Field(ge=0, le=100)
    quality_score: float = Field(ge=0, le=100)
    summary: str

    @field_validator("speed_score", "quality_score", mode="before")
    @classmethod
    def clamp_tradeoff_score(cls, value: float) -> float:
        return _clamp(float(value), 0.0, 100.0)


class CandidateEvaluationOutput(StrictModel):
    candidate_id: str
    candidate_name: str
    source: CandidateSource
    fit_score: float = Field(ge=0, le=100)
    score_breakdown: CandidateScoreBreakdown
    strengths: list[str] = Field(default_factory=list)
    risks_or_gaps: list[str] = Field(default_factory=list)
    evidence_summary: str
    speed_vs_quality: SpeedQualityTradeoff
    decision_note: str

    @field_validator("fit_score", mode="before")
    @classmethod
    def clamp_eval_fit_score(cls, value: float) -> float:
        return _clamp(float(value), 0.0, 100.0)


class SourcingOptionAssessment(StrictModel):
    channel: SourcingStrategyChannel
    speed_score: float = Field(ge=0, le=100)
    cost_score: float = Field(ge=0, le=100)
    risk_score: float = Field(ge=0, le=100)
    pipeline_strength: float = Field(ge=0, le=100)
    overall_score: float = Field(ge=0, le=100)
    candidate_count: int = Field(ge=0)
    avg_top_fit_score: float = Field(ge=0, le=100)
    top_candidate_ids: list[str] = Field(default_factory=list)
    rationale: str
    watchouts: list[str] = Field(default_factory=list)

    @field_validator(
        "speed_score",
        "cost_score",
        "risk_score",
        "pipeline_strength",
        "overall_score",
        "avg_top_fit_score",
        mode="before",
    )
    @classmethod
    def clamp_assessment_score(cls, value: float) -> float:
        return _clamp(float(value), 0.0, 100.0)


class SourcingStrategyOutput(StrictModel):
    recommended_strategy: SourcingStrategyChannel
    recommendation_label: str
    summary: str
    recommendation_rationale: str
    recommended_next_step: str
    contingency_plan: str
    option_scorecards: list[SourcingOptionAssessment] = Field(default_factory=list)
    trigger_conditions: list[str] = Field(default_factory=list)


class DecisionTradeoffItem(StrictModel):
    title: str = Field(min_length=1)
    summary: str = Field(min_length=1)


class RankingRationaleItem(StrictModel):
    candidate_id: str = Field(min_length=1)
    rationale: str = Field(min_length=1)


class DecisionNarrativeOutput(StrictModel):
    recommended_candidate_id: str = Field(min_length=1)
    shortlist_candidate_ids: list[str] = Field(default_factory=list, min_length=1)
    shortlist_summary: str = Field(min_length=1)
    tradeoffs: list[DecisionTradeoffItem] = Field(default_factory=list)
    ranking_rationale: list[RankingRationaleItem] = Field(default_factory=list)
    final_recommendation: str = Field(min_length=1)
    explanation_summary: str = Field(min_length=1)

    @model_validator(mode="after")
    def validate_semantic_completeness(self) -> "DecisionNarrativeOutput":
        shortlist = [candidate_id for candidate_id in self.shortlist_candidate_ids if candidate_id]
        if not shortlist:
            raise ValueError("Decision narrative must contain at least one shortlist candidate.")
        if self.recommended_candidate_id not in shortlist:
            raise ValueError("Recommended candidate must be included in shortlist_candidate_ids.")
        if not self.ranking_rationale:
            raise ValueError("Decision narrative must include ranking_rationale entries.")
        if not self.tradeoffs:
            raise ValueError("Decision narrative must include at least one tradeoff.")
        return self


class RankedCandidate(StrictModel):
    rank: int = Field(ge=1)
    candidate_id: str
    candidate_name: str
    fit_score: float = Field(ge=0, le=100)
    rationale: str

    @field_validator("fit_score", mode="before")
    @classmethod
    def clamp_rank_score(cls, value: float) -> float:
        return _clamp(float(value), 0.0, 100.0)


class TraceEvent(StrictModel):
    stage: str
    event_type: str
    timestamp: datetime
    payload: dict[str, Any]


class TraceMetadata(StrictModel):
    workflow_version: str
    model: str
    persistence_backend: str | None = None
    agent_order: list[str]
    run_started_at: datetime
    run_completed_at: datetime
    event_count: int = Field(ge=0)


class DecisionRunResponse(StrictModel):
    run_id: str
    status: RunStatus
    scenario_analysis: ScenarioAnalysisOutput
    adapted_role: AdaptedRoleOutput
    sourcing_strategy: SourcingStrategyOutput
    candidate_evaluations: list[CandidateEvaluationOutput]
    ranking: list[RankedCandidate]
    tradeoffs: list[DecisionTradeoffItem]
    final_recommendation: str
    explanation_summary: str
    shortlisted_candidate_ids: list[str]
    trace_events: list[TraceEvent]
    trace_metadata: TraceMetadata


class DecisionRunRecord(StrictModel):
    run_id: str
    status: RunStatus
    workflow_version: str
    model_name: str
    persistence_backend: str | None = None
    role_title: str
    scenario_title: str | None = None
    error_message: str | None = None
    created_at: datetime
    updated_at: datetime


class StoredDecisionRunResponse(StrictModel):
    run: DecisionRunRecord
    input_payload: DecisionRunRequest
    output_payload: DecisionRunResponse | None = None
    trace_events: list[TraceEvent] = Field(default_factory=list)


class DecisionRunListResponse(StrictModel):
    runs: list[DecisionRunRecord] = Field(default_factory=list)


class CandidateCatalogListResponse(StrictModel):
    total_candidates: int = Field(ge=0)
    returned_count: int = Field(ge=0)
    candidates: list[CandidateProfileInput] = Field(default_factory=list)


class OpenRoleStatus(str, Enum):
    pending_analysis = "pending_analysis"
    in_review = "in_review"
    active = "active"
    closed = "closed"
    archived = "archived"


class OpenRoleRoleInput(RoleInput):
    region: str | None = None
    time_horizon: str | None = None


class OpenRoleRecord(StrictModel):
    requisition_id: str = Field(min_length=1)
    created_at: datetime
    created_by: str = Field(min_length=1)
    status: OpenRoleStatus = OpenRoleStatus.pending_analysis
    role: OpenRoleRoleInput
    scenario: ScenarioInput
    constraints: DecisionConstraints | None = None
    team_context: TeamContextInput | None = None
    candidates: list[CandidateProfileInput] = Field(default_factory=list, max_length=100)

    @model_validator(mode="after")
    def validate_unique_candidates(self) -> "OpenRoleRecord":
        candidate_ids = [candidate.id for candidate in self.candidates]
        if len(candidate_ids) != len(set(candidate_ids)):
            raise ValueError("Open role candidates must have unique ids.")
        return self


class OpenRoleSummary(StrictModel):
    requisition_id: str
    created_at: datetime
    created_by: str
    status: OpenRoleStatus
    role_id: str | None = None
    title: str
    level: str | None = None
    department: str | None = None
    location: str | None = None
    region: str | None = None
    candidate_count: int = Field(ge=0)


class OpenRoleListResponse(StrictModel):
    total_roles: int = Field(ge=0)
    returned_count: int = Field(ge=0)
    roles: list[OpenRoleSummary] = Field(default_factory=list)


class OpenRoleDeleteResponse(StrictModel):
    deleted: bool
    requisition_id: str


class DecisionCompareRequest(StrictModel):
    role: RoleInput
    scenarios: list[ScenarioInput] = Field(min_length=2, max_length=5)
    candidates: list[CandidateProfileInput] = Field(default_factory=list, max_length=20)
    candidate_ids: list[str] = Field(default_factory=list, max_length=20)
    constraints: DecisionConstraints | None = None
    team_context: TeamContextInput | None = None

    @model_validator(mode="after")
    def validate_candidate_input(self) -> "DecisionCompareRequest":
        if not self.candidates and not self.candidate_ids:
            raise ValueError("Provide at least one inline candidate or candidate_id.")
        combined_count = len(self.candidates) + len(
            [candidate_id for candidate_id in self.candidate_ids if candidate_id]
        )
        if combined_count > 20:
            raise ValueError("A comparison request can include at most 20 candidates in total.")
        return self


class ScenarioComparisonItem(StrictModel):
    scenario_title: str | None = None
    run_id: str
    recommended_candidate_id: str
    recommended_candidate_name: str
    top_score: float = Field(ge=0, le=100)
    explanation_summary: str

    @field_validator("top_score", mode="before")
    @classmethod
    def clamp_top_score(cls, value: float) -> float:
        return _clamp(float(value), 0.0, 100.0)


class DecisionCompareResponse(StrictModel):
    comparisons: list[ScenarioComparisonItem]
    summary: str


class BriefingSection(StrictModel):
    title: str
    content: str


class DecisionBriefingResponse(StrictModel):
    run_id: str
    status: RunStatus
    generated_at: datetime
    executive_brief: str
    sections: list[BriefingSection] = Field(default_factory=list)


class DashboardTraceStage(StrictModel):
    stage: str
    status: str
    timestamp: datetime
    highlights: list[str] = Field(default_factory=list)
    payload: dict[str, Any]


class DashboardTraceResponse(StrictModel):
    run_id: str
    status: RunStatus
    generated_at: datetime
    stage_summaries: list[DashboardTraceStage] = Field(default_factory=list)
    ranking_snapshot: list[RankedCandidate] = Field(default_factory=list)
    sourcing_strategy: SourcingStrategyOutput | None = None
    trace_events: list[TraceEvent] = Field(default_factory=list)


class WorkflowExecutionResult(StrictModel):
    response: DecisionRunResponse
    trace_events: list[TraceEvent]


class NaturalLanguageDecisionRequest(StrictModel):
    message: str = Field(min_length=10)
    run_if_ready: bool = True


class NaturalLanguageDecisionResponse(StrictModel):
    ready_to_run: bool
    assistant_message: str
    missing_information: list[str] = Field(default_factory=list)
    defaults_applied: list[str] = Field(default_factory=list)
    request_preview: DecisionRunRequest | None = None
    result: DecisionRunResponse | None = None
