"""
Integration tests for the full video pipeline.

Uses:
  - SCRIPT_LLM_PROVIDER=mock      (no external LLM call)
  - VISUAL_BACKEND=placeholder    (Pillow local render, no API)
  - TTS_PROVIDER=coqui            (local synthesis)

These tests require:
  - FFmpeg installed on PATH
  - Pillow installed
  - Coqui TTS installed (pip install TTS)

They are skipped automatically if FFmpeg or Coqui is not available.

Tests:
  - run_multi_scene_pipeline: job completes, video file exists
  - run_multi_scene_pipeline: no temp files left after completion
  - run_multi_scene_pipeline: no temp files left after failure
  - run_single_scene_pipeline: video file exists
"""

import subprocess
import tempfile
from pathlib import Path

import pytest

# ---------------------------------------------------------------------------
# Skip markers
# ---------------------------------------------------------------------------

def _ffmpeg_available() -> bool:
    try:
        subprocess.run(["ffmpeg", "-version"], capture_output=True, check=True)
        return True
    except (FileNotFoundError, subprocess.CalledProcessError):
        return False


def _coqui_available() -> bool:
    try:
        import TTS  # noqa: F401
        return True
    except ImportError:
        return False


requires_ffmpeg = pytest.mark.skipif(
    not _ffmpeg_available(), reason="FFmpeg not installed"
)
requires_coqui = pytest.mark.skipif(
    not _coqui_available(), reason="Coqui TTS not installed"
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(autouse=True)
def use_temp_output_dir(tmp_path, monkeypatch):
    """
    Redirect OUTPUT_DIR to a temp directory so tests don't pollute outputs/.
    Also set dev providers so no external API calls are made.
    """
    from app.core import config

    monkeypatch.setattr(config.settings, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(config.settings, "SCRIPT_LLM_PROVIDER", "mock")
    monkeypatch.setattr(config.settings, "VISUAL_BACKEND", "placeholder")
    monkeypatch.setattr(config.settings, "TTS_PROVIDER", "coqui")
    monkeypatch.setattr(config.settings, "VIDEO_TRANSITION_DURATION", 0.0)

    # Ensure assets dir has a background image for the single-scene pipeline
    assets = tmp_path / "assets"
    assets.mkdir()
    monkeypatch.setattr(config.settings, "ASSETS_DIR", assets)

    # Create a minimal background PNG
    try:
        from PIL import Image
        img = Image.new("RGB", (64, 36), color=(0, 0, 0))
        img.save(assets / "background.png")
    except ImportError:
        pass  # single-scene test will be skipped if Pillow missing

    return tmp_path


# ---------------------------------------------------------------------------
# Multi-scene pipeline
# ---------------------------------------------------------------------------

@requires_ffmpeg
@requires_coqui
def test_multi_scene_pipeline_completes(use_temp_output_dir):
    """Full pipeline with mock+placeholder+coqui produces a video file."""
    from app.services.orchestrator.video_pipeline import run_multi_scene_pipeline

    tmp_path = use_temp_output_dir
    result = run_multi_scene_pipeline(
        job_id="test_job_001",
        topic="motivation",
        scene_count=2,
    )

    assert result.video_path.exists(), "Final video file was not created"
    assert result.video_path.suffix == ".mp4"
    assert result.video_path.stat().st_size > 0
    assert len(result.scenes) == 2


@requires_ffmpeg
@requires_coqui
def test_multi_scene_pipeline_no_temp_files(use_temp_output_dir):
    """All intermediate files (PNG, WAV/MP3, scene MP4s) are cleaned up."""
    from app.services.orchestrator.video_pipeline import run_multi_scene_pipeline

    tmp_path = use_temp_output_dir
    result = run_multi_scene_pipeline(
        job_id="test_job_002",
        topic="technology",
        scene_count=2,
    )

    # Only the final video should remain
    remaining = list(tmp_path.glob("test_job_002_scene*"))
    assert remaining == [], f"Temp files not cleaned up: {remaining}"

    # Final video exists
    assert result.video_path.exists()


@requires_ffmpeg
@requires_coqui
def test_multi_scene_pipeline_cleans_up_on_failure(use_temp_output_dir, monkeypatch):
    """Temp files are cleaned up even when the pipeline fails mid-way."""
    from app.services.orchestrator import video_pipeline
    from app.services.orchestrator.video_pipeline import PipelineError

    tmp_path = use_temp_output_dir

    # Patch concatenate_video_clips to fail after clips are created
    original = video_pipeline.concatenate_video_clips

    def fail_concat(*args, **kwargs):
        raise RuntimeError("Simulated concat failure")

    monkeypatch.setattr(video_pipeline, "concatenate_video_clips", fail_concat)

    with pytest.raises(PipelineError, match="Video assembly failed"):
        video_pipeline.run_multi_scene_pipeline(
            job_id="test_job_003",
            topic="health",
            scene_count=1,
        )

    # No scene temp files should remain
    remaining = list(tmp_path.glob("test_job_003_scene*"))
    assert remaining == [], f"Temp files leaked after failure: {remaining}"


@requires_ffmpeg
@requires_coqui
def test_multi_scene_pipeline_progress_callback(use_temp_output_dir):
    """progress_callback is called at each milestone."""
    from app.services.orchestrator.video_pipeline import run_multi_scene_pipeline

    progress_calls = []

    def on_progress(step: str, pct: int):
        progress_calls.append((step, pct))

    run_multi_scene_pipeline(
        job_id="test_job_004",
        topic="motivation",
        scene_count=1,
        progress_callback=on_progress,
    )

    assert len(progress_calls) > 0
    steps = [step for step, _ in progress_calls]
    assert any("script" in s.lower() or "Script" in s for s in steps)
    assert any("Assembling" in s or "assembl" in s.lower() for s in steps)


# ---------------------------------------------------------------------------
# Single-scene pipeline
# ---------------------------------------------------------------------------

@requires_ffmpeg
@requires_coqui
def test_single_scene_pipeline_completes(use_temp_output_dir):
    """Single-scene pipeline produces a video file."""
    from app.services.orchestrator.video_pipeline import run_single_scene_pipeline

    result = run_single_scene_pipeline(
        job_id="test_single_001",
        text="This is a short test narration for the integration test.",
    )

    assert result.video_path.exists()
    assert result.video_path.suffix == ".mp4"
    assert result.video_path.stat().st_size > 0


@requires_ffmpeg
@requires_coqui
def test_single_scene_pipeline_no_audio_leak(use_temp_output_dir):
    """Intermediate audio file is cleaned up after single-scene pipeline."""
    from app.services.orchestrator.video_pipeline import run_single_scene_pipeline

    tmp_path = use_temp_output_dir
    result = run_single_scene_pipeline(
        job_id="test_single_002",
        text="Another short narration for cleanup verification.",
    )

    # No audio files should remain (wav or mp3)
    audio_files = list(tmp_path.glob("test_single_002_audio.*"))
    assert audio_files == [], f"Audio file not cleaned up: {audio_files}"
    assert result.video_path.exists()
