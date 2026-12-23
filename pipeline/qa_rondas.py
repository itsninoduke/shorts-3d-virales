#!/usr/bin/env python3
"""Gate qa_rondas: el veredicto del revisor fresco (auditar --gate) como puerta del QA del formato.

Uso: qa_rondas.py <carpeta_short> [--etapa review|stills] [--exigir-piso] [--json]
PASA (con aceptación humana explícita si hay planos bajo la barra) sale con código 0; FALLA con 1. Sin veredicto de revisor FALLA:
nadie se salta la revisión porque el gate «no encuentra nada». Escribe .gates/qa_rondas.json.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rondas  # noqa: E402


def evaluar(short, etapa="review", exigir_piso=False, escribir=True):
    short = Path(short)
    try:
        ok, lineas = rondas.gate(short, etapa, exigir_piso)
    except (OSError, ValueError, KeyError) as exc:
        ok, lineas = False, [f"FALLA {etapa}: {exc}"]
    aceptados = rondas.aceptados_bajo_barra(short, etapa) if ok else []
    res = {"gate": "qa_rondas", "etapa": etapa, "passed": ok, "aceptados_bajo_barra": aceptados,
           "errors": [] if ok else [l for l in lineas if not l.startswith("AVISO")] or lineas,
           "warnings": [l for l in lineas if l.startswith(("AVISO", "ACEPTADO"))] if ok else [], "lines": lineas}
    if escribir and short.is_dir():
        gates = short / ".gates"
        gates.mkdir(exist_ok=True)
        (gates / "qa_rondas.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    return res


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("short")
    ap.add_argument("--etapa", choices=["stills", "review"], default="review")
    ap.add_argument("--exigir-piso", action="store_true")
    ap.add_argument("--json", action="store_true", dest="json_out")
    ap.add_argument("--video", help="ignorado (compatibilidad con gates de la etapa qa)")
    a = ap.parse_args()
    res = evaluar(a.short, a.etapa, a.exigir_piso)
    if a.json_out:
        print(json.dumps(res, ensure_ascii=False))
    else:
        print("\n".join(res["lines"]))
    sys.exit(0 if res["passed"] else 1)


if __name__ == "__main__":
    main()
