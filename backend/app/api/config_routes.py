"""
Config API
==========
Safe, allowlisted runtime configuration management.

Endpoints:
  GET  /config  — return current active provider values (read from live settings)
  POST /config  — update allowed provider keys in .env and reload in-process

Safety rules:
  1. ALLOWLIST: only TTS_PROVIDER, SCRIPT_LLM_PROVIDER, VISUAL_BACKEND can be written.
     All other keys are silently ignored — they cannot be changed via this API.
  2. VALUE VALIDATION: each key has a fixed set of valid values. Invalid values
     are rejected with HTTP 422 before any file is touched.
  3. ATOMIC WRITE: the .env file is written to a temp file first, then renamed
     over the original. A crash mid-write cannot corrupt the existing .env.
  4. IN-PROCESS RELOAD: after a successful write, the three allowed settings
     fields are updated directly on the live `settings` object so the next job
     picks up the new values without a server restart.
  5. NO CRASH: any I/O error during write is caught and returned as HTTP 500
     with a clear message. The existing .env is never left in a partial state.

Note on restart:
  Only the three provider fields are reloaded in-process. All other settings
  (API keys, video dimensions, etc.) still require a server restart to take
  effect after a manual .env edit.
"""

import logging
import os
import re
import tempfile
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.core.config import settings
from app.middleware.auth import require_api_key

logger = logging.getLogger(__name__)

router = APIRouter()

# ---------------------------------------------------------------------------
# Allowlist — the ONLY keys this API is permitted to write
# ---------------------------------------------------------------------------

_ALLOWED_KEYS: dict[str, list[str]] = {
    "TTS_PROVIDER":        ["silent", "gtts", "coqui", "elevenlabs"],
    "SCRIPT_LLM_PROVIDER": ["mock", "openai", "anthropic"],
    "VISUAL_BACKEND":      ["placeholder", "pillow", "pollinations", "dalle"],
}

# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------

class ConfigResponse(BaseModel):
    tts_provider: str
    llm_provider: str
    visual_backend: str
    # Indicates whether changes take effect immediately or need a restart
    reload_note: str = (
        "Provider changes take effect immediately for new jobs. "
        "Other settings (API keys, video dimensions) require a backend restart."
    )


class ConfigUpdateRequest(BaseModel):
    tts_provider: str | None = None
    llm_provider: str | None = None
    visual_backend: str | None = None


class ConfigUpdateResponse(BaseModel):
    success: bool
    updated: dict[str, str]   # key → new value for keys that were changed
    config: ConfigResponse


# ---------------------------------------------------------------------------
# .env helpers
# ---------------------------------------------------------------------------

def _find_env_file() -> Path:
    """
    Locate the .env file relative to the backend base directory.
    Raises FileNotFoundError if it does not exist.
    """
    env_path = settings.BASE_DIR / ".env"
    if not env_path.exists():
        raise FileNotFoundError(f".env file not found at {env_path}")
    return env_path


def _read_env_lines(env_path: Path) -> list[str]:
    """Read .env as a list of raw lines, preserving comments and blank lines."""
    return env_path.read_text(encoding="utf-8").splitlines(keepends=True)


def _update_env_lines(lines: list[str], updates: dict[str, str]) -> list[str]:
    """
    Return a new list of lines with the specified key=value pairs updated.

    Rules:
    - If a key already exists (as KEY=value or KEY="value"), its line is replaced.
    - If a key does not exist, it is appended at the end.
    - Comments and blank lines are preserved exactly.
    - Only keys in `updates` are touched — all other lines are unchanged.
    """
    result = list(lines)
    remaining = dict(updates)  # keys still to be written

    for i, line in enumerate(result):
        # Match lines like: KEY=value  or  KEY="value"  (optional leading whitespace)
        m = re.match(r"^(\s*)([A-Z_][A-Z0-9_]*)\s*=", line)
        if m and m.group(2) in remaining:
            key = m.group(2)
            new_value = remaining.pop(key)
            result[i] = f"{key}={new_value}\n"

    # Append any keys that were not found in the existing file
    for key, value in remaining.items():
        result.append(f"{key}={value}\n")

    return result


def _atomic_write(env_path: Path, lines: list[str]) -> None:
    """
    Write *lines* to *env_path* atomically using a temp file + rename.

    The temp file is created in the same directory as the target so that
    os.replace() is guaranteed to be atomic on POSIX systems (same filesystem).

    Raises:
        OSError: If the write or rename fails.
    """
    dir_path = env_path.parent
    fd, tmp_path_str = tempfile.mkstemp(dir=str(dir_path), prefix=".env.tmp.")
    tmp_path = Path(tmp_path_str)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.writelines(lines)
        os.replace(tmp_path, env_path)  # atomic on POSIX
    except Exception:
        # Clean up temp file if anything went wrong
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def _reload_settings(updates: dict[str, str]) -> None:
    """
    Apply the three allowed provider values directly to the live settings object.

    This makes the new values take effect for the next job without a restart.
    Only the three allowlisted fields are touched — nothing else.
    """
    if "TTS_PROVIDER" in updates:
        settings.TTS_PROVIDER = updates["TTS_PROVIDER"]
        logger.info("Config reload: TTS_PROVIDER → %r", settings.TTS_PROVIDER)
    if "SCRIPT_LLM_PROVIDER" in updates:
        settings.SCRIPT_LLM_PROVIDER = updates["SCRIPT_LLM_PROVIDER"]
        logger.info("Config reload: SCRIPT_LLM_PROVIDER → %r", settings.SCRIPT_LLM_PROVIDER)
    if "VISUAL_BACKEND" in updates:
        settings.VISUAL_BACKEND = updates["VISUAL_BACKEND"]
        logger.info("Config reload: VISUAL_BACKEND → %r", settings.VISUAL_BACKEND)


# ---------------------------------------------------------------------------
# GET /config
# ---------------------------------------------------------------------------

@router.get(
    "/config",
    response_model=ConfigResponse,
    summary="Get current active provider configuration",
    description=(
        "Returns the three provider settings that can be changed at runtime: "
        "TTS provider, LLM provider, and visual backend. "
        "Values reflect the current live runtime state."
    ),
    tags=["Config"],
    dependencies=[Depends(require_api_key)],
)
async def get_config() -> ConfigResponse:
    return ConfigResponse(
        tts_provider=settings.TTS_PROVIDER,
        llm_provider=settings.SCRIPT_LLM_PROVIDER,
        visual_backend=settings.VISUAL_BACKEND,
    )


# ---------------------------------------------------------------------------
# POST /config
# ---------------------------------------------------------------------------

@router.post(
    "/config",
    response_model=ConfigUpdateResponse,
    summary="Update provider configuration",
    description=(
        "Updates one or more of the three allowed provider settings. "
        "Changes are written to .env atomically and take effect immediately "
        "for new jobs (no restart required for provider changes). "
        "Only `tts_provider`, `llm_provider`, and `visual_backend` can be changed. "
        "All other settings require a manual .env edit and server restart."
    ),
    tags=["Config"],
    dependencies=[Depends(require_api_key)],
)
async def update_config(body: ConfigUpdateRequest) -> ConfigUpdateResponse:
    # Build the map of env-key → new-value for fields that were provided
    requested: dict[str, str] = {}
    if body.tts_provider is not None:
        requested["TTS_PROVIDER"] = body.tts_provider.strip().lower()
    if body.llm_provider is not None:
        requested["SCRIPT_LLM_PROVIDER"] = body.llm_provider.strip().lower()
    if body.visual_backend is not None:
        requested["VISUAL_BACKEND"] = body.visual_backend.strip().lower()

    if not requested:
        raise HTTPException(
            status_code=422,
            detail="No fields provided. Send at least one of: tts_provider, llm_provider, visual_backend.",
        )

    # Validate every value against the allowlist
    validation_errors: list[str] = []
    for env_key, value in requested.items():
        allowed_values = _ALLOWED_KEYS[env_key]
        if value not in allowed_values:
            validation_errors.append(
                f"{env_key}={value!r} is not valid. "
                f"Allowed values: {allowed_values}"
            )
    if validation_errors:
        raise HTTPException(
            status_code=422,
            detail={"errors": validation_errors},
        )

    # Locate and read the .env file
    try:
        env_path = _find_env_file()
        lines = _read_env_lines(env_path)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=500, detail=str(exc))
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"Failed to read .env: {exc}")

    # Apply updates to the line list
    updated_lines = _update_env_lines(lines, requested)

    # Write atomically
    try:
        _atomic_write(env_path, updated_lines)
    except OSError as exc:
        logger.error("Config write failed: %s", exc)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to write .env: {exc}. Existing configuration is unchanged.",
        )

    # Reload in-process (only the three allowed fields)
    _reload_settings(requested)

    logger.info("Config updated: %s", requested)

    return ConfigUpdateResponse(
        success=True,
        updated={k: v for k, v in requested.items()},
        config=ConfigResponse(
            tts_provider=settings.TTS_PROVIDER,
            llm_provider=settings.SCRIPT_LLM_PROVIDER,
            visual_backend=settings.VISUAL_BACKEND,
        ),
    )
