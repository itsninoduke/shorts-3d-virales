#!/usr/bin/env python3
"""Grade de acabado Roblox por ffmpeg: saturación x1,45, curva maestra de 6 puntos y bloom (umbral 0,72, sigma 22, pantalla 30 %)."""
import argparse
import subprocess
import sys
from pathlib import Path
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

SATURACION = 1.3
CURVA = ((0, 0), (0.2, 0.16), (0.42, 0.40), (0.65, 0.66), (0.85, 0.87), (1, 1))
BLOOM_UMBRAL, BLOOM_SIGMA, BLOOM_MEZCLA = 0.85, 14, 0.06
CODEC = ['-c:v', 'libx264', '-preset', 'slow', '-crf', '16', '-pix_fmt', 'yuv420p']
AUDIO = ['-c:a', 'aac', '-b:a', '320k', '-ar', '48000']


def curva_ffmpeg(puntos=CURVA):
    return 'curves=master=' + ' '.join(f'{x:g}/{y:g}' for x, y in puntos)


def filtro(entrada='0:v', salida='out'):
    """Grafo filter_complex: color y curva, y bloom con copia de luces pantalla al 30 %."""
    umbral = int(round(BLOOM_UMBRAL * 255))
    return (f'[{entrada}]eq=saturation={SATURACION},{curva_ffmpeg()},split[base][luz];'
            f'[luz]lut=y=\'if(gte(val,{umbral}),val,0)\':u=128:v=128,format=gbrp,gblur=sigma={BLOOM_SIGMA}[bloom];'
            f'[base][bloom]blend=all_mode=screen:all_opacity={BLOOM_MEZCLA},format=yuv420p[{salida}]')


def aplicar(entrada, salida, audio=None, fps=30):
    """Pasa un mp4 o secuencia por el grade y codifica con la receta de entrega (slow, CRF 16, AAC 320k a 48 kHz)."""
    cmd = ['ffmpeg', '-v', 'error', '-y']
    if '%' in str(entrada):
        cmd += ['-framerate', str(fps), '-i', str(entrada)]
    else:
        cmd += ['-i', str(entrada)]
    if audio:
        cmd += ['-i', str(audio)]
    cmd += ['-filter_complex', filtro(), '-map', '[out]']
    cmd += ['-map', '1:a:0'] + AUDIO if audio else ['-an']
    cmd += CODEC + ['-r', str(fps), '-movflags', '+faststart', str(salida)]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        raise ValueError('ffmpeg: ' + r.stderr[-1200:])
    return str(salida)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('entrada')
    ap.add_argument('salida', type=Path)
    ap.add_argument('--audio')
    ap.add_argument('--fps', type=float, default=30)
    a = ap.parse_args()
    try:
        print(aplicar(a.entrada, a.salida, a.audio, a.fps))
    except ValueError as e:
        sys.exit(f'FALLA: {e}')


if __name__ == '__main__':
    main()
