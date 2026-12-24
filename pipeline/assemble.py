#!/usr/bin/env python3
"""Ensambla video final: rendered frames + audio + subtitulos.

Entrada:
  - Carpeta de frames PNG renderizados (low-poly: 270x480; --upscale 4 los lleva a 1080x1920)
  - mix.wav (mezcla final de audio)
  - subs.ass (subtítulos opcionales)
  - shots.json (para logging)

Salida: <slug>_final.mp4 (H.264, yuv420p, AAC)
"""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import registro
from ffmpeg_ruta import SIN_SUBTITULOS, preparar, ruta_filtro
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

CONFIG = Path(__file__).resolve().parent / "config.json"


def load_config():
    if not CONFIG.exists():
        sys.exit(f"Falta {CONFIG}")
    return registro.load_config(CONFIG)


def get_duration(path: Path) -> float:
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if r.returncode != 0:
        return 0
    return float(r.stdout.strip())


def count_frames(frames_dir: Path) -> int:
    return len(sorted(frames_dir.glob("*.png")))


def main():
    p = argparse.ArgumentParser(description="Ensambla video final del canal faceless")
    p.add_argument("frames_dir", help="directorio con frames PNG numerados (0001.png, 0002.png ...)")
    p.add_argument("audio", help="mix.wav (audio final)")
    p.add_argument("--subs", help="archivo .ass de subtítulos")
    p.add_argument("--format", default=None, help="formato (fps y resolución salen de su JSON en pipeline/formatos/)")
    p.add_argument("-o", "--out", help="salida (default: <slug>_final.mp4 en la carpeta del short)")
    p.add_argument("--crf", type=int, default=18, help="calidad H.264 (default 18)")
    p.add_argument("--upscale", type=int, default=1,
                   help="escala NEAREST (low-poly: 270x480 x4 = 1080x1920, el look PSX)")
    args = p.parse_args()

    cfg = load_config()
    frames_dir = Path(args.frames_dir)
    audio = Path(args.audio)

    if not frames_dir.is_dir():
        sys.exit(f"No es directorio: {frames_dir}")
    if not audio.exists():
        sys.exit(f"No existe: {audio}")

    fmt = args.format or cfg.get("default_format", "low-poly")
    try:
        fps = registro.format_settings(fmt, cfg)["fps"]
    except ValueError as exc:
        sys.exit(str(exc))

    n_frames = count_frames(frames_dir)
    if n_frames == 0:
        sys.exit(f"Sin frames PNG en {frames_dir}")

    video_dur = n_frames / fps
    audio_dur = get_duration(audio)
    print(f"Frames: {n_frames} ({video_dur:.1f}s @ {fps} fps)", file=sys.stderr)
    print(f"Audio: {audio_dur:.1f}s", file=sys.stderr)

    if abs(video_dur - audio_dur) > 1.0:
        print(f"AVISO: diferencia video/audio = {abs(video_dur - audio_dur):.1f}s", file=sys.stderr)
    # mix.wav trae una cola (silencio de voz + fundido de música) más larga que los frames:
    # se congela el último cuadro hasta que termine el audio. El video dura lo que el audio.
    hold = max(0.0, audio_dur - video_dur)

    out = Path(args.out) if args.out else frames_dir.parent / f"{frames_dir.parent.name}_final.mp4"

    # Patrón de nombres: frame_0001.png (Blender) o 0001.png
    first_frame = sorted(frames_dir.glob("*.png"))[0]
    m = re.match(r"^(.*?)(\d+)$", first_frame.stem)
    if not m:
        sys.exit(f"No entiendo el nombre de frame: {first_frame.name}")
    prefix, digits = m.group(1), m.group(2)
    pattern = str(frames_dir / f"{prefix}%0{len(digits)}d.png")

    cmd = [
        "ffmpeg", "-y",
        "-framerate", str(fps),
        "-start_number", str(int(digits)),
        "-i", pattern,
        "-i", str(audio),
    ]

    vf = []
    if hold > 0.01:
        vf.append(f"tpad=stop_mode=clone:stop_duration={hold:.3f}")
        print(f"Cola: último cuadro congelado {hold:.2f}s", file=sys.stderr)
    if args.upscale and args.upscale > 1:
        vf.append(f"scale=iw*{args.upscale}:ih*{args.upscale}:flags=neighbor")
    # Subtitles via ASS burn-in (fuentes del skill: no hace falta instalarlas)
    if args.subs:
        subs = Path(args.subs)
        if not subs.exists():
            print(f"AVISO: subs no encontrado: {subs}", file=sys.stderr)
        elif not preparar():
            sys.exit("FALTA: " + SIN_SUBTITULOS)
        else:
            fonts = (CONFIG.parent / cfg.get("subtitle_font_path", "../recursos/fonts/x.ttf")).resolve().parent

            vf.append(f"ass={ruta_filtro(subs)}:fontsdir={ruta_filtro(fonts)}")
            print(f"Subtítulos: {subs}", file=sys.stderr)
    if vf:
        cmd.extend(["-vf", ",".join(vf)])

    cmd.extend([
        "-c:v", "libx264",
        "-preset", "slow",
        "-crf", str(args.crf),
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "192k",
        "-t", f"{max(video_dur, audio_dur):.3f}",
        "-movflags", "+faststart",
        str(out),
    ])

    print(f"Ensamblando ({fmt}, {fps} fps, crf {args.crf})...", file=sys.stderr)
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        sys.exit(f"ffmpeg falló:\n{r.stderr[-800:]}")

    out_dur = get_duration(out)
    size_mb = out.stat().st_size / (1024 * 1024)
    print(f"{out.name}: {out_dur:.1f}s, {size_mb:.1f} MB -> {out}", file=sys.stderr)


if __name__ == "__main__":
    main()
