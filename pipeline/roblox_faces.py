#!/usr/bin/env python3
"""Atlas de 28 caras Roblox (6x5 celdas de 512 px) y «vida» automática entre caras. Dibujo propio con Pillow.

Medidas del formato: ojos a ~44 % del alto de la celda, boca a ~68,5 %; se dibuja a 4x y se reduce.
Tres versiones: masculina, femenina (pestañas) y brillante (tinta verde 60/255/120, para el hacker).
`vida()` reparte hermanas cada 9-14 cuadros y parpadeos de 3 cuadros; semilla = número de plano.
"""
import argparse
import json
import random
from pathlib import Path
import sys
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

COLS, ROWS, CELDA, SS = 6, 5, 512, 4
OJOS_Y, BOCA_Y = 0.44, 0.685
VERDE = (60, 255, 120)
CIAN = (30, 235, 215)
NOMBRES = ('neutra', 'feliz', 'chulo', 'guay', 'sorpresa', 'miedo', 'chillido', 'enfado', 'gritando', 'llanto',
           'decidido', 'malvado', 'bobo', 'confuso', 'sueno', 'risa', 'mareado', 'hacker', 'rabia', 'panico',
           'jadeo', 'berrido', 'parpadeo', 'parpadeo_chulo', 'de_reojo', 'preocupado', 'furia', 'parpadeo_enfadado')
assert len(NOMBRES) == 28 and len(set(NOMBRES)) == 28
HUECOS = COLS * ROWS  # 30 huecos, 28 usados

# expresiones hermanas: la «vida» salta entre ellas cada 9-14 cuadros
HERMANAS = {
    'miedo': ('miedo', 'panico'), 'panico': ('panico', 'miedo'), 'chillido': ('chillido', 'panico'),
    'sorpresa': ('sorpresa', 'jadeo'), 'jadeo': ('jadeo', 'sorpresa'), 'risa': ('risa', 'feliz'),
    'feliz': ('feliz', 'risa'), 'enfado': ('enfado', 'furia', 'rabia'), 'furia': ('furia', 'rabia', 'enfado'),
    'rabia': ('rabia', 'enfado', 'furia'), 'llanto': ('llanto', 'berrido'), 'berrido': ('berrido', 'llanto'),
    'gritando': ('gritando', 'rabia'), 'chulo': ('chulo', 'feliz'), 'malvado': ('malvado', 'chulo'),
}
PARPADEO = {'neutra': 'parpadeo', 'chulo': 'parpadeo_chulo', 'enfado': 'parpadeo_enfadado',
            'feliz': 'parpadeo', 'decidido': 'parpadeo', 'preocupado': 'parpadeo', 'bobo': 'parpadeo'}

# (ojo_alto, ojo_ancho, pupila, mirada_x, parpado 0-1, ceja_inclinacion, boca, abierta, dientes, extra)
_P = {
    'neutra': (0.150, 0.095, .26, 0, 0.15, 0, 'sonrisa_leve', 0, 0, ()),
    'feliz': (0.140, 0.095, .26, 0, 0.1, -4, 'sonrisa', 0.0, 1, ()),
    'chulo': (0.150, 0.095, .24, 0.15, 0.4, -8, 'media_sonrisa', 0, 0, ()),
    'guay': (0.150, 0.100, .0, 0, 0, 0, 'media_sonrisa', 0, 0, ('gafas',)),
    'sorpresa': (0.205, 0.120, .20, 0, 0, 10, 'o', 0.7, 0, ()),
    'miedo': (0.190, 0.115, .16, 0, 0, 14, 'miedo', 0.55, 1, ('sudor',)),
    'chillido': (0.215, 0.120, .12, 0, 0, 16, 'abierta_grande', 1.0, 1, ()),
    'enfado': (0.140, 0.100, .26, 0, 0.45, 18, 'ceno', 0.0, 1, ()),
    'gritando': (0.150, 0.105, .22, 0, 0.35, 16, 'abierta_grande', 1.0, 1, ()),
    'llanto': (0.150, 0.095, .26, 0, 0.3, 14, 'abierta_curva', 0.6, 0, ('lagrimas',)),
    'decidido': (0.145, 0.100, .27, 0, 0.3, 12, 'firme', 0, 0, ()),
    'malvado': (0.130, 0.100, .30, 0, 0.5, 20, 'sonrisa_diente', 0.2, 1, ()),
    'bobo': (0.150, 0.095, .30, -.20, 0.1, 0, 'lengua', 0.5, 0, ()),
    'confuso': (0.150, 0.095, .25, 0.1, 0.1, 8, 'ondulada', 0, 0, ()),
    'sueno': (0.050, 0.100, .0, 0, 0.9, 0, 'pequena_o', 0.3, 0, ('zzz',)),
    'risa': (0.070, 0.100, .0, 0, 0.8, -8, 'abierta_grande', 0.9, 1, ()),
    'mareado': (0.150, 0.100, .0, 0, 0, 0, 'ondulada', 0.1, 0, ('espiral',)),
    'hacker': (0.120, 0.105, .28, 0, 0.5, 18, 'sonrisa_ancha', 0.45, 1, ()),
    'rabia': (0.150, 0.105, .24, 0, 0.4, 20, 'abierta_grande', 0.8, 1, ()),
    'panico': (0.210, 0.125, .10, 0, 0, 16, 'abierta_grande', 0.85, 1, ('sudor',)),
    'jadeo': (0.180, 0.110, .18, 0, 0.0, 6, 'abierta_media', 0.6, 1, ()),
    'berrido': (0.080, 0.100, .0, 0, 0.7, 16, 'abierta_curva', 1.0, 1, ('lagrimas',)),
    'parpadeo': (0.025, 0.095, .0, 0, 0, 0, 'sonrisa_leve', 0, 0, ()),
    'parpadeo_chulo': (0.025, 0.095, .0, 0, 0, -8, 'media_sonrisa', 0, 0, ()),
    'de_reojo': (0.150, 0.095, .30, 0.35, 0.35, 4, 'sonrisa_leve', 0, 0, ()),
    'preocupado': (0.150, 0.095, .26, 0, 0.1, -14, 'pequena_o', 0.2, 0, ()),
    'furia': (0.150, 0.105, .22, 0, 0.45, 24, 'abierta_media', 0.6, 1, ('venas',)),
    'parpadeo_enfadado': (0.025, 0.100, .0, 0, 0, 20, 'ceno', 0, 0, ()),
}
assert set(_P) == set(NOMBRES)


def posicion(nombre):
    """Celda (columna, fila) del atlas para una expresión."""
    i = NOMBRES.index(nombre)
    return i % COLS, i // COLS


def uv_celda(nombre):
    """Rectángulo UV (u0, v0, u1, v1) con v hacia arriba (origen abajo, como Blender)."""
    c, r = posicion(nombre)
    return (c / COLS, 1 - (r + 1) / ROWS, (c + 1) / COLS, 1 - r / ROWS)


def metadatos():
    return {'columnas': COLS, 'filas': ROWS, 'celda': CELDA, 'caras': list(NOMBRES)}


def _celda(nombre, variante, S):
    from PIL import Image, ImageDraw
    oy, ow, pup, mx, lid, ceja, boca, abre, dientes, extra = _P[nombre]
    im = Image.new('RGBA', (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    tinta = (4, 42, 52, 255) if variante == 'brillante' else (28, 22, 20, 255)
    blanco = (255, 255, 255, 255) if variante != 'brillante' else (225, 255, 255, 255)
    if variante == 'brillante':   # v3: cara cian grande y brillante que llena la cabeza (óvalo relleno)
        d.rounded_rectangle((S * .02, S * .06, S * .98, S * .96), S * .30, fill=CIAN + (255,))
        d.rounded_rectangle((S * .10, S * .12, S * .90, S * .50), S * .22, fill=(120, 255, 240, 255))
    gris = (190, 192, 200, 255)
    cx = S / 2
    ey = S * OJOS_Y
    sep = S * 0.17
    for lado in (-1, 1):
        x = cx + lado * sep + lado * S * 0.01 * (1 if variante != 'brillante' else 0)  # ligera asimetría
        asim = 1.0 + 0.04 * lado
        h, w = S * oy * asim * 1.22, S * ow * 1.22
        if nombre in ('guay',):
            d.rounded_rectangle((x - w * 1.25, ey - h * .8, x + w * 1.25, ey + h * .8), S * .03, fill=(15, 15, 18, 255))
            continue
        if nombre in ('parpadeo', 'parpadeo_chulo', 'parpadeo_enfadado', 'sueno', 'risa', 'berrido'):
            # párpado cerrado: arco
            d.arc((x - w, ey - h - S * .02, x + w, ey + h + S * .06), 200 if nombre != 'risa' else 190,
                  340 if nombre != 'risa' else 350, fill=tinta, width=int(S * .02))
            if nombre in ('parpadeo', 'parpadeo_chulo', 'parpadeo_enfadado'):
                d.line((x - w, ey, x + w, ey), fill=tinta, width=int(S * .022))
        elif nombre == 'mareado':
            for k in range(3):
                r = w * (1 - k * .3)
                d.ellipse((x - r, ey - r, x + r, ey + r), outline=tinta, width=int(S * .012))
        else:
            if variante != 'brillante':   # v4: calcomanía plana de Roblox: ojo = óvalo oscuro liso, sin globo ni brillo
                hh = h * (1 - .45 * lid)
                d.ellipse((x - w * .62 + mx * w * .3, ey - hh, x + w * .62 + mx * w * .3, ey + hh), fill=tinta)
            else:
                d.ellipse((x - w, ey - h, x + w, ey + h), fill=blanco)
                d.ellipse((x - w, ey - h, x + w, ey + h), outline=tinta, width=int(S * .008))
                d.pieslice((x - w, ey - h, x + w, ey + h), 200, 340, fill=gris)
                if lid:
                    d.rectangle((x - w, ey - h, x + w, ey - h + 2 * h * lid), fill=(30, 235, 215, 235))
                pr = w * pup * 2.4
                px = x + mx * w
                py = ey + h * 0.05
                d.ellipse((px - pr, py - pr, px + pr, py + pr), fill=tinta)
                d.ellipse((px - pr * .35, py - pr * .65, px - pr * .05, py - pr * .35), fill=(255, 255, 255, 255))
        if variante == 'femenina' and nombre not in ('guay',):
            for k in range(3):
                ang = -0.5 + k * 0.5
                d.line((x + lado * w * .8, ey - h * .8, x + lado * (w + S * .03 + k * S * .01), ey - h - S * (.03 + .015 * k)), fill=tinta, width=int(S * .012))
        # cejas
        by = ey - h - S * 0.06
        inc = ceja * S * 0.0035
        if variante != 'brillante' and abs(ceja) < 14:
            continue
        d.line((x - w, by - lado * inc, x + w, by + lado * inc), fill=tinta, width=int(S * .018))
    # boca
    my = S * BOCA_Y
    bw = S * 0.20
    ab = S * 0.20 * abre
    lw = int(S * .02)
    if boca in ('sonrisa_leve', 'sonrisa', 'sonrisa_ancha', 'sonrisa_diente', 'media_sonrisa'):
        ancho = bw * (1.5 if boca == 'sonrisa_ancha' else 1.0)
        caida = S * (.09 if boca in ('sonrisa', 'sonrisa_ancha', 'sonrisa_diente') else .05)
        x0, x1 = cx - ancho, cx + ancho * (0.8 if boca == 'media_sonrisa' else 1)
        if abre > 0 or dientes and boca != 'sonrisa_leve':
            d.chord((x0, my - caida, x1, my + caida + ab), 0, 180, fill=(250, 250, 250, 255) if dientes else tinta, outline=tinta, width=lw)
            d.line((x0, my, x1, my), fill=tinta, width=lw)
        else:
            d.arc((x0, my - caida, x1, my + caida), 20, 160, fill=tinta, width=lw)
    elif boca in ('o', 'pequena_o'):
        r = S * (.07 if boca == 'o' else .04)
        d.ellipse((cx - r, my - r * 1.2, cx + r, my + r * 1.2 + ab * .5), fill=(70, 30, 35, 255) if variante != 'brillante' else (4, 42, 52, 255), outline=tinta, width=lw)
    elif boca in ('abierta_grande', 'abierta_media', 'abierta_curva', 'miedo'):
        w2 = bw * (1.1 if boca == 'abierta_grande' else .85)
        h2 = S * (.17 if boca == 'abierta_grande' else .11) * max(abre, .5)
        oscuro = (70, 20, 30, 255) if variante != 'brillante' else (4, 42, 52, 255)
        d.rounded_rectangle((cx - w2, my - h2 * .25, cx + w2, my + h2), S * .05, fill=oscuro, outline=tinta, width=lw)
        if dientes:
            d.rectangle((cx - w2 * .8, my - h2 * .2, cx + w2 * .8, my + h2 * .15), fill=(250, 250, 250, 255))
            d.rectangle((cx - w2 * .7, my + h2 * .75, cx + w2 * .7, my + h2 * .98), fill=(250, 250, 250, 255))
            for k in range(-3, 4):
                d.line((cx + k * w2 * .25, my - h2 * .2, cx + k * w2 * .25, my + h2 * .15), fill=tinta, width=2)
    elif boca == 'ceno':
        d.arc((cx - bw, my - S * .02, cx + bw, my + S * .12), 200, 340, fill=tinta, width=lw)
        if dientes:
            d.rectangle((cx - bw * .6, my + S * .015, cx + bw * .6, my + S * .06), fill=(250, 250, 250, 255), outline=tinta)
    elif boca == 'firme':
        d.line((cx - bw * .8, my, cx + bw * .8, my), fill=tinta, width=lw)
    elif boca == 'ondulada':
        pts = [(cx - bw + k * bw / 4, my + (S * .02 if k % 2 else -S * .02)) for k in range(9)]
        d.line(pts, fill=tinta, width=lw)
    elif boca == 'lengua':
        d.arc((cx - bw, my - S * .05, cx + bw, my + S * .08), 10, 170, fill=tinta, width=lw)
        d.rounded_rectangle((cx - S * .04, my + S * .03, cx + S * .05, my + S * .12), S * .03, fill=(235, 90, 110, 255), outline=tinta)
    # extras
    if 'lagrimas' in extra:
        for lado in (-1, 1):
            xx = cx + lado * sep
            d.polygon([(xx, ey + S * .09), (xx - S * .03, ey + S * .17), (xx + S * .03, ey + S * .17)], fill=(110, 190, 255, 230))
            d.rectangle((xx - S * .02, ey + S * .17, xx + S * .02, ey + S * .30), fill=(110, 190, 255, 200))
    if 'sudor' in extra:
        d.polygon([(S * .83, S * .22), (S * .79, S * .32), (S * .87, S * .32)], fill=(130, 200, 255, 230))
    if 'venas' in extra:
        for k in range(3):
            d.line((S * .12, S * .10 + k * S * .03, S * .20, S * .16 + k * S * .03), fill=(220, 40, 40, 255), width=int(S * .012))
    if 'zzz' in extra:
        d.text((S * .75, S * .15), 'z', fill=tinta)
    if 'espiral' in extra:
        pass
    if 'gafas' in extra:
        d.line((cx - sep - S * .12, ey, cx + sep + S * .12, ey), fill=(15, 15, 18, 255), width=int(S * .02))
    return im


def generar_atlas(variante='masculina', out=None):
    """PNG RGBA de 3072x2560 con las 28 caras. Dibujado a 4x y reducido con LANCZOS."""
    from PIL import Image
    if variante not in ('masculina', 'femenina', 'brillante'):
        raise ValueError('Variante: masculina, femenina o brillante')
    S = CELDA * SS
    atlas = Image.new('RGBA', (CELDA * COLS, CELDA * ROWS), (0, 0, 0, 0))
    for i, nombre in enumerate(NOMBRES):
        celda = _celda(nombre, variante, S).resize((CELDA, CELDA), Image.LANCZOS)
        atlas.alpha_composite(celda, ((i % COLS) * CELDA, (i // COLS) * CELDA))
    if out:
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        atlas.save(out)
    return atlas


def vida(base, cuadros, plano=1):
    """Cambios de cara dentro de un tramo. `base` es la expresión del plan; devuelve [(cuadro_relativo, cara)].

    Si el tramo dura >= 14 cuadros cambia a una hermana cada 9-14 cuadros; si dura >= 16 y la cara tiene parpadeo,
    parpadea 3 cuadros entre los cuadros 8-22 y luego cada 40-70. Semilla = número de plano.
    """
    if base not in NOMBRES:
        raise ValueError(f'Cara desconocida: {base}')
    rng = random.Random(plano)
    eventos = [(0, base)]
    if cuadros >= 14 and base in HERMANAS:
        hermanas = HERMANAS[base]
        t, actual = 0, base
        while True:
            t += rng.randint(9, 14)
            if t >= cuadros:
                break
            opciones = [h for h in hermanas if h != actual] or [base]
            actual = rng.choice(opciones)
            eventos.append((t, actual))
    if cuadros >= 16 and base in PARPADEO:
        t = rng.randint(8, 22)
        while t + 3 <= cuadros:
            eventos.append((t, PARPADEO[base]))
            # tras el parpadeo vuelve a la cara que había
            previa = [c for (f, c) in eventos if f <= t and c != PARPADEO[base]]
            eventos.append((t + 3, previa[-1] if previa else base))
            t += 3 + rng.randint(40, 70)
    eventos.sort(key=lambda e: e[0])
    # quita eventos duplicados en el mismo cuadro (gana el último)
    out = {}
    for f, c in eventos:
        out[f] = c
    return sorted(out.items())


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--out', type=Path, required=True)
    a = ap.parse_args()
    for v in ('masculina', 'femenina', 'brillante'):
        generar_atlas(v, a.out / f'caras_{v}.png')
    (a.out / 'caras.json').write_text(json.dumps(metadatos(), ensure_ascii=False, indent=1), encoding='utf-8')
    print('OK 3 atlas 28 caras')


if __name__ == '__main__':
    main()
