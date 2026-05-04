"""
Visual Service — generates a scene image from a visual prompt.

Provider selection is controlled by VISUAL_BACKEND in .env:

    "dalle"       — OpenAI DALL-E 3 (production)
                    Retries up to RETRY_MAX_ATTEMPTS on failure.
                    Raises on exhaustion — NO silent fallback.
                    Requires: pip install openai==1.30.1 httpx==0.27.0
                    Requires: VISUAL_API_KEY set to your OpenAI key

    "placeholder" — Pillow-based local generator (dev/test only)
                    Renders the prompt text onto a coloured background.
                    Clearly watermarked. Never use in production.

    "pillow"      — Alias for "placeholder" (backwards compat).

Public interface (never changes regardless of backend):
    generate_image(prompt: str, output_path: Path) -> Path
"""

import hashlib
import logging
import textwrap
from pathlib import Path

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

    # Append style hint to the prompt if provided
    style_map = {
        "cinematic":    "cinematic photography, dramatic lighting, film grain",
        "minimalist":   "minimalist design, clean lines, simple composition, white space",
        "vibrant":      "vibrant colors, high saturation, energetic composition",
        "professional": "professional photography, corporate style, clean and polished",
    }
    enhanced_prompt = prompt
    if style and style in style_map:
        enhanced_prompt = f"{prompt}. Style: {style_map[style]}."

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


# 12 visually distinct dark background colours — prompt hash selects one
_PALETTE: list[tuple[int, int, int]] = [
    (15,  30,  60),   # deep navy
    (30,  15,  60),   # deep purple
    (15,  50,  40),   # dark teal
    (60,  20,  20),   # dark crimson
    (20,  50,  20),   # dark forest
    (50,  35,  10),   # dark amber
    (10,  40,  60),   # dark ocean
    (45,  15,  45),   # dark magenta
    (20,  20,  50),   # dark indigo
    (50,  25,  10),   # dark rust
    (10,  45,  45),   # dark cyan
    (40,  40,  10),   # dark olive
]
_ACCENT_OFFSET = 160


def _prompt_to_colours(prompt: str) -> tuple[tuple[int, int, int], tuple[int, int, int]]:
    digest = int(hashlib.md5(prompt.encode()).hexdigest(), 16)
    bg = _PALETTE[digest % len(_PALETTE)]
    accent = tuple(min(255, c + _ACCENT_OFFSET) for c in bg)
    return bg, accent  # type: ignore[return-value]


def _generate_placeholder(prompt: str, output_path: Path) -> Path:
    """
    DEV/TEST ONLY — render a Pillow image with the prompt text on screen.

    Output is watermarked "DEV PLACEHOLDER — NOT FOR PRODUCTION" so it
    cannot be mistaken for real AI-generated imagery.
    """
    Image, ImageDraw, ImageFont = _require_pillow()

    w, h = settings.VIDEO_WIDTH, settings.VIDEO_HEIGHT
    bg_colour, accent_colour = _prompt_to_colours(prompt)

    img = Image.new("RGB", (w, h), color=bg_colour)
    draw = ImageDraw.Draw(img)

    border = 6
    draw.rectangle([border, border, w - border, h - border], outline=accent_colour, width=border)

    def _load_font(size: int):
        candidates = [
            "/System/Library/Fonts/Helvetica.ttc",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        ]
        from PIL import ImageFont as IF
        for path in candidates:
            try:
                return IF.truetype(path, size)
            except OSError:
                continue
        return IF.load_default()

    font_large = _load_font(42)
    font_tiny  = _load_font(20)

    lines = textwrap.wrap(prompt, width=52)
    line_height = 52
    total_text_height = len(lines) * line_height
    y_start = (h - total_text_height) // 2 - 20

    for i, line in enumerate(lines):
        bbox = draw.textbbox((0, 0), line, font=font_large)
        text_w = bbox[2] - bbox[0]
        x = (w - text_w) // 2
        y = y_start + i * line_height
        draw.text((x + 2, y + 2), line, fill=(0, 0, 0, 128), font=font_large)
        draw.text((x, y), line, fill=accent_colour, font=font_large)

    # Prominent watermark — makes it impossible to confuse with real output
    watermark = "DEV PLACEHOLDER — NOT FOR PRODUCTION"
    wm_bbox = draw.textbbox((0, 0), watermark, font=font_tiny)
    wm_w = wm_bbox[2] - wm_bbox[0]
    draw.text(
        ((w - wm_w) // 2, h - 40),
        watermark,
        fill=(220, 60, 60),
        font=font_tiny,
    )

    output_path = output_path.with_suffix(".png")
    img.save(output_path)
    return output_path


# ---------------------------------------------------------------------------
# Public interface
# ---------------------------------------------------------------------------

def generate_image(prompt: str, output_path: Path, style: str | None = None) -> Path:
    """
    Generate a scene image for *prompt* and write it to *output_path*.

    Behaviour by backend:
      - "placeholder" / "pillow":
            Renders locally via Pillow. No retry. Never fails silently.
      - "dalle":
            Calls DALL-E 3 with up to RETRY_MAX_ATTEMPTS retries.
            If all attempts fail, raises RuntimeError — NO fallback to placeholder.

    Args:
        prompt:      Visual description of the scene.
        output_path: Destination path (extension forced to .png).
        style:       Optional visual style hint (cinematic, minimalist, vibrant, professional).

    Returns:
        The resolved path to the generated PNG.

    Raises:
        EnvironmentError: If a required package is not installed or API key missing.
        RuntimeError:     If image generation fails after all retry attempts.
    """
    backend = settings.VISUAL_BACKEND.lower()
    output_path = output_path.with_suffix(".png")

    logger.info(
        "Generating image: backend=%r, style=%r, prompt=%r → %s",
        backend, style, prompt[:60], output_path.name,
    )

    if backend in ("placeholder", "pillow"):
        # Dev path — direct call, no retry
        try:
            result = _generate_placeholder(prompt, output_path)
        except EnvironmentError:
            raise
        except Exception as exc:
            raise RuntimeError(f"Placeholder image generation failed: {exc}") from exc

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
            "Valid values: 'dalle', 'placeholder'."
        )

    if not result.exists():
        raise RuntimeError("Image generation produced no output file.")

    logger.info("Image ready (%d bytes).", result.stat().st_size)
    return result
