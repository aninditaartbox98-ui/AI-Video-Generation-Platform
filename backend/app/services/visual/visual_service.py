"""
Visual Service — generates a scene image from a visual prompt.

Provider selection is controlled by VISUAL_BACKEND in .env:

    "dalle"        — OpenAI DALL-E 3 (production, highest quality)
                     Retries up to RETRY_MAX_ATTEMPTS on failure.
                     Raises on exhaustion — NO silent fallback.
                     Requires: pip install openai==1.30.1 httpx==0.27.0
                     Requires: VISUAL_API_KEY set to your OpenAI key

    "pollinations" — Pollinations.ai free image generation (no API key)
                     Uses the Pollinations HTTP API to generate real AI images.
                     Free, no registration required. Requires internet access.
                     Quality is lower than DALL-E 3 but far better than placeholder.
                     Retries up to RETRY_MAX_ATTEMPTS on failure.

    "placeholder"  — Pillow-based local generator (dev/test only)
                     Renders a visually rich scene card with gradient background,
                     scene-appropriate colours, and the prompt text.
                     No watermark — suitable for demos and testing.

    "pillow"       — Alias for "placeholder" (backwards compat).

Public interface (never changes regardless of backend):
    generate_image(prompt: str, output_path: Path, style: str | None, seed: int | None) -> Path

Variation support:
    Pass a seed (int) to Pollinations for reproducible-but-unique images.
    The prompt is pre-enriched by the orchestrator via enrich_visual_prompt()
    before being passed here, so this service just forwards it.
"""

import hashlib
import logging
from pathlib import Path
from typing import TYPE_CHECKING

from app.core.config import settings
from app.utils.retry import with_retry

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Provider: DALL-E 3  (production)
# ---------------------------------------------------------------------------

def _call_dalle(prompt: str, output_path: Path, style: str | None = None) -> Path:
    """
    Generate an image via OpenAI DALL-E 3 and save it to *output_path*.

    Downloads the returned image URL and writes it as a PNG.

    Args:
        prompt:      Visual description of the scene.
        output_path: Destination path (extension forced to .png).
        style:       Optional visual style hint appended to the prompt.

    Returns:
        The resolved path to the saved PNG.

    Raises:
        EnvironmentError: If the openai package is not installed.
        RuntimeError:     On API error, download failure, or empty response.
    """
    try:
        import openai
    except ImportError:
        raise EnvironmentError(
            "openai package is required for VISUAL_BACKEND=dalle. "
            "Install it with: pip install openai==1.30.1"
        )

    try:
        import httpx
    except ImportError:
        raise EnvironmentError(
            "httpx package is required for VISUAL_BACKEND=dalle. "
            "Install it with: pip install httpx==0.27.0"
        )

    api_key = settings.VISUAL_API_KEY
    if not api_key:
        raise EnvironmentError(
            "VISUAL_API_KEY is not set. "
            "Set it to your OpenAI API key when using VISUAL_BACKEND=dalle."
        )

    client = openai.OpenAI(api_key=api_key)

    # Style → cinematic technical tokens map
    # Each value is a film-grade descriptor, never generic wording
    style_map = {
        "cinematic":    "35mm film photography, anamorphic lens flare, dramatic shadows, film grain, 8K",
        "minimalist":   "clean negative space, soft diffused light, 50mm lens, shallow depth of field, muted palette",
        "vibrant":      "saturated color grade, dynamic composition, wide angle lens, natural daylight, vivid contrast",
        "professional": "sharp focus, neutral color grade, 85mm portrait lens, studio lighting, photojournalism",
        "motivational": "golden hour backlight, epic wide establishing shot, lens flare, volumetric light, ultra-realistic",
        "storytelling": "documentary handheld, natural available light, 35mm grain, photojournalism, raw ungraded",
        "educational":  "clean composition, soft diffused light, 50mm lens, neutral grade, sharp focus",
        "dramatic":     "high contrast, deep shadows, rim lighting, anamorphic widescreen, film noir grade",
    }
    enhanced_prompt = prompt
    if style and style in style_map:
        enhanced_prompt = f"{prompt}. {style_map[style]}."
    elif style:
        enhanced_prompt = f"{prompt}. 35mm film photography, dramatic lighting, 8K, depth of field."

    logger.info(
        "Calling DALL-E 3: size=%s, quality=%s, style=%r, prompt=%r",
        settings.VISUAL_DALLE_SIZE,
        settings.VISUAL_DALLE_QUALITY,
        style,
        enhanced_prompt[:80],
    )

    try:
        response = client.images.generate(
            model="dall-e-3",
            prompt=enhanced_prompt,
            size=settings.VISUAL_DALLE_SIZE,       # type: ignore[arg-type]
            quality=settings.VISUAL_DALLE_QUALITY,  # type: ignore[arg-type]
            n=1,
            response_format="url",
        )
    except Exception as exc:
        raise RuntimeError(f"DALL-E 3 API call failed: {exc}") from exc

    if not response.data:
        raise RuntimeError("DALL-E 3 returned an empty response.")

    image_url = response.data[0].url
    if not image_url:
        raise RuntimeError("DALL-E 3 returned no image URL.")

    logger.info("DALL-E 3 image URL received, downloading...")

    # Download the image
    try:
        with httpx.Client(timeout=60) as http:
            img_response = http.get(image_url)
            img_response.raise_for_status()
    except Exception as exc:
        raise RuntimeError(f"Failed to download DALL-E 3 image: {exc}") from exc

    output_path = output_path.with_suffix(".png")
    output_path.write_bytes(img_response.content)

    logger.info("DALL-E 3 image saved (%d bytes).", output_path.stat().st_size)
    return output_path


# ---------------------------------------------------------------------------
# Provider: Pollinations.ai  (free AI image generation — no API key)
# ---------------------------------------------------------------------------

_POLLINATIONS_URL = "https://image.pollinations.ai/prompt/{prompt}"


def _call_pollinations(
    prompt: str,
    output_path: Path,
    style: str | None = None,
    seed: int | None = None,
) -> Path:
    """
    Generate an image via Pollinations.ai and save it to *output_path*.

    Pollinations.ai is a free, open image generation service. No API key or
    registration required. Images are generated by Flux/SDXL models.

    Args:
        prompt:      Visual description of the scene.
        output_path: Destination path (extension forced to .png).
        style:       Optional visual style hint appended to the prompt.
        seed:        Optional random seed for variation. Each unique seed
                     produces a different image for the same prompt.

    Returns:
        The resolved path to the saved PNG.

    Raises:
        EnvironmentError: If httpx is not installed.
        RuntimeError:     On request failure, non-200 response, or empty image.
    """
    try:
        import httpx
    except ImportError:
        raise EnvironmentError(
            "httpx package is required for VISUAL_BACKEND=pollinations. "
            "Install it with: pip install httpx==0.27.0"
        )

    # Style → cinematic technical tokens map (Pollinations)
    style_map = {
        "cinematic":    "35mm film photography, anamorphic lens flare, dramatic shadows, film grain, 8K",
        "minimalist":   "clean negative space, soft diffused light, 50mm lens, shallow depth of field, muted palette",
        "vibrant":      "saturated color grade, dynamic composition, wide angle lens, natural daylight, vivid contrast",
        "professional": "sharp focus, neutral color grade, 85mm portrait lens, studio lighting, photojournalism",
        "motivational": "golden hour backlight, epic wide establishing shot, lens flare, volumetric light, ultra-realistic",
        "storytelling": "documentary handheld, natural available light, 35mm grain, photojournalism, raw ungraded",
        "educational":  "clean composition, soft diffused light, 50mm lens, neutral grade, sharp focus",
        "dramatic":     "high contrast, deep shadows, rim lighting, anamorphic widescreen, film noir grade",
    }
    enhanced_prompt = prompt
    if style and style in style_map:
        enhanced_prompt = f"{prompt}, {style_map[style]}"
    elif style:
        enhanced_prompt = f"{prompt}, 35mm film photography, dramatic lighting, 8K, depth of field"

    # Ensure cinematic quality baseline — never use generic phrases
    cinematic_baseline = "ultra-realistic, depth of field, volumetric lighting"
    if not any(q in enhanced_prompt.lower() for q in ["8k", "4k", "ultra", "realistic", "depth of field", "volumetric", "film grain", "anamorphic"]):
        enhanced_prompt = f"{enhanced_prompt}, {cinematic_baseline}"

    import urllib.parse
    encoded_prompt = urllib.parse.quote(enhanced_prompt)

    # Request parameters: width, height, nologo, seed for variation
    width = 1280
    height = 720

    # Use provided seed or generate a random one to ensure uniqueness
    import random as _random
    effective_seed = seed if seed is not None else _random.randint(1, 999999)

    url = (
        f"https://image.pollinations.ai/prompt/{encoded_prompt}"
        f"?width={width}&height={height}&nologo=true&enhance=true&seed={effective_seed}"
    )

    logger.info(
        "Pollinations.ai: requesting image, seed=%d, prompt=%r",
        effective_seed,
        enhanced_prompt[:80],
    )

    try:
        with httpx.Client(timeout=120, follow_redirects=True) as http:
            response = http.get(url)
            response.raise_for_status()
    except httpx.HTTPStatusError as exc:
        raise RuntimeError(
            f"Pollinations.ai returned HTTP {exc.response.status_code}"
        ) from exc
    except Exception as exc:
        raise RuntimeError(f"Pollinations.ai request failed: {exc}") from exc

    image_bytes = response.content
    if not image_bytes or len(image_bytes) < 1000:
        raise RuntimeError(
            f"Pollinations.ai returned an empty or too-small response "
            f"({len(image_bytes)} bytes)."
        )

    output_path = output_path.with_suffix(".png")
    output_path.write_bytes(image_bytes)

    logger.info("Pollinations.ai image saved (%d bytes).", output_path.stat().st_size)
    return output_path


# ---------------------------------------------------------------------------
# Provider: Placeholder  (dev / test only)
# ---------------------------------------------------------------------------

def _require_pillow():
    try:
        from PIL import Image, ImageDraw, ImageFont  # noqa: F401
        return Image, ImageDraw, ImageFont
    except ImportError:
        raise EnvironmentError(
            "Pillow is required for VISUAL_BACKEND=placeholder. "
            "Install it with: pip install Pillow"
        )


# Curated colour palettes — each is a (bg_dark, bg_mid, accent, text) tuple
# Selected based on prompt content keywords for scene-appropriate visuals
_SCENE_PALETTES: dict[str, tuple] = {
    # Nature / outdoors
    "forest":    ((10, 40, 15),  (20, 70, 30),  (80, 200, 100), (220, 255, 230)),
    "ocean":     ((5,  25, 60),  (10, 50, 110), (40, 160, 220), (200, 235, 255)),
    "mountain":  ((20, 20, 35),  (40, 40, 70),  (150, 180, 220),(230, 240, 255)),
    "sunset":    ((60, 20, 10),  (120, 50, 20), (240, 140, 60), (255, 230, 200)),
    "sky":       ((10, 30, 80),  (20, 60, 140), (100, 180, 255),(220, 240, 255)),
    "beach":     ((50, 40, 10),  (100, 80, 20), (220, 190, 80), (255, 245, 200)),
    # Urban / tech
    "city":      ((10, 10, 20),  (20, 20, 45),  (80, 120, 220), (200, 215, 255)),
    "tech":      ((5,  15, 30),  (10, 30, 60),  (0,  200, 180), (180, 255, 250)),
    "digital":   ((5,  5,  20),  (10, 10, 40),  (0,  180, 255), (180, 230, 255)),
    "data":      ((5,  15, 25),  (10, 30, 50),  (0,  220, 160), (180, 255, 230)),
    # People / emotion
    "person":    ((25, 15, 30),  (50, 30, 60),  (200, 120, 220),(245, 220, 255)),
    "crowd":     ((20, 10, 25),  (45, 20, 55),  (220, 100, 180),(255, 210, 240)),
    "team":      ((10, 20, 35),  (20, 40, 70),  (80, 160, 240), (210, 230, 255)),
    # Abstract / concept
    "light":     ((40, 35, 10),  (80, 70, 20),  (255, 220, 80), (255, 250, 200)),
    "dark":      ((5,  5,  10),  (15, 15, 25),  (120, 100, 200),(220, 210, 255)),
    "fire":      ((50, 10, 5),   (100, 25, 10), (255, 100, 30), (255, 220, 180)),
    "space":     ((2,  2,  15),  (5,  5,  30),  (100, 80, 220), (200, 190, 255)),
    "nature":    ((10, 35, 15),  (20, 65, 30),  (80, 190, 100), (215, 255, 225)),
    "growth":    ((10, 35, 15),  (20, 65, 30),  (80, 190, 100), (215, 255, 225)),
    "future":    ((5,  10, 30),  (10, 20, 60),  (60, 180, 255), (200, 230, 255)),
    "success":   ((30, 25, 5),   (60, 50, 10),  (220, 190, 60), (255, 245, 190)),
    "health":    ((10, 35, 25),  (20, 65, 50),  (60, 200, 140), (200, 255, 230)),
    "mind":      ((20, 15, 35),  (40, 30, 70),  (160, 120, 240),(235, 220, 255)),
    "journey":   ((30, 20, 10),  (60, 40, 20),  (200, 150, 80), (255, 235, 200)),
    "road":      ((20, 20, 20),  (40, 40, 40),  (180, 180, 180),(240, 240, 240)),
    "book":      ((30, 20, 10),  (60, 40, 20),  (200, 150, 80), (255, 235, 200)),
    "music":     ((20, 10, 30),  (40, 20, 60),  (200, 80, 220), (245, 200, 255)),
    "art":       ((25, 10, 20),  (50, 20, 40),  (220, 80, 160), (255, 200, 235)),
}

_DEFAULT_PALETTE = ((10, 15, 35), (20, 30, 70), (80, 140, 220), (210, 230, 255))


def _pick_palette(prompt: str) -> tuple:
    """Pick a colour palette based on keywords in the prompt."""
    prompt_lower = prompt.lower()
    for keyword, palette in _SCENE_PALETTES.items():
        if keyword in prompt_lower:
            return palette
    # Hash-based fallback for consistent colours per unique prompt
    digest = int(hashlib.md5(prompt.encode()).hexdigest(), 16)
    palettes = list(_SCENE_PALETTES.values())
    return palettes[digest % len(palettes)]


def _draw_gradient(draw, width: int, height: int, color_top: tuple, color_bottom: tuple) -> None:
    """Draw a vertical gradient from color_top to color_bottom."""
    for y in range(height):
        t = y / height
        r = int(color_top[0] + (color_bottom[0] - color_top[0]) * t)
        g = int(color_top[1] + (color_bottom[1] - color_top[1]) * t)
        b = int(color_top[2] + (color_bottom[2] - color_top[2]) * t)
        draw.line([(0, y), (width, y)], fill=(r, g, b))


def _generate_placeholder(prompt: str, output_path: Path) -> Path:
    """
    Generate a visually rich scene card using Pillow.

    Creates a gradient background with scene-appropriate colours, decorative
    elements, and the prompt text rendered with proper typography.
    Suitable for demos and testing — no watermark.
    """
    Image, ImageDraw, ImageFont = _require_pillow()

    w, h = settings.VIDEO_WIDTH, settings.VIDEO_HEIGHT
    bg_dark, bg_mid, accent, text_color = _pick_palette(prompt)

    # Create image and draw gradient background
    img = Image.new("RGB", (w, h), color=bg_dark)
    draw = ImageDraw.Draw(img)

    # Gradient: dark at top, mid at bottom
    _draw_gradient(draw, w, h, bg_dark, bg_mid)

    # Decorative accent bar at top
    bar_h = 6
    draw.rectangle([0, 0, w, bar_h], fill=accent)

    # Decorative accent bar at bottom
    draw.rectangle([0, h - bar_h, w, h], fill=accent)

    # Subtle diagonal lines for texture (every 80px)
    line_color = tuple(min(255, c + 15) for c in bg_mid)
    for x in range(-h, w + h, 80):
        draw.line([(x, 0), (x + h, h)], fill=line_color, width=1)

    # Central glow effect — soft radial highlight
    from PIL import Image as PILImage
    overlay = PILImage.new("RGBA", (w, h), (0, 0, 0, 0))
    overlay_draw = ImageDraw.Draw(overlay)
    cx, cy = w // 2, h // 2
    for radius in range(min(w, h) // 2, 0, -20):
        alpha = int(30 * (1 - radius / (min(w, h) / 2)))
        glow_color = (*accent, alpha)
        overlay_draw.ellipse(
            [cx - radius, cy - radius, cx + radius, cy + radius],
            fill=glow_color,
        )
    img = PILImage.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")
    draw = ImageDraw.Draw(img)

    def _load_font(size: int):
        candidates = [
            "/System/Library/Fonts/Helvetica.ttc",
            "/System/Library/Fonts/Arial.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        ]
        from PIL import ImageFont as IF
        for path in candidates:
            try:
                return IF.truetype(path, size)
            except OSError:
                continue
        return IF.load_default()

    font_title = _load_font(44)
    font_sub   = _load_font(22)

    # Wrap and render the prompt text
    import textwrap
    lines = textwrap.wrap(prompt, width=48)
    if len(lines) > 4:
        lines = lines[:4]
        lines[-1] = lines[-1][:40] + "…"

    line_height = 56
    total_text_h = len(lines) * line_height
    y_start = (h - total_text_h) // 2 - 10

    for i, line in enumerate(lines):
        bbox = draw.textbbox((0, 0), line, font=font_title)
        text_w = bbox[2] - bbox[0]
        x = (w - text_w) // 2
        y = y_start + i * line_height

        # Drop shadow
        shadow_color = tuple(max(0, c - 60) for c in bg_dark)
        draw.text((x + 3, y + 3), line, fill=shadow_color, font=font_title)
        # Main text
        draw.text((x, y), line, fill=text_color, font=font_title)

    # Subtle accent line below text
    line_y = y_start + total_text_h + 18
    line_x1 = w // 2 - 120
    line_x2 = w // 2 + 120
    draw.rectangle([line_x1, line_y, line_x2, line_y + 2], fill=accent)

    output_path = output_path.with_suffix(".png")
    img.save(output_path, "PNG", optimize=True)
    return output_path


# ---------------------------------------------------------------------------
# Public interface
# ---------------------------------------------------------------------------

def generate_image(
    prompt: str,
    output_path: Path,
    style: str | None = None,
    seed: int | None = None,
) -> Path:
    """
    Generate a scene image for *prompt* and write it to *output_path*.

    Behaviour by backend:
      - "placeholder" / "pillow":
            Renders locally via Pillow. No retry. Never fails silently.
      - "pollinations":
            Calls Pollinations.ai (free, no API key) with up to RETRY_MAX_ATTEMPTS
            retries. If all attempts fail, raises RuntimeError — NO fallback.
            Uses *seed* for variation — each unique seed produces a different image.
      - "dalle":
            Calls DALL-E 3 with up to RETRY_MAX_ATTEMPTS retries.
            If all attempts fail, raises RuntimeError — NO fallback to placeholder.

    Args:
        prompt:      Visual description of the scene.
        output_path: Destination path (extension forced to .png).
        style:       Optional visual style hint (cinematic, minimalist, vibrant, professional).
        seed:        Optional integer seed for image providers that support it
                     (currently Pollinations). Ensures uniqueness across scenes.

    Returns:
        The resolved path to the generated PNG.

    Raises:
        EnvironmentError: If a required package is not installed or API key missing.
        RuntimeError:     If image generation fails after all retry attempts.
    """
    backend = settings.VISUAL_BACKEND.lower()
    output_path = output_path.with_suffix(".png")

    logger.info(
        "Generating image: backend=%r, style=%r, seed=%s, prompt=%r → %s",
        backend, style, seed, prompt[:60], output_path.name,
    )

    if backend in ("placeholder", "pillow"):
        # Dev path — direct call, no retry
        try:
            result = _generate_placeholder(prompt, output_path)
        except EnvironmentError:
            raise
        except Exception as exc:
            raise RuntimeError(f"Placeholder image generation failed: {exc}") from exc

    elif backend == "pollinations":
        # Free AI image generation — retry on network errors, seed for uniqueness
        result = with_retry(
            fn=lambda: _call_pollinations(prompt, output_path, style=style, seed=seed),
            label=f"Pollinations.ai image generation (prompt={prompt[:40]!r})",
            max_attempts=settings.RETRY_MAX_ATTEMPTS,
            delay_seconds=settings.RETRY_DELAY_SECONDS,
        )

    elif backend == "dalle":
        # Production path — retry, no silent fallback
        result = with_retry(
            fn=lambda: _call_dalle(prompt, output_path, style=style),
            label=f"DALL-E 3 image generation (prompt={prompt[:40]!r})",
            max_attempts=settings.RETRY_MAX_ATTEMPTS,
            delay_seconds=settings.RETRY_DELAY_SECONDS,
        )

    else:
        raise RuntimeError(
            f"Unknown VISUAL_BACKEND={backend!r}. "
            "Valid values: 'dalle', 'pollinations', 'placeholder'."
        )

    if not result.exists():
        raise RuntimeError("Image generation produced no output file.")

    logger.info("Image ready (%d bytes).", result.stat().st_size)
    return result
