"""Conversation history with safe trimming.

Only the minimum context is sent to the AI. When the history grows past its
limits, the oldest whole turns are dropped, always starting at a user
message, so a tool result is never left without its tool call.
"""
from __future__ import annotations

from providers.base_provider import Message, ProviderResponse


class ContextManager:
    def __init__(
        self,
        system_prompt: str,
        *,
        max_messages: int = 30,
        max_chars: int = 24000,
    ) -> None:
        self._system_text = system_prompt
        self._extra = ""
        self._history: list[Message] = []
        self._max_messages = max_messages
        self._max_chars = max_chars

    def add_user(self, text: str) -> None:
        self._add(Message.user(text))

    def add_response(self, response: ProviderResponse) -> None:
        self._add(response.as_message())

    def add_tool_result(self, tool_call_id: str, content: str) -> None:
        self._add(Message.tool_result(tool_call_id, content))

    def set_extra(self, text: str) -> None:
        """Extra system text for the next request (such as relevant saved notes)."""
        self._extra = text or ""

    def messages(self) -> list[Message]:
        system = self._system_text + ("\n\n" + self._extra if self._extra else "")
        return [Message.system(system), *self._history]

    def clear(self) -> None:
        self._history.clear()

    def rollback_last_user(self) -> None:
        """Remove the last message if it is a user message (used after a failure)."""
        if self._history and self._history[-1].role == "user":
            self._history.pop()

    def __len__(self) -> int:
        return len(self._history)

    def _size(self) -> int:
        total = 0
        for message in self._history:
            total += len(message.content)
            for call in message.tool_calls:
                total += len(call.raw_arguments)
        return total

    def _add(self, message: Message) -> None:
        self._history.append(message)
        while len(self._history) > self._max_messages or self._size() > self._max_chars:
            cut = next(
                (i for i in range(1, len(self._history)) if self._history[i].role == "user"),
                None,
            )
            if cut is None:
                break
            del self._history[:cut]