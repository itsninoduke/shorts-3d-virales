#!/usr/bin/env python3
"""Gate del MP4 PSX: cortes reales, ritmo, aspecto y presencia de piel.

La piel es una heurística de color/componentes, no reconocimiento de personas.
Mide el video; solo si el conteo de cortes queda corto consulta los inicios de plano de shots.json (ver TOL_CORTES_INVISIBLES). Tres muestras por plano detectado.
"""
import argparse
import json
import math
import re
import statistics
import subprocess
import sys
from pathlib import Path

from PIL import Image

sys.path.insert(0,str(Path(__file__).resolve().parent))
import qa_look
import registro

SCENE_THRESHOLD=.30
# W56: planos contiguos casi iguales (mismo fondo, solo cambia un rótulo o la cámara) no cruzan el umbral de escena.
# Si el plan trae todos los cortes y la detección encuentra solo cortes del plan, se cuenta contra el plan con esta
# tolerancia: hasta max(TOL_CORTES_INVISIBLES, 10 % de los planos) cortes sin detectar.
TOL_CORTES_INVISIBLES=4
TOL_CORTE_S=.10
# fps mínimo de análisis: el del JSON de low-poly/psx.
MIN_FPS=registro.get_format('low-poly',estilo='psx')['fps']


def detect_cuts(video,duration,threshold=SCENE_THRESHOLD,fps=None):
    if not math.isfinite(threshold) or not 0<threshold<1:
        raise ValueError("El umbral de corte debe estar entre 0 y 1")
    # Conserva todos los cuadros. A menos de MIN_FPS (JSON del formato) repite cuadros para que la
    # medida scene (que usa la diferencia anterior) no dependa del slideshow a 1/s.
    # No se agrupan cortes próximos para ocultar flashes o planos demasiado cortos.
    fps=qa_look.probe(video)["fps"] if fps is None else fps
    hold=f"fps={MIN_FPS:g}," if fps<MIN_FPS else ""
    result=subprocess.run(["ffmpeg","-hide_banner","-nostdin","-i",str(video),
                           "-vf",f"{hold}scale=135:240:flags=neighbor,select='gt(scene,{threshold})',showinfo",
                           "-an","-f","null","-"],capture_output=True,text=True, encoding="utf-8", errors="replace")
    if result.returncode:
        raise ValueError("No se pudo detectar cortes: "+result.stderr[-300:])
    cuts=sorted({float(t) for t in re.findall(r"pts_time:([\d.e+-]+)",result.stderr)
                 if 0<float(t)<duration-1e-6})
    return [0.]+cuts+[duration]


def human_skin(image):
    """Componentes de piel compatibles con cara/manos; excluye fondos uniformes.

    Umbrales amplios en YCbCr y RGB. Puede confundir madera con piel y perder
    caras pequeñas o iluminadas de azul: sus resultados deben revisarse a ojo.
    """
    im=image.convert("RGB").resize((135,240),Image.Resampling.NEAREST)
    yc=im.convert("YCbCr")
    rgb=list(getattr(im,"get_flattened_data",im.getdata)())
    ycc=list(getattr(yc,"get_flattened_data",yc.getdata)())
    mask=set()
    for i,((r,g,b),(y,cb,cr)) in enumerate(zip(rgb,ycc)):
        row=i//135
        # Omite rótulos superiores y subtítulos; conserva manos/piernas al pie.
        if row<24 or 158<=row<184:
            continue
        if (35<y<239 and 76<=cb<=133 and 132<=cr<=181 and r>g*1.02
                and r-b>10 and max(r,g,b)-min(r,g,b)>13):
            mask.add(i)
    raw=len(mask)/(135*240)
    valid=[]
    while mask:
        seed=mask.pop(); stack=[seed]; component=[seed]
        while stack:
            p=stack.pop(); x,y=p%135,p//135
            for n in (p-1 if x else -1,p+1 if x<134 else -1,p-135 if y else -1,p+135 if y<239 else -1):
                if n in mask:
                    mask.remove(n); stack.append(n); component.append(n)
        if len(component)<14:
            continue
        xs=[i%135 for i in component]; ys=[i//135 for i in component]
        w,h=max(xs)-min(xs)+1,max(ys)-min(ys)+1
        fraction=len(component)/(135*240)
        if w<.9*135 and .25<=w/h<=2.8 and .0005<=fraction<=.28 and len(component)/(w*h)>.20:
            valid.append({"pixels":len(component),"bbox":[min(xs),min(ys),w,h]})
    fraction=sum(c["pixels"] for c in valid)/(135*240)
    return {"present":fraction>.006,"skin_fraction":fraction,"raw_skin_fraction":raw,
            "components":valid}


def contar_contra_plan(boundaries,plan_cuts):
    """(planos del plan, cortes no detectados, cortes detectados fuera del plan). plan_cuts = inicios de planos 2..N."""
    det=boundaries[1:-1]
    sin_detectar=[p for p in plan_cuts if not any(abs(p-d)<=TOL_CORTE_S for d in det)]
    fuera=[d for d in det if not any(abs(p-d)<=TOL_CORTE_S for p in plan_cuts)]
    return len(plan_cuts)+1,sin_detectar,fuera


def verdict(duration,boundaries,skin_by_shot,look,perfil=None,plan_cuts=None):
    lim=registro.get_format('low-poly',estilo='psx',perfil=perfil)['plan']
    dmin,dmax=lim['duration_s']['min'],lim['duration_s']['max']
    cmin,cmax=lim['count']['min'],lim['count']['max']
    mmin,mmax=lim['median_s']['min'],lim['median_s']['max']
    lengths=[b-a for a,b in zip(boundaries,boundaries[1:])]
    if not lengths or len(skin_by_shot)!=len(lengths):
        raise ValueError("Faltan muestras de los planos detectados")
    median=statistics.median(lengths)
    shot_fraction=sum(sum(samples)/len(samples)>=.5 for samples in skin_by_shot)/len(lengths)
    samples=[s for shot in skin_by_shot for s in shot]
    shot_count_check={"check":"shot_count","value":len(lengths),"passed":cmin<=len(lengths)<=cmax}
    if not shot_count_check["passed"] and plan_cuts:
        n_plan,sin_detectar,fuera=contar_contra_plan(boundaries,plan_cuts)
        if cmin<=n_plan<=cmax and not fuera and len(sin_detectar)<=max(TOL_CORTES_INVISIBLES,math.ceil(.10*n_plan)):
            shot_count_check.update(passed=True,contra_plan=n_plan,cortes_invisibles=sin_detectar)
    checks=[{"check":"duration","value":duration,"passed":dmin<=duration<=dmax},
            shot_count_check,
            {"check":"shot_median","value":median,"passed":mmin-1e-6<=median<=mmax+1e-6},
            {"check":"human_shot_fraction","value":shot_fraction,"passed":shot_fraction>.30},
            {"check":"qa_look","passed":bool(look.get("passed"))}]
    reasons=[f"{c['check']} FALLA"+(f": {c['value']}" if 'value' in c else "") for c in checks if not c["passed"]]
    if not look.get("passed"):
        reasons.extend(look.get("reasons",[]))
    return {"gate":"qa_lowpoly_psx","passed":not reasons,"status":"FALLA" if reasons else "PASA",
            "reasons":reasons,"checks":checks,"cut_times":boundaries[1:-1],"shot_durations":lengths,
            "human_frame_fraction":sum(samples)/len(samples),"human_shot_fraction":shot_fraction,
            "skin_method":"heurística YCbCr/RGB + componentes; 3 cuadros/plano, mayoría por plano",
            "scene_threshold":SCENE_THRESHOLD,"perfil":perfil or "corto","look":look}


def check_video(video,perfil=None):
    video=Path(video)
    perfil=perfil or qa_look.perfil_del_proyecto(video)
    scale,_,tol=qa_look.salida(perfil)
    info=qa_look.probe(video)
    boundaries=detect_cuts(video,info["duration"],fps=info["fps"])
    measurements,skins,skin_by_shot=[],[],[]
    for index,(a,b) in enumerate(zip(boundaries,boundaries[1:]),1):
        shot=[]
        for fraction in (.25,.5,.75):
            t=min(a+(b-a)*fraction,info["duration"]-1/info["fps"])
            im=qa_look.extract_frame(video,max(0,t))
            skin=human_skin(im); shot.append(skin["present"])
            skins.append({"shot":index,"time":t,**skin})
            measurements.append({"time":t,**qa_look.measure(im),"blocks_equal":qa_look.block_ratio(im,scale=scale,tol=tol)})
        skin_by_shot.append(shot)
    look=qa_look.evaluate_frames(video,info,measurements,"3 cuadros por plano detectado",salida_perfil=perfil)
    plan_cuts=None
    shots_json=video.parent/"shots.json"
    if shots_json.is_file():
        try:
            plan=json.loads(shots_json.read_text(encoding="utf-8"))
            plan_cuts=[float(x["start_s"]) for x in plan[1:]]
        except (OSError,ValueError,KeyError,TypeError):
            plan_cuts=None
    result=verdict(info["duration"],boundaries,skin_by_shot,look,perfil,plan_cuts)
    result.update({"video":str(video),"frames":skins})
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video",type=Path)
    parser.add_argument("--perfil",help="perfil de duración del formato (p. ej. largo)")
    parser.add_argument("--json",action="store_true")
    parser.add_argument("--out",type=Path,help="informe JSON opcional")
    args=parser.parse_args()
    try:
        result=check_video(args.video,args.perfil)
    except (OSError,ValueError,KeyError,TypeError,IndexError,ZeroDivisionError) as exc:
        result={"gate":"qa_lowpoly_psx","passed":False,"status":"FALLA","reasons":[str(exc)]}
    encoded=json.dumps(result,ensure_ascii=False,indent=2)
    if args.out:
        args.out.write_text(encoded,encoding="utf-8")
    print(encoded if args.json else result["status"]+" — "+("; ".join(result["reasons"]) or "ritmo, aspecto y presencia de piel PSX válidos"))
    return 0 if result["passed"] else 1


if __name__=="__main__":
    sys.exit(main())
