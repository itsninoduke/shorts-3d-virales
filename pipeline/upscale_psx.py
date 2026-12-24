#!/usr/bin/env python3
"""Upscale NEAREST de frames low-poly: 270x480 -> 1620x2880 (x6).

El look PSX viene de renderizar a 270x480 en EEVEE y escalar con NEAREST
(sin interpolación = píxeles duros). Nota: `studio.py armar` ya escala x4 con ffmpeg
(1080x1920); este script solo hace falta si quieres los PNG escalados aparte.

Entrada: carpeta de frames PNG 270x480
Salida: carpeta de frames PNG upscaleados (1080x1920 final o 6x nativo)
"""
import argparse
import json
import os
import sys
from pathlib import Path
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
PY = f'"{sys.executable}"' if os.name == "nt" else "python3"   # en Windows, el Python que está corriendo
PS = " (en PowerShell, pon & delante)" if os.name == "nt" else ""   # la orden empieza por una ruta entre comillas

CONFIG = Path(__file__).resolve().parent / "config.json"


def load_config():
    if not CONFIG.exists():
        sys.exit(f"Falta {CONFIG}")
    return json.loads(CONFIG.read_text(encoding="utf-8"))


def upscale_nearest_pil(src_dir: Path, dst_dir: Path, factor: int):
    """Upscale con Pillow NEAREST."""
    try:
        from PIL import Image
    except ImportError:
        sys.exit(f"Pillow no instalado: {PY} -m pip install Pillow{PS}")

    frames = sorted(src_dir.glob("*.png"))
    if not frames:
        sys.exit(f"Sin frames PNG en {src_dir}")

    dst_dir.mkdir(parents=True, exist_ok=True)

    first = Image.open(frames[0])
    src_w, src_h = first.size
    dst_w, dst_h = src_w * factor, src_h * factor
    first.close()

    print(f"Upscale NEAREST: {src_w}x{src_h} -> {dst_w}x{dst_h} (x{factor})", file=sys.stderr)
    print(f"Frames: {len(frames)}", file=sys.stderr)

    for i, f in enumerate(frames):
        img = Image.open(f)
        img_up = img.resize((dst_w, dst_h), Image.NEAREST)
        out_path = dst_dir / f.name
        img_up.save(out_path, optimize=False)
        img.close()
        img_up.close()

        if (i + 1) % 100 == 0 or i == len(frames) - 1:
            print(f"  {i + 1}/{len(frames)}", file=sys.stderr)

    print(f"Guardado en: {dst_dir}", file=sys.stderr)


def upscale_nearest_ffmpeg(src_dir: Path, dst_dir: Path, factor: int):
    """Upscale con ffmpeg sws_flags=neighbor (fallback sin Pillow)."""
    import subprocess

    frames = sorted(src_dir.glob("*.png"))
    if not frames:
        sys.exit(f"Sin frames PNG en {src_dir}")

    first_name = frames[0].stem
    n_digits = len(first_name) if first_name.isdigit() else 4

    from PIL import Image
    first = Image.open(frames[0])
    src_w, src_h = first.size
    first.close()
    dst_w, dst_h = src_w * factor, src_h * factor

    dst_dir.mkdir(parents=True, exist_ok=True)

    cmd = [
        "ffmpeg", "-y",
        "-i", f"{src_dir}/%0{n_digits}d.png",
        "-vf", f"scale={dst_w}:{dst_h}:flags=neighbor",
        f"{dst_dir}/%0{n_digits}d.png",
    ]

    print(f"Upscale ffmpeg NEAREST: {src_w}x{src_h} -> {dst_w}x{dst_h}", file=sys.stderr)
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        sys.exit(f"ffmpeg falló:\n{r.stderr[-500:]}")

    out_count = len(list(dst_dir.glob("*.png")))
    print(f"Guardado: {out_count} frames en {dst_dir}", file=sys.stderr)


def main():
    p = argparse.ArgumentParser(description="Upscale NEAREST para look PSX (canal faceless)")
    p.add_argument("src_dir", help="carpeta de frames renderizados (270x480)")
    p.add_argument("-o", "--out-dir", help="carpeta de salida (default: src_dir/../frames_up)")
    p.add_argument("--factor", type=int, default=None, help="factor de upscale (default: config.json)")
    p.add_argument("--target", help="resolución objetivo: 1080x1920 o WxH (calcula factor)")
    p.add_argument("--use-ffmpeg", action="store_true", help="usar ffmpeg en vez de Pillow")
    args = p.parse_args()

    cfg = load_config()
    src = Path(args.src_dir)
    if not src.is_dir():
        sys.exit(f"No es directorio: {src}")

    fmt_cfg = cfg.get("formats", {}).get("low-poly", {})
    default_factor = fmt_cfg.get("upscale", 6)

    if args.target:
        try:
            from PIL import Image
        except ImportError:
            sys.exit(f"Pillow necesario con --target: {PY} -m pip install Pillow{PS}")
        first = Image.open(sorted(src.glob("*.png"))[0])
        src_w, src_h = first.size
        first.close()
        tw, th = map(int, args.target.lower().split("x"))
        factor = max(tw // src_w, th // src_h)
        if factor < 1:
            factor = 1
    elif args.factor:
        factor = args.factor
    else:
        factor = default_factor

    dst = Path(args.out_dir) if args.out_dir else src.parent / "frames_up"

    if args.use_ffmpeg:
        upscale_nearest_ffmpeg(src, dst, factor)
    else:
        upscale_nearest_pil(src, dst, factor)


if __name__ == "__main__":
    main()
