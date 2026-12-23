#!/usr/bin/env python3
"""Gate medible de miniaturas PNG/JPEG o vídeo: PASA/FALLA, código 0/1.

Vídeo: un cuadro por segundo o uno por plano (--shots). Todos deben pasar.
--crop ignora un marco de escritorio explícito; no amplía ni altera la luma.
"""
import argparse
import json
import math
from pathlib import Path
import sys

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pipeline import qa_look, thumb_vision


def check_image(image, crop=None):
    image, crop = thumb_vision.crop_image(image, crop)
    w, h = image.size
    metrics = thumb_vision.measure(image)
    # Variante de paneles (columnas de color): menos contraste global y títulos más pequeños.
    panels = metrics["panels"] >= 2
    luma_min, text_min = (.11, .015) if panels else (.14, .03)
    checks = [
        {"check": "resolution", "value": [w, h], "passed": w >= 1280 and h >= 720 and w*9 == h*16},
        {"check": "luma_std", "value": metrics["luma_std"], "min": luma_min, "passed": metrics["luma_std"] >= luma_min},
        # Viñeta que hunde las esquinas: esquinas < 0,15 Y < 20 % del centro. Una sala oscura
        # pareja (esquinas ~ centro) no es viñeta.
        {"check": "corner_luma", "value": metrics["corner_luma"], "min": .15,
         "passed": metrics["corner_luma"] >= .15 or metrics["corner_luma"] >= .20*metrics["center_luma"]},
        {"check": "text_area", "value": metrics["text_area"], "min": text_min, "max": .25,
         "passed": text_min <= metrics["text_area"] <= .25},
        {"check": "text_blocks", "value": metrics["text_blocks"], "min": 1, "max": 3,
         "passed": 1 <= metrics["text_blocks"] <= 3},
        {"check": "subject_height", "value": metrics["subject_height"], "min": .15,
         "passed": metrics["subject_height"] >= .15},
    ]
    reasons = [f"{c['check']}={c['value']}" for c in checks if not c["passed"]]
    return {"passed": not reasons, "status": "FALLA" if reasons else "PASA", "reasons": reasons,
            "crop": crop, "checks": checks, "metrics": metrics}


def check_media(path, crop=None, shots=None):
    path = Path(path)
    if path.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"):
        with Image.open(path) as image:
            frames = [{"time": 0, **check_image(image, crop)}]
        sampling = "imagen"
    else:
        info = qa_look.probe(path)
        # No usar thumb_plan.json como si fuera una lista de planos de vídeo.
        times, sampling = qa_look.sample_times(path, info, shots)
        # ffmpeg -ss devuelve el primer cuadro en/después del tiempo solicitado.
        # Ajustar a la rejilla evita saltar ref_01 en montajes de una imagen/s.
        times = [math.floor(t*info["fps"]+1e-7)/info["fps"] for t in times]
        frames = [{"time": t, **check_image(qa_look.extract_frame(path, t), crop)} for t in times]
    reasons = [f"{f['time']:.3f}s: {reason}" for f in frames for reason in f["reasons"]]
    return {"gate": "qa_thumb", "passed": not reasons, "status": "FALLA" if reasons else "PASA",
            "source": str(path), "sampling": sampling, "samples": len(frames),
            "reasons": reasons, "frames": frames}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("media", type=Path)
    parser.add_argument("--crop", type=int, nargs=4, metavar=("X0", "Y0", "X1", "Y1"))
    parser.add_argument("--shots", type=Path)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        result = check_media(args.media, args.crop, args.shots)
    except (OSError, ValueError, KeyError, TypeError, IndexError, ZeroDivisionError) as exc:
        result = {"gate": "qa_thumb", "passed": False, "status": "FALLA", "reasons": [str(exc)]}
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(result["status"]+" — "+("; ".join(result["reasons"]) or "miniatura dentro de las dianas"))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
