from __future__ import annotations

from types import SimpleNamespace

from decision_twin.app.core.config import get_settings
from decision_twin.app.orchestration.natural_language_intake import (
    AdkNaturalLanguageIntakeRunner,
)
from decision_twin.app.services.scoring import CandidateScoringService
from decision_twin.app.services.sourcing import SourcingStrategyService


def test_latest_assistant_message_ignores_thought_parts() -> None:
    runner = AdkNaturalLanguageIntakeRunner(
        settings=get_settings(),
        scoring_service=CandidateScoringService(),
        sourcing_service=SourcingStrategyService(),
    )
    events = [
        SimpleNamespace(
            author="intake_agent",
            content=SimpleNamespace(
                parts=[
                    SimpleNamespace(text="internal reasoning", thought=True),
                    SimpleNamespace(text="The request is ready-analysis will now run."),
                ]
            ),
        )
    ]

    message = runner._latest_assistant_message(events)

    assert message == "The request is ready-analysis will now run."
