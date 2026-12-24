#!/usr/bin/env python3
"""Genera nuestras 12 caras y cinco telas con Pillow; sin imágenes externas."""
import argparse
import random
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

EXPRESIONES = ('neutra','sonrisa','sorpresa','grito','malvada','llanto',
               'ojos_blancos','estornudo','enfado','presumido','asustado','dormido')
ROPAS = ('blanca','cuadros','mom','traje','hacker')


def face(expression):
    if expression not in EXPRESIONES:
        raise ValueError(f'Expresión desconocida: {expression}')
    im = Image.new('RGBA',(512,512),(0,0,0,0)); d = ImageDraw.Draw(im)
    black = '#17151B'
    for x in (165,347):
        if expression == 'dormido':                          # párpados cerrados
            d.arc((x-38,150,x+38,222),15,165,fill=black,width=15)
        elif expression == 'estornudo':                      # ojos apretados: > <
            s = 1 if x<256 else -1
            d.line([(x-34*s,180),(x+25*s,205),(x-34*s,222)],fill=black,width=15)
        elif expression == 'malvada':
            d.ellipse((x-42,149,x+42,241),fill=(0,235,255,90))
            d.ellipse((x-26,163,x+26,224),fill='#32F4FF')
            d.line((x-40,144,x+35,172),fill=black,width=15)
        elif expression in ('asustado','ojos_blancos','sorpresa','grito'):
            d.ellipse((x-40,145,x+40,238),fill='white',outline=black,width=9)
            if expression != 'ojos_blancos':
                d.ellipse((x-13,173,x+13,208),fill=black)
        elif expression == 'presumido' and x == 347:
            d.line((x-30,200,x+32,190),fill=black,width=16)
        else:
            d.ellipse((x-19,165,x+19,228),fill=black)
        if expression in ('enfado','asustado','llanto'):
            direction = 1 if x<256 else -1
            tilt = 20*direction*(1 if expression=='enfado' else -1)
            d.line((x-38,141-tilt,x+38,141+tilt),fill=black,width=13)
        if expression == 'llanto':
            d.rounded_rectangle((x-14,229,x+14,335),radius=14,fill='#32B9FF')
    if expression in ('sorpresa','grito','asustado'):
        w,h = (38,45) if expression == 'sorpresa' else (62,77)
        d.ellipse((256-w,340-h,256+w,340+h),fill=black)
        if expression == 'grito':
            d.ellipse((218,363,290,406),fill='#EF677D')
    elif expression in ('sonrisa','malvada'):
        d.pieslice((145,258,367,400),0,180,fill=black)
        d.rectangle((164,330,348,351),fill='white')
        if expression == 'malvada':
            for x in range(180,340,28): d.line((x,330,x,351),fill=black,width=3)
    elif expression in ('enfado','llanto'):
        d.arc((190,315,322,405),185,355,fill=black,width=14)
    elif expression == 'estornudo':
        d.polygon([(180,330),(325,305),(310,385)],fill=black)
        d.line((345,300,400,273),fill='#8ED7EA',width=10)
    elif expression == 'presumido':
        d.arc((179,285,330,370),10,150,fill=black,width=14)
    elif expression == 'ojos_blancos':
        d.line((206,350,306,350),fill=black,width=13)
    else:
        d.arc((200,285,312,350),10,170,fill=black,width=11)
    return im


def cloth(name):
    if name not in ROPAS: raise ValueError(f'Ropa desconocida: {name}')
    colors = dict(blanca='#F4F1E9',cuadros='#16864F',mom='#B836E5',traje='#16191E',hacker='#101418')
    im = Image.new('RGB',(512,512),colors[name]); d=ImageDraw.Draw(im)
    if name=='cuadros':
        for i in range(0,512,64):
            d.rectangle((i,0,i+20,511),fill='#0A5032'); d.rectangle((0,i,511,i+20),fill='#0A5032')
        for i in range(25,512,64):
            d.line((i,0,i,511),fill='#BFD963',width=4); d.line((0,i,511,i),fill='#BFD963',width=4)
    elif name=='blanca':
        d.polygon([(0,0),(230,0),(256,72),(282,0),(511,0),(511,22),(290,22),(256,100),(222,22),(0,22)],fill='#254776')
        # Emblema geométrico original, sin marca de juego.
        d.ellipse((224,180,288,244),fill='#263765')
        d.polygon([(256,191),(267,211),(280,216),(262,226),(251,240),(247,221),(233,212),(250,209)],fill='#F5CE55')
    elif name=='traje':
        d.polygon([(184,0),(328,0),(256,440)],fill='#FAF8EE')
        d.polygon([(237,10),(275,10),(265,55),(285,331),(256,380),(227,331),(247,55)],fill='#DD252C')
        d.line((180,0,210,260,159,315),fill='#454A55',width=10)
        d.line((332,0,302,260,353,315),fill='#454A55',width=10)
    elif name=='mom':
        font = ImageFont.truetype(str(Path(__file__).resolve().parents[1]/'recursos/fonts/Montserrat-700.ttf'),84)
        d.text((256,210),'MOM',font=font,anchor='mm',fill='white')
    else:
        rng=random.Random(16)
        font=ImageFont.truetype(str(Path(__file__).resolve().parents[1]/'recursos/fonts/DM-Mono-400.ttf'),24)
        for x in range(12,512,28):
            for y in range(rng.randrange(24),512,28):
                d.text((x,y),str(rng.randrange(2)),font=font,fill=rng.choice(('#14AD55','#2FF782','#126633')))
    return im


def generate(out):
    out=Path(out); out.mkdir(parents=True,exist_ok=True)
    for name in EXPRESIONES: face(name).save(out/f'cara_{name}.png')
    for name in ROPAS: cloth(name).save(out/f'ropa_{name}.png')
    return out


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True)
    print(generate(p.parse_args().out))
