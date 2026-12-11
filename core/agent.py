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
    skipped: tuple = ()  # models that failed and were skipped this turn


class Agent:
    def __init__(self, brain: Brain, engine: ExecutionEngine, max_steps: int = 8,
                 memory=None, status=None) -> None:
        self.brain = brain
        self.engine = engine
        self.max_steps = max_steps
        self.memory = memory
        self.status = status

    def _set(self, **fields) -> None:
        if self.status is not None:
            try:
                self.status.update(**fields)
            except Exception:
                pass

    def run(self, user_text: str) -> AgentResult:
        started = time.perf_counter()
        trace: list[str] = []
        model = ""
        pending: list = []
        skipped: list[str] = []
        self._set(state="thinking", task=" ".join(user_text.split())[:80], tool="")

        def finish(text: str, status: str) -> AgentResult:
            self._set(state="idle", task="", tool="", camera=False, **({"model": model} if model else {}))
            if self.memory is not None:
                try:
                    self.memory.log_task(user_text, trace, status)
                except Exception:
                    pass
            return AgentResult(text, trace, status, model, time.perf_counter() - started,
                               tuple(dict.fromkeys(skipped)))

        try:
            if self.memory is not None:
                try:
                    self.brain.context.set_extra(self.memory.context_for(user_text))
                except Exception:
                    pass
            result = self.brain.ask(user_text)
            skipped.extend(m for m, _ in result.skipped)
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
                    self._set(state="acting", tool=call.name, camera=call.name == "describe_camera")
                    outcome = self.engine.execute(call)
                    self._set(state="thinking", tool="", camera=False)
                    args = json.dumps(call.arguments)
                    status = "ok" if outcome.ok else f"FAILED: {outcome.error}"
                    trace.append(f"[tool] {call.name}({args}) -> {status}")
                    self.brain.context.add_tool_result(call.id, outcome.to_message())
                    pending.pop(0)
                result = self.brain.step()
                skipped.extend(m for m, _ in result.skipped)
        except KeyboardInterrupt:
            for call in pending:
                self.brain.context.add_tool_result(call.id, "Cancelled by the user.")
            return finish("", "stopped")
        except BaseException:
            self._set(state="idle", task="", tool="", camera=False)
            raise