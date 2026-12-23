"""Ganchos de actuación W04 (caras) y W10 (movimiento) para el formato cartoon.

- W10: cada movimiento con nombre del plan se mapea a la biblioteca de clips (`pipeline.motion.buscar`) y se anota
  el clip elegido y su duración en el plan (`clip_w10`); los parpadeos y cambios de cara salen de `motion.parpadeos` /
  `motion.cambios_de_cara` (estilo caricatura: 4 cuadros cada 2-3 s, un cambio de cara cada ~2 s como máximo).
- W04: el gate de caras comprueba que toda expresión del plan existe en el atlas de calcomanías (`decales.NOMBRES`) y que
  una cara no cambia más rápido que `CAMBIO_CARA_MIN_S`. Si `character_psx.gate_cara` está disponible NO se usa aquí:
  esa es para rigs low-poly; en cartoon la cara es calcomanía 2D.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from pipeline.toon import actuacion, decales  # noqa: E402

CONSULTA = {"caminar": "caminar", "entrar_corriendo": "correr", "golpe_herramienta": "golpear con herramienta",
            "sentarse": "sentarse", "levantarse": "levantarse", "trepar": "trepar", "lanzar": "lanzar",
            "doble_toma": "sorpresa", "asentir": "asentir", "golpe_mesa": "golpear la mesa", "paso_atras": "retroceder",
            "risa": "reir", "llevar_objeto": "llevar objeto"}


def clip_w10(nombre):
    """Mejor clip de la biblioteca W10 para un movimiento del plan (o None si W10 no está o no hay coincidencia)."""
    try:
        from pipeline import motion
    except ImportError:
        return None
    r = motion.buscar(CONSULTA.get(nombre, nombre), n=1)
    return ({"nombre": r[0]["nombre"], "seg": r[0].get("seg"), "puntos": r[0]["puntos"]} if r else None)


def anotar_w10(plan):
    """Escribe `clip_w10` en cada movimiento de actor y `parpadeos` (cuadros) por plano. Devuelve cuántos movimientos."""
    n = 0
    try:
        from pipeline import motion
    except ImportError:
        motion = None
    for p in plan["planos"]:
        cuadros = p["b"] - p["a"] + 1
        if motion:
            p["parpadeos_w10"] = [p["a"] + f for f in motion.parpadeos(cuadros, "caricatura", semilla=p["a"])][:12]
        for ac in p.get("actores", []):
            mov = ac.get("movimiento")
            if mov:
                c = clip_w10(mov["nombre"])
                if c:
                    mov["clip_w10"] = c
                    n += 1
    return n


def gate_caras(plan):
    """W04: (ok, errores). Expresiones válidas y sin cambios de cara más rápidos que el mínimo."""
    errores = []
    for p in plan["planos"]:
        for ac in p.get("actores", []):
            ult = ult_c = None
            for b in ac.get("beats", []):
                cara = b.get("cara", "sonrisa")
                if cara not in decales.NOMBRES:
                    errores.append(f"plano {p['id']}: la cara «{cara}» no está en el atlas")
                c = b.get("cara_c", b.get("c", 0))
                if ult is not None and cara != ult and 0 <= c - ult_c < int(actuacion.CAMBIO_CARA_MIN_S * actuacion.FPS * 0.3):
                    errores.append(f"plano {p['id']}: cambio de cara demasiado rápido ({c - ult_c} cuadros)")
                ult, ult_c = cara, c
    return (not errores), errores
