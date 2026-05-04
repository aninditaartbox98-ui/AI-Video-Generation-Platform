"""
Utility script — generates a simple default background image (background.png)
in the assets/ folder so the API works out of the box without any manual assets.

Run once before starting the server:
    python scripts/create_default_bg.py
"""

from pathlib import Path

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:
    raise SystemExit("Pillow is required: pip install Pillow")

ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"
ASSETS_DIR.mkdir(parents=True, exist_ok=True)

OUTPUT = ASSETS_DIR / "background.png"
WIDTH, HEIGHT = 1280, 720

# Dark gradient-style background
img = Image.new("RGB", (WIDTH, HEIGHT), color=(18, 18, 30))
draw = ImageDraw.Draw(img)

# Simple decorative rectangle border
draw.rectangle([40, 40, WIDTH - 40, HEIGHT - 40], outline=(80, 80, 160), width=3)

# Watermark text
try:
    font = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 48)
    small_font = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 24)
except OSError:
    font = ImageFont.load_default()
    small_font = font

title = "AI Video Generator"
tw = draw.textlength(title, font=font)
draw.text(((WIDTH - tw) / 2, HEIGHT / 2 - 40), title, fill=(200, 200, 255), font=font)

subtitle = "MVP — Step 1"
sw = draw.textlength(subtitle, font=small_font)
draw.text(((WIDTH - sw) / 2, HEIGHT / 2 + 30), subtitle, fill=(120, 120, 180), font=small_font)

img.save(OUTPUT)
print(f"Background image saved → {OUTPUT}")
