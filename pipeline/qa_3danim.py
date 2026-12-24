#!/usr/bin/env python3
"""Gate visual 3D animado. PASA/FALLA y código 0/1; Pillow, numpy, ffmpeg.

Mide a 540x960, centro 60% (sin bandas de subtítulos). Laplaciano en niveles
0..255; ruido = RMS del residuo de Gaussian(.8) en el 60% menos contrastado.
Reporta medianas entre planos, no certifica fotorealismo ni exactitud anatómica.
"""
import argparse
import json
import math
import re
import statistics
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parent))
from qa_look import extract_frame, probe

LIMITS = {"sharpness": (6.0, None), "noise": (0, .035),
          "saturation": (.25, .65), "shot_median_s": (1.2, 3.5)}
MAX_PLANO_CAMARA_S = 7.5   # W25b: un plano de cámara continua puede durar hasta 7,5 s; la mediana se mide por tramo


def measure(image):
    rgb = image.convert("RGB").resize((540, 960), Image.Resampling.LANCZOS)
    center = rgb.crop((108, 192, 432, 768))
    gray = np.asarray(center.convert("L"), dtype=np.float64)
    lap = (gray[:-2, 1:-1] + gray[2:, 1:-1] + gray[1:-1, :-2] +
           gray[1:-1, 2:] - 4 * gray[1:-1, 1:-1])
    blurred = np.asarray(center.convert("L").filter(ImageFilter.GaussianBlur(.8)), dtype=float)
    grad = np.hypot(*np.gradient(blurred))
    mask = grad <= np.quantile(grad, .60)
    residual = (gray - blurred) / 255
    return {"sharpness": float(lap.var()),
            "noise": float(np.sqrt(np.mean(residual[mask] ** 2))),
            "saturation": float(np.asarray(rgb.convert("HSV"), dtype=float)[:, :, 1].mean() / 255)}


def intervals_from_plan(shots, info, words=None):
    if not isinstance(shots, list) or not shots:
        raise ValueError("El plan debe ser una lista no vacía")
    intervals, previous = [], 0
    tolerance = 1 / info["fps"] + 1e-6
    for i, shot in enumerate(shots):
        if "start_frame" in shot and "end_frame" in shot:
            a, b = (int(shot["start_frame"]) - 1) / info["fps"], int(shot["end_frame"]) / info["fps"]
        elif "start_s" in shot and "end_s" in shot:
            a, b = float(shot["start_s"]), float(shot["end_s"])
        elif "start_word" in shot and words:
            a = 0 if i == 0 else float(words[int(shot["start_word"])]["start"])
            b = float(words[int(shots[i + 1]["start_word"])]["start"]) if i + 1 < len(shots) else info["duration"]
        else:
            raise ValueError(f"Plano {i + 1}: faltan tiempos o words.json")
        if not all(math.isfinite(v) for v in (a, b)) or not 0 <= a < b <= info["duration"] + tolerance:
            raise ValueError(f"Plano {i + 1}: intervalo inválido")
        if abs(a - previous) > tolerance:
            raise ValueError(f"Plano {i + 1}: hueco o solape")
        intervals.append((a, b))
        previous = b
    if abs(previous - info["duration"]) > tolerance:
        raise ValueError("El plan no cubre todo el vídeo")
    return intervals


def detect_intervals(video, info):
    """Sin plan, detecta cortes. Un vídeo estático largo no recibe tiempos inventados."""
    proc = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(video), "-an", "-vf",
                           "scale=160:284,select='gt(scene,0.20)',showinfo", "-f", "null", "-"],
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode:
        raise ValueError("ffmpeg no pudo detectar los cortes")
    cuts = sorted({float(t) for t in re.findall(r"pts_time:([\d.]+)", proc.stderr)})
    bounds = [0] + [t for t in cuts if .05 < t < info["duration"] - .05] + [info["duration"]]
    return list(zip(bounds, bounds[1:]))


def tramos_de_plan(shots, intervals):
    """Tramos de cámara (inicio-fin en s del video) de los planos con `tramos`; un plano sin tramos cuenta entero.
    Devuelve (tramos, planos_largos_sin_camara): uno que pasa de 3,5 s con cámara fija no se perdona."""
    tramos, largos = [], []
    for sh, (a, b) in zip(shots, intervals):
        trs = sh.get("tramos") if isinstance(sh, dict) else None
        if isinstance(trs, list) and trs and all(isinstance(t, dict) for t in trs):
            cuts = [(a + float(t["ini"]) - float(trs[0]["ini"]), a + float(t["fin"]) - float(trs[0]["ini"])) for t in trs]
            tramos.extend((x, min(y, b)) for x, y in cuts)
            quieta = all((t.get("camara") or "fija") == "fija" for t in trs)
        else:
            tramos.append((a, b))
            quieta = (sh.get("camara") or "fija") == "fija" if isinstance(sh, dict) else True
        if (b - a) > MAX_PLANO_CAMARA_S or (quieta and (b - a) > LIMITS["shot_median_s"][1]):
            largos.append(round(b - a, 2))
    return tramos, largos


def evaluate(frames, info, intervals, tramos=None, largos=()):
    if not frames or not intervals:
        raise ValueError("Sin muestras o planos")
    metrics = {key: statistics.median(frame[key] for frame in frames)
               for key in ("sharpness", "noise", "saturation")}
    metrics["shot_median_s"] = statistics.median(b - a for a, b in (tramos or intervals))
    checks = [{"check": "aspect_9_16", "value": [info["width"], info["height"]],
               "passed": info["width"] * 16 == info["height"] * 9}]
    for key, (low, high) in LIMITS.items():
        val = metrics[key]
        checks.append({"check": key, "value": val, "min": low, "max": high,
                       "passed": math.isfinite(val) and val >= low and (high is None or val <= high)})
    if tramos is not None:
        checks.append({"check": "plano_largo_sin_camara", "value": list(largos), "passed": not largos})
    reasons = [f"{c['check']}: {c['value']} fuera de la banda" for c in checks if not c["passed"]]
    return {"gate": "qa_3danim", "status": "FALLA" if reasons else "PASA", "passed": not reasons,
            "reasons": reasons, "checks": checks, "medians": metrics, "samples": len(frames), "frames": frames}


def check_video(video, shots_path=None):
    video = Path(video)
    info = probe(video)
    tramos, largos = None, ()
    if shots_path is None:
        shots_path = next((video.parent / name for name in ("shots.json", "plan.json")
                           if (video.parent / name).exists()), None)
    if shots_path:
        shots_path = Path(shots_path)
        word_path = shots_path.parent / "words.json"
        words = json.loads(word_path.read_text(encoding="utf-8")) if word_path.exists() else None
        shots = json.loads(shots_path.read_text(encoding="utf-8"))
        intervals = intervals_from_plan(shots, info, words)
        if any(isinstance(x, dict) and x.get("tramos") for x in shots):
            tramos, largos = tramos_de_plan(shots, intervals)
    else:
        intervals = detect_intervals(video, info)
    frames = []
    for start, end in intervals:
        t = min((start + end) / 2, info["duration"] - 1 / info["fps"])
        frames.append({"time": t, **measure(extract_frame(video, t))})
    result = evaluate(frames, info, intervals, tramos, largos)
    result.update(video=str(video), timing_source=str(shots_path) if shots_path else "cortes ffmpeg",
                  info=info, intervals=intervals)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("video")
    parser.add_argument("--shots", type=Path)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        result = check_video(args.video, args.shots)
    except (OSError, ValueError, KeyError, TypeError, IndexError, ZeroDivisionError) as exc:
        result = {"gate": "qa_3danim", "status": "FALLA", "passed": False, "reasons": [str(exc)]}
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    else:
        print(result["status"] + " — qa_3danim")
        for check in result.get("checks", []):
            print(f"  {check['check']}: {check['value']} ({'PASA' if check['passed'] else 'FALLA'})")
        for reason in result["reasons"]:
            print(f"  {reason}")
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
