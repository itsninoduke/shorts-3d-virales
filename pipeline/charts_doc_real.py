#!/usr/bin/env python3
"""Gráficos documentales con DATOS REALES (W23 v1). Seis plantillas nuevas (W23b) sobre el Canvas de charts_doc:
matriz_paises, enjambre_extremos, burbujas_hijos, franjas_ingreso, circulo_escala, rejillas_100 + area_nacimientos y ranking_nombres.
Datos: recursos/datos_reales_ejemplo.json (lo genera datos_w23.py). Cada función devuelve una imagen PIL 1920x1080 con pie de fuente."""
import sys as _sys, pathlib as _pl; _sys.path.insert(0, str(_pl.Path(__file__).resolve().parent))  # hermanos importables aunque corra con python -I
import json, math
from pathlib import Path
import charts_doc as C
from charts_doc import Canvas, number, ease, ROOT

import os as _os
# El proyecto puede traer sus propios datos (meta.json «datos_reales» → env DOC_DATOS_REALES); por defecto, los de ejemplo.
D = json.loads(Path(_os.environ.get('DOC_DATOS_REALES') or ROOT / 'recursos/datos_reales_ejemplo.json').read_text(encoding='utf-8'))
PAISES, NAC, MUNDO = D['paises'], D['nacimientos'], D['mundo']
INK, GRAY, RED = '#34383C', '#9A9FA4', '#CE493F'
REGCOL = {'Asia': '#5F6C8A', 'África': '#E08E2B', 'Europa': '#CE493F', 'Américas': '#5FB0B7', 'Oceanía': '#A8ADB2',
          'Norteamérica': '#5FB0B7', 'Sudamérica': '#5FB0B7', '': '#A8ADB2'}
ASIAB = '#5F6C8A'


def pais(n):
    return next(p for p in PAISES if p['pais'] == n)


def fmt(v, d=1):
    return f'{v:.{d}f}'.replace('.', ',')


def miles(v):
    return f'{round(v):,}'.replace(',', '.')


def rev(c, progress, box):
    """Revelado de izquierda a derecha de una zona (x0,y0,x1,y1) en coordenadas de diseño."""
    x0, y0, x1, y1 = box
    b = round((x0 + (x1 - x0) * ease(progress)) * c.s)
    clean = C.background(tuple(c.image.size))
    c.image.paste(clean.crop((b, round(y0 * c.s), round(x1 * c.s) + 1, round(y1 * c.s))), (b, round(y0 * c.s)))


def area_nacimientos(progress=1, size=(1920, 1080), title='Bebés nacidos por año, por región', note='', **kw):
    c = Canvas(size, title, note, 60)
    regs = ['Asia', 'África', 'Europa', 'Américas', 'Oceanía']
    years = list(range(1950, 2024)); top = 150e6
    X = lambda y: 260 + 1400 * (y - 1950) / 73
    Y = lambda v: 880 - 640 * v / top
    for k in range(0, 151, 25):
        c.line([(260, Y(k * 1e6)), (1660, Y(k * 1e6))], '#D0D3D5'); c.text((240, Y(k * 1e6)), f'{k} M', 24, GRAY, 'rm')
    base = [0.] * len(years)
    for r in regs:
        up = [b + NAC[r][str(y)] for b, y in zip(base, years)]
        c.poly([(X(y), Y(v)) for y, v in zip(years, up)] + [(X(y), Y(v)) for y, v in reversed(list(zip(years, base)))], REGCOL[r])
        mid = (up[-1] + base[-1]) / 2
        if up[-1] - base[-1] > 4e6:
            c.text((1680, Y(mid)), r, 28, REGCOL[r], 'lm', True)
        base = up
    pk = max(years, key=lambda y: NAC['Mundo'][str(y)])
    c.line([(X(pk), Y(NAC['Mundo'][str(pk)]) - 4), (X(pk), 215)], INK, 3)
    c.text((X(pk), 195), f'Máximo: {pk}, {fmt(NAC["Mundo"][str(pk)]/1e6)} millones', 30, INK, 'mm', True)
    c.text((X(2023), Y(NAC['Mundo']['2023']) - 24), f'2023: {fmt(NAC["Mundo"]["2023"]/1e6)} M', 26, INK, 'rb')
    rev(c, progress, (240, 250, 1900, 960))
    for y in range(1950, 2020, 10): c.text((X(y), 905), str(y), 26, GRAY, 'mm')
    c.text((X(2023), 905), '2023', 26, GRAY, 'mm')
    c.text((260, 230), 'Nacimientos por año', 27, INK)
    return c.image


def _swarm(items, xf, rf, x0, x1, cy, gap=2, maxy=300):
    placed = []
    for it in sorted(items, key=lambda i: -rf(i)):
        r = rf(it); x = xf(it)
        for k in range(400):
            off = (k + 1) // 2 * (r * 0.55) * (1 if k % 2 else -1) if k else 0
            y = cy + off
            if all((x - px) ** 2 + (y - py) ** 2 >= (r + pr + gap) ** 2 for px, py, pr, _ in placed) and abs(off) < maxy:
                placed.append((x, y, r, it)); break
        else:
            placed.append((x, cy + maxy, r, it))
    return placed


def _burbujas(c, items, valor, lo, hi, label_names, rmax, prog, cy, color=None, nfmt=lambda v: fmt(v, 1), ticks=()):
    pmax = max(p['pob'] for p in PAISES)
    sw = _swarm(items, lambda p: 260 + 1400 * (p[valor] - lo) / (hi - lo), lambda p: max(3, rmax * math.sqrt(p['pob'] / pmax)), 260, 1660, cy)
    for t in ticks:
        x = 260 + 1400 * (t - lo) / (hi - lo); c.line([(x, 250), (x, 900)], '#D4D6D8'); c.text((x, 925), str(t), 26, GRAY, 'mm')
    for x, y, r, p in sw:
        c.circle(x, y, r * ease(min(1, prog * 3)), color(p) if color else REGCOL[p['region']])
    for x, y, r, p in sw:
        if p['pais'] in label_names and prog > .5:
            c.text((x, y - r - 8), f'{p["pais"]} {nfmt(p[valor])}', 24, INK, 'mb', True)
    return sw


def burbujas_hijos(progress=1, size=(1920, 1080), title='Hijos por mujer, 2023', note='', **kw):
    """v4: calco del original: título pequeño y en negrita, flechas «familias pequeñas / grandes» en las esquinas, eje 0-9 ARRIBA
    con marcas, burbujas con nombre dentro (India, China) y etiquetas pequeñas junto a los países, anotación de Corea del Sur
    (1960 → hoy) con línea punteada, y leyenda vertical abajo a la derecha."""
    c = Canvas(size, title, note, 54)
    items = [p for p in PAISES if p['tfr'] is not None]
    lo, hi, cy, rmax = 0, 9.0, 650, 96
    pmax = max(p['pob'] for p in PAISES)
    xf = lambda v: 80 + 1760 * (v - lo) / (hi - lo)
    c.text((960, 146), 'Número medio de hijos por mujer, cada país', 27, GRAY, 'mm')
    c.line([(36, 78), (116, 78)], GRAY, 3); c.poly([(30, 78), (52, 70), (52, 86)], GRAY)
    c.text((130, 78), 'Familias pequeñas', 25, INK, 'lm')
    c.line([(1790, 78), (1870, 78)], GRAY, 3); c.poly([(1884, 78), (1862, 70), (1862, 86)], GRAY)
    c.text((1776, 78), 'Familias grandes', 25, INK, 'rm')
    for t in range(0, 10):
        x = xf(t)
        c.text((x, 200), str(t), 24, INK, 'mm'); c.line([(x, 220), (x, 232)], GRAY, 2)
    sw = _swarm(items, lambda p: xf(p['tfr']), lambda p: max(3.5, rmax * math.sqrt(p['pob'] / pmax)), 80, 1840, cy, maxy=300)
    for x, y, r, p in sw:
        c.circle(x, y, r * ease(min(1, progress * 3)), REGCOL[p['region']])
    dentro = {'India', 'China'}
    pequenas = {'Rusia', 'Francia', 'Alemania', 'Estados Unidos', 'Reino Unido', 'Brasil', 'Turquía', 'Irán', 'Indonesia', 'México', 'Vietnam',
                'Egipto', 'Filipinas', 'Sudáfrica', 'Kenia', 'Italia', 'Japón', 'Letonia', 'Ruanda', 'Etiopía', 'Somalia', 'Sudán', 'Tanzania',
                'Pakistán', 'Nigeria', 'Níger', 'República Democrática del Congo'}
    if progress > .5:
        for x, y, r, p in sw:
            nm = p['pais']
            if nm in dentro:
                c.text((x, y - 12), nm, 34 if r > 80 else 26, '#FFFFFF', 'mm', True); c.text((x, y + 22), fmt(p['tfr'], 2), 28 if r > 80 else 22, '#FFFFFF', 'mm')
            elif nm in pequenas and r > 11:
                c.text((x + r * .55, y - r * .55 - 4), nm.replace('Estados Unidos', 'EE. UU.').replace('República Democrática del Congo', 'RD Congo'), 20, INK, 'lb')
    kr = pais('Corea del Sur'); x60 = xf(kr['tfr1960']); x23 = xf(kr['tfr'])
    ya = 310
    if progress > .45:
        for xx in range(int(x23), int(x60), 12):
            c.line([(xx, ya + (xx - x23) / (x60 - x23) * -40 + 40), (xx + 6, ya + (xx + 6 - x23) / (x60 - x23) * -40 + 40)], INK, 2)
        c.circle(x60, ya, 11, '#FFFFFF'); c.draw.ellipse(((x60 - 11) * c.s, (ya - 11) * c.s, (x60 + 11) * c.s, (ya + 11) * c.s), outline=INK, width=max(2, round(3 * c.s)))
        c.text((x60, ya - 40), f'Corea del Sur, 1960: {fmt(kr["tfr1960"])}', 28, INK, 'mm', True)
        c.text((x23 + 10, ya + 70), f'Corea del Sur {fmt(kr["tfr"], 2)}', 22, INK, 'lm', True)
    c.text((1540, 878), 'Área de la burbuja = población', 20, GRAY, 'la')
    for i, r in enumerate(('Asia', 'África', 'Europa', 'Américas', 'Oceanía')):
        c.circle(1556, 925 + i * 20, 8, REGCOL[r]); c.text((1576, 925 + i * 20), r, 20, INK, 'lm')
    return c.image


def franjas_ingreso(progress=1, size=(1920, 1080), title=None, note='', **kw):
    """v2: composición del original (título a la izquierda, código de barras alto y alineado a la izquierda,
    etiquetas «más pobre / más rico» sobre la línea, nota de escala y leyenda a la derecha)."""
    items = sorted([p for p in PAISES if p['gni'] and p['tfr'] is not None], key=lambda p: p['gni'])
    n = len(items); nbelow = sum(p['tfr'] < 2.1 for p in items)
    c = Canvas(size, '', note, 60)
    c.text((70, 80), title or f'{n} países, del más pobre al más rico', 46, '#1E2226', 'la', True)
    c.text((70, 140), 'Hijos por mujer en 2023: menos de 2,1, o 2,1 y más', 46, '#1E2226', 'la', True)
    x0, x1 = 70, 1300; w = (x1 - x0) / n; yt, yb = 440, 880
    for i, p in enumerate(items):
        if i < n * ease(progress):
            c.rect((x0 + i * w, yt, x0 + (i + 1) * w + 0.4, yb), '#17B7DB' if p['tfr'] < 2.1 else '#D10A0A')
    hi = min(p['gni'] for p in items if p['ingreso_alto'])
    k = sum(p['gni'] < hi for p in items)
    xl = x0 + k * w
    c.line([(xl, 370), (xl, yb + 4)], '#000000', 9)
    c.text((xl, 300), miles(hi) + ' US$', 56, '#111418', 'mm', True)
    c.text((xl - 22, 398), 'más pobre que la línea de ingreso alto', 26, '#B31212', 'rm')
    c.text((xl + 22, 398), 'más rico', 26, '#12829F', 'lm')
    for v in (500, 1000, 2000, 5000, 10000, 20000, 50000, 100000):
        j = sum(p['gni'] < v for p in items)
        if 0 < j < n: c.line([(x0 + j * w, yb), (x0 + j * w, yb + 18)], INK, 3); c.text((x0 + j * w, yb + 48), miles(v), 24, INK, 'mm')
    c.text(((x0 + x1) / 2, yb + 90), 'Ingreso por persona (INB per cápita, US$ corrientes, 2023)', 30, '#1E2226', 'mm', True)
    c.text(((x0 + x1) / 2, yb + 122), 'países en orden de rango, sin escala', 22, GRAY, 'mm')
    c.rect((1400, 760, 1442, 802), '#17B7DB'); c.text((1458, 781), 'Menos de 2,1 hijos por mujer', 28, INK, 'lm')
    c.rect((1400, 822, 1442, 864), '#D10A0A'); c.text((1458, 843), '2,1 o más hijos por mujer', 28, INK, 'lm')
    c.text((1400, 660), f'{nbelow} de {n} ({round(100*nbelow/n)} %)', 54, '#12829F', 'la', True)
    c.text((1400, 724), 'está bajo 2,1', 28, INK, 'la')
    return c.image


def matriz_paises(progress=1, size=(1920, 1080), title='Edad mediana por país, 2023', note='', **kw):
    """v3: filas de burbujas de tamaño decreciente (área = población), como en el original: India y China enormes arriba,
    cada burbuja con su nombre y su cifra debajo; el color es la edad mediana."""
    c = Canvas(size, title, note, 60)
    items = sorted([p for p in PAISES if p['edad']], key=lambda p: -p['pop'] if 'pop' in p else -p['pob'])[:200]
    pmax = items[0]['pob']; lo, hi = 14, 50
    X0, X1, Y0, Y1 = 70, 1850, 150, 1018
    k = 2.2
    for _ in range(80):                       # busca la escala de radio que llena el alto disponible
        rmax = 74 * k
        rows, cur, w = [], [], 0
        for p in items:
            r = max(3.2, rmax * math.sqrt(p['pob'] / pmax)); cw = max(2 * r + 10, 86)
            if cur and w + cw > X1 - X0:
                rows.append(cur); cur, w = [], 0
            cur.append((p, r, cw)); w += cw
        rows.append(cur)
        hts = [2 * max(r for _, r, _ in row) + 48 for row in rows]
        if sum(hts) <= Y1 - Y0 - 6:
            break
        k *= .97
    y = Y0
    n = len(items); idx = 0
    for row, ht in zip(rows, hts):
        tot = sum(cw for _, _, cw in row); x = X0 + (X1 - X0 - tot) / 2
        rm = max(r for _, r, _ in row)
        for p, r, cw in row:
            cx, cy = x + cw / 2, y + rm
            g = ease(min(1, progress * 3 - (idx / n) * .5)); idx += 1
            t = max(0, min(1, (p['edad'] - lo) / (hi - lo)))
            col = tuple(round(a + (b - a) * t) for a, b in zip((122, 183, 214), (36, 52, 96)))
            c.circle(cx, cy, r * g, '#%02x%02x%02x' % col)
            nm = p['pais'] if len(p['pais']) < 13 else p['pais'][:12] + '.'
            fs = 17 if r > 20 else 14
            c.text((cx, y + 2 * rm + 14), nm, fs, INK, 'mm'); c.text((cx, y + 2 * rm + 14 + fs + 4), fmt(p['edad']), fs, GRAY, 'mm', True)
            x += cw
        y += ht
    return c.image


def ranking_nombres(progress=1, size=(1920, 1080), title='Edad mediana, 2023', note='', **kw):
    """v2: lista a pantalla casi completa, texto grande en negrita, cortada arriba y abajo, título pequeño arriba a la derecha."""
    c = Canvas(size, '', note, 60)
    names = ['Japón', 'Italia', 'Alemania', 'Corea del Sur', 'China', 'EE. UU.', 'Brasil', 'India', 'Níger']
    rows = [(n, pais(n)['edad']) for n in names] + [('Mundo', MUNDO['edad2023'])]
    actf = 8 * ease(progress)     # recorre la lista entera: de Japón (casi 50) a Níger (15)
    c.text((1860, 50), title, 54, '#1E2226', 'ra', True)   # ≥ 4 % del alto de tinta (gate qa_doc)
    c.text((1860, 128), 'la mitad de la gente es más joven,', 26, GRAY, 'ra'); c.text((1860, 162), 'la otra mitad, mayor', 26, GRAY, 'ra')
    for i, (n, v) in enumerate(rows):
        y = 540 + (i - actf) * 118; d = abs(i - actf)
        if y < -60 or y > 1100: continue
        t = min(1, d)
        col = tuple(round(a_ + (b_ - a_) * t) for a_, b_ in zip((0x46, 0x58, 0x7A), (0xC3, 0xC6, 0xCA)))
        c.text((330, y), f'{n}, {fmt(v)} años', round(96 - 14 * t), '#%02x%02x%02x' % col, 'lm', True)
    ya = 540
    c.line([(110, ya), (250, ya)], '#4A6A8A', 14); c.poly([(272, ya), (232, ya - 34), (232, ya + 34)], '#4A6A8A')
    return c.image


def enjambre_extremos(progress=1, size=(1920, 1080), title='Esperanza de vida al nacer, 2023', note='', **kw):
    c = Canvas(size, title, note, 60)
    items = [p for p in PAISES if p['vida']]
    PK = '#D98C93'
    sw = _burbujas(c, items, 'vida', 50, 90, {'Nigeria', 'Japón', 'India', 'China', 'EE. UU.', 'Brasil', 'Indonesia', 'Pakistán'}, 84, progress, 590,
                   color=lambda p: PK, nfmt=lambda v: fmt(v, 1), ticks=(50, 60, 70, 80, 90))
    c.text((260, 215), 'Vidas más cortas', 26, GRAY); c.text((1660, 215), 'Vidas más largas', 26, GRAY, 'ra')
    covered = sum(p['pob'] for p in items) / MUNDO['pob2024'] * 100
    c.text((1660, 975), f'{len(items)} países y áreas · área = población', 24, GRAY, 'ra')
    return c.image


def circulo_escala(progress=1, size=(1920, 1080), title='Población mundial (2024)', note='', **kw):
    c = Canvas(size, title, note, 60)
    R = 330; cx, cy = 760, 560; e = ease(progress)
    c.circle(cx, cy, R, '#DADDE0'); c.text((cx, cy - R + 50), f'{miles(MUNDO["pob2024"]/1e6)} millones', 34, GRAY, 'mm', True)
    mayores = 832.9e6; r65 = R * math.sqrt(mayores / MUNDO['pob2024']) * e
    c.circle(cx, cy + R - r65 - 14, r65, RED)
    c.text((cx, cy + 40), '65 años o más', 40, INK, 'mm', True)
    c.text((cx, cy + 90), f'{miles(mayores/1e6)} millones · 1 de cada 10', 32, INK, 'mm')
    re_ = R * math.sqrt(MUNDO['europa2024'] / MUNDO['pob2024']) * e
    ex, ey = 1450, 560
    c.circle(ex, ey, r65, RED)
    c.draw.ellipse(((ex - re_) * c.s, (ey - re_) * c.s, (ex + re_) * c.s, (ey + re_) * c.s), outline='#000000', width=round(5 * c.s))
    c.text((ex, ey - 175), 'Los 65+ son más que toda Europa', 34, INK, 'mm', True)
    c.text((ex, ey + 175), f'Rojo: 65 años o más, {miles(mayores/1e6)} millones', 28, RED, 'mm', True)
    c.text((ex, ey + 215), f'Contorno negro: Europa entera, {miles(MUNDO["europa2024"]/1e6)} millones (ONU, con Rusia)', 26, INK, 'mm')
    return c.image


def rejillas_100(progress=1, size=(1920, 1080), title='De cada 100 personas, ¿cuántas tienen 65 o más?', note='', **kw):
    """v4: calco del original: anillos grises, rojos ESPARCIDOS al azar (semilla fija), «Hoy» en rosa, cajas punteadas vacías para
    2050 y 2100 que se llenan al final, etiquetas «N de 100» debajo y la nota a pie de gráfico."""
    import random
    c = Canvas(size, title, note, 56)
    datos = [('En 1950', 5.07, ''), ('En 2000', 6.83, ''), ('Hoy (2024)', 10.20, ''), ('En 2050', 16.3, 'proyección'), ('En 2100', 23.75, 'proyección')]
    ROSA = '#E6A29B'
    for k, (lab, v, sub) in enumerate(datos):
        x0 = 150 + k * 345; y0 = 400; n = round(v)
        rnd = random.Random(40 + k); orden = list(range(100)); rnd.shuffle(orden); rojos = set(orden[:n])
        c.text((x0, 360), lab, 30, INK, 'la', True)
        if sub: c.text((x0 + 250, 368), sub, 18, GRAY, 'ra')
        proy = bool(sub)
        t = ease(min(1, max(0, progress * 1.6 - (.6 if proy else 0)))) if proy else ease(min(1, progress * 1.6))
        if proy:   # caja punteada
            bx0, by0, bx1, by1 = x0 - 12, y0 - 12, x0 + 12 + 9 * 29 + 20, y0 + 12 + 9 * 29 + 20
            for xx in range(int(bx0), int(bx1), 12):
                c.line([(xx, by0), (xx + 6, by0)], '#8A8F94', 2); c.line([(xx, by1), (xx + 6, by1)], '#8A8F94', 2)
            for yy in range(int(by0), int(by1), 12):
                c.line([(bx0, yy), (bx0, yy + 6)], '#8A8F94', 2); c.line([(bx1, yy), (bx1, yy + 6)], '#8A8F94', 2)
        mostrar = (progress > .55) if proy else True
        col = ROSA if k == 2 else RED
        cuenta = 0
        for i in range(100):
            cx, cy_ = x0 + 15 + (i % 10) * 29, y0 + 15 + (i // 10) * 29
            if mostrar:
                c.circle(cx, cy_, 10, '#FFFFFF')
                c.draw.ellipse(((cx - 10) * c.s, (cy_ - 10) * c.s, (cx + 10) * c.s, (cy_ + 10) * c.s), outline='#C3C7CB', width=max(1, round(2 * c.s)))
            if i in rojos and mostrar and (cuenta < round(n * t)):
                c.circle(cx, cy_, 10, col)
            if i in rojos: cuenta += 1
        c.text((x0, y0 + 330), f'{n} de 100', 28, col, 'la')
    c.text((150, 900), 'Cada círculo es una persona de cada 100. Rojo: 65 años o más.', 24, INK)
    c.text((150, 935), '2050 y 2100: variante media de la ONU. Cifras redondeadas a personas enteras.', 24, INK)
    return c.image


GRAFICOS = {f.__name__: f for f in (area_nacimientos, burbujas_hijos, franjas_ingreso, matriz_paises, ranking_nombres, enjambre_extremos, circulo_escala, rejillas_100)}
