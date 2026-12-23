#!/usr/bin/env python3
"""Generate extra expression mouth PNGs."""
import os
from PIL import Image, ImageDraw
import sys
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

CHARACTERS = {
    "hero": (74, 144, 217),
    "doctor": (220, 220, 220),
    "scientist": (144, 238, 144),
    "worker": (255, 165, 0),
    "kid": (255, 215, 0),
}

SIZE = 64
BLACK = (0, 0, 0, 255)
WHITE = (255, 255, 255, 255)
RED = (200, 50, 50, 255)
PINK = (255, 150, 150, 255)


def draw_frown(draw, skin):
    # Downward curved mouth
    cx, cy = 32, 36
    draw.arc([cx - 10, cy - 4, cx + 10, cy + 8], start=200, end=340, fill=BLACK, width=2)


def draw_laugh(draw, skin):
    # Wide open mouth with tongue hint
    cx, cy = 32, 34
    draw.ellipse([cx - 12, cy - 6, cx + 12, cy + 8], fill=BLACK)
    draw.ellipse([cx - 10, cy - 4, cx + 10, cy + 6], fill=(60, 0, 0, 255))
    # Teeth top
    draw.rectangle([cx - 8, cy - 5, cx + 8, cy - 2], fill=WHITE)
    # Tongue
    draw.ellipse([cx - 4, cy + 1, cx + 4, cy + 6], fill=RED)


def draw_laughbig(draw, skin):
    # Very wide open mouth
    cx, cy = 32, 33
    draw.ellipse([cx - 14, cy - 8, cx + 14, cy + 12], fill=BLACK)
    draw.ellipse([cx - 12, cy - 6, cx + 12, cy + 10], fill=(60, 0, 0, 255))
    # Teeth top row
    draw.rectangle([cx - 10, cy - 7, cx + 10, cy - 3], fill=WHITE)
    # Teeth bottom row
    draw.rectangle([cx - 8, cy + 6, cx + 8, cy + 10], fill=WHITE)
    # Tongue
    draw.ellipse([cx - 5, cy + 2, cx + 5, cy + 8], fill=RED)


def draw_grint(draw, skin):
    # Grinning showing teeth
    cx, cy = 32, 36
    draw.rectangle([cx - 12, cy - 4, cx + 12, cy + 4], fill=BLACK)
    # Teeth
    for i in range(6):
        tx = cx - 10 + i * 4
        draw.rectangle([tx, cy - 3, tx + 3, cy + 3], fill=WHITE, outline=(180, 180, 180, 255))


def draw_dash(draw, skin):
    # Flat line mouth
    cx, cy = 32, 38
    draw.line([(cx - 8, cy), (cx + 8, cy)], fill=BLACK, width=2)


def draw_shut(draw, skin):
    # Closed mouth, slight curve
    cx, cy = 32, 38
    draw.arc([cx - 6, cy - 2, cx + 6, cy + 2], start=10, end=170, fill=BLACK, width=2)


def draw_frownv(draw, skin):
    # Frown with visible teeth
    cx, cy = 32, 35
    draw.arc([cx - 10, cy - 2, cx + 10, cy + 10], start=200, end=340, fill=BLACK, width=2)
    # Teeth peeking
    draw.rectangle([cx - 6, cy - 1, cx + 6, cy + 2], fill=WHITE, outline=BLACK)


MOUTHS = {
    "frown": draw_frown,
    "laugh": draw_laugh,
    "laughbig": draw_laughbig,
    "grint": draw_grint,
    "dash": draw_dash,
    "shut": draw_shut,
    "frownv": draw_frownv,
}


def main():
    base = os.path.dirname(os.path.abspath(__file__))
    total = 0

    for char, color in CHARACTERS.items():
        mouth_dir = os.path.join(base, char, "mouth")
        os.makedirs(mouth_dir, exist_ok=True)

        for name, draw_fn in MOUTHS.items():
            img = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
            draw = ImageDraw.Draw(img)

            # Skin-colored face circle as background context
            skin_alpha = (*color, 80)
            draw.ellipse([8, 8, 56, 56], fill=skin_alpha)

            draw_fn(draw, color)
            img.save(os.path.join(mouth_dir, f"{name}.png"))
            total += 1

    print(f"Generated {total} extra mouth PNGs across {len(CHARACTERS)} characters")


if __name__ == "__main__":
    main()
