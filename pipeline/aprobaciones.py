"""Aprobaciones por etapa y temas con botones (W08a).

El flujo guiado avanza `ideas -> guion -> plan -> voz -> personaje` y deja el estado y las aprobaciones en
meta.json (`estado`, `aprobado{etapa: fecha}`, `tema`). Aquí viven: el estado, las fichas que se enseñan al alumno
(guion y plan, con sus opciones), la búsqueda de temas que no se repiten y la puerta de render.
La puerta solo aplica a proyectos nacidos del flujo (meta.json con `estado`): los demás no cambian.
"""
import json
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

ETAPAS = ("ideas", "guion", "plan", "voz", "personaje")
# Etapas que bloquean el render. «personaje» solo cuenta si el short declara personajes en meta.
OBLIGATORIAS = ("guion", "plan", "voz")
BANCO = Path(__file__).resolve().parents[1] / "recursos" / "ideas_banco.json"
VACIAS = {"de", "la", "el", "los", "las", "un", "una", "que", "y", "en", "a", "por", "con", "del", "se", "tu", "su",
          "al", "lo", "es", "para", "cuando", "como", "cómo", "qué", "pasa", "si"}


def _norm(text):
    text = unicodedata.normalize("NFD", str(text).lower())
    return re.sub(r"[^a-z0-9 ]+", " ", "".join(c for c in text if unicodedata.category(c) != "Mn"))


def palabras(text):
    return {w[:5] for w in _norm(text).split() if w not in VACIAS and len(w) > 2}   # raíz de 5 letras: bostezo ~ bostezas


def repetido(tema, usados, umbral=0.5):
    """True si el tema comparte más de `umbral` de sus palabras con alguno de los ya usados."""
    a = palabras(tema)
    if not a:
        return False
    for u in usados:
        b = palabras(u)
        if b and len(a & b) / min(len(a), len(b)) >= umbral:
            return True
    return False


def temas_usados(shorts_dir):
    """Temas de los shorts existentes: tema, título y slug de cada shorts/*/meta.json."""
    usados = []
    root = Path(shorts_dir)
    for meta in sorted(root.glob("*/meta.json")) if root.is_dir() else []:
        try:
            data = json.loads(meta.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for key in ("tema", "titulo"):
            if data.get(key):
                usados.append(data[key])
        usados.append(meta.parent.name.replace("-", " "))
    return usados


def proponer(formato, shorts_dir, n=4, banco=None):
    """n temas del banco del formato que no repiten ninguno de los ya usados (ni entre sí)."""
    data = json.loads(Path(banco or BANCO).read_text(encoding="utf-8"))
    usados = temas_usados(shorts_dir)
    out = []
    for tema in data.get(formato, []):
        if not repetido(tema, usados + out):
            out.append(tema)
        if len(out) == n:
            break
    return out


def _meta_path(base):
    return Path(base) / "meta.json"


def leer_meta(base):
    return json.loads(_meta_path(base).read_text(encoding="utf-8"))


def guardar_meta(base, meta):
    _meta_path(base).write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")


def fijar_tema(base, tema, etapa="ideas"):
    meta = leer_meta(base)
    meta["tema"] = tema
    meta["estado"] = etapa
    meta.setdefault("aprobado", {})
    guardar_meta(base, meta)
    return meta


def estado(base):
    return leer_meta(base).get("estado")


def aprobar_etapa(base, etapa, nota=""):
    if etapa not in ETAPAS:
        raise ValueError(f"Etapa desconocida: {etapa}. Opciones: {', '.join(ETAPAS)}")
    meta = leer_meta(base)
    previas = [e for e in ETAPAS[:ETAPAS.index(etapa)] if e in OBLIGATORIAS and e not in meta.get("aprobado", {})]
    if previas:
        raise ValueError(f"Antes de aprobar «{etapa}» falta aprobar: {', '.join(previas)}")
    meta.setdefault("aprobado", {})[etapa] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if nota:
        meta.setdefault("notas_aprobacion", {})[etapa] = nota
    siguiente = ETAPAS.index(etapa) + 1
    meta["estado"] = ETAPAS[siguiente] if siguiente < len(ETAPAS) else etapa
    guardar_meta(base, meta)
    return meta


def pendientes(base):
    """Etapas obligatorias sin aprobar; [] si el proyecto no usa el flujo guiado."""
    meta = leer_meta(base)
    if "estado" not in meta:
        return []
    hechas = meta.get("aprobado", {})
    return [e for e in OBLIGATORIAS if e not in hechas]


def requerir(base):
    falta = pendientes(base)
    if falta:
        raise ValueError("Faltan aprobaciones de etapa: " + ", ".join(falta) +
                         ". Enseña la ficha (studio.py ficha <slug> <etapa>) y registra el visto bueno con studio.py visto")


def ficha_guion(base):
    base = Path(base)
    say = base / "say.txt"
    lineas = [ln for ln in say.read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.startswith("#")] if say.exists() else []
    texto = " ".join(lineas)
    n = len(texto.split())
    meta = leer_meta(base)
    return {"etapa": "guion", "tema": meta.get("tema", ""), "palabras": n, "segundos": round(n / 2.77, 1) if n else 0,
            "frases": len(lineas), "texto": texto,
            "opciones": ["Aprobar guion", "Hacerlo más corto", "Cambiar el gancho", "Cambiar de tema"]}


def ficha_plan(base):
    base = Path(base)
    for name in ("shots.json", "plan.json", "planos.json"):
        f = base / name
        if f.exists():
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
            except ValueError:
                continue
            planos = data if isinstance(data, list) else data.get("planos") or data.get("shots") or []
            lugares = {str(p.get("lugar")) for p in planos if isinstance(p, dict) and p.get("lugar")}
            return {"etapa": "plan", "archivo": name, "planos": len(planos), "lugares": len(lugares),
                    "opciones": ["Aprobar plan", "Más variedad de lugares", "Planos más cortos", "Rehacer el plan"]}
    return {"etapa": "plan", "archivo": None, "planos": 0, "lugares": 0,
            "opciones": ["Crear el plan primero"]}


def ficha(base, etapa):
    if etapa == "guion":
        return ficha_guion(base)
    if etapa == "plan":
        return ficha_plan(base)
    meta = leer_meta(base)
    return {"etapa": etapa, "tema": meta.get("tema", ""), "opciones": [f"Aprobar {etapa}", "Rehacerlo"]}


def texto_ficha(f):
    out = [f"=== Ficha de {f['etapa']} ==="]
    for k, v in f.items():
        if k not in ("etapa", "opciones", "texto"):
            out.append(f"  {k}: {v}")
    if f.get("texto"):
        out.append("  guion: " + f["texto"][:400] + ("…" if len(f["texto"]) > 400 else ""))
    out.append("  Opciones: " + " · ".join(f"[{i}] {o}" for i, o in enumerate(f["opciones"], 1)))
    return "\n".join(out)


def tema_para_new(formato, valor, shorts_dir, cwd):
    """`--tema auto` toma el elegido de ideas.json (o la primera propuesta nueva); otro valor es el tema literal."""
    if valor != "auto":
        return valor.strip()
    f = Path(cwd) / "ideas.json"
    if f.exists():
        data = json.loads(f.read_text(encoding="utf-8"))
        if data.get("elegido"):
            return data["elegido"]
    propuestas = proponer(formato, shorts_dir, 1)
    if not propuestas:
        raise ValueError("No hay temas nuevos en el banco: usa --tema \"tu tema\"")
    return propuestas[0]
