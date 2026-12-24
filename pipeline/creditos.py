"""Créditos CC BY de un short, juntados de los registros de licencias que dejan las descargas y el plan de sonido."""
import json
import re
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
SIN_REGISTRO = ("Créditos: este short no tiene registro de licencias. Si usaste efectos, modelos, fotos o música CC BY, "
                "añade autor, fuente y licencia a la descripción (recursos/LICENCIAS.md).")


def _json(path, defecto):
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return defecto


def _efectos(d):
    from sfx_plan import creditos_ccby
    hits = _json(d / "sfx_hits.json", [])
    try:
        texto = creditos_ccby([h for h in hits if isinstance(h, dict) and "file" in h])
    except OSError:
        texto = ""
    if not texto and (d / "sfx_creditos.txt").is_file():
        texto = (d / "sfx_creditos.txt").read_text(encoding="utf-8-sig")
    out = []
    for bloque in re.split(r"\n(?=\S)", texto):
        campos = dict(re.findall(r"^\s*(Título|Autor|Origen|Licencia):\s*(.+?)\s*$", bloque, re.M))
        if campos:
            out.append("Efecto: {Título}, de {Autor} ({Origen}), {Licencia}".format_map(
                {"Título": "", "Autor": "", "Origen": "", "Licencia": "CC BY 4.0", **campos}))
    return out


def _modelos(d):
    out = []
    for f in sorted(d.glob("assets/**/licencia.json")):
        x = _json(f, {})
        if str(x.get("licencia", "")).upper().startswith("CC-BY"):
            out.append(f"«{x.get('nombre', f.parent.name)}» de {x.get('autor', '?')} ({x.get('url', '')}), "
                       f"licencia {x['licencia']}")
    for f in sorted(d.glob("assets/**/CREDITOS.txt")):
        out += [linea.strip() for linea in f.read_text(encoding="utf-8-sig").splitlines() if linea.strip()]
    return out


def _catalogo(d):
    """Modelos del catálogo (recursos/assets-3d) con licencia CC BY que nombra el plan o el código del short."""
    data = _json(SKILL / "recursos" / "assets-3d" / "catalogo.json", {})
    textos = "".join(p.read_text(encoding="utf-8-sig", errors="replace")
                     for p in (d / n for n in ("escenas.py", "plan.json", "shots.json")) if p.is_file())
    fichas = {}
    for f in sorted((SKILL / "recursos" / "licencias.d").glob("*.json")):
        fichas.update(_json(f, {}).get("assets", {}))

    def linea(a):
        x = fichas.get(a["id"], {})
        if x.get("atribucion"):
            return f"{x['atribucion']} ({a['url']}), licencia {a['licencia']}"
        return f"{a['nombre']}, de {x.get('autor', a.get('fuente', '?'))} ({a['url']}), licencia {a['licencia']}"

    return [linea(a) for a in data.get("assets", [])
            if "BY" in a.get("licencia", "").split("-") and re.search(rf"(?<![\w-]){re.escape(a['id'])}(?![\w-])", textos)]


def creditos_del_short(short):
    """(líneas CC BY, hay_registro). Sin registro de ningún tipo, quien publica debe revisarlo a mano."""
    d = Path(short)
    lineas = list(dict.fromkeys(_efectos(d) + _modelos(d) + _catalogo(d)))
    registro = bool(lineas) or any((d / n).is_file() for n in ("sfx_hits.json", "sfx_creditos.txt", "elecciones.txt")) \
        or any(d.glob("assets/**/licencia.json"))
    return lineas, registro
