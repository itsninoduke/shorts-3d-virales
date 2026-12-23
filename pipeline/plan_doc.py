#!/usr/bin/env python3
"""Guion y plan documental: 3–8 minutos, capítulos, datos y diversidad; demo explícita de 24–64 s."""
import argparse
import json
import statistics
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from charts_doc import CHARTS,REAL_CHARTS,catalogo,load_data,render_chart
from doc_common import read_plan,data_path,project_meta,resolution,duration_band,filas


from doc_common import ESCENAS_VALIDAS


def lint_project(directory):
    directory=Path(directory); meta=project_meta(directory)
    text=(directory/'say.txt').read_text(encoding='utf-8').strip()
    text='\n'.join(line for line in text.splitlines() if not line.startswith('#'))
    count=len(text.split()); words=directory/'words.json'
    duration=count/2.5
    if words.exists():
        aligned=json.loads(words.read_text(encoding='utf-8'))
        if aligned: duration=float(aligned[-1]['end'])
    low,high=duration_band(directory,meta)
    errors=[]
    if not low<=duration<=high: errors.append(f'Duración de guion {duration:.1f}s fuera de [{low},{high}]')
    if not duration or not 1.4<=count/duration<=3.4: errors.append('La voz requiere entre 1,4 y 3,4 palabras por segundo')
    return errors


def check_project(directory):
    directory=Path(directory); meta=project_meta(directory); errors=lint_project(directory)
    resolution(meta)
    path=directory/'shots.json'
    if not path.exists(): path=directory/'plan.json'
    plan=read_plan(path); rows=filas(directory,meta)
    duration=plan[-1]['end_s']; low,high=duration_band(directory,meta)
    if not low<=duration<=high: errors.append(f'Plan fuera de [{low},{high}] segundos')
    median=statistics.median(s['end_s']-s['start_s'] for s in plan)
    if not 3<=median<=8: errors.append('Mediana de plano fuera de 3–8 segundos')
    types={s.get('grafico') for s in plan if s['tipo']=='grafico' and s.get('grafico') in catalogo()}
    if len(types)<6: errors.append('El plan necesita seis tipos de gráfico distintos')
    if len({s.get('capitulo') for s in plan if s.get('capitulo')})<2: errors.append('El plan necesita al menos dos capítulos')
    for s in plan:
        if s['tipo']=='grafico' and s.get('grafico') in REAL_CHARTS:
            if not s.get('titulo') or not s.get('nota'): errors.append(f'Plano {s["id"]}: un gráfico con datos reales lleva titulo y nota (fuente)')
        elif s['tipo']=='grafico':
            render_chart(s['grafico'],rows,.7,size=(640,360),title=s.get('titulo'),note=s.get('nota',''),**s.get('parametros',{}))
        elif s['tipo']=='archivo':
            from render_doc import archive_path
            archive_path(directory,s)
        elif s.get('escena') not in ESCENAS_VALIDAS:
            errors.append(f'Plano {s["id"]}: escena no reconocida')
    words=directory/'words.json'
    if words.exists():
        aligned=json.loads(words.read_text(encoding='utf-8'))
        if not aligned or abs(float(aligned[-1]['end'])-duration)>2: errors.append('Plan y palabras difieren más de dos segundos')
    if not meta.get('demo'):
        if meta.get('datos_sinteticos'): errors.append('Sustituye los datos sintéticos y marca datos_sinteticos=false')
        from plan_check import check_facts
        errors.extend(check_facts(directory))
    return errors


def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('directory',type=Path)
    p.add_argument('--lint',action='store_true'); p.add_argument('--json',action='store_true')
    a=p.parse_args()
    try: errors=lint_project(a.directory) if a.lint else check_project(a.directory)
    except (OSError,ValueError,KeyError,TypeError,IndexError) as exc: errors=[str(exc)]
    result={'gate':'lint_doc' if a.lint else 'plan_check','passed':not errors,'errors':errors}
    if not a.lint:
        from plan_check import save_gate
        save_gate(a.directory,not errors,errors)
    print(json.dumps(result,ensure_ascii=False,indent=2) if a.json else ('FALLA — '+'; '.join(errors) if errors else 'PASA — guion y plan documental'))
    return 1 if errors else 0


if __name__=='__main__': sys.exit(main())
