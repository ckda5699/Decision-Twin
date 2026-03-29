from __future__ import annotations

import re
from copy import deepcopy
from uuid import uuid4

from decision_twin.app.agents.instructions import (
    STATE_INTAKE_DEFAULTS_APPLIED,
    STATE_INTAKE_DRAFT,
)
from decision_twin.app.orchestration.natural_language_intake import (
    AdkNaturalLanguageIntakeRunner,
)
from decision_twin.app.schemas.decision import (
    CandidateProfileInput,
    DecisionRunResponse,
    DecisionRunRequest,
    NaturalLanguageDecisionRequest,
    NaturalLanguageDecisionResponse,
)
from decision_twin.app.services.candidate_catalog import CandidateCatalogService
from decision_twin.app.services.decision_service import DecisionService
from decision_twin.app.services.intake import DecisionIntakeService

DISCOVERY_TOKEN_EXPANSIONS = {
    "battery": {"ev", "integration", "launch", "ramp", "cell"},
    "crisis": {"risk", "disruption", "stability", "continuity", "war"},
    "digital": {"software", "operations", "transformation", "rollout"},
    "governance": {"stakeholder", "program", "risk", "compliance"},
    "india": {"india"},
    "integration": {"governance", "program", "regional", "cross-border"},
    "launch": {"ramp", "readiness", "speed", "program"},
    "manufacturing": {"plant", "operations", "production", "industrial"},
    "operations": {"plant", "production", "continuity", "delivery"},
    "production": {"manufacturing", "operations", "plant", "industrial"},
    "quality": {"containment", "discipline", "recovery", "supplier"},
    "restructuring": {"turnaround", "transformation", "change"},
    "supply": {"supplier", "continuity", "logistics", "resilience"},
    "supplier": {"supply", "continuity", "resilience", "crisis"},
    "transformation": {"change", "digital", "turnaround", "governance"},
    "war": {"crisis", "risk", "continuity", "disruption"},
}

DOMAIN_CUE_PATTERNS = (
    "candidate",
    "shortlist",
    "sourcing",
    "hire",
    "hiring",
    "leadership",
    "executive",
    "succession",
    "placement",
    "talent",
    "requisition",
    "open role",
    "business scenario",
    "team context",
    "best fit",
    "head of",
)

OUT_OF_SCOPE_PATTERNS = (
    "python function",
    "javascript function",
    "typescript",
    "react component",
    "sql query",
    "dockerfile",
    "bash script",
    "powershell script",
    "regex",
    "debug this code",
    "write code",
    "build me a",
    "unit test",
    "algorithm",
    "refactor",
)

_INTAKE_SERVICE = DecisionIntakeService()


class NaturalLanguageDecisionService:
    """Accepts natural-language prompts and optionally runs the full decision flow."""

    def __init__(
        self,
        *,
        intake_runner: AdkNaturalLanguageIntakeRunner,
        decision_service: DecisionService,
        candidate_catalog_service: CandidateCatalogService,
    ) -> None:
        self._intake_runner = intake_runner
        self._decision_service = decision_service
        self._candidate_catalog_service = candidate_catalog_service

    async def preview_from_message(
        self, request: NaturalLanguageDecisionRequest
    ) -> NaturalLanguageDecisionResponse:
        if self._is_out_of_domain_prompt(request.message):
            return NaturalLanguageDecisionResponse(
                ready_to_run=False,
                assistant_message=(
                    "Decision Twin only handles leadership hiring, sourcing, shortlist, "
                    "and placement analysis. Share a role, business scenario, candidate "
                    "pool question, or hiring trade-off and I will stay inside that scope."
                ),
                missing_information=[
                    "Provide a leadership role, business scenario, or candidate-evaluation request."
                ],
                defaults_applied=[],
                request_preview=None,
                result=None,
            )

        intake_result = await self._intake_runner.build_request(message=request.message)
        catalog_preview = await self._build_catalog_backed_preview(
            message=request.message,
            intake_result=intake_result,
        )
        if catalog_preview is not None:
            return catalog_preview

        return NaturalLanguageDecisionResponse(
            ready_to_run=intake_result.ready_to_run,
            assistant_message=(
                "I have enough context and built a runnable request preview."
                if intake_result.ready_to_run
                else intake_result.assistant_message
            ),
            missing_information=intake_result.missing_information,
            defaults_applied=intake_result.defaults_applied,
            request_preview=intake_result.request_preview,
            result=None,
        )

    async def run_from_message(
        self, request: NaturalLanguageDecisionRequest
    ) -> DecisionRunResponse:
        preview = await self.preview_from_message(request)
        if preview.request_preview is None:
            raise ValueError("A runnable request preview was not available.")

        return await self.run_from_preview(preview.request_preview)

    async def run_from_preview(
        self, request_preview: DecisionRunRequest
    ) -> DecisionRunResponse:
        return await self._decision_service.run_decision(
            run_id=str(uuid4()),
            request=request_preview,
        )

    async def _build_catalog_backed_preview(
        self,
        *,
        message: str,
        intake_result,
    ) -> NaturalLanguageDecisionResponse | None:
        if not isinstance(intake_result.draft_snapshot, dict):
            return None
        explicit_pool_search = self._prompt_requests_pool_search(message)
        if intake_result.ready_to_run and not explicit_pool_search:
            return None
        if not explicit_pool_search and not self._should_attempt_catalog_discovery(intake_result):
            return None

        discovered = await self._discover_candidates_from_catalog(
            message=message,
            draft_snapshot=intake_result.draft_snapshot,
        )
        if not discovered:
            return None

        normalized_draft = deepcopy(intake_result.draft_snapshot)
        normalized_draft["role"] = (
            normalized_draft.get("role", {})
            if isinstance(normalized_draft.get("role"), dict)
            else {}
        )
        normalized_draft["scenario"] = (
            normalized_draft.get("scenario", {})
            if isinstance(normalized_draft.get("scenario"), dict)
            else {}
        )
        normalized_draft["constraints"] = (
            normalized_draft.get("constraints", {})
            if isinstance(normalized_draft.get("constraints"), dict)
            else {}
        )
        normalized_draft["team_context"] = (
            normalized_draft.get("team_context", {})
            if isinstance(normalized_draft.get("team_context"), dict)
            else {}
        )
        normalized_draft["candidates"] = (
            normalized_draft.get("candidates", [])
            if isinstance(normalized_draft.get("candidates"), list)
            else []
        )
        if explicit_pool_search:
            normalized_draft["candidates"] = []

        local_state = {STATE_INTAKE_DRAFT: normalized_draft}
        _INTAKE_SERVICE.apply_patch(
            state=local_state,
            section="candidates",
            payload=[candidate.model_dump(mode="json") for candidate in discovered],
        )
        preview = _INTAKE_SERVICE.build_request_preview(state=local_state)
        if not preview.get("ready_to_run") or not isinstance(
            preview.get("request_preview"), dict
        ):
            return None

        resolved_preview = DecisionRunRequest.model_validate(preview["request_preview"])
        defaults_applied = [
            *intake_result.defaults_applied,
            *list(local_state.get(STATE_INTAKE_DEFAULTS_APPLIED, [])),
            (
                f"Discovered {len(discovered)} candidates from the catalog using the role, "
                "scenario, and team context already present in the prompt."
            ),
        ]
        return NaturalLanguageDecisionResponse(
            ready_to_run=True,
            assistant_message=(
                "I had enough context to search the candidate pool, build a runnable request, "
                "and continue the analysis."
            ),
            missing_information=[],
            defaults_applied=defaults_applied,
            request_preview=resolved_preview,
            result=None,
        )

    def _should_attempt_catalog_discovery(self, intake_result) -> bool:
        missing = [item.lower() for item in intake_result.missing_information]
        if not missing:
            return False
        candidate_missing = [item for item in missing if "candidate" in item]
        non_candidate_missing = [item for item in missing if "candidate" not in item]
        if not candidate_missing or non_candidate_missing:
            return False

        draft = intake_result.draft_snapshot or {}
        role = draft.get("role", {})
        scenario = draft.get("scenario", {})
        role_signal = any(
            isinstance(role.get(key), str) and role.get(key, "").strip()
            for key in ("title", "base_role_summary")
        )
        scenario_signal = isinstance(scenario.get("business_scenario"), str) and bool(
            scenario.get("business_scenario", "").strip()
        )
        return role_signal and scenario_signal

    def _prompt_requests_pool_search(self, message: str) -> bool:
        normalized = message.lower()
        pool_cues = [
            "candidate pool",
            "available pool",
            "available candidate",
            "entire pool",
            "from the pool",
            "among pool",
            "among the pool",
            "search the pool",
            "from our candidate pool",
            "available candidate pool",
            "best suited candidate",
        ]
        return any(cue in normalized for cue in pool_cues)

    def _is_out_of_domain_prompt(self, message: str) -> bool:
        normalized = message.lower()
        has_role_title_cue = bool(
            re.search(r"\b(vp|svp|director|head|chief|gm)\b", normalized)
        )
        has_domain_cue = has_role_title_cue or any(
            cue in normalized for cue in DOMAIN_CUE_PATTERNS
        )
        if has_domain_cue:
            return False
        return any(cue in normalized for cue in OUT_OF_SCOPE_PATTERNS)

    async def _discover_candidates_from_catalog(
        self,
        *,
        message: str,
        draft_snapshot: dict[str, object],
    ) -> list[CandidateProfileInput]:
        role = draft_snapshot.get("role", {}) if isinstance(draft_snapshot.get("role"), dict) else {}
        scenario = (
            draft_snapshot.get("scenario", {})
            if isinstance(draft_snapshot.get("scenario"), dict)
            else {}
        )
        constraints = (
            draft_snapshot.get("constraints", {})
            if isinstance(draft_snapshot.get("constraints"), dict)
            else {}
        )
        team_context = (
            draft_snapshot.get("team_context", {})
            if isinstance(draft_snapshot.get("team_context"), dict)
            else {}
        )

        shortlist_size = constraints.get("shortlist_size")
        try:
            shortlist_size = int(shortlist_size) if shortlist_size is not None else 5
        except (TypeError, ValueError):
            shortlist_size = 5
        desired_pool_size = max(5, min(8, shortlist_size + 2))
        prioritize_internal = bool(constraints.get("prioritize_internal_candidates", False))

        catalog = await self._candidate_catalog_service.list_candidates(limit=1000)
        candidates = catalog.candidates
        if not candidates:
            return []

        request_tokens = self._expanded_tokens(
            message,
            role.get("title"),
            role.get("base_role_summary"),
            role.get("department"),
            role.get("location"),
            scenario.get("business_scenario"),
            scenario.get("title"),
            scenario.get("business_unit"),
            scenario.get("region"),
            scenario.get("time_horizon"),
            constraints.get("notes"),
            constraints.get("mandatory_competencies"),
            constraints.get("require_regional_experience"),
            team_context.get("team_summary"),
            team_context.get("leadership_gaps"),
            team_context.get("current_priorities"),
            team_context.get("regions_covered"),
            team_context.get("constraints"),
        )
        regional_tokens = self._expanded_tokens(
            role.get("location"),
            scenario.get("region"),
            constraints.get("require_regional_experience"),
            team_context.get("regions_covered"),
            message,
        )
        required_tokens = self._expanded_tokens(
            constraints.get("mandatory_competencies"),
            team_context.get("leadership_gaps"),
            team_context.get("current_priorities"),
        )

        scored: list[tuple[float, CandidateProfileInput]] = []
        for candidate in candidates:
            candidate_tokens = self._expanded_tokens(
                candidate.name,
                candidate.headline,
                candidate.title,
                candidate.profile_summary,
                candidate.domain_experience,
                candidate.regions_exposed,
                candidate.notable_projects,
                candidate.strengths,
            )
            overlap = len(request_tokens & candidate_tokens)
            required_overlap = len(required_tokens & candidate_tokens)
            regional_overlap = len(regional_tokens & candidate_tokens)
            score = float(overlap * 3 + required_overlap * 4 + regional_overlap * 5)
            score += min(candidate.leadership_experience, 12.0) * 0.35
            score += min(candidate.years_experience, 20.0) * 0.12
            if prioritize_internal and candidate.source.value == "internal":
                score += 3.0
            if candidate.source.value == "internal":
                score += 0.5
            scored.append((score, candidate))

        scored.sort(key=lambda item: (item[0], item[1].name.lower()), reverse=True)
        positives = [candidate for score, candidate in scored if score > 0]
        selected = positives[:desired_pool_size]
        if len(selected) < max(3, shortlist_size):
            selected = [candidate for _, candidate in scored[:desired_pool_size]]
        return selected

    def _expanded_tokens(self, *values) -> set[str]:
        base_tokens = self._tokenize(*values)
        expanded = set(base_tokens)
        for token in list(base_tokens):
            expanded.update(DISCOVERY_TOKEN_EXPANSIONS.get(token, set()))
        return expanded

    def _tokenize(self, *values) -> set[str]:
        parts: list[str] = []
        for value in values:
            if value is None:
                continue
            if isinstance(value, str):
                parts.append(value)
                continue
            if isinstance(value, (list, tuple, set)):
                parts.extend(str(item) for item in value if item is not None)
                continue
            parts.append(str(value))
        text = " ".join(parts).lower()
        text = re.sub(r"[^a-z0-9]+", " ", text)
        return {token for token in text.split() if len(token) > 2}
