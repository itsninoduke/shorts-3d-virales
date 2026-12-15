#!/usr/bin/env python3 -I
"""QA gate: mide el short final contra las dianas virales. FAIL bloquea publicacion.

Dianas (50 outliers):
- Duracion: 25-40s (mediana 29.97)
- Loudness: -12 a -9 LUFS (diana -10.4)
- Caption share: 40-65% (diana 52%)
- Resolucion: 1080x1920 (9:16)
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

TARGETS = {
    "duration_s": {"min": 20, "max": 45, "target": 30},
    "lufs": {"min": -12, "max": -9, "target": -10.4},
    "caption_share": {"min": 0.40, "max": 0.65, "target": 0.52},
    "width": 1080,
    "height": 1920,
}


def probe(video: Path) -> dict:
    """Extrae metadatos del video con ffprobe."""
    cmd = [
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration:stream=width,height,codec_type",
        "-of", "json", str(video),
    ]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f"ffprobe fallo: {r.stderr[:300]}")
    return json.loads(r.stdout)


def measure_lufs(video: Path) -> float | None:
    """Mide loudness integrada con ffmpeg loudnorm."""
    cmd = [
        "ffmpeg", "-i", str(video), "-af", "loudnorm=print_format=json",
        "-f", "null", "-",
    ]
    r = subprocess.run(cmd, capture_output=True, text=True)
    # Parse JSON from stderr
    stderr = r.stderr
    try:
        json_start = stderr.rindex("{")
        json_end = stderr.rindex("}") + 1
        data = json.loads(stderr[json_start:json_end])
        return float(data.get("input_i", 0))
    except (ValueError, json.JSONDecodeError):
        return None


def main():
    p = argparse.ArgumentParser(description="QA del short final")
    p.add_argument("video", help="*_final.mp4")
    p.add_argument("--subs", help="subs.srt (para medir caption_share)")
    p.add_argument("--strict", action="store_true", help="todo debe estar en rango")
    args = p.parse_args()

    video = Path(args.video)
    if not video.exists():
        sys.exit(f"No existe: {video}")

    errors = []
    warnings = []

    print(f"\n  === QA: {video.name} ===\n")

    # Probe
    info = probe(video)
    duration = float(info["format"]["duration"])
    streams = info.get("streams", [])
    video_stream = next((s for s in streams if s.get("codec_type") == "video"), {})
    w = int(video_stream.get("width", 0))
    h = int(video_stream.get("height", 0))

    # Duration
    t = TARGETS["duration_s"]
    status = "OK" if t["min"] <= duration <= t["max"] else "FAIL"
    if status == "FAIL":
        errors.append(f"Duracion {duration:.1f}s fuera de [{t['min']}-{t['max']}]")
    print(f"  Duracion: {duration:.1f}s (diana {t['target']}s) [{status}]")

    # Resolution
    res_ok = (w == TARGETS["width"] and h == TARGETS["height"])
    if not res_ok:
        if w > 0 and h > 0 and h > w:
            warnings.append(f"Resolucion {w}x{h}, no es 1080x1920")
        else:
            errors.append(f"Resolucion {w}x{h} — necesita 1080x1920 (9:16)")
    print(f"  Resolucion: {w}x{h} {'OK' if res_ok else 'WARN'}")

    # LUFS
    lufs = measure_lufs(video)
    if lufs is not None:
        t = TARGETS["lufs"]
        lufs_ok = t["min"] <= lufs <= t["max"]
        if not lufs_ok:
            warnings.append(f"LUFS {lufs:.1f} fuera de [{t['min']}, {t['max']}]")
        print(f"  LUFS: {lufs:.1f} (diana {t['target']}) [{'OK' if lufs_ok else 'WARN'}]")
    else:
        print("  LUFS: no se pudo medir")

    # Caption share (if subs provided)
    if args.subs:
        subs_path = Path(args.subs)
        if subs_path.exists():
            text = subs_path.read_text()
            # Count subtitle duration from SRT timestamps
            import re
            times = re.findall(r'(\d{2}):(\d{2}):(\d{2}),(\d{3})', text)
            if len(times) >= 2:
                starts = []
                ends = []
                for i in range(0, len(times), 2):
                    t_parts = times[i]
                    s = int(t_parts[0])*3600 + int(t_parts[1])*60 + int(t_parts[2]) + int(t_parts[3])/1000
                    starts.append(s)
                    if i+1 < len(times):
                        t_parts = times[i+1]
                        e = int(t_parts[0])*3600 + int(t_parts[1])*60 + int(t_parts[2]) + int(t_parts[3])/1000
                        ends.append(e)
                sub_dur = sum(e - s for s, e in zip(starts, ends))
                cs = sub_dur / duration if duration > 0 else 0
                t = TARGETS["caption_share"]
                cs_ok = t["min"] <= cs <= t["max"]
                if not cs_ok:
                    warnings.append(f"Caption share {cs:.0%} fuera de [{t['min']:.0%}, {t['max']:.0%}]")
                print(f"  Caption share: {cs:.0%} (diana {t['target']:.0%}) [{'OK' if cs_ok else 'WARN'}]")

    # Verdict
    print()
    if errors:
        for e in errors:
            print(f"  \033[31mERROR\033[0m {e}")
    if warnings:
        for w in warnings:
            print(f"  \033[33mAVISO\033[0m {w}")

    if errors:
        print(f"\n  \033[31mFAIL\033[0m — corregir antes de publicar.\n")
        sys.exit(1)
    elif warnings and args.strict:
        print(f"\n  \033[31mFAIL (strict)\033[0m\n")
        sys.exit(1)
    else:
        print(f"\n  \033[32mPASA\033[0m\n")


if __name__ == "__main__":
    main()
