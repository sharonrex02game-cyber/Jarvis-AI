import pytest

from core.errors import ModuleError
from core.module_base import Module
from core.module_loader import ModuleLoader


class Recorder(Module):
    def __init__(self, name, events, fail_start=False, fail_stop=False):
        self.name = name
        self.events = events
        self.fail_start = fail_start
        self.fail_stop = fail_stop

    def start(self):
        if self.fail_start:
            raise RuntimeError("start boom")
        self.events.append(f"start:{self.name}")

    def stop(self):
        if self.fail_stop:
            raise RuntimeError("stop boom")
        self.events.append(f"stop:{self.name}")


def test_duplicate_name_is_rejected():
    loader = ModuleLoader()
    loader.register(Recorder("a", []))
    with pytest.raises(ModuleError):
        loader.register(Recorder("a", []))


def test_empty_name_is_rejected():
    with pytest.raises(ModuleError):
        ModuleLoader().register(Recorder("", []))


def test_failed_start_does_not_stop_other_modules():
    events = []
    loader = ModuleLoader()
    loader.register(Recorder("bad", events, fail_start=True))
    loader.register(Recorder("good", events))
    loader.start_all()
    status = loader.status()
    assert status["bad"]["state"] == "failed"
    assert status["good"]["state"] == "running"
    assert events == ["start:good"]


def test_modules_stop_in_reverse_order_and_failed_ones_are_skipped():
    events = []
    loader = ModuleLoader()
    loader.register(Recorder("a", events))
    loader.register(Recorder("bad", events, fail_start=True))
    loader.register(Recorder("c", events))
    loader.start_all()
    loader.stop_all()
    assert events == ["start:a", "start:c", "stop:c", "stop:a"]


def test_a_failing_stop_does_not_block_other_modules():
    events = []
    loader = ModuleLoader()
    loader.register(Recorder("a", events))
    loader.register(Recorder("b", events, fail_stop=True))
    loader.start_all()
    loader.stop_all()
    assert "stop:a" in events
    assert loader.status()["b"]["state"] == "failed"


def test_status_reports_health_for_running_modules():
    loader = ModuleLoader()
    loader.register(Recorder("a", []))
    loader.start_all()
    assert loader.status()["a"]["health"] == {"ok": True}