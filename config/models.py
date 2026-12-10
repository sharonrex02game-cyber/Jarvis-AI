"""Model candidates and model selection. No network access here."""
from __future__ import annotations

from dataclasses import dataclass

from core.errors import ConfigurationError

import json
import time
from pathlib import Path

@dataclass(frozen=True)
class ModelInfo:
    slug: str
    label: str
    notes: str


CANDIDATES = (
    ModelInfo(
        "nvidia/nemotron-3.5-super-vl:free",
        "Nemotron 3.5 Super VL (free)",
        "First brain. Tools and vision. Free endpoint use is logged by NVIDIA.",
    ),
    ModelInfo(
        "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free",
        "Nemotron 3 Nano Omni (free)",
        "Fallback. Tools yes, JSON mode no. Free endpoint use is logged by NVIDIA.",
    ),

)

DEFAULT_PRIMARY = CANDIDATES[0].slug
DEFAULT_FALLBACKS = tuple(c.slug for c in CANDIDATES[1:])


def is_valid_slug(slug: str) -> bool:
    text = (slug or "").strip()
    return bool(text) and " " not in text and "/" in text


def _check(slug: str) -> str:
    text = (slug or "").strip()
    if not is_valid_slug(text):
        raise ConfigurationError(
            f"Invalid model name '{text}'. Use the form provider/model-name."
        )
    return text


def _dedupe(items) -> tuple[str, ...]:
    seen: list[str] = []
    for item in items:
        if item not in seen:
            seen.append(item)
    return tuple(seen)

class Cooldowns:
    """Models that recently failed are skipped until their cooldown ends (saved across restarts)."""

    def __init__(self, path=None) -> None:
        self._path = Path(path) if path else None
        self._until: dict[str, float] = {}
        if self._path and self._path.is_file():
            try:
                data = json.loads(self._path.read_text(encoding="utf-8"))
                self._until = {k: float(v) for k, v in data.items() if float(v) > time.time()}
            except (OSError, ValueError, AttributeError):
                self._until = {}

    def active(self, model: str) -> bool:
        return self._until.get(model, 0.0) > time.time()

    def remaining(self, model: str) -> float:
        return max(0.0, self._until.get(model, 0.0) - time.time())

    def set(self, model: str, seconds: float) -> None:
        self._until[model] = time.time() + seconds
        self._save()

    def clear(self) -> None:
        self._until.clear()
        self._save()

    def _save(self) -> None:
        if self._path is None:
            return
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            self._path.write_text(json.dumps(self._until), encoding="utf-8")
        except OSError:
            pass


class ModelSelector:
    """Holds the primary model and the ordered fallbacks."""

    def __init__(self, primary: str = "", fallbacks=None, cooldowns: Cooldowns | None = None) -> None:
        self._primary = _check(primary) if (primary or "").strip() else DEFAULT_PRIMARY
        source = DEFAULT_FALLBACKS if fallbacks is None else fallbacks
        self._fallbacks = _dedupe(_check(f) for f in source)
        self.cooldowns = cooldowns or Cooldowns()

    @property
    def primary(self) -> str:
        return self._primary

    @property
    def fallbacks(self) -> tuple[str, ...]:
        return tuple(f for f in self._fallbacks if f != self._primary)

    def all_models(self) -> tuple[str, ...]:
        return (self._primary, *self.fallbacks)

    def chain(self) -> tuple[str, ...]:
        """The models to try, in order, skipping any that are cooling down."""
        return tuple(m for m in self.all_models() if not self.cooldowns.active(m))

    def switch(self, slug: str) -> str:
        """Make slug the primary model. The old primary becomes a fallback."""
        new = _check(slug)
        if new != self._primary:
            self._fallbacks = _dedupe([*self._fallbacks, self._primary])
            self._primary = new
        return self._primary