#!/usr/bin/env python3
"""Gate cartoon (PASA/FALLA, 0/1), sin OCR ni modelos de pago.

Decodifica todos los cuadros a 270x480: luma y cobertura visual de subtítulos.
Cabezas: componentes claros compactos en hasta cuatro muestras/s por plano.
Sin plan estima cortes con diferencia RGB (umbral .09, separación ≥.65s).
Un montaje de referencias a 1 fps permite validar el aspecto, no recuperar los
cortes ni las duraciones exactas del vídeo original. El informe lo declara.
"""
import argparse
import json
import math
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile

from PIL import Image, ImageChops, ImageStat
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from qa_look import probe
else:
    from .qa_look import probe


def components(mask):
    w, h = mask.size
    data = bytearray(mask.tobytes())
    result = []
    for index in range(w*h):
        if not data[index]:
            continue
        data[index] = 0
        stack, points = [index], []
        while stack:
            p = stack.pop()
            x, y = p%w, p//w
            points.append((x, y))
            for q in ((p-1 if x else -1), (p+1 if x+1 < w else -1), p-w, p+w):
                if 0 <= q < len(data) and data[q]:
                    data[q] = 0
                    stack.append(q)
        xs, ys = zip(*points)
        result.append((min(xs), min(ys), max(xs)+1, max(ys)+1, len(points)))
    return result


def head_present(image):
    """Región blanca redonda: área, aspecto, ocupación y borde oscuro local.

    Puede confundir objetos blancos con cabezas; no demuestra identidad facial.
    Ignora banda de subtítulos y borde superior (cielo).
    """
    image = image.convert("RGB").resize((270, 480))
    mask = Image.new("L", image.size)
    pixels = image.load()
    mask.putdata([255 if 20 < y < 405 and not 303 < y < 350 and min(pixels[x, y]) > 145
                  and max(pixels[x, y])-min(pixels[x, y]) < 55 else 0
                  for y in range(480) for x in range(270)])
    gray = image.convert("L")
    for x0, y0, x1, y1, area in components(mask):
        w, h = x1-x0, y1-y0
        fill = area/(w*h)
        if not (4 <= w <= 180 and 4 <= h <= 180 and .5 <= w/h <= 1.8 and .45 <= fill <= .94):
            continue
        outer = gray.crop((max(0, x0-2), max(0, y0-2), min(270, x1+2), min(480, y1+2)))
        if ImageStat.Stat(outer).stddev[0] > 26:
            return True
    return False


def subtitles_present(image):
    """Agrupación de glifos blancos con contraste al 62–74 %; sin usar words.json."""
    image = image.convert("RGB").resize((270, 480))
    band = image.crop((32, 298, 238, 355))
    mask = Image.new("L", band.size)
    raw = band.tobytes()
    mask.putdata([255 if min(raw[i:i+3]) >= 205 and max(raw[i:i+3])-min(raw[i:i+3]) < 45 else 0
                  for i in range(0, len(raw), 3)])
    glyphs = []
    for x0, y0, x1, y1, area in components(mask):
        w, h = x1-x0, y1-y0
        if 1 <= w <= 22 and 3 <= h <= 21 and area >= 3:
            patch = band.crop((max(0, x0-1), max(0, y0-1), min(206, x1+1), min(57, y1+1))).convert("L")
            if ImageStat.Stat(patch).stddev[0] >= 30:
                glyphs.append((x0, y0, x1, y1))
    for glyph in glyphs:
        same_line = [g for g in glyphs if abs(g[3]-glyph[3]) <= 4]
        if len(same_line) >= 2:
            left, right = min(g[0] for g in same_line), max(g[2] for g in same_line)
            if 6 <= right-left <= 190 and abs((left+right)/2-103) <= 55:
                return True
    return False


def plan_ranges(path, duration, fps):
    shots = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(shots, list) or not shots:
        raise ValueError("El plan debe ser una lista no vacía")
    ranges, words = [], None
    for i, shot in enumerate(shots):
        if "start_frame" in shot and "end_frame" in shot:
            a, b = (int(shot["start_frame"])-1)/fps, int(shot["end_frame"])/fps
        elif "start_s" in shot and "end_s" in shot:
            a, b = float(shot["start_s"]), float(shot["end_s"])
        elif "start_word" in shot:
            if words is None:
                words = json.loads(Path(path).with_name("words.json").read_text(encoding="utf-8"))
            idx = int(shot["start_word"])
            if idx < 0 or idx >= len(words):
                raise ValueError("start_word fuera de rango")
            a = 0 if i == 0 else float(words[idx]["start"])
            b = float(words[int(shots[i+1]["start_word"])]["start"]) if i+1 < len(shots) else duration
        else:
            raise ValueError(f"Plano {i+1}: faltan tiempos")
        if not math.isfinite(a+b) or not 0 <= a < b <= duration+1/fps:
            raise ValueError(f"Plano {i+1}: intervalo inválido")
        if abs(a-(ranges[-1][1] if ranges else 0)) > 1e-4:
            raise ValueError("Los planos deben ser contiguos desde cero")
        ranges.append((a, b))
    if abs(ranges[-1][1]-duration) > 1/fps+.001:
        raise ValueError("El plan no cubre todo el vídeo")
    return ranges


def evaluate(duration, ranges, luma, head_ratio, subtitle_ratio, calco=False):
    values = {"duration_s": duration, "shots": len(ranges),
              "median_shot_s": statistics.median(b-a for a, b in ranges),
              "luma_mean": luma, "head_shots_ratio": head_ratio, "subtitle_frames_ratio": subtitle_ratio}
    limits = {"duration_s": (45, 70), "shots": (35, 70), "median_shot_s": (.8, 1.8),
              "luma_mean": (.35, .70), "head_shots_ratio": (.50, 1), "subtitle_frames_ratio": (.80, 1)}
    if calco:   # W60: un calco sigue los cortes del original (medido con ffmpeg, ver formatos/cartoon.md), no el ritmo libre de 1,2 s del formato
        limits["shots"], limits["median_shot_s"] = (18, 70), (.8, 3.0)
    checks = [{"check": key, "value": values[key], "min": lo, "max": hi, "passed": lo <= values[key] <= hi}
              for key, (lo, hi) in limits.items()]
    reasons = [f"{c['check']}={c['value']:.4f} fuera de [{c['min']}, {c['max']}]" for c in checks if not c["passed"]]
    return {"gate": "qa_cartoon", "passed": not reasons, "status": "FALLA" if reasons else "PASA",
            "metrics": values, "checks": checks, "reasons": reasons}


def check_video(video, plan=None):
    video = Path(video)
    info = probe(video)
    if plan is None:
        plan = next((video.parent/n for n in ("shots.json", "plan.json") if (video.parent/n).exists()), None)
    ranges = plan_ranges(plan, info["duration"], info["fps"]) if plan else None
    cuts, head_samples = [0.0], []
    previous, count, subs, luma_sum = None, 0, 0, 0.0
    # Solo el búfer de un cuadro en memoria; métricas independientes de JSON de subtítulos.
    with tempfile.TemporaryFile(dir=video.parent) as errors:
        proc = subprocess.Popen(["ffmpeg", "-v", "error", "-i", str(video), "-map", "0:v:0",
                                 "-vf", "scale=270:480", "-fps_mode", "passthrough", "-f", "rawvideo",
                                 "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE, stderr=errors)
        try:
            while True:
                raw = proc.stdout.read(270*480*3)
                if not raw:
                    break
                if len(raw) != 270*480*3:
                    raise ValueError("Cuadro truncado al decodificar")
                image = Image.frombytes("RGB", (270, 480), raw)
                t = count/info["fps"]
                luma_sum += ImageStat.Stat(image.convert("L")).mean[0]/255
                subs += subtitles_present(image)
                if count % max(1, round(info["fps"]/4)) == 0:
                    head_samples.append((t, head_present(image)))
                thumb = image.resize((54, 96))
                thumb.paste((0, 0, 0), (0, 59, 54, 72))
                if previous is not None and ranges is None:
                    diff = sum(ImageStat.Stat(ImageChops.difference(thumb, previous)).mean)/(3*255)
                    if diff >= .09 and t-cuts[-1] >= .65:
                        cuts.append(t)
                previous = thumb
                count += 1
            code = proc.wait()
            if code:
                errors.seek(0)
                raise ValueError("ffmpeg: "+errors.read().decode(errors="replace")[-500:])
        finally:
            proc.stdout.close()
            if proc.poll() is None:
                proc.kill()
                proc.wait()
    if not count:
        raise ValueError("El vídeo no contiene cuadros")
    if ranges is None:
        ranges = list(zip(cuts, cuts[1:]+[info["duration"]]))
    heads = [any(found for t, found in head_samples if a <= t < b) for a, b in ranges]
    meta_p = video.parent/"meta.json"
    es_calco = bool(meta_p.is_file() and json.loads(meta_p.read_text(encoding="utf-8")).get("calco"))
    result = evaluate(info["duration"], ranges, luma_sum/count, sum(heads)/len(heads), subs/count, calco=es_calco)
    ratio = info["width"]/info["height"]
    if abs(ratio-9/16) > .005:
        result["reasons"].append("Se exige encuadre 9:16")
        result.update(passed=False, status="FALLA")
    result.update(video=str(video), frames=count, shots_source=str(plan) if plan else "detección visual estimada",
                  head_samples=len(head_samples), ranges=ranges,
                  limitations="Heurística visual, no OCR ni reconocimiento facial; cortes estimados sin plan.",
                  low_temporal_resolution=info["fps"] < 4)
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("video", type=Path)
    p.add_argument("--plan", "--shots", type=Path)
    p.add_argument("--json", action="store_true")
    args = p.parse_args()
    try:
        result = check_video(args.video, args.plan)
    except (OSError, ValueError, KeyError, TypeError, IndexError, ZeroDivisionError) as exc:
        result = {"gate": "qa_cartoon", "passed": False, "status": "FALLA", "reasons": [str(exc)]}
    print(json.dumps(result, ensure_ascii=False, indent=2) if args.json else
          result["status"]+" — "+("; ".join(result["reasons"]) or json.dumps(result["metrics"], ensure_ascii=False)))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
