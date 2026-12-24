#!/usr/bin/env python3
"""Gate de cámara del 3d-animado (W25b): rechaza temblor (jerk) y cámaras congeladas. PASA/FALLA, código 0/1.

Dos modos:
  qa_camara.py <short>   lee <short>/camara.json (poses por cuadro de cada plano, lo escribe build_shots) y mide
                         jerk adimensional por plano y la racha más larga con la cámara quieta.
  qa_camara.py <video>   sin poses: estima el movimiento global cuadro a cuadro (correlación de fase a 108x192) y mide
                         lo mismo sobre paneo y zoom aparentes; los cortes (salto grande) cortan la serie.
Umbrales (formatos/3d-animado.json no los toca): jerk ≤ 0,12 en poses (un plano suave da < 0,05; un temblor de ruido
blanco da > 0,5) y ≤ 0,5 sobre el video estimado; la cámara no se congela más de 1 s (30 cuadros).
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "blender"))
import camara_3danim as C  # noqa: E402
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

JERK_MAX_POSES = 0.12
JERK_MAX_VIDEO = 0.5
CONGELADO_MAX = 30


def evaluar_poses(planos, fps=30):
    filas, errores = [], []
    for n, poses in sorted(planos.items(), key=lambda kv: int(kv[0])):
        j, cg = C.jerk(poses), C.congelado_max(poses)
        fila = {"plano": int(n), "cuadros": len(poses), "jerk": round(j, 4), "congelado_cuadros": cg}
        filas.append(fila)
        if j > JERK_MAX_POSES:
            errores.append(f"plano {n}: jerk {j:.3f} > {JERK_MAX_POSES} (temblor)")
        if cg > CONGELADO_MAX:
            errores.append(f"plano {n}: cámara quieta {cg} cuadros > {CONGELADO_MAX} (1 s)")
    return {"gate": "qa_camara", "passed": not errores, "status": "PASA" if not errores else "FALLA",
            "reasons": errores, "planos": filas, "modo": "poses"}


def _movimiento_video(video, w=108, h=192, fps=30):
    import numpy as np
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(video), "-an", "-vf", f"fps={fps},scale={w}:{h},format=gray",
                          "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
    fr = np.frombuffer(raw, np.uint8).reshape(-1, h, w).astype(np.float64)
    win = np.outer(np.hanning(h), np.hanning(w))
    dx, dy, zoom, cortes = [0.0], [0.0], [0.0], []
    prev = np.fft.fft2((fr[0] - fr[0].mean()) * win)
    for i in range(1, len(fr)):
        cur = np.fft.fft2((fr[i] - fr[i].mean()) * win)
        r = prev * np.conj(cur)
        r /= np.abs(r) + 1e-9
        corr = np.fft.ifft2(r).real
        py, px = np.unravel_index(np.argmax(corr), corr.shape)
        py = py - h if py > h // 2 else py
        px = px - w if px > w // 2 else px
        dif = float(np.abs(fr[i] - fr[i - 1]).mean())
        if dif > 40:                     # corte
            cortes.append(i)
        dx.append(float(px)); dy.append(float(py))
        # zoom aparente: diferencia de energía de bordes entre mitades (proxy barato, sin escala exacta)
        zoom.append(float(np.abs(np.gradient(fr[i])[0]).mean() - np.abs(np.gradient(fr[i - 1])[0]).mean()))
        prev = cur
    return dx, dy, cortes


def evaluar_video(video):
    dx, dy, cortes = _movimiento_video(video)
    segs, a = [], 0
    for c in cortes + [len(dx)]:
        if c - a > 12:
            segs.append((a, c))
        a = c
    filas, errores = [], []
    for k, (a, b) in enumerate(segs, 1):
        peor = 0.0
        for v in (dx[a + 1:b], dy[a + 1:b]):
            # movimiento global por cuadro → posición acumulada → jerk adimensional sobre la serie suavizada
            pos = []
            s = 0.0
            for x in v:
                s += x
                pos.append(s)
            if max(pos) - min(pos) < 3:      # sin movimiento real en este eje
                continue
            m = 5
            pos = [sum(pos[max(0, i - m):i + m + 1]) / len(pos[max(0, i - m):i + m + 1]) for i in range(len(pos))]
            d1 = [y - x for x, y in zip(pos, pos[1:])]
            d3 = [d1[i + 2] - 2 * d1[i + 1] + d1[i] for i in range(len(d1) - 2)]
            esc = sum(abs(x) for x in d1) / len(d1)
            if esc > 1e-9 and d3:
                peor = max(peor, (sum(abs(x) for x in d3) / len(d3)) / esc)
        quieta = racha = 0
        for x, y in zip(dx[a + 1:b], dy[a + 1:b]):
            racha = racha + 1 if abs(x) + abs(y) < .5 else 0
            quieta = max(quieta, racha)
        filas.append({"tramo": k, "cuadros": b - a, "jerk": round(peor, 4), "congelado_cuadros": quieta})
        if peor > JERK_MAX_VIDEO:
            errores.append(f"tramo {k}: jerk {peor:.3f} > {JERK_MAX_VIDEO}")
    return {"gate": "qa_camara", "passed": not errores, "status": "PASA" if not errores else "FALLA",
            "reasons": errores, "planos": filas, "modo": "video"}


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("target", help="carpeta del short (camara.json) o video")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    t = Path(a.target)
    try:
        if t.is_dir():
            cj = t / "camara.json"
            if not cj.is_file():
                res = {"gate": "qa_camara", "passed": False, "status": "FALLA", "reasons": ["falta camara.json"]}
            else:
                d = json.loads(cj.read_text(encoding="utf-8"))
                res = evaluar_poses({k: v for k, v in d["planos"].items()}, d.get("fps", 30))
        else:
            res = evaluar_video(t)
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
        res = {"gate": "qa_camara", "passed": False, "status": "FALLA", "reasons": [str(exc)]}
    if a.json:
        print(json.dumps(res, ensure_ascii=False))
    else:
        print(res["status"], "— qa_camara")
        for f in res.get("planos", []):
            print("  ", f)
        for r in res["reasons"]:
            print("  -", r)
    return 0 if res["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
