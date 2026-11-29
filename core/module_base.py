"""The interface every Jarvis module follows.

A module is an independent capability (voice, vision, browser, memory...).
Future modules subclass Module and are registered with the ModuleLoader,
so the core never has to change when a new module is added.
"""
from __future__ import annotations

from enum import Enum


class ModuleState(str, Enum):
    REGISTERED = "registered"
    RUNNING = "running"
    FAILED = "failed"
    STOPPED = "stopped"


class Module:
    """Base class for all modules. Override start, stop and health as needed."""

    name: str = ""

    def start(self) -> None:
        """Acquire resources. Raise an exception if the module cannot start."""

    def stop(self) -> None:
        """Release resources. Must be safe to call even after a failed start."""

    def health(self) -> dict:
        """Return a small status dict, for example {'ok': True}."""
        return {"ok": True}