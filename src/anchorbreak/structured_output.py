"""Helpers for JSON-schema structured LLM responses."""

from __future__ import annotations

import json
import re
from typing import TypeVar

from pydantic import BaseModel, ValidationError

T = TypeVar("T", bound=BaseModel)


def schema_instruction(response_model: type[BaseModel]) -> str:
    """Appendable instruction that asks the model for schema-conformant JSON."""
    schema = json.dumps(response_model.model_json_schema(), indent=2)
    return (
        "\n\nRespond with a single JSON object that conforms to this JSON schema. "
        "Output only raw JSON with no markdown fences or commentary:\n"
        f"{schema}"
    )


def parse_structured_response(text: str, response_model: type[T]) -> T:
    """Parse model text into a validated Pydantic object."""
    cleaned = text.strip()
    if not cleaned:
        raise ValueError("Empty model response")

    fence = re.match(r"```(?:json)?\s*(.*?)\s*```", cleaned, re.DOTALL | re.IGNORECASE)
    if fence:
        cleaned = fence.group(1).strip()

    if not cleaned.startswith("{"):
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start >= 0 and end > start:
            cleaned = cleaned[start : end + 1]

    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Response is not valid JSON: {exc}") from exc

    try:
        return response_model.model_validate(data)
    except ValidationError as exc:
        raise ValueError(f"Response failed schema validation: {exc}") from exc
