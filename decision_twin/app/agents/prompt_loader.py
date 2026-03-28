from __future__ import annotations

from functools import lru_cache
from pathlib import Path


PROMPT_DIR = Path(__file__).resolve().parents[2] / "prompts"


@lru_cache
def load_prompt(filename: str) -> str:
    """Loads a prompt template from the prompts directory."""

    return (PROMPT_DIR / filename).read_text(encoding="utf-8").strip()
