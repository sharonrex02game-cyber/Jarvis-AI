"""Permission manager. The tool's level is fixed at registration, never chosen by the AI."""
from __future__ import annotations

from typing import Callable

from core.tool_registry import Tool


class PermissionManager:
    def __init__(self, confirm: Callable[[str], bool] | None = None, identity=None, status=None) -> None:
        self._confirm = confirm or (lambda prompt: False)  # no confirm callback = deny
        self.identity = identity
        self.status = status

    def set_confirm(self, confirm: Callable[[str], bool]) -> None:
        self._confirm = confirm

    def _pending(self, text: str) -> None:
        if self.status is not None:
            try:
                self.status.update(pending=text)
            except Exception:
                pass

    def check(self, tool: Tool, arguments: dict) -> tuple[bool, str]:
        if self.identity is not None:
            reason = self.identity.gate(tool.permission_level)
            if reason:
                return False, reason
        if tool.permission_level == 1:
            return True, "auto"
        label = "SENSITIVE" if tool.permission_level == 2 else "HIGH-IMPACT"
        summary = ", ".join(f"{k}={str(v)[:60]!r}" for k, v in arguments.items())
        prompt = f"{label} action requested: {tool.name}({summary})"
        self._pending(prompt)
        try:
            approved = bool(self._confirm(prompt))
        finally:
            self._pending("")
        return approved, "confirmed" if approved else "denied"