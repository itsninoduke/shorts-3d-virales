#!/usr/bin/env python3
"""Alarga la voz unos pocos % para que la cola cuadre con la duración mínima del formato (W60).

Caso: el formato exige video ≥ 30 s y cola (silencio tras la última palabra) ≤ 1,5 s; una voz de 28,2 s con 1,76 s de
silencio no cumple las dos. En vez de rellenar con silencio o relajar el gate, la voz se ralentiza (ffmpeg `atempo`, mismo
tono) y `words.json` y `sfx_hits.json` se escalan igual. El máximo es 3 % (más se oye). Los originales quedan como
`voz_orig.wav`, `words_orig.json`, `sfx_hits_orig.json`; con ellos ya guardados, la siguiente corrida parte de los originales
(no se acumula).

Uso: estirar_voz.py <carpeta_short> [--duracion 30] [--cola 1.4] [--max-pct 3]
"""
import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")


def factor_necesario(fin_palabras: float, duracion: float, cola: float) -> float:
    """Factor (≥ 1) que lleva el fin de la última palabra a `duracion - cola`; 1.0 si ya cuadra."""
    objetivo = duracion - cola
    return max(1.0, objetivo / fin_palabras) if fin_palabras > 0 else 1.0


def _escala(lista, claves, f):
    for item in lista:
        for k in claves:
            if isinstance(item.get(k), (int, float)):
                item[k] = round(item[k] * f, 3)
    return lista


def estirar(short: Path, duracion: float = 30.0, cola: float = 1.4, max_pct: float = 3.0) -> dict:
    short = Path(short)
    for nombre in ("voz.wav", "words.json", "sfx_hits.json"):
        orig = short / nombre.replace(".", "_orig.", 1)
        if (short / nombre).is_file() and not orig.exists():
            shutil.copy2(short / nombre, orig)
    words = json.loads((short / "words_orig.json").read_text(encoding="utf-8"))
    fin = max(float(w.get("end", w.get("end_s", 0))) for w in words)
    f = factor_necesario(fin, duracion, cola)
    if f > 1 + max_pct / 100:
        raise SystemExit(f"FALLA: hay que alargar la voz {100 * (f - 1):.1f} % (tope {max_pct} %): vuelve a generar la voz o amplía el guion")
    res = {"factor": round(f, 5), "fin_original": round(fin, 3), "fin_nuevo": round(fin * f, 3)}
    if f == 1.0:
        for n in ("voz.wav", "words.json", "sfx_hits.json"):
            o = short / n.replace(".", "_orig.", 1)
            if o.is_file():
                shutil.copy2(o, short / n)
    else:
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(short / "voz_orig.wav"), "-filter:a", f"atempo={1 / f:.6f}", "-t", f"{duracion:.3f}",
                        str(short / "voz.wav")], check=True)
        (short / "voz_cut.wav").unlink(missing_ok=True)
        _escala(words, ("start", "end", "start_s", "end_s"), f)
        (short / "words.json").write_text(json.dumps(words, ensure_ascii=False, indent=1), encoding="utf-8")
        if (short / "sfx_hits_orig.json").is_file():
            hits = json.loads((short / "sfx_hits_orig.json").read_text(encoding="utf-8"))
            _escala(hits, ("time",), f)
            (short / "sfx_hits.json").write_text(json.dumps(hits, ensure_ascii=False, indent=1), encoding="utf-8")
    meta_p = short / "meta.json"
    if meta_p.is_file():
        meta = json.loads(meta_p.read_text(encoding="utf-8"))
        meta["voz_estirada"] = res
        meta_p.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    return res


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("short")
    ap.add_argument("--duracion", type=float, default=30.0, help="duración del video (s)")
    ap.add_argument("--cola", type=float, default=1.4, help="cola objetivo tras la última palabra (s)")
    ap.add_argument("--max-pct", type=float, default=3.0)
    a = ap.parse_args()
    print(json.dumps(estirar(Path(a.short), a.duracion, a.cola, a.max_pct), indent=1))


if __name__ == "__main__":
    sys.exit(main())
