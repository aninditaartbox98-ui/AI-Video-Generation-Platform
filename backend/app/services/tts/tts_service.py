"""
TTS Service — converts text to an audio file.

Provider selection is controlled by TTS_PROVIDER in .env:

    "silent"     — FFmpeg-generated silent audio (dev/test, no dependencies)
                   Generates a WAV file with silence matching estimated speech duration.
                   Output: WAV file.

    "gtts"       — Google Text-to-Speech (free, no API key required)
                   Uses the gTTS library which calls Google's TTS service.
                   Produces real human-sounding speech. Requires internet access.
                   Install: pip install gTTS==2.5.1
                   Output: MP3 file.

    "coqui"      — Local Coqui TTS (dev / self-hosted)
                   No API key required. Model is loaded once as a singleton.
                   Output: WAV file.

    "elevenlabs" — ElevenLabs Text-to-Speech API (production, highest quality)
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
import subprocess
from pathlib import Path

from app.core.config import settings
from app.utils.retry import with_retry

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Provider: Silent (FFmpeg-generated — dev/test only, no TTS dependency)
# ---------------------------------------------------------------------------

def _synthesise_silent(text: str, output_path: Path) -> Path:
    """
    DEV/TEST ONLY — generate a silent WAV file using FFmpeg.

    Duration is estimated from word count (2.5 words/sec, min 3s).
    No speech is produced — useful for testing the full pipeline without TTS.
    """
    words = len(text.split())
    duration = max(3.0, round(words / 2.5, 1))
    output_path = output_path.with_suffix(".wav")

    logger.info(
        "Silent TTS: generating %.1fs silence for %d words → %s",
        duration, words, output_path.name,
    )

    cmd = [
        "ffmpeg", "-y",
        "-f", "lavfi",
        "-i", f"anullsrc=r=22050:cl=mono",
        "-t", str(duration),
        "-ar", "22050",
        "-ac", "1",
        str(output_path),
    ]
    result = subprocess.run(cmd, capture_output=True, timeout=30)
    if result.returncode != 0:
        raise RuntimeError(
            f"FFmpeg silent audio generation failed: {result.stderr.decode()[:200]}"
        )

    if not output_path.exists():
        raise RuntimeError("Silent TTS produced no output file.")

    logger.info("Silent audio ready (%d bytes).", output_path.stat().st_size)
    return output_path

# ---------------------------------------------------------------------------
# Provider: gTTS  (Google Text-to-Speech — free, real speech, no API key)
# ---------------------------------------------------------------------------

def _synthesise_gtts(
    text: str,
    output_path: Path,
    voice: str | None = None,
    speed_factor: float = 1.0,
) -> Path:
    """
    Synthesise *text* using Google Text-to-Speech (gTTS) and write an MP3.

    gTTS calls Google's TTS service over the internet — no API key required.
    Produces natural-sounding speech. Requires the gTTS package.

    Args:
        text:         Narration text.
        output_path:  Destination path (extension forced to .mp3).
        voice:        Optional BCP-47 language code (e.g. "en", "en-us", "en-gb").
                      Defaults to "en" (US English).
        speed_factor: Rhythm variation — values < 1.0 use gTTS slow mode.
                      This varies punctuation to change perceived rhythm.

    Returns:
        Path to the generated MP3 file.

    Raises:
        EnvironmentError: If the gTTS package is not installed.
        RuntimeError:     If synthesis fails or produces no output.
    """
    try:
        from gtts import gTTS
    except ImportError:
        raise EnvironmentError(
            "gTTS package is required for TTS_PROVIDER=gtts. "
            "Install it with: pip install gTTS==2.5.1"
        )

    output_path = output_path.with_suffix(".mp3")

    # voice param is treated as a language/locale code for gTTS
    lang = voice or "en"
    # Strip region suffix if it looks like a voice ID (e.g. ElevenLabs IDs)
    # gTTS expects BCP-47 language codes like "en", "en-us", "fr", etc.
    if len(lang) > 10 or not lang.replace("-", "").isalpha():
        lang = "en"

    # Use slow mode for speed_factor < 0.95 to vary rhythm
    slow = speed_factor < 0.95

    logger.info(
        "gTTS: synthesising %d chars, lang=%r, slow=%s → %s",
        len(text), lang, slow, output_path.name,
    )

    try:
        tts = gTTS(text=text, lang=lang, slow=slow)
        tts.save(str(output_path))
    except EnvironmentError:
        raise
    except Exception as exc:
        raise RuntimeError(f"gTTS synthesis failed: {exc}") from exc

    if not output_path.exists():
        raise RuntimeError("gTTS produced no output file.")

    logger.info("gTTS audio ready (%d bytes).", output_path.stat().st_size)
    return output_path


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


def _synthesise_elevenlabs(
    text: str,
    output_path: Path,
    voice: str | None = None,
    stability: float = 0.5,
    similarity_boost: float = 0.75,
) -> Path:
    """
    Synthesise *text* via the ElevenLabs API and write an MP3 to *output_path*.

    Uses the streaming endpoint so large texts don't time out.

    Args:
        text:             Narration text.
        output_path:      Destination path (extension forced to .mp3).
        voice:            Optional voice ID override. Falls back to TTS_VOICE_ID from settings.
        stability:        Voice stability (0.0–1.0). Lower = more expressive variation.
        similarity_boost: Voice similarity boost (0.0–1.0). Higher = closer to original voice.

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
            "stability": stability,
            "similarity_boost": similarity_boost,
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

def generate_audio(
    text: str,
    output_path: Path,
    voice: str | None = None,
    speed_factor: float = 1.0,
    stability: float = 0.5,
    similarity_boost: float = 0.75,
) -> Path:
    """
    Synthesise *text* and write an audio file to *output_path*.

    The provider is selected by TTS_PROVIDER in .env:
      - "silent":     FFmpeg silence, no TTS dependency, WAV output.
      - "gtts":       Google TTS (free, real speech, no API key), MP3 output.
                      Retries up to RETRY_MAX_ATTEMPTS on failure.
                      speed_factor < 0.95 enables slow mode for rhythm variation.
      - "coqui":      local synthesis, no retry, WAV output.
      - "elevenlabs": API call with up to RETRY_MAX_ATTEMPTS retries, MP3 output.
                      Raises on exhaustion — NO fallback to other providers.
                      stability and similarity_boost control voice expressiveness.

    Args:
        text:             Narration text to synthesise.
        output_path:      Destination path. Suffix is overridden by the provider
                          (.wav for silent/coqui, .mp3 for gtts/elevenlabs).
        voice:            Optional voice hint.
                          - elevenlabs: ElevenLabs voice ID.
                          - gtts: BCP-47 language code (e.g. "en", "en-gb", "fr").
                          - coqui/silent: ignored.
        speed_factor:     Rhythm variation for gTTS (0.9–1.1). Values < 0.95 use slow mode.
        stability:        ElevenLabs voice stability (0.0–1.0). Ignored for other providers.
        similarity_boost: ElevenLabs similarity boost (0.0–1.0). Ignored for other providers.

    Returns:
        The resolved path to the generated audio file.

    Raises:
        EnvironmentError: Missing package or missing API key / voice ID.
        RuntimeError:     Synthesis failure after all retry attempts.
        ValueError:       Unknown TTS_PROVIDER value.
    """
    provider = settings.TTS_PROVIDER.lower()
    logger.info(
        "Generating audio: provider=%r, chars=%d, voice=%r, speed=%.2f",
        provider, len(text), voice, speed_factor,
    )

    if provider == "silent":
        # Dev/test path — no TTS dependency, uses FFmpeg silence
        return _synthesise_silent(text=text, output_path=output_path)

    elif provider == "gtts":
        # Free Google TTS — real speech, no API key, retry on network errors
        return with_retry(
            fn=lambda: _synthesise_gtts(
                text=text, output_path=output_path, voice=voice, speed_factor=speed_factor
            ),
            label=f"gTTS synthesis (chars={len(text)})",
            max_attempts=settings.RETRY_MAX_ATTEMPTS,
            delay_seconds=settings.RETRY_DELAY_SECONDS,
        )

    elif provider == "coqui":
        # Local provider — direct call, no retry needed (voice param ignored for Coqui)
        return _synthesise_coqui(text=text, output_path=output_path)

    elif provider == "elevenlabs":
        # Production API — retry, no silent fallback
        return with_retry(
            fn=lambda: _synthesise_elevenlabs(
                text=text,
                output_path=output_path,
                voice=voice,
                stability=stability,
                similarity_boost=similarity_boost,
            ),
            label=f"ElevenLabs TTS (voice={voice or settings.TTS_VOICE_ID!r}, chars={len(text)})",
            max_attempts=settings.RETRY_MAX_ATTEMPTS,
            delay_seconds=settings.RETRY_DELAY_SECONDS,
        )

    else:
        raise ValueError(
            f"Unknown TTS_PROVIDER={provider!r}. "
            "Valid values: 'silent', 'gtts', 'coqui', 'elevenlabs'."
        )
