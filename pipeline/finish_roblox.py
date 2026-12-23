#!/usr/bin/env python3
"""Subtítulos Roblox a 1080x1920 nativo; Pillow + ffmpeg, sin servicios."""
import argparse
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import unicodedata
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

# También funciona bajo python -I, como lo ejecuta studio.
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from finish_psx import frame_sequence, read_list, interval, audio_duration, write_srt, perfil_formato
    import subtitulos
else:
    from .finish_psx import frame_sequence, read_list, interval, audio_duration, write_srt, perfil_formato
    from . import subtitulos

FORMATO = 'roblox'


def registro_formato(base):
    """Formato del proyecto (meta.json) si es otro id que use este finalizador; si no, roblox."""
    meta = Path(base) / 'meta.json'
    return (json.loads(meta.read_text(encoding='utf-8')).get('formato') if meta.exists() else None) or FORMATO


_PERFIL = perfil_formato(FORMATO)
SIZE = tuple(_PERFIL['resolution'])   # del JSON del formato
WHITE, RED = (255, 255, 255), (255, 35, 35)


@lru_cache(maxsize=32)
def font(size=64, familia=None):
    root = Path(__file__).resolve().parents[1]
    for path in (root / 'recursos/fonts/Montserrat-700.ttf',
                 root / 'recursos/fonts/DejaVuSans-Bold.ttf',
                 '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'):
        try:
            return ImageFont.truetype(str(path), size=size)
        except OSError:
            pass
    raise ValueError('Falta una fuente bold en recursos/fonts (Montserrat-700.ttf)')


def normalized(text):
    return ''.join(c for c in unicodedata.normalize('NFD', text.casefold())
                   if c.isalnum())


def script_tokens(script):
    """«...» y mayúsculas marcan gritos; # comentarios no llegan a la voz."""
    quoted = False
    result = []
    script = '\n'.join(l for l in script.splitlines() if not l.lstrip().startswith('#'))
    prev_marker = False
    for token in script.split():
        # «>> NOMBRE:» es la etiqueta del hablante, no una palabra que se diga.
        if token == '>>':
            prev_marker = True
            continue
        if prev_marker:
            prev_marker = False
            if token.endswith(':'):
                continue
        if '«' in token:
            quoted = True
        clean = token.strip('«»')
        shout = quoted or clean.isupper()
        if normalized(clean):
            result.append((clean, shout))
        if '»' in token:
            quoted = False
    if quoted:
        raise ValueError('El guion tiene « sin cerrar')
    return result


def subtitle_groups(words, script=None, max_words=3):
    tokens = script_tokens(script) if script is not None else None
    if tokens is not None and len(tokens) != len(words):
        raise ValueError('say.txt y words.json tienen distinta cantidad de palabras; realinea la voz')
    entries, quoted, previous = [], False, 0.0
    for i, word in enumerate(words):
        start, end = interval(word, 'start', 'end')
        text = str(word['word']).strip()
        if len(text.split()) != 1 or not normalized(text):
            raise ValueError('Cada entrada de words.json necesita una palabra')
        if start < previous - 1e-6:
            raise ValueError('words.json debe estar ordenado y sin solapamientos')
        previous = end
        if tokens is not None:
            display, shout = tokens[i]
            if normalized(display) != normalized(text):
                raise ValueError(f'Palabra {i}: say.txt y words.json no coinciden')
            text = display
        else:
            quoted = quoted or '«' in text
            shout = quoted or text.isupper() or word.get('shout') is True
            if '»' in text:
                quoted = False
        text = text.replace('«', '').replace('»', '')
        entries.append(dict(t0=start, t1=end, text=text.upper() if shout else text, shout=shout))
    if quoted:
        raise ValueError('words.json tiene « sin cerrar')
    groups = []
    for entry in entries:
        current = groups[-1] if groups else None
        candidate = (current['text'] + ' ' + entry['text']) if current else entry['text']
        if (current and len(current['text'].split()) < max_words and current['shout'] == entry['shout']
                and entry['t0'] - current['t1'] <= .25
                and not current['text'].endswith(('.', '!', '?', '…'))
                and font().getlength(candidate) < 950):
            current['text'], current['t1'] = candidate, entry['t1']
        else:
            groups.append(entry.copy())
    for left, right in zip(groups, groups[1:]):
        if 0 <= right['t0'] - left['t1'] <= .25:
            left['t1'] = right['t0']
    return groups


def finish_frame(image, time_s, subtitles=(), perfil=None):
    perfil = perfil or _PERFIL
    res, subs = tuple(perfil['resolution']), perfil['subs']
    if image.size != res:
        raise ValueError(f'Roblox exige {res[0]}x{res[1]} nativo, recibido {image.size}')
    ancho = round(res[0] * 960 / 1080)
    dx, dy = subs['shadow_offset']
    result = image.convert('RGB').copy()
    draw = ImageDraw.Draw(result)
    for sub in subtitles:
        if sub['t0'] <= time_s < sub['t1']:
            size = subs['size']
            while size > 32 and font(size).getlength(sub['text']) > ancho:
                size -= 2
            if font(size).getlength(sub['text']) > ancho:
                raise ValueError('Subtítulo demasiado ancho')
            # Misma capa que el resto de formatos (W07): centro óptico en anchor_y, sombra y contorno fino.
            capa = subtitulos.capa(image.size, sub['text'], {'anchor_y': subs['anchor_y']},
                                   fill=RED if sub['shout'] and subs.get('grito_rojo', True) else WHITE, stroke_px=subs['outline'],
                                   face=font(size), shadow=(dx, dy, (15, 15, 15)))
            result = result.convert('RGBA')
            result.alpha_composite(capa)
            result = result.convert('RGB')
            break
    return result


def encode(frames_dir, audio, out, fps=None, words=(), script=None, formato=None):
    perfil = perfil_formato(formato) if formato else _PERFIL
    fps = perfil['fps'] if fps is None else fps
    res = tuple(perfil['resolution'])
    if not math.isfinite(fps) or fps <= 0:
        raise ValueError('fps debe ser positivo')
    frames, first = frame_sequence(frames_dir)
    if first != 1:
        raise ValueError('La secuencia global debe empezar en el cuadro 1')
    duration = len(frames) / fps
    if audio_duration(audio) > duration + 1/fps:
        raise ValueError('El audio supera los frames; amplía el último plano y vuelve a renderizar')
    subtitles = subtitle_groups(words, script, perfil['subs'].get('max_words', 3))
    if perfil['subs'].get('profile') == 'roblox-premium':   # una palabra limpia: sin la puntuación del guion
        for sub in subtitles:
            sub['text'] = sub['text'].strip('.,;:¿?¡!…"')
    if not subtitles:
        raise ValueError('Roblox necesita words.json con subtítulos')
    if subtitles[-1]['t1'] > duration + 1/fps:
        raise ValueError('Los subtítulos exceden la duración del vídeo')
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix='.roblox-', suffix='.mp4', dir=out.parent)
    os.close(fd)
    try:
        with tempfile.TemporaryFile(dir=out.parent) as errors:
            cmd = ['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pixel_format', 'rgb24',
                   '-video_size', f'{res[0]}x{res[1]}', '-framerate', str(fps), '-i', 'pipe:0', '-i', str(audio),
                   '-map', '0:v:0', '-map', '1:a:0', '-vf', 'setsar=1', '-c:v', 'libx264',
                   '-crf', '18', '-preset', 'fast', '-pix_fmt', 'yuv420p', '-c:a', 'aac',
                   '-b:a', '192k', '-af', 'apad', '-t', str(duration), '-movflags', '+faststart', name]
            proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=errors)
            try:
                for i, path in enumerate(frames):
                    with Image.open(path) as im:
                        proc.stdin.write(finish_frame(im, i/fps, subtitles, perfil).tobytes())
                proc.stdin.close()
                code = proc.wait()
            except BaseException:
                proc.kill()
                proc.wait()
                raise
            finally:
                if not proc.stdin.closed:
                    try:
                        proc.stdin.close()
                    except BrokenPipeError:
                        pass
            if code:
                errors.seek(0)
                raise ValueError('ffmpeg: ' + errors.read().decode(errors='replace')[-1200:])
        os.replace(name, out)
    finally:
        Path(name).unlink(missing_ok=True)
    write_srt(subtitles, out.parent / 'subs.srt')
    return dict(frames=len(frames), duration=duration, output=str(out))


def encode_pro(frames_dir, audio, out, fps=30, words=(), formato=None):
    """Acabado W21: grade (sat x1,45, curva de 6 puntos, bloom) por ffmpeg -> subtítulos Exo 2 con Pillow -> x264 slow CRF 16.

    El grade y los subtítulos van en una sola tubería sin archivos intermedios: ffmpeg lee los PNG, aplica el grade y
    entrega cuadros crudos; Python quema el subtítulo y otro ffmpeg codifica con el audio (AAC 320 k, 48 kHz)."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import roblox_grade
    import roblox_subs
    perfil = perfil_formato(formato) if formato else _PERFIL
    res = tuple(perfil['resolution'])
    frames, first = frame_sequence(frames_dir)
    if first != 1:
        raise ValueError('La secuencia global debe empezar en el cuadro 1')
    duration = len(frames) / fps
    if audio and audio_duration(audio) > duration + 1/fps:
        raise ValueError('El audio supera los frames; amplía el último plano y vuelve a renderizar')
    fr = roblox_subs.frases([dict(w, word=str(w['word']).strip(), quien=w.get('quien', 'NARRADOR'), fuerte=bool(w.get('fuerte') or w.get('shout')))
                             for w in words])
    if not fr:
        raise ValueError('Roblox necesita words.json con subtítulos')
    tiempos = roblox_subs.tiempos(fr, duration)
    roblox_subs.guardar_trozos(fr, Path(out).parent / 'trozos_subtitulo.json')
    out = Path(out); out.parent.mkdir(parents=True, exist_ok=True)
    stem = frames[0].stem
    prefijo = re.fullmatch(r'(.*?)(\d+)', stem)[1]
    ancho_num = len(re.fullmatch(r'(.*?)(\d+)', stem)[2])
    patron = str(Path(frames_dir) / f'{prefijo}%0{ancho_num}d.png')
    grade = ['ffmpeg', '-v', 'error', '-framerate', str(fps), '-start_number', '1', '-i', patron,
             '-filter_complex', roblox_grade.filtro().replace('[out]', '[o]') + ';[o]format=rgb24[out]', '-map', '[out]',
             '-f', 'rawvideo', '-pix_fmt', 'rgb24', 'pipe:1']
    enc = ['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pixel_format', 'rgb24', '-video_size', f'{res[0]}x{res[1]}',
           '-framerate', str(fps), '-i', 'pipe:0']
    if audio:
        enc += ['-i', str(audio), '-map', '0:v:0', '-map', '1:a:0'] + roblox_grade.AUDIO + ['-af', 'apad', '-t', str(duration)]
    enc += roblox_grade.CODEC + ['-movflags', '+faststart', str(out)]
    size = res[0] * res[1] * 3
    capas = {}
    with tempfile.TemporaryFile() as err1, tempfile.TemporaryFile() as err2:
        p1 = subprocess.Popen(grade, stdout=subprocess.PIPE, stderr=err1)
        p2 = subprocess.Popen(enc, stdin=subprocess.PIPE, stderr=err2)
        try:
            for i in range(len(frames)):
                buf = p1.stdout.read(size)
                if len(buf) != size:
                    break
                t = i / fps
                sub = next((x for x in tiempos if x['t0'] <= t < x['t1']), None)
                if sub:
                    key = (sub['texto'], sub['rojo'])
                    if key not in capas:
                        capas[key] = roblox_subs.capa(res, sub['texto'], sub['rojo'])
                    im = Image.frombuffer('RGB', res, buf, 'raw', 'RGB', 0, 1).convert('RGBA')
                    im.alpha_composite(capas[key])
                    buf = im.convert('RGB').tobytes()
                p2.stdin.write(buf)
            p2.stdin.close()
            c1, c2 = p1.wait(), p2.wait()
        except BaseException:
            p1.kill(); p2.kill(); raise
        if c1 or c2:
            err1.seek(0); err2.seek(0)
            raise ValueError('ffmpeg: ' + (err1.read() + err2.read()).decode(errors='replace')[-1200:])
    write_srt([dict(t0=x['t0'], t1=x['t1'], text=x['texto']) for x in tiempos], out.parent / 'subs.srt')
    return dict(frames=len(frames), duration=duration, output=str(out), subtitulos=len(tiempos))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--pro', action='store_true', help='acabado W21 (grade + Exo 2)')
    p.add_argument('frames_dir', type=Path)
    p.add_argument('audio', type=Path)
    p.add_argument('-o', '--out', type=Path)
    p.add_argument('--fps', type=float, default=None, help='por defecto, el fps del JSON del formato')
    p.add_argument('--formato', help='id de formato; por defecto el de meta.json del proyecto')
    p.add_argument('--words', type=Path)
    p.add_argument('--script', type=Path)
    args = p.parse_args()
    base = args.frames_dir.parent
    try:
        formato = args.formato or registro_formato(base)
        if args.pro and perfil_formato(formato)['subs'].get('profile') == 'roblox-premium':
            args.pro = False   # premium: el color sale del render; aquí solo el subtítulo de una palabra
        if args.pro:
            result = encode_pro(args.frames_dir, args.audio if args.audio and args.audio.exists() else None,
                                args.out or base / f'{base.name}_final.mp4', args.fps or 30,
                                read_list(args.words or base / 'words.json'), args.formato or registro_formato(base))
            print('PASA acabado Roblox PRO: ' + json.dumps(result, ensure_ascii=False)); return
        script = args.script or base / 'say.txt'
        result = encode(args.frames_dir, args.audio, args.out or base / f'{base.name}_final.mp4',
                        args.fps, read_list(args.words or base / 'words.json'),
                        script.read_text(encoding='utf-8') if args.script or script.exists() else None,
                        args.formato or registro_formato(base))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        p.exit(1, f'FALLA: {exc}\n')
    print('PASA acabado Roblox: ' + json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()
