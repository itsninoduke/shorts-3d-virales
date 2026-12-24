#!/usr/bin/env python3
"""Linter de guion para canal faceless ES. Mide bandas en español.

Bandas calibradas al pipeline de 30s shorts (~83 palabras, ~9 planos):
- Palabras: 70-96 (diana 83)
- WPS: 2.3-3.2 (diana 2.77)
- Frases: 4-8 (diana 6)
- Mono-tema: 1 sola pregunta central

Pasa o falla; no arregla nada.
"""
import argparse
import math
import re
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from registro import get_format, format_ids
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

BANDS = get_format()["lint"]


def count_words(text: str) -> int:
    return len(text.split())


def count_sentences(text: str) -> int:
    # Solo signos de cierre: ¿ y ¡ abren frase, no la terminan.
    ends = re.findall(r'[.!?…]+', text)
    return max(len(ends), 1)


CALCO_3DANIM_VOZ_MIN = 25     # calco 3d-animado: voz mínima en segundos (el video sigue ≥ 30 s)
CALCO_CARTOON_PALABRAS = 260   # calco cartoon: tope de palabras (el original dura ~59 s)
CALCO_CARTOON_WPS = 4.0


def estimate_duration(word_count: int, wps: float | None = None) -> float:
    return word_count / (wps if wps is not None else get_format()["lint"]["wps"]["target"])


def lint(text: str, duration_s: float | None = None, formato: str | None = "low-poly", estilo="actual",
         calco: bool = False) -> tuple[list[str], list[str]]:
    """`calco=True`: el guion es un calco aprobado de un video ajeno; no se le exige la apertura
    «¿Qué pasa si…?»/«Así funciona…» (las demás reglas, palabras, ritmo, voseo y frases, siguen vigentes)."""
    if formato in (None, "actual"):
        formato = "low-poly"
    bands = get_format(formato, estilo=estilo)["lint"]
    mode = bands["mode"]
    if mode == "roblox":
        spoken = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))
        wc = count_words(spoken)
        errors = []
        tope = bands["words"]["max"] + (60 if calco else 0)   # un calco lleva el ritmo hablado de la referencia (hasta 200 palabras)
        if not bands["words"]["min"] <= wc <= tope:
            errors.append(f"Roblox necesita {bands['words']['min']}–{tope} palabras; recibido {wc}")
        if spoken.count("«") != spoken.count("»"):
            errors.append("Cierra las comillas «» del diálogo gritado")
        if duration_s is not None and not bands["duration_s"]["min"] <= duration_s <= bands["duration_s"]["max"]:
            errors.append(f"Roblox necesita {bands['duration_s']['min']:g}–{bands['duration_s']['max']:g} segundos")
        # Historia: admite diálogos, preguntas y onomatopeyas sin mono-tema.
        return errors, []
    errors = []
    warnings = []

    text = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#")).strip()
    wc = count_words(text)
    sc = count_sentences(text)
    wps_band = bands["wps"]
    default_wps = wps_band["target"]
    dur = duration_s if duration_s is not None else estimate_duration(wc, default_wps)
    if not math.isfinite(dur) or dur <= 0:
        return ["Duración inválida: debe ser positiva y finita"], []
    wps = wc / dur if dur > 0 else 0
    if mode == "cartoon":
        # calco de un short ajeno de ~1 min: tiene el ritmo y la longitud del original (≈220 palabras, 3,8 pal/s)
        tope_pal = max(bands["words"]["max"], CALCO_CARTOON_PALABRAS) if calco else bands["words"]["max"]
        tope_wps = max(wps_band["max"], CALCO_CARTOON_WPS) if calco else wps_band["max"]
        if not bands["words"]["min"] <= wc <= tope_pal:
            errors.append(f"Cartoon exige {bands['words']['min']}–{tope_pal} palabras; hay {wc}")
        if not bands["duration_s"]["min"] <= dur <= bands["duration_s"]["max"]:
            errors.append(f"Cartoon exige {bands['duration_s']['min']}–{bands['duration_s']['max']} s; duración {'real' if duration_s is not None else 'estimada'} {dur:.1f} s")
        if wps > tope_wps:
            errors.append(f"Narración demasiado rápida: {wps:.2f} palabras/s")
        if re.search(r'\b(vos|sos|tenés|podés|querés|hacé|mirá|vení|decime)\b', text, re.I):
            errors.append("Usa tuteo y español neutro, sin voseo")
        return errors, warnings
    if mode == "3d-animado":
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        # W60: un calco de un short ajeno de ~30 s tiene la voz del original (≈ 28 s) y planos largos con tramos:
        # la voz solo pide CALCO_3DANIM_VOZ_MIN s (el video sigue exigiendo ≥ 30 s en qa_short) y no se exige una frase por plano.
        dur_min = min(bands["duration_s"]["min"], CALCO_3DANIM_VOZ_MIN) if calco else bands["duration_s"]["min"]
        if not dur_min <= dur <= bands["duration_s"]["max"]:
            errors.append(f"Duración {dur:.1f}s fuera de {dur_min:g}-{bands['duration_s']['max']:g} s")
        if not calco and not re.match(r"(?:¿Qué pasa si\b|Así funciona\b)", text, re.IGNORECASE):
            errors.append("Empieza con «¿Qué pasa si…?» o «Así funciona…»")
        if not calco:
            if not bands["sentences"]["min"] <= len(lines) <= bands["sentences"]["max"]:
                errors.append("Usa 10-40 planos, una frase por línea")
            for i, line in enumerate(lines, 1):
                if count_sentences(line) != 1 or not re.search(r"[.!?…]$", line):
                    errors.append(f"Plano {i}: escribe una sola frase con cierre")
                duration = count_words(line) / wps
                if not bands["line_duration_s"]["min"] <= duration <= bands["line_duration_s"]["max"]:
                    errors.append(f"Plano {i}: duración estimada {duration:.2f}s fuera de 1,5-3 s")
        if re.search(r"\b(vos|sos|tenés|podés|mirá|hacé|decime)\b", text, re.IGNORECASE):
            errors.append("Usa español neutro y tuteo, sin voseo")

    # Word count
    if wc < bands["words"]["min"]:
        errors.append(f"Muy corto: {wc} palabras (min {bands['words']['min']})")
    elif wc > bands["words"]["max"]:
        errors.append(f"Muy largo: {wc} palabras (max {bands['words']['max']})")

    # WPS
    if wps < wps_band["min"]:
        warnings.append(f"WPS bajo: {wps:.2f} (min {wps_band['min']})")
    elif wps > wps_band["max"]:
        errors.append(f"WPS alto: {wps:.2f} (max {wps_band['max']})")

    # Sentences
    if sc < bands["sentences"]["min"]:
        warnings.append(f"Pocas frases: {sc} (min {bands['sentences']['min']})")
    elif sc > bands["sentences"]["max"]:
        warnings.append(f"Muchas frases: {sc} (max {bands['sentences']['max']}) — simplificar")

    # Mono-tema: check for question marks (should be 1-2 max)
    questions = re.findall(r'\?', text)
    if len(questions) > bands["questions_max"]:
        warnings.append(f"{len(questions)} preguntas detectadas — mono-tema = 1 pregunta central")

    # Filler words ES
    fillers_es = [
        r'\bbásicamente\b', r'\bliteralmente\b', r'\bde hecho\b',
        r'\ben realidad\b', r'\bdigamos\b', r'\bo sea\b',
    ]
    for pattern in fillers_es:
        if re.search(pattern, text, re.IGNORECASE):
            word = re.search(pattern, text, re.IGNORECASE).group()
            warnings.append(f"Filler detectado: '{word}' — quitar para densidad")

    return errors, warnings


def main():
    p = argparse.ArgumentParser(description="Lint de guion ES para canal-faceless")
    p.add_argument("text_file", help="say.txt o script.txt")
    p.add_argument("--duration", type=float, help="duración real en segundos (si ya tienes el wav)")
    p.add_argument("--formato", choices=[*format_ids(), "actual", "micro-historia"], default="low-poly")
    p.add_argument("--strict", action="store_true", help="warnings también fallan")
    p.add_argument("--estilo",choices=["actual","psx"],default="actual")
    p.add_argument("--perfil", choices=["corto", "largo"], default="corto",
                   help="largo = guion del short original (37-61 s), con --guion-formato")
    p.add_argument("--calco", action="store_true",
                   help="el guion es un calco aprobado: no exige la apertura «¿Qué pasa si…?»; el resto de reglas sigue igual "
                        "(`studio.py lint` lo pasa solo si meta.json trae «calco»)")
    p.add_argument("--guion-formato", choices=["que-pasaria-si", "historia-rara", "cuerpo"], default="que-pasaria-si")
    args = p.parse_args()

    path = Path(args.text_file)
    if not path.exists():
        sys.exit(f"No existe: {path}")

    text = "\n".join(line for line in path.read_text(encoding="utf-8").splitlines()
                     if not line.lstrip().startswith("#")).strip()
    if not text:
        sys.exit("Archivo vacío")

    if args.perfil == "largo":
        import lowpoly_guion
        errors, warnings, m = lowpoly_guion.lint(text, args.guion_formato, args.duration)
        print(f"  Guion largo ({args.guion_formato}): {m['n']} palabras, {m['frases']} frases, {m['dur']:.0f} s")
        for message in errors:
            print("ERROR: " + message)
        for message in warnings:
            print("AVISO: " + message)
        failed = bool(errors) or (args.strict and bool(warnings))
        print("FALLA" if failed else "PASA")
        return 1 if failed else 0

    if args.formato == "micro-historia":
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        from pipeline.ia_video.guion import lint as lint_historia
        errors, warnings = lint_historia(path.read_text(encoding="utf-8"))      # con sus «## Plano 01»: `text` va sin ellos
        for message in errors:
            print("ERROR: " + message)
        for message in warnings:
            print("AVISO: " + message)
        failed = bool(errors) or (args.strict and bool(warnings))
        print("FALLA" if failed else "PASA")
        return 1 if failed else 0

    if args.formato == "3d-animado":
        text = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#")).strip()
    errors, warnings = lint(text, args.duration, args.formato, args.estilo, calco=args.calco)

    wc = count_words(text)
    bands = get_format(args.formato, estilo=args.estilo)["lint"]
    dur = args.duration if args.duration is not None else bands.get("display_duration", estimate_duration(wc, bands["wps"]["target"]))
    wps = wc / dur if dur > 0 else 0
    sc = count_sentences(text)

    print(f"\n  Guion: {path.name}")
    print(f"  Palabras: {wc}  |  WPS: {wps:.2f}  |  Frases: {sc}  |  Duración est.: {dur:.1f}s\n")

    if warnings:
        for w in warnings:
            print(f"  \033[33mAVISO\033[0m {w}")
    if errors:
        for e in errors:
            print(f"  \033[31mERROR\033[0m {e}")

    fail = bool(errors) or (args.strict and bool(warnings))
    if fail:
        print(f"\n  \033[31mFAIL\033[0m — corregir antes de producir.\n")
        sys.exit(1)
    else:
        print(f"\n  \033[32mPASA\033[0m\n")


if __name__ == "__main__":
    sys.exit(main())
