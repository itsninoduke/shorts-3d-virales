#!/usr/bin/env python3
"""Prompts y estimación locales. No genera imágenes ni consume créditos.

Un prompt de video por GENERACIÓN (un clip de Seedance con varios planos y sus cortes dentro), con la anatomía
de la skill `director-cinematico` (secciones SCENE CONTEXT … POSITIVE CONSTRAINTS). Sin tope de palabras: el
tope de 120 palabras del primer flujo fue parte del fallo del micro-drama del 16-dic. Si `qa_prompt.py` de
`director-cinematico` está instalado, cada prompt largo pasa por él; si no, se avisa y se sigue.

Lee de la biblia: `estilo_prompt`, `operador`, `luz_60_30_10`, `negativos`, `angulos` de cada lugar, `props`,
`extras`. El prompt va en inglés; las descripciones de la biblia y los diálogos entran tal cual (verbatim).
"""
import argparse
import math
import os
import subprocess
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from pipeline.ia_video.common import generations, load_project, local_path, number, read_json, write_json
from pipeline.ia_video.guion import check_sync

PRICES = Path(__file__).with_name("precios.json")
QA_PROMPT = Path.home() / ".claude/skills/director-cinematico/scripts/qa_prompt.py"
MIN_PALABRAS = 1400  # mínimo que exige qa_prompt.py a un prompt de director-cinematico

TAMANO = {"general": "WIDE", "medio": "MEDIUM", "primer_plano": "CLOSE-UP", "inserto": "INSERT",
          "contraplano": "REVERSE MEDIUM CLOSE-UP", "pov": "POV"}
LENTE = {"general": "28mm", "medio": "35mm", "primer_plano": "85mm", "inserto": "50mm",
         "contraplano": "85mm", "pov": "24mm"}
CAMARA = {"fija": "locked off on sticks with tripod weight, no drift",
          "travelling": "a smooth lateral tracking move at a walking pace",
          "paneo": "a slow pan from a fixed position, the head turning with the action",
          "dolly": "a slow dolly push along the lens axis",
          "orbita": "a slow orbit around the subject at constant distance",
          "mano": "soft handheld that breathes with the action, never shaky"}
ANGULO = {"normal": "eye level", "picado": "high angle looking down", "contrapicado": "low angle looking up",
          "cenital": "overhead top-down", "holandes": "a slight dutch tilt"}


def sentence(value):
    value = " ".join(str(value).split())
    return value if value.endswith((".", "!", "?", "…", '"')) else value + "."


def token(kind, key, entry=None):
    """Token de referencia del prompt: el `element` de la biblia si existe, o uno derivado."""
    name = (entry or {}).get("element") or f"{kind}_{key}_v1"
    return "@" + name


def angle_of(shot, bible):
    angles = bible["lugares"][shot["lugar"]]["angulos"]
    return next((a for a in angles if a["id"] == shot.get("angulo_lugar")), angles[0])


def refs_for(shots, bible):
    """Referencias usadas por esos planos: personajes y extras (hoja), ángulos de lugar y props."""
    found = {}
    for shot in shots:
        for p in shot["personajes"]:
            found.setdefault(bible["personajes"][p]["referencia"], {
                "tipo": "personaje", "id": p, "ficha": bible["personajes"][p], "token": token("char", p, bible["personajes"][p])})
        for e in shot.get("extras", []):
            entry = bible["extras"][e]
            found.setdefault(entry["referencia"], {"tipo": "extra", "id": e, "ficha": entry, "token": token("char", e, entry)})
        angle = angle_of(shot, bible)
        found.setdefault(angle["referencia"], {"tipo": "lugar", "id": angle["id"], "lugar": shot["lugar"], "ficha": angle,
                                              "token": token("loc", angle["id"], angle)})
        for pr in shot.get("props", []):
            entry = bible["props"][pr]
            found.setdefault(entry["referencia"], {"tipo": "prop", "id": pr, "ficha": entry, "token": token("prop", pr, entry)})
    return found


def bible_refs(bible):
    """Todas las referencias que declara la biblia (se generan aunque un plano aún no las use)."""
    found = {}
    for key, entry in bible["personajes"].items():
        found[entry["referencia"]] = {"tipo": "personaje", "id": key, "ficha": entry, "token": token("char", key, entry)}
    for key, entry in (bible.get("extras") or {}).items():
        found[entry["referencia"]] = {"tipo": "extra", "id": key, "ficha": entry, "token": token("char", key, entry)}
    for place, entry in bible["lugares"].items():
        for angle in entry["angulos"]:
            found[angle["referencia"]] = {"tipo": "lugar", "id": angle["id"], "lugar": place, "ficha": angle,
                                         "token": token("loc", angle["id"], angle)}
    for key, entry in (bible.get("props") or {}).items():
        found[entry["referencia"]] = {"tipo": "prop", "id": key, "ficha": entry, "token": token("prop", key, entry)}
    return found


def style(bible):
    return bible.get("estilo_prompt") or bible["estilo_global"]


def description(ref, bible):
    f = ref["ficha"]
    if ref["tipo"] == "personaje":
        return sentence(f.get("descripcion_en") or f"{f['descripcion_fija']} Clothing: {f['ropa']}. Build and face: {f['rasgos']}")
    if ref["tipo"] == "extra":
        return sentence(f["desc"])
    if ref["tipo"] == "prop":
        return sentence(f["desc"])
    place = bible["lugares"][ref["lugar"]]
    return sentence(f"{place['descripcion_fija']} This reference is the angle «{f['desc']}»")


def image_prompt(shot, bible, refs):
    angle = angle_of(shot, bible)
    people = " ".join(description(r, bible) for r in refs.values() if r["tipo"] in ("personaje", "extra"))
    props = " ".join(description(r, bible) for r in refs.values() if r["tipo"] == "prop")
    return (f"{style(bible)}. First frame of shot {shot['plano']}, vertical 9:16. "
            f"Framing: {TAMANO[shot['tipo']]} ({shot.get('lente') or LENTE[shot['tipo']]}), {ANGULO[shot['angulo']]}. "
            f"Location, from this angle: {sentence(bible['lugares'][shot['lugar']]['descripcion_fija'])} {sentence(angle['desc'])} "
            f"{people} {props} Moment: {sentence(shot['accion'])} Emotion: {shot['emocion']}. "
            f"{bible.get('negativos', 'no text, no logos, no subtitles, no watermark')}. "
            "A NEW composition, not a copy of any other shot's frame.").replace("  ", " ")


def shot_lines(gen, bible):
    """Tramos de ACTION TIMING en el reloj de la generación; el último llega hasta los segundos generados."""
    lines, t, shots = [], 0.0, gen["planos"]
    for i, shot in enumerate(shots):
        end = gen["segundos_solicitados"] if i == len(shots) - 1 else round(t + shot["duracion"], 3)
        lens = shot.get("lente") or LENTE[shot["tipo"]]
        refs = [token("char", p, bible["personajes"][p]) for p in shot["personajes"]]
        angle = angle_of(shot, bible)
        spoken = ""
        for cue in shot.get("dialogos", []):
            who = token("char", cue["personaje"], bible["personajes"][cue["personaje"]])
            spoken += f" LINE — {who} ({shot['emocion']}, natural, in character): {cue['texto']}"
        if not spoken:
            spoken = " NO line."
        lines.append(f"{t:.1f}–{end:.1f}s — SHOT {i + 1} {TAMANO[shot['tipo']]} ({lens}) — Camera: {CAMARA[shot['camara']]}"
                     f"{', ' + sentence(shot['encuadre']).rstrip('.') if shot.get('encuadre') else ''}. "
                     f"ACTION: {sentence(shot['accion'])}{spoken}  [BG: {token('loc', angle['id'], angle)}]"
                     + (" HARD CUT." if i < len(shots) - 1 else ""))
        t = end
    return lines


def video_prompt(gen, bible, refs):
    shots, n = gen["planos"], len(gen["planos"])
    total = gen["segundos_solicitados"]
    places = list(dict.fromkeys(s["lugar"] for s in shots))
    chars = [r for r in refs.values() if r["tipo"] in ("personaje", "extra")]
    first = shots[0]
    cuts, t = [], 0.0
    for shot in shots[:-1]:
        t += shot["duracion"]
        cuts.append(f"{t:.1f}s")
    voices = {cue["personaje"] for s in shots for cue in s.get("dialogos", [])}
    luz = bible.get("luz_60_30_10") or "Dominant ~60% the main palette of the place; secondary ~30% the characters' clothing; accent ~10% one warm detail."
    operador = bible.get("operador") or {}
    negativos = bible.get("negativos", "no text, no logos, no subtitles, no watermark")
    people_count = len([r for r in chars])
    out = []
    # SCENE CONTEXT
    story = " ".join(f"In shot {i + 1} ({s['arco']}): {sentence(s['accion'])}" for i, s in enumerate(shots))
    out += ["SCENE CONTEXT",
            f"Generation {gen['id']} of a vertical micro-story, {total:g} seconds, {n} shot{'s' if n > 1 else ''}. "
            f"Location: {', '.join(bible['lugares'][p]['descripcion_fija'].rstrip('.') for p in places)}. {story} "
            "Everything outside the frame stays outside: no extra people, no crowd, nothing the viewer is not meant to see. "
            "The story is told with objects, glances and timing, not with explanation.", ""]
    out += ["SHOT JOB", f"Land the {first['arco']} beat cleanly — {first['emocion']} — and make every cut feel like a film edit: "
            f"{n} distinct set-up{'s' if n > 1 else ''} ({', '.join(TAMANO[s['tipo']].lower() for s in shots)}), never the same frame twice.", ""]
    # ACTIVE REFERENCES (+ CHARACTER ACTING como línea)
    out.append("ACTIVE REFERENCES")
    for ref in refs.values():
        role = ("Controls identity, face, hair and wardrobe only; not pose, camera angle or lighting." if ref["tipo"] in ("personaje", "extra")
                else "Controls geography, materials and daylight only; not camera angle or story identity." if ref["tipo"] == "lugar"
                else "Controls shape, material and colour of the object only.")
        out.append(f"{ref['token']} — {description(ref, bible)} {role} 100% matches the reference.")
        if ref["tipo"] in ("personaje", "extra"):
            acts = [f"in shot {i + 1} {sentence(s.get('actuacion') or s['accion'])}" for i, s in enumerate(shots)
                    if ref["id"] in s["personajes"] or ref["id"] in s.get("extras", [])]
            if acts:
                out.append(f"{ref['token']} — CHARACTER ACTING: {' '.join(acts)} Natural blinking and micro-expressions, "
                           "weight on the feet, eyes never at the camera; reactions land one beat after the trigger, never on it.")
    out.append("")
    # LOCATION MAP
    plan_lines = []
    for s in shots:
        a = angle_of(s, bible)
        plan_lines.append(f"Shot {shots.index(s) + 1} sees the place from «{a['desc']}»")
    out += ["LOCATION MAP",
            " ".join(sentence(x) for x in plan_lines) + " Geography is fixed across the cuts: what is on screen-LEFT stays on screen-LEFT and "
            "what is on screen-RIGHT stays on screen-RIGHT unless the camera clearly crosses the room. "
            f"Exactly ONE of each character — no duplicates or background people. Head count on screen: {people_count or 'none'} named "
            "character(s) in total, never more.", ""]
    # FIRST FRAME
    out += ["FIRST FRAME AND SPATIAL BLOCKING",
            f"First frame = {TAMANO[first['tipo']]} at {ANGULO[first['angulo']]} (shot 1). FOREGROUND: a soft, out-of-focus piece of the set that frames the subject. "
            f"SUBJECT: {sentence(first['accion'])} Subject centred in the middle third of the vertical frame, face between 20% and 65% of frame height. "
            "BACKGROUND: the place in soft focus, readable but never competing with the subject. BODY & EYELINE: bodies angled toward each other or toward the action; "
            "none at camera. Anyone not in shot 1 is OUT of frame. The first frame is already in motion. "
            + " ".join(f"SHOT {i + 1} opens as a {TAMANO[s['tipo']]} at {ANGULO[s['angulo']]}, the place seen from «{angle_of(s, bible)['desc']}», "
                       f"with {', '.join(s['personajes']) or 'no one'} in frame, sharp subject in the middle third and a soft frame-edge element in the foreground; "
                       "the cut lands on a new composition, never on the same framing."
                       for i, s in enumerate(shots) if i), ""]
    out += ["FORMAT MODE",
            "Vertical 9:16 reel. " + (f"{n} shots, HARD CUTS at {' / '.join(cuts)}. " if n > 1 else "ONE continuous unbroken take, no cuts. ")
            + f"~{total:g} seconds total, real-time speed, no slow motion.", ""]
    out += ["OPTICS", " ".join(f"SHOT {i + 1} — {s.get('lente') or LENTE[s['tipo']]}, {TAMANO[s['tipo']].lower()}, {ANGULO[s['angulo']]}, subject sharp, "
                              "background falling off softly." for i, s in enumerate(shots)) + " One lens locked per shot, no drift mid-shot.", ""]
    support = operador.get("soporte") or "tripod, slider or dolly"
    out += ["CAMERA", " ".join(f"SHOT {i + 1} — {CAMARA[s['camara']]}." for i, s in enumerate(shots))
            + f" Camera operator: {operador.get('nombre', 'a calm, observant cinema operator')}; rigs available: {support}. No snap-zooms, no whip-pans, no sudden reframing, no zoom during a shot. Screen direction stays consistent across cuts.", ""]
    out += ["ACTION TIMING", *shot_lines(gen, bible), ""]
    physics = " ".join(sentence(s["fisica"]) for s in shots if s.get("fisica"))
    per_shot = " ".join(f"SHOT {i + 1} — the action «{s['accion'].rstrip('.')}» plays with real weight and inertia: the body leads, cloth and hair follow a beat later, "
                        "objects settle under gravity, contacts are firm, and the breathing never stops."
                        for i, s in enumerate(shots))
    out += ["PHYSICS", per_shot + " " + physics + " " + ("Cloth, hair and objects carry real weight: fabric folds and swings a beat after the body, small objects rest and tip "
            "under gravity, doors and chairs move with believable inertia, breathing lifts the shoulders, steam, dust and light respond to movement. "
            "Everything is real-time and grounded; nothing floats, nothing slides without a reason."), ""]
    place_lights = " ".join(sentence(bible["lugares"][p].get("luz", "")) for p in places if bible["lugares"][p].get("luz"))
    out += ["LIGHTING", f"{place_lights} One motivated source per frame: the window or practical lamp named in each location, with its direction and falloff "
            f"kept identical across the cuts; true negative fill on the shadow side, a little haze in the air. {luz}", ""]
    audio = " ".join(sentence(s["sonido"]) for s in shots if s.get("sonido"))
    voice_lines = " ".join(f"VOICE ({token('char', v, bible['personajes'][v])}, verbatim): \"{bible['personajes'][v].get('voz') or 'A ' + bible['personajes'][v]['edad'] + ' voice, neutral Latin American Spanish accent, natural and expressive, conversational pace, no tremolo.'}\""
                           for v in sorted(voices))
    out += ["AUDIO", f"{audio or 'Quiet diegetic room tone of each place, small foley of cloth, footsteps and objects, a soft ambience that changes with each cut.'} "
            f"No music. No subtitles. {voice_lines}".strip(), ""]
    out += ["STYLE", f"{style(bible)}. Same look in every shot of the generation. Colour doctrine of the whole story: {luz} 60:30:10 — dominant / secondary / accent.", ""]
    lenses = operador.get("lentes")
    out += ["QUALITY", f"{operador.get('nombre', 'Professional cinema camera with matched lenses')}{'; lenses ' + lenses if lenses else ''}; pore-level skin or material "
            f"texture where the look asks for it, {negativos}. Natural 180-degree shutter action cadence: fast movement carries brief directional motion blur, "
            "then resolves into sharp readable holds; no slow-motion, no ghosting, no duplicated limbs, no stutter, no flicker, no morphing.", ""]
    locks = [f"VERTICAL 9:16 frame, faces between 20% and 65% of frame height, clear of the reel interface zones.",
             (f"{n} shots with HARD CUTS at {' / '.join(cuts)}: " + ", ".join(f"SHOT {i + 1} {TAMANO[s['tipo']].lower()}" for i, s in enumerate(shots)) + ".") if n > 1
             else "ONE continuous take with no cuts.",
             "Exactly ONE of each character, no duplicates, no extra people anywhere unless a reference says so.",
             "Each character keeps the same face, hair, clothes and accessories in every shot.",
             "Every location keeps the same layout, colours and props in every shot of the generation.",
             "Nobody looks at the camera; screen direction stays consistent across the cuts.",
             "No text, no captions, no logos, no watermark anywhere in the frame; the dialogue is spoken, never written."]
    for i, s in enumerate(shots):
        who = ", ".join(s["personajes"]) or "no one"
        locks.append(f"SHOT {i + 1} keeps the place «{s['lugar']}» seen from «{angle_of(s, bible)['desc']}», with {who} in frame, the {TAMANO[s['tipo']].lower()} size and "
                     f"{ANGULO[s['angulo']]} height as written, the same wardrobe, the same props in the same hands, and the same light direction as the reference; "
                     "nothing from another location leaks into this shot and nothing from this shot is reused in the next one.")
        for cue in s.get("dialogos", []):
            locks.append(f"The line {cue['texto']} is spoken once, verbatim, in Spanish with a neutral Latin American accent, by {cue['personaje']} only.")
    out += ["POSITIVE CONSTRAINTS", " ".join(locks)]
    return "\n".join(out) + "\n"


def run_qa_prompt(path, seconds, minimum):
    """Pasa un prompt largo por qa_prompt.py de director-cinematico. Si no está instalado, avisa y sigue."""
    script = Path(os.environ.get("QA_PROMPT_SCRIPT", QA_PROMPT))
    if not script.is_file():
        return {"estado": "NO_DISPONIBLE",
                "aviso": f"qa_prompt.py no está instalado ({script}). Instala la skill director-cinematico y vuelve a ejecutar "
                         "prompts; mientras tanto revisa a mano las 16 secciones y ACTION TIMING."}
    proc = subprocess.run([sys.executable, "-X", "utf8", str(script), str(path), "--dur", f"{seconds:g}", "--min", str(minimum)],
                          capture_output=True, text=True, timeout=120, encoding="utf-8", errors="replace")
    return {"estado": "PASA" if proc.returncode == 0 else "FALLA", "salida": proc.stdout.strip()}


def build(base, minimo_palabras=MIN_PALABRAS, qa=True):
    base = Path(base)
    plan, bible = load_project(base)
    check_sync(base, plan)
    output = {"formato": plan["formato"], "aspect_ratio": "9:16", "fps_montaje": 30,
              "aviso": "Entrega manual a Claude. Confirma modelos y esquema del MCP conectado. Pide sí con el estimado antes de la escena de prueba; "
                       "el lote solo corre con aprobado.json.",
              "referencias_por_generar": [], "planos": [], "generaciones": [],
              "escena_prueba": plan.get("escena_prueba") or {"generacion": generations(plan)[0]["id"]}}
    used = {}
    for shot in plan["planos"]:
        refs = refs_for([shot], bible)
        n = shot["plano"]
        output["planos"].append({
            "plano": n, "imagen": {"herramienta": "generate_image", "modelo": plan.get("modelo_imagen", "nano-banana"),
                "prompt": image_prompt(shot, bible, refs), "referencias": list(refs), "guardar_en": f"imagenes/{n:02d}.png"},
            "esperar_con": "jobs_wait"})
        used.update(refs)
    (base / "prompts").mkdir(exist_ok=True)
    for gen in generations(plan):
        refs = refs_for(gen["planos"], bible)
        text = video_prompt(gen, bible, refs)
        file = base / "prompts" / f"{gen['id']}.txt"
        file.write_text(text, encoding="utf-8")
        entry = {"generacion": gen["id"], "planos": [s["plano"] for s in gen["planos"]], "herramienta": "generate_video",
                 "modelo": gen["planos"][0].get("modelo_video", plan.get("modelo_video", "seedance")),
                 "prompt_archivo": f"prompts/{gen['id']}.txt", "prompt": text, "palabras": len(text.split()),
                 "imagen_inicial": f"imagenes/{gen['planos'][0]['plano']:02d}.png",
                 "referencias": list(refs), "duracion_solicitada": gen["segundos_solicitados"],
                 "duracion_montaje": gen["segundos_planos"], "guardar_en": gen["clip"], "esperar_con": "jobs_wait"}
        entry["qa_prompt"] = run_qa_prompt(file, gen["segundos_solicitados"], minimo_palabras) if qa else {"estado": "OMITIDO"}
        output["generaciones"].append(entry)
    for path, ref in bible_refs(bible).items():
        if not local_path(base, path).is_file():
            hoja = ref["tipo"] in ("personaje", "extra")
            output["referencias_por_generar"].append({
                "id": ref["id"], "tipo": ref["tipo"], "herramienta": "generate_image",
                "clase": "hoja" if hoja else "imagen",
                "modelo": "seedream_5_5" if hoja else plan.get("modelo_imagen", "nano-banana"),
                "prompt": (f"{style(bible)}. Character sheet, 16:9: front, profile, three-quarter and back views plus three facial expressions. "
                           if hoja else f"{style(bible)}. Clean reference, no text, no watermark. ") + description(ref, bible),
                "guardar_en": path})
    return output


def _price(table, section, model, key, missing):
    models = table.get(section, {})
    if not isinstance(models, dict) or not isinstance(models.get(model, {}), dict):
        raise ValueError(f"precios.json: {section}.{model} debe ser un objeto")
    value = models.get(model, {}).get(key)
    if value is None:
        missing.append(f"{section}.{model}.{key}")
        return None
    return number(value, f"Tarifa {model}.{key}")


def estimate(base, prices_path=PRICES):
    base = Path(base)
    plan, _ = load_project(base)
    prompts = build(base, qa=False)
    table = read_json(prices_path)
    if not isinstance(table, dict):
        raise ValueError("precios.json debe ser un objeto")
    alias = table.get("alias", {})
    missing, lines = [], []
    resolution = plan.get("resolucion_video", table.get("resolucion_video_defecto", "720p"))
    image_key = "creditos_por_imagen_2k" if plan.get("resolucion_imagen") == "2k" else "creditos_por_imagen"
    pilot_gen = next(g for g in prompts["generaciones"] if g["generacion"] == prompts["escena_prueba"]["generacion"])
    pilot_shots, pilot_refs = set(pilot_gen["planos"]), set(pilot_gen["referencias"])

    for ref in prompts["referencias_por_generar"]:
        model = alias.get(ref["modelo"], ref["modelo"])
        rate = _price(table, "imagenes", model, "creditos_por_hoja" if ref["clase"] == "hoja" else "creditos_por_imagen", missing)
        lines.append({"concepto": "hoja de personaje" if ref["clase"] == "hoja" else "referencia", "archivo": ref["guardar_en"],
                      "modelo": model, "cantidad": 1, "creditos": rate, "piloto": ref["guardar_en"] in pilot_refs})
    for shot in prompts["planos"]:
        model = alias.get(shot["imagen"]["modelo"], shot["imagen"]["modelo"])
        rate = _price(table, "imagenes", model, image_key, missing)
        lines.append({"concepto": "fotograma inicial", "plano": shot["plano"], "modelo": model, "cantidad": 1,
                      "creditos": rate, "piloto": shot["plano"] in pilot_shots})
    for gen in prompts["generaciones"]:
        model = alias.get(gen["modelo"], gen["modelo"])
        models = table.get("videos", {})
        entry = models.get(model, {}) if isinstance(models.get(model, {}), dict) else {}
        if "resoluciones" in entry:
            rate = entry["resoluciones"].get(resolution)
            if rate is None:
                missing.append(f"videos.{model}.resoluciones.{resolution}")
            else:
                rate = number(rate, f"Tarifa {model}.{resolution}")
        else:
            rate = _price(table, "videos", model, "creditos_por_segundo", missing)
        minimum = _price(table, "videos", model, "minimo_segundos", missing)
        step = _price(table, "videos", model, "paso_segundos", missing)
        top = entry.get("maximo_segundos")
        seconds = None
        if minimum is not None and step is not None:
            if step <= 0:
                raise ValueError("paso_segundos debe ser mayor que cero")
            seconds = math.ceil(max(minimum, gen["duracion_solicitada"]) / step - 1e-9) * step
            if top is not None and seconds > top:
                raise ValueError(f"{gen['generacion']}: {seconds:g} s superan el máximo de {model} ({top} s); divide la generación")
        lines.append({"concepto": "video", "generacion": gen["generacion"], "planos": gen["planos"], "modelo": model,
                      "resolucion": resolution, "segundos_solicitados": gen["duracion_solicitada"], "cantidad": seconds,
                      "creditos": round(rate * seconds, 6) if rate is not None and seconds is not None else None,
                      "piloto": gen["generacion"] == pilot_gen["generacion"]})
    if not table.get("verificado_en") or not table.get("fuente"):
        missing.append("verificado_en y fuente de la tarifa")
    complete = not missing
    total = round(sum(line["creditos"] or 0 for line in lines), 6) if complete else None
    pilot = round(sum(line["creditos"] or 0 for line in lines if line["piloto"]), 6) if complete else None
    return {"estado": "ESTIMADO" if complete else "INCOMPLETO", "moneda": "creditos", "total": total,
            "tarifa_verificada_en": table.get("verificado_en"), "resolucion_video": resolution,
            "escena_prueba": prompts["escena_prueba"]["generacion"],
            "piloto_con_referencias": pilot, "lote_restante": round(total - pilot, 6) if complete else None,
            "faltan": sorted(set(missing)), "desglose": lines,
            "nota": "Total = hojas de personaje + referencias + un fotograma inicial por plano + video por generación. La escena de prueba ya está "
                    "dentro del total (piloto_con_referencias) y el lote es el resto. Sin reintentos ni voz Fish. Pide el sí antes de gastar."}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("short", type=Path)
    parser.add_argument("--estimar", action="store_true")
    parser.add_argument("--precios", type=Path, default=PRICES)
    parser.add_argument("--min-palabras", type=int, default=MIN_PALABRAS,
                        help="mínimo que exige qa_prompt.py (por defecto 1400, el de director-cinematico)")
    args = parser.parse_args()
    try:
        result = estimate(args.short, args.precios) if args.estimar else build(args.short, args.min_palabras)
        write_json(args.short / ("estimado.json" if args.estimar else "prompts.json"), result)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(1, f"FALLA: {exc}\n")
    if args.estimar:
        import json
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result["estado"] == "ESTIMADO" else 1
    status = {}
    for gen in result["generaciones"]:
        q = gen["qa_prompt"]
        status[q["estado"]] = status.get(q["estado"], 0) + 1
        print(f"  {gen['generacion']}: {gen['palabras']} palabras — qa_prompt {q['estado']}")
        if q["estado"] == "NO_DISPONIBLE" and status["NO_DISPONIBLE"] == 1:
            print("AVISO: " + q["aviso"])
        if q["estado"] == "FALLA":
            print("\n".join("    " + l for l in q["salida"].splitlines() if "FALLA" in l or "AVISO" in l))
    print(f"PASA — prompts.json: {len(result['planos'])} planos en {len(result['generaciones'])} generaciones; ninguna llamada a servicios")
    return 0


if __name__ == "__main__":
    sys.exit(main())
