#!/usr/bin/env python3
"""Genera los SFX propios ampliados (W06) con ffmpeg: tonos y ruido sintetizados, sin terceros.

Licencia: propia, dedicada a CC0-1.0 (sin crédito). Uso: python3 sfx-generar.py [--forzar]
Escribe en sfx-cc0/<carpeta>/<nombre>.wav (48 kHz mono) y actualiza sfx_list.json.
"""
import json
import subprocess
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
BASE = AQUI / "sfx-cc0"

# nombre -> (tag, expresión lavfi, duración s)
RECETAS = {
    "transiciones/whoosh_03": ("whoosh", "anoisesrc=d=0.35:c=pink:a=0.6,highpass=f=400,lowpass=f=4000,afade=t=in:d=0.15,afade=t=out:st=0.15:d=0.2", 0.35),
    "transiciones/swipe_01": ("swipe", "anoisesrc=d=0.22:c=white:a=0.5,bandpass=f=3000:w=2000,afade=t=in:d=0.04,afade=t=out:st=0.08:d=0.14", 0.22),
    "transiciones/riser_01": ("riser", "aevalsrc='0.4*sin(2*PI*(200+900*t*t/2.5)*t)*t/2.5':d=2.5:s=48000,afade=t=out:st=2.3:d=0.2", 2.5),
    "transiciones/drop_01": ("drop", "aevalsrc='0.6*sin(2*PI*(500-420*t/0.8)*t)*exp(-3*t)':d=0.8:s=48000", 0.8),
    "ui/boing_01": ("boing", "aevalsrc='0.6*sin(2*PI*(300+200*sin(2*PI*8*t))*t)*exp(-4*t)':d=0.6:s=48000", 0.6),
    "ui/error_01": ("error", "aevalsrc='0.4*(sin(2*PI*150*t)+sin(2*PI*158*t))*exp(-2.5*t)':d=0.45:s=48000", 0.45),
    "ui/coin_01": ("coin", "aevalsrc='0.4*sin(2*PI*988*t)*lt(t,0.08)+0.4*sin(2*PI*1319*t)*gte(t,0.08)*exp(-6*(t-0.08))':d=0.5:s=48000", 0.5),
    "ui/typing_01": ("typing", "anoisesrc=d=0.9:c=white:a=0.5,bandpass=f=2500:w=1500,tremolo=f=14:d=1,afade=t=out:st=0.7:d=0.2", 0.9),
    "ui/shutter_01": ("shutter", "anoisesrc=d=0.14:c=white:a=0.7,bandpass=f=2200:w=1800,tremolo=f=30:d=0.9,afade=t=out:st=0.08:d=0.06", 0.14),
    "musical/laser_01": ("laser", "aevalsrc='0.5*sin(2*PI*(2400-2000*t/0.3)*t)*exp(-4*t)':d=0.3:s=48000", 0.3),
    "musical/glitch_01": ("glitch", "anoisesrc=d=0.4:c=white:a=0.6,aeval='val(0)*gt(sin(2*PI*40*t),0)':c=same,bandpass=f=1800:w=2500,afade=t=out:st=0.3:d=0.1", 0.4),
    "musical/alarm_01": ("alarm", "aevalsrc='0.4*sin(2*PI*(700+300*gt(sin(2*PI*3*t),0))*t)':d=1.2:s=48000,afade=t=out:st=1.0:d=0.2", 1.2),
    "musical/static_01": ("static", "anoisesrc=d=1.0:c=white:a=0.4,highpass=f=800,afade=t=in:d=0.1,afade=t=out:st=0.8:d=0.2", 1.0),
    "foley/bonk_01": ("bonk", "aevalsrc='0.7*sin(2*PI*(180-100*t/0.2)*t)*exp(-14*t)':d=0.25:s=48000", 0.25),
    "foley/footstep_01": ("footstep", "anoisesrc=d=0.15:c=brown:a=0.9,lowpass=f=600,afade=t=out:st=0.04:d=0.1", 0.15),
    "foley/door_creak_01": ("creak", "aevalsrc='0.35*sin(2*PI*(220+60*sin(2*PI*5*t))*t)*(0.5+0.5*sin(2*PI*17*t))':d=1.1:s=48000,afade=t=out:st=0.9:d=0.2", 1.1),
    "foley/sneeze_01": ("sneeze", "anoisesrc=d=0.5:c=white:a=0.6,bandpass=f=1800:w=1500,afade=t=in:d=0.25,afade=t=out:st=0.28:d=0.2", 0.5),
    "foley/click_wood_01": ("knock", "aevalsrc='0.7*sin(2*PI*300*t)*exp(-30*t)':d=0.12:s=48000", 0.12),
    "musical/bell_01": ("bell", "aevalsrc='0.4*sin(2*PI*880*t)*exp(-3*t)+0.2*sin(2*PI*1760*t)*exp(-5*t)':d=1.5:s=48000", 1.5),
}


def generar(forzar=False):
    lista = json.loads((BASE / "sfx_list.json").read_text(encoding="utf-8"))
    cats = lista["categories"]
    existentes = {x["file"] for v in cats.values() for x in v}
    nuevos = 0
    for nombre, (tag, expr, dur) in RECETAS.items():
        ruta = BASE / f"{nombre}.wav"
        ruta.parent.mkdir(parents=True, exist_ok=True)
        if forzar or not ruta.exists():
            r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", expr,
                                "-ar", "48000", "-ac", "1", "-af", "alimiter=limit=0.7", str(ruta)],
                               capture_output=True, text=True)
            if r.returncode:
                sys.exit(f"ffmpeg falló en {nombre}: {r.stderr[-300:]}")
        rel = f"{nombre}.wav"
        if rel not in existentes:
            cats.setdefault(rel.split("/")[0], []).append(
                {"file": rel, "tag": tag, "dur_s": dur, "licencia": "propio"})
            nuevos += 1
    lista["total_clips"] = sum(len(v) for v in cats.values())
    lista["version"] = "1.2"
    (BASE / "sfx_list.json").write_text(json.dumps(lista, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{len(RECETAS)} recetas, {nuevos} nuevas en sfx_list.json (total {lista['total_clips']})")


if __name__ == "__main__":
    generar("--forzar" in sys.argv)
