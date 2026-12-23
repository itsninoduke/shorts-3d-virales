"""Cámara planeada del modo premium: trayectorias que nunca se detienen y su medidor. Python puro (sin bpy).

Una trayectoria es una lista de claves {u, pos, mira, lente} con u en [0, 1] del plano. Entre claves se usa
Catmull-Rom; el avance frena al final pero conserva un 35 % de la velocidad media, así ningún plano queda quieto.
El medidor estima cuántos píxeles se mueve la imagen de un cuadro al siguiente, a 240 px de ancho."""
import math

ASPECTO = 3 / 4            # 1080x1440
SENSOR_V = 36.0            # sensor_fit VERTICAL
ANCHO_MEDIDA = 240
QUIETA_PX = 0.12           # por debajo, el cuadro se considera quieto
FRACCION_MOVIL_MIN = 0.97
MEDIANA_MIN, MEDIANA_MAX = 0.8, 25.0
FRENO = 0.35               # velocidad final relativa a la media


def _v(a, b, k=1.0):
    return tuple(x + y * k for x, y in zip(a, b))


def _sub(a, b):
    return tuple(x - y for x, y in zip(a, b))


def _norm(a):
    return math.sqrt(sum(x * x for x in a))


def _catmull(p0, p1, p2, p3, t):
    t2, t3 = t * t, t * t * t
    return tuple(.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t2 + (3 * b - a - 3 * c + d) * t3)
                 for a, b, c, d in zip(p0, p1, p2, p3))


def avance(u):
    """Progreso con freno suave: arranca rápido, termina en FRENO veces la velocidad media, nunca en cero."""
    u = max(0.0, min(1.0, u))
    a = 1.0 - FRENO
    return (1 - a) * u + a * (u * (2 - u))


def validar(claves):
    if len(claves) < 2:
        raise ValueError('La cámara necesita al menos 2 claves (no hay planos fijos)')
    us = [c['u'] for c in claves]
    if us != sorted(us) or len(set(us)) != len(us) or us[0] != 0 or us[-1] != 1:
        raise ValueError('Las claves de cámara van de u=0 a u=1, en orden y sin repetir')
    for a, b in zip(claves, claves[1:]):
        if _norm(_sub(a['pos'], b['pos'])) + _norm(_sub(a['mira'], b['mira'])) + abs(a.get('lente', 28) - b.get('lente', 28)) < 1e-3:
            raise ValueError('Dos claves iguales seguidas: la cámara se detendría')


def muestrear(claves, u):
    """(pos, mira, lente) en el instante u del plano."""
    # El freno es para empujes simples (2 claves). Con 3 o más, `u` es el tiempo real del plano y se cuadra con la acción.
    s = avance(u) if len(claves) == 2 else max(0.0, min(1.0, u))
    i = 0
    while i < len(claves) - 2 and s > claves[i + 1]['u']:
        i += 1
    a, b = claves[i], claves[i + 1]
    t = (s - a['u']) / (b['u'] - a['u'])
    out = []
    for campo in ('pos', 'mira'):
        p1, p2 = a[campo], b[campo]
        p0 = claves[i - 1][campo] if i > 0 else _v(p1, _sub(p1, p2))
        p3 = claves[i + 2][campo] if i + 2 < len(claves) else _v(p2, _sub(p2, p1))
        out.append(_catmull(p0, p1, p2, p3, t))
    lente = a.get('lente', 28) + (b.get('lente', 28) - a.get('lente', 28)) * t
    return out[0], out[1], lente


def trayectoria(claves, cuadros):
    validar(claves)
    n = max(1, cuadros - 1)
    return [muestrear(claves, i / n) for i in range(cuadros)]


# ---------------------------------------------------------------- plantillas de movimiento
def empuje(desde, hasta, mira, lente=28):
    return [dict(u=0, pos=desde, mira=mira, lente=lente), dict(u=1, pos=hasta, mira=mira, lente=lente)]


def grua(base, alto, mira0, mira1, lente=24):
    medio = tuple((a + b) / 2 for a, b in zip(base, alto))
    return [dict(u=0, pos=base, mira=mira0, lente=lente),
            dict(u=.5, pos=(medio[0], medio[1], medio[2] - (alto[2] - base[2]) * .12), mira=tuple((a + b) / 2 for a, b in zip(mira0, mira1)), lente=lente),
            dict(u=1, pos=alto, mira=mira1, lente=lente)]


def orbita(centro, radio, alto, ang0, ang1, lente=35, pasos=4, radio1=None):
    r1 = radio if radio1 is None else radio1
    out = []
    for k in range(pasos + 1):
        u = k / pasos
        a = math.radians(ang0 + (ang1 - ang0) * u)
        r = radio + (r1 - radio) * u
        out.append(dict(u=u, pos=(centro[0] + r * math.sin(a), centro[1] - r * math.cos(a), alto), mira=centro, lente=lente))
    return out


# ---------------------------------------------------------------- medidor
def focal_px(lente, ancho=ANCHO_MEDIDA):
    return lente / (SENSOR_V * ASPECTO) * ancho


def px_por_cuadro(a, b):
    """Desplazamiento aparente entre dos poses (pos, mira, lente) a ANCHO_MEDIDA px de ancho."""
    (p0, m0, l0), (p1, m1, l1) = a, b
    d0, d1 = _sub(m0, p0), _sub(m1, p1)
    n0, n1 = _norm(d0) or 1e-6, _norm(d1) or 1e-6
    f0 = tuple(x / n0 for x in d0)
    f1 = tuple(x / n1 for x in d1)
    giro = math.acos(max(-1.0, min(1.0, sum(x * y for x, y in zip(f0, f1)))))
    mov = _sub(p1, p0)
    frente = sum(x * y for x, y in zip(mov, f0))
    lateral = _norm(_sub(mov, tuple(frente * x for x in f0)))
    f = focal_px((l0 + l1) / 2)
    radio = ANCHO_MEDIDA / 3           # radio medio de los píxeles respecto al centro
    # El fondo lejano solo nota el giro; lo que está a la distancia del objetivo nota también el paralaje.
    return f * (giro + lateral / n0) + radio * (abs(frente) / n0 + abs(l1 - l0) / max(1e-6, l0))


def medir(poses):
    """Resumen de un plano: fracción de cuadros en movimiento, mediana y máximo de px/cuadro."""
    px = [px_por_cuadro(a, b) for a, b in zip(poses, poses[1:])]
    if not px:
        return dict(cuadros=len(poses), movil=0.0, mediana=0.0, maximo=0.0, quietos=0)
    orden = sorted(px)
    quietos = sum(1 for x in px if x < QUIETA_PX)
    return dict(cuadros=len(poses), movil=1 - quietos / len(px), mediana=orden[len(orden) // 2],
                maximo=orden[-1], quietos=quietos)


def evaluar(planos):
    """planos = {id: [poses]} -> (filas, errores, fracción móvil total)."""
    filas, errores, total, quietos = [], [], 0, 0
    for n, poses in sorted(planos.items(), key=lambda kv: int(kv[0])):
        r = dict(plano=int(n), **medir(poses))
        filas.append(r)
        total += max(0, r['cuadros'] - 1)
        quietos += r['quietos']
        if r['mediana'] < MEDIANA_MIN:
            errores.append(f"plano {n}: cámara demasiado lenta (mediana {r['mediana']:.2f} px/cuadro, mínimo {MEDIANA_MIN})")
        if r['mediana'] > MEDIANA_MAX:
            errores.append(f"plano {n}: cámara demasiado rápida (mediana {r['mediana']:.1f} px/cuadro)")
    movil = 1 - quietos / total if total else 0.0
    if movil < FRACCION_MOVIL_MIN:
        errores.append(f"la cámara solo se mueve en el {movil:.1%} de los cuadros (mínimo {FRACCION_MOVIL_MIN:.0%})")
    return filas, errores, movil
