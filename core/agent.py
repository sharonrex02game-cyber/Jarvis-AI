"""Agent loop: ask the brain, run the requested tools, feed results back, repeat."""
from __future__ import annotations

import json
import time
from dataclasses import dataclass

from core.brain import Brain
from core.execution_engine import ExecutionEngine


@dataclass(frozen=True)
class AgentResult:
    text: str
    trace: list
    status: str  # done | max_steps | stopped
    model: str
    seconds: float


class Agent:
    def __init__(self, brain: Brain, engine: ExecutionEngine, max_steps: int = 8) -> None:
        self.brain = brain
        self.engine = engine
        self.max_steps = max_steps

    def run(self, user_text: str) -> AgentResult:
        started = time.perf_counter()
        trace: list[str] = []
        model = ""
        pending: list = []

        def finish(text: str, status: str) -> AgentResult:
            return AgentResult(text, trace, status, model, time.perf_counter() - started)

        try:
            result = self.brain.ask(user_text)
            steps = 0
            while True:
                model = result.model_used
                pending = list(result.response.tool_calls)
                if not pending:
                    return finish(result.response.content, "done")
                if steps >= self.max_steps:
                    for call in pending:
                        self.brain.context.add_tool_result(call.id, "Not executed: step limit reached.")
                    return finish("", "max_steps")
                steps += 1
                while pending:
                    call = pending[0]
                    outcome = self.engine.execute(call)
                    args = json.dumps(call.arguments)
                    status = "ok" if outcome.ok else f"FAILED: {outcome.error}"
                    trace.append(f"[tool] {call.name}({args}) -> {status}")
                    self.brain.context.add_tool_result(call.id, outcome.to_message())
                    pending.pop(0)
                result = self.brain.step()
        except KeyboardInterrupt:
            for call in pending:
                self.brain.context.add_tool_result(call.id, "Cancelled by the user.")
            return finish("", "stopped")