"""Actuación (diferencia 7): poses con anticipación y sobrepaso, 13 movimientos con nombre, giro ¾, parpadeo,
respiración y labios por fonema. Todo en cuadros a 30 fps. Punto de enganche: W10 (movimiento) puede sustituir
`ventanas()` por su biblioteca; los nombres de campo del plan no cambian.
"""
import random

FPS = 30
SUAVIZADO = (8, 10)      # cuadros que TERMINAN en el cuadro del beat
ANTICIPACION = (2, 3)    # al revés
GESTO = 6
SOBREPASO = 1.10
ASENTADO = 12
ADELANTO_BEAT = (2, 4)   # el beat cae 2-4 cuadros antes de la palabra
CARA_ANTES = 2
GIRO_CUADROS = 5
GIRO_CUERPO = 0.35
GIRO_MIN_TAMANO = 0.14
PARPADEO = (2.0, 3.0)    # s entre parpadeos
PARPADEO_FORMA = ("medio", "cerrado", "cerrado", "medio")  # 4 cuadros
SIN_PARPADEO = {"susto", "sorpresa_grande"}
CAMBIO_CARA_MIN_S = 2.0
VEL_CAMINAR = 1.25
VEL_CORRER = 3.2
PINTA_CORRIENDO = 2.2

# movimiento: cuadros relativos al cuadro del beat (c0). Cada uno: anticipación, clave, asentado
MOVIMIENTOS = {
    "lanzar": {"antic": -8, "suelta": 0, "extra": {"suelta_fuera_m": 0.30, "alto_m": 1.45}, "post": 3, "asienta": 12},
    "golpe_herramienta": {"antic": -12, "antic2": -6, "impacto": 0, "post": 2, "asienta": 14},
    "golpe_mesa": {"antic": -9, "impacto": 0, "extra": {"manos_alto_m": 0.9, "hacia_lente_m": 0.3}, "post": 2, "asienta": 12},
    "trepar": {"antic": -6, "impacto": 0, "extra": {"sube_m": 0.4}, "post": 3, "asienta": 10},
    "risa": {"antic": -4, "impacto": 0, "extra": {"cabeza_atras": "h a +20"}, "post": 30, "asienta": 30},
    "bandeja": {"antic": -6, "impacto": 0, "post": 3, "asienta": 10},
    "paso_atras": {"antic": -4, "impacto": 0, "extra": {"m": 0.35}, "post": 3, "asienta": 8},
    "entrar_corriendo": {"antic": -20, "impacto": 0, "extra": {"desde_m": 2.5, "derrape": True}, "post": 6, "asienta": 12},
    "sentarse": {"antic": -8, "impacto": 0, "extra": {"asiento_m": 0.4}, "post": 3, "asienta": 12},
    "levantarse": {"antic": -8, "impacto": 0, "post": 3, "asienta": 10},
    "asentir": {"antic": -2, "impacto": 0, "extra": {"caidas": 2, "pct_cabeza": 14}, "post": 6, "asienta": 8},
    "doble_toma": {"antic": -16, "vuelve": -10, "encoge": -2, "impacto": 0, "post": 6, "asienta": 12,
                   "extra": {"sombrero_al_aire": True}},
    "llevar_objeto": {"antic": -6, "impacto": 0, "post": 3, "asienta": 10},
}
assert len(MOVIMIENTOS) == 13
VISEMAS = {"o": "redonda", "u": "redonda", "a": "abierta_dientes", "e": "ancha_plana", "i": "ancha_plana",
           "m": "cerrada", "b": "cerrada", "p": "cerrada", "f": "dientes", "v": "dientes"}


def ventanas(nombre, c_beat):
    """Cuadros absolutos de un movimiento con nombre: anticipación -> clave en el cuadro del beat -> asentado."""
    m = MOVIMIENTOS[nombre]
    claves = [{"c": c_beat + m["antic"], "fase": "anticipacion"}]
    for k in ("antic2", "vuelve", "encoge"):
        if k in m:
            claves.append({"c": c_beat + m[k], "fase": k})
    claves.append({"c": c_beat, "fase": "clave"})
    claves.append({"c": c_beat + m["post"], "fase": "sobrepaso", "escala": SOBREPASO})
    claves.append({"c": c_beat + m["asienta"], "fase": "asentado"})
    claves.sort(key=lambda x: x["c"])
    return {"nombre": nombre, "claves": claves, "extra": m.get("extra", {})}


def cambio_pose(c_beat, golpe_seco=False, duracion=None):
    """Suavizado de pose que termina en el cuadro del beat; un beat 1 cuadro después del anterior = golpe seco."""
    if golpe_seco:
        return {"c0": c_beat, "c1": c_beat, "tipo": "seco"}
    d = duracion or SUAVIZADO[1]
    d = max(SUAVIZADO[0], min(SUAVIZADO[1], d))
    return {"c0": c_beat - d, "c1": c_beat, "tipo": "suave"}


def cuadro_beat(c_palabra, rng=None):
    """El beat cae 2-4 cuadros antes de la palabra (la cara nueva, 2 cuadros antes del beat)."""
    adel = ADELANTO_BEAT[0] + ((rng or random.Random(7)).randrange(ADELANTO_BEAT[1] - ADELANTO_BEAT[0] + 1))
    cb = max(1, c_palabra - adel)
    return {"beat": cb, "cara": max(1, cb - CARA_ANTES)}


def parpadeos(cuadros, semilla=7, expresion="neutral"):
    """Parpadeo automático cada 2-3 s de 4 cuadros (medio, cerrado, cerrado, medio)."""
    if expresion in SIN_PARPADEO:
        return []
    rng = random.Random(semilla)
    out, c = [], int(rng.uniform(*PARPADEO) * FPS)
    while c + 4 <= cuadros:
        out.append({"c": c, "formas": list(PARPADEO_FORMA)})
        c += int(rng.uniform(*PARPADEO) * FPS) + 4
    return out


def respiracion(cuadros):
    """Respiración «en dos» (cada 2 cuadros) y balanceo lento; nadie queda congelado."""
    return {"en_dos": True, "ciclo_s": 3.2, "amplitud_pct": 1.2, "balanceo_grados": 1.5, "cuadros": cuadros}


def giro_cabeza(c_beat, valor, tamano=0.2, sigue=None):
    """Giro ¾ en 5 cuadros que terminan en el beat; el cuerpo gira un 35 %. valor en -1,8..1,8 (1 = 34°)."""
    if not -1.8 <= valor <= 1.8:
        raise ValueError("giro fuera de -1,8..1,8")
    return {"c0": c_beat - GIRO_CUADROS, "c1": c_beat, "valor": valor, "cuerpo": GIRO_CUERPO, "sigue": sigue,
            "legible": tamano >= GIRO_MIN_TAMANO, "grados": round(34 * valor, 1)}


def cambios_cara_validos(caras):
    """caras: [(cuadro, nombre)] -> lista de errores si hay más de un cambio cada ~2 s."""
    errs = []
    for (c0, _), (c1, n) in zip(caras, caras[1:]):
        if (c1 - c0) / FPS < CAMBIO_CARA_MIN_S:
            errs.append(f"cuadro {c1}: cara «{n}» a {(c1 - c0) / FPS:.2f} s de la anterior (mín. ~2 s)")
    return errs


def fonema(texto):
    """Dibujo de boca elegido por el SONIDO de la letra dominante (primera vocal o labial)."""
    for c in texto.lower():
        if c in VISEMAS:
            return VISEMAS[c]
    return "ancha_plana"


def labios(palabras_citadas, pausa_cierra=0.22):
    """Labios SOLO en las palabras citadas del propio personaje (nunca con el narrador).
    palabras_citadas: [{w, s, e, f0, f1}]. Boca nueva en dos, 1 cuadro antes del sonido; cierra en pausas > 0,22 s."""
    out, prev_e = [], None
    for w in palabras_citadas:
        if prev_e is not None and w["s"] - prev_e > pausa_cierra:
            out.append({"c": int(prev_e * FPS) + 1, "boca": "cerrada"})
        silabas = max(1, sum(ch in "aeiouáéíóú" for ch in w["w"].lower()))
        paso = max(2, int((w["f1"] - w["f0"]) / silabas) // 2 * 2)
        c = w["f0"] - 1
        for ch in [x for x in w["w"].lower() if x in VISEMAS or x in "áéíóú"] or ["e"]:
            out.append({"c": c, "boca": fonema(ch.translate(str.maketrans("áéíóú", "aeiou")))})
            c += paso
            if c > w["f1"]:
                break
        prev_e = w["e"]
    return out


def aire_citado(s0, s1):
    """Una frase citada de un personaje lleva 0,3 s de aire a cada lado."""
    return (max(0.0, s0 - 0.3), s1 + 0.3)


def velocidad_a_estilo(v):
    return "corriendo" if v > PINTA_CORRIENDO else "caminando"


def validar_limites(actores_por_plano):
    """Límites del muñeco: máx. 3 personas por plano; dos movimientos con nombre no se solapan en un actor."""
    errs = []
    for pid, actores in actores_por_plano.items():
        if len(actores) > 3:
            errs.append(f"{pid}: {len(actores)} personas (máx. 3)")
        for a in actores:
            vent = sorted((w for m in a.get("movimientos", []) for w in [(m["claves"][0]["c"], m["claves"][-1]["c"])]))
            for (a0, a1), (b0, b1) in zip(vent, vent[1:]):
                if b0 < a1:
                    errs.append(f"{pid}/{a.get('id')}: dos movimientos con nombre se solapan")
    return errs
