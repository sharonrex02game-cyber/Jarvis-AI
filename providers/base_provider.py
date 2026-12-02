"""Common types and the interface every AI provider implements.

Nothing in this file talks to the network. A provider (for example
OpenRouter) subclasses BaseProvider and converts these types to and from
its own API format.
"""
from __future__ import annotations

import json
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

VALID_ROLES = {"system", "user", "assistant", "tool"}


@dataclass(frozen=True)
class ToolSpec:
    """A tool the model may call: a name, a description and a JSON Schema."""

    name: str
    description: str
    parameters: dict[str, Any]


@dataclass(frozen=True)
class ToolCall:
    """A tool call requested by the model. It has NOT been validated or run."""

    id: str
    name: str
    arguments: dict[str, Any] = field(default_factory=dict)
    raw_arguments: str = ""
    parse_error: str | None = None

    @classmethod
    def from_raw(cls, id: str, name: str, raw_arguments: str | None) -> "ToolCall":
        """Build a ToolCall from the raw JSON text the model produced.

        Bad JSON never raises: it is recorded in parse_error so the agent can
        report it back to the model instead of crashing.
        """
        text = (raw_arguments or "").strip()
        if not text:
            return cls(id, name, {}, "", None)
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError as exc:
            return cls(id, name, {}, text, f"Arguments are not valid JSON: {exc.msg}")
        if not isinstance(parsed, dict):
            return cls(id, name, {}, text, "Arguments must be a JSON object.")
        return cls(id, name, parsed, text, None)


@dataclass(frozen=True)
class Message:
    role: str
    content: str = ""
    tool_calls: tuple[ToolCall, ...] = ()
    tool_call_id: str | None = None
    images: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.role not in VALID_ROLES:
            raise ValueError(f"Invalid message role '{self.role}'.")
        if self.role == "tool" and not self.tool_call_id:
            raise ValueError("A tool message needs a tool_call_id.")

    @classmethod
    def system(cls, content: str) -> "Message":
        return cls("system", content)

    @classmethod
    def user(cls, content: str, images: tuple[str, ...] = ()) -> "Message":
        return cls("user", content, images=images)

    @classmethod
    def assistant(cls, content: str = "", tool_calls: tuple[ToolCall, ...] = ()) -> "Message":
        return cls("assistant", content, tool_calls)

    @classmethod
    def tool_result(cls, tool_call_id: str, content: str) -> "Message":
        return cls("tool", content, tool_call_id=tool_call_id)


@dataclass(frozen=True)
class Usage:
    prompt_tokens: int = 0
    completion_tokens: int = 0


@dataclass(frozen=True)
class ProviderResponse:
    content: str = ""
    tool_calls: tuple[ToolCall, ...] = ()
    finish_reason: str | None = None
    model: str = ""
    usage: Usage = field(default_factory=Usage)

    @property
    def has_tool_calls(self) -> bool:
        return bool(self.tool_calls)

    def as_message(self) -> Message:
        """The assistant message to add to the conversation history."""
        return Message.assistant(self.content, self.tool_calls)


class BaseProvider(ABC):
    """Interface every AI provider implements."""

    name: str = ""

    @abstractmethod
    def complete(
        self,
        messages: list[Message],
        tools: list[ToolSpec] | None = None,
        *,
        model: str | None = None,
    ) -> ProviderResponse:
        """Send the conversation to the model and return its response.

        Raise ProviderError (or a subclass) on failure.
        """