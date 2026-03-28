import pytest
from pydantic import ValidationError

from decision_twin.app.schemas.decision import DecisionRunRequest


def test_decision_run_request_rejects_empty_candidates() -> None:
    with pytest.raises(ValidationError):
        DecisionRunRequest.model_validate(
            {
                "role": {
                    "title": "VP Manufacturing",
                    "base_role_summary": "Lead a manufacturing transformation program with operational stability constraints.",
                },
                "scenario": {
                    "business_scenario": "The business needs faster restructuring execution while protecting plant continuity.",
                },
                "candidates": [],
            }
        )
