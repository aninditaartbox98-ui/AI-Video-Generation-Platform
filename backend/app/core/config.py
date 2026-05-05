from pydantic_settings import BaseSettings
from pydantic import ConfigDict
from pathlib import Path


class Settings(BaseSettings):
    model_config = ConfigDict(env_file=".env")
    # App
    APP_NAME: str = "AI Video Generator"
    DEBUG: bool = False

    # Paths
    BASE_DIR: Path = Path(__file__).resolve().parent.parent.parent
    OUTPUT_DIR: Path = BASE_DIR / "outputs"
    ASSETS_DIR: Path = BASE_DIR / "assets"
    DB_PATH: Path = BASE_DIR / "jobs.db"        # SQLite database for job persistence

    # TTS
    # Provider options:
    #   "silent"     — FFmpeg silence (no TTS, dev/test only)
    #   "gtts"       — Google TTS (free, real speech, no API key, requires internet)
    #   "coqui"      — local Coqui TTS (no API key, good for dev)
    #   "elevenlabs" — ElevenLabs API  (production, requires TTS_API_KEY + TTS_VOICE_ID)
    TTS_PROVIDER: str = "gtts"
    TTS_API_KEY: str = ""           # ElevenLabs API key (used when TTS_PROVIDER=elevenlabs)
    TTS_VOICE_ID: str = ""          # ElevenLabs voice ID (e.g. "21m00Tcm4TlvDq8ikWAM")
    TTS_MODEL: str = "eleven_multilingual_v2"   # ElevenLabs model (TTS_PROVIDER=elevenlabs)
    TTS_COQUI_MODEL: str = "tts_models/en/ljspeech/tacotron2-DDC"  # Coqui model name

    # Video
    VIDEO_WIDTH: int = 1280
    VIDEO_HEIGHT: int = 720
    VIDEO_FPS: int = 24
    DEFAULT_BG_IMAGE: str = "background.png"
    # Crossfade transition duration between scene clips (seconds).
    # Set to 0.0 to disable transitions and use hard cuts.
    VIDEO_TRANSITION_DURATION: float = 0.7

    # Script generation
    SCRIPT_SCENES_COUNT: int = 5  # default number of scenes per topic video

    # LLM-based script generation
    # Provider options: "mock" (no API needed), "openai", "anthropic"
    SCRIPT_LLM_PROVIDER: str = "mock"
    SCRIPT_LLM_API_KEY: str = ""
    # Model to use per provider:
    #   openai    → e.g. "gpt-4o-mini", "gpt-4o"
    #   anthropic → e.g. "claude-3-haiku-20240307", "claude-3-5-sonnet-20241022"
    SCRIPT_LLM_MODEL: str = "gpt-4o-mini"
    # Max tokens for the LLM response (scenes are compact JSON, 1024 is plenty)
    SCRIPT_LLM_MAX_TOKENS: int = 1024
    # Temperature — low value keeps output structured and consistent
    SCRIPT_LLM_TEMPERATURE: float = 0.7

    # Visual generation
    # "dalle"        — OpenAI DALL-E 3 (production, requires VISUAL_API_KEY)
    # "pollinations" — Pollinations.ai free AI images (no API key, requires internet)
    # "placeholder"  — Pillow local render (dev/test only, no API key needed)
    VISUAL_BACKEND: str = "pollinations"
    VISUAL_API_KEY: str = ""                    # OpenAI key for VISUAL_BACKEND=dalle
    VISUAL_DALLE_SIZE: str = "1792x1024"        # DALL-E 3 sizes: 1024x1024, 1792x1024, 1024x1792
    VISUAL_DALLE_QUALITY: str = "standard"      # "standard" or "hd"

    # Retry policy for external AI service calls (LLM, image generation, TTS)
    # Applies to: SCRIPT_LLM_PROVIDER=openai|anthropic, VISUAL_BACKEND=dalle,
    #             TTS_PROVIDER=elevenlabs
    # Does NOT apply to dev providers (mock, placeholder, coqui) — they never retry.
    RETRY_MAX_ATTEMPTS: int = 3
    RETRY_DELAY_SECONDS: float = 2.0

    # Job TTL — completed/failed jobs older than this are purged on startup
    JOB_TTL_DAYS: int = 7

    # Security
    # Set API_KEY to a secret string to enable authentication.
    # Leave empty to disable auth (dev mode).
    API_KEY: str = ""

    # Rate limiting — max job submissions per IP per hour.
    # Set to 0 to disable.
    RATE_LIMIT_PER_HOUR: int = 10

    # Concurrency — max jobs that can be in 'processing' state simultaneously.
    # New submissions are rejected with 503 when this limit is reached.
    # Set to 0 to disable.
    MAX_CONCURRENT_JOBS: int = 5

    # Credits / billing
    DEFAULT_CREDITS: int = 100          # credits given to new users
    CREDITS_PER_SCENE: int = 10         # cost per scene in a video job


settings = Settings()

# Ensure output and assets directories exist
settings.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
settings.ASSETS_DIR.mkdir(parents=True, exist_ok=True)
