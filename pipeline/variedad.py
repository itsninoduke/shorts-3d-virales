"""Variedad de escenarios: lógica pura, común a todos los formatos (W02).

Origen: un micro-drama con los mismos fondos en casi todos los planos (16 y 19-dic-2026).
Este módulo normaliza el plan de cualquier formato a una lista de planos con
`lugar`, `tipo`, `camara`, y aplica los umbrales de `variety` del JSON del formato.
Sin dependencias fuera de la biblioteca estándar (Pillow solo para dHash de imágenes).
"""
import re
import unicodedata

# Tipos del plan de un documental (3d-documental) en el vocabulario de plano de este gate.
TIPO_DOCUMENTAL = {"archivo": "medio", "escena": "general", "grafico": "inserto"}
TIPOS = ("general", "medio", "primer_plano", "inserto", "contraplano", "pov")
CAMARAS = ("fija", "travelling", "paneo", "dolly", "orbita", "mano")
CAMARA_ALIAS = {"estatica": "fija", "fijo": "fija", "quieta": "fija", "barrido": "paneo", "giro": "paneo",
                "pan": "paneo", "tilt": "paneo", "zoom": "dolly", "grua": "travelling", "dron": "travelling",
                "seguimiento": "travelling", "tracking": "travelling", "temblor": "mano", "shake": "mano",
                "whip": "paneo", "orbit": "orbita"}
CAM_TYPE_TIPO = {"wide": "general", "top": "general", "medium": "medio", "close": "primer_plano",
                 "extreme_close": "primer_plano", "feet": "inserto", "dolly": "medio", "pov": "pov"}
DEFAULTS = {"lugares_min": 5, "lugares_por_min": None, "lugar_max_pct": 40, "tipo_max_pct": 50, "tipos_min": 3,
            "fija_max_pct": 75, "inserto_sin_camara": False, "dhash_gemelo": 10, "gemelos_max_pct": 15,
            "lugares_ignorar": [], "zona_ancla": False, "contraplano_dialogo": True, "aplica": True}


def limites(profile):
    """Umbrales del formato. Acepta el bloque plano y el anidado de video IA (`formato.<id>`)."""
    var = dict(profile.get("variety") or {})
    nested = var.get("formato")
    if isinstance(nested, dict):
        img = var.get("imagenes") or {}
        var = {**nested.get("defecto", {}), **nested.get(profile.get("id"), {}),
               "dhash_gemelo": img.get("dhash_gemelo", DEFAULTS["dhash_gemelo"]),
               "gemelos_max_pct": img.get("gemelos_max_pct", DEFAULTS["gemelos_max_pct"])}
    return {**DEFAULTS, **{k: v for k, v in var.items() if k in DEFAULTS}}


def _fold(text):
    return unicodedata.normalize("NFD", text.lower()).encode("ascii", "ignore").decode()


def _camara(raw, cam_type=None):
    if isinstance(raw, str):
        for token in re.findall(r"[a-z]+", _fold(raw)):
            if token in CAMARAS:
                return token
            if token in CAMARA_ALIAS:
                return CAMARA_ALIAS[token]
    if cam_type == "dolly":
        return "dolly"
    return "fija"  # lista de coordenadas o sin dato: cámara estática


def _speakers(shot):
    found = {d.get("personaje") for d in shot.get("dialogos", []) if isinstance(d, dict)}
    found |= {m.lower() for m in re.findall(r">>\s*([^\s:]+)\s*:", shot.get("voz") or "")}
    return {s for s in found if s}


def normalizar(plan):
    """plan_calco.json, planos.json (IA) o plan.json legado -> lista de planos homogéneos.

    Los planos con `tramos` (3d-animado) se miden por tramo, no por plano entero.
    Devuelve (planos, faltantes): planos sin lugar o sin tipo válido van en `faltantes`.
    """
    shots = plan["planos"] if isinstance(plan, dict) else plan
    out, missing, t = [], [], 0.0
    for i, s in enumerate(shots, 1):
        n = s.get("n", s.get("plano", s.get("id", i)))
        if "duracion" in s:
            dur = float(s["duracion"])
        elif "fin" in s and "ini" in s:
            dur = float(s["fin"]) - float(s["ini"])
        elif "end_s" in s:
            dur = float(s["end_s"]) - float(s.get("start_s", t))
        else:
            dur = float(s.get("dur", 1.0))
        t += dur
        lugar = s.get("lugar") or s.get("set") or s.get("scene")
        cam_type = s.get("cam_type")
        tipo = s.get("tipo") or CAM_TYPE_TIPO.get(cam_type)
        tipo = TIPO_DOCUMENTAL.get(tipo, tipo)   # documental: archivo / escena / grafico
        camara = _camara(s.get("camara"), cam_type)
        foto = s.get("fotograma_inicial")
        foto = foto.get("archivo") if isinstance(foto, dict) else foto
        base = {"n": n, "dur": dur, "lugar": lugar, "tipo": tipo, "camara": camara, "angulo": s.get("angulo"), "ancla": s.get("ancla"),
                "continuidad": s.get("continuidad") is True, "foto": foto, "hablan": _speakers(s)}
        if not lugar or tipo not in TIPOS:
            missing.append(n)
        tramos = s.get("tramos")
        if isinstance(tramos, list) and tramos and all(isinstance(x, dict) for x in tramos):
            for k, tr in enumerate(tramos):
                d = float(tr.get("fin", 0)) - float(tr.get("ini", 0)) or dur / len(tramos)
                out.append({**base, "dur": d, "tipo": tr.get("tipo", tipo),
                            "camara": _camara(tr.get("camara"), cam_type), "tramo": k})
        else:
            out.append(base)
    return out, missing


def comprobar(shots, lim):
    """Reglas de plan. Devuelve (errores, medidas)."""
    if not lim.get("aplica", True):
        return [], {"aplica": False}
    errors = []
    total = sum(s["dur"] for s in shots) or 1.0
    places = {}
    for s in shots:
        if s["lugar"] in lim["lugares_ignorar"]:
            continue
        if lim["zona_ancla"] and not s["ancla"]:
            continue
        places[s["lugar"]] = places.get(s["lugar"], 0) + s["dur"]
    minimo = lim["lugares_min"]
    if lim["lugares_por_min"]:
        minimo = max(1, round(lim["lugares_por_min"] * total / 60))
    if len(places) < minimo:
        errors.append(f"Solo {len(places)} lugares distintos; mínimo {minimo} para esta duración")
    seconds_all = sum(places.values()) or 1.0
    top = max(places, key=places.get) if places else None
    pct_lugar = round(100 * places[top] / seconds_all, 1) if top else 0.0
    if top and pct_lugar > lim["lugar_max_pct"]:
        errors.append(f"El lugar «{top}» ocupa el {pct_lugar} % de la duración (máximo {lim['lugar_max_pct']} %)")
    counts = {}
    for s in shots:
        counts[s["tipo"]] = counts.get(s["tipo"], 0) + 1
    tipo_top = max(counts, key=counts.get)
    pct_tipo = round(100 * counts[tipo_top] / len(shots), 1)
    if pct_tipo > lim["tipo_max_pct"]:
        errors.append(f"El tipo «{tipo_top}» ocupa el {pct_tipo} % de los planos (máximo {lim['tipo_max_pct']} %)")
    if len(counts) < lim["tipos_min"]:
        errors.append(f"Solo {len(counts)} tipos de plano distintos ({', '.join(sorted(counts))}); mínimo {lim['tipos_min']}")
    pool = [s for s in shots if not (lim["inserto_sin_camara"] and s["tipo"] == "inserto")]
    pct_fija = round(100 * sum(s["camara"] == "fija" for s in pool) / len(pool), 1) if pool else 0.0
    if lim["fija_max_pct"] is not None and pct_fija > lim["fija_max_pct"]:
        errors.append(f"Cámara fija en el {pct_fija} % de los planos (máximo {lim['fija_max_pct']} %)")
    for a, b in zip(shots, shots[1:]):
        if a.get("tramo") is not None or b.get("tramo") is not None:
            continue
        if (a["lugar"], a["tipo"], a["camara"], a["angulo"]) == (b["lugar"], b["tipo"], b["camara"], b["angulo"]) and not b["continuidad"]:
            errors.append(f"Planos {a['n']} y {b['n']} seguidos con mismo lugar, tipo, cámara y ángulo: cambia el encuadre "
                          "o marca `continuidad: true`")
    if lim["contraplano_dialogo"]:
        for place in places:
            speakers = set().union(*(s["hablan"] for s in shots if s["lugar"] == place))
            if len(speakers) >= 2 and not any(s["lugar"] == place and s["tipo"] == "contraplano" for s in shots):
                errors.append(f"En «{place}» hablan {len(speakers)} personajes y no hay ningún plano `contraplano`")
    med = {"planos": len(shots), "lugares": len(places), "lugar_mas_usado": top, "pct_lugar_mas_usado": pct_lugar,
           "tipos": len(counts), "tipo_mas_usado": tipo_top, "pct_tipo_mas_usado": pct_tipo, "pct_fija": pct_fija}
    return errors, med


def dhash(path, size=16):
    from PIL import Image
    with Image.open(path) as im:
        im = im.convert("L").resize((size + 1, size))
    px = list(im.getdata())
    bits = 0
    for r in range(size):
        for c in range(size):
            bits = (bits << 1) | (px[r * (size + 1) + c] > px[r * (size + 1) + c + 1])
    return bits


def distancia(a, b):
    return bin(a ^ b).count("1")


def comprobar_imagenes(hashes, lim, continuidad=()):
    """hashes: {n: dhash16}. Gemelos (≤ umbral), mismo plano en 3+, seguidos idénticos sin continuidad."""
    errors, twins = [], set()
    ns = sorted(hashes)
    # Un plano partido en dos mitades (`continuidad: true` en la segunda) es UN plano: su par no cuenta como gemelo.
    pares = {frozenset((a, b)) for a, b in zip(ns, ns[1:]) if b in continuidad}
    for a in ns:
        close = [b for b in ns if b != a and frozenset((a, b)) not in pares and distancia(hashes[a], hashes[b]) <= lim["dhash_gemelo"]]
        if close:
            twins.add(a)
            if len(close) + 1 >= 3:
                errors.append(f"El plano {a} se parece a {len(close)} planos más ({close}): el mismo fondo en 3 o más planos")
    for a, b in zip(ns, ns[1:]):
        if distancia(hashes[a], hashes[b]) <= lim["dhash_gemelo"] and b not in continuidad:
            errors.append(f"Planos {a} y {b} seguidos casi idénticos (dHash ≤ {lim['dhash_gemelo']}) sin `continuidad: true`")
    pct = round(100 * len(twins) / len(ns), 1) if ns else 0.0
    if pct > lim["gemelos_max_pct"]:
        errors.append(f"{pct} % de los planos tiene un gemelo casi idéntico (máximo {lim['gemelos_max_pct']} %)")
    return sorted(set(errors)), {"pct_gemelos": pct, "imagenes": len(ns)}
