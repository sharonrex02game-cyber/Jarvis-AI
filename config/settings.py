"""
Application settings for Jarvis.

Values come from the .env file, and real environment variables override
them. The API key is never shown in repr() output, so it cannot leak into
logs by accident.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import dotenv_values

from core.errors import ConfigurationError
from config.models import DEFAULT_PRIMARY

PROJECT_ROOT = Path(__file__).resolve().parent.parent
VALID_LOG_LEVELS = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
_ENV_PREFIXES = ("JARVIS_", "OPENROUTER_")


@dataclass(frozen=True)
class Settings:
    project_root: Path
    logs_dir: Path
    data_dir: Path
    env_file_found: bool = False
    log_level: str = "INFO"
    openrouter_model: str = ""
    openrouter_fallback_models: tuple[str, ...] = ()
    allowed_dirs: tuple[str, ...] = ()
    openrouter_vision_model: str = DEFAULT_PRIMARY

    stt_model: str = "small.en"
    tts_voice: str = "bm_george"
    wake_threshold: float = 0.5

    openrouter_api_key: str = field(default="", repr=False)

    @property
    def has_api_key(self) -> bool:
        return bool(self.openrouter_api_key)


def _float(text: str, default: float) -> float:
    if not text.strip():
        return default
    try:
        value = float(text)
    except ValueError:
        raise ConfigurationError(f"JARVIS_WAKE_THRESHOLD must be a number, got '{text}'.") from None
    if not 0.05 <= value <= 0.99:
        raise ConfigurationError("JARVIS_WAKE_THRESHOLD must be between 0.05 and 0.99.")
    return value


def load_settings(
    env_file: Path | str | None = None,
    project_root: Path | str | None = None,
) -> Settings:
    """Load and validate settings. Raises ConfigurationError if invalid."""
    root = Path(project_root) if project_root else PROJECT_ROOT
    env_path = Path(env_file) if env_file else root / ".env"
    env_found = env_path.is_file()

    values: dict[str, str] = {}
    if env_found:
        values.update({k: v for k, v in dotenv_values(env_path).items() if v is not None})
    values.update({k: v for k, v in os.environ.items() if k.startswith(_ENV_PREFIXES)})

    log_level = values.get("JARVIS_LOG_LEVEL", "INFO").strip().upper() or "INFO"
    if log_level not in VALID_LOG_LEVELS:
        raise ConfigurationError(
            f"Invalid JARVIS_LOG_LEVEL '{log_level}'.",
            details={"allowed": sorted(VALID_LOG_LEVELS)},
        )

    logs_dir = root / "logs"
    data_dir = root / "data"
    logs_dir.mkdir(parents=True, exist_ok=True)
    data_dir.mkdir(parents=True, exist_ok=True)

    return Settings(
        project_root=root,
        logs_dir=logs_dir,
        data_dir=data_dir,
        env_file_found=env_found,
        log_level=log_level,
        openrouter_model=values.get("OPENROUTER_MODEL", "").strip(),
        openrouter_fallback_models=tuple(
            m.strip()
            for m in values.get("OPENROUTER_FALLBACK_MODELS", "").split(",")
            if m.strip()
        ),
        allowed_dirs=tuple(
            d.strip()
            for d in values.get("JARVIS_ALLOWED_DIRS", "").split(";")
            if d.strip()
        ),
        openrouter_vision_model=values.get(
            "OPENROUTER_VISION_MODEL", ""
        ).strip() or DEFAULT_PRIMARY,

        stt_model=values.get("JARVIS_STT_MODEL", "").strip() or "small.en",
        tts_voice=values.get("JARVIS_TTS_VOICE", "").strip() or "bm_george",
        wake_threshold=_float(values.get("JARVIS_WAKE_THRESHOLD", ""), 0.5),

        openrouter_api_key=values.get("OPENROUTER_API_KEY", "").strip(),
    )