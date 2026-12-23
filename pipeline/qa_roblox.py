#!/usr/bin/env python3
"""Gate Roblox: ritmo, color y presencia visual de subtítulos. PASA/FALLA, 0/1.

Decodifica todos los cuadros a 540x960 (sin OCR). Detecta grupos de glifos
blancos/rojos junto a bordes oscuros en y=60–80%. No certifica lo que dicen.
Con --shots mide tiempos declarados; sin plan estima cortes visuales con MAD
RGB >0.10 y separación >=0.35s. A 1 fps la precisión temporal es de 1 segundo.
"""
import argparse
import json
import math
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from qa_look import probe
else:
    from .qa_look import probe


def subtitle_present(image):
    im = image.convert('RGB').resize((540, 960), Image.Resampling.BILINEAR)
    arr = np.asarray(im)[576:768, 54:486]
    white = (arr.min(axis=2) >= 180) & (arr.max(axis=2).astype(int)-arr.min(axis=2) <= 65)
    red = (arr[:,:,0] >= 175) & (arr[:,:,1] < 115) & (arr[:,:,2] < 115)
    ink = white | red
    dark = arr.max(axis=2) < 100
    near = np.asarray(Image.fromarray(dark.astype('uint8')*255).filter(ImageFilter.MaxFilter(7))) > 0
    # Componentes de relleno, no confundir paredes o alfombras con texto.
    seen = np.zeros(ink.shape, dtype=bool)
    glyphs = []
    height, width = ink.shape
    for y, x in zip(*np.nonzero(ink & near)):
        if seen[y,x]:
            continue
        stack, points = [(y,x)], []
        seen[y,x] = True
        while stack:
            py, px = stack.pop()
            points.append((py,px))
            for dy, dx in ((0,1),(0,-1),(1,0),(-1,0)):
                ny, nx = py+dy, px+dx
                if 0 <= ny < height and 0 <= nx < width and ink[ny,nx] and not seen[ny,nx]:
                    seen[ny,nx] = True
                    stack.append((ny,nx))
        ys, xs = zip(*points)
        x0,x1,y0,y1 = min(xs),max(xs),min(ys),max(ys)
        w,h,area = x1-x0+1,y1-y0+1,len(points)
        if (2 <= w <= 65 and 6 <= h <= 55 and area >= 7 and w/h <= 3
                and sum(near[py,px] for py,px in points)/area >= .25):
            glyphs.append((x0,x1,y0,y1,area/(w*h)))
    # Al menos 3 glifos próximos con línea base común; rechaza bloques sólidos.
    for a in glyphs:
        row = [b for b in glyphs if abs(b[3]-a[3]) <= max(4,(a[3]-a[2])*.35)]
        row.sort()
        group = []
        for b in row:
            if group and b[0]-group[-1][1] > 45:
                group = []
            group.append(b)
            if len(group) >= 3 and statistics.mean(g[4] for g in group) < .85:
                return True
    return False


def measure(image):
    small = image.convert('RGB').resize((135,240), Image.Resampling.BILINEAR)
    rgb = np.asarray(small).astype(float)/255
    high, low = rgb.max(axis=2), rgb.min(axis=2)
    saturation = np.divide(high-low, high, out=np.zeros_like(high), where=high>0)
    luma = rgb[:,:,0]*.299 + rgb[:,:,1]*.587 + rgb[:,:,2]*.114
    return dict(saturation_mean=float(saturation.mean()), luma_mean=float(luma.mean()),
                subtitle=subtitle_present(image))


def shot_durations(shots, info):
    if not isinstance(shots, list) or not shots:
        raise ValueError('El plan de planos debe ser una lista no vacía')
    ends, durations = [0.0], []
    for shot in shots:
        if 'start_frame' in shot and 'end_frame' in shot:
            start = (int(shot['start_frame'])-1)/info['fps']
            end = int(shot['end_frame'])/info['fps']
        else:
            start, end = float(shot['start_s']), float(shot['end_s'])
        if (not math.isfinite(start+end) or start < 0 or end <= start
                or abs(start-ends[-1]) > .5/info['fps']):
            raise ValueError('Planos inválidos: deben empezar en 0, ser contiguos y estar ordenados')
        ends.append(end)
        durations.append(end-start)
    if abs(ends[-1]-info['duration']) > 1/info['fps'] + .001:
        raise ValueError('Los planos no cubren exactamente la duración del vídeo')
    return durations


def evaluate(info, frames, durations, source='plan'):
    if not frames or not durations:
        raise ValueError('No hay cuadros o planos para medir')
    values = dict(duration=info['duration'], shots=len(durations),
                  shot_median=statistics.median(durations),
                  saturation_mean=statistics.mean(f['saturation_mean'] for f in frames),
                  luma_mean=statistics.mean(f['luma_mean'] for f in frames),
                  subtitle_ratio=statistics.mean(f['subtitle'] for f in frames))
    limits = dict(duration=(45,60), shots=(30,60), shot_median=(.8,1.6),
                  saturation_mean=(.35,1), luma_mean=(.40,.70), subtitle_ratio=(.80,1))
    checks = [dict(check=k,value=values[k],min=lo,max=hi,passed=lo<=values[k]<=hi)
              for k,(lo,hi) in limits.items()]
    checks.append(dict(check='resolution', value=[info['width'],info['height']],
                       passed=(info['width'],info['height'])==(1080,1920)))
    reasons = [f"{c['check']}: {c['value']} fuera del objetivo" for c in checks if not c['passed']]
    return dict(gate='roblox', passed=not reasons, status='FALLA' if reasons else 'PASA',
                checks=checks, reasons=reasons, frames_analyzed=len(frames), shot_source=source,
                temporal_resolution_s=1/info['fps'], metrics=values)


def check_video(video, shots_path=None):
    video = Path(video)
    info = probe(video)
    # No descubrir planes ajenos junto a referencias: solo --shots es autoritativo.
    durations = shot_durations(json.loads(Path(shots_path).read_text(encoding='utf-8')), info) if shots_path else None
    cmd = ['ffmpeg','-v','error','-i',str(video),'-map','0:v:0','-vf','scale=540:960',
           '-fps_mode','passthrough','-f','rawvideo','-pix_fmt','rgb24','-']
    frames, cuts, previous = [], [0.0], None
    # TemporaryFile en el directorio del vídeo mantiene los temporales locales.
    with tempfile.TemporaryFile(dir=video.parent) as errors:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=errors)
        try:
            while True:
                needed, chunks = 540*960*3, []
                while needed:
                    chunk = proc.stdout.read(needed)
                    if not chunk:
                        break
                    chunks.append(chunk)
                    needed -= len(chunk)
                if not chunks:
                    break
                if needed:
                    raise ValueError('ffmpeg devolvió un cuadro incompleto')
                image = Image.frombytes('RGB',(540,960),b''.join(chunks))
                now = len(frames)/info['fps']
                frames.append(measure(image))
                coarse = np.asarray(image.resize((45,80), Image.Resampling.BILINEAR)).astype(float)/255
                # Los cambios de subtítulos no cuentan como cortes.
                coarse[48:64] = 0
                if (previous is not None and np.abs(coarse-previous).mean() > .10
                        and now-cuts[-1] >= .35):
                    cuts.append(now)
                previous = coarse
            if proc.wait():
                errors.seek(0)
                raise ValueError('ffmpeg: '+errors.read().decode(errors='replace')[-500:])
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
            proc.stdout.close()
    if abs(len(frames)/info['fps']-info['duration']) > 1/info['fps'] + .02:
        raise ValueError('El gate necesita vídeo CFR con duración y fps coherentes')
    if durations is None:
        durations = [b-a for a,b in zip(cuts,cuts[1:]+[info['duration']])]
    result = evaluate(info,frames,durations,str(shots_path) if shots_path else 'cortes visuales estimados')
    result['subtitle_frames'] = sum(f['subtitle'] for f in frames)
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('video',type=Path)
    p.add_argument('--shots',type=Path)
    p.add_argument('--json',action='store_true',dest='json_out')
    args = p.parse_args()
    try:
        result = check_video(args.video,args.shots)
    except (OSError,ValueError,KeyError,TypeError,ZeroDivisionError) as exc:
        result = dict(gate='roblox',passed=False,status='FALLA',reasons=[str(exc)])
    if args.json_out:
        print(json.dumps(result,ensure_ascii=False,indent=2))
    else:
        print(result['status']+' Roblox')
        for check in result.get('checks',[]):
            print(f"  {'PASA' if check['passed'] else 'FALLA'} {check['check']}: {check['value']}")
        for reason in result['reasons']:
            print('  '+reason)
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    sys.exit(main())
