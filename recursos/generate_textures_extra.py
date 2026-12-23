#!/usr/bin/env python3
"""Genera 2 texturas procedurales extra (en total, 15 texturas propias)."""
from pathlib import Path
import sys
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

try:
    from PIL import Image, ImageDraw
except ImportError:
    raise SystemExit("pip install Pillow")

BASE = Path(__file__).parent
TEX = BASE / "textures"
SIZE = 256


def save(img, name):
    d = TEX / name
    d.mkdir(parents=True, exist_ok=True)
    img.save(d / f"{name}_diff.png")
    print(f"  {name}: {img.size[0]}x{img.size[1]}")


def brick_lo():
    img = Image.new("RGB", (SIZE, SIZE), (160, 82, 45))
    draw = ImageDraw.Draw(img)
    bw, bh = 32, 16
    mortar = (120, 110, 100)
    for row in range(SIZE // bh):
        y = row * bh
        offset = (bw // 2) if row % 2 else 0
        draw.line([(0, y), (SIZE, y)], fill=mortar, width=2)
        for col in range(-1, SIZE // bw + 2):
            x = col * bw + offset
            draw.line([(x, y), (x, y + bh)], fill=mortar, width=2)
    save(img, "brick_lo")


def wood_dark():
    img = Image.new("RGB", (SIZE, SIZE), (74, 42, 10))
    draw = ImageDraw.Draw(img)
    import random
    random.seed(99)
    for i in range(12):
        x = random.randint(0, SIZE)
        c = random.randint(55, 85)
        draw.line([(x, 0), (x + random.randint(-10, 10), SIZE)],
                  fill=(c, c // 2, c // 4), width=random.randint(1, 3))
    save(img, "wood_dark")


if __name__ == "__main__":
    brick_lo()
    wood_dark()
    total = len(list(TEX.glob("*/*_diff.png")))
    print(f"Total textures: {total}")
