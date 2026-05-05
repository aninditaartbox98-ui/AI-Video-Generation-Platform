from pydantic import BaseModel, Field

# ---------------------------------------------------------------------------
# Step 1 — single-text video (kept for backwards compatibility)
# ---------------------------------------------------------------------------

class VideoGenerateRequest(BaseModel):
    text: str = Field(
        ...,
        min_length=1,
        max_length=2000,
        description="The text to convert into a narrated video.",
        examples=["Welcome to AI Video Generator. This is a demo narration."],
    )
    background_image: str | None = Field(
        default=None,
        description="Optional filename of a background image in the assets folder.",
    )


class VideoGenerateResponse(BaseModel):
    success: bool
    video_filename: str
    video_url: str
    message: str


# ---------------------------------------------------------------------------
# Step 2 — topic → multi-scene video
# ---------------------------------------------------------------------------

class SceneSchema(BaseModel):
    """Public representation of a single generated scene."""
    index: int
    text: str
    duration: float
    visual_prompt: str
    scene_goal: str = Field(
        default="",
        description="What this scene delivers narratively or emotionally.",
    )
    mood: str = Field(
        default="",
        description="Cinematic tone of this scene: dramatic, tense, calm, futuristic, etc.",
    )


class TopicVideoRequest(BaseModel):
    topic: str = Field(
        ...,
        min_length=1,
        max_length=200,
        description="The subject to generate a multi-scene video about.",
        examples=["motivation", "artificial intelligence", "healthy living"],
    )
    scene_count: int | None = Field(
        default=None,
        ge=1,
        le=10,
        description="Number of scenes to generate (1–10). Defaults to server setting.",
    )
    script_style: str | None = Field(
        default=None,
        description="Narration style hint passed to the LLM: cinematic, storytelling, educational, motivational.",
    )
    voice: str | None = Field(
        default=None,
        description="Voice ID or name hint for TTS (e.g. 'rachel', 'adam'). Passed through to ElevenLabs when configured.",
    )
    visual_style: str | None = Field(
        default=None,
        description="Visual style hint for image generation: cinematic, minimalist, vibrant, professional.",
    )


class TopicVideoResponse(BaseModel):
    success: bool
    topic: str
    scenes: list[SceneSchema]
    video_filename: str
    video_url: str
    message: str


# ---------------------------------------------------------------------------
# Step 5 — async job system
# ---------------------------------------------------------------------------

class JobSubmitResponse(BaseModel):
    """Returned immediately when a job is accepted."""
    job_id: str
    status: str
    message: str
    poll_url: str = Field(description="URL to poll for job status.")


class JobStatusResponse(BaseModel):
    """Returned by GET /jobs/{job_id}."""
    job_id: str
    topic: str
    status: str
    progress: int = Field(ge=0, le=100)
    step: str
    video_filename: str | None = None
    video_url: str | None = None
    error: str | None = None
    created_at: str
    updated_at: str
    # Extended fields — always present, null when not applicable
    credits_used: int = 0
    thumbnail_url: str | None = None
    duration_seconds: float | None = None


class JobListResponse(BaseModel):
    """Returned by GET /jobs."""
    jobs: list[JobStatusResponse]
    total: int
    limit: int
    offset: int


# ---------------------------------------------------------------------------
# User system
# ---------------------------------------------------------------------------

class UserCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    email: str = Field(..., min_length=5, max_length=200)
    initial_credits: int | None = Field(default=None, ge=0)


class UserResponse(BaseModel):
    user_id: str
    name: str
    email: str
    credits: int
    created_at: str


class ApiKeyResponse(BaseModel):
    """Returned once on key creation — raw key is never stored."""
    key_id: str | None = None
    raw_key: str
    prefix: str
    message: str


class ApiKeyMetadata(BaseModel):
    key_id: str
    key_prefix: str
    created_at: str
    last_used: str | None


class UsageSummaryResponse(BaseModel):
    user_id: str
    credits_remaining: int
    credits_used: int
    jobs_count: int
    avg_duration_seconds: float | None


class CreditAdjustRequest(BaseModel):
    amount: int = Field(..., ge=1, description="Credits to add")


# ---------------------------------------------------------------------------
# Admin / system stats
# ---------------------------------------------------------------------------

class SystemStatsResponse(BaseModel):
    total_jobs: int
    active_jobs: int
    failed_jobs: int
    done_jobs: int
    total_users: int
    failure_rate: float


# ---------------------------------------------------------------------------
# Credit cost estimate
# ---------------------------------------------------------------------------

class CreditCostResponse(BaseModel):
    scene_count: int
    credits_per_scene: int
    total_cost: int
    credits_remaining: int | None
    can_afford: bool | None
