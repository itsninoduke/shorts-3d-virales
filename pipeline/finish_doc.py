#!/usr/bin/env python3
"""Montaje documental: secuencia global, fundidos de archivo sin desfasar la voz, capítulos y SRT."""
import argparse
import json
import math
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw
sys.path.insert(0,str(Path(__file__).resolve().parent))
from doc_common import read_plan, project_meta, format_fps
from finish_psx import frame_sequence, audio_duration, write_srt
from charts_doc import font as chart_font, TITLE_INK


def subtitle_groups(words):
    groups=[]; current=[]; previous=-1
    for item in words:
        a,b=float(item['start']),float(item['end'])
        if not all(math.isfinite(v) for v in (a,b)) or not 0<=a<b or a<previous:
            raise ValueError('words.json: tiempos inválidos')
        previous=a
        if not isinstance(item['word'],str) or len(item['word'].split())!=1:
            raise ValueError('words.json: una palabra por entrada')
        if current and (len(current)>=10 or a-current[-1]['end']>.4):
            groups.append({'t0':current[0]['start'],'t1':current[-1]['end'],'text':' '.join(w['word'] for w in current)}); current=[]
        current.append(item)
    if current: groups.append({'t0':current[0]['start'],'t1':current[-1]['end'],'text':' '.join(w['word'] for w in current)})
    return groups


def chapter_metadata(plan):
    chapters=[]
    for shot in plan:
        title=shot.get('capitulo')
        if title and (not chapters or title!=chapters[-1][1]): chapters.append((shot['start_s'],title))
    result=';FFMETADATA1\n'
    for index,(start,title) in enumerate(chapters):
        end=chapters[index+1][0] if index+1<len(chapters) else plan[-1]['end_s']
        title=str(title).replace('\\','\\\\').replace('\n',' ').replace('=','\\=').replace(';','\\;').replace('#','\\#')
        result+=f'[CHAPTER]\nTIMEBASE=1/1000\nSTART={round(start*1000)}\nEND={round(end*1000)}\ntitle={title}\n'
    return result


def overlay_title(frame,text):
    """Título de las escenas 3D: negro, tinta >= 4 % del alto, sobre una banda clara arriba (como en los gráficos)."""
    w,h=frame.size; im=frame.convert('RGBA')
    band=Image.new('RGBA',(w,round(h*.17)),(246,246,244,235)); im.alpha_composite(band,(0,0))
    ImageDraw.Draw(im).text((w/2,h*.078),str(text),font=chart_font(76*w/1920,True),fill=TITLE_INK,anchor='mm')
    return im.convert('RGB')


def transition(previous,current,index,fade_frames):
    if previous is None or index>=fade_frames or fade_frames<=0: return current
    return Image.blend(previous,current,(index+1)/fade_frames)


def encode(directory,out=None,audio=None,fps=None,fade=.25,silent=False):
    fps=format_fps() if fps is None else fps
    directory=Path(directory); out=Path(out) if out else directory/f'{directory.name}_final.mp4'
    if not math.isfinite(fps) or fps<=0 or not 0<=fade<=.5: raise ValueError('fps positivo; fundido entre 0 y 0,5 s')
    plan_path=directory/'shots.json'
    if not plan_path.exists(): plan_path=directory/'plan.json'
    plan=read_plan(plan_path,fps); total=plan[-1]['end_frame']; duration=total/fps
    frames,first=frame_sequence(directory/'frames')
    if first!=1 or len(frames)!=total: raise ValueError('La secuencia debe cubrir exactamente el plan desde el cuadro 1')
    with Image.open(frames[0]) as im: size=im.size
    if size[0]*9!=size[1]*16: raise ValueError('Los cuadros deben ser 16:9')
    if not silent:
        audio=Path(audio) if audio else next((directory/n for n in ('mix.wav','voz_cut.wav','voz.wav') if (directory/n).exists()),None)
        if audio is None: raise ValueError('Falta audio; --sin-audio solo para una prueba visual')
        if abs(audio_duration(audio)-duration)>2: raise ValueError('Audio y plan difieren más de dos segundos; vuelve a alinear el plan')
    words_path=directory/'words.json'; words=json.loads(words_path.read_text(encoding='utf-8')) if words_path.exists() else []
    subs=subtitle_groups(words)
    if subs and subs[-1]['t1']>duration+.05: raise ValueError('Los subtítulos exceden la duración del plan')
    out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.doc-montaje-',dir=out.parent) as tmp:
        tmp=Path(tmp); metadata=tmp/'capitulos.txt'; metadata.write_text(chapter_metadata(plan),encoding='utf-8')
        output=tmp/'final.mp4'
        cmd=['ffmpeg','-v','error','-y','-f','rawvideo','-pixel_format','rgb24','-video_size',f'{size[0]}x{size[1]}',
             '-framerate',str(fps),'-i','pipe:0']
        if not silent: cmd+=['-i',str(audio)]
        cmd+=['-f','ffmetadata','-i',str(metadata),'-map','0:v:0','-map_metadata','1' if silent else '2']
        if not silent: cmd+=['-map','1:a:0','-af','apad','-c:a','aac','-b:a','192k']
        cmd+=['-c:v','libx264','-crf','18','-preset','fast','-pix_fmt','yuv420p','-t',str(duration),'-movflags','+faststart',str(output)]
        with (tmp/'ffmpeg.log').open('w+b') as errors:
            proc=subprocess.Popen(cmd,stdin=subprocess.PIPE,stderr=errors)
            try:
                previous=None; previous_shot=None
                for shot in plan:
                    fade_frames=min(round(fade*fps),shot['end_frame']-shot['start_frame']+1) if previous_shot and 'archivo' in (shot['tipo'],previous_shot['tipo']) else 0
                    prior=previous
                    for index in range(shot['start_frame'],shot['end_frame']+1):
                        with Image.open(frames[index-1]) as im:
                            current=im.convert('RGB')
                        if current.size!=size: raise ValueError(f'Cuadro {index}: resolución distinta')
                        if shot['tipo']=='escena' and shot.get('titulo'): current=overlay_title(current,shot['titulo'])
                        frame=transition(prior,current,index-shot['start_frame'],fade_frames)
                        proc.stdin.write(frame.tobytes()); previous=current
                    previous_shot=shot
                proc.stdin.close(); rc=proc.wait()
                if rc:
                    errors.seek(0); raise ValueError(errors.read().decode(errors='replace')[-1200:])
            except BaseException:
                proc.kill(); proc.wait()
                raise
            finally:
                if not proc.stdin.closed:
                    try: proc.stdin.close()
                    except BrokenPipeError: pass
        os.replace(output,out)
    write_srt(subs,out.parent/'subs.srt')
    return {'output':str(out),'duration':duration,'frames':total,'fps':fps,'silent':silent}


def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('directory',type=Path)
    p.add_argument('-o','--out',type=Path); p.add_argument('--audio',type=Path)
    p.add_argument('--fps',type=float,default=None,help='por defecto, el fps del JSON del formato'); p.add_argument('--fade',type=float,default=.25)
    p.add_argument('--sin-audio',action='store_true')
    a=p.parse_args()
    try: result=encode(a.directory,a.out,a.audio,a.fps,a.fade,a.sin_audio)
    except (OSError,ValueError,KeyError,TypeError,IndexError,subprocess.SubprocessError) as exc:
        p.exit(1,f'FALLA — {exc}\n')
    print('PASA — '+json.dumps(result,ensure_ascii=False))


if __name__=='__main__': main()
