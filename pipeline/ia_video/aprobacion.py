#!/usr/bin/env python3
"""Puerta «escena de prueba → aprobación → lote» de los formatos de video IA.

Orden: storyboard (un fotograma inicial por plano) → escena de prueba (una generación de 3 planos en un
lugar) → estimado completo → `aprobar` → lote. Sin `aprobado.json` válido el lote y el montaje no corren.
Si cambias planos.json, biblia.json o guion.md después de aprobar, la aprobación caduca.
"""
import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from pipeline.ia_video.common import generations, load_project, read_json, write_json
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

NOMBRES = ("planos.json", "biblia.json", "guion.md")


def huella(base):
    digest = hashlib.sha256()
    for name in NOMBRES:
        digest.update(name.encode() + b"\0" + (Path(base) / name).read_bytes() + b"\0")
    return digest.hexdigest()


def estado(base):
    """(válido, motivo). Válido solo si aprobado.json existe y su huella coincide con el plan actual."""
    path = Path(base) / "aprobado.json"
    if not path.is_file():
        return False, "falta aprobado.json: entrega el storyboard y la escena de prueba y pide el sí del usuario"
    try:
        data = read_json(path)
        if not data.get("aprobado") or data.get("huella") != huella(base):
            return False, "la aprobación caducó: cambió planos.json, biblia.json o guion.md después de aprobar"
    except (OSError, ValueError, TypeError):
        return False, "aprobado.json ilegible"
    return True, "aprobado el " + data.get("fecha", "?")


def requerir(base, sin_aprobacion=False):
    """Bloquea el lote y el montaje sin aprobación. `--sin-aprobacion` solo para corridas automáticas explícitas."""
    base = Path(base)
    ok, why = estado(base)
    if ok:
        return
    if sin_aprobacion:
        (base / ".gates").mkdir(exist_ok=True)
        write_json(base / ".gates/sin_aprobacion.json", {"motivo": why, "ts": datetime.now(timezone.utc).isoformat()})
        return
    raise ValueError(f"Sin aprobación: {why}")


def aprobar(base):
    base = Path(base)
    plan, _ = load_project(base)
    problems = []
    estimate = base / "estimado.json"
    if not estimate.is_file() or read_json(estimate).get("estado") != "ESTIMADO":
        problems.append("falta un estimado completo (studio.py estimar)")
    elif any((base / n).stat().st_mtime > estimate.stat().st_mtime for n in NOMBRES):
        problems.append("el estimado es anterior al último cambio del plan: vuelve a estimar")
    for name in ("storyboard.pdf", "storyboard.jpg"):
        if not (base / name).is_file():
            problems.append(f"falta {name} (storyboard desde los fotogramas iniciales)")
        elif any((base / n).stat().st_mtime > (base / name).stat().st_mtime for n in NOMBRES):
            problems.append(f"{name} es anterior al último cambio del plan: vuelve a hacer el storyboard")
    missing = [s["plano"] for s in plan["planos"] if not (base / f"imagenes/{s['plano']:02d}.png").is_file()]
    if missing:
        problems.append(f"faltan fotogramas iniciales de los planos {missing}")
    pilot = (plan.get("escena_prueba") or {"generacion": generations(plan)[0]["id"]})["generacion"]
    clip = next(g["clip"] for g in generations(plan) if g["id"] == pilot)
    if not (base / clip).is_file():
        problems.append(f"falta la escena de prueba generada ({clip})")
    if problems:
        raise ValueError("No se puede aprobar: " + "; ".join(problems))
    estimado = read_json(estimate)
    data = {"aprobado": True, "fecha": datetime.now(timezone.utc).isoformat(timespec="seconds"), "huella": huella(base),
            "escena_prueba": pilot, "total_estimado": estimado["total"], "lote_restante": estimado["lote_restante"]}
    write_json(base / "aprobado.json", data)
    return data


def lote(base, sin_aprobacion=False):
    """Generaciones pendientes del lote (todas menos la escena de prueba). Exige aprobación."""
    base = Path(base)
    requerir(base, sin_aprobacion)
    plan, _ = load_project(base)
    pilot = (plan.get("escena_prueba") or {"generacion": generations(plan)[0]["id"]})["generacion"]
    prompts = read_json(base / "prompts.json")
    pending = [g for g in prompts["generaciones"] if g["generacion"] != pilot and not (base / g["guardar_en"]).is_file()]
    shots = [p for p in prompts["planos"] if not (base / p["imagen"]["guardar_en"]).is_file()]
    result = {"escena_prueba": pilot, "fotogramas_pendientes": shots, "generaciones_pendientes": pending}
    write_json(base / "lote.json", result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("comando", choices=("aprobar", "estado", "lote"))
    parser.add_argument("short", type=Path)
    parser.add_argument("--sin-aprobacion", action="store_true")
    args = parser.parse_args()
    try:
        if args.comando == "aprobar":
            print(json.dumps(aprobar(args.short), ensure_ascii=False, indent=2))
        elif args.comando == "lote":
            result = lote(args.short, args.sin_aprobacion)
            print(f"lote.json: {len(result['fotogramas_pendientes'])} fotogramas y {len(result['generaciones_pendientes'])} generaciones por lanzar")
        else:
            ok, why = estado(args.short)
            print(("APROBADO — " if ok else "SIN APROBAR — ") + why)
            return 0 if ok else 1
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"FALLA: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
