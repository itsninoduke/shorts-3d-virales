"""Puerta de aprobación: sin `aprobado.json` vigente no hay render ni armado (W05).

`aprobar` escribe aprobado.json con la huella del plan (planos/plan/shots + guion). Si el plan cambia después, la
aprobación caduca. Los formatos de video IA (planos.json + biblia.json) siguen usando su puerta de ia_video,
que lee el mismo aprobado.json. `--sin-aprobacion` solo para corridas automáticas explícitas y queda anotado.
"""
import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
for _p in (str(HERE), str(HERE.parent)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

ARCHIVOS = ("planos.json", "plan.json", "shots.json", "say.txt", "guion.md", "biblia.json")


def es_ia(base):
    base = Path(base)
    return (base / "planos.json").is_file() and (base / "biblia.json").is_file()


def archivos_plan(base):
    return [Path(base) / n for n in ARCHIVOS if (Path(base) / n).is_file()]


def huella(base):
    digest = hashlib.sha256()
    for p in archivos_plan(base):
        digest.update(p.name.encode() + b"\0" + p.read_bytes() + b"\0")
    return digest.hexdigest()


def estado(base):
    """(vigente, motivo)."""
    base = Path(base)
    path = base / "aprobado.json"
    if not path.is_file():
        return False, "falta aprobado.json: entrega el storyboard y el clay, y espera el visto bueno (studio.py aprobar)"
    if es_ia(base):
        from pipeline.ia_video import aprobacion as ia
        return ia.estado(base)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False, "aprobado.json ilegible"
    if not data.get("aprobado") or data.get("huella") != huella(base):
        return False, "la aprobación caducó: el plan o el guion cambiaron después de aprobar; rehaz storyboard y vuelve a aprobar"
    return True, "aprobado el " + data.get("fecha", "?")


def requerir(base, sin_aprobacion=False):
    base = Path(base)
    ok, motivo = estado(base)
    if ok:
        return
    if sin_aprobacion:
        (base / ".gates").mkdir(exist_ok=True)
        (base / ".gates" / "sin_aprobacion.json").write_text(
            json.dumps({"motivo": motivo, "ts": datetime.now(timezone.utc).isoformat()}, ensure_ascii=False), encoding="utf-8")
        return
    raise ValueError(f"Sin aprobación: {motivo}")


def _mas_viejo(base, nombre):
    f = Path(base) / nombre
    return f.is_file() and all(f.stat().st_mtime >= p.stat().st_mtime for p in archivos_plan(base))


def aprobar(base, sin_clay=False, nota=""):
    base = Path(base)
    problemas = []
    if not archivos_plan(base):
        problemas.append("no hay plan (shots.json o plan.json)")
    for name in ("storyboard.pdf", "storyboard.jpg"):
        if not _mas_viejo(base, name):
            problemas.append(f"falta {name} o es anterior al último cambio del plan: corre studio.py storyboard")
    if not sin_clay and not _mas_viejo(base, "clay.mp4"):
        problemas.append("falta clay.mp4 vigente (studio.py clay) o usa --sin-clay si el formato no lo soporta")
    try:
        import qa_variedad
        meta = base / "meta.json"
        formato = json.loads(meta.read_text(encoding="utf-8")).get("formato") if meta.is_file() else None
        res = qa_variedad.evaluar(base, formato, escribir=True)
        if not res["passed"]:
            problemas.append("qa_variedad FALLA: " + "; ".join(res["errors"][:3]))
    except SystemExit:
        pass  # sin plan legible: ya anotado arriba
    if problemas:
        raise ValueError("No se puede aprobar: " + "; ".join(problemas))
    data = {"aprobado": True, "fecha": datetime.now(timezone.utc).isoformat(timespec="seconds"), "huella": huella(base),
            "archivos": [p.name for p in archivos_plan(base)], "sin_clay": bool(sin_clay), "nota": nota}
    (base / "aprobado.json").write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    meta = base / "meta.json"
    vigente = _plan_check_vigente(base)
    if meta.is_file():
        m = json.loads(meta.read_text(encoding="utf-8"))
        m.setdefault("aprobado", {})["storyboard"] = data["fecha"]
        antes = meta.stat()
        meta.write_text(json.dumps(m, indent=2, ensure_ascii=False), encoding="utf-8")
        # Aprobar es contabilidad, no un cambio de contenido: conserva la fecha de meta.json para no caducar los gates (3d-documental).
        os.utime(meta, ns=(antes.st_atime_ns, antes.st_mtime_ns))
    if vigente:   # W56: anotar la aprobación en meta.json no cambia el plan; no caduca el plan_check que ya pasaba
        os.utime(base / ".gates" / "plan_check.json")
    return data


PLAN_INPUTS = ("say.txt", "facts.md", "words.json", "shots.json", "meta.json")


def _plan_check_vigente(base):
    gate = Path(base) / ".gates" / "plan_check.json"
    if not gate.is_file():
        return False
    try:
        if not json.loads(gate.read_text(encoding="utf-8")).get("passed"):
            return False
    except (OSError, ValueError):
        return False
    return all((Path(base) / n).stat().st_mtime <= gate.stat().st_mtime for n in PLAN_INPUTS if (Path(base) / n).exists())
