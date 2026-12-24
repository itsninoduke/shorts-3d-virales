#!/usr/bin/env python3
"""Parte el resultado de frames de una caja en .tar de <= 400 MB (W60).

El hueco de `media_upload` rechaza con 413 los archivos grandes (medido: 443 MB sube, 576 MB no; W21 vio fallos desde
~0,8 GB). Cada parte lleva planos completos (sus cuadros y la entrada de su sello en frames/render.json), así que cada
parte se recibe sola con `studio.py recibir` y los sellos se funden. La primera parte lleva tiempos y poses de cámara.

  partir_frames.py <carpeta_short> <salida> [--max-mb 400]   escribe <salida>/<slug>_frames_pN.tar y lista los nombres
"""
import argparse
import json
import subprocess
import sys
import tarfile
from pathlib import Path
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

MAX_MB = 400


def grupos(tamanos, maximo):
    """tamanos {plano: bytes} en orden → lista de listas de planos; cada grupo ≤ maximo (un plano solo puede pasarse)."""
    out, actual, suma = [], [], 0
    for k, b in tamanos.items():
        if actual and suma + b > maximo:
            out.append(actual)
            actual, suma = [], 0
        actual.append(k)
        suma += b
    if actual:
        out.append(actual)
    return out


def partir(short_dir, salida, max_mb=MAX_MB):
    short_dir, salida = Path(short_dir), Path(salida)
    salida.mkdir(parents=True, exist_ok=True)
    shots = json.loads((short_dir / "shots.json").read_text(encoding="utf-8"))
    sello = json.loads((short_dir / "frames" / "render.json").read_text(encoding="utf-8"))
    marcados = sello.get("shots", {})
    frames, tam = {}, {}
    for i, s in enumerate(shots):
        k = str(s.get("id", i + 1))
        if k not in marcados:
            continue
        lista = [short_dir / "frames" / f"frame_{n:04d}.png" for n in range(int(s["start_frame"]), int(s["end_frame"]) + 1)]
        lista = [f for f in lista if f.is_file()]
        frames[k] = lista
        tam[k] = sum(f.stat().st_size for f in lista)
    nombres = []
    for n, g in enumerate(grupos(tam, max_mb * 1024 * 1024), 1):
        nombre = salida / f"{short_dir.name}_frames_p{n}.tar"
        sub = {"shots": {k: marcados[k] for k in g}}
        for extra in ("nube",):
            if extra in sello:
                sub[extra] = sello[extra]
        tmp = salida / f"render_p{n}.json"
        tmp.write_text(json.dumps(sub, indent=2), encoding="utf-8")
        with tarfile.open(nombre, "w") as t:
            t.add(tmp, arcname="frames/render.json")
            for k in g:
                for f in frames[k]:
                    t.add(f, arcname=f"frames/{f.name}")
            if n == 1:
                # solo tiempos_frames.json: un tiempos_stills.json de otra etapa hace que `recibir` rechace la parte
                for extra in (short_dir / "tiempos_frames.json", short_dir / "camara.json", short_dir / "camara_poses.json", short_dir / "carteles.json"):
                    if extra.is_file():
                        t.add(extra, arcname=extra.name)
        tmp.unlink()
        nombres.append(str(nombre))
    return nombres


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("short_dir")
    ap.add_argument("salida")
    ap.add_argument("--max-mb", type=int, default=MAX_MB)
    a = ap.parse_args()
    for n in partir(a.short_dir, a.salida, a.max_mb):
        print(n)
    return 0


if __name__ == "__main__":
    sys.exit(main())
