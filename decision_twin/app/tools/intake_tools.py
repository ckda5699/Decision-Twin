from __future__ import annotations

import json
from typing import Any

from google.adk.tools import ToolContext

from decision_twin.app.agents.instructions import (
    STATE_INTAKE_DRAFT,
    STATE_INTAKE_DEFAULTS_APPLIED,
    STATE_INTAKE_MISSING_FIELDS,
    STATE_INTAKE_READY,
)
from decision_twin.app.services.intake import DecisionIntakeService, csv_to_items

_INTAKE_SERVICE = DecisionIntakeService()


def get_current_request_draft(tool_context: ToolContext) -> dict[str, Any]:
    """Returns the current conversational draft and readiness status."""

    return {
        "draft": _INTAKE_SERVICE.get_draft(tool_context.state),
        "ready_to_run": bool(tool_context.state.get(STATE_INTAKE_READY, False)),
        "defaults_applied": list(
            tool_context.state.get(STATE_INTAKE_DEFAULTS_APPLIED, [])
        ),
        "missing_information": list(tool_context.state.get(STATE_INTAKE_MISSING_FIELDS, [])),
    }


def apply_request_patch(
    tool_context: ToolContext,
    section: str,
    payload_json: str,
) -> dict[str, Any]:
    """Applies a partial patch to one draft section.

    Preferred usage:
    - `section="role"` with a small role object
    - `section="scenario"` with a small scenario object
    - `section="candidates"` with one candidate object or a list of candidates
    - `section="constraints"` with a small constraints object
    - `section="team_context"` with a small team-context object
    - `section="draft"` with a nested object when multiple sections truly need updating
    """

    try:
        payload = json.loads(payload_json)
    except json.JSONDecodeError:
        return {
            "error": (
                "payload_json must be valid JSON. Use a JSON object for most sections "
                "or a JSON list for the candidates section."
            )
        }

    draft = _INTAKE_SERVICE.apply_patch(
        state=tool_context.state,
        section=section,
        payload=payload,
    )
    return {
        "section": section,
        "draft": draft,
        "ready_to_run": bool(tool_context.state.get(STATE_INTAKE_READY, False)),
        "defaults_applied": list(
            tool_context.state.get(STATE_INTAKE_DEFAULTS_APPLIED, [])
        ),
        "missing_information": list(tool_context.state.get(STATE_INTAKE_MISSING_FIELDS, [])),
    }


def save_role_context(
    tool_context: ToolContext,
    title: str | None = None,
    summary: str | None = None,
    level: str | None = None,
    department: str | None = None,
    location: str | None = None,
    must_have_competencies_csv: str | None = None,
    nice_to_have_competencies_csv: str | None = None,
    success_outcomes_csv: str | None = None,
) -> dict[str, Any]:
    """Stores role-level information extracted from the conversation."""

    draft = _INTAKE_SERVICE.set_role(
        state=tool_context.state,
        title=title,
        summary=summary,
        level=level,
        department=department,
        location=location,
        must_have_competencies=csv_to_items(must_have_competencies_csv),
        nice_to_have_competencies=csv_to_items(nice_to_have_competencies_csv),
        success_outcomes=csv_to_items(success_outcomes_csv),
    )
    return {"role": draft.get("role", {})}


def save_scenario_context(
    tool_context: ToolContext,
    business_scenario: str | None = None,
    title: str | None = None,
    business_unit: str | None = None,
    region: str | None = None,
    time_horizon: str | None = None,
) -> dict[str, Any]:
    """Stores business-scenario details extracted from the conversation."""

    draft = _INTAKE_SERVICE.set_scenario(
        state=tool_context.state,
        business_scenario=business_scenario,
        title=title,
        business_unit=business_unit,
        region=region,
        time_horizon=time_horizon,
    )
    return {"scenario": draft.get("scenario", {})}


def save_candidate_profile(
    tool_context: ToolContext,
    name: str,
    source: str | None = None,
    headline: str | None = None,
    title: str | None = None,
    domain_experience_csv: str | None = None,
    regions_exposed_csv: str | None = None,
    profile_summary: str | None = None,
    candidate_id: str | None = None,
) -> dict[str, Any]:
    """Adds or updates one candidate profile in the conversational draft.

    Use this minimally and literally:
    - Save only fields supported by the user's message.
    - Omit unknown optional values instead of guessing them.
    - Never send placeholder strings like "None", "null", "N/A", or "unknown".
    """

    draft = _INTAKE_SERVICE.upsert_candidate(
        state=tool_context.state,
        name=name,
        source=source,
        headline=headline,
        title=title,
        domain_experience=csv_to_items(domain_experience_csv),
        regions_exposed=csv_to_items(regions_exposed_csv),
        profile_summary=profile_summary,
        candidate_id=candidate_id,
    )
    return {"candidates": draft.get("candidates", [])}


def enrich_candidate_profile(
    tool_context: ToolContext,
    name: str,
    candidate_id: str | None = None,
    years_experience: float | None = None,
    leadership_experience: float | None = None,
    notable_projects_csv: str | None = None,
    strengths_csv: str | None = None,
    concerns_csv: str | None = None,
) -> dict[str, Any]:
    """Adds extra candidate detail only when the user explicitly provided it.

    Use this only for evidence the user actually mentioned:
    - numeric experience
    - notable projects
    - strengths or concerns
    - never placeholder strings or guessed values
    """

    draft = _INTAKE_SERVICE.upsert_candidate(
        state=tool_context.state,
        name=name,
        years_experience=years_experience,
        leadership_experience=leadership_experience,
        notable_projects=csv_to_items(notable_projects_csv),
        strengths=csv_to_items(strengths_csv),
        concerns=csv_to_items(concerns_csv),
        candidate_id=candidate_id,
    )
    return {"candidates": draft.get("candidates", [])}


def save_constraints_context(
    tool_context: ToolContext,
    shortlist_size: int | None = None,
    hiring_window_days: int | None = None,
    target_start_days: int | None = None,
    prioritize_internal_candidates: bool | None = None,
    mandatory_competencies_csv: str | None = None,
    require_regional_experience_csv: str | None = None,
    notes: str | None = None,
) -> dict[str, Any]:
    """Stores hiring and shortlist constraints from the conversation."""

    draft = _INTAKE_SERVICE.set_constraints(
        state=tool_context.state,
        shortlist_size=shortlist_size,
        hiring_window_days=hiring_window_days,
        target_start_days=target_start_days,
        prioritize_internal_candidates=prioritize_internal_candidates,
        mandatory_competencies=csv_to_items(mandatory_competencies_csv),
        require_regional_experience=csv_to_items(require_regional_experience_csv),
        notes=notes,
    )
    return {"constraints": draft.get("constraints", {})}


def save_team_context(
    tool_context: ToolContext,
    team_summary: str | None = None,
    leadership_gaps_csv: str | None = None,
    current_priorities_csv: str | None = None,
    regions_covered_csv: str | None = None,
    constraints_csv: str | None = None,
) -> dict[str, Any]:
    """Stores current-team context that should affect the decision."""

    draft = _INTAKE_SERVICE.set_team_context(
        state=tool_context.state,
        team_summary=team_summary,
        leadership_gaps=csv_to_items(leadership_gaps_csv),
        current_priorities=csv_to_items(current_priorities_csv),
        regions_covered=csv_to_items(regions_covered_csv),
        constraints=csv_to_items(constraints_csv),
    )
    return {"team_context": draft.get("team_context", {})}


def build_request_preview(tool_context: ToolContext) -> dict[str, Any]:
    """Validates the draft, fills safe defaults, and marks it ready when runnable."""

    preview = _INTAKE_SERVICE.build_request_preview(state=tool_context.state)
    return preview
