from __future__ import annotations

from typing import Any


class CounterfactualSimulationService:
    """Future hook for alternate-choice simulation."""

    async def run(self, *_args: Any, **_kwargs: Any) -> dict[str, Any]:
        return {
            "status": "not_implemented",
            "message": "Counterfactual simulation scaffold is ready.",
        }
