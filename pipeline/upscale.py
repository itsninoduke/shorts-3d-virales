#!/usr/bin/env python3
"""Reescalado común `--via-1080` a 2K (1440x2560) con Lanczos y subtítulos ya quemados (W07).

Uso: upscale.py entrada.mp4 salida.mp4 [--via-1080] [--alto 2560]
Con --via-1080 la entrada se normaliza primero a 1080x1920 y luego se sube a 1440x2560.
"""
import argparse
import shutil
import subprocess
import sys


def comando(entrada, salida, via_1080=True, ancho=1440, alto=2560):
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise ValueError("falta ffmpeg")
    cadena = ([f"scale=1080:1920:flags=lanczos"] if via_1080 else []) + [f"scale={ancho}:{alto}:flags=lanczos", "format=yuv420p"]
    return [ffmpeg, "-y", "-loglevel", "error", "-i", str(entrada), "-vf", ",".join(cadena), "-c:v", "libx264",
            "-crf", "16", "-preset", "slow", "-c:a", "copy", str(salida)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("entrada")
    ap.add_argument("salida")
    ap.add_argument("--via-1080", action="store_true")
    a = ap.parse_args()
    r = subprocess.run(comando(a.entrada, a.salida, a.via_1080), capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        sys.exit(r.stderr[-400:])
    print(a.salida)


if __name__ == "__main__":
    main()
