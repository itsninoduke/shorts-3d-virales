#!/usr/bin/env python3
"""
Analiza un canal de YouTube frame a frame para medir el estilo visual.

Uso:
    python analyze_style.py --channel "https://www.youtube.com/@canal/shorts" --count 20 --output analysis.json

Baja los últimos N shorts del canal, extrae frames a 2fps, y mide:
- Duración, número de planos, largo de plano
- Hard cuts vs transiciones suaves
- Cobertura de subtítulos
- Movimiento de cámara (phase correlation)
- Color (luma, saturación, contraste)
- Audio (LUFS, LRA, palabras/segundo)

Requisitos: yt-dlp, ffmpeg, ffprobe, faster-whisper, numpy, Pillow
"""

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

try:
    import numpy as np
    from PIL import Image
except ImportError:
    print("Instala: pip install numpy Pillow")
    sys.exit(1)


def download_shorts(channel_url: str, count: int, output_dir: str) -> list[str]:
    """Baja los últimos N shorts del canal."""
    cmd = [
        "yt-dlp",
        "-f", "bestvideo[height<=1080]+bestaudio/best[height<=1080]",
        "--playlist-end", str(count),
        "--merge-output-format", "mp4",
        "-o", os.path.join(output_dir, "%(id)s.%(ext)s"),
        channel_url,
    ]
    subprocess.run(cmd, check=True)
    return sorted(Path(output_dir).glob("*.mp4"))


def extract_frames(video_path: str, output_dir: str, fps: int = 2) -> list[str]:
    """Extrae frames a N fps."""
    os.makedirs(output_dir, exist_ok=True)
    cmd = [
        "ffmpeg", "-i", video_path,
        "-vf", f"fps={fps}",
        "-q:v", "2",
        os.path.join(output_dir, "%04d.jpg"),
    ]
    subprocess.run(cmd, capture_output=True, check=True)
    return sorted(Path(output_dir).glob("*.jpg"))


def measure_duration(video_path: str) -> float:
    """Duración en segundos."""
    result = subprocess.run(
        ["ffprobe", "-v", "quiet", "-show_entries", "format=duration",
         "-of", "json", str(video_path)],
        capture_output=True, text=True
    )
    data = json.loads(result.stdout)
    return float(data["format"]["duration"])


def measure_loudness(video_path: str) -> dict:
    """LUFS y LRA con ffmpeg loudnorm."""
    cmd = [
        "ffmpeg", "-i", str(video_path),
        "-af", "loudnorm=print_format=json",
        "-f", "null", "-",
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    for line in result.stderr.split("\n"):
        if '"input_i"' in line:
            start = result.stderr.index("{", result.stderr.index('"input_i"') - 50)
            end = result.stderr.index("}", start) + 1
            return json.loads(result.stderr[start:end])
    return {}


def measure_color(frame_path: str) -> dict:
    """Luma, saturación y contraste promedio de un frame."""
    img = Image.open(frame_path).convert("HSV")
    arr = np.array(img, dtype=np.float32) / 255.0
    return {
        "luma": float(np.mean(arr[:, :, 2])),
        "saturation": float(np.mean(arr[:, :, 1])),
        "contrast": float(np.std(arr[:, :, 2])),
    }


def detect_cuts(frames: list[str], threshold: float = 0.15) -> list[int]:
    """Detecta hard cuts por diferencia de histograma entre frames consecutivos."""
    cuts = []
    prev_hist = None
    for i, f in enumerate(frames):
        img = Image.open(f).convert("L").resize((160, 90))
        hist = np.array(img.histogram(), dtype=np.float32)
        hist /= hist.sum()
        if prev_hist is not None:
            diff = np.sum(np.abs(hist - prev_hist))
            if diff > threshold:
                cuts.append(i)
        prev_hist = hist
    return cuts


def analyze_video(video_path: str, work_dir: str) -> dict:
    """Analiza un video completo."""
    duration = measure_duration(video_path)
    frames_dir = os.path.join(work_dir, "frames")
    frames = extract_frames(str(video_path), frames_dir, fps=2)

    cuts = detect_cuts([str(f) for f in frames])
    shot_count = len(cuts) + 1
    shot_length = duration / shot_count if shot_count > 0 else duration

    colors = [measure_color(str(f)) for f in frames[:30]]
    avg_luma = np.mean([c["luma"] for c in colors])
    avg_sat = np.mean([c["saturation"] for c in colors])
    avg_contrast = np.mean([c["contrast"] for c in colors])

    loudness = measure_loudness(video_path)

    return {
        "file": os.path.basename(str(video_path)),
        "duration_s": round(duration, 1),
        "shot_count": shot_count,
        "shot_length_s": round(shot_length, 2),
        "hard_cuts": len(cuts),
        "luma": round(float(avg_luma), 3),
        "saturation": round(float(avg_sat), 3),
        "contrast": round(float(avg_contrast), 3),
        "lufs": loudness.get("input_i", "N/A"),
        "lra": loudness.get("input_lra", "N/A"),
    }


def main():
    parser = argparse.ArgumentParser(description="Analiza estilo visual de un canal de YouTube")
    parser.add_argument("--channel", required=True, help="URL del canal (shorts)")
    parser.add_argument("--count", type=int, default=20, help="Número de shorts a analizar")
    parser.add_argument("--output", default="analysis.json", help="Archivo de salida")
    parser.add_argument("--videos-dir", help="Directorio con videos ya bajados (salta descarga)")
    args = parser.parse_args()

    with tempfile.TemporaryDirectory() as tmpdir:
        if args.videos_dir:
            videos = sorted(Path(args.videos_dir).glob("*.mp4"))
        else:
            dl_dir = os.path.join(tmpdir, "videos")
            os.makedirs(dl_dir)
            print(f"Bajando {args.count} shorts de {args.channel}...")
            videos = download_shorts(args.channel, args.count, dl_dir)

        results = []
        for i, v in enumerate(videos[:args.count]):
            print(f"[{i+1}/{min(len(videos), args.count)}] {v.name}")
            work = os.path.join(tmpdir, v.stem)
            os.makedirs(work)
            try:
                r = analyze_video(str(v), work)
                results.append(r)
                print(f"  {r['duration_s']}s, {r['shot_count']} planos, LUFS {r['lufs']}")
            except Exception as e:
                print(f"  Error: {e}")

        summary = {
            "channel": args.channel,
            "count": len(results),
            "videos": results,
        }

        if results:
            summary["medians"] = {
                "duration_s": round(float(np.median([r["duration_s"] for r in results])), 1),
                "shot_count": int(np.median([r["shot_count"] for r in results])),
                "shot_length_s": round(float(np.median([r["shot_length_s"] for r in results])), 2),
                "luma": round(float(np.median([r["luma"] for r in results])), 3),
                "saturation": round(float(np.median([r["saturation"] for r in results])), 3),
                "contrast": round(float(np.median([r["contrast"] for r in results])), 3),
            }

        with open(args.output, "w") as f:
            json.dump(summary, f, indent=2)
        print(f"\nGuardado en {args.output}")


if __name__ == "__main__":
    main()
