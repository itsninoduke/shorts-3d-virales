"""Rutas del motor cartoon pro: primero la variable de entorno, luego la caché de la caja GPU y al final `recursos/` del skill.

Las fuentes viajan dentro del skill, así que no tienen caché."""
import os
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[1]


def _primera(*rutas):
    for ruta in rutas:
        if ruta and Path(ruta).is_dir():
            return Path(ruta)
    return Path(rutas[-1])


LIB = _primera(os.environ.get("CARTOON_PRO_LIB"), "/workspace/cache/cartoon-pro", RAIZ / "recursos/cartoon-pro")
IMG = LIB / "img"
CC0 = _primera(os.environ.get("CARTOON_CC0"), "/workspace/cache/cartoon-cc0-pro", RAIZ / "recursos/cartoon-cc0")
FUENTES = _primera(os.environ.get("CARTOON_FUENTES"), RAIZ / "recursos/fonts")


def img(nombre):
    """La biblioteca de descarga lleva los cielos en JPG; la de trabajo, en PNG."""
    p = IMG / nombre
    return str(p if p.is_file() or not p.with_suffix(".jpg").is_file() else p.with_suffix(".jpg"))


def fuente(nombre):
    return str(FUENTES / nombre)
