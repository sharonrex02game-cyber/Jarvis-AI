import pytest

from config.models import ModelSelector
from core.brain import Brain
from core.errors import ProviderAuthError, ProviderConnectionError, ProviderError
from core.sample_tools import SAMPLE_TOOLS
from providers.base_provider import BaseProvider, ProviderResponse, ToolCall


class Scripted(BaseProvider):
    name = "scripted"

    def __init__(self, outcomes):
        self.outcomes = outcomes
        self.calls = []
        self.tools = None

    def complete(self, messages, tools=None, *, model=None):
        self.calls.append((model, list(messages)))
        self.tools = tools
        outcome = self.outcomes[model]
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome


def make_brain(outcomes):
    provider = Scripted(outcomes)
    return Brain(provider, ModelSelector("a/one", ("b/two",)), SAMPLE_TOOLS), provider


def roles(brain):
    return [m.role for m in brain.context.messages()]


def test_text_reply():
    brain, provider = make_brain({"a/one": ProviderResponse(content="Good evening.")})
    result = brain.ask("hello")
    assert result.response.content == "Good evening."
    assert result.model_used == "a/one"
    assert result.problems == {}
    assert provider.tools == SAMPLE_TOOLS


def test_valid_tool_call_gets_a_placeholder_result():
    call = ToolCall.from_raw("c1", "open_application", '{"application_name": "Notepad"}')
    brain, _ = make_brain({"a/one": ProviderResponse(tool_calls=(call,))})
    result = brain.ask("open notepad")
    assert result.problems == {}
    assert roles(brain) == ["system", "user", "assistant", "tool"]


def test_invalid_tool_call_is_reported():
    call = ToolCall.from_raw("c1", "launch_rockets", "{}")
    brain, _ = make_brain({"a/one": ProviderResponse(tool_calls=(call,))})
    result = brain.ask("do something")
    assert result.problems["c1"]


def test_fallback_when_the_first_model_fails():
    down = ProviderConnectionError("down", details={"retryable": True})
    brain, _ = make_brain({"a/one": down, "b/two": ProviderResponse(content="ok")})
    result = brain.ask("hi")
    assert result.model_used == "b/two"
    assert result.skipped[0][0] == "a/one"
    assert roles(brain) == ["system", "user", "assistant"]


def test_all_models_failing_raises_and_rolls_back():
    brain, _ = make_brain({"a/one": ProviderError("down"), "b/two": ProviderError("down")})
    with pytest.raises(ProviderError) as info:
        brain.ask("hi")
    assert "a/one" in info.value.message
    assert len(brain.context) == 0


def test_auth_error_stops_immediately():
    bad = ProviderAuthError("bad key", details={"retryable": False})
    brain, provider = make_brain({"a/one": bad, "b/two": ProviderResponse(content="ok")})
    with pytest.raises(ProviderAuthError):
        brain.ask("hi")
    assert len(provider.calls) == 1
    assert len(brain.context) == 0


def test_switch_model_changes_the_first_model_tried():
    ok = ProviderResponse(content="ok")
    brain, provider = make_brain({"a/one": ok, "b/two": ok})
    brain.switch_model("b/two")
    brain.ask("hi")
    assert provider.calls[0][0] == "b/two"


def test_reset_clears_the_conversation():
    brain, _ = make_brain({"a/one": ProviderResponse(content="ok")})
    brain.ask("hi")
    brain.reset()
    assert len(brain.context) == 0