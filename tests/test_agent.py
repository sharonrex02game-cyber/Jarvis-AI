import json

from config.models import ModelSelector
from config.settings import load_settings
from core.agent import Agent
from core.brain import Brain
from core.execution_engine import ExecutionEngine
from providers.base_provider import BaseProvider, ProviderResponse, ToolCall
from security.audit_log import AuditLog
from security.permissions import PermissionManager
from tools import build_registry


class Scripted(BaseProvider):
    name = "scripted"

    def __init__(self, responses):
        self._it = iter(responses)

    def complete(self, messages, tools=None, *, model=None):
        return next(self._it)


def call(name, **args):
    return ProviderResponse(tool_calls=(ToolCall.from_raw("c1", name, json.dumps(args)),))


def text(content):
    return ProviderResponse(content=content)


def make(tmp_path, responses, confirm=lambda prompt: False, max_steps=8):
    settings = load_settings(project_root=tmp_path)
    registry = build_registry(settings)
    engine = ExecutionEngine(registry, PermissionManager(confirm), AuditLog(settings.data_dir / "audit.log"))
    brain = Brain(Scripted(responses), ModelSelector("a/one", ()), registry.specs(), placeholder_results=False)
    return Agent(brain, engine, max_steps), settings.data_dir / "workspace"


def test_multi_step_task_runs_tools_in_sequence(tmp_path):
    agent, ws = make(tmp_path, [
        call("write_file", path="hello.py", content="print('Hello World')"),
        call("read_file", path="hello.py"),
        text("Done."),
    ])
    result = agent.run("create hello.py and check it")
    assert result.status == "done" and result.text == "Done."
    assert len(result.trace) == 2 and all("-> ok" in t for t in result.trace)
    assert (ws / "hello.py").read_text() == "print('Hello World')"


def test_sensitive_tool_needs_confirmation(tmp_path):
    agent, ws = make(tmp_path, [call("delete_file", path="a.txt"), text("ok")])
    (ws / "a.txt").write_text("x")
    result = agent.run("delete a.txt")
    assert (ws / "a.txt").exists() and "denied" in result.trace[0]

    agent, ws = make(tmp_path, [call("delete_file", path="a.txt"), text("ok")], confirm=lambda p: True)
    agent.run("delete a.txt")
    assert not (ws / "a.txt").exists()


def test_path_traversal_is_blocked(tmp_path):
    agent, _ = make(tmp_path, [call("write_file", path="../../evil.txt", content="x"), text("ok")])
    result = agent.run("write outside")
    assert "FAILED" in result.trace[0] and not (tmp_path / "evil.txt").exists()


def test_unknown_tool_does_not_crash(tmp_path):
    agent, _ = make(tmp_path, [call("launch_rockets"), text("sorry")])
    result = agent.run("go")
    assert "Unknown tool" in result.trace[0] and result.status == "done"


def test_step_limit_stops_a_runaway_loop(tmp_path):
    agent, _ = make(tmp_path, [call("get_current_time")] * 10, max_steps=2)
    assert agent.run("loop").status == "max_steps"