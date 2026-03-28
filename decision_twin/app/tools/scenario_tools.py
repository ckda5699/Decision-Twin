from __future__ import annotations

from typing import Any

from google.adk.tools import ToolContext

from decision_twin.app.agents.instructions import STATE_CONSTRAINTS, STATE_SCENARIO, STATE_TEAM_CONTEXT
from decision_twin.app.tools.shared import candidate_pool_summary, context_snapshot

URGENCY_KEYWORDS = {"urgent", "immediate", "asap", "delay", "deadline", "critical"}
TRANSFORMATION_KEYWORDS = {
    "transform",
    "transformation",
    "restructure",
    "turnaround",
    "change",
    "digital",
    "redesign",
}
CONTINUITY_KEYWORDS = {"continuity", "stability", "steady", "retain", "operational", "continuity"}
RISK_KEYWORDS = {"risk", "sensitive", "labor", "compliance", "disruption", "exposure"}
REGIONAL_KEYWORDS = {"regional", "multi-country", "emea", "global", "cross-border", "plants"}
SPEED_KEYWORDS = {"accelerate", "fast", "quick", "rapid", "short", "speed"}


def _keyword_hits(text: str, keywords: set[str]) -> list[str]:
    lowered = text.lower()
    return sorted([keyword for keyword in keywords if keyword in lowered])


def _estimate_signal(hit_count: int, offset: float = 0.25, step: float = 0.14) -> float:
    return round(min(0.95, offset + (hit_count * step)), 2)


def get_business_context_snapshot(tool_context: ToolContext) -> dict[str, Any]:
    """Returns the current role, scenario, team, and candidate context in one place."""

    return context_snapshot(tool_context.state)


def derive_scenario_signal_hints(tool_context: ToolContext) -> dict[str, Any]:
    """Produces deterministic keyword-based hints for scenario signal extraction."""

    scenario = tool_context.state.get(STATE_SCENARIO, {})
    constraints = tool_context.state.get(STATE_CONSTRAINTS, {})
    team_context = tool_context.state.get(STATE_TEAM_CONTEXT, {})

    combined_text = " ".join(
        [
            str(scenario.get("title", "")),
            str(scenario.get("business_scenario", "")),
            str(constraints.get("notes", "")),
            " ".join(team_context.get("current_priorities", [])),
            " ".join(team_context.get("constraints", [])),
        ]
    )
    hits = {
        "urgency": _keyword_hits(combined_text, URGENCY_KEYWORDS),
        "transformation_pressure": _keyword_hits(combined_text, TRANSFORMATION_KEYWORDS),
        "continuity_need": _keyword_hits(combined_text, CONTINUITY_KEYWORDS),
        "operational_risk": _keyword_hits(combined_text, RISK_KEYWORDS),
        "regional_complexity": _keyword_hits(combined_text, REGIONAL_KEYWORDS),
        "speed_priority": _keyword_hits(combined_text, SPEED_KEYWORDS),
    }
    return {
        "keyword_hits": hits,
        "heuristic_signal_estimates": {
            signal: _estimate_signal(len(values)) for signal, values in hits.items()
        },
    }


def summarize_candidate_pool(tool_context: ToolContext) -> dict[str, Any]:
    """Summarizes the current candidate pool to ground scenario interpretation."""

    return candidate_pool_summary(tool_context.state)
