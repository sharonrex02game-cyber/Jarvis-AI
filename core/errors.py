"""Structured error types for Jarvis.

Every Jarvis-specific failure derives from JarvisError so that callers can
catch one base type and so errors can be returned in a structured form
(for example, to the AI brain when a tool fails).
"""


class JarvisError(Exception):
    """Base class for all Jarvis errors."""

    code = "jarvis_error"

    def __init__(self, message: str, *, details: dict | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}

    def to_dict(self) -> dict:
        """Return a structured, serialisable description of the error."""
        return {
            "error": self.code,
            "message": self.message,
            "details": self.details,
        }


class ConfigurationError(JarvisError):
    """Settings are missing or invalid."""

    code = "configuration_error"


class ModuleError(JarvisError):
    """A module failed to load, start, run or stop."""

    code = "module_error"