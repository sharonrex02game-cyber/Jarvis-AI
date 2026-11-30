"""Checks a model's tool call against the tool's JSON Schema.

This is a light structural check used in Phase 2. The full validation
pipeline, with permissions, arrives in Phase 3.
"""
from __future__ import annotations

from typing import Any

from providers.base_provider import ToolCall, ToolSpec

_SIMPLE_TYPES = {"string": str, "boolean": bool, "array": list, "object": dict}


def _check_value(name: str, value: Any, schema: dict) -> list[str]:
    expected = schema.get("type")
    if expected == "integer":
        ok = isinstance(value, int) and not isinstance(value, bool)
    elif expected == "number":
        ok = isinstance(value, (int, float)) and not isinstance(value, bool)
    elif expected in _SIMPLE_TYPES:
        ok = isinstance(value, _SIMPLE_TYPES[expected])
    else:
        ok = True
    if not ok:
        return [f"Argument '{name}' should be {expected}."]

    problems: list[str] = []
    if "enum" in schema and value not in schema["enum"]:
        problems.append(f"Argument '{name}' must be one of {schema['enum']}.")
    if expected == "array" and isinstance(schema.get("items"), dict):
        for index, item in enumerate(value):
            problems.extend(_check_value(f"{name}[{index}]", item, schema["items"]))
    return problems


def check_tool_call(call: ToolCall, specs: list[ToolSpec]) -> list[str]:
    """Return a list of problems. An empty list means the call looks valid."""
    if call.parse_error:
        return [call.parse_error]
    spec = next((s for s in specs if s.name == call.name), None)
    if spec is None:
        return [f"Unknown tool '{call.name}'."]

    schema = spec.parameters or {}
    properties = schema.get("properties", {})
    problems: list[str] = []
    for required in schema.get("required", []):
        if required not in call.arguments:
            problems.append(f"Missing required argument '{required}'.")
    for key, value in call.arguments.items():
        if key not in properties:
            problems.append(f"Unexpected argument '{key}'.")
            continue
        problems.extend(_check_value(key, value, properties[key]))
    return problems