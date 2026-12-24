"""clay: prueba de movimiento en arcilla (540x960, pocas muestras) -> clay.mp4 con voz y subtítulos (W05)."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from despierto import despierto
from ffmpeg_ruta import preparar, ruta_filtro

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent
RES = (540, 960)
MUESTRAS = 2
SIN_CLAY = ("3d-documental", "miniatura", "micro-historia-3d", "micro-drama-cine")

# Movimiento del clay. La receta del formato informacional no da una cifra de movimiento por plano (el gate 4
# habla de "alguien > 5 % del alto quieto", que exige seguir a cada actor en la escena, no solo el video). Medimos
# entonces algo que se puede comprobar sobre los cuadros: fracción de píxeles que cambian entre el primer y el último
# cuadro del plano (canal máximo, diferencia > UMBRAL_PIXEL/255). Un plano vivo (cámara o sujeto) cambia bastante más
# del 3 %; uno congelado queda en ~0 %. Es independiente de la resolución y no necesita datos de la escena.
UMBRAL_MOV_PCT = 3.0
UMBRAL_PIXEL = 12
MAX_RONDAS = 3          # rondas de clay por plano (el modo clay de la referencia permite hasta 3)
SELLO_STILLS = "stills_review.ok"


# ------------------------------------------------------------------ puerta de revisión de stills
def _hash_stills(short):
    short = Path(short)
    sts = sorted(list((short / "stills").glob("*.png")) + list((short / "stills").glob("*.jpg")))
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sts}


def sellar_stills(short, ronda=None):
    """Lo escribe el gate de `auditar --etapa stills` al PASAR: huella de cada still revisado."""
    short = Path(short)
    data = {"stills": _hash_stills(short), "ronda": ronda, "fecha": time.strftime("%Y-%m-%dT%H:%M:%S")}
    (short / SELLO_STILLS).write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    return data


def puerta_stills(short):
    """El clay se niega sin revisión de stills vigente: falta el sello o algún still cambió después de revisarlo."""
    short = Path(short)
    sello = short / SELLO_STILLS
    if not sello.is_file():
        raise ValueError(f"el clay se niega a correr sin revisión de stills: pasa `studio.py auditar {short.name} --etapa stills` "
                         f"(revisor y --gate) hasta que dé PASA; eso crea {SELLO_STILLS}")
    try:
        revisados = json.loads(sello.read_text(encoding="utf-8")).get("stills", {})
    except (OSError, ValueError):
        raise ValueError(f"{SELLO_STILLS} ilegible: repite la revisión de stills")
    actuales = _hash_stills(short)
    if not actuales:
        raise ValueError("no hay stills/ que revisar antes del clay")
    cambiados = sorted(n for n in actuales if revisados.get(n) != actuales[n])
    faltan = sorted(set(revisados) - set(actuales))
    if cambiados or faltan:
        raise ValueError("stills distintos a los revisados (" + ", ".join(cambiados + faltan)[:120] +
                         "): repite la revisión de stills antes del clay")
    return True


# ------------------------------------------------------------------ rondas y medida de movimiento
def _ruta_rondas(short):
    return Path(short) / "clay" / "rondas.json"


def cargar_rondas(short):
    r = _ruta_rondas(short)
    return json.loads(r.read_text(encoding="utf-8")) if r.is_file() else {}


def anotar_rondas(short, ids):
    """Cuenta una ronda de clay por plano. Un plano que ya usó MAX_RONDAS no se vuelve a renderizar."""
    estado = cargar_rondas(short)
    topados = [i for i in ids if estado.get(str(i), {}).get("rondas", 0) >= MAX_RONDAS]
    if topados:
        raise ValueError(f"planos {topados} ya usaron {MAX_RONDAS} rondas de clay: déjalos como están y anota el motivo "
                         "(`clay --motivo \"...\" --shots N`)")
    for i in ids:
        e = estado.setdefault(str(i), {"rondas": 0, "historial": []})
        e["rondas"] += 1
    _ruta_rondas(short).parent.mkdir(parents=True, exist_ok=True)
    _ruta_rondas(short).write_text(json.dumps(estado, ensure_ascii=False, indent=1), encoding="utf-8")
    return estado


def anotar_motivo(short, ids, motivo):
    estado = cargar_rondas(short)
    for i in ids:
        estado.setdefault(str(i), {"rondas": 0, "historial": []})["motivo"] = motivo
    _ruta_rondas(short).parent.mkdir(parents=True, exist_ok=True)
    _ruta_rondas(short).write_text(json.dumps(estado, ensure_ascii=False, indent=1), encoding="utf-8")
    escribir_gate(short)


def medir_planos(short, ids=None, umbral=UMBRAL_MOV_PCT):
    """[{plano, pixeles_cambiados_pct, ok}] entre el primer y el último cuadro de cada plano en clay/frames."""
    import numpy as np
    from PIL import Image
    short = Path(short)
    idx = {int(p.stem.split("_")[1]): p for p in (short / "clay" / "frames").glob("frame_*.png")}
    shots = json.loads((short / "shots.json").read_text(encoding="utf-8"))
    out = []
    for n, s in enumerate(shots, 1):
        sid = int(s.get("id", n))
        if ids is not None and sid not in ids:
            continue
        a, b = s.get("start_frame"), s.get("end_frame")
        if a not in idx or b not in idx:
            out.append({"plano": sid, "pixeles_cambiados_pct": None, "ok": False, "nota": "faltan cuadros"})
            continue
        d = np.abs(np.asarray(Image.open(idx[a]).convert("RGB"), int) - np.asarray(Image.open(idx[b]).convert("RGB"), int))
        pct = float((d.max(axis=2) > UMBRAL_PIXEL).mean() * 100)
        out.append({"plano": sid, "pixeles_cambiados_pct": round(pct, 2), "ok": pct >= umbral})
    return out


def escribir_gate(short):
    """.gates/clay.json (lo pide el render de formatos con `clay` en sus gates): todos los planos con movimiento
    suficiente en su última medida, o con el tope de rondas usado y el motivo anotado."""
    estado = cargar_rondas(short)
    errores = []
    for sid, e in sorted(estado.items(), key=lambda kv: int(kv[0])):
        ult = (e.get("historial") or [None])[-1]
        if ult is None:
            errores.append(f"plano {sid}: sin medida de movimiento")
        elif not ult["ok"] and not (e.get("rondas", 0) >= MAX_RONDAS and e.get("motivo")):
            errores.append(f"plano {sid}: movimiento {ult['pixeles_cambiados_pct']} % < {UMBRAL_MOV_PCT:g} %")
    if not estado:
        errores.append("clay sin rondas registradas")
    gates = Path(short) / ".gates"
    gates.mkdir(exist_ok=True)
    res = {"gate": "clay", "passed": not errores, "errors": errores}
    (gates / "clay.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    return res


def registrar_medidas(short, medidas):
    estado = cargar_rondas(short)
    for m in medidas:
        e = estado.setdefault(str(m["plano"]), {"rondas": 0, "historial": []})
        e["historial"].append({"ronda": e["rondas"], "pixeles_cambiados_pct": m["pixeles_cambiados_pct"], "ok": m["ok"]})
    _ruta_rondas(short).parent.mkdir(parents=True, exist_ok=True)
    _ruta_rondas(short).write_text(json.dumps(estado, ensure_ascii=False, indent=1), encoding="utf-8")
    return estado


def ids_planos(short):
    shots = json.loads((Path(short) / "shots.json").read_text(encoding="utf-8"))
    return [int(s.get("id", i + 1)) for i, s in enumerate(shots)]


def comando_plano(blender, blend, short, sid, out, fps, fmt, estilo="actual"):
    """Línea de Blender para un plano en arcilla: etapa_clay.py antes de build_shots.py."""
    launch = [blender, "-b", "--factory-startup"] if fmt == "cartoon" else [blender, "-b", str(blend)]
    return launch + ["--python-exit-code", "1", "-P", str(SKILL / "blender" / "etapa_clay.py"),
                     "-P", str(SKILL / "blender" / "build_shots.py"), "--",
                     "--short", str(short), "--shot", str(sid), "--mode", "frames", "--out", str(out),
                     "--res", str(RES[0]), str(RES[1]), "--fps", str(fps), "--samples", str(MUESTRAS),
                     "--engine", "EEVEE", "--estilo", estilo, "--format", fmt]


def audio_de(short):
    short = Path(short)
    for n in ("mix.wav", "voz_cut.wav", "voz.wav"):
        if (short / n).is_file():
            return short / n
    return None


def ensamblar(short, frames_dir, fps, salida=None):
    """frames -> clay.mp4 con voz y subtítulos (si ffmpeg trae libass). Devuelve la ruta."""
    short = Path(short)
    salida = Path(salida or short / "clay.mp4")
    preparar()
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise ValueError("falta ffmpeg")
    frames = sorted(Path(frames_dir).glob("frame_*.png"))
    if not frames:
        raise ValueError(f"no hay frames en {frames_dir}")
    base = [ffmpeg, "-y", "-loglevel", "error", "-framerate", str(fps), "-start_number", frames[0].stem.split("_")[1],
            "-i", str(Path(frames_dir) / "frame_%04d.png")]
    audio = audio_de(short)
    if audio:
        base += ["-i", str(audio)]
    vf = f"scale={RES[0]}:{RES[1]}:flags=neighbor,format=yuv420p"
    subs = short / "subs.srt"
    intentos = []
    if subs.is_file():
        intentos.append(vf + f",subtitles={ruta_filtro(subs)}")
    intentos.append(vf)
    ultimo = ""
    for filtro in intentos:
        cmd = base + ["-vf", filtro, "-c:v", "libx264", "-crf", "26", "-preset", "fast", "-r", str(fps)]
        cmd += ["-c:a", "aac", "-shortest"] if audio else []
        cmd += [str(salida)]
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode == 0:
            return salida, ("con subtítulos" if "subtitles" in filtro else "sin subtítulos (ffmpeg sin libass)")
        ultimo = r.stderr[-300:]
    raise ValueError("ffmpeg falló: " + ultimo)


def render_clay(short, fmt, blend, blender, fps, shots="all", estilo="actual", dry_run=False):
    short = Path(short)
    ids = ids_planos(short)
    if shots != "all":
        want = {int(x) for x in shots.split(",") if x.strip()}
        ids = [i for i in ids if i in want]
    out = short / "clay" / "frames"
    comandos = [comando_plano(blender, blend, short, sid, out, fps, fmt, estilo) for sid in ids]
    if dry_run:
        return comandos
    puerta_stills(short)
    anotar_rondas(short, ids)
    if shots == "all" and out.is_dir():
        for old in out.glob("*.png"):
            old.unlink()
    out.mkdir(parents=True, exist_ok=True)
    fails = []
    for sid, cmd in zip(ids, comandos):
        if sys.platform == "darwin" and shutil.which("caffeinate"):
            cmd = ["caffeinate", "-i"] + cmd
        t0 = time.time()
        with despierto():
            p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        ok = p.returncode == 0 and f"PLANO_OK {sid}" in p.stdout + p.stderr
        print(f"  clay plano {sid:2d}: {'OK' if ok else 'FALLA'} en {time.time() - t0:.1f}s")
        if not ok:
            fails.append(sid)
    try:
        medidas = medir_planos(short, set(ids))
        registrar_medidas(short, medidas)
        escribir_gate(short)
        for m in medidas:
            if not m["ok"]:
                rondas = cargar_rondas(short).get(str(m["plano"]), {}).get("rondas", 0)
                quedan = MAX_RONDAS - rondas
                print(f"  clay plano {m['plano']:2d}: movimiento {m['pixeles_cambiados_pct']} % < {UMBRAL_MOV_PCT:g} % "
                      f"(ronda {rondas}/{MAX_RONDAS}; " + (f"corrige el plano y repite, quedan {quedan})" if quedan else "tope: anota el motivo)"))
    except (OSError, ValueError, ImportError) as exc:
        print(f"  clay: no se pudo medir el movimiento ({exc})")
    return fails
