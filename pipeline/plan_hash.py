"""Huella del contenido de un plano (W56). El sello de render guarda la huella de cada plano; así un plan_check
corrido después del render no invalida nada si el plano no cambió. Los rangos de cuadros se derivan de los
tiempos, por eso no entran en la huella."""
import ast
import hashlib
import json
from pathlib import Path

IGNORAR = ("start_frame", "end_frame")
SKILL = Path(__file__).resolve().parent.parent
# Código que dibuja cada formato (raíces; lo que importan se sigue solo). build_shots.py importa los kits de
# todos los formatos, así que de él no se siguen los `kit_*`: el kit de cada formato se declara aquí.
RAICES = {
    "low-poly": ("blender/kit_lowpoly.py",),
    "roblox": ("blender/kit_roblox.py", "pipeline/roblox_textures.py"),
    "cartoon": ("blender/kit_toon.py",),
    "3d-documental": ("blender/kit_doc.py", "blender/render_w23.py", "pipeline/render_doc.py"),
    "3d-animado": ("blender/kit_3danim.py",),
    "informacional-corte": ("blender/kit_corte.py",),
}
# No dibujan píxeles (registro, estimación, licencias, orquestador): cambiarlos no caduca un render.
SIN_PIXELES = {"registro", "estimate_3danim", "assets", "render", "studio", "plan_hash"}


def shot_hash(shot: dict) -> str:
    limpio = {k: v for k, v in shot.items() if k not in IGNORAR}
    return hashlib.sha256(json.dumps(limpio, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:16]


def escena_hash(short_dir, plano_id) -> str | None:
    """Huella de la escena de un plano en short.json (cámara, set, actores, vehículo…): lo que dibuja Blender y
    shots.json no trae. None si el short no tiene short.json (otros formatos)."""
    f = Path(short_dir) / "short.json"
    if not f.exists():
        return None
    try:
        planos = json.loads(f.read_text(encoding="utf-8")).get("planos", [])
        plano = planos[int(plano_id) - 1]
    except (json.JSONDecodeError, OSError, IndexError, ValueError, AttributeError):
        return None
    limpio = {k: v for k, v in plano.items() if k not in ("a", "b")}
    return hashlib.sha256(json.dumps(limpio, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:16]


def _importados(archivo: Path, root: Path) -> set[Path]:
    """Archivos del skill que `archivo` importa (también los import dentro de funciones)."""
    try:
        arbol = ast.parse(archivo.read_text(encoding="utf-8-sig", errors="replace"))
    except (SyntaxError, ValueError, OSError):
        return set()
    nombres = []
    for nodo in ast.walk(arbol):
        if isinstance(nodo, ast.Import):
            nombres += [a.name for a in nodo.names]
        elif isinstance(nodo, ast.ImportFrom):
            base = nodo.module or ""
            nombres += [base] + [f"{base}.{a.name}" if base else a.name for a in nodo.names]
    hallados = set()
    for nombre in nombres:
        partes = [p for p in nombre.split(".") if p and p != "pipeline"]
        if not partes or partes[-1] in SIN_PIXELES or partes[-1].startswith("qa_"):
            continue
        if archivo.name == "build_shots.py" and partes[0].startswith("kit_"):
            continue
        for carpeta in (root / "blender", root / "pipeline", archivo.parent):
            f = carpeta.joinpath(*partes).with_suffix(".py")
            if f.is_file():
                hallados.add(f)
                break
    return hallados


def archivos_kit(short_dir, root: Path = SKILL) -> list[Path]:
    """Archivos del kit que usa el render de este short, según su formato y lo que importa su escenas.py."""
    short_dir, root = Path(short_dir), Path(root)
    try:
        meta = json.loads((short_dir / "meta.json").read_text(encoding="utf-8"))
        formato = meta.get("formato") or "low-poly"
    except (OSError, ValueError, AttributeError):
        formato = "low-poly"
    raices = ["blender/build_shots.py", *RAICES.get(formato, RAICES["low-poly"])]
    if formato == "roblox" and (short_dir / "roblox_pro").exists():
        raices.append("blender/kit_roblox_pro.py")
    pendientes = [root / r for r in raices]
    if (short_dir / "escenas.py").is_file():   # el archivo del short no entra en la huella; lo que importa del kit sí
        pendientes += sorted(_importados(short_dir / "escenas.py", root))
    vistos = set()
    while pendientes:
        f = pendientes.pop()
        if f in vistos or not f.is_file() or not f.is_relative_to(root):
            continue
        vistos.add(f)
        pendientes += _importados(f, root)
    blend = {"roblox": "scene_roblox_base.blend", "3d-documental": "scene_3d_doc_base.blend",
             "cartoon": None}.get(formato, "scene_lowpoly_base.blend")
    if blend and (root / "blender" / blend).is_file():
        vistos.add(root / "blender" / blend)
    return sorted(vistos, key=lambda f: f.relative_to(root).as_posix())


def kit_hash(short_dir, root: Path = SKILL) -> str | None:
    """Huella del código del kit (y la escena .blend base) con que se renderiza este short. No cubre texturas,
    props ni fuentes de recursos/. Los finales de línea se normalizan (misma huella en Windows y en la caja)."""
    root = Path(root)
    archivos = archivos_kit(short_dir, root)
    if not archivos:
        return None
    h = hashlib.sha256()
    for f in archivos:
        datos = f.read_bytes()
        if f.suffix == ".py":
            datos = datos.replace(b"\r\n", b"\n")
        h.update(f.relative_to(root).as_posix().encode() + b"\0" + datos + b"\0")
    return h.hexdigest()[:16]
