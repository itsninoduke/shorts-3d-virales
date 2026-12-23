"""Lugares (diferencia 3): un lugar nuevo por historia, 3+ rincones, 2+ luces, hierba densa, vista previa de 4 cámaras."""
import itertools
import json
import math
from pathlib import Path

from . import luz as luzmod

BANDA_DEFECTO = (35, 215)
S_POR_CUADRO = (1.2, 3.0)
RINCON_MIN_M = 2.5
HIERBA_M2 = {"cesped": (20, 30), "junto_lente": 40}
CAPAS = ("delante", "medio", "fondo")
PALETA = (3, 6)
VISTA_PREVIA_CAMARAS = 4
VISTA_PREVIA_S = 20
RONDAS_POR_LUZ = 3
LUGARES_POR_MIN = (2, 4)  # piso, meta
LOOK_SOMBRA = "#8a80a8"
LOOK_RUIDO = {"escala": 1.4, "detalle": 3}
TINTA_MUNDO_M = 0.011  # solo si se pide «mundo entintado»
STOCK = {"carretera", "pueblo", "taller", "interior_coche", "stock", "set_fijo"}
PRESENTACION = {"giro": -38, "inclinacion": 22, "tamano": 0.03}


def lugar_minimo(nombre, sobre="exterior"):
    return {"nombre": nombre, "descripcion": "", "sobre": sobre, "tipo": "exterior" if sobre == "exterior" else "interior",
            "luces": [], "escenario": {"x": [-4, 4], "y": [-4, 4]}, "alias": [], "banda": list(BANDA_DEFECTO),
            "s_por_cuadro": 2.0, "tiempo": {}, "look": {}, "presentacion": dict(PRESENTACION), "puntos": {},
            "paleta": [], "protagonista": "", "rincones": [], "capas": {}, "hierba": None}


def validar(lugar, construir_py=None, look_jpg=None):
    """Lista de errores del lugar: lo que el gate de plan comprueba antes de aceptarlo."""
    e = []
    n = lugar.get("nombre", "?")
    if n.lower() in STOCK:
        e.append(f"«{n}» es un set de stock: cada historia construye su lugar")
    if not PALETA[0] <= len(lugar.get("paleta", [])) <= PALETA[1]:
        e.append(f"{n}: paleta de {len(lugar.get('paleta', []))} colores (3-6)")
    if not lugar.get("protagonista"):
        e.append(f"{n}: falta el objeto protagonista")
    rin = lugar.get("rincones", [])
    if len(rin) < 3:
        e.append(f"{n}: {len(rin)} rincones (mín. 3)")
    for a, b in itertools.combinations(rin, 2):
        if math.dist(a["pos"], b["pos"]) < RINCON_MIN_M:
            e.append(f"{n}: rincones «{a['nombre']}» y «{b['nombre']}» a menos de {RINCON_MIN_M} m")
    if len(lugar.get("luces", [])) < 2:
        e.append(f"{n}: necesita 2+ luces (día, atardecer, lámpara…)")
    for l in lugar.get("luces", []):
        if l not in luzmod.RECETAS and l not in luzmod.BANDAS:
            e.append(f"{n}: luz «{l}» no es una receta ni una banda")
    capas = lugar.get("capas", {})
    for c in CAPAS:
        if not capas.get(c):
            e.append(f"{n}: falta la capa de profundidad «{c}»")
    lo, hi = lugar.get("banda", BANDA_DEFECTO)
    if not 0 <= lo < hi <= 255:
        e.append(f"{n}: banda de brillo inválida")
    s = lugar.get("s_por_cuadro", 2.0)
    if not S_POR_CUADRO[0] <= s <= S_POR_CUADRO[1]:
        e.append(f"{n}: s_por_cuadro {s} fuera de {S_POR_CUADRO}")
    if lugar.get("sobre") == "exterior" and lugar.get("hierba"):
        h = lugar["hierba"]
        if h.get("m2", 0) < HIERBA_M2["cesped"][0]:
            e.append(f"{n}: hierba {h.get('m2')} briznas/m² (mín. {HIERBA_M2['cesped'][0]})")
        if h.get("tinta"):
            e.append(f"{n}: la hierba no lleva tinta")
    if construir_py and look_jpg:
        c, l = Path(construir_py), Path(look_jpg)
        if not l.exists():
            e.append(f"{n}: sin vista previa (look.jpg)")
        elif c.exists() and l.stat().st_mtime < c.stat().st_mtime:
            e.append(f"{n}: look.jpg más viejo que construir.py")
    return e


def camaras_vista_previa(lugar):
    """4 cámaras de la vista previa (~20 s): presentación, protagonista, dos rincones; ninguna dentro de un objeto."""
    pres = lugar.get("presentacion", PRESENTACION)
    rin = lugar.get("rincones", [])
    cams = [{"nombre": "presentacion", **pres}]
    cams.append({"nombre": "protagonista", "giro": 18, "inclinacion": 8, "tamano": 0.15, "objetivo": lugar.get("protagonista")})
    for r in rin[:2]:
        cams.append({"nombre": f"rincon_{r['nombre']}", "giro": -15, "inclinacion": 6, "tamano": 0.095, "objetivo": r["pos"]})
    return cams[:VISTA_PREVIA_CAMARAS]


def lugares_necesarios(duracion_s):
    """60 s = 2-4 lugares construidos; 30 s = 1-2."""
    return max(1, round(LUGARES_POR_MIN[0] * duracion_s / 60)), max(1, round(LUGARES_POR_MIN[1] * duracion_s / 60))


def niveles(medidas_p50):
    """niveles.json: paradas de corrección por luz a partir del p50 medido en la vista previa."""
    return {luz: luzmod.paradas(p50, luz) for luz, p50 in medidas_p50.items()}


def guardar(dir_lugar, lugar, niveles_json=None):
    d = Path(dir_lugar)
    d.mkdir(parents=True, exist_ok=True)
    (d / "lugar.json").write_text(json.dumps(lugar, ensure_ascii=False, indent=1), encoding="utf-8")
    if niveles_json is not None:
        (d / "niveles.json").write_text(json.dumps(niveles_json, indent=1), encoding="utf-8")
