from __future__ import annotations

from google.adk.agents import LlmAgent, SequentialAgent
from google.genai import types

from decision_twin.app.agents.instructions import (
    STATE_ADAPTED_ROLE,
    STATE_CANDIDATE_NARRATIVES,
    STATE_DECISION_NARRATIVE,
    build_intake_instruction,
    STATE_SCENARIO_ANALYSIS,
    build_candidate_evaluation_instruction,
    build_candidate_evaluation_repair_instruction,
    build_decision_instruction,
    build_decision_repair_instruction,
    build_jd_adaptation_instruction,
    build_scenario_instruction,
)
from decision_twin.app.agents.scoring_agent import DeterministicScoringAgent
from decision_twin.app.agents.sourcing_agent import DeterministicSourcingStrategyAgent
from decision_twin.app.agents.readiness_gate_agent import DecisionRunReadinessGateAgent
from decision_twin.app.core.config import Settings
from decision_twin.app.llm.model_factory import build_openrouter_model
from decision_twin.app.schemas.decision import (
    AdaptedRoleOutput,
    CandidateEvaluationNarrativeBatch,
    DecisionNarrativeOutput,
    ScenarioAnalysisOutput,
)
from decision_twin.app.agents.candidate_evaluation_agent import (
    RetryableCandidateEvaluationAgent,
)
from decision_twin.app.agents.decision_narrative_agent import (
    RepairableDecisionNarrativeAgent,
)
from decision_twin.app.services.scoring import CandidateScoringService
from decision_twin.app.services.sourcing import SourcingStrategyService
from decision_twin.app.tools.candidate_tools import (
    compare_candidate_tradeoffs,
    get_candidate_evidence_bundle,
    get_candidate_score_cards,
)
from decision_twin.app.tools.decision_tools import (
    build_tradeoff_matrix,
    check_constraint_alignment,
    get_ranked_candidate_pack,
    get_sourcing_strategy_snapshot,
)
from decision_twin.app.tools.intake_tools import (
    apply_request_patch,
    build_request_preview,
    get_current_request_draft,
)
from decision_twin.app.tools.jd_adaptation_tools import (
    get_role_baseline,
    get_scenario_priority_nudges,
    recommend_competency_weight_shifts,
)
from decision_twin.app.tools.scenario_tools import (
    derive_scenario_signal_hints,
    get_business_context_snapshot,
    summarize_candidate_pool,
)


class DecisionTwinWorkflowFactory:
    """Builds the ADK workflow graph for the MVP."""

    def __init__(
        self,
        *,
        settings: Settings,
        scoring_service: CandidateScoringService,
        sourcing_service: SourcingStrategyService,
    ) -> None:
        self._settings = settings
        self._scoring_service = scoring_service
        self._sourcing_service = sourcing_service

    def build_analysis_team(self) -> SequentialAgent:
        model = build_openrouter_model(self._settings)
        generation_config = types.GenerateContentConfig(
            temperature=self._settings.model_temperature,
            response_mime_type="application/json",
        )

        scenario_agent = LlmAgent(
            name="scenario_agent",
            description="Extracts structured scenario signals from the business context.",
            model=model,
            instruction=build_scenario_instruction,
            tools=[
                get_business_context_snapshot,
                derive_scenario_signal_hints,
                summarize_candidate_pool,
            ],
            output_schema=ScenarioAnalysisOutput,
            output_key=STATE_SCENARIO_ANALYSIS,
            include_contents="none",
            generate_content_config=generation_config,
        )

        jd_adaptation_agent = LlmAgent(
            name="jd_adaptation_agent",
            description="Adapts role priorities and competency weights to the scenario.",
            model=model,
            instruction=build_jd_adaptation_instruction,
            tools=[
                get_role_baseline,
                get_scenario_priority_nudges,
                recommend_competency_weight_shifts,
            ],
            output_schema=AdaptedRoleOutput,
            output_key=STATE_ADAPTED_ROLE,
            include_contents="none",
            generate_content_config=generation_config,
        )

        deterministic_scoring_agent = DeterministicScoringAgent(
            name="deterministic_scoring_agent",
            description="Computes deterministic candidate score cards from structured evidence.",
            scoring_service=self._scoring_service,
        )

        sourcing_strategy_agent = DeterministicSourcingStrategyAgent(
            name="sourcing_strategy_agent",
            description=(
                "Computes deterministic internal-versus-external sourcing strategy guidance "
                "from the scored candidate pipeline."
            ),
            sourcing_service=self._sourcing_service,
        )

        candidate_evaluation_llm_agent = LlmAgent(
            name="candidate_evaluation_agent",
            description="Adds evidence-backed narrative interpretation to the score cards.",
            model=model,
            instruction=build_candidate_evaluation_instruction,
            tools=[
                get_candidate_score_cards,
                get_candidate_evidence_bundle,
                compare_candidate_tradeoffs,
            ],
            output_schema=CandidateEvaluationNarrativeBatch,
            output_key=STATE_CANDIDATE_NARRATIVES,
            include_contents="none",
            generate_content_config=generation_config,
        )
        candidate_evaluation_repair_agent = LlmAgent(
            name="candidate_evaluation_repair_agent",
            description="Repairs partial or invalid candidate narrative batches.",
            model=model,
            instruction=build_candidate_evaluation_repair_instruction,
            tools=[
                get_candidate_score_cards,
                get_candidate_evidence_bundle,
                compare_candidate_tradeoffs,
            ],
            output_schema=CandidateEvaluationNarrativeBatch,
            output_key=STATE_CANDIDATE_NARRATIVES,
            include_contents="none",
            generate_content_config=generation_config,
        )
        candidate_evaluation_agent = RetryableCandidateEvaluationAgent(
            name="candidate_evaluation_supervisor_agent",
            description=(
                "Runs candidate narrative generation, repairs partial outputs, and "
                "falls back deterministically when coverage is still incomplete."
            ),
            delegate_agent=candidate_evaluation_llm_agent,
            repair_agent=candidate_evaluation_repair_agent,
            scoring_service=self._scoring_service,
        )

        decision_llm_agent = LlmAgent(
            name="decision_agent",
            description="Explains the final shortlist, ranking logic, and trade-offs.",
            model=model,
            instruction=build_decision_instruction,
            tools=[
                get_ranked_candidate_pack,
                build_tradeoff_matrix,
                check_constraint_alignment,
                get_sourcing_strategy_snapshot,
            ],
            output_schema=DecisionNarrativeOutput,
            output_key=STATE_DECISION_NARRATIVE,
            include_contents="none",
            generate_content_config=generation_config,
        )
        decision_repair_agent = LlmAgent(
            name="decision_repair_agent",
            description="Repairs partial or invalid final decision outputs.",
            model=model,
            instruction=build_decision_repair_instruction,
            tools=[
                get_ranked_candidate_pack,
                build_tradeoff_matrix,
                check_constraint_alignment,
                get_sourcing_strategy_snapshot,
            ],
            output_schema=DecisionNarrativeOutput,
            output_key=STATE_DECISION_NARRATIVE,
            include_contents="none",
            generate_content_config=generation_config,
        )
        decision_agent = RepairableDecisionNarrativeAgent(
            name="decision_supervisor_agent",
            description=(
                "Runs the final decision narrative stage, repairs partial outputs, "
                "and falls back deterministically when needed."
            ),
            delegate_agent=decision_llm_agent,
            repair_agent=decision_repair_agent,
            scoring_service=self._scoring_service,
            default_shortlist_size=self._settings.default_shortlist_size,
        )

        analysis_team = SequentialAgent(
            name="decision_analysis_team",
            description=(
                "Runs the core scenario, adaptation, scoring, sourcing, evaluation, "
                "and decision stages."
            ),
            sub_agents=[
                scenario_agent,
                jd_adaptation_agent,
                deterministic_scoring_agent,
                sourcing_strategy_agent,
                candidate_evaluation_agent,
                decision_agent,
            ],
        )
        return analysis_team

    def build_interactive_workflow(self) -> SequentialAgent:
        model = build_openrouter_model(self._settings)
        intake_generation_config = types.GenerateContentConfig(
            temperature=0.1,
        )

        intake_agent = LlmAgent(
            name="intake_agent",
            description=(
                "Collects natural-language user input, updates the request draft, and "
                "asks for clarification only when essential fields are still missing."
            ),
            model=model,
            instruction=build_intake_instruction,
            tools=[
                get_current_request_draft,
                apply_request_patch,
                build_request_preview,
            ],
            generate_content_config=intake_generation_config,
        )

        return SequentialAgent(
            name="decision_twin_workflow",
            description="Decision Twin chat intake plus the core multi-agent decision pipeline.",
            sub_agents=[
                intake_agent,
                DecisionRunReadinessGateAgent(
                    name="readiness_gate_agent",
                    description="Infrastructure gate that pauses execution until the draft is runnable.",
                ),
                self.build_analysis_team(),
            ],
        )

    def build_intake_workflow(self) -> SequentialAgent:
        model = build_openrouter_model(self._settings)
        intake_generation_config = types.GenerateContentConfig(
            temperature=0.1,
        )

        intake_agent = LlmAgent(
            name="intake_agent",
            description=(
                "Collects natural-language user input, updates the request draft, and "
                "asks for clarification only when essential fields are still missing."
            ),
            model=model,
            instruction=build_intake_instruction,
            tools=[
                get_current_request_draft,
                apply_request_patch,
                build_request_preview,
            ],
            generate_content_config=intake_generation_config,
        )

        return SequentialAgent(
            name="decision_twin_intake_workflow",
            description=(
                "Decision Twin natural-language intake workflow that converts chat input "
                "into a runnable structured request preview."
            ),
            sub_agents=[
                intake_agent,
                DecisionRunReadinessGateAgent(
                    name="readiness_gate_agent",
                    description="Infrastructure gate that marks whether the draft is runnable.",
                ),
            ],
        )
