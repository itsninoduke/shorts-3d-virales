#!/usr/bin/env python3
"""Holgura de cámara: detecta cuadros donde la cámara quedó DENTRO de un modelo (o pegada a una superficie).

Métrica de cuadro: fracción de píxeles que están a <= TOL (por canal) del color mediano del cuadro.
Una superficie lisa pegada a la lente (el interior de una grúa, un coche, un tronco) llena el cuadro con un solo
color: la fracción pasa de UMBRAL (0,8). Los planos legítimos con cielo, asfalto o cabina oscura quedan en <= 0,66
(medido en el cartoon sellado, 1.737 cuadros). Es un bug de cámara, no un estilo: BLOQUEA.
"""
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

UMBRAL = 0.8
TOL = 40
PASO = 3          # cada 3er cuadro del render
SEGUIDOS = 2      # cuadros muestreados seguidos para bloquear (0,2 s a 30 fps)


def fraccion_plana(img_path) -> float:
    a = np.array(Image.open(img_path).convert("RGB").resize((108, 192)), dtype=np.int16)
    med = np.median(a.reshape(-1, 3), axis=0)
    return float((np.abs(a - med).max(axis=2) <= TOL).mean())


def check_still(img_path) -> list[str]:
    f = fraccion_plana(img_path)
    if f > UMBRAL:
        return [f"Cámara dentro de un modelo: una sola superficie ocupa {f:.0%} del cuadro (> {UMBRAL:.0%}); recoloca la cámara"]
    return []


def check_frames(frames_dir, paso=PASO, seguidos=SEGUIDOS) -> list[str]:
    """Devuelve un error por tramo de cuadros con la cámara tapada."""
    fs = sorted(Path(frames_dir).glob("frame_*.png"))
    malos, tramos, cur = [], [], []
    for f in fs[::paso]:
        if fraccion_plana(f) > UMBRAL:
            cur.append(f.stem)
        else:
            if len(cur) >= seguidos:
                tramos.append(cur)
            cur = []
    if len(cur) >= seguidos:
        tramos.append(cur)
    for t in tramos:
        malos.append(f"Cámara dentro de un modelo en los cuadros {t[0].split('_')[-1]}-{t[-1].split('_')[-1]} "
                     f"(superficie única > {UMBRAL:.0%} del cuadro): recoloca la cámara de ese plano")
    return malos


# ── Cuadros casi negros en el video final ──────────────────────────────────────────────────────────────────────
# Una cámara dentro de un objeto con varias caras no llena el cuadro de UN color (check_frames no la ve), pero sí
# deja un hueco negro de golpe. Se marca: (a) oscuro y sin ningún detalle, o (b) un tramo oscuro corto entre dos
# cuadros claros. Una escena oscura con dibujo (noche, espacio) no cumple ninguna de las dos.
NEGRO_MEDIA = 50       # luma media (0-255) por debajo de la cual el cuadro puede ser «casi negro»
NEGRO_OSCUROS = 0.5    # ... con más de la mitad de los píxeles bajo 60
NEGRO_PLANO = 2.5      # detalle (salto medio entre píxeles vecinos) de un cuadro liso
NEGRO_SEGUIDOS = 2     # cuadros seguidos para bloquear
HUECO_MAX_S = 2.0      # un tramo oscuro más largo que esto es una escena, no un hueco


def tramos_negros(medidas, fps):
    """medidas = [(media, fraccion_oscura, detalle)] por cuadro -> [(primero, ultimo)] (índices desde 0)."""
    oscuro = [m < NEGRO_MEDIA and f > NEGRO_OSCUROS for m, f, _ in medidas]
    malos = [o and d < NEGRO_PLANO for o, (_, _, d) in zip(oscuro, medidas)]
    i, n = 0, len(medidas)
    while i < n:
        if not oscuro[i]:
            i += 1
            continue
        j = i
        while j + 1 < n and oscuro[j + 1]:
            j += 1
        if 0 < i and j < n - 1 and j - i + 1 <= HUECO_MAX_S * fps:
            media = sum(m for m, _, _ in medidas[i:j + 1]) / (j - i + 1)
            if min(medidas[i - 1][0], medidas[j + 1][0]) > max(80, 2 * media):
                malos[i:j + 1] = [True] * (j - i + 1)
        i = j + 1
    tramos, ini = [], None
    for k, malo in enumerate(malos + [False]):
        if malo and ini is None:
            ini = k
        elif not malo and ini is not None:
            if k - ini >= NEGRO_SEGUIDOS:
                tramos.append((ini, k - 1))
            ini = None
    return tramos


def medir_video(video, fps=30):
    """[(media, fraccion_oscura, detalle)] de cada cuadro del video, a 108x192 en grises."""
    p = subprocess.run(["ffmpeg", "-v", "error", "-i", str(video), "-vf", f"fps={fps},scale=108:192,format=gray",
                        "-f", "rawvideo", "-"], capture_output=True, check=True)
    a = np.frombuffer(p.stdout, np.uint8).reshape(-1, 192, 108).astype(np.float32)
    return [(float(c.mean()), float((c < 60).mean()),
             float(np.abs(np.diff(c, axis=1)).mean() + np.abs(np.diff(c, axis=0)).mean())) for c in a]


def check_video(video, shots=(), fps=30) -> list[str]:
    """Un error por tramo casi negro, con el plano (de shots.json) y el segundo exactos."""
    errs = []
    for a, b in tramos_negros(medir_video(video, fps), fps):
        planos = [str(s.get("id", n + 1)) for n, s in enumerate(shots)
                  if s.get("start_frame", 0) <= b + 1 and s.get("end_frame", 0) >= a + 1]
        donde = f"plano {', '.join(planos)}, " if planos else ""
        errs.append(f"Cuadro casi negro en {donde}segundo {a / fps:.2f}-{(b + 1) / fps:.2f} (cuadros {a + 1}-{b + 1}): "
                    "la cámara está dentro de un objeto o falta luz; corrige la cámara de ese plano y renderízalo")
    return errs


if __name__ == "__main__":
    errs = check_frames(Path(sys.argv[1]) / "frames")
    print("\n".join(errs) or "PASA")
    sys.exit(1 if errs else 0)
