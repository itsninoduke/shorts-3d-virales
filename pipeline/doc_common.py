"""Contrato de planos documental; compartido por montaje y gates."""
import json
import math
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import registro

FORMATO='3d-documental'


def format_fps():
    """fps del JSON del formato documental."""
    return registro.get_format(FORMATO)['fps']


def read_plan(path, fps=None, duration=None):
    fps=format_fps() if fps is None else fps
    path=Path(path)
    plan=json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(plan,list) or not plan: raise ValueError('El plan debe ser una lista no vacía')
    words=None; result=[]; previous=0
    for index,raw in enumerate(plan):
        if not isinstance(raw,dict): raise ValueError('Cada plano debe ser un objeto')
        s=dict(raw)
        if 'start_frame' in s and 'end_frame' in s:
            a,b=(int(s['start_frame'])-1)/fps,int(s['end_frame'])/fps
        elif 'start_s' in s and 'end_s' in s:
            a,b=float(s['start_s']),float(s['end_s'])
        elif s.get('start_word') is not None:
            if words is None: words=json.loads((path.parent/'words.json').read_text(encoding='utf-8'))
            a=0 if index==0 else float(words[int(s['start_word'])]['start'])
            b=float(words[int(plan[index+1]['start_word'])]['start']) if index+1<len(plan) else float(duration or words[-1]['end'])
        else: raise ValueError(f'Plano {index+1}: faltan tiempos')
        if not all(math.isfinite(v) for v in (a,b)) or not 0<=a<b or abs(a-previous)>1/fps+.00001:
            raise ValueError(f'Plano {index+1}: tiempos no válidos o no contiguos desde cero')
        if round(b*fps)<=round(a*fps): raise ValueError('Cada plano debe durar al menos un cuadro')
        s.update(id=index+1,start_s=a,end_s=b,start_frame=round(a*fps)+1,end_frame=round(b*fps))
        s.setdefault('tipo','grafico' if 'grafico' in s else 'escena')
        if s['tipo'] not in ('grafico','escena','archivo'): raise ValueError(f'Tipo de plano desconocido: {s["tipo"]}')
        result.append(s); previous=b
    if duration is not None and abs(previous-duration)>max(.10,2/fps):
        raise ValueError(f'Plan ({previous:.3f}s) y vídeo ({duration:.3f}s) no coinciden')
    return result


def data_path(directory, meta=None):
    directory=Path(directory); meta=meta or {}
    if meta.get('datos'):
        path=directory/meta['datos']
        if not path.is_file(): raise ValueError('No existe el archivo de datos indicado en meta.json')
        return path
    paths=[directory/n for n in ('datos.csv','datos.json') if (directory/n).exists()]
    if len(paths)!=1: raise ValueError('Deja un solo datos.csv/datos.json o elige meta.json datos')
    return paths[0]


def project_meta(directory):
    path=Path(directory)/'meta.json'
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}


def resolution(meta):
    size=tuple(meta.get('resolution',(1920,1080)))
    if size not in ((1920,1080),(2560,1440)): raise ValueError('Resolución documental: 1920×1080 o 2560×1440')
    return size


def pie_fuente(image, texto, banda='#3A3E41', tinta='#E4E6E8'):
    """Banda gris oscura a todo lo ancho con el pie de fuente (también para stills 3D). Devuelve una imagen nueva."""
    from PIL import ImageDraw, ImageFont
    im = image.convert('RGB').copy(); w, h = im.size
    alto = max(24, round(h * .039))
    d = ImageDraw.Draw(im); d.rectangle((0, h - alto, w, h), fill=banda)
    try:
        face = ImageFont.truetype(str(Path(__file__).resolve().parent.parent / 'recursos/fonts/DM-Sans-400.ttf'), round(alto * .52))
    except OSError:
        face = ImageFont.load_default()
    d.text((round(w * .025), h - alto / 2), texto, font=face, fill=tinta, anchor='lm')
    return im


# Escenas del generador genérico (build_shots) + las del motor de escenas W23 (blender/escenas_doc.py, Cycles).
ESCENAS_GENERICAS=('multitud','familia','parque','ciclo_vida')
ESCENAS_MOTOR=('sala','comedor60','comedorhoy','maternidad','dividida','vida','encuesta','escala')
# `multitud` y `parque` existen en los dos generadores: con "motor": "escenas_doc" en el plano van al motor Cycles.
ESCENAS_VALIDAS=ESCENAS_GENERICAS+ESCENAS_MOTOR


def duration_band(directory, meta=None):
    """(min, max) de duración del documental: perfil del formato (corto/«muestra»); `demo` es la demo de 24–64 s."""
    meta=meta if meta is not None else project_meta(directory)
    if meta.get('demo'):
        d=registro.get_format(FORMATO)['plan']['demo_duration_s']
    else:
        d=registro.get_format(FORMATO,perfil=meta.get('perfil'))['plan']['duration_s']
    return d['min'],d['max']


def usa_motor(shot):
    """True si el plano 3D se dibuja con el motor de escenas (blender/escenas_doc.py, Cycles) y no con build_shots (EEVEE)."""
    return shot.get('tipo')=='escena' and (shot.get('motor')=='escenas_doc' or shot.get('escena') in ESCENAS_MOTOR)


def filas(directory, meta=None):
    """Filas de datos del proyecto. Un documental que solo usa gráficos de datos reales (`meta.json → datos_reales`)
    puede no traer datos.csv/datos.json: devuelve [] en ese caso."""
    from charts_doc import load_data
    meta=meta if meta is not None else project_meta(directory)
    try: return load_data(data_path(directory,meta))
    except ValueError:
        if not meta.get('datos_reales'): raise
        return []
