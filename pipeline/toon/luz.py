"""20 recetas de luz con sus bandas de exposición (diferencia 4) y el nivel automático por plano."""
import math

# media del cuadro 0-255 (línea p50 del QA)
BANDAS = {"dia": (102, 139), "lampara": (89, 104), "atardecer": (57, 66), "noche": (58, 69), "neon": (42, 60)}
PARADA = 1.37  # +1 parada ≈ x1,37 en el p50 con gamma 2,2
TOPE_PARADAS_RERENDER = 0.15
RANGO = {"exposicion": (0.2, 0.35), "bloom": (0.2, 0.6), "umbral": (0.8, 1.15), "vineta": (0.22, 0.40),
         "figura": (0.5, 0.8)}


def _r(id_, nombre, banda, key, fill, rim, cielo, practica, expo, bloom, umbral, vineta, figura, aire=0.0, nota=""):
    return {"id": id_, "nombre": nombre, "banda": banda, "key": key, "fill": fill, "rim": rim, "cielo": cielo,
            "practica": practica, "exposicion": expo, "bloom": bloom, "umbral": umbral, "vineta": vineta,
            "figura": figura, "aire": aire, "nota": nota}


def _k(color, energia, azim, elev):  # fuente principal desde UN lado
    return {"color": color, "energia": energia, "azimut": azim, "elevacion": elev}


# fill = cuarto de la key con la temperatura contraria (la regla es fija, se calcula en `receta()`)
RECETAS = {r["id"]: r for r in [
    _r("charco_foco", "Charco de foco", "lampara", _k("#ffd9a0", 900, -35, 70), None, True, "#1b2030", True,
       .22, .5, .9, .40, .62, nota="dentro/noche: una práctica visible y el personaje en su charco"),
    _r("cuarto_calido", "Cuarto con práctica cálida", "lampara", _k("#ffc27a", 600, 30, 55), None, True, "#2a2438", True,
       .25, .45, .95, .36, .66),
    _r("contraluz_naranja", "Contraluz naranja por un marco oscuro", "atardecer", _k("#ff9a4a", 1400, 170, 12), None,
       True, "#b8573a", False, .30, .6, .85, .38, .60),
    _r("mediodia_postal", "Mediodía postal", "dia", _k("#fff4de", 4.2, -50, 58), None, False, "#2f86e0", False,
       .20, .2, 1.1, .22, .70, nota="afuera de día: ninguna fuente en cuadro, sol duro fuera de cuadro, cielo 40-45 %"),
    _r("mediodia_bruma", "Mediodía con bruma", "dia", _k("#fff0d0", 3.2, -45, 52), None, False, "#7fb2de", False,
       .22, .35, 1.0, .26, .70, aire=.015),
    _r("sombra_techo", "Sombra bajo techo", "dia", _k("#e8efff", 2.0, -20, 40), None, False, "#6a9ad0", False,
       .25, .25, 1.1, .30, .68),
    _r("contraluz_rayos", "Contraluz con rayos", "dia", _k("#fff1c8", 5.0, 160, 25), None, True, "#4a90d8", False,
       .28, .55, .9, .30, .66, aire=.02),
    _r("atardecer_dorado", "Atardecer dorado", "atardecer", _k("#ffb050", 3.0, -70, 14), None, False, "#e08a50", False,
       .32, .5, .9, .32, .62),
    _r("amanecer_contraluz", "Contraluz de amanecer", "atardecer", _k("#ffc890", 2.6, 175, 10), None, True, "#f0a070",
       False, .30, .55, .9, .34, .62, aire=.02),
    _r("interior_atardecer", "Interior al atardecer (ventana azul profunda)", "atardecer", _k("#ff9040", 1200, 60, 20),
       None, False, "#1a3a8a", True, .30, .5, .9, .36, .60),
    _r("noche_luna", "Noche de luna + un charco cálido", "noche", _k("#cdd9f3", 1.4, -60, 50), None, False, "#152a6d",
       True, .33, .6, .85, .36, .66, aire=.02,
       nota="cielo #152a6d-#171d4d, suelo #16273b-#1b2838, luna #cdd9f3 con bloom, niebla lavanda baja"),
    _r("noche_lluvia", "Noche lluviosa", "noche", _k("#a8b8e0", 1.0, -40, 45), None, False, "#171d4d", True,
       .35, .5, .85, .38, .66, aire=.03),
    _r("manana_lluvia", "Mañana nublada de lluvia", "dia", _k("#cfd8e6", 1.8, -30, 60), None, False, "#8a9ab0", False,
       .24, .25, 1.1, .28, .70, aire=.025),
    _r("neon", "Solo neón o pantalla", "neon", _k("#ff40c0", 300, 40, 25), None, True, "#0c0c24", True,
       .35, .6, .8, .40, .60),
    _r("fluorescente", "Fluorescente plano", "dia", _k("#e6f4ee", 900, 0, 88), None, True, "#d0d8d4", True,
       .20, .2, 1.15, .22, .72),
    _r("tormenta", "Tormenta / rabia", "noche", _k("#8090c0", 1.2, 30, 40), None, False, "#2a2f48", False,
       .33, .5, .85, .40, .64, aire=.03),
    _r("macro", "Luz macro (f 2,8-4)", "dia", _k("#fff4e0", 2.6, -40, 45), None, False, "#9ab8d0", False,
       .22, .3, 1.05, .25, .72),
    _r("cabina_dia", "Cabina de día", "dia", _k("#fff0d8", 2.4, -55, 50), None, False, "#6aa8e0", False,
       .22, .3, 1.05, .28, .70),
    _r("oficina_dia", "Oficina de día", "dia", _k("#f8f4ea", 1.8, -30, 55), None, True, "#8ab8e0", True,
       .22, .25, 1.1, .26, .70),
    _r("luz_efecto", "Luz de efecto", "lampara", _k("#ffe0a0", 700, 20, 40), None, True, "#202030", True,
       .28, .6, .85, .38, .64),
]}
assert len(RECETAS) == 20

# Palabras de tiempo -> luz (la luz solo cambia con una de estas en las 7 primeras palabras de un beat)
TIEMPO = {"noche": "noche_luna", "madrugada": "noche_luna", "anochecer": "noche_lluvia", "mañana": "mediodia_postal",
          "amanecer": "amanecer_contraluz", "atardecer": "atardecer_dorado", "tarde": "atardecer_dorado",
          "mediodía": "mediodia_postal", "tormenta": "tormenta"}
NO_ES_SALTO = ("segundos después", "un momento después", "al instante")
FRASES_TIEMPO = ("esa noche", "a la mañana siguiente", "al día siguiente", "por la noche", "al atardecer")


def receta(id_):
    r = dict(RECETAS[id_])
    k = r["key"]
    cálida = int(k["color"][1:3], 16) >= int(k["color"][5:7], 16)
    r["fill"] = {"color": "#8aa8ff" if cálida else "#ffc88a", "energia": k["energia"] * 0.25,
                 "azimut": (k["azimut"] + 180) % 360 - 180 if False else -k["azimut"], "elevacion": 30}
    r["rim"] = {"color": "#ffffff", "energia": k["energia"] * 0.5, "azimut": 180 - k["azimut"], "elevacion": 35}
    return r


def banda(nombre):
    """Banda de exposición de un nombre de luz o de receta."""
    n = (nombre or "").lower()
    if n in BANDAS:
        return BANDAS[n]
    if n in RECETAS:
        return BANDAS[RECETAS[n]["banda"]]
    for alias, b in (("noche", "noche"), ("lampar", "lampara"), ("atardec", "atardecer"), ("neon", "neon"),
                     ("neón", "neon"), ("dia", "dia"), ("día", "dia")):
        if alias in n:
            return BANDAS[b]
    raise KeyError(f"sin banda de exposición para la luz «{nombre}»")


def paradas(p50, nombre):
    """Paradas de corrección para llevar el p50 al centro de su banda (+ sube)."""
    lo, hi = banda(nombre)
    if lo <= p50 <= hi:
        return 0.0
    objetivo = (lo + hi) / 2
    return round(math.log(objetivo / max(p50, 1e-3)) / math.log(PARADA), 3)


LUMA_MIN = 40  # suelo duro: un plano con luma media < 40 es «azul oscuro sin nada», falla en cualquier banda


def veredicto(p50, nombre):
    """FALLA si el p50 está más de 10 % bajo la banda o bajo el suelo duro (40); avisa de los de arriba."""
    lo, hi = banda(nombre)
    if p50 < LUMA_MIN or p50 < lo * 0.9:
        return "FALLA"
    if p50 > hi:
        return "AVISO"
    return "PASA" if p50 >= lo else "AVISO"


def suelo_cara(exposicion_total):
    """Cuando la exposición total baja de 0, la cara sube 2^(0,5 x paradas que faltan)."""
    return 2 ** (0.5 * -exposicion_total) if exposicion_total < 0 else 1.0


def corregir_niveles(medidas, nombre):
    """medidas: {luz: p50}. Devuelve niveles.json {luz: paradas}; marca re-render si se movió > 0,15 paradas."""
    out = {}
    for luz, p50 in medidas.items():
        out[luz] = paradas(p50, luz if luz in BANDAS else nombre)
    return out


def necesita_rerender(antes, despues):
    return abs(despues - antes) > TOPE_PARADAS_RERENDER


def luz_por_palabra(palabras):
    """Primera palabra de tiempo en las 7 primeras palabras de un beat -> id de receta, o None."""
    texto = " ".join(palabras[:7]).lower()
    if any(f in texto for f in NO_ES_SALTO):
        return None
    for frase in FRASES_TIEMPO:
        if frase in texto:
            return TIEMPO["noche" if "noche" in frase else "atardecer" if "atardecer" in frase else "mañana"]
    for p in texto.replace(",", " ").split():
        if p in TIEMPO:
            return TIEMPO[p]
    return None


def cambio_luz_en_plano(desde, hasta, cuadros, tipo="atardecer"):
    """Cambio de luz dentro de un plano: una sola vez, con duraciones del rango de cada tipo."""
    rango = {"atardecer": (45, 90), "lamparas": (10, 20), "tormenta": (30, 60)}[tipo]
    if not rango[0] <= cuadros <= rango[1]:
        raise ValueError(f"{tipo}: entre {rango[0]} y {rango[1]} cuadros")
    return {"desde": desde, "hasta": hasta, "cuadros": cuadros, "tipo": tipo,
            "todo_junto": ["sol", "cielo", "practicas", "ventanas", "niebla", "gradacion", "figuras"]}


def validar_recetas():
    errs = []
    for r in RECETAS.values():
        for k, (lo, hi) in RANGO.items():
            if not lo <= r[k] <= hi:
                errs.append(f"{r['id']}: {k}={r[k]} fuera de {lo}-{hi}")
    return errs
