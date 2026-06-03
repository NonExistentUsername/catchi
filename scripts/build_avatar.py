"""Build the Catchi bot avatar.

Pixel-art aesthetic. Edge-to-edge peach fill. Integer-scale rendering (NEAREST
at the final export size — no LANCZOS softening of the sprite). Every pattern
element lives inside the Telegram circle-crop safe zone (radius ≤ 30 from the
center of the 64-pixel design grid).

Run from the repo root:
    poetry run python scripts/build_avatar.py
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw

REPO_ROOT = Path(__file__).resolve().parent.parent
TEXTURES = REPO_ROOT / "catchi" / "entrypoint" / "webapp" / "textures"
OUT_DIR = REPO_ROOT / "catchi" / "entrypoint" / "webapp" / "static"


# ---------- palette (RGBA) ----------
PEACH = (255, 198, 181, 255)           # main background
PEACH_DITHER = (250, 190, 172, 255)    # 1-shade darker for dither band
SPARKLE_BASE = (239, 164, 148, 255)    # darker-peach sparkle arm
SPARKLE_HIGHLIGHT = (255, 232, 220, 255)  # cream highlight at sparkle center
SHADOW = (130, 70, 65, 120)            # warm translucent shadow

NATIVE = 64          # design grid
SAFE_RADIUS = 30     # Telegram circle-crop safe zone
CENTER = (NATIVE // 2, NATIVE // 2)


# ---------- sprite extraction ----------

@dataclass(frozen=True)
class Source:
    relpath: str
    frame_origin: tuple[int, int]
    frame_size: tuple[int, int] = (64, 64)


def load_cat(src: Source) -> Image.Image:
    sheet = Image.open(TEXTURES / src.relpath).convert("RGBA")
    fx, fy = src.frame_origin
    fw, fh = src.frame_size
    frame = sheet.crop((fx, fy, fx + fw, fy + fh))
    bbox = frame.getchannel("A").getbbox()
    return frame.crop(bbox) if bbox else frame


# ---------- composition helpers (all in native 64-pixel units) ----------

def within_safe_zone(x: int, y: int) -> bool:
    dx, dy = x - CENTER[0], y - CENTER[1]
    return dx * dx + dy * dy <= SAFE_RADIUS * SAFE_RADIUS


def draw_sparkle(canvas: Image.Image, cx: int, cy: int) -> None:
    """Pixel-art sparkle: 4-cardinal arms + lighter center pixel."""
    px = canvas.load()
    for dx, dy in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
        x, y = cx + dx, cy + dy
        if 0 <= x < NATIVE and 0 <= y < NATIVE:
            px[x, y] = SPARKLE_BASE
    px[cx, cy] = SPARKLE_HIGHLIGHT


def draw_shadow(canvas: Image.Image, cx: int, feet_y: int, cat_w: int) -> None:
    """Three-row stepped shadow in pure pixel art."""
    d = ImageDraw.Draw(canvas)
    # widest middle row, narrower top/bottom → readable ellipse silhouette
    core_w = max(10, int(cat_w * 0.70))
    inner_w = max(6, int(cat_w * 0.48))

    d.rectangle(
        (cx - core_w // 2, feet_y, cx + core_w // 2 - 1, feet_y),
        fill=SHADOW,
    )
    d.rectangle(
        (cx - inner_w // 2, feet_y + 1, cx + inner_w // 2 - 1, feet_y + 1),
        fill=SHADOW,
    )


def draw_dither_band(canvas: Image.Image) -> None:
    """Single subtle 1-pixel dither band across the middle — a whisper of
    texture so the background doesn't feel like a flat swatch at full size."""
    px = canvas.load()
    band_y = 21  # just above the cat's shoulders
    for x in range(0, NATIVE, 2):  # every other pixel
        if within_safe_zone(x, band_y):
            px[x, band_y] = PEACH_DITHER


# ---------- main composition ----------

def build(cat_native: Image.Image) -> Image.Image:
    canvas = Image.new("RGBA", (NATIVE, NATIVE), PEACH)

    draw_dither_band(canvas)

    # Sparkles arranged around the cat's head — all inside the safe zone.
    sparkle_positions = [
        (13, 10),   # upper-left
        (32, 5),    # top-center, above ears
        (51, 10),   # upper-right
        (6, 26),    # left flank
        (58, 26),   # right flank (tail side)
    ]
    for x, y in sparkle_positions:
        if within_safe_zone(x, y):
            draw_sparkle(canvas, x, y)

    # Cat — bottom-anchored, horizontally centered.
    cat_w, cat_h = cat_native.size
    cx = NATIVE // 2
    cat_top = NATIVE - cat_h - 3       # 3px below = room for shadow + margin
    canvas.alpha_composite(cat_native, (cx - cat_w // 2, cat_top))

    # Shadow under the feet (drawn AFTER the cat so it visually touches).
    draw_shadow(canvas, cx=cx, feet_y=NATIVE - 3, cat_w=cat_w)

    return canvas


def upscale_nearest(img: Image.Image, target: int) -> Image.Image:
    assert target % NATIVE == 0, f"{target} must be integer multiple of {NATIVE}"
    return img.resize((target, target), resample=Image.Resampling.NEAREST)


# ---------- variants ----------

VARIANTS = {
    "orange": Source("Pochi/AllCatsOrange.png", (0, 0)),
    "black": Source("Pochi/AllCatsBlack.png", (0, 0)),
    "cream": Source("Pochi/Sprites/Chilling.png", (0, 0)),
}


def save(img_native: Image.Image, stem: str, sizes: tuple[int, ...] = (512, 640)) -> None:
    for size in sizes:
        out = upscale_nearest(img_native, size)
        suffix = "" if size == sizes[0] else f"-{size}"
        path = OUT_DIR / f"{stem}{suffix}.png"
        out.save(path, format="PNG", optimize=True)
        print(f"Wrote {path.relative_to(REPO_ROOT)} ({size}×{size})")


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    # Primary: orange cat with direct-forward gaze
    save(build(load_cat(VARIANTS["orange"])), "bot-avatar")

    # Alternates
    save(build(load_cat(VARIANTS["black"])), "bot-avatar-black")
    save(build(load_cat(VARIANTS["cream"])), "bot-avatar-cream")


if __name__ == "__main__":
    main()
