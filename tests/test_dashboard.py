import json
import time

import psutil

from config.settings import load_settings
from ui.server import STATIC, UI_DIR, build_state, host_allowed, read_agent_status, read_cooldowns, read_history
from ui.status import StatusWriter


def test_status_writer_reports_online_then_offline(tmp_path):
    path = tmp_path / "status.json"
    writer = StatusWriter(path)
    writer.update(state="thinking", task="open notepad")
    status = read_agent_status(path)
    assert status["online"] is True and status["state"] == "thinking" and status["task"] == "open notepad"
    writer.close()
    assert read_agent_status(path) == {"online": False}


def test_dead_or_reused_pid_counts_as_offline(tmp_path):
    path = tmp_path / "status.json"
    me = psutil.Process()
    path.write_text(json.dumps({"pid": me.pid, "started": me.create_time() - 500}))
    assert read_agent_status(path)["online"] is False
    path.write_text(json.dumps({"pid": 4_000_000, "started": time.time()}))
    assert read_agent_status(path)["online"] is False


def test_history_is_newest_first_and_tolerates_bad_lines(tmp_path):
    audit = tmp_path / "audit.log"
    lines = [
        json.dumps({"time": "2026-12-11T10:00:01", "tool": "open_application", "ok": True, "decision": "auto"}),
        "not json at all",
        json.dumps({"time": "2026-12-11T10:00:02", "event": "verify", "method": "voice", "ok": True}),
        json.dumps({"time": "2026-12-11T10:00:03", "tool": "delete_file", "ok": False, "error": "x" * 500}),
    ]
    audit.write_text("\n".join(lines), encoding="utf-8")
    rows = read_history(audit, limit=2)
    assert [r["tool"] for r in rows] == ["delete_file", "verify voice"]
    assert len(rows[0]["error"]) == 120 and rows[0]["time"] == "10:00:03"
    assert len(read_history(audit)) == 3 and read_history(tmp_path / "missing.log") == []


def test_only_active_cooldowns_are_listed(tmp_path):
    path = tmp_path / "c.json"
    path.write_text(json.dumps({"a/one": time.time() + 600, "b/two": time.time() - 5}))
    rows = read_cooldowns(path)
    assert [r["name"] for r in rows] == ["a/one"] and 590 <= rows[0]["seconds"] <= 600


def test_only_local_host_headers_are_accepted():
    assert host_allowed("127.0.0.1:8765", 8765) and host_allowed("localhost:8765", 8765)
    for bad in ("evil.com", "127.0.0.1:9999", "evil.com:8765", ""):
        assert not host_allowed(bad, 8765)


def test_state_has_everything_the_page_needs_and_no_secrets(tmp_path):
    (tmp_path / ".env").write_text("OPENROUTER_API_KEY=secret123\n")
    state = build_state(load_settings(project_root=tmp_path), "Test GPU")
    assert set(state) == {"system", "agent", "modules", "ai", "history"}
    assert state["agent"]["online"] is False and state["system"]["gpu"] == "Test GPU"
    assert state["ai"]["api_key"] is True and len(state["modules"]) >= 6
    assert "secret123" not in json.dumps(state)

def test_every_page_asset_exists_on_disk():
    for path, (name, _) in STATIC.items():
        assert (UI_DIR / name).is_file(), f"{path} points at a missing file: {name}"
    assert "/orb.js" in STATIC