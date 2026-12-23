#!/usr/bin/env python3
"""Generate expanded eye PNGs for all cartoon characters.

Result: 560 total (112 per character × 5 characters).
16 expressions × 7 variants each (b0×3gazes + b5×3gazes + b10×c only).
Skips files that already exist.
"""

import os
from pathlib import Path
import sys
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

try:
    from PIL import Image, ImageDraw
except ImportError:
    import subprocess, sys
    subprocess.check_call([sys.executable, "-m", "pip", "install", "Pillow", "-q"])
    from PIL import Image, ImageDraw

BASE = Path(__file__).parent

CHARACTERS = {
    "hero":      {"iris": (74, 144, 217),  "skin": (255, 220, 185), "white": (255, 255, 255)},
    "doctor":    {"iris": (100, 100, 100), "skin": (240, 210, 180), "white": (255, 255, 255)},
    "scientist": {"iris": (60, 160, 60),   "skin": (220, 200, 170), "white": (255, 255, 255)},
    "worker":    {"iris": (180, 120, 40),  "skin": (200, 160, 130), "white": (255, 255, 255)},
    "kid":       {"iris": (80, 60, 40),    "skin": (255, 230, 200), "white": (255, 255, 255)},
}

EXPRESSIONS = {
    # name: (eye_height_factor, pupil_size_factor, brow_angle, brow_offset_y, lid_droop_top, lid_droop_bottom, asymmetry)
    # eye_height_factor: 1.0 = normal, >1 = taller, <1 = squished
    # pupil_size_factor: 1.0 = normal
    # brow_angle: degrees rotation of brow line (positive = angry inner up)
    # brow_offset_y: pixels to shift brow (negative = higher)
    # lid_droop_top: 0-1 how much top lid covers eye
    # lid_droop_bottom: 0-1 how much bottom lid rises
    # asymmetry: 0 = symmetric, >0 = right eye different scale
    "neutral":    (1.0, 1.0,  0,  0, 0.0, 0.0, 0.0),
    "doubt":      (0.85, 1.0, 8, -1, 0.1, 0.0, 0.15),
    "shock":      (1.5, 1.4,  0, -4, 0.0, 0.0, 0.0),
    "happy":      (0.7, 0.9,  0,  0, 0.0, 0.2, 0.0),
    "sly":        (0.6, 0.8, 5,  0, 0.2, 0.0, 0.1),
    "smug":       (0.75, 1.0, 3, -1, 0.15, 0.0, 0.1),
    "wide":       (1.3, 1.2,  0, -3, 0.0, 0.0, 0.0),
    "winkl":      (1.0, 1.0,  0,  0, 0.0, 0.0, 0.0),  # left eye closed
    "winkr":      (1.0, 1.0,  0,  0, 0.0, 0.0, 0.0),  # right eye closed
    "angry":      (0.7, 0.9, 15, -2, 0.15, 0.1, 0.0),
    "sad":        (0.85, 1.0, -10, 2, 0.1, 0.0, 0.0),
    "scared":     (1.4, 1.3, -5, -3, 0.0, 0.0, 0.05),
    "confused":   (1.0, 1.0,  5, -1, 0.05, 0.0, 0.25),
    "sleepy":     (0.5, 0.8,  0,  2, 0.4, 0.1, 0.0),
    "determined": (0.8, 1.1,  8, -2, 0.1, 0.05, 0.0),
    "surprised":  (1.2, 1.15, -2, -2, 0.0, 0.0, 0.0),
}

BLINK_LEVELS = {
    "b0":  0.0,   # fully open
    "b5":  0.5,   # half closed
    "b10": 1.0,   # fully closed
}

GAZES = {"l": -6, "c": 0, "r": 6}  # pixel offset for iris

SIZE = 64
EYE_CX_LEFT = 20
EYE_CX_RIGHT = 44
EYE_CY = 30
BASE_EYE_W = 11
BASE_EYE_H = 9
BASE_PUPIL_R = 3
BROW_Y = 18


def draw_single_eye(draw, cx, cy, eye_w, eye_h, pupil_r, gaze_offset,
                     blink_factor, lid_droop_top, lid_droop_bottom,
                     iris_color, skin_color, white_color, is_closed=False):
    """Draw one eye at given center."""
    # Apply blink: squeeze height
    effective_h = eye_h * (1.0 - blink_factor)
    if effective_h < 1:
        # Eye fully closed - draw a line
        draw.line([(cx - eye_w, cy), (cx + eye_w, cy)], fill=skin_color, width=2)
        return

    # Eye white (ellipse)
    bbox = [cx - eye_w, cy - effective_h, cx + eye_w, cy + effective_h]
    draw.ellipse(bbox, fill=white_color, outline=(40, 40, 40), width=1)

    if is_closed:
        draw.line([(cx - eye_w, cy), (cx + eye_w, cy)], fill=(40, 40, 40), width=2)
        return

    # Top lid droop
    if lid_droop_top > 0:
        lid_h = int(effective_h * 2 * lid_droop_top)
        lid_bbox = [cx - eye_w - 1, cy - effective_h - 1, cx + eye_w + 1, cy - effective_h + lid_h]
        draw.rectangle(lid_bbox, fill=skin_color)

    # Bottom lid rise
    if lid_droop_bottom > 0:
        lid_h = int(effective_h * 2 * lid_droop_bottom)
        lid_bbox = [cx - eye_w - 1, cy + effective_h - lid_h, cx + eye_w + 1, cy + effective_h + 1]
        draw.rectangle(lid_bbox, fill=skin_color)

    # Iris
    iris_cx = cx + gaze_offset
    iris_r = min(pupil_r + 2, eye_w - 1)
    # Clamp iris inside eye
    iris_cx = max(cx - eye_w + iris_r + 1, min(cx + eye_w - iris_r - 1, iris_cx))
    draw.ellipse([iris_cx - iris_r, cy - iris_r, iris_cx + iris_r, cy + iris_r],
                 fill=iris_color)

    # Pupil
    pr = max(1, pupil_r - 1)
    draw.ellipse([iris_cx - pr, cy - pr, iris_cx + pr, cy + pr], fill=(10, 10, 10))

    # Highlight
    draw.ellipse([iris_cx - pr + 1, cy - pr, iris_cx - pr + 3, cy - pr + 2],
                 fill=(255, 255, 255))


def draw_brow(draw, cx, cy, angle, skin_color):
    """Draw eyebrow above eye."""
    import math
    brow_len = 10
    rad = math.radians(angle)
    x1 = cx - brow_len * math.cos(rad)
    y1 = cy - brow_len * math.sin(rad)
    x2 = cx + brow_len * math.cos(rad)
    y2 = cy + brow_len * math.sin(rad)
    # Darker shade for brow
    brow_color = tuple(max(0, c - 60) for c in skin_color)
    draw.line([(x1, y1), (x2, y2)], fill=brow_color, width=2)


def generate_eye_png(char_name, expression, blink_key, gaze_key, output_path):
    """Generate a single eye PNG."""
    char = CHARACTERS[char_name]
    expr = EXPRESSIONS[expression]
    blink_factor = BLINK_LEVELS[blink_key]
    gaze_offset = GAZES[gaze_key]

    eye_h_factor, pupil_factor, brow_angle, brow_offset, lid_top, lid_bot, asymmetry = expr

    img = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    eye_w = BASE_EYE_W
    eye_h = int(BASE_EYE_H * eye_h_factor)
    pupil_r = int(BASE_PUPIL_R * pupil_factor)

    # Combined blink (expression blink + animation blink)
    total_blink = blink_factor

    # Left eye
    left_closed = (expression == "winkl")
    left_h = eye_h
    left_blink = 1.0 if left_closed else total_blink

    # Right eye
    right_closed = (expression == "winkr")
    right_h = eye_h
    right_blink = 1.0 if right_closed else total_blink

    # Asymmetry (confused expression makes right eye slightly different)
    if asymmetry > 0:
        right_h = int(eye_h * (1.0 + asymmetry))

    # Draw left eye
    draw_single_eye(draw, EYE_CX_LEFT, EYE_CY, eye_w, left_h, pupil_r,
                    gaze_offset, left_blink, lid_top, lid_bot,
                    char["iris"], char["skin"], char["white"],
                    is_closed=left_closed)

    # Draw right eye
    draw_single_eye(draw, EYE_CX_RIGHT, EYE_CY, eye_w, right_h, pupil_r,
                    gaze_offset, right_blink, lid_top, lid_bot,
                    char["iris"], char["skin"], char["white"],
                    is_closed=right_closed)

    # Brows
    brow_y = BROW_Y + brow_offset
    if total_blink < 0.9:  # Don't draw brows when eyes fully closed
        draw_brow(draw, EYE_CX_LEFT, brow_y, brow_angle, char["skin"])
        draw_brow(draw, EYE_CX_RIGHT, brow_y, -brow_angle, char["skin"])

    output_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(str(output_path))


def main():
    created = 0
    skipped = 0

    for char_name in CHARACTERS:
        eyes_dir = BASE / char_name / "eyes"

        for expr_name in EXPRESSIONS:
            for blink_key in BLINK_LEVELS:
                if blink_key == "b10":
                    # Fully closed: only center gaze (no iris visible)
                    gazes_to_gen = ["c"]
                else:
                    gazes_to_gen = list(GAZES.keys())

                for gaze_key in gazes_to_gen:
                    filename = f"{expr_name}_{blink_key}_{gaze_key}.png"
                    output_path = eyes_dir / filename

                    if output_path.exists():
                        skipped += 1
                        continue

                    generate_eye_png(char_name, expr_name, blink_key, gaze_key, output_path)
                    created += 1

    total = created + skipped
    print(f"Created: {created}")
    print(f"Skipped (existing): {skipped}")
    print(f"Total eye PNGs: {total}")


if __name__ == "__main__":
    main()
