"""Del plan de calco (o del plan del agente) a la especificación por plano que lee blender/escena_largo.py (W20).

Python puro. Escribe en cada plano de shots.json:
  spec = {set, luz, actores[{who,pos,rot,mov,cara}], extra[...]}  y  camara_claves = 2 claves lineales.
Los engranchos de otros paquetes: W04 (cara de foto: `cara` y `cambios_cara`), W10 (biblioteca de 200 movimientos:
`recursos/movimientos/indice.json`; si no existe se usan los 12 ciclos propios).
"""
import sys as _sys, pathlib as _pl; _sys.path.insert(0, str(_pl.Path(__file__).resolve().parent))  # hermanos importables aunque corra con python -I
import json
import random
import re
import unicodedata
from pathlib import Path

try:
    import lowpoly_largo as L
except ImportError:  # importado como paquete
    from . import lowpoly_largo as L

ROOT = Path(__file__).resolve().parents[1]

# Reparto fijo (§2.9) -> rol del kit. W04 sustituye el cuerpo por el pack «Characters PSX» del alumno.
REPARTO = {"prota": "protagonista", "protagonista": "protagonista", "amigo": "amigo", "medico": "medico",
           "doctor": "medico", "nino": "nino", "niño": "nino", "mayor": "anciano", "anciano": "anciano",
           "piloto1": "amigo", "piloto2": "amigo", "familia": "mujer", "mujer": "mujer"}

# palabra de la acción -> ciclo propio. Orden = prioridad.
MOVIMIENTOS = [
    (("tropie", "trastab"), "tropezar"), (("cae", "caer", "caída", "cayendo", "tumbad", "aterriz", "estrell"), "caer"),
    (("salta", "salto", "saltito", "despega", "brinc", "rebota"), "saltar"), (("agach", "arrodill"), "saltar"),
    (("grita", "dolor", "se queja", "duele", "mano a la cabeza", "encorv", "collar"), "dolor"),
    (("susto", "asust", "miedo", "manos a la cabeza", "boca abierta"), "manos_cabeza"),
    (("sonríe", "celebr", "aplaud", "saluda", "feliz", "contento"), "celebrar"),
    (("sube", "corre", "camina", "pasea", "avanza", "baja", "huye", "entra"), "caminar"),
    (("señala", "senala", "apunta"), "senalar"), (("sienta", "sentad"), "sentarse"),
    (("empuja",), "empujar"), (("carga", "levanta", "sostiene", "aguanta"), "cargar"),
]


def _norm(t):
    return unicodedata.normalize("NFKD", str(t).lower()).encode("ascii", "ignore").decode()


def elegir_movimiento(accion, biblioteca=None):
    """Mejor movimiento por significado. `biblioteca` = lista de fichas de W10 [{nombre, descripcion, etiquetas}]."""
    a = _norm(accion)
    if biblioteca:
        palabras = set(re.findall(r"[a-z]{4,}", a))
        mejor = max(biblioteca, key=lambda f: len(palabras & set(re.findall(
            r"[a-z]{4,}", _norm(" ".join([f.get("descripcion", ""), " ".join(f.get("etiquetas", []))]))))), default=None)
        if mejor and palabras & set(re.findall(r"[a-z]{4,}", _norm(" ".join(
                [mejor.get("descripcion", ""), " ".join(mejor.get("etiquetas", []))])))):
            return mejor["nombre"]
    for claves, ciclo in MOVIMIENTOS:
        if any(_norm(c) in a for c in claves):
            return ciclo
    return "idle"


def cargar_biblioteca(root=ROOT):
    p = Path(root) / "recursos" / "movimientos" / "indice.json"
    if p.is_file():
        d = json.loads(p.read_text(encoding="utf-8"))
        return d.get("clips", d) if isinstance(d, dict) else d
    return None


def _cara(texto):
    t = _norm(texto)
    for k, e in (("susto", "susto"), ("dolor", "dolor"), ("llanto", "llanto"), ("sonrisa", "sonrisa"),
                 ("esfuerzo", "dolor"), ("neutra", "neutra")):
        if k in t:
            return e
    return "neutra"


# Cámara base (pos, mira, focal) relativa al sujeto, mirando hacia +Y. Cifras del kit PSX.
BASES = {"medium": ((0, -3.1, 1.25), (0, 0, 1.15), 35), "feet": ((0, -1.7, .16), (0, 0, .16), 35),
         "extreme_close": ((0, -.62, 1.63), (0, 0, 1.63), 60), "top": ((0, -.001, 5.0), (0, 0, .6), 35),
         "wide": ((3, -6, 3.1), (0, .6, 1.1), 35)}
TIPO_CAM = {"general": "wide", "inserto": "medium", "medio": "medium", "primer_plano": "extreme_close",
            "detalle": "extreme_close", "cenital": "top"}


def base_camara(tipo, angulo, altura=1.0):
    cam = TIPO_CAM.get(tipo, "medium")
    if angulo == "contrapicado":
        cam = "feet" if tipo in ("inserto", "detalle") else cam
    if angulo == "cenital" or angulo == "picado":
        cam = "top" if angulo == "cenital" else cam
    pos, mira, focal = BASES[cam]
    k = altura
    base = (tuple(v * k if i == 2 else v for i, v in enumerate(pos)), tuple(v * k if i == 2 else v for i, v in enumerate(mira)), focal)
    if angulo == "contrapicado" and cam != "feet":
        base = ((base[0][0], base[0][1], .35), base[1], base[2])
    if angulo == "picado" and cam != "top":
        base = ((base[0][0], base[0][1], base[0][2] + 1.8), base[1], base[2])
    return cam, base


LUGAR_LUZ = {"agua_azul": "micro", "agua_verde": "micro", "resilina": "micro", "sotano": "oscuro"}
MOVIL_CAL = {"dolly", "travelling", "paneo", "mano"}


def enriquecer(shots, plan, semilla=7, fijos_pct=None):
    """Añade spec y camara_claves a cada plano. plan = {'planos': [...]} del plan_calco (o equivalente del agente)."""
    planos = plan["planos"] if isinstance(plan, dict) else plan
    rng = random.Random(semilla)
    por_n = {int(p.get("n", i + 1)): p for i, p in enumerate(planos)}
    biblioteca = cargar_biblioteca()
    fijos = L.asignar_fijos(len(shots), semilla, fijos_pct) if fijos_pct is not None else None
    for i, sh in enumerate(shots):
        p = por_n.get(int(sh["id"]), {})
        dur = float(sh["end_s"]) - float(sh["start_s"])
        tipo, ang = p.get("tipo", sh.get("tipo", "medio")), p.get("angulo", sh.get("angulo", "normal"))
        cam, base = base_camara(tipo, ang)
        if fijos is not None:
            fija = i in fijos
        else:
            fija = (p.get("camara") or sh.get("camara") or "fija") not in MOVIL_CAL
        sh["camara_claves"] = L.claves_camara(base, dur, fija, rng)
        sh["cam_type"] = cam
        lugar = p.get("lugar") or sh.get("set") or "sala"
        ids = p.get("personajes") or []
        actores = []
        for k, who in enumerate(ids):
            n = max(1, len(ids))
            actores.append({"who": who, "rol": REPARTO.get(who, "amigo"), "pos": [round(-1.0 + 2.0 * k / max(1, n - 1), 2) if n > 1 else 0.0, 0.0],
                            "rot": 0, "mov": elegir_movimiento(p.get("accion", ""), biblioteca),
                            "cara": _cara(p.get("cara", "neutra"))})
        sh["spec"] = {"set": lugar, "luz": LUGAR_LUZ.get(lugar, "sala"), "actores": actores,
                      "accion": p.get("accion", ""), "texto": p.get("texto", ""), "flash": _flash(p),
                      "objeto": objeto_de(p), "x_roja": "x roja" in _norm(p.get("ve", ""))}
        sh["set"] = lugar
        sh["start_frame"] = round(float(sh["start_s"]) * L.FPS) + 1     # convención de doc_common
        sh["end_frame"] = round(float(sh["end_s"]) * L.FPS)
        sh["luz"] = sh["spec"]["luz"]
        if lugar.startswith("agua") or lugar == "resilina":
            sh["grade"] = False       # el fondo de agua no lleva grade
    return shots


def objeto_de(p):
    """Objeto de dato/animal que pide el plano (por su texto): pulga, báscula, cronómetro, velocímetro, rayos X."""
    t = _norm(p.get("ve", "") + " " + p.get("accion", ""))
    if "pulga" in (p.get("personajes") or []):
        return "pulga"
    for clave, obj in (("bascula", "bascula"), ("cronometro", "cronometro"), ("velocimetro", "reloj"),
                       ("rayos x", "rayos_x")):
        if clave in t:
            return obj
    return ""


def _flash(p):
    t = _norm(p.get("accion", "") + " " + p.get("ve", ""))
    if "explo" in t or "rayo" in t or "despega" in t:
        return "blanco"
    if "negro" in t:
        return "negro"
    return ""


PLANTILLA_ESCENAS = '''"""Generado por pipeline/lowpoly_spec.py: construye cada plano desde shots.json (spec). No editar a mano."""
import escena_largo


def _hacer(n):
    return lambda kit, shot: escena_largo.construir(kit, shot)


PLANOS = {n: _hacer(n) for n in range(1, %d)}
'''


def escribir_escenas(directorio, n_planos):
    Path(directorio, "escenas.py").write_text(PLANTILLA_ESCENAS % (n_planos + 1), encoding="utf-8")


def alinear_planos(shots, plan, words, duracion=None):
    """Mueve los cortes del calco a los inicios de palabra de NUESTRA voz: cada plano empieza en la primera palabra de su `voz`.

    Conserva el orden y el reparto de palabras del original, así que el ritmo se mantiene aunque la voz dure distinto.
    Devuelve shots con start_s/end_s nuevos, start_word/end_word y la lista de desvíos en segundos.
    """
    planos = plan["planos"] if isinstance(plan, dict) else plan
    por_n = {int(p.get("n", i + 1)): p for i, p in enumerate(planos)}
    fin = float(duracion if duracion is not None else words[-1]["end"] + 0.35)
    idx, desvios = 0, []
    for s in shots:
        n = len((por_n.get(int(s["id"]), {}).get("voz") or "").split())
        s["start_word"], s["end_word"] = idx, idx + n - 1 if n else None
        nuevo = 0.0 if idx == 0 else float(words[min(idx, len(words) - 1)]["start"])
        desvios.append(round(nuevo - float(s["start_s"]), 3))
        s["start_s"] = round(nuevo, 3)
        idx += n
    for a, b in zip(shots, shots[1:]):
        a["end_s"] = b["start_s"]
    shots[-1]["end_s"] = round(fin, 3)
    return shots, desvios
