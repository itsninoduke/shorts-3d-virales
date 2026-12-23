"""Coloca cada subtítulo donde no tape un cartel con texto (rectángulos de carteles.json, ver blender/carteles.py).

Si el sitio normal choca, prueba más abajo y más arriba, del más cercano al más lejano. Si no cabe en ninguno,
se queda en su sitio y queda anotado en subs_pos.json: finish_gate avisa.
"""
import json
from pathlib import Path

# Bases del subtítulo (fracción del alto) a probar después de la normal. Entre .14 y .86 para no caer bajo la
# interfaz de Shorts/Reels.
ALTERNATIVAS = (.80, .62, .86, .53, .44, .35, .26, .18, .14)
MARGEN = .008  # aire mínimo entre el subtítulo y el cartel (fracción del cuadro)


def cargar(ruta) -> dict:
    """carteles.json -> {cuadro: [rectángulos]}. Vacío si no existe."""
    try:
        planos = json.loads(Path(ruta).read_text(encoding="utf-8"))["planos"]
    except (OSError, ValueError, KeyError):
        return {}
    return {int(c): r for plano in planos.values() for c, r in plano.items()}


def _chocan(a, b):
    return a[0] < b[2] + MARGEN and b[0] < a[2] + MARGEN and a[1] < b[3] + MARGEN and b[1] < a[3] + MARGEN


def rects_entre(carteles, primero, ultimo):
    """Rectángulos de los carteles visibles entre dos cuadros (carteles.json trae 1 de cada 2)."""
    return [r for c in range(primero, ultimo + 1) for r in carteles.get(c, ())]


def elegir_dy(caja, rects, base):
    """`caja` = rectángulo del subtítulo en su sitio normal (fracciones), `base` = su línea base normal.
    Devuelve (dy en fracción del alto, cabe)."""
    for y in (base,) + ALTERNATIVAS:
        dy = y - base
        movida = (caja[0], caja[1] + dy, caja[2], caja[3] + dy)
        if not any(_chocan(movida, r) for r in rects):
            return dy, True
    return 0.0, False
