"""Formato Markdown estable, con acciones separadas del diálogo."""
import re

from .common import ACTION

HEAD = re.compile(r"^## Plano (\d+) \| (\d+(?:\.\d+)?) s \| (.+)$", re.M)


def render(plan):
    lines = [f"# {plan['titulo_pie']}", f"Formato: {plan['formato']}",
             f"Título-pie: {plan['titulo_pie']}", "",
             "<!-- Edita también planos.json: ambos deben describir los mismos planos. -->", ""]
    for shot in plan["planos"]:
        arc = "[GIRO]" if shot["arco"] == "giro" else shot["arco"]
        lines += [f"## Plano {shot['plano']:02d} | {shot['duracion']:g} s | {arc}",
                  f"Acción: {shot['accion']}", f"Cámara: {shot['camara']}"]
        # Campos de variedad: solo aparecen en planos que los declaran (los ejemplos antiguos no los tienen).
        lines += [f"{label}: {shot[key]}" for label, key in (("Tipo", "tipo"), ("Ángulo", "angulo"),
                                                              ("Encuadre", "encuadre")) if shot.get(key)]
        lines += [f"Emoción: {shot['emocion']}", f"Lugar: {shot['lugar']}",
                  f"Personajes: {', '.join(shot['personajes'])}"]
        lines += [f"Diálogo ({cue['personaje']}): {cue['texto']}" for cue in shot.get("dialogos", [])]
        if shot.get("narracion"):
            lines += [f"Narración (voz en off): \"{shot['narracion']['texto']}\""]
        lines += [""]
    return "\n".join(lines)


def parse(text):
    matches = list(HEAD.finditer(text))
    result = []
    for i, match in enumerate(matches):
        body = text[match.end():matches[i + 1].start() if i + 1 < len(matches) else len(text)]
        action = re.search(r"^Acción: (.+)$", body, re.M)
        result.append({"plano": int(match[1]), "duracion": float(match[2]), "arco": match[3],
                       "accion": action[1].strip() if action else "", "body": body})
    return result


def lint(text):
    errors, warnings = [], []
    shots = parse(text)
    if not 8 <= len(shots) <= 16:
        errors.append(f"Se exigen 8–16 planos; encontrados {len(shots)}")
    if [s["plano"] for s in shots] != list(range(1, len(shots) + 1)):
        errors.append("Numera los planos consecutivamente desde 1")
    total = sum(s["duracion"] for s in shots)
    if not 25 <= total <= 60:
        errors.append(f"Duración {total:g} s fuera de 25–60 s")
    for shot in shots:
        if not 1.3 <= shot["duracion"] <= 5:
            errors.append(f"Plano {shot['plano']}: duración fuera de 1,3–5 s")
    arcs = [s["arco"] for s in shots]
    if not any("[GIRO]" in arc for arc in arcs):
        errors.append("Falta un plano marcado [GIRO]")
    if shots:
        first = shots[0]["accion"]
        if not ACTION.search(first) or re.search(r"\b(?:presentación|conoce a|presentamos|se llama|es un[ao]?)\b", first, re.I):
            errors.append("Plano 1: falta una acción visible en presente; no uses una presentación")
        if arcs[0] != "gancho" or arcs[-1] != "remate":
            errors.append("Empieza con gancho y termina con remate")
        turns = [i for i, arc in enumerate(arcs) if "[GIRO]" in arc]
        if turns and ("tension" not in arcs or not 0 < arcs.index("tension") < turns[0] < len(shots) - 1):
            errors.append("Orden requerido: gancho → tension → [GIRO] → remate")
    if not re.search(r"^Título-pie: .+\S.*$", text, re.M):
        errors.append("Falta Título-pie en una línea")
    fmt = re.search(r"^Formato: (.+)$", text, re.M)
    dialogues = re.findall(r"^Diálogo \([^)]+\): (.+)$", text, re.M)
    for line in dialogues:
        if not (line.startswith('"') and line.endswith('"')) or len(line.split()) > 20:
            errors.append("Diálogo: usa comillas dobles y hasta 20 palabras")
    phrases = sum(max(1, len(re.findall(r"[.!?…]+", line))) for line in dialogues)
    if fmt and fmt[1] == "micro-historia-3d" and phrases > 2:
        errors.append("Micro-historia 3D: máximo dos frases de diálogo")
    if fmt and fmt[1] == "micro-drama-cine":
        people = {p.strip() for line in re.findall(r"^Personajes: (.+)$", text, re.M) for p in line.split(",")}
        if not 1 <= len(people) <= 3:
            errors.append("Micro-drama: usa 1–3 personajes")
    return errors, warnings


def check_sync(base, plan):
    raw = (base / "guion.md").read_text(encoding="utf-8")
    errors, _ = lint(raw)
    if errors:
        raise ValueError("; ".join(errors))
    actual = parse(raw)
    expected = parse(render(plan))
    # El proseado libre fuera de los bloques se conserva; los campos operativos deben coincidir.
    fields = ("Cámara", "Tipo", "Ángulo", "Encuadre", "Emoción", "Lugar", "Personajes")
    for a, b in zip(actual, expected):
        if any(a[k] != b[k] for k in ("plano", "duracion", "arco", "accion")):
            raise ValueError(f"guion.md y planos.json difieren en el plano {b['plano']}")
        for field in fields:
            pattern = rf"^{field}: (.+)$"
            if re.findall(pattern, a["body"], re.M) != re.findall(pattern, b["body"], re.M):
                raise ValueError(f"Plano {b['plano']}: sincroniza {field} en guion.md y planos.json")
        if re.findall(r"^Diálogo .+$", a["body"], re.M) != re.findall(r"^Diálogo .+$", b["body"], re.M):
            raise ValueError(f"Plano {b['plano']}: diálogos distintos en guion y plan")
    if (len(actual) != len(expected) or f"Título-pie: {plan['titulo_pie']}" not in raw.splitlines()
            or f"Formato: {plan['formato']}" not in raw.splitlines()):
        raise ValueError("Sincroniza formato, título y número de planos entre guion.md y planos.json")
