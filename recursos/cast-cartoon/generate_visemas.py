#!/usr/bin/env python3
"""Generate cartoon visema PNGs for lip sync animation.

Creates 5 characters × 13 visemas = 65 PNG sprites (256×256) using Pillow.
Each character has distinct skin tone, head color (hat/accessory), and
mouth shapes matching standard visema phoneme groups for Spanish.

Usage: python3 generate_visemas.py [--outdir cast-cartoon/]
"""
import argparse
import json
import math
from pathlib import Path
import sys
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

try:
    from PIL import Image, ImageDraw
except ImportError:
    import sys
    sys.exit("pip install pillow")

SIZE = 256
CENTER = SIZE // 2
HEAD_R = 90
EYE_R = 8
EYE_Y = CENTER - 25
EYE_SPREAD = 30
MOUTH_Y = CENTER + 30

CHARACTERS = {
    "hero":      {"skin": (139, 105, 20),  "hat": (74, 144, 217),  "hat_type": "cap"},
    "doctor":    {"skin": (212, 165, 116), "hat": (255, 255, 255), "hat_type": "band"},
    "scientist": {"skin": (245, 214, 184), "hat": (144, 238, 144), "hat_type": "goggles"},
    "worker":    {"skin": (196, 154, 108), "hat": (255, 165, 0),   "hat_type": "hardhat"},
    "kid":       {"skin": (232, 196, 154), "hat": (255, 215, 0),   "hat_type": "cap"},
}


def draw_base_head(draw, skin, hat_color, hat_type):
    """Draw the head, eyes, and accessory. Mouth is drawn separately per visema."""
    # Head circle
    draw.ellipse(
        [CENTER - HEAD_R, CENTER - HEAD_R, CENTER + HEAD_R, CENTER + HEAD_R],
        fill=skin, outline=(60, 60, 60), width=2
    )
    # Eyes
    for sign in (-1, 1):
        ex = CENTER + sign * EYE_SPREAD
        draw.ellipse(
            [ex - EYE_R, EYE_Y - EYE_R, ex + EYE_R, EYE_Y + EYE_R],
            fill=(44, 44, 44)
        )
        # Eye highlight
        draw.ellipse(
            [ex - 3, EYE_Y - 5, ex + 1, EYE_Y - 1],
            fill=(255, 255, 255)
        )
    # Accessory
    if hat_type == "cap":
        draw.arc(
            [CENTER - HEAD_R - 5, CENTER - HEAD_R - 30,
             CENTER + HEAD_R + 5, CENTER - HEAD_R + 50],
            180, 0, fill=hat_color, width=18
        )
        # Brim
        draw.rectangle(
            [CENTER - 10, CENTER - HEAD_R + 5, CENTER + HEAD_R + 15, CENTER - HEAD_R + 15],
            fill=hat_color
        )
    elif hat_type == "band":
        # Headband (doctor)
        draw.arc(
            [CENTER - HEAD_R, CENTER - HEAD_R,
             CENTER + HEAD_R, CENTER + HEAD_R],
            200, 340, fill=hat_color, width=10
        )
        # Circle on forehead
        draw.ellipse(
            [CENTER - 8, CENTER - HEAD_R + 10, CENTER + 8, CENTER - HEAD_R + 26],
            fill=(200, 200, 200), outline=(150, 150, 150)
        )
    elif hat_type == "goggles":
        # Goggle strap
        draw.arc(
            [CENTER - HEAD_R - 2, CENTER - HEAD_R - 2,
             CENTER + HEAD_R + 2, CENTER + HEAD_R + 2],
            200, 340, fill=hat_color, width=6
        )
        # Goggle lenses
        for sign in (-1, 1):
            gx = CENTER + sign * EYE_SPREAD
            draw.ellipse(
                [gx - EYE_R - 6, EYE_Y - EYE_R - 6,
                 gx + EYE_R + 6, EYE_Y + EYE_R + 6],
                outline=hat_color, width=3
            )
    elif hat_type == "hardhat":
        draw.arc(
            [CENTER - HEAD_R - 8, CENTER - HEAD_R - 35,
             CENTER + HEAD_R + 8, CENTER - HEAD_R + 50],
            180, 0, fill=hat_color, width=22
        )
        # Brim all around
        draw.arc(
            [CENTER - HEAD_R - 15, CENTER - HEAD_R + 5,
             CENTER + HEAD_R + 15, CENTER - HEAD_R + 25],
            180, 0, fill=hat_color, width=6
        )


def draw_mouth(draw, visema, skin):
    """Draw mouth shape for given visema."""
    mx, my = CENTER, MOUTH_Y
    lip_color = (180, 80, 80)
    teeth_color = (245, 245, 240)
    tongue_color = (200, 100, 100)
    dark = (60, 40, 40)

    if visema == "sil":
        # Closed mouth - simple line
        draw.line([(mx - 18, my), (mx + 18, my)], fill=lip_color, width=3)

    elif visema == "PP":
        # Lips pressed together (p, b, m)
        draw.line([(mx - 20, my), (mx + 20, my)], fill=lip_color, width=5)
        # Slight bulge
        draw.arc([mx - 20, my - 4, mx + 20, my + 6], 0, 180, fill=lip_color, width=2)

    elif visema == "FF":
        # Upper teeth on lower lip (f, v)
        draw.arc([mx - 16, my - 8, mx + 16, my + 8], 0, 180, fill=dark, width=1)
        draw.rectangle([mx - 14, my - 6, mx + 14, my], fill=teeth_color)
        draw.line([(mx - 16, my + 2), (mx + 16, my + 2)], fill=lip_color, width=3)

    elif visema == "TH":
        # Tongue tip visible between teeth
        draw.ellipse([mx - 14, my - 8, mx + 14, my + 10], fill=dark)
        draw.rectangle([mx - 10, my - 5, mx + 10, my - 1], fill=teeth_color)
        draw.ellipse([mx - 6, my, mx + 6, my + 6], fill=tongue_color)

    elif visema == "DD":
        # Slightly open, tongue behind teeth (d, t, n, l)
        draw.ellipse([mx - 16, my - 6, mx + 16, my + 10], fill=dark)
        draw.rectangle([mx - 12, my - 4, mx + 12, my], fill=teeth_color)
        draw.arc([mx - 16, my - 6, mx + 16, my + 10], 0, 180, fill=lip_color, width=2)

    elif visema == "kk":
        # Back of tongue raised, mouth slightly open (k, g)
        draw.ellipse([mx - 14, my - 5, mx + 14, my + 10], fill=dark)
        draw.arc([mx - 14, my - 5, mx + 14, my + 10], 180, 0, fill=lip_color, width=2)
        draw.arc([mx - 14, my - 5, mx + 14, my + 10], 0, 180, fill=lip_color, width=2)

    elif visema == "CH":
        # Wide with teeth showing (ch, j, sh)
        draw.ellipse([mx - 20, my - 6, mx + 20, my + 10], fill=dark)
        draw.rectangle([mx - 16, my - 4, mx + 16, my + 1], fill=teeth_color)
        draw.arc([mx - 20, my - 6, mx + 20, my + 10], 180, 0, fill=lip_color, width=2)
        draw.arc([mx - 20, my - 6, mx + 20, my + 10], 0, 180, fill=lip_color, width=2)

    elif visema == "SS":
        # Teeth together, narrow slit (s, z)
        draw.rectangle([mx - 16, my - 3, mx + 16, my + 3], fill=teeth_color,
                        outline=lip_color, width=2)

    elif visema == "nn":
        # Slightly open, neutral
        draw.ellipse([mx - 12, my - 4, mx + 12, my + 6], fill=dark)
        draw.arc([mx - 12, my - 4, mx + 12, my + 6], 180, 0, fill=lip_color, width=2)
        draw.arc([mx - 12, my - 4, mx + 12, my + 6], 0, 180, fill=lip_color, width=2)

    elif visema == "RR":
        # Rounded small opening (r)
        draw.ellipse([mx - 8, my - 6, mx + 8, my + 8], fill=dark,
                      outline=lip_color, width=3)

    elif visema == "aa":
        # Wide open (a)
        draw.ellipse([mx - 20, my - 10, mx + 20, my + 16], fill=dark,
                      outline=lip_color, width=3)
        draw.rectangle([mx - 14, my - 7, mx + 14, my - 2], fill=teeth_color)
        draw.ellipse([mx - 10, my + 4, mx + 10, my + 12], fill=tongue_color)

    elif visema == "OO":
        # Rounded open (o, u)
        draw.ellipse([mx - 10, my - 8, mx + 10, my + 10], fill=dark,
                      outline=lip_color, width=3)

    elif visema == "EE":
        # Wide smile (e, i)
        draw.arc([mx - 22, my - 6, mx + 22, my + 12], 0, 180, fill=lip_color, width=3)
        draw.rectangle([mx - 16, my - 2, mx + 16, my + 3], fill=teeth_color)


def generate_all(outdir: Path):
    visemas = ["sil", "PP", "FF", "TH", "DD", "kk", "CH", "SS", "nn", "RR", "aa", "OO", "EE"]
    outdir.mkdir(parents=True, exist_ok=True)
    count = 0

    for char_name, char_data in CHARACTERS.items():
        for vis in visemas:
            img = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
            draw = ImageDraw.Draw(img)
            draw_base_head(draw, char_data["skin"], char_data["hat"], char_data["hat_type"])
            draw_mouth(draw, vis, char_data["skin"])
            fname = f"{char_name}_{vis}.png"
            img.save(outdir / fname)
            count += 1

    print(f"Generated {count} visema PNGs in {outdir}")
    return count


def main():
    ap = argparse.ArgumentParser(description="Generate cartoon visema sprites")
    ap.add_argument("--outdir", default=str(Path(__file__).parent),
                    help="Output directory for PNGs")
    args = ap.parse_args()
    outdir = Path(args.outdir)
    generate_all(outdir)


if __name__ == "__main__":
    main()
