from decision_twin.app.agents.instructions import (
    STATE_INTAKE_READY,
    STATE_RUN_REQUEST,
)
from decision_twin.app.services.intake import DecisionIntakeService


def test_intake_service_builds_runnable_request_from_minimal_draft() -> None:
    service = DecisionIntakeService()
    state: dict[str, object] = {}

    service.set_role(
        state=state,
        title="VP Manufacturing Transformation",
        summary="Lead a manufacturing transformation across EMEA plants with operational continuity constraints.",
    )
    service.set_scenario(
        state=state,
        business_scenario="BMW needs to accelerate an EMEA restructuring effort while protecting operational stability.",
    )
    service.upsert_candidate(
        state=state,
        name="Anna Keller",
        source="internal",
        profile_summary="Internal plant operations leader with turnaround experience across Germany and Poland.",
    )

    preview = service.build_request_preview(state=state)

    assert preview["ready_to_run"] is True
    assert state[STATE_INTAKE_READY] is True
    assert STATE_RUN_REQUEST in state
    assert state[STATE_RUN_REQUEST]["role"]["title"] == "VP Manufacturing Transformation"
    assert state[STATE_RUN_REQUEST]["candidates"][0]["name"] == "Anna Keller"


def test_intake_service_marks_missing_core_context() -> None:
    service = DecisionIntakeService()
    state: dict[str, object] = {}

    service.set_role(
        state=state,
        title="VP Manufacturing Transformation",
    )

    preview = service.build_request_preview(state=state)

    assert preview["ready_to_run"] is False
    assert any("business scenario" in item.lower() for item in preview["missing_information"])
    assert any("candidate" in item.lower() for item in preview["missing_information"])


def test_intake_service_handles_nullish_numeric_candidate_fields() -> None:
    service = DecisionIntakeService()
    state: dict[str, object] = {
        "decision_run_draft": {
            "role": {
                "title": "VP Manufacturing Transformation",
                "base_role_summary": (
                    "Lead urgent EMEA manufacturing transformation across delayed plants "
                    "while balancing continuity and labor sensitivity."
                ),
            },
            "scenario": {},
            "candidates": [
                {
                    "id": "cand-marc-dubois",
                    "name": "Marc Dubois",
                    "source": "external",
                    "headline": "Transformation Executive",
                    "title": "Transformation Executive",
                    "years_experience": "None",
                    "leadership_experience": "None",
                    "domain_experience": [
                        "Transformation",
                        "Restructuring",
                        "Change Management",
                    ],
                    "regions_exposed": ["Germany", "Poland", "France"],
                    "concerns": ["None"],
                    "profile_summary": (
                        "External transformation executive with multi-country restructuring "
                        "experience across EMEA."
                    ),
                }
            ],
            "constraints": {},
            "team_context": {},
        }
    }

    preview = service.build_request_preview(state=state)

    assert preview["ready_to_run"] is True
    assert STATE_RUN_REQUEST in state
    candidate = state[STATE_RUN_REQUEST]["candidates"][0]
    assert isinstance(candidate["years_experience"], float)
    assert isinstance(candidate["leadership_experience"], float)
    assert candidate["concerns"] == []
    assert state[STATE_RUN_REQUEST]["scenario"]["business_scenario"]


def test_intake_service_apply_patch_builds_runnable_request() -> None:
    service = DecisionIntakeService()
    state: dict[str, object] = {}

    service.apply_patch(
        state=state,
        section="role",
        payload={
            "title": "VP Manufacturing Transformation",
            "base_role_summary": (
                "Lead urgent manufacturing transformation across EMEA plants while "
                "protecting continuity."
            ),
        },
    )
    service.apply_patch(
        state=state,
        section="scenario",
        payload={
            "business_scenario": (
                "BMW needs to accelerate restructuring across delayed EMEA plants while "
                "managing continuity and labor sensitivity."
            ),
            "region": "EMEA",
        },
    )
    service.apply_patch(
        state=state,
        section="candidates",
        payload=[
            {
                "name": "Anna Keller",
                "source": "internal",
                "headline": "Plant operations leader",
                "regions_exposed": ["Germany", "Poland"],
                "profile_summary": (
                    "Internal plant operations leader with turnaround experience across "
                    "Germany and Poland."
                ),
            }
        ],
    )

    preview = service.build_request_preview(state=state)

    assert preview["ready_to_run"] is True
    assert state[STATE_RUN_REQUEST]["candidates"][0]["name"] == "Anna Keller"
    assert state[STATE_RUN_REQUEST]["scenario"]["region"] == "EMEA"
