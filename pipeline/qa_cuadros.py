#!/usr/bin/env python3
"""QA de cuadros del video final: cuadros negros, sincronía con las palabras y hoja de contacto (W07).

Uso: qa_cuadros.py video.mp4 [--words words.json] [--srt subs.srt] [--json] [--hoja salida.jpg]
Cuadro negro: luma media < 0,03 durante ≥ 0,2 s (ffmpeg blackdetect). Sincronía: cada palabra debe caer dentro
de algún subtítulo ± 0,25 s, y el primer subtítulo empezar en el cuadro 0 (≤ 0,15 s).
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")


def negros(video, min_s=0.2):
    r = subprocess.run([shutil.which("ffmpeg"), "-i", str(video), "-vf", f"blackdetect=d={min_s}:pix_th=0.10",
                        "-an", "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    return [(float(a), float(b)) for a, b in re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", r.stderr)]


def leer_srt(path):
    out = []
    for block in re.split(r"\n\s*\n", Path(path).read_text(encoding="utf-8").strip()):
        m = re.search(r"(\d+):(\d+):(\d+)[,.](\d+) --> (\d+):(\d+):(\d+)[,.](\d+)", block)
        if m:
            g = [int(x) for x in m.groups()]
            out.append((g[0] * 3600 + g[1] * 60 + g[2] + g[3] / 1000, g[4] * 3600 + g[5] * 60 + g[6] + g[7] / 1000))
    return out


def sincronia(words, subs, tol=0.25):
    """Palabras sin subtítulo cercano y si el primer subtítulo llega al cuadro 0."""
    fuera = [w for w in words if not any(a - tol <= (w["start"] + w["end"]) / 2 <= b + tol for a, b in subs)]
    return {"palabras_sin_subtitulo": len(fuera), "total": len(words),
            "cuadro0": bool(subs) and subs[0][0] <= 0.15}


def hoja(video, salida, n=12):
    """Hoja de contacto del video final (n cuadros repartidos)."""
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video)],
                               capture_output=True, text=True, encoding="utf-8", errors="replace").stdout.strip() or 0)
    r = subprocess.run([shutil.which("ffmpeg"), "-y", "-loglevel", "error", "-i", str(video), "-vf",
                        f"fps={n / max(dur, 1):.4f},scale=180:-1,tile=6x{(n + 5) // 6}", "-frames:v", "1", str(salida)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.returncode == 0


def evaluar(video, words=None, srt=None):
    errores = []
    bl = negros(video)
    if bl:
        errores.append(f"cuadros negros: {', '.join(f'{a:.2f}-{b:.2f}s' for a, b in bl[:5])}")
    med = {"negros": bl}
    if words and srt:
        s = sincronia(json.loads(Path(words).read_text(encoding="utf-8")), leer_srt(srt))
        med["sincronia"] = s
        if not s["cuadro0"]:
            errores.append("el primer subtítulo no está en el cuadro 0")
        if s["palabras_sin_subtitulo"] > 0.05 * max(1, s["total"]):
            errores.append(f"{s['palabras_sin_subtitulo']} palabras sin subtítulo cercano")
    return {"gate": "qa_cuadros", "passed": not errores, "errors": errores, "measures": med}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("--words")
    ap.add_argument("--srt")
    ap.add_argument("--hoja")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    res = evaluar(a.video, a.words, a.srt)
    if a.hoja:
        hoja(a.video, a.hoja)
    print(json.dumps(res, ensure_ascii=False) if a.json else ("PASA" if res["passed"] else "FALLA " + "; ".join(res["errors"])))
    sys.exit(0 if res["passed"] else 1)


if __name__ == "__main__":
    main()
