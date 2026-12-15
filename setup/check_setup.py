#!/usr/bin/env python3 -I
"""Verificador de entorno para canal-faceless. Corre esto primero."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

CHECKS = []
FAIL = False


def check(name, ok, detail=""):
    global FAIL
    status = "\033[32mOK\033[0m" if ok else "\033[31mFALTA\033[0m"
    CHECKS.append((name, ok, detail))
    if not ok:
        FAIL = True
    print(f"  [{status}] {name}" + (f"  — {detail}" if detail else ""))


def cmd_version(cmd, flag="--version"):
    try:
        r = subprocess.run([cmd, flag], capture_output=True, text=True, timeout=10)
        return r.stdout.strip().split("\n")[0] or r.stderr.strip().split("\n")[0]
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return None


def py_import(mod):
    try:
        subprocess.run(
            [sys.executable, "-c", f"import {mod}; print({mod}.__version__)"],
            capture_output=True, text=True, timeout=10, check=True,
        )
        return True
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        return False


def main():
    print("\n=== canal-faceless: check de entorno ===\n")

    # 1. Blender
    blender = shutil.which("blender")
    if not blender:
        from pathlib import Path
        candidates = list(Path("/Applications").glob("Blender*.app"))
        if candidates:
            blender = str(candidates[0] / "Contents/MacOS/Blender")
    ver = cmd_version(blender) if blender else None
    check("Blender", ver is not None, ver or "instalar desde blender.org/download")

    # 2. ffmpeg
    ffv = cmd_version("ffmpeg")
    check("ffmpeg", ffv is not None, ffv or "brew install ffmpeg")

    # 3. Python
    check("Python ≥3.10", sys.version_info >= (3, 10), f"{sys.version}")

    # 4. numpy
    check("numpy", py_import("numpy"), "pip install numpy")

    # 5. Pillow
    check("Pillow", py_import("PIL"), "pip install pillow")

    # 6. faster-whisper
    check("faster-whisper", py_import("faster_whisper"), "pip install faster-whisper")

    # 7. Fish credentials
    config_path = Path(__file__).resolve().parent.parent / "pipeline" / "config.json"
    fish_ok = False
    if config_path.exists():
        cfg = json.loads(config_path.read_text())
        fish_ok = bool(cfg.get("fish_voice_id"))
    check("Fish voice_id", fish_ok, "poner tu voice_id en pipeline/config.json")

    # 8. Network
    try:
        subprocess.run(
            ["curl", "-sI", "-m", "5", "https://api.fish.audio"],
            capture_output=True, check=True, timeout=10,
        )
        check("Red (Fish API)", True)
    except Exception:
        check("Red (Fish API)", False, "sin conexion a api.fish.audio")

    # Summary
    ok_count = sum(1 for _, ok, _ in CHECKS if ok)
    print(f"\n{'='*40}")
    print(f"  {ok_count}/{len(CHECKS)} checks pasaron.")
    if FAIL:
        print("  Instala lo que falta antes de producir.")
        print("  Blender: blender.org/download")
        print("  Python deps: pip install numpy pillow faster-whisper")
    else:
        print("  Todo listo. Corre: canal-faceless nuevo <slug> low-poly")
    print()
    sys.exit(1 if FAIL else 0)


if __name__ == "__main__":
    main()
