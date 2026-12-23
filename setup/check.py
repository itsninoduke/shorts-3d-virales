#!/usr/bin/env python3
"""Verificador de entorno para canal-faceless: una sola tabla Elemento | Esta PC | Estado (OK / FALTA / AVISO).

`--json` da las filas; `--instalar [nombre]` instala lo que se puede (todo, o uno por uno). Sale con 1 solo si hay
FALTA. Sin Blender es AVISO: solo hace falta para renderizar en tu equipo. Nunca imprime la key de Fish.
"""
import importlib.util
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

SKILL_DIR = Path(__file__).resolve().parent.parent
PY = "py" if os.name == "nt" else "python3"   # en Windows el comando es py (o python)
PAQUETES = (("numpy", "numpy"), ("Pillow", "PIL"), ("faster-whisper", "faster_whisper"))
MIN_RAM_GB, MIN_DISCO_GB = 8, 20

if os.name == "nt":   # colores ANSI en la consola clásica de Windows
    try:
        import ctypes
        k32 = ctypes.windll.kernel32
        h = k32.GetStdHandle(-11)
        mode = ctypes.c_uint32()
        if k32.GetConsoleMode(h, ctypes.byref(mode)):
            k32.SetConsoleMode(h, mode.value | 0x0004)
    except Exception:
        pass


def fila(nombre, estado, detalle="", instalar=None):
    return {"nombre": nombre, "estado": estado, "detalle": detalle, "instalar": instalar}


def cmd_version(cmd, flag="--version"):
    try:
        r = subprocess.run([cmd, flag], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10)
        return r.stdout.strip().split("\n")[0] or r.stderr.strip().split("\n")[0]
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        return None


def py_import(mod):
    return importlib.util.find_spec(mod) is not None


def leer_config(skill_dir):
    cfg, filas = {}, []
    for name in ("config.json", "config.local.json"):
        f = skill_dir / "pipeline" / name
        if f.exists():
            try:
                cfg.update(json.loads(f.read_text(encoding="utf-8")))
            except json.JSONDecodeError:
                filas.append(fila(f"pipeline/{name}", "FALTA", "no es JSON válido"))
    return cfg, filas


def buscar_blender(cfg, pipe):
    config_bin = cfg.get("blender_bin", "blender")
    if shutil.which(config_bin):
        return shutil.which(config_bin)
    if Path(config_bin).is_file():
        return config_bin
    sys.path.insert(0, str(pipe))
    try:
        from render import blender_candidates
        return next((str(e) for e in blender_candidates() if e.exists()), None)
    except Exception:
        return None
    finally:
        sys.path.pop(0)


def ram_gb():
    try:
        if sys.platform == "darwin":
            return int(subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True, text=True, timeout=5).stdout) / 2**30
        if os.name == "nt":
            import ctypes

            class MEM(ctypes.Structure):
                _fields_ = [("l", ctypes.c_ulong), ("p", ctypes.c_ulong), ("total", ctypes.c_ulonglong)] + \
                           [(f"x{i}", ctypes.c_ulonglong) for i in range(5)]
            m = MEM()
            m.l = ctypes.sizeof(MEM)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
            return m.total / 2**30
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2**30
    except Exception:
        return None


def gpu():
    smi = shutil.which("nvidia-smi")
    if smi:
        r = subprocess.run([smi, "--query-gpu=name", "--format=csv,noheader"], capture_output=True, text=True, timeout=10)
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout.strip().splitlines()[0]
    if sys.platform == "darwin" and platform.machine() == "arm64":
        return "Apple Silicon (Metal)"
    return None


def assets_por_pack(skill_dir):
    """{pack: (instalados, total)}: carpetas con asset.json en la caché del catálogo."""
    sys.path.insert(0, str(skill_dir))
    try:
        from pipeline import assets
        data = assets.cargar_catalogo()
        cache = Path(assets.cache_dir())
        return {pack: (sum((cache / a["id"] / "asset.json").is_file() for a in data["assets"] if pack in a.get("packs", [])),
                       sum(1 for a in data["assets"] if pack in a.get("packs", [])))
                for pack in assets.PACKS}
    except Exception:
        return None
    finally:
        sys.path.pop(0)


def contar(carpeta, patrones):
    c = Path(carpeta)
    return sum(1 for p in patrones for _ in c.rglob(p)) if c.is_dir() else 0


def clave_fish(skill_dir):
    if os.environ.get("FISH_API_KEY"):
        return True
    env_file = skill_dir / ".env"
    return env_file.exists() and any(
        l.startswith(("FISH_API_KEY=", "FISH_TOKEN=")) and l.split("=", 1)[1].strip()
        for l in env_file.read_text(encoding="utf-8").splitlines())


def comprobar(skill_dir=None, red=True):
    skill_dir = Path(skill_dir or SKILL_DIR)
    pipe = skill_dir / "pipeline"
    cfg, filas = leer_config(skill_dir)
    filas.append(fila("Sistema operativo", "OK", f"{platform.system()} {platform.release()} ({platform.machine()})"))
    v = sys.version_info
    filas.append(fila("Python ≥3.10", "OK" if v >= (3, 10) else "FALTA", sys.version.split()[0]))
    for nombre, mod in PAQUETES:
        ok = py_import(mod)
        filas.append(fila(nombre, "OK" if ok else "FALTA", "instalado" if ok else f"{PY} -m pip install {nombre.lower()}",
                          None if ok else nombre.lower()))
    if not py_import("cv2"):
        filas.append(fila("opencv", "AVISO", f"solo lo pide el cartoon pro (formatos/cartoon-pro.md): {PY} -m pip install opencv-python-headless", "opencv-python-headless"))
    if v >= (3, 15) and not py_import("faster_whisper"):
        filas.append(fila("Python 3.15 y faster-whisper", "AVISO",
                          "faster-whisper aún no trae ruedas para 3.15: usa Python 3.12 o 3.13 para `cortar`"))
    if py_import("av"):
        try:
            from importlib.metadata import version
            av = version("av")
            if int(av.split(".")[0]) < 11:
                filas.append(fila("PyAV", "AVISO", f"av {av} choca con faster-whisper (pide av ≥ 11): {PY} -m pip install -U av", "av"))
        except Exception:
            pass
    ffv = cmd_version("ffmpeg")
    filas.append(fila("ffmpeg", "OK" if ffv else "FALTA",
                      ffv or ("brew install ffmpeg" if sys.platform == "darwin" else "winget install ffmpeg")))
    fpv = cmd_version("ffprobe")
    filas.append(fila("ffprobe", "OK" if fpv else "FALTA", fpv or "viene con ffmpeg"))
    blender = buscar_blender(cfg, pipe)
    ver = cmd_version(blender) if blender else None
    m = re.search(r"Blender (\d+)\.(\d+)", ver or "")
    if ver is None:
        filas.append(fila("Blender ≥5.2", "OK", "sin Blender local: renderizarás en la nube (formatos/render-nube.md; gasta "
                          "créditos de Higgsfield, L40S ~71 cr/h). Para local: blender.org/download"))
    elif m and (int(m.group(1)), int(m.group(2))) < (5, 2):
        filas.append(fila("Blender ≥5.2", "AVISO", f"{ver}: instala 5.2 o más nuevo desde blender.org/download"))
    else:
        filas.append(fila("Blender ≥5.2", "OK", ver))
    fuentes = contar(skill_dir / "recursos" / "fonts", ["*.ttf"])
    filas.append(fila("Fuentes", "OK" if fuentes >= 10 else "FALTA", f"{fuentes} archivos .ttf" +
                      ("" if fuentes >= 10 else f": {PY} setup/descargar_recursos.py"), None if fuentes >= 10 else "fuentes"))
    g = gpu()
    filas.append(fila("GPU", "OK" if g else "AVISO", g or "sin GPU detectada: el render local será lento; usa la nube"))
    r = ram_gb()
    filas.append(fila("RAM", "OK" if r and r >= MIN_RAM_GB else "AVISO", f"{r:.0f} GB" if r else "no se pudo medir"))
    libre = shutil.disk_usage(skill_dir).free / 2**30
    filas.append(fila("Disco libre", "OK" if libre >= MIN_DISCO_GB else "AVISO", f"{libre:.0f} GB (mínimo recomendado {MIN_DISCO_GB})"))
    cast = skill_dir / "recursos" / "cast-expressions"
    pers = sum(1 for d in cast.glob("*") if d.is_dir()) if cast.is_dir() else 0
    filas.append(fila("Personajes", "OK" if pers else "FALTA", f"{pers} con expresiones" if pers else "recursos/cast-expressions vacío"))
    packs = assets_por_pack(skill_dir)
    if packs is None:
        filas.append(fila("Assets 3D", "FALTA", "no se pudo leer el catálogo (recursos/assets-3d/catalogo.json)"))
    else:
        for pack, (n, total) in packs.items():
            estado = "OK" if total and n == total else ("FALTA" if n == 0 else "AVISO")
            filas.append(fila(f"Assets {pack}", estado, f"{n}/{total}" + ("" if estado == "OK" else
                              f": {PY} setup/descargar_assets.py --pack {pack}"), None if estado == "OK" else f"assets:{pack}"))
    pat = ["*.wav", "*.mp3", "*.ogg", "*.flac"]
    sfx, mus = contar(skill_dir / "recursos" / "sfx-cc0", pat), contar(skill_dir / "recursos" / "musica-cc0", pat)
    filas.append(fila("Sonidos (SFX y música)", "OK" if sfx and mus else "FALTA", f"{sfx} SFX, {mus} pistas" +
                      ("" if sfx and mus else ": sh setup/descargar-audio-cc0.sh")))
    filas.append(fila("Claude Code (claude)", "OK" if shutil.which("claude") else "AVISO",
                      "instalado" if shutil.which("claude") else
                      "lo usa `studio.py revisar` (critic --auto); instala Claude Code y comprueba `claude --version`"))
    voz = bool(os.environ.get("FISH_VOICE_ID") or cfg.get("fish_voice_id"))
    filas.append(fila("Fish voice_id", "OK" if voz else "FALTA", "guardado" if voz else
                      f"exporta FISH_VOICE_ID o crea {pipe / 'config.local.json'} con {{\"fish_voice_id\": \"...\"}}"))
    filas.append(fila("Fish API key", "OK" if clave_fish(skill_dir) else "FALTA", "escrita" if clave_fish(skill_dir) else
                      f"exporta FISH_API_KEY o crea {skill_dir / '.env'} con la línea FISH_API_KEY=... (nunca en el chat)"))
    if cfg.get("keyword_default", "PALABRA") in ("", "PALABRA") or "tu-sitio.com" in cfg.get("link_default", "tu-sitio.com"):
        filas.append(fila("Tu CTA", "AVISO", "de marcador: pon cta_default, link_default y keyword_default en pipeline/config.local.json"))
    if red:
        try:
            urllib.request.urlopen(urllib.request.Request(cfg.get("fish_api_base", "https://api.fish.audio"), method="HEAD"), timeout=8)
            ok = True
        except urllib.error.HTTPError:
            ok = True
        except Exception:
            ok = False
        filas.append(fila("Red (Fish API)", "OK" if ok else "AVISO", "conectada" if ok else "sin conexión a api.fish.audio"))
    return filas


def resumen(filas):
    c = {e: sum(1 for f in filas if f["estado"] == e) for e in ("OK", "FALTA", "AVISO")}
    return {"ok": c["OK"], "falta": c["FALTA"], "aviso": c["AVISO"], "total": len(filas)}


def imprimir(filas, color=True):
    def col(t, c):
        return f"\033[{c}m{t}\033[0m" if color else t
    print("\n=== canal-faceless: revisión del equipo ===\n")
    ancho = max(len(f["nombre"]) for f in filas)
    print(f"  {'Elemento':{ancho}s}  {'Estado':6s}  Esta PC")
    for f in filas:
        est = col(f"{f['estado']:6s}", {"OK": 32, "FALTA": 31, "AVISO": 33}[f["estado"]])
        print(f"  {f['nombre']:{ancho}s}  {est}  {f['detalle'][:170]}".rstrip())
    r = resumen(filas)
    print(f"\n{'=' * 40}\n  {r['ok']}/{r['total']} OK · {r['falta']} FALTA · {r['aviso']} AVISO")
    if r["falta"]:
        print("  Falta: " + ", ".join(f["nombre"] for f in filas if f["estado"] == "FALTA") + ". ¿Instalo lo que falta?")
        print(f"  [Instalar todo] {PY} setup/check.py --instalar    [Ver cada uno primero] {PY} setup/check.py --instalar --dry-run")
        print("  (uno solo: --instalar numpy)")
    else:
        print("  EQUIPO LISTO. Desde la carpeta donde guardas tus shorts, corre:")
        print(f"    {PY} <ruta de la skill>/pipeline/studio.py new <slug> low-poly")
    print()


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if "--instalar" in argv:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import instalar
        resto = argv[argv.index("--instalar") + 1:]
        return instalar.main([a for a in resto if not a.startswith("--")], dry="--dry-run" in argv)
    filas = comprobar(red="--sin-red" not in argv)
    if "--json" in argv:
        print(json.dumps({"filas": filas, "resumen": resumen(filas)}, ensure_ascii=False, indent=2))
    else:
        imprimir(filas, sys.stdout.isatty())
    return 1 if any(f["estado"] == "FALTA" for f in filas) else 0


if __name__ == "__main__":
    sys.exit(main())
