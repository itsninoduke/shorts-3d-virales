#!/usr/bin/env python3
"""Gate de variedad de escenarios: PASA/FALLA (0/1) + qa_variedad.json + qa_variedad.jpg.

Uso: qa_variedad.py <carpeta_short | plan_calco.json | planos.json> [--formato X] [--imagenes DIR] [--json]
Umbrales: clave `variety` del JSON del formato (pipeline/formatos/<id>.json).
Las imágenes (stills/, imagenes/ o frames/) se leen solo si existen: sin ellas se valida el plan.
"""
import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import registro  # noqa: E402
import variedad  # noqa: E402


def _cargar_plan(path):
    """Devuelve (plan, carpeta_base, meta)."""
    path = Path(path)
    if path.is_file():
        return json.loads(path.read_text(encoding="utf-8")), path.parent, {}
    meta = {}
    if (path / "meta.json").is_file():
        meta = json.loads((path / "meta.json").read_text(encoding="utf-8"))
    # W60: shots.json (derivado del plan, con tiempos y `lugar`/`tipo`/`tramos`) manda si trae `lugar` en todos los planos;
    # el plan.json de un 3d-animado calco solo trae palabras y descripciones, sin duraciones con las que ponderar.
    sj = path / "shots.json"
    if sj.is_file():
        try:
            plan = json.loads(sj.read_text(encoding="utf-8"))
            if isinstance(plan, list) and plan and all(isinstance(p, dict) and p.get("lugar") and p.get("tipo") for p in plan):
                return plan, path, meta
        except ValueError:
            pass
    for name in ("planos.json", "plan.json", "plan_calco.json", "shots.json"):
        if (path / name).is_file():
            plan = json.loads((path / name).read_text(encoding="utf-8"))
            if isinstance(plan, dict) and "planos" not in plan:
                continue
            return plan, path, meta
    raise SystemExit(f"{path}: no hay planos.json, plan.json ni shots.json")


def _imagenes(base, shots, explicit=None):
    """{n: ruta}: un cuadro por plano (foto declarada, --imagenes, stills/, imagenes/, frames/)."""
    base = Path(base)
    found = {}
    folders = [Path(explicit)] if explicit else [base / "stills", base / "imagenes", base / "frames"]
    real = [s for s in shots if s.get("tramo") is None]
    for s in real:
        n = s["n"]
        cands = [base / s["foto"]] if s.get("foto") else []
        for folder in folders:
            if isinstance(n, int):
                cands += [folder / f"shot_{n:02d}.png", folder / f"{n:02d}.png", folder / f"{n:02d}.jpg",
                          folder / f"p{n:02d}.jpg", folder / f"p{n:02d}.png"]
        hit = next((c for c in cands if c.is_file()), None)
        if hit:
            found[n] = hit
    if not found:
        pngs = []
        for folder in folders:
            if folder.is_dir():
                pngs = sorted(folder.glob("*.png")) + sorted(folder.glob("*.jpg"))
                break
        if pngs and len(pngs) == len(real):
            found = {s["n"]: p for s, p in zip(real, pngs)}
    return found


def hoja(shots, imgs, out):
    """Hoja de contacto del short: usa contacto.hoja (borde verde = hay cuadro, naranja = falta)."""
    import contacto
    reales = [s for s in shots if s.get("tramo") is None]
    items = [{"imagen": imgs.get(s["n"]), "ok": s["n"] in imgs,
              "etiqueta": f"{s['n']} {s['lugar']} · {s['tipo']}/{s['camara']}"} for s in reales]
    return contacto.hoja(items, out, cols=6, celda=(160, 284))


def evaluar(target, formato=None, imagenes=None, escribir=True):
    plan, base, meta = _cargar_plan(target)
    formato = formato or meta.get("formato") or (plan.get("formato") if isinstance(plan, dict) else None) or "low-poly"
    lim = variedad.limites(registro.get_format(formato))
    if not lim["aplica"]:
        return {"gate": "qa_variedad", "formato": formato, "passed": True, "errors": [], "measures": {"aplica": False}}
    shots, faltan = variedad.normalizar(plan)
    errors, med = [], {"planos": len(shots)}
    if faltan:
        errors.append(f"Planos sin `lugar` o `tipo` válido: {faltan[:12]}. Rellena lugar, tipo y camara en el plan")
    else:
        errs, med = variedad.comprobar(shots, lim)
        errors += errs
    imgs = _imagenes(base, shots, imagenes)
    if imgs:
        hashes = {n: variedad.dhash(p) for n, p in imgs.items()}
        errs, m2 = variedad.comprobar_imagenes(hashes, lim, {s["n"] for s in shots if s["continuidad"]})
        errors += errs
        med.update(m2)
    else:
        med["imagenes"] = 0
    result = {"gate": "qa_variedad", "formato": formato, "passed": not errors, "errors": errors, "measures": med}
    if escribir and Path(target).is_dir():
        gates = Path(target) / ".gates"
        gates.mkdir(exist_ok=True)
        text = json.dumps(result, indent=2, ensure_ascii=False)
        (gates / "qa_variedad.json").write_text(text, encoding="utf-8")
        (Path(target) / "qa_variedad.json").write_text(text, encoding="utf-8")
        if imgs and not faltan:
            hoja(shots, imgs, Path(target) / "qa_variedad.jpg")
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("target")
    ap.add_argument("--formato")
    ap.add_argument("--imagenes")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--video", help="ignorado (compatibilidad con gates de la etapa qa)")
    a = ap.parse_args()
    res = evaluar(a.target, a.formato, a.imagenes)
    if a.json:
        print(json.dumps(res, ensure_ascii=False))
    else:
        print("PASA" if res["passed"] else "FALLA", json.dumps(res["measures"], ensure_ascii=False))
        for e in res["errors"]:
            print(" -", e)
    sys.exit(0 if res["passed"] else 1)


if __name__ == "__main__":
    main()
