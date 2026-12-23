"""Gramática PSX compartida por el generador y el gate (sin Blender)."""
import sys as _sys, pathlib as _pl; _sys.path.insert(0, str(_pl.Path(__file__).resolve().parent))  # hermanos importables aunque corra con python -I
import math
import statistics

CAMERAS = ("medium", "feet", "extreme_close", "top", "wide")
SETS = ("sala", "escalera", "consultorio", "calle", "jardin", "cielo", "comedor", "aeropuerto")


def validate_words(words):
    if not isinstance(words, list) or not words:
        raise ValueError("words.json debe contener palabras")
    previous = -1.0
    for w in words:
        start, end = float(w["start"]), float(w["end"])
        if not math.isfinite(start + end) or not 0 <= start < end or start < previous:
            raise ValueError("Palabras desordenadas o con tiempos inválidos")
        if len(str(w["word"]).split()) != 1:
            raise ValueError("Cada entrada debe contener una palabra")
        previous = start


def limites(perfil=None):
    """Bandas del plan PSX: del JSON de low-poly (estilo psx, más el perfil `largo` si se pide)."""
    import registro
    plan = registro.get_format("low-poly", estilo="psx", perfil=perfil)["plan"]
    var = registro.get_format("low-poly", estilo="psx", perfil=perfil)["variety"]
    return {"count": plan["count"], "shot": plan["shot_duration"], "total": plan["duration_s"], "median": plan["median_s"],
            "repetir_set_camara": bool(var.get("adjacent_set_camera_repeat", False))}


def validate(shots, words, duration=None, perfil=None):
    """Errores de contenido/tiempo; no depende de un sello de QA anterior."""
    validate_words(words)
    lim = limites(perfil)
    cmin, cmax = lim["count"]["min"], lim["count"]["max"]
    permite_repetir = lim["repetir_set_camara"]
    if not isinstance(shots, list) or not shots:
        return ["El plan PSX debe contener planos"]
    errors, durations = [], []
    if not cmin <= len(shots) <= cmax:
        errors.append(f"PSX: {len(shots)} planos; se exigen {cmin}–{cmax}")
    starts = [float(w["start"]) for w in words]
    previous_end, previous_pair = 0.0, None
    for i, shot in enumerate(shots, 1):
        a, b = float(shot["start_s"]), float(shot["end_s"])
        if not math.isfinite(a + b) or not 0 <= a < b:
            errors.append(f"Plano {i}: intervalo inválido")
            continue
        durations.append(b - a)
        smin, smax = lim["shot"]["min"], lim["shot"]["max"]
        if not smin - 1e-6 <= b - a <= smax + 1e-6:
            errors.append(f"Plano {i}: {b-a:.3f}s fuera de {f'{smin:g}–{smax:g}'.replace('.', ',')}s")
        if abs(a - previous_end) > .001:
            errors.append(f"Plano {i}: los planos deben ser contiguos desde cero")
        # El cuadro inicial puede contener el breve margen anterior a la primera palabra.
        if i > 1 and min(abs(a - t) for t in starts) > .001:
            errors.append(f"Plano {i}: el corte no coincide con un inicio de palabra")
        if shot.get("cam_type") not in CAMERAS:
            errors.append(f"Plano {i}: cámara PSX desconocida")
        if not shot.get("set"):
            errors.append(f"Plano {i}: falta set")
        pair = (shot.get("set"), shot.get("cam_type"))
        if pair == previous_pair and not permite_repetir:
            errors.append(f"Plano {i}: repite set+cámara consecutivos")
        previous_end, previous_pair = b, pair
    if durations:
        median = statistics.median(durations)
        mmin, mmax = lim["median"]["min"], lim["median"]["max"]
        if not mmin - 1e-6 <= median <= mmax + 1e-6:
            errors.append(f"PSX: mediana {median:.3f}s; se exige {f'{mmin:g}–{mmax:g}'.replace('.', ',')}s")
    tmin, tmax = lim["total"]["min"], lim["total"]["max"]
    if not tmin - 1e-6 <= previous_end <= tmax + 1e-6:
        errors.append(f"PSX: duración {previous_end:.3f}s fuera de {tmin:g}–{tmax:g}s")
    if duration is not None and abs(previous_end - duration) > .1:
        errors.append("PSX: el plan no cubre la duración de la voz")
    if perfil == "largo":   # W20: ≥2 cuadros por plano y claves de cámara válidas (lowpoly_largo)
        try:
            from . import lowpoly_largo
        except ImportError:
            import lowpoly_largo
        errors += [e for e in lowpoly_largo.validar(shots, words, duration)[0]
                   if "cuadros" in e or "clave" in e and e not in errors]
    return errors


def propose(words, duration=None, perfil=None):
    """Partición por programación dinámica, exclusivamente sobre inicios de palabra.

    Alterna planos breves (diana 1,3s) con planos de contexto más largos. Si la
    locución no permite los límites, falla y pide corregirla; no inventa cortes.
    """
    validate_words(words)
    lim = limites(perfil)
    smin, smax = lim["shot"]["min"], lim["shot"]["max"]
    tmin, tmax = lim["total"]["min"], lim["total"]["max"]
    diana = (lim["median"]["min"] + lim["median"]["max"]) / 2
    duration = float(duration if duration is not None else words[-1]["end"])
    if not math.isfinite(duration) or not tmin <= duration <= tmax:
        raise ValueError(f"La propuesta PSX necesita una voz de {tmin:g}–{tmax:g}s")
    if duration < float(words[-1]["end"])-.001:
        raise ValueError("La duración indicada deja palabras fuera de la voz")
    candidates = [(0.0, 0)] + [(float(w["start"]), i) for i, w in enumerate(words)
                                if i > 0 and 0 < float(w["start"]) < duration]
    candidates = sorted(dict(candidates).items()) + [(duration, len(words))]
    solutions = []
    for count in range(lim["count"]["min"], lim["count"]["max"] + 1):
        short_count = count // 2 + 1
        long_target = (duration - short_count * diana) / (count - short_count)
        if not smin <= long_target <= smax:
            continue
        # Cuenta exacta de planos breves, también con count par.
        targets = [v for _ in range(count-short_count) for v in (diana,long_target)]
        targets += [diana]*(2*short_count-count)
        state = {0: (0.0, [0])}
        for target in targets:
            new = {}
            for j in range(1, len(candidates)):
                for k, (cost, path) in state.items():
                    delta = candidates[j][0] - candidates[k][0]
                    if smin - 1e-6 <= delta <= smax + 1e-6:
                        candidate = (cost + (delta-target)**2, path + [j])
                        if j not in new or candidate[0] < new[j][0]:
                            new[j] = candidate
            state = new
        if len(candidates)-1 not in state:
            continue
        cost, path = state[len(candidates)-1]
        plan = []
        for k, (a, b) in enumerate(zip(path, path[1:])):
            plan.append({"id": k+1, "start_word": candidates[a][1],
                         "end_word": candidates[b][1]-1,
                         "start_s": candidates[a][0], "end_s": candidates[b][0],
                         "cam_type": CAMERAS[k % len(CAMERAS)],
                         "set": SETS[(k//2) % len(SETS)],
                         "description": f"Plano {k+1}: {SETS[(k//2) % len(SETS)]}", "props": []})
        if not validate(plan, words, duration, perfil):
            median = statistics.median(s["end_s"]-s["start_s"] for s in plan)
            solutions.append((cost/count + 5*abs(median-diana), plan))
    if not solutions:
        raise ValueError("No hay partición PSX válida en los inicios de palabra; revisa pausas y duración")
    return min(solutions, key=lambda item: item[0])[1]


def absorb_tail(plan, words, total, perfil=None):
    """La voz real termina después del plan (cola de audio): si el último plano pasaría de 2,5 s,
    se parte en dos en un inicio de palabra (plano de cierre) en vez de alargarlo fuera de banda."""
    lim = limites(perfil)
    smin, smax = lim["shot"]["min"], lim["shot"]["max"]
    diana = (lim["median"]["min"] + lim["median"]["max"]) / 2
    if not plan or len(plan) >= lim["count"]["max"]:
        return plan
    last = plan[-1]
    a = float(last["start_s"] if "start_s" in last else words[int(last["start_word"])]["start"])
    if total - a <= smax + 1e-6:
        return plan
    best = None
    for i, w in enumerate(words):
        s = float(w["start"])
        first, second = s - a, total - s
        if i == 0 or not (smin - 1e-6 <= first <= smax + 1e-6 and smin - 1e-6 <= second <= smax + 1e-6):
            continue
        if "start_word" in last and not int(last["start_word"]) < i:
            continue
        score = abs(first - diana) + abs(second - diana)
        if best is None or score < best[0]:
            best = (score, i, s)
    if best is None:
        return plan
    _, i, s = best
    closing = dict(last)
    closing["id"] = len(plan) + 1
    closing["start_s"], closing["end_s"] = s, total
    if "start_word" in last:
        closing["start_word"] = i
        closing["end_word"] = len(words) - 1 if last.get("end_word") is None else max(int(last["end_word"]), i)
        last = dict(last, end_word=i - 1)
    last = dict(last, end_s=s)
    camera = next((c for c in CAMERAS if c != last.get("cam_type")), last.get("cam_type"))
    closing["cam_type"] = camera
    closing["description"] = f"Plano {closing['id']}: cierre en {closing.get('set')}"
    return plan[:-1] + [last, closing]
