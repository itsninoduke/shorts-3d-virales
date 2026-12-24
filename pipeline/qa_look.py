#!/usr/bin/env python3
"""Gate PSX: medianas de aspecto y bloques RGB 4x4 exactos; salida 0/1.

Usa shots.json/plan.json junto al vídeo (o --shots); sin plan, un cuadro/s.
Mide la salida que manda el perfil (meta.json o --perfil): corto ×4 1080x1920, «largo» ×6 1620x2880.
Luma BT.601 y saturación HSV, normalizadas a 0–1. Excluye y=55–80% de
las estadísticas de color, pero comprueba bloques en TODO el cuadro.
"""
import argparse
import io
import json
import math
import random
import statistics
import subprocess
import sys
from fractions import Fraction
from pathlib import Path

from PIL import Image, ImageStat

sys.path.insert(0, str(Path(__file__).resolve().parent))
import registro
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

BLOQUE_TOL_LOSSY = 12
BASE = (270, 480)   # resolución de render PSX; la entrega es un múltiplo entero (×4 corto, ×6 perfil «largo»)

LIMITS = {"luma_mean": (.30, .60), "luma_p01": (0, .18), "luma_p99": (.74, .97),
          "luma_std": (.12, .26), "saturation_mean": (.20, .75)}


# Perfil «corte» (informacional-corte): día claro, saturado, sin cuadrícula PSX; 540x960 (clay), 1080x1920 o 1440x2560.
LIMITS_CORTE = {"luma_mean": (.30, .62), "luma_p01": (0, .20), "luma_p99": (.70, 1.0),
                "luma_std": (.12, .30), "saturation_mean": (.20, .80)}
RESOLUCIONES_CORTE = {(540, 960), (1080, 1920), (1440, 2560)}


def salida(perfil=None):
    """Salida que manda el perfil: (escala entera, (ancho, alto), tolerancia de bloque). Corto = ×4 1080x1920 sin
    pérdida (tolerancia 0); «largo» = ×6 1620x2880 H.264 CRF 15 (tolerancia 12 por canal: la compresión ensucia
    los bloques, una ampliación suavizada sigue fallando: 72 % de bloques planos contra 99 % en una real).
    Es la misma salida que entrega `armar` (`final` del JSON del perfil), así el gate mide lo que se publica."""
    profile = registro.get_format("low-poly", estilo="psx", perfil=perfil)
    final = profile.get("final") or {}
    scale = int(final.get("scale") or profile.get("upscale") or 4)
    resolution = tuple(final.get("resolution") or profile["qa"]["resolution"][0])
    if resolution != (BASE[0] * scale, BASE[1] * scale):
        raise ValueError(f"Perfil {perfil or 'corto'}: resolución {resolution} no es ×{scale} de {BASE}")
    return scale, resolution, (BLOQUE_TOL_LOSSY if int(final.get("crf") or 0) > 0 else 0)


def perfil_del_proyecto(video):
    """Perfil de duración/salida que declara el meta.json junto al video (None si no hay)."""
    meta = Path(video).resolve().parent / "meta.json"
    try:
        return json.loads(meta.read_text(encoding="utf-8")).get("perfil")
    except (OSError, ValueError):
        return None


def probe(video):
    result = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0",
                             "-show_entries", "stream=width,height,avg_frame_rate,duration:format=duration",
                             "-of", "json", str(video)], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if result.returncode:
        raise ValueError(f"ffprobe: {result.stderr[-500:]}")
    data = json.loads(result.stdout)
    if not data.get("streams"):
        raise ValueError("El archivo no tiene vídeo")
    stream = data["streams"][0]
    fps = float(Fraction(stream["avg_frame_rate"]))
    duration = float(stream.get("duration", data.get("format", {}).get("duration", 0)))
    if not math.isfinite(duration) or duration <= 0 or fps <= 0:
        raise ValueError("Duración o fps inválidos")
    return {"width": stream["width"], "height": stream["height"], "fps": fps, "duration": duration}


def sample_times(video, info, shots_path=None):
    if shots_path is None:
        shots_path = next((video.parent / name for name in ("shots.json", "plan.json")
                           if (video.parent / name).exists()), None)
    if shots_path is None:
        return [min(i + .5, max(0, info["duration"] - 1 / info["fps"]))
                for i in range(math.ceil(info["duration"]))], "1/s"
    shots = json.loads(shots_path.read_text(encoding="utf-8"))
    if not isinstance(shots, list) or not shots:
        raise ValueError("El plan debe ser una lista no vacía")
    times = []
    words = None
    for i, shot in enumerate(shots):
        if "start_frame" in shot and "end_frame" in shot:
            start, end = (int(shot["start_frame"]) - 1) / info["fps"], int(shot["end_frame"]) / info["fps"]
        elif "start_s" in shot and "end_s" in shot:
            start, end = float(shot["start_s"]), float(shot["end_s"])
        elif "start_word" in shot:
            if words is None:
                words = json.loads((shots_path.parent / "words.json").read_text(encoding="utf-8"))
            start = 0 if i == 0 else float(words[int(shot["start_word"])]["start"])
            end = (float(words[int(shots[i + 1]["start_word"])]["start"])
                   if i + 1 < len(shots) else info["duration"])
        else:
            raise ValueError(f"Plano {i + 1}: faltan tiempos, frames o start_word")
        if not 0 <= start < end <= info["duration"] + 1 / info["fps"]:
            raise ValueError(f"Plano {i + 1}: intervalo fuera del vídeo")
        times.append(min((start + end) / 2, max(0, info["duration"] - 1 / info["fps"])))
    return times, str(shots_path)


def extract_frame(video, time_s):
    result = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{time_s:.9f}", "-i", str(video),
                             "-frames:v", "1", "-f", "image2pipe", "-c:v", "png", "-pix_fmt", "rgb24", "-"],
                            capture_output=True)
    if result.returncode or not result.stdout:
        raise ValueError(f"No se pudo extraer el cuadro en {time_s:.3f}s: "
                         + result.stderr.decode(errors="replace")[-400:])
    with Image.open(io.BytesIO(result.stdout)) as image:
        return image.convert("RGB")


def measure(image):
    small = image.convert("RGB").resize((270, 480), Image.Resampling.NEAREST)
    mask = Image.new("L", small.size, 255)
    mask.paste(0, (0, 264, 270, 384))
    luma = small.convert("L")
    stats = ImageStat.Stat(luma, mask)
    histogram = luma.histogram(mask)
    def percentile(q):
        target, count = sum(histogram) * q, 0
        for value, n in enumerate(histogram):
            count += n
            if count >= target:
                return value / 255
        return 1.0
    return {"luma_mean": stats.mean[0] / 255, "luma_p01": percentile(.01),
            "luma_p99": percentile(.99), "luma_std": stats.stddev[0] / 255,
            "saturation_mean": ImageStat.Stat(small.convert("HSV").getchannel("S"), mask).mean[0] / 255}


def block_ratio(image, samples=2048, scale=4, tol=0):
    """Muestra uniforme reproducible; igualdad exacta (tol=0) o con tolerancia por canal si la salida es H.264.
    `scale` = lado del bloque (4 corto, 6 largo)."""
    if image.size != (BASE[0] * scale, BASE[1] * scale):
        return 0.0
    pixels = image.load()
    equal = 0
    for index in random.Random(270480).sample(range(BASE[0] * BASE[1]), samples):
        x, y = (index % BASE[0]) * scale, (index // BASE[0]) * scale
        color = pixels[x, y]
        equal += all(max(abs(a - b) for a, b in zip(pixels[x + dx, y + dy], color)) <= tol
                     for dy in range(scale) for dx in range(scale))
    return equal / samples


def check_video(video, shots_path=None, perfil="psx", salida_perfil=None):
    video = Path(video)
    salida_perfil = salida_perfil or perfil_del_proyecto(video)   # duración/entrega («largo» ×6); `perfil` = aspecto psx|corte
    scale, _, tol = salida(salida_perfil)
    info = probe(video)
    times, source = sample_times(video, info, shots_path)
    frames = []
    for time_s in times:
        image = extract_frame(video, time_s)
        frames.append({"time": time_s, **measure(image),
                       "blocks_equal": 1.0 if perfil == "corte" else block_ratio(image, scale=scale, tol=tol)})
    return evaluate_frames(video, info, frames, source, perfil, salida_perfil)


def evaluate_frames(video, info, frames, source, perfil="psx", salida_perfil=None):
    """Mismo gate de aspecto, con muestras ya extraídas por otro gate."""
    scale, resolution, _ = salida(salida_perfil or perfil_del_proyecto(video))
    limites = LIMITS_CORTE if perfil == "corte" else LIMITS
    medians = {key: statistics.median(frame[key] for frame in frames) for key in LIMITS}
    checks = [{"check": key, "value": medians[key], "min": low, "max": high,
               "passed": low <= medians[key] <= high} for key, (low, high) in limites.items()]
    res_ok = (info["width"], info["height"]) in RESOLUCIONES_CORTE if perfil == "corte" else (info["width"], info["height"]) == resolution
    checks.append({"check": "resolution", "value": [info["width"], info["height"]], "passed": res_ok})
    # Cada cuadro muestreado debe superar el 95%; la mediana no oculta un plano mal escalado.
    ratio = min(frame["blocks_equal"] for frame in frames)
    checks.append({"check": f"integer_x{scale}", "value": ratio, "min": .95, "passed": ratio >= .95})
    reasons = []
    for check in checks:
        if check["passed"]:
            continue
        if check["check"] == "resolution":
            reasons.append(f"resolución {info['width']}x{info['height']}; se exige {resolution[0]}x{resolution[1]}" + (" (o 540x960/1440x2560)" if perfil == "corte" else ""))
        elif check["check"].startswith("integer_x"):
            reasons.append(f"bloques {scale}x{scale} iguales: {ratio:.2%}; se exige ≥95% en cada muestra")
        else:
            reasons.append(f"{check['check']}={check['value']:.4f} fuera de [{check['min']}, {check['max']}]")
    passed = not reasons
    return {"gate": "qa_look", "passed": passed, "status": "PASA" if passed else "FALLA",
            "reasons": reasons, "video": str(video), "sampling": source, "samples": len(frames),
            "medians": medians, "checks": checks, "frames": frames,
            "perfil": perfil, "salida": salida_perfil or "corto", "escala": scale}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path)
    parser.add_argument("--shots", "--plan", type=Path)
    parser.add_argument("--salida", help="perfil de salida del formato (p. ej. largo = ×6 1620x2880); por defecto el de meta.json")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--perfil", choices=("psx", "corte"), default="psx")
    args = parser.parse_args()
    try:
        result = check_video(args.video, args.shots, args.perfil, args.salida)
    except (OSError, ValueError, KeyError, TypeError, IndexError, ZeroDivisionError) as exc:
        result = {"gate": "qa_look", "passed": False, "status": "FALLA", "reasons": [str(exc)]}
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(result["status"] + " — " + ("; ".join(result["reasons"]) or "aspecto PSX y ampliación entera válidos"))
        for key, value in result.get("medians", {}).items():
            print(f"  {key}: {value:.4f}")
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
