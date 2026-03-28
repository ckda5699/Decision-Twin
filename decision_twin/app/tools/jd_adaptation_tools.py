from __future__ import annotations

from typing import Any

from google.adk.tools import ToolContext

from decision_twin.app.agents.instructions import STATE_ROLE, STATE_SCENARIO_ANALYSIS


def get_role_baseline(tool_context: ToolContext) -> dict[str, Any]:
    """Returns the base role profile before scenario adaptation."""

    return dict(tool_context.state.get(STATE_ROLE, {}))


def get_scenario_priority_nudges(tool_context: ToolContext) -> dict[str, Any]:
    """Returns high-level priority nudges derived from scenario signals."""

    scenario_analysis = tool_context.state.get(STATE_SCENARIO_ANALYSIS, {})
    signals = scenario_analysis.get("signals", {}) if isinstance(scenario_analysis, dict) else {}
    priorities: list[str] = []
    if signals.get("transformation_pressure", 0) >= 0.7:
        priorities.append("Increase change leadership and transformation governance weight.")
    if signals.get("continuity_need", 0) >= 0.65:
        priorities.append("Preserve operational continuity and internal stakeholder trust.")
    if signals.get("speed_priority", 0) >= 0.7 or signals.get("urgency", 0) >= 0.7:
        priorities.append("Favor faster mobilization and lower onboarding drag.")
    if signals.get("regional_complexity", 0) >= 0.65:
        priorities.append("Increase cross-region coordination and multi-stakeholder capability.")
    if signals.get("operational_risk", 0) >= 0.65:
        priorities.append("Protect delivery stability and risk management discipline.")
    return {
        "scenario_summary": scenario_analysis.get("summary"),
        "priority_nudges": priorities or ["Keep the role balanced against the base role definition."],
    }


def recommend_competency_weight_shifts(tool_context: ToolContext) -> dict[str, Any]:
    """Suggests defensible competency weight shifts from base role inputs and scenario signals."""

    role = tool_context.state.get(STATE_ROLE, {})
    scenario_analysis = tool_context.state.get(STATE_SCENARIO_ANALYSIS, {})
    signals = scenario_analysis.get("signals", {}) if isinstance(scenario_analysis, dict) else {}
    competencies = (
        role.get("must_have_competencies", [])
        + role.get("nice_to_have_competencies", [])
        + list(role.get("base_competency_weights", {}).keys())
    )
    suggestions: list[dict[str, Any]] = []
    for competency in competencies:
        lowered = competency.lower()
        shift = "hold"
        reason = "No strong scenario-driven shift detected."
        if any(token in lowered for token in ["transform", "change", "digital", "governance"]):
            if signals.get("transformation_pressure", 0) >= 0.65:
                shift = "increase"
                reason = "Transformation pressure is elevated in the current scenario."
        elif any(token in lowered for token in ["operation", "continuity", "delivery", "quality"]):
            if signals.get("continuity_need", 0) >= 0.65 or signals.get("operational_risk", 0) >= 0.65:
                shift = "increase"
                reason = "Continuity and operational risk are both meaningful decision drivers."
        elif any(token in lowered for token in ["stakeholder", "region", "cross", "coordination"]):
            if signals.get("regional_complexity", 0) >= 0.6:
                shift = "increase"
                reason = "Regional complexity raises the value of stakeholder and coordination depth."
        suggestions.append({"competency": competency, "recommended_shift": shift, "reason": reason})
    return {"weight_shift_suggestions": suggestions[:8]}
