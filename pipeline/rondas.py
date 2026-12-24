"""QA por rondas con autocorrección (W11).

Flujo (revisión por rondas):
  stills/frames -> hoja numerada -> revisor FRESCO (otra sesión, nunca quien hizo el short) -> lista de defectos
  obligatoria -> parche solo de los planos marcados -> re-render de esos planos -> 2.ª ronda -> gate.

Reglas en código:
- Nota 1-10 por plano y por la película. Umbral: stills >= 7; frames reales (etapa `review`) >= 8 por plano y >= 8 en
  la película (3d-animado: 8,5). Un plano bajo el umbral EXIGE una línea `fix` concreta.
- Topes duros: cartel que nombra a una persona o plano de solo cartel -> 4; decorado ajeno -> 5; quinto inferior de
  suelo vacío -> 6; nadie se mueve -> 6. El código recorta la nota; nunca la sube.
- Ronda 2+: un plano que los arreglos no tocaron conserva su nota anterior salvo que haya empeorado.
- Máximo 2 rondas de revisor por etapa; arreglos con re-render: 2 (3 desde 90 s). Bajo la barra siempre FALLA.
  Rehacer con cuadros distintos concede una ronda más. Solo la persona dueña del canal puede aceptar una
  nota baja con motivo; un agente nunca lo hace por su cuenta. Se conserva `--una-ronda-mas`.
- Veredicto final: una vez por película, sin ronda de arreglos nueva (`final: true`); exige todos los cuadros.
- Piso de trabajo: 180 min desde 45 s (180 x segundos / 45 por debajo, nunca menos de 20); solo cuentan los minutos
  en que la película cambió. Es un AVISO salvo `--exigir-piso`.
"""
import hashlib
import json
import os
import random
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

ETAPAS = ("stills", "review")
UMBRAL = {"stills": 7.0, "review": 8.0}
UMBRAL_PELICULA = 8.0
UMBRAL_FORMATO = {"3d-animado": 8.5}           # el 3d-animado exige más (plan maestro, W11)
TOPES = {"solo_cartel": 4, "nombra_persona": 4, "decorado_ajeno": 5, "suelo_vacio": 6, "quieto": 6}
RONDAS_REVISOR = 2
ARREGLOS = 2
ARREGLOS_LARGO = 3                              # películas de 90 s o más
TIMEOUT_S = 900


# ------------------------------------------------------------------ estado
def _ruta(short):
    return Path(short) / "qa_rondas.json"


def cargar(short):
    p = _ruta(short)
    estado = json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {"version": 1, "etapas": {}, "ab": []}
    for etapa in estado.setdefault("etapas", {}):
        _etapa(estado, etapa)
    return estado


def guardar(short, estado):
    _ruta(short).write_text(json.dumps(estado, ensure_ascii=False, indent=2), encoding="utf-8")


def _etapa(estado, etapa):
    if etapa not in ETAPAS:
        raise ValueError(f"Etapa inválida: {etapa}")
    e = estado.setdefault("etapas", {}).setdefault(etapa, {})
    for k, v in {"rondas": [], "parches": [], "arreglos": 0, "final": None, "extra": 0,
                 "extra_rehacer": 0, "rehechos": [], "rehacer_pendiente": None,
                 "parches_revisados": 0, "aceptaciones": []}.items():
        e.setdefault(k, v)
    return e


def _tope_revisor(e):
    return RONDAS_REVISOR + e["extra"] + e["extra_rehacer"]


def _formato(short):
    m = Path(short) / "meta.json"
    return json.loads(m.read_text(encoding="utf-8")).get("formato", "low-poly") if m.is_file() else "low-poly"


def umbrales(short, etapa):
    fmt = _formato(short)
    plano = max(UMBRAL[etapa], UMBRAL_FORMATO.get(fmt, 0)) if etapa == "review" else UMBRAL[etapa]
    return plano, max(UMBRAL_PELICULA, UMBRAL_FORMATO.get(fmt, 0))


def duracion(short):
    shots = Path(short) / "shots.json"
    if shots.is_file():
        s = json.loads(shots.read_text(encoding="utf-8"))
        if s:
            return float(s[-1].get("end_s", 0))
    return 0.0


def tope_arreglos(short):
    return (ARREGLOS_LARGO if duracion(short) >= 90 else ARREGLOS) + _etapa_extra(short)


def _etapa_extra(short):
    return sum(e.get("extra", 0) for e in cargar(short)["etapas"].values())


def ids_planos(short):
    shots = Path(short) / "shots.json"
    if shots.is_file():
        return [int(s.get("id", i + 1)) for i, s in enumerate(json.loads(shots.read_text(encoding="utf-8")))]
    plan = Path(short) / "plan.json"
    if plan.is_file():
        d = json.loads(plan.read_text(encoding="utf-8"))
        d = d["planos"] if isinstance(d, dict) else d
        return [int(s.get("n", s.get("id", i + 1))) for i, s in enumerate(d)]
    raise ValueError(f"{short}: no hay shots.json ni plan.json")


# ------------------------------------------------------------------ imágenes y hoja
def cuadros_por_plano(short, etapa):
    """{id: ruta}. stills/ en `stills`; un cuadro del centro de cada plano de frames/ en `review`."""
    short = Path(short)
    ids = ids_planos(short)
    out = {}
    if etapa == "stills":
        for p in sorted((short / "stills").glob("*.png")) + sorted((short / "stills").glob("*.jpg")):
            digits = re.findall(r"\d+", p.stem)
            if digits:
                out[int(digits[-1])] = p
        return {i: out[i] for i in ids if i in out}
    frames = {int(re.findall(r"\d+", p.stem)[-1]): p for p in (short / "frames").glob("frame_*.png")}
    shots = json.loads((short / "shots.json").read_text(encoding="utf-8")) if (short / "shots.json").is_file() else []
    for i, s in enumerate(shots):
        a, b = s.get("start_frame"), s.get("end_frame")
        if a and b and frames:
            mid = (a + b) // 2
            hit = min(frames, key=lambda n: abs(n - mid))
            if a - 1 <= hit <= b + 1:
                out[int(s.get("id", i + 1))] = frames[hit]
    return out


def hoja_numerada(short, etapa, salida=None):
    import contacto
    imgs = cuadros_por_plano(short, etapa)
    salida = Path(salida or Path(short) / "qa_rondas" / f"hoja_{etapa}.jpg")
    salida.parent.mkdir(parents=True, exist_ok=True)
    ids = ids_planos(short)
    items = [{"imagen": imgs.get(i), "etiqueta": f"plano {i}", "ok": i in imgs} for i in ids]
    contacto.hoja(items, salida)
    return salida


def exigir_cuadros(short, etapa):
    faltan = [i for i in ids_planos(short) if i not in cuadros_por_plano(short, etapa)]
    if faltan:
        raise ValueError(f"Faltan los cuadros {'reales' if etapa == 'review' else 'de preview'} de los planos {faltan}; "
                         "termina el render antes de pedir la revisión")


def _archivos_cuadros(short, etapa):
    """Todos los cuadros de cada plano: una modificación fuera del centro también cuenta."""
    imgs = cuadros_por_plano(short, etapa)
    if etapa == "stills":
        return {i: [p] for i, p in imgs.items()}
    frames = sorted((Path(short) / "frames").glob("frame_*.png"))
    numerados = [(int(re.findall(r"\d+", p.stem)[-1]), p) for p in frames]
    shots = json.loads((Path(short) / "shots.json").read_text(encoding="utf-8"))
    return {int(s.get("id", i)): [p for n, p in numerados
                                  if s.get("start_frame", 0) <= n <= s.get("end_frame", 0)]
            or ([imgs[int(s.get("id", i))]] if int(s.get("id", i)) in imgs else [])
            for i, s in enumerate(shots, 1)}


def _hashes_cuadros(short, etapa):
    hashes = {}
    for pid, archivos in _archivos_cuadros(short, etapa).items():
        if archivos:
            h = hashlib.sha256()
            for p in archivos:
                h.update(hashlib.sha256(p.read_bytes()).digest())
            hashes[str(pid)] = h.hexdigest()
    return hashes


def _cambio_desde(short, etapa, pid, veredicto, hashes):
    anterior = veredicto.get("hashes", {}).get(str(pid))
    if anterior is not None:
        return hashes.get(str(pid)) != anterior
    # Compatibilidad con rondas anteriores a las huellas de contenido.
    fecha = datetime.fromisoformat(veredicto["fecha"])
    if fecha.tzinfo is None:
        fecha = fecha.replace(tzinfo=timezone.utc)
    return any(p.stat().st_mtime > fecha.timestamp() for p in _archivos_cuadros(short, etapa).get(pid, []))


def _identidad(veredicto):
    return hashlib.sha256(json.dumps(veredicto, sort_keys=True).encode()).hexdigest()


def _critic_veredicto(short):
    p = Path(short) / ".gates" / "critic.json"
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None


def _marcados(short, etapa, e, ids):
    ultimo = e["final"] or (e["rondas"][-1] if e["rondas"] else None)
    if not ultimo:
        raise ValueError("Aún no hay veredicto de revisor")
    ids = sorted(set(int(i) for i in ids))
    marcados, _ = defectos_abiertos(short, etapa, ultimo)
    permitidos = {d["plano"] for d in marcados}
    if not ids or set(ids) - permitidos:
        raise ValueError(f"Solo se admiten planos que el último revisor marcó: {sorted(permitidos)}")
    exigir_cuadros(short, etapa)
    return ultimo, ids, _hashes_cuadros(short, etapa)


def rehacer(short, etapa, ids):
    """Registra una nueva puesta en escena ya renderizada y concede UNA ronda más."""
    estado = cargar(short)
    e = _etapa(estado, etapa)
    ultimo, ids, hashes = _marcados(short, etapa, e, ids)
    if e["rehacer_pendiente"]:
        raise ValueError("Ya hay planos rehechos pendientes: pide su ronda de revisor antes de registrar otro rehacer")
    sin_cambio = [i for i in ids if not _cambio_desde(short, etapa, i, ultimo, hashes)]
    if sin_cambio:
        raise ValueError(f"Rehacer rechazado: no cambió el contenido de los cuadros de los planos {sin_cambio}")
    registro = {"fecha": datetime.now(timezone.utc).isoformat(), "planos": ids,
                "veredicto": _identidad(ultimo), "hashes": {str(i): hashes[str(i)] for i in ids}}
    e["rehechos"].append(registro)
    e["rehacer_pendiente"] = registro
    e["extra_rehacer"] += 1
    guardar(short, estado)
    return registro


def aceptar_bajo_barra(short, etapa, ids, motivo):
    """Solo la persona dueña del canal decide esto; un agente nunca lo usa por su cuenta."""
    motivo = (motivo or "").strip()
    if len(motivo) < 15:
        raise ValueError("La aceptación humana exige un motivo de al menos 15 caracteres")
    estado = cargar(short)
    e = _etapa(estado, etapa)
    ultimo, ids, hashes = _marcados(short, etapa, e, ids)
    if any(_cambio_desde(short, etapa, i, ultimo, hashes) for i in ids):
        raise ValueError("Los cuadros cambiaron desde el último veredicto: pide una revisión antes de aceptar")
    registro = {"fecha": datetime.now(timezone.utc).isoformat(), "planos": ids, "motivo": motivo,
                "notas": {str(i): ultimo["shots"][str(i)]["score"] for i in ids},
                "hashes": {str(i): hashes[str(i)] for i in ids}, "veredicto": _identidad(ultimo),
                "critic_veredicto": _critic_veredicto(short)}
    e["aceptaciones"].append(registro)
    guardar(short, estado)
    return registro


def aceptados_bajo_barra(short, etapa):
    """Aceptaciones vigentes, vinculadas a los cuadros y al último veredicto."""
    e = cargar(short)["etapas"].get(etapa)
    if not e or not e["aceptaciones"]:
        return []
    ultimo = e["final"] or (e["rondas"][-1] if e["rondas"] else None)
    if not ultimo:
        return []
    hashes = _hashes_cuadros(short, etapa)
    abiertos, _ = defectos_abiertos(short, etapa, ultimo)
    bajos = {d["plano"] for d in abiertos}
    aceptados = {}
    for a in e["aceptaciones"]:
        if (a.get("anulada") or a["veredicto"] != _identidad(ultimo)
                or a.get("critic_veredicto") != _critic_veredicto(short)):
            continue
        for i in a["planos"]:
            if i in bajos and hashes.get(str(i)) == a["hashes"].get(str(i)):
                aceptados[i] = {"plano": i, "score": a["notas"][str(i)], "motivo": a["motivo"],
                                "fecha": a["fecha"], "etapa": etapa}
    return [aceptados[i] for i in sorted(aceptados)]


def invalidar_aceptaciones(short, etapa):
    """Un veredicto nuevo del critic también revoca las decisiones anteriores, sin borrar su historial."""
    estado = cargar(short)
    e = estado["etapas"].get(etapa)
    if e and e["aceptaciones"]:
        for a in e["aceptaciones"]:
            a.setdefault("anulada", datetime.now(timezone.utc).isoformat())
        guardar(short, estado)


# ------------------------------------------------------------------ veredicto
def aplicar_topes(score, flags):
    tope = min([TOPES[f] for f in (flags or []) if f in TOPES], default=None)
    return min(score, tope) if tope is not None else score


def validar(short, etapa, v, ronda, previo=None, tocados=(), final=False):
    """Normaliza y valida un veredicto. Devuelve (veredicto, avisos). Lanza ValueError si está mal formado."""
    if not isinstance(v, dict) or not isinstance(v.get("shots"), dict):
        raise ValueError("El veredicto debe traer `shots` con una nota por plano")
    plano_min, _ = umbrales(short, etapa)
    ids = ids_planos(short)
    avisos, shots = [], {}
    for pid in ids:
        e = v["shots"].get(f"S{pid:02d}") or v["shots"].get(str(pid))
        if e is None:
            raise ValueError(f"El revisor no puntuó el plano {pid}")
        try:
            score = float(e["score"])
        except (KeyError, TypeError, ValueError):
            raise ValueError(f"Plano {pid}: nota inválida")
        if not 1 <= score <= 10:
            raise ValueError(f"Plano {pid}: la nota debe estar entre 1 y 10")
        flags = [f for f in e.get("flags", []) if f in TOPES]
        topada = aplicar_topes(score, flags)
        if topada < score:
            avisos.append(f"Plano {pid}: nota {score:g} recortada a {topada:g} por tope duro ({', '.join(flags)})")
        score = topada
        if previo and not final:
            antes = previo["shots"].get(str(pid), {}).get("score")
            if antes is not None and pid not in tocados and score > antes:
                avisos.append(f"Plano {pid}: no registraste arreglo y subió de {antes:g} a {score:g}; se mantiene {antes:g}. "
                              f"Si sí lo arreglaste, antes de pedir la ronda registra el arreglo: "
                              f"`studio.py auditar {Path(short).name} --etapa {etapa} --parchear {pid}` (solo vale para planos bajo la barra)")
                score = antes
        fix = (e.get("fix") or "").strip()
        if score < plano_min and not fix and not final:
            raise ValueError(f"Plano {pid}: nota {score:g} bajo {plano_min:g} y sin `fix` concreto (la lista de defectos es obligatoria)")
        shots[str(pid)] = {"score": score, "fix": fix, "flags": flags}
    film = v.get("film") or {}
    try:
        fscore = float(film["score"])
    except (KeyError, TypeError, ValueError):
        raise ValueError("Falta la nota de la película (`film.score`)")
    out = {"stage": etapa, "by": v.get("by", "revisor fresco"), "ronda": ronda, "final": bool(final),
           "fecha": datetime.now(timezone.utc).isoformat(), "shots": shots,
           "film": {"score": fscore, "notes": film.get("notes", "")}, "places": v.get("places", {}),
           "pointers": v.get("pointers", {}), "top3": v.get("top3", [])}
    return out, avisos


def defectos_abiertos(short, etapa, v):
    plano_min, film_min = umbrales(short, etapa)
    abiertos = [{"plano": int(k), "score": s["score"], "fix": s["fix"]} for k, s in v["shots"].items() if s["score"] < plano_min]
    return abiertos, v["film"]["score"] < film_min


def registrar(short, etapa, veredicto, final=False):
    """Guarda una ronda. Rechaza al pasar el tope de rondas (la ronda final no cuenta)."""
    if etapa not in ETAPAS:
        raise ValueError(f"Etapa inválida: {etapa}")
    if (veredicto.get("by") or "").lower().startswith(("claude principal", "main", "yo")):
        raise ValueError("El veredicto debe venir de un revisor fresco, no de quien hizo el short")
    exigir_cuadros(short, etapa)
    estado = cargar(short)
    e = _etapa(estado, etapa)
    if final:
        if e["final"]:
            raise ValueError("El veredicto final ya se dio (una vez por película)")
    elif len(e["rondas"]) >= _tope_revisor(e):
        raise ValueError(f"Tope de {_tope_revisor(e)} rondas de revisor en {etapa}: bajo la barra sigue FALLA. "
                         "Rehaz el plano desde cero y registra --rehacer, o quítalo del guion. "
                         "Solo tú puedes pedir --una-ronda-mas")
    previo = e["final"] or (e["rondas"][-1] if e["rondas"] else None)
    tocados = {i for parche in e["parches"][e["parches_revisados"]:] for i in parche}
    pendiente = e["rehacer_pendiente"]
    if pendiente:
        hashes = _hashes_cuadros(short, etapa)
        if any(not _cambio_desde(short, etapa, i, previo, hashes) for i in pendiente["planos"]):
            raise ValueError("Los planos rehechos volvieron al contenido del último veredicto: rehazlos antes de revisar")
        tocados.update(pendiente["planos"])
    ronda = len(e["rondas"]) + (0 if final else 1)
    v, avisos = validar(short, etapa, veredicto, ronda, previo, tocados, final)
    v["hashes"] = _hashes_cuadros(short, etapa)
    if final:
        e["final"] = v
    else:
        e["rondas"].append(v)
        e["final"] = None
    e["parches_revisados"] = len(e["parches"])
    e["rehacer_pendiente"] = None
    guardar(short, estado)
    out = Path(short) / "qa_rondas"
    out.mkdir(exist_ok=True)
    (out / f"{etapa}_{'final' if final else 'r' + str(ronda)}.json").write_text(json.dumps(v, ensure_ascii=False, indent=2), encoding="utf-8")
    return v, avisos


def parchear(short, etapa, ids):
    """Registra los planos que se arreglan. Solo se permiten los que el último revisor marcó."""
    estado = cargar(short)
    e = _etapa(estado, etapa)
    if not e["rondas"]:
        raise ValueError("Aún no hay veredicto de revisor")
    marcados, _ = defectos_abiertos(short, etapa, e["rondas"][-1])
    ok = {d["plano"] for d in marcados}
    ajenos = [i for i in ids if i not in ok]
    if ajenos:
        raise ValueError(f"Solo se parchean los planos que el revisor marcó {sorted(ok)}; no toques {ajenos}")
    if e["arreglos"] >= tope_arreglos(short):
        raise ValueError(f"Tope de {tope_arreglos(short)} rondas de arreglo con re-render: bajo la barra sigue FALLA. "
                         "Rehaz el plano desde cero y registra --rehacer, o quítalo del guion")
    e["arreglos"] += 1
    e["parches"].append(sorted(ids))
    guardar(short, estado)
    return e["arreglos"]


def una_ronda_mas(short, etapa):
    estado = cargar(short)
    _etapa(estado, etapa)["extra"] += 1
    guardar(short, estado)


# ------------------------------------------------------------------ gate
def minutos_de_trabajo(short):
    """Minutos distintos en los que algún archivo de la película cambió (esperar o renderizar no cuenta por sí solo)."""
    short = Path(short)
    ignorar = {"qa_rondas.json", "qa_rondas", ".gates", "gates", "render.log", "frames", "clay", "preview", "benchmark"}
    mins = set()
    for p in short.rglob("*"):
        if p.is_file() and not (set(p.relative_to(short).parts) & ignorar):
            mins.add(int(p.stat().st_mtime // 60))
    return len(mins)


def piso_minutos(segundos):
    return 180 if segundos >= 45 else max(20, round(180 * segundos / 45))


def desactualizada(short, etapa, v):
    """Motivos por los que una revisión ya no vale: otra lista de planos o cuadros distintos de los que vio el revisor."""
    ids = ids_planos(short)
    if {int(k) for k in v["shots"]} != set(ids):
        return ["cambió la lista de planos después de la revisión"]
    if not v.get("hashes"):         # rondas anteriores a las huellas de contenido: no hay con qué comparar
        return []
    hashes = _hashes_cuadros(short, etapa)
    faltan = [i for i in ids if str(i) not in hashes]
    otros = [i for i in ids if str(i) in hashes and hashes[str(i)] != v["hashes"].get(str(i))]
    return ([f"faltan los cuadros de los planos {faltan}"] if faltan else []) + \
           ([f"los cuadros de los planos {otros} cambiaron después de la revisión"] if otros else [])


def gate(short, etapa, exigir_piso=False):
    """(pasa, lineas). Bajo la barra siempre FALLA, salvo aceptación humana vigente por plano."""
    estado = cargar(short)
    e = estado["etapas"].get(etapa)
    L = []
    if not e or not e["rondas"]:
        return False, [f"FALLA {etapa}: aún no hay veredicto de revisor (auditar {Path(short).name} --etapa {etapa} --revisor)"]
    ultimo = e["final"] or e["rondas"][-1]
    vieja = desactualizada(short, etapa, ultimo) if etapa == "review" else []
    if vieja:
        return False, [f"FALLA {etapa}: {m}. Repite la revisión (auditar {Path(short).name} --etapa {etapa} --revisor)" for m in vieja]
    plano_min, film_min = umbrales(short, etapa)
    abiertos, film_bajo = defectos_abiertos(short, etapa, ultimo)
    topes = len(e["rondas"]) >= _tope_revisor(e) or e["arreglos"] >= tope_arreglos(short) or bool(e["final"])
    aceptados = {a["plano"]: a for a in aceptados_bajo_barra(short, etapa)}
    ok = not film_bajo
    for d in abiertos:
        pid = d["plano"]
        if pid in aceptados:
            L.append(f"ACEPTADO plano {pid}: {d['score']:g} < {plano_min:g} — {aceptados[pid]['motivo']}")
            continue
        salida = (f". Se acabaron las rondas: rehaz el plano desde cero (otra puesta en escena) y márcalo "
                  f"con --rehacer {pid}, o quítalo del guion." if topes else "")
        L.append(f"FALLA plano {pid}: {d['score']:g} < {plano_min:g} — {d['fix'] or 'sin arreglo indicado'}{salida}")
        ok = False
    if film_bajo:
        L.append(f"FALLA película: {ultimo['film']['score']:g} < {film_min:g}")
    if ok and not abiertos and not film_bajo:
        L.append(f"VEREDICTO {etapa}: PASA. Todos los planos >= {plano_min:g} y la película >= {film_min:g} (ronda {ultimo['ronda']}).")
    elif ok:
        L.append(f"VEREDICTO {etapa}: PASA CON {len(aceptados)} PLANO(S) BAJO LA BARRA, aceptados por ti.")
    else:
        L.append(f"VEREDICTO {etapa}: FALLA.")
    if etapa == "stills" and ok:
        import clay
        clay.sellar_stills(short, ultimo["ronda"])   # puerta del clay: stills revisados y sin cambios después
    if ok:
        nombre = Path(short).name
        sig = (f"`studio.py storyboard {nombre}`, luego `studio.py clay {nombre}` y `studio.py aprobar {nombre}`"
               if etapa == "stills" else f"`studio.py audio {nombre}`, `armar`, `qa` y `final`")
        L.append(f"Siguiente: {sig}.")
    seg = duracion(short)
    piso, hecho = piso_minutos(seg), minutos_de_trabajo(short)
    if hecho < piso:
        L.append(f"{'FALLA' if exigir_piso else 'AVISO'} piso de trabajo: {hecho} min con cambios de {piso} (solo cuentan los minutos en que la película cambió)")
        ok = ok and not exigir_piso
    return ok, L


# ------------------------------------------------------------------ brief del revisor
def brief(short, etapa, ronda, final=False):
    short = Path(short)
    plano_min, film_min = umbrales(short, etapa)
    shots = json.loads((short / "shots.json").read_text(encoding="utf-8")) if (short / "shots.json").is_file() else []
    voz = {}
    try:
        import critic
        voz = critic.shot_info(short)
    except Exception:
        pass
    imgs = cuadros_por_plano(short, etapa)
    lineas = []
    for i, s in enumerate(shots, 1):
        pid = int(s.get("id", i))
        lineas.append(f"- S{pid:02d} ({imgs.get(pid, 'SIN CUADRO')}): debe mostrar «{s.get('description', '')}»; voz: «{voz.get(pid, {}).get('texto', '')}»")
    previo = ""
    if ronda > 1 and not final:
        previo = ("\nEs una SEGUNDA ronda: lee el veredicto anterior (qa_rondas/ en la carpeta). Un plano que los arreglos no tocaron "
                  "conserva su nota salvo que haya empeorado. Juzga los planos arreglados contra las líneas `fix` de la primera "
                  "ronda; no inventes gustos nuevos.\n")
        e = cargar(short)["etapas"].get(etapa, {})
        rehechos = (e.get("rehacer_pendiente") or {}).get("planos", [])
        if rehechos:
            previo += (f"Planos REHECHOS desde cero: {rehechos}. Puntúalos de nuevo por lo que muestran ahora; "
                       "los demás conservan su nota salvo que hayan empeorado o tengan un arreglo registrado.\n")
    cabeza = ("RONDA FINAL, solo veredicto: nada va a cambiar. Puntúa lo que HAY en los cuadros ahora, cada plano y la película, "
              "en el mismo JSON y con `\"final\": true`. No hacen falta líneas `fix`.\n" if final else "")
    return f"""Eres el revisor de un short vertical ({_formato(short)}) que NO hiciste. Sé el amigo estricto que dice la verdad:
alguien lo va a subir. Abre CADA imagen con Read (etapa: {etapa}; {'cuadros reales del render' if etapa == 'review' else 'stills de preview'}).
Hoja numerada: {short / 'qa_rondas' / f'hoja_{etapa}.jpg'}
{cabeza}{previo}
Planos:
{chr(10).join(lineas)}

## Puntúa cada plano de 1 a 10
- 10: podría estar en un corto animado de primera: lugar con profundidad y luz propia, actuación clara, la cámara cae en la palabra clave.
- 8: bueno, solo detalles (un objeto algo fuera de sitio, una cara algo pequeña).
- 7: aceptable en stills, falta pulido.
- 5-6: flojo: cuadro plano o vacío, decorado genérico que finge ser otro lugar, gente quieta, la acción de las palabras no se ve.
- 1-4: roto: ilegible, cortado por el borde, caras perdidas, lugar equivocado, plano que es solo un cartel.
Topes duros (márcalos en `flags`): `solo_cartel` o `nombra_persona` -> máx 4; `decorado_ajeno` -> máx 5; `suelo_vacio` (quinto inferior vacío bajo la acción) -> máx 6; `quieto` (nadie se mueve ni cambia de cara) -> máx 6.
Umbral: cada plano >= {plano_min:g}; película >= {film_min:g}. TODO plano bajo el umbral lleva un `fix` concreto
(cámara, objeto, luz, pose o el lugar, con las palabras del plan). Nunca subas una nota porque el arreglo fue difícil.
También juzga la película (¿se creen los lugares?, ¿se entiende sin carteles?, ¿volverías a verla?), los lugares, la continuidad
y cada punto pedido por el alumno (`pointers.json`, si existe): "hecho - <dónde>" o "falta - <por qué>".

Responde SOLO con este JSON (sin texto antes ni después):
{{"stage": "{etapa}", "by": "revisor fresco", {'"final": true, ' if final else ''}"shots": {{"S01": {{"score": 7, "flags": [], "fix": "el borde del mostrador corta la cara: cámara 15 grados a la izquierda"}}}},
 "film": {{"score": 7, "notes": "..."}}, "places": {{}}, "pointers": {{}}, "top3": ["...", "...", "..."]}}
"""


def revisor_auto(short, etapa, ronda, final=False):
    """Lanza el revisor fresco (`claude -p`, solo Read). Devuelve el JSON del veredicto o None."""
    from claude_cli import buscar_claude
    claude = buscar_claude()
    if not claude:
        raise ValueError("No encuentro `claude` en el PATH; pasa un veredicto con --veredicto archivo.json")
    short = Path(short)
    hoja_numerada(short, etapa)
    p = brief(short, etapa, ronda, final)
    r = subprocess.run([claude, "-p", "--tools", "Read", "--allowedTools", "Read", "--add-dir", str(short.resolve()),
                        "--output-format", "text", "--no-session-persistence", "--strict-mcp-config"],
                       input=p, capture_output=True, text=True, timeout=TIMEOUT_S, cwd=str(short.resolve()), encoding="utf-8", errors="replace")
    if r.returncode:
        raise ValueError("El revisor falló: " + (r.stderr or r.stdout)[:300])
    out = r.stdout.strip()
    try:
        return json.loads(out[out.index("{"):out.rindex("}") + 1])
    except ValueError:
        raise ValueError("No pude leer el JSON del revisor: " + out[:300])


# ------------------------------------------------------------------ geometría y A/B
def defecto_geometrico(prop, mano, tol=0.05):
    """True si el prop (x, y, z) está fuera de tolerancia respecto de la mano (un prop 1 unidad sobre la mano es defecto)."""
    return sum((a - b) ** 2 for a, b in zip(prop, mano)) ** 0.5 > tol


def ab_ciego(carpeta_a, carpeta_b, salida, semilla=None):
    """Hoja A/B a ciegas: por plano, X e Y al azar; la clave queda aparte. Devuelve (hoja, clave)."""
    import contacto
    a = {int(re.findall(r"\d+", p.stem)[-1]): p for p in sorted(Path(carpeta_a).glob("*.[pj][np]g"))}
    b = {int(re.findall(r"\d+", p.stem)[-1]): p for p in sorted(Path(carpeta_b).glob("*.[pj][np]g"))}
    rnd = random.Random(semilla)
    items, clave = [], {}
    for i in sorted(set(a) & set(b)):
        x_es_a = rnd.random() < 0.5
        clave[str(i)] = {"X": "A" if x_es_a else "B", "Y": "B" if x_es_a else "A"}
        items.append({"imagen": a[i] if x_es_a else b[i], "etiqueta": f"plano {i} X", "ok": True})
        items.append({"imagen": b[i] if x_es_a else a[i], "etiqueta": f"plano {i} Y", "ok": True})
    salida = Path(salida)
    salida.mkdir(parents=True, exist_ok=True)
    contacto.hoja(items, salida / "ab_hoja.jpg", cols=2)
    (salida / "ab_clave.json").write_text(json.dumps(clave, indent=2), encoding="utf-8")
    return salida / "ab_hoja.jpg", clave


def ab_resolver(clave, elecciones):
    """elecciones {plano: 'X'|'Y'} -> {'A': n, 'B': n}."""
    t = {"A": 0, "B": 0}
    for p, ch in elecciones.items():
        t[clave[str(p)][ch]] += 1
    return t


# ------------------------------------------------------------------ bucle guiado
def bucle(short, etapa, rondas, obtener, parche=None, rerender=None):
    """Bucle de autocorrección con los topes del código.

    obtener(ronda) -> veredicto (revisor fresco; nunca quien arregla). parche(abiertos) arregla SOLO esos planos
    (lo hace el agente que armó el short, con las líneas `fix`). rerender(ids) vuelve a generar esos planos.
    Devuelve (pasa, lineas_de_gate, rondas_usadas). Se detiene sin defectos, al tope de rondas o si no hay `parche`.
    """
    usadas = 0
    for _ in range(rondas):
        estado = cargar(short)
        e = _etapa(estado, etapa)
        if len(e["rondas"]) >= _tope_revisor(e):
            break
        ronda = len(e["rondas"]) + 1
        v, _avisos = registrar(short, etapa, obtener(ronda))
        usadas += 1
        abiertos, film_bajo = defectos_abiertos(short, etapa, v)
        if not abiertos and not film_bajo:
            break
        e = cargar(short)["etapas"][etapa]
        if not parche or len(e["rondas"]) >= _tope_revisor(e):
            break  # sin quien arregle, o ya no cabe otra ronda: el gate sigue bloqueando
        ids = sorted(d["plano"] for d in abiertos)
        if not ids:
            break  # solo la película está baja: no hay plano que parchear
        parchear(short, etapa, ids)
        parche(abiertos)
        if rerender:
            rerender(ids)
    ok, lineas = gate(short, etapa)
    return ok, lineas, usadas


def critic_aceptado(short):
    """Solo permite la excepción con aceptación humana vigente y sin otros defectos abiertos."""
    try:
        e = cargar(short)["etapas"].get("stills")
        aceptados = aceptados_bajo_barra(short, "stills")
        if not e or not aceptados:
            return False
        ultimo = e["final"] or e["rondas"][-1]
        abiertos, film_bajo = defectos_abiertos(short, "stills", ultimo)
        return not film_bajo and {d["plano"] for d in abiertos} <= {a["plano"] for a in aceptados}
    except (OSError, ValueError, KeyError):
        return False
