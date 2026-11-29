"""Logging setup for Jarvis.

Logs go to the console and to a rotating file in the logs folder. Any
secret value (such as the API key) is masked if it appears in a message.
"""
from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler

from config.settings import Settings

LOGGER_NAME = "jarvis"
_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"


class RedactingFilter(logging.Filter):
    """Replaces secret values with *** in every log message."""

    def __init__(self, secrets: list[str]) -> None:
        super().__init__()
        self._secrets = [s for s in secrets if s]

    def filter(self, record: logging.LogRecord) -> bool:
        if self._secrets:
            message = record.getMessage()
            for secret in self._secrets:
                message = message.replace(secret, "***")
            record.msg = message
            record.args = ()
        return True


def setup_logging(settings: Settings) -> logging.Logger:
    """Configure the 'jarvis' logger. Safe to call more than once."""
    shutdown_logging()
    logger = logging.getLogger(LOGGER_NAME)
    logger.setLevel(settings.log_level)
    logger.propagate = False

    redactor = RedactingFilter([settings.openrouter_api_key])
    formatter = logging.Formatter(_FORMAT)

    console = logging.StreamHandler()
    console.setFormatter(formatter)
    console.addFilter(redactor)
    logger.addHandler(console)

    file_handler = RotatingFileHandler(
        settings.logs_dir / "jarvis.log",
        maxBytes=1_000_000,
        backupCount=3,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)
    file_handler.addFilter(redactor)
    logger.addHandler(file_handler)

    return logger


def shutdown_logging() -> None:
    """Close and remove all handlers from the 'jarvis' logger."""
    logger = logging.getLogger(LOGGER_NAME)
    for handler in list(logger.handlers):
        handler.close()
        logger.removeHandler(handler)


def get_logger(name: str) -> logging.Logger:
    """Return a child logger, e.g. get_logger('lifecycle')."""
    return logging.getLogger(f"{LOGGER_NAME}.{name}")