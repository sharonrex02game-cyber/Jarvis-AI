import pytest

from config.models import ModelSelector
from config.settings import load_settings
from core.brain import Brain
from core.errors import ProviderAuthError
from core.lifecycle import Application
from core.sample_tools import SAMPLE_TOOLS
from main import build_brain, handle_command
from providers.base_provider import BaseProvider, ProviderResponse, ToolCall


class Scripted(BaseProvider):
    name = "scripted"

    def __init__(self, outcomes):
        self.outcomes = outcomes

    def complete(self, messages, tools=None, *, model=None):
        outcome = self.outcomes[model]
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome


def make_brain(outcomes):
    return Brain(Scripted(outcomes), ModelSelector("a/one", ("b/two",)), SAMPLE_TOOLS)


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in ("OPENROUTER_API_KEY", "OPENROUTER_MODEL", "OPENROUTER_FALLBACK_MODELS"):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def app(tmp_path):
    application = Application(load_settings(project_root=tmp_path))
    application.start()
    yield application
    application.stop()


def test_free_text_goes_to_the_brain(app):
    brain = make_brain({"a/one": ProviderResponse(content="Good evening.")})
    text, keep = handle_command(app, "hello", brain)
    assert "Good evening." in text
    assert "a/one" in text
    assert keep is True


def test_tool_calls_are_shown(app):
    call = ToolCall.from_raw("c1", "open_application", '{"application_name": "Notepad"}')
    brain = make_brain({"a/one": ProviderResponse(tool_calls=(call,))})
    text, _ = handle_command(app, "open notepad", brain)
    assert "[tool call] open_application" in text
    assert "Notepad" in text


def test_model_command_shows_and_switches(app):
    brain = make_brain({})
    text, _ = handle_command(app, "/model", brain)
    assert "a/one" in text
    handle_command(app, "/model x/y", brain)
    assert brain.selector.primary == "x/y"
    text, _ = handle_command(app, "/model bad", brain)
    assert "Invalid" in text
    assert brain.selector.primary == "x/y"


def test_models_command_lists_candidates(app):
    text, _ = handle_command(app, "/models")
    assert "nvidia/nemotron-3.5-super-vl:free" in text


def test_reset_command(app):
    brain = make_brain({"a/one": ProviderResponse(content="ok")})
    handle_command(app, "hi", brain)
    assert len(brain.context) == 2
    handle_command(app, "/reset", brain)
    assert len(brain.context) == 0


def test_auth_error_message_points_to_the_key(app):
    bad = ProviderAuthError("rejected", details={"retryable": False})
    text, keep = handle_command(app, "hi", make_brain({"a/one": bad}))
    assert "OPENROUTER_API_KEY" in text
    assert keep is True


def test_model_command_without_brain(app):
    text, _ = handle_command(app, "/model")
    assert "not connected" in text


def test_build_brain_without_key_returns_none(app):
    assert build_brain(app) is None


def test_build_brain_with_key(tmp_path):
    (tmp_path / ".env").write_text("OPENROUTER_API_KEY=secret123\n")
    application = Application(load_settings(project_root=tmp_path))
    application.start()
    try:
        brain = build_brain(application)
        assert brain is not None
        assert brain.selector.primary == "nvidia/nemotron-3.5-super-vl:free"
        brain.close()
    finally:
        application.stop()