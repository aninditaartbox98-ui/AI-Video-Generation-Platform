"""
Script Quality Validator
========================
Validates generated scripts for quality, diversity, and completeness
before they enter the image/audio/video pipeline.

Two validation tiers:

  STRUCTURAL checks (always run):
    1. No empty text or visual_prompt fields
    2. Minimum word count per scene (≥ 15 words)
    3. Maximum word count per scene (≤ 60 words)
    4. Visual prompts are sufficiently descriptive (≥ 8 words)
    5. No near-duplicate scene texts (Jaccard similarity < 0.6)
    6. No near-duplicate visual prompts (Jaccard similarity < 0.5)

  CINEMATIC checks (strict — trigger regeneration on failure):
    7.  No forbidden intro phrases (Welcome, Today we, In this video, etc.)
    8.  No forbidden outro phrases (In conclusion, Thanks for watching, etc.)
    9.  Topic phrase does not appear more than once across all scenes
    10. No repeated sentence-opening structures across scenes
    11. No generic filler language (plays an important role, very important, etc.)
    12. Emotional/visual storytelling present (sensory or emotional language detected)
    13. Scenes are sufficiently distinct (not just structural duplicates)
    14. No two scenes share the same mood value
    15. No two scenes have near-duplicate scene goals

Public interface:
    validate_script(scenes, topic) -> ValidationResult
    validate_cinematic(scenes, topic) -> ValidationResult   ← strict, triggers regen
    log_script_quality(scenes, job_id) -> None
"""

import logging
import re
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Forbidden phrase lists
# ---------------------------------------------------------------------------

# Intro phrases — if the FIRST scene starts with any of these, reject
_FORBIDDEN_INTROS: list[str] = [
    "welcome",
    "today we",
    "in this video",
    "in this episode",
    "in today's",
    "hello everyone",
    "hi everyone",
    "hey everyone",
    "greetings",
    "let's dive in",
    "let's explore",
    "let's take a look",
    "join us",
    "we're going to",
    "we will explore",
    "we will look at",
    "we will discuss",
    "this video",
    "this episode",
]

# Outro phrases — if the LAST scene contains any of these, reject
_FORBIDDEN_OUTROS: list[str] = [
    "in conclusion",
    "to conclude",
    "to summarize",
    "to sum up",
    "in summary",
    "as we close",
    "as we end",
    "as we wrap",
    "thanks for watching",
    "thank you for watching",
    "don't forget to subscribe",
    "like and subscribe",
    "hit the subscribe",
    "see you next",
    "until next time",
    "that's all for",
    "that's it for",
    "hope you enjoyed",
    "i hope you",
]

# Generic filler phrases that signal low-quality, non-cinematic writing
_GENERIC_PHRASES: list[str] = [
    "plays an important role",
    "plays a crucial role",
    "plays a key role",
    "plays a vital role",
    "is very important",
    "is extremely important",
    "is incredibly important",
    "is so important",
    "has many benefits",
    "has numerous benefits",
    "has a lot of benefits",
    "there are many",
    "there are several",
    "there are various",
    "it is worth noting",
    "it is important to note",
    "it is important to mention",
    "needless to say",
    "as we all know",
    "as you may know",
    "as you probably know",
    "without further ado",
    "in the world of",
    "in today's world",
    "in today's society",
    "in today's fast-paced",
    "in the modern world",
    "in recent years",
    "over the years",
    "throughout history",
    "since the dawn of",
    "from the beginning of time",
    "has revolutionized",
    "has transformed the way",
    "changed the way we",
    "the way we live",
    "the way we work",
    "the way we think",
]

# Emotional/sensory language indicators — at least one must be present
# across the full script to confirm storytelling is present
_EMOTIONAL_INDICATORS: list[str] = [
    # Sensory
    "light", "dark", "shadow", "glow", "gleam", "shimmer", "flicker",
    "silence", "sound", "echo", "whisper", "roar", "hum",
    "cold", "warm", "heat", "freeze", "burn",
    "breath", "pulse", "heartbeat", "trembl", "shak",
    # Emotional
    "fear", "hope", "grief", "joy", "wonder", "awe", "dread",
    "longing", "hunger", "rage", "calm", "tension", "relief",
    "courage", "doubt", "faith", "despair", "triumph",
    # Visual storytelling
    "watch", "see", "look", "gaze", "stare", "witness",
    "moment", "instant", "flash", "suddenly", "slowly",
    "edge", "cliff", "horizon", "abyss", "threshold",
    # Metaphor markers
    "like a", "as if", "as though", "not just", "more than",
    "beneath", "behind", "beyond", "between",
]


# ---------------------------------------------------------------------------
# Result dataclass
# ---------------------------------------------------------------------------

@dataclass
class ValidationResult:
    """Result of a script quality validation pass."""
    passed:   bool
    warnings: list[str] = field(default_factory=list)
    errors:   list[str] = field(default_factory=list)

    def __str__(self) -> str:
        lines = [f"ValidationResult(passed={self.passed})"]
        for e in self.errors:
            lines.append(f"  ERROR:   {e}")
        for w in self.warnings:
            lines.append(f"  WARNING: {w}")
        return "\n".join(lines)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _tokenize(text: str) -> set[str]:
    """Word-level tokenizer for Jaccard similarity."""
    return set(re.sub(r"[^\w\s]", "", text.lower()).split())


def _jaccard(a: set[str], b: set[str]) -> float:
    """Jaccard similarity between two token sets."""
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def _starts_with_forbidden_intro(text: str) -> str | None:
    """Return the matched forbidden intro phrase, or None."""
    t = text.strip().lower()
    for phrase in _FORBIDDEN_INTROS:
        if t.startswith(phrase):
            return phrase
    return None


def _contains_forbidden_outro(text: str) -> str | None:
    """Return the matched forbidden outro phrase, or None."""
    t = text.strip().lower()
    for phrase in _FORBIDDEN_OUTROS:
        if phrase in t:
            return phrase
    return None


def _contains_generic_phrase(text: str) -> str | None:
    """Return the first matched generic filler phrase, or None."""
    t = text.lower()
    for phrase in _GENERIC_PHRASES:
        if phrase in t:
            return phrase
    return None


def _count_topic_mentions(scenes: list, topic: str) -> int:
    """Count how many scenes contain the topic phrase (case-insensitive)."""
    topic_lower = topic.lower().strip()
    if not topic_lower:
        return 0
    count = 0
    for scene in scenes:
        if topic_lower in scene.text.lower():
            count += 1
    return count


def _get_sentence_opener(text: str) -> str:
    """Extract the first 3 words of a text as its structural opener."""
    words = text.strip().split()
    return " ".join(w.lower() for w in words[:3])


def _has_emotional_storytelling(scenes: list) -> bool:
    """
    Return True if the script contains at least 2 emotional/sensory indicators
    across all scenes combined.
    """
    full_text = " ".join(s.text.lower() for s in scenes)
    hits = sum(1 for indicator in _EMOTIONAL_INDICATORS if indicator in full_text)
    return hits >= 2


# ---------------------------------------------------------------------------
# Structural validation (warnings only — does not trigger regeneration)
# ---------------------------------------------------------------------------

def validate_script(scenes: list, topic: str = "") -> ValidationResult:
    """
    Run structural quality checks on a list of Scene objects.

    These checks produce warnings and errors but do NOT trigger regeneration
    on their own. They are used for logging and monitoring.

    Args:
        scenes: List of Scene dataclass objects.
        topic:  Optional topic string for topic-mention checks.

    Returns:
        ValidationResult — errors block pipeline, warnings are informational.
    """
    errors: list[str] = []
    warnings: list[str] = []

    if not scenes:
        return ValidationResult(passed=False, errors=["Script has no scenes."])

    for scene in scenes:
        words = scene.text.split()
        visual_words = scene.visual_prompt.split()

        if not scene.text.strip():
            errors.append(f"Scene {scene.index}: empty narration text.")
        if not scene.visual_prompt.strip():
            errors.append(f"Scene {scene.index}: empty visual_prompt.")

        if len(words) < 15:
            warnings.append(
                f"Scene {scene.index}: narration too short ({len(words)} words, min 15)."
            )
        if len(words) > 60:
            warnings.append(
                f"Scene {scene.index}: narration too long ({len(words)} words, max 60)."
            )
        if len(visual_words) < 8:
            warnings.append(
                f"Scene {scene.index}: visual_prompt too vague ({len(visual_words)} words, min 8)."
            )

    for i in range(len(scenes)):
        for j in range(i + 1, len(scenes)):
            a, b = scenes[i], scenes[j]

            text_sim = _jaccard(_tokenize(a.text), _tokenize(b.text))
            if text_sim >= 0.6:
                errors.append(
                    f"Scenes {a.index} and {b.index}: near-duplicate narration "
                    f"(similarity={text_sim:.2f})."
                )
            elif text_sim >= 0.4:
                warnings.append(
                    f"Scenes {a.index} and {b.index}: similar narration "
                    f"(similarity={text_sim:.2f})."
                )

            visual_sim = _jaccard(_tokenize(a.visual_prompt), _tokenize(b.visual_prompt))
            if visual_sim >= 0.5:
                errors.append(
                    f"Scenes {a.index} and {b.index}: near-duplicate visual prompts "
                    f"(similarity={visual_sim:.2f})."
                )
            elif visual_sim >= 0.35:
                warnings.append(
                    f"Scenes {a.index} and {b.index}: similar visual prompts "
                    f"(similarity={visual_sim:.2f})."
                )

    return ValidationResult(passed=len(errors) == 0, warnings=warnings, errors=errors)


# ---------------------------------------------------------------------------
# Cinematic validation (strict — triggers regeneration on failure)
# ---------------------------------------------------------------------------

def validate_cinematic(scenes: list, topic: str = "") -> ValidationResult:
    """
    Run strict cinematic quality checks on a list of Scene objects.

    Any error here means the script should be regenerated. These checks
    enforce the cinematic documentary standard: no generic intros/outros,
    no filler language, emotional storytelling present, scenes distinct.

    Rules checked:
      1. First scene does not start with a forbidden intro phrase
      2. Last scene does not contain a forbidden outro phrase
      3. Topic phrase appears at most once across all scenes
      4. No two scenes share the same sentence-opening structure
      5. No scene contains generic filler language
      6. Emotional/visual storytelling is present in the script
      7. No two scenes are near-duplicates (Jaccard < 0.55 on text)
      8. No two scenes share the same mood value
      9. No two scenes have near-duplicate scene goals

    Args:
        scenes: List of Scene dataclass objects.
        topic:  The original topic string (used for topic-mention check).

    Returns:
        ValidationResult — any error means regenerate.
    """
    errors: list[str] = []
    warnings: list[str] = []

    if not scenes:
        return ValidationResult(passed=False, errors=["Script has no scenes."])

    # ── Rule 1: No forbidden intro in first scene ─────────────────────────
    first_text = scenes[0].text.strip()
    matched_intro = _starts_with_forbidden_intro(first_text)
    if matched_intro:
        errors.append(
            f"Rule 1 FAIL — First scene starts with forbidden intro phrase: "
            f"{matched_intro!r}. First scene: {first_text[:80]!r}"
        )

    # ── Rule 2: No forbidden outro in last scene ──────────────────────────
    last_text = scenes[-1].text.strip()
    matched_outro = _contains_forbidden_outro(last_text)
    if matched_outro:
        errors.append(
            f"Rule 2 FAIL — Last scene contains forbidden outro phrase: "
            f"{matched_outro!r}. Last scene: {last_text[:80]!r}"
        )

    # ── Rule 3: Topic phrase appears at most once ─────────────────────────
    if topic:
        topic_count = _count_topic_mentions(scenes, topic)
        if topic_count > 1:
            errors.append(
                f"Rule 3 FAIL — Topic phrase {topic!r} appears in {topic_count} scenes "
                f"(max 1). Use metaphor and imagery instead of repeating the topic."
            )

    # ── Rule 4: No repeated sentence-opening structures ───────────────────
    openers: dict[str, int] = {}
    for scene in scenes:
        opener = _get_sentence_opener(scene.text)
        if opener in openers:
            errors.append(
                f"Rule 4 FAIL — Scenes {openers[opener]} and {scene.index} share "
                f"the same sentence opener: {opener!r}. Vary sentence structures."
            )
        else:
            openers[opener] = scene.index

    # ── Rule 5: No generic filler language ───────────────────────────────
    for scene in scenes:
        matched_generic = _contains_generic_phrase(scene.text)
        if matched_generic:
            errors.append(
                f"Rule 5 FAIL — Scene {scene.index} contains generic filler: "
                f"{matched_generic!r}. Rewrite with specific, cinematic language."
            )

    # ── Rule 6: Emotional/visual storytelling present ────────────────────
    if not _has_emotional_storytelling(scenes):
        errors.append(
            "Rule 6 FAIL — Script lacks emotional or visual storytelling. "
            "Add sensory language, metaphor, tension, or human perspective."
        )

    # ── Rule 7: Scenes are sufficiently distinct ──────────────────────────
    for i in range(len(scenes)):
        for j in range(i + 1, len(scenes)):
            a, b = scenes[i], scenes[j]
            sim = _jaccard(_tokenize(a.text), _tokenize(b.text))
            if sim >= 0.55:
                errors.append(
                    f"Rule 7 FAIL — Scenes {a.index} and {b.index} are too similar "
                    f"(similarity={sim:.2f}). Each scene must feel completely distinct."
                )

    # ── Rule 8: No duplicate moods across scenes ──────────────────────────
    seen_moods: dict[str, int] = {}
    for scene in scenes:
        if scene.mood:
            mood_key = scene.mood.lower().strip()
            if mood_key in seen_moods:
                errors.append(
                    f"Rule 8 FAIL — Scenes {seen_moods[mood_key]} and {scene.index} "
                    f"share the same mood: {scene.mood!r}. Every scene must have a "
                    f"distinct emotional register."
                )
            else:
                seen_moods[mood_key] = scene.index

    # ── Rule 9: No duplicate scene goals ─────────────────────────────────
    seen_goals: dict[str, int] = {}
    for scene in scenes:
        if scene.scene_goal:
            # Jaccard similarity on goal text to catch near-duplicates
            goal_tokens = _tokenize(scene.scene_goal)
            for prev_goal, prev_idx in seen_goals.items():
                prev_tokens = _tokenize(prev_goal)
                sim = _jaccard(goal_tokens, prev_tokens)
                if sim >= 0.5:
                    errors.append(
                        f"Rule 9 FAIL — Scenes {prev_idx} and {scene.index} have "
                        f"near-duplicate scene goals (similarity={sim:.2f}). "
                        f"Each scene must deliver a unique narrative purpose."
                    )
                    break
            seen_goals[scene.scene_goal] = scene.index

    passed = len(errors) == 0
    return ValidationResult(passed=passed, warnings=warnings, errors=errors)


# ---------------------------------------------------------------------------
# Logging helper
# ---------------------------------------------------------------------------

def log_script_quality(scenes: list, job_id: str) -> None:
    """
    Log full script details for debugging and quality monitoring.

    Logs each scene's narration text, visual prompt, word count,
    estimated duration, and both validation results.

    Args:
        scenes: List of Scene objects.
        job_id: Job identifier for log correlation.
    """
    logger.info("[job:%s] ── Script Quality Report ──────────────────────", job_id)
    logger.info("[job:%s] Total scenes: %d", job_id, len(scenes))

    for scene in scenes:
        word_count = len(scene.text.split())
        visual_word_count = len(scene.visual_prompt.split())
        logger.info(
            "[job:%s]   Scene %d: %d words narration, %d words visual, %.1fs",
            job_id, scene.index, word_count, visual_word_count, scene.duration,
        )
        logger.debug("[job:%s]   Scene %d text:   %r", job_id, scene.index, scene.text)
        logger.debug("[job:%s]   Scene %d visual: %r", job_id, scene.index, scene.visual_prompt)

    # Structural check
    structural = validate_script(scenes)
    status = "PASSED" if structural.passed else "FAILED"
    logger.info("[job:%s] Structural validation: %s", job_id, status)
    for err in structural.errors:
        logger.warning("[job:%s]   STRUCTURAL ERROR: %s", job_id, err)
    for warn in structural.warnings:
        logger.info("[job:%s]   STRUCTURAL WARN:  %s", job_id, warn)

    # Cinematic check
    cinematic = validate_cinematic(scenes)
    status = "PASSED" if cinematic.passed else "FAILED"
    logger.info("[job:%s] Cinematic validation:   %s", job_id, status)
    for err in cinematic.errors:
        logger.warning("[job:%s]   CINEMATIC ERROR: %s", job_id, err)
    for warn in cinematic.warnings:
        logger.info("[job:%s]   CINEMATIC WARN:  %s", job_id, warn)

    logger.info("[job:%s] ────────────────────────────────────────────────", job_id)
