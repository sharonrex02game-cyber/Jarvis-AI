import json
from dataclasses import replace

import pytest

from config.settings import load_settings
from core.errors import JarvisError
from core.execution_engine import ExecutionEngine
from providers.base_provider import ToolCall
from security.audit_log import AuditLog
from security.permissions import PermissionManager
from tools import build_registry
from tools.keyboard import normalize_keys


def setup(tmp_path, confirm=lambda prompt: False):
    extra = tmp_path / "Python Projects"
    extra.mkdir(exist_ok=True)
    settings = replace(load_settings(project_root=tmp_path), allowed_dirs=(str(extra),))
    registry = build_registry(settings)
    audit = AuditLog(settings.data_dir / "audit.log")
    return registry, ExecutionEngine(registry, PermissionManager(confirm), audit), extra


def run(engine, name, **args):
    return engine.execute(ToolCall.from_raw("c1", name, json.dumps(args)))


def test_authorised_folder_works_and_outside_is_blocked(tmp_path):
    _, engine, extra = setup(tmp_path)
    assert run(engine, "write_file", path=str(extra / "java.py"), content="print(1)").ok
    assert (extra / "java.py").read_text() == "print(1)"
    assert not run(engine, "write_file", path=str(tmp_path / "evil.txt"), content="x").ok
    assert not run(engine, "write_file", path=str(extra / ".." / "evil.txt"), content="x").ok
    assert not (tmp_path / "evil.txt").exists()


def test_existing_files_are_protected(tmp_path):
    _, engine, extra = setup(tmp_path)
    file = extra / "a.txt"
    file.write_text("old")
    assert not run(engine, "write_file", path=str(file), content="new").ok
    assert not run(engine, "overwrite_file", path=str(file), content="new").ok  # denied
    assert file.read_text() == "old"
    _, approving, _ = setup(tmp_path, confirm=lambda prompt: True)
    assert run(approving, "overwrite_file", path=str(file), content="new").ok
    assert file.read_text() == "new"


def test_rename_and_move(tmp_path):
    _, engine, extra = setup(tmp_path, confirm=lambda prompt: True)
    (extra / "a.txt").write_text("x")
    assert run(engine, "rename_file", path=str(extra / "a.txt"), new_name="b.txt").ok
    assert not run(engine, "rename_file", path=str(extra / "b.txt"), new_name="sub\\c.txt").ok
    assert run(engine, "move_path", source=str(extra / "b.txt"), destination=str(extra / "sub" / "b.txt")).ok
    assert (extra / "sub" / "b.txt").exists()


def test_sensitive_tools_need_confirmation(tmp_path):
    registry, _, _ = setup(tmp_path)
    for name in ("delete_file", "overwrite_file", "replace_in_file", "move_path", "close_window", "mouse_click"):
        assert registry.get(name).permission_level == 2


def test_only_allowlisted_applications_can_be_opened(tmp_path):
    registry, _, _ = setup(tmp_path)
    with pytest.raises(JarvisError):
        registry.get("open_application").function("format c:")


def test_dangerous_shortcuts_are_blocked(tmp_path):
    for keys in (["win", "r"], ["alt", "f4"], ["ctrl", "alt", "delete"]):
        with pytest.raises(JarvisError):
            normalize_keys(keys)
    assert normalize_keys(["Ctrl", "S"]) == ["ctrl", "s"]