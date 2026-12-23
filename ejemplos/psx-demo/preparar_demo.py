#!/usr/bin/env python3
"""Prepara una prueba visual de 8 planos o una secuencia de 18 planos/27s.

El audio es un tono local de prueba, NO una locución alineada. Los words.json
son datos sintéticos para verificar cortes y rótulos. No publica ni sella gates.
"""
import argparse
import array
import json
import math
import shutil
import wave
from pathlib import Path

HERE=Path(__file__).resolve().parent
# (set, cámara) por composición de escenas.py; los 18 pares son distintos (la prueba corta usa los 8 primeros).
SPEC=[("sala","medium"),("escalera","feet"),("rayos_x","wide"),("jardin","extreme_close"),("micro","medium"),
      ("dato","medium"),("comedor","top"),("aeropuerto","wide"),("consultorio","medium"),("calle","wide"),
      ("cielo","extreme_close"),("sala","wide"),("escalera","medium"),("micro","wide"),("dato","extreme_close"),
      ("jardin","medium"),("comedor","feet"),("aeropuerto","extreme_close")]
MICRO={2,4,5,13,14}


def build(out,complete=False):
    if out.exists():
        raise ValueError("La carpeta de salida ya existe; usa otra para conservar tu trabajo")
    # Mediana 1,2s, duración total 27s, 18 planos. Todos los límites son palabras.
    durations=([1.2]*10+[1.8]*7+[2.4]) if complete else [1.5]*8
    total=round(sum(durations),6)
    words=[{"word":w,"start":round(i*.3,6),"end":round(i*.3+.24,6)} for i,w in
           enumerate((["Esta","prueba","muestra","personajes","escenarios","gestos","objetos","y","cámaras","PSX"]*10)[:round(total/.3)])]
    plan=[];shots=[];cursor=0.
    sets,cameras=[s for s,_ in SPEC],[c for _,c in SPEC]
    for i,duration in enumerate(durations):
        end=round(cursor+duration,6);scene=i if complete else i%8
        shot={"id":i+1,"start_word":round(cursor/.3),"end_word":round(end/.3)-1,
              "start_s":cursor,"end_s":end,"set":sets[scene],"cam_type":cameras[scene],
              "description":f"Prueba visual: {sets[scene]}","demo_scene":scene,"character":"protagonista",
              "grade":scene not in MICRO,"luz":"micro" if scene in MICRO else "sala"}
        plan.append(shot)
        shots.append({**shot,"start_frame":round(cursor*24)+1,"end_frame":round(end*24),
                      "n_frames":round(end*24)-round(cursor*24)})
        cursor=end
    out.mkdir(parents=True)
    for name,value in (("words",words),("plan",plan),("shots",shots),
                       ("meta",{"estilo":"psx","formato":"low-poly","titulo":"Prueba visual PSX",
                                "descripcion":"Datos y audio sintéticos para revisión técnica", "tags":["prueba"],"cta":""}),
                       ("text",[{"t0":s["start_s"],"t1":s["end_s"],"style":"dato","text":"8 HORAS"}
                                 for s in shots if s["demo_scene"] in (5,14)])):
        (out/(name+".json")).write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding="utf-8")
    shutil.copyfile(HERE/"escenas.py",out/"escenas.py")
    rate=16000
    signal=array.array('h',(round(2400*math.sin(i*math.tau*220/rate)*min(1,i/(rate*.1),(total-i/rate)/.1))
                           for i in range(round(total*rate))))
    with wave.open(str(out/"voz_cut.wav"),'wb') as wav:
        wav.setparams((1,2,rate,0,'NONE','not compressed'));wav.writeframes(signal.tobytes())
    return len(shots),total


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,default=HERE/"prueba8")
    p.add_argument("--completo",action="store_true")
    a=p.parse_args()
    try:
        count,duration=build(a.out,a.completo)
    except (OSError,ValueError) as exc:
        p.exit(1,f"FALLA: {exc}\n")
    print(f"PASA — {count} planos, {duration:.1f}s en {a.out}")


if __name__=="__main__":
    main()
