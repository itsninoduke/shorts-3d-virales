#!/usr/bin/env python3
"""Cues de SFX para Roblox a partir del plan de planos (W21; la mezcla y el nivelado por cue son de W06).

Reglas: un cue por acción visible; pasos cada 0,25 s corriendo y cada 0,45 s andando; whoosh en cada barrido de sección
(0,05 s antes del corte); 2-3 «booms» por short; reacciones (jadeo, grito) solo con cara asustada, 2-3 por short a -10 dB;
sin ambiente de naturaleza en la sala. Densidad objetivo >= 0,9 cues por segundo.
Cue = dict(t, nombre, db, ini, largo, fade, etiqueta) (los 7 campos del formato).
"""
import json
import random
import sys
from pathlib import Path

ACCION_SFX = {
    'correr': ('pasos_corriendo', -6, .25), 'andar': ('pasos_andando', -8, .45), 'caminar': ('pasos_andando', -8, .45),
    'agarrar': ('agarrar', -4, 0), 'abrir_laptop': ('abrir_portatil', -4, 0), 'cerrar_laptop': ('cerrar_portatil', -2, 0),
    'teclear': ('teclear', -8, .12), 'glitch': ('glitch', -3, 0), 'saltar': ('salto', -5, 0), 'aterrizar': ('aterrizaje', -3, 0),
    'caer': ('caida', -2, 0), 'trepar': ('trepar', -6, .35), 'estornudo': ('estornudo', -2, 0), 'llanto': ('llanto', -8, 0),
    'golpe': ('golpe', -3, 0), 'fuego': ('llamarada', 0, 0), 'cojin': ('golpe_suave', -10, 0), 'pop': ('pop', -6, 0),
}
REACCION = {'miedo': 'jadeo', 'panico': 'grito_miedo', 'chillido': 'grito_miedo', 'jadeo': 'jadeo'}
BOOMS = ('boom', 0.0)


def cues(shots, duracion, semilla=1):
    """shots: [{id, ini, fin, acciones:[str], cara, barrido:bool, efecto}]. Devuelve lista de cues ordenada por t."""
    rng = random.Random(semilla)
    out = []
    for k, s in enumerate(shots):
        t0, t1 = float(s['ini']), float(s['fin'])
        if s.get('barrido'):
            out.append(dict(t=max(0, t0 - .05), nombre='whoosh', db=-3, ini=0, largo=None, fade=.04, etiqueta=f'whip {s["id"]}'))
        for a in s.get('acciones', []):
            if a not in ACCION_SFX:
                continue
            nombre, db, cada = ACCION_SFX[a]
            if cada:
                t = t0
                while t < t1 - .05:
                    out.append(dict(t=round(t, 3), nombre=nombre, db=db, ini=0, largo=None, fade=.04, etiqueta=f'{a} {s["id"]}'))
                    t += cada
            else:
                out.append(dict(t=round(t0 + .05, 3), nombre=nombre, db=db, ini=0, largo=None, fade=.04, etiqueta=f'{a} {s["id"]}'))
        if s.get('efecto'):
            e = {'llamarada': 'fuego', 'glitch': 'glitch', 'estornudo': 'estornudo', 'lagrimas': 'llanto'}.get(s['efecto'])
            if e:
                nombre, db, _ = ACCION_SFX[e]
                out.append(dict(t=round(t0 + .08, 3), nombre=nombre, db=db, ini=0, largo=None, fade=.04, etiqueta=f'{e} {s["id"]}'))
        r = REACCION.get(s.get('cara'))
        if r and sum(1 for c in out if c['nombre'] in ('jadeo', 'grito_miedo')) < 3:
            out.append(dict(t=round(t0 + .1, 3), nombre=r, db=-10, ini=0, largo=None, fade=.05, etiqueta=f'reaccion {s["id"]}'))
    # 2-3 booms en golpes de remate
    for s in [x for x in shots if x.get('remate')][:3]:
        out.append(dict(t=round(float(s['ini']) + .02, 3), nombre='boom', db=0, ini=0, largo=None, fade=.1, etiqueta=f'boom {s["id"]}'))
    # relleno hasta >= 0,9 cues/s con detalles de la propia sala (pop/click suaves en cortes sin sonido)
    vistos = sorted(c['t'] for c in out)
    for k, s in enumerate(shots):
        if len(out) >= 0.9 * duracion:
            break
        t = round(float(s['ini']) + .03, 3)
        if not any(abs(t - v) < .12 for v in vistos):
            out.append(dict(t=t, nombre='pop', db=-11, ini=0, largo=None, fade=.04, etiqueta=f'corte {s["id"]}'))
            vistos.append(t)
    out = [c for c in out if 0 <= c['t'] < duracion]
    out.sort(key=lambda c: (c['t'], c['nombre']))
    return out


def a_sfx_hits(lista, biblioteca='sfx-cc0'):
    """Compatibilidad con mix_audio.py (sfx_hits.json): nombre lógico -> `file` queda para W06 (resuelve la biblioteca)."""
    return [{'file': f"{biblioteca}/{c['nombre']}.wav", 'time': c['t'], 'gain': c['db'], 'label': c['etiqueta']} for c in lista]


if __name__ == '__main__':
    d = json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))
    print(json.dumps(cues(d['shots'], d['duracion']), ensure_ascii=False, indent=1))
