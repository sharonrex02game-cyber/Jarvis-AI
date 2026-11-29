"""Jarvis entry point: a basic command-line interface (Phase 1)."""
from __future__ import annotations

import json
import sys
from typing import Callable

from core.errors import ConfigurationError
from core.lifecycle import Application

HELP_TEXT = """Commands:
  /help    show this help
  /status  show application and module status
  /quit    shut down Jarvis

AI conversation is not connected yet (Phase 2)."""


def handle_command(app: Application, line: str) -> tuple[str, bool]:
    """Return (text to show, keep_running)."""
    text = line.strip()
    if not text:
        return "", True
    if text.startswith("/"):
        command = text.split()[0].lower()
        if command == "/help":
            return HELP_TEXT, True
        if command == "/status":
            return json.dumps(app.status(), indent=2), True
        if command in ("/quit", "/exit"):
            return "Shutting down.", False
        return f"Unknown command '{command}'. Type /help.", True
    return "The AI brain is not connected yet (Phase 2). Type /help.", True


def run_cli(
    app: Application,
    input_fn: Callable[[str], str] = input,
    output_fn: Callable[[str], None] = print,
) -> None:
    output_fn("Jarvis is ready. Type /help for commands.")
    while True:
        try:
            line = input_fn("jarvis> ")
        except (EOFError, KeyboardInterrupt):
            output_fn("")
            output_fn("Shutting down.")
            return
        reply, keep_running = handle_command(app, line)
        if reply:
            output_fn(reply)
        if not keep_running:
            return


def main() -> int:
    app = Application()
    try:
        app.start()
    except ConfigurationError as exc:
        print(f"Configuration problem: {exc.message}")
        if exc.details:
            print(f"Details: {exc.details}")
        return 2
    try:
        run_cli(app)
    finally:
        app.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())