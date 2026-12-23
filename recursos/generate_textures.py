#!/usr/bin/env python3
"""Generate procedural textures (own, no third-party files).
Each texture is 256x256 PNG in its own subfolder: textures/{name}/{name}_diff.png
Also generates 2 sky backplates as 1024x512 JPGs in skies/.
"""
import os, random
from pathlib import Path
import sys
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

try:
    from PIL import Image, ImageDraw, ImageFilter
except ImportError:
    raise SystemExit("pip install Pillow")

BASE = Path(__file__).parent
TEX = BASE / "textures"
SKY = BASE / "skies"
SIZE = 256


def save(img, name):
    d = TEX / name
    d.mkdir(parents=True, exist_ok=True)
    img.save(d / f"{name}_diff.png")
    print(f"  {name}: {img.size[0]}x{img.size[1]}")


def checker_red():
    img = Image.new("RGB", (SIZE, SIZE))
    sq = SIZE // 8
    draw = ImageDraw.Draw(img)
    for y in range(8):
        for x in range(8):
            c = (220, 30, 30) if (x + y) % 2 == 0 else (245, 240, 235)
            draw.rectangle([x * sq, y * sq, (x + 1) * sq, (y + 1) * sq], fill=c)
    save(img, "checker_red")


def noisy_fill(base_rgb, variance=15, name=""):
    random.seed(42)
    img = Image.new("RGB", (SIZE, SIZE))
    px = img.load()
    for y in range(SIZE):
        for x in range(SIZE):
            px[x, y] = tuple(
                max(0, min(255, c + random.randint(-variance, variance)))
                for c in base_rgb
            )
    img = img.filter(ImageFilter.GaussianBlur(0.8))
    save(img, name)


def lawn_lo():
    noisy_fill((80, 140, 55), variance=25, name="lawn_lo")


def snow_lo():
    noisy_fill((235, 240, 245), variance=12, name="snow_lo")


def wall_solid(rgb, name):
    noisy_fill(rgb, variance=8, name=name)


def xray_film():
    noisy_fill((15, 40, 55), variance=10, name="xray_film")


def xray_film_green():
    noisy_fill((10, 55, 35), variance=12, name="xray_film_green")


def flesh():
    noisy_fill((210, 170, 140), variance=10, name="flesh")


def menu_board():
    random.seed(99)
    img = Image.new("RGB", (SIZE, SIZE), (35, 30, 28))
    px = img.load()
    for _ in range(800):
        x, y = random.randint(0, SIZE - 1), random.randint(0, SIZE - 1)
        v = random.randint(60, 120)
        px[x, y] = (v, v, v)
    img = img.filter(ImageFilter.GaussianBlur(1.2))
    save(img, "menu_board")


def sign_wc():
    img = Image.new("RGB", (SIZE, SIZE), (248, 248, 248))
    draw = ImageDraw.Draw(img)
    draw.rectangle([8, 8, SIZE - 9, SIZE - 9], outline=(180, 180, 180), width=2)
    save(img, "sign_wc")


def gum():
    noisy_fill((240, 150, 170), variance=12, name="gum")


def sky_gradient(colors, filename, w=1024, h=512):
    """Top-to-bottom multi-stop gradient."""
    img = Image.new("RGB", (w, h))
    px = img.load()
    n = len(colors) - 1
    for y in range(h):
        t = y / (h - 1)
        seg = min(int(t * n), n - 1)
        local_t = (t * n) - seg
        r0, g0, b0 = colors[seg]
        r1, g1, b1 = colors[seg + 1]
        r = int(r0 + (r1 - r0) * local_t)
        g = int(g0 + (g1 - g0) * local_t)
        b = int(b0 + (b1 - b0) * local_t)
        for x in range(w):
            px[x, y] = (r, g, b)
    SKY.mkdir(parents=True, exist_ok=True)
    img.save(SKY / filename, quality=92)
    print(f"  sky: {filename} {w}x{h}")


if __name__ == "__main__":
    print("Generating textures...")
    checker_red()
    lawn_lo()
    snow_lo()
    wall_solid((185, 160, 200), "wall_lavender")
    wall_solid((160, 210, 180), "wall_mint")
    wall_solid((235, 195, 170), "wall_peach")
    wall_solid((240, 220, 130), "wall_yellow")
    xray_film()
    xray_film_green()
    flesh()
    menu_board()
    sign_wc()
    gum()

    print("\nGenerating sky backplates...")
    sky_gradient(
        [(30, 100, 200), (100, 160, 230), (170, 210, 245)],
        "cielo_despejado.jpg",
    )
    sky_gradient(
        [(20, 15, 50), (120, 40, 90), (230, 120, 50), (255, 200, 100)],
        "cielo_atardecer.jpg",
    )
    print("\nDone.")
