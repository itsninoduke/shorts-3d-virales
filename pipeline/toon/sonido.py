"""Sonido (diferencia 8): plan de efectos literales, niveles por categoría y reglas de mezcla de la especificación.

Enganche W06: la mezcla real (ffmpeg) la hace el módulo de audio; este módulo escribe `sonido.json` y calcula los
niveles. Sin ducking: cada sonido mantiene un nivel de principio a fin.
"""
import math
import random

FPS = 30
MUSICA_DB = -18.0           # bajo la voz (RMS de 50 ms de ambos); -15 es el tope alto
MUSICA_TOPE_ALTO = -15.0
AMB_LU = -14.0


def _audio_cartoon():
    """Dianas del cartoon: las declara pipeline/formatos/cartoon.json (clave audio), igual que mix y gates."""
    import sys
    from pathlib import Path
    aqui = str(Path(__file__).resolve().parents[1])
    if aqui not in sys.path:
        sys.path.insert(0, aqui)
    from registro import get_format
    return get_format("cartoon")["audio"]


_AUDIO = _audio_cartoon()
VOZ_LUFS = float(_AUDIO["voz_lufs"])
MASTER_LUFS, MASTER_TP = float(_AUDIO["target_lufs"]), float(_AUDIO["tp_max_db"])
SFX_MIN_POR_MIN, SFX_MAX_POR_MIN = 15, 30
CATEGORIA_DB = {"impacto": 0, "vehiculo": 0, "herramienta": -1, "explosion": 3, "whoosh": -5, "cartoon": -4, "foley": -7}
MOTOR_DB = -1
PAN_PANTALLA, PAN_FUERA, PAN_TOPE = 0.3, 0.5, 0.6
DISTANCIA = {"cerca": (2, 0.0, None), "media": (6, -4.5, 7000), "lejos": (28, -10.5, 5000)}
ESPACIOS = ("abierto", "calle", "oficina", "garaje", "coche", "noche", "mina", "sala")
REVERB_EXPLOSION_DB = -6
REVERB_HEROE_DB = {"sala": 3, "garaje": 3, "mina": 3}
CAPA_TELEFONO_DB = -8
FOLEY_PASO_ALTO = 80
MAX_HEROES_POR_HUECO = 2
SUBE_AMB_ANTES_S = 0.25
AMB_ENTRA_ANTES_S, AMB_SALE_S = 0.4, 0.1
LOOP_FUNDIDO_S = 1.5
VARIACION = {"semitonos": 0.6, "db": 1.5, "ventana_s": 10}

# acción del plano -> (nombre del sonido, categoría, ajuste dB)
ACCIONES = {
    "choque": ("choque", "impacto", 0), "explosion": ("explosion", "explosion", 0), "humo": ("humo", "foley", 0),
    "sacudida": ("golpe_sordo", "impacto", -2), "caida": ("caida", "impacto", -1), "susto": ("susto_corto", "cartoon", 0),
    "pasos": ("pasos", "foley", 0), "carrera": ("pasos_corriendo", "foley", 0), "hachazo": ("hachazo", "herramienta", 0),
    "martillazo": ("martillazo", "herramienta", 0), "apisonar": ("pala_tierra", "herramienta", -2),
    "billetes": ("billetes", "foley", 0), "puerta": ("puerta", "foley", 0), "derrape": ("derrape", "vehiculo", 0),
    "motor": ("motor", "vehiculo", MOTOR_DB), "arbol_cayendo": ("arbol_cayendo", "impacto", 1),
    "caja_registradora": ("caja_registradora", "cartoon", -1), "lluvia": ("lluvia", "foley", 0),
    "limpiaparabrisas": ("limpiaparabrisas", "foley", 0), "tapacubos": ("tapacubos_rodando", "foley", 0),
}
LARGO = {"motor", "lluvia", "limpiaparabrisas", "billetes_vuelan"}  # van como tramo de ambiente
PROHIBIDOS = ("riser", "stinger", "boing", "risas", "publico")
AMBIENTE_LUGAR = {"interior": "tono_sala", "exterior": "pueblo"}


def pan(x=None, fuera=False, lado=1):
    """Paneo de potencia constante: en pantalla x 0-1 -> (x-0,5)*0,6; fuera de pantalla ±0,5; tope ±0,6."""
    if fuera or x is None:
        v = PAN_FUERA * lado
    else:
        v = (x - 0.5) * 0.6
    return max(-PAN_TOPE, min(PAN_TOPE, round(v, 3)))


def ganancias_pan(p):
    ang = (p + 1) * math.pi / 4
    return math.cos(ang), math.sin(ang)  # potencia constante


def distancia(metros):
    if metros <= 2:
        return DISTANCIA["cerca"]
    return DISTANCIA["media"] if metros <= 6 else DISTANCIA["lejos"]


def nivel_efecto(pico_voz_db, categoria, ajuste=0.0):
    """Pico de 50 ms al nivel de la voz + categoría + ajuste del efecto."""
    return round(pico_voz_db + CATEGORIA_DB[categoria] + ajuste, 2)


def variacion(n_repeticion, rng):
    """Repeticiones dentro de 10 s varían ±0,6 semitonos y ±1,5 dB."""
    if n_repeticion == 0:
        return {"semitonos": 0.0, "db": 0.0}
    return {"semitonos": round(rng.uniform(-VARIACION["semitonos"], VARIACION["semitonos"]), 2),
            "db": round(rng.uniform(-VARIACION["db"], VARIACION["db"]), 2)}


def baja_por_voz(pico_en_palabra, db_bajo_voz_1_4k, heroe=False, categoria="foley"):
    """La voz manda: un efecto no héroe que cae en una palabra y queda a < 6 dB de la voz baja 3 dB (5 si la supera);
    choques y explosiones solo 3 dB y solo si superan la voz. Devuelve dB a restar (>= 0)."""
    if heroe or not pico_en_palabra:
        return 0.0
    if categoria in ("impacto", "explosion"):
        return 3.0 if db_bajo_voz_1_4k < 0 else 0.0
    if db_bajo_voz_1_4k < 0:
        return 5.0
    return 3.0 if db_bajo_voz_1_4k < 6 else 0.0


def rescate_telefono(db_bajo_resto_en_telefono):
    """Un efecto que en teléfono (400 Hz-6 kHz) queda > 6 dB bajo lo demás sube hasta 4 dB."""
    return min(4.0, db_bajo_resto_en_telefono - 6) if db_bajo_resto_en_telefono > 6 else 0.0


def efectos_de_plano(plan, rng=None):
    """Efectos automáticos desde el plan: uno literal por cada acción visible, en el cuadro en que PEGA."""
    rng = rng or random.Random(plan.get("semilla", 7))
    ef, ultimo = [], {}
    for p in plan["planos"]:
        hit = p.get("hit", p["a"])
        claves = list(p.get("sfx", []))
        for e in p.get("efectos", []):
            claves.append(e)
        fuertes = {k for k in claves if ACCIONES.get(k, ("", "foley", 0))[1] in ("impacto", "herramienta", "explosion", "vehiculo")}
        if p["receta"] in ("lanzar", "golpear_mesa", "impacto") and not fuertes:
            claves.append("martillazo" if p["receta"] == "golpear_mesa" else "choque")
        if p.get("entrada", {}).get("fundido"):
            claves.append("whoosh")
        if p["camara"].get("mover") and p["camara"]["mover"]["nombre"] in ("empuje_grande", "transferencia", "arco"):
            claves.append("whoosh")
        if p.get("vehiculo"):
            claves.append("motor")
        for ac in p.get("actores", []):
            mv = ac.get("movimiento", {}).get("nombre")
            if mv == "entrar_corriendo":
                claves += ["carrera", "derrape"]
            elif mv == "golpe_herramienta":
                claves.append("hachazo")
        for k in claves:
            nombre, cat, adj = ACCIONES.get(k, (k, "whoosh" if k == "whoosh" else "foley", 0))
            if any(x in nombre for x in PROHIBIDOS):
                continue
            n = sum(1 for c0 in ultimo.get(nombre, []) if hit - c0 < VARIACION["ventana_s"] * FPS)
            ultimo.setdefault(nombre, []).append(hit)
            ef.append({"c": hit, "nombre": nombre, "categoria": cat, "db": nivel_efecto(0.0, cat, adj),
                       "por_que": f"{p['id']} {k}", "heroe": False, "alinear": "golpe" if cat in ("impacto", "explosion", "herramienta") else "pico",
                       "tramo": k in LARGO, "var": variacion(n, rng)})
    ef.sort(key=lambda e: e["c"])
    return ef


def marcar_heroes(efectos, max_heroes=3):
    """El agente marca 1-3 héroes: los más fuertes de la historia."""
    orden = sorted((e for e in efectos if e["categoria"] in ("explosion", "impacto")), key=lambda e: -e["db"])
    for e in orden[:max_heroes]:
        e["heroe"] = True
    return efectos


def plan_sonido(plan, lugares=None, musica="bajo_caminante", espacio_por_lugar=None):
    """sonido.json: cama única a -18 dB sin ducking, ambiente por lugar a -14 LU, efectos literales."""
    lugares = lugares or {}
    amb, prev = [], None
    for p in plan["planos"]:
        lug = p["set"]["lugar"]
        if lug != prev:
            tipo = lugares.get(lug, {}).get("sobre", "exterior")
            if amb:
                amb[-1]["c1"] = p["a"] + int(AMB_SALE_S * FPS)
            amb.append({"c0": max(1, p["a"] - int(AMB_ENTRA_ANTES_S * FPS)), "c1": plan["cuadros"],
                        "nombre": AMBIENTE_LUGAR.get(tipo, "pueblo"), "db": AMB_LU, "fundido": "potencia_constante",
                        "lugar": lug})
            prev = lug
    efectos = marcar_heroes(efectos_de_plano(plan))
    esp = espacio_por_lugar or {}
    for e in efectos:
        e["espacio"] = esp.get(e.get("lugar"), "abierto")
    return {"amb_lu": AMB_LU, "sfx_db": 0, "musica": musica, "musica_db": MUSICA_DB, "musica_inicio": 1,
            "ducking": False, "ambiente": amb, "efectos": efectos, "espacial": True,
            "master": {"lufs": MASTER_LUFS, "true_peak": MASTER_TP}, "voz_lufs": VOZ_LUFS,
            "capa_telefono_db": CAPA_TELEFONO_DB}


def validar(sonido, duracion_s):
    """Errores del plan de sonido contra la especificación."""
    errs = []
    if sonido.get("ducking"):
        errs.append("la música no lleva ducking")
    if not MUSICA_DB - 3 <= sonido["musica_db"] <= MUSICA_TOPE_ALTO:
        errs.append(f"música a {sonido['musica_db']} dB (debe estar cerca de -18 y nunca sobre -15)")
    por_min = len(sonido["efectos"]) / max(duracion_s / 60, 1e-6)
    if not SFX_MIN_POR_MIN <= por_min <= SFX_MAX_POR_MIN * 1.2:
        errs.append(f"{por_min:.0f} efectos/min (objetivo {SFX_MIN_POR_MIN}-{SFX_MAX_POR_MIN})")
    if not 1 <= sum(1 for e in sonido["efectos"] if e.get("heroe")) <= 3:
        errs.append("marca de 1 a 3 efectos héroe")
    if sonido["master"]["lufs"] != MASTER_LUFS or sonido["master"]["true_peak"] != MASTER_TP:
        errs.append("máster fuera de -15 LUFS / -1 dBTP")
    return errs


def qa_audio(perdida_mono_db, voz_sobre_resto_db_por_ventana, pct_min=0.85):
    """Pérdida a mono <= 1,5 dB; voz >= 10 dB sobre lo demás en 1-4 kHz en el 85 % de las ventanas de 400 ms."""
    ok_ventanas = sum(1 for v in voz_sobre_resto_db_por_ventana if v >= 10) / max(1, len(voz_sobre_resto_db_por_ventana))
    fallos = []
    if perdida_mono_db > 1.5:
        fallos.append(f"pérdida a mono {perdida_mono_db:.2f} dB (> 1,5)")
    if ok_ventanas < pct_min:
        fallos.append(f"voz ≥ 10 dB sobre el resto en {ok_ventanas:.0%} de ventanas (mín. 85 %)")
    return {"pasa": not fallos, "fallos": fallos, "ventanas_ok": round(ok_ventanas, 3)}
