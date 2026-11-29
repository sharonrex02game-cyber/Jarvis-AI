"""Application lifecycle: start, status and clean shutdown.

stop() is always safe to call: before start, twice in a row, or after a
failure. The application can be started again after it has been stopped.
"""
from __future__ import annotations

from enum import Enum

from config.settings import Settings, load_settings
from core.logger import get_logger, setup_logging, shutdown_logging
from core.module_base import Module
from core.module_loader import ModuleLoader

log = get_logger("lifecycle")


class AppState(str, Enum):
    CREATED = "created"
    RUNNING = "running"
    STOPPED = "stopped"


class Application:
    def __init__(
        self,
        settings: Settings | None = None,
        modules: list[Module] | None = None,
    ) -> None:
        self._given_settings = settings
        self._module_list = list(modules or [])
        self.settings: Settings | None = None
        self.loader = ModuleLoader()
        self.state = AppState.CREATED

    def start(self) -> None:
        if self.state is AppState.RUNNING:
            return
        self.settings = self._given_settings or load_settings()
        setup_logging(self.settings)
        log.info("Jarvis starting")
        self.loader = ModuleLoader()
        try:
            for module in self._module_list:
                self.loader.register(module)
            self.loader.start_all()
        except Exception:
            log.exception("Startup failed, shutting down")
            self.loader.stop_all()
            shutdown_logging()
            self.state = AppState.STOPPED
            raise
        self.state = AppState.RUNNING
        log.info("Jarvis started")

    def stop(self) -> None:
        if self.state is not AppState.RUNNING:
            return
        log.info("Jarvis stopping")
        try:
            self.loader.stop_all()
        finally:
            log.info("Jarvis stopped")
            shutdown_logging()
            self.state = AppState.STOPPED

    def status(self) -> dict:
        info: dict = {"state": self.state.value}
        if self.settings is not None:
            info["log_level"] = self.settings.log_level
            info["env_file_found"] = self.settings.env_file_found
            info["api_key_set"] = self.settings.has_api_key
            info["model"] = self.settings.openrouter_model or "(not set)"
        info["modules"] = self.loader.status()
        return info

    def __enter__(self) -> "Application":
        self.start()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.stop()