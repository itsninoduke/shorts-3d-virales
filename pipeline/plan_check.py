#!/usr/bin/env python3
"""Gate: valida guion + plan de planos ANTES de build. FAIL bloquea render.

Verifica:
- say.txt pasa lint_es.py (70-96 palabras, 2.3-3.2 w/s, mono-tema)
- facts.md existe con >=2 fuentes por dato
- shots.json válido (6-14 planos, 1.5-5s cada uno, cortes en inicio de palabra)
- Duración total cuadra con la voz (tolerancia 2s)
- Calco importado (facts.md «# Calco» sin datos): se admite hasta que el guion propio traiga sus datos
- Roblox: ficción declarada, 70–140 palabras, 30–60 planos / 35–60 s, mediana 0,8–1,6 s
"""
import argparse
import json
import math
import statistics
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import psx_plan
from registro import get_format, project_format
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

SHOT_COUNT = get_format()["plan"]["count"]
SHOT_DUR = get_format()["plan"]["shot_duration"]
WORD_ALIGN_TOL = get_format()["plan"]["word_align_tol"]
DURATION_TOL = get_format()["plan"]["duration_tol"]


def roblox_meta(short_dir):
    meta = short_dir / "meta.json"
    data = json.loads(meta.read_text(encoding="utf-8")) if meta.exists() else {}
    return data if data.get("formato") in ("roblox", "roblox-premium") else {}


def es_cartoon(short_dir):
    meta = short_dir / "meta.json"
    return meta.exists() and json.loads(meta.read_text(encoding="utf-8")).get("formato") == "cartoon"


def check_say(short_dir: Path) -> list[str]:
    """Check say.txt exists and passes lint rules."""
    say = short_dir / "say.txt"
    if not say.exists():
        return [f"say.txt no existe en {short_dir}"]

    text = say.read_text(encoding="utf-8").strip()
    if not text:
        return ["say.txt está vacío"]
    if es_cartoon(short_dir):
        if not __package__:
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            from lint_es import lint
        else:
            from .lint_es import lint
        meta_c = json.loads((short_dir / "meta.json").read_text(encoding="utf-8"))
        return lint(text, get_voice_duration(short_dir), "cartoon", calco=bool(meta_c.get("calco")))[0]   # W60: calco = ritmo del original

    if is_3danim(short_dir):
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from lint_es import lint
        calco = es_calco_3danim(short_dir)
        errors, warnings = lint(text, get_voice_duration(short_dir), "3d-animado", calco=calco)
        if calco:   # W60: un calco de ~30 s tiene las frases del original; «pocas frases» no lo frena
            warnings = [w for w in warnings if not w.startswith("Pocas frases")]
        return errors + warnings

    if roblox_meta(short_dir):
        # Import local compatible con python -I.
        import importlib.util
        spec = importlib.util.spec_from_file_location("lint_roblox", Path(__file__).with_name("lint_es.py"))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module.lint(text, formato=roblox_meta(short_dir)["formato"], calco=bool(roblox_meta(short_dir).get("calco")))[0]
    errors = []
    words = text.split()
    wc = len(words)

    bands = project_format(short_dir)["lint"]
    if wc < bands["words"]["min"]:
        errors.append(f"Guion muy corto: {wc} palabras (min {bands['words']['min']})")
    elif wc > bands["words"]["max"]:
        errors.append(f"Guion muy largo: {wc} palabras (max {bands['words']['max']})")

    # Solo signos de cierre: ¿ y ¡ abren frase, no la terminan.
    sentences = re.findall(r'[.!?…]+', text)
    sc = max(len(sentences), 1)
    if sc < bands["sentences"]["min"]:
        errors.append(f"Pocas frases: {sc} (min 4)")
    elif sc > bands["sentences"]["max"]:
        errors.append(f"Muchas frases: {sc} (max 8)")

    questions = re.findall(r'\?', text)
    if len(questions) > bands["questions_max"]:
        errors.append(f"{len(questions)} preguntas — mono-tema = max 2")

    fillers = [r'\bbásicamente\b', r'\bliteralmente\b', r'\bde hecho\b',
               r'\ben realidad\b', r'\bdigamos\b', r'\bo sea\b']
    for pat in fillers:
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            errors.append(f"Filler: '{m.group()}'")

    return errors


def check_facts(short_dir: Path) -> list[str]:
    """Check facts.md has >=2 sources per claim."""
    facts = short_dir / "facts.md"
    if not facts.exists():
        return ["facts.md no existe"]

    text = facts.read_text(encoding="utf-8").strip()
    if not text:
        return ["facts.md está vacío"]
    if es_cartoon(short_dir):
        meta = json.loads((short_dir / "meta.json").read_text(encoding="utf-8"))
        if meta.get("ficcion") is True and text.startswith("# Ficción") and not re.search(r'^-\s+', text, re.M):
            return []  # Declaración explícita de ficción, sin afirmaciones reales enumeradas.

    if text.startswith("# Calco") and not re.search(r'^-\s+', text, re.M):
        meta_path = short_dir / "meta.json"
        meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
        if meta.get("calco"):
            return []  # Plano importado de una referencia: los datos propios se verifican al escribir el guion.

    if roblox_meta(short_dir).get("ficcion") is True and not re.search(r'^-\s+', text, re.MULTILINE):
        return []  # Historia declarada ficticia sin afirmaciones documentales.
    errors = []
    claims = re.split(r'^-\s+', text, flags=re.MULTILINE)
    # Lo que va antes del primer "- " es encabezado/comentario, no un dato.
    if not text.startswith("-"):
        claims = claims[1:]
    claims = [c.strip() for c in claims if c.strip()]

    if not claims:
        errors.append("facts.md no tiene datos (líneas con '- ')")
        return errors

    for i, claim in enumerate(claims, 1):
        source_lines = re.findall(r'(?i)fuente\s*\d*\s*:', claim)
        if len(source_lines) < 2:
            first_line = claim.split('\n')[0][:60]
            errors.append(f"Dato #{i} tiene {len(source_lines)} fuente(s), necesita >=2: '{first_line}...'")

    return errors


def is_3danim(short_dir):
    path = short_dir / "meta.json"
    return path.exists() and json.loads(path.read_text(encoding="utf-8")).get("formato") == "3d-animado"


CALCO_3DANIM_PLANOS_MIN = 3   # W60: un calco 3d-animado de ~30 s son pocos planos largos, cada uno con sus tramos de cámara


def es_calco_3danim(short_dir) -> bool:
    path = Path(short_dir) / "meta.json"
    if not path.exists():
        return False
    meta = json.loads(path.read_text(encoding="utf-8"))
    return meta.get("formato") == "3d-animado" and bool(meta.get("calco"))


def check_shots(short_dir: Path, voice_duration: float | None = None, estilo=None) -> list[str]:
    """Check shots.json structure and timing."""
    shots_file = short_dir / "shots.json"
    if not shots_file.exists():
        return ["shots.json no existe"]

    try:
        shots = json.loads(shots_file.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        return [f"shots.json JSON inválido: {e}"]

    if not isinstance(shots, list):
        return ["shots.json debe ser una lista de planos"]

    try:
        meta_path = short_dir / "meta.json"
        meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
        if (estilo or meta.get("estilo")) == "psx":
            words = json.loads((short_dir / "words.json").read_text(encoding="utf-8"))
            errors = psx_plan.validate(shots, words, perfil=meta.get("perfil"))
            if voice_duration is not None and shots and abs(float(shots[-1]["end_s"])-voice_duration)>DURATION_TOL:
                errors.append("PSX: duración del plan y voz difieren más de 2s")
            return errors
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return [f"PSX: {exc}"]

    limits = project_format(short_dir, estilo=estilo)["plan"]
    errors = []
    is_roblox = bool(roblox_meta(short_dir))
    is_cartoon = es_cartoon(short_dir)
    is_anim = is_3danim(short_dir)
    count_limits = limits["count"]
    dur_limits = limits["shot_duration"]

    calco_anim = es_calco_3danim(short_dir)
    cuenta_min = min(count_limits["min"], CALCO_3DANIM_PLANOS_MIN) if calco_anim else count_limits["min"]
    if len(shots) < cuenta_min:
        errors.append(f"Solo {len(shots)} planos (min {cuenta_min})")
    elif len(shots) > count_limits["max"]:
        errors.append(f"{len(shots)} planos (max {count_limits['max']})")
    if is_3danim(short_dir) and not calco_anim and (short_dir / "say.txt").exists():
        lines = [line for line in (short_dir / "say.txt").read_text(encoding="utf-8").splitlines()
                 if line.strip() and not line.lstrip().startswith("#")]
        if len(lines) != len(shots):
            errors.append("3d-animado requiere una frase de say.txt por plano")

    required_keys = {"id", "start_s", "end_s", "description"}
    for i, shot in enumerate(shots):
        missing = required_keys - set(shot.keys())
        if missing:
            errors.append(f"Plano #{i+1}: faltan campos {missing}")
            continue

        if is_roblox and (not all(isinstance(shot[k], (int,float)) and math.isfinite(shot[k]) for k in ("start_s","end_s"))
                          or shot["start_s"] < 0 or shot["end_s"] <= shot["start_s"]):
            errors.append(f"Plano #{i+1}: intervalo inválido")
            continue
        dur = shot["end_s"] - shot["start_s"]
        if dur < dur_limits["min"] - 1e-6:
            errors.append(f"Plano #{i+1} muy corto: {dur:.2f}s (min {dur_limits['min']})")
        elif dur > dur_limits["max"] + 1e-6:
            errors.append(f"Plano #{i+1} muy largo: {dur:.2f}s (max {dur_limits['max']})")

        if i > 0:
            prev_end = shots[i-1]["end_s"]
            gap = abs(shot["start_s"] - prev_end)
            if gap > limits["gap_tol"]:
                errors.append(f"Plano #{i+1}: hueco de {gap:.2f}s entre plano {i} y {i+1}")

    if is_roblox and shots and not errors:
        durations = [s["end_s"]-s["start_s"] for s in shots]
        if shots[0]["start_s"] != 0:
            errors.append("El primer plano debe empezar en 0")
        if not limits["median_s"]["min"] <= statistics.median(durations) <= limits["median_s"]["max"]:
            errors.append(f"La mediana de planos Roblox debe estar entre {limits['median_s']['min']:g} y {limits['median_s']['max']:g} s".replace(".", ","))
        if not limits["duration_s"]["min"] <= shots[-1]["end_s"] <= limits["duration_s"]["max"]:
            errors.append(f"Roblox necesita {limits['duration_s']['min']:g}–{limits['duration_s']['max']:g} s en total")
    if shots:
        total_dur = shots[-1]["end_s"] - shots[0]["start_s"]
        if es_cartoon(short_dir):
            median = statistics.median(s["end_s"]-s["start_s"] for s in shots)
            if not limits["duration_s"]["min"] <= total_dur <= limits["duration_s"]["max"] or not limits["median_s"]["min"] <= median <= limits["median_s"]["max"]:
                errors.append(f"Cartoon exige {limits['duration_s']['min']}–{limits['duration_s']['max']} s y mediana de plano {limits['median_s']['min']}–{limits['median_s']['max']} s".replace(".", ","))
        if voice_duration is not None:
            diff = abs(total_dur - voice_duration)
            if diff > limits["duration_tol"]:
                errors.append(f"Planos duran {total_dur:.1f}s pero voz dura {voice_duration:.1f}s (diferencia {diff:.1f}s > {DURATION_TOL}s)")

    return errors


def check_word_alignment(short_dir: Path) -> list[str]:
    """Check shot cuts fall on word starts."""
    limits = project_format(short_dir)["plan"]
    if not limits["align_words"]:
        return []  # Cortes rápidos de reacción: pueden caer entre palabras.
    shots_file = short_dir / "shots.json"
    words_file = short_dir / "words.json"

    if not shots_file.exists() or not words_file.exists():
        return []

    try:
        shots = json.loads(shots_file.read_text(encoding="utf-8"))
        words = json.loads(words_file.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return []

    if not words or not shots:
        return []
    if not isinstance(words,list) or not isinstance(shots,list):
        return ["La alineación necesita listas words.json y shots.json"]
    if any(not isinstance(s,dict) or "start_s" not in s for s in shots):
        return ["La alineación necesita start_s en cada plano"]

    word_starts = [w.get("start", w.get("start_s", 0)) for w in words if isinstance(w, dict)]
    if not word_starts:
        return []

    errors = []
    for i, shot in enumerate(shots):
        if i == 0:
            continue
        try:
            cut_time = float(shot["start_s"])
            word_starts = [float(ws) for ws in word_starts]
        except (ValueError, TypeError):
            return ["La alineación contiene tiempos no numéricos"]
        closest = min(word_starts, key=lambda ws: abs(ws - cut_time))
        if abs(closest - cut_time) > limits["word_align_tol"]:
            errors.append(f"Plano #{i+1} corta a {cut_time:.2f}s, palabra más cercana a {closest:.2f}s (>{WORD_ALIGN_TOL}s)")

    return errors


def get_voice_duration(short_dir: Path) -> float | None:
    """Get voice duration from words.json or voz_cut.wav."""
    words_file = short_dir / "words.json"
    if words_file.exists():
        try:
            words = json.loads(words_file.read_text(encoding="utf-8"))
            if words and isinstance(words[-1], dict):
                return words[-1].get("end", words[-1].get("end_s", None))
        except (json.JSONDecodeError, KeyError):
            pass
    return None


def save_gate(short_dir: Path, passed: bool, errors: list[str]):
    """Write gate result to .gates/plan_check.json."""
    gates_dir = short_dir / ".gates"
    gates_dir.mkdir(exist_ok=True)
    result = {
        "gate": "plan_check",
        "passed": passed,
        "errors": errors,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    (gates_dir / "plan_check.json").write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")


def main():
    p = argparse.ArgumentParser(description="Gate: valida guion + plan antes de build")
    p.add_argument("short_dir", help="carpeta del short (shorts/brazo-dormido/)")
    p.add_argument("--json", action="store_true", dest="json_out", help="salida JSON")
    p.add_argument("--no-color", action="store_true", help="sin colores ANSI")
    p.add_argument("--estilo", choices=["actual", "psx"])
    args = p.parse_args()

    short_dir = Path(args.short_dir)
    if not short_dir.is_dir():
        sys.exit(f"No es directorio: {short_dir}")

    all_errors = []

    green = "" if args.no_color else "\033[32m"
    red = "" if args.no_color else "\033[31m"
    yellow = "" if args.no_color else "\033[33m"
    reset = "" if args.no_color else "\033[0m"
    ok = f"{green}✅{reset}"
    fail = f"{red}❌{reset}"

    if not args.json_out:
        print(f"\n  === PLAN CHECK: {short_dir.name} ===\n")

    # 1. say.txt
    say_errors = check_say(short_dir)
    all_errors.extend(say_errors)
    if not args.json_out:
        print(f"  Guion (say.txt): {ok if not say_errors else fail}")
        for e in say_errors:
            print(f"    {red}{e}{reset}")

    # 2. facts.md
    facts_errors = check_facts(short_dir)
    all_errors.extend(facts_errors)
    if not args.json_out:
        print(f"  Fuentes (facts.md): {ok if not facts_errors else fail}")
        for e in facts_errors:
            print(f"    {red}{e}{reset}")

    # 3. shots.json
    voice_dur = get_voice_duration(short_dir)
    shots_errors = check_shots(short_dir, voice_dur, args.estilo)
    all_errors.extend(shots_errors)
    if not args.json_out:
        print(f"  Planos (shots.json): {ok if not shots_errors else fail}")
        for e in shots_errors:
            print(f"    {red}{e}{reset}")

    # 4. Word alignment
    align_errors = check_word_alignment(short_dir)
    all_errors.extend(align_errors)
    if not args.json_out:
        if align_errors:
            print(f"  Cortes en palabras: {fail}")
            for e in align_errors:
                print(f"    {yellow}{e}{reset}")
        elif (short_dir / "words.json").exists():
            print(f"  Cortes en palabras: {ok}")

    # Save + verdict
    passed = len(all_errors) == 0
    save_gate(short_dir, passed, all_errors)

    if args.json_out:
        print(json.dumps({"gate": "plan_check", "passed": passed, "errors": all_errors}, indent=2, ensure_ascii=False))
    else:
        print()
        if passed:
            print(f"  {green}PASA{reset} — listo para build.\n")
        else:
            print(f"  {red}FALLA{reset} — {len(all_errors)} problema(s). Corregir antes de render.\n")

    sys.exit(0 if passed else 1)


if __name__ == "__main__":
    main()
