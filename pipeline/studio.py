#!/usr/bin/env python3
"""studio.py — Orquestador CLI para canal-faceless.

Punto de entrada: descubre pipeline/cmds/*.py y pipeline/formatos/*.json.
Cada short vive en shorts/<slug>/ relativo al CWD.

Uso:
    python3 pipeline/studio.py new tiburones low-poly
    python3 pipeline/studio.py voz tiburones
    python3 pipeline/studio.py render tiburones
    python3 pipeline/studio.py status tiburones
"""
import argparse
import contextlib
import json
import os
import platform
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
if os.name == "nt":  # colores ANSI de los gates en la consola clásica de Windows (la heredan los scripts hijos)
    try:
        import ctypes
        _k32 = ctypes.windll.kernel32
        _h = _k32.GetStdHandle(-11)
        _mode = ctypes.c_uint32()
        if _k32.GetConsoleMode(_h, ctypes.byref(_mode)):
            _k32.SetConsoleMode(_h, _mode.value | 0x0004)   # ENABLE_VIRTUAL_TERMINAL_PROCESSING
    except Exception:
        pass

PIPELINE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(PIPELINE_DIR))
CONFIG_PATH = PIPELINE_DIR / "config.json"
SKILL_ROOT = PIPELINE_DIR.parent
FORMATOS_DIR = SKILL_ROOT / "formatos"
BLENDER_DIR = SKILL_ROOT / "blender"
RECURSOS_DIR = SKILL_ROOT / "recursos"
sys.path.insert(0, str(SKILL_ROOT))
from despierto import despierto
from registro import (load_formats, format_ids, get_format, project_format, render_config,
                      new_meta, validate_meta, gate_specs, gate_inputs, gate_command, load_commands)

FORMATS = format_ids()
IA_FORMATS = tuple(name for name, profile in load_formats().items()
                   if profile.get("adapter") == "pipeline.ia_video.cli:dispatch")

STEPS_ORDER = get_format()["steps"]

STEP_FILES = {
    "new":       lambda d: (d / "meta.json").exists(),
    "guion":     lambda d: (d / "say.txt").exists(),
    "lint":      lambda d: (d / ".lint_pass").exists(),
    "voz":       lambda d: (d / "voz.wav").exists(),
    "cortar":    lambda d: (d / "words.json").exists(),
    "planos":    lambda d: (d / "shots.json").exists() or (d / "plan.json").exists(),
    "stills":    lambda d: (d / "stills").is_dir() and any((d / "stills").glob("*.png")),
    "revisar":   lambda d: gate_passed(d, "critic"),
    "render":    lambda d: (d / "frames").is_dir() and any((d / "frames").glob("*.png")),
    "audio":     lambda d: (d / "mix.wav").exists(),
    "armar":     lambda d: final_video(d).exists(),
    "miniatura": lambda d: (d / "thumbnail.png").exists(),
    "qa":        lambda d: (d / ".qa_pass").exists(),
    "final":     lambda d: gate_passed(d, "finish"),
    "publicar":  lambda d: (d / "upload_manifest.json").exists(),
}

PREREQS = get_format()["prereqs"]


# plan_check caduca si cambia cualquiera de los archivos que revisa.
PLAN_INPUTS = ("say.txt", "facts.md", "words.json", "shots.json", "meta.json")
# Sello del render: frames/render.json dice cuándo y cómo se renderizó cada plano.
RENDER_STAMP = "render.json"


def final_video(d: Path) -> Path:
    """Nombre único del video final: shorts/<slug>/<slug>_final.mp4."""
    return d / f"{d.name}_final.mp4"


def gate_passed(d: Path, gate: str) -> bool:
    p = d / ".gates" / f"{gate}.json"
    if not p.exists():
        return False
    # plan_check caduca si el guion, las palabras o los planos cambiaron después.
    inputs = tuple(gate_inputs(d, gate)) or (PLAN_INPUTS if gate == "plan_check" else ())
    if (d / "meta.json").exists():
        meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
        if meta.get("formato") == "3d-documental":
            inputs += ("plan.json", "meta.json", "datos.csv", "datos.json", meta.get("datos", "datos.csv"), "escenas.py")
    if any(path.stat().st_mtime > p.stat().st_mtime
           for pattern in inputs for path in d.glob(pattern) if path.is_file()):
        return False
    # Un gate de stills caduca si algún still es más nuevo que el gate (se re-renderizó).
    if gate in ("stills_check", "critic"):
        stills = list((d / "stills").glob("*.png")) if (d / "stills").is_dir() else []
        if stills and max(x.stat().st_mtime for x in stills) > p.stat().st_mtime:
            return False
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return False
    # El critic solo cuenta si lo hizo el revisor independiente (critic --auto), no notas propias.
    if gate == "critic" and data.get("modo") != "auto":
        return False
    if gate == "critic":
        import critic
        return critic.comprobar_gate(d, data)[0]
    return bool(data.get("passed"))


def load_config() -> dict:
    """Opciones globales y locales; defaults de formato desde el registro."""
    from registro import load_config as registry_config
    return registry_config(CONFIG_PATH)


def shorts_dir() -> Path:
    return Path.cwd() / "shorts"


def slug_dir(slug: str) -> Path:
    return shorts_dir() / slug


def step_done(directory: Path, step: str) -> bool:
    """Un paso nuevo declara sus archivos de salida en el JSON del formato."""
    outputs = project_format(directory).get("step_files", {})
    if step in outputs:
        return all(any(path.is_file() for path in directory.glob(pattern)) for pattern in outputs[step])
    checker = STEP_FILES.get(step)
    return bool(checker(directory)) if checker else gate_passed(directory, step)


def check_prereqs(slug: str, step: str):
    d = slug_dir(slug)
    missing = []
    for req in project_format(d).get("prereqs", {}).get(step, []):
        if not step_done(d, req):
            missing.append(req)
    if missing:
        sys.exit(f"Requisitos faltantes para '{step}': {', '.join(missing)}. Corre esos pasos primero.")


def run_script(script_name: str, args: list[str], cwd: Path | None = None) -> int:
    script = PIPELINE_DIR / script_name
    if not script.exists():
        sys.exit(f"Script no encontrado: {script}")
    cmd = [sys.executable, "-EXutf8", str(script)] + args
    sys.stdout.flush()  # que los mensajes salgan en orden con los del script hijo
    result = subprocess.run(cmd, cwd=cwd)
    return result.returncode


def write_render_stamp(d: Path, shots_arg: str, forzado: bool):
    """Anota en frames/render.json la hora de render de cada plano y si fue con --force.
    finish_gate exige que todos los planos estén sellados, sin --force y después del último
    stills_check y critic: así no se entrega un video con frames de un plano ya rediseñado."""
    shots = json.loads((d / "shots.json").read_text(encoding="utf-8"))
    ids = [int(s.get("id", i + 1)) for i, s in enumerate(shots)]
    if shots_arg != "all":
        wanted = {int(x) for x in shots_arg.split(",") if x.strip()}
        ids = [i for i in ids if i in wanted]
    path = d / "frames" / RENDER_STAMP
    data = {"shots": {}}
    if shots_arg != "all" and path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pass
    now = time.time()
    ts = datetime.now(timezone.utc).isoformat()
    import plan_hash
    kit = plan_hash.kit_hash(d)   # W70: huella del código del kit con que se renderizó
    for i in ids:
        entrada = {"ts": ts, "epoch": now, "forzado": forzado}
        if kit:
            entrada["kit"] = kit
        plano = next((s for k, s in enumerate(shots, 1) if int(s.get("id", k)) == i), None)
        if plano is not None:
            entrada["plano"] = plan_hash.shot_hash(plano)   # W56: huella del contenido del plano al renderizar
            esc = plan_hash.escena_hash(d, i)
            if esc:
                entrada["escena"] = esc   # W60: huella de la escena (short.json) al renderizar
        data.setdefault("shots", {})[str(i)] = entrada
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def mark_time(slug: str, stage: str):
    d = slug_dir(slug)
    times_path = d / ".times.json"
    if times_path.exists():
        times = json.loads(times_path.read_text(encoding="utf-8"))
    else:
        times = []
    times.append({
        "stage": stage,
        "ts": datetime.now(timezone.utc).isoformat(),
        "epoch": time.time(),
    })
    times_path.write_text(json.dumps(times, indent=2), encoding="utf-8")




def render_options(args, meta):
    if meta.get("formato") != "3d-animado":
        return ["--motor", args.motor] if getattr(args, "motor", None) else []
    profile = meta.get("render", {})
    preview = getattr(args, "preview", False)
    options = ["--motor", getattr(args, "motor", None) or profile.get("motor", "cycles"),
               "--resolucion", str(getattr(args, "resolucion", None) or profile.get("resolucion", 1080)),
               "--muestras", str(getattr(args, "muestras", None) or profile.get("muestras", 96)),
               "--dispositivo", "auto" if preview else profile.get("dispositivo", "optix")]
    return options + (["--preview"] if preview else [])


def exigir_aprobacion(d, args):
    """Puerta W05: render y armar se niegan sin aprobado.json vigente (preview de 3d-animado exento)."""
    if getattr(args, "preview", False):
        return
    import aprobacion
    import aprobaciones
    try:
        if not getattr(args, "sin_aprobacion", False):
            aprobaciones.requerir(d)   # W08a: etapas del flujo guiado (solo proyectos con «estado» en meta.json)
        aprobacion.requerir(d, getattr(args, "sin_aprobacion", False))
    except ValueError as exc:
        sys.exit(f"FALLA: {exc}")


def validate_render_request(args, meta):
    if getattr(args, "preview", False) and meta.get("formato") != "3d-animado":
        sys.exit("--preview solo está disponible para 3d-animado")
    if meta.get("formato") == "3d-animado":
        if (getattr(args, "motor", None) or meta.get("render", {}).get("motor", "cycles")) != "cycles":
            sys.exit("3d-animado requiere --motor cycles")
        if platform.system() == "Darwin" and not getattr(args, "preview", False):
            sys.exit("En Mac usa --preview. Mide y renderiza el final en NVIDIA/OptiX")


# Compatibilidad: los consumidores previos siguen pudiendo llamar studio.cmd_*.
# Cada comando recibe el módulo como contexto: los parches de utilidades siguen funcionando.
def _bind_commands(modules):
    from functools import partial
    context = sys.modules[__name__]
    for module in modules:
        name = getattr(module, "LEGACY_HANDLER", None)
        if name:
            globals()[name] = partial(module.run, studio=context)


_bind_commands(load_commands())


def build_parser(command_dirs=None):
    parser = argparse.ArgumentParser(
        prog="studio.py", description="Orquestador del canal faceless — un CLI para todo el pipeline.")
    sub = parser.add_subparsers(dest="command", help="Comando")
    modules = load_commands(command_dirs)
    _bind_commands(modules)
    for module in modules:
        module.register(sub, sys.modules[__name__])
    return parser


def main(argv=None):
    import importlib
    try:
        parser = build_parser()
        args = parser.parse_args(argv)
        if not args.command:
            parser.print_help()
            raise SystemExit(1)
        if hasattr(args, "slug") and args.command != "new":
            directory = slug_dir(args.slug)
            if (directory / "meta.json").is_file():
                profile = project_format(directory)
                if profile.get("adapter"):
                    module, function = profile["adapter"].split(":", 1)
                    adaptador = getattr(importlib.import_module(module), function)
                    # render largos fuera de render.py (cartoon pro…): que el equipo no se duerma
                    largo = args.command in ("render", "stills", "clay") or (
                        profile["id"] == "resulta-que" and args.command in ("armar", "audio"))  # también renderizan
                    with despierto() if largo else contextlib.nullcontext():
                        if adaptador(sys.modules[__name__], args):
                            return
        return args.handler(args)
    except (ValueError, OSError) as exc:
        raise SystemExit(f"FALLA: {exc}") from None


if __name__ == "__main__":
    main()
