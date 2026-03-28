from __future__ import annotations

from typing import Any

from google.adk.tools import ToolContext

from decision_twin.app.agents.instructions import (
    STATE_CANDIDATE_NARRATIVES,
    STATE_CONSTRAINTS,
    STATE_SCORE_CARDS,
    STATE_SOURCING_STRATEGY,
)
from decision_twin.app.tools.shared import merged_candidate_material


def get_ranked_candidate_pack(tool_context: ToolContext) -> dict[str, Any]:
    """Returns the candidate pack used for final ranking and recommendation."""

    score_cards = tool_context.state.get(STATE_SCORE_CARDS, [])
    ranked = (
        sorted(score_cards, key=lambda item: item.get("fit_score", 0), reverse=True)
        if isinstance(score_cards, list)
        else []
    )
    return {
        "ranked_score_cards": ranked,
        "candidate_material": merged_candidate_material(tool_context.state),
        "constraints": dict(tool_context.state.get(STATE_CONSTRAINTS, {})),
    }


def build_tradeoff_matrix(tool_context: ToolContext) -> dict[str, Any]:
    """Builds a compact trade-off view across the top ranked candidates."""

    score_cards = tool_context.state.get(STATE_SCORE_CARDS, [])
    if not isinstance(score_cards, list):
        return {"tradeoff_matrix": []}

    ranked = sorted(score_cards, key=lambda item: item.get("fit_score", 0), reverse=True)[:3]
    matrix: list[dict[str, Any]] = []
    for item in ranked:
        breakdown = item.get("score_breakdown", {})
        matrix.append(
            {
                "candidate_id": item.get("candidate_id"),
                "candidate_name": item.get("candidate_name"),
                "fit_score": item.get("fit_score"),
                "execution_speed": breakdown.get("execution_speed"),
                "continuity_value": breakdown.get("continuity_value"),
                "scenario_readiness": breakdown.get("scenario_readiness"),
                "evidence_quality": breakdown.get("evidence_quality"),
            }
        )
    return {"tradeoff_matrix": matrix}


def check_constraint_alignment(tool_context: ToolContext) -> dict[str, Any]:
    """Checks how the current ranked candidates align with shortlist and sourcing constraints."""

    constraints = dict(tool_context.state.get(STATE_CONSTRAINTS, {}))
    score_cards = tool_context.state.get(STATE_SCORE_CARDS, [])
    narratives_payload = tool_context.state.get(STATE_CANDIDATE_NARRATIVES, {})
    shortlist_size = int(constraints.get("shortlist_size", 5))
    ranked = (
        sorted(score_cards, key=lambda item: item.get("fit_score", 0), reverse=True)[:shortlist_size]
        if isinstance(score_cards, list)
        else []
    )
    top_sources = [item.get("source") for item in ranked]
    return {
        "shortlist_size": shortlist_size,
        "prioritize_internal_candidates": bool(
            constraints.get("prioritize_internal_candidates", False)
        ),
        "shortlisted_candidate_ids": [item.get("candidate_id") for item in ranked],
        "shortlist_sources": top_sources,
        "narratives_available": bool(
            isinstance(narratives_payload, dict) and narratives_payload.get("narratives")
        ),
    }


def get_sourcing_strategy_snapshot(tool_context: ToolContext) -> dict[str, Any]:
    """Returns the deterministic sourcing-strategy recommendation for final decision framing."""

    sourcing_strategy = tool_context.state.get(STATE_SOURCING_STRATEGY, {})
    if not isinstance(sourcing_strategy, dict):
        sourcing_strategy = {}
    return {"sourcing_strategy": sourcing_strategy}
