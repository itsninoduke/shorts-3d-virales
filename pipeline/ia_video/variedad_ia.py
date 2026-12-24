#!/usr/bin/env python3
"""Variedad de escenarios para video IA (micro-historia 3D y micro-drama).

Origen: un micro-drama del 16-dic salió con los mismos fondos en casi todos los planos (355 planos de 56
fotos, una foto en 48 planos, 6 de 12 escenas en el mismo taller). Aquí se cierra esa puerta:

* fotograma inicial NUEVO por plano (reuso FALLA salvo `continuidad: true`);
* biblia con ≥ 4 lugares y 2-3 ángulos de referencia por lugar;
* `lugar`, `tipo`, `camara` y `angulo` en cada plano;
* contraplano cuando hablan dos personajes en el mismo lugar;
* umbrales por formato en `variedad_ia.json` (sin aflojar: salen de calcos medidos).

Uso: `python3 variedad_ia.py <short | plan_calco.json> [--json]` → PASA/FALLA con código 0/1.
No genera nada ni llama a ningún servicio.
"""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

TIPOS = ("general", "medio", "primer_plano", "inserto", "contraplano", "pov")
CAMARAS = ("fija", "travelling", "paneo", "dolly", "orbita", "mano")
ANGULOS = ("normal", "picado", "contrapicado", "cenital", "holandes")
FORMATOS = ("micro-historia-3d", "micro-drama-cine")
UMBRALES = json.loads(Path(__file__).with_name("variedad_ia.json").read_text(encoding="utf-8"))


def _num(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def check_biblia(bible, minimo_lugares=None):
    """Lista de fallos de la biblia: ≥ 4 lugares, 2-3 ángulos por lugar con referencia propia."""
    limits = UMBRALES["biblia"]
    minimo = minimo_lugares or limits["lugares_min"]
    errors = []
    places = bible.get("lugares")
    if not isinstance(places, dict) or len(places) < minimo:
        found = len(places) if isinstance(places, dict) else 0
        return [f"La biblia necesita al menos {minimo} lugares distintos (tiene {found}): "
                "un micro-drama con 1-3 fondos es justo el fallo del 16-dic"]
    references = set()
    for key, place in places.items():
        angles = place.get("angulos") if isinstance(place, dict) else None
        if not isinstance(angles, list) or not limits["angulos_min"] <= len(angles) <= limits["angulos_max"]:
            errors.append(f"Lugar {key}: necesita {limits['angulos_min']}-{limits['angulos_max']} ángulos de referencia "
                          f"en `angulos` (tiene {len(angles) if isinstance(angles, list) else 0})")
            continue
        ids = set()
        for angle in angles:
            if not isinstance(angle, dict) or not all(isinstance(angle.get(f), str) and angle[f].strip()
                                                     for f in ("id", "desc", "referencia")):
                errors.append(f"Lugar {key}: cada ángulo lleva id, desc y referencia")
                continue
            if angle["id"] in ids or angle["referencia"] in references:
                errors.append(f"Lugar {key}: id o referencia de ángulo repetida ({angle['id']})")
            ids.add(angle["id"])
            references.add(angle["referencia"])
    return errors


def normalizar_planos(plan):
    """Acepta `planos.json` del alumno (plano/duracion) y `plan_calco.json` (n/ini/fin)."""
    shots = []
    for i, shot in enumerate(plan["planos"], 1):
        n = shot.get("plano", shot.get("n", i))
        if "duracion" in shot:
            duration = shot["duracion"]
        else:
            duration = round(shot["fin"] - shot["ini"], 6)
        photo = shot.get("fotograma_inicial")
        photo = photo.get("archivo") if isinstance(photo, dict) else photo
        speakers = {d.get("personaje") for d in shot.get("dialogos", []) if isinstance(d, dict)}
        speakers |= {m.lower() for m in re.findall(r">>\s*([^\s:]+)\s*:", shot.get("voz") or "")}
        shots.append({"n": n, "dur": duration, "lugar": shot.get("lugar"), "tipo": shot.get("tipo"),
                      "camara": shot.get("camara"), "angulo": shot.get("angulo"),
                      "continuidad": shot.get("continuidad") is True,
                      "foto": photo or f"imagenes/{n:02d}.png" if isinstance(n, int) else photo,
                      "hablan": {s for s in speakers if s}})
    return shots


def check_plan(shots, formato=None):
    """Reglas de variedad sobre los planos normalizados. Devuelve (fallos, medidas)."""
    limits = UMBRALES["formato"].get(formato, UMBRALES["formato"]["defecto"])
    errors, total = [], sum(s["dur"] for s in shots) or 1
    for s in shots:
        if s["tipo"] not in TIPOS:
            errors.append(f"Plano {s['n']}: `tipo` debe ser uno de {', '.join(TIPOS)}")
        if s["camara"] not in CAMARAS:
            errors.append(f"Plano {s['n']}: `camara` debe ser uno de {', '.join(CAMARAS)}")
        if s["angulo"] not in ANGULOS:
            errors.append(f"Plano {s['n']}: `angulo` debe ser uno de {', '.join(ANGULOS)}")
        if not isinstance(s["lugar"], str) or not s["lugar"]:
            errors.append(f"Plano {s['n']}: falta `lugar`")
    if errors:
        return errors, {}
    # 1. Fotograma inicial nuevo por plano.
    owner = {}
    for s in shots:
        if s["foto"] in owner and not s["continuidad"]:
            errors.append(f"Plano {s['n']} reusa el fotograma inicial del plano {owner[s['foto']]} ({s['foto']}): "
                          "genera uno nuevo o marca `continuidad: true` si es la misma toma seguida")
        owner.setdefault(s["foto"], s["n"])
    # 2. Lugares.
    seconds = {}
    for s in shots:
        seconds[s["lugar"]] = seconds.get(s["lugar"], 0) + s["dur"]
    if len(seconds) < limits["lugares_min"]:
        errors.append(f"Solo {len(seconds)} lugares usados en los planos; mínimo {limits['lugares_min']}")
    top = max(seconds, key=seconds.get)
    pct_lugar = round(100 * seconds[top] / total, 1)
    if pct_lugar > limits["lugar_max_pct"]:
        errors.append(f"El lugar «{top}» ocupa el {pct_lugar} % de la duración (máximo {limits['lugar_max_pct']} %)")
    # 3. Cobertura.
    counts = {}
    for s in shots:
        counts[s["tipo"]] = counts.get(s["tipo"], 0) + 1
    top_tipo = max(counts, key=counts.get)
    pct_tipo = round(100 * counts[top_tipo] / len(shots), 1)
    if pct_tipo > limits["tipo_max_pct"]:
        errors.append(f"El tipo «{top_tipo}» ocupa el {pct_tipo} % de los planos (máximo {limits['tipo_max_pct']} %)")
    if len(counts) < limits["tipos_min"]:
        errors.append(f"Solo {len(counts)} tipos de plano distintos; mínimo {limits['tipos_min']}")
    # 4. Cámara.
    pct_fija = round(100 * sum(s["camara"] == "fija" for s in shots) / len(shots), 1)
    if pct_fija > limits["fija_max_pct"]:
        errors.append(f"Cámara fija en el {pct_fija} % de los planos (máximo {limits['fija_max_pct']} %)")
    # 5. Seguidos idénticos y contraplano en diálogos.
    for a, b in zip(shots, shots[1:]):
        if (a["lugar"], a["tipo"], a["camara"]) == (b["lugar"], b["tipo"], b["camara"]) and not b["continuidad"]:
            errors.append(f"Planos {a['n']} y {b['n']} seguidos con mismo lugar, tipo y cámara: cambia el encuadre "
                          "o marca `continuidad: true`")
    for place in seconds:
        speakers = set().union(*(s["hablan"] for s in shots if s["lugar"] == place))
        if len(speakers) >= 2 and not any(s["lugar"] == place and s["tipo"] == "contraplano" for s in shots):
            errors.append(f"En «{place}» hablan {len(speakers)} personajes y no hay ningún plano `contraplano`")
    return errors, {"lugares": len(seconds), "lugar_mas_usado": top, "pct_lugar_mas_usado": pct_lugar,
                    "tipo_mas_usado": top_tipo, "pct_tipo_mas_usado": pct_tipo, "pct_fija": pct_fija}


def dhash(path, size=16):
    from PIL import Image
    image = Image.open(path).convert("L").resize((size + 1, size))
    pixels = list(image.getdata())
    bits = 0
    for row in range(size):
        for col in range(size):
            bits = (bits << 1) | (pixels[row * (size + 1) + col] > pixels[row * (size + 1) + col + 1])
    return bits


def check_imagenes(base, shots):
    """Con los fotogramas iniciales ya generados: ninguna imagen repetida ni «casi idéntica»."""
    limits = UMBRALES["imagenes"]
    base = Path(base)
    present = [(s, base / s["foto"]) for s in shots if (base / s["foto"]).is_file()]
    if not present:
        return [], {"imagenes": 0, "estado": "pendiente: aún no hay fotogramas iniciales"}
    errors, hashes, digests = [], {}, {}
    for s, path in present:
        digests.setdefault(hashlib.sha256(path.read_bytes()).hexdigest(), []).append(s["n"])
        hashes[s["n"]] = dhash(path)
    for group in digests.values():
        if len(group) > 1:
            errors.append(f"Planos {group}: mismo archivo de imagen byte a byte; un fotograma nuevo por plano")
    twins = set()
    by_n = {s["n"]: s for s, _ in present}
    ns = sorted(hashes)
    for i, a in enumerate(ns):
        close = [b for b in ns if b != a and bin(hashes[a] ^ hashes[b]).count("1") <= limits["dhash_gemelo"]]
        if close:
            if len(close) + 1 >= 3:
                errors.append(f"El plano {a} se parece a {len(close)} planos más ({close}): el mismo fondo en 3 o más planos")
            for b in close:
                if abs(a - b) == 1 and not by_n[max(a, b)]["continuidad"]:
                    errors.append(f"Planos {min(a, b)} y {max(a, b)} seguidos con fotogramas casi idénticos "
                                  "(sin `continuidad: true`)")
            twins.add(a)
    pct = round(100 * len(twins) / len(ns), 1)
    if pct > limits["gemelos_max_pct"]:
        errors.append(f"{pct} % de los fotogramas tiene un gemelo casi idéntico (máximo {limits['gemelos_max_pct']} %)")
    return sorted(set(errors)), {"imagenes": len(ns), "pct_gemelos": pct}


def check_lint(shots, formato, plan):
    """Lint propio de los formatos IA: planos desde 1,3 s, total de 25-60 s, 1-3 personajes con diálogo."""
    limits = UMBRALES["lint"]
    errors = []
    for s in shots:
        if not limits["plano_min_s"] - 1e-6 <= s["dur"] <= limits["plano_max_s"] + 1e-6:
            errors.append(f"Plano {s['n']}: dura {s['dur']:g} s; usa {limits['plano_min_s']:g}-{limits['plano_max_s']:g} s")
    total = round(sum(s["dur"] for s in shots), 3)
    if not limits["total_min_s"] <= total <= limits["total_max_s"]:
        errors.append(f"Duración total {total:g} s; usa {limits['total_min_s']:g}-{limits['total_max_s']:g} s")
    speakers = set().union(*(s["hablan"] for s in shots)) if shots else set()
    if len(speakers) > limits["hablantes_max"]:
        errors.append(f"Hablan {len(speakers)} personajes; máximo {limits['hablantes_max']} con diálogo")
    if formato == "micro-drama-cine" and not speakers:
        errors.append("El micro-drama necesita diálogo de 1-3 personajes")
    return errors


def check_generaciones(shots_raw, generaciones, prueba, shots):
    """Valida generaciones multi-plano (clip único con cortes dentro) y la escena de prueba."""
    errors = []
    by_n = {s["n"]: s for s in shots}
    for gid, gen in generaciones.items():
        members = gen["planos"]
        if members != list(range(members[0], members[0] + len(members))):
            errors.append(f"{gid}: los planos de una generación deben ser consecutivos")
        if not all(n in by_n for n in members):
            errors.append(f"{gid}: nombra planos que no existen")
            continue
        used = sum(by_n[n]["dur"] for n in members)
        generated = gen.get("segundos_generados")
        if not _num(generated) or generated + 1e-6 < used or not 4 <= generated <= 30:
            errors.append(f"{gid}: segundos_generados {generated} debe cubrir {used:g} s de planos (clips de 4 a 30 s)")
    if prueba:
        gid = prueba.get("generacion")
        gen = generaciones.get(gid)
        if gen is None:
            errors.append(f"escena_prueba: generación {gid} desconocida")
        else:
            places = {by_n[n]["lugar"] for n in gen["planos"] if n in by_n}
            if len(gen["planos"]) != UMBRALES["prueba"]["planos"] or len(places) != 1:
                errors.append(f"escena_prueba: {gid} debe ser un solo lugar y {UMBRALES['prueba']['planos']} planos")
    return errors


def check_plan_calco(path):
    """`calcos/<formato>/plan_calco.json` (más su `biblia.json` si está al lado). Devuelve (fallos, medidas)."""
    path = Path(path)
    plan = json.loads(path.read_text(encoding="utf-8"))
    fmt = plan.get("formato")
    if fmt not in FORMATOS:
        return [f"Formato desconocido: {fmt}"], {}
    errors = []
    places = plan.get("lugares", [])
    if len(places) < UMBRALES["biblia"]["lugares_min"]:
        errors.append(f"El calco declara {len(places)} lugares; mínimo {UMBRALES['biblia']['lugares_min']}")
    shots = normalizar_planos(plan)
    found, metrics = check_plan(shots, fmt)
    errors += found
    errors += check_lint(shots, fmt, plan)
    ids = {p["id"] for p in places if isinstance(p, dict)}
    for raw in plan["planos"]:
        if raw.get("lugar") not in ids:
            errors.append(f"Plano {raw['n']}: lugar {raw.get('lugar')} no está en `lugares`")
        if raw.get("angulo_lugar") and not str(raw["angulo_lugar"]).startswith(str(raw.get("lugar"))):
            errors.append(f"Plano {raw['n']}: `angulo_lugar` {raw['angulo_lugar']} no pertenece a {raw.get('lugar')}")
    prueba = plan.get("prueba") or {}
    prueba = {"generacion": str(prueba.get("generacion", "")).split()[0]} if prueba else None
    errors += check_generaciones(plan["planos"], plan.get("generaciones", {}), prueba, shots)
    bible = path.with_name("biblia.json")
    if bible.is_file():
        errors += check_biblia(json.loads(bible.read_text(encoding="utf-8")))
    return errors, metrics


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("objetivo", type=Path, help="carpeta del short o plan_calco.json")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        if args.objetivo.is_file():
            errors, metrics = check_plan_calco(args.objetivo)
        else:
            from pipeline.ia_video.common import load_project
            plan, bible = load_project(args.objetivo)
            shots = normalizar_planos(plan)
            errors, metrics = check_imagenes(args.objetivo, shots)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        errors, metrics = [str(exc)], {}
    result = {"estado": "PASA" if not errors else "FALLA", "motivos": errors, "medidas": metrics}
    print(json.dumps(result, ensure_ascii=False, indent=2) if args.json else
          result["estado"] + " — " + ("; ".join(errors) or json.dumps(metrics, ensure_ascii=False)))
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
