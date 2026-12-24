#!/usr/bin/env python3
"""Gate local de microhistorias: PASA/FALLA y salida 0/1. Similitud visual heurística."""
import argparse
import csv
import difflib
import io
import json
import math
from pathlib import Path
import re
import shutil
import statistics
import sys
import unicodedata
from fractions import Fraction

from PIL import Image, ImageChops, ImageStat

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from pipeline.ia_video.common import load_project, loudness, lufs_objetivo, probe, run, timeline, write_json
from pipeline.ia_video.montar import subtitle_events
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")


def frame(video, seconds):
    result = run(["ffmpeg", "-v", "error", "-ss", f"{seconds:.6f}", "-i", video,
                  "-frames:v", "1", "-vf", "scale=720:-2", "-f", "image2pipe", "-c:v", "png", "-"])
    with Image.open(io.BytesIO(result.stdout)) as image:
        return image.convert("RGB")


def frames_at(video, times, fps):
    """Extrae todas las muestras en una decodificación; no crea archivos temporales."""
    indices = [round(t * fps) for t in times]
    unique = sorted(set(indices))
    if not unique:
        return []
    expression = "+".join(f"eq(n,{n})" for n in unique)
    width, height = 720, 1280
    raw = run(["ffmpeg", "-v", "error", "-i", video, "-an", "-vf",
               f"select='{expression}',scale={width}:{height}", "-fps_mode", "vfr",
               "-frames:v", len(unique), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]).stdout
    size = width * height * 3
    if len(raw) != size * len(unique):
        raise ValueError("No se pudieron extraer todas las muestras del video")
    images = {n: Image.frombytes("RGB", (width, height), raw[i * size:(i + 1) * size]) for i, n in enumerate(unique)}
    return [images[n] for n in indices]


def detect_cuts(video, duration, threshold=.16):
    """Diferencia RGB a 10 Hz en ventanas de 0,3 s; agrupa un fundido como un solo corte.

    No toma el número de planos del JSON como evidencia de cortes. Movimiento rápido
    y cortes de composición muy parecida pueden necesitar revisión del umbral.
    """
    width, height, hz = 96, 170, 10
    raw = run(["ffmpeg", "-v", "error", "-i", video, "-t", min(duration, 70), "-an",
               "-vf", f"fps={hz},scale={width}:{height}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]).stdout
    size = width * height * 3
    history, candidates = [], []
    for i in range(len(raw) // size):
        image = Image.frombytes("RGB", (width, height), raw[i * size:(i + 1) * size])
        # Los subtítulos propios se excluyen de la detección de cortes, no del OCR.
        image.paste((0, 0, 0), (0, round(height * .59), width, round(height * .77)))
        if history:
            score = max(sum(ImageStat.Stat(ImageChops.difference(image, old)).mean) / (3 * 255) for old in history)
            if score >= threshold:
                candidates.append((i / hz, score))
        history.append(image)
        history = history[-3:]
    clusters = []
    for candidate in candidates:
        if clusters and candidate[0] - clusters[-1][-1][0] <= .4 + 1e-6:
            clusters[-1].append(candidate)
        else:
            clusters.append([candidate])
    # El primer cruce aproxima el inicio del cambio; el centro evita sesgar los fundidos.
    cuts = [cluster[0][0] for cluster in clusters if .25 < cluster[0][0] < duration - .25]
    return cuts


def histogram(image):
    width, height = image.size
    crop = image.crop((round(width * .25), round(height * .12), round(width * .75), round(height * .59)))
    crop = crop.resize((64, 64)).convert("HSV")
    bins = [0] * (12 * 4 * 4)
    pixels = crop.load()
    for h, s, v in (pixels[x, y] for y in range(64) for x in range(64)):
        bins[(min(11, h * 12 // 256) * 4 + s * 4 // 256) * 4 + v * 4 // 256] += 1
    return [value / 4096 for value in bins]


def similarity(a, b):
    return min(1.0, sum(math.sqrt(x * y) for x, y in zip(a, b)))


def coherence(samples, threshold=.55):
    groups, odd, warnings = {}, [], []
    for shot, image in samples:
        descriptor = histogram(image)
        for character in shot["personajes"]:
            groups.setdefault(character, []).append((shot["plano"], descriptor))
    details = []
    for character, entries in groups.items():
        if len(entries) < 2:
            warnings.append(f"{character}: aparece en un solo plano; no se puede comparar continuidad")
            continue
        anchor = max(range(len(entries)), key=lambda i: sum(similarity(entries[i][1], d) for _, d in entries))
        for shot_id, descriptor in entries:
            value = similarity(entries[anchor][1], descriptor)
            details.append({"personaje": character, "plano": shot_id, "similitud": round(value, 4),
                            "plano_referencia": entries[anchor][0]})
            if value < threshold:
                odd.append({"personaje": character, "plano": shot_id, "similitud": round(value, 4)})
    return details, odd, warnings


def normalized_words(text):
    text = "".join(c for c in unicodedata.normalize("NFKD", text.lower()) if not unicodedata.combining(c))
    return set(re.findall(r"[a-z0-9]+", text))


def matches_allowed(token, allowed, ratio=.85):
    """OCR confunde pares como «rn»/«m»: un token del subtítulo activo cuenta aunque difiera en 1-2 letras
    (similitud >= 0,85). Una palabra distinta del subtítulo sigue marcándose como texto ajeno."""
    def fold(value):
        return value.replace("rn", "m").replace("vv", "w").replace("cl", "d")
    return token in allowed or any(
        fold(token) == fold(word) or (len(token) >= 5 and len(word) >= 5 and
                                      difflib.SequenceMatcher(None, token, word).ratio() >= ratio)
        for word in allowed)


def foreign_text(image, at, subtitles, executable="tesseract"):
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    result = run([executable, "stdin", "stdout", "--psm", "11", "tsv"], input=buffer.getvalue(), timeout=30)
    allowed = set()
    for cue in subtitles:
        if cue["inicio"] <= at < cue["fin"]:
            allowed.update(normalized_words(cue["texto"]))
    hits = []
    for row in csv.DictReader(io.StringIO(result.stdout.decode(errors="replace")), delimiter="\t"):
        value = row.get("text", "").strip()
        tokens = normalized_words(value)
        if not tokens or max(map(len, tokens)) < 3 or float(row["conf"]) < 65:
            continue
        x, y, w, h = (int(row[key]) for key in ("left", "top", "width", "height"))
        in_subtitle = .08 <= (x + w / 2) / image.width <= .92 and .59 <= (y + h / 2) / image.height <= .77
        if in_subtitle and all(matches_allowed(token, allowed) for token in tokens):
            continue
        hits.append({"texto": value, "confianza": round(float(row["conf"]), 1), "caja": [x, y, w, h]})
    return hits


def check_video(video, project=None, cut_threshold=.16, similarity_threshold=.55):
    video = Path(video)
    if not 0 < cut_threshold < 1 or not 0 < similarity_threshold <= 1:
        raise ValueError("Los umbrales deben estar entre 0 y 1")
    base = Path(project) if project else video.parent
    plan, _ = load_project(base)
    ranges = timeline(plan)
    metadata = probe(video)
    stream = next((s for s in metadata["streams"] if s["codec_type"] == "video"), None)
    if stream is None:
        raise ValueError("El archivo no tiene video")
    duration = float(stream.get("duration", metadata["format"]["duration"]))
    fps = float(Fraction(stream["avg_frame_rate"]))
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError("Duración inválida")
    checks, warnings = [], []

    def add(name, value, passed, explanation):
        checks.append({"check": name, "value": value, "passed": bool(passed), "criterio": explanation})

    add("duracion", duration, 25 <= duration <= 65, "25–65 s")
    add("resolucion_fps", [stream["width"], stream["height"], fps],
        (stream["width"], stream["height"]) == (1080, 1920) and abs(fps - 30) < .01, "1080x1920, 30 fps")
    add("plan_sincronizado", duration - ranges[-1]["fin"], abs(duration - ranges[-1]["fin"]) <= 2 / 30,
        "La duración real coincide con planos.json (±2 cuadros)")
    cuts = detect_cuts(video, duration, cut_threshold)
    boundaries = [0, *cuts, duration]
    lengths = [b - a for a, b in zip(boundaries, boundaries[1:])]
    add("planos_detectados", len(lengths), 8 <= len(lengths) <= 18, "8–18 planos detectados en imagen")
    add("plano_maximo", max(lengths), max(lengths) <= 6 + 1 / 30, "Ningún plano mayor de 6 s")
    expected_cuts = [span["inicio"] for span in ranges[1:]]
    missing_cuts = [round(t, 3) for t in expected_cuts if not any(abs(t - cut) <= .4 for cut in cuts)]
    add("cortes_del_plan", missing_cuts, not missing_cuts, "Cada transición prevista tiene evidencia visual a ±0,4 s")
    images, sample_frames, requests = [], [], []
    for shot, span in zip(plan["planos"], ranges):
        if span["fin"] > duration + 1 / 30:
            continue
        for fraction in (.25, .5, .75):
            at = span["inicio"] + (span["fin"] - span["inicio"]) * fraction
            requests.append((at, shot, fraction))
    for (at, shot, fraction), image in zip(requests, frames_at(video, [item[0] for item in requests], fps)):
        sample_frames.append((at, shot["plano"], image))
        if fraction == .5:
            images.append((shot, image))
    details, odd, identity_warnings = coherence(images, similarity_threshold)
    warnings += identity_warnings
    add("coherencia", odd, bool(details) and not odd, f"Histograma central HSV ≥ {similarity_threshold:g}; exige al menos una comparación")
    warnings.append("Coherencia = color del recorte central, no identidad facial; revisa manualmente caras, manos, ropa y eje. OCR muestrea tres cuadros por plano.")
    ocr = shutil.which("tesseract")
    findings = []
    if ocr:
        subtitles = subtitle_events(plan)
        for at, shot_id, image in sample_frames:
            for hit in foreign_text(image, at, subtitles, ocr):
                findings.append({"plano": shot_id, "segundo": round(at, 3), **hit})
        add("texto_ajeno", findings, not findings, "OCR sin texto ajeno; solo admite el subtítulo activo en su posición")
    else:
        warnings.append("Tesseract no está instalado: OCR OMITIDO; revisa texto y marcas de agua a mano")
        checks.append({"check": "texto_ajeno", "value": None, "passed": True, "omitido": True,
                       "criterio": "OCR opcional si Tesseract no está instalado"})
    measured_lufs = None
    if any(s["codec_type"] == "audio" for s in metadata["streams"]):
        value = float(loudness(video)["input_i"])
        measured_lufs = value if math.isfinite(value) else None
    diana = lufs_objetivo(plan)
    add("audio_lufs", measured_lufs, measured_lufs is not None and abs(measured_lufs - diana["target"]) <= diana["tol"],
        f"{diana['target']:g} ±{diana['tol']:g} LUFS; silencio o falta de audio falla")
    reasons = [f"{item['check']}: {item['criterio']}" for item in checks if not item["passed"]]
    return {"gate": "qa_historia", "passed": not reasons, "status": "FALLA" if reasons else "PASA",
            "video": str(video), "reasons": reasons, "avisos": warnings, "checks": checks,
            "cortes": cuts, "coherencia": details,
            "umbrales": {"corte": cut_threshold, "similitud": similarity_threshold}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path)
    parser.add_argument("--proyecto", type=Path, help="Carpeta con planos.json y biblia.json")
    parser.add_argument("--umbral-corte", type=float, default=.16)
    parser.add_argument("--umbral-similitud", type=float, default=.55)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--reporte", type=Path)
    args = parser.parse_args()
    try:
        result = check_video(args.video, args.proyecto, args.umbral_corte, args.umbral_similitud)
    except (OSError, ValueError, KeyError, TypeError, ZeroDivisionError) as exc:
        result = {"gate": "qa_historia", "passed": False, "status": "FALLA", "reasons": [str(exc)]}
    if args.reporte:
        args.reporte.parent.mkdir(parents=True, exist_ok=True)
        write_json(args.reporte, result)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    else:
        print(result["status"] + " — " + ("; ".join(result["reasons"]) or "bandas de microhistoria válidas"))
        for warning in result.get("avisos", []):
            print("AVISO: " + warning)
        for hit in next((c["value"] for c in result.get("checks", []) if c["check"] == "coherencia"), []):
            print(f"Plano raro: {hit['plano']}, {hit['personaje']}, similitud {hit['similitud']}")
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
