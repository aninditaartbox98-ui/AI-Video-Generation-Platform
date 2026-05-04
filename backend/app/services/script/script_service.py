"""
Script Generator Service — converts a topic into a structured list of scenes.

Each scene contains:
  - text:           narration text for TTS
  - duration:       estimated spoken duration in seconds (3–6 s)
  - visual_prompt:  short description of what should be shown (for image gen)

Public interface (unchanged since step 1):
    generate_script(topic: str, scene_count: int | None) -> list[Scene]

Generation strategy (controlled by SCRIPT_LLM_PROVIDER in .env):
    "mock"      — deterministic template-based generator (dev/test only, no API key)
    "openai"    — OpenAI Chat Completions API (requires openai package + key)
    "anthropic" — Anthropic Messages API     (requires anthropic package + key)

Retry policy (production providers only):
    LLM calls are retried up to RETRY_MAX_ATTEMPTS times with RETRY_DELAY_SECONDS
    between attempts.  If all attempts fail the exception propagates — there is
    NO silent fallback to mock data in production mode.
"""

import json
import logging
from dataclasses import dataclass

from app.core.config import settings
from app.utils.retry import with_retry

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_WORDS_PER_SECOND = 2.5          # comfortable narration pace
_MIN_DURATION     = 3.0          # seconds
_MAX_DURATION     = 6.0          # seconds


# ---------------------------------------------------------------------------
# Scene dataclass  (public — imported by orchestrator)
# ---------------------------------------------------------------------------

@dataclass
class Scene:
    """A single scene in the generated script."""
    index:         int    # 0-based scene number
    text:          str    # narration text
    duration:      float  # estimated spoken duration in seconds
    visual_prompt: str    # description for image generation


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

def _estimate_duration(text: str) -> float:
    """Estimate spoken duration from word count, clamped to 3–6 s."""
    raw = len(text.split()) / _WORDS_PER_SECOND
    return round(max(_MIN_DURATION, min(_MAX_DURATION, raw)), 1)


def _build_scenes(raw: list[dict], topic: str) -> list[Scene]:
    """
    Convert a list of raw dicts (from JSON) into validated Scene objects.

    Each dict must have: text (str), visual_prompt (str).
    duration is recalculated from text length — we don't trust the LLM's number.

    Raises:
        ValueError: If any required field is missing or empty.
    """
    scenes = []
    for i, item in enumerate(raw):
        text   = str(item.get("text", "")).strip()
        visual = str(item.get("visual_prompt", "")).strip()

        if not text:
            raise ValueError(f"Scene {i} has empty 'text'.")
        if not visual:
            raise ValueError(f"Scene {i} has empty 'visual_prompt'.")

        scenes.append(Scene(
            index=i,
            text=text,
            duration=_estimate_duration(text),
            visual_prompt=visual,
        ))
    return scenes


# ---------------------------------------------------------------------------
# LLM prompt
# ---------------------------------------------------------------------------

def _build_prompt(topic: str, scene_count: int, style: str | None = None) -> str:
    style_instruction = ""
    if style:
        style_map = {
            "cinematic":    "Use dramatic, high-impact language with vivid imagery.",
            "storytelling": "Use narrative-driven, engaging language that flows like a story.",
            "educational":  "Use clear, structured, informative language with logical progression.",
            "motivational": "Use inspiring, energetic, uplifting language that motivates action.",
        }
        style_instruction = f"\nNarration style: {style_map.get(style, style)}."

    return f"""You are a professional video script writer.

Generate a {scene_count}-scene narration script about the topic: "{topic}".{style_instruction}

Rules:
- Each scene must have exactly 20–35 words of narration text (spoken aloud).
- Each scene must have a vivid, specific visual_prompt describing what is shown on screen.
- The scenes must flow naturally as a cohesive narrative.
- Return ONLY a valid JSON array. No markdown, no explanation, no extra text.

Required JSON format:
[
  {{
    "text": "Narration text for this scene, spoken aloud by the narrator.",
    "visual_prompt": "A detailed visual description of what appears on screen."
  }}
]

Return exactly {scene_count} scene objects in the array."""


# ---------------------------------------------------------------------------
# Provider: OpenAI
# ---------------------------------------------------------------------------

def _call_openai(topic: str, scene_count: int, style: str | None = None) -> list[Scene]:
    """
    Call the OpenAI Chat Completions API and parse the response.

    Raises:
        EnvironmentError: If the openai package is not installed.
        RuntimeError:     On API error or unparseable response.
    """
    try:
        import openai  # lazy import — optional dependency
    except ImportError:
        raise EnvironmentError(
            "openai package is required for SCRIPT_LLM_PROVIDER=openai. "
            "Install it with: pip install openai==1.30.1"
        )

    if not settings.SCRIPT_LLM_API_KEY:
        raise EnvironmentError(
            "SCRIPT_LLM_API_KEY is not set. "
            "Set it to your OpenAI API key when using SCRIPT_LLM_PROVIDER=openai."
        )

    client = openai.OpenAI(api_key=settings.SCRIPT_LLM_API_KEY)
    prompt = _build_prompt(topic, scene_count, style=style)

    logger.info(
        "Calling OpenAI model=%r for topic=%r, scenes=%d, style=%r",
        settings.SCRIPT_LLM_MODEL, topic, scene_count, style,
    )

    try:
        response = client.chat.completions.create(
            model=settings.SCRIPT_LLM_MODEL,
            messages=[
                {
                    "role": "system",
                    "content": "You are a professional video script writer. Always respond with valid JSON only.",
                },
                {"role": "user", "content": prompt},
            ],
            max_tokens=settings.SCRIPT_LLM_MAX_TOKENS,
            temperature=settings.SCRIPT_LLM_TEMPERATURE,
            response_format={"type": "json_object"} if "gpt-4" in settings.SCRIPT_LLM_MODEL else None,
        )
    except Exception as exc:
        raise RuntimeError(f"OpenAI API call failed: {exc}") from exc

    raw_text = response.choices[0].message.content or ""
    logger.info(
        "OpenAI response received: %d chars, finish_reason=%r",
        len(raw_text), response.choices[0].finish_reason,
    )
    return _parse_llm_response(raw_text, topic, scene_count)


# ---------------------------------------------------------------------------
# Provider: Anthropic
# ---------------------------------------------------------------------------

def _call_anthropic(topic: str, scene_count: int, style: str | None = None) -> list[Scene]:
    """
    Call the Anthropic Messages API and parse the response.

    Raises:
        EnvironmentError: If the anthropic package is not installed.
        RuntimeError:     On API error or unparseable response.
    """
    try:
        import anthropic  # lazy import — optional dependency
    except ImportError:
        raise EnvironmentError(
            "anthropic package is required for SCRIPT_LLM_PROVIDER=anthropic. "
            "Install it with: pip install anthropic==0.28.0"
        )

    if not settings.SCRIPT_LLM_API_KEY:
        raise EnvironmentError(
            "SCRIPT_LLM_API_KEY is not set. "
            "Set it to your Anthropic API key when using SCRIPT_LLM_PROVIDER=anthropic."
        )

    client = anthropic.Anthropic(api_key=settings.SCRIPT_LLM_API_KEY)
    prompt = _build_prompt(topic, scene_count, style=style)

    logger.info(
        "Calling Anthropic model=%r for topic=%r, scenes=%d, style=%r",
        settings.SCRIPT_LLM_MODEL, topic, scene_count, style,
    )

    try:
        message = client.messages.create(
            model=settings.SCRIPT_LLM_MODEL,
            max_tokens=settings.SCRIPT_LLM_MAX_TOKENS,
            messages=[{"role": "user", "content": prompt}],
        )
    except Exception as exc:
        raise RuntimeError(f"Anthropic API call failed: {exc}") from exc

    raw_text = message.content[0].text if message.content else ""
    logger.info(
        "Anthropic response received: %d chars, stop_reason=%r",
        len(raw_text), message.stop_reason,
    )
    return _parse_llm_response(raw_text, topic, scene_count)


# ---------------------------------------------------------------------------
# Response parser + validator
# ---------------------------------------------------------------------------

def _parse_llm_response(raw_text: str, topic: str, scene_count: int) -> list[Scene]:
    """
    Parse and validate the raw LLM text response into a list of Scenes.

    Handles two common LLM output shapes:
      - A bare JSON array:  [ {...}, {...} ]
      - A JSON object with a "scenes" key:  { "scenes": [ {...} ] }

    Raises:
        ValueError: If JSON is invalid, scene count is wrong, or fields are missing.
    """
    raw_text = raw_text.strip()

    # Strip markdown code fences if the LLM wrapped the JSON
    if raw_text.startswith("```"):
        lines = raw_text.splitlines()
        raw_text = "\n".join(
            line for line in lines
            if not line.startswith("```")
        ).strip()

    try:
        parsed = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"LLM response is not valid JSON: {exc}\nRaw: {raw_text[:200]}") from exc

    # Unwrap { "scenes": [...] } envelope if present
    if isinstance(parsed, dict):
        for key in ("scenes", "script", "data", "result"):
            if key in parsed and isinstance(parsed[key], list):
                parsed = parsed[key]
                break
        else:
            raise ValueError(
                f"LLM returned a JSON object but no recognised array key found. "
                f"Keys: {list(parsed.keys())}"
            )

    if not isinstance(parsed, list):
        raise ValueError(f"Expected a JSON array, got {type(parsed).__name__}.")

    if len(parsed) != scene_count:
        raise ValueError(
            f"Expected {scene_count} scenes, LLM returned {len(parsed)}."
        )

    scenes = _build_scenes(parsed, topic)
    logger.info(
        "LLM script parsed: %d scenes, first=%r",
        len(scenes), scenes[0].text[:50] if scenes else "",
    )
    return scenes


# ---------------------------------------------------------------------------
# Mock generator  (kept as fallback — unchanged from step 1)
# ---------------------------------------------------------------------------

_TOPIC_TEMPLATES: dict[str, list[tuple[str, str]]] = {
    "motivation": [
        (
            "Every great journey begins with a single step. "
            "The courage to start is the most powerful force you possess.",
            "A lone figure standing at the base of a mountain at sunrise",
        ),
        (
            "Challenges are not obstacles — they are the curriculum. "
            "Each difficulty you face is shaping the person you are becoming.",
            "A winding road through a dense forest with light at the end",
        ),
        (
            "Progress, not perfection, is the goal. "
            "Small consistent actions compound into extraordinary results over time.",
            "A time-lapse of a seed growing into a tall tree",
        ),
        (
            "Surround yourself with people who believe in your vision "
            "even when you struggle to believe in it yourself.",
            "A group of people cheering each other on at a finish line",
        ),
        (
            "Your future self is watching every decision you make today. "
            "Make choices that you will be proud of.",
            "A person looking confidently into a bright horizon",
        ),
    ],
    "technology": [
        (
            "Technology is not just a tool — it is the language of the modern world. "
            "Those who speak it fluently shape the future.",
            "A glowing circuit board with data streams flowing across it",
        ),
        (
            "Artificial intelligence is transforming every industry. "
            "From healthcare to education, machines are augmenting human potential.",
            "A robot and a human shaking hands in a futuristic lab",
        ),
        (
            "The internet connected billions of minds. "
            "The next wave will connect billions of devices, creating a truly intelligent world.",
            "A globe covered in glowing network connections",
        ),
        (
            "Open source software has democratised innovation. "
            "Anyone with a laptop and curiosity can build the next breakthrough.",
            "A developer typing code with lines of green text on a dark screen",
        ),
        (
            "The most powerful technology is the kind you do not notice. "
            "It simply works, invisibly improving your life every day.",
            "A smart home with subtle glowing interfaces embedded in everyday objects",
        ),
    ],
    "health": [
        (
            "Your body is the only home you will ever truly own. "
            "Invest in it with the same care you give to everything else you value.",
            "A person stretching at sunrise on a peaceful beach",
        ),
        (
            "Sleep is not laziness — it is the foundation of every other healthy habit. "
            "Protect your rest as fiercely as you protect your time.",
            "A cosy bedroom with soft moonlight filtering through curtains",
        ),
        (
            "Movement is medicine. "
            "Even a twenty-minute walk can shift your mood, sharpen your focus, and extend your life.",
            "A person walking through a green park on a sunny day",
        ),
        (
            "What you eat is information for your cells. "
            "Choose foods that tell your body to thrive, not just survive.",
            "A colourful spread of fresh fruits and vegetables on a wooden table",
        ),
        (
            "Mental health is health. "
            "Tending to your mind with the same diligence as your body is not optional — it is essential.",
            "A person meditating peacefully in a quiet natural setting",
        ),
    ],
}

_DEFAULT_TEMPLATE: list[tuple[str, str]] = [
    (
        "Welcome. Today we explore the fascinating world of {topic}. "
        "Prepare to discover ideas that will change the way you think.",
        "An open book with light radiating from its pages",
    ),
    (
        "Understanding {topic} starts with asking the right questions. "
        "Curiosity is the engine of all meaningful learning.",
        "A magnifying glass hovering over a detailed map",
    ),
    (
        "The deeper you go into {topic}, the more connections you find "
        "to every other area of human knowledge.",
        "A web of interconnected glowing nodes representing ideas",
    ),
    (
        "Experts in {topic} share one trait: they never stop being students. "
        "Mastery is a direction, not a destination.",
        "A scholar surrounded by towering stacks of books",
    ),
    (
        "As we close, remember: every expert was once a beginner. "
        "Your journey into {topic} starts right now.",
        "A sunrise over a calm lake symbolising new beginnings",
    ),
]


def _mock_generate(topic: str, scene_count: int) -> list[Scene]:
    """
    DEV/TEST ONLY — deterministic template-based generator.

    Used when SCRIPT_LLM_PROVIDER=mock.  Never called automatically as a
    fallback when a production provider fails.
    """
    topic_lower = topic.lower()
    template = _DEFAULT_TEMPLATE
    for keyword, scenes in _TOPIC_TEMPLATES.items():
        if keyword in topic_lower:
            template = scenes
            break

    raw_scenes: list[tuple[str, str]] = []
    while len(raw_scenes) < scene_count:
        raw_scenes.extend(template)
    raw_scenes = raw_scenes[:scene_count]

    return [
        Scene(
            index=i,
            text=text.format(topic=topic),
            duration=_estimate_duration(text.format(topic=topic)),
            visual_prompt=visual,
        )
        for i, (text, visual) in enumerate(raw_scenes)
    ]


# ---------------------------------------------------------------------------
# LLM dispatcher
# ---------------------------------------------------------------------------

def _llm_generate(topic: str, scene_count: int, style: str | None = None) -> list[Scene]:
    """
    Dispatch to the configured LLM provider.

    Raises:
        RuntimeError: If the provider is unknown or the call fails.
    """
    provider = settings.SCRIPT_LLM_PROVIDER.lower()

    if provider == "openai":
        return _call_openai(topic, scene_count, style=style)
    elif provider == "anthropic":
        return _call_anthropic(topic, scene_count, style=style)
    else:
        raise RuntimeError(
            f"Unknown SCRIPT_LLM_PROVIDER={provider!r}. "
            "Valid values: 'mock', 'openai', 'anthropic'."
        )


# ---------------------------------------------------------------------------
# Public interface
# ---------------------------------------------------------------------------

def generate_script(topic: str, scene_count: int | None = None, style: str | None = None) -> list[Scene]:
    """
    Generate a structured script for *topic*.

    Behaviour by provider:
      - "mock":      returns template data immediately, no retry, no failure.
      - "openai" / "anthropic":
            retries up to RETRY_MAX_ATTEMPTS times.
            If all attempts fail, raises RuntimeError — NO fallback to mock.

    Args:
        topic:       The subject of the video (e.g. "motivation", "AI").
        scene_count: Number of scenes. Defaults to settings.SCRIPT_SCENES_COUNT.
        style:       Optional narration style hint (cinematic, storytelling, educational, motivational).

    Returns:
        A list of Scene objects, one per scene.

    Raises:
        ValueError:   If topic is empty or scene_count < 1.
        RuntimeError: If the LLM provider fails after all retry attempts.
    """
    topic = topic.strip()
    if not topic:
        raise ValueError("Topic must not be empty.")

    count = scene_count if scene_count is not None else settings.SCRIPT_SCENES_COUNT
    if count < 1:
        raise ValueError("scene_count must be at least 1.")

    provider = settings.SCRIPT_LLM_PROVIDER.lower()
    logger.info(
        "Generating script: topic=%r, scenes=%d, provider=%r, style=%r",
        topic, count, provider, style,
    )

    # Dev path — mock generator, no retry needed
    if provider == "mock":
        scenes = _mock_generate(topic, count)
        logger.info("Mock script ready: %d scenes", len(scenes))
        return scenes

    # Production path — retry, no silent fallback
    scenes = with_retry(
        fn=lambda: _llm_generate(topic, count, style=style),
        label=f"LLM script generation (provider={provider!r}, topic={topic!r})",
        max_attempts=settings.RETRY_MAX_ATTEMPTS,
        delay_seconds=settings.RETRY_DELAY_SECONDS,
    )
    logger.info("LLM script ready: %d scenes via provider=%r", len(scenes), provider)
    return scenes
