from __future__ import annotations

from google.adk.agents import SequentialAgent

from decision_twin.app.agents.input_gateway_agent import DecisionTwinInputGatewayAgent
from decision_twin.app.agents.response_builder_agent import DecisionTwinResponseBuilderAgent
from decision_twin.app.agents.workflow import DecisionTwinWorkflowFactory
from decision_twin.app.core.config import get_settings
from decision_twin.app.orchestration.result_assembler import DecisionResultAssembler
from decision_twin.app.services.scoring import CandidateScoringService
from decision_twin.app.services.sourcing import SourcingStrategyService


def build_adk_web_root_agent() -> SequentialAgent:
    """Builds the ADK Web root agent for local workflow visualization."""

    settings = get_settings()
    scoring_service = CandidateScoringService()
    sourcing_service = SourcingStrategyService()
    workflow = DecisionTwinWorkflowFactory(
        settings=settings,
        scoring_service=scoring_service,
        sourcing_service=sourcing_service,
    ).build_interactive_workflow()
    assembler = DecisionResultAssembler(
        settings=settings,
        scoring_service=scoring_service,
        sourcing_service=sourcing_service,
    )

    return SequentialAgent(
        name="decision_twin_orchestrator",
        description=(
            "Describe the role, business scenario, and candidates in chat or paste "
            "a Decision Twin JSON request to run the full multi-agent workflow."
        ),
        sub_agents=[
            DecisionTwinInputGatewayAgent(
                name="input_gateway_agent",
                description="Accepts JSON directly and otherwise hands the turn to conversational intake.",
            ),
            workflow,
            DecisionTwinResponseBuilderAgent(
                name="response_builder_agent",
                description="Infrastructure formatter that assembles the final Decision Twin response payload.",
                assembler=assembler,
            ),
        ],
    )
