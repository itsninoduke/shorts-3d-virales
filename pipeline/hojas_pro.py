#!/usr/bin/env python3
"""Hojas para revisar el MOVIMIENTO y los CORTES del cartoon pro antes de pagar la película.

  python3 pipeline/hojas_pro.py <carpeta de cuadros> <salida> [--planos 07,08] [--seguidos 07:14-25]

La carpeta trae <plano>/<cuadro global>.png: `clay/pro` del borrador o `frames` del render. Deja en la salida:

  mov_07.jpg         el plano entero en miniaturas, un cuadro de cada dos, con su número (1 = el primero del plano)
  corte_07_08.jpg    seis cuadros antes del corte, el último, el primero del siguiente y el sexto
  fogonazos.json     sospechas: zonas que cambian un solo cuadro y vuelven. Míralas; un golpe de cámara también sale
  seguidos_07.jpg    con --seguidos: esos cuadros uno a uno y más grandes, para confirmar un salto

Una foto por plano no enseña nada de esto: un salto de pose, un objeto que atraviesa un cuerpo o veinte cuadros en
que nadie hace nada solo se ven con los cuadros en fila.
"""
import argparse
import json
import re
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

FUENTES = Path(__file__).resolve().parents[1] / "recursos" / "fonts"
COLUMNAS, CELDA = 9, 204


def cuadros(carpeta):
    """{plano: [(número local, ruta)]} en orden. El número sale del nombre, así que un borrador con huecos también vale."""
    carpeta = Path(carpeta)
    try:
        inicio = {k: v["g0"] for k, v in json.loads((carpeta / "planos.json").read_text(encoding="utf-8")).items()}
    except (OSError, ValueError, KeyError, TypeError):
        inicio = {}
    out = {}
    for d in carpeta.iterdir():
        fs = sorted((int(f.stem), f) for f in d.glob("*.png") if f.stem.isdigit()) if d.is_dir() else []
        if fs:
            g0 = inicio.get(d.name, fs[0][0])
            out[d.name] = [(g - g0 + 1, f) for g, f in fs]
    return dict(sorted(out.items(), key=lambda x: (inicio.get(x[0], x[1][0][0]), x[0])))


def _fuente(px):
    for f in sorted(FUENTES.glob("*.ttf")) if FUENTES.is_dir() else []:
        try:
            return ImageFont.truetype(str(f), px)
        except OSError:
            continue
    return ImageFont.load_default()


def _celda(ruta, ancho, texto, fuente):
    im = Image.open(ruta).convert("RGB")
    im = im.resize((ancho, max(1, round(im.height * ancho / im.width))), Image.LANCZOS)
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, d.textlength(texto, font=fuente) + 8, 22), fill=(0, 0, 0))
    d.text((4, 2), texto, fill=(255, 235, 60), font=fuente)
    return im


def _rejilla(celdas, columnas):
    """Une las celdas por filas con un filete gris de 3 px; la última fila se completa en gris."""
    alto, columnas = max(c.height for c in celdas), min(columnas, len(celdas))
    m = [np.pad(np.asarray(c), ((0, alto - c.height + 3), (0, 3), (0, 0)), constant_values=40) for c in celdas]
    m += [np.full_like(m[0], 40)] * (-len(m) % columnas)
    return Image.fromarray(np.vstack([np.hstack(m[k:k + columnas]) for k in range(0, len(m), columnas)]))


def fogonazos(plano, fs):
    """Zonas grandes que cambian un solo cuadro y vuelven a lo de antes: un objeto que parpadea, un borrón, un destello."""
    if len(fs) < 3 or any(b[0] - a[0] != 1 for a, b in zip(fs, fs[1:])):
        return []                                               # con huecos entre cuadros no se puede saber
    a = np.stack([np.asarray(Image.open(f).convert("RGB").resize((180, 300)), np.float32) for _, f in fs])
    b = a.reshape(len(a), 10, 30, 6, 30, 3).mean((2, 4))
    out = []
    for i in range(1, len(b) - 1):
        va, viene, neto = (np.abs(x).max(-1) for x in (b[i] - b[i - 1], b[i + 1] - b[i], b[i + 1] - b[i - 1]))
        m = np.minimum(va, viene)
        q = (m > 14) & (neto < .5 * m)
        if q.any():
            ys, xs = np.nonzero(q)
            out.append({"plano": plano, "cuadro": fs[i][0], "fuerza": round(float(m[q].max()), 1), "zonas": int(q.sum()),
                        "altura_%": [int(ys.min() * 10), int(ys.max() * 10 + 10)], "ancho_%": [round(xs.min() * 100 / 6), round((xs.max() + 1) * 100 / 6)]})
    return out


def hojas(carpeta, salida, planos=None):
    """Escribe las hojas y devuelve la lista de fogonazos. Con `planos` rehace solo esos y sus cortes."""
    todo, salida = cuadros(carpeta), Path(salida)
    if not todo:
        raise ValueError(f"No hay cuadros en {carpeta}")
    salida.mkdir(parents=True, exist_ok=True)
    quiero = set(planos or todo)
    chica, viejos = _fuente(15), []
    if planos and (salida / "fogonazos.json").is_file():
        viejos = [x for x in json.loads((salida / "fogonazos.json").read_text(encoding="utf-8")) if x["plano"] not in quiero]
    sospechas = []
    for p, fs in todo.items():
        if p not in quiero:
            continue
        seguidos = len(fs) < 2 or fs[1][0] - fs[0][0] == 1
        elegidos = [x for i, x in enumerate(fs) if not seguidos or i % 2 == 0 or i == len(fs) - 1]
        _rejilla([_celda(f, CELDA, str(n), chica) for n, f in elegidos], COLUMNAS).save(salida / f"mov_{p}.jpg", quality=86)
        sospechas += fogonazos(p, fs)
    for b, fb in todo.items():
        # el plano de antes es el último que ya terminó: las tiras de una pantalla partida empiezan a la vez y no se cortan entre sí
        antes = [p for p, fs in todo.items() if int(fs[-1][1].stem) < int(fb[0][1].stem)]
        if not antes or not {antes[-1], b} & quiero:
            continue
        if int(fb[0][1].stem) - int(todo[antes[-1]][-1][1].stem) > 3:
            continue                                            # faltan planos en medio: eso no es un corte de la película
        a, fa = antes[-1], todo[antes[-1]]
        sexto = lambda fs, desde: min(fs, key=lambda x: abs(x[0] - desde))
        filas = [(sexto(fa, fa[-1][0] - 5), f"{a} · -6"), (fa[-1], f"{a} · último"), (fb[0], f"{b} · primero"), (sexto(fb, 6), f"{b} · 6")]
        _rejilla([_celda(x[1], 440, t, chica) for x, t in filas], 4).save(salida / f"corte_{a}_{b}.jpg", quality=88)
    sospechas = sorted(viejos + sospechas, key=lambda x: -x["fuerza"] * x["zonas"])
    (salida / "fogonazos.json").write_text(json.dumps(sospechas, ensure_ascii=False, indent=1), encoding="utf-8")
    return sospechas


def seguidos(carpeta, salida, plano, desde, hasta):
    """Los cuadros `desde`-`hasta` del plano, uno a uno y a buen tamaño."""
    fs = [(n, f) for n, f in cuadros(carpeta).get(plano, []) if desde <= n <= hasta]
    if not fs:
        raise ValueError(f"El plano {plano} no tiene cuadros entre {desde} y {hasta}")
    Path(salida).mkdir(parents=True, exist_ok=True)
    ruta = Path(salida) / f"seguidos_{plano}.jpg"
    _rejilla([_celda(f, 330, str(n), _fuente(17)) for n, f in fs], 6).save(ruta, quality=88)
    return ruta


def main(argv=None):
    ap = argparse.ArgumentParser(description="Hojas de movimiento y de cortes del cartoon pro")
    ap.add_argument("carpeta", type=Path)
    ap.add_argument("salida", type=Path)
    ap.add_argument("--planos", help="solo estos planos y sus cortes, por ejemplo 07,08")
    ap.add_argument("--seguidos", help="plano:desde-hasta, por ejemplo 07:14-25: esos cuadros uno a uno")
    a = ap.parse_args(argv)
    try:
        if a.seguidos:
            m = re.fullmatch(r"(\w+):(\d+)-(\d+)", a.seguidos)
            if not m:
                raise ValueError("--seguidos se escribe plano:desde-hasta, por ejemplo 07:14-25")
            print(seguidos(a.carpeta, a.salida, m[1], int(m[2]), int(m[3])))
            return 0
        s = hojas(a.carpeta, a.salida, [x.strip() for x in a.planos.split(",") if x.strip()] if a.planos else None)
    except (OSError, ValueError) as exc:
        print(f"FALLA: {exc}")
        return 1
    print(f"Hojas en {a.salida}: abre cada mov_ y cada corte_. {len(s)} sospechas de fogonazo en fogonazos.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
