#!/usr/bin/env python3
"""Lógica de escena Roblox sin bpy (W21): plantilla de ropa 585x559, anclas de la sala, colocación de personajes y cámara.

El kit de Blender (blender/kit_roblox_pro.py) solo ejecuta lo que aquí se decide, así se puede probar sin Blender.
Sala 10 x 9 m (x ±5, y ±4,5), techo 4,2 m; yaw 0 mira a -Y; personajes de 0,3 m por stud.
"""
import sys as _sys, pathlib as _pl; _sys.path.insert(0, str(_pl.Path(__file__).resolve().parent))  # hermanos importables aunque corra con python -I
import math
import re
import unicodedata

import roblox_cam as RC
import roblox_faces as RF

ANCHO_PLANTILLA, ALTO_PLANTILLA = 585, 559
STUD = 0.3
# Regiones (x, y, ancho, alto) en píxeles de la plantilla de 585x559; dibujo propio, un grupo de miembro por bloque.
PLANTILLA = {
    'torso': {'arriba': (231, 8, 128, 64), 'abajo': (231, 204, 128, 64), 'frente': (231, 74, 128, 128),
              'atras': (427, 74, 128, 128), 'derecha': (165, 74, 64, 128), 'izquierda': (361, 74, 64, 128)},
    'brazo': {'arriba': (217, 289, 64, 64), 'abajo': (217, 485, 64, 64), 'derecha': (151, 355, 64, 128),
              'frente': (217, 355, 64, 128), 'izquierda': (283, 355, 64, 128), 'atras': (349, 355, 64, 128)},
    'pierna': {'arriba': (19, 289, 64, 64), 'abajo': (19, 485, 64, 64), 'derecha': (19 - 19, 355, 64, 128),
               'frente': (65, 355, 64, 128), 'izquierda': (131 - 2, 355, 64, 128), 'atras': (195 - 4, 355, 64, 128)},
}


def uv_region(parte, cara, flip_u=False):
    """Esquinas UV (u0, v0, u1, v1), v hacia arriba, de la región de la plantilla."""
    x, y, w, h = PLANTILLA[parte][cara]
    u0, u1 = x / ANCHO_PLANTILLA, (x + w) / ANCHO_PLANTILLA
    v0, v1 = 1 - (y + h) / ALTO_PLANTILLA, 1 - y / ALTO_PLANTILLA
    return (u1, v0, u0, v1) if flip_u else (u0, v0, u1, v1)


def cara_de_normal(n):
    """Nombre de cara de caja según la normal local (el personaje mira a -Y; su derecha es -X)."""
    ax = max(range(3), key=lambda i: abs(n[i]))
    s = n[ax] > 0
    return ({0: ('izquierda', 'derecha'), 1: ('atras', 'frente'), 2: ('arriba', 'abajo')}[ax])[0 if s else 1]


def sin_tildes(t):
    return ''.join(c for c in unicodedata.normalize('NFKD', t.lower()) if not unicodedata.combining(c))


# ---------------------------------------------------------------- anclas de la sala
# foco (donde mira la cámara), mira = dirección horizontal en que mira la cámara, gente = puntos donde se colocan
LUGARES = {
    'sofa': {'foco': (-3.4, -0.8, 1.1), 'mira': (-1, 0), 'gente': [(-1.6, -0.8), (-1.2, -1.8), (-1.2, 0.2)]},
    'diana': {'foco': (0.0, 0.0, 1.0), 'mira': (0, 1), 'gente': [(0, -0.2), (-1.0, 0.1), (1.0, 0.1), (0.2, 1.1)]},
    'librero': {'foco': (-3.9, 3.7, 1.6), 'mira': (0, 1), 'gente': [(-3.7, 3.5), (-2.6, 2.0), (-1.5, 1.5)]},
    'tv_reloj': {'foco': (3.2, 3.9, 1.4), 'mira': (0, 1), 'gente': [(3.0, 3.0), (2.0, 2.6)]},
    'puerta': {'foco': (4.9, -1.5, 1.2), 'mira': (1, 0), 'gente': [(3.9, -1.5)]},
    'barbero': {'foco': (4.0, 2.3, 1.0), 'mira': (1, 0), 'gente': [(2.6, 2.3), (2.2, 1.2), (2.8, 3.2)]},
    'general': {'foco': (0.0, 0.0, 1.2), 'mira': (0.7, 0.7), 'gente': [(0, 0.2), (-1.2, 1.2), (1.2, -0.6)]},
    'ventana': {'foco': (0.0, 4.2, 1.5), 'mira': (0, 1), 'gente': [(0.4, 2.8), (-0.6, 2.4)]},
    'butaca': {'foco': (0.8, 3.9, 0.9), 'mira': (0, 1), 'gente': [(0.8, 2.7)]},
    'cojines': {'foco': (-1.2, 3.4, 0.5), 'mira': (0, 1), 'gente': [(-1.2, 2.5)]},
    'cara': {'foco': (0.0, 1.0, 1.1), 'mira': (0, 1), 'gente': [(0.0, 0.5), (1.0, 0.8), (-1.0, 0.8)]},
    'efecto': {'foco': (0.0, 0.0, 1.2), 'mira': (0, 1), 'gente': []},
}
DIST = {'general': 3.9, 'plano_general': 3.9, 'medio': 1.7, 'plano_medio': 1.7, 'primer_plano': 1.4, 'detalle': 1.0,
        'contraplano': 1.5, 'inserto': 2.6}
ROPAS = {'chico_bro': 'camiseta_rayo', 'noob': 'cuadros_verde', 'pro': 'traje', 'hacker': 'sudadera_binaria',
         'mama': 'camiseta_mom'}
CARA_VARIANTE = {'chico_bro': 'masculina', 'noob': 'masculina', 'pro': 'masculina', 'hacker': 'brillante', 'mama': 'femenina'}
PELO = {'chico_bro': ('punta', '#6B4A2E'), 'noob': ('despeinado', '#E49A3C'), 'pro': ('raya', '#1A1A1E'),
        'hacker': ('capucha', '#17191F'), 'mama': ('mono', '#B53A22')}


def id_personaje(texto):
    t = sin_tildes(texto)
    return {'mama': 'mama'}.get(t, t)


def cara_de(texto, personaje=None):
    """Expresión del plan en texto libre -> nombre del atlas de 28."""
    t = sin_tildes(texto or '')
    reglas = (('llanto', 'llanto'), ('llora', 'llanto'), ('estornud', 'gritando'), ('aguanta', 'panico'), ('panico', 'panico'),
              ('miedo', 'miedo'), ('sorpresa', 'sorpresa'), ('maliciosa', 'malvado'), ('malvad', 'malvado'),
              ('presumid', 'chulo'), ('pícara', 'chulo'), ('picara', 'chulo'), ('risa', 'risa'), ('grito', 'gritando'),
              ('furios', 'furia'), ('enfad', 'enfado'), ('rabia', 'rabia'), ('traviesa', 'chulo'), ('sonrisa', 'feliz'),
              ('sorprend', 'sorpresa'), ('jadeo', 'jadeo'), ('asust', 'miedo'))
    for k, v in reglas:
        if k in t:
            return v
    return 'neutra' if personaje != 'hacker' else 'hacker'


POSE_REGLAS = (('trepa', 'trepar'), ('acuesta', 'tumbado'), ('tumbado', 'tumbado'), ('corr', 'correr'), ('salen corriendo', 'correr'),
               ('teclea', 'teclear'), ('abre la laptop', 'teclear'), ('agarra', 'agarrar'), ('cojin delante', 'cojin_cara'),
               ('cojin', 'cojin_cara'), ('grita', 'gritar'), ('brazos arriba', 'brazos_arriba'), ('levanta los brazos', 'brazos_arriba'),
               ('senala', 'senalar'), ('camina', 'andar'), ('retroceden', 'encogerse'), ('tapa', 'cubrirse'), ('llora', 'encogerse'),
               ('estornuda', 'encogerse'), ('regana', 'brazos_arriba'), ('quieto', 'reposo'))


def pose_de(texto):
    t = sin_tildes(texto or '')
    for k, v in POSE_REGLAS:
        if k in t:
            return v
    return 'reposo'


# pose del bloque -> clip de la biblioteca W10 (rig r6); la acción libre del plan manda cuando contiene una de estas frases
POSE_A_CLIP = {
    'reposo': 'esperar', 'de_pie': 'esperar', 'celebrar': 'celebrar', 'brazos_arriba': 'senalizar_arriba', 'colgar': 'senalizar_arriba',
    'senalar': 'senalar_con_dedo', 'gesto': 'hablar_enfatico', 'teclear': 'escribir_de_pie', 'agitarse': 'temblar', 'sentado': 'sentado_esperando',
    'flotar': 'paralizado', 'encogerse': 'retroceder', 'gritar': 'gritar', 'puno_arriba': 'pulgar_arriba', 'manos_cadera': 'retar',
    'brazos_cruzados': 'cruzar_brazos', 'trepar': 'levantar_peso', 'saltar': 'saltar_de_alegria', 'aterrizar': 'saltar_y_caer_en_pose',
    'equilibrio': 'tropezar_y_recuperarse', 'asomarse': 'mirar_alrededor', 'cojin_cara': 'cubrirse_la_cara', 'cubrirse': 'cubrirse_la_cara',
    'agarrar': 'recoger_objeto', 'tumbado': 'quedarse_tumbado', 'andar': 'caminar', 'correr': 'huir_corriendo', 'cabeza_baja': 'cabeza_baja',
}
ACCION_A_CLIP = (('estornud', 'susto_brusco'), ('aguanta', 'temblar'), ('llora', 'llorar'), ('regana', 'senalizar_arriba'),
                 ('cuenta con la cara', 'cubrirse_la_cara'), ('mira arriba', 'mirar_arriba'), ('se queja', 'hablar_enfatico'),
                 ('sonrie', 'esperar'), ('cierra la laptop', 'dolor_golpe'), ('se gira', 'dar_la_espalda'), ('agita', 'gritar'))


def clip_de(accion, pose):
    t = sin_tildes(accion or '')
    for k, v in ACCION_A_CLIP:
        if k in t:
            return v
    return POSE_A_CLIP.get(pose, 'esperar')


def efecto_de(texto):
    t = sin_tildes(texto or '')
    for k, v in (('llamarada', 'llamarada'), ('fuego', 'llamarada'), ('glitch', 'glitch'), ('invisib', 'glitch'),
                 ('nube de estornudo', 'estornudo'), ('estornudo', 'estornudo'), ('lagrima', 'lagrimas')):
        if k in t:
            return v
    return None


def lente_de(texto):
    nums = [int(x) for x in re.findall(r'\d+', texto or '') if 10 <= int(x) <= 60]
    if not nums:
        return 24
    return min(RC.LENTES, key=lambda l: abs(l - sum(nums) / len(nums)))


def roll_de(detalle):
    t = sin_tildes(detalle or '')
    m = re.search(r'dutch\s*~?\s*(\d+)', t)
    return float(m.group(1)) if m else 0.0


def _norm(v):
    n = math.hypot(*v) or 1
    return tuple(x / n for x in v)


def colocar_gente(lugar, ids):
    pts = LUGARES.get(lugar, LUGARES['general'])['gente'] or LUGARES['general']['gente']
    res = []
    for k, pid in enumerate(ids):
        x, y = pts[k % len(pts)]
        # mirar hacia la cámara: orientación = opuesta a la mirada de la cámara
        mx, my = LUGARES.get(lugar, LUGARES['general'])['mira']
        yaw = math.degrees(math.atan2(-mx, my))  # cara hacia -Y es yaw 0; mira la cámara
        res.append({'id': pid, 'pos': (x, y, 0.0), 'yaw': yaw})
    return res


def camara_de_plano(p, gente=None):
    """Decide desde/hasta/mira/lente/roll/temblor/barrido del plano `p` (fila de plan_calco)."""
    lugar = p.get('lugar') or 'general'
    L = LUGARES.get(lugar, LUGARES['general'])
    tipo = sin_tildes(p.get('tipo') or 'medio')
    dist = DIST.get(tipo, 2.9)
    foco = list(L['foco'])
    if gente and tipo in ('primer_plano', 'detalle', 'medio', 'contraplano'):
        gx, gy, _ = gente[0]['pos']
        foco = [gx, gy, 1.15 if tipo != 'medio' else 1.0]
    mx, my = _norm(L['mira'])
    rid0 = int(p.get('n', 1))
    # v2: nunca frontal centrado: la cámara gira 18-40° alrededor del foco (lado alterno) y baja/sube según el plano
    az = (1 if rid0 % 2 else -1) * (18, 28, 38, 24, 34, 20)[rid0 % 6]
    if tipo in ('inserto',):
        az = 0
    ca, sa = math.cos(math.radians(az)), math.sin(math.radians(az))
    mx, my = mx * ca - my * sa, mx * sa + my * ca
    wide = tipo in ('general', 'plano_general', 'medio', 'plano_medio', 'contraplano')
    if wide:
        dist *= 0.78
    cam_txt = sin_tildes((p.get('camara_detalle') or '') + ' ' + (p.get('camara') or ''))
    ang = sin_tildes(p.get('angulo') or '')
    desde = [foco[0] - mx * dist, foco[1] - my * dist, foco[2] + (0.25 if 'picado' in ang and 'contra' not in ang else 0)]
    if 'contrapicado' in ang:
        desde[2] = max(0.3, foco[2] - (1.0 if tipo in ('general', 'plano_general') else 0.75))
    elif 'picado' in ang:
        desde[2] = min(3.8, foco[2] + (2.0 if tipo in ('general', 'plano_general') else 0.9))
    elif tipo in ('general', 'plano_general'):
        desde[2] = 2.1
    else:   # v2: plano «normal» ligeramente bajo o alto, nunca a la altura de los ojos
        desde[2] = foco[2] + (0.35 if rid0 % 3 == 0 else -0.3)
    desde = list(RC.limitar(tuple(desde)))
    # si el límite de la sala recorta la distancia, acerca el foco (planos generales desde una esquina)
    mira_a = tuple(foco)
    rid = int(p.get('n', 1))
    mov = RC.elegir_movimiento(rid, tipo)
    lente = lente_de(p.get('lente'))
    if wide:
        lente = min(lente, (14, 16, 18)[rid0 % 3])
    elif tipo in ('primer_plano', 'detalle'):
        lente = min(lente, (20, 22, 24)[rid0 % 3])
    roll = roll_de(p.get('camara_detalle')) or mov['roll']
    temblor = 1.3 if 'mano' in cam_txt or 'sacudida' in cam_txt else mov['temblor']
    barrido = 'barrido' in cam_txt
    # movimiento SIEMPRE: dolly = empuje del 12 %, paneo = órbita de 8°, fija = micro-empuje del 4 %
    k = 0.12 if 'dolly' in cam_txt else 0.04
    d = tuple(m - a for m, a in zip(mira_a, desde))
    hasta = tuple(a + dd * k for a, dd in zip(desde, d))
    mira_h = mira_a
    if 'paneo' in cam_txt and not barrido:
        a = math.radians(8)
        rel = (d[0] * math.cos(a) - d[1] * math.sin(a), d[0] * math.sin(a) + d[1] * math.cos(a), d[2])
        mira_h = tuple(c + r - dd for c, r, dd in zip(desde, rel, d))
        mira_h = tuple(desde[i] + rel[i] for i in range(3))
        hasta = desde
    return {'desde': tuple(desde), 'hasta': RC.limitar(hasta), 'mira_desde': mira_a, 'mira_hasta': mira_h,
            'lente': lente, 'roll': roll, 'temblor': temblor, 'barrido': barrido, 'dutch': 0.0}


def spec_plano(p):
    """Todo lo que el kit necesita de un plano del plan de calco."""
    ids = [id_personaje(x) for x in p.get('personajes', [])]
    gente = colocar_gente(p.get('lugar') or 'general', ids)
    accion = p.get('accion') or ''
    pers = []
    for g in gente:
        pers.append({**g, 'cara': cara_de(p.get('expresion'), g['id']), 'pose': pose_de(accion),
                     'ropa': ROPAS.get(g['id'], 'cuadros_verde'), 'variante': CARA_VARIANTE.get(g['id'], 'masculina'),
                     'pelo': PELO.get(g['id'], ('punta', '#6B4A2E'))})
    return {'n': int(p.get('n', 1)), 'lugar': p.get('lugar'), 'tipo': p.get('tipo'), 'personajes': pers,
            'camara': camara_de_plano(p, gente), 'efecto': efecto_de((p.get('efecto') or '') + ' ' + (p.get('accion') or '')),
            'prop': sin_tildes(p.get('prop') or ''), 'texto': p.get('texto'),
            'accion': sin_tildes(accion), 'clip': clip_de(accion, pose_de(accion))}


def specs_de_plan(plan):
    return [spec_plano(p) for p in (plan['planos'] if isinstance(plan, dict) else plan)]


MUEBLES = [  # (id catálogo, tamaño base m, x, y, yaw°, nombre) — todos x1,35 («casa Roblox»)
    ('ph-sofa_02', 2.2, -4.0, -0.8, 90, 'sofa'), ('ph-ArmChair_01', 1.0, 0.8, 4.0, 0, 'butaca'),
    ('ph-ClassicConsole_01', 1.1, -0.9, 4.1, 180, 'consola'), ('ph-television_02', 0.7, -0.9, 4.1, 180, 'tv'),
    ('ph-wooden_bookshelf_worn', 2.0, -4.2, 4.1, 180, 'libreria'), ('ph-modern_coffee_table_02', 1.1, -2.4, -0.8, 90, 'mesa_centro'),
    ('ph-BarberShopChair_01', 1.0, 3.0, 1.3, 250, 'barbero_a'), ('ph-ceiling_fan', 1.3, 0.0, 0.0, 0, 'ventilador'),
    ('ph-potted_plant_01', 0.9, -2.2, 4.0, 0, 'planta_a'), ('ph-potted_plant_01', 0.9, 3.9, -3.9, 0, 'planta_b'),
    ('ph-gothic_coffee_table', 0.7, -3.4, 1.4, 0, 'mesa_aux'), ('ph-wall_clock', 0.45, 0.0, 4.42, 180, 'reloj'),
    ('ph-hanging_picture_frame_01', 0.8, -4.92, -0.8, 90, 'cuadro'), ('ph-throw_pillows_01', 0.5, -1.2, 3.4, 20, 'cojines'),
    ('ph-classic_laptop', 0.4, 0.0, 0.2, 0, 'laptop'),
]
ESCALA_MUEBLES = 1.35


def verificar_muebles():
    ids = [m[0] for m in MUEBLES]
    return {'total': len(MUEBLES), 'distintos': len(set(ids)), 'escala': ESCALA_MUEBLES}
