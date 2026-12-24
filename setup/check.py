#!/usr/bin/env python3
"""Verificador de entorno para canal-faceless: una sola tabla Elemento | Esta PC | Estado (OK / FALTA / AVISO).

`--json` da las filas; `--instalar [nombre]` instala lo que se puede (todo, o uno por uno). Sale con 1 solo si hay
FALTA. Sin Blender es AVISO: solo hace falta para renderizar en tu equipo. Los paquetes de piezas 3D también:
se bajan cuando uses su formato. Nunca imprime la key de Fish.
"""
import importlib.util
import json
import os
import platform
import re
import shutil
import ssl
import subprocess
import sys
import sysconfig
import urllib.error
import urllib.request
from pathlib import Path
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

SKILL_DIR = Path(__file__).resolve().parent.parent
PAQUETES = (("numpy", "numpy"), ("Pillow", "PIL"), ("faster-whisper", "faster_whisper"))
MIN_RAM_GB, MIN_DISCO_GB = 8, 20
SIN_BLENDER = ("sin Blender: el render irá a la nube y gasta créditos de Higgsfield. Instálalo gratis desde "
               "blender.org/download (5.2 o más nuevo)")


def orden_script(nombre):
    """Ruta completa y entre comillas de un script de setup/: CMD y PowerShell abren en la carpeta de usuario."""
    return f'"{SKILL_DIR / "setup" / nombre}"'


INSTALAR_PYTHON = ("instala Python 3.13: en Mac, el instalador de python.org/downloads (y después doble clic en "
                   "«Install Certificates.command», en Aplicaciones › Python 3.13); en Windows, winget install -e --id "
                   "Python.Python.3.13, y después usa py -3.13 en lugar de py: py -3.13 " + orden_script("check.py"))
SIN_CERTIFICADOS = ("tu Python no puede verificar el certificado de api.fish.audio (no es falta de internet): en Mac, "
                    "corre «Install Certificates.command» (carpeta Python 3.x en Aplicaciones)")


def actualizar(skill_dir=None, home=None):
    """Cómo actualizar y comprobar la versión. Las órdenes apuntan a ~/.claude/skills, salvo que el skill que corre
    esté en la carpeta .claude/skills de un proyecto: entonces apuntan a esa (RM-12)."""
    skill, home = Path(skill_dir or SKILL_DIR).resolve(), Path(home or Path.home())
    carpeta = skill.parent
    propia = (carpeta.name == "skills" and carpeta.parent.name == ".claude"
              and carpeta != (home / ".claude" / "skills").resolve())
    if propia:
        aviso = f"Tu skill está en {skill}. "
        mac_skills, mac_skill = f'"{carpeta}/"', f'"{skill}"'
        mac_check = f'"{skill}/setup/check.py"'
        cmd_skills = f'"{carpeta}"'
        ps_skills = cmd_skills
        cmd_check = ps_check = f'"{skill / "setup" / "check.py"}"'
    else:
        aviso = ""
        mac_skills, mac_skill = "~/.claude/skills/", "~/.claude/skills/canal-faceless"
        mac_check = "~/.claude/skills/canal-faceless/setup/check.py"
        cmd_skills = '"%USERPROFILE%\\.claude\\skills"'
        ps_skills = '"$HOME\\.claude\\skills"'
        cmd_check = '"%USERPROFILE%\\.claude\\skills\\canal-faceless\\setup\\check.py"'
        ps_check = '"$HOME\\.claude\\skills\\canal-faceless\\setup\\check.py"'
    return (f"{aviso}Si tienes un short renderizado y sin `final`, termínalo antes de actualizar: 1.2.1 cambia el kit "
            "de cartoon (también pro), Roblox (también premium), documental 3D y 3D animado, y el low-poly largo de "
            "`calco`; `final` te pediría renderizar esos planos otra vez. "
            "Antes de bajar el zip nuevo, borra de Descargas los canal-faceless-skill*.zip y las carpetas "
            "canal-faceless (también «canal-faceless 2», «3»…); si no, se guarda como «canal-faceless-skill (1).zip» o "
            "como «canal-faceless 2» y puedes instalar el viejo. "
            f'Mac: unzip -o "$(ls -t ~/Downloads/canal-faceless-skill*.zip | head -1)" -d {mac_skills} · Windows: '
            f'tar -xf "%USERPROFILE%\\Downloads\\canal-faceless-skill.zip" -C {cmd_skills} (en '
            f'PowerShell: tar -xf "$HOME\\Downloads\\canal-faceless-skill.zip" -C {ps_skills}). Con doble clic no se '
            "actualiza; tu .env y tu config.local.json se quedan. Si en Descargas ves la carpeta canal-faceless y no el "
            "zip, mira primero que no haya también una «canal-faceless 2» (o «3»): si la hay, la vieja seguía ahí; borra "
            "todas las carpetas canal-faceless de Descargas y vuelve a bajar el zip. En Mac (Safari): con una sola carpeta, cópiala "
            f"encima con ditto ~/Downloads/canal-faceless {mac_skill} (tu .env y tu config.local.json se quedan); para "
            "la próxima, en Safari › Configuración (en España, Ajustes) › General desmarca «Abrir archivos “seguros” "
            "después de descargarlos» (en España, «…al descargarlos»). En Windows, borra esa carpeta y usa la orden tar "
            "de arriba (si ya no tienes el zip, vuelve a bajarlo). "
            "Después comprueba la "
            f"versión. Mac: python3 {mac_check} · CMD: py -3.13 {cmd_check} · PowerShell: py -3.13 {ps_check} (si nunca "
            "instalaste el 3.13 aparte, usa py en lugar de py -3.13). La línea "
            "=== Skill canal-faceless X === tiene que decir la versión nueva; si sale \"can't open file\", la ruta está "
            "mal escrita: no es la versión")


ACTUALIZAR = actualizar()


def orden_python():
    """Cómo escribir «python» en las órdenes que imprime el chequeo. En Windows, el intérprete que está corriendo:
    `py` a secas abre el más nuevo instalado, que puede no ser este."""
    if os.name != "nt":
        return "python3"
    if sys.version_info < (3, 10) or sin_ruedas():
        return "py -3.13"
    return f'"{sys.executable}"'


def pide_ampersand():
    """En Windows, una orden que empieza por una ruta entre comillas pide & delante en PowerShell."""
    return os.name == "nt" and orden_python().startswith('"')


def orden(script, args="", aviso=True):
    """Orden lista para copiar: el Python de orden_python() y la ruta absoluta del script entre comillas.
    Con aviso=False no lleva la nota de PowerShell: para bloques de código y comillas invertidas, donde la nota se
    copiaría como parte de la orden (ponla antes, con pide_ampersand())."""
    nota = " (en PowerShell, pon & delante)" if aviso and pide_ampersand() else ""
    return f'{orden_python()} "{SKILL_DIR / script}"' + (f" {args}" if args else "") + nota


BARRAS = ("en las rutas de Windows usa / o barras dobles, por ejemplo "
          "C:/Program Files/Blender Foundation/Blender 5.2/blender.exe")


def version_skill():
    try:
        m = re.search(r"^version:\s*(\S+)", (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8-sig"), re.M)
    except OSError:
        m = None
    return m.group(1) if m else "?"


def gestionado_por_el_sistema():
    """PEP 668: este Python (Homebrew, algunos Linux) rechaza `pip install` fuera de un entorno virtual."""
    return sys.prefix == sys.base_prefix and (Path(sysconfig.get_path("stdlib")) / "EXTERNALLY-MANAGED").is_file()


def sin_ruedas(v=None):
    """Python 3.14 o más nuevo al que le falta algo de faster-whisper: instalar paquetes ahí no sirve."""
    return tuple((v or sys.version_info)[:2]) >= (3, 14) and not (py_import("faster_whisper") and py_import("onnxruntime"))


def salida_pep668(paquetes="numpy pillow faster-whisper"):
    menor = min(sys.version_info[1], 13) if sys.version_info[1] >= 10 else 13
    aviso = "este Python no deja usar pip (PEP 668). Crea un entorno"
    if os.name == "nt":   # PowerShell 5.1 no entiende && ni ~: dos órdenes sueltas
        cmd = (f'py -3.{menor} -m venv "%USERPROFILE%\\.venv-canal"  2) '
               f'"%USERPROFILE%\\.venv-canal\\Scripts\\pip" install {paquetes}')
        ps = (f'py -3.{menor} -m venv "$HOME\\.venv-canal"  2) & "$HOME\\.venv-canal\\Scripts\\pip" '
              f"install {paquetes}")
        return (f"{aviso} con dos órdenes. En CMD: 1) {cmd}. En PowerShell: 1) {ps}. Para el skill usa "
                ".venv-canal\\Scripts\\python.exe, dentro de tu carpeta de usuario")
    return (f"{aviso}: python3.{menor} -m venv ~/.venv-canal && "
            f"~/.venv-canal/bin/pip install {paquetes}, y usa su python para el skill")


def fila_python(v=None):
    v = v or sys.version_info
    ver = ".".join(map(str, v[:3]))
    nombre = "Python 3.10-3.13"
    if tuple(v[:2]) < (3, 10):
        return fila(nombre, "FALTA", f"{ver} es muy viejo; {INSTALAR_PYTHON}")
    if sin_ruedas(v):
        return fila(nombre, "AVISO", f"{ver}: faster-whisper u onnxruntime pueden no tener ruedas todavía; {INSTALAR_PYTHON}")
    if gestionado_por_el_sistema() and not all(py_import(m) for _, m in PAQUETES):
        return fila(nombre, "AVISO", f"{ver}: {salida_pep668()}")
    return fila(nombre, "OK", ver)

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
                cfg.update(json.loads(f.read_text(encoding="utf-8-sig")))
            except (json.JSONDecodeError, UnicodeDecodeError) as e:
                filas.append(fila(f"pipeline/{name}", "FALTA", f"no es JSON válido: {BARRAS}" if "escape" in str(e)
                                  else "no es JSON válido (guárdalo como UTF-8)"))
    if any(ord(x) < 32 for x in str(cfg.get("blender_bin", ""))):
        filas.append(fila("blender_bin", "AVISO", BARRAS))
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


def nota_blender_bin(puesto, usado, windows=None):
    """blender_bin no es un programa. `usado` es el Blender que sí va a abrir render (None si no hay ninguno)."""
    windows = os.name == "nt" if windows is None else windows
    carpeta = puesto.rstrip("/")
    if not windows and carpeta.lower().endswith(".app"):
        texto = (f"blender_bin apunta a la carpeta de la app {puesto!r}, no al programa: pon "
                 f"\"{carpeta}/Contents/MacOS/Blender\"")
    else:
        texto = f"blender_bin apunta a {puesto!r}, que " + ("no es un programa" if usado else "no existe")
        if windows:
            texto += f": {BARRAS}"
    return texto + (f" (mientras, se usa {usado})" if usado else "")


def ram_gb():
    try:
        if sys.platform == "darwin":
            return int(subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True, text=True, timeout=5, encoding="utf-8", errors="replace").stdout) / 2**30
        if os.name == "nt":
            import ctypes

            class MEM(ctypes.Structure):
                _fields_ = [("l", ctypes.c_uint32), ("p", ctypes.c_uint32), ("total", ctypes.c_ulonglong)] + \
                           [(f"x{i}", ctypes.c_ulonglong) for i in range(6)]   # MEMORYSTATUSEX: 64 bytes
            m = MEM()
            m.l = ctypes.sizeof(MEM)
            if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
                return None
            return m.total / 2**30
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2**30
    except Exception:
        return None


def gpu():
    smi = shutil.which("nvidia-smi")
    if smi:
        r = subprocess.run([smi, "--query-gpu=name", "--format=csv,noheader"], capture_output=True, text=True, timeout=10, encoding="utf-8", errors="replace")
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout.strip().splitlines()[0]
    if sys.platform == "darwin" and platform.machine() == "arm64":
        return "Apple Silicon (Metal)"
    return None


def gpu_windows():
    """Nombre de la gráfica en Windows (Intel, AMD…): sin nvidia-smi también se puede renderizar en local."""
    if os.name != "nt":
        return None
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command",
                            "(Get-CimInstance Win32_VideoController).Name"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return None
    nombres = [x.strip() for x in r.stdout.splitlines() if x.strip() and "Basic" not in x and "Remote Display" not in x]
    return nombres[0] if r.returncode == 0 and nombres else None


def peso_packs(skill_dir):
    """{pack: MB} medidos en la última descarga verificada."""
    try:
        data = json.loads((Path(skill_dir) / "recursos" / "assets-3d" / "descargas-verificadas.json")
                          .read_text(encoding="utf-8"))
        return {k: round(v["bytes"] / 1e6) for k, v in data["packs"].items()}
    except (OSError, ValueError, KeyError):
        return {}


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
    """True/False; None si el .env no está en UTF-8 (PowerShell 5.1 lo guarda en UTF-16)."""
    if os.environ.get("FISH_API_KEY"):
        return True
    env_file = skill_dir / ".env"
    if not env_file.exists():
        return False
    try:
        lineas = env_file.read_text(encoding="utf-8-sig").splitlines()
    except UnicodeDecodeError:
        return None
    return any(l.startswith(("FISH_API_KEY=", "FISH_TOKEN=")) and l.split("=", 1)[1].strip() for l in lineas)


def buscar_claude_cli(pipe):
    sys.path.insert(0, str(SKILL_DIR / "pipeline"))
    try:
        from claude_cli import buscar_claude
        return buscar_claude()
    finally:
        sys.path.pop(0)


def modulo_ffmpeg():
    sys.path.insert(0, str(SKILL_DIR / "pipeline"))
    try:
        import ffmpeg_ruta
        return ffmpeg_ruta
    finally:
        sys.path.pop(0)


def fila_instalacion_vieja(skill_dir, home=None):
    """La carpeta «skill-canal-faceless» de antes compite con esta: Claude puede usar la versión vieja."""
    vieja = Path(home or Path.home()) / ".claude" / "skills" / "skill-canal-faceless"
    if not vieja.is_dir() or vieja.resolve() == Path(skill_dir).resolve():
        return None
    pasos = f"copia tu .env y pipeline/config.local.json a {skill_dir} y " if (vieja / ".env").exists() else ""
    return fila("Instalación vieja", "AVISO", f"existe {vieja}: {pasos}borra esa carpeta (o muévela fuera de "
                ".claude/skills) para que Claude no use la versión vieja")


def comprobar(skill_dir=None, red=True, home=None):
    skill_dir = Path(skill_dir or SKILL_DIR)
    pipe = skill_dir / "pipeline"
    cfg, filas = leer_config(skill_dir)
    filas.append(fila("Sistema operativo", "OK", f"{platform.system()} {platform.release()} ({platform.machine()})"))
    filas.append(fila_python())
    pep668 = gestionado_por_el_sistema()
    # con un Python viejo (o demasiado nuevo), instalar paquetes en él no sirve de nada
    otro_python = sys.version_info < (3, 10) or sin_ruedas()
    def paquete(pip_nombre):
        """(cómo se instala, nombre para --instalar o None si aquí no se puede)."""
        if otro_python:
            return "primero instala Python 3.13 (fila de arriba)", None
        if pep668:
            return salida_pep668(pip_nombre), None
        return f"{orden_python()} -m pip install {pip_nombre}", pip_nombre

    for nombre, mod in PAQUETES:
        ok = py_import(mod)
        como, item = paquete(nombre.lower())
        if pep668 and not otro_python:
            como = salida_pep668()
        filas.append(fila(nombre, "OK" if ok else "FALTA", "instalado" if ok else como, None if ok else item))
    if not py_import("cv2"):
        como, item = paquete("opencv-python-headless")
        filas.append(fila("opencv", "AVISO", f"solo lo pide el cartoon pro (formatos/cartoon-pro.md): {como}", item))
    if not py_import("mediapipe"):      # ocupa más de 200 MB con lo que arrastra: --instalar no lo pone solo, se pide por nombre
        como = paquete("mediapipe")[0]
        if (platform.system(), platform.machine()) == ("Darwin", "x86_64"):
            como += " (en un Mac Intel solo existe hasta Python 3.12)"
        filas.append(fila("mediapipe", "AVISO", f"solo lo piden micro-historia y micro-drama, para `qa` y `final`: {como}"))
    if py_import("av"):
        try:
            from importlib.metadata import version
            av = version("av")
            if int(av.split(".")[0]) < 11:
                como, item = paquete("av")
                filas.append(fila("PyAV", "AVISO", f"av {av} choca con faster-whisper (pide av ≥ 11): {como}", item and "av"))
        except Exception:
            pass
    ffv = cmd_version("ffmpeg")
    ff = modulo_ffmpeg()
    if not ffv:
        como = "brew install ffmpeg ffmpeg-full" if sys.platform == "darwin" else ff.INSTALAR
        filas.append(fila("ffmpeg", "FALTA", como))
    else:
        filas.append(fila("ffmpeg", "OK", ffv) if ff.preparar() else fila("ffmpeg", "FALTA", ff.SIN_SUBTITULOS))
    fpv = cmd_version("ffprobe")
    filas.append(fila("ffprobe", "OK" if fpv else "FALTA", fpv or "viene con ffmpeg"))
    blender = buscar_blender(cfg, pipe)
    ver = cmd_version(blender) if blender else None
    m = re.search(r"Blender (\d+)\.(\d+)", ver or "")
    if ver is None:
        filas.append(fila("Blender ≥5.2", "AVISO", SIN_BLENDER))
    elif m and (int(m.group(1)), int(m.group(2))) < (5, 2):
        filas.append(fila("Blender ≥5.2", "AVISO", f"{ver}: instala 5.2 o más nuevo desde blender.org/download"))
    else:
        filas.append(fila("Blender ≥5.2", "OK", ver))
    puesto = str(cfg.get("blender_bin") or "blender")
    if puesto != "blender" and not shutil.which(puesto) and not Path(puesto).is_file():
        filas[-1]["detalle"] += " · " + nota_blender_bin(puesto, blender if ver else None)
    fuentes = contar(skill_dir / "recursos" / "fonts", ["*.ttf"])
    filas.append(fila("Fuentes", "OK" if fuentes >= 10 else "FALTA", f"{fuentes} archivos .ttf" +
                      ("" if fuentes >= 10 else f": {orden_python()} {orden_script('descargar_recursos.py')}"), None if fuentes >= 10 else "fuentes"))
    g, gw = gpu(), None
    if g is None:
        gw = gpu_windows()
        g = f"{gw}: EEVEE en local OK; Cycles va mejor con NVIDIA o en la nube" if gw else None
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
        pesos = peso_packs(skill_dir)
        for pack, (n, total) in packs.items():
            estado = "OK" if total and n == total else "AVISO"
            peso = f"~{pesos[pack]} MB, " if pack in pesos else ""
            filas.append(fila(f"Assets {pack}", estado, f"{n}/{total}" + ("" if estado == "OK" else
                              f" (opcional, {peso}bájalo cuando uses ese formato): {orden_python()} {orden_script('descargar_assets.py')} --pack {pack}"),
                              None if estado == "OK" else f"assets:{pack}"))
    pat = ["*.wav", "*.mp3", "*.ogg", "*.flac"]
    sfx, mus = contar(skill_dir / "recursos" / "sfx-cc0", pat), contar(skill_dir / "recursos" / "musica-cc0", pat)
    filas.append(fila("Sonidos (SFX y música)", "OK" if sfx and mus else "FALTA", f"{sfx} SFX, {mus} pistas" +
                      ("" if sfx and mus else f": vienen dentro del zip del skill; descomprímelo otra vez encima. {ACTUALIZAR}")))
    claude = buscar_claude_cli(pipe)
    filas.append(fila("Claude Code (claude)", "OK" if claude else "AVISO", "instalado" if claude else
                      "lo usa `studio.py revisar` (critic --auto); instala Claude Code y comprueba `claude --version`"))
    voz = bool(os.environ.get("FISH_VOICE_ID") or cfg.get("fish_voice_id"))
    filas.append(fila("Fish voice_id", "OK" if voz else "FALTA", "guardado" if voz else
                      f"exporta FISH_VOICE_ID o crea {pipe / 'config.local.json'} con {{\"fish_voice_id\": \"...\"}}"))
    key = clave_fish(skill_dir)
    filas.append(fila("Fish API key", "OK" if key else "FALTA", "escrita" if key else
                      f"{skill_dir / '.env'} no está en UTF-8: ábrelo y guárdalo como UTF-8" if key is None else
                      f"exporta FISH_API_KEY o crea {skill_dir / '.env'} con la línea FISH_API_KEY=... (nunca en el chat)"))
    vieja = fila_instalacion_vieja(skill_dir, home)
    if vieja:
        filas.append(vieja)
    if cfg.get("keyword_default", "PALABRA") in ("", "PALABRA") or "tu-sitio.com" in cfg.get("link_default", "tu-sitio.com"):
        filas.append(fila("Tu CTA", "AVISO", "de marcador: pon cta_default, link_default y keyword_default en pipeline/config.local.json"))
    if red:
        filas.append(fila_red(cfg.get("fish_api_base", "https://api.fish.audio")))
    return filas


def fila_red(base):
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from descargar_assets import contexto_tls
        urllib.request.urlopen(urllib.request.Request(base, method="HEAD"), timeout=8, context=contexto_tls())
    except urllib.error.HTTPError:
        pass
    except Exception as e:
        cert = isinstance(getattr(e, "reason", e), ssl.SSLCertVerificationError)
        return fila("Red (Fish API)", "AVISO", SIN_CERTIFICADOS if cert else "sin conexión a api.fish.audio")
    return fila("Red (Fish API)", "OK", "conectada")


def resumen(filas):
    c = {e: sum(1 for f in filas if f["estado"] == e) for e in ("OK", "FALTA", "AVISO")}
    return {"ok": c["OK"], "falta": c["FALTA"], "aviso": c["AVISO"], "total": len(filas)}


def imprimir(filas, color=True):
    def col(t, c):
        return f"\033[{c}m{t}\033[0m" if color else t
    print(f"\n=== Skill canal-faceless {version_skill()} ===\nRevisión del equipo\n")
    ancho = max(len(f["nombre"]) for f in filas)
    print(f"  {'Elemento':{ancho}s}  {'Estado':6s}  Esta PC")
    for f in filas:
        est = col(f"{f['estado']:6s}", {"OK": 32, "FALTA": 31, "AVISO": 33}[f["estado"]])
        print(f"  {f['nombre']:{ancho}s}  {est}  {f['detalle']}".rstrip())
    r = resumen(filas)
    print(f"\n{'=' * 40}\n  {r['ok']}/{r['total']} OK · {r['falta']} FALTA · {r['aviso']} AVISO")
    if r["falta"]:
        solos = [f["instalar"] for f in filas if f["estado"] == "FALTA" and f["instalar"]]
        print("  Falta: " + ", ".join(f["nombre"] for f in filas if f["estado"] == "FALTA") + "." +
              (" ¿Instalo lo que falta?" if solos else ""))
        if solos:
            print(f"  [Instalar todo] {orden_python()} {orden_script('check.py')} --instalar")
            print(f"  [Ver cada uno primero] {orden_python()} {orden_script('check.py')} --instalar --dry-run")
            print(f"  (uno solo: --instalar {solos[0]})")
        else:
            print("  Nada de eso se instala solo: cada fila dice cómo.")
    else:
        print("  EQUIPO LISTO. Desde la carpeta donde guardas tus shorts, corre:")
        print(f"    {orden('pipeline/studio.py', 'new <slug> low-poly', aviso=False)}")   # la nota va abajo
    if os.name == "nt":
        print("  (En PowerShell, si una orden empieza con comillas, ponle & delante.)")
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
        print(json.dumps({"version": version_skill(), "filas": filas, "resumen": resumen(filas)}, ensure_ascii=False, indent=2))
    else:
        imprimir(filas, sys.stdout.isatty())
    return 1 if any(f["estado"] == "FALTA" for f in filas) else 0


if __name__ == "__main__":
    sys.exit(main())
