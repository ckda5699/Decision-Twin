from __future__ import annotations

import json
import re
from typing import Any

JSON_CODE_BLOCK_RE = re.compile(r"```(?:json)?\s*(\{.*\})\s*```", re.DOTALL | re.IGNORECASE)


def to_pretty_json(payload: Any) -> str:
    """Returns stable pretty JSON for prompts and debugging."""

    return json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=True)


def extract_json_object(text: str) -> str:
    """Extracts a JSON object from plain text or a fenced code block."""

    stripped = text.strip()
    if not stripped:
        raise ValueError("No JSON payload was provided.")

    if match := JSON_CODE_BLOCK_RE.search(stripped):
        return match.group(1).strip()

    if stripped.startswith("{") and stripped.endswith("}"):
        return stripped

    start = stripped.find("{")
    end = stripped.rfind("}")
    if start != -1 and end != -1 and end > start:
        return stripped[start : end + 1].strip()

    raise ValueError("Could not find a JSON object in the provided text.")
