"""Comando recibir (W53): mete en shorts/<slug>/ lo que devolvió la caja de la nube SIN saltarse ningún gate.

El render de la caja (`cloud_box.sh`) corre `studio.py render`, que deja el sello `frames/render.json` dentro de
`<slug>_frames.tar`. Aquí se comprueba ese sello (todos los planos, ninguno con --force ni en modo rápido) y se
anota de dónde vino. Después el short sigue el camino normal: `audio` → `armar` → `qa` → `final` (finish_gate),
exactamente igual que con el render local. Un `.tar` sin sello (p. ej. de un script propio de caja) se rechaza.
"""
import json
import sys
import tarfile
import tempfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

LEGACY_HANDLER = "cmd_recibir"
# Qué carpetas/archivos puede traer cada modo de cloud_box.sh (nada más se extrae).
PERMITIDO = {
    "frames": {"frames", "tiempos_frames.json", "camara.json", "camara_poses.json", "carteles.json"},
    "stills": {"stills", "tiempos_stills.json", "camara.json"},
    "clay": {"clay", "clay.mp4", "tiempos_clay.json"},
}


def register(sub, studio):
    p = sub.add_parser("recibir", help="Recibe el resultado de la caja de la nube y comprueba el sello de render")
    p.add_argument("slug")
    p.add_argument("tar", help="<slug>_frames.tar (o _stills.tar / _clay.tar) que subió cloud_box.sh")
    p.add_argument("--modo", choices=sorted(PERMITIDO), default="frames")
    p.add_argument("--limpiar", action="store_true",
                   help="frames: borra antes los cuadros y el sello locales (usa esto con la corrida completa)")
    p.add_argument("--final", action="store_true",
                   help="frames: encadena armar → qa → final (el mismo finish_gate) si ya hay mix.wav")
    p.set_defaults(handler=studio.cmd_recibir)


def _miembros_seguros(tf, modo):
    """Solo archivos regulares y carpetas dentro de lo permitido; ni rutas absolutas, ni `..`, ni enlaces."""
    out = []
    for m in tf.getmembers():
        ruta = PurePosixPath(m.name)
        if ruta.is_absolute() or ".." in ruta.parts:
            raise ValueError(f"El .tar trae una ruta peligrosa: {m.name}")
        if not (m.isfile() or m.isdir()):
            raise ValueError(f"El .tar trae algo que no es archivo ni carpeta: {m.name}")
        if ruta.parts and ruta.parts[0] not in PERMITIDO[modo] and ruta.parts[0] != ".":
            raise ValueError(f"El .tar trae {m.name}, que no es de la corrida «{modo}»")
        out.append(m)
    return out


def _validar_sello(sello, ids_locales):
    """Errores del sello que vino de la caja; la misma exigencia que finish_gate.check_render."""
    shots = sello.get("shots") or {}
    if not shots:
        return ["frames/render.json no trae ningún plano sellado"]
    errs = []
    forzados = sorted(k for k, v in shots.items() if v.get("forzado"))
    if forzados:
        errs.append(f"planos renderizados con --force/--prueba (sin gates): {', '.join(forzados)}")
    rapidos = sorted(k for k, v in shots.items() if v.get("modo") == "rapido")
    if rapidos:
        errs.append(f"planos en modo rápido (borrador): {', '.join(rapidos)}")
    ajenos = sorted(set(shots) - set(ids_locales))
    if ajenos:
        errs.append(f"planos que no existen en shots.json de este short: {', '.join(ajenos)}")
    return errs


def run(args, studio):
    d = studio.slug_dir(args.slug)
    if not (d / "meta.json").is_file():
        sys.exit(f"No existe {d}: corre esto desde tu carpeta de trabajo")
    tar_path = Path(args.tar)
    if not tar_path.is_file():
        sys.exit(f"No existe {tar_path}")
    modo = args.modo
    try:
        with tarfile.open(tar_path) as tf, tempfile.TemporaryDirectory() as tmp:
            miembros = _miembros_seguros(tf, modo)
            sello = None
            if modo == "frames":
                try:
                    sello = json.loads(tf.extractfile("frames/render.json").read().decode("utf-8"))
                except (KeyError, AttributeError, ValueError):
                    raise ValueError(
                        "El .tar no trae frames/render.json: ese render NO pasó por `studio.py render` (gates, aprobación "
                        "y sello). Relánzalo con cloud_box.sh --modo frames (no uses un script propio de caja)")
                shots_path = d / "shots.json"
                ids = [str(s.get("id", i + 1)) for i, s in enumerate(json.loads(shots_path.read_text(encoding="utf-8")))] \
                    if shots_path.is_file() else []
                errs = _validar_sello(sello, ids)
                if errs:
                    raise ValueError("; ".join(errs))
            tf.extractall(tmp, members=miembros)
            origen = Path(tmp)
            if modo == "frames":
                _meter_frames(d, origen, sello, tar_path.name, args.limpiar)
            else:
                import shutil
                for nombre in PERMITIDO[modo]:
                    src = origen / nombre
                    dst = d / nombre
                    if src.is_dir():
                        shutil.copytree(src, dst, dirs_exist_ok=True)
                    elif src.is_file() and nombre == "camara.json":
                        _fundir_camara(dst, src)
                    elif src.is_file():
                        shutil.copy2(src, dst)
    except (tarfile.TarError, ValueError) as exc:
        sys.exit(f"FALLA: {exc}")
    studio.mark_time(args.slug, f"nube_{modo}_recibido")
    if modo != "frames":
        print(f"Recibido {modo} en {d}")
        return
    ids_locales = [str(s.get("id", i + 1)) for i, s in enumerate(json.loads((d / "shots.json").read_text(encoding="utf-8")))]
    stamp_path = d / "frames" / studio.RENDER_STAMP
    stamp_data = json.loads(stamp_path.read_text(encoding="utf-8"))
    sellados = stamp_data.get("shots", {})
    # W56: un sello de caja antigua no trae la huella del plano; se toma del plan vigente AL RECIBIR (antes de tocarlo).
    import plan_hash
    planos = {str(s.get("id", i + 1)): s for i, s in enumerate(json.loads((d / "shots.json").read_text(encoding="utf-8")))}
    for k, v in sellados.items():
        if "plano" not in v and k in planos:
            v["plano"] = plan_hash.shot_hash(planos[k])
            v["plano_origen"] = "recibido"
    stamp_path.write_text(json.dumps(stamp_data, indent=2), encoding="utf-8")
    faltan = [i for i in ids_locales if i not in sellados]
    huecos = cuadros_que_faltan(d)
    if huecos:
        todos = sorted(c for v in huecos.values() for c in v)
        detalle = "; ".join(f"plano {k}: {', '.join(map(str, v))}" for k, v in huecos.items())
        sys.exit(f"FALLA: faltan {len(todos)} cuadro(s) dentro del rango del plan ({detalle}). No se rellenan copiando el vecino. "
                 f"Re-renderízalos en la caja: cloud_box.sh ... {','.join(huecos)} --modo frames --cuadros {','.join(map(str, todos))} "
                 f"(o studio.py render {args.slug} --shots {','.join(huecos)} --cuadros {','.join(map(str, todos))}) y vuelve a recibir")
    import finish_gate
    for e in finish_gate.check_render(d, None):
        if not (e.startswith("planos sin renderizar") and faltan):   # los que faltan ya se avisan abajo
            print(f"AVISO: {e}")
    print(f"Recibidos {len(list((d / 'frames').glob('*.png')))} cuadros; sello de render: {len(sellados)}/{len(ids_locales)} planos"
          + (f" (faltan {', '.join(faltan)}: recibe las otras cajas)" if faltan else ""))
    if args.final:
        if faltan:
            sys.exit(f"FALLA: faltan planos sellados ({', '.join(faltan)}); no se encadena final")
        if not (d / "mix.wav").is_file():
            sys.exit("FALLA: falta mix.wav; corre primero `studio.py audio " + args.slug + "`")
        for paso in ("armar", "qa", "final"):
            rc = studio.run_script("studio.py", [paso, args.slug], cwd=Path.cwd())
            if rc != 0:
                sys.exit(rc)
        print("Listo: finish_gate en verde, igual que con el render local")
    else:
        print(f"Siguiente: studio.py audio {args.slug} → armar → qa → final (el mismo finish_gate que el render local)")


def cuadros_que_faltan(d, ids=None):
    """Cuadros esperados por el plan (start_frame..end_frame de cada plano SELLADO) que no hay en frames/.

    Devuelve {id_plano: [numeros_de_cuadro]}. El número es el del nombre del archivo (frame_1081.png o 1081.png).
    Un plano sin start_frame/end_frame en shots.json no se comprueba. Nunca se rellena copiando un vecino."""
    import re
    frames = d / "frames"
    hay = set()
    for png in frames.glob("*.png"):
        m = re.search(r"(\d+)$", png.stem)
        if m:
            hay.add(int(m.group(1)))
    try:
        sello = json.loads((frames / "render.json").read_text(encoding="utf-8")).get("shots", {})
        planos = json.loads((d / "shots.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    faltan = {}
    for i, s in enumerate(planos):
        k = str(s.get("id", i + 1))
        if k not in sello or (ids is not None and k not in ids):
            continue
        if "start_frame" not in s or "end_frame" not in s:
            continue
        falta = [f for f in range(int(s["start_frame"]), int(s["end_frame"]) + 1) if f not in hay]
        if falta:
            faltan[k] = falta
    return faltan


def _meter_frames(d, origen, sello, nombre_tar, limpiar):
    import shutil
    frames = d / "frames"
    if limpiar and frames.is_dir():
        for viejo in frames.glob("*.png"):
            viejo.unlink()
        (frames / "render.json").unlink(missing_ok=True)
    frames.mkdir(exist_ok=True)
    for png in (origen / "frames").glob("*.png"):
        shutil.copy2(png, frames / png.name)
    local = {}
    if (frames / "render.json").is_file():
        try:
            local = json.loads((frames / "render.json").read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            local = {}
    ahora = datetime.now(timezone.utc).isoformat()
    shots = local.setdefault("shots", {})
    for k, v in sello["shots"].items():
        shots[k] = {**v, "nube": {"tar": nombre_tar, "recibido": ahora}}
    local["nube"] = {"ultimo_tar": nombre_tar, "recibido": ahora}
    (frames / "render.json").write_text(json.dumps(local, indent=2), encoding="utf-8")
    if (origen / "tiempos_frames.json").is_file():
        shutil.copy2(origen / "tiempos_frames.json", d / "tiempos_frames.json")
    if (origen / "camara.json").is_file():       # W60: poses de cámara por plano (qa_camara); se funden con las de otras cajas
        _fundir_camara(d / "camara.json", origen / "camara.json")
    if (origen / "carteles.json").is_file():     # cartoon: dónde hay carteles en pantalla (los subtítulos los esquivan)
        _fundir_carteles(d / "carteles.json", origen / "carteles.json")
    if (origen / "camara_poses.json").is_file():  # W60: 3d-animado escribe {plano: poses} en camara_poses.json; qa_camara lee camara.json
        _fundir_poses(d, origen / "camara_poses.json")   # va después: las poses nuevas ganan a un camara.json viejo del paquete


def _fundir_carteles(destino, nuevo):
    """carteles.json = {"planos": {id: {cuadro: rects}}}: se suman por plano, el plano recién traído gana."""
    planos = {}
    for ruta in (destino, nuevo):
        if ruta.is_file():
            try:
                planos.update(json.loads(ruta.read_text(encoding="utf-8")).get("planos") or {})
            except json.JSONDecodeError:
                pass
    destino.write_text(json.dumps({"planos": planos}), encoding="utf-8")


def _fundir_camara(destino, nuevo):
    """camara.json = {"fps": n, "planos": {id: poses}}: cada caja trae sus planos; se suman, no se pisan."""
    traido = json.loads(nuevo.read_text(encoding="utf-8"))
    actual = {}
    if destino.is_file():
        try:
            actual = json.loads(destino.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            actual = {}
    planos = dict(actual.get("planos") or {})
    planos.update(traido.get("planos") or {})
    destino.write_text(json.dumps({"fps": traido.get("fps", actual.get("fps")), "planos": planos}), encoding="utf-8")


def _fundir_poses(d, nuevo, fps=30):
    """camara_poses.json ({plano: poses}) de varias cajas se suma; camara.json = {"fps", "planos"} se deriva de la suma."""
    traido = json.loads(nuevo.read_text(encoding="utf-8"))
    ruta = d / "camara_poses.json"
    actual = {}
    if ruta.is_file():
        try:
            actual = json.loads(ruta.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            actual = {}
    actual.update({str(k): v for k, v in traido.items()})
    ruta.write_text(json.dumps(actual), encoding="utf-8")
    cj = d / "camara.json"
    previo = {}
    if cj.is_file():
        try:
            previo = json.loads(cj.read_text(encoding="utf-8")).get("planos", {})
        except json.JSONDecodeError:
            previo = {}
    previo.update(actual)
    cj.write_text(json.dumps({"fps": fps, "planos": previo}), encoding="utf-8")
