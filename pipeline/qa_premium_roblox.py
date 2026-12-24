#!/usr/bin/env python3
"""Gate del modo premium de roblox: cámara siempre en movimiento, héroe legible y color dentro de rango.

qa_premium_roblox.py <short> [--video final.mp4] [--json]
Sin --video (etapa stills) mide solo la cámara (camara.json) y el tamaño del héroe (stills/*.check.json)."""
import argparse
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'blender'))
import camara_mundo as cm  # noqa: E402
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

HEROE_MIN = .12
RESOLUCION = (1080, 1440)
# Bandas de la mediana del video (luma BT.601 0-1, saturación HSV).
COLOR = {'p2': (0.0, 0.20), 'p98': (0.55, 1.0), 'contraste': (0.38, 1.0), 'saturacion': (0.18, 0.75), 'quemado': (0.0, 0.02)}


def evaluar_camara(short):
    ruta = Path(short) / 'camara.json'
    if not ruta.is_file():
        return [], ['falta camara.json (lo escriben los stills o el render)'], 0.0
    planos = json.loads(ruta.read_text(encoding='utf-8')).get('planos') or {}
    shots = Path(short) / 'shots.json'
    errores = []
    if shots.is_file():
        ids = [str(s.get('id', i + 1)) for i, s in enumerate(json.loads(shots.read_text(encoding='utf-8')))]
        faltan = [i for i in ids if i not in planos]
        if faltan:
            errores.append(f"sin trayectoria de cámara en los planos {', '.join(faltan)}")
        planos = {k: v for k, v in planos.items() if k in ids}
    filas, errs, movil = cm.evaluar(planos)
    return filas, errores + errs, movil


def evaluar_heroe(short):
    """En los planos donde sale el héroe, su alto en el still debe ser >= HEROE_MIN del cuadro."""
    errores, filas = [], []
    for p in sorted((Path(short) / 'stills').glob('shot_*.check.json')):
        d = json.loads(p.read_text(encoding='utf-8'))
        if 'heroe_alto' not in d:
            continue
        filas.append(dict(plano=d.get('shot'), alto=d['heroe_alto']))
        if d['heroe_alto'] < HEROE_MIN or not d.get('heroe_en_cuadro', True):
            errores.append(f"plano {d.get('shot')}: el héroe no se lee (alto {d['heroe_alto']:.2f} del cuadro, mínimo {HEROE_MIN})")
    return filas, errores


def medir_color(cuadros):
    """cuadros: array (n, alto, ancho, 3) uint8 -> mediana por cuadro de cada métrica."""
    import numpy as np
    filas = []
    for c in cuadros:
        rgb = c.astype(np.float32) / 255
        luma = rgb @ np.array([.299, .587, .114], dtype=np.float32)
        mx, mn = rgb.max(-1), rgb.min(-1)
        sat = np.where(mx > 0, (mx - mn) / np.maximum(mx, 1e-6), 0)
        p2, p98 = np.percentile(luma, (2, 98))
        filas.append((p2, p98, p98 - p2, float(np.median(sat)), float((mn > .985).mean())))
    med = np.median(np.array(filas), axis=0)
    return dict(zip(COLOR, (float(round(v, 4)) for v in med)))


def evaluar_color(medidas):
    return [f"{k} {medidas[k]:.3f} fuera de {a}-{b}" for k, (a, b) in COLOR.items() if not a <= medidas[k] <= b]


def leer_video(video, fps=2, ancho=270, alto=360):
    import numpy as np
    r = subprocess.run(['ffmpeg', '-v', 'error', '-i', str(video), '-vf', f'fps={fps},scale={ancho}:{alto}',
                        '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], capture_output=True)
    if r.returncode or not r.stdout:
        raise ValueError('ffmpeg no pudo leer el video')
    return np.frombuffer(r.stdout, np.uint8).reshape(-1, alto, ancho, 3)


def resolucion(video):
    r = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=width,height',
                        '-of', 'json', str(video)], capture_output=True, text=True, encoding="utf-8", errors="replace")
    s = json.loads(r.stdout)['streams'][0]
    return s['width'], s['height']


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('short', type=Path)
    ap.add_argument('--video', type=Path)
    ap.add_argument('--json', action='store_true')
    a = ap.parse_args(argv)
    filas, errores, movil = evaluar_camara(a.short)
    heroe, errs = evaluar_heroe(a.short)
    errores += errs
    color = None
    if a.video:
        try:
            if resolucion(a.video) != RESOLUCION:
                errores.append(f'resolución distinta de {RESOLUCION[0]}x{RESOLUCION[1]}')
            color = medir_color(leer_video(a.video))
            errores += evaluar_color(color)
        except (OSError, ValueError, KeyError, IndexError) as exc:
            errores.append(f'no se pudo medir el video: {exc}')
    res = dict(gate='qa_premium_roblox', passed=not errores, errors=errores, camara_movil=round(movil, 4),
               planos=filas, heroe=heroe, color=color)
    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print(f"{'PASA' if res['passed'] else 'FALLA'} qa_premium_roblox: cámara en movimiento {movil:.1%}; color {color}")
        for f in filas:
            print(f"  plano {f['plano']}: mediana {f['mediana']:.2f} px/cuadro, máx {f['maximo']:.1f}, móvil {f['movil']:.0%}")
        for e in errores:
            print('  -', e)
    return 0 if res['passed'] else 1


if __name__ == '__main__':
    sys.exit(main())
