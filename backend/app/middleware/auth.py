"""
API Key Authentication
======================
Supports two modes:

1. Single global key (API_KEY in .env) — simple, no user system required.
2. Per-user keys (aivg_... prefix) — looked up via UserManager.

Resolution order:
  a. If key starts with "aivg_" → look up in user DB → attach user to request state.
  b. Otherwise → compare against settings.API_KEY (global key).
  c. If API_KEY is empty AND no user keys exist → auth disabled (dev mode).

The resolved User (or None for global key) is stored in request.state.user
so downstream handlers can access it for credit checks.
"""

import logging
from fastapi import Depends, HTTPException, Request, Security
from fastapi.security import APIKeyHeader

from app.core.config import settings

logger = logging.getLogger(__name__)

_api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


async def require_api_key(
    request: Request,
    api_key: str | None = Security(_api_key_header),
) -> None:
    """
    FastAPI dependency — validates X-API-Key and attaches user to request state.

    Sets request.state.user to the User object if a per-user key is used,
    or None if the global key is used.

    Raises:
        HTTPException 401: If key is missing or invalid.
    """
    # Dev mode — no key configured at all
    if not settings.API_KEY and not api_key:
        request.state.user = None
        return

    if not api_key:
        raise HTTPException(
            status_code=401,
            detail="Missing API key. Provide it in the X-API-Key header.",
        )

    # Per-user key (aivg_ prefix)
    if api_key.startswith("aivg_"):
        try:
            from app.services.user.user_manager import user_manager
            user = user_manager.get_user_by_api_key(api_key)
        except Exception as exc:
            logger.error("User key lookup failed: %s", exc)
            raise HTTPException(status_code=500, detail="Authentication service error.")

        if user is None:
            logger.warning("Invalid per-user API key (prefix=%s)", api_key[:12])
            raise HTTPException(status_code=401, detail="Invalid API key.")

        request.state.user = user
        return

    # Global key
    if settings.API_KEY and api_key == settings.API_KEY:
        request.state.user = None
        return

    logger.warning("Invalid API key provided")
    raise HTTPException(status_code=401, detail="Invalid API key.")


def get_current_user(request: Request):
    """
    Return the authenticated User from request state, or None for global key.
    Must be called after require_api_key has run.
    """
    return getattr(request.state, "user", None)
