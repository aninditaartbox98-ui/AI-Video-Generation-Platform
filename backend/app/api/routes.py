"""
API Routes
==========
Responsibilities:
  - Declare endpoints and their HTTP contracts
  - Validate input (delegated to Pydantic schemas)
  - Call the orchestrator (sync) or async runner (async)
  - Map errors → HTTPException
  - Return response schemas

No business logic lives here.

Endpoints:
  POST /generate-video              — sync, text → MP4 (deprecated)
  POST /generate-video-from-topic   — async, returns job_id immediately  [auth + rate limit]
  GET  /jobs                        — list all jobs (paginated)           [auth]
  GET  /jobs/{job_id}               — poll job status + progress          [auth]
  GET  /videos/{filename}           — download completed MP4              [auth]
  GET  /health                      — provider health check (public)
"""

import logging
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse

from app.core.config import settings
from app.middleware.auth import require_api_key, get_current_user
from app.middleware.rate_limit import check_rate_limit
from app.models.schemas import (
    JobListResponse,
    JobStatusResponse,
    JobSubmitResponse,
    TopicVideoRequest,
    VideoGenerateRequest,
    VideoGenerateResponse,
)
from app.services.job.job_manager import JobStatus, job_manager
from app.services.orchestrator.async_runner import run_pipeline_in_background
from app.services.orchestrator.video_pipeline import PipelineError, run_single_scene_pipeline
from app.utils.file_utils import generate_unique_id

logger = logging.getLogger(__name__)

router = APIRouter()


# ---------------------------------------------------------------------------
# Helper: convert a Job to JobStatusResponse
# ---------------------------------------------------------------------------

def _job_to_response(job) -> JobStatusResponse:
    video_filename = job.video_path.name if job.video_path else None
    video_url = f"/api/v1/videos/{video_filename}" if video_filename else None
    # thumbnail_path and duration_seconds may not exist on older Job objects
    # (loaded from DB rows before the migration) — use getattr with safe defaults.
    thumbnail_path = getattr(job, "thumbnail_path", None)
    thumbnail_url = (
        f"/api/v1/thumbnails/{thumbnail_path.name}"
        if thumbnail_path is not None else None
    )
    duration_seconds = getattr(job, "duration_seconds", None)
    return JobStatusResponse(
        job_id=job.job_id,
        topic=job.topic,
        status=job.status,
        progress=job.progress,
        step=job.step,
        video_filename=video_filename,
        video_url=video_url,
        error=job.error,
        created_at=job.created_at.isoformat(),
        updated_at=job.updated_at.isoformat(),
        credits_used=job.credits_used,
        thumbnail_url=thumbnail_url,
        duration_seconds=duration_seconds,
    )


# ---------------------------------------------------------------------------
# POST /generate-video — synchronous single-text video (deprecated)
# ---------------------------------------------------------------------------

@router.post(
    "/generate-video",
    response_model=VideoGenerateResponse,
    summary="[Deprecated] Generate a narrated video from text (synchronous)",
    description=(
        "**Deprecated** — blocks the server thread for the full duration of generation. "
        "Use `POST /generate-video-from-topic` instead."
    ),
    tags=["Sync (Deprecated)"],
    dependencies=[Depends(require_api_key)],
)
async def generate_video(request: VideoGenerateRequest) -> VideoGenerateResponse:
    job_id = generate_unique_id()
    try:
        result = run_single_scene_pipeline(
            job_id=job_id,
            text=request.text,
            background_image=request.background_image,
        )
    except PipelineError as exc:
        status = 400 if isinstance(exc.cause, (FileNotFoundError, ValueError)) else 500
        raise HTTPException(status_code=status, detail=str(exc))

    return VideoGenerateResponse(
        success=True,
        video_filename=result.video_path.name,
        video_url=f"/api/v1/videos/{result.video_path.name}",
        message="Video generated successfully.",
    )


# ---------------------------------------------------------------------------
# POST /generate-video-from-topic — async multi-scene video
# ---------------------------------------------------------------------------

@router.post(
    "/generate-video-from-topic",
    response_model=JobSubmitResponse,
    status_code=202,
    summary="Submit a multi-scene video job (async)",
    description=(
        "Accepts a topic, registers a background job, and returns a job_id immediately. "
        "Poll `GET /api/v1/jobs/{job_id}` for status and progress. "
        "Deducts credits if a per-user API key is used."
    ),
    tags=["Async"],
    dependencies=[Depends(require_api_key), Depends(check_rate_limit)],
)
async def generate_video_from_topic(
    request: TopicVideoRequest,
    background_tasks: BackgroundTasks,
    http_request: Request,
) -> JobSubmitResponse:
    # Concurrency guard
    max_concurrent = settings.MAX_CONCURRENT_JOBS
    if max_concurrent > 0:
        active = job_manager.count_active_jobs()
        if active >= max_concurrent:
            raise HTTPException(
                status_code=503,
                detail=(
                    f"Server is busy: {active} job(s) currently processing "
                    f"(limit: {max_concurrent}). Please try again shortly."
                ),
            )

    # Credit check for per-user API keys
    scene_count = request.scene_count or settings.SCRIPT_SCENES_COUNT
    credits_cost = scene_count * settings.CREDITS_PER_SCENE
    user = get_current_user(http_request)

    if user is not None:
        from app.services.user.user_manager import user_manager as um
        if not um.deduct_credits(user_id=user.user_id, amount=credits_cost):
            raise HTTPException(
                status_code=402,
                detail=(
                    f"Insufficient credits. This job costs {credits_cost} credits "
                    f"but you have {user.credits}."
                ),
            )

    job_id = generate_unique_id()
    job_manager.create(
        job_id=job_id,
        topic=request.topic,
        user_id=user.user_id if user else None,
        credits_used=credits_cost,
        script_style=request.script_style,
        voice=request.voice,
        visual_style=request.visual_style,
    )

    background_tasks.add_task(
        run_pipeline_in_background,
        job_id=job_id,
        topic=request.topic,
        scene_count=request.scene_count,
        script_style=request.script_style,
        voice=request.voice,
        visual_style=request.visual_style,
    )

    # Log usage after job is created
    if user is not None:
        from app.services.user.user_manager import user_manager as um
        um.log_usage(
            user_id=user.user_id,
            job_id=job_id,
            credits_used=credits_cost,
        )

    logger.info(
        "[job:%s] Accepted topic=%r, user=%s, cost=%d credits",
        job_id, request.topic, user.user_id if user else "global", credits_cost,
    )

    return JobSubmitResponse(
        job_id=job_id,
        status=JobStatus.PENDING,
        message=f"Job accepted ({credits_cost} credits). Poll the status URL for progress.",
        poll_url=f"/api/v1/jobs/{job_id}",
    )


# ---------------------------------------------------------------------------
# GET /jobs — list all jobs (paginated)
# ---------------------------------------------------------------------------

@router.get(
    "/jobs",
    response_model=JobListResponse,
    summary="List all jobs (paginated)",
    description="Returns jobs ordered newest first. Use `limit`, `offset`, and `status` for filtering.",
    tags=["Async"],
    dependencies=[Depends(require_api_key)],
)
async def list_jobs(
    http_request: Request,
    limit: int = Query(default=20, ge=1, le=100, description="Max jobs to return"),
    offset: int = Query(default=0, ge=0, description="Jobs to skip"),
    status: str | None = Query(default=None, description="Filter by status: pending, processing, done, failed"),
) -> JobListResponse:
    user = get_current_user(http_request)
    jobs, total = job_manager.list_jobs(
        limit=limit,
        offset=offset,
        status=status,
        user_id=user.user_id if user else None,
    )
    return JobListResponse(
        jobs=[_job_to_response(j) for j in jobs],
        total=total,
        limit=limit,
        offset=offset,
    )


# ---------------------------------------------------------------------------
# GET /jobs/{job_id} — poll a single job
# ---------------------------------------------------------------------------

@router.get(
    "/jobs/{job_id}",
    response_model=JobStatusResponse,
    summary="Poll job status and progress",
    description="Returns the current status, progress (0–100), and video URL when done.",
    tags=["Async"],
    dependencies=[Depends(require_api_key)],
)
async def get_job_status(job_id: str, http_request: Request) -> JobStatusResponse:
    job = job_manager.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found.")
    user = get_current_user(http_request)
    if user is not None and job.user_id != user.user_id:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found.")
    return _job_to_response(job)


# ---------------------------------------------------------------------------
# POST /jobs/{job_id}/retry — retry a failed job
# ---------------------------------------------------------------------------

@router.post(
    "/jobs/{job_id}/retry",
    response_model=JobSubmitResponse,
    status_code=202,
    summary="Retry a failed job",
    description="Re-submits a failed job with the same topic and scene count.",
    tags=["Async"],
    dependencies=[Depends(require_api_key)],
)
async def retry_job(job_id: str, background_tasks: BackgroundTasks, http_request: Request) -> JobSubmitResponse:
    original = job_manager.get(job_id)
    if original is None:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found.")
    user = get_current_user(http_request)
    if user is not None and original.user_id != user.user_id:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found.")
    if original.status != "failed":
        raise HTTPException(
            status_code=400,
            detail=f"Only failed jobs can be retried. Current status: {original.status}",
        )

    # Deduct credits for the retry (same cost as original job)
    if user is not None:
        from app.services.user.user_manager import user_manager as um
        if not um.deduct_credits(user_id=user.user_id, amount=original.credits_used):
            raise HTTPException(
                status_code=402,
                detail=(
                    f"Insufficient credits. This retry costs {original.credits_used} credits "
                    f"but you have {user.credits}."
                ),
            )

    new_job_id = generate_unique_id()
    job_manager.create(
        job_id=new_job_id,
        topic=original.topic,
        user_id=original.user_id,
        credits_used=original.credits_used,
        script_style=original.script_style,
        voice=original.voice,
        visual_style=original.visual_style,
    )

    # Log usage for the retry
    if user is not None:
        from app.services.user.user_manager import user_manager as um
        um.log_usage(
            user_id=user.user_id,
            job_id=new_job_id,
            credits_used=original.credits_used,
        )

    background_tasks.add_task(
        run_pipeline_in_background,
        job_id=new_job_id,
        topic=original.topic,
        scene_count=None,
        script_style=original.script_style,
        voice=original.voice,
        visual_style=original.visual_style,
    )

    logger.info("[job:%s] Retry of failed job %s", new_job_id, job_id)

    return JobSubmitResponse(
        job_id=new_job_id,
        status=JobStatus.PENDING,
        message=f"Retry job accepted. Original job: {job_id}",
        poll_url=f"/api/v1/jobs/{new_job_id}",
    )


# ---------------------------------------------------------------------------
# DELETE /jobs/{job_id} — cancel a pending job
# ---------------------------------------------------------------------------

@router.delete(
    "/jobs/{job_id}",
    status_code=204,
    summary="Cancel a pending job",
    description="Cancels a job that is still in 'pending' state. Processing jobs cannot be cancelled.",
    tags=["Async"],
    dependencies=[Depends(require_api_key)],
)
async def cancel_job(job_id: str, http_request: Request) -> None:
    job = job_manager.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found.")
    user = get_current_user(http_request)
    if user is not None and job.user_id != user.user_id:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found.")
    if job.status not in ("pending",):
        raise HTTPException(
            status_code=400,
            detail=f"Only pending jobs can be cancelled. Current status: {job.status}",
        )
    job_manager.set_failed(job_id=job_id, error="Cancelled by user.")
    logger.info("[job:%s] Cancelled by user.", job_id)


# ---------------------------------------------------------------------------
# GET /thumbnails/{filename} — serve a job thumbnail
# ---------------------------------------------------------------------------

@router.get(
    "/thumbnails/{filename}",
    summary="Serve a job thumbnail image",
    response_class=FileResponse,
    tags=["Download"],
    dependencies=[Depends(require_api_key)],
)
async def get_thumbnail(filename: str) -> FileResponse:
    safe_name = Path(filename).name  # strip path traversal
    thumb_path = settings.OUTPUT_DIR / safe_name

    if not thumb_path.exists() or thumb_path.suffix not in (".jpg", ".jpeg", ".png"):
        raise HTTPException(status_code=404, detail="Thumbnail not found.")

    return FileResponse(
        path=str(thumb_path),
        media_type="image/jpeg",
        filename=safe_name,
    )


# ---------------------------------------------------------------------------
# GET /videos/{filename} — download a completed video
# ---------------------------------------------------------------------------

@router.get(
    "/videos/{filename}",
    summary="Download a generated video",
    response_class=FileResponse,
    tags=["Download"],
    dependencies=[Depends(require_api_key)],
)
async def download_video(filename: str, http_request: Request) -> FileResponse:
    safe_name = Path(filename).name  # strip path traversal
    video_path = settings.OUTPUT_DIR / safe_name

    if not video_path.exists() or video_path.suffix != ".mp4":
        raise HTTPException(status_code=404, detail="Video not found.")

    user = get_current_user(http_request)
    if user is not None:
        job = job_manager.get_by_video_filename(safe_name)
        if job is None or job.user_id != user.user_id:
            raise HTTPException(status_code=404, detail="Video not found.")

    return FileResponse(
        path=str(video_path),
        media_type="video/mp4",
        filename=safe_name,
    )
