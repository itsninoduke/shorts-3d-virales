"""Escenas originales. Gráficos y archivo se generan fuera de Blender."""
import kit_doc as doc
import json
from pathlib import Path


def construir(kit, shot):
    meta=json.loads((Path(__file__).parent/'meta.json').read_text(encoding='utf-8'))
    doc.iniciar(shot,30)
    doc.estudio(tuple(meta.get('resolution',(1920,1080))))
    escena=shot.get('escena','multitud')
    if escena=='multitud':
        doc.multitud(**shot.get('multitud',{}))
    elif escena=='familia': doc.familia()
    elif escena=='parque': doc.parque()
    elif escena=='ciclo_vida': doc.ciclo_vida(**shot.get('etiquetas',{}))
    else: raise ValueError(f'Escena desconocida: {escena}')


PLANOS={i:construir for i in range(1,161)}
