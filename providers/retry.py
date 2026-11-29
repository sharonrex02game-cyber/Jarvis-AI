"""Retry wrapper for any provider.

Only errors marked retryable are retried. Waits grow exponentially, a
Retry-After hint from the provider is honoured, and a wait longer than
max_delay is not attempted: the error is raised so the caller can tell
the user instead of freezing.
"""
from __future__ import annotations

import random
import time
from typing import Callable

from core.errors import ProviderError
from core.logger import get_logger
from providers.base_provider import BaseProvider, Message, ProviderResponse, ToolSpec

log = get_logger("retry")


class RetryingProvider(BaseProvider):
    def __init__(
        self,
        inner: BaseProvider,
        *,
        max_attempts: int = 3,
        base_delay: float = 1.0,
        max_delay: float = 20.0,
        sleep: Callable[[float], None] = time.sleep,
        jitter: Callable[[], float] = random.random,
    ) -> None:
        if max_attempts < 1:
            raise ValueError("max_attempts must be at least 1.")
        self._inner = inner
        self.name = inner.name
        self._max_attempts = max_attempts
        self._base_delay = base_delay
        self._max_delay = max_delay
        self._sleep = sleep
        self._jitter = jitter

    def complete(
        self,
        messages: list[Message],
        tools: list[ToolSpec] | None = None,
        *,
        model: str | None = None,
    ) -> ProviderResponse:
        attempt = 1
        while True:
            try:
                return self._inner.complete(messages, tools, model=model)
            except ProviderError as exc:
                if not exc.details.get("retryable"):
                    raise
                exc.details["attempts"] = attempt
                if attempt >= self._max_attempts:
                    raise
                delay = self._delay_for(attempt, exc)
                if delay is None:
                    raise
                log.warning(
                    "Attempt %d/%d failed (%s). Retrying in %.1fs.",
                    attempt,
                    self._max_attempts,
                    exc.code,
                    delay,
                )
                self._sleep(delay)
                attempt += 1

    def _delay_for(self, attempt: int, exc: ProviderError) -> float | None:
        """Seconds to wait before the next attempt, or None to give up."""
        hint = exc.details.get("retry_after")
        if isinstance(hint, (int, float)) and hint > 0:
            return float(hint) if hint <= self._max_delay else None
        backoff = min(self._max_delay, self._base_delay * (2 ** (attempt - 1)))
        return backoff + self._jitter() * 0.25 * backoff

    def close(self) -> None:
        close = getattr(self._inner, "close", None)
        if callable(close):
            close()