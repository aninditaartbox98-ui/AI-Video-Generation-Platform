"""
In-Memory IP Rate Limiter
=========================
Limits job submission to RATE_LIMIT_PER_HOUR requests per IP per hour.
Uses a sliding window counter stored in a thread-safe dict.

No external dependencies — pure Python stdlib.

Configuration:
    RATE_LIMIT_PER_HOUR in .env (default: 10)
    Set to 0 to disable rate limiting.

Usage:
    from app.middleware.rate_limit import check_rate_limit

    @router.post("/endpoint", dependencies=[Depends(check_rate_limit)])
    async def my_endpoint(): ...
"""

import logging
import threading
import time
from collections import defaultdict, deque

from fastapi import Depends, HTTPException, Request

from app.core.config import settings

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Sliding window store
# ---------------------------------------------------------------------------
# Maps IP → deque of request timestamps (Unix seconds)
_store: dict[str, deque] = defaultdict(deque)
_lock = threading.Lock()


def _get_client_ip(request: Request) -> str:
    """Extract client IP, respecting X-Forwarded-For for reverse proxies."""
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


async def check_rate_limit(request: Request) -> None:
    """
    FastAPI dependency — enforces per-IP rate limiting.

    Uses a sliding 1-hour window. Requests older than 1 hour are evicted
    before checking the count.

    Raises:
        HTTPException 429: If the IP has exceeded RATE_LIMIT_PER_HOUR.
    """
    limit = settings.RATE_LIMIT_PER_HOUR

    # Rate limiting disabled
    if limit <= 0:
        return

    ip = _get_client_ip(request)
    now = time.time()
    window = 3600  # 1 hour in seconds

    with _lock:
        timestamps = _store[ip]

        # Evict timestamps outside the sliding window
        while timestamps and timestamps[0] < now - window:
            timestamps.popleft()

        if len(timestamps) >= limit:
            oldest = timestamps[0]
            retry_after = int(window - (now - oldest)) + 1
            logger.warning(
                "Rate limit exceeded for IP=%s (%d requests in last hour)", ip, len(timestamps)
            )
            raise HTTPException(
                status_code=429,
                detail=f"Rate limit exceeded. Maximum {limit} jobs per hour. "
                       f"Retry after {retry_after} seconds.",
                headers={"Retry-After": str(retry_after)},
            )

        timestamps.append(now)
