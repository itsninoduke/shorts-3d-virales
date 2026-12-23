#!/usr/bin/env python3
"""Acabado del 3d-animado (W25b): grano, viñeteado, glow sin quemar y etalonado por plano, cuadro a cuadro.

Cadena (orden de la especificación): bloom solo de altas luces → suavidad de lente → viñeta (máscara elíptica
desenfocada, multiplicada) → grano blanco por cuadro (semilla = cuadro · 1,618, multiplicativo) → exposición por plano.
Todo lo dimensional escala con ancho/1440. Pillow + numpy; sin Blender.
Uso: finish_3danim.py <carpeta_cuadros|video_entrada> <salida> [--perfil perfil.json] [--shots shots.json]
Importable: aplicar(rgb_uint8, cuadro, ancho_ref, params) -> uint8; PERFIL_BASE; perfil_plano(n).
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

PERFIL_BASE = {"expo": 0.0, "bloom": 0.12, "umbral": 0.85, "bloom_radio": 0.012, "suavidad": 0.4, "vineta": 0.15,
               "grano": 0.04, "techo": 0.985, "sat": 1.0, "bruma": 0.0, "bruma_color": (0.62, 0.66, 0.72), "bruma_curva": 1.4}
# por plano del calco «Vasos sanguíneos» (parámetros de la especificación; «—» hereda la base)
PERFILES = {
    1: {"expo": -0.55, "bloom": 0.12, "vineta": 0.08, "grano": 0.04},
    2: {"expo": -0.20, "bloom": 0.05, "vineta": 0.10, "grano": 0.03},
    3: {"expo": -0.35, "bloom": 0.15, "vineta": 0.10, "grano": 0.03},
    4: {"expo": 0.40, "bloom": 0.08, "vineta": 0.0, "grano": 0.04, "sat": 0.72, "bruma": 0.62},
    5: {"expo": 0.0, "bloom": 0.30, "vineta": 0.0, "grano": 0.04},
}


def perfil_plano(n, extra=None):
    p = dict(PERFIL_BASE)
    p.update(PERFILES.get(int(n), {}))
    p.update(extra or {})
    return p


def _lin(x):
    return np.where(x <= .04045, x / 12.92, ((x + .055) / 1.055) ** 2.4)


def _srgb(x):
    return np.where(x <= .0031308, x * 12.92, 1.055 * np.power(np.clip(x, 0, None), 1 / 2.4) - .055)


def mascara_vineta(w, h):
    yy, xx = np.mgrid[0:h, 0:w]
    d = np.sqrt(((xx - w / 2) / (w / 2)) ** 2 + ((yy - h / 2) / (h / 2)) ** 2) / 1.414
    return np.clip((d - .55) / .45, 0, 1) ** 1.6      # 0 en el centro, 1 en la esquina


def aplicar(rgb, cuadro, params=None, ancho_ref=1440):
    """rgb uint8 HxWx3 → uint8. Esquinas más oscuras 3-12 % con viñeta 0,15; quemados (>=250) < 0,5 %."""
    p = dict(PERFIL_BASE)
    p.update(params or {})
    h, w, _ = rgb.shape
    k = w / ancho_ref
    x = rgb.astype(np.float32) / 255.0
    lin = _lin(x)
    lin *= 2.0 ** p["expo"]
    # bloom solo de altas luces: lo que supera el umbral, desenfocado y sumado SIN pasar del techo
    if p["bloom"] > 0:
        lum = lin.max(axis=2)
        alto = np.clip((lum - p["umbral"]) / max(1e-3, 1 - p["umbral"]), 0, 1)[..., None] * lin
        im = Image.fromarray((np.clip(alto, 0, 1) * 255).astype(np.uint8))
        glow = np.asarray(im.filter(ImageFilter.GaussianBlur(max(1.0, p["bloom_radio"] * w))), np.float32) / 255.0
        lin = lin + glow * p["bloom"] * 1.5
    # techo suave: nada se quema (compresión de hombros por encima del techo)
    t = p["techo"]
    lin = np.where(lin > t * .8, t * .8 + (t * .2) * (1 - np.exp(-(lin - t * .8) / (t * .2))), lin)
    out = _srgb(np.clip(lin, 0, 1))
    if p["suavidad"] > 0:
        im = Image.fromarray((out * 255 + .5).astype(np.uint8)).filter(ImageFilter.GaussianBlur(p["suavidad"] * k))
        out = np.asarray(im, np.float32) / 255.0
    if p["sat"] != 1.0:                       # paleta menos saturada (W25 final: P4 más apagado y gris)
        gris = (out * np.array([.2126, .7152, .0722], np.float32)).sum(axis=2, keepdims=True)
        out = np.clip(gris + (out - gris) * p["sat"], 0, 1)
    if p["bruma"] > 0:                        # bruma de profundidad: lo lejano (arriba del cuadro en un vuelo) se funde con el aire
        y = np.linspace(0, 1, h, dtype=np.float32)[:, None, None]
        m = np.clip(1 - y * 1.35, 0, 1) ** p["bruma_curva"] * p["bruma"]
        out = out * (1 - m) + np.asarray(p["bruma_color"], np.float32)[None, None, :] * m
    if p["vineta"] > 0:
        m = mascara_vineta(w, h)
        m = np.asarray(Image.fromarray((m * 255).astype(np.uint8)).filter(
            ImageFilter.GaussianBlur(.18 * w * .25)), np.float32) / 255.0
        out = out * (1 - p["vineta"] * 1.5 * m)[..., None]
    if p["grano"] > 0:
        rng = np.random.default_rng(int(cuadro * 1618) & 0xFFFFFFFF)
        g = rng.standard_normal((h, w, 1)).astype(np.float32)
        out = out * (1 + g * p["grano"] * .8)
    return (np.clip(out, 0, 1) * 255 + .5).astype(np.uint8)


def procesar_carpeta(entrada, salida, shots=None, perfil_extra=None):
    ent, sal = Path(entrada), Path(salida)
    sal.mkdir(parents=True, exist_ok=True)
    rango = {}
    for s in (shots or []):
        rango[int(s.get("id", s.get("n", 0)))] = (int(s["start_frame"]), int(s["end_frame"]))
    n = 0
    for f in sorted(ent.glob("*.png")):
        num = int("".join(c for c in f.stem if c.isdigit()) or 0)
        plano = next((p for p, (a, b) in rango.items() if a <= num <= b), 1)
        im = np.asarray(Image.open(f).convert("RGB"))
        Image.fromarray(aplicar(im, num, perfil_plano(plano, (perfil_extra or {}).get(str(plano))))).save(sal / f.name)
        n += 1
    return n


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("entrada")
    ap.add_argument("salida")
    ap.add_argument("--shots", type=Path)
    ap.add_argument("--perfil", type=Path, help="json {plano: {param: valor}} que pisa el perfil base")
    a = ap.parse_args()
    shots = json.loads(a.shots.read_text(encoding="utf-8")) if a.shots else None
    extra = json.loads(a.perfil.read_text(encoding="utf-8")) if a.perfil else None
    print("cuadros acabados:", procesar_carpeta(a.entrada, a.salida, shots, extra))


if __name__ == "__main__":
    sys.exit(main())
