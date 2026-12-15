#!/usr/bin/env python3 -I
"""Linter de guion para canal faceless ES. Mide bandas en espanol.

Bandas calibradas al pipeline de 30s shorts (~83 palabras, ~9 planos):
- Palabras: 70-96 (diana 83)
- WPS: 2.3-3.2 (diana 2.77)
- Frases: 4-8 (diana 6)
- Mono-tema: 1 sola pregunta central

Pasa o falla; no arregla nada.
"""
import argparse
import re
import sys
from pathlib import Path

BANDS = {
    "words": {"min": 70, "max": 96, "target": 83, "label": "palabras"},
    "wps": {"min": 2.3, "max": 3.2, "target": 2.77, "label": "palabras/segundo"},
    "sentences": {"min": 4, "max": 8, "target": 6, "label": "frases"},
}


def count_words(text: str) -> int:
    return len(text.split())


def count_sentences(text: str) -> int:
    ends = re.findall(r'[.!?¿¡…]+', text)
    return max(len(ends), 1)


def estimate_duration(word_count: int, wps: float = 2.77) -> float:
    return word_count / wps


def lint(text: str, duration_s: float | None = None) -> list[str]:
    errors = []
    warnings = []

    wc = count_words(text)
    sc = count_sentences(text)
    dur = duration_s or estimate_duration(wc)
    wps = wc / dur if dur > 0 else 0

    # Word count
    if wc < BANDS["words"]["min"]:
        errors.append(f"Muy corto: {wc} palabras (min {BANDS['words']['min']})")
    elif wc > BANDS["words"]["max"]:
        errors.append(f"Muy largo: {wc} palabras (max {BANDS['words']['max']})")

    # WPS
    if wps < BANDS["wps"]["min"]:
        warnings.append(f"WPS bajo: {wps:.2f} (min {BANDS['wps']['min']})")
    elif wps > BANDS["wps"]["max"]:
        errors.append(f"WPS alto: {wps:.2f} (max {BANDS['wps']['max']}) — habla rapido, pierde retencion")

    # Sentences
    if sc < BANDS["sentences"]["min"]:
        warnings.append(f"Pocas frases: {sc} (min {BANDS['sentences']['min']})")
    elif sc > BANDS["sentences"]["max"]:
        warnings.append(f"Muchas frases: {sc} (max {BANDS['sentences']['max']}) — simplificar")

    # Mono-tema: check for question marks (should be 1-2 max)
    questions = re.findall(r'\?', text)
    if len(questions) > 2:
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
    p.add_argument("--duration", type=float, help="duracion real en segundos (si ya tienes el wav)")
    p.add_argument("--strict", action="store_true", help="warnings tambien fallan")
    args = p.parse_args()

    path = Path(args.text_file)
    if not path.exists():
        sys.exit(f"No existe: {path}")

    text = path.read_text().strip()
    if not text:
        sys.exit("Archivo vacio")

    errors, warnings = lint(text, args.duration)

    wc = count_words(text)
    dur = args.duration or estimate_duration(wc)
    wps = wc / dur if dur > 0 else 0
    sc = count_sentences(text)

    print(f"\n  Guion: {path.name}")
    print(f"  Palabras: {wc}  |  WPS: {wps:.2f}  |  Frases: {sc}  |  Duracion est.: {dur:.1f}s\n")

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
    main()
