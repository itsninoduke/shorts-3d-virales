#!/usr/bin/env python3
"""Ropa propia dibujada sobre la plantilla de 585x559 (camisa y pantalón componen una sola imagen RGBA). Sin assets ajenos."""
import sys as _sys, pathlib as _pl; _sys.path.insert(0, str(_pl.Path(__file__).resolve().parent))  # hermanos importables aunque corra con python -I
import argparse
import random
from pathlib import Path

import roblox_escena as ES
import sys
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

PRENDAS = {  # nombre: (color camisa, color pantalón, zapato)
    'camiseta_rayo': ('#F4F4F4', '#2454B7', '#16191C'),
    'cuadros_verde': ('#3D9A4B', '#17191E', '#E4812B'),
    'traje': ('#1B1C22', '#1B1C22', '#0E0E10'),
    'sudadera_binaria': ('#141519', '#141519', '#0E0E10'),
    'camiseta_mom': ('#7B3FB8', '#2454B7', '#2A1E1A'),
}


def _rect(d, parte, cara, color, off=(0, 0)):
    x, y, w, h = ES.PLANTILLA[parte][cara]
    d.rectangle((x, y, x + w - 1, y + h - 1), fill=color)
    return x, y, w, h


def generar(nombre, out=None):
    from PIL import Image, ImageDraw, ImageFont
    camisa, pant, zapato = PRENDAS[nombre]
    im = Image.new('RGBA', (ES.ANCHO_PLANTILLA, ES.ALTO_PLANTILLA), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    rng = random.Random(nombre)
    # pantalón bajo camisa en el torso (mitad inferior) y piernas
    for cara in ES.PLANTILLA['torso']:
        _rect(d, 'torso', cara, camisa)
    for cara in ES.PLANTILLA['brazo']:
        _rect(d, 'brazo', cara, camisa)
    for cara in ES.PLANTILLA['pierna']:
        _rect(d, 'pierna', cara, pant)
    x, y, w, h = ES.PLANTILLA['torso']['frente']
    for cara in ('frente', 'atras', 'derecha', 'izquierda'):
        xx, yy, ww, hh = ES.PLANTILLA['torso'][cara]
        d.rectangle((xx, yy + int(hh * .78), xx + ww - 1, yy + hh - 1), fill=pant)  # cinturón y pantalón bajo la camisa
    # zapatillas en la parte baja de las piernas
    for cara in ('frente', 'atras', 'derecha', 'izquierda'):
        xx, yy, ww, hh = ES.PLANTILLA['pierna'][cara]
        d.rectangle((xx, yy + int(hh * .88), xx + ww - 1, yy + hh - 1), fill=zapato)
    # manos (piel) en la punta de los brazos: se deja transparente para que asome el color de piel
    for cara in ('frente', 'atras', 'derecha', 'izquierda'):
        xx, yy, ww, hh = ES.PLANTILLA['brazo'][cara]
        d.rectangle((xx, yy + int(hh * .82), xx + ww - 1, yy + hh - 1), fill=(0, 0, 0, 0))
    font = ImageFont.truetype(str(Path(__file__).resolve().parents[1] / 'recursos/fonts/Anton-400.ttf'), 34)
    if nombre == 'camiseta_rayo':
        for cara in ('derecha', 'izquierda'):
            xx, yy, ww, hh = ES.PLANTILLA['brazo'][cara]
        for p, c in (('brazo', 'frente'), ('brazo', 'atras'), ('brazo', 'derecha'), ('brazo', 'izquierda')):
            xx, yy, ww, hh = ES.PLANTILLA[p][c]
            d.rectangle((xx, yy + int(hh * .62), xx + ww - 1, yy + int(hh * .74)), fill='#2A6BD6')
        d.polygon([(x + 70, y + 20), (x + 45, y + 62), (x + 66, y + 62), (x + 52, y + 105), (x + 90, y + 52), (x + 68, y + 52), (x + 84, y + 20)], fill='#FFD21F')
    elif nombre == 'cuadros_verde':
        for p in ('torso', 'brazo'):
            for cara, (xx, yy, ww, hh) in ES.PLANTILLA[p].items():
                for k in range(0, ww, 16):
                    d.line((xx + k, yy, xx + k, yy + hh), fill='#1F6B2F', width=5)
                for k in range(0, hh, 16):
                    d.line((xx, yy + k, xx + ww, yy + k), fill='#1F6B2F', width=5)
        d.rectangle((x + 44, y, x + 84, y + int(h * .78)), fill='#F4F4F4')  # camiseta blanca bajo la camisa abierta
    elif nombre == 'traje':
        d.polygon([(x + 40, y), (x + 88, y), (x + 64, y + 70)], fill='#F4F4F4')
        d.polygon([(x + 58, y + 14), (x + 70, y + 14), (x + 74, y + 90), (x + 64, y + 102), (x + 54, y + 90)], fill='#D4262B')
    elif nombre == 'sudadera_binaria':
        for cara, (xx, yy, ww, hh) in ES.PLANTILLA['torso'].items():
            for k in range(40):
                d.text((xx + rng.randint(0, max(1, ww - 10)), yy + rng.randint(0, max(1, hh - 14))), rng.choice('01'),
                       fill=(60, 255, 120, 255), font=ImageFont.truetype(str(Path(__file__).resolve().parents[1] / 'recursos/fonts/DM-Mono-400.ttf'), 14))
    elif nombre == 'camiseta_mom':
        d.text((x + 64, y + 44), 'M  M', fill='#F4E7FF', font=font, anchor='mm')
        d.ellipse((x + 54, y + 28, x + 76, y + 60), outline='#D4262B', width=7)
    if out:
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        im.save(out)
    return im


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--out', type=Path, required=True)
    a = ap.parse_args()
    for n in PRENDAS:
        generar(n, a.out / f'ropa_{n}.png')
    print(f'OK {len(PRENDAS)} prendas en {a.out}')


if __name__ == '__main__':
    main()
