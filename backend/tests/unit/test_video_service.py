"""
Unit tests for app/services/video/video_service.py

Tests:
  - _build_xfade_filter: correct labels and offsets for 2 clips
  - _build_xfade_filter: correct labels and offsets for 3 clips
  - _build_xfade_filter: transition >= clip duration raises ValueError
  - _build_xfade_filter: transition == 0 edge case (not called in practice)
  - _build_xfade_filter: single clip list (not called — handled upstream)
  - offset formula correctness for varying durations
"""

import pytest

from app.services.video.video_service import _build_xfade_filter


# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------

def _parse_filter(graph: str) -> tuple[list[str], list[str]]:
    """Split filter_complex string into (video_parts, audio_parts)."""
    parts = [p.strip() for p in graph.split(";")]
    video = [p for p in parts if "xfade" in p]
    audio = [p for p in parts if "acrossfade" in p]
    return video, audio


# ---------------------------------------------------------------------------
# 2-clip tests
# ---------------------------------------------------------------------------

def test_two_clips_produces_one_transition():
    graph = _build_xfade_filter([5.0, 5.0], transition_duration=0.7)
    video, audio = _parse_filter(graph)
    assert len(video) == 1
    assert len(audio) == 1


def test_two_clips_input_labels():
    graph = _build_xfade_filter([5.0, 5.0], transition_duration=0.7)
    video, audio = _parse_filter(graph)
    # First (and only) transition uses raw stream labels
    assert video[0].startswith("[0:v][1:v]")
    assert audio[0].startswith("[0:a][1:a]")


def test_two_clips_output_labels_are_vout_aout():
    graph = _build_xfade_filter([5.0, 5.0], transition_duration=0.7)
    video, audio = _parse_filter(graph)
    assert "[vout]" in video[0]
    assert "[aout]" in audio[0]


def test_two_clips_offset_calculation():
    """offset = d0 - T = 5.0 - 0.7 = 4.3"""
    graph = _build_xfade_filter([5.0, 5.0], transition_duration=0.7)
    assert "offset=4.3" in graph


def test_two_clips_asymmetric_durations():
    """offset = d0 - T = 4.0 - 0.5 = 3.5"""
    graph = _build_xfade_filter([4.0, 6.0], transition_duration=0.5)
    assert "offset=3.5" in graph


# ---------------------------------------------------------------------------
# 3-clip tests
# ---------------------------------------------------------------------------

def test_three_clips_produces_two_transitions():
    graph = _build_xfade_filter([5.0, 5.0, 5.0], transition_duration=0.7)
    video, audio = _parse_filter(graph)
    assert len(video) == 2
    assert len(audio) == 2


def test_three_clips_intermediate_labels():
    graph = _build_xfade_filter([5.0, 5.0, 5.0], transition_duration=0.7)
    video, audio = _parse_filter(graph)
    # First transition: [0:v][1:v] → [v12]
    assert "[0:v][1:v]" in video[0]
    assert "[v12]" in video[0]
    # Second transition: [v12][2:v] → [vout]
    assert "[v12][2:v]" in video[1]
    assert "[vout]" in video[1]


def test_three_clips_offsets():
    """
    d = [5, 5, 5], T = 0.7
    offset[0] = 5.0 - 0.7 = 4.3
    offset[1] = 10.0 - 1.4 = 8.6
    """
    graph = _build_xfade_filter([5.0, 5.0, 5.0], transition_duration=0.7)
    assert "offset=4.3" in graph
    assert "offset=8.6" in graph


def test_three_clips_varying_durations():
    """
    d = [3, 4, 5], T = 0.5
    offset[0] = 3.0 - 0.5 = 2.5
    offset[1] = 7.0 - 1.0 = 6.0
    """
    graph = _build_xfade_filter([3.0, 4.0, 5.0], transition_duration=0.5)
    assert "offset=2.5" in graph
    assert "offset=6.0" in graph


# ---------------------------------------------------------------------------
# Error cases
# ---------------------------------------------------------------------------

def test_transition_equals_duration_raises():
    """transition_duration == clip duration → ValueError."""
    with pytest.raises(ValueError, match="must be shorter than clip"):
        _build_xfade_filter([1.0, 1.0], transition_duration=1.0)


def test_transition_exceeds_duration_raises():
    """transition_duration > clip duration → ValueError."""
    with pytest.raises(ValueError, match="must be shorter than clip"):
        _build_xfade_filter([2.0, 0.5], transition_duration=0.7)


def test_transition_exceeds_second_clip_raises():
    """Only the second clip is too short → ValueError names clip 1."""
    with pytest.raises(ValueError, match="clip 1"):
        _build_xfade_filter([5.0, 0.3], transition_duration=0.7)


# ---------------------------------------------------------------------------
# Filter content
# ---------------------------------------------------------------------------

def test_filter_uses_fade_transition():
    graph = _build_xfade_filter([5.0, 5.0], transition_duration=0.7)
    assert "xfade=transition=fade" in graph


def test_filter_uses_acrossfade():
    graph = _build_xfade_filter([5.0, 5.0], transition_duration=0.7)
    assert "acrossfade=d=" in graph


def test_transition_duration_in_filter():
    graph = _build_xfade_filter([5.0, 5.0], transition_duration=1.2)
    assert "duration=1.2" in graph
    assert "acrossfade=d=1.2" in graph
