"""
Unit tests for app/services/script/script_service.py

Tests:
  - _parse_llm_response: valid JSON array
  - _parse_llm_response: JSON wrapped in markdown fences
  - _parse_llm_response: JSON object with "scenes" envelope
  - _parse_llm_response: invalid JSON raises ValueError
  - _parse_llm_response: wrong scene count raises ValueError
  - _build_scenes: empty text raises ValueError
  - _build_scenes: empty visual_prompt raises ValueError
  - _estimate_duration: clamped to 3–6 s
  - generate_script (mock provider): returns correct scene count
  - generate_script: empty topic raises ValueError
  - generate_script: scene_count < 1 raises ValueError
"""

import pytest

from app.services.script.script_service import (
    Scene,
    _build_scenes,
    _estimate_duration,
    _parse_llm_response,
    generate_script,
)


# ---------------------------------------------------------------------------
# _estimate_duration
# ---------------------------------------------------------------------------

def test_estimate_duration_short_text():
    """Very short text is clamped to minimum 3.0 s."""
    assert _estimate_duration("Hi") == 3.0


def test_estimate_duration_long_text():
    """Very long text is clamped to maximum 6.0 s."""
    long = " ".join(["word"] * 100)
    assert _estimate_duration(long) == 6.0


def test_estimate_duration_mid_range():
    """~20 words at 2.5 wps ≈ 8 s → clamped to 6.0."""
    text = " ".join(["word"] * 20)  # 20 / 2.5 = 8.0 → clamped to 6.0
    assert _estimate_duration(text) == 6.0


def test_estimate_duration_typical():
    """~10 words at 2.5 wps = 4.0 s — within range."""
    text = " ".join(["word"] * 10)  # 10 / 2.5 = 4.0
    assert _estimate_duration(text) == 4.0


# ---------------------------------------------------------------------------
# _build_scenes
# ---------------------------------------------------------------------------

def test_build_scenes_valid():
    raw = [
        {"text": "Hello world narration.", "visual_prompt": "A sunny day"},
        {"text": "Second scene text here.", "visual_prompt": "A rainy night"},
    ]
    scenes = _build_scenes(raw, topic="test")
    assert len(scenes) == 2
    assert scenes[0].index == 0
    assert scenes[0].text == "Hello world narration."
    assert scenes[0].visual_prompt == "A sunny day"
    assert scenes[1].index == 1


def test_build_scenes_empty_text_raises():
    raw = [{"text": "", "visual_prompt": "Something"}]
    with pytest.raises(ValueError, match="empty 'text'"):
        _build_scenes(raw, topic="test")


def test_build_scenes_empty_visual_raises():
    raw = [{"text": "Some narration text here.", "visual_prompt": ""}]
    with pytest.raises(ValueError, match="empty 'visual_prompt'"):
        _build_scenes(raw, topic="test")


def test_build_scenes_missing_keys_treated_as_empty():
    """Missing keys default to empty string → raises ValueError."""
    raw = [{}]
    with pytest.raises(ValueError):
        _build_scenes(raw, topic="test")


# ---------------------------------------------------------------------------
# _parse_llm_response
# ---------------------------------------------------------------------------

_VALID_JSON = '[{"text": "Scene one narration text.", "visual_prompt": "A mountain"}]'


def test_parse_llm_response_bare_array():
    scenes = _parse_llm_response(_VALID_JSON, topic="test", scene_count=1)
    assert len(scenes) == 1
    assert scenes[0].text == "Scene one narration text."
    assert scenes[0].visual_prompt == "A mountain"


def test_parse_llm_response_markdown_fences():
    """LLM sometimes wraps JSON in ```json ... ``` fences."""
    fenced = "```json\n" + _VALID_JSON + "\n```"
    scenes = _parse_llm_response(fenced, topic="test", scene_count=1)
    assert len(scenes) == 1


def test_parse_llm_response_scenes_envelope():
    """LLM sometimes returns {"scenes": [...]}."""
    wrapped = '{"scenes": [{"text": "Narration here.", "visual_prompt": "Sky"}]}'
    scenes = _parse_llm_response(wrapped, topic="test", scene_count=1)
    assert len(scenes) == 1
    assert scenes[0].text == "Narration here."


def test_parse_llm_response_script_envelope():
    """LLM sometimes returns {"script": [...]}."""
    wrapped = '{"script": [{"text": "Script text.", "visual_prompt": "Forest"}]}'
    scenes = _parse_llm_response(wrapped, topic="test", scene_count=1)
    assert len(scenes) == 1


def test_parse_llm_response_invalid_json_raises():
    with pytest.raises(ValueError, match="not valid JSON"):
        _parse_llm_response("not json at all", topic="test", scene_count=1)


def test_parse_llm_response_wrong_count_raises():
    """Two scenes returned when one expected → ValueError."""
    two_scenes = '[{"text": "A.", "visual_prompt": "X"}, {"text": "B.", "visual_prompt": "Y"}]'
    with pytest.raises(ValueError, match="Expected 1 scenes, LLM returned 2"):
        _parse_llm_response(two_scenes, topic="test", scene_count=1)


def test_parse_llm_response_unknown_object_key_raises():
    """JSON object with no recognised array key → ValueError."""
    with pytest.raises(ValueError, match="no recognised array key"):
        _parse_llm_response('{"unknown_key": []}', topic="test", scene_count=0)


def test_parse_llm_response_not_array_raises():
    """JSON scalar → ValueError."""
    with pytest.raises(ValueError, match="Expected a JSON array"):
        _parse_llm_response('"just a string"', topic="test", scene_count=1)


# ---------------------------------------------------------------------------
# generate_script (mock provider — no external calls)
# ---------------------------------------------------------------------------

def test_generate_script_mock_returns_correct_count():
    scenes = generate_script(topic="motivation", scene_count=3)
    assert len(scenes) == 3
    for i, s in enumerate(scenes):
        assert s.index == i
        assert s.text
        assert s.visual_prompt
        assert 3.0 <= s.duration <= 6.0


def test_generate_script_mock_default_count(monkeypatch):
    """Uses settings.SCRIPT_SCENES_COUNT when scene_count is None."""
    from app.core import config
    monkeypatch.setattr(config.settings, "SCRIPT_SCENES_COUNT", 2)
    scenes = generate_script(topic="technology")
    assert len(scenes) == 2


def test_generate_script_empty_topic_raises():
    with pytest.raises(ValueError, match="must not be empty"):
        generate_script(topic="   ")


def test_generate_script_zero_count_raises():
    with pytest.raises(ValueError, match="scene_count must be at least 1"):
        generate_script(topic="test", scene_count=0)


def test_generate_script_single_scene():
    scenes = generate_script(topic="health", scene_count=1)
    assert len(scenes) == 1
    assert scenes[0].index == 0


def test_generate_script_high_count():
    """scene_count=10 cycles the template — should not raise."""
    scenes = generate_script(topic="random topic", scene_count=10)
    assert len(scenes) == 10
    assert all(s.index == i for i, s in enumerate(scenes))
