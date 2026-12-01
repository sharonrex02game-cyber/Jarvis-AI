"""Validates, permission-checks and runs tools. The AI never runs anything directly."""
from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from dataclasses import dataclass
from typing import Any

from core.errors import JarvisError
from core.logger import get_logger
from core.tool_check import check_tool_call
from core.tool_registry import ToolRegistry
from providers.base_provider import ToolCall
from security.audit_log import AuditLog
from security.permissions import PermissionManager

log = get_logger("engine")


@dataclass(frozen=True)
class ToolResult:
    ok: bool
    output: Any = None
    error: str = ""

    def to_message(self, limit: int = 4000) -> str:
        data = {"ok": True, "result": self.output} if self.ok else {"ok": False, "error": self.error}
        text = json.dumps(data, default=str)
        return text if len(text) <= limit else text[:limit] + " ...[truncated]"


class ExecutionEngine:
    def __init__(self, registry: ToolRegistry, permissions: PermissionManager, audit: AuditLog) -> None:
        self.registry = registry
        self.permissions = permissions
        self.audit = audit

    def execute(self, call: ToolCall) -> ToolResult:
        tool = self.registry.get(call.name)
        if tool is None:
            return self._done(call, 0, "rejected", ToolResult(False, error=f"Unknown tool '{call.name}'."))
        problems = check_tool_call(call, [tool.spec()])
        if problems:
            return self._done(call, tool.permission_level, "invalid",
                              ToolResult(False, error="Invalid tool call: " + " ".join(problems)))
        approved, decision = self.permissions.check(tool, call.arguments)
        if not approved:
            return self._done(call, tool.permission_level, decision,
                              ToolResult(False, error="The user denied permission for this action."))

        executor = ThreadPoolExecutor(max_workers=1)
        try:
            future = executor.submit(tool.function, **call.arguments)
            result = ToolResult(True, output=future.result(timeout=tool.timeout))
        except FutureTimeout:
            result = ToolResult(False, error=f"The tool timed out after {tool.timeout:.0f} seconds.")
        except JarvisError as exc:
            result = ToolResult(False, error=exc.message)
        except Exception as exc:
            log.exception("Tool %s crashed", call.name)
            result = ToolResult(False, error=f"Tool failed: {type(exc).__name__}: {exc}")
        finally:
            executor.shutdown(wait=False)
        return self._done(call, tool.permission_level, decision, result)

    def _done(self, call: ToolCall, level: int, decision: str, result: ToolResult) -> ToolResult:
        self.audit.record(
            tool=call.name,
            arguments=str(call.arguments)[:200],
            level=level,
            decision=decision,
            ok=result.ok,
            error=result.error,
        )
        return result