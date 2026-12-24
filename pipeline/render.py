#!/usr/bin/env python3
"""render.py — Cross-platform Blender render wrapper (Mac + Windows).
Replaces render_mac.sh. Works on macOS (caffeinate) and Windows (native).

Uso:
  Por planos (lo que usa studio.py):
    python3 render.py <blend_base> <output_dir> --short shorts/<slug> --mode stills|frames [--shots 1,3]
    -> arma cada plano con blender/build_shots.py + shorts/<slug>/escenas.py, un Blender por plano.
  Escena entera (legado):
    python3 render.py <blend_file> <output_dir> [--format low-poly]
"""
import argparse, json, os, platform, plistlib, re, shutil, subprocess, sys, tempfile, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import registro
from despierto import despierto
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

SCRIPT_DIR = Path(__file__).resolve().parent
CONFIG_PATH = SCRIPT_DIR / "config.json"
IS_WIN = platform.system() == "Windows"
APPS_MAC = Path("/Applications")


def version_carpeta(ruta) -> tuple:
    """«Blender 5.10» va después de «Blender 5.2»: compara los números, no el texto."""
    return tuple(int(x) for x in re.findall(r"\d+", Path(ruta).name))


def version_blender(exe) -> tuple:
    """Versión sin abrir Blender: en Mac, la del Info.plist del .app o la de su nombre; fuera, la de la carpeta."""
    exe = Path(exe)
    if exe.parent.name != "MacOS":
        return version_carpeta(exe.parent)
    try:
        with open(exe.parent.parent / "Info.plist", "rb") as f:
            v = tuple(int(x) for x in re.findall(r"\d+", str(plistlib.load(f)["CFBundleShortVersionString"])))
        if v:
            return v
    except Exception:                      # sin Info.plist, roto o sin la clave: queda el nombre del .app
        pass
    return version_carpeta(exe.parent.parent.parent)


def es_vieja(exe) -> bool:
    """Blender con versión conocida y menor que 5.2."""
    v = version_blender(exe)
    return bool(v) and v < (5, 2)


def blender_candidates() -> list:
    """Dónde se busca Blender si no está en el PATH. La misma lista usa setup/check.py."""
    if IS_WIN:
        bases = [
            Path(os.environ.get("PROGRAMFILES", "C:\\Program Files")) / "Blender Foundation",
            Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Blender Foundation",
            Path(os.environ.get("LOCALAPPDATA", "")) / "Blender Foundation",
        ]
        # por versión entre todas las carpetas (no carpeta a carpeta); después Steam, y al final las menores de 5.2
        dirs = sorted((d for base in bases if base.exists() for d in base.iterdir()), key=version_carpeta, reverse=True)
        steam = Path(os.environ.get("PROGRAMFILES(X86)", "C:\\Program Files (x86)")) / "Steam/steamapps/common/Blender"
        exes = [d / "blender.exe" for d in dirs]
        return ([e for e in exes if not es_vieja(e)] + [steam / "blender.exe"] + [e for e in exes if es_vieja(e)])
    apps = [APPS_MAC / "Blender.app"]
    apps += sorted(APPS_MAC.glob("Blender*.app"), key=version_carpeta, reverse=True)
    apps += sorted((Path.home() / "Applications").glob("Blender*.app"), key=version_carpeta, reverse=True)
    return sorted((a / "Contents/MacOS/Blender" for a in apps), key=es_vieja)   # estable: las viejas, al final


def find_blender(config_bin: str) -> str:
    if shutil.which(config_bin):
        return shutil.which(config_bin)
    if Path(config_bin).is_file():
        return config_bin
    for exe in blender_candidates():
        if not exe.exists():
            continue
        if es_vieja(exe):                 # las viejas van al final: si llegó aquí, no hay otra
            nombre = (exe.parent.name if exe.parent.name != "MacOS"
                      else "Blender " + ".".join(map(str, version_blender(exe))))
            sys.exit(f"ERROR: tienes {nombre}, que es una versión vieja. Instala 5.2 o más nuevo desde "
                     "blender.org/download (o pon la ruta de tu Blender 5.2 en blender_bin de pipeline/config.local.json)."
                     + barras_windows())
        return str(exe)
    sys.path.insert(0, str(SCRIPT_DIR.parent / "setup"))
    from check import orden, pide_ampersand  # setup/check.py: el mismo Python y las mismas rutas que el chequeo
    nota = "     En PowerShell, pon & delante:\n" if pide_ampersand() else ""
    sys.exit("ERROR: no encuentro Blender. Tienes dos caminos:\n"
             "  1) Local: instálalo desde blender.org/download (5.2 o más nuevo) o pon su ruta en "
             f"blender_bin de pipeline/config.local.json.{barras_windows()}\n"
             "  2) En la nube, sin Blender local: lee formatos/render-nube.md (Claude lo hace con el conector de "
             "Higgsfield). Empieza con esta orden:\n"
             f"{nota}     `{orden('pipeline/cloud_pack.py', '<slug> --etapa stills', aviso=False)}`\n"
             "     Ojo: la nube gasta créditos de Higgsfield, además de Fish Audio (L40S ~71 cr/h; un short low-poly "
             "entero ronda 17-18 cr: 12 entre stills y clay y 5-6 el render; la cifra de tu short la da "
             "`studio.py estimar <slug>`).")


def barras_windows() -> str:
    """Cómo escribir la ruta en config.local.json; solo hace falta en Windows."""
    if not IS_WIN:
        return ""
    sys.path.insert(0, str(SCRIPT_DIR.parent / "setup"))
    from check import BARRAS
    return f" Ojo: {BARRAS}."


def motor_psx(fmt: dict, motor: str | None) -> tuple[str, int]:
    """(motor, muestras) del estilo PSX. Por defecto EEVEE (1 muestra, lo que mide `armar`); `--motor cycles` (la nube,
    GPU NVIDIA con OptiX) usa Cycles con las muestras de `cycles.samples` del JSON del estilo."""
    if motor == "cycles":
        return "CYCLES", int((fmt.get("cycles") or {}).get("samples", 40))
    return fmt["engine"], fmt.get("samples", 1)


def build_render_script(engine: str, res_x: int, res_y: int, fps: int,
                        samples: int, outdir: str, estilo: str = "actual") -> str:
    engine_id = "BLENDER_EEVEE" if engine.upper() == "EEVEE" else "CYCLES"
    lines = [
        "import bpy",
        "s = bpy.context.scene",
        f"s.render.resolution_x = {res_x}",
        f"s.render.resolution_y = {res_y}",
        f"s.render.fps = {fps}",
        f"s.render.filepath = {(outdir + '/frame_')!r}",
        "s.render.image_settings.file_format = 'PNG'",
    ]
    if estilo == "psx":
        lines += ["import sys", f"sys.path.insert(0, {str(SCRIPT_DIR.parent / 'blender')!r})",
                  "import kit_lowpoly", "kit_lowpoly.ajustes_psx()"]
    else:
        lines.insert(2, f"s.render.engine = '{engine_id}'")
    if engine_id == "CYCLES" and estilo != "psx":
        lines += [
            f"s.cycles.samples = {samples}",
            "if hasattr(s.cycles, 'use_denoising'): s.cycles.use_denoising = True",
        ]
    return "\n".join(lines)


def render_por_planos(args, blender, blend, outdir, engine, res_x, res_y, fps, samples) -> int:
    """Un proceso de Blender por plano (estado limpio, un plano roto no tumba los demás)."""
    short = Path(args.short).resolve()
    if args.fmt in ("roblox", "roblox-premium"):
        if args.estilo == "psx":
            raise ValueError("Roblox no admite acabado PSX")
        subprocess.run([sys.executable, "-EXutf8", str(SCRIPT_DIR / "roblox_textures.py"),
                        "--out", str(short / "assets/roblox")], check=True)
    shots = json.loads((short / "shots.json").read_text(encoding="utf-8"))
    ids = [int(s.get("id", i + 1)) for i, s in enumerate(shots)]
    if args.shots != "all":
        wanted = {int(x) for x in args.shots.split(",") if x.strip()}
        if not wanted or not wanted.issubset(ids):
            raise ValueError("La selección contiene planos que no existen")
        ids = [i for i in ids if i in wanted]
    if not ids:
        raise ValueError("No hay planos que renderizar")
    builder = SCRIPT_DIR.parent / "blender" / "build_shots.py"
    mode = "still" if args.mode == "stills" else "frames"
    print(f"  Planos: {ids} ({args.mode})")
    fails = []
    t_all = time.time()
    cuadros = sorted({int(x) for x in (getattr(args, "cuadros", "") or "").split(",") if x.strip()})
    rango = {int(s.get("id", i + 1)): (int(s.get("start_frame", 0)), int(s.get("end_frame", -1))) for i, s in enumerate(shots)}
    for sid in ids:
        propios = [c for c in cuadros if rango[sid][0] <= c <= rango[sid][1]]
        if cuadros and not propios:
            continue
        launch = [blender, "-b", "--factory-startup"] if args.fmt == "cartoon" else [blender, "-b", str(blend)]
        cmd = launch + ["--python-exit-code", "1", "-P", str(builder), "--",
               "--short", str(short), "--shot", str(sid), "--mode", mode, "--out", str(outdir),
               "--res", str(res_x), str(res_y), "--fps", str(fps), "--samples", str(samples),
               "--engine", engine, "--estilo", args.estilo, "--format", args.fmt]
        if args.fmt in ("3d-animado", "informacional-corte"):
            cmd += ["--dispositivo", args.dispositivo]
            if args.preview:
                cmd += ["--preview"]
            if args.benchmark:
                cmd += ["--benchmark", str(Path(args.benchmark).resolve())]
        if cuadros:
            cmd += ["--cuadros", ",".join(map(str, propios))]
        if not IS_WIN and shutil.which("caffeinate"):
            cmd = ["caffeinate", "-i"] + cmd
        t0 = time.time()
        with despierto():
            proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        log = proc.stdout + proc.stderr
        ok = proc.returncode == 0 and f"PLANO_OK {sid}" in log
        print(f"  plano {sid:2d}: {'OK' if ok else 'FALLA'} en {time.time() - t0:.1f}s")
        for l in log.splitlines():
            if "PIEZA_SEPARADA" in l:
                print(f"    {l.strip()}")
        if not ok:
            fails.append(sid)
            tail = [l for l in log.splitlines() if l.strip()][-25:]
            print("    " + "\n    ".join(tail), file=sys.stderr)
    print(f"  Total: {time.time() - t_all:.1f}s, {len(ids) - len(fails)}/{len(ids)} planos OK")
    if fails:
        print(f"  Planos con error: {fails}", file=sys.stderr)
        return 1
    return 0


def main():
    ap = argparse.ArgumentParser(description="Blender render wrapper (Mac+Win)")
    ap.add_argument("blend", help=".blend file to render")
    ap.add_argument("outdir", help="Output directory for frames")
    ap.add_argument("--format", default="low-poly", dest="fmt", help="Formato registrado (pipeline/formatos/<id>.json)")
    ap.add_argument("--short", help="carpeta del short (render por planos con escenas.py)")
    ap.add_argument("--mode", choices=["stills", "frames"], default="frames")
    ap.add_argument("--shots", default="all", help="planos a renderizar: all o 1,3,5")
    ap.add_argument("--estilo", choices=["actual", "psx", "cartoon", "corte", "premium"], default="actual")
    ap.add_argument("--resolution", choices=["1080", "2k"], default="1080")
    ap.add_argument("--motor", choices=["cycles", "eevee"])
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("--resolucion", type=int, choices=[1080, 1440], default=1080)
    ap.add_argument("--muestras", type=int, choices=range(64, 129), default=96)
    ap.add_argument("--dispositivo", choices=["auto", "optix", "metal", "cpu"], default="auto")
    ap.add_argument("--benchmark", help="mide un cuadro; requiere --shots N y --short")
    ap.add_argument("--cuadros", default="", help="solo estos números de cuadro (1081,1212): re-render de huecos")
    args = ap.parse_args()
    if args.fmt == "3d-animado":
        if not args.short or args.estilo == "psx" or args.motor == "eevee":
            ap.error("3d-animado requiere --short, Cycles y estilo actual")
        if platform.system() == "Darwin" and not args.preview:
            ap.error("En Mac solo --preview; el final se renderiza en NVIDIA/OptiX")
    elif args.fmt == "informacional-corte":
        if not args.short:
            ap.error("informacional-corte requiere --short")
    elif args.preview or args.benchmark:
        ap.error("--preview y --benchmark son opciones de 3d-animado")
    if args.benchmark and (args.shots == "all" or not args.shots.isdigit()):
        ap.error("--benchmark necesita exactamente un plano: --shots N")

    if not CONFIG_PATH.exists():
        sys.exit(f"ERROR: falta {CONFIG_PATH}")

    cfg = registro.load_config(CONFIG_PATH)   # incluye config.local.json (p. ej. blender_bin)
    try:
        fmt = registro.format_settings(args.fmt, cfg, estilo=args.estilo)
    except ValueError as exc:
        sys.exit(f"ERROR: {exc}")

    blend = Path(args.blend).resolve()
    if args.fmt == "cartoon" and not args.short:
        sys.exit("Cartoon necesita --short con escenas.py y shots.json")
    if args.fmt == "cartoon" and args.estilo == "psx":
        sys.exit("Cartoon y PSX son acabados distintos; usa --estilo cartoon")
    if not blend.exists() and args.fmt != "cartoon":
        sys.exit(f"ERROR: no encuentro {blend}")

    outdir = Path(args.outdir).resolve()
    outdir.mkdir(parents=True, exist_ok=True)

    if args.fmt == "3d-documental" and args.short:
        sys.path.insert(0, str(SCRIPT_DIR))
        from render_doc import render_project
        try:
            with despierto():
                sys.exit(render_project(args, cfg))
        except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
            sys.exit(f"FALLA — {exc}")

    blender = find_blender(cfg.get("blender_bin", "blender"))
    engine = args.motor.upper() if args.motor else fmt["engine"]
    res_x, res_y = fmt["resolution"]
    fps = fmt["fps"]
    samples = fmt.get("samples", 64)
    if args.fmt == "cartoon":
        res_x, res_y = fmt.get("resolution_2k", [1440, 2560]) if args.resolution == "2k" else fmt["resolution"]
    if args.estilo == "psx":
        engine, samples = motor_psx(fmt, args.motor)   # resolución y motor vienen del estilo psx del JSON; nube = Cycles
    if args.estilo == "premium":   # low-poly premium: siempre Cycles (luz y lente de juego moderno)
        engine, samples = "CYCLES", fmt.get("samples", 32)
    if args.fmt == "3d-animado":
        engine = fmt["engine"]
        res_x, res_y, samples = (540, 960, 16) if args.preview else (args.resolucion, args.resolucion * 16 // 9, args.muestras)
    if args.fmt == "informacional-corte":
        engine = fmt["engine"]
        if args.preview:
            res_x, res_y, samples = fmt.get("clay", {}).get("resolution", [540, 960]) + [fmt.get("clay", {}).get("samples", 16)]
        else:
            res_x, res_y = fmt.get("resolution_2k", [1440, 2560]) if args.resolucion == 1440 else fmt["resolution"]
            samples = fmt.get("samples", 96)

    outdir_str = str(outdir).replace("\\", "/")

    print("=== canal-faceless render ===")
    print(f"  Blend:   {blend}")
    print(f"  Salida:  {outdir}")
    print(f"  Formato: {args.fmt} ({engine} {res_x}x{res_y} @{fps}fps)")
    print(f"  Sistema: {platform.system()}")

    if args.short:
        sys.exit(render_por_planos(args, blender, blend, outdir, engine, res_x, res_y, fps,
                                   samples if args.fmt in ("3d-animado", "informacional-corte") or args.estilo in ("psx", "premium")   # psx: 1 en EEVEE, 40 en Cycles (nube)
                                   else fmt.get("samples", 64 if args.fmt == "cartoon" else 8)))

    render_py = tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False,
                                            encoding="utf-8", dir=outdir)
    render_py.write(build_render_script(engine, res_x, res_y, fps, samples, outdir_str, args.estilo))
    render_py.close()

    cmd = [blender, "-b", str(blend), "-P", render_py.name, "-a"]

    if not IS_WIN and shutil.which("caffeinate"):   # caffeinate solo existe en macOS
        cmd = ["caffeinate", "-i"] + cmd

    print("  Renderizando…")
    t0 = time.time()

    with despierto():
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    for line in (proc.stdout + proc.stderr).splitlines():
        if any(k in line for k in ("Fra:", "Saved:", "Error", "WARNING")):
            print(f"    {line.strip()}")

    elapsed = time.time() - t0
    frames = list(outdir.glob("frame_*.png"))

    os.unlink(render_py.name)

    print(f"  Listo: {len(frames)} cuadros en {elapsed:.1f} s")
    print(f"  Salida: {outdir}")

    if proc.returncode != 0:
        print(f"  AVISO: Blender salió con código {proc.returncode}", file=sys.stderr)
        sys.exit(proc.returncode)


if __name__ == "__main__":
    main()
