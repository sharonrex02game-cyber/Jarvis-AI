import pytest

from core.errors import (
    ProviderAuthError,
    ProviderConnectionError,
    ProviderRateLimitError,
)
from providers.base_provider import BaseProvider, Message, ProviderResponse
from providers.retry import RetryingProvider

OK = ProviderResponse(content="ok")


class Scripted(BaseProvider):
    """Returns or raises the next scripted outcome on every call."""

    name = "scripted"

    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls = 0
        self.closed = False

    def complete(self, messages, tools=None, *, model=None):
        self.calls += 1
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome

    def close(self):
        self.closed = True


def flaky():
    return ProviderConnectionError("net down", details={"retryable": True})


def wrap(inner, sleeps, **kwargs):
    return RetryingProvider(inner, sleep=sleeps.append, jitter=lambda: 0.0, **kwargs)


def test_success_on_first_try_does_not_sleep():
    sleeps = []
    inner = Scripted([OK])
    assert wrap(inner, sleeps).complete([Message.user("hi")]) is OK
    assert inner.calls == 1
    assert sleeps == []


def test_retries_then_succeeds():
    sleeps = []
    inner = Scripted([flaky(), flaky(), OK])
    assert wrap(inner, sleeps).complete([Message.user("hi")]) is OK
    assert inner.calls == 3
    assert sleeps == [1.0, 2.0]


def test_gives_up_after_max_attempts():
    sleeps = []
    inner = Scripted([flaky(), flaky(), flaky()])
    with pytest.raises(ProviderConnectionError) as info:
        wrap(inner, sleeps).complete([Message.user("hi")])
    assert inner.calls == 3
    assert info.value.details["attempts"] == 3
    assert len(sleeps) == 2


def test_non_retryable_errors_are_not_retried():
    sleeps = []
    inner = Scripted([ProviderAuthError("bad key", details={"retryable": False})])
    with pytest.raises(ProviderAuthError):
        wrap(inner, sleeps).complete([Message.user("hi")])
    assert inner.calls == 1
    assert sleeps == []


def test_retry_after_is_honoured():
    sleeps = []
    limited = ProviderRateLimitError(
        "slow down", details={"retryable": True, "retry_after": 5.0}
    )
    inner = Scripted([limited, OK])
    assert wrap(inner, sleeps).complete([Message.user("hi")]) is OK
    assert sleeps == [5.0]


def test_retry_after_longer_than_the_cap_gives_up_immediately():
    sleeps = []
    limited = ProviderRateLimitError(
        "slow down", details={"retryable": True, "retry_after": 120.0}
    )
    inner = Scripted([limited, OK])
    with pytest.raises(ProviderRateLimitError) as info:
        wrap(inner, sleeps).complete([Message.user("hi")])
    assert inner.calls == 1
    assert sleeps == []
    assert info.value.details["retry_after"] == 120.0


def test_delay_is_capped_at_max_delay():
    sleeps = []
    inner = Scripted([flaky(), flaky(), flaky(), flaky(), OK])
    wrap(inner, sleeps, max_attempts=5, max_delay=3.0).complete([Message.user("hi")])
    assert sleeps == [1.0, 2.0, 3.0, 3.0]


def test_other_exceptions_pass_through_untouched():
    sleeps = []
    inner = Scripted([ValueError("bug")])
    with pytest.raises(ValueError):
        wrap(inner, sleeps).complete([Message.user("hi")])
    assert inner.calls == 1


def test_invalid_max_attempts_is_rejected():
    with pytest.raises(ValueError):
        RetryingProvider(Scripted([]), max_attempts=0)


def test_name_and_close_pass_through():
    inner = Scripted([])
    wrapper = RetryingProvider(inner)
    assert wrapper.name == "scripted"
    wrapper.close()
    assert inner.closed is True