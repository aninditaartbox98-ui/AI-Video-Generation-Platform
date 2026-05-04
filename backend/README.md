# AI Video Generator — Backend

Converts a topic into a narrated multi-scene MP4 video using:

- **FastAPI** — async REST API
- **Coqui TTS / ElevenLabs** — text-to-speech
- **OpenAI (GPT-4o-mini) / Anthropic** — script generation
- **DALL-E 3 / Pillow placeholder** — per-scene image generation
- **FFmpeg** — video rendering with crossfade transitions
- **SQLite** — persistent job storage

---

## Prerequisites

| Tool | Install |
|------|---------|
| Python 3.10+ | [python.org](https://python.org) |
| FFmpeg + ffprobe | `brew install ffmpeg` (macOS) · `sudo apt install ffmpeg` (Linux) |

---

## Setup

```bash
cd backend

# 1. Create and activate a virtual environment
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Copy and edit config
cp .env.example .env
# Edit .env — set provider keys for production use

# 4. Generate the default background image (used by the sync endpoint)
python scripts/create_default_bg.py

# 5. Start the server
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Docs: **http://localhost:8000/docs**

---

## Provider Configuration

All providers are selected via `.env`. Dev defaults require no API keys.

### Script generation (`SCRIPT_LLM_PROVIDER`)

| Value | Description |
|-------|-------------|
| `mock` | Deterministic templates — no API key, dev only |
| `openai` | GPT-4o-mini (or any OpenAI model) — requires `SCRIPT_LLM_API_KEY` |
| `anthropic` | Claude — requires `SCRIPT_LLM_API_KEY` |

### TTS (`TTS_PROVIDER`)

| Value | Description |
|-------|-------------|
| `coqui` | Local Coqui TTS — no API key, WAV output |
| `elevenlabs` | ElevenLabs API — requires `TTS_API_KEY` + `TTS_VOICE_ID`, MP3 output |

### Image generation (`VISUAL_BACKEND`)

| Value | Description |
|-------|-------------|
| `placeholder` | Pillow local render — no API key, watermarked "DEV PLACEHOLDER" |
| `dalle` | DALL-E 3 — requires `VISUAL_API_KEY` (OpenAI key) |

---

## API

### `POST /api/v1/generate-video-from-topic`

Submit an async multi-scene video job. Returns immediately with a `job_id`.

**Request**
```json
{ "topic": "motivation", "scene_count": 3 }
```

**Response** `202 Accepted`
```json
{
  "job_id": "a1b2c3d4",
  "status": "pending",
  "message": "Job accepted. Poll the status URL for progress.",
  "poll_url": "/api/v1/jobs/a1b2c3d4"
}
```

---

### `GET /api/v1/jobs/{job_id}`

Poll job status and progress.

**Response**
```json
{
  "job_id": "a1b2c3d4",
  "topic": "motivation",
  "status": "processing",
  "progress": 45,
  "step": "Scene 2/3: generating audio",
  "video_filename": null,
  "video_url": null,
  "error": null,
  "created_at": "2026-05-04T10:00:00+00:00",
  "updated_at": "2026-05-04T10:00:30+00:00"
}
```

When `status == "done"`, `video_url` is populated.

---

### `GET /api/v1/jobs`

List all jobs, newest first. Supports `?limit=20&offset=0` pagination.

---

### `GET /api/v1/videos/{filename}`

Download a completed MP4 file.

---

### `GET /api/v1/health`

Check that all configured providers and system dependencies are available.

```json
{
  "status": "ok",
  "services": {
    "ffmpeg":  { "status": "ok",    "detail": "ffmpeg version 6.1 ..." },
    "llm":     { "status": "ok",    "detail": "provider='openai', model='gpt-4o-mini'" },
    "tts":     { "status": "ok",    "detail": "elevenlabs, voice='21m00Tcm4TlvDq8ikWAM'" },
    "visual":  { "status": "error", "detail": "VISUAL_API_KEY is not set (backend=dalle)" }
  }
}
```

---

## Example cURL flow

```bash
# 1. Submit job
JOB=$(curl -s -X POST http://localhost:8000/api/v1/generate-video-from-topic \
  -H "Content-Type: application/json" \
  -d '{"topic": "motivation", "scene_count": 3}' | jq -r '.job_id')

# 2. Poll until done
while true; do
  RESP=$(curl -s http://localhost:8000/api/v1/jobs/$JOB)
  STATUS=$(echo $RESP | jq -r '.status')
  echo "$STATUS | $(echo $RESP | jq -r '.progress')% | $(echo $RESP | jq -r '.step')"
  [ "$STATUS" = "done" ] || [ "$STATUS" = "failed" ] && break
  sleep 2
done

# 3. Download
curl http://localhost:8000/api/v1/videos/$(echo $RESP | jq -r '.video_filename') \
  -o output.mp4
```

---

## Project Structure

```
backend/
├── app/
│   ├── api/
│   │   └── routes.py                  # HTTP endpoints (thin layer)
│   ├── core/
│   │   └── config.py                  # All settings via pydantic-settings
│   ├── models/
│   │   └── schemas.py                 # Request / response Pydantic models
│   ├── services/
│   │   ├── health/
│   │   │   └── health_service.py      # Provider health checks
│   │   ├── job/
│   │   │   └── job_manager.py         # SQLite-backed job store
│   │   ├── orchestrator/
│   │   │   ├── async_runner.py        # Thread spawner + job lifecycle
│   │   │   └── video_pipeline.py      # Pipeline logic (calls services)
│   │   ├── script/
│   │   │   └── script_service.py      # LLM script generation
│   │   ├── tts/
│   │   │   └── tts_service.py         # Coqui / ElevenLabs TTS
│   │   ├── video/
│   │   │   └── video_service.py       # FFmpeg rendering + xfade transitions
│   │   └── visual/
│   │       └── visual_service.py      # DALL-E 3 / Pillow image generation
│   ├── utils/
│   │   ├── file_utils.py              # Path helpers, cleanup
│   │   └── retry.py                   # with_retry() for external API calls
│   └── main.py                        # FastAPI app + health endpoint
├── assets/                            # Background images (for sync endpoint)
├── outputs/                           # Generated videos (git-ignored)
├── scripts/
│   └── create_default_bg.py           # One-time setup: generate background.png
├── .env.example
├── .gitignore
├── README.md
└── requirements.txt
```

---

## Failure behaviour

| Scenario | Behaviour |
|----------|-----------|
| Missing API key | Immediate `EnvironmentError` — no retry |
| API call fails (network, rate limit) | Retry up to `RETRY_MAX_ATTEMPTS` times |
| All retries exhausted | Job marked `failed`, error stored in DB |
| Server restart mid-job | Job recovered to `failed` on next startup |
| Unknown provider value | `ValueError` → job `failed` immediately |
