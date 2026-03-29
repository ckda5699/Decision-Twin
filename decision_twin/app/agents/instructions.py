from __future__ import annotations

from typing import Any

from google.adk.agents.readonly_context import ReadonlyContext

from decision_twin.app.agents.prompt_loader import load_prompt
from decision_twin.app.utils.serialization import to_pretty_json

STATE_ROLE = "role_input"
STATE_SCENARIO = "scenario_input"
STATE_CANDIDATES = "candidate_inputs"
STATE_CONSTRAINTS = "decision_constraints"
STATE_TEAM_CONTEXT = "team_context"
STATE_RUN_REQUEST = "decision_run_request"
STATE_INTAKE_DRAFT = "decision_run_draft"
STATE_INTAKE_READY = "decision_run_ready"
STATE_INTAKE_MISSING_FIELDS = "decision_run_missing_fields"
STATE_INTAKE_DEFAULTS_APPLIED = "decision_run_defaults_applied"
STATE_SCENARIO_ANALYSIS = "scenario_analysis"
STATE_ADAPTED_ROLE = "adapted_role"
STATE_SCORE_CARDS = "candidate_score_cards"
STATE_SOURCING_STRATEGY = "sourcing_strategy"
STATE_CANDIDATE_NARRATIVES = "candidate_narratives"
STATE_CANDIDATE_NARRATIVES_PARTIAL = "candidate_narratives_partial"
STATE_CANDIDATE_EVAL_RETRY_COUNT = "candidate_evaluation_retry_count"
STATE_CANDIDATE_EVAL_RETRY_TRIGGERED = "candidate_evaluation_retry_triggered"
STATE_CANDIDATE_EVAL_EXPECTED_COUNT = "candidate_evaluation_expected_count"
STATE_CANDIDATE_EVAL_OBSERVED_COUNT = "candidate_evaluation_observed_count"
STATE_CANDIDATE_EVAL_REPAIR_TRIGGERED = "candidate_evaluation_repair_triggered"
STATE_CANDIDATE_EVAL_FALLBACK_USED = "candidate_evaluation_fallback_used"
STATE_DECISION_NARRATIVE = "decision_narrative"
STATE_DECISION_NARRATIVE_PARTIAL = "decision_narrative_partial"
STATE_DECISION_RETRY_COUNT = "decision_retry_count"
STATE_DECISION_REPAIR_TRIGGERED = "decision_repair_triggered"
STATE_DECISION_FALLBACK_USED = "decision_fallback_used"


def _state_value(context: ReadonlyContext, key: str, default: Any) -> Any:
    return context.state.get(key, default)


def build_scenario_instruction(context: ReadonlyContext) -> str:
    return "\n\n".join(
        [
            load_prompt("scenario_agent.md"),
            "Tooling requirement: call the required scenario tools before finalizing the JSON output.",
            "Role input:",
            to_pretty_json(_state_value(context, STATE_ROLE, {})),
            "Scenario input:",
            to_pretty_json(_state_value(context, STATE_SCENARIO, {})),
            "Decision constraints:",
            to_pretty_json(_state_value(context, STATE_CONSTRAINTS, {})),
            "Current team context:",
            to_pretty_json(_state_value(context, STATE_TEAM_CONTEXT, {})),
        ]
    )


def build_jd_adaptation_instruction(context: ReadonlyContext) -> str:
    return "\n\n".join(
        [
            load_prompt("jd_adaptation_agent.md"),
            "Tooling requirement: call the baseline role tool and a scenario-weighting tool before finalizing JSON.",
            "Base role input:",
            to_pretty_json(_state_value(context, STATE_ROLE, {})),
            "Scenario analysis:",
            to_pretty_json(_state_value(context, STATE_SCENARIO_ANALYSIS, {})),
        ]
    )


def build_candidate_evaluation_instruction(context: ReadonlyContext) -> str:
    retry_count = int(_state_value(context, STATE_CANDIDATE_EVAL_RETRY_COUNT, 0) or 0)
    retry_notice = (
        "Retry notice:\n"
        "A previous attempt returned fewer narrative objects than candidates. "
        "Return exactly one narrative per score card in valid JSON."
        if retry_count > 0
        else "Retry notice:\nNo retry has been triggered for this stage."
    )
    return "\n\n".join(
        [
            load_prompt("candidate_evaluation_agent.md"),
            "Tooling requirement: call the score-card tool and the evidence-bundle tool before writing the final JSON.",
            "Expected narrative count:",
            to_pretty_json(_state_value(context, STATE_CANDIDATE_EVAL_EXPECTED_COUNT, 0)),
            "Current retry count:",
            to_pretty_json(retry_count),
            retry_notice,
            "Adapted role:",
            to_pretty_json(_state_value(context, STATE_ADAPTED_ROLE, {})),
            "Candidates:",
            to_pretty_json(_state_value(context, STATE_CANDIDATES, [])),
            "Deterministic score cards:",
            to_pretty_json(_state_value(context, STATE_SCORE_CARDS, [])),
        ]
    )


def build_decision_instruction(context: ReadonlyContext) -> str:
    merged_evaluations = _merge_for_decision_prompt(
        score_cards=_state_value(context, STATE_SCORE_CARDS, []),
        narratives=_candidate_narratives(
            _state_value(context, STATE_CANDIDATE_NARRATIVES, {})
        ),
    )
    return "\n\n".join(
        [
            load_prompt("decision_agent.md"),
            "Tooling requirement: call the ranked-pack tool, the sourcing-strategy tool, and at least one trade-off or constraint tool before finalizing the JSON decision output.",
            "Scenario analysis:",
            to_pretty_json(_state_value(context, STATE_SCENARIO_ANALYSIS, {})),
            "Adapted role:",
            to_pretty_json(_state_value(context, STATE_ADAPTED_ROLE, {})),
            "Merged candidate evaluations (already ranked by fit_score descending):",
            to_pretty_json(merged_evaluations),
            "Sourcing strategy analysis:",
            to_pretty_json(_state_value(context, STATE_SOURCING_STRATEGY, {})),
            "Decision constraints:",
            to_pretty_json(_state_value(context, STATE_CONSTRAINTS, {})),
            "Current team context:",
            to_pretty_json(_state_value(context, STATE_TEAM_CONTEXT, {})),
        ]
    )


def build_candidate_evaluation_repair_instruction(context: ReadonlyContext) -> str:
    return "\n\n".join(
        [
            load_prompt("candidate_evaluation_repair_agent.md"),
            "Expected narrative count:",
            to_pretty_json(_state_value(context, STATE_CANDIDATE_EVAL_EXPECTED_COUNT, 0)),
            "Partial candidate narrative output to repair:",
            to_pretty_json(_state_value(context, STATE_CANDIDATE_NARRATIVES_PARTIAL, {})),
            "Adapted role:",
            to_pretty_json(_state_value(context, STATE_ADAPTED_ROLE, {})),
            "Candidates:",
            to_pretty_json(_state_value(context, STATE_CANDIDATES, [])),
            "Deterministic score cards:",
            to_pretty_json(_state_value(context, STATE_SCORE_CARDS, [])),
        ]
    )


def build_decision_repair_instruction(context: ReadonlyContext) -> str:
    merged_evaluations = _merge_for_decision_prompt(
        score_cards=_state_value(context, STATE_SCORE_CARDS, []),
        narratives=_candidate_narratives(
            _state_value(context, STATE_CANDIDATE_NARRATIVES, {})
        ),
    )
    return "\n\n".join(
        [
            load_prompt("decision_repair_agent.md"),
            "Partial decision output to repair:",
            to_pretty_json(_state_value(context, STATE_DECISION_NARRATIVE_PARTIAL, {})),
            "Scenario analysis:",
            to_pretty_json(_state_value(context, STATE_SCENARIO_ANALYSIS, {})),
            "Adapted role:",
            to_pretty_json(_state_value(context, STATE_ADAPTED_ROLE, {})),
            "Merged candidate evaluations (already ranked by fit_score descending):",
            to_pretty_json(merged_evaluations),
            "Sourcing strategy analysis:",
            to_pretty_json(_state_value(context, STATE_SOURCING_STRATEGY, {})),
            "Decision constraints:",
            to_pretty_json(_state_value(context, STATE_CONSTRAINTS, {})),
            "Current team context:",
            to_pretty_json(_state_value(context, STATE_TEAM_CONTEXT, {})),
        ]
    )


def build_intake_instruction(context: ReadonlyContext) -> str:
    return "\n\n".join(
        [
            load_prompt("intake_agent.md"),
            "Current draft state:",
            to_pretty_json(_state_value(context, STATE_INTAKE_DRAFT, {})),
            "Current missing information:",
            to_pretty_json(_state_value(context, STATE_INTAKE_MISSING_FIELDS, [])),
            "Defaults already applied:",
            to_pretty_json(_state_value(context, STATE_INTAKE_DEFAULTS_APPLIED, [])),
            "Ready-to-run flag:",
            to_pretty_json(_state_value(context, STATE_INTAKE_READY, False)),
        ]
    )


def _candidate_narratives(value: Any) -> list[dict[str, Any]]:
    if isinstance(value, dict):
        narratives = value.get("narratives", [])
        return narratives if isinstance(narratives, list) else []
    if isinstance(value, list):
        return value
    return []


def _merge_for_decision_prompt(
    *, score_cards: list[dict[str, Any]], narratives: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    narrative_map = {item.get("candidate_id"): item for item in narratives}
    merged: list[dict[str, Any]] = []
    for card in score_cards:
        candidate_id = card.get("candidate_id")
        narrative = narrative_map.get(candidate_id, {})
        merged.append(
            {
                "candidate_id": candidate_id,
                "candidate_name": card.get("candidate_name"),
                "fit_score": card.get("fit_score"),
                "source": card.get("source"),
                "score_breakdown": card.get("score_breakdown"),
                "speed_quality_balance": card.get("speed_quality_balance"),
                "evidence_signals": card.get("evidence_signals"),
                "strengths": narrative.get("strengths", []),
                "risks_or_gaps": narrative.get("risks_or_gaps", []),
                "evidence_summary": narrative.get("evidence_summary"),
                "speed_vs_quality_tradeoff": narrative.get("speed_vs_quality_tradeoff"),
                "decision_note": narrative.get("decision_note"),
            }
        )
    return merged
