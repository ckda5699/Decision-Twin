from __future__ import annotations

from typing import Any

from google.adk.tools import ToolContext

from decision_twin.app.agents.instructions import (
    STATE_ADAPTED_ROLE,
    STATE_CANDIDATES,
    STATE_SCORE_CARDS,
)
from decision_twin.app.tools.shared import candidate_by_id


def get_candidate_score_cards(tool_context: ToolContext) -> dict[str, Any]:
    """Returns deterministic score cards for the current candidate pool."""

    score_cards = tool_context.state.get(STATE_SCORE_CARDS, [])
    return {"score_cards": score_cards if isinstance(score_cards, list) else []}


def get_candidate_evidence_bundle(
    tool_context: ToolContext, candidate_id: str | None = None
) -> dict[str, Any]:
    """Returns structured candidate evidence together with the adapted role context."""

    candidates = tool_context.state.get(STATE_CANDIDATES, [])
    score_cards = tool_context.state.get(STATE_SCORE_CARDS, [])
    candidate = candidate_by_id(candidates, candidate_id) if isinstance(candidates, list) else None
    score_card = candidate_by_id(score_cards, candidate_id) if isinstance(score_cards, list) else None

    if candidate_id and not candidate:
        return {"error": f"Candidate '{candidate_id}' was not found in the current state."}

    if candidate:
        return {
            "adapted_role": dict(tool_context.state.get(STATE_ADAPTED_ROLE, {})),
            "candidate": candidate,
            "score_card": score_card or {},
        }

    return {
        "adapted_role": dict(tool_context.state.get(STATE_ADAPTED_ROLE, {})),
        "candidates": candidates if isinstance(candidates, list) else [],
        "score_cards": score_cards if isinstance(score_cards, list) else [],
    }


def compare_candidate_tradeoffs(
    tool_context: ToolContext,
    candidate_id: str,
    compare_to_candidate_id: str | None = None,
) -> dict[str, Any]:
    """Compares two candidates on speed, continuity, and evidence quality dimensions."""

    score_cards = tool_context.state.get(STATE_SCORE_CARDS, [])
    if not isinstance(score_cards, list):
        return {"error": "No deterministic score cards are available yet."}

    primary = candidate_by_id(score_cards, candidate_id)
    if primary is None:
        return {"error": f"Candidate '{candidate_id}' was not found in the score cards."}

    comparison_target = candidate_by_id(score_cards, compare_to_candidate_id)
    if comparison_target is None:
        for item in score_cards:
            if item.get("candidate_id") != candidate_id:
                comparison_target = item
                break

    if comparison_target is None:
        return {"candidate": primary, "comparison": None}

    primary_breakdown = primary.get("score_breakdown", {})
    comparison_breakdown = comparison_target.get("score_breakdown", {})
    return {
        "candidate_id": candidate_id,
        "compare_to_candidate_id": comparison_target.get("candidate_id"),
        "deltas": {
            "fit_score_delta": round(
                float(primary.get("fit_score", 0)) - float(comparison_target.get("fit_score", 0)),
                2,
            ),
            "execution_speed_delta": round(
                float(primary_breakdown.get("execution_speed", 0))
                - float(comparison_breakdown.get("execution_speed", 0)),
                2,
            ),
            "continuity_value_delta": round(
                float(primary_breakdown.get("continuity_value", 0))
                - float(comparison_breakdown.get("continuity_value", 0)),
                2,
            ),
            "evidence_quality_delta": round(
                float(primary_breakdown.get("evidence_quality", 0))
                - float(comparison_breakdown.get("evidence_quality", 0)),
                2,
            ),
        },
    }
