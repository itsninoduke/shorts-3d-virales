"""Calcomanías de cara (diferencia 1): 21 expresiones dibujadas por nosotros en un atlas 7x3 (W04 puede sustituirlas).

Cada celda es una calcomanía cuadrada; en finales se usa 1024-3200 px por celda, en stills 256. Ojos neutros =
óvalos abiertos, cejas en arco fino, sonrisa = gran sonrisa con dientes, cerrado = línea curva. Sombra lila de la cara.
"""
from . import personaje

COLS, FILAS = 7, 3
TINTA = (0x2a, 0x0a, 0x14, 255)
NOMBRES = [e for grupo in personaje.EXPRESIONES.values() for e in grupo]
assert len(NOMBRES) == COLS * FILAS


def _arco(d, caja, ini, fin, ancho):
    d.arc(caja, ini, fin, fill=TINTA, width=ancho)


def dibujar(nombre, px=512):
    """Una expresión en una celda RGBA transparente (la cara blanca va debajo, en el material de la cabeza)."""
    from PIL import Image, ImageDraw
    im = Image.new("RGBA", (px, px), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    u = px / 100
    lw = max(2, int(2.2 * u))
    ojo_dx, ojo_y = 17 * u, 42 * u
    cx = px / 2
    abierto = {"sonrisa", "orgulloso", "satisfecho", "tierno", "pillo", "burla", "ceja_alzada", "seria", "duda", "habla",
               "enfado", "triste", "alivio", "asombro"}
    grande = {"sorpresa", "susto", "sorpresa_grande", "asombro"}
    cerrado = {"feliz_cerrado", "risa", "guino", "alivio"}
    for lado in (-1, 1):
        x = cx + lado * ojo_dx
        if nombre == "furia":
            for r, c in ((9, (200, 20, 20, 255)), (6, (255, 255, 255, 255)), (3.5, (200, 20, 20, 255))):
                d.ellipse([x - r * u, ojo_y - r * u, x + r * u, ojo_y + r * u], fill=c, outline=TINTA, width=lw // 2)
        elif nombre in grande:
            d.ellipse([x - 7 * u, ojo_y - 9 * u, x + 7 * u, ojo_y + 9 * u], fill=(255, 255, 255, 255), outline=TINTA, width=lw)
            d.ellipse([x - 2 * u, ojo_y - 2 * u, x + 2 * u, ojo_y + 2 * u], fill=TINTA)
        elif nombre in cerrado or (nombre == "guino" and lado == 1):
            _arco(d, [x - 7 * u, ojo_y - 6 * u, x + 7 * u, ojo_y + 6 * u], 200, 340, lw)
        else:
            d.ellipse([x - 4.2 * u, ojo_y - 6.2 * u, x + 4.2 * u, ojo_y + 6.2 * u], fill=TINTA)
        # ceja en arco fino
        dy = {"enfado": -3 * u * lado * -1, "triste": 3 * u * lado}.get(nombre, 0)
        alta = 14 * u if nombre in grande or nombre == "ceja_alzada" and lado == 1 else 11 * u
        d.arc([x - 8 * u, ojo_y - alta - 3 * u, x + 8 * u, ojo_y - alta + 9 * u], 205 + (15 if nombre == "enfado" else 0),
              335 - (15 if nombre == "enfado" else 0), fill=TINTA, width=lw)
    boca_y = 66 * u
    if nombre in ("sonrisa", "orgulloso", "tierno", "satisfecho", "pillo", "burla"):
        d.pieslice([cx - 14 * u, boca_y - 10 * u, cx + 14 * u, boca_y + 12 * u], 0, 180, fill=(255, 255, 255, 255), outline=TINTA, width=lw)
        d.line([cx - 14 * u, boca_y + 1 * u, cx + 14 * u, boca_y + 1 * u], fill=TINTA, width=lw)
    elif nombre in ("feliz_cerrado", "risa", "guino", "alivio"):
        d.pieslice([cx - 14 * u, boca_y - 8 * u, cx + 14 * u, boca_y + 14 * u], 0, 180, fill=(120, 30, 40, 255), outline=TINTA, width=lw)
    elif nombre in grande:
        d.ellipse([cx - 5 * u, boca_y - 2 * u, cx + 5 * u, boca_y + 9 * u], fill=(90, 20, 30, 255), outline=TINTA, width=lw)
    elif nombre in ("enfado", "furia"):
        d.line([cx - 11 * u, boca_y + 4 * u, cx + 11 * u, boca_y + 4 * u], fill=TINTA, width=lw + 2)
        d.line([cx - 11 * u, boca_y + 4 * u, cx - 14 * u, boca_y + 8 * u], fill=TINTA, width=lw)
    elif nombre == "triste":
        _arco(d, [cx - 10 * u, boca_y, cx + 10 * u, boca_y + 14 * u], 200, 340, lw)
    elif nombre == "habla":
        d.ellipse([cx - 8 * u, boca_y - 3 * u, cx + 8 * u, boca_y + 8 * u], fill=(90, 20, 30, 255), outline=TINTA, width=lw)
    else:
        d.line([cx - 9 * u, boca_y + 3 * u, cx + 9 * u, boca_y + 3 * u], fill=TINTA, width=lw)
    return im


def atlas(px=512):
    """Atlas COLS x FILAS de calcomanías; índice = posición en NOMBRES."""
    from PIL import Image
    a = Image.new("RGBA", (COLS * px, FILAS * px), (0, 0, 0, 0))
    for i, n in enumerate(NOMBRES):
        a.alpha_composite(dibujar(n, px), ((i % COLS) * px, (i // COLS) * px))
    return a


def celda_uv(nombre):
    """(u0, v0, u1, v1) de la celda en UV de Blender (v hacia arriba)."""
    i = NOMBRES.index(nombre)
    c, r = i % COLS, i // COLS
    return (c / COLS, 1 - (r + 1) / FILAS, (c + 1) / COLS, 1 - r / FILAS)
