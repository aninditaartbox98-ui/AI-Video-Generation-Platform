"""
TTS Service — converts text to an audio file.

Provider selection is controlled by TTS_PROVIDER in .env:

    "coqui"      — Local Coqui TTS (dev / self-hosted)
                   No API key required. Model is loaded once as a singleton.
                   Output: WAV file.

    "elevenlabs" — ElevenLabs Text-to-Speech API (production)
                   Requires: TTS_API_KEY and TTS_VOICE_ID
                   Retries up to RETRY_MAX_ATTEMPTS on failure.
                   Raises on exhaustion — NO silent fallback to Coqui.
                   Output: MP3 file (FFmpeg handles MP3 natively).

Public interface (unchanged):
    generate_audio(text: str, output_path: Path) -> Path

The returned path may have a .wav or .mp3 suffix depending on the provider.
The caller (video_service / FFmpeg) handles both formats transparently.
"""

import logging
from pathlib import Path

from app.core.config import settings
from app.utils.retry import with_retry

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Provider: Coqui TTS  (local, dev/self-hosted)
# ---------------------------------------------------------------------------

# Module-level singleton — loaded on first use, never reloaded
_coqui_instance = None


def _get_coqui():
    """Return the shared Coqui TTS instance, loading it on first call."""
    global _coqui_instance
    if _coqui_instance is None:
        try:
            from TTS.api import TTS as CoquiTTS
        except ImportError:
            raise EnvironmentError(
                "TTS package is required for TTS_PROVIDER=coqui. "
                "Install it with: pip install TTS==0.22.0"
            )
        logger.info("Loading Coqui TTS model: %s", settings.TTS_COQUI_MODEL)
        _coqui_instance = CoquiTTS(
            model_name=settings.TTS_COQUI_MODEL,
            progress_bar=False,
        )
        logger.info("Coqui TTS model loaded.")
    return _coqui_instance


def _synthesise_coqui(text: str, output_path: Path) -> Path:
    """
    Synthesise *text* using local Coqui TTS and write a WAV to *output_path*.

    Args:
        text:        Narration text.
        output_path: Destination path (extension forced to .wav).

    Returns:
        Path to the generated WAV file.

    Raises:
        EnvironmentError: If the TTS package is not installed.
        RuntimeError:     If synthesis fails or produces no output.
    """
    output_path = output_path.with_suffix(".wav")
    logger.info("Coqui TTS: synthesising %d chars → %s", len(text), output_path.name)

    try:
        tts = _get_coqui()
        tts.tts_to_file(text=text, file_path=str(output_path))
    except EnvironmentError:
        raise
    except Exception as exc:
        raise RuntimeError(f"Coqui TTS synthesis failed: {exc}") from exc

    if not output_path.exists():
        raise RuntimeError("Coqui TTS produced no output file.")

    logger.info("Coqui audio ready (%d bytes).", output_path.stat().st_size)
    return output_path


# ---------------------------------------------------------------------------
# Provider: ElevenLabs  (production API)
# ---------------------------------------------------------------------------

# ElevenLabs REST endpoint
_ELEVENLABS_TTS_URL = "https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"


def _synthesise_elevenlabs(text: str, output_path: Path, voice: str | None = None) -> Path:
    """
    Synthesise *text* via the ElevenLabs API and write an MP3 to *output_path*.

    Uses the streaming endpoint so large texts don't time out.

    Args:
        text:        Narration text.
        output_path: Destination path (extension forced to .mp3).
        voice:       Optional voice ID override. Falls back to TTS_VOICE_ID from settings.

    Returns:
        Path to the generated MP3 file.

    Raises:
        EnvironmentError: If httpx is not installed, or API key / voice ID missing.
        RuntimeError:     On API error, non-200 response, or empty audio.
    """
    try:
        import httpx
    except ImportError:
        raise EnvironmentError(
            "httpx package is required for TTS_PROVIDER=elevenlabs. "
            "Install it with: pip install httpx==0.27.0"
        )

    api_key = settings.TTS_API_KEY
    if not api_key:
        raise EnvironmentError(
            "TTS_API_KEY is not set. "
            "Set it to your ElevenLabs API key when using TTS_PROVIDER=elevenlabs."
        )

    # Use caller-supplied voice ID if provided, otherwise fall back to settings
    voice_id = voice or settings.TTS_VOICE_ID
    if not voice_id:
        raise EnvironmentError(
            "TTS_VOICE_ID is not set. "
            "Set it to an ElevenLabs voice ID when using TTS_PROVIDER=elevenlabs. "
            "Browse voices at: https://elevenlabs.io/voice-library"
        )

    output_path = output_path.with_suffix(".mp3")
    url = _ELEVENLABS_TTS_URL.format(voice_id=voice_id)

    logger.info(
        "ElevenLabs TTS: voice=%r, model=%r, chars=%d → %s",
        voice_id, settings.TTS_MODEL, len(text), output_path.name,
    )

    payload = {
        "text": text,
        "model_id": settings.TTS_MODEL,
        "voice_settings": {
            "stability": 0.5,
            "similarity_boost": 0.75,
        },
    }
    headers = {
        "xi-api-key": api_key,
        "Content-Type": "application/json",
        "Accept": "audio/mpeg",
    }

    try:
        with httpx.Client(timeout=120) as client:
            response = client.post(url, json=payload, headers=headers)
    except Exception as exc:
        raise RuntimeError(f"ElevenLabs API request failed: {exc}") from exc

    if response.status_code != 200:
        # Include response body in error for diagnosability
        body = response.text[:300]
        raise RuntimeError(
            f"ElevenLabs API returned HTTP {response.status_code}: {body}"
        )

    audio_bytes = response.content
    if not audio_bytes:
        raise RuntimeError("ElevenLabs API returned an empty audio response.")

    output_path.write_bytes(audio_bytes)
    logger.info("ElevenLabs audio ready (%d bytes).", output_path.stat().st_size)
    return output_path


# ---------------------------------------------------------------------------
# Public interface
# ---------------------------------------------------------------------------

def generate_audio(text: str, output_path: Path, voice: str | None = None) -> Path:
    """
    Synthesise *text* and write an audio file to *output_path*.

    The provider is selected by TTS_PROVIDER in .env:
      - "coqui":      local synthesis, no retry, WAV output.
      - "elevenlabs": API call with up to RETRY_MAX_ATTEMPTS retries, MP3 output.
                      Raises on exhaustion — NO fallback to Coqui.

    Args:
        text:        Narration text to synthesise.
        output_path: Destination path. Suffix is overridden by the provider
                     (.wav for Coqui, .mp3 for ElevenLabs).
        voice:       Optional voice ID override for ElevenLabs. Ignored for Coqui.

    Returns:
        The resolved path to the generated audio file.

    Raises:
        EnvironmentError: Missing package or missing API key / voice ID.
        RuntimeError:     Synthesis failure after all retry attempts.
        ValueError:       Unknown TTS_PROVIDER value.
    """
    provider = settings.TTS_PROVIDER.lower()
    logger.info(
        "Generating audio: provider=%r, chars=%d, voice=%r", provider, len(text), voice
    )

    if provider == "coqui":
        # Local provider — direct call, no retry needed (voice param ignored for Coqui)
        return _synthesise_coqui(text=text, output_path=output_path)

    elif provider == "elevenlabs":
        # Production API — retry, no silent fallback
        return with_retry(
            fn=lambda: _synthesise_elevenlabs(text=text, output_path=output_path, voice=voice),
            label=f"ElevenLabs TTS (voice={voice or settings.TTS_VOICE_ID!r}, chars={len(text)})",
            max_attempts=settings.RETRY_MAX_ATTEMPTS,
            delay_seconds=settings.RETRY_DELAY_SECONDS,
        )

    else:
        raise ValueError(
            f"Unknown TTS_PROVIDER={provider!r}. "
            "Valid values: 'coqui', 'elevenlabs'."
        )
