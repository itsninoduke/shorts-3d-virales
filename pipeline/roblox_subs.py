#!/usr/bin/env python3
"""Subtítulos del perfil Roblox (W07 + W21): Exo 2 Bold, tamaño por frase patrón, 3-4 palabras, gritos en rojo.

Cifras: tamaño tal que «The game starts,» mida 585 px (se busca entre 60 y 110 px; frases largas se encogen de 2 en 2
hasta caber en el 90 % del ancho, mín. 40); tracking 4,5 % del tamaño; contorno negro 7 % (mín. 4 px); sombra alfa 170
(+3,+4) con desenfoque 1,5; centro vertical al 74,7 %; rojo (255, 32, 78) en MAYÚSCULAS; entra 0,07 s antes de la
primera palabra y la primera frase arranca en el segundo 0.
"""
import json
import re
from functools import lru_cache
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
import subs_frases  # noqa: E402

FONT = Path(__file__).resolve().parents[1] / 'recursos/fonts/Exo2-700.ttf'
PATRON, ANCHO_PATRON = 'The game starts,', 585
TRACKING, CONTORNO, ANCHOR_Y = 0.045, 0.07, 0.747
ROJO, BLANCO = (255, 32, 78), (255, 255, 255)
ADELANTO = 0.07
CORTAS = set('el la los las un una unos unas a al de del en y o u e que se su sus mi tu me te lo le les con por para sin '
             'the a an of to in on at and or'.split())
FIN_FRASE = re.compile(r'[.,?!;:…]["»”)]?$')


def _font(size):
    from PIL import ImageFont
    return ImageFont.truetype(str(FONT), size)


def ancho_texto(texto, size):
    """Ancho con tracking (45 milésimas del tamaño entre glifos)."""
    f = _font(size)
    return sum(f.getlength(c) for c in texto) + TRACKING * size * max(0, len(texto) - 1)


@lru_cache(maxsize=1)
def tamano_base():
    """Tamaño (60-110 px) que hace medir PATRON exactamente ~585 px a 1080 de ancho."""
    return min(range(60, 111), key=lambda s: abs(ancho_texto(PATRON, s) - ANCHO_PATRON))


def tamano_para(texto, ancho_cuadro=1080):
    s = tamano_base()
    while s > 40 and ancho_texto(texto, s) > ancho_cuadro * 0.9:
        s -= 2
    return s


def _limpio(w):
    return w.strip('¡¿«»"“”').strip()


def frases(palabras):
    """Agrupa palabras [{word,start,end,quien,fuerte}] en frases de 3-4 palabras. Devuelve
    [{i0, texto, rojo, t0, t1, quien}]. Corta en . , ? ! ; : o a las 3 palabras (4 si la 3.ª es corta) y al cambiar de hablante."""
    out, cur = [], []

    def cerrar():
        if not cur:
            return
        rojo = any(w.get('fuerte') for w in cur)
        texto = ' '.join(w['word'] for w in cur).strip()
        texto = re.sub(r'\s+', ' ', texto)
        out.append({'i0': cur[0]['_i'], 'texto': texto.upper() if rojo else texto, 'rojo': rojo,
                    't0': cur[0]['start'], 't1': cur[-1]['end'], 'quien': cur[0].get('quien', 'NARRADOR')})
        cur.clear()

    for i, w in enumerate(palabras):
        w = dict(w, _i=i)
        if cur and (w.get('quien', 'NARRADOR') != cur[0].get('quien', 'NARRADOR')
                    or bool(w.get('fuerte')) != bool(cur[0].get('fuerte'))
                    or subs_frases.pausa_larga(cur[-1], w)):   # W53: nunca juntar dos frases separadas por una pausa
            cerrar()
        cur.append(w)
        n = len(cur)
        ultima = _limpio(w['word']).lower()
        fin = bool(FIN_FRASE.search(w['word'].strip()))
        if fin or n >= 4 or (n == 3 and ultima not in CORTAS):
            cerrar()
    cerrar()
    # primera frase de una sola palabra: mayúsculas y «!» (el «BRO!» del cuadro 0)
    if out and len(out[0]['texto'].split()) == 1 and not out[0]['rojo']:
        t = out[0]['texto'].upper().rstrip('.,;:?!')
        out[0]['texto'] = t + '!'
    return out


def tiempos(fr, duracion):
    """[{texto,rojo,t0,t1}] con aparición 0,07 s antes de la primera palabra, se mantiene hasta la siguiente; la primera en 0."""
    res = []
    for k, f in enumerate(fr):
        t0 = 0.0 if k == 0 else max(0.0, f['t0'] - ADELANTO)
        t1 = (fr[k + 1]['t0'] - ADELANTO) if k + 1 < len(fr) else duracion
        res.append({**f, 't0': round(t0, 3), 't1': round(max(t1, t0 + 0.05), 3)})
    for a, b in zip(res, res[1:]):
        a['t1'] = b['t0']
    return res


def capa(size, texto, rojo=False):
    """Capa RGBA 1080x1920 con el subtítulo: relleno, contorno negro y sombra con desenfoque."""
    from PIL import Image, ImageDraw, ImageFilter
    w, h = size
    s = tamano_para(texto, w)
    f = _font(s)
    stroke = max(4, round(CONTORNO * s))
    cx, cy = w / 2, h * ANCHOR_Y
    total = ancho_texto(texto, s)
    x0 = cx - total / 2
    sombra = Image.new('RGBA', size)
    capa_t = Image.new('RGBA', size)
    ds, dt = ImageDraw.Draw(sombra), ImageDraw.Draw(capa_t)
    x = x0
    for ch in texto:
        ds.text((x + 3, cy + 4), ch, font=f, fill=(0, 0, 0, 170), anchor='lm', stroke_width=stroke, stroke_fill=(0, 0, 0, 170))
        dt.text((x, cy), ch, font=f, fill=(ROJO if rojo else BLANCO) + (255,), anchor='lm', stroke_width=stroke,
                stroke_fill=(0, 0, 0, 255))
        x += f.getlength(ch) + TRACKING * s
    sombra = sombra.filter(ImageFilter.GaussianBlur(1.5))
    sombra.alpha_composite(capa_t)
    return sombra


def guardar_trozos(fr, ruta):
    """Trozos editables antes de quemar: [primera_palabra, texto, 'rojo'|'']."""
    Path(ruta).write_text(json.dumps([[f['i0'], f['texto'], 'rojo' if f['rojo'] else ''] for f in fr],
                                     ensure_ascii=False, indent=1), encoding='utf-8')
