#!/usr/bin/env python3
"""Gate documental 16:9. Medidas de imagen + cadencia y diversidad del plan.

La luma BT.601 se resume por mediana de cuadros muestreados fuera de insertos.
--reference permite excluir cuadros muy oscuros (<.25) solo al cotejar referencias.
No confunde escenas de interior oscuras con pantallas de escritorio por defecto.
"""
import argparse
import json
import math
import statistics
import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageStat

# studio ejecuta con -I: imports locales explícitos, sin depender del CWD.
sys.path.insert(0,str(Path(__file__).resolve().parent))
from charts_doc import CHARTS,catalogo
from doc_common import read_plan
from qa_look import probe, extract_frame


def measure(image):
    rgb=image.convert('RGB'); w,h=rgb.size
    luma=ImageStat.Stat(rgb.resize((320,180)).convert('L')).mean[0]/255
    # Altura de la tinta real, no font-size declarado: renglones oscuros en la banda de título.
    crop=rgb.crop((round(w*.05),round(h*.02),round(w*.95),round(h*.18))).convert('L')
    active=[]
    for y in range(crop.height):
        histogram=crop.crop((0,y,crop.width,y+1)).histogram()
        ink=sum(histogram[:120])
        active.append(max(2,crop.width*.002) <= ink <= crop.width*.85)
    # Acentos y trazos finos pueden dejar uno o dos renglones sin tinta suficiente.
    for y in range(1,len(active)-2):
        if active[y-1] and not active[y] and (active[y+1] or active[y+2]):
            active[y]=True
    runs=[]; start=None
    for i,on in enumerate(active+[False]):
        if on and start is None: start=i
        if not on and start is not None:
            runs.append(i-start); start=None
    title=max(runs,default=0)
    return {'luma_mean':luma,'title_height':title,'title_ratio':title/h,
            'aspect_ok':abs(w/h-16/9)<.005}


def evaluate(samples,plan,size,duration,reference=False):
    checks=[]
    def add(name,value,passed,requirement):
        checks.append({'check':name,'value':value,'passed':bool(passed),'requirement':requirement})
    add('16:9',list(size),abs(size[0]/size[1]-16/9)<.005,'relación 16:9')
    graphs={s.get('grafico') for s in plan if s['tipo']=='grafico' and s.get('grafico') in catalogo()}
    add('tipos_grafico',sorted(graphs),len(graphs)>=6,'al menos seis tipos reconocidos en el plan')
    unknown=[s['id'] for s in plan if s['tipo']=='grafico' and s.get('grafico') not in catalogo()]
    add('tipos_validos',unknown,not unknown,'todos los gráficos pertenecen al catálogo')
    lengths=[s['end_s']-s['start_s'] for s in plan]
    cadence=statistics.median(lengths)
    add('mediana_plano_s',cadence,3<=cadence<=8,'mediana de duración de plano entre 3 y 8 s')
    included=[]; excluded=[]; title_ratios=[]
    for frame in samples:
        shot=plan[frame['shot']-1]
        reason='inserto' if shot['tipo']=='archivo' else 'oscuridad_referencia' if reference and frame['luma_mean']<.25 else None
        if reason:
            excluded.append({'time':frame['time'],'reason':reason}); continue
        included.append(frame['luma_mean'])
        if frame.get('title_sample') and (shot['tipo']=='grafico' or shot.get('titulo')):
            title_ratios.append(frame['title_ratio'])
    lum=statistics.median(included) if included else None
    add('luma_mediana',lum,lum is not None and .70<=lum<=.92,'mediana de luma media entre 0,70 y 0,92 fuera de insertos')
    minimum=min(title_ratios,default=0)
    # Nuestros cuadros: >= 4 % del alto; las imágenes de referencia ajenas miden ~3,5 % y solo sirven de calibración.
    limit=.025 if reference else .04
    add('titulo_min',minimum,bool(title_ratios) and minimum>=limit,f'tinta del título (negro) con alto >={limit*100:g} % del cuadro')
    # No basta con enumerar cortes en un JSON si el vídeo permanece congelado.
    diffs=[s['difference'] for s in samples if 'difference' in s]
    visible=sum(d>.008 for d in diffs)
    add('cambios_visuales',visible,bool(diffs) and visible>=math.ceil(len(diffs)*.5),
        'al menos la mitad de los planos cambian visualmente entre sus muestras centrales')
    reasons=[f'{c["check"]}: {c["value"]}; se exige {c["requirement"]}' for c in checks if not c['passed']]
    return {'gate':'qa_doc','passed':not reasons,'status':'FALLA' if reasons else 'PASA','reasons':reasons,
            'checks':checks,'excluded':excluded,'samples':len(samples),'duration':duration,
            'cadence_source':'plan: intervalos contiguos, contraste visual entre planos; sin detección exacta de cortes',
            'reference':reference,'frames':samples}


def check_video(video,plan_path=None,reference=False):
    video=Path(video); info=probe(video)
    if plan_path is None:
        plan_path=next((video.parent/n for n in ('shots.json','plan.json') if (video.parent/n).exists()),None)
    if plan_path is None: raise ValueError('Se necesita --plan para verificar la diversidad y los insertos')
    plan=read_plan(plan_path,info['fps'],info['duration'])
    samples=[]; previous=None
    for shot in plan:
        start,end=shot['start_s'],shot['end_s']
        mid=(start+end)/2
        # Muestreo repartido por el plano; una muestra central mide el título.
        times=sorted(set([mid]+[min(end-1/info['fps'],start+.5+i*2) for i in range(math.ceil((end-start)/2))]))
        for time in times:
            im=extract_frame(video,time)
            measurement={'time':round(time,4),'shot':shot['id'],**measure(im),'title_sample':abs(time-mid)<.0001}
            if measurement['title_sample']:
                small=im.resize((96,54)).convert('RGB')
                if previous is not None:
                    measurement['difference']=sum(ImageStat.Stat(ImageChops.difference(small,previous)).mean)/765
                previous=small
            samples.append(measurement)
    return evaluate(samples,plan,(info['width'],info['height']),info['duration'],reference)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('video',type=Path); p.add_argument('--plan','--shots',type=Path)
    p.add_argument('--reference',action='store_true'); p.add_argument('--json',action='store_true')
    p.add_argument('--report',type=Path)
    a=p.parse_args()
    try: result=check_video(a.video,a.plan,a.reference)
    except (OSError,ValueError,KeyError,TypeError,IndexError,ZeroDivisionError) as exc:
        result={'gate':'qa_doc','passed':False,'status':'FALLA','reasons':[str(exc)]}
    if a.report:
        a.report.parent.mkdir(parents=True,exist_ok=True)
        a.report.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False,indent=2) if a.json else result['status']+' — '+('; '.join(result['reasons']) or 'aspecto, títulos y plan documental válidos'))
    return 0 if result['passed'] else 1


if __name__=='__main__': sys.exit(main())
