"""
Post-production text overlay for the thumbnail.

Reads the Cycles render, applies text layers with Pillow, saves final PNG.
Cross-platform (Mac/Windows/Linux).
"""
import sys
from pathlib import Path

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:
    print("pip install Pillow", file=sys.stderr)
    sys.exit(1)


FONTS_DIR = Path(__file__).resolve().parent.parent.parent / "recursos" / "fonts"

LAYERS = [
    {
        "text": "¿Y SI DEJAS\nDE DORMIR?",
        "font": "Montserrat-700.ttf",
        "size": 72,
        "color": (255, 255, 255),
        "stroke_fill": (0, 0, 0),
        "stroke_width": 4,
        "xy": (40, 30),
    },
    {
        "text": "72 H",
        "font": "JetBrains-Mono-700.ttf",
        "size": 96,
        "color": (255, 0, 0),
        "stroke_fill": (0, 0, 0),
        "stroke_width": 5,
        "xy": (900, 580),
    },
]


def overlay(render_path: str, output_path: str) -> str:
    img = Image.open(render_path).convert("RGBA")
    draw = ImageDraw.Draw(img)

    for layer in LAYERS:
        font_path = FONTS_DIR / layer["font"]
        if not font_path.exists():
            font = ImageFont.load_default()
        else:
            font = ImageFont.truetype(str(font_path), layer["size"])

        draw.text(
            layer["xy"],
            layer["text"],
            fill=layer["color"],
            font=font,
            stroke_fill=layer["stroke_fill"],
            stroke_width=layer["stroke_width"],
        )

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(str(out), "PNG")
    return str(out)


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print(f"Usage: {sys.argv[0]} <render.png> <output.png>")
        sys.exit(1)
    result = overlay(sys.argv[1], sys.argv[2])
    print(f"Saved: {result}")
