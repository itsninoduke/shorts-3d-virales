#!/usr/bin/env python3
"""Empaqueta un short para renderizarlo en una GPU en la nube (Higgsfield GPU u otra máquina Linux con NVIDIA).

Uso:  python3 pipeline/cloud_pack.py <slug> [-o salida.tar] [--etapa stills|clay|frames] [--forzar]
  --etapa clay   incluye shorts/<slug>/stills/ y su sello (el clay se niega a correr sin ellos)
  --forzar       sobrescribe el .tar si ya existe (por defecto se niega para no perder el paquete anterior)
Deja un .tar con el skill (sin secretos ni referencias) + shorts/<slug>, listo para que
pipeline/cloud_box.sh lo renderice en la máquina remota. Imprime tamaño y md5.
"""
import argparse, hashlib, io, json, os, re, shutil, sys, tarfile, tempfile
from pathlib import Path
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

SKILL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL / "pipeline"))   # hermanos importables aunque corra con python -I
FUERA_SKILL = {".git", ".agents", ".codex", "_calco_ref", "_psx_validation", "_3danim_validation", "pruebas-nube", "pruebas_w23", "calcos_w23", "_psx_f2_validation", "_cartoon_validation", "_ia_video_validation", "_thumb_validation", "__pycache__", "tests", "shorts"}
SECRETOS = {".env", "config.local.json"}
FUERA_SHORT = {"frames", "stills", "preview", "benchmark", "__pycache__"}
ETAPAS = ("stills", "clay", "frames")


def fuera_short(etapa):
    """Carpetas del short que NO viajan. El clay necesita stills/ (puerta de revisión de stills)."""
    return FUERA_SHORT - {"stills"} if etapa == "clay" else FUERA_SHORT


def filtro(excluir, audio=()):
    """`audio`: archivos de sonido del short que sí viajan (el cartoon pro monta la película en la caja)."""
    def f(info: tarfile.TarInfo):
        partes = Path(info.name).parts
        name = Path(info.name).name
        if (any(p in excluir for p in partes) or name in SECRETOS or name.startswith(".env")
                or name.endswith((".pem", ".key", ".tar", ".tar.gz")) or info.issym() or info.islnk()
                or any(word in name.lower() for word in ("credentials", "cookies", "token", "secrets"))):
            return None
        if name in audio and "shorts" in partes and "mix_stems" not in partes:
            return info
        if info.name.endswith((".mp4", ".wav")) and "shorts" in partes and "archivo" not in partes:
            return None  # el render no necesita audio ni videos (salvo los clips de archivo del documental)
        return info
    return f


def motor_nube(meta, pedido=None):
    """Motor del plan remoto: el pedido, el de meta.json «render» y, para PSX, Cycles (EEVEE headless en Linux va por
    CPU: en la caja, Cycles con OptiX; muestras en formatos/low-poly.json → styles.psx.cycles)."""
    motor = pedido or (meta.get("render") or {}).get("motor")
    return motor if motor else ("cycles" if meta.get("estilo") == "psx" else None)


def polyhaven_dirs():
    """Dónde guarda `setup/descargar_premium.py --polyhaven` los props del alumno (mismo orden que escena_largo)."""
    dirs = [Path(os.environ["POLYHAVEN_CACHE"])] if os.environ.get("POLYHAVEN_CACHE") else []
    return dirs + [SKILL / "recursos" / "psx" / "polyhaven", Path.home() / ".cache" / "canal-faceless" / "polyhaven"]


def _disponibles():
    """{id: carpeta} de los props ya bajados; la primera carpeta que lo tiene gana."""
    out = {}
    for base in polyhaven_dirs():
        for d in (base.iterdir() if base.is_dir() else ()):
            if d.is_dir():
                out.setdefault(d.name, d)
    return out


def _copiar_props(ids, disponibles, max_px, prefijo):
    """Copia temporal de los props con las texturas a ≤ `max_px`. Si algo falla, no deja la copia a medias."""
    from PIL import Image
    tmp = Path(tempfile.mkdtemp(prefix=prefijo))
    try:
        for pid in ids:
            for f in disponibles[pid].rglob("*"):
                if not f.is_file():
                    continue
                dest = tmp / pid / f.relative_to(disponibles[pid])
                dest.parent.mkdir(parents=True, exist_ok=True)
                if f.suffix.lower() in (".jpg", ".jpeg", ".png"):
                    with Image.open(f) as im:
                        im.thumbnail((max_px, max_px))
                        im.save(dest)
                else:
                    dest.write_bytes(f.read_bytes())
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    return tmp


def props_premium(short, max_px=1024):
    """Modelos de Poly Haven que nombran las escenas de un short premium, con texturas a ≤ `max_px`."""
    escena = short / "escenas.py"
    texto = escena.read_text(encoding="utf-8", errors="replace") if escena.is_file() else ""
    disponibles = _disponibles()
    ids = sorted(p for p in disponibles if re.search(rf"""["']{re.escape(p)}["']""", texto))
    faltan = sorted(set(re.findall(r"""prop\(\s*['"]([A-Za-z0-9_]+)['"]""", texto)) - set(disponibles))
    return _copiar_props(ids, disponibles, max_px, "cf_polyhaven_premium_"), ids, faltan


def agregar_skill(t, skill=SKILL):
    """Mete la carpeta del skill en el tar. Los .sh van con LF: un clon de git en Windows los deja con CRLF y bash se
    cae en la caja. El resto viaja byte a byte."""
    base, guiones = filtro(FUERA_SKILL), []

    def sin_sh(info):
        info = base(info)
        if info and info.isfile() and info.name.endswith(".sh"):
            guiones.append(info)
            return None
        return info

    t.add(skill, arcname="skill", filter=sin_sh)
    for info in guiones:
        datos = (skill / Path(info.name).relative_to("skill")).read_bytes().replace(b"\r\n", b"\n")
        info.size = len(datos)
        t.addfile(info, io.BytesIO(datos))


def props_polyhaven(max_px=256, short=None):
    """Props de Poly Haven del catálogo de low-poly (recursos/props_largo.json) que el alumno ya bajó, con texturas
    a ≤ `max_px` (el look PSX usa texturas Closest). Sin ellos la caja renderizaría cajas de color en vez de objetos.
    Devuelve (carpeta temporal, ids incluidos, ids que faltan).
    Esos props solo los carga blender/escena_largo.py (calco PSX largo): con `short`, si su escenas.py no llega a él,
    no viaja nada ni se avisa."""
    from plan_hash import _importados
    largo = SKILL / "blender" / "escena_largo.py"
    pendientes, vistos = [short / "escenas.py"] if short else [], set()
    while pendientes:
        f = pendientes.pop()
        if f not in vistos and f.is_file():
            vistos.add(f)
            pendientes += _importados(f, SKILL)
    catalogo = SKILL / "recursos" / "props_largo.json"
    if (short and largo.is_file() and largo not in vistos) or not catalogo.is_file():
        return None, [], []
    props = json.loads(catalogo.read_text(encoding="utf-8")).get("props", {})
    # Solo los que la escena nombra (un pino de Poly Haven pesa casi 1 GB y subirlo cuesta tiempo de caja).
    fuentes = [f for f in (SKILL / "blender").glob("*.py") if f.name.startswith(("escena", "sets_", "special_", "kit_lowpoly"))]
    fuentes += [f for f in vistos if short and f.is_relative_to(short)]
    escena = "\n".join(f.read_text(encoding="utf-8", errors="replace") for f in fuentes)
    ids = sorted({f["id"] for name, f in props.items() if f.get("id") and re.search(rf"""["']{re.escape(name)}["']""", escena)})
    disponibles = _disponibles()
    incluidos = [p for p in ids if p in disponibles]
    return _copiar_props(incluidos, disponibles, max_px, "cf_polyhaven_"), incluidos, [p for p in ids if p not in disponibles]


def props_polyhaven_doc(max_px=1024):
    """Props de Poly Haven que nombran las escenas del documental (blender/escenas_doc.py y kit_doc.py), con texturas a
    ≤ `max_px` (Cycles las ve de cerca). Sin ellos la caja dibujaría cajas en vez de muebles. Mismo contrato que props_polyhaven."""
    codigo = "\n".join((SKILL / "blender" / n).read_text(encoding="utf-8", errors="replace") for n in ("escenas_doc.py", "kit_doc.py"))
    disponibles = _disponibles()
    ids = sorted(p for p in disponibles if re.search(rf"""["']{re.escape(p)}["']""", codigo))
    pedidos = sorted(set(re.findall(r"""prop\(\s*['"]([A-Za-z0-9_]+)['"]""", codigo)))
    return _copiar_props(ids, disponibles, max_px, "cf_polyhaven_doc_"), ids, [p for p in pedidos if p not in disponibles]


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("slug")
    ap.add_argument("-o", "--out")
    ap.add_argument("--etapa", choices=ETAPAS, default="frames",
                    help="qué vas a correr en la caja: con clay el paquete lleva stills/ (por defecto: frames)")
    ap.add_argument("--forzar", action="store_true", help="sobrescribe el .tar si ya existe")
    ap.add_argument("--motor", choices=["cycles", "eevee"], help="motor del plan remoto")
    a = ap.parse_args()
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]*", a.slug):
        sys.exit("Slug inválido")
    short = Path.cwd() / "shorts" / a.slug
    if not short.is_dir():
        sys.exit(f"No existe {short} (corre esto desde tu carpeta de trabajo)")
    out = Path(a.out or f"{a.slug}_nube.tar")
    if out.exists():
        if not a.forzar:
            sys.exit(f"Ya existe {out}; usa --forzar para sobrescribirlo o -o <otro nombre> para conservar el anterior")
        out.unlink()
    if a.etapa == "clay" and not (short / "stills").is_dir():
        sys.exit(f"Para el clay faltan los stills: corre primero `studio.py stills {a.slug}` y `studio.py auditar {a.slug} --etapa stills`")
    meta_path = short / "meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
    motor = motor_nube(meta, a.motor)
    if meta.get("formato") == "3d-animado":
        if motor not in (None, "cycles"):
            sys.exit("3d-animado requiere --motor cycles")
        motor = "cycles"
    pro = meta.get("formato") == "cartoon" and meta.get("perfil") == "pro"
    if pro and a.etapa == "frames" and not (short / "mix.wav").is_file():
        sys.exit(f"Falta la mezcla: corre primero `studio.py audio {a.slug}` (la caja monta la película entera con ella)")
    plan = {"slug": a.slug, "motor": motor, "formato": meta.get("formato"), "perfil": meta.get("perfil"),
            "render": meta.get("render", {}), "estimacion": "studio.py estimar " + a.slug}
    sys.path.insert(0, str(SKILL / "setup"))
    from check import orden
    if meta.get("premium"):
        motor = "cycles"
        plan["motor"] = motor
        props, incluidos, faltan = props_premium(short)
        if faltan:
            shutil.rmtree(props, ignore_errors=True)
            sys.exit(f"Faltan modelos de Poly Haven: {', '.join(faltan)}. Bájalos con: {orden('setup/descargar_premium.py', '--polyhaven ' + ' '.join(faltan))}")
    elif meta.get("formato") == "3d-documental":
        props, incluidos, faltan = props_polyhaven_doc()
    else:
        props, incluidos, faltan = props_polyhaven(short=short.resolve()) if meta.get("formato") == "low-poly" else (None, [], [])
    if faltan:
        print(f"AVISO: {len(faltan)} props de Poly Haven sin bajar ({', '.join(faltan[:6])}{'…' if len(faltan) > 6 else ''}): "
              f"la caja dibujará cajas de color en su lugar. Bájalos con: {orden('setup/descargar_premium.py', '--polyhaven ' + ' '.join(faltan))}")
    try:
        with tarfile.open(out, "w") as t:
            agregar_skill(t, SKILL)
            if props:
                t.add(props, arcname="polyhaven")
            t.add(short, arcname=f"shorts/{a.slug}", filter=filtro(fuera_short(a.etapa) | ({"banco", "mix_stems", "clay"} if pro else set()), ("mix.wav", "voz.wav") if pro else ()))
            data = json.dumps(plan, ensure_ascii=False, indent=2).encode("utf-8")
            info = tarfile.TarInfo("render_plan.json")
            info.size = len(data)
            t.addfile(info, io.BytesIO(data))
    finally:
        if props:                       # copia temporal con las texturas reducidas: no se queda aunque el tar falle
            shutil.rmtree(props, ignore_errors=True)
    if props:
        print(f"Props de Poly Haven incluidos: {len(incluidos)} (texturas ≤ {1024 if meta.get('formato') == '3d-documental' or meta.get('premium') else 256} px)")
    md5 = hashlib.md5(out.read_bytes()).hexdigest()
    print(f"OK {out} {out.stat().st_size/1e6:.1f} MB md5 {md5}")


if __name__ == "__main__":
    main()
