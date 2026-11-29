import pytest

from config.settings import load_settings
from core.lifecycle import AppState, Application
from main import handle_command, run_cli


@pytest.fixture
def app(tmp_path):
    application = Application(load_settings(project_root=tmp_path))
    application.start()
    yield application
    application.stop()


def make_input(lines):
    items = iter(lines)

    def fake_input(prompt):
        value = next(items)
        if isinstance(value, BaseException):
            raise value
        return value

    return fake_input


def test_help_lists_commands(app):
    text, keep = handle_command(app, "/help")
    assert "/quit" in text
    assert keep is True


def test_status_shows_running(app):
    text, keep = handle_command(app, "/status")
    assert '"running"' in text
    assert keep is True


def test_quit_stops_the_loop(app):
    _, keep = handle_command(app, "/quit")
    assert keep is False


def test_unknown_command_and_free_text(app):
    text, keep = handle_command(app, "/nope")
    assert "Unknown command" in text and keep is True
    text, keep = handle_command(app, "hello jarvis")
    assert "Phase 2" in text and keep is True


def test_empty_line_is_ignored(app):
    assert handle_command(app, "   ") == ("", True)


def test_run_cli_exits_on_quit(app):
    out = []
    run_cli(app, make_input(["/help", "/quit"]), out.append)
    assert any("Commands:" in line for line in out)


def test_run_cli_exits_on_ctrl_c_and_eof(app):
    run_cli(app, make_input([KeyboardInterrupt()]), lambda _: None)
    run_cli(app, make_input([EOFError()]), lambda _: None)
    assert app.state is AppState.RUNNING