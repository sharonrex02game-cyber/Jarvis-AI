"""Model candidates and model selection. No network access here."""
from __future__ import annotations

from dataclasses import dataclass

from core.errors import ConfigurationError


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
    ModelInfo(
        "particle-ai/particle-1:free",
        "Particle-1 (free)",
        "Fallback. Coding-focused. Tools and images.",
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


class ModelSelector:
    """Holds the primary model and the ordered fallbacks."""

    def __init__(self, primary: str = "", fallbacks=None) -> None:
        self._primary = _check(primary) if (primary or "").strip() else DEFAULT_PRIMARY
        source = DEFAULT_FALLBACKS if fallbacks is None else fallbacks
        self._fallbacks = _dedupe(_check(f) for f in source)

    @property
    def primary(self) -> str:
        return self._primary

    @property
    def fallbacks(self) -> tuple[str, ...]:
        return tuple(f for f in self._fallbacks if f != self._primary)

    def chain(self) -> tuple[str, ...]:
        return (self._primary, *self.fallbacks)

    def switch(self, slug: str) -> str:
        """Make slug the primary model. The old primary becomes a fallback."""
        new = _check(slug)
        if new != self._primary:
            self._fallbacks = _dedupe([*self._fallbacks, self._primary])
            self._primary = new
        return self._primary