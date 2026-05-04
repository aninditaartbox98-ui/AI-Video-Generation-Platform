"""
Retry utility for external AI service calls.

Provides a single function `with_retry()` that executes a callable up to
`max_attempts` times, sleeping `delay_seconds` between attempts.

Rules:
  - EnvironmentError (missing package, missing API key) is NOT retried —
    these are configuration errors that will not resolve on retry.
  - All other exceptions are retried up to max_attempts.
  - If all attempts fail, the last exception is re-raised unchanged.
  - Each attempt is logged with attempt number and error summary.

Usage:
    from app.utils.retry import with_retry
    from app.core.config import settings

    result = with_retry(
        fn=lambda: call_some_api(...),
        label="OpenAI script generation",
        max_attempts=settings.RETRY_MAX_ATTEMPTS,
        delay_seconds=settings.RETRY_DELAY_SECONDS,
    )
"""

import logging
import time
from typing import Callable, TypeVar

logger = logging.getLogger(__name__)

T = TypeVar("T")


def with_retry(
    fn: Callable[[], T],
    label: str,
    max_attempts: int,
    delay_seconds: float,
) -> T:
    """
    Call *fn* up to *max_attempts* times, retrying on transient failures.

    Args:
        fn:            Zero-argument callable to execute.
        label:         Human-readable name for logging (e.g. "OpenAI TTS call").
        max_attempts:  Maximum number of attempts (must be >= 1).
        delay_seconds: Seconds to wait between attempts.

    Returns:
        The return value of *fn* on success.

    Raises:
        EnvironmentError: Immediately, without retry (configuration error).
        Exception:        The last exception raised by *fn* after all attempts
                          are exhausted.
    """
    if max_attempts < 1:
        raise ValueError(f"max_attempts must be >= 1, got {max_attempts}")

    last_exc: Exception | None = None

    for attempt in range(1, max_attempts + 1):
        try:
            return fn()

        except EnvironmentError:
            # Configuration errors (missing package, missing API key) will not
            # resolve on retry — fail immediately.
            raise

        except Exception as exc:
            last_exc = exc
            if attempt < max_attempts:
                logger.warning(
                    "%s — attempt %d/%d failed: %s. Retrying in %.1fs...",
                    label, attempt, max_attempts, exc, delay_seconds,
                )
                time.sleep(delay_seconds)
            else:
                logger.error(
                    "%s — attempt %d/%d failed: %s. No more retries.",
                    label, attempt, max_attempts, exc,
                )

    # All attempts exhausted — re-raise the last exception
    raise last_exc  # type: ignore[misc]
