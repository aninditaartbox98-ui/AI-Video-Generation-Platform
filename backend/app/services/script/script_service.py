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

Variation support:
    An optional VariationContext can be passed to inject hook style, tone,
    structure, and per-scene visual directives into the LLM prompt, ensuring
    every generated script is structurally and tonally unique.
"""

import json
import logging
import random
from dataclasses import dataclass
from typing import TYPE_CHECKING

from app.core.config import settings
from app.utils.retry import with_retry
from app.services.script.quality_validator import validate_script, validate_cinematic, log_script_quality

if TYPE_CHECKING:
    from app.services.variation.variation_engine import VariationContext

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
    # Scene design metadata — populated by LLM, empty string for mock/fallback
    scene_goal:    str = ""   # what this moment delivers narratively
    mood:          str = ""   # cinematic tone: dramatic, tense, calm, futuristic, etc.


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

        # scene_goal and mood are optional — graceful fallback to empty string
        scene_goal = str(item.get("scene_goal", "")).strip()
        mood       = str(item.get("mood", "")).strip()

        scenes.append(Scene(
            index=i,
            text=text,
            duration=_estimate_duration(text),
            visual_prompt=visual,
            scene_goal=scene_goal,
            mood=mood,
        ))
    return scenes


# ---------------------------------------------------------------------------
# LLM prompt
# ---------------------------------------------------------------------------

def _build_prompt(
    topic: str,
    scene_count: int,
    style: str | None = None,
    variation_context: "VariationContext | None" = None,
) -> str:
    """
    Build a high-quality cinematic LLM prompt.

    Always produces a cinematic, story-driven prompt regardless of whether
    a variation context is provided. The variation context adds per-scene
    visual directives and structural instructions on top of the base rules.
    """
    # Style instruction — maps style name to a concrete writing directive
    style_map = {
        "cinematic":    "Write with dramatic, high-impact language and vivid sensory imagery. Every line should feel like a film.",
        "storytelling": "Write as a narrative-driven documentary. Let the story breathe — build tension, then release it.",
        "educational":  "Write with clarity and precision, but never sacrifice emotion. Make every fact feel like a revelation.",
        "motivational": "Write with raw, human energy. Every word should feel earned, not performed.",
    }
    style_instruction = ""
    if style and style in style_map:
        style_instruction = f"\nWriting directive: {style_map[style]}"

    # Variation block — per-scene visual directives and structural rules
    variation_block = ""
    if variation_context is not None:
        from app.services.variation.variation_engine import build_script_variation_instructions
        variation_block = build_script_variation_instructions(variation_context)

    return f"""You are a world-class cinematic documentary scriptwriter. Your scripts have won awards. You write for the screen, not the page.

Write a {scene_count}-scene narration script about: "{topic}".{style_instruction}
{variation_block}
ABSOLUTE RULES — violating any of these means you must regenerate:

FORBIDDEN (never use these):
- "Welcome", "Today we", "In this video", "As we explore", "In conclusion", "As we close", "Let's dive in"
- Repeating the topic name across scenes — use metaphor, imagery, and story instead
- Generic filler phrases or robotic explanations
- Flat, list-style narration
- Identical or similar sentence structures between scenes
- Dramatic overkill — no overwrought language, no purple prose, no shouting in text

REQUIRED (every scene must have these):
- Scene 1: Open mid-action or mid-thought. No setup. No introduction. Drop the viewer into a moment of tension, wonder, or revelation. The topic should be felt, not named.
- Every scene: Cinematic, sensory language. Show what is happening — don't explain it. Use metaphor, contrast, and human perspective.
- Every scene: A distinct emotional register (tense, awe-inspiring, melancholic, urgent, quiet, electric — never the same twice).
- Every scene: 20–35 words of narration, spoken aloud. Concise. Every word earns its place.
- Every scene: A unique, ultra-detailed visual_prompt with camera angle, lighting, environment, mood, and style. No two prompts should share the same setting or visual approach.
- The scenes must form a cohesive arc — not a list of facts, but a journey with momentum and smooth progression. No abrupt jumps between scenes.

TONE CALIBRATION:
- Cinematic and emotional, but controlled — intelligent restraint, not dramatic overkill
- Natural and human — write the way a thoughtful person speaks, not the way a robot performs
- Make the viewer feel something real: curiosity, awe, tension, recognition, wonder
- Documentary voice: calm, confident, slightly emotional — never breathless or overwrought

VISUAL PROMPT STANDARD (each must meet this bar):
"cinematic [camera angle] of [specific environment], [lighting], [mood detail], [art style], [quality tokens]"
Example: "cinematic aerial shot of a rain-soaked Tokyo intersection at 3am, neon reflections bleeding across wet asphalt, volumetric fog, hyperrealistic, 8k, anamorphic lens"

Return ONLY a valid JSON array. No markdown, no explanation, no preamble.

[
  {{
    "text": "Narration spoken aloud — cinematic, human, emotionally resonant.",
    "visual_prompt": "Ultra-detailed cinematic image description with camera, lighting, environment, mood, style.",
    "scene_goal": "One sentence: what this moment delivers narratively or emotionally.",
    "mood": "One word or short phrase: dramatic / tense / calm / futuristic / melancholic / electric / awe-inspiring / urgent"
  }}
]

SCENE DESIGN RULES:
- Every scene_goal must be distinct — no two scenes deliver the same narrative purpose
- Every mood must be different from the previous scene — vary the emotional register
- No two scenes can share the same mood value
- scene_goal must describe what the viewer FEELS or UNDERSTANDS, not just what happens

Return exactly {scene_count} objects. If any rule is broken, regenerate before returning."""


# ---------------------------------------------------------------------------
# Provider: OpenAI
# ---------------------------------------------------------------------------

def _call_openai(
    topic: str,
    scene_count: int,
    style: str | None = None,
    variation_context: "VariationContext | None" = None,
) -> list[Scene]:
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
    prompt = _build_prompt(topic, scene_count, style=style, variation_context=variation_context)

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
                    "content": (
                        "You are a world-class cinematic documentary scriptwriter. "
                        "You write for the screen — immersive, emotional, non-generic. "
                        "Your tone is intelligent and controlled: cinematic but never overwrought, "
                        "emotional but never robotic, human but never casual. "
                        "You never use introductions, conclusions, or filler phrases. "
                        "You make the viewer feel something real with every line. "
                        "You always respond with valid JSON only, no markdown, no explanation."
                    ),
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

def _call_anthropic(
    topic: str,
    scene_count: int,
    style: str | None = None,
    variation_context: "VariationContext | None" = None,
) -> list[Scene]:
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
    prompt = _build_prompt(topic, scene_count, style=style, variation_context=variation_context)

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
            "A lone figure standing at the base of a mountain at sunrise, dramatic lighting",
        ),
        (
            "Challenges are not obstacles — they are the curriculum. "
            "Each difficulty you face is shaping the person you are becoming.",
            "A winding road through a dense forest with light breaking through the canopy",
        ),
        (
            "Progress, not perfection, is the goal. "
            "Small consistent actions compound into extraordinary results over time.",
            "A time-lapse of a seed growing into a tall tree in a sunlit field",
        ),
        (
            "Surround yourself with people who believe in your vision "
            "even when you struggle to believe in it yourself.",
            "A group of people cheering each other on at a finish line, golden hour",
        ),
        (
            "Your future self is watching every decision you make today. "
            "Make choices that you will be proud of.",
            "A person looking confidently into a bright horizon from a cliff edge",
        ),
        (
            "Failure is not the opposite of success — it is part of the path. "
            "Every setback carries a lesson you cannot learn any other way.",
            "A phoenix rising from embers against a dark dramatic sky",
        ),
        (
            "The gap between who you are and who you want to be "
            "is closed one disciplined day at a time.",
            "An athlete training alone in an empty stadium at dawn, fog rolling in",
        ),
        (
            "Comfort zones are beautiful places, but nothing ever grows there. "
            "Step into the unknown and discover what you are truly capable of.",
            "A person stepping off a ledge into a vast open sky, arms outstretched",
        ),
    ],
    "technology": [
        (
            "Technology is not just a tool — it is the language of the modern world. "
            "Those who speak it fluently shape the future.",
            "A glowing circuit board with data streams flowing across it in blue light",
        ),
        (
            "Artificial intelligence is transforming every industry. "
            "From healthcare to education, machines are augmenting human potential.",
            "A robot and a human shaking hands in a sleek futuristic laboratory",
        ),
        (
            "The internet connected billions of minds. "
            "The next wave will connect billions of devices, creating a truly intelligent world.",
            "A globe covered in glowing network connections seen from orbit at night",
        ),
        (
            "Open source software has democratised innovation. "
            "Anyone with a laptop and curiosity can build the next breakthrough.",
            "A developer typing code with lines of green text on a dark screen, close-up",
        ),
        (
            "The most powerful technology is the kind you do not notice. "
            "It simply works, invisibly improving your life every day.",
            "A smart home with subtle glowing interfaces embedded in everyday objects",
        ),
        (
            "Quantum computing will solve problems that would take classical computers "
            "longer than the age of the universe to crack.",
            "Abstract visualization of quantum states as glowing orbs in a dark void",
        ),
        (
            "Every smartphone in your pocket contains more computing power "
            "than the systems that sent humans to the moon.",
            "A hand holding a glowing smartphone against a starry night sky",
        ),
        (
            "The boundary between the physical and digital worlds is dissolving. "
            "Augmented reality is rewriting how we experience everything around us.",
            "A person wearing AR glasses seeing digital overlays on a city street",
        ),
    ],
    "health": [
        (
            "Your body is the only home you will ever truly own. "
            "Invest in it with the same care you give to everything else you value.",
            "A person stretching at sunrise on a peaceful beach, golden light",
        ),
        (
            "Sleep is not laziness — it is the foundation of every other healthy habit. "
            "Protect your rest as fiercely as you protect your time.",
            "A cosy bedroom with soft moonlight filtering through curtains, peaceful",
        ),
        (
            "Movement is medicine. "
            "Even a twenty-minute walk can shift your mood, sharpen your focus, and extend your life.",
            "A person walking through a green park on a sunny day, wide shot",
        ),
        (
            "What you eat is information for your cells. "
            "Choose foods that tell your body to thrive, not just survive.",
            "A colourful spread of fresh fruits and vegetables on a wooden table, overhead shot",
        ),
        (
            "Mental health is health. "
            "Tending to your mind with the same diligence as your body is not optional — it is essential.",
            "A person meditating peacefully in a quiet natural setting, soft morning light",
        ),
        (
            "Hydration is the simplest performance enhancer available to every human being. "
            "Water is the foundation of every biological process in your body.",
            "Crystal clear water being poured into a glass, macro close-up, backlit",
        ),
        (
            "Chronic stress is a silent killer. "
            "Learning to manage your nervous system is one of the most powerful skills you can develop.",
            "A person breathing deeply in a forest, sunlight filtering through tall trees",
        ),
        (
            "Community and connection are as vital to health as diet and exercise. "
            "Loneliness is a public health crisis hiding in plain sight.",
            "A group of friends laughing together around a table outdoors at sunset",
        ),
    ],
    "finance": [
        (
            "Wealth is not about how much you earn — it is about how much you keep "
            "and how hard your money works while you sleep.",
            "A city skyline at night with financial data streams overlaid, cinematic",
        ),
        (
            "Compound interest is the eighth wonder of the world. "
            "Those who understand it earn it; those who do not pay it.",
            "A graph showing exponential growth rising dramatically, clean minimal design",
        ),
        (
            "Financial freedom is not a destination — it is a daily practice "
            "of intentional decisions about where your energy and money flow.",
            "A person reviewing financial charts on a laptop in a bright modern office",
        ),
        (
            "Diversification is the only free lunch in investing. "
            "Spreading risk across assets protects you from the unpredictable.",
            "A mosaic of different investment types — stocks, real estate, gold, bonds",
        ),
        (
            "The greatest financial risk is not investing at all. "
            "Inflation silently erodes the value of money sitting idle.",
            "Time-lapse of a city growing and changing over decades, aerial view",
        ),
    ],
    "science": [
        (
            "Science is humanity's most powerful tool for understanding reality. "
            "Every discovery opens ten new questions worth asking.",
            "A scientist looking through a microscope in a bright laboratory, close-up",
        ),
        (
            "The universe is under no obligation to make sense to you. "
            "That is precisely what makes exploring it so extraordinary.",
            "The Milky Way stretching across a dark desert sky, wide angle, stunning",
        ),
        (
            "DNA is a four-letter code that contains the instructions "
            "for building every living thing that has ever existed on Earth.",
            "A glowing double helix rotating in a dark space, ultra detailed",
        ),
        (
            "Climate change is not a future problem — it is a present reality "
            "reshaping ecosystems, economies, and human lives right now.",
            "Aerial view of a glacier retreating, dramatic before-and-after landscape",
        ),
        (
            "The human brain contains roughly 86 billion neurons, "
            "each forming thousands of connections — a universe inside your skull.",
            "Abstract visualization of neural networks firing, bioluminescent blue",
        ),
    ],
    "creativity": [
        (
            "Creativity is not a talent reserved for artists. "
            "It is a muscle that grows stronger every time you choose to use it.",
            "A painter's hands covered in vibrant colours working on a large canvas",
        ),
        (
            "The blank page is not your enemy — it is an invitation. "
            "Every masterpiece began as nothing more than a single mark.",
            "A blank white canvas in a sunlit studio, brushes and paint nearby",
        ),
        (
            "Constraints breed creativity. "
            "Some of the most innovative solutions in history emerged from severe limitations.",
            "A sculptor carving intricate detail from a rough block of marble",
        ),
        (
            "Inspiration is everywhere, but only for those who have trained themselves to see it. "
            "Curiosity is the creative person's most essential tool.",
            "A person sketching in a notebook at a cafe, city life blurring behind them",
        ),
        (
            "The creative process is messy, nonlinear, and deeply personal. "
            "Trust it even when — especially when — it makes no sense.",
            "A chaotic artist's studio filled with sketches, models, and half-finished work",
        ),
    ],
}

_DEFAULT_TEMPLATE: list[tuple[str, str]] = [
    (
        "Something shifts the moment you stop asking what it is "
        "and start asking what it does to the people who encounter it.",
        "Extreme close-up of a human eye reflecting a glowing screen, cinematic, dramatic shadows, 8k",
    ),
    (
        "The ones who changed everything didn't have more resources. "
        "They had a different relationship with uncertainty.",
        "A lone figure silhouetted against a vast stormy horizon, wide cinematic shot, golden hour light",
    ),
    (
        "Every system that looks permanent was once considered impossible. "
        "The gap between those two states is shorter than anyone admits.",
        "Aerial view of a city grid at night, lights forming patterns, volumetric fog, hyperrealistic",
    ),
    (
        "The most dangerous ideas are the ones that feel obvious in hindsight. "
        "Nobody sees them coming until they've already changed everything.",
        "A hand reaching toward a glowing orb in darkness, macro lens, soft diffused light, concept art",
    ),
    (
        "There is a moment before the breakthrough when everything looks like failure. "
        "Most people stop there. A few don't.",
        "An athlete collapsed on a track at dawn, fog rolling in, low angle shot, dramatic lighting",
    ),
    (
        "The question was never whether it was possible. "
        "It was always whether anyone cared enough to find out.",
        "A researcher staring at equations on a glass wall, night, neon glow, cinematic photography",
    ),
    (
        "What looks like chaos from the outside is often the last stage "
        "before something extraordinary becomes inevitable.",
        "Time-lapse of storm clouds forming over a mountain range, wide angle, high dynamic range",
    ),
    (
        "The future doesn't arrive all at once. "
        "It seeps in through the edges, quietly, until one day it's all you can see.",
        "A futuristic cityscape emerging from morning mist, aerial view, golden hour, ultra detailed",
    ),
]


def _mock_generate(topic: str, scene_count: int) -> list[Scene]:
    """
    DEV/TEST ONLY — template-based generator with randomised tone and structure.

    Used when SCRIPT_LLM_PROVIDER=mock.  Never called automatically as a
    fallback when a production provider fails.

    Improvements over original:
      - 6 topic categories (was 3) with 8 entries each (was 5)
      - 8-entry default template (was 5)
      - Shuffled order per run for variety
      - Unique cinematic suffixes per scene (no two scenes share setting+time)
      - Intra-job duplicate text prevention via used_texts set
    """
    import time as _time
    rng = random.Random(int(_time.time_ns()))

    topic_lower = topic.lower()
    template = _DEFAULT_TEMPLATE
    for keyword, scenes in _TOPIC_TEMPLATES.items():
        if keyword in topic_lower:
            template = scenes
            break

    # Shuffle template order for variety across runs
    shuffled = list(template)
    rng.shuffle(shuffled)

    # Build raw scenes, ensuring no duplicate text within this job
    used_texts: set[str] = set()
    raw_scenes: list[tuple[str, str]] = []

    # First pass: use shuffled template
    for item in shuffled:
        text = item[0].format(topic=topic)
        if text not in used_texts:
            used_texts.add(text)
            raw_scenes.append(item)
        if len(raw_scenes) >= scene_count:
            break

    # If we need more scenes, cycle through again with different shuffle
    if len(raw_scenes) < scene_count:
        extra = list(template)
        rng.shuffle(extra)
        for item in extra:
            text = item[0].format(topic=topic)
            if text not in used_texts:
                used_texts.add(text)
                raw_scenes.append(item)
            if len(raw_scenes) >= scene_count:
                break

    # If we still need more scenes, allow repeating with varied suffixes
    # (last resort — only happens when scene_count > total unique templates)
    if len(raw_scenes) < scene_count:
        all_templates = list(template) + list(_DEFAULT_TEMPLATE)
        rng.shuffle(all_templates)
        for item in all_templates:
            text = item[0].format(topic=topic)
            raw_scenes.append(item)  # allow repeat text, suffix will differ
            if len(raw_scenes) >= scene_count:
                break

    raw_scenes = raw_scenes[:scene_count]

    # Rich cinematic suffix pools — more variety than before
    _settings_pool = [
        "futuristic city", "lush forest", "open ocean", "mountain peak",
        "urban street", "desert dunes", "ancient ruins", "arctic tundra",
        "tropical jungle", "underground cave", "rooftop terrace", "misty valley",
    ]
    _times_pool = [
        "at sunrise", "at night", "at golden hour", "at dusk",
        "in bright daylight", "at blue hour", "under a full moon", "at dawn",
    ]
    _angles_pool = [
        "wide cinematic shot", "close-up", "aerial view", "low angle shot",
        "tracking shot", "dutch angle", "over-the-shoulder", "extreme close-up",
    ]
    _lighting_pool = [
        "dramatic lighting", "soft diffused light", "neon glow",
        "backlit silhouette", "golden hour light", "high contrast shadows",
        "studio lighting", "natural daylight", "moonlit atmosphere",
    ]
    _art_pool = [
        "photorealistic", "cinematic photography", "concept art",
        "hyperrealistic", "digital art", "film grain aesthetic",
    ]

    used_combos: set[tuple[str, str]] = set()

    def _unique_suffix() -> str:
        for _ in range(30):
            s = rng.choice(_settings_pool)
            t = rng.choice(_times_pool)
            if (s, t) not in used_combos:
                used_combos.add((s, t))
                angle = rng.choice(_angles_pool)
                light = rng.choice(_lighting_pool)
                art = rng.choice(_art_pool)
                return f"{angle} of {s} {t}, {light}, {art}"
        # Fallback: just vary the angle
        return f"{rng.choice(_angles_pool)}, cinematic photography"

    # Mood pool — one per scene, no repeats within a job
    _moods_pool = [
        "dramatic", "tense", "calm", "futuristic", "melancholic",
        "electric", "awe-inspiring", "urgent", "mysterious", "hopeful",
        "haunting", "triumphant",
    ]
    shuffled_moods = list(_moods_pool)
    rng.shuffle(shuffled_moods)

    # Scene goal pool — distinct narrative purpose per scene
    _goals_pool = [
        "Establish the emotional stakes and hook the viewer",
        "Reveal the hidden tension beneath the surface",
        "Shift perspective — show the human cost or consequence",
        "Build curiosity by withholding the full picture",
        "Deliver the central insight through imagery, not explanation",
        "Create a moment of stillness before the next revelation",
        "Raise the stakes — something is about to change",
        "Land the emotional payoff the story has been building toward",
        "Introduce doubt or contradiction to deepen the narrative",
        "Show the scale or scope of what is at stake",
        "Ground the abstract in a single, specific human moment",
        "Leave the viewer with a question they cannot stop thinking about",
    ]
    shuffled_goals = list(_goals_pool)
    rng.shuffle(shuffled_goals)

    return [
        Scene(
            index=i,
            text=text.format(topic=topic),
            duration=_estimate_duration(text.format(topic=topic)),
            visual_prompt=f"{visual}, {_unique_suffix()}",
            scene_goal=shuffled_goals[i % len(shuffled_goals)],
            mood=shuffled_moods[i % len(shuffled_moods)],
        )
        for i, (text, visual) in enumerate(raw_scenes)
    ]


# ---------------------------------------------------------------------------
# LLM dispatcher
# ---------------------------------------------------------------------------

def _llm_generate(
    topic: str,
    scene_count: int,
    style: str | None = None,
    variation_context: "VariationContext | None" = None,
) -> list[Scene]:
    """
    Dispatch to the configured LLM provider.

    Raises:
        RuntimeError: If the provider is unknown or the call fails.
    """
    provider = settings.SCRIPT_LLM_PROVIDER.lower()

    if provider == "openai":
        return _call_openai(topic, scene_count, style=style, variation_context=variation_context)
    elif provider == "anthropic":
        return _call_anthropic(topic, scene_count, style=style, variation_context=variation_context)
    else:
        raise RuntimeError(
            f"Unknown SCRIPT_LLM_PROVIDER={provider!r}. "
            "Valid values: 'mock', 'openai', 'anthropic'."
        )


# ---------------------------------------------------------------------------
# Public interface
# ---------------------------------------------------------------------------

def generate_script(
    topic: str,
    scene_count: int | None = None,
    style: str | None = None,
    variation_context: "VariationContext | None" = None,
) -> list[Scene]:
    """
    Generate a structured script for *topic*.

    Behaviour by provider:
      - "mock":      returns template data immediately, no retry, no failure.
      - "openai" / "anthropic":
            retries up to RETRY_MAX_ATTEMPTS times.
            If all attempts fail, raises RuntimeError — NO fallback to mock.

    Args:
        topic:             The subject of the video (e.g. "motivation", "AI").
        scene_count:       Number of scenes. Defaults to settings.SCRIPT_SCENES_COUNT.
        style:             Optional narration style hint (cinematic, storytelling, educational, motivational).
        variation_context: Optional VariationContext injected by the orchestrator to
                           ensure structural and tonal uniqueness across jobs.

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

    # Use style from variation context if not explicitly provided
    effective_style = style
    if effective_style is None and variation_context is not None:
        effective_style = variation_context.script_style

    provider = settings.SCRIPT_LLM_PROVIDER.lower()
    logger.info(
        "Generating script: topic=%r, scenes=%d, provider=%r, style=%r, variation=%s",
        topic, count, provider, effective_style,
        f"seed={variation_context.seed}" if variation_context else "none",
    )

    # Dev path — mock generator, no retry needed
    if provider == "mock":
        scenes = _mock_generate(topic, count)
        log_script_quality(scenes, job_id=f"mock-{topic[:20]}")
        logger.info("Mock script ready: %d scenes", len(scenes))
        return scenes

    # Production path — generate, then validate cinematically.
    # If cinematic validation fails, regenerate up to 3 times.
    _MAX_CINEMATIC_RETRIES = 3
    last_scenes: list[Scene] = []
    last_cinematic_result = None

    for attempt in range(1, _MAX_CINEMATIC_RETRIES + 1):
        logger.info(
            "Script generation attempt %d/%d (provider=%r, topic=%r)",
            attempt, _MAX_CINEMATIC_RETRIES, provider, topic,
        )

        try:
            scenes = with_retry(
                fn=lambda: _llm_generate(
                    topic, count, style=effective_style, variation_context=variation_context
                ),
                label=f"LLM script generation attempt {attempt} (provider={provider!r}, topic={topic!r})",
                max_attempts=settings.RETRY_MAX_ATTEMPTS,
                delay_seconds=settings.RETRY_DELAY_SECONDS,
            )
        except (RuntimeError, ValueError) as exc:
            logger.warning("Script generation attempt %d failed: %s", attempt, exc)
            if attempt == _MAX_CINEMATIC_RETRIES:
                raise
            continue

        last_scenes = scenes

        # Run cinematic validation — the strict layer
        cinematic_result = validate_cinematic(scenes, topic=topic)
        last_cinematic_result = cinematic_result

        if cinematic_result.passed:
            logger.info(
                "Script passed cinematic validation on attempt %d/%d",
                attempt, _MAX_CINEMATIC_RETRIES,
            )
            break
        else:
            logger.warning(
                "Script FAILED cinematic validation on attempt %d/%d — %d error(s):",
                attempt, _MAX_CINEMATIC_RETRIES, len(cinematic_result.errors),
            )
            for err in cinematic_result.errors:
                logger.warning("  %s", err)

            if attempt < _MAX_CINEMATIC_RETRIES:
                logger.info("Regenerating script (attempt %d)…", attempt + 1)
            else:
                logger.warning(
                    "All %d cinematic validation attempts exhausted for topic=%r. "
                    "Using best available output.",
                    _MAX_CINEMATIC_RETRIES, topic,
                )

    scenes = last_scenes

    # Always log full quality report after final attempt
    log_script_quality(scenes, job_id=f"{provider}-{topic[:20]}")

    logger.info("LLM script ready: %d scenes via provider=%r", len(scenes), provider)
    return scenes
