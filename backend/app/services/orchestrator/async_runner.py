"""
Async Runner
============
Bridges the job manager and the pipeline.

Responsibilities:
  - Accept a job_id that already exists in the job manager
  - Run run_multi_scene_pipeline() in a background thread
  - Translate progress_callback calls into job_manager updates
  - Mark the job done or failed when the pipeline finishes

This module is the only place that knows about both the job manager and
the pipeline. Neither of them knows about each other.

Usage (from routes):
    job_manager.create(job_id, topic)
    background_tasks.add_task(run_pipeline_in_background, job_id, topic, scene_count)
"""

import logging
import threading

from app.services.job.job_manager import job_manager
from app.services.orchestrator.video_pipeline import PipelineError, run_multi_scene_pipeline

logger = logging.getLogger(__name__)


def _pipeline_worker(
    job_id: str,
    topic: str,
    scene_count: int | None,
    script_style: str | None = None,
    voice: str | None = None,
    visual_style: str | None = None,
) -> None:
    """
    Target function for the background thread.

    Passes job_id directly into the pipeline so all file names and log lines
    share a single traceable identifier.
    """
    def on_progress(step: str, progress: int) -> None:
        job_manager.set_processing(job_id=job_id, step=step, progress=progress)

    try:
        job_manager.set_processing(job_id=job_id, step="Starting pipeline", progress=0)

        result = run_multi_scene_pipeline(
            job_id=job_id,
            topic=topic,
            scene_count=scene_count,
            progress_callback=on_progress,
            script_style=script_style,
            voice=voice,
            visual_style=visual_style,
        )

        job_manager.set_done(
            job_id=job_id,
            video_path=result.video_path,
            thumbnail_path=result.thumbnail_path,
            duration_seconds=result.duration_seconds,
        )

        # Update usage log with real duration so avg_duration_seconds is accurate.
        # This is best-effort — if the job has no usage log (anonymous job), it's a no-op.
        if result.duration_seconds is not None:
            try:
                from app.services.user.user_manager import user_manager as um
                um.update_usage_duration(
                    job_id=job_id,
                    duration_seconds=result.duration_seconds,
                )
            except Exception as exc:
                logger.warning("[job:%s] Could not update usage duration: %s", job_id, exc)

    except PipelineError as exc:
        logger.error("[job:%s] Pipeline error: %s", job_id, exc)
        job_manager.set_failed(job_id=job_id, error=str(exc))

    except Exception as exc:
        # Catch-all: never let an unhandled exception silently kill the thread
        logger.exception("[job:%s] Unexpected error in pipeline worker", job_id)
        job_manager.set_failed(job_id=job_id, error=f"Unexpected error: {exc}")


def run_pipeline_in_background(
    job_id: str,
    topic: str,
    scene_count: int | None = None,
    script_style: str | None = None,
    voice: str | None = None,
    visual_style: str | None = None,
) -> None:
    """
    Spawn a daemon thread to run the pipeline for *job_id*.

    The job must already exist in the job manager before calling this.
    Returns immediately — the caller does not wait for the pipeline.

    Args:
        job_id:       The pre-registered job ID (used for files, logs, and DB).
        topic:        Video topic.
        scene_count:  Number of scenes (None → use server default).
        script_style: Optional narration style hint for the LLM.
        voice:        Optional voice name/ID hint for TTS.
        visual_style: Optional visual style hint for image generation.
    """
    thread = threading.Thread(
        target=_pipeline_worker,
        args=(job_id, topic, scene_count, script_style, voice, visual_style),
        daemon=True,
        name=f"pipeline-{job_id}",
    )
    thread.start()
    logger.info("[job:%s] Background thread started (thread=%s)", job_id, thread.name)
