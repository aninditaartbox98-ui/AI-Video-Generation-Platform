"""
Health Service
==============
Checks that all configured external dependencies are reachable and correctly
configured before the server accepts traffic.

Each check returns a (status, detail) tuple:
    status: "ok" | "error"
    detail: human-readable description (shown only when status == "error")

The overall health is "ok" only when every check passes.
"""

import logging
import subprocess

from app.core.config import settings

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Individual checks
# ---------------------------------------------------------------------------

def _check_ffmpeg() -> tuple[str, str]:
    """Verify FFmpeg is installed and on PATH."""
    try:
        result = subprocess.run(
            ["ffmpeg", "-version"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=5,
        )
        if result.returncode == 0:
            # Extract version string from first line of output
            first_line = (result.stdout or result.stderr).decode(errors="replace").splitlines()[0]
            return "ok", first_line
        return "error", f"ffmpeg exited with code {result.returncode}"
    except FileNotFoundError:
        return "error", "ffmpeg not found on PATH"
    except Exception as exc:
        return "error", str(exc)


def _check_llm() -> tuple[str, str]:
    """Verify LLM provider is configured (key present when not mock)."""
    provider = settings.SCRIPT_LLM_PROVIDER.lower()
    if provider == "mock":
        return "ok", "mock (no API key required)"
    if not settings.SCRIPT_LLM_API_KEY:
        return "error", f"SCRIPT_LLM_API_KEY is not set (provider={provider!r})"
    return "ok", f"provider={provider!r}, model={settings.SCRIPT_LLM_MODEL!r}"


def _check_tts() -> tuple[str, str]:
    """Verify TTS provider is configured."""
    provider = settings.TTS_PROVIDER.lower()
    if provider == "silent":
        return "ok", "silent (dev mode — FFmpeg-generated silence, no speech)"
    if provider == "gtts":
        return "ok", "gtts (Google TTS — free, real speech, no API key required)"
    if provider == "coqui":
        return "ok", f"coqui, model={settings.TTS_COQUI_MODEL!r}"
    if provider == "elevenlabs":
        if not settings.TTS_API_KEY:
            return "error", "TTS_API_KEY is not set (provider=elevenlabs)"
        if not settings.TTS_VOICE_ID:
            return "error", "TTS_VOICE_ID is not set (provider=elevenlabs)"
        return "ok", f"elevenlabs, voice={settings.TTS_VOICE_ID!r}, model={settings.TTS_MODEL!r}"
    return "error", f"Unknown TTS_PROVIDER={provider!r}"


def _check_visual() -> tuple[str, str]:
    """Verify visual backend is configured."""
    backend = settings.VISUAL_BACKEND.lower()
    if backend in ("placeholder", "pillow"):
        return "ok", "placeholder (local Pillow render — no API key required)"
    if backend == "pollinations":
        return "ok", "pollinations (Pollinations.ai — free AI images, no API key required)"
    if backend == "dalle":
        if not settings.VISUAL_API_KEY:
            return "error", "VISUAL_API_KEY is not set (backend=dalle)"
        return "ok", (
            f"dalle, size={settings.VISUAL_DALLE_SIZE!r}, "
            f"quality={settings.VISUAL_DALLE_QUALITY!r}"
        )
    return "error", f"Unknown VISUAL_BACKEND={backend!r}"


# ---------------------------------------------------------------------------
# Public interface
# ---------------------------------------------------------------------------

def run_health_checks() -> dict:
    """
    Run all health checks and return a structured result.

    Returns:
        {
            "status": "ok" | "degraded",
            "services": {
                "ffmpeg":  {"status": "ok"|"error", "detail": "..."},
                "llm":     {"status": "ok"|"error", "detail": "..."},
                "tts":     {"status": "ok"|"error", "detail": "..."},
                "visual":  {"status": "ok"|"error", "detail": "..."},
            }
        }
    """
    checks = {
        "ffmpeg": _check_ffmpeg(),
        "llm":    _check_llm(),
        "tts":    _check_tts(),
        "visual": _check_visual(),
    }

    services = {}
    all_ok = True
    for name, (status, detail) in checks.items():
        services[name] = {"status": status, "detail": detail}
        if status != "ok":
            all_ok = False
            logger.warning("Health check failed — %s: %s", name, detail)

    return {
        "status": "ok" if all_ok else "degraded",
        "services": services,
    }
