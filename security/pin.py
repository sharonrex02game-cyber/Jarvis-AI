"""PIN storage: an Argon2id hash only, with lockout after repeated wrong attempts."""
from __future__ import annotations

import json
import math
import time
from pathlib import Path

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from core.errors import JarvisError


class PinStore:
    def __init__(self, path, hasher=None, clock=time.time) -> None:
        self._path = Path(path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._hasher = hasher or PasswordHasher()
        self._clock = clock

    def _load(self) -> dict:
        try:
            return json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _save(self, data: dict) -> None:
        self._path.write_text(json.dumps(data), encoding="utf-8")

    def is_set(self) -> bool:
        return bool(self._load().get("hash"))

    def locked_seconds(self) -> int:
        return max(0, math.ceil(self._load().get("locked_until", 0) - self._clock()))

    def set_pin(self, new_pin: str, old_pin: str | None = None) -> None:
        if not (new_pin.isdigit() and 6 <= len(new_pin) <= 12):
            raise JarvisError("The PIN must be 6 to 12 digits.")
        if self.is_set() and not self.verify(old_pin or ""):
            raise JarvisError("The current PIN is wrong.")
        self._save({"hash": self._hasher.hash(new_pin), "failures": 0, "locked_until": 0})

    def verify(self, pin: str) -> bool:
        data = self._load()
        if not data.get("hash"):
            return False
        wait = self.locked_seconds()
        if wait > 0:
            raise JarvisError(f"Too many wrong PINs. Try again in {wait} seconds.")
        try:
            self._hasher.verify(data["hash"], pin)
        except (VerificationError, InvalidHashError):
            failures = data.get("failures", 0) + 1
            lock = 0 if failures < 3 else min(900, 30 * 2 ** (failures - 3))
            data.update(failures=failures, locked_until=self._clock() + lock if lock else 0)
            self._save(data)
            return False
        data.update(failures=0, locked_until=0)
        self._save(data)
        return True