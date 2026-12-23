"""Director de beats (diferencia 5): tablero.json + palabras.json -> short.json, determinista (semilla 7).

Cámara a dos velocidades (deriva casi quieta + UN movimiento que se posa en la palabra clave), escalera de
tamaños con lente/f/v/giro, cortes en la primera palabra, fundidos por conector y de igualación, viajes de 2-6
paradas, segundo encuadre automático en beats largos. Sin Blender.
"""
import math
import random
import re
import unicodedata

from . import actuacion, luz as luzmod

FPS = 30
CAMBIO_MIN = 1.6          # dos planos seguidos en el mismo lugar: tamaño x1,6+, ángulo 20°+ o sujeto distinto
ENCUADRE_MAX_S = 4.0
BEAT_LARGO_S = 3.5
COLA = 12                 # la imagen termina 0,3-0,5 s tras la última palabra
INCLINACION = 4

# clase: (tamaño ancho-de-cabeza/ancho-de-cuadro, lente mm, diafragma f, altura v, giro °)
ESCALERA = {
    "extra_ancho": (0.022, 24, 16, 0.60, 24), "ancho": (0.055, 26, 11, 0.60, 22),
    "medio_ancho": (0.095, 30, 8, 0.52, 18), "medio": (0.15, 35, 5.6, 0.42, 15),
    "medio_cerrado": (0.21, 40, 4.5, 0.39, 12), "cerrado": (0.30, 45, 4.0, 0.37, 9),
    "extra_cerrado": (0.40, 50, 3.5, 0.38, 6),
}
ORDEN = list(ESCALERA)

# movimiento: (escala final, cuadros, giro °)
MOVS = {"empuje": (1.35, 24, 0), "empuje_grande": (1.9, 22, 0), "alejar": (1 / 1.8, 25, 0),
        "arco": (1.3, 25, 8), "revelar_ancho": (0.25, 40, 0), "transferencia": (2.2, 20, 0), "reaccion": (1.45, 5, 0)}

# receta -> (clase, movimiento, fundido, accion_real, movimiento_actor)
RECETAS = {
    "presentacion": ("ancho", "empuje", "auto", False, None),
    "establecer": ("ancho", "empuje", "auto", False, None),
    "viaje": ("medio_ancho", "viaje", "auto", True, "caminar"),
    "lanzar": ("medio", "empuje", "seco", True, "lanzar"),
    "entregar": ("medio", "empuje", "auto", True, "llevar_objeto"),
    "deslizar": ("medio_ancho", "empuje", "auto", True, "paso_atras"),
    "transformar": ("medio", "empuje_grande", "auto", True, None),
    "volar": ("ancho", "alejar", "seco", True, None),
    "golpear_mesa": ("medio", "empuje", "seco", True, "golpe_mesa"),
    "caminar": ("medio_ancho", "empuje", "auto", True, "caminar"),
    "correr": ("medio_ancho", "empuje", "auto", True, "entrar_corriendo"),
    "explicar": ("medio", "empuje", "auto", False, "asentir"),
    "decir": ("medio_cerrado", None, "auto", False, "asentir"),
    "dos": ("medio", "arco", "auto", True, None),
    "burla": ("medio", "arco", "auto", True, "risa"),
    "pensar": ("medio_cerrado", "empuje", "auto", False, None),
    "reaccionar": ("medio_cerrado", "reaccion", "seco", True, "doble_toma"),
    "impacto": ("medio_ancho", "empuje_grande", "seco", True, "golpe_herramienta"),
    "revelar": ("medio", "alejar", "auto", True, None),
    "detalle": ("extra_cerrado", "empuje", "seco", False, None),
    "escalar": ("medio", "empuje", "auto", True, "trepar"),
    "subir": ("medio", "empuje", "auto", True, "trepar"),
    "lista": ("medio", "empuje", "auto", False, None),
    "pivote": ("medio_cerrado", "empuje_grande", "pivote", False, None),
    "remate": ("medio_cerrado", "empuje", "auto", True, None),
    "aereo": ("extra_ancho", "empuje", "auto", False, None),
    "ganar_perder": ("medio", "empuje", "auto", True, "levantarse"),
    "sentarse": ("medio", "empuje", "auto", True, "sentarse"),
    "conducir": ("medio_ancho", "empuje", "auto", True, None),
    "salir": ("medio_ancho", "empuje", "auto", True, "paso_atras"),
}
assert len(RECETAS) >= 28
CONECTORES_6 = {"entonces", "pero", "luego", "y", "finalmente"}
CONECTORES_9 = {"mientras"}
FRASES_9 = ("más tarde", "mas tarde")


def norm(s):
    s = unicodedata.normalize("NFD", s.lower())
    return re.sub(r"[^a-z0-9ñ ]", "", "".join(c for c in s if unicodedata.category(c) != "Mn")).strip()


def localizar(palabras, en, desde=0):
    """Índice de la primera palabra de `en` (2-4 primeras palabras del beat) a partir de `desde`."""
    toks = norm(en).split()
    ns = [norm(p["w"]) for p in palabras]
    for i in range(desde, len(ns) - len(toks) + 1):
        if ns[i:i + len(toks)] == toks:
            return i
    raise ValueError(f"el beat «{en}» no aparece en palabras.json a partir de la palabra {desde}")


def clase_mas(clase, n):
    return ORDEN[max(0, min(len(ORDEN) - 1, ORDEN.index(clase) + n))]


def camara_de(clase, giro_signo, mov, a, b, hit, tam_forzado=None):
    t, lente, f, v, giro = ESCALERA[clase]
    t = tam_forzado or t
    cam = {"clase": clase, "tamano": t, "lente": lente, "f": f, "v": v, "giro": giro * giro_signo,
           "inclinacion": INCLINACION, "deriva": round(1.02 + 0.02 * ((a // 7) % 2), 3), "mover": None}
    if mov and mov in MOVS:
        esc, dur, gir = MOVS[mov]
        dur = min(dur, max(5, hit - a))
        c1 = max(a + 1, min(hit, b))
        c0 = max(a, c1 - dur)
        cam["mover"] = {"nombre": mov, "c0": c0, "c1": c1, "escala": round(esc, 4), "giro_extra": gir * giro_signo,
                        "posa_en": c1}
        cam["tamano_final"] = round(t * esc, 4)
    return cam


def fundido_para(beat, palabras_beat, previo_cuadros, lugar_nuevo, luz_nueva, receta):
    """Cuadros del fundido de entrada (0 = corte seco)."""
    _, _, tipo, _, _ = RECETAS[receta]
    primera = norm(palabras_beat[0]) if palabras_beat else ""
    texto = norm(" ".join(palabras_beat[:2]))
    if beat.get("union") == "seco" or tipo == "seco" or receta in ("impacto", "reaccionar", "detalle"):
        return 0
    if receta == "pivote" or tipo == "pivote":
        return 10
    if lugar_nuevo or luz_nueva:
        return 9 if luz_nueva else 8
    if any(texto.startswith(norm(x)) for x in FRASES_9) or primera in CONECTORES_9:
        return 9
    if primera in CONECTORES_6 and previo_cuadros >= FPS:
        return 6
    return 0


def construir(tablero, palabras, nombre="short", fps=FPS, tier="balanced", lang="es"):
    rng = random.Random(tablero.get("semilla", 7))
    beats = tablero["beats"]
    cuadros_voz = palabras[-1]["f1"]
    total = cuadros_voz + COLA
    idx, starts = 0, []
    for b in beats:
        idx = localizar(palabras, b["en"], idx)
        w = palabras[idx]
        adel = 4 if b.get("cita") or b.get("receta") == "decir" else 0
        starts.append((idx, max(1, w["f0"] - adel)))
        idx += 1
    starts[0] = (starts[0][0], 1)
    planos, lugar_ant, luz_ant, signo, vistos, rincon_ant = [], None, None, 1, set(), None
    lugar_base = tablero.get("lugar", "lugar")
    for i, b in enumerate(beats):
        pi, F = starts[i]
        F_next = starts[i + 1][1] if i + 1 < len(beats) else total + 1
        receta = b.get("receta", "establecer")
        if receta not in RECETAS:
            raise ValueError(f"beat {i + 1}: receta «{receta}» desconocida")
        clase0, mov, _, accion, mov_actor = RECETAS[receta]
        lug, _, luzid = (b.get("lugar") or lugar_base).partition("/")
        luzid = b.get("luz") or luzid or luz_ant or "mediodia_postal"   # W72: la luz del beat manda sobre la del lugar
        fin_pal = starts[i + 1][0] if i + 1 < len(beats) else len(palabras)
        pals = [p["w"] for p in palabras[pi:fin_pal]]
        luz_t = luzmod.luz_por_palabra(pals) if tablero.get("luz_por_tiempo", True) else None
        if luz_t and luz_t != luz_ant and not b.get("luz"):
            luzid = luz_t
        luz_nueva = luz_ant is not None and luzid != luz_ant
        lugar_nuevo = lugar_ant is not None and lug != lugar_ant
        previo = (F - planos[-1]["a"]) if planos else 0
        n = 0 if i == 0 else fundido_para(b, pals, previo, lugar_nuevo, luz_nueva, receta)
        clase = b.get("clase") or clase0
        primera_vez = lug not in vistos
        if primera_vez:
            clase = "ancho" if ORDEN.index(clase) > ORDEN.index("ancho") else clase
        vistos.add(lug)
        if planos and not lugar_nuevo and not primera_vez:
            prev = planos[-1]["camara"]
            if (ESCALERA[clase][0] / max(prev["tamano"], 1e-6) < CAMBIO_MIN and
                    prev["tamano"] / ESCALERA[clase][0] < CAMBIO_MIN and b.get("quien") == planos[-1].get("_quien")):
                clase = clase_mas(clase, 2 if ORDEN.index(clase) < 3 else -2)
        signo = -signo
        a = 1 if not planos else planos[-1]["b"] + 1 - n
        b_fin = F_next - 1 + (n_next(beats, i, starts, palabras, tablero) // 2 if i + 1 < len(beats) else 0)
        b_fin = min(b_fin, total)
        hit = _cuadro_clave(b, palabras, pi, fin_pal, F)
        enc = max(1, math.ceil(((b_fin - a + 1) / fps) / (BEAT_LARGO_S if b_fin - a + 1 > BEAT_LARGO_S * fps else 99)))
        cam = camara_de(clase, signo, None if receta == "decir" else b.get("mov", mov), a, b_fin, hit,
                        b.get("tamano") if isinstance(b.get("tamano"), (int, float)) else None)
        if receta == "viaje" or b.get("paradas"):
            paradas = b.get("paradas") or [{"tamano": 0.055}, {"tamano": 0.15}, {"tamano": 0.3}]
            if not 2 <= len(paradas) <= 6:
                raise ValueError(f"beat {i + 1}: un viaje lleva 2-6 paradas")
            if (b_fin - a + 1) / fps > 10:
                raise ValueError(f"beat {i + 1}: un viaje dura como mucho 10 s")
            cam["paradas"] = paradas
            cam["viaje"] = True
        extras = []
        if enc > 1 and not cam.get("viaje"):
            seg = (b_fin - a + 1) // enc
            for k in range(1, enc):
                extras.append({"c": a + k * seg, "clase": clase_mas(clase, 1 if k % 2 else -1)})
        cuad = actuacion.cuadro_beat(palabras[pi]["f0"], rng)
        actores = []
        for q in b.get("quien", []):
            acto = {"id": q, "en": (b.get("pos") or {}).get(q), "mover": (b.get("mover") or {}).get(q), "beats": [{"c": cuad["beat"], "pose": b.get("pose", "pie"), "cara": b.get("cara", "sonrisa"),
                                         "cara_c": cuad["cara"], "mirada": b.get("mirada")}]}
            if mov_actor and mov_actor in actuacion.MOVIMIENTOS and q == b["quien"][0]:
                acto["movimiento"] = actuacion.ventanas(mov_actor, max(hit, cuad["beat"]))
            if receta == "decir":
                acto["hablar"] = [[F, b_fin]]
            actores.append(acto)
        plano = {"id": f"S{i + 1:02d}", "a": a, "b": b_fin, "beat": i + 1, "receta": receta, "en": b["en"],
                 "set": {"lugar": lug, "rincon": b.get("rincon", "principal"), "luz": luzid,
                         "receta_luz": luzid, "vista_nueva": primera_vez or lugar_nuevo or b.get("vista_nueva", False) or (b.get("rincon", "principal") != rincon_ant and rincon_ant is not None)},
                 "actores": actores, "camara": cam, "encuadres_extra": extras, "hit": hit,
                 "entrada": {"fundido": n, "igualacion": bool(n) and not lugar_nuevo and not luz_nueva,
                             "tipo": "igualacion" if n and not lugar_nuevo and not luz_nueva else ("corte" if not n else "fundido")},
                 "accion_real": accion or bool(b.get("accion")), "presentacion": primera_vez,
                 "gag": bool(b.get("gag")), "muestra": b.get("muestra"), "clave": b.get("clave"),
                 "objetos": b.get("objetos", []), "efectos": ([b["efecto"]] if b.get("efecto") else []),
                 "cartel": b.get("cartel"), "sfx": b.get("sfx", []), "primer_plano_objeto": receta == "detalle" or bool(b.get("objeto")),
                 "vehiculo": b.get("vehiculo"), "variante": b.get("variante"), "objetivo": b.get("objetivo"),
                 "lluvia": b.get("lluvia", False), "rayos": b.get("rayos", False), "sostiene": b.get("sostiene"), "desplaza_m": max(b.get("desplaza_m", 0.8 if mov_actor in ("caminar", "entrar_corriendo", "lanzar") else 0), _dist(b.get("vehiculo")), *[_dist({"desde": v[0], "hasta": v[-1]}) for v in (b.get("mover") or {}).values()]),
                 "_quien": b.get("quien")}
        if luz_nueva:
            plano["cambio_luz"] = {"a": luzid, "cuadros": 9, "por_palabra": bool(luz_t)}
        planos.append(plano)
        lugar_ant, luz_ant, rincon_ant = lug, luzid, b.get("rincon", "principal")
    for p in planos:
        p.pop("_quien", None)
    return {"nombre": nombre, "fps": fps, "cuadros": total, "tier": tier, "lang": lang, "mundos": 1,
            "reparto": tablero.get("reparto", {}), "semilla": tablero.get("semilla", 7), "planos": planos}


def _dist(v):
    if not isinstance(v, dict) or "desde" not in v or "hasta" not in v:
        return 0.0
    return math.dist(v["desde"], v["hasta"])


def n_next(beats, i, starts, palabras, tablero):
    """Fundido del plano siguiente (para extender el plano actual la mitad)."""
    if i + 1 >= len(beats):
        return 0
    nb = beats[i + 1]
    j, _ = starts[i + 1]
    fin = starts[i + 2][0] if i + 2 < len(beats) else len(palabras)
    pals = [p["w"] for p in palabras[j:fin]]
    receta = nb.get("receta", "establecer")
    lug = (nb.get("lugar") or tablero.get("lugar", "lugar")).partition("/")[0]
    lug0 = (beats[i].get("lugar") or tablero.get("lugar", "lugar")).partition("/")[0]
    previo = starts[i + 1][1] - starts[i][1]
    return fundido_para(nb, pals, previo, lug != lug0, False, receta)


def _cuadro_clave(b, palabras, pi, fin, F):
    clave = norm(b.get("clave", "")) if b.get("clave") else None
    if clave:
        for p in palabras[pi:fin]:
            if norm(p["w"]) == clave:
                return p["f0"]
    return min(palabras[min(pi + 2, len(palabras) - 1)]["f0"], F + 20)


def desde_archivos(tablero_json, palabras_json, salida=None, **kw):
    import json
    from pathlib import Path
    t = json.loads(Path(tablero_json).read_text(encoding="utf-8"))
    w = json.loads(Path(palabras_json).read_text(encoding="utf-8"))
    plan = construir(t, w, **kw)
    if salida:
        Path(salida).write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
    return plan


def check(plan):
    """ERR/WARN del plan: cubre 1..cuadros, `a` siguiente = b+1 o b-n+1, beats dentro del plano, tamaños."""
    errs, warns = [], []
    ps = plan["planos"]
    if ps and ps[0]["a"] != 1:
        errs.append("el primer plano debe empezar en el cuadro 1")
    if ps and ps[-1]["b"] < plan["cuadros"]:
        errs.append("los planos no cubren todo el film")
    for p, q in zip(ps, ps[1:]):
        n = q["entrada"]["fundido"]
        esperado = p["b"] - n + 1 if n else p["b"] + 1
        if q["a"] != esperado:
            errs.append(f"{q['id']}: a={q['a']} y se esperaba {esperado}")
    for p in ps:
        if p["b"] < p["a"]:
            errs.append(f"{p['id']}: b < a")
        for ac in p["actores"]:
            for bt in ac["beats"]:
                if not p["a"] - 12 <= bt["c"] <= p["b"]:
                    warns.append(f"{p['id']}: beat de {ac['id']} fuera del plano")
        if (p["b"] - p["a"] + 1) / plan["fps"] > ENCUADRE_MAX_S and not p["encuadres_extra"] and not p["camara"].get("viaje"):
            warns.append(f"{p['id']}: un encuadre dura más de {ENCUADRE_MAX_S} s")
    return {"errores": errs, "avisos": warns}
