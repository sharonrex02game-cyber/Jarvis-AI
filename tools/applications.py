"""Application launching. Only allowlisted applications can be opened."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from pathlib import Path

from core.errors import JarvisError
from core.tool_registry import Tool, ToolRegistry
from tools.windows import find_window, focus

# name: (command, process hint, window-title hint)
APPS = {
    "notepad": ("notepad", "notepad", "notepad"),
    "calculator": ("calc", "calculator", "calculator"),
    "chrome": ("chrome", "chrome", "chrome"),
    "edge": ("msedge", "msedge", "edge"),
    "vscode": ("code", "code", "visual studio code"),
    "explorer": ("explorer", "", "file explorer"),
    "paint": ("mspaint", "mspaint", "paint"),
}
ALIASES = {
    "vs code": "vscode", "visual studio code": "vscode", "code": "vscode",
    "google chrome": "chrome", "microsoft edge": "edge", "calc": "calculator",
    "file explorer": "explorer", "windows explorer": "explorer", "ms paint": "paint",
}


def _launch(command: str) -> None:
    try:
        path = shutil.which(command)
        if path:
            subprocess.Popen([path])
        else:
            os.startfile(command)  # type: ignore[attr-defined]
    except OSError as exc:
        raise JarvisError(f"Could not start '{command}': {exc}") from None


def register_application_tools(registry: ToolRegistry, apps_file: Path | None = None) -> None:
    apps = dict(APPS)
    if apps_file and Path(apps_file).is_file():
        try:
            extra = json.loads(Path(apps_file).read_text(encoding="utf-8"))
            for name, command in extra.items():
                apps[str(name).lower()] = (str(command), "", str(name).lower())
        except (OSError, ValueError):
            pass  # a broken apps.json must not stop Jarvis

    def open_application(application_name: str) -> dict:
        key = application_name.strip().lower()
        key = ALIASES.get(key, key)
        entry = apps.get(key)
        if entry is None:
            raise JarvisError(
                f"'{application_name}' is not an allowed application. Allowed: {', '.join(sorted(apps))}."
            )
        command, process_hint, title_hint = entry
        _launch(command)
        deadline = time.time() + 8
        while time.time() < deadline:
            window = find_window(process_hint, title_hint)
            if window:
                focus(window["hwnd"])
                return {"opened": key, "window": window["title"]}
            time.sleep(0.4)
        return {"opened": key, "window": None, "note": "Launched, but no window was detected yet."}

    registry.register(Tool(
        "open_application",
        "Open an allowlisted application (and bring its window to the front) by name, e.g. Notepad, Chrome, VS Code.",
        {"type": "object",
         "properties": {"application_name": {"type": "string"}},
         "required": ["application_name"]},
        open_application, timeout=20.0))