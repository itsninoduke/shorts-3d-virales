#!/usr/bin/env python3
"""descargar_recursos.py — Cross-platform (Mac+Win) resource downloader.
Replaces descargar-recursos.sh. Downloads fonts and creates directory structure.

Usage: python3 setup/descargar_recursos.py
"""
import io
import os
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

SKILL_DIR = Path(__file__).resolve().parent.parent
RECURSOS = SKILL_DIR / "recursos"

FONT_FAMILIES = [
    "Anton", "Archivo Black", "Montserrat", "DM Sans", "Figtree",
    "JetBrains Mono", "Rubik", "Inter", "Lato", "Exo 2",
    "Source Sans 3", "Source Serif 4", "DM Mono", "STIX Two Text",
]

SFX_DIRS = ["transiciones", "ui", "ambiente", "foley", "voz", "musical"]
MUSIC_DIRS = ["curioso", "tenso", "epico", "neutro"]
ASSETS_DIRS = ["polyhaven", "kenney", "cast-lowpoly", "mpfb-presets", "nasa", "motions"]


def _tls():
    """Raíces TLS extra (certifi o llavero de macOS): el Python de python.org no trae ninguna."""
    ruta = str(Path(__file__).resolve().parents[1] / "setup")
    if ruta not in sys.path:
        sys.path.append(ruta)
    from descargar_assets import contexto_tls
    return contexto_tls()


def download_font(family: str, fonts_dir: Path):
    slug = family.replace(" ", "+")
    prefix = family.split()[0].lower()
    existing = [f for f in fonts_dir.glob("*.ttf") if f.name.lower().startswith(prefix)]
    if existing:
        print(f"  [ya existe] {family}")
        return

    print(f"  Descargando {family}...")
    url = f"https://fonts.google.com/download?family={slug}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/4.0"})
        resp = urllib.request.urlopen(req, timeout=30, context=_tls())
        data = resp.read()
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            for name in zf.namelist():
                if name.lower().endswith(".ttf"):
                    target = fonts_dir / Path(name).name
                    target.write_bytes(zf.read(name))
        print(f"  [OK] {family}")
    except Exception as e:
        print(f"  [ERROR] {family}: {e}")


def main():
    print(f"\n=== Descargando recursos para canal-faceless ===")
    print(f"    Destino: {RECURSOS}\n")

    # Fonts
    fonts_dir = RECURSOS / "fonts"
    fonts_dir.mkdir(parents=True, exist_ok=True)
    print("--- Fuentes OFL ---")
    for fam in FONT_FAMILIES:
        download_font(fam, fonts_dir)
    ttf_count = len(list(fonts_dir.glob("*.ttf")))
    print(f"  {ttf_count} fuentes en {fonts_dir}\n")

    # SFX directories
    sfx_dir = RECURSOS / "sfx-cc0"
    print("--- Estructura SFX ---")
    for d in SFX_DIRS:
        (sfx_dir / d).mkdir(parents=True, exist_ok=True)
    print(f"  Carpetas creadas en {sfx_dir}")
    print("  MANUAL: más clips en freesound.org (filtra CC0) o kenney.nl; anota el origen en recursos/LICENCIAS.md\n")

    # Music directories
    music_dir = RECURSOS / "musica-cc0"
    print("--- Estructura música ---")
    for d in MUSIC_DIRS:
        (music_dir / d).mkdir(parents=True, exist_ok=True)
    print(f"  Carpetas creadas en {music_dir}")
    print("  MANUAL: más música en freemusicarchive.org (filtra CC0); anota el origen en recursos/LICENCIAS.md\n")

    # 3D asset directories
    assets_dir = RECURSOS / "assets-3d"
    print("--- Estructura assets 3D ---")
    for d in ASSETS_DIRS:
        (assets_dir / d).mkdir(parents=True, exist_ok=True)
    print(f"  Carpetas creadas en {assets_dir}")
    print("  MANUAL: descarga de polyhaven.com, kenney.nl, mixamo.com\n")

    # Summary
    sfx_count = len(list(sfx_dir.rglob("*.wav")) + list(sfx_dir.rglob("*.mp3")))
    music_count = len(list(music_dir.rglob("*.wav")) + list(music_dir.rglob("*.mp3")))
    print("=== Resumen ===")
    print(f"  Fuentes:    {ttf_count} archivos .ttf")
    print(f"  SFX:        {sfx_count} clips")
    print(f"  Música:     {music_count} tracks")
    print(f"  Assets 3D:  estructura creada")
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from check import orden
    print(f"\nSiguiente: {orden('setup/check.py')}")


if __name__ == "__main__":
    main()
