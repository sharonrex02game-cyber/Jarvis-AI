"""Jarvis entry point: command-line interface with the AI brain (Phase 2)."""
from __future__ import annotations

import json
import sys
from typing import Callable

from config.models import CANDIDATES, ModelSelector
from core.brain import Brain, BrainResult
from core.errors import ConfigurationError, JarvisError, ProviderAuthError
from core.lifecycle import Application
from core.sample_tools import SAMPLE_TOOLS
from providers.openrouter import OpenRouterProvider
from providers.retry import RetryingProvider

HELP_TEXT = """Commands:
  /help         show this help
  /status       show application and module status
  /models       list candidate models
  /model        show the current model
  /model NAME   switch model, for example /model provider/model-name
  /reset        clear the conversation
  /quit         shut down Jarvis

Any other text is sent to the AI. Tool calls are shown but not executed yet."""

NO_BRAIN = (
    "The AI brain is not connected yet (Phase 2). "
    "Add OPENROUTER_API_KEY to your .env file and restart Jarvis."
)


def build_brain(app: Application) -> Brain | None:
    """Create the brain, or return None if no API key is configured."""
    settings = app.settings
    if settings is None or not settings.has_api_key:
        return None
    provider = RetryingProvider(OpenRouterProvider(settings.openrouter_api_key, ""))
    selector = ModelSelector(
        settings.openrouter_model, settings.openrouter_fallback_models or None
    )
    return Brain(provider, selector, SAMPLE_TOOLS)


def format_result(result: BrainResult) -> str:
    lines = []
    for model, reason in result.skipped:
        lines.append(f"(model {model} failed: {reason}; trying the next one)")
    content = result.response.content.strip()
    if content:
        lines.append(content)
    for call in result.response.tool_calls:
        args = json.dumps(call.arguments) if call.arguments else "{}"
        lines.append(f"[tool call] {call.name}({args})   (not executed yet)")
        for problem in result.problems.get(call.id, []):
            lines.append(f"  ! {problem}")
    if not content and not result.response.tool_calls:
        lines.append("(the model returned an empty reply)")
    lines.append(f"[{result.model_used} | {result.seconds:.1f}s]")
    return "\n".join(lines)


def handle_command(
    app: Application, line: str, brain: Brain | None = None
) -> tuple[str, bool]:
    """Return (text to show, keep_running)."""
    text = line.strip()
    if not text:
        return "", True

    if text.startswith("/"):
        parts = text.split(maxsplit=1)
        command = parts[0].lower()
        argument = parts[1].strip() if len(parts) > 1 else ""
        if command == "/help":
            return HELP_TEXT, True
        if command == "/status":
            return json.dumps(app.status(), indent=2), True
        if command in ("/quit", "/exit"):
            return "Shutting down.", False
        if command == "/models":
            current = brain.selector.primary if brain else ""
            lines = ["Candidate models (* = current):"]
            for info in CANDIDATES:
                marker = "*" if info.slug == current else " "
                lines.append(f" {marker} {info.slug}\n     {info.notes}")
            return "\n".join(lines), True
        if command == "/model":
            if brain is None:
                return NO_BRAIN, True
            if not argument:
                fallbacks = ", ".join(brain.selector.fallbacks) or "(none)"
                return (
                    f"Current model: {brain.selector.primary}\nFallbacks: {fallbacks}",
                    True,
                )
            try:
                brain.switch_model(argument)
            except ConfigurationError as exc:
                return exc.message, True
            return f"Model switched to {brain.selector.primary}.", True
        if command == "/reset":
            if brain is not None:
                brain.reset()
            return "Conversation cleared.", True
        return f"Unknown command '{command}'. Type /help.", True

    if brain is None:
        return NO_BRAIN, True
    try:
        result = brain.ask(text)
    except ProviderAuthError as exc:
        return f"{exc.message}\nCheck OPENROUTER_API_KEY in your .env file.", True
    except JarvisError as exc:
        return f"Problem: {exc.message}", True
    return format_result(result), True


def run_cli(
    app: Application,
    input_fn: Callable[[str], str] = input,
    output_fn: Callable[[str], None] = print,
    brain: Brain | None = None,
) -> None:
    output_fn("Jarvis is ready. Type /help for commands.")
    if brain is not None:
        output_fn(f"AI model: {brain.selector.primary}")
    else:
        output_fn("AI brain not connected (no API key).")
    while True:
        try:
            line = input_fn("jarvis> ")
        except (EOFError, KeyboardInterrupt):
            output_fn("")
            output_fn("Shutting down.")
            return
        reply, keep_running = handle_command(app, line, brain)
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

    brain = None
    try:
        try:
            brain = build_brain(app)
        except ConfigurationError as exc:
            print(f"AI brain disabled: {exc.message}")
        run_cli(app, brain=brain)
    finally:
        if brain is not None:
            brain.close()
        app.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())