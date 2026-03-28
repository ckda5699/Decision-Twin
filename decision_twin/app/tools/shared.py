from __future__ import annotations

from collections import Counter
from typing import Any, Mapping, Sequence

from decision_twin.app.agents.instructions import (
    STATE_ADAPTED_ROLE,
    STATE_CANDIDATE_NARRATIVES,
    STATE_CANDIDATES,
    STATE_CONSTRAINTS,
    STATE_ROLE,
    STATE_SCENARIO,
    STATE_SCENARIO_ANALYSIS,
    STATE_SCORE_CARDS,
    STATE_TEAM_CONTEXT,
)


def state_dict(state: Mapping[str, Any], key: str) -> dict[str, Any]:
    value = state.get(key, {})
    return value if isinstance(value, dict) else {}


def state_list(state: Mapping[str, Any], key: str) -> list[dict[str, Any]]:
    value = state.get(key, [])
    if isinstance(value, list):
        return [item for item in value if isinstance(item, dict)]
    return []


def candidate_pool_summary(state: Mapping[str, Any]) -> dict[str, Any]:
    candidates = state_list(state, STATE_CANDIDATES)
    internal = sum(1 for item in candidates if item.get("source") == "internal")
    external = sum(1 for item in candidates if item.get("source") == "external")
    regions = sorted(
        {
            region
            for candidate in candidates
            for region in candidate.get("regions_exposed", [])
            if isinstance(region, str) and region.strip()
        }
    )
    strengths = Counter(
        strength.strip()
        for candidate in candidates
        for strength in candidate.get("strengths", [])
        if isinstance(strength, str) and strength.strip()
    )
    average_experience = round(
        (
            sum(float(item.get("years_experience", 0)) for item in candidates) / len(candidates)
            if candidates
            else 0.0
        ),
        2,
    )
    return {
        "total_candidates": len(candidates),
        "internal_candidates": internal,
        "external_candidates": external,
        "average_years_experience": average_experience,
        "regions_covered": regions,
        "dominant_strengths": [item for item, _count in strengths.most_common(5)],
    }


def context_snapshot(state: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "role": state_dict(state, STATE_ROLE),
        "scenario": state_dict(state, STATE_SCENARIO),
        "constraints": state_dict(state, STATE_CONSTRAINTS),
        "team_context": state_dict(state, STATE_TEAM_CONTEXT),
        "candidate_pool": candidate_pool_summary(state),
    }


def candidate_by_id(
    candidates: Sequence[dict[str, Any]], candidate_id: str | None
) -> dict[str, Any] | None:
    if not candidate_id:
        return None
    for candidate in candidates:
        if candidate.get("id") == candidate_id or candidate.get("candidate_id") == candidate_id:
            return candidate
    return None


def merged_candidate_material(state: Mapping[str, Any]) -> list[dict[str, Any]]:
    candidates = state_list(state, STATE_CANDIDATES)
    score_cards = state_list(state, STATE_SCORE_CARDS)
    narratives_payload = state.get(STATE_CANDIDATE_NARRATIVES, {})
    narratives = (
        narratives_payload.get("narratives", [])
        if isinstance(narratives_payload, dict)
        else narratives_payload
    )
    narrative_map = {
        item.get("candidate_id"): item
        for item in narratives
        if isinstance(item, dict) and item.get("candidate_id")
    }
    score_map = {item.get("candidate_id"): item for item in score_cards if item.get("candidate_id")}
    merged: list[dict[str, Any]] = []
    for candidate in candidates:
        candidate_id = candidate.get("id")
        merged.append(
            {
                "candidate": candidate,
                "score_card": score_map.get(candidate_id, {}),
                "narrative": narrative_map.get(candidate_id, {}),
            }
        )
    return merged


def current_analysis_snapshot(state: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "scenario_analysis": state_dict(state, STATE_SCENARIO_ANALYSIS),
        "adapted_role": state_dict(state, STATE_ADAPTED_ROLE),
        "score_cards": state_list(state, STATE_SCORE_CARDS),
        "candidate_narratives": state.get(STATE_CANDIDATE_NARRATIVES, {}),
    }
