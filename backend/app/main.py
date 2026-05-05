"""
Entry point for the AI Video Generator API.
"""

import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router
from app.api.user_routes import router as user_router
from app.api.config_routes import router as config_router
from app.core.config import settings
from app.services.health.health_service import run_health_checks
from app.services.job.job_manager import job_manager

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.DEBUG if settings.DEBUG else logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
)

# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------
app = FastAPI(
    title=settings.APP_NAME,
    description="Convert a topic into a narrated multi-scene MP4 video.",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # tighten in production
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router, prefix="/api/v1")
app.include_router(user_router, prefix="/api/v1")
app.include_router(config_router, prefix="/api/v1")


@app.on_event("startup")
async def startup_tasks() -> None:
    """Run maintenance tasks on server startup."""
    log = logging.getLogger(__name__)

    # Purge old job records
    purged_jobs = job_manager.purge_old_jobs(days=settings.JOB_TTL_DAYS)
    if purged_jobs:
        log.info("Startup: purged %d old job record(s) (TTL=%d days).", purged_jobs, settings.JOB_TTL_DAYS)

    # Purge orphaned video files
    purged_videos = job_manager.purge_old_videos(
        output_dir=settings.OUTPUT_DIR,
        days=settings.JOB_TTL_DAYS,
    )
    if purged_videos:
        log.info("Startup: purged %d orphaned video file(s).", purged_videos)


@app.get("/", tags=["Root"])
async def root() -> dict:
    return {"status": "ok", "message": "Backend is running"}


@app.get("/api/v1/health", tags=["Health"])
async def health_check() -> dict:
    """
    Check that all configured providers and system dependencies are available.

    Returns HTTP 200 with status="ok" when everything is healthy.
    Returns HTTP 200 with status="degraded" when one or more checks fail
    (details are included in the response body).
    """
    return run_health_checks()
