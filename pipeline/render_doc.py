#!/usr/bin/env python3
"""Render mixto documental: Pillow para datos, ffmpeg para archivo y Blender para escenas."""
import json
import os
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw
sys.path.insert(0,str(Path(__file__).resolve().parent))
from charts_doc import load_data, render_chart, font, INK, REAL_CHARTS
from doc_common import read_plan, data_path, project_meta, resolution, usa_motor
from qa_look import probe, extract_frame
import registro


def overlay_title(image,title):
    if not title: return image
    image=image.convert('RGB').copy(); draw=ImageDraw.Draw(image)
    face=font(image.height*48/1080,True)
    if face.getlength(title)>image.width*.89: raise ValueError('Abrevia el título del plano')
    draw.text((image.width/2,image.height*80/1080),title,fill=INK,font=face,anchor='mm')
    return image


def overlay_title_banda(image,title):
    """Título sobre metraje real: banda blanca translúcida arriba para que se lea sobre cualquier fondo."""
    if not title: return image
    image=image.convert('RGBA'); w,h=image.size
    banda=Image.new('RGBA',(w,round(h*150/1080)),(255,255,255,225)); image.alpha_composite(banda,(0,0))
    return overlay_title(image.convert('RGB'),title)


def archive_path(directory,shot):
    path=(Path(directory)/shot['archivo']).resolve()
    if not path.is_file(): raise ValueError(f'Falta el clip propio: {path.name}')
    info=probe(path); start=float(shot.get('archivo_inicio',0))
    if start<0 or (not shot.get('archivo_bucle') and start+shot['end_s']-shot['start_s']>info['duration']+.04):
        raise ValueError(f'{path.name}: el tramo solicitado supera la duración del clip')
    return path


def render_nonblender(directory,shot,out,mode,size,fps,rows):
    out=Path(out); out.mkdir(parents=True,exist_ok=True)
    a,b=shot['start_frame'],shot['end_frame']
    frames=[round(a+(b-a)*.6)] if mode=='stills' else range(a,b+1)
    if shot['tipo']=='archivo':
        path=archive_path(directory,shot)
        # Tratamiento propio del plano (recorte con paneo, grado, grano…): cadena ffmpeg opcional `archivo_vf`;
        # `archivo_bucle` repite un clip corto para cubrir todo el plano.
        vf=','.join(x for x in (shot.get('archivo_vf'),f'scale={size[0]}:{size[1]}:force_original_aspect_ratio=decrease,pad={size[0]}:{size[1]}:(ow-iw)/2:(oh-ih)/2:color=0xe9e9e9,setsar=1,fps={fps}') if x)
        loop=['-stream_loop','-1'] if shot.get('archivo_bucle') else []
        t0=float(shot.get('archivo_inicio',0))
        if mode=='stills':
            t=(frames[0]-a)/fps
            dest=out/f'shot_{shot["id"]:02d}.png'
            subprocess.run(['ffmpeg','-v','error','-y',*loop,'-ss',str(t0),'-i',str(path),'-vf',f'trim=start={t:.3f},setpts=PTS-STARTPTS,{vf}' if t else vf,'-frames:v','1',str(dest)],check=True)
            with Image.open(dest) as im: overlay_title_banda(im,shot.get('titulo')).save(dest)
        else:
            cmd=['ffmpeg','-v','error','-y',*loop,'-ss',str(t0),'-i',str(path),'-an','-vf',vf,'-frames:v',str(b-a+1),'-start_number',str(a),str(out/'frame_%04d.png')]
            subprocess.run(cmd,check=True)
            if not (out/f'frame_{b:04d}.png').is_file(): raise ValueError('El clip produjo menos cuadros de los previstos')
            if shot.get('titulo'):
                for i in range(a,b+1):
                    f=out/f'frame_{i:04d}.png'
                    with Image.open(f) as im: overlay_title_banda(im,shot['titulo']).save(f)
    else:
        params=dict(shot.get('parametros',{}))
        previous_progress=None
        image=None
        for index in frames:
            u=(index-a)/max(1,b-a)
            # Un segundo de entrada; burbujas y ranking se recorren durante todo el plano.
            if shot['grafico'] in REAL_CHARTS:
                # gráficos con datos reales: el revelado ocupa el 45 % del plano (como en el calco W23)
                total=float(shot.get('animacion_s') or (b-a+1)/fps)   # un plano partido en dos comparte la misma animación
                progress=min(1,((index-a)/fps+float(shot.get('desfase_s',0)))/max(.1,total*.45))
            else:
                progress=u if shot['grafico'] in ('burbujas_log','ranking') else min(1,(index-a)/fps)
            if progress != previous_progress:
                if shot['grafico'] in REAL_CHARTS:
                    import charts_doc_real
                    kw={'title':shot['titulo']} if shot.get('titulo') else {}
                    image=getattr(charts_doc_real,shot['grafico'])(progress=progress,size=size,note=shot.get('nota',''),**kw,**params).convert('RGB')
                else:
                    image=render_chart(shot['grafico'],rows,progress,size=size,title=shot.get('titulo'),
                                       note=shot.get('nota',''),**params)
                previous_progress=progress
            name=f'shot_{shot["id"]:02d}.png' if mode=='stills' else f'frame_{index:04d}.png'
            image.save(out/name)
    if mode=='stills':
        (out/f'shot_{shot["id"]:02d}.check.json').write_text(json.dumps({'shot':shot['id'],'piezas_separadas':[],'origen':shot['tipo']}),encoding='utf-8')


def render_motor(blender,shot,out,mode,size,fps,meta):
    """Plano 3D con el motor de escenas del documental (blender/escenas_doc.py): Cycles, OptiX en la caja con GPU.
    Sin título pegado: `armar` (finish_doc) lo pone sobre el cuadro, igual en stills que en el vídeo final."""
    script=Path(__file__).resolve().parents[1]/'blender/render_w23.py'
    spp=int((meta.get('render') or {}).get('muestras',32 if mode=='frames' else 16))
    m=shot['end_frame']-shot['start_frame']+1
    desfase=round(float(shot.get('desfase_s',0))*fps)
    # Animación completa de la escena; un plano partido renderiza solo su tramo. Nunca más corta que desfase + tramo:
    # si lo fuera, faltarían los últimos cuadros del plano (W57: «La secuencia debe cubrir exactamente el plan»).
    dur=max(float(shot.get('animacion_s') or 0),(desfase+m)/fps)
    cmd=[blender,'-b','--factory-startup','--python-exit-code','1','-P',str(script),'--',shot['escena'],str(out),
         '--w',str(size[0]),'--h',str(size[1]),'--spp',str(spp),'--dur',f'{dur:.6f}','--fps',str(fps),'--desfase',str(desfase),'--m',str(m)]
    if mode=='stills': cmd+=['--still','.6','--nombre',f'shot_{shot["id"]:02d}']
    else: cmd+=['--base',str(shot['start_frame'])]
    env=dict(os.environ,DOC_MOTOR_LOG='1')
    r=subprocess.run(cmd,env=env,capture_output=True,text=True,encoding='utf-8',errors='replace')
    log=(r.stdout or '')+(r.stderr or '')
    for line in log.splitlines():
        if line.startswith(('CYCLES_DEVICE','FALTAN','PROP_FALTA')): print(line,flush=True)
    if r.returncode: raise ValueError(f'Blender falló en el plano {shot["id"]} ({shot["escena"]}): '+log[-800:])
    if mode=='stills':
        (Path(out)/f'shot_{shot["id"]:02d}.check.json').write_text(json.dumps({'shot':shot['id'],'piezas_separadas':[],'origen':'escena_motor'}),encoding='utf-8')
        # el still lleva el título como el vídeo final (finish_doc), para que el critic juzgue lo que se ve
        if shot.get('titulo'):
            from finish_doc import overlay_title as _ot
            p=Path(out)/f'shot_{shot["id"]:02d}.png'
            with Image.open(p) as im: _ot(im,shot['titulo']).save(p)


def render_project(args,cfg):
    directory=Path(args.short).resolve(); out=Path(args.outdir).resolve()
    meta=project_meta(directory); size=resolution(meta); fps=registro.format_settings('3d-documental',cfg)['fps']
    path=directory/'shots.json'
    if not path.exists(): path=directory/'plan.json'
    shots=read_plan(path,fps)
    wanted={int(x) for x in args.shots.split(',')} if args.shots!='all' else {s['id'] for s in shots}
    if not wanted.issubset({s['id'] for s in shots}): raise ValueError('Hay planos solicitados que no existen')
    if meta.get('datos_reales'): os.environ['DOC_DATOS_REALES']=str((directory/meta['datos_reales']).resolve())
    from doc_common import filas
    rows=filas(directory,meta)
    out.mkdir(parents=True,exist_ok=True)
    blender=None
    for shot in shots:
        if shot['id'] not in wanted: continue
        if shot['tipo']!='escena':
            render_nonblender(directory,shot,out,args.mode,size,fps,rows)
        elif usa_motor(shot):
            from render import find_blender
            if blender is None: blender=find_blender(cfg.get('blender_bin','blender'))
            render_motor(blender,shot,out,args.mode,size,fps,meta)
        else:
            from render import find_blender
            if blender is None: blender=find_blender(cfg.get('blender_bin','blender'))
            cmd=[blender,'-b',str(Path(args.blend).resolve()),'--python-exit-code','1','-P',
                 str(Path(__file__).resolve().parents[1]/'blender/build_shots.py'),'--',
                 '--short',str(directory),'--shot',str(shot['id']),'--mode','still' if args.mode=='stills' else 'frames',
                 '--out',str(out),'--res',*[str(v) for v in size],'--fps',str(fps),'--format','3d-documental']
            subprocess.run(cmd,check=True)
            paths=[out/f'shot_{shot["id"]:02d}.png'] if args.mode=='stills' else [out/f'frame_{i:04d}.png' for i in range(shot['start_frame'],shot['end_frame']+1)]
            for image_path in paths:
                with Image.open(image_path) as im: image=overlay_title(im,shot.get('titulo'))
                image.save(image_path)
        print(f'PLANO_OK {shot["id"]} {shot["tipo"]} {args.mode}',flush=True)
    return 0
