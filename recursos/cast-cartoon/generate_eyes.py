#!/usr/bin/env python3
"""Generate eye expression PNGs named {expr}_b{blink}_{gaze}.png"""
import os, math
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

# Gaze offsets for pupil (pixels from center of eye)
GAZE = {"l": -6, "c": 0, "r": 6}

# Blink squash factor (1.0 = fully open, 0.0 = closed)
BLINK = {"b0": 1.0, "b5": 0.4, "b10": 0.05}

# Expression definitions: (eye_radius, brow_angle, brow_offset_y, pupil_size, squint_factor)
# squint_factor further multiplies vertical radius
EXPRESSIONS = {
    "neutral": {"radius": 8, "brow_angle": 0, "brow_dy": -4, "pupil": 3, "squint": 1.0},
    "doubt":   {"radius": 8, "brow_angle": 15, "brow_dy": -5, "pupil": 3, "squint": 0.85},
    "shock":   {"radius": 12, "brow_angle": 0, "brow_dy": -8, "pupil": 2, "squint": 1.0},
    "happy":   {"radius": 7, "brow_angle": -5, "brow_dy": -3, "pupil": 3, "squint": 0.5},
    "sly":     {"radius": 7, "brow_angle": 10, "brow_dy": -3, "pupil": 3, "squint": 0.45},
    "smug":    {"radius": 8, "brow_angle": 8, "brow_dy": -4, "pupil": 3, "squint": 0.6},
    "wide":    {"radius": 11, "brow_angle": 0, "brow_dy": -7, "pupil": 4, "squint": 1.0},
    "winkl":   {"radius": 8, "brow_angle": 0, "brow_dy": -4, "pupil": 3, "squint": 1.0, "wink": "left"},
    "winkr":   {"radius": 8, "brow_angle": 0, "brow_dy": -4, "pupil": 3, "squint": 1.0, "wink": "right"},
}

# Which combos to generate (expression -> list of (blink, gaze))
COMBOS = {
    "neutral": [("b0", g) for g in "lcr"] + [("b5", g) for g in "lcr"],
    "doubt":   [("b0", g) for g in "lcr"] + [("b5", g) for g in "lcr"],
    "shock":   [("b0", g) for g in "lcr"] + [("b5", g) for g in "lcr"],
    "happy":   [("b0", "l"), ("b0", "c")],
    "sly":     [("b0", g) for g in "lcr"],
    "smug":    [("b5", g) for g in "lcr"],
    "wide":    [("b0", g) for g in "lcr"],
    "winkl":   [("b0", g) for g in "lcr"] + [("b5", g) for g in "lcr"],
    "winkr":   [("b0", g) for g in "lcr"] + [("b5", g) for g in "lcr"],
}


def draw_single_eye(draw, cx, cy, expr, blink_val, gaze_px, iris_color, is_wink_shut=False):
    e = EXPRESSIONS[expr]
    r = e["radius"]
    squish = e["squint"] * blink_val

    if is_wink_shut:
        squish = 0.05

    ry = max(1, int(r * squish))
    rx = r

    # Eye white (ellipse)
    draw.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=WHITE, outline=BLACK, width=1)

    if squish > 0.15:
        # Iris
        iris_r = e["pupil"] + 1
        ix = cx + gaze_px
        iy = cy
        ir_y = max(1, int(iris_r * min(1.0, squish * 1.5)))
        draw.ellipse([ix - iris_r, iy - ir_y, ix + iris_r, iy + ir_y],
                     fill=(*iris_color, 255), outline=BLACK, width=1)
        # Pupil
        pr = max(1, e["pupil"] - 1)
        pr_y = max(1, int(pr * min(1.0, squish * 1.5)))
        draw.ellipse([ix - pr, iy - pr_y, ix + pr, iy + pr_y], fill=BLACK)
        # Highlight
        draw.ellipse([ix - pr + 1, iy - pr_y, ix - pr + 3, iy - pr_y + 2], fill=WHITE)

    # Brow
    brow_a = e["brow_angle"]
    brow_dy = e["brow_dy"]
    brow_len = rx + 2
    rad = math.radians(brow_a)
    bx1 = cx - brow_len
    bx2 = cx + brow_len
    by1 = cy + brow_dy - int(math.sin(rad) * brow_len)
    by2 = cy + brow_dy + int(math.sin(rad) * brow_len)
    draw.line([(bx1, by1), (bx2, by2)], fill=BLACK, width=2)


def generate_eye_png(char_name, iris_color, expr, blink_key, gaze_key):
    img = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    blink_val = BLINK[blink_key]
    gaze_px = GAZE[gaze_key]
    e = EXPRESSIONS[expr]

    # Two eyes, spaced apart
    left_cx, right_cx = 20, 44
    eye_cy = 32

    wink_side = e.get("wink")

    left_shut = (wink_side == "left")
    right_shut = (wink_side == "right")

    draw_single_eye(draw, left_cx, eye_cy, expr, blink_val, gaze_px, iris_color, is_wink_shut=left_shut)
    draw_single_eye(draw, right_cx, eye_cy, expr, blink_val, gaze_px, iris_color, is_wink_shut=right_shut)

    return img


def main():
    base = os.path.dirname(os.path.abspath(__file__))
    total = 0

    for char, color in CHARACTERS.items():
        eye_dir = os.path.join(base, char, "eyes")
        os.makedirs(eye_dir, exist_ok=True)

        for expr, combos in COMBOS.items():
            for blink_key, gaze_key in combos:
                fname = f"{expr}_{blink_key}_{gaze_key}.png"
                img = generate_eye_png(char, color, expr, blink_key, gaze_key)
                img.save(os.path.join(eye_dir, fname))
                total += 1

    print(f"Generated {total} eye PNGs across {len(CHARACTERS)} characters")


if __name__ == "__main__":
    main()
