"""Barra de ritmo del plan (diferencia 6) y gate de plan. Piso = film de referencia más flojo, meta = uno típico."""
from . import director as dr

FPS = 30
STOCK = {"carretera", "pueblo", "taller", "interior_coche", "stock", "set_fijo"}
# (piso, meta) por minuto o %
BARRA = {
    "imagenes_min": (26, 38), "vistas_min": (6, 9), "lugares_min": (2, 4), "abre_vista_nueva_pct": (45, 65),
    "anchos_pct": (20, 30), "montajes_luz_min": (8, 9), "accion_pct": (55, 85), "solo_pose_pct_max": (25, 5),
    "objetos_cada_s": (15, 10), "viajeros": (1, 2), "gag_pct": (70, 90), "clave_visible_pct": (80, 100),
}
VISTA_MAX_PCT = 40
ENCUADRE_MAX_S = 4.0
FIJOS_MAX_PCT = 30
ANCHO_PRESENTACION = 0.09
DESPLAZA_CADA_S = 10
CARTELES_CADA_S = 10
CARA_MEDIO_MIN, CARA_CERRADO_MIN = 0.14, 0.28


def _dur(p):
    return (p["b"] - p["a"] + 1) / FPS


def _segmentos(p):
    """Duración de cada encuadre (un plano con encuadres extra o paradas se parte en tramos)."""
    n = 1 + len(p.get("encuadres_extra", [])) + (max(0, len(p["camara"].get("paradas", [])) - 1) if p["camara"].get("viaje") else 0)
    return [_dur(p) / n] * n


def medir(plan):
    ps = plan["planos"]
    minutos = plan["cuadros"] / FPS / 60
    seg = [s for p in ps for s in _segmentos(p)]
    vistas = []
    for p in ps:
        v = (p["set"]["lugar"], p["set"].get("rincon", "principal"))
        vistas.append(v)
    cambios = 1 + sum(1 for a, b in zip(vistas, vistas[1:]) if a != b)
    tiempo_vista = {}
    for p, v in zip(ps, vistas):
        tiempo_vista[v] = tiempo_vista.get(v, 0) + _dur(p)
    total_s = sum(tiempo_vista.values()) or 1
    montajes = [(p["set"]["lugar"], p["set"].get("rincon", "principal"), p["set"]["luz"]) for p in ps]
    mont = 1 + sum(1 for a, b in zip(montajes, montajes[1:]) if a != b)
    n = len(ps)
    fijos = sum(1 for p in ps if not p["camara"].get("mover") and not p["camara"].get("viaje") and p["receta"] != "decir")
    solo_pose = sum(1 for p in ps if not p["accion_real"] and p["receta"] not in ("presentacion", "establecer", "aereo", "detalle", "decir", "lista"))
    objetos = sum(1 for p in ps if p.get("primer_plano_objeto"))
    abre = sum(1 for p in ps if p["set"].get("vista_nueva"))
    return {
        "duracion_s": round(plan["cuadros"] / FPS, 2), "planos": n,
        "imagenes_min": round(len(seg) / minutos, 1), "vistas_min": round(cambios / minutos, 1),
        "lugares": len({p["set"]["lugar"] for p in ps}),
        "lugares_min": round(len({p["set"]["lugar"] for p in ps}) / minutos, 1),
        "abre_vista_nueva_pct": round(100 * abre / n, 1),
        "anchos_pct": round(100 * sum(1 for p in ps if p["camara"]["tamano"] <= 0.11) / n, 1),
        "montajes_luz_min": round(mont / minutos, 1), "accion_pct": round(100 * sum(1 for p in ps if p["accion_real"]) / n, 1),
        "solo_pose_pct": round(100 * solo_pose / n, 1), "objetos": objetos,
        "objetos_cada_s": round(plan["cuadros"] / FPS / objetos, 1) if objetos else None,
        "viajeros": sum(1 for p in ps if p["camara"].get("viaje")),
        "gag_pct": round(100 * sum(1 for p in ps if p.get("gag")) / n, 1),
        "clave_visible_pct": round(100 * sum(1 for p in ps if p.get("muestra")) / n, 1),
        "vista_max_pct": round(100 * max(tiempo_vista.values()) / total_s, 1),
        "encuadre_max_s": round(max(seg), 2), "mediana_plano_s": round(sorted(_dur(p) for p in ps)[n // 2], 2),
        "fijos_pct": round(100 * fijos / n, 1),
        "golpes_encuadre_s": round((n - 1 + sum(len(p.get("encuadres_extra", [])) for p in ps)) / (plan["cuadros"] / FPS), 2),
    }


def gate_plan(plan, nivel="piso"):
    """Devuelve {pasa, metricas, fallos[], avisos[]}. nivel 'piso' (bloquea) o 'meta' (solo avisa lo que falte)."""
    m = medir(plan)
    ps = plan["planos"]
    f, a = [], []
    dur = m["duracion_s"]
    i = 0 if nivel == "piso" else 1

    def minimo(k, etiqueta):
        piso, meta = BARRA[k]
        if m[k] is None or m[k] < piso:
            f.append(f"{etiqueta}: {m[k]} < piso {piso}")
        elif m[k] < meta:
            a.append(f"{etiqueta}: {m[k]} bajo la meta {meta}")

    for k, et in (("imagenes_min", "imágenes/min"), ("vistas_min", "vistas/min"), ("abre_vista_nueva_pct", "planos con vista nueva %"),
                  ("anchos_pct", "anchos %"), ("montajes_luz_min", "montajes de luz/min"), ("accion_pct", "acción real %"),
                  ("gag_pct", "gags %"), ("clave_visible_pct", "palabra clave visible %")):
        if k == "lugares_min" or (k == "montajes_luz_min" and dur < 20):
            continue
        minimo(k, et)
    piso_l, meta_l = (1, 2) if dur <= 30 else (2, 4)
    if m["lugares"] < max(1, round(piso_l * dur / 60) or 1):
        f.append(f"lugares construidos: {m['lugares']} (piso {max(1, round(piso_l * dur / 60))})")
    if m["solo_pose_pct"] > BARRA["solo_pose_pct_max"][0]:
        f.append(f"planos de solo pose: {m['solo_pose_pct']} % > {BARRA['solo_pose_pct_max'][0]} %")
    if dur >= 15 and (m["objetos_cada_s"] is None or m["objetos_cada_s"] > BARRA["objetos_cada_s"][0]):
        f.append(f"primeros planos de objeto: 1 cada {m['objetos_cada_s']} s (piso 1 cada 15 s)")
    if dur >= 20 and m["viajeros"] < 1:
        f.append("falta un plano viajero (cámara por 3+ encuadres)")
    elif dur >= 40 and m["viajeros"] < 2:
        a.append("meta: 2 planos viajeros desde 40 s")
    if dur >= 20 and m["vista_max_pct"] > VISTA_MAX_PCT:
        f.append(f"una vista ocupa {m['vista_max_pct']} % (> {VISTA_MAX_PCT} %)")
    if m["encuadre_max_s"] > ENCUADRE_MAX_S:
        f.append(f"un encuadre dura {m['encuadre_max_s']} s (> {ENCUADRE_MAX_S} s)")
    if m["fijos_pct"] > FIJOS_MAX_PCT:
        f.append(f"cámara fija en {m['fijos_pct']} % (máx. {FIJOS_MAX_PCT} %)")
    # reglas por plano
    vistos, ult_desplaza, cartel_ult = set(), 0.0, None
    carteles = 0
    t = 0.0
    for k, p in enumerate(ps):
        lug = p["set"]["lugar"]
        if lug in STOCK:
            f.append(f"{p['id']}: «{lug}» es un set de stock; cada historia construye su lugar")
        if lug not in vistos:
            tam_pres = min(p["camara"]["tamano"], p["camara"].get("tamano_final", 9))  # un plano que abre cerrado y se aleja presenta el lugar
            if tam_pres > ANCHO_PRESENTACION and not p["actores"]:
                f.append(f"{p['id']}: el lugar «{lug}» no se presenta con un ancho ≤ {ANCHO_PRESENTACION}")
            if p["actores"] and tam_pres > ANCHO_PRESENTACION:
                f.append(f"{p['id']}: el lugar «{lug}» se presenta con caras antes de un ancho ≤ {ANCHO_PRESENTACION}")
            vistos.add(lug)
        elif p["actores"] and p["receta"] not in ("decir", "detalle", "aereo", "establecer", "presentacion", "viaje", "conducir", "caminar", "correr"):
            tam = p["camara"]["tamano"]
            if CARA_MEDIO_MIN > tam and not tam <= 0.11:
                f.append(f"{p['id']}: cara pequeña tras la presentación (tamaño {tam})")
        if k and ps[k - 1]["set"]["lugar"] == lug:
            q = ps[k - 1]["camara"]
            r = max(p["camara"]["tamano"], q["tamano"]) / min(p["camara"]["tamano"], q["tamano"])
            ang = abs(p["camara"]["giro"] - q["giro"])
            quien = [x["id"] for x in p["actores"]] != [x["id"] for x in ps[k - 1]["actores"]]
            if r < dr.CAMBIO_MIN and ang < 20 and not quien and p["entrada"]["fundido"] == 0 and p["receta"] not in ("decir",):
                a.append(f"{p['id']}: igual que el anterior (tamaño x{r:.2f}, ángulo {ang:.0f}°)")
        if not p["actores"] and not p.get("vehiculo") and p["receta"] not in ("aereo", "detalle", "presentacion", "establecer", "revelar", "lista", "conducir"):
            f.append(f"{p['id']}: plano sin actuación")
        if p["entrada"]["fundido"] and p["entrada"].get("tipo") == "igualacion" and p["entrada"].get("u_igualacion", 0) > 0.10:
            f.append(f"{p['id']}: fundido dentro del mismo lugar que no es de igualación")
        if k and p["set"]["luz"] != ps[k - 1]["set"]["luz"] and not p.get("cambio_luz", {}).get("por_palabra") and lug == ps[k - 1]["set"]["lugar"]:
            f.append(f"{p['id']}: la luz cambia sin palabra de tiempo")
        if p.get("desplaza_m", 0) >= 0.5:
            ult_desplaza = t
        elif t - ult_desplaza > DESPLAZA_CADA_S:
            a.append(f"{p['id']}: más de {DESPLAZA_CADA_S} s sin desplazamiento ≥ 0,5 m")
            ult_desplaza = t
        if p.get("cartel"):
            carteles += 1
            nombres = {str(v.get("nombre", "")).lower() for v in plan.get("reparto", {}).values() if v.get("nombre")}
            if any(n in str(p["cartel"]).lower() for n in nombres):
                f.append(f"{p['id']}: un cartel nombra a una persona")
            if not p["actores"] and not p.get("objetos") and not p.get("vehiculo") and p["receta"] != "establecer":
                f.append(f"{p['id']}: plano que es solo un cartel")
        t += _dur(p)
    if carteles > max(1, dur / CARTELES_CADA_S):
        f.append(f"{carteles} carteles en {dur:.0f} s (máx. 1 cada {CARTELES_CADA_S} s)")
    return {"pasa": not f, "nivel": nivel, "metricas": m, "fallos": f, "avisos": a}
