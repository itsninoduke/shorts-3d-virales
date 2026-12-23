"""
Generate reference stills showing each format's visual style.

Creates 26 labeled preview cards (Pillow) in docs-img/.
Each card shows the format name, key specs, and a procedural mini-scene.
Run: python3 -I generate_reference_stills.py

26 reference stills:
  low-poly:      5 (cocina, cerebro, supermercado, pasillo, parque)
  roblox:        5 (aula, patio, tienda, castillo, arena)
  cartoon:       4 (estudio, calle, casa, laboratorio)
  3d-documental: 4 (datos, espacio, ciudad, naturaleza)
  3d-animated:   4 (interior_cuerpo, neurona, corazon, cocina_real)
  thumbnail:     4 (dormir, azucar, dinero, cerebro)
"""
import sys
from pathlib import Path

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:
    print("pip install Pillow", file=sys.stderr)
    sys.exit(1)

OUT = Path(__file__).resolve().parent / "docs-img"
OUT.mkdir(parents=True, exist_ok=True)

CARDS = [
    # (filename, format, scene, bg_color, accent, resolution_label)
    # LOW-POLY (5)
    ("lowpoly_cocina.png", "LOW-POLY", "Cocina", "#F5E6CC", "#8B4513", "270×480 → ×6"),
    ("lowpoly_cerebro.png", "LOW-POLY", "Cerebro interior", "#0A0A1A", "#4A90D9", "270×480 → ×6"),
    ("lowpoly_supermercado.png", "LOW-POLY", "Supermercado", "#F0F0F0", "#FF0000", "270×480 → ×6"),
    ("lowpoly_pasillo.png", "LOW-POLY", "Pasillo escuela", "#E8E0D8", "#4169E1", "270×480 → ×6"),
    ("lowpoly_parque.png", "LOW-POLY", "Parque", "#90EE90", "#228B22", "270×480 → ×6"),
    # ROBLOX (5)
    ("roblox_aula.png", "ROBLOX", "Aula", "#F5F0E8", "#2A3A2A", "270×480 → ×6"),
    ("roblox_patio.png", "ROBLOX", "Patio", "#87CEEB", "#228B22", "270×480 → ×6"),
    ("roblox_tienda.png", "ROBLOX", "Tienda", "#FFE4B5", "#8B4513", "270×480 → ×6"),
    ("roblox_castillo.png", "ROBLOX", "Castillo", "#696969", "#DAA520", "270×480 → ×6"),
    ("roblox_arena.png", "ROBLOX", "Arena deportiva", "#2F4F4F", "#FF4500", "270×480 → ×6"),
    # CARTOON (4)
    ("cartoon_estudio.png", "CARTOON", "Estudio TV", "#1A1A2E", "#E94560", "1080×1920"),
    ("cartoon_calle.png", "CARTOON", "Calle ciudad", "#87CEEB", "#FF6347", "1080×1920"),
    ("cartoon_casa.png", "CARTOON", "Casa interior", "#FAEBD7", "#CD853F", "1080×1920"),
    ("cartoon_lab.png", "CARTOON", "Laboratorio", "#F0F8FF", "#4682B4", "1080×1920"),
    # 3D-DOCUMENTAL (4)
    ("3ddoc_datos.png", "3D-DOCUMENTAL", "Estudio datos", "#0A0A15", "#00FF88", "1920×1080"),
    ("3ddoc_espacio.png", "3D-DOCUMENTAL", "Espacio", "#000005", "#4A90D9", "1920×1080"),
    ("3ddoc_ciudad.png", "3D-DOCUMENTAL", "Ciudad", "#404040", "#FFD700", "1920×1080"),
    ("3ddoc_naturaleza.png", "3D-DOCUMENTAL", "Naturaleza", "#2E8B57", "#F0E68C", "1920×1080"),
    # 3D-ANIMATED (4)
    ("3danim_cuerpo.png", "3D-ANIMATED", "Interior cuerpo", "#1A0505", "#FF2020", "1920×1080"),
    ("3danim_neurona.png", "3D-ANIMATED", "Neurona close-up", "#050510", "#6060FF", "1920×1080"),
    ("3danim_corazon.png", "3D-ANIMATED", "Corazón", "#0A0205", "#CC0000", "1920×1080"),
    ("3danim_cocina.png", "3D-ANIMATED", "Cocina realista", "#F5E6CC", "#3E1A00", "1920×1080"),
    # THUMBNAIL (4)
    ("thumb_dormir.png", "THUMBNAIL", "¿Y si dejas de dormir?", "#0A1030", "#FF0000", "1280×720"),
    ("thumb_azucar.png", "THUMBNAIL", "Azúcar = droga", "#1A0A2A", "#FFD700", "1280×720"),
    ("thumb_dinero.png", "THUMBNAIL", "No enseñan dinero", "#0A1A0A", "#00FF88", "1280×720"),
    ("thumb_cerebro.png", "THUMBNAIL", "Tu cerebro te miente", "#050510", "#FF00FF", "1280×720"),
]


def hex_to_rgb(h: str) -> tuple:
    h = h.lstrip("#")
    return tuple(int(h[i:i+2], 16) for i in (0, 2, 4))


def draw_card(name, fmt, scene, bg, accent, res_label):
    w, h = 640, 360
    bg_rgb = hex_to_rgb(bg)
    accent_rgb = hex_to_rgb(accent)
    img = Image.new("RGB", (w, h), bg_rgb)
    draw = ImageDraw.Draw(img)

    for y in range(0, h, 20):
        alpha = int(30 * (y / h))
        line_color = tuple(min(255, c + alpha) for c in bg_rgb)
        draw.line([(0, y), (w, y)], fill=line_color, width=1)

    draw.rectangle([(20, 20), (w - 20, 70)], fill=accent_rgb)

    draw.rectangle([(40, 90), (w - 40, h - 90)], outline=accent_rgb, width=2)

    cx, cy = w // 2, h // 2
    for r in range(80, 20, -15):
        c = tuple(min(255, a + (80 - r) * 2) for a in accent_rgb)
        draw.ellipse([(cx - r, cy - r), (cx + r, cy + r)], outline=c, width=2)

    try:
        font_big = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 24)
        font_med = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 16)
        font_sm = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 14)
    except (OSError, IOError):
        font_big = ImageFont.load_default()
        font_med = font_big
        font_sm = font_big

    contrast = (255, 255, 255) if sum(accent_rgb) < 400 else (0, 0, 0)
    draw.text((30, 28), fmt, fill=contrast, font=font_big)
    draw.text((30, h - 80), scene, fill=accent_rgb, font=font_med)
    draw.text((30, h - 55), f"Resolución: {res_label}", fill=(180, 180, 180), font=font_sm)
    draw.text((30, h - 35), "Canal Faceless ES — Referencia visual", fill=(120, 120, 120), font=font_sm)

    path = OUT / name
    img.save(str(path), "PNG")
    return path


if __name__ == "__main__":
    count = 0
    for card in CARDS:
        p = draw_card(*card)
        count += 1
    print(f"Generated {count} reference stills in {OUT}")
