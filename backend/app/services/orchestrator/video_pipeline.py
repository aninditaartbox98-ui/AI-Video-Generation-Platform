"""
Video Pipeline Orchestrator
===========================
Owns the full pipeline for both video generation flows.
Routes call this module; this module calls services.

Architecture:
    API (routes)
        └── Orchestrator (video_pipeline)
                ├── script_service.generate_script()
                ├── visual_service.generate_image()
                ├── tts_service.generate_audio()
                ├── video_service.create_scene_clip()
                ├── video_service.concatenate_video_clips()
                └── video_service.combine_image_and_audio()  (step 1 only)

Two public functions:
    run_single_scene_pipeline(job_id, text)          — text → MP4
    run_multi_scene_pipeline(job_id, topic, ...)     — topic → MP4

Both accept a caller-supplied job_id so that all log lines, temp file names,
and the final video filename share a single traceable identifier.

All exceptions from services are caught here, logged, and re-raised as
PipelineError so callers never need to know which service failed.
"""

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from app.core.config import settings
from app.services.script.script_service import Scene, generate_script
from app.services.tts.tts_service import generate_audio
from app.services.video.video_service import (
    combine_image_and_audio,
    create_scene_clip,
    concatenate_video_clips,
)
from app.services.visual.visual_service import generate_image
from app.utils.file_utils import (
    cleanup_file,
    cleanup_files,
    resolve_background_image,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Public result / error types
# ---------------------------------------------------------------------------

@dataclass
class PipelineResult:
    """Returned by both pipeline functions on success."""
    job_id: str
    video_path: Path
    scenes: list[Scene] = field(default_factory=list)  # empty for single-scene


class PipelineError(Exception):
    """
    Raised by the orchestrator when any pipeline step fails.

    Wraps the original exception so routes can map it to an HTTP status
    without knowing which service raised it.
    """
    def __init__(self, message: str, cause: Exception | None = None) -> None:
        super().__init__(message)
        self.cause = cause


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _resolve_bg(background_image: str | None) -> Path:
    """Resolve background image path, raising PipelineError on failure."""
    try:
        return resolve_background_image(
            assets_dir=settings.ASSETS_DIR,
            filename=background_image,
            default=settings.DEFAULT_BG_IMAGE,
        )
    except FileNotFoundError as exc:
        raise PipelineError(str(exc), cause=exc) from exc


# ---------------------------------------------------------------------------
# Step 1 — single text → video
# ---------------------------------------------------------------------------

def run_single_scene_pipeline(
    job_id: str,
    text: str,
    background_image: str | None = None,
) -> PipelineResult:
    """
    Convert a single narration text into an MP4 video.

    Pipeline:
        1. Resolve background image
        2. TTS: text → audio (WAV or MP3 depending on provider)
        3. FFmpeg: image + audio → MP4
        4. Cleanup intermediate audio file

    Args:
        job_id:           Caller-supplied ID used for file naming and logging.
        text:             Narration text.
        background_image: Optional asset filename for the background.

    Returns:
        PipelineResult with the path to the generated MP4.

    Raises:
        PipelineError: On any failure, with a human-readable message.
    """
    video_path = settings.OUTPUT_DIR / f"{job_id}_video.mp4"
    # audio_path is a stem — generate_audio will set the correct suffix
    audio_stem = settings.OUTPUT_DIR / f"{job_id}_audio"
    actual_audio_path: Path | None = None

    logger.info("[job:%s] Starting single-scene pipeline", job_id)

    try:
        # Step 1 — background image
        logger.info("[job:%s] Step 1/3 — resolving background image", job_id)
        bg_image = _resolve_bg(background_image)

        # Step 2 — TTS (capture actual returned path — suffix may be .wav or .mp3)
        logger.info("[job:%s] Step 2/3 — generating audio", job_id)
        try:
            actual_audio_path = generate_audio(text=text, output_path=audio_stem)
        except (EnvironmentError, ValueError, RuntimeError) as exc:
            raise PipelineError(f"Audio generation failed: {exc}", cause=exc) from exc

        # Step 3 — video
        logger.info("[job:%s] Step 3/3 — rendering video", job_id)
        try:
            combine_image_and_audio(
                image_path=bg_image,
                audio_path=actual_audio_path,
                output_path=video_path,
            )
        except (EnvironmentError, RuntimeError) as exc:
            raise PipelineError(f"Video rendering failed: {exc}", cause=exc) from exc

    finally:
        # Clean up the actual audio file (not the pre-computed stem path)
        if actual_audio_path is not None:
            cleanup_file(actual_audio_path)

    logger.info("[job:%s] Single-scene pipeline complete → %s", job_id, video_path.name)
    return PipelineResult(job_id=job_id, video_path=video_path)


# ---------------------------------------------------------------------------
# Multi-scene pipeline — topic → video
# ---------------------------------------------------------------------------

def run_multi_scene_pipeline(
    job_id: str,
    topic: str,
    scene_count: int | None = None,
    progress_callback: Callable[[str, int], None] | None = None,
    script_style: str | None = None,
    voice: str | None = None,
    visual_style: str | None = None,
) -> PipelineResult:
    """
    Convert a topic into a multi-scene narrated MP4 video with per-scene visuals.

    Pipeline:
        1. Generate script  → list[Scene]
        2. For each scene:
             a. generate_image(visual_prompt)  → scene_N.png
             b. generate_audio(text)           → scene_N.wav or .mp3
             c. create_scene_clip(png, audio)  → scene_N.mp4
        3. concatenate_video_clips([clips])    → final.mp4
        4. Cleanup all intermediate files

    Args:
        job_id:            Caller-supplied ID — used for ALL file naming and logging.
        topic:             Subject of the video.
        scene_count:       Number of scenes (defaults to settings.SCRIPT_SCENES_COUNT).
        progress_callback: Optional callable(step: str, progress: int) invoked at each
                           pipeline milestone. Used by the async runner to update the
                           job manager without coupling the pipeline to job concepts.
        script_style:      Optional narration style hint for the LLM (e.g. 'cinematic').
        voice:             Optional voice name/ID hint for TTS.
        visual_style:      Optional visual style hint for image generation.

    Returns:
        PipelineResult with the path to the final MP4 and the scene list.

    Raises:
        PipelineError: On any failure, with a human-readable message.
    """
    def _progress(step: str, pct: int) -> None:
        if progress_callback:
            progress_callback(step, pct)

    # Track every temp file so cleanup is guaranteed in finally.
    # Audio paths are populated after generate_audio() returns the actual path.
    scene_image_paths: list[Path] = []
    scene_audio_paths: list[Path] = []   # actual paths returned by generate_audio
    scene_clip_paths:  list[Path] = []
    video_path = settings.OUTPUT_DIR / f"{job_id}_video.mp4"
    scenes: list[Scene] = []

    logger.info(
        "[job:%s] Starting multi-scene pipeline for topic=%r (style=%r, voice=%r, visual=%r)",
        job_id, topic, script_style, voice, visual_style,
    )

    try:
        # ------------------------------------------------------------------
        # Step 1 — script generation  (0 → 10%)
        # ------------------------------------------------------------------
        _progress("Generating script", 5)
        logger.info("[job:%s] Step 1/3 — generating script", job_id)
        try:
            scenes = generate_script(topic=topic, scene_count=scene_count, style=script_style)
        except (ValueError, RuntimeError) as exc:
            raise PipelineError(f"Script generation failed: {exc}", cause=exc) from exc

        logger.info("[job:%s] Script: %d scenes", job_id, len(scenes))
        _progress("Script ready", 10)

        # ------------------------------------------------------------------
        # Step 2 — per-scene: image → audio → clip  (10 → 80%)
        # ------------------------------------------------------------------
        logger.info("[job:%s] Step 2/3 — processing %d scenes", job_id, len(scenes))

        # Progress budget: 70 points spread across all scenes (10% → 80%)
        scene_budget = 70 / max(len(scenes), 1)

        for scene in scenes:
            # All temp files for this scene share the same prefix
            prefix = settings.OUTPUT_DIR / f"{job_id}_scene{scene.index}"
            scene_image = prefix.with_suffix(".png")
            scene_clip  = prefix.with_suffix(".mp4")

            base_pct = int(10 + scene.index * scene_budget)

            # 2a — image
            _progress(f"Scene {scene.index + 1}/{len(scenes)}: generating image", base_pct)
            logger.info(
                "[job:%s]   Scene %d/%d — visual: %r",
                job_id, scene.index + 1, len(scenes), scene.visual_prompt[:60],
            )
            try:
                generate_image(
                    prompt=scene.visual_prompt,
                    output_path=scene_image,
                    style=visual_style,
                )
            except (EnvironmentError, RuntimeError) as exc:
                raise PipelineError(
                    f"Image generation failed for scene {scene.index}: {exc}", cause=exc
                ) from exc
            scene_image_paths.append(scene_image)

            # 2b — audio (capture actual returned path — suffix may be .wav or .mp3)
            _progress(
                f"Scene {scene.index + 1}/{len(scenes)}: generating audio",
                base_pct + int(scene_budget * 0.4),
            )
            logger.info(
                "[job:%s]   Scene %d/%d — audio: %r",
                job_id, scene.index + 1, len(scenes), scene.text[:60],
            )
            try:
                actual_audio = generate_audio(
                    text=scene.text,
                    output_path=prefix,
                    voice=voice,
                )
            except (EnvironmentError, ValueError, RuntimeError) as exc:
                raise PipelineError(
                    f"Audio generation failed for scene {scene.index}: {exc}", cause=exc
                ) from exc
            scene_audio_paths.append(actual_audio)  # actual path, correct suffix

            # 2c — clip
            _progress(
                f"Scene {scene.index + 1}/{len(scenes)}: rendering clip",
                base_pct + int(scene_budget * 0.8),
            )
            logger.info(
                "[job:%s]   Scene %d/%d — rendering clip",
                job_id, scene.index + 1, len(scenes),
            )
            try:
                create_scene_clip(
                    image_path=scene_image,
                    audio_path=actual_audio,
                    output_path=scene_clip,
                )
            except (EnvironmentError, RuntimeError) as exc:
                raise PipelineError(
                    f"Clip rendering failed for scene {scene.index}: {exc}", cause=exc
                ) from exc
            scene_clip_paths.append(scene_clip)

        # ------------------------------------------------------------------
        # Step 3 — concatenate all clips into the final video  (80 → 100%)
        # ------------------------------------------------------------------
        _progress("Assembling final video", 85)
        logger.info("[job:%s] Step 3/3 — concatenating %d clips", job_id, len(scene_clip_paths))
        try:
            concatenate_video_clips(clip_paths=scene_clip_paths, output_path=video_path)
        except (ValueError, EnvironmentError, RuntimeError) as exc:
            raise PipelineError(f"Video assembly failed: {exc}", cause=exc) from exc

    finally:
        # Always clean up all intermediate files, even on failure.
        # scene_audio_paths contains the actual paths returned by generate_audio,
        # so cleanup is correct regardless of whether the provider wrote .wav or .mp3.
        cleanup_files(scene_image_paths)
        cleanup_files(scene_audio_paths)
        cleanup_files(scene_clip_paths)

    logger.info(
        "[job:%s] Multi-scene pipeline complete → %s (%d scenes)",
        job_id, video_path.name, len(scenes),
    )
    return PipelineResult(job_id=job_id, video_path=video_path, scenes=scenes)
