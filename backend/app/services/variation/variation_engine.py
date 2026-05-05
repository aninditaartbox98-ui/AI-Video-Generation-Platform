"""
Variation Engine — generates fresh, randomised context for every video job.

This module is the single source of truth for all randomness in the pipeline.
It is called ONCE per job by the orchestrator and produces a VariationContext
that is threaded through every service call.

Design goals:
  - Every video gets a unique combination of tone, structure, visual style,
    lighting, camera angles, and TTS rhythm.
  - No global state — each call to build_variation_context() is independent.
  - No caching of prompts or seeds across jobs.
  - Deterministic within a job (same context object reused for all scenes).
"""

import hashlib
import random
import time
from dataclasses import dataclass, field


# ---------------------------------------------------------------------------
# Variation pools
# ---------------------------------------------------------------------------

_TONES = ["educational", "storytelling", "dramatic", "funny"]

_SCRIPT_STYLES = ["cinematic", "storytelling", "educational", "motivational"]

_VIDEO_STRUCTURES = ["short-form", "narrative", "listicle"]

_HOOK_STYLES = ["question", "fact", "shock", "story"]

_SETTINGS = ["city", "nature", "indoor", "futuristic", "underwater", "desert", "space", "forest"]

_TIMES_OF_DAY = ["day", "night", "sunset", "golden hour", "blue hour", "dawn"]

_CAMERA_ANGLES = [
    "extreme close-up",
    "tight close-up",
    "medium close-up",
    "wide cinematic shot",
    "ultra-wide establishing shot",
    "aerial drone shot",
    "low angle ground shot",
    "dutch angle",
    "over-the-shoulder",
    "tracking shot",
    "dolly zoom",
    "bird's eye view",
]

_EMOTIONS = ["calm", "intense", "inspiring", "mysterious", "joyful", "melancholic", "energetic"]

_LIGHTING_STYLES = [
    "golden hour sunlight casting long shadows",
    "soft volumetric light through fog",
    "neon glow reflecting on wet pavement",
    "harsh directional shadows at midday",
    "backlit silhouette against burning sky",
    "moonlit with deep blue shadows",
    "flickering candlelight in darkness",
    "overcast diffused light, no shadows",
    "dramatic rim lighting from behind",
    "sunrise light breaking through storm clouds",
]

_ART_STYLES = [
    "ultra-realistic photography",
    "cinematic film photography",
    "hyperrealistic digital render",
    "photojournalism style",
    "IMAX documentary footage",
    "35mm film stock",
    "RED camera footage",
    "anamorphic widescreen",
    "Arri Alexa cinema grade",
    "raw ungraded film look",
]

_LENS_TYPES = [
    "35mm prime lens",
    "85mm portrait lens, shallow depth of field",
    "24mm wide angle lens",
    "50mm standard lens",
    "200mm telephoto lens, compressed perspective",
    "14mm ultra-wide lens",
    "anamorphic 2.39:1 aspect ratio",
    "macro lens, extreme detail",
]

_QUALITY_TOKENS = [
    "8K resolution, ultra sharp",
    "photorealistic, no artifacts",
    "volumetric lighting, depth of field",
    "film grain, cinematic color grade",
    "HDR, high dynamic range",
    "RAW unprocessed detail",
    "award-winning cinematography",
]

_CTA_VARIATIONS = [
    "Follow for more insights like this.",
    "Share this with someone who needs to hear it.",
    "Drop a comment — what did you think?",
    "Save this for later and revisit it.",
    "Subscribe so you never miss a video.",
    "Tag a friend who would love this.",
    "What's your take? Let us know below.",
]

_TRANSITION_TYPES = ["fade", "wipe", "slide", "zoom", "dissolve"]


# ---------------------------------------------------------------------------
# Scene variation dataclass
# ---------------------------------------------------------------------------

@dataclass
class SceneVariation:
    """Per-scene visual and narrative variation attributes."""
    index:         int
    setting:       str   # e.g. "futuristic city"
    time_of_day:   str   # e.g. "night"
    camera_angle:  str   # e.g. "aerial view"
    emotion:       str   # e.g. "intense"
    lighting:      str   # e.g. "neon glow"
    art_style:     str   # e.g. "cinematic photography"
    lens_type:     str   # e.g. "35mm lens"
    quality_token: str   # e.g. "8k resolution"
    seed:          int   # random seed for image providers that support it

    def to_prompt_suffix(self) -> str:
        """
        Build a rich visual descriptor to append to any image prompt.

        Example output:
            "cinematic aerial view of futuristic city at night, neon glow,
             cinematic photography, 35mm lens, 8k resolution"
        """
        return (
            f"{self.camera_angle} of {self.setting} at {self.time_of_day}, "
            f"{self.lighting}, {self.art_style}, {self.lens_type}, {self.quality_token}"
        )

    def to_scene_directive(self) -> str:
        """
        Build a scene directive for the LLM prompt.

        Example output:
            "Scene 2: aerial view, futuristic city, night, intense emotion"
        """
        return (
            f"Scene {self.index + 1}: {self.camera_angle}, "
            f"{self.setting}, {self.time_of_day}, {self.emotion} emotion"
        )


# ---------------------------------------------------------------------------
# Job-level variation context
# ---------------------------------------------------------------------------

@dataclass
class VariationContext:
    """
    All randomised parameters for a single video generation job.

    Created once per job by build_variation_context() and passed through
    the entire pipeline so every service uses the same variation seed.
    """
    # Job identity
    job_id:          str
    seed:            int   # master random seed for this job

    # Script variation
    tone:            str   # e.g. "dramatic"
    script_style:    str   # e.g. "cinematic"
    structure:       str   # e.g. "narrative"
    hook_style:      str   # e.g. "shock"
    cta_variation:   str   # e.g. "Share this with someone who needs to hear it."

    # Per-scene visual variations (one per scene)
    scene_variations: list[SceneVariation] = field(default_factory=list)

    # TTS variation
    tts_speed:       float = 1.0   # 0.9–1.1
    tts_stability:   float = 0.5   # ElevenLabs stability (0.0–1.0)
    tts_similarity:  float = 0.75  # ElevenLabs similarity_boost (0.0–1.0)

    # Video assembly variation
    transition_type: str   = "fade"
    clip_duration_jitter: float = 0.0  # ±seconds added to each clip duration

    def get_scene_variation(self, scene_index: int) -> SceneVariation:
        """Return the SceneVariation for a given scene index (safe fallback)."""
        if scene_index < len(self.scene_variations):
            return self.scene_variations[scene_index]
        # Fallback: generate a fresh one if index is out of range
        return _build_scene_variation(scene_index, random.Random(self.seed + scene_index))


# ---------------------------------------------------------------------------
# Internal builders
# ---------------------------------------------------------------------------

def _build_scene_variation(index: int, rng: random.Random) -> SceneVariation:
    """Build a single SceneVariation using the provided RNG."""
    return SceneVariation(
        index=index,
        setting=rng.choice(_SETTINGS),
        time_of_day=rng.choice(_TIMES_OF_DAY),
        camera_angle=rng.choice(_CAMERA_ANGLES),
        emotion=rng.choice(_EMOTIONS),
        lighting=rng.choice(_LIGHTING_STYLES),
        art_style=rng.choice(_ART_STYLES),
        lens_type=rng.choice(_LENS_TYPES),
        quality_token=rng.choice(_QUALITY_TOKENS),
        seed=rng.randint(1, 999999),
    )


def _ensure_scene_diversity(variations: list[SceneVariation], rng: random.Random) -> list[SceneVariation]:
    """
    Ensure no two scenes share the same setting + camera_angle combination,
    and no two scenes share the same art_style + lighting combination.

    Checks all pairs (not just adjacent) for maximum diversity.
    Regenerates conflicting scenes up to 8 attempts before giving up.
    """
    used_setting_angle: set[tuple[str, str]] = set()
    used_art_lighting: set[tuple[str, str]] = set()

    for i in range(len(variations)):
        sv = variations[i]
        attempts = 0
        while attempts < 8:
            sa_key = (sv.setting, sv.camera_angle)
            al_key = (sv.art_style, sv.lighting)
            if sa_key not in used_setting_angle and al_key not in used_art_lighting:
                break
            # Regenerate this scene variation
            sv = _build_scene_variation(sv.index, rng)
            variations[i] = sv
            attempts += 1

        used_setting_angle.add((sv.setting, sv.camera_angle))
        used_art_lighting.add((sv.art_style, sv.lighting))

    return variations


# ---------------------------------------------------------------------------
# Public interface
# ---------------------------------------------------------------------------

def build_variation_context(
    job_id: str,
    scene_count: int,
    script_style: str | None = None,
    visual_style: str | None = None,
) -> VariationContext:
    """
    Build a fresh VariationContext for a new video generation job.

    Every call produces a unique context — no caching, no reuse of previous
    job parameters.

    Args:
        job_id:       The job identifier (used to seed the RNG for reproducibility
                      within a job while ensuring cross-job uniqueness).
        scene_count:  Number of scenes to generate variation data for.
        script_style: Optional caller-supplied style override. If provided,
                      it takes precedence over the randomly chosen style.
        visual_style: Optional caller-supplied visual style override.

    Returns:
        A fully populated VariationContext.
    """
    # Derive a unique seed from job_id + current time to guarantee freshness
    # even if the same job_id is somehow reused.
    seed_input = f"{job_id}:{time.time_ns()}"
    seed = int(hashlib.sha256(seed_input.encode()).hexdigest(), 16) % (2**31)

    rng = random.Random(seed)

    # Script variation — respect caller override for style
    chosen_style = script_style or rng.choice(_SCRIPT_STYLES)
    tone = rng.choice(_TONES)
    structure = rng.choice(_VIDEO_STRUCTURES)
    hook_style = rng.choice(_HOOK_STYLES)
    cta = rng.choice(_CTA_VARIATIONS)

    # Per-scene visual variations
    scene_vars = [_build_scene_variation(i, rng) for i in range(scene_count)]
    scene_vars = _ensure_scene_diversity(scene_vars, rng)

    # TTS variation — subtle speed and voice setting changes
    tts_speed = round(rng.uniform(0.9, 1.1), 2)
    tts_stability = round(rng.uniform(0.35, 0.75), 2)
    tts_similarity = round(rng.uniform(0.60, 0.90), 2)

    # Video assembly variation
    transition = rng.choice(_TRANSITION_TYPES)
    jitter = round(rng.uniform(-0.3, 0.3), 2)

    return VariationContext(
        job_id=job_id,
        seed=seed,
        tone=tone,
        script_style=chosen_style,
        structure=structure,
        hook_style=hook_style,
        cta_variation=cta,
        scene_variations=scene_vars,
        tts_speed=tts_speed,
        tts_stability=tts_stability,
        tts_similarity=tts_similarity,
        transition_type=transition,
        clip_duration_jitter=jitter,
    )


def enrich_visual_prompt(base_prompt: str, scene_var: SceneVariation) -> str:
    """
    Enrich a base visual prompt into a film-grade cinematic image prompt.

    Required output structure:
        "[camera angle] of [specific environment], [lighting], [environment detail],
         [art style], [lens type], [quality tokens]"

    Rules enforced:
    - Forbidden generic phrases are stripped before enrichment
    - Every prompt gets camera angle, lighting, lens, and quality tokens
    - Short prompts (mock) get a full cinematic reconstruction
    - Long prompts (LLM) get only the missing technical tokens appended
    - "beautiful scene", "high quality image", and similar generic phrases
      are never present in the output

    Args:
        base_prompt: The original visual_prompt from the script.
        scene_var:   The SceneVariation for this scene.

    Returns:
        A film-grade cinematic prompt string.
    """
    # Strip forbidden generic phrases before doing anything else
    _FORBIDDEN_PROMPT_PHRASES = [
        "beautiful scene",
        "beautiful image",
        "high quality image",
        "high quality photo",
        "amazing scene",
        "stunning scene",
        "gorgeous scene",
        "nice image",
        "great photo",
        "perfect image",
        "wonderful scene",
        "incredible scene",
        "breathtaking scene",
        "high quality",
        "good quality",
        "best quality",
    ]
    cleaned = base_prompt
    for phrase in _FORBIDDEN_PROMPT_PHRASES:
        # Case-insensitive removal
        import re as _re
        cleaned = _re.sub(_re.escape(phrase), "", cleaned, flags=_re.IGNORECASE)
    # Clean up any double commas or trailing/leading punctuation from removal
    cleaned = _re.sub(r",\s*,", ",", cleaned).strip(" ,.")
    if not cleaned:
        cleaned = base_prompt  # fallback if everything was stripped

    base_lower = cleaned.lower()
    base_words = len(cleaned.split())

    # For short/generic prompts (mock generator ≤ 12 words), build a full cinematic prompt
    if base_words < 12:
        return (
            f"{scene_var.camera_angle} of {cleaned.rstrip('.')}, "
            f"{scene_var.lighting}, "
            f"{scene_var.art_style}, {scene_var.lens_type}, "
            f"{scene_var.quality_token}"
        )

    # For detailed prompts (LLM-generated), append only the missing technical tokens
    tokens_to_add = []

    # Camera angle — required
    angle_keywords = ["shot", "angle", "view", "close-up", "close up", "aerial",
                      "tracking", "dutch", "zoom", "dolly", "bird", "macro", "wide"]
    if not any(kw in base_lower for kw in angle_keywords):
        tokens_to_add.append(scene_var.camera_angle)

    # Lighting — required
    light_keywords = ["light", "glow", "shadow", "neon", "golden", "backlit",
                      "moonlit", "volumetric", "sunrise", "sunset", "candlelight",
                      "rim", "diffused", "overcast", "fog"]
    if not any(kw in base_lower for kw in light_keywords):
        tokens_to_add.append(scene_var.lighting)

    # Art style / realism — required
    realism_keywords = ["realistic", "cinematic", "8k", "ultra", "hyperrealistic",
                        "photography", "film", "imax", "arri", "red camera",
                        "photojournalism", "documentary", "anamorphic"]
    if not any(kw in base_lower for kw in realism_keywords):
        tokens_to_add.append(scene_var.art_style)

    # Lens type — required
    lens_keywords = ["lens", "mm", "anamorphic", "macro", "telephoto", "wide angle",
                     "portrait", "prime", "standard", "ultra-wide"]
    if not any(kw in base_lower for kw in lens_keywords):
        tokens_to_add.append(scene_var.lens_type)

    # Quality / technical tokens — required
    quality_keywords = ["8k", "4k", "resolution", "depth of field", "dof", "hdr",
                        "film grain", "volumetric", "sharp", "raw", "award"]
    if not any(kw in base_lower for kw in quality_keywords):
        tokens_to_add.append(scene_var.quality_token)

    # Depth of field — always add if not present
    if "depth of field" not in base_lower and "dof" not in base_lower:
        tokens_to_add.append("depth of field")

    if not tokens_to_add:
        return cleaned

    return f"{cleaned}, {', '.join(tokens_to_add)}"


def build_script_variation_instructions(ctx: VariationContext) -> str:
    """
    Build cinematic variation instructions for the LLM script prompt.

    Returns a multi-line string injected into the prompt that specifies
    the hook style, narrative structure, tone, CTA, and per-scene visual
    directives — ensuring every job produces a structurally unique script.
    """
    hook_descriptions = {
        "question":  "Open with a single, haunting question that the viewer cannot stop thinking about. No setup — just the question, hanging in the air.",
        "fact":      "Open with one startling, counterintuitive fact that reframes everything the viewer thought they knew.",
        "shock":     "Open mid-action — something is already happening. Drop the viewer into a moment of tension or surprise with no warning.",
        "story":     "Open with a single human moment — one person, one instant, one feeling. Make it specific enough to be universal.",
    }
    structure_descriptions = {
        "short-form": "Every scene is a punch. No filler. No transitions. Each line stands alone and hits hard.",
        "narrative":  "Build a three-act arc: establish tension → complicate it → resolve with a twist or revelation.",
        "listicle":   "Each scene reveals one insight, but frame each as a story beat, not a bullet point. Number them implicitly through momentum.",
    }
    tone_descriptions = {
        "educational": "Sound like the smartest person in the room who never makes you feel small. Clarity with depth. Make every fact feel like a discovery.",
        "storytelling": "Sound like a documentary narrator who has lived this story. Intimate, measured, real. Let silence do some of the work.",
        "dramatic":    "High stakes, vivid language — but controlled. Intelligent tension, not breathless overstatement. Every word should feel inevitable.",
        "funny":       "Find the absurdity in the serious and the seriousness in the absurd. Wit over jokes. Never break the cinematic spell.",
    }

    scene_directives = "\n".join(
        f"  - {sv.to_scene_directive()}" for sv in ctx.scene_variations
    )

    return f"""
Cinematic variation parameters for this job (MUST follow exactly):
- Hook: {hook_descriptions.get(ctx.hook_style, ctx.hook_style)}
- Structure: {structure_descriptions.get(ctx.structure, ctx.structure)}
- Voice: {tone_descriptions.get(ctx.tone, f'Tone: {ctx.tone}.')}
- Final scene CTA (weave naturally into the narration, do not announce it): "{ctx.cta_variation}"

Per-scene visual directives (use these to shape each scene's visual_prompt):
{scene_directives}
"""
