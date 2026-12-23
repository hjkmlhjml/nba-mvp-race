#!/usr/bin/env python3
"""Generate the 1200x630 OG card from the site tokens (self-made image, no stock assets)."""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent
FONTS = ROOT / "assets-src" / "fonts"
OUT = ROOT / "site" / "og.png"

W, H = 1200, 630
BG = "#f4f2ec"
INK = "#17160f"
MUTED = "#56544a"
ACCENT = "#b03a12"
LINE = "#d4d0c4"


def font(name: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONTS / name), size)


img = Image.new("RGB", (W, H), BG)
d = ImageDraw.Draw(img)
pad = 72

d.text((pad, pad), "2026-27 NBA MVP race", font=font("JetBrainsMono-Regular.ttf", 22), fill=ACCENT)

headline = font("PublicSans-Medium.ttf", 92)
y = 132
for line in ["The MVP race,", "scored."]:
    d.text((pad, y), line, font=headline, fill=INK)
    y += 102

y += 24
d.line((pad, y, W - pad, y), fill=LINE, width=2)

y += 36
d.text((pad, y), "Every player. One formula. Six percentiles and games played.",
       font=font("PublicSans-Regular.ttf", 28), fill=INK)
y += 48
d.text((pad, y), "Scoring · Creation · Defense · Rebounding · Impact · Team success × Availability",
       font=font("JetBrainsMono-Regular.ttf", 20), fill=MUTED)

OUT.parent.mkdir(parents=True, exist_ok=True)
img.save(OUT, "PNG", optimize=True)
print("wrote", OUT, OUT.stat().st_size, "bytes")
