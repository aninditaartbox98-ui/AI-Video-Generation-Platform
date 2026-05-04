"""
Unit tests for app/utils/retry.py

Tests:
  - Success on first attempt
  - Success after retry (fails once, succeeds on second)
  - Failure after max attempts — last exception re-raised
  - EnvironmentError is NOT retried — passes through immediately
  - max_attempts < 1 raises ValueError
  - delay_seconds is respected (mocked to avoid slow tests)
"""

import pytest
from unittest.mock import patch, call

from app.utils.retry import with_retry


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

class _Boom(Exception):
    """Generic transient error for testing."""


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

def test_success_first_attempt():
    """fn succeeds immediately — returns its value, no retries."""
    result = with_retry(fn=lambda: 42, label="test", max_attempts=3, delay_seconds=0)
    assert result == 42


def test_success_after_one_retry():
    """fn fails once then succeeds — returns value, called twice total."""
    calls = []

    def flaky():
        calls.append(1)
        if len(calls) < 2:
            raise _Boom("transient")
        return "ok"

    with patch("app.utils.retry.time.sleep"):
        result = with_retry(fn=flaky, label="test", max_attempts=3, delay_seconds=0.1)

    assert result == "ok"
    assert len(calls) == 2


def test_failure_after_max_attempts():
    """fn always fails — last exception is re-raised after max_attempts."""
    attempt_count = 0

    def always_fails():
        nonlocal attempt_count
        attempt_count += 1
        raise _Boom(f"fail #{attempt_count}")

    with patch("app.utils.retry.time.sleep"):
        with pytest.raises(_Boom, match="fail #3"):
            with_retry(fn=always_fails, label="test", max_attempts=3, delay_seconds=0.1)

    assert attempt_count == 3


def test_environment_error_not_retried():
    """EnvironmentError passes through immediately — fn called exactly once."""
    call_count = 0

    def config_error():
        nonlocal call_count
        call_count += 1
        raise EnvironmentError("missing API key")

    with pytest.raises(EnvironmentError, match="missing API key"):
        with_retry(fn=config_error, label="test", max_attempts=3, delay_seconds=0)

    assert call_count == 1  # no retries


def test_environment_error_subclass_not_retried():
    """Subclasses of EnvironmentError (e.g. OSError) also pass through."""
    call_count = 0

    def os_error():
        nonlocal call_count
        call_count += 1
        raise OSError("file not found")  # OSError is a subclass of EnvironmentError

    with pytest.raises(OSError):
        with_retry(fn=os_error, label="test", max_attempts=5, delay_seconds=0)

    assert call_count == 1


def test_invalid_max_attempts_raises():
    """max_attempts < 1 raises ValueError before calling fn."""
    with pytest.raises(ValueError, match="max_attempts must be >= 1"):
        with_retry(fn=lambda: None, label="test", max_attempts=0, delay_seconds=0)


def test_sleep_called_between_retries():
    """delay_seconds is passed to time.sleep between attempts."""
    def always_fails():
        raise _Boom("fail")

    with patch("app.utils.retry.time.sleep") as mock_sleep:
        with pytest.raises(_Boom):
            with_retry(fn=always_fails, label="test", max_attempts=3, delay_seconds=1.5)

    # sleep called between attempt 1→2 and 2→3, NOT after the last attempt
    assert mock_sleep.call_count == 2
    mock_sleep.assert_called_with(1.5)


def test_max_attempts_one_no_retry():
    """max_attempts=1 means a single attempt, no sleep, exception re-raised."""
    def fails():
        raise _Boom("only chance")

    with patch("app.utils.retry.time.sleep") as mock_sleep:
        with pytest.raises(_Boom):
            with_retry(fn=fails, label="test", max_attempts=1, delay_seconds=1.0)

    mock_sleep.assert_not_called()
