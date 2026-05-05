"""
Video Service — combines images + audio into MP4 clips and assembles them.

Uses FFmpeg via subprocess. No external Python video libraries.

Functions:
    combine_image_and_audio()   — image + audio → single MP4  (step 1)
    concatenate_audio()         — N WAV files → merged WAV    (step 2)
    create_scene_clip()         — named alias for combine_image_and_audio (step 4)
    concatenate_video_clips()   — N MP4 clips → final MP4 with xfade transitions (step 11)

Step-11 change: concatenate_video_clips() now builds an FFmpeg filter_complex
graph that applies xfade (video) + acrossfade (audio) between consecutive clips,
producing smooth cinematic transitions instead of hard cuts.

Transition behaviour:
    - 1 clip:  direct copy, no filter graph.
    - 2+ clips: xfade + acrossfade applied between every consecutive pair.
    - VIDEO_TRANSITION_DURATION=0.0: falls back to hard-cut concat (stream copy).
"""

import json
import logging
import subprocess
import tempfile
from pathlib import Path

from app.core.config import settings

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _ffmpeg_available() -> bool:
    try:
        subprocess.run(
            ["ffmpeg", "-version"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=True,
        )
        return True
    except (FileNotFoundError, subprocess.CalledProcessError):
        return False


def _get_clip_duration(clip_path: Path) -> float:
    """
    Return the duration of *clip_path* in seconds using ffprobe.

    Raises:
        RuntimeError: If ffprobe fails or returns no duration.
    """
    cmd = [
        "ffprobe",
        "-v", "quiet",
        "-print_format", "json",
        "-show_streams",
        "-select_streams", "v:0",
        str(clip_path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(
            f"ffprobe failed on {clip_path.name}: {result.stderr[:200]}"
        )
    try:
        data = json.loads(result.stdout)
        duration = float(data["streams"][0]["duration"])
    except (KeyError, IndexError, ValueError, json.JSONDecodeError) as exc:
        raise RuntimeError(
            f"Could not parse duration from ffprobe output for {clip_path.name}: {exc}"
        ) from exc
    return duration


def _run_ffmpeg(cmd: list[str], label: str) -> None:
    """
    Run an FFmpeg command and raise RuntimeError on failure.

    Args:
        cmd:   Full FFmpeg argument list (including 'ffmpeg' as first element).
        label: Human-readable description for log messages.
    """
    logger.debug("%s — FFmpeg command: %s", label, " ".join(cmd))
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        logger.error("%s — FFmpeg stderr:\n%s", label, result.stderr)
        raise RuntimeError(
            f"{label} failed (exit {result.returncode}):\n{result.stderr}"
        )


# ---------------------------------------------------------------------------
# combine_image_and_audio  (unchanged)
# ---------------------------------------------------------------------------

def combine_image_and_audio(
    image_path: Path,
    audio_path: Path,
    output_path: Path,
) -> Path:
    """
    Combine *image_path* (static background) and *audio_path* into an MP4.

    The video length matches the audio duration exactly.

    Args:
        image_path:  Path to the background image (PNG/JPG).
        audio_path:  Path to the WAV/MP3 audio file.
        output_path: Destination path for the MP4 file.

    Returns:
        The resolved path to the generated MP4.

    Raises:
        EnvironmentError: If FFmpeg is not installed.
        RuntimeError:     If FFmpeg exits with a non-zero code.
    """
    if not _ffmpeg_available():
        raise EnvironmentError(
            "FFmpeg is not installed or not on PATH. "
            "Install it with: brew install ffmpeg  (macOS) "
            "or: sudo apt install ffmpeg  (Ubuntu/Debian)"
        )

    output_path = output_path.with_suffix(".mp4")
    logger.info("Combining image + audio → %s", output_path.name)

    cmd = [
        "ffmpeg",
        "-y",
        "-loop", "1",
        "-i", str(image_path),
        "-i", str(audio_path),
        "-c:v", "libx264",
        "-tune", "stillimage",
        "-c:a", "aac",
        "-b:a", "192k",
        "-pix_fmt", "yuv420p",
        "-vf", (
            f"scale={settings.VIDEO_WIDTH}:{settings.VIDEO_HEIGHT}"
            f":force_original_aspect_ratio=decrease,"
            f"pad={settings.VIDEO_WIDTH}:{settings.VIDEO_HEIGHT}"
            f":(ow-iw)/2:(oh-ih)/2"
        ),
        "-r", str(settings.VIDEO_FPS),
        "-shortest",
        str(output_path),
    ]

    _run_ffmpeg(cmd, label="combine_image_and_audio")

    if not output_path.exists():
        raise RuntimeError("FFmpeg produced no output file.")

    logger.info("Video clip ready (%d bytes).", output_path.stat().st_size)
    return output_path


# ---------------------------------------------------------------------------
# concatenate_audio  (unchanged)
# ---------------------------------------------------------------------------

def concatenate_audio(audio_paths: list[Path], output_path: Path) -> Path:
    """
    Concatenate multiple WAV files into a single WAV file using FFmpeg.

    Args:
        audio_paths: Ordered list of WAV files to join.
        output_path: Destination path for the merged WAV.

    Returns:
        The resolved path to the concatenated WAV file.

    Raises:
        ValueError:       If no audio files are provided.
        EnvironmentError: If FFmpeg is not installed.
        RuntimeError:     If FFmpeg exits with a non-zero code.
    """
    if not audio_paths:
        raise ValueError("At least one audio file is required for concatenation.")

    if not _ffmpeg_available():
        raise EnvironmentError(
            "FFmpeg is not installed or not on PATH. "
            "Install it with: brew install ffmpeg  (macOS) "
            "or: sudo apt install ffmpeg  (Ubuntu/Debian)"
        )

    if len(audio_paths) == 1:
        import shutil
        shutil.copy2(audio_paths[0], output_path)
        return output_path.resolve()

    output_path = output_path.with_suffix(".wav")
    logger.info("Concatenating %d audio files → %s", len(audio_paths), output_path.name)

    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".txt", delete=False, dir=output_path.parent
    ) as f:
        concat_list_path = Path(f.name)
        for p in audio_paths:
            safe = str(p.resolve()).replace("'", r"\'")
            f.write(f"file '{safe}'\n")

    try:
        cmd = [
            "ffmpeg", "-y",
            "-f", "concat", "-safe", "0",
            "-i", str(concat_list_path),
            "-c", "copy",
            str(output_path),
        ]
        _run_ffmpeg(cmd, label="concatenate_audio")
    finally:
        concat_list_path.unlink(missing_ok=True)

    if not output_path.exists():
        raise RuntimeError("FFmpeg concat produced no output file.")

    logger.info("Concatenated audio ready (%d bytes).", output_path.stat().st_size)
    return output_path


# ---------------------------------------------------------------------------
# create_scene_clip  (unchanged)
# ---------------------------------------------------------------------------

def create_scene_clip(
    image_path: Path,
    audio_path: Path,
    output_path: Path,
) -> Path:
    """
    Render a single scene clip: one image + one audio track → MP4.

    Named alias for combine_image_and_audio that makes the orchestrator's
    intent explicit when building per-scene clips.
    """
    logger.info(
        "Creating scene clip: %s + %s → %s",
        image_path.name, audio_path.name, output_path.name,
    )
    return combine_image_and_audio(
        image_path=image_path,
        audio_path=audio_path,
        output_path=output_path,
    )


# ---------------------------------------------------------------------------
# concatenate_video_clips  (step 11: xfade transitions)
# ---------------------------------------------------------------------------

def _build_xfade_filter(
    durations: list[float],
    transition_duration: float,
    transition_type: str = "fade",
) -> str:
    """
    Build an FFmpeg filter_complex string that chains xfade (video) and
    acrossfade (audio) transitions between N clips.

    The filter graph is constructed iteratively:

        For 3 clips [A, B, C] with transition T:

        Video:
            [0:v][1:v] xfade=fade:T:offset=(d0-T)     [v01]
            [v01][2:v] xfade=fade:T:offset=(d0+d1-2T)  [vout]

        Audio:
            [0:a][1:a] acrossfade=d=T                  [a01]
            [a01][2:a] acrossfade=d=T                  [aout]

    Offset formula:
        offset[i] = sum(durations[0..i]) - (i+1) * transition_duration

    Args:
        durations:           List of clip durations in seconds (one per clip).
        transition_duration: Crossfade duration in seconds.
        transition_type:     FFmpeg xfade transition name (e.g. "fade", "wipe",
                             "slide", "zoom", "dissolve"). Defaults to "fade".

    Returns:
        A filter_complex string ready to pass to FFmpeg -filter_complex.

    Raises:
        ValueError: If transition_duration >= any clip duration.
    """
    n = len(durations)

    # Validate transition type — fall back to "fade" if unsupported
    _VALID_XFADE_TRANSITIONS = {
        "fade", "wipeleft", "wiperight", "wipeup", "wipedown",
        "slideleft", "slideright", "slideup", "slidedown",
        "circlecrop", "rectcrop", "distance", "fadeblack", "fadewhite",
        "radial", "smoothleft", "smoothright", "smoothup", "smoothdown",
        "circleopen", "circleclose", "vertopen", "vertclose",
        "horzopen", "horzclose", "dissolve", "pixelize", "diagtl",
        "diagtr", "diagbl", "diagbr", "hlslice", "hrslice",
        "vuslice", "vdslice", "hblur", "fadegrays", "wipetl",
        "wipetr", "wipebl", "wipebr", "squeezev", "squeezeh",
        "zoomin", "fadefast", "fadeslow",
    }
    # Map simplified names to FFmpeg xfade names
    _TRANSITION_ALIASES = {
        "wipe":    "wipeleft",
        "slide":   "slideleft",
        "zoom":    "zoomin",
        "dissolve": "dissolve",
        "fade":    "fade",
    }
    effective_type = _TRANSITION_ALIASES.get(transition_type, transition_type)
    if effective_type not in _VALID_XFADE_TRANSITIONS:
        logger.warning(
            "Unknown xfade transition type %r — falling back to 'fade'", transition_type
        )
        effective_type = "fade"

    for i, d in enumerate(durations):
        if transition_duration >= d:
            raise ValueError(
                f"VIDEO_TRANSITION_DURATION ({transition_duration}s) must be shorter "
                f"than clip {i} duration ({d:.2f}s). "
                f"Reduce VIDEO_TRANSITION_DURATION or increase scene length."
            )

    video_parts: list[str] = []
    audio_parts: list[str] = []

    # Running sum of clip durations for offset calculation
    cumulative = 0.0

    for i in range(n - 1):
        cumulative += durations[i]
        offset = round(cumulative - (i + 1) * transition_duration, 6)

        # Input labels: first iteration uses raw stream labels [0:v], [1:v]
        # Subsequent iterations use the output of the previous xfade
        v_in_a = f"[v{i}{i+1}]" if i > 0 else f"[{i}:v]"
        v_in_b = f"[{i+1}:v]"
        v_out  = f"[v{i+1}{i+2}]" if i < n - 2 else "[vout]"

        a_in_a = f"[a{i}{i+1}]" if i > 0 else f"[{i}:a]"
        a_in_b = f"[{i+1}:a]"
        a_out  = f"[a{i+1}{i+2}]" if i < n - 2 else "[aout]"
        video_parts.append(
            f"{v_in_a}{v_in_b}xfade=transition={effective_type}"
            f":duration={transition_duration}:offset={offset}{v_out}"
        )
        audio_parts.append(
            f"{a_in_a}{a_in_b}acrossfade=d={transition_duration}{a_out}"
        )

    return "; ".join(video_parts + audio_parts)


def _hard_cut_concat(clip_paths: list[Path], output_path: Path) -> Path:
    """
    Concatenate clips using the FFmpeg concat demuxer (stream copy, no re-encode).
    Used when VIDEO_TRANSITION_DURATION=0.0 or as a single-clip passthrough.
    """
    output_path = output_path.with_suffix(".mp4")
    logger.info(
        "Hard-cut concat: %d clips → %s", len(clip_paths), output_path.name
    )

    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".txt", delete=False, dir=output_path.parent
    ) as f:
        concat_list_path = Path(f.name)
        for p in clip_paths:
            safe = str(p.resolve()).replace("'", r"\'")
            f.write(f"file '{safe}'\n")

    try:
        cmd = [
            "ffmpeg", "-y",
            "-f", "concat", "-safe", "0",
            "-i", str(concat_list_path),
            "-c", "copy",
            str(output_path),
        ]
        _run_ffmpeg(cmd, label="hard_cut_concat")
    finally:
        concat_list_path.unlink(missing_ok=True)

    if not output_path.exists():
        raise RuntimeError("Hard-cut concat produced no output file.")

    logger.info("Hard-cut concat ready (%d bytes).", output_path.stat().st_size)
    return output_path


def concatenate_video_clips(
    clip_paths: list[Path],
    output_path: Path,
    transition_type: str = "fade",
) -> Path:
    """
    Assemble ordered MP4 clips into a final MP4 with smooth crossfade transitions.

    Behaviour:
        - 1 clip:                    direct copy, no filter graph.
        - 2+ clips, transition > 0:  FFmpeg filter_complex with xfade (video)
                                     and acrossfade (audio) between every pair.
        - 2+ clips, transition = 0:  hard-cut concat demuxer (stream copy).

    The transition duration is controlled by VIDEO_TRANSITION_DURATION in .env.
    The transition type is supplied by the caller (from VariationContext).

    Args:
        clip_paths:      Ordered list of MP4 scene clips.
        output_path:     Destination path for the final MP4.
        transition_type: FFmpeg xfade transition name (e.g. "fade", "wipe",
                         "slide", "zoom", "dissolve"). Defaults to "fade".

    Returns:
        The resolved path to the final MP4.

    Raises:
        ValueError:       If no clips provided, or transition >= any clip duration.
        EnvironmentError: If FFmpeg is not installed.
        RuntimeError:     If FFmpeg or ffprobe exits with a non-zero code.
    """
    if not clip_paths:
        raise ValueError("At least one clip is required.")

    if not _ffmpeg_available():
        raise EnvironmentError(
            "FFmpeg is not installed or not on PATH. "
            "Install it with: brew install ffmpeg  (macOS) "
            "or: sudo apt install ffmpeg  (Ubuntu/Debian)"
        )

    output_path = output_path.with_suffix(".mp4")
    transition = settings.VIDEO_TRANSITION_DURATION

    # ── Single clip ──────────────────────────────────────────────────────────
    if len(clip_paths) == 1:
        import shutil
        shutil.copy2(clip_paths[0], output_path)
        logger.info("Single clip — copied directly → %s", output_path.name)
        return output_path.resolve()

    # ── No transition requested ───────────────────────────────────────────────
    if transition <= 0.0:
        logger.info(
            "VIDEO_TRANSITION_DURATION=0 — using hard-cut concat for %d clips",
            len(clip_paths),
        )
        return _hard_cut_concat(clip_paths, output_path)

    # ── Crossfade transition ──────────────────────────────────────────────────
    logger.info(
        "Assembling %d clips with %.2fs %s transition → %s",
        len(clip_paths), transition, transition_type, output_path.name,
    )

    # Probe each clip's duration — required for accurate xfade offset calculation
    logger.info("Probing clip durations...")
    durations: list[float] = []
    for clip in clip_paths:
        d = _get_clip_duration(clip)
        logger.debug("  %s → %.3fs", clip.name, d)
        durations.append(d)

    # Build the filter_complex string with the chosen transition type
    filter_graph = _build_xfade_filter(durations, transition, transition_type=transition_type)
    logger.debug("filter_complex:\n%s", filter_graph)

    # Build the FFmpeg command:
    # - One -i per clip
    # - filter_complex applies xfade + acrossfade chain
    # - Map [vout] and [aout] to output streams
    # - Re-encode with same settings as create_scene_clip()
    cmd = ["ffmpeg", "-y"]
    for clip in clip_paths:
        cmd += ["-i", str(clip)]

    cmd += [
        "-filter_complex", filter_graph,
        "-map", "[vout]",
        "-map", "[aout]",
        "-c:v", "libx264",
        "-preset", "fast",
        "-crf", "18",
        "-c:a", "aac",
        "-b:a", "192k",
        "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        str(output_path),
    ]

    _run_ffmpeg(cmd, label="xfade_concat")

    if not output_path.exists():
        raise RuntimeError("xfade concat produced no output file.")

    logger.info(
        "Final video with transitions ready (%d bytes).", output_path.stat().st_size
    )
    return output_path
