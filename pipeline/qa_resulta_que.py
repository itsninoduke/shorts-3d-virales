#!/usr/bin/env python3
"""Gate del formato resulta-que sobre el video final y la carpeta del short."""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import qa_cifras  # noqa: E402
from pipeline.resulta_que import elegir, jurado, render, subida  # noqa: E402
from pipeline.resulta_que.comun import TARJETA_MAX, TARJETA_MIN, TOLERANCIA_TARJETA, leer  # noqa: E402
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")


def medir(video):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                        "format=duration,bit_rate:stream=codec_type,width,height,r_frame_rate,nb_frames", "-of", "json",
                        str(video)], capture_output=True, text=True, check=True, encoding="utf-8", errors="replace")
    d = json.loads(r.stdout)
    v = next(s for s in d["streams"] if s["codec_type"] == "video")
    a, b = v["r_frame_rate"].split("/")
    return {"w": v["width"], "h": v["height"], "fps": float(a) / float(b), "dur": float(d["format"]["duration"]),
            "mbits": int(d["format"]["bit_rate"]) / 1e6}


def pico(video):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(video), "-af", "loudnorm=print_format=json", "-f", "null",
                        "-"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    m = json.loads(r.stderr[r.stderr.rindex("{"):r.stderr.rindex("}") + 1])
    return float(m["input_i"]), float(m["input_tp"])


def negros(video):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(video), "-vf", "blackdetect=d=0.03:pix_th=0.10", "-an",
                        "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    return re.findall(r"black_start:\s*([\d.]+)", r.stderr)


def plan_cifras(base, guion, ts, palabras):
    """Lo que se lee en pantalla contra la tabla de cifras (2 fuentes)."""
    out = []
    for t in ts:
        texto = " ".join(u["texto"] for u in render.unidades(palabras, guion)
                         if t["t0"] - 0.01 <= u["s"] < t["t1"] - 0.01)
        cl = guion["clausulas"][t["clausula"] - 1]
        ids = sorted({i for c in guion["clausulas"] for i in c.get("cifras", [])}) if re.search(r"\d", texto) else []
        out.append({"n": t["n"], "voz": "", "pantalla": [texto], "cifras": cl.get("cifras") or ids})
    return out


def revisar(base, video):
    base, fallos, avisos = Path(base), [], []
    guion, ts, palabras = leer(base / "guion.json"), leer(base / "tarjetas.json"), leer(base / "palabras.json")
    m = medir(video)
    if (m["w"], m["h"]) != (1440, 2560):
        fallos.append(f"resolución {m['w']}x{m['h']} (1440x2560)")
    if abs(m["fps"] - 30) > 0.01:
        fallos.append(f"{m['fps']:.2f} fps (30)")
    if abs(m["dur"] - ts[-1]["t1"]) > 0.2:
        fallos.append(f"duración {m['dur']:.2f} s ≠ voz + 0,25 ({ts[-1]['t1']:.2f})")
    if not 30 <= m["dur"] <= 45:
        fallos.append(f"duración {m['dur']:.1f} s fuera de 30-45")
    if m["mbits"] > 24.5:
        fallos.append(f"{m['mbits']:.1f} Mbit/s (tope 24)")
    for t in ts:
        d = t["t1"] - t["t0"]
        if d > TARJETA_MAX + TOLERANCIA_TARJETA or d < TARJETA_MIN - 0.02:
            fallos.append(f"tarjeta {t['n']}: {d:.2f} s ({TARJETA_MIN}-{TARJETA_MAX})")
    if not 20 <= len(ts) <= 26:
        fallos.append(f"{len(ts)} tarjetas (20-23; hasta 26 si se partieron)")
    duros, av = elegir.chequear(base)
    fallos += duros
    avisos += av
    fallos += [f"tarjeta {n}: el jurado vio una MARCA y no cambió (cámbiala o recórtala y repite el jurado)"
               for n in jurado.marcas_sin_cambiar(base)]
    avisos.append("revisa hoja_final.jpg: ¿alguna tarjeta muestra un logo, marca gráfica o personaje de terceros? "
                  "Si sí, cámbiala o recórtala (formatos/resulta-que.md)")
    lufs, tp = pico(video)
    if abs(lufs + 17) > 1.5:
        fallos.append(f"{lufs:.1f} LUFS (-17 ± 1,5)")
    if tp > -1.2:
        fallos.append(f"pico real {tp:.1f} dBTP (≤ -1,5)")
    n = negros(video)
    if n:
        fallos.append(f"cuadros negros en {', '.join(n)} s")
    tel = base / "render" / "short_telefono.mp4"
    if not tel.is_file() or tel.stat().st_size >= 25_000_000:
        fallos.append("falta la copia para teléfono de menos de 25 MB")
    fallos += subida.titulos_validos(guion.get("titulos", []))
    sub = base / "subida.txt"
    texto = sub.read_text(encoding="utf-8") if sub.is_file() else ""
    if not texto:
        fallos.append("falta subida.txt")
    for linea in subida.creditos(base):
        if linea not in texto:
            fallos.append("falta un crédito en subida.txt")
    tabla = leer(base / "cifras.json", [])
    fallos += qa_cifras.revisar(plan_cifras(base, guion, ts, palabras), tabla)
    fuentes = base / "fuentes.txt"
    if len(re.findall(r"https?://", fuentes.read_text(encoding="utf-8") if fuentes.is_file() else "")) < 2:
        fallos.append("fuentes.txt necesita al menos 2 URL leídas")
    return fallos, avisos


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("video", type=Path)
    p.add_argument("--short", type=Path, required=True)
    p.add_argument("--json", action="store_true")
    a = p.parse_args(argv)
    try:
        fallos, avisos = revisar(a.short, a.video)
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
        fallos, avisos = [f"no se pudo revisar: {exc}"], []
    print(json.dumps({"gate": "qa_resulta_que", "passed": not fallos, "errors": fallos, "warnings": avisos},
                     ensure_ascii=False, indent=1))
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())
