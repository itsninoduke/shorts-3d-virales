#!/usr/bin/env python3
"""Instalación guiada (W08c): lo que `check.py` marca con FALTA y se instala solo, todo o uno por uno.

    python3 setup/check.py --instalar              # todo lo instalable
    python3 setup/check.py --instalar numpy        # solo ese
    python3 setup/check.py --instalar assets:roblox
    python3 setup/check.py --instalar --dry-run    # muestra qué haría («Ver cada uno primero»)

Instala paquetes de Python con pip y fuentes; un pack de assets con licencia solo si lo pides por nombre. ffmpeg, Blender y la key de Fish no se
instalan aquí: la fila del check dice cómo.
"""
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import check  # noqa: E402
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")


def comando(item):
    """Argumentos para instalar `item`, o None si no se instala solo."""
    if item == "fuentes":
        return [sys.executable, str(HERE / "descargar_recursos.py")]
    if item.startswith("assets:"):
        return [sys.executable, str(HERE / "descargar_assets.py"), "--pack", item.split(":", 1)[1]]
    if item in ("numpy", "pillow", "faster-whisper", "opencv-python-headless", "mediapipe"):
        return [sys.executable, "-m", "pip", "install", "--upgrade", item]
    if item == "av":
        return [sys.executable, "-m", "pip", "install", "-U", "av"]
    return None


def pendientes(skill_dir=None):
    """Sin los paquetes de piezas 3D (cerca de 2 GB juntos): esos se piden por nombre, el del formato que uses."""
    return [f["instalar"] for f in check.comprobar(skill_dir, red=False)
            if f["instalar"] and not f["instalar"].startswith("assets:")]


def main(items=None, dry=False, ejecutar=subprocess.run, skill_dir=None):
    items = list(items) if items else pendientes(skill_dir)
    if not any(i.startswith("assets:") for i in items):
        print("Los paquetes de piezas 3D no se bajan aquí: pide el de tu formato con --instalar assets:low-poly.")
    if not items:
        print("Nada que instalar: no hay FALTA instalable.")
        return 0
    fallos = 0
    for item in items:
        cmd = comando(item)
        if cmd is None:
            print(f"  {item}: no se instala solo; mira su fila en el check.")
            fallos += 1
            continue
        print(f"  -> {item}: {' '.join(cmd)}")
        if dry:
            continue
        if ejecutar(cmd).returncode:
            print(f"  {item}: falló; sigo con el resto")
            fallos += 1
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main([a for a in sys.argv[1:] if not a.startswith("--")], dry="--dry-run" in sys.argv))
