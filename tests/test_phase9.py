import pytest

from config.models import Cooldowns, ModelSelector
from core.agent import Agent
from core.brain import Brain
from core.errors import JarvisError, ProviderConnectionError, ProviderError, ProviderRateLimitError
from memory.database import Database
from memory.memory_manager import MemoryManager
from providers.base_provider import BaseProvider, ProviderResponse


class Scripted(BaseProvider):
    name = "scripted"

    def __init__(self, outcomes):
        self.outcomes, self.calls, self.last_messages = outcomes, [], None

    def complete(self, messages, tools=None, *, model=None):
        self.calls.append(model)
        self.last_messages = messages
        outcome = self.outcomes[model]
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome


def make_memory(path=":memory:"):
    return MemoryManager(Database(path))


def daily_limit():
    return ProviderRateLimitError("Rate limit exceeded: free-models-per-day.", details={"status": 429, "retryable": False})


def test_add_search_and_duplicates():
    memory = make_memory()
    first = memory.add("project", "Jarvis uses Python 3.12")
    assert memory.add("project", "jarvis uses python 3.12") == {"id": first["id"], "saved": False, "note": "already saved"}
    hits = memory.search("which python version")
    assert [h["id"] for h in hits] == [first["id"]]


def test_sensitive_and_invalid_memories_are_refused():
    memory = make_memory()
    for category, text in (("preference", "my password is hunter2"), ("preference", "card 4111 1111 1111 1111"),
                           ("wizard", "hello there"), ("preference", "ab")):
        with pytest.raises(JarvisError):
            memory.add(category, text)
    assert memory.list() == []


def test_list_forget_and_clear():
    memory = make_memory()
    a = memory.add("preference", "likes short answers")["id"]
    memory.add("project", "main project is Jarvis")
    assert len(memory.list()) == 2 and len(memory.list("project")) == 1
    assert memory.forget(a) is True and memory.forget(a) is False
    memory.clear()
    assert memory.list() == []


def test_context_has_relevant_notes_but_not_task_history():
    memory = make_memory()
    memory.add("preference", "I prefer short answers")
    memory.add("project", "Jarvis project uses Python 3.12")
    memory.log_task("open notepad", ["[tool] open_application({}) -> ok"], "done")
    text = memory.context_for("what python version does the jarvis project use")
    assert "short answers" in text and "Python 3.12" in text and "data about them" in text
    assert "open notepad" not in text


def test_task_history_is_capped_and_records_tools():
    memory = make_memory()
    for i in range(105):
        memory.log_task(f"task {i}", ["[tool] open_application({}) -> ok"], "done")
    rows = memory.list("task_history", limit=500)
    assert len(rows) == 100 and "open_application" in rows[0]["text"]


def test_memory_survives_a_restart(tmp_path):
    make_memory(tmp_path / "m.db").add("project", "Jarvis uses Python")
    assert make_memory(tmp_path / "m.db").search("python")


def test_agent_sends_relevant_notes_and_logs_the_task():
    memory = make_memory()
    memory.add("preference", "The user likes short answers")
    provider = Scripted({"a/one": ProviderResponse(content="ok")})
    agent = Agent(Brain(provider, ModelSelector("a/one", ()), []), None, memory=memory)
    result = agent.run("give me short answers please")
    assert result.status == "done"
    assert "short answers" in provider.last_messages[0].content
    assert len(memory.list("task_history")) == 1


def test_daily_limit_skips_all_free_models_and_uses_a_paid_one():
    provider = Scripted({"a/one:free": daily_limit(), "b/two:free": daily_limit(), "c/three": ProviderResponse(content="paid ok")})
    brain = Brain(provider, ModelSelector("a/one:free", ("b/two:free", "c/three")), [])
    assert brain.ask("hi").model_used == "c/three"
    assert provider.calls == ["a/one:free", "c/three"]
    brain.ask("again")
    assert provider.calls == ["a/one:free", "c/three", "c/three"]

    provider = Scripted({"a/one:free": daily_limit(), "b/two:free": daily_limit()})
    brain = Brain(provider, ModelSelector("a/one:free", ("b/two:free",)), [])
    with pytest.raises(ProviderError):
        brain.ask("hi")
    used = len(provider.calls)
    with pytest.raises(ProviderError, match="cooling down"):
        brain.ask("hi")
    assert len(provider.calls) == used


def test_a_failing_model_is_skipped_on_the_next_request():
    down = ProviderConnectionError("down", details={"retryable": True})
    provider = Scripted({"a/one": down, "b/two": ProviderResponse(content="ok")})
    brain = Brain(provider, ModelSelector("a/one", ("b/two",)), [])
    first = brain.ask("hi")
    assert first.model_used == "b/two" and first.skipped[0][0] == "a/one"
    brain.ask("again")
    assert provider.calls == ["a/one", "b/two", "b/two"]


def test_cooldowns_are_saved_across_restarts(tmp_path):
    Cooldowns(tmp_path / "c.json").set("a/one", 100)
    assert Cooldowns(tmp_path / "c.json").active("a/one")
    assert not Cooldowns(tmp_path / "c.json").active("b/two")