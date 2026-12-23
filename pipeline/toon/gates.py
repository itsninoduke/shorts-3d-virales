"""Gates de cine (diferencia 10): stills (niveles, área muerta, suelo vacío, variedad), revisión de cuadros reales,
revisor fresco con topes duros, piso de trabajo y estimador. Enganche W11 (rondas) y W08b (estimar)."""
import hashlib
import json
import math
from pathlib import Path

from . import luz as luzmod

NOTA_STILLS, NOTA_CUADROS, NOTA_FILM = 7, 8, 8
TOPE_BAJO_BANDA = 0.10
AREA_MUERTA_MAX = 0.22
TECHO_BANDA = 0.38
TECHO_OSCURO = 60
SUELO_RELATIVO, SUELO_STD = 0.35, 9
VARIEDAD_CORR, VARIEDAD_PARES = 0.95, 0.15
TOPES_DUROS = {"cartel_nombra_o_solo_cartel": 4, "set_ajeno": 5, "suelo_vacio": 6, "nadie_se_mueve": 6}
BLANCO_QUEMADO_MAX, NEGRO_APLASTADO_MAX = 0.08, 0.04
RONDAS = {"vistas_previas_por_luz": 3, "stills_60s": 4, "stills_40s": 2, "rerender": 2, "rerender_90s": 3,
          "chequeos_stills": 2, "revisor_stills": 2, "revisor_revision": 2, "director": 3, "director_rapido": 2}


def _gris(img, size=None):
    import numpy as np
    from PIL import Image
    im = Image.open(img) if not hasattr(img, "convert") else img
    g = im.convert("L")
    if size:
        g = g.resize(size, Image.BILINEAR)
    return np.asarray(g, dtype="float32")


def huella(plano, lugar_json="", tarjetas=""):
    """Cada still lleva la huella de su plano, su lugar y sus tarjetas: solo se piden de nuevo los que cambiaron."""
    h = hashlib.sha1(json.dumps([plano, lugar_json, tarjetas], sort_keys=True, default=str).encode()).hexdigest()
    return h[:12]


def p50(img):
    import numpy as np
    return float(np.median(_gris(img)))


def area_muerta(img):
    """Pieza plana más grande en el 40 % inferior (grises 90x160, gradiente < 6 tras desenfoque, cierres), en fracción."""
    import numpy as np
    from scipy import ndimage as ndi
    g = _gris(img, (90, 160))
    g = ndi.uniform_filter(g, 3)
    gy, gx = np.gradient(g)
    plano = (np.hypot(gx, gy) < 6)
    plano = ndi.grey_dilation(plano.astype("uint8"), size=(3, 3))
    plano = ndi.grey_erosion(plano, size=(3, 3)).astype(bool)
    inf = plano[int(160 * 0.6):]
    lab, n = ndi.label(inf)
    if not n:
        return 0.0
    mayor = max(np.sum(lab == i) for i in range(1, n + 1))
    return float(mayor) / plano.size


def techo_sin_luz(img):
    """El 40 % superior casi entero una banda plana (>= 0,38) más oscura que 60."""
    import numpy as np
    g = _gris(img, (90, 160))
    sup = g[: int(160 * 0.4)]
    plano = float(np.mean(np.abs(np.diff(sup, axis=0)) < 3))
    return plano >= TECHO_BANDA and float(np.median(sup)) < TECHO_OSCURO


def suelo_vacio(img):
    """Textura de bordes de la franja inferior (desde 78 % del alto, a 216x384) < 0,35 de la del cuadro y desviación < 9."""
    import numpy as np
    g = _gris(img, (216, 384))
    gy, gx = np.gradient(g)
    borde = np.hypot(gx, gy)
    franja = borde[int(384 * 0.78):]
    rel = float(franja.mean() / max(borde.mean(), 1e-6))
    desv = float(g[int(384 * 0.78):].std())
    return rel < SUELO_RELATIVO and desv < SUELO_STD


def variedad(imgs):
    """Pares no contiguos con correlación de miniaturas grises 18x32 > 0,95; falla si son más de max(1; 15 % de pares)."""
    import numpy as np
    v = [_gris(i, (18, 32)).ravel() for i in imgs]
    malos = []
    for i in range(len(v)):
        for j in range(i + 2, len(v)):
            a, b = v[i] - v[i].mean(), v[j] - v[j].mean()
            d = math.sqrt(float((a * a).sum() * (b * b).sum())) or 1.0
            if float((a * b).sum()) / d > VARIEDAD_CORR:
                malos.append((i + 1, j + 1))
    pares = len(v) * (len(v) - 1) // 2 - max(0, len(v) - 1)
    return {"pares_malos": malos, "falla": len(malos) > max(1, 0.15 * max(pares, 1))}


def gate_stills(planos, carpeta, niveles=None, veredicto=None):
    """planos: [{id, set:{luz}, actores, camara:{tamano}}] y carpeta con shot_NN.png (o S01.png).
    Devuelve {pasa, fallos[], avisos[], medidas}."""
    carpeta = Path(carpeta)
    f, a, med = [], [], {}
    imgs = []
    for i, p in enumerate(planos, 1):
        cand = [carpeta / f"shot_{i:02d}.png", carpeta / f"{p['id']}.png", carpeta / f"shot_{i:02d}.jpg"]
        path = next((c for c in cand if c.exists()), None)
        if path is None:
            f.append(f"{p['id']}: falta el still")
            continue
        imgs.append(path)
        m50 = p50(path)
        med[p["id"]] = {"p50": round(m50, 1)}
        if niveles and p["set"]["luz"] in niveles:
            m50 *= luzmod.PARADA ** niveles[p["set"]["luz"]]
        lo, hi = luzmod.banda(p["set"].get("receta_luz") or p["set"]["luz"])
        if m50 < lo * (1 - TOPE_BAJO_BANDA):
            f.append(f"{p['id']}: p50 {m50:.0f} más de 10 % bajo su banda {lo}-{hi}")
        elif m50 > hi:
            a.append(f"{p['id']}: p50 {m50:.0f} sobre la banda {lo}-{hi}")
        if p["actores"]:
            am = area_muerta(path)
            med[p["id"]]["area_muerta"] = round(am, 3)
            if am > AREA_MUERTA_MAX:
                f.append(f"{p['id']}: área muerta {am:.0%} (> 22 %)")
            if techo_sin_luz(path):
                f.append(f"{p['id']}: techo sin luz")
            if p["camara"]["tamano"] >= 0.1 and suelo_vacio(path):
                f.append(f"{p['id']}: suelo vacío bajo la acción")
    if len(imgs) > 2:
        v = variedad(imgs)
        if v["falla"]:
            f.append(f"variedad: {len(v['pares_malos'])} pares casi iguales {v['pares_malos'][:5]}")
    if veredicto is not None:
        f += veredicto_fresco(veredicto, NOTA_STILLS, [p["id"] for p in planos])
    return {"pasa": not f, "fallos": f, "avisos": a, "medidas": med}


def veredicto_fresco(v, minimo, ids):
    """Revisor fresco: nota 1-10 por plano; topes duros ya aplicados por `tope_duro`. Falla si falta, es viejo o < mínimo."""
    f = []
    if not v:
        return ["no hay veredicto del revisor fresco más nuevo que los stills"]
    for i in ids:
        n = v.get("planos", {}).get(i, {}).get("nota")
        if n is None:
            f.append(f"{i}: sin nota del revisor")
        elif n < minimo:
            f.append(f"{i}: nota {n} < {minimo}")
    for ind, estado in v.get("indicaciones", {}).items():
        if not str(estado).startswith("hecho"):
            f.append(f"indicación {ind}: {estado}")
    return f


def tope_duro(nota, cartel_nombra=False, solo_cartel=False, set_ajeno=False, suelo_vacio_=False, quieto=False):
    """Aplica los topes duros del revisor: cartel que nombra o solo cartel <= 4; set ajeno <= 5; suelo vacío <= 6;
    nadie se mueve ni cambia de cara <= 6."""
    if cartel_nombra or solo_cartel:
        nota = min(nota, 4)
    if set_ajeno:
        nota = min(nota, 5)
    if suelo_vacio_ or quieto:
        nota = min(nota, 6)
    return nota


def avisos_cuadro(img):
    """Revisión de cuadros reales: blanco quemado >= 8 % y negro aplastado >= 4 %."""
    import numpy as np
    g = _gris(img)
    quemado = float((g >= 250).mean())
    negro = float((g <= 5).mean())
    return {"blanco_quemado": quemado >= BLANCO_QUEMADO_MAX, "negro_aplastado": negro >= NEGRO_APLASTADO_MAX,
            "quemado": round(quemado, 4), "negro": round(negro, 4)}


def gate_revision(planos, review_md, veredicto, cuadros_ok=True, minutos=None, piso=None):
    """Antes de `finish`: cada plano con su última línea pass/kept en REVIEW.md, veredicto más nuevo, notas >= 8,
    indicaciones hechas y minutos del agente sobre el piso."""
    f = []
    if not cuadros_ok:
        f.append("falta un cuadro")
    ultimo = {}
    for linea in str(review_md).splitlines():
        t = linea.split()
        if len(t) >= 3 and t[0].startswith("S"):
            ultimo[t[0]] = t[2].lower()
    for p in planos:
        if ultimo.get(p["id"]) not in ("pass", "kept"):
            f.append(f"{p['id']}: su última línea en REVIEW.md no es pass/kept")
    f += veredicto_fresco(veredicto, NOTA_CUADROS, [p["id"] for p in planos])
    if veredicto and veredicto.get("film", {}).get("nota", 0) < NOTA_FILM:
        f.append(f"film < {NOTA_FILM}")
    if piso is not None and minutos is not None and minutos < piso:
        f.append(f"minutos del agente {minutos:.0f} bajo el piso {piso:.0f}")
    return {"pasa": not f, "fallos": f}


def piso_trabajo_min(duracion_s):
    """180 min para ≥ 45 s; 180·s/45 por debajo; nunca menos de 20."""
    return 180.0 if duracion_s >= 45 else max(20.0, 180.0 * duracion_s / 45)


def minutos_contados(tramos):
    """Solo cuentan los tramos que terminan en un cambio de los archivos de trabajo, máx. 12 min por tramo."""
    return sum(min(12.0, t["min"]) for t in tramos if t.get("cambio"))


def estimado_agente_min(planos, lugares, rincones_extra=0, duracion_s=60):
    """40 + 3,5/plano + 25/lugar + 8/rincón extra, nunca bajo el piso."""
    return max(piso_trabajo_min(duracion_s), 40 + 3.5 * planos + 25 * lugares + 8 * rincones_extra)


def estimado_pc_min(planos, cuadros, rondas_stills=3, s_stills=13, render_min=0.0):
    """stills = planos x 13 s x 3 rondas + un render completo + 40 % de arreglos + acabado (3 min + cuadros/600)."""
    stills = planos * s_stills * rondas_stills / 60
    return round(stills + render_min * 1.4 + 3 + cuadros / 600, 1)


def topes_de_rondas(duracion_s):
    return {"stills": RONDAS["stills_60s"] if duracion_s > 40 else RONDAS["stills_40s"],
            "rerender": RONDAS["rerender_90s"] if duracion_s >= 90 else RONDAS["rerender"]}


# ───────── ocupación del sujeto y plano vacío (protocolo gemelo) ─────────
OCUPACION_MIN_PERSONAJE = 0.30   # plano con personaje: su alto ocupa >= 30 % del cuadro (medio/cerrado)
OCUPACION_MEDIA_MIN = 0.22       # media de la pieza (suyo: personaje a 30-50 % en medios, mayor en cerrados)
VACIO_LUMA = 40


def plano_vacio(img, check=None, espera_sujeto=True):
    """Un plano está vacío si su luma media < 40, o si se espera un sujeto y no hay figura ni objeto en cuadro
    y el área muerta supera el tope. `check` = shot_NN.check.json (figuras_en_cuadro)."""
    p = p50(img)
    if p < VACIO_LUMA:
        return True, f"luma {p:.0f} < {VACIO_LUMA}"
    if espera_sujeto and check is not None and check.get("figuras_en_cuadro", 1) == 0 and area_muerta(img) > AREA_MUERTA_MAX:
        return True, "sin figura en cuadro y área muerta alta"
    return False, ""


def ocupacion_sujeto(checks, planos=None):
    """Medidas de ocupación (alto del personaje principal / alto del cuadro). `checks` {id: check.json}; `planos` el short.json
    para saber cuáles esperan personaje. Devuelve {media, minimo, bajos:[id], sin_figura:[id]}."""
    vals, bajos, sin = [], [], []
    esperan = {p["id"] for p in (planos or []) if p.get("actores")} if planos else set(checks)
    for i, c in checks.items():
        if i not in esperan:
            continue
        o = c.get("ocupacion_sujeto", 0.0)
        if c.get("figuras_en_cuadro", 0) == 0:
            sin.append(i)
            continue
        vals.append(o)
        if o < OCUPACION_MIN_PERSONAJE * 0.5:
            bajos.append(i)
    media = round(sum(vals) / len(vals), 3) if vals else 0.0
    return {"media": media, "minimo": round(min(vals), 3) if vals else 0.0, "bajos": bajos, "sin_figura": sin,
            "pasa": media >= OCUPACION_MEDIA_MIN and not bajos and not sin}
