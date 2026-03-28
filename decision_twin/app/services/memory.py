from __future__ import annotations

from typing import Any


class DecisionMemoryService:
    """Future hook for retrieving similar historical decisions."""

    async def find_similar_runs(self, *_args: Any, **_kwargs: Any) -> list[dict[str, Any]]:
        return []
