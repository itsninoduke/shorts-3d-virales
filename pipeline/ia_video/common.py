"""Contrato compartido de guion, biblia y montaje a 30 fps."""
import json
import math
import re
import subprocess
from pathlib import Path

FORMATS = ("micro-historia-3d", "micro-drama-cine")
STYLES = {
    FORMATS[0]: "3D animated feature film style, soft subsurface skin, big expressive eyes, warm cinematic lighting",
    FORMATS[1]: "35mm film, 1990s romantic drama, Kodak Portra grain, shallow depth of field",
}
FPS = 30
FADE = 6 / FPS
ROOT = Path(__file__).resolve().parents[2]
# Heurística explícita, ampliable; no pretende analizar semántica con un modelo.
ACTION = re.compile(r"\b(?:abre|abraza|agarra|alcanza|aparta|aprieta|arranca|ata|avanza|"
                    r"baja|bebe|busca|camina|cierra|coloca|corre|corta|deja|derrama|"
                    r"desata|desliza|devuelve|dobla|empuja|enciende|entrega|esconde|"
                    r"extiende|gira|golpea|guarda|intenta|lanza|levanta|limpia|mira|"
                    r"muerde|niega|ofrece|pega|persigue|pisa|pone|recoge|retira|rompe|"
                    r"saca|sacude|salta|señala|sirve|sopla|suelta|tapa|tira|toca|toma|vuelca)\b", re.I)


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_json(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def number(value, label, minimum=0):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < minimum:
        raise ValueError(f"{label}: se exige un número finito ≥ {minimum}")
    return float(value)


def text(value, label):
    if not isinstance(value, str) or not value.strip() or "\n" in value or "\r" in value:
        raise ValueError(f"{label}: se exige texto no vacío en una línea")
    return value


def local_path(base, relative):
    """Los recursos del short deben permanecer dentro de su carpeta."""
    text(relative, "ruta")
    path = (Path(base) / relative).resolve()
    if Path(relative).is_absolute() or not path.is_relative_to(Path(base).resolve()):
        raise ValueError(f"Ruta fuera del short: {relative}")
    return path


def clip_name(shot):
    """Un plano suelto usa clips/NN.mp4; los planos de una generación multi-plano comparten clips/G<n>.mp4."""
    if shot.get("clip_override"):  # plano regenerado aparte (p. ej. un plano con habla hecho desde su audio)
        return shot["clip_override"]
    return f"clips/{shot['generacion']}.mp4" if shot.get("generacion") else f"clips/{shot['plano']:02d}.mp4"


def generations(plan):
    """Lista ordenada de generaciones: id, planos, segundos solicitados y de montaje."""
    result, index = [], {}
    for shot in plan["planos"]:
        gid = shot.get("generacion") or f"S{shot['plano']:02d}"
        if gid not in index:
            index[gid] = {"id": gid, "planos": [], "multi": bool(shot.get("generacion"))}
            result.append(index[gid])
        index[gid]["planos"].append(shot)
    for gen in result:
        used = sum(s["duracion"] for s in gen["planos"])
        asked = max(s.get("duracion_generacion", s["duracion"] + s.get("recorte_inicio", 0)) for s in gen["planos"])
        gen["segundos_planos"] = round(used, 6)
        gen["segundos_solicitados"] = asked
        gen["clip"] = clip_name(gen["planos"][0])
    return result


def timeline(plan):
    result, end = [], 0.0
    for shot in plan["planos"]:
        start = end - (FADE if shot.get("transicion", "corte") == "fundido" else 0)
        end = start + shot["duracion"]
        result.append({"plano": shot["plano"], "inicio": round(start, 6), "fin": round(end, 6)})
    return result


def validate(plan, bible, base, estricto=True):
    """`estricto=False` solo para ejemplos antiguos sin tipo/ángulo/lugares suficientes; no lo uses en proyectos nuevos."""
    if not isinstance(plan, dict) or not isinstance(bible, dict):
        raise ValueError("planos.json y biblia.json deben ser objetos")
    fmt = plan.get("formato")
    if fmt not in FORMATS or bible.get("formato") != fmt:
        raise ValueError("Formato desconocido o distinto entre planos y biblia")
    if bible.get("estilo_global") != STYLES[fmt]:
        raise ValueError("La biblia debe conservar el estilo global del formato")
    text(plan.get("titulo_pie"), "titulo_pie")
    reference_paths = set()
    for kind in ("personajes", "lugares"):
        entries = bible.get(kind)
        if not isinstance(entries, dict) or not entries:
            raise ValueError(f"La biblia necesita {kind}")
        for key, entry in entries.items():
            if not isinstance(entry, dict):
                raise ValueError(f"{key}: ficha inválida")
            for field in (("edad", "rasgos", "ropa", "paleta", "descripcion_fija") if kind == "personajes"
                          else ("rasgos", "paleta", "descripcion_fija")):
                text(entry.get(field), f"{key}.{field}")
            reference = local_path(base, entry.get("referencia"))
            if reference in reference_paths:
                raise ValueError("Cada personaje y lugar necesita una ruta de referencia distinta")
            reference_paths.add(reference)
    for kind in ("extras", "props"):
        for key, entry in (bible.get(kind) or {}).items():
            if not isinstance(entry, dict):
                raise ValueError(f"{kind}.{key}: ficha inválida")
            text(entry.get("desc"), f"{kind}.{key}.desc")
            reference = local_path(base, entry.get("referencia"))
            if reference in reference_paths:
                raise ValueError("Cada extra y prop necesita una ruta de referencia distinta")
            reference_paths.add(reference)
    if estricto:
        from pipeline.ia_video.variedad_ia import check_biblia
        problems = check_biblia(bible)
        if problems:
            raise ValueError("; ".join(problems))
        for place in bible["lugares"].values():
            for angle in place["angulos"]:
                local_path(base, angle["referencia"])
    shots = plan.get("planos")
    if not isinstance(shots, list) or not 8 <= len(shots) <= 16:
        raise ValueError("Se exigen 8–16 planos")
    seen, phrases = set(), 0
    for i, shot in enumerate(shots, 1):
        if not isinstance(shot, dict) or type(shot.get("plano")) is not int or shot["plano"] != i:
            raise ValueError("Los planos deben numerarse 1, 2, 3… sin huecos")
        shortest = 1.3 if estricto else 2
        duration = number(shot.get("duracion"), f"Plano {i}: duración", shortest)
        if duration > 5 or abs(duration * FPS - round(duration * FPS)) > 1e-6:
            raise ValueError(f"Plano {i}: duración de {shortest:g}–5 s, múltiplo de 1/30 s")
        for field in ("accion", "camara", "emocion", "lugar", "arco"):
            text(shot.get(field), f"Plano {i}.{field}")
        if estricto:
            from pipeline.ia_video.variedad_ia import ANGULOS, CAMARAS, TIPOS
            for field, allowed in (("tipo", TIPOS), ("camara", CAMARAS), ("angulo", ANGULOS)):
                if shot.get(field) not in allowed:
                    raise ValueError(f"Plano {i}: `{field}` debe ser uno de {', '.join(allowed)}")
            if shot.get("continuidad", False) not in (True, False):
                raise ValueError(f"Plano {i}: `continuidad` es true o false")
            for field, source in (("extras", "extras"), ("props", "props")):
                for ident in shot.get(field, []):
                    if ident not in (bible.get(source) or {}):
                        raise ValueError(f"Plano {i}: {field} desconocido: {ident}")
            if shot.get("angulo_lugar") and shot["angulo_lugar"] not in [
                    a["id"] for a in bible["lugares"].get(shot["lugar"], {}).get("angulos", [])]:
                raise ValueError(f"Plano {i}: `angulo_lugar` no pertenece a la ficha del lugar {shot['lugar']}")
        if shot["arco"] not in ("gancho", "tension", "giro", "remate"):
            raise ValueError(f"Plano {i}: arco desconocido")
        if shot["lugar"] not in bible["lugares"]:
            raise ValueError(f"Plano {i}: lugar desconocido")
        people = shot.get("personajes")
        if not isinstance(people, list) or not people or any(not isinstance(p, str) or p not in bible["personajes"] for p in people):
            raise ValueError(f"Plano {i}: personajes desconocidos o vacíos")
        if len(people) != len(set(people)):
            raise ValueError(f"Plano {i}: personaje duplicado")
        seen.update(people)
        if not ACTION.search(shot["accion"]):
            raise ValueError(f"Plano {i}: escribe una acción visible en presente (ver common.ACTION)")
        if shot.get("transicion", "corte") not in ("corte", "fundido") or (i == 1 and shot.get("transicion") == "fundido"):
            raise ValueError(f"Plano {i}: transición inválida; el fundido entra desde el plano anterior")
        trim = number(shot.get("recorte_inicio", 0), "recorte_inicio")
        needed = duration + trim
        generated = number(shot.get("duracion_generacion", needed), "duracion_generacion", needed)
        if generated > 60:
            raise ValueError("duracion_generacion no debe superar 60 s")
        for cue in shot.get("dialogos", []):
            if not isinstance(cue, dict) or cue.get("personaje") not in people:
                raise ValueError(f"Plano {i}: hablante fuera del plano")
            line = text(cue.get("texto"), f"Plano {i}: diálogo")
            if not (line.startswith('"') and line.endswith('"')) or len(line.split()) > 20:
                raise ValueError(f"Plano {i}: diálogo de hasta 20 palabras entre comillas dobles")
            start = number(cue.get("inicio"), "inicio de diálogo")
            end = number(cue.get("fin"), "fin de diálogo")
            if not start < end <= duration:
                raise ValueError(f"Plano {i}: diálogo fuera del plano")
            phrases += max(1, len(re.findall(r"[.!?…]+", line)))
        if shot.get("voz"):
            local_path(base, shot["voz"])
    limit = 3 if estricto else 2
    if fmt == FORMATS[1] and not 1 <= len(seen) <= limit:
        raise ValueError(f"El micro-drama usa 1–{limit} personajes en total")
    if fmt == FORMATS[0] and phrases > 2:
        raise ValueError("La micro-historia 3D admite como máximo dos frases de diálogo")
    if shots[0]["arco"] != "gancho" or shots[-1]["arco"] != "remate":
        raise ValueError("El primer plano debe ser gancho y el último remate")
    arcs = [s["arco"] for s in shots]
    if "tension" not in arcs or "giro" not in arcs or not 0 < arcs.index("tension") < arcs.index("giro") < len(shots) - 1:
        raise ValueError("Orden requerido: gancho → tension → giro → remate")
    total = sum(s["duracion"] for s in shots)
    lowest = 25 if estricto else 30
    if not lowest <= total <= 60 or not lowest <= timeline(plan)[-1]["fin"] <= 60:
        raise ValueError(f"La historia debe durar {lowest}–60 s antes y después de los fundidos")
    if estricto:
        _validar_variedad_y_generaciones(plan, bible)
    return plan, bible


def _validar_variedad_y_generaciones(plan, bible):
    from pipeline.ia_video import variedad_ia as var
    shots = var.normalizar_planos(plan)
    errors, _ = var.check_plan(shots, plan["formato"])
    errors += var.check_lint(shots, plan["formato"], plan)
    groups = {}
    for shot in plan["planos"]:
        if shot.get("generacion") is not None:
            if not isinstance(shot["generacion"], str) or not re.fullmatch(r"G\d+", shot["generacion"]):
                raise ValueError(f"Plano {shot['plano']}: `generacion` tiene la forma G1, G2…")
            groups.setdefault(shot["generacion"], []).append(shot)
    generations = {}
    for gid, members in groups.items():
        offset = 0.0
        for shot in members:
            if abs(shot.get("recorte_inicio", 0) - offset) > 0.051:
                errors.append(f"Plano {shot['plano']}: en {gid} el `recorte_inicio` debe ser {offset:g} s "
                              "(suma de los planos anteriores de la misma generación)")
            offset += shot["duracion"]
        needed = {shot.get("duracion_generacion") for shot in members}
        if len(needed) != 1:
            errors.append(f"{gid}: todos sus planos comparten el mismo `duracion_generacion`")
        declared = needed.pop()
        generations[gid] = {"planos": [s["plano"] for s in members],
                            "segundos_generados": declared if declared is not None else math.ceil(offset)}
    errors += var.check_generaciones(plan["planos"], generations, plan.get("escena_prueba"), shots)
    if errors:
        raise ValueError("; ".join(dict.fromkeys(errors)))


def lufs_objetivo(plan):
    """Diana de loudness del formato del plan, leída del mismo sitio que mix y gates (registro.loudness)."""
    from pipeline.registro import get_format, loudness as _loudness
    return _loudness(get_format(plan["formato"]))


def load_project(base, estricto=True):
    base = Path(base)
    return validate(read_json(base / "planos.json"), read_json(base / "biblia.json"), base, estricto)


def run(command, **kwargs):
    kwargs.setdefault("timeout", 600)
    try:
        proc = subprocess.run([str(x) for x in command], capture_output=True, **kwargs)
    except subprocess.TimeoutExpired:
        raise ValueError(f"{command[0]} superó el tiempo máximo de ejecución") from None
    if proc.returncode:
        err = proc.stderr if isinstance(proc.stderr, str) else proc.stderr.decode(errors="replace")
        raise ValueError(f"{command[0]} falló: {err[-1800:]}")
    return proc


def probe(path):
    data = json.loads(run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", path]).stdout)
    return data


def loudness(path):
    result = run(["ffmpeg", "-hide_banner", "-i", path, "-vn", "-af",
                  "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"], text=True, encoding="utf-8", errors="replace")
    match = re.search(r'\{\s*"input_i".*?\}', result.stderr, re.S)
    if not match:
        raise ValueError("No se pudo medir LUFS: falta audio o loudnorm")
    return json.loads(match.group())
