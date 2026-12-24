#!/usr/bin/env python3
"""Gate del acabado premium: 1620x2880, luz dentro de banda y de verdad SIN píxel PSX (no es un x6).

  python3 pipeline/qa_premium.py video.mp4 [--json]
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

LIMITES = {"luma_media": (.19, .47), "negro_p2": (0.0, .07), "blanco_p98": (.60, .99),
           "saturacion": (.18, .70), "detalle_fino": (0.5, 99.0)}
ANCHO, ALTO = 1620, 2880
LUMA = np.array([.2126, .7152, .0722], np.float32)


def medir(img):
    """Métricas de un cuadro, sin la banda de subtítulos (65–77 %)."""
    a = np.asarray(img.convert("RGB"), np.float32) / 255
    h = a.shape[0]
    a = np.concatenate([a[:int(h * .65)], a[int(h * .77):]])
    y = a @ LUMA
    mx, mn = a.max(2), a.min(2)
    vivos = mx > .06
    # Cuánto se pierde al reducir x6 sin filtro y volver a ampliar: en un x6 NEAREST es casi cero.
    w, alto = img.size
    bloques = img.resize((w // 6, alto // 6), Image.NEAREST).resize((w, alto), Image.NEAREST)
    detalle = np.abs(np.asarray(img.convert("RGB"), np.float32) - np.asarray(bloques.convert("RGB"), np.float32)).mean()
    return {"luma_media": float(y.mean()), "negro_p2": float(np.percentile(y, 2)),
            "blanco_p98": float(np.percentile(y, 98)),
            "saturacion": float(((mx - mn) / np.maximum(mx, 1e-4))[vivos].mean()) if vivos.any() else 0.0,
            "detalle_fino": float(detalle)}


def evaluar(medidas):
    """Mediana de los cuadros contra las bandas. Devuelve (valores, errores)."""
    valores = {k: float(np.median([m[k] for m in medidas])) for k in LIMITES}
    errores = [f"{k} {valores[k]:.3f} fuera de {lo}–{hi}" for k, (lo, hi) in LIMITES.items()
               if not lo <= valores[k] <= hi]
    return valores, errores


def cuadros(video, n=12):
    info = json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                      "stream=width,height:format=duration", "-of", "json", str(video)],
                                     capture_output=True, text=True, check=True, encoding="utf-8", errors="replace").stdout)
    s = info["streams"][0]
    w, h, dur = int(s["width"]), int(s["height"]), float(info["format"]["duration"])
    out = []
    for i in range(n):
        r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{dur * (i + .5) / n:.3f}", "-i", str(video),
                            "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"],
                           capture_output=True, check=True)
        out.append(Image.frombytes("RGB", (w, h), r.stdout[:w * h * 3]))
    return (w, h), out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video", type=Path)
    ap.add_argument("--json", action="store_true", dest="json_out")
    a = ap.parse_args()
    try:
        tam, imgs = cuadros(a.video)
        valores, errores = evaluar([medir(i) for i in imgs])
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        sys.exit(f"FALLA: no se puede medir {a.video}: {exc}")
    if tam != (ANCHO, ALTO):
        errores.insert(0, f"resolución {tam[0]}x{tam[1]}, se espera {ANCHO}x{ALTO}")
    res = {"gate": "qa_premium", "passed": not errores, "valores": valores, "errors": errores}
    print(json.dumps(res, ensure_ascii=False, indent=2) if a.json_out else
          ("PASA " if not errores else "FALLA ") + json.dumps(valores) + "".join(f"\n  {e}" for e in errores))
    sys.exit(1 if errores else 0)


if __name__ == "__main__":
    main()
