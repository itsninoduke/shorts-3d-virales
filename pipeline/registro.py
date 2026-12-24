"""Registro local de formatos, comandos y gates. Solo usa la biblioteca estándar.

Las rutas del skill se resuelven desde este archivo; el proyecto vive en el CWD.
FABRICA_FORMATOS_DIR y FABRICA_COMANDOS_DIR admiten carpetas adicionales separadas
por os.pathsep. Los identificadores duplicados fallan; nunca se pisan en silencio.
"""
from copy import deepcopy
import importlib.util
import json
import math
import os
from pathlib import Path
import re
import sys

PIPELINE_DIR = Path(__file__).resolve().parent
SKILL_ROOT = PIPELINE_DIR.parent
FORMATOS_DIR = PIPELINE_DIR / "formatos"
COMANDOS_DIR = PIPELINE_DIR / "cmds"
ID = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*\Z")


def merge(base, override):
    """Mezcla objetos; listas, objetos vacíos y escalares reemplazan. No muta entradas."""
    result = deepcopy(base)
    for key, value in override.items():
        result[key] = merge(result[key], value) if isinstance(value, dict) and value and isinstance(result.get(key), dict) else deepcopy(value)
    return result


def _directories(default, env, extra):
    paths = [default, *[Path(p) for p in os.environ.get(env, "").split(os.pathsep) if p], *(extra or ())]
    return list(dict.fromkeys(Path(p).resolve() for p in paths))


def _validate(profile, path):
    required = ("id", "schema_version", "fps", "resolution", "engine", "lint", "plan", "qa", "subs", "steps", "gates", "variety")
    missing = [key for key in required if key not in profile]
    if missing:
        raise ValueError(f"{path}: faltan campos de formato: {', '.join(missing)}")
    if profile["schema_version"] != 1:
        raise ValueError(f"{path}: schema_version de formato no soportado")
    fps = profile["fps"]
    if isinstance(fps, bool) or not isinstance(fps, (int, float)) or not math.isfinite(fps) or fps <= 0:
        raise ValueError(f"{path}: fps debe ser positivo y finito")
    res = profile["resolution"]
    if not isinstance(res, list) or len(res) != 2 or any(type(v) is not int or v <= 0 for v in res):
        raise ValueError(f"{path}: resolution debe contener dos enteros positivos")
    if not isinstance(profile["engine"], str) or not profile["engine"]:
        raise ValueError(f"{path}: engine debe ser una cadena no vacía")
    for key in ("lint", "plan", "qa", "subs", "gates", "variety"):
        if not isinstance(profile[key], dict):
            raise ValueError(f"{path}: {key} debe ser un objeto")
    if not isinstance(profile["steps"], list) or any(not isinstance(v, str) for v in profile["steps"]):
        raise ValueError(f"{path}: steps debe ser una lista de comandos")
    for stage, gates in profile["gates"].items():
        if not isinstance(gates, list):
            raise ValueError(f"{path}: gates.{stage} debe ser una lista")
        names = set()
        for gate in gates:
            if not isinstance(gate, dict) or not isinstance(gate.get("id"), str) or not ID.fullmatch(gate["id"].replace("_", "-")):
                raise ValueError(f"{path}: gate sin id válido")
            if gate["id"] in names:
                raise ValueError(f"{path}: gate duplicado: {gate['id']}")
            names.add(gate["id"])


def load_formats(directories=None):
    """Descubre JSON y resuelve extends. Cada llamada refleja archivos nuevos."""
    raw, paths, resolved = {}, {}, {}
    for directory in _directories(FORMATOS_DIR, "FABRICA_FORMATOS_DIR", directories):
        if not directory.is_dir():
            raise ValueError(f"Carpeta de formatos inexistente: {directory}")
        for path in sorted(directory.glob("*.json")):
            if path.name.endswith(".schema.json"):
                continue
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                raise ValueError(f"Formato inválido: {path}: {exc}") from exc
            if not isinstance(data, dict) or not isinstance(data.get("id"), str) or not ID.fullmatch(data["id"]) or path.stem != data["id"]:
                raise ValueError(f"{path}: id debe coincidir con el nombre del JSON")
            if "extends" in data and (not isinstance(data["extends"], str) or not ID.fullmatch(data["extends"])):
                raise ValueError(f"{path}: extends debe ser un id de formato")
            name = data["id"]
            if name in raw:
                raise ValueError(f"Formato duplicado: {name} ({paths[name]}, {path})")
            raw[name], paths[name] = data, path

    def resolve(name, stack=()):
        if name in stack:
            raise ValueError(f"Herencia circular de formatos: {' -> '.join((*stack, name))}")
        if name not in raw:
            raise ValueError(f"Formato base desconocido: {name}")
        if name not in resolved:
            data = raw[name]
            parent = data.get("extends")
            result = merge(resolve(parent, (*stack, name)), data) if parent else deepcopy(data)
            _validate(result, paths[name])
            resolved[name] = result
        return resolved[name]

    for name in raw:
        resolve(name)
    return {name: resolved[name] for name in raw}


def format_ids(directories=None):
    return list(load_formats(directories))


def get_format(name=None, *, estilo=None, perfil=None, directories=None):
    name = "low-poly" if name in (None, "actual") else name
    formats = load_formats(directories)
    if name not in formats:
        raise ValueError(f"Formato desconocido: {name}. Opciones: {', '.join(formats)}")
    profile = formats[name]
    if estilo and estilo in profile.get("styles", {}):
        profile = merge(profile, profile["styles"][estilo])
    # perfil = variante de duración dentro del formato (p. ej. `largo`); se aplica sobre el estilo
    if perfil and perfil != "corto":   # «corto» = el perfil base (así lo llama lint_es); no es una variante
        if perfil not in profile.get("perfiles", {}):
            raise ValueError(f"Perfil desconocido para {profile['id']}: {perfil}. "
                             f"Opciones: {', '.join(profile.get('perfiles', {})) or 'ninguno'}")
        profile = merge(profile, profile["perfiles"][perfil])
    return profile


def loudness(profile, default_target=-10.4, default_tol=0.5):
    """Diana de loudness del formato (+ estilo + perfil): UN solo número para mezcla y gates.
    Orden: `audio.target_lufs` del JSON del formato; si no existe, `qa.lufs.target`; si tampoco,
    `default_target` (config.json). La tolerancia sale de `qa.lufs.tol`. mix_audio, qa_short,
    finish_gate y qa_audio leen esta función, así que no pueden discrepar."""
    audio = profile.get("audio") or {}
    qa_lufs = (profile.get("qa") or {}).get("lufs") or {}
    target = audio.get("target_lufs", qa_lufs.get("target", default_target))
    return {"target": float(target), "tol": float(qa_lufs.get("tol", default_tol))}


def project_meta(directory):
    path = Path(directory) / "meta.json"
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path}: meta debe ser un objeto")
    return data


def project_format(directory, *, formato=None, estilo=None, perfil=None):
    meta = project_meta(directory)
    profile = get_format(formato or meta.get("formato"), estilo=estilo or meta.get("estilo"),
                         perfil=perfil or meta.get("perfil"))
    # Modo premium (meta.json «premium»: true): capa opcional sobre el estilo; el resto del short no cambia.
    if meta.get("premium") and "premium" in profile.get("styles", {}):
        profile = merge(profile, profile["styles"]["premium"])
    return profile


def render_config(name=None, config=None, *, estilo=None):
    """Compatibilidad de config['formats']; el JSON es la fuente de defaults."""
    profile = get_format(name)
    profile = merge(profile, (config or {}).get("formats", {}).get(profile["id"], {}))
    if estilo and estilo in profile.get("styles", {}):
        profile = merge(profile, profile["styles"][estilo])
    return profile


def format_settings(name=None, config=None, *, estilo=None, directories=None):
    """Perfil que leen render, subtítulos, ensamblado y finalizadores.

    El JSON del registro es la fuente. `config` debe venir de `load_config()`: ahí
    config['formats'] ya es el registro más los overrides explícitos de
    config.local.json, y el espejo legado de config.json no lo pisa (format_registry).
    Si el id no está en el registro pero sí en config['formats'], ese perfil legado
    sirve de respaldo. fps, resolución y motor nunca llevan valor por defecto: si
    faltan, falla con un mensaje claro.
    """
    name = "low-poly" if name in (None, "actual") else name
    legacy = deepcopy((config or {}).get("formats", {}).get(name, {}))
    ids = load_formats(directories)
    if name in ids:
        profile = merge(get_format(name, directories=directories), legacy)
    elif legacy:
        profile = merge({"id": name, "styles": {}}, legacy)
    else:
        raise ValueError(f"Formato desconocido: {name}. Opciones: {', '.join(ids)}")
    if estilo and estilo in profile.get("styles", {}):
        profile = merge(profile, profile["styles"][estilo])
    missing = [key for key in ("fps", "resolution", "engine") if key not in profile]
    if missing:
        raise ValueError(f"Formato {name}: faltan {', '.join(missing)} en su JSON")
    return profile


def fps_of(name=None, config=None, *, estilo=None):
    return format_settings(name, config, estilo=estilo)["fps"]


def load_config(path=None, *, local=True):
    """Defaults del registro, opciones globales y overrides locales explícitos.

    config.json conserva un espejo de formats para scripts legados. Cuando declara
    format_registry, ese espejo no sustituye los JSON del registro.
    """
    path = Path(path) if path else PIPELINE_DIR / "config.json"
    config = json.loads(path.read_text(encoding="utf-8-sig"))
    legacy = {} if config.get("format_registry") else config.get("formats", {})
    config["formats"] = merge(load_formats(), legacy)
    private = path.with_name("config.local.json")
    if local and private.is_file():
        config = merge(config, json.loads(private.read_text(encoding="utf-8-sig")))
    return config


def new_meta(meta):
    result = deepcopy(meta)
    result["$schema"] = "canal-faceless/pipeline/formatos/meta.schema.json"  # ruta relativa a la skill, sin rutas de tu máquina
    result["schema_version"] = 1
    result.setdefault("aprobado", {})
    validate_meta(result)
    return result


def validate_meta(meta):
    """Los proyectos previos (sin versión) siguen siendo legibles."""
    if not isinstance(meta, dict):
        raise ValueError("meta.json debe ser un objeto")
    if "schema_version" in meta:
        if meta["schema_version"] != 1:
            raise ValueError("schema_version de meta no soportado")
        for key in ("slug", "formato", "$schema"):
            if not isinstance(meta.get(key), str) or not meta[key]:
                raise ValueError(f"meta.json: falta {key}")
        if not isinstance(meta.get("aprobado"), dict):
            raise ValueError("meta.json: aprobado debe ser un objeto")
    return meta


def gate_specs(profile, stage):
    return deepcopy(profile["gates"].get(stage, []))


def gate_inputs(directory, gate):
    profile = project_format(directory)
    inputs = []
    for gates in profile["gates"].values():
        for spec in gates:
            if spec["id"] == gate and "inputs" in spec:
                inputs.extend(spec["inputs"])
    return list(dict.fromkeys(inputs))


def gate_command(spec, directory, video=None):
    """Argumentos sin shell. Los scripts de gates viven dentro de pipeline/."""
    script = (PIPELINE_DIR / spec["script"]).resolve()
    if not script.is_relative_to(PIPELINE_DIR) or not script.is_file():
        raise ValueError(f"Script de gate inexistente o fuera de pipeline: {spec['script']}")
    directory = Path(directory).resolve()
    values = {"short": str(directory), "video": str(video or directory / f"{directory.name}_final.mp4"),
              "formato": project_format(directory)["id"], "skill": str(SKILL_ROOT),
              "perfil": project_meta(directory).get("perfil") or ""}
    args = [str(arg).format_map(values) for arg in spec.get("args", [])]
    for filename, flags in spec.get("optional_files", {}).items():
        if (directory / filename).exists():
            args.extend(str(arg).format_map(values) for arg in flags)
    return [sys.executable, "-EXutf8", str(script), *args]


def load_commands(directories=None):
    """Cada módulo público exporta register(subparsers, studio)."""
    modules, seen = [], set()
    for directory in _directories(COMANDOS_DIR, "FABRICA_COMANDOS_DIR", directories):
        if not directory.is_dir():
            raise ValueError(f"Carpeta de comandos inexistente: {directory}")
        for path in sorted(directory.glob("*.py")):
            if path.name.startswith("_"):
                continue
            if path.stem in seen:
                raise ValueError(f"Módulo de comando duplicado: {path.stem}")
            seen.add(path.stem)
            spec = importlib.util.spec_from_file_location(f"_fabrica_cmd_{path.stem}", path)
            module = importlib.util.module_from_spec(spec)
            sys.modules[spec.name] = module
            try:
                spec.loader.exec_module(module)
            except Exception:
                sys.modules.pop(spec.name, None)
                raise
            if not callable(getattr(module, "register", None)):
                raise ValueError(f"{path}: falta register(subparsers, studio)")
            modules.append(module)
    return modules
