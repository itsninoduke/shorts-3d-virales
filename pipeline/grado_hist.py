#!/usr/bin/env python3
"""Emparejado de histograma por canal (LUT de 256 valores) entre un cuadro nuestro y su referencia.
Uso: grado_hist.py nuestro.png ref.jpg lut.json [--fuerza 0.9]   |   aplicar(img, lut)  |   también desde Python."""
import json, sys
import numpy as np
from PIL import Image


def lut_hist(nuestro, ref, fuerza=.9):
    a = np.asarray(nuestro.convert('RGB').resize((480, 270))); b = np.asarray(ref.convert('RGB').resize((480, 270)))
    luts = []
    for c in range(3):
        ha = np.bincount(a[..., c].ravel(), minlength=256).astype(float); hb = np.bincount(b[..., c].ravel(), minlength=256).astype(float)
        ca = np.cumsum(ha) / ha.sum(); cb = np.cumsum(hb) / hb.sum()
        m = np.interp(ca, cb, np.arange(256))
        m = np.maximum.accumulate(m)
        ident = np.arange(256)
        luts.append((fuerza * m + (1 - fuerza) * ident).round().clip(0, 255).astype(int).tolist())
    return luts


def aplicar(img, luts):
    r, g, b = img.convert('RGB').split()
    return Image.merge('RGB', (r.point(luts[0]), g.point(luts[1]), b.point(luts[2])))


if __name__ == '__main__':
    f = .9
    if '--fuerza' in sys.argv:
        f = float(sys.argv[sys.argv.index('--fuerza') + 1])
    n, r, o = sys.argv[1:4]
    json.dump(lut_hist(Image.open(n), Image.open(r), f), open(o, 'w', encoding="utf-8"))
    print('lut', o)
