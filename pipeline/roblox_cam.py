#!/usr/bin/env python3
"""Cámara Roblox siempre en movimiento: trayectoria suavizada, roll, temblor por senos y barridos de sección.

Todo es matemática pura (sin bpy): el kit de Blender solo evalúa `cuadro_camara()` y escribe las claves.
Cifras del formato: suavizado 60 % smoothstep + 40 % lineal; lentes 18-28 mm; roll 2-6°; temblor = dos senos por eje;
barrido de salida +7/+19/+36° en los 3 últimos cuadros del plano anterior; de entrada -32/-13/-4° en los 3 primeros.
"""
import math
import random

LENTES = (14, 16, 18, 20, 22, 24, 26, 28)
LIMITES = {'x': (-4.7, 4.7), 'y': (-4.2, 4.2), 'z': (0.25, 4.0)}
BARRIDO_SALIDA = (7.0, 19.0, 36.0)
BARRIDO_ENTRADA = (-32.0, -13.0, -4.0)
SUAVIZADO_CABEZA = (0.55, 0.8)  # posición, dirección


def suave(t):
    """60 % smoothstep + 40 % lineal."""
    t = max(0.0, min(1.0, t))
    return 0.6 * (t * t * (3 - 2 * t)) + 0.4 * t


def limitar(p):
    return tuple(max(lo, min(hi, v)) for v, (lo, hi) in zip(p, (LIMITES['x'], LIMITES['y'], LIMITES['z'])))


def lerp(a, b, t):
    return tuple(x + (y - x) * t for x, y in zip(a, b))


def temblor(cuadro, semilla, intensidad):
    """Desplazamiento (pos, objetivo, roll_grados) por suma de dos senos por eje."""
    if intensidad <= 0:
        return (0, 0, 0), (0, 0, 0), 0.0
    rng = random.Random(semilla)
    def eje():
        f1, f2 = rng.uniform(.55, .8), rng.uniform(1.1, 1.5)
        p1, p2 = rng.uniform(0, 6.283), rng.uniform(0, 6.283)
        return .65 * math.sin(cuadro * f1 + p1) + .35 * math.sin(cuadro * f2 + p2)
    pos = tuple(.04 * intensidad * eje() for _ in range(3))
    obj = tuple(.08 * intensidad * eje() for _ in range(3))
    return pos, obj, 2.5 * intensidad * eje()


def barrido_yaw(i, n, entrada_seccion, salida_a_seccion):
    """Grados extra de giro sobre el eje vertical de la cámara en el cuadro i (0..n-1) del plano."""
    extra = 0.0
    if entrada_seccion and i < 3:
        extra += BARRIDO_ENTRADA[i]
    if salida_a_seccion and i >= n - 3:
        extra += BARRIDO_SALIDA[i - (n - 3)]
    return extra


def rotar_z(vec, grados):
    a = math.radians(grados)
    c, s = math.cos(a), math.sin(a)
    return (vec[0] * c - vec[1] * s, vec[0] * s + vec[1] * c, vec[2])


def plan_camara(plano, n_cuadros, desde, hasta, mira_desde, mira_hasta, lente=24, roll=0.0,
                temblor_i=0.0, entrada_seccion=False, salida_a_seccion=False, dutch=0.0):
    """Lista de n_cuadros dicts {pos, mira, roll, lente}. La cámara se mueve SIEMPRE (si desde==hasta se fuerza un
    empuje mínimo de 4 % hacia el objetivo)."""
    if lente not in LENTES:
        lente = min(LENTES, key=lambda l: abs(l - lente))
    desde, hasta = tuple(desde), tuple(hasta)
    if max(abs(a - b) for a, b in zip(desde, hasta)) < 1e-6 and tuple(mira_desde) == tuple(mira_hasta):
        hasta = lerp(desde, mira_hasta, 0.04)
    out = []
    for i in range(n_cuadros):
        t = i / max(1, n_cuadros - 1)
        s = suave(t)
        pos = lerp(desde, hasta, s)
        mira = lerp(mira_desde, mira_hasta, s)
        tp, to, tr = temblor(i, plano, temblor_i)
        pos = limitar(tuple(p + d for p, d in zip(pos, tp)))
        mira = tuple(m + d for m, d in zip(mira, to))
        yaw = barrido_yaw(i, n_cuadros, entrada_seccion, salida_a_seccion)
        if yaw:
            rel = rotar_z(tuple(m - p for m, p in zip(mira, pos)), yaw)
            mira = tuple(p + r for p, r in zip(pos, rel))
        out.append({'pos': pos, 'mira': mira, 'roll': roll * (0.5 + 0.5 * s) + dutch + tr, 'lente': lente})
    return out


def cabeza_sigue(centros, distancia=1.35, giro=0.0, mirada=None):
    """Primer plano «que sigue la cara»: cámara delante de la cabeza a `distancia`, girada `giro`° alrededor de su mirada,
    con suavizado exponencial de posición (0,55) y dirección (0,8)."""
    pos_s, dir_s = SUAVIZADO_CABEZA
    out, p_prev, d_prev = [], None, None
    for c, d in centros:  # c = centro de cabeza, d = dirección de la cara (unitaria)
        d = rotar_z(d, giro)
        objetivo = tuple(ci + di * distancia for ci, di in zip(c, d))
        if p_prev is None:
            p, dd = objetivo, d
        else:
            p = lerp(p_prev, objetivo, 1 - pos_s)
            dd = lerp(d_prev, d, 1 - dir_s)
        p_prev, d_prev = p, dd
        out.append({'pos': limitar(p), 'mira': tuple(c), 'roll': 0.0})
    return out


def elegir_movimiento(n, tipo, rng=None):
    """Elige lente y roll por plano de forma determinista (semilla = nº de plano). Devuelve dict."""
    r = random.Random(n * 7919)
    lente = r.choice((14, 14, 16, 16, 16, 18, 18, 18, 18, 20, 20, 20, 22, 22, 24, 24))     # v2: gran angular
    if tipo in ('primer_plano', 'detalle'):
        lente = r.choice((20, 22, 24))
    roll = r.choice((0, 2, 3, 4, 5, 6)) * r.choice((-1, 1)) if r.random() < .6 else 0.0
    return {'lente': lente, 'roll': float(roll), 'temblor': r.choice((0.4, 0.8, 1.3)) if r.random() < 6 / 36 else 0.0}


def secciones(shots, n=6):
    """Planos que abren sección (los que llevan barrido). Si el plan trae `barrido: true` se respeta; si no, 4-6 repartidos."""
    marcados = {s['id'] for s in shots if s.get('barrido')}
    if marcados:
        return marcados
    k = max(4, min(6, n))
    paso = max(2, len(shots) // k)
    return {shots[i]['id'] for i in range(paso, len(shots), paso)}
