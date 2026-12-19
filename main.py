
"""Jarvis entry point: command-line interface with the AI brain (Phase 2)."""
from __future__ import annotations

import json
import sys
from typing import Callable
from ui.status import StatusWriter
from config.models import CANDIDATES, Cooldowns, ModelSelector
from core.brain import Brain, BrainResult
from core.errors import ConfigurationError, JarvisError, ProviderAuthError, ProviderError
from core.lifecycle import Application
from core.sample_tools import SAMPLE_TOOLS
from providers.openrouter import OpenRouterProvider
from providers.retry import RetryingProvider
from providers.base_provider import Message
from memory.database import Database
from memory.memory_manager import MemoryManager
from security.authentication import Identity
from security.enrollment import handle_identity_command
from security.pin import PinStore
from vision.face_verification import FaceVerifier
from voice.speaker_verification import SpeakerEmbedder

from core.agent import Agent, AgentResult
from core.execution_engine import ExecutionEngine
from security.audit_log import AuditLog
from security.permissions import PermissionManager
from tools import build_registry

HELP_TEXT = """Commands:
  /help         show this help
  /status       show application and module status
  /models       list candidate models
  /model        show the current model
  /model NAME   switch model, for example /model provider/model-name
  /reset        clear the conversation
  /voice        talk to Jarvis by voice (say "Hey Jarvis")
  /memory       show what Jarvis remembers
  /forget ID    delete one memory (or: /forget all)
  /retry        clear model cooldowns and try all models again
  /identity     show identity setup;  /pin set, /enroll voice, /enroll face, /verify, /lock
  /dashboard    open the dashboard in your browser (/dashboard stop to close it)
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


def ask_confirmation(prompt: str) -> bool:
    try:
        answer = input(f"{prompt}\nAllow? (yes/no): ")
    except (EOFError, KeyboardInterrupt):
        return False
    return answer.strip().lower() in ("y", "yes")


def build_agent(app: Application) -> Agent | None:
    settings = app.settings
    if settings is None or not settings.has_api_key:
        return None
    provider = RetryingProvider(OpenRouterProvider(settings.openrouter_api_key, ""))

    def vision(data_url: str, question: str) -> str:
        try:
            reply = provider.complete(
                [Message.user(question, images=(data_url,))], None, model=settings.openrouter_vision_model
            )
        except ProviderError as exc:
            raise JarvisError(
                f"The photo or screenshot was captured fine, but the vision model failed: {exc.message}"
            ) from None
        return reply.content

    status = StatusWriter(settings.data_dir / "status.json")
    memory = MemoryManager(Database(settings.data_dir / "memory.db"))
    registry = build_registry(settings, vision, memory)
    audit = AuditLog(settings.data_dir / "audit.log")
    identity = Identity(
        settings.data_dir / "identity",
        PinStore(settings.data_dir / "identity" / "pin.json"),
        voice=SpeakerEmbedder(settings.project_root / "models" / "identity"),
        face=FaceVerifier(settings.project_root / "models" / "identity"),
        voice_threshold=settings.voice_threshold,
        session_minutes=settings.session_minutes,
        audit=audit,
    )
    identity.status = status
    permissions = PermissionManager(ask_confirmation, identity, status)
    engine = ExecutionEngine(registry, permissions, audit)
    selector = ModelSelector(
        settings.openrouter_model,
        settings.openrouter_fallback_models or None,
        Cooldowns(settings.data_dir / "model_cooldowns.json"),
    )
    status.update(model=selector.primary)
    brain = Brain(provider, selector, registry.specs(), placeholder_results=False)
    return Agent(brain, engine, memory=memory, status=status)

def format_agent_result(result: AgentResult) -> str:
    lines = list(result.trace)
    if result.skipped:
        lines.insert(0, f"(switched model: {', '.join(result.skipped)} unavailable)")
    if result.text.strip():
        lines.append(result.text.strip())
    if result.status == "stopped":
        lines.append("Task stopped.")
    elif result.status == "max_steps":
        lines.append("(stopped: too many steps without finishing)")
    lines.append(f"[{result.model} | {result.seconds:.1f}s]")
    return "\n".join(lines)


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
    app: Application, line: str, brain: Brain | None = None, agent: Agent | None = None
) -> tuple[str, bool]:
    """Return (text to show, keep_running)."""
    if agent is not None and brain is None:
        brain = agent.brain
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

        if command == "/voice":
            if agent is None:
                return NO_BRAIN, True
            from voice.conversation import run_voice

            try:
                run_voice(app, agent, restore_confirm=ask_confirmation,
                          identity=agent.engine.permissions.identity, status=agent.status)
            except JarvisError as exc:
                return f"Voice problem: {exc.message}", True
            return "Voice mode ended.", True
        if command == "/retry":
            if brain is None:
                return NO_BRAIN, True
            brain.selector.cooldowns.clear()
            return "Model cooldowns cleared. I will try all models again.", True
        if command in ("/memory", "/forget"):
            memory = getattr(agent, "memory", None)
            if memory is None:
                return "Memory is not available.", True
            if command == "/memory":
                rows = memory.list(limit=40)
                return "\n".join(f"{r['id']:>4}  [{r['category']}] {r['text']}" for r in rows) or "No memories saved.", True
            if argument == "all":
                memory.clear()
                return "All memories deleted.", True
            if argument.isdigit():
                return ("Deleted." if memory.forget(int(argument)) else "No memory with that id."), True
            return "Usage: /forget ID   or   /forget all", True
        if command in ("/identity", "/pin", "/enroll", "/verify", "/lock"):
            identity = agent.engine.permissions.identity if agent else None
            if identity is None:
                return NO_BRAIN, True
            try:
                return handle_identity_command(identity, command, argument), True
            except JarvisError as exc:
                return exc.message, True
        if command == "/dashboard":
            from ui.server import launch_dashboard

            return launch_dashboard(app.settings, argument), True
        return f"Unknown command '{command}'. Type /help.", True

    if brain is None:
        return NO_BRAIN, True
    try:
        if agent is not None:
            return format_agent_result(agent.run(text)), True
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
    agent: Agent | None = None,
) -> None:
    output_fn("Jarvis is ready. Type /help for commands.")
    shown = brain or (agent.brain if agent else None)
    if shown is not None:
        output_fn(f"AI model: {shown.selector.primary}")
    else:
        output_fn("AI brain not connected (no API key).")
    while True:
        try:
            line = input_fn("jarvis> ")
        except (EOFError, KeyboardInterrupt):
            output_fn("")
            output_fn("Shutting down.")
            return
        reply, keep_running = handle_command(app, line, brain, agent)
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

    agent = None
    try:
        try:
            agent = build_agent(app)
        except ConfigurationError as exc:
            print(f"AI agent disabled: {exc.message}")
        if agent is not None and app.settings.voice_on_start:
            print("Starting voice mode. Press Ctrl+C for the typed prompt (type /voice to come back).")
            print(handle_command(app, "/voice", None, agent)[0])
        run_cli(app, agent=agent)
    finally:
        if agent is not None:
            agent.brain.close()
        if agent is not None and agent.status is not None:
            agent.status.close()
        app.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())