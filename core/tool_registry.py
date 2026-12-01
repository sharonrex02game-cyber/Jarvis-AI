"""Central registry of tools. New modules register tools here."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from core.errors import ModuleError
from providers.base_provider import ToolSpec


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    parameters: dict
    function: Callable[..., Any]
    permission_level: int = 1  # 1 automatic, 2 sensitive, 3 high-impact
    timeout: float = 15.0

    def spec(self) -> ToolSpec:
        return ToolSpec(self.name, self.description, self.parameters)


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        if not tool.name or tool.name in self._tools:
            raise ModuleError(f"Tool '{tool.name}' is empty or already registered.")
        if tool.permission_level not in (1, 2, 3):
            raise ModuleError("permission_level must be 1, 2 or 3.")
        self._tools[tool.name] = tool

    def get(self, name: str) -> Tool | None:
        return self._tools.get(name)

    def specs(self) -> list[ToolSpec]:
        return [t.spec() for t in self._tools.values()]