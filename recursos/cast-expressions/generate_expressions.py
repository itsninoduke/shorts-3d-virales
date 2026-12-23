#!/usr/bin/env python3
"""Generate facial expression PNGs for 5 characters × 9 expressions.

Output structure: {character}/{expression}.png
Each PNG is 128×128 with a colored circular face and expression-specific features.
"""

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
    raise SystemExit("pip install Pillow")

SIZE = 128
CHARACTERS = {
    "hero":      {"color": "#4A90D9", "outline": "#2C5A8A"},
    "doctor":    {"color": "#FFFFFF", "outline": "#AAAAAA"},
    "scientist": {"color": "#90EE90", "outline": "#4CAF50"},
    "worker":    {"color": "#FFA500", "outline": "#CC7A00"},
    "kid":       {"color": "#FFD700", "outline": "#B8960F"},
}

EXPRESSIONS = [
    "neutral", "angry", "confused", "crying",
    "laugh", "shocked", "smile", "scared", "sly",
]

OUT = Path(__file__).parent


def draw_face(draw, color, outline):
    """Draw the base circular face."""
    draw.ellipse([14, 14, 113, 113], fill=color, outline=outline, width=2)


def draw_eye(draw, cx, cy, rx, ry, fill="#222222"):
    """Draw an elliptical eye."""
    draw.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=fill)


def draw_pupil(draw, cx, cy, r=3):
    """Draw a small pupil dot."""
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill="#000000")


def draw_brow(draw, x1, y1, x2, y2, width=2):
    """Draw an eyebrow line."""
    draw.line([(x1, y1), (x2, y2)], fill="#333333", width=width)


def draw_mouth_line(draw, points, width=2):
    """Draw a mouth as a line/curve."""
    draw.line(points, fill="#333333", width=width)


def draw_mouth_arc(draw, bbox, start, end, fill="#333333", width=2):
    """Draw a mouth as an arc."""
    draw.arc(bbox, start, end, fill=fill, width=width)


def draw_tear(draw, cx, cy):
    """Draw a teardrop."""
    draw.ellipse([cx - 2, cy, cx + 2, cy + 8], fill="#4FC3F7")


def expr_neutral(draw):
    """Round eyes, straight mouth."""
    draw_eye(draw, 45, 52, 7, 7)
    draw_eye(draw, 83, 52, 7, 7)
    draw_pupil(draw, 45, 52)
    draw_pupil(draw, 83, 52)
    draw_mouth_line(draw, [(48, 82), (80, 82)], width=2)


def expr_angry(draw):
    """Angled brows pointing inward-down, frown."""
    draw_eye(draw, 45, 55, 7, 6)
    draw_eye(draw, 83, 55, 7, 6)
    draw_pupil(draw, 45, 55)
    draw_pupil(draw, 83, 55)
    # Angry brows: left brow angles down-right, right brow angles down-left
    draw_brow(draw, 32, 40, 52, 44, width=3)
    draw_brow(draw, 96, 40, 76, 44, width=3)
    # Frown
    draw_mouth_arc(draw, [45, 78, 83, 95], 180, 360, fill="#333333", width=2)


def expr_confused(draw):
    """One raised brow, wavy mouth."""
    draw_eye(draw, 45, 55, 7, 7)
    draw_eye(draw, 83, 52, 7, 7)
    draw_pupil(draw, 47, 55)
    draw_pupil(draw, 85, 52)
    # Left brow normal, right brow raised
    draw_brow(draw, 35, 42, 55, 42, width=2)
    draw_brow(draw, 73, 36, 93, 38, width=2)
    # Wavy mouth: S-curve
    pts = []
    for i in range(20):
        x = 45 + i * 2
        y = 82 + 4 * math.sin(i * math.pi / 5)
        pts.append((x, y))
    draw_mouth_line(draw, pts, width=2)


def expr_crying(draw):
    """Closed eyes (arcs), tears, downward mouth."""
    # Closed eyes as downward arcs
    draw_mouth_arc(draw, [35, 46, 55, 60], 0, 180, fill="#333333", width=2)
    draw_mouth_arc(draw, [73, 46, 93, 60], 0, 180, fill="#333333", width=2)
    # Tears
    draw_tear(draw, 42, 60)
    draw_tear(draw, 86, 60)
    # Sad mouth
    draw_mouth_arc(draw, [48, 80, 80, 95], 180, 360, fill="#333333", width=2)


def expr_laugh(draw):
    """Closed crescent eyes (happy arcs), wide open mouth."""
    # Happy closed eyes: upward arcs
    draw_mouth_arc(draw, [35, 44, 55, 58], 180, 360, fill="#333333", width=2)
    draw_mouth_arc(draw, [73, 44, 93, 58], 180, 360, fill="#333333", width=2)
    # Wide open mouth: filled ellipse
    draw.ellipse([44, 72, 84, 96], fill="#333333")
    # Tongue
    draw.ellipse([52, 84, 76, 98], fill="#E57373")


def expr_shocked(draw):
    """Huge round eyes, O mouth."""
    draw_eye(draw, 45, 52, 10, 10)
    draw_eye(draw, 83, 52, 10, 10)
    draw_pupil(draw, 45, 52, r=4)
    draw_pupil(draw, 83, 52, r=4)
    # Raised brows
    draw_brow(draw, 32, 34, 55, 34, width=2)
    draw_brow(draw, 73, 34, 96, 34, width=2)
    # O mouth
    draw.ellipse([54, 74, 74, 94], outline="#333333", width=2)


def expr_smile(draw):
    """Half-moon eyes, upward curved mouth."""
    # Happy half-moon eyes
    draw_mouth_arc(draw, [35, 46, 55, 60], 180, 360, fill="#333333", width=2)
    draw_mouth_arc(draw, [73, 46, 93, 60], 180, 360, fill="#333333", width=2)
    # Smile arc
    draw_mouth_arc(draw, [42, 68, 86, 92], 0, 180, fill="#333333", width=2)


def expr_scared(draw):
    """Wide eyes, wavy mouth, raised brows."""
    draw_eye(draw, 45, 55, 9, 9)
    draw_eye(draw, 83, 55, 9, 9)
    draw_pupil(draw, 45, 57, r=3)
    draw_pupil(draw, 83, 57, r=3)
    # Very raised brows
    draw_brow(draw, 32, 36, 55, 32, width=2)
    draw_brow(draw, 73, 32, 96, 36, width=2)
    # Wavy scared mouth
    pts = []
    for i in range(16):
        x = 46 + i * 2.3
        y = 85 + 3 * math.sin(i * math.pi / 3)
        pts.append((x, y))
    draw_mouth_line(draw, pts, width=2)


def expr_sly(draw):
    """One squinting eye, smirk."""
    # Left eye normal
    draw_eye(draw, 45, 54, 7, 7)
    draw_pupil(draw, 47, 54)
    # Right eye squinting (narrow)
    draw_eye(draw, 83, 54, 7, 3)
    draw_pupil(draw, 85, 54, r=2)
    # Raised right brow
    draw_brow(draw, 73, 38, 93, 42, width=2)
    # Smirk: asymmetric mouth, higher on right
    draw.line([(46, 82), (64, 80), (82, 74)], fill="#333333", width=2)


EXPR_FUNCS = {
    "neutral": expr_neutral,
    "angry": expr_angry,
    "confused": expr_confused,
    "crying": expr_crying,
    "laugh": expr_laugh,
    "shocked": expr_shocked,
    "smile": expr_smile,
    "scared": expr_scared,
    "sly": expr_sly,
}


def main():
    total = 0
    for char_name, char_cfg in CHARACTERS.items():
        char_dir = OUT / char_name
        char_dir.mkdir(parents=True, exist_ok=True)
        for expr in EXPRESSIONS:
            img = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
            draw = ImageDraw.Draw(img)
            draw_face(draw, char_cfg["color"], char_cfg["outline"])
            EXPR_FUNCS[expr](draw)
            path = char_dir / f"{expr}.png"
            img.save(path)
            total += 1
    print(f"Generated {total} expression PNGs across {len(CHARACTERS)} characters")

    # Write atlas
    atlas = {
        "version": "1.0.0",
        "size": SIZE,
        "characters": list(CHARACTERS.keys()),
        "expressions": {},
    }
    use_cases = {
        "neutral": "Default state, narration, transitions",
        "angry": "Conflict, frustration, negative reactions",
        "confused": "Questions, uncertainty, learning moments",
        "crying": "Sadness, loss, emotional impact",
        "laugh": "Humor, joy, positive outcomes",
        "shocked": "Surprises, revelations, dramatic moments",
        "smile": "Approval, success, friendly interactions",
        "scared": "Fear, danger, tension",
        "sly": "Scheming, knowing, clever moments",
    }
    for expr in EXPRESSIONS:
        atlas["expressions"][expr] = {
            "files": {c: f"{c}/{expr}.png" for c in CHARACTERS},
            "use_case": use_cases[expr],
        }

    atlas_path = OUT / "expression_atlas.json"
    atlas_path.write_text(json.dumps(atlas, indent=2, ensure_ascii=False))
    print(f"Atlas written to {atlas_path}")


if __name__ == "__main__":
    main()
