"""Plantilla documental autocontenida; cifras ficticias identificadas como tales."""
import csv
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import registro

ROOT=Path(__file__).resolve().parents[1]
TYPES=('area_apilada','burbujas_log','barras_paises','ranking','puntos_100',
       'mapa_burbujas','comparacion','lineas','barras','anillo')
TITLES=('Población por región','Países a lo largo del tiempo','Países ordenados',
        'Una lista en movimiento','De cada cien personas','Población en el mapa',
        'Dos países, dos perspectivas','Un cambio a lo largo del tiempo','Comparación de valores','Una parte del total')
NOTE='Datos sintéticos · no representan países reales'


def example_rows():
    rows=[]
    for year in (1950,2025):
        for i in range(198):
            rows.append({'pais':f'País {i+1:03d}','region':f'Región {i%6+1}', 'anio':year,
                         'poblacion':(1000000+(i*179321)%50000000)*(1 if year==1950 else 2),
                         'valor':round(12+(i*3.7)%75+(8 if year==2025 else 0),1),
                         'ingreso':round(150*10**((i%40)/15)*(1 if year==1950 else 1.4),2),
                         'lat':round(-60+(i*7.19)%125,2),'lon':round(-165+(i*13.7)%330,2),
                         'grupo':'rojo' if i<117 else 'azul'})
    return rows


SCENES='''"""Escenas originales. Gráficos y archivo se generan fuera de Blender."""
import kit_doc as doc
import json
from pathlib import Path


def construir(kit, shot):
    meta=json.loads((Path(__file__).parent/'meta.json').read_text(encoding='utf-8'))
    doc.iniciar(shot,__FPS__)   # fps del JSON del formato 3d-documental, fijado al crear el proyecto
    doc.estudio(tuple(meta.get('resolution',(1920,1080))))
    escena=shot.get('escena','multitud')
    if escena=='multitud':
        doc.multitud(**shot.get('multitud',{}))
    elif escena=='familia': doc.familia()
    elif escena=='parque': doc.parque()
    elif escena=='ciclo_vida': doc.ciclo_vida(**shot.get('etiquetas',{}))
    else: raise ValueError(f'Escena desconocida: {escena}')


PLANOS={i:construir for i in range(1,161)}
'''

NARRATION=[
'''¿Cómo puedes contar la historia de una población sin perder a las personas detrás de los números? Este recorrido utiliza datos inventados para mostrar distintas formas de mirar una misma tabla. No describe ningún país real. Cada figura representa una parte del conjunto, y los colores permiten seguir los grupos cuando cambia la escala. Antes de interpretar una diferencia, mira qué estamos contando, cuál es la unidad y a qué año pertenece la observación. Esa lectura inicial prepara todas las comparaciones que vienen después.''',
'''La primera vista reúne a las personas por regiones. Las áreas apiladas permiten comparar el total y sus partes a lo largo del tiempo. Una región puede aumentar su población y reducir su peso relativo si las demás crecen más rápido. Por eso conviene distinguir cantidades de porcentajes. Las burbujas añaden otra dimensión: su superficie representa población. El eje de ingreso es logarítmico. Las distancias iguales indican multiplicaciones iguales, de modo que no debes leerlo como una regla de sumas constantes.''',
'''Ahora cada franja representa un país de esta muestra ficticia. El orden revela una distribución que se pierde cuando solo miramos el promedio. La línea de corte separa dos grupos y conserva el mismo significado durante la animación. La lista muestra nombres y valores mientras la flecha guía la atención. Cuando sustituyas estos datos, comprueba si las fuentes incluyen los mismos territorios en cada año. Una ausencia puede cambiar el orden sin que haya ocurrido una transformación real en la población.''',
'''Una rejilla de cien puntos traduce el porcentaje a una escala cotidiana. Cada punto representa una parte de cien, aunque el conteo tenga que redondearse. El número escrito conserva la precisión original. Después, la retícula geográfica sitúa los círculos según longitud y latitud. Las coordenadas de esta demostración también son inventadas. Para tu documental, utiliza posiciones verificadas y explica qué representa cada círculo. La comparación de dos tarjetas permite detenerte en un contraste concreto sin convertirlo automáticamente en una explicación causal.''',
'''Las escenas de una familia y de un parque acercan la narración a situaciones reconocibles. Son ilustraciones, no pruebas de lo que ocurre en un lugar. Un inserto de archivo puede aportar contexto visual cuando su fecha, su procedencia y sus derechos están comprobados. Conserva esa información junto al proyecto. No uses una imagen de otro periodo como si documentara el presente. La voz debe explicar el alcance de la comparación, mientras la música permanece por debajo para mantener los números y las palabras comprensibles.''',
'''Al final, vuelve a la pregunta inicial y reúne las vistas que has comparado. Un gráfico de líneas destaca el recorrido; las barras comparan magnitudes; un anillo resume una proporción. Ninguna vista responde por sí sola a todas las preguntas. Revisa las definiciones, los años y las fuentes antes de escribir una conclusión. Sustituye esta tabla y esta narración de demostración por una investigación propia. Conserva los capítulos, el ritmo de lectura y las unidades visibles para que quien mire pueda seguir tu argumento y comprobarlo.'''
]


def write_json(path,value):
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


def scaffold(directory,meta,demo=False):
    directory=Path(directory); directory.mkdir(parents=True,exist_ok=True)
    meta.update(formato='3d-documental',resolution=meta.get('resolution',[1920,1080]),fps=registro.get_format('3d-documental')['fps'],
                demo=demo,datos='datos.csv',datos_sinteticos=True,musica_gain_db=-22,
                mood_musica='neutro',titulo='Población: demostración con datos sintéticos')
    write_json(directory/'meta.json',meta)
    with (directory/'datos.csv').open('w',encoding='utf-8',newline='') as handle:
        rows=example_rows(); writer=csv.DictWriter(handle,fieldnames=list(rows[0])); writer.writeheader(); writer.writerows(rows)
    # JSON equivalente como ejemplo de esquema, fuera del nombre de selección automática.
    write_json(directory/'datos-ejemplo.json',{'nota':NOTE,'filas':rows})
    plan=[]
    if demo:
        scenes=[('escena','multitud')]+[('grafico',t) for t in TYPES[:6]]+[('escena','ciclo_vida')]
    else:
        scenes=[('grafico',TYPES[i%10]) for i in range(36)]
        for i,name in ((0,'multitud'),(12,'familia'),(24,'parque'),(35,'ciclo_vida')): scenes[i]=('escena',name)
        scenes[18]=('archivo','archivo/clip-propio.mp4')
    for i,(kind,value) in enumerate(scenes):
        shot={'id':i+1,'start_s':i*6,'end_s':(i+1)*6,'tipo':kind,'capitulo':f'Capítulo {i//6+1}',
              'description':f'{kind}: {value}','nota':NOTE}
        if kind=='grafico':
            shot.update(grafico=value,titulo=TITLES[TYPES.index(value)])
            if value in ('puntos_100','anillo'): shot['parametros']={'percentage':58.9}
            if value=='barras_paises': shot['parametros']={'cutoff':50}
        elif kind=='escena':
            shot.update(escena=value,titulo='Población · ejemplo sintético' if value=='multitud' else 'Etapas de una vida · ilustración')
            if value=='multitud': shot['multitud']={'total':1000,'rojo':58.9,'azul':20}
        else: shot.update(archivo=value,archivo_inicio=0)
        plan.append(shot)
    write_json(directory/'plan.json',plan)
    (directory/'escenas.py').write_text(SCENES.replace('__FPS__',str(registro.get_format('3d-documental')['fps'])),encoding='utf-8')
    (directory/'say.txt').write_text('\n\n'.join(NARRATION)+'\n',encoding='utf-8')
    (directory/'facts.md').write_text('# Datos de demostración\n\nLos datos son sintéticos. No representan países reales.\n'
        'Las etiquetas 1950: 46 años / Hoy: 73 años son el ejemplo visual del brief, no una afirmación verificada.\n'
        'Sustituye cada dato y escribe dos fuentes comprobables por afirmación antes de producir.\n',encoding='utf-8')
    (directory/'archivo').mkdir(exist_ok=True)
    (directory/'archivo/README.md').write_text('# Inserto propio\n\nColoca aquí tu clip con derechos de uso y anota autor, origen, licencia y fecha.\n'
        'El plan de producción espera clip-propio.mp4, al menos seis segundos. No se descarga ningún clip.\n',encoding='utf-8')
    write_json(directory/'capitulos.json',[{'titulo':f'Capítulo {i+1}','texto':p} for i,p in enumerate(NARRATION)])
    if demo:
        phrases=['Esta multitud representa una población inventada y sirve para revisar la iluminación del estudio.',
                 'Las regiones forman áreas que muestran cantidades ficticias sin describir ningún territorio real.',
                 'Cada burbuja cambia de posición entre dos años y mantiene visible la escala logarítmica.',
                 'Las franjas ordenan países inventados y una línea separa los valores alrededor del corte.',
                 'La flecha recorre una lista para guiar la atención hacia un valor cada vez.',
                 'Cada punto representa una persona de cada cien y el número conserva el porcentaje original.',
                 'Las coordenadas inventadas sitúan burbujas sobre una retícula para revisar el movimiento del mapa.',
                 'Estos objetos ilustran etapas de la vida y cierran la prueba visual del documental.']
        words=[]
        for i,phrase in enumerate(phrases):
            tokens=phrase.split(); step=6/len(tokens)
            words.extend({'word':word,'start':round(i*6+j*step,4),'end':round(i*6+(j+1)*step,4)} for j,word in enumerate(tokens))
        write_json(directory/'words.json',words)
        (directory/'say.txt').write_text(' '.join(phrases)+'\n',encoding='utf-8')
        write_json(directory/'shots.json',[{**s,'start_frame':round(s['start_s']*30)+1,'end_frame':round(s['end_s']*30),'n_frames':180} for s in plan])
    return plan
