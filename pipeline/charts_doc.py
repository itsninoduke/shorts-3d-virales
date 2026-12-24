#!/usr/bin/env python3
"""Diez gráficos editoriales deterministas. Pillow; sin red ni servicios externos.

CSV: pais,region,anio,poblacion,valor,ingreso,lat,lon,grupo.
JSON: lista de esas filas o {"filas": [...], "nota": "..."}.
Los campos adicionales solo se exigen cuando el gráfico los necesita.
"""
import argparse
import csv
import json
import math
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
import sys
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[1]
RED, BLUE, INK, GRAY = '#CE493F', '#4789AD', '#34383C', '#9A9FA4'
TITLE_INK = '#000000'  # títulos en negro, tinta >= 4 % del alto del cuadro
PALETTE = (BLUE, RED, '#D9AA58', '#82AAA2', '#9D94B6', '#B8BFC5')
NUMERIC = ('anio', 'poblacion', 'valor', 'ingreso', 'lat', 'lon')


def load_data(path):
    path = Path(path)
    if path.suffix.lower() == '.csv':
        with path.open(encoding='utf-8-sig', newline='') as handle:
            rows = list(csv.DictReader(handle))
    elif path.suffix.lower() == '.json':
        rows = json.loads(path.read_text(encoding='utf-8'))
        if isinstance(rows, dict):
            rows = rows.get('filas')
    else:
        raise ValueError('Usa datos.csv o datos.json')
    if not isinstance(rows, list) or not rows:
        raise ValueError('Los datos deben contener una lista no vacía de filas')
    result, keys = [], set()
    for index, row in enumerate(rows, 1):
        if not isinstance(row, dict) or not str(row.get('pais', '')).strip():
            raise ValueError(f'Fila {index}: falta pais')
        item = dict(row)
        for name in NUMERIC:
            value = item.get(name)
            if value not in ('', None):
                try:
                    item[name] = float(value)
                except (TypeError, ValueError):
                    raise ValueError(f'Fila {index}: {name} no es numérico') from None
                if not math.isfinite(item[name]):
                    raise ValueError(f'Fila {index}: {name} debe ser finito')
            else:
                item.pop(name, None)
        for name in ('anio', 'poblacion', 'valor'):
            if name not in item:
                raise ValueError(f'Fila {index}: falta {name}')
        if item['anio'] != int(item['anio']) or item['poblacion'] < 0:
            raise ValueError(f'Fila {index}: año entero y población no negativa')
        if 'lat' in item and not -90 <= item['lat'] <= 90:
            raise ValueError(f'Fila {index}: lat fuera de [-90,90]')
        if 'lon' in item and not -180 <= item['lon'] <= 180:
            raise ValueError(f'Fila {index}: lon fuera de [-180,180]')
        key = (item['pais'], item['anio'])
        if key in keys:
            raise ValueError(f'Fila {index}: país/año duplicado')
        keys.add(key)
        result.append(item)
    return result


@lru_cache(maxsize=64)
def font(size, bold=False):
    name = 'DM-Sans-700.ttf' if bold else 'DM-Sans-400.ttf'
    path = ROOT / 'recursos/fonts' / name
    return ImageFont.truetype(str(path), max(1, round(size)))


def number(value):
    if abs(value) >= 1e9:
        return f'{value / 1e9:.1f} mil M'.replace('.', ',')
    if abs(value) >= 1e6:
        return f'{value / 1e6:.1f} M'.replace('.', ',')
    if abs(value) >= 1e3:
        return f'{value / 1e3:.1f} mil'.replace('.', ',')
    return f'{value:g}'.replace('.', ',')


def ease(t):
    t = max(0., min(1., float(t)))
    return 1 - (1 - t) ** 3


@lru_cache(maxsize=4)
def background(size):
    w, h = size
    image = Image.new('RGB', size)
    draw = ImageDraw.Draw(image)
    for y in range(h):
        c = round(232 + 6 * (1 - abs(2 * y / h - 1)))
        draw.line((0, y, w, y), fill=(c, c, c))
    return image


PIE_BANDA, PIE_TEXTO = '#3A3E41', '#E4E6E8'


class Canvas:
    """Coordenadas de diseño 1920×1080, escaladas al tamaño de salida."""
    def __init__(self, size, title, note='', tsize=76):
        self.image = background(tuple(size)).copy()
        self.draw = ImageDraw.Draw(self.image)
        self.s = size[0] / 1920
        self.text((960, 84), title, tsize, TITLE_INK, 'mm', True, max_width=1800)
        if note:
            self.pie_fuente(note)

    def pie_fuente(self, note):
        """Pie obligatorio: banda gris oscura a todo lo ancho (G02)."""
        self.rect((0, 1038, 1920, 1080), PIE_BANDA)
        self.text((48, 1059), note, 22, PIE_TEXTO, 'lm', max_width=1824)

    def text(self, xy, text, size=30, color=INK, anchor='la', bold=False, max_width=None):
        face = font(size * self.s, bold)
        if max_width and face.getlength(str(text)) > max_width * self.s:
            raise ValueError(f'Texto demasiado largo: {text!r}. Abrevia o divide el plano.')
        self.draw.text(tuple(v * self.s for v in xy), str(text), font=face, fill=color, anchor=anchor)

    def line(self, points, color='#B8BDC1', width=2):
        self.draw.line([(x*self.s, y*self.s) for x,y in points], fill=color, width=max(1, round(width*self.s)))

    def rect(self, box, color):
        self.draw.rectangle(tuple(v*self.s for v in box), fill=color)

    def poly(self, points, color):
        if len(points) >= 3:
            self.draw.polygon([(x*self.s, y*self.s) for x,y in points], fill=color)

    def circle(self, x, y, r, color):
        if r > 0:
            self.draw.ellipse(((x-r)*self.s, (y-r)*self.s, (x+r)*self.s, (y+r)*self.s), fill=color)

    def axes(self, maximum, label='Valor', bottom=870):
        for i in range(5):
            y = bottom - i * 150
            self.line([(220,y),(1750,y)], '#D0D3D5')
            self.text((200,y), number(maximum*i/4), 24, GRAY, 'rm')
        self.text((220,200), label, 27)


def snapshot(rows, year=None):
    year = max(r['anio'] for r in rows) if year is None else float(year)
    found = [r for r in rows if r['anio'] == year]
    if not found:
        raise ValueError(f'No hay datos para el año {year:g}')
    return found


def require(rows, *fields):
    if not rows or any(any(k not in r or r[k] == '' for k in fields) for r in rows):
        raise ValueError('Este gráfico necesita: ' + ', '.join(fields))


def color(row):
    return RED if row.get('grupo') == 'rojo' else BLUE


def _canvas(size, title, default, note):
    return Canvas(size, title or default, note)


def area_apilada(rows, progress=1, year=None, size=(1920,1080), title=None, note='', **kw):
    require(rows, 'region')
    c = _canvas(size,title,'Población por región',note)
    years = sorted({r['anio'] for r in rows}); regions = sorted({r['region'] for r in rows})
    if len(years) < 2:
        raise ValueError('El área apilada necesita al menos dos años')
    if len(regions) > len(PALETTE):
        raise ValueError('Usa hasta seis regiones para conservar una leyenda legible')
    values = [[sum(r['poblacion'] for r in rows if r['region']==reg and r['anio']==y) for y in years] for reg in regions]
    top = max(sum(v[i] for v in values) for i in range(len(years))) or 1
    c.axes(top,'Población')
    baseline = [0.] * len(years)
    for index,(reg,vals) in enumerate(zip(regions,values)):
        upper = [a+b for a,b in zip(baseline,vals)]
        x = lambda i: 220 + 1530*(years[i]-years[0])/(years[-1]-years[0])
        pts = [(x(i),870-600*upper[i]/top) for i in range(len(years))]
        pts += [(x(i),870-600*baseline[i]/top) for i in reversed(range(len(years)))]
        c.poly(pts,PALETTE[index]); baseline=upper
        c.text((230+index*270,940),reg,25,PALETTE[index])
    # Revelado horizontal sin alterar la escala de los valores.
    boundary = round((220+1530*ease(progress))*c.s)
    clean = background(tuple(size))
    c.image.paste(clean.crop((boundary,round(250*c.s),size[0],round(880*c.s))), (boundary,round(250*c.s)))
    for y in (years[0],years[-1]):
        c.text((220+1530*(y-years[0])/(years[-1]-years[0]),900),int(y),28,GRAY,'mm')
    return c.image


def interpolate_year(rows, year):
    years=sorted({r['anio'] for r in rows})
    if not years[0] <= year <= years[-1]:
        raise ValueError('Año de animación fuera de los datos')
    a=max(y for y in years if y<=year); b=min(y for y in years if y>=year)
    left={r['pais']:r for r in snapshot(rows,a)}; right={r['pais']:r for r in snapshot(rows,b)}
    if set(left) != set(right):
        raise ValueError('La animación entre años necesita los mismos países en ambos años')
    t=(year-a)/(b-a) if b>a else 0
    return [{**v, **{k:v[k]+(right[p][k]-v[k])*t for k in NUMERIC if k in v and k in right[p]}}
            for p,v in left.items()]


def burbujas_log(rows, progress=1, year=None, size=(1920,1080), title=None, note='', **kw):
    require(rows,'ingreso')
    if any(r['ingreso']<=0 or r['valor']<0 for r in rows):
        raise ValueError('Logaritmo: ingreso > 0 y valor >= 0')
    years=sorted({r['anio'] for r in rows})
    yr = years[0]+(years[-1]-years[0])*max(0,min(1,progress)) if year is None else float(year)
    items=interpolate_year(rows,yr)
    c=_canvas(size,title,'Países a lo largo del tiempo',note)
    low=math.floor(math.log10(min(r['ingreso'] for r in rows))); high=max(low+1,math.ceil(math.log10(max(r['ingreso'] for r in rows))))
    top=max(r['valor'] for r in rows) or 1; pop=max(r['poblacion'] for r in rows) or 1
    c.axes(top); c.text((960,970),'Ingreso · escala logarítmica',30,INK,'mm')
    for n in range(low,high+1):
        x=220+1530*(n-low)/(high-low); c.line([(x,270),(x,870)],'#D4D6D8')
        c.text((x,910),number(10**n),26,GRAY,'mm')
    c.text((1640,200),str(round(yr)),68,GRAY,'mm')
    for r in sorted(items,key=lambda r:-r['poblacion']):
        x=220+1530*(math.log10(r['ingreso'])-low)/(high-low); y=870-600*r['valor']/top
        radius=48*math.sqrt(r['poblacion']/pop)*ease(min(1,progress*5))
        c.circle(x,y,radius,color(r))
        if len(items)<=12:
            c.text((x,y-radius-12),r['pais'],22,INK,'mb')
    return c.image


def barras_paises(rows, progress=1, year=None, size=(1920,1080), title=None, note='', cutoff=None, **kw):
    items=sorted(snapshot(rows,year),key=lambda r:r['valor'])
    if len(items)>250:
        raise ValueError('Las franjas admiten hasta 250 países')
    c=_canvas(size,title,f'{len(items)} países ordenados',note)
    cut=float(cutoff) if cutoff is not None else items[len(items)//2]['valor']
    ncut=sum(r['valor']<cut for r in items); width=1520/len(items)
    for i,r in enumerate(items):
        if i < len(items)*ease(progress):
            c.rect((200+i*width,400,200+(i+1)*width-max(.5,width*.08),750),RED if r['valor']<cut else BLUE)
    x=200+1520*ncut/len(items); c.line([(x,310),(x,820)],INK,4)
    c.text((x,280),f'Corte: {number(cut)}',40,INK,'mm')
    c.text((200,860),f'{ncut} por debajo',36,RED)
    c.text((1720,860),f'{len(items)-ncut} en el corte o por encima',36,BLUE,'ra')
    c.text((960,950),'Una franja = un país · orden ascendente',30,GRAY,'mm')
    return c.image


def ranking(rows, progress=1, year=None, size=(1920,1080), title=None, note='', **kw):
    items=sorted(snapshot(rows,year),key=lambda r:-r['valor'])[:7]
    c=_canvas(size,title,'Lista ordenada',note)
    active=round((len(items)-1)*ease(progress))
    for i,r in enumerate(items):
        c.text((400,240+100*i),f'{i+1:02d}   {r["pais"]}   {number(r["valor"])}',51,INK if i==active else '#B1B4B7')
    y=270+100*(len(items)-1)*ease(progress)
    c.line([(240,y),(350,y)],BLUE,8); c.poly([(350,y),(325,y-18),(325,y+18)],BLUE)
    return c.image


def puntos_100(rows, progress=1, year=None, size=(1920,1080), title=None, note='', percentage=None, **kw):
    value=float(percentage) if percentage is not None else snapshot(rows,year)[0]['valor']
    if not 0<=value<=100:
        raise ValueError('puntos_100 necesita un porcentaje entre 0 y 100')
    c=_canvas(size,title,'De cada 100 personas',note)
    for i in range(100):
        c.circle(480+i%10*64,270+i//10*64,19,RED if i<round(value)*ease(progress) else '#CDD1D4')
    c.text((1450,490),f'{number(value)} %',105,RED,'mm',True)
    c.text((1450,600),'Cada punto representa 1 %',30,INK,'mm')
    c.text((1450,650),'Conteo redondeado a personas',25,GRAY,'mm')
    return c.image


def mapa_burbujas(rows, progress=1, year=None, size=(1920,1080), title=None, note='', **kw):
    items=snapshot(rows,year); require(items,'lat','lon')
    c=_canvas(size,title,'Población en el mapa',note)
    # Retícula geográfica original: sin fronteras inventadas ni datos cartográficos externos.
    for lon in range(-180,181,60):
        x=200+(lon+180)/360*1520; c.line([(x,240),(x,880)],'#CDD2D5'); c.text((x,900),f'{lon}°',24,GRAY,'mm')
    for lat in range(-90,91,30):
        y=880-(lat+90)/180*640; c.line([(200,y),(1720,y)],'#CDD2D5'); c.text((180,y),f'{lat}°',24,GRAY,'rm')
    largest=max(r['poblacion'] for r in items) or 1
    for r in sorted(items,key=lambda r:-r['poblacion']):
        x=200+(r['lon']+180)/360*1520; y=880-(r['lat']+90)/180*640
        c.circle(x,y,48*math.sqrt(r['poblacion']/largest)*ease(progress),color(r))
    c.text((960,970),'Longitud / latitud · área proporcional a población',28,GRAY,'mm')
    return c.image


def comparacion(rows, progress=1, year=None, size=(1920,1080), title=None, note='', countries=None, **kw):
    items=snapshot(rows,year)
    if countries:
        lookup={r['pais']:r for r in items}
        items=[lookup[p] for p in countries]
    if len(items)<2:
        raise ValueError('La comparación necesita dos países')
    c=_canvas(size,title,'Dos países, dos perspectivas',note)
    c.line([(960,200),(960,930)],'#B9BEC2',2)
    for i,r in enumerate(items[:2]):
        x=220+960*i; offset=(1-ease(progress))*(120 if i else -120); x+=offset
        col=(RED,BLUE)[i]
        c.rect((x,260,x+520,350),col); c.text((x+260,305),r['pais'],42,'white','mm',True,max_width=500)
        c.text((x+260,500),number(r['valor']),100,col,'mm',True)
        c.text((x+260,600),'Valor',32,INK,'mm')
        c.text((x+260,730),number(r['poblacion']),57,INK,'mm')
        c.text((x+260,800),'Población',32,GRAY,'mm')
    return c.image


def lineas(rows, progress=1, year=None, size=(1920,1080), title=None, note='', countries=None, **kw):
    c=_canvas(size,title,'Evolución por país',note)
    names=countries or sorted({r['pais'] for r in rows})[:4]
    years=sorted({r['anio'] for r in rows})
    if len(years)<2:
        raise ValueError('Las líneas necesitan dos años')
    vals=[r['valor'] for r in rows if r['pais'] in names]
    lo=min(0,min(vals)); hi=max(vals); span=max(1,hi-lo)
    for j in range(5):
        y=870-600*j/4; c.line([(220,y),(1720,y)],'#D0D3D5'); c.text((200,y),number(lo+span*j/4),25,GRAY,'rm')
    reveal=years[0]+(years[-1]-years[0])*ease(progress)
    for i,name in enumerate(names):
        series=sorted([r for r in rows if r['pais']==name],key=lambda r:r['anio'])
        for a,b in zip(series,series[1:]):
            if a['anio']>reveal: break
            t=min(1,(reveal-a['anio'])/(b['anio']-a['anio']))
            xy=lambda yr,v:(220+1500*(yr-years[0])/(years[-1]-years[0]),870-600*(v-lo)/span)
            c.line([xy(a['anio'],a['valor']),xy(a['anio']+(b['anio']-a['anio'])*t,a['valor']+(b['valor']-a['valor'])*t)],PALETTE[i%6],6)
        c.text((240+i*380,950),name,30,PALETTE[i%6])
    for y in (years[0],years[-1]): c.text((220+1500*(y-years[0])/(years[-1]-years[0]),905),int(y),27,GRAY,'mm')
    return c.image


def barras(rows, progress=1, year=None, size=(1920,1080), title=None, note='', **kw):
    items=sorted(snapshot(rows,year),key=lambda r:-r['valor'])[:8]
    if any(r['valor']<0 for r in items): raise ValueError('Las barras requieren valores no negativos')
    c=_canvas(size,title,'Comparación de valores',note); top=max(r['valor'] for r in items) or 1
    for i,r in enumerate(items):
        y=240+i*85; width=1100*r['valor']/top*ease(progress)
        c.text((410,y+23),r['pais'],31,INK,'rm',max_width=320)
        c.rect((440,y,440+width,y+46),color(r)); c.text((470+width,y+23),number(r['valor']),29,INK,'lm')
    c.text((440,970),'Longitud proporcional al valor · base cero',28,GRAY)
    return c.image


def anillo(rows, progress=1, year=None, size=(1920,1080), title=None, note='', percentage=None, **kw):
    value=float(percentage) if percentage is not None else snapshot(rows,year)[0]['valor']
    if not 0<=value<=100: raise ValueError('El anillo necesita un porcentaje entre 0 y 100')
    c=_canvas(size,title,'Una parte del total',note); box=tuple(v*c.s for v in (660,240,1260,840))
    c.draw.arc(box,0,360,fill='#CBD0D4',width=round(75*c.s))
    if value*ease(progress)>0:
        c.draw.arc(box,-90,-90+3.6*value*ease(progress),fill=RED,width=round(75*c.s))
    c.text((960,540),f'{number(value)} %',94,INK,'mm',True)
    c.text((960,930),'Proporción del total',32,GRAY,'mm')
    return c.image


CHARTS = {fn.__name__:fn for fn in (area_apilada,burbujas_log,barras_paises,ranking,puntos_100,
                                    mapa_burbujas,comparacion,lineas,barras,anillo)}


# Gráficos con datos reales (charts_doc_real.py; datos en recursos/datos_reales_ejemplo.json o meta.json «datos_reales»):
# el formato los produce de verdad y qa_doc / plan_doc los reconocen como parte del catálogo.
REAL_CHARTS=('area_nacimientos','burbujas_hijos','franjas_ingreso','matriz_paises','ranking_nombres',
             'enjambre_extremos','circulo_escala','rejillas_100')


def catalogo():
    """Todos los tipos de `grafico` válidos: los 10 genéricos + los de datos reales."""
    return set(CHARTS)|set(REAL_CHARTS)


def render_chart(kind, rows, progress=1, **kwargs):
    if kind not in CHARTS: raise ValueError(f'Tipo de gráfico desconocido: {kind}')
    extra={'percentage'} if kind in ('puntos_100','anillo') else {'cutoff'} if kind=='barras_paises' else {'countries'} if kind in ('comparacion','lineas') else set()
    unknown=set(kwargs)-{'size','title','note','year'}-extra
    if unknown: raise ValueError('Parámetros desconocidos para este gráfico: '+', '.join(sorted(unknown)))
    for name,value in [('progress',progress)]+[(k,kwargs[k]) for k in ('year','percentage','cutoff') if kwargs.get(k) is not None]:
        if not math.isfinite(float(value)): raise ValueError(f'{name} debe ser finito')
    size=tuple(kwargs.get('size',(1920,1080)))
    if size[0]*9 != size[1]*16 or min(size)<180: raise ValueError('El gráfico requiere 16:9 y altura >=180')
    if not rows: raise ValueError('No hay datos')
    return CHARTS[kind](rows,progress=progress,**kwargs)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('datos',type=Path); p.add_argument('--tipo',choices=CHARTS,required=True)
    p.add_argument('-o','--out',type=Path,required=True); p.add_argument('--progress',type=float,default=1)
    p.add_argument('--titulo'); p.add_argument('--year',type=float); p.add_argument('--resolution',choices=('1080','1440'),default='1080')
    a=p.parse_args()
    try:
        size=(1920,1080) if a.resolution=='1080' else (2560,1440)
        im=render_chart(a.tipo,load_data(a.datos),a.progress,title=a.titulo,year=a.year,size=size)
        a.out.parent.mkdir(parents=True,exist_ok=True); im.save(a.out)
    except (OSError,ValueError,KeyError,TypeError) as exc:
        p.exit(1,f'FALLA — {exc}\n')
    print(f'PASA — {a.out}')


if __name__=='__main__': main()
