import pytest

from config.settings import load_settings
from core.lifecycle import AppState, Application
from core.module_base import Module


class Counter(Module):
    def __init__(self, name="counter", fail_start=False):
        self.name = name
        self.fail_start = fail_start
        self.starts = 0
        self.stops = 0

    def start(self):
        if self.fail_start:
            raise RuntimeError("boom")
        self.starts += 1

    def stop(self):
        self.stops += 1


@pytest.fixture
def settings(tmp_path):
    return load_settings(project_root=tmp_path)


def test_start_and_stop_change_state(settings):
    app = Application(settings)
    assert app.state is AppState.CREATED
    app.start()
    assert app.state is AppState.RUNNING
    app.stop()
    assert app.state is AppState.STOPPED


def test_stop_before_start_and_twice_is_safe(settings):
    app = Application(settings)
    app.stop()
    app.start()
    app.stop()
    app.stop()
    assert app.state is AppState.STOPPED


def test_start_twice_does_not_restart_modules(settings):
    module = Counter()
    app = Application(settings, [module])
    app.start()
    app.start()
    app.stop()
    assert module.starts == 1
    assert module.stops == 1


def test_twenty_start_stop_cycles(settings):
    module = Counter()
    app = Application(settings, [module])
    for _ in range(20):
        app.start()
        app.stop()
    assert module.starts == 20
    assert module.stops == 20
    assert app.state is AppState.STOPPED


def test_failing_module_does_not_stop_the_app(settings):
    good = Counter("good")
    bad = Counter("bad", fail_start=True)
    app = Application(settings, [bad, good])
    app.start()
    status = app.status()
    assert app.state is AppState.RUNNING
    assert status["modules"]["bad"]["state"] == "failed"
    assert status["modules"]["good"]["state"] == "running"
    app.stop()


def test_context_manager_stops_on_exception(settings):
    module = Counter()
    app = Application(settings, [module])
    with pytest.raises(ValueError):
        with app:
            raise ValueError("crash")
    assert app.state is AppState.STOPPED
    assert module.stops == 1


def test_status_hides_api_key_value(tmp_path):
    (tmp_path / ".env").write_text("OPENROUTER_API_KEY=secret123\n")
    app = Application(load_settings(project_root=tmp_path))
    app.start()
    status = app.status()
    app.stop()
    assert status["api_key_set"] is True
    assert "secret123" not in str(status)