from __future__ import annotations

import re
from copy import deepcopy
from typing import Any, Mapping, MutableMapping

from pydantic import ValidationError

from decision_twin.app.agents.instructions import (
    STATE_CANDIDATES,
    STATE_CONSTRAINTS,
    STATE_INTAKE_DRAFT,
    STATE_INTAKE_DEFAULTS_APPLIED,
    STATE_INTAKE_MISSING_FIELDS,
    STATE_INTAKE_READY,
    STATE_ROLE,
    STATE_RUN_REQUEST,
    STATE_SCENARIO,
    STATE_TEAM_CONTEXT,
)
from decision_twin.app.schemas.decision import (
    CandidateProfileInput,
    CandidateSource,
    DecisionConstraints,
    DecisionRunRequest,
    RoleInput,
    ScenarioInput,
    TeamContextInput,
)

NULLISH_TEXT_VALUES = {
    "",
    "n/a",
    "na",
    "nil",
    "none",
    "not provided",
    "not specified",
    "null",
    "unknown",
}


def _split_items(value: str | None) -> list[str]:
    if not value:
        return []
    items = re.split(r"[,\n;|]+", value)
    cleaned: list[str] = []
    for item in items:
        text = _clean_text(item)
        if text is not None:
            cleaned.append(text)
    return cleaned


def _clean_text(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    if not stripped:
        return None
    if stripped.lower() in NULLISH_TEXT_VALUES:
        return None
    return stripped


def _clean_list(values: Any) -> list[str]:
    if not isinstance(values, list):
        return []
    cleaned: list[str] = []
    for value in values:
        if isinstance(value, str):
            text = _clean_text(value)
            if text is not None:
                cleaned.append(text)
        elif value is not None:
            cleaned.append(str(value))
    return cleaned


def _clean_optional_float(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped or stripped.lower() in NULLISH_TEXT_VALUES:
            return None
        normalized = stripped.replace(",", "")
        try:
            return float(normalized)
        except ValueError:
            return None
    return None


def _slugify(value: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return cleaned or "candidate"


def _first_present(mapping: Mapping[str, Any], *keys: str) -> Any:
    for key in keys:
        if key in mapping:
            return mapping[key]
    return None


def _coerce_items(value: Any) -> list[str]:
    if isinstance(value, list):
        return _clean_list(value)
    if isinstance(value, str):
        return _split_items(value)
    return []


def _infer_years_experience(*values: str | None, default: float = 8.0) -> float:
    text = " ".join([value for value in values if value]).lower()
    match = re.search(r"(\d{1,2})(?:\+)?\s*(?:years|yrs)", text)
    if match:
        return float(match.group(1))
    return default


def _infer_leadership_experience(
    *, years_experience: float, explicit: float | None = None
) -> float:
    if explicit is not None:
        return explicit
    if years_experience >= 15:
        return 8.0
    if years_experience >= 10:
        return 6.0
    if years_experience >= 6:
        return 4.0
    return max(1.0, round(years_experience * 0.4, 1))


class DecisionIntakeService:
    """Builds a runnable DecisionRunRequest from conversational draft state."""

    def get_draft(self, state: Mapping[str, Any]) -> dict[str, Any]:
        draft = state.get(STATE_INTAKE_DRAFT)
        if isinstance(draft, dict):
            return deepcopy(draft)
        return {
            "role": {},
            "scenario": {},
            "candidates": [],
            "constraints": {},
            "team_context": {},
        }

    def set_role(
        self,
        *,
        state: MutableMapping[str, Any],
        title: str | None = None,
        summary: str | None = None,
        level: str | None = None,
        department: str | None = None,
        location: str | None = None,
        must_have_competencies: list[str] | None = None,
        nice_to_have_competencies: list[str] | None = None,
        success_outcomes: list[str] | None = None,
    ) -> dict[str, Any]:
        draft = self.get_draft(state)
        role = dict(draft.get("role", {}))
        updates = {
            "title": _clean_text(title),
            "base_role_summary": _clean_text(summary),
            "level": _clean_text(level),
            "department": _clean_text(department),
            "location": _clean_text(location),
            "must_have_competencies": must_have_competencies or None,
            "nice_to_have_competencies": nice_to_have_competencies or None,
            "success_outcomes": success_outcomes or None,
        }
        for key, value in updates.items():
            if value is not None:
                role[key] = value
        draft["role"] = role
        state[STATE_INTAKE_DRAFT] = draft
        return draft

    def apply_patch(
        self,
        *,
        state: MutableMapping[str, Any],
        section: str,
        payload: Any,
    ) -> dict[str, Any]:
        normalized_section = (section or "").strip().lower()
        if normalized_section in {"draft", "request"}:
            if not isinstance(payload, Mapping):
                return self.get_draft(state)
            for child_section in [
                "role",
                "scenario",
                "candidates",
                "constraints",
                "team_context",
            ]:
                if child_section in payload:
                    self.apply_patch(
                        state=state,
                        section=child_section,
                        payload=payload[child_section],
                    )
            return self.get_draft(state)

        if normalized_section == "role" and isinstance(payload, Mapping):
            return self.set_role(
                state=state,
                title=_first_present(payload, "title", "role_title"),
                summary=_first_present(
                    payload,
                    "base_role_summary",
                    "summary",
                    "role_summary",
                ),
                level=_first_present(payload, "level", "role_level"),
                department=_first_present(payload, "department", "role_department"),
                location=_first_present(payload, "location", "role_location"),
                must_have_competencies=_coerce_items(
                    _first_present(
                        payload,
                        "must_have_competencies",
                        "must_have_competencies_csv",
                    )
                ),
                nice_to_have_competencies=_coerce_items(
                    _first_present(
                        payload,
                        "nice_to_have_competencies",
                        "nice_to_have_competencies_csv",
                    )
                ),
                success_outcomes=_coerce_items(
                    _first_present(
                        payload,
                        "success_outcomes",
                        "success_outcomes_csv",
                    )
                ),
            )

        if normalized_section == "scenario" and isinstance(payload, Mapping):
            return self.set_scenario(
                state=state,
                business_scenario=_first_present(
                    payload,
                    "business_scenario",
                    "scenario_text",
                ),
                title=_first_present(payload, "title", "scenario_title"),
                business_unit=_first_present(
                    payload,
                    "business_unit",
                    "scenario_business_unit",
                ),
                region=_first_present(payload, "region", "scenario_region"),
                time_horizon=_first_present(
                    payload,
                    "time_horizon",
                    "scenario_time_horizon",
                ),
            )

        if normalized_section in {"candidate", "candidates"}:
            candidate_items: list[Mapping[str, Any]] = []
            if isinstance(payload, Mapping) and isinstance(payload.get("candidates"), list):
                candidate_items = [
                    item for item in payload["candidates"] if isinstance(item, Mapping)
                ]
            elif isinstance(payload, list):
                candidate_items = [item for item in payload if isinstance(item, Mapping)]
            elif isinstance(payload, Mapping):
                candidate_items = [payload]

            draft = self.get_draft(state)
            for candidate in candidate_items:
                name = _clean_text(_first_present(candidate, "name", "candidate_name"))
                if not name:
                    continue
                draft = self.upsert_candidate(
                    state=state,
                    name=name,
                    source=_first_present(candidate, "source"),
                    headline=_first_present(candidate, "headline"),
                    title=_first_present(candidate, "title"),
                    years_experience=_clean_optional_float(
                        _first_present(candidate, "years_experience")
                    ),
                    leadership_experience=_clean_optional_float(
                        _first_present(candidate, "leadership_experience")
                    ),
                    domain_experience=_coerce_items(
                        _first_present(
                            candidate,
                            "domain_experience",
                            "domain_experience_csv",
                        )
                    ),
                    regions_exposed=_coerce_items(
                        _first_present(
                            candidate,
                            "regions_exposed",
                            "regions_exposed_csv",
                        )
                    ),
                    notable_projects=_coerce_items(
                        _first_present(
                            candidate,
                            "notable_projects",
                            "notable_projects_csv",
                        )
                    ),
                    strengths=_coerce_items(
                        _first_present(candidate, "strengths", "strengths_csv")
                    ),
                    concerns=_coerce_items(
                        _first_present(candidate, "concerns", "concerns_csv")
                    ),
                    profile_summary=_first_present(
                        candidate,
                        "profile_summary",
                        "summary",
                    ),
                    candidate_id=_first_present(candidate, "id", "candidate_id"),
                )
            return draft

        if normalized_section == "constraints" and isinstance(payload, Mapping):
            return self.set_constraints(
                state=state,
                shortlist_size=_first_present(payload, "shortlist_size"),
                hiring_window_days=_first_present(payload, "hiring_window_days"),
                target_start_days=_first_present(payload, "target_start_days"),
                prioritize_internal_candidates=_first_present(
                    payload,
                    "prioritize_internal_candidates",
                ),
                mandatory_competencies=_coerce_items(
                    _first_present(
                        payload,
                        "mandatory_competencies",
                        "mandatory_competencies_csv",
                    )
                ),
                require_regional_experience=_coerce_items(
                    _first_present(
                        payload,
                        "require_regional_experience",
                        "require_regional_experience_csv",
                    )
                ),
                notes=_first_present(payload, "notes"),
            )

        if normalized_section in {"team_context", "team"} and isinstance(payload, Mapping):
            return self.set_team_context(
                state=state,
                team_summary=_first_present(payload, "team_summary"),
                leadership_gaps=_coerce_items(
                    _first_present(
                        payload,
                        "leadership_gaps",
                        "leadership_gaps_csv",
                    )
                ),
                current_priorities=_coerce_items(
                    _first_present(
                        payload,
                        "current_priorities",
                        "current_priorities_csv",
                    )
                ),
                regions_covered=_coerce_items(
                    _first_present(
                        payload,
                        "regions_covered",
                        "regions_covered_csv",
                    )
                ),
                constraints=_coerce_items(
                    _first_present(payload, "constraints", "constraints_csv")
                ),
            )

        return self.get_draft(state)

    def set_scenario(
        self,
        *,
        state: MutableMapping[str, Any],
        business_scenario: str | None = None,
        title: str | None = None,
        business_unit: str | None = None,
        region: str | None = None,
        time_horizon: str | None = None,
    ) -> dict[str, Any]:
        draft = self.get_draft(state)
        scenario = dict(draft.get("scenario", {}))
        updates = {
            "business_scenario": _clean_text(business_scenario),
            "title": _clean_text(title),
            "business_unit": _clean_text(business_unit),
            "region": _clean_text(region),
            "time_horizon": _clean_text(time_horizon),
        }
        for key, value in updates.items():
            if value is not None:
                scenario[key] = value
        draft["scenario"] = scenario
        state[STATE_INTAKE_DRAFT] = draft
        return draft

    def upsert_candidate(
        self,
        *,
        state: MutableMapping[str, Any],
        name: str,
        source: str | None = None,
        headline: str | None = None,
        title: str | None = None,
        years_experience: float | None = None,
        leadership_experience: float | None = None,
        domain_experience: list[str] | None = None,
        regions_exposed: list[str] | None = None,
        notable_projects: list[str] | None = None,
        strengths: list[str] | None = None,
        concerns: list[str] | None = None,
        profile_summary: str | None = None,
        candidate_id: str | None = None,
    ) -> dict[str, Any]:
        draft = self.get_draft(state)
        candidates = list(draft.get("candidates", []))
        normalized_name = name.strip()
        target_index = None

        for index, candidate in enumerate(candidates):
            if candidate_id and candidate.get("id") == candidate_id:
                target_index = index
                break
            if candidate.get("name", "").strip().lower() == normalized_name.lower():
                target_index = index
                break

        existing = candidates[target_index] if target_index is not None else {}
        merged = {
            **existing,
            "id": candidate_id or existing.get("id") or f"cand-{_slugify(normalized_name)}",
            "name": normalized_name,
        }
        optional_updates = {
            "source": _clean_text(source),
            "headline": _clean_text(headline),
            "title": _clean_text(title),
            "years_experience": _clean_optional_float(years_experience),
            "leadership_experience": _clean_optional_float(leadership_experience),
            "domain_experience": _clean_list(domain_experience) or None,
            "regions_exposed": _clean_list(regions_exposed) or None,
            "notable_projects": _clean_list(notable_projects) or None,
            "strengths": _clean_list(strengths) or None,
            "concerns": _clean_list(concerns) or None,
            "profile_summary": _clean_text(profile_summary),
        }
        for key, value in optional_updates.items():
            if value is not None:
                merged[key] = value

        if target_index is None:
            candidates.append(merged)
        else:
            candidates[target_index] = merged

        draft["candidates"] = candidates
        state[STATE_INTAKE_DRAFT] = draft
        return draft

    def set_constraints(
        self,
        *,
        state: MutableMapping[str, Any],
        shortlist_size: int | None = None,
        hiring_window_days: int | None = None,
        target_start_days: int | None = None,
        prioritize_internal_candidates: bool | None = None,
        mandatory_competencies: list[str] | None = None,
        require_regional_experience: list[str] | None = None,
        notes: str | None = None,
    ) -> dict[str, Any]:
        draft = self.get_draft(state)
        constraints = dict(draft.get("constraints", {}))
        updates = {
            "shortlist_size": shortlist_size,
            "hiring_window_days": hiring_window_days,
            "target_start_days": target_start_days,
            "prioritize_internal_candidates": prioritize_internal_candidates,
            "mandatory_competencies": mandatory_competencies or None,
            "require_regional_experience": require_regional_experience or None,
            "notes": _clean_text(notes),
        }
        for key, value in updates.items():
            if value is not None:
                constraints[key] = value
        draft["constraints"] = constraints
        state[STATE_INTAKE_DRAFT] = draft
        return draft

    def set_team_context(
        self,
        *,
        state: MutableMapping[str, Any],
        team_summary: str | None = None,
        leadership_gaps: list[str] | None = None,
        current_priorities: list[str] | None = None,
        regions_covered: list[str] | None = None,
        constraints: list[str] | None = None,
    ) -> dict[str, Any]:
        draft = self.get_draft(state)
        team_context = dict(draft.get("team_context", {}))
        updates = {
            "team_summary": _clean_text(team_summary),
            "leadership_gaps": leadership_gaps or None,
            "current_priorities": current_priorities or None,
            "regions_covered": regions_covered or None,
            "constraints": constraints or None,
        }
        for key, value in updates.items():
            if value is not None:
                team_context[key] = value
        draft["team_context"] = team_context
        state[STATE_INTAKE_DRAFT] = draft
        return draft

    def build_request_preview(self, *, state: MutableMapping[str, Any]) -> dict[str, Any]:
        draft = self.get_draft(state)
        role_raw = dict(draft.get("role", {}))
        scenario_raw = dict(draft.get("scenario", {}))
        candidate_raw = list(draft.get("candidates", []))
        constraints_raw = dict(draft.get("constraints", {}))
        team_context_raw = dict(draft.get("team_context", {}))

        missing_information: list[str] = []
        defaults_applied: list[str] = []

        role_title = _clean_text(role_raw.get("title"))
        role_summary = _clean_text(role_raw.get("base_role_summary"))
        scenario_text = _clean_text(scenario_raw.get("business_scenario"))
        if not scenario_text and role_summary and len(role_summary) >= 20:
            scenario_text = role_summary
            defaults_applied.append(
                "Derived the missing business scenario from the role summary because it already contained scenario context."
            )
        if scenario_text and len(scenario_text) < 20:
            scenario_text = f"Business context: {scenario_text}"
            defaults_applied.append(
                "Expanded a short scenario note into a runnable business-scenario sentence."
            )

        if not role_title and not role_summary:
            missing_information.append(
                "Share the role title or a short description of the leadership role."
            )
        if not scenario_text:
            missing_information.append(
                "Describe the business scenario or decision context that is driving the hire."
            )
        if not candidate_raw:
            missing_information.append(
                "Provide at least one candidate with a name and a short profile summary."
            )

        validated_candidates: list[CandidateProfileInput] = []
        for index, candidate in enumerate(candidate_raw, start=1):
            candidate_name = _clean_text(candidate.get("name"))
            if not candidate_name:
                continue

            candidate_summary = _clean_text(candidate.get("profile_summary"))
            if not candidate_summary:
                summary_parts = [
                    _clean_text(candidate.get("headline")),
                    _clean_text(candidate.get("title")),
                    ", ".join(candidate.get("strengths", [])[:3]) or None,
                    ", ".join(candidate.get("notable_projects", [])[:2]) or None,
                ]
                candidate_summary = ". ".join([part for part in summary_parts if part])

            if not candidate_summary:
                missing_information.append(
                    f"Add one or two evidence-backed details for candidate {candidate_name}."
                )
                continue
            if len(candidate_summary) < 10:
                candidate_summary = f"Candidate profile: {candidate_summary}"
                defaults_applied.append(
                    f"Expanded the short profile summary for {candidate_name} into a runnable sentence."
                )

            candidate_years = _clean_optional_float(candidate.get("years_experience"))
            if candidate_years is None:
                candidate_years = _infer_years_experience(
                    candidate.get("headline"),
                    candidate.get("profile_summary"),
                    candidate.get("title"),
                )
                defaults_applied.append(
                    f"Estimated years_experience for {candidate_name} from the available description."
                )

            leadership_years = _clean_optional_float(candidate.get("leadership_experience"))
            if leadership_years is None:
                leadership_years = _infer_leadership_experience(
                    years_experience=float(candidate_years),
                )
                defaults_applied.append(
                    f"Estimated leadership_experience for {candidate_name} to keep the draft runnable."
                )

            source_value = _clean_text(candidate.get("source")) or CandidateSource.external.value
            if source_value not in {item.value for item in CandidateSource}:
                source_value = CandidateSource.external.value
                defaults_applied.append(
                    f"Defaulted candidate source for {candidate_name} to external."
                )

            try:
                candidate_model = CandidateProfileInput(
                    id=_clean_text(candidate.get("id")) or f"cand-{index:03d}",
                    name=candidate_name,
                    source=source_value,
                    headline=_clean_text(candidate.get("headline")),
                    title=_clean_text(candidate.get("title")),
                    years_experience=float(candidate_years),
                    domain_experience=_clean_list(candidate.get("domain_experience", [])),
                    leadership_experience=float(leadership_years),
                    regions_exposed=_clean_list(candidate.get("regions_exposed", [])),
                    notable_projects=_clean_list(candidate.get("notable_projects", [])),
                    strengths=_clean_list(candidate.get("strengths", [])),
                    concerns=_clean_list(candidate.get("concerns", [])),
                    profile_summary=candidate_summary,
                )
            except ValidationError:
                missing_information.append(
                    f"Candidate {candidate_name} still needs a slightly cleaner profile before the analysis can run."
                )
                continue
            validated_candidates.append(candidate_model)

        if candidate_raw and not validated_candidates:
            missing_information.append(
                "At least one candidate needs both a name and a short, evidence-backed profile summary."
            )

        if missing_information:
            state[STATE_INTAKE_DRAFT] = draft
            state[STATE_INTAKE_DEFAULTS_APPLIED] = defaults_applied
            state[STATE_INTAKE_MISSING_FIELDS] = missing_information
            state[STATE_INTAKE_READY] = False
            return {
                "ready_to_run": False,
                "missing_information": missing_information,
                "defaults_applied": defaults_applied,
                "draft_snapshot": draft,
            }

        if not role_title:
            role_title = "Leadership Role"
            defaults_applied.append(
                "Defaulted the role title to 'Leadership Role' because only descriptive context was provided."
            )
        if role_summary and len(role_summary) < 20:
            role_summary = (
                f"{role_title} operating in the current business scenario: {scenario_text}"
            )
            defaults_applied.append(
                "Expanded the short role summary into a fuller runnable summary."
            )
        if not role_summary:
            role_summary = (
                f"{role_title} operating in the current business scenario: {scenario_text}"
            )
            defaults_applied.append(
                "Built a runnable role summary from the role title and scenario context."
            )

        must_have = list(role_raw.get("must_have_competencies", []))
        nice_to_have = list(role_raw.get("nice_to_have_competencies", []))
        success_outcomes = list(role_raw.get("success_outcomes", []))
        base_weights = dict(role_raw.get("base_competency_weights", {}))
        if must_have and not base_weights:
            equal_weight = 1.0 / len(must_have)
            base_weights = {item: equal_weight for item in must_have}
            defaults_applied.append(
                "Filled in equal base competency weights from the provided must-have competencies."
            )

        role = RoleInput(
            role_id=_clean_text(role_raw.get("role_id")),
            title=role_title,
            level=_clean_text(role_raw.get("level")),
            department=_clean_text(role_raw.get("department")),
            location=_clean_text(role_raw.get("location")),
            base_role_summary=role_summary,
            must_have_competencies=must_have,
            nice_to_have_competencies=nice_to_have,
            base_competency_weights=base_weights,
            success_outcomes=success_outcomes,
        )
        scenario = ScenarioInput(
            scenario_id=_clean_text(scenario_raw.get("scenario_id")),
            title=_clean_text(scenario_raw.get("title")),
            business_scenario=scenario_text or "",
            business_unit=_clean_text(scenario_raw.get("business_unit")),
            region=_clean_text(scenario_raw.get("region")),
            time_horizon=_clean_text(scenario_raw.get("time_horizon")),
        )

        constraints = (
            DecisionConstraints.model_validate(constraints_raw)
            if constraints_raw
            else None
        )
        team_context = (
            TeamContextInput.model_validate(team_context_raw)
            if team_context_raw
            else None
        )

        try:
            request = DecisionRunRequest(
                role=role,
                scenario=scenario,
                candidates=validated_candidates,
                constraints=constraints,
                team_context=team_context,
            )
        except ValidationError:
            state[STATE_INTAKE_DRAFT] = draft
            state[STATE_INTAKE_DEFAULTS_APPLIED] = defaults_applied
            state[STATE_INTAKE_MISSING_FIELDS] = [
                "The draft still needs one or two fields cleaned up before it can run."
            ]
            state[STATE_INTAKE_READY] = False
            return {
                "ready_to_run": False,
                "missing_information": list(state[STATE_INTAKE_MISSING_FIELDS]),
                "defaults_applied": defaults_applied,
                "draft_snapshot": draft,
            }
        payload = request.model_dump(mode="json")
        state[STATE_INTAKE_DRAFT] = draft
        state[STATE_INTAKE_DEFAULTS_APPLIED] = defaults_applied
        state[STATE_RUN_REQUEST] = payload
        state[STATE_ROLE] = payload["role"]
        state[STATE_SCENARIO] = payload["scenario"]
        state[STATE_CANDIDATES] = payload["candidates"]
        state[STATE_CONSTRAINTS] = payload["constraints"] or {}
        state[STATE_TEAM_CONTEXT] = payload["team_context"] or {}
        state[STATE_INTAKE_MISSING_FIELDS] = []
        state[STATE_INTAKE_READY] = True
        return {
            "ready_to_run": True,
            "missing_information": [],
            "defaults_applied": defaults_applied,
            "request_preview": payload,
        }


def csv_to_items(value: str | None) -> list[str]:
    return _split_items(value)
