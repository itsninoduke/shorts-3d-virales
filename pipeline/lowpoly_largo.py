"""Perfil `largo` del low-poly PSX (W20): planos, cámara y SFX. Python puro, sin Blender.

Implementación propia de las cifras de especificaciones/low-poly-shorts.md (§2.4, §2.6, §2.13, §4.2).
Sin tramado, sin cuantización de color y sin vibración de vértices: el original no los lleva.
"""
import math
import random
import statistics

FPS = 30
MEDIANA_OBJ = 1.85
MIN_PLANO, MAX_PLANO = 0.5, 4.4
FIJOS_OBJ = 0.47                 # 47 % de planos con la cámara bloqueada
ZOOM_POR_S, PANEO_POR_S, GIRO_POR_S = 0.15, 0.17, 6.0
PRIMER_PLANO_M = 0.75
PALABRAS_FUNCIONALES = frozenset(
    "el la los las un una unos unas de del al a en con por para y o u e que se su sus lo le les mi tu tus mis "
    "como más pero sin sobre entre hasta desde ni si es son fue era".split())
TIPOS_CAMARA = ("medium", "feet", "extreme_close", "top", "wide")


# ------------------------------------------------------------------ cortes de voz -> planos
def _coste_plano(dur, n_pal, tras, siguiente):
    c = abs(math.log(dur / MEDIANA_OBJ))
    if dur < 0.45:
        c += 4
    if n_pal > 16:
        c += 2
    c -= {".": 0.2, ",": 0.12}.get(tras, 0.0)
    if siguiente and siguiente.lower().strip(".,;:!?¿¡«»\"'") in PALABRAS_FUNCIONALES:
        c += 0.08
    return c


def proponer(words, duracion=None):
    """Borrador de planos por programación dinámica sobre inicios de palabra (§2.4).

    Coste de un plano de duración d: |ln(d/1,85)|, +4 si d < 0,45 s, +2 si lleva más de 16 palabras;
    bonificación -0,2 tras punto, -0,12 tras coma; +0,08 si la palabra siguiente es funcional.
    Devuelve [{id,start_s,end_s,start_word,end_word}]; el agente mueve luego cada corte a la palabra que nombra algo nuevo.
    """
    if not words:
        raise ValueError("words vacío")
    fin = float(duracion if duracion is not None else words[-1]["end"])
    pts = [(0.0, 0)] + [(float(w["start"]), i) for i, w in enumerate(words) if i > 0 and 0 < float(w["start"]) < fin]
    pts = sorted(dict(pts).items(), key=lambda kv: kv[0])
    pts = [(t, i) for t, i in pts] + [(fin, len(words))]
    n = len(pts)
    best = [(math.inf, -1)] * n
    best[0] = (0.0, -1)
    for j in range(1, n):
        for k in range(j):
            if best[k][0] == math.inf:
                continue
            d = pts[j][0] - pts[k][0]
            if d < MIN_PLANO - 1e-9 or d > MAX_PLANO + 1e-9:
                continue
            a, b = pts[k][1], pts[j][1]
            tras = str(words[a - 1]["word"])[-1:] if a > 0 else ""
            sig = str(words[b]["word"]) if b < len(words) else ""
            c = best[k][0] + _coste_plano(d, b - a, tras, sig)
            if c < best[j][0]:
                best[j] = (c, k)
    if best[-1][0] == math.inf:
        raise ValueError("No hay partición de 0,5-4,4 s sobre inicios de palabra; revisa las pausas de la voz")
    camino, j = [], n - 1
    while j > 0:
        camino.append(j)
        j = best[j][1]
    camino = [0] + camino[::-1]
    planos = []
    for q, (a, b) in enumerate(zip(camino, camino[1:]), 1):
        planos.append({"id": q, "start_s": pts[a][0], "end_s": pts[b][0],
                       "start_word": pts[a][1], "end_word": pts[b][1] - 1})
    return planos


# ------------------------------------------------------------------ cámara de 2 claves
def asignar_fijos(n, semilla=7, objetivo=FIJOS_OBJ):
    """Conjunto de índices de planos con cámara bloqueada (47 %), repartido con semilla fija."""
    rng = random.Random(semilla)
    idx = list(range(n))
    rng.shuffle(idx)
    return set(idx[:round(n * objetivo)])


def _ancho_visible(dist, focal):
    return dist * 20.25 / focal       # sensor vertical de 36 mm, cuadro 9:16


def claves_camara(base, dur, fija, rng):
    """Dos claves LINEALES (u=0 y u=1), velocidad constante; el corte cae con la cámara en marcha.

    `base` = (pos, mira, focal) con la cámara mirando hacia +Y (se gira el set, no la cámara).
    Fija = la misma clave dos veces. En marcha: acercar/alejar 60/40, zoom ~15 %/s de la distancia,
    paneo ~17 %/s del ancho visible, giro ~6°/s casi siempre montado sobre un paneo.
    Devuelve [{u,pos,mira,roll,focal}, {...}].
    """
    pos, mira, focal = (tuple(map(float, base[0])), tuple(map(float, base[1])), float(base[2]))
    k0 = {"u": 0.0, "pos": pos, "mira": mira, "roll": 0.0, "focal": focal}
    if fija:
        return [k0, dict(k0, u=1.0)]
    delta = [m - p for p, m in zip(pos, mira)]
    dist = math.sqrt(sum(v * v for v in delta)) or 1.0
    sentido = 1 if rng.random() < 0.6 else -1        # 1 = acercar
    f = max(0.05, min(0.6, ZOOM_POR_S * dur))
    esc = 1 - f if sentido > 0 else 1 + f
    pos1 = tuple(m - d * esc for m, d in zip(mira, delta))
    pan = 0.0
    if rng.random() < 0.75:                          # paneo lateral (eje X de cámara)
        lado = 1 if rng.random() < 0.5 else -1
        pan = lado * PANEO_POR_S * dur * _ancho_visible(dist, focal)
    pos1 = (pos1[0] + pan, pos1[1], pos1[2])
    mira1 = (mira[0] + pan, mira[1], mira[2])
    roll = 0.0
    if pan and rng.random() < 0.7:
        roll = math.copysign(GIRO_POR_S * dur, pan)
    k1 = {"u": 1.0, "pos": pos1, "mira": mira1, "roll": roll, "focal": focal}
    return [k0, k1]


def es_fija(claves):
    a, b = claves[0], claves[-1]
    return a["pos"] == b["pos"] and a["mira"] == b["mira"] and a["roll"] == b["roll"] and a["focal"] == b["focal"]


def primer_plano(claves):
    """Cámara a < 0,75 m de su objetivo en alguna clave."""
    return any(math.dist(k["pos"], k["mira"]) < PRIMER_PLANO_M for k in claves)


# ------------------------------------------------------------------ validador §4.2
def validar(shots, words, duracion=None):
    """(errores, avisos, medidas). Contigüidad a 1 ms, cortes a <= 0,06 s de palabra, % fijos, sets, primeros planos."""
    errores, avisos = [], []
    if not isinstance(shots, list) or not shots:
        return ["El plan debe contener planos"], [], {}
    starts = [float(w["start"]) for w in words] if words else []
    durs, prev_end = [], 0.0
    for i, s in enumerate(shots, 1):
        a, b = float(s["start_s"]), float(s["end_s"])
        if not math.isfinite(a + b) or b <= a:
            errores.append(f"Plano {i}: intervalo inválido")
            continue
        if i == 1 and abs(a) > 0.001:
            errores.append("El primer plano debe empezar en 0,00")
        if i > 1 and abs(a - prev_end) > 0.001:
            errores.append(f"Plano {i}: no empieza donde acaba el anterior")
        if round(b * FPS) - round(a * FPS) < 2:
            errores.append(f"Plano {i}: menos de 2 cuadros")
        if i > 1 and starts and min(abs(a - t) for t in starts) > 0.06:
            avisos.append(f"Plano {i}: el corte está a más de 0,06 s de un comienzo de palabra")
        if b - a > 6.0:
            avisos.append(f"Plano {i}: dura {b - a:.2f} s (> 6,0)")
        durs.append(b - a)
        prev_end = b
        for k in s.get("camara_claves") or []:
            if not 0 <= float(k["u"]) <= 1:
                errores.append(f"Plano {i}: clave de cámara con u fuera de 0-1")
    if words and prev_end + 0.001 < float(words[-1]["end"]):
        errores.append("El último plano acaba antes del fin de la última palabra")
    if duracion is not None and abs(prev_end - duracion) > 0.15:
        avisos.append(f"El plan dura {prev_end:.2f} s y la voz {duracion:.2f} s")
    med = statistics.median(durs) if durs else 0.0
    if durs and not 1.2 <= med <= 2.6:
        avisos.append(f"Mediana {med:.2f} s fuera de 1,2-2,6 s")
    con_cam = [s for s in shots if s.get("camara_claves")]
    pct_fijos = None
    if con_cam:
        pct_fijos = 100 * sum(es_fija(s["camara_claves"]) for s in con_cam) / len(con_cam)
        if not 25 <= pct_fijos <= 75:
            avisos.append(f"Planos fijos {pct_fijos:.0f} % fuera de 25-75 %")
    sets = {s.get("set") for s in shots if s.get("set")}
    if len(shots) > 8 and len(sets) < 3:
        avisos.append("Más de 8 planos y menos de 3 funciones de set distintas")
    n_primeros = sum(primer_plano(s["camara_claves"]) for s in con_cam)
    if len(shots) > 10 and con_cam and n_primeros == 0:
        avisos.append("Más de 10 planos y ningún primer plano (cámara a < 0,75 m)")
    medidas = {"planos": len(shots), "duracion": round(prev_end, 3), "mediana": round(med, 3),
               "pct_fijos": None if pct_fijos is None else round(pct_fijos, 1), "sets": len(sets),
               "primeros_planos": n_primeros}
    return errores, avisos, medidas
