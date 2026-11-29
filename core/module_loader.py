"""Registers, starts and stops modules, isolating failures.

A module that fails to start or stop is logged and marked FAILED, and the
other modules carry on. Modules are stopped in reverse start order.
"""
from __future__ import annotations

from core.errors import ModuleError
from core.logger import get_logger
from core.module_base import Module, ModuleState

log = get_logger("modules")


class ModuleLoader:
    def __init__(self) -> None:
        self._modules: dict[str, Module] = {}
        self._states: dict[str, ModuleState] = {}
        self._errors: dict[str, str] = {}

    def register(self, module: Module) -> None:
        name = (module.name or "").strip()
        if not name:
            raise ModuleError("A module must have a non-empty name.")
        if name in self._modules:
            raise ModuleError(f"Module '{name}' is already registered.")
        self._modules[name] = module
        self._states[name] = ModuleState.REGISTERED
        log.info("Registered module '%s'", name)

    def start_all(self) -> None:
        for name, module in self._modules.items():
            try:
                module.start()
            except Exception as exc:
                self._states[name] = ModuleState.FAILED
                self._errors[name] = str(exc)
                log.error("Module '%s' failed to start: %s", name, exc)
            else:
                self._states[name] = ModuleState.RUNNING
                log.info("Started module '%s'", name)

    def stop_all(self) -> None:
        for name in reversed(list(self._modules)):
            if self._states[name] is not ModuleState.RUNNING:
                continue
            try:
                self._modules[name].stop()
            except Exception as exc:
                self._states[name] = ModuleState.FAILED
                self._errors[name] = str(exc)
                log.error("Module '%s' failed to stop cleanly: %s", name, exc)
            else:
                self._states[name] = ModuleState.STOPPED
                log.info("Stopped module '%s'", name)

    def status(self) -> dict[str, dict]:
        result: dict[str, dict] = {}
        for name, module in self._modules.items():
            state = self._states[name]
            entry: dict = {"state": state.value}
            if name in self._errors:
                entry["error"] = self._errors[name]
            if state is ModuleState.RUNNING:
                try:
                    entry["health"] = module.health()
                except Exception as exc:
                    entry["health"] = {"ok": False, "error": str(exc)}
            result[name] = entry
        return result