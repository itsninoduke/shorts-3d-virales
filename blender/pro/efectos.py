"""Efectos de animación: humo, polvo, escombros, hojas, golpes de cómic, lluvia, luces y lluvia de billetes.

Todo se calcula por cuadro (30 fps) y es determinista. Cada función crea sus objetos bajo una raíz (Empty), la devuelve
y registra su actualización en `POR_CUADRO`. Al crear el primer efecto se instala `frame_change_pre`, así que basta con
`scene.frame_set(f)` o con renderizar la animación. Si se abre un .blend guardado, hay que volver a construir los
efectos con el mismo script (las funciones por cuadro no viajan dentro del archivo).

Lo oculto se deja con escala 0 (cambiar `hide_render` desde un manejador no es fiable al renderizar animaciones).
"""
import math
import random

import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector

import biblioteca
import materiales

FPS = 30
G = 9.8
POR_CUADRO = []
_CACHE = {}


# ───────────────────────────── infraestructura ─────────────────────────────

@bpy.app.handlers.persistent
def _al_cambiar(escena, *_):
    aplicar(escena.frame_current)


def aplicar(cuadro):
    """Pone todos los efectos en el estado del cuadro dado."""
    for f in list(POR_CUADRO):
        try:
            f(cuadro)
        except ReferenceError:                  # alguien borró sus objetos
            POR_CUADRO.remove(f)


@bpy.app.handlers.persistent
def _al_cargar(*_):
    limpiar()


def activar():
    """Instala el manejador (una sola vez) y deja Cycles listo para muchas capas transparentes."""
    lista = bpy.app.handlers.frame_change_pre
    for h in [h for h in lista if getattr(h, "__module__", "") == __name__]:
        lista.remove(h)
    lista.append(_al_cambiar)
    cargas = bpy.app.handlers.load_post
    for h in [h for h in cargas if getattr(h, "__module__", "") == __name__]:
        cargas.remove(h)
    cargas.append(_al_cargar)
    escena = bpy.context.scene
    escena.render.use_lock_interface = True
    if hasattr(escena, "cycles"):
        escena.cycles.transparent_max_bounces = max(escena.cycles.transparent_max_bounces, 160)


def limpiar():
    """Olvida los efectos registrados (para empezar una escena nueva)."""
    POR_CUADRO.clear()
    _CACHE.clear()


def _registrar(f):
    activar()
    POR_CUADRO.append(f)
    f(bpy.context.scene.frame_current)


def _col():
    return biblioteca.coleccion("FX")


def _vacio(nombre, padre=None, pos=(0, 0, 0)):
    o = bpy.data.objects.new(nombre, None)
    o.empty_display_size = .2
    o.location = pos
    o.parent = padre
    _col().objects.link(o)
    return o


def _obj(nombre, datos, padre=None, sombra=True):
    o = bpy.data.objects.new(nombre, datos)
    o.parent = padre
    _col().objects.link(o)
    if not sombra:                       # planos de cómic y efectos de luz: no tiñen ni ensombrecen la escena
        o.visible_shadow = o.visible_diffuse = o.visible_glossy = False
    return o


def _malla(nombre, vertices, caras, material=None, suave=False):
    me = bpy.data.meshes.new(nombre)
    me.from_pydata([tuple(v) for v in vertices], [], [tuple(c) for c in caras])
    for m in (material if isinstance(material, (list, tuple)) else [material]):
        if m:
            me.materials.append(m)
    if suave:
        me.shade_smooth()
    return me


def _mover(me, co):
    me.vertices.foreach_set("co", np.asarray(co, dtype=np.float32).ravel())
    me.update()


def _ocultar(o):
    o.scale = (1e-4,) * 3                       # nunca 0: una matriz degenerada con desenfoque de movimiento barre toda la imagen


def _suave(a, b, x):
    t = min(1.0, max(0.0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)


def _camara(camara):
    return camara or bpy.context.scene.camera


def _anclar(nombre, objetivo, camara, desplaza=(0, 0, 0)):
    """Empty que sigue a `objetivo` (objeto o punto) y mira de frente a la cámara, sin retraso de un cuadro.

    En su espacio local: x a la derecha del cuadro, y arriba, z hacia la cámara.
    """
    e = _vacio(nombre)
    if isinstance(objetivo, bpy.types.Object):
        e.location = desplaza
        c = e.constraints.new("COPY_LOCATION")
        c.target = objetivo
        c.use_offset = True
    else:
        e.location = Vector(objetivo) + Vector(desplaza)
    cam = _camara(camara)
    if cam:
        r = e.constraints.new("COPY_ROTATION")
        r.target = cam
    else:
        e.rotation_euler = (math.pi / 2, 0, 0)
    return e


# ───────────────────────────── materiales ─────────────────────────────

def _lineal(c):
    return materiales._color(c)


# Color lineal de emisión que, tras la vista AgX, se ve como el hexadecimal pedido (calibrado con renders).
_AGX = {
    "#1A0A0D": (.0158, .005, .0069), "#FF8A12": (1.0, .254, .006), "#FFF3C4": (6.46, 4.81, .58),
    "#E8231C": (.807, .0168, .0116), "#FFFFFF": (13.6, 13.6, 13.6), "#FFC21A": (1.0, .54, .0103),
}


def _emisivo(hexa):
    """Color de la tabla calibrada o, si no está, aproximación de la inversa de AgX."""
    if hexa in _AGX:
        return _AGX[hexa]
    pantalla = (0, .08, .2, .35, .5, .62, .72, .8, .86, .93, 1.0)
    escena = (0, .012, .035, .085, .17, .30, .48, .75, 1.15, 2.4, 6.0)
    h = hexa.lstrip("#")
    v = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(float(np.interp(x, pantalla, escena)) for x in v)


def _plano(hexa, alfa=1.0):
    """Color plano de cómic: emisor, sin luces ni sombras."""
    nombre = f"fx_plano_{hexa}_{alfa:.2f}"
    m, n, l = materiales.nuevo(nombre)
    if n is None:
        return m
    n.remove(n["Principled BSDF"])
    e = n.new("ShaderNodeEmission")
    e.inputs["Color"].default_value = (*_emisivo(hexa), 1)
    salida = e.outputs[0]
    if alfa < 1:
        t = n.new("ShaderNodeBsdfTransparent")
        mx = n.new("ShaderNodeMixShader")
        mx.inputs[0].default_value = alfa
        l.new(t.outputs[0], mx.inputs[1])
        l.new(salida, mx.inputs[2])
        salida = mx.outputs[0]
    l.new(salida, n["Material Output"].inputs["Surface"])
    return m


def _mat_bocanada(color, opacidad=1.0, relleno=.40):
    """Bocanada de polvo o humo: masa blanda de borde deshecho. Del objeto lee `color` = (opacidad, erosión, tono).

    `relleno` es la luz propia: aplana la sombra entre lóbulos, que es lo que hace que el polvo parezca plastilina.
    """
    nombre = f"fx_bocanada_{color}_{opacidad:.2f}_{relleno:.2f}"
    m, n, l = materiales.nuevo(nombre)
    if n is None:
        return m
    b = n["Principled BSDF"]
    info = n.new("ShaderNodeObjectInfo")
    sep = n.new("ShaderNodeSeparateColor")
    l.new(info.outputs["Color"], sep.inputs[0])

    def mat(op, *valores):
        return materiales.opera(n, l, op, *valores)

    def rango(v, a, c, d=0.0, e=1.0):
        return materiales.nodo(n, l, "MapRange", v, a, c, d, e, interpolation_type="SMOOTHSTEP")

    tono = rango(sep.outputs["Blue"], 0.0, 1.0, .82, 1.12)
    col = n.new("ShaderNodeVectorMath")
    col.operation = "SCALE"
    col.inputs[0].default_value = _lineal(color)[:3]
    l.new(tono, col.inputs["Scale"])
    l.new(col.outputs[0], b.inputs["Base Color"])
    l.new(col.outputs[0], b.inputs["Emission Color"])
    b.inputs["Emission Strength"].default_value = relleno
    b.inputs["Roughness"].default_value = 1.0
    b.inputs["Specular IOR Level"].default_value = 0.0

    # borde suave: lo que se ve de canto se desvanece, y un ruido fino lo deja irregular
    tc = n.new("ShaderNodeTexCoord")
    lw = n.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = .5
    fino = n.new("ShaderNodeTexNoise")
    for k, v in (("Scale", 2.6), ("Detail", 4), ("Roughness", .62)):
        fino.inputs[k].default_value = v
    l.new(tc.outputs["Object"], fino.inputs["Vector"])
    roto = mat("MULTIPLY", mat("SUBTRACT", fino.outputs["Fac"], .5), .8)
    canto = rango(mat("ADD", lw.outputs["Facing"], roto), 0.0, .80, 1.0, 0.0)
    # erosión: otro ruido se va comiendo la bocanada al disiparse
    suma = n.new("ShaderNodeVectorMath")
    suma.operation = "ADD"
    l.new(tc.outputs["Object"], suma.inputs[0])
    az = n.new("ShaderNodeVectorMath")
    az.operation = "SCALE"
    az.inputs[0].default_value = (7.1, 3.7, 5.3)
    l.new(info.outputs["Random"], az.inputs["Scale"])
    l.new(az.outputs[0], suma.inputs[1])
    ru = n.new("ShaderNodeTexNoise")
    ru.inputs["Scale"].default_value = 2.0
    ru.inputs["Detail"].default_value = 5
    l.new(suma.outputs[0], ru.inputs["Vector"])
    valor = rango(ru.outputs["Fac"], .32, .68)
    ero = sep.outputs["Green"]
    comido = rango(valor, mat("SUBTRACT", ero, .60), mat("ADD", ero, .60))
    alfa = mat("MULTIPLY", mat("MULTIPLY", canto, comido), mat("MULTIPLY", sep.outputs["Red"], opacidad))
    l.new(alfa, b.inputs["Alpha"])
    return m


def _mat_aditivo(nombre, color, fuerza, nodos_mascara):
    """Transparente + emisión: suma luz sin tapar. `nodos_mascara(n, l)` devuelve la salida 0..1."""
    m = bpy.data.materials.new(nombre)
    m.use_nodes = True
    n, l = m.node_tree.nodes, m.node_tree.links
    n.remove(n["Principled BSDF"])
    e = n.new("ShaderNodeEmission")
    e.inputs["Color"].default_value = _lineal(color)
    k = n.new("ShaderNodeMath")
    k.name = "fuerza"
    k.operation = "MULTIPLY"
    k.inputs[1].default_value = fuerza
    l.new(nodos_mascara(n, l), k.inputs[0])
    l.new(k.outputs[0], e.inputs["Strength"])
    t = n.new("ShaderNodeBsdfTransparent")
    s = n.new("ShaderNodeAddShader")
    l.new(t.outputs[0], s.inputs[0])
    l.new(e.outputs[0], s.inputs[1])
    l.new(s.outputs[0], n["Material Output"].inputs["Surface"])
    return m


# ───────────────────────────── mallas base ─────────────────────────────

def _icoesfera(nivel=4):
    if ("ico", nivel) in _CACHE:
        return _CACHE[("ico", nivel)]
    t = (1 + 5 ** .5) / 2
    v = [Vector(p).normalized() for p in (
        (-1, t, 0), (1, t, 0), (-1, -t, 0), (1, -t, 0), (0, -1, t), (0, 1, t), (0, -1, -t), (0, 1, -t),
        (t, 0, -1), (t, 0, 1), (-t, 0, -1), (-t, 0, 1))]
    c = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6),
         (7, 1, 8), (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5), (2, 4, 11), (6, 2, 10),
         (8, 6, 7), (9, 8, 1)]
    for _ in range(nivel):
        medios, nuevas = {}, []

        def medio(a, b):
            k = (min(a, b), max(a, b))
            if k not in medios:
                medios[k] = len(v)
                v.append((v[a] + v[b]).normalized())
            return medios[k]

        for a, b, d in c:
            ab, bd, da = medio(a, b), medio(b, d), medio(d, a)
            nuevas += [(a, ab, da), (b, bd, ab), (d, da, bd), (ab, bd, da)]
        c = nuevas
    _CACHE[("ico", nivel)] = (np.array(v, dtype=np.float64), c)
    return _CACHE[("ico", nivel)]


def _bocanadas(material, variantes=8):
    """Mallas de nube: unión de lóbulos esféricos con los surcos bien suavizados. Radio ≈ 1."""
    clave = ("boc", material.name)
    if clave in _CACHE:
        return _CACHE[clave]
    u, caras = _icoesfera(4)
    aristas = np.array([(a, b) for c in caras for a, b in ((c[0], c[1]), (c[1], c[2]), (c[2], c[0]))])
    grado = np.bincount(aristas[:, 0], minlength=len(u))
    mallas = []
    for k in range(variantes):
        rng = np.random.default_rng(100 + k)
        radio = np.full(len(u), .70)
        for i in range(13):
            z = 1 - 2 * (i + .5) / 13
            a = i * 2.39996 + k
            eje = np.array((math.cos(a) * (1 - z * z) ** .5, math.sin(a) * (1 - z * z) ** .5, z))
            eje += rng.normal(0, .25, 3)
            eje /= np.linalg.norm(eje)
            d, r = rng.uniform(.48, .66), rng.uniform(.34, .54)
            p = u @ (eje * d)
            disc = p * p - d * d + r * r
            radio = np.maximum(radio, np.where(disc > 0, p + np.sqrt(np.maximum(disc, 0)), 0))
        for _ in range(14):
            media = np.bincount(aristas[:, 0], weights=radio[aristas[:, 1]], minlength=len(u)) / grado
            radio = .45 * radio + .55 * media
        mallas.append(_malla(f"fx_boc_{k}", u * (radio / radio.mean())[:, None], caras, material, suave=True))
    _CACHE[clave] = mallas
    return mallas


def _nueva_bocanada(nombre, material, padre, rng):
    mallas = _bocanadas(material)
    o = _obj(nombre, mallas[rng.randrange(len(mallas))], padre)
    o.rotation_mode = "XYZ"
    o.cycles.use_motion_blur = False            # nacen y mueren de un cuadro a otro: el desenfoque uniría los dos sitios con un barrido
    return o


def _poner_bocanada(o, pos, radio, opacidad, erosion, tono, giro):
    """`erosion` va de 0 (recién nacida) a 1 (deshecha). Ni la más nueva es maciza: por eso arranca en .34."""
    if opacidad <= .004 or radio <= .001:
        _ocultar(o)
        return
    o.location = pos
    o.scale = (radio,) * 3
    o.rotation_euler = giro
    o.color = (opacidad, .34 + .70 * erosion, tono, 1)


# ───────────────────────────── humo y polvo ─────────────────────────────

def humo_columna(origen, ini, fin, altura=9, ancho=1.2, color="#8C8F94", densidad=1.0, viento=(.4, .1, 0),
                 vida=96, opacidad=.95, semilla=1):
    """Penacho continuo que sube, se ensancha y se disuelve. Con `ini` negativo ya está formado en el cuadro 0.

    `vida` es lo que dura cada bocanada, en cuadros. Raíz animable: mover la raíz mueve todo el penacho.
    """
    rng = random.Random(semilla)
    raiz = _vacio("fx_humo", pos=origen)
    mat = _mat_bocanada(color, opacidad)
    paso = max(.6, 2.6 / max(densidad, .1))
    n = int(vida / paso) + 1
    ciclo = n * paso
    piezas = [(_nueva_bocanada("fx_humo_b", mat, raiz, rng), [rng.random() for _ in range(9)]) for _ in range(n)]
    viento = Vector(viento)

    def poner(f):
        t = f - ini
        for k, (o, s) in enumerate(piezas):
            edad = (t - k * paso) % ciclo
            nacio = t - edad
            if nacio < 0 or nacio > fin - ini or edad >= vida:
                _ocultar(o)
                continue
            u = edad / vida
            z = altura * (.25 * u + .75 * u ** .8)
            vaiven = ancho * (.06 + .34 * u)
            pos = Vector((math.sin(s[0] * 6.28 + u * 5) * vaiven + (s[1] - .5) * ancho * .28,
                          math.cos(s[2] * 6.28 + u * 4.2) * vaiven + (s[3] - .5) * ancho * .28,
                          z + (s[4] - .5) * ancho * .25))
            pos += viento * (altura * u ** 1.6)
            r = ancho * (.24 + .70 * u ** .85) * (.75 + .5 * s[5]) * (.55 + .45 * _suave(0, .07, u))
            giro = (s[6] * 6.28 + u * (s[7] - .5) * 3, s[7] * 6.28 + u * (s[8] - .5) * 3, s[8] * 6.28 + u * 1.5)
            r *= 1 - .3 * _suave(.8, 1, u)
            alfa = _suave(0, .025, u) * (1 - _suave(.55, .98, u) ** 1.3)
            _poner_bocanada(o, pos, r, alfa, _suave(.55, 1.0, u), .72 * s[1] + .25 * u, giro)

    _registrar(poner)
    return raiz


def humo_capo(origen, ini, fin, ancho=.55, altura=2.2, densidad=1.2, viento=(.15, .05, 0), semilla=2):
    """Vapor blanco y corto de radiador roto."""
    return humo_columna(origen, ini, fin, altura=altura, ancho=ancho, color="#E9EEF3", densidad=densidad,
                        viento=viento, vida=40, opacidad=.85, semilla=semilla)


def polvo_impacto(origen, cuadro, radio=2.2, color="#C9B48F", direccion=(0, 0, 1), semilla=3):
    """Anillo de bocanadas a ras de la superficie y copete central: estalla en 3 cuadros y se va en 25.

    `direccion` es la normal de la superficie golpeada. Incluye terrones que saltan y caen.
    """
    rng = random.Random(semilla)
    raiz = _vacio("fx_polvo", pos=origen)
    raiz.rotation_mode = "QUATERNION"
    raiz.rotation_quaternion = Vector((0, 0, 1)).rotation_difference(Vector(direccion).normalized())
    mat = _mat_bocanada(color)
    piezas = []

    def agregar(destino, r, retraso, sube):
        o = _nueva_bocanada("fx_polvo_b", mat, raiz, rng)
        piezas.append((o, Vector(destino), r, retraso, sube, [rng.random() for _ in range(6)]))

    for i in range(16):                                   # anillo principal
        a = i / 16 * math.tau + rng.uniform(-.12, .12)
        d = radio * rng.uniform(.72, 1.08)
        r = radio * rng.uniform(.13, .31)
        agregar((math.cos(a) * d, math.sin(a) * d, r * .55), r, rng.uniform(0, .8), .012)
    for i in range(10):                                   # relleno interior
        a = i / 10 * math.tau + rng.uniform(-.3, .3)
        d = radio * rng.uniform(.35, .6)
        r = radio * rng.uniform(.19, .27)
        agregar((math.cos(a) * d, math.sin(a) * d, r * .8), r, rng.uniform(0, 1.2), .022)
    for i in range(6):                                    # copete
        a = i * 2.4
        d = radio * rng.uniform(0, .25)
        r = radio * rng.uniform(.17, .26)
        agregar((math.cos(a) * d, math.sin(a) * d, radio * (.2 + .11 * i)), r, i * .25, .03)

    def poner(f):
        for o, destino, r, retraso, sube, s in piezas:
            t = f - cuadro - retraso * .6
            if t < 0 or t > 25:
                _ocultar(o)
                continue
            e = 1 - math.exp(-(t + .7) / 1.7)
            pos = destino * e + Vector((destino.x, destino.y, 0)) * (.012 * t)
            pos.z += sube * radio * t * .6
            tam = r * (.45 + .55 * min(1, (t + .6) / 2.6)) * (1 + .02 * t) * (1 - (.3 + .3 * s[4]) * _suave(11, 25, t))
            pos.z += radio * .12 * s[3] * _suave(6, 25, t)
            giro = (s[0] * 6.28 + t * .03 * (s[3] - .5), s[1] * 6.28 + t * .04 * (s[4] - .5), s[2] * 6.28)
            _poner_bocanada(o, pos, tam, 1 - _suave(8, 25, t) ** 1.2, _suave(8, 25, t), .25 + .75 * s[5], giro)

    _registrar(poner)
    terrones = []
    mt = materiales.pbr(f"fx_terron_{color}", _oscurecer(color, .5), rugosidad=.95)
    u, caras = _icoesfera(1)
    for k in range(3):
        g = np.random.default_rng(semilla + k)
        terrones.append(_malla(f"fx_terron_{k}", u * g.uniform(.6, 1.4, (len(u), 1)), caras, mt))
    rot = raiz.rotation_quaternion
    for i in range(22):
        o = _obj("fx_polvo_t", terrones[i % 3], raiz)
        a = rng.uniform(0, math.tau)
        v = Vector((math.cos(a) * rng.uniform(1, 2.4), math.sin(a) * rng.uniform(1, 2.4), rng.uniform(2, 5))) * radio / 2.2
        _volar(o, cuadro, rot.inverted() @ Vector((0, 0, -G)), v, radio * rng.uniform(.018, .045), rng, 24)
    return raiz


def _oscurecer(hexa, k):
    h = hexa.lstrip("#")
    return "#" + "".join(f"{int(int(h[i:i + 2], 16) * k):02X}" for i in (0, 2, 4))


def _volar(o, cuadro, gravedad, v0, tam, rng, dura):
    """Partícula simple en el espacio de su padre, sin rebote, que se encoge al final."""
    eje = Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1))).normalized()
    giro = rng.uniform(5, 14)
    o.rotation_mode = "AXIS_ANGLE"

    def poner(f):
        t = (f - cuadro) / FPS
        if t < 0 or f - cuadro > dura:
            _ocultar(o)
            return
        p = v0 * t + gravedad * (.5 * t * t)
        p.z = max(p.z, tam * .5)
        o.location = p
        o.scale = (max(1e-4, tam * (1 - _suave(dura * .7, dura, f - cuadro))),) * 3
        o.rotation_axis_angle = (giro * t, *eje)

    _registrar(poner)


def polvo_ruedas(vehiculo_raiz, ini, fin, color="#CDB893", tam=.36, semilla=4):
    """Estela de polvo de las ruedas traseras. El vehículo debe tener ya su animación: se muestrea al crearla."""
    rng = random.Random(semilla)
    escena = bpy.context.scene
    ruedas = [o for o in biblioteca.hijos_de(vehiculo_raiz) if "rueda_TI" in o.name or "rueda_TD" in o.name]
    antes, puntos = escena.frame_current, {}
    for f in range(int(ini) - 1, int(fin) + 1):
        escena.frame_set(f)
        bpy.context.view_layer.update()
        if ruedas:
            puntos[f] = [r.matrix_world.translation.copy() for r in ruedas]
        else:
            puntos[f] = [vehiculo_raiz.matrix_world @ Vector((x, -1.4, .3)) for x in (-.85, .85)]
    escena.frame_set(antes)
    raiz = _vacio("fx_estela")
    mat = _mat_bocanada(color, .9)
    piezas = []
    for f in range(int(ini), int(fin) + 1):
        for i, p in enumerate(puntos[f]):
            avance = (p - puntos[f - 1][i]).length * FPS
            if avance < 1.0:
                continue
            for j in range(1 if (f + i) % 2 else 2):
                q = puntos[f - 1][i].lerp(p, j / 2)
                q = Vector((q.x + rng.uniform(-.3, .3), q.y + rng.uniform(-.3, .3), .12))
                o = _nueva_bocanada("fx_estela_b", mat, raiz, rng)
                piezas.append((o, q, f + j / 2, min(1.0, avance / 8), [rng.random() for _ in range(6)]))

    def poner(f):
        for o, q, nace, fuerza, s in piezas:
            t = f - nace
            if t < 0 or t > 24:
                _ocultar(o)
                continue
            pos = q + Vector(((s[0] - .5) * .06 * t, (s[1] - .5) * .06 * t, t * (.008 + .05 * s[2] * s[2])))
            r = tam * (.35 + .8 * _suave(0, 10, t) + .018 * t) * (.45 + 1.0 * s[3] * s[3] + .25) * (.5 + .5 * fuerza)
            _poner_bocanada(o, pos, r, fuerza * (1 - _suave(6, 24, t)), _suave(8, 24, t), s[4],
                            (s[0] * 6, s[1] * 6, s[5] * 6))

    _registrar(poner)
    return raiz


# ───────────────────────────── escombros y ruedas ─────────────────────────────

def _copiar(o, nombre):
    """Copia un objeto con sus hijos (comparte mallas), suelto y sin animación."""
    n = o.copy()
    n.name = nombre
    n.animation_data_clear()
    n.constraints.clear()
    n.parent = None
    _col().objects.link(n)
    pila = [(o, n)]
    while pila:
        viejo, nuevo = pila.pop()
        for h in viejo.children:
            c = h.copy()
            c.parent = nuevo
            _col().objects.link(c)
            c.hide_render = c.hide_viewport = False
            pila.append((h, c))
    n.hide_render = n.hide_viewport = False
    return n


def _medidas(o):
    """Centro y dimensiones de la pieza (con hijos) en su espacio local, con la escala del objeto aplicada."""
    bpy.context.view_layer.update()
    inv = o.matrix_world.inverted()
    pts = [inv @ x.matrix_world @ Vector(v) for x in biblioteca.hijos_de(o) if x.type == "MESH" for v in x.bound_box]
    if not pts:
        pts = [Vector((-.1, -.1, -.1)), Vector((.1, .1, .1))]
    mn, mx = Vector(map(min, zip(*pts))), Vector(map(max, zip(*pts)))
    s = o.matrix_world.to_scale()
    return (mn + mx) / 2 * s.x, Vector(((mx - mn).x * s.x, (mx - mn).y * s.y, (mx - mn).z * s.z)), s


def _trayectoria(p0, v0, q0, eje, giro, radio, alto, suelo, q_plano, cuadros):
    """Simula vuelo, hasta dos rebotes y reposo plano. Devuelve [(centro, giro)] por cuadro."""
    p, v, q, rebotes, quieto = Vector(p0), Vector(v0), q0.copy(), 0, False
    salida, dt, sub = [], 1 / FPS / 6, 6
    for _ in range(cuadros):
        salida.append((p.copy(), q.copy()))
        for _ in range(sub):
            if not quieto:
                v.z -= G * dt
            p += v * dt
            q = Quaternion(eje, giro * dt) @ q
            # apoyo: de canto ocupa `radio`; asentada, solo su semiespesor
            cerca = alto if quieto else radio * .75
            if p.z <= suelo + cerca and v.z <= 0:
                if not quieto and rebotes < 2 and v.z < -1.3:
                    rebotes += 1
                    p.z = suelo + cerca
                    v = Vector((v.x * .6, v.y * .6, -v.z * .36))
                    giro *= .6
                else:
                    quieto = True
                    v.z = 0
            if quieto:
                k = min(1.0, dt * 14)
                q = q.slerp(q_plano(q), k)
                p.z += (suelo + alto - p.z) * k
                v.x *= 1 - dt * 6
                v.y *= 1 - dt * 6
                giro *= 1 - dt * 9
    return salida


def _plano_de(dims):
    """Función que lleva una orientación a la más cercana con el lado fino hacia arriba."""
    fino = min(range(3), key=lambda i: dims[i])
    local = Vector([1 if i == fino else 0 for i in range(3)])

    def plano(q):
        eje = q @ local
        meta = Vector((0, 0, 1 if eje.z >= 0 else -1))
        return eje.rotation_difference(meta) @ q

    return plano


def escombros(origen, cuadro, piezas, velocidad=(0, -4, 5), abanico=1.0, suelo=0.0, cantidad=None, semilla=5,
              ocultar_originales=True):
    """Lanza copias de `piezas` (chapas, tuercas, tapacubos) con giro, rebotes y reposo.

    Devuelve la raíz; sus hijos son las copias. `cantidad` por defecto: al menos 14.
    """
    rng = random.Random(semilla)
    raiz = _vacio("fx_escombros")
    cantidad = cantidad or max(len(piezas), 14)
    base = Vector(velocidad)
    vuelos = []
    medidas = [_medidas(p) for p in piezas]
    for i in range(cantidad):
        k = i % len(piezas)
        o = _copiar(piezas[k], f"fx_trozo_{i:02d}")
        o.parent = raiz
        centro, dims, escala = medidas[k]
        o.rotation_mode = "QUATERNION"
        lados = sorted(dims)
        radio, alto = max(.02, (lados[1] + lados[2]) / 4), max(.008, lados[0] / 2)
        v = base * rng.uniform(.55, 1.3)
        v += Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-.5, 1))) * (2.6 * abanico)
        p0 = Vector(origen) + Vector((rng.uniform(-.25, .25), rng.uniform(-.25, .25), rng.uniform(-.15, .25))) * abanico
        p0.z = max(p0.z, suelo + radio)
        q0 = Quaternion(Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1))).normalized(),
                        rng.uniform(0, 6.28))
        eje = Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1))).normalized()
        tray = _trayectoria(p0, v, q0, eje, rng.uniform(5, 15), radio, alto, suelo, _plano_de(dims), 100)
        vuelos.append((o, tray, centro, escala.copy()))
    if ocultar_originales:
        for p in piezas:
            for x in biblioteca.hijos_de(p):
                x.hide_render = x.hide_viewport = True

    def poner(f):
        for o, tray, centro, escala in vuelos:
            i = int(f - cuadro)
            if i < 0:
                _ocultar(o)
                continue
            p, q = tray[min(i, len(tray) - 1)]
            o.location = p - q @ centro
            o.rotation_quaternion = q
            o.scale = escala

    _registrar(poner)
    return raiz


def rueda_suelta(objeto, cuadro, desde, hacia, botes=3, altura=1.3, segundos=2.0):
    """La rueda (eje = X local) se va botando de `desde` a `hacia`, da un bamboleo y queda acostada.

    Usa una copia: desde `cuadro` la original queda oculta (antes de `cuadro` solo se ve la original).
    """
    raiz = _vacio("fx_rueda")
    o = _copiar(objeto, "fx_rueda_copia")
    o.parent = raiz
    centro, dims, escala = _medidas(objeto)
    radio, ancho = max(dims.y, dims.z) / 2, dims.x / 2
    originales = [(x, x.scale.copy()) for x in [objeto]]
    a, b = Vector(desde), Vector(hacia)
    d = b - a
    d.z = 0
    largo = d.length
    d.normalize()
    rumbo = math.atan2(d.y, d.x) - math.pi / 2          # el morro (+Y) apunta a donde rueda
    total = segundos * FPS
    tramos = [1.0 * .62 ** i for i in range(botes)] + [.55]
    suma = sum(tramos)
    o.rotation_mode = "QUATERNION"

    def poner(f):
        t = f - cuadro
        for x, s in originales:
            x.scale = (1e-4,) * 3 if t >= 0 else s
        if t < 0:
            _ocultar(o)
            return
        u = min(1.0, t / total)
        av = 1 - (1 - u) ** 1.7                            # frena al final
        x = av * largo
        h, ac = 0.0, 0.0
        for i, tr in enumerate(tramos):
            paso = tr / suma
            if av <= ac + paso or i == len(tramos) - 1:
                if i < botes:
                    k = (av - ac) / paso
                    h = altura * (.5 ** i) * 4 * k * (1 - k)
                    if i == 0:                             # el primer salto arranca desde la altura de `desde`
                        h += (a.z - radio - b.z) * (1 - k)
                break
            ac += paso
        giro = Quaternion((1, 0, 0), -x / max(radio, .05))
        cae = _suave(total * .86, total * 1.32, t)
        tiempo = max(0.0, t - total * .75)
        bambo = math.sin(tiempo * .75) * math.exp(-tiempo / 14) * _suave(total * .75, total * .95, t)
        vuelco = cae * (math.pi / 2) + bambo * .28 * (1 - cae)
        gira = Quaternion((0, 0, 1), rumbo + bambo * .5)
        q = gira @ Quaternion((0, 1, 0), vuelco) @ giro
        pos = a + d * x
        pos.z = b.z + radio * math.cos(vuelco) + ancho * math.sin(vuelco) + h
        o.location = pos - q @ centro
        o.rotation_quaternion = q
        o.scale = escala

    _registrar(poner)
    return raiz


def virutas(origen, cuadro, direccion=(1, 0, .5), cantidad=26, suelo=0.0, semilla=6):
    """Astillas de madera de un hachazo, que salen hacia `direccion` y quedan en el suelo."""
    rng = random.Random(semilla)
    raiz = _vacio("fx_virutas")
    claro = materiales.pbr("fx_madera_clara", "#E8BF7E", rugosidad=.7)
    oscuro = materiales.pbr("fx_madera_corteza", "#8A5A34", rugosidad=.85)
    mallas = []
    for k in range(5):
        g = random.Random(semilla + 10 + k)
        # astilla: cinta fina de madera que acaba en dos puntas torcidas
        ejes = [(-.62, .12), (-.30, 1.0), (.05, .86), (.34, .62), (.66, .10)]
        v, c = [], []
        for x, a in ejes:
            y, z, dy, dz = .115 * a * g.uniform(.75, 1.25), .030 * a * g.uniform(.7, 1.4) + .004, g.uniform(-.05, .05), g.uniform(-.045, .045)
            v += [(x, dy - y, dz - z), (x, dy + y, dz - z), (x, dy + y * g.uniform(.6, 1.), dz + z), (x, dy - y * g.uniform(.6, 1.), dz + z)]
        for i in range(len(ejes) - 1):
            p = 4 * i; c += [(p + j, p + (j + 1) % 4, p + 4 + (j + 1) % 4, p + 4 + j) for j in range(4)]
        c += [(3, 2, 1, 0), tuple(len(v) - 4 + j for j in range(4))]
        mallas.append(_malla(f"fx_viruta_{k}", v, c, oscuro if k == 4 else claro))
    base = Vector(direccion).normalized()
    vuelos = []
    for i in range(cantidad):
        o = _obj("fx_viruta", mallas[i % 5], raiz)
        o.rotation_mode = "QUATERNION"
        tam = rng.uniform(.11, .24)
        v = base * rng.uniform(2.2, 5.5) + Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-.4, 1.4))) * 1.5
        eje = Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1))).normalized()
        dims = Vector((1.2, .22, .08)) * tam
        tray = _trayectoria(origen, v, Quaternion(eje, rng.uniform(0, 6)), eje, rng.uniform(8, 20), tam * .25,
                            tam * .07, suelo, _plano_de(dims), 80)
        vuelos.append((o, tray, tam))

    def poner(f):
        for o, tray, tam in vuelos:
            i = int(f - cuadro)
            if i < 0:
                _ocultar(o)
                continue
            p, q = tray[min(i, len(tray) - 1)]
            o.location, o.rotation_quaternion = p, q
            o.scale = (tam,) * 3

    _registrar(poner)
    return raiz


# ───────────────────────────── hojas y billetes ─────────────────────────────

def _mallas_hoja(color):
    clave = ("hoja", color)
    if clave in _CACHE:
        return _CACHE[clave]
    mallas = []
    tintes = [(1, 1, 1), (1.45, 1.3, .8), (.62, .72, .7)]
    base = _lineal(color)
    for k, t in enumerate(tintes):
        c = tuple(min(1, base[i] * t[i]) for i in range(3))
        m = materiales.pbr(f"fx_hoja_{color}_{k}", c, rugosidad=.55)
        b = m.node_tree.nodes["Principled BSDF"]
        b.inputs["Emission Color"].default_value = (*c, 1)
        b.inputs["Emission Strength"].default_value = .16          # la hoja fina deja pasar algo de luz
        # óvalo en punta, doblado por el nervio; largo 1
        perfil = [(-.5, 0), (-.34, .2), (-.1, .3), (.16, .26), (.36, .15), (.5, 0)]
        v = [(x, 0, .0) for x, _ in perfil]
        for s in (1, -1):
            v += [(x, s * y, y * .45 + x * x * .12) for x, y in perfil[1:-1]]
        caras = []
        for lado, ini in ((1, 6), (-1, 10)):
            borde = [0] + list(range(ini, ini + 4)) + [5]
            for i in range(5):
                c4 = [i, i + 1, borde[i + 1], borde[i]]
                c4 = [x for n, x in enumerate(c4) if x not in c4[:n]]
                caras.append(c4 if lado > 0 else c4[::-1])
        mallas.append(_malla(f"fx_hoja_{k}", v, caras, m))
    _CACHE[clave] = mallas
    return mallas


def hojas_cayendo(origen, ini, fin, cantidad=60, radio=4.0, color="#4F9427", tam=.27, suelo=0.0, semilla=7):
    """Hojas que caen meciéndose desde un disco de `radio` en `origen`; se quedan un momento en el suelo."""
    rng = random.Random(semilla)
    raiz = _vacio("fx_hojas")
    mallas = _mallas_hoja(color)
    alto = max(.5, origen[2] - suelo)
    hojas = []
    for i in range(cantidad):
        o = _obj("fx_hoja", mallas[i % 3], raiz)
        a, d = rng.uniform(0, math.tau), radio * rng.random() ** .5
        hojas.append((o, origen[0] + d * math.cos(a), origen[1] + d * math.sin(a), rng.uniform(.7, 1.25),
                      [rng.random() for _ in range(8)]))

    def poner(f):
        for i, (o, x, y, vel, s) in enumerate(hojas):
            caida = .9 * vel                                   # m/s
            vida = (alto + rng_z(s) ) / caida * FPS + 24
            t = (f - ini) - (i + s[0]) / cantidad * vida
            if t < 0:
                _ocultar(o)
                continue
            vuelta = int(t // vida)
            nacio = f - ini - t % vida
            if nacio > fin - ini:
                _ocultar(o)
                continue
            t %= vida
            fase = s[1] * 6.28 + vuelta * 2.1
            seg = t / FPS
            z = origen[2] + rng_z(s) - caida * seg - .05 * math.sin(seg * 6.4 + fase * 2)
            libre = _suave(suelo, suelo + .5, z)
            vaiven = math.sin(seg * 3.2 + fase)
            o.location = (x + vaiven * .42 * libre + s[2] * .3 * seg,
                          y + math.cos(seg * 2.3 + fase) * .28 * libre, max(suelo + .015 + s[3] * .02, z))
            o.rotation_euler = (libre * (.9 * math.cos(seg * 3.2 + fase) + (s[4] - .5)),
                                libre * (.6 * math.sin(seg * 4.1 + fase)),
                                s[5] * 6.28 + seg * (s[6] - .5) * 3 * libre)
            o.scale = (tam * (.75 + .5 * s[7]) * max(1e-4, 1 - _suave(vida - 8, vida, t)),) * 3

    def rng_z(s):
        return (s[3] - .5) * radio * .35

    _registrar(poner)
    return raiz


def estallido_hojas(origen, cuadro, cantidad=200, radio=2.6, color="#4F9427", tam=.32, suelo=0.0, semilla=8):
    """Sacudida: las hojas salen disparadas desde la copa, frenan en el aire y bajan meciéndose."""
    rng = random.Random(semilla)
    raiz = _vacio("fx_estallido")
    mallas = _mallas_hoja(color)
    hojas = []
    for i in range(cantidad):
        o = _obj("fx_hoja", mallas[i % 3], raiz)
        d = Vector((rng.gauss(0, 1), rng.gauss(0, 1), rng.gauss(0, .7))).normalized()
        hojas.append((o, d, radio * rng.uniform(.35, 1.15), [rng.random() for _ in range(8)]))

    def poner(f):
        for o, d, alcance, s in hojas:
            t = (f - cuadro - s[0] * 2) / FPS
            if t < 0:
                _ocultar(o)
                continue
            frena = 1 - math.exp(-t * 7)
            caida = (.75 + .7 * s[1]) * max(0.0, t - (1 - math.exp(-t * 3)) / 3)
            p = Vector(origen) + d * (alcance * (.18 + .82 * frena))
            fase = s[2] * 6.28
            libre = _suave(suelo, suelo + .5, p.z - caida)
            p.x += math.sin(t * 3.4 + fase) * .35 * libre * _suave(.1, .5, t)
            p.y += math.cos(t * 2.6 + fase) * .25 * libre * _suave(.1, .5, t)
            p.z = max(suelo + .015 + s[3] * .025, p.z - caida)
            giro = (1 - math.exp(-t * 4)) * 9
            o.location = p
            o.rotation_euler = (libre * (math.cos(t * 4 + fase) + (s[4] - .5) * giro),
                                libre * (.7 * math.sin(t * 5 + fase) + (s[5] - .5) * giro),
                                s[6] * 6.28 + (s[7] - .5) * giro)
            o.scale = (tam * (.7 + .6 * s[7]),) * 3

    _registrar(poner)
    return raiz


def billete_simple(largo=.42):
    """Billete propio, sin marcas: papel verde, marco claro y medallón. Objeto plano en XY (sin enlazar)."""
    verde = materiales.pbr("fx_billete_verde", "#4FA862", rugosidad=.6, emision="#4FA862", fuerza=.18)
    claro = materiales.pbr("fx_billete_claro", "#D8F0C8", rugosidad=.6, emision="#D8F0C8", fuerza=.18)
    a, b = largo / 2, largo * .22
    v, caras, mats = [], [], []

    def rect(x0, y0, x1, y1, z, m):
        for s in (1, -1):                                   # las dos caras impresas
            n = len(v)
            q = [(x0, y0, z * s), (x1, y0, z * s), (x1, y1, z * s), (x0, y1, z * s)]
            v.extend(q if s > 0 else q[::-1])
            caras.append((n, n + 1, n + 2, n + 3))
            mats.append(m)

    def disco(cx, r, z, m):
        for s in (1, -1):
            n = len(v)
            pts = [(cx + r * math.cos(k / 14 * math.tau), r * math.sin(k / 14 * math.tau), z * s) for k in range(14)]
            v.extend(pts if s > 0 else pts[::-1])
            caras.append(tuple(range(n, n + 14)))
            mats.append(m)

    rect(-a, -b, a, b, .0006, 0)
    rect(-a * .9, -b * .8, a * .9, b * .8, .0012, 1)
    rect(-a * .84, -b * .66, a * .84, b * .66, .0018, 0)
    disco(0, b * .5, .0024, 1)
    disco(0, b * .3, .003, 0)
    disco(-a * .62, b * .2, .0024, 1)
    disco(a * .62, b * .2, .0024, 1)
    me = _malla("fx_billete", v, caras, [verde, claro])
    for p, m in zip(me.polygons, mats):
        p.material_index = m
    return bpy.data.objects.new("fx_billete_base", me)


def billetes(origen, ini, fin, piezas=None, cantidad=60, radio=2.0, suelo=0.0, semilla=9):
    """Lluvia de billetes que revolotean desde un disco en `origen`. `piezas`: objetos a copiar (planos en XY)."""
    rng = random.Random(semilla)
    raiz = _vacio("fx_billetes")
    piezas = piezas or [billete_simple()]
    alto = max(.5, origen[2] - suelo)
    lista = []
    for i in range(cantidad):
        base = piezas[i % len(piezas)]
        o = _obj("fx_billete", base.data, raiz)
        o.rotation_mode = "XYZ"
        a, d = rng.uniform(0, math.tau), radio * rng.random() ** .5
        lista.append((o, base.scale.copy(), origen[0] + d * math.cos(a), origen[1] + d * math.sin(a),
                      [rng.random() for _ in range(8)]))

    def poner(f):
        for i, (o, escala, x, y, s) in enumerate(lista):
            caida = .8 + .7 * s[0]
            baja = (alto + 1) / caida * FPS
            vida = baja + 40
            t = (f - ini) - (i + s[1]) / cantidad * min(vida, baja)
            if t < 0 or f - ini - t % vida > fin - ini:
                _ocultar(o)
                continue
            t %= vida
            seg, fase = t / FPS, s[2] * 6.28
            z = origen[2] + (s[3] - .5) * 1.2 - caida * seg + .12 * abs(math.sin(seg * 4 + fase))
            libre = _suave(suelo, suelo + .6, z)
            o.location = (x + .5 * math.sin(seg * 2.6 + fase) * libre, y + .3 * math.cos(seg * 2 + fase) * libre,
                          max(suelo + .012 + s[4] * .03, z))
            o.rotation_euler = (libre * (1.15 * math.sin(seg * 4.2 + fase) + .5),
                                libre * .8 * math.cos(seg * 3.1 + fase),
                                s[5] * 6.28 + libre * seg * (s[6] - .5) * 4)
            o.scale = escala * max(1e-4, 1 - _suave(vida - 10, vida, t))

    _registrar(poner)
    return raiz


# ───────────────────────────── golpes de cómic ─────────────────────────────

def _estrella(puntas, semilla, largo, corto, extra=0.0):
    """Contorno de estrella irregular; `extra` la engorda para el borde de tinta."""
    rng = random.Random(semilla)
    pts = []
    for i in range(puntas):
        a = i / puntas * math.tau + rng.uniform(-.09, .09)
        r = largo * (rng.uniform(.88, 1.12) if i % 2 == 0 else rng.uniform(.6, .78))
        pts.append(((r + extra * 2.1) * math.cos(a), (r + extra * 2.1) * math.sin(a)))
        a += math.pi / puntas + rng.uniform(-.07, .07)
        r = corto * rng.uniform(.9, 1.1) + extra
        pts.append((r * math.cos(a), r * math.sin(a)))
    return pts


def _abanico(nombre, pts, z, material):
    v = [(0, 0, z)] + [(x, y, z) for x, y in pts]
    n = len(pts)
    return _malla(nombre, v, [(0, 1 + i, 1 + (i + 1) % n) for i in range(n)], material)


def destello(origen, cuadro, tamano=1.6, camara=None, semilla=10, dura=4):
    """Estrella de impacto en dos capas (naranja y crema) con borde de tinta, de cara a la cámara, 4 cuadros."""
    raiz = _anclar("fx_destello", origen, camara)
    r = tamano / 2
    tinta, naranja, crema = _plano("#1A0A0D"), _plano("#FF8A12"), _plano("#FFF3C4")
    borde = tamano * .022
    # la estrella se adelanta hacia la cámara para que la pieza golpeada no la tape
    cam = _camara(camara)
    avance = _vacio("fx_destello_av", raiz, (0, 0, min(tamano * .6, 1.2) if cam else 0))
    poses = [(.72, 0.0, 1.0), (1.12, .10, 1.0), (1.0, -.04, .8), (.86, .16, .45)]
    cuadros = []
    for k, (_, _, nucleo) in enumerate(poses):
        g = _vacio("fx_destello_c", avance)
        punta = 1 + .12 * k
        interior = r * (.5 - .09 * k)
        fuera = _estrella(14, semilla + (k % 2), r * punta * (.96 if k else 1), interior)
        capas = [_abanico("fx_d_tinta", _estrella(14, semilla + (k % 2), r * punta * (.96 if k else 1), interior, borde),
                          -.01, tinta),
                 _abanico("fx_d_naranja", fuera, 0, naranja),
                 _abanico("fx_d_tinta2", _estrella(12, semilla + 3 + k, r * .66 * nucleo, r * .3 * nucleo, borde * .45),
                          .01, tinta),
                 _abanico("fx_d_crema", _estrella(12, semilla + 3 + k, r * .66 * nucleo, r * .3 * nucleo), .02, crema)]
        for me in capas:
            _obj(me.name, me, g, sombra=False)
        if k >= 1:                                          # rayitas sueltas que salen despedidas
            rng = random.Random(semilla + 20)
            for i in range(8):
                a = i / 8 * math.tau + .2 + rng.uniform(-.2, .2)
                d0 = r * (1.22 + .24 * k + rng.uniform(0, .18))
                d1 = d0 + r * rng.uniform(.3, .55) * (1.15 - .25 * k)
                w = r * .085 * (1.2 - .22 * k)
                c, s = math.cos(a), math.sin(a)
                for z, m, gordo in ((-.004, tinta, borde * .8), (0, naranja, 0)):
                    p = [(d0 - gordo * 2, 0), (d1 - (d1 - d0) * .3, -w - gordo), (d1 + gordo * 2, 0),
                         (d1 - (d1 - d0) * .3, w + gordo)]
                    v = [(c * x - s * y, s * x + c * y, z) for x, y in p]
                    _obj("fx_d_esquirla", _malla("fx_d_esquirla", v, [(0, 1, 2, 3)], m), g, sombra=False)
        cuadros.append(g)

    def poner(f):
        t = int(f - cuadro)
        for k, g in enumerate(cuadros):
            if 0 <= t < dura and k == min(3, t * 4 // dura):
                s, giro, _ = poses[k]
                g.scale = (s,) * 3
                g.rotation_euler = (0, 0, giro)
            else:
                _ocultar(g)

    _registrar(poner)
    return raiz


def rayas_rabia(objeto, ini, fin, radio=.36, camara=None, color="#E8231C", desplaza=(0, 0, 0), semilla=11, largo=1.0, con_vena=True, angulos=(8, 76, 103, 130, 157)):
    """Rayas rojas y «vena» de enfado alrededor de una cabeza, temblando. `radio` ≈ 1,4 × radio de la cabeza."""
    raiz = _anclar("fx_rabia", objeto, camara, desplaza)
    frente = _vacio("fx_rabia_f", raiz, (0, 0, radio * .7))
    rojo, tinta = _plano(color), _plano("#1A0A0D")
    largos = [.6, .72, .88, .66, .6]

    def cuna(a, d0, d1, w, grueso):
        c, s = math.cos(a), math.sin(a)
        p = [(d0 - grueso * 4, 0), (d1 + grueso, w + grueso * 1.4), (d1 + grueso * 2.2, 0), (d1 + grueso, -w - grueso * 1.4)]
        return [(c * x - s * y, s * x + c * y) for x, y in p]

    rayas = []
    for i, ang in enumerate(angulos):
        g = _vacio("fx_rabia_r", frente)
        a = math.radians(ang)
        for nombre, grueso, z, m in (("t", radio * .045, -.004, tinta), ("r", 0, 0, rojo)):
            pts = cuna(a, radio * 1.02, radio * (1.05 + .62 * largos[i % 5] * largo), radio * .085 * (.35 + .65 * largo), grueso)
            me = _malla(f"fx_rabia_{nombre}", [(x, y, z) for x, y in pts], [(0, 1, 2, 3)], m)
            _obj(me.name, me, g, sombra=False)
        rayas.append(g)
    vena = _vacio("fx_rabia_vena", frente, (radio * 1.15, radio * 1.12, .02))
    for grueso, z, m in ((radio * .19, -.004, tinta), (radio * .1, 0, rojo)):
        for q in range(4 if con_vena else 0):               # cuatro arcos que se dan la espalda
            a0 = q * math.pi / 2
            centro = (math.cos(a0 + math.pi / 4) * radio * .54, math.sin(a0 + math.pi / 4) * radio * .54)
            v, caras = [], []
            for i in range(9):
                a = a0 + math.pi * 1.25 + (i / 8 - .5) * 1.3
                for rr in (radio * .34 - grueso / 2, radio * .34 + grueso / 2):
                    v.append((centro[0] + rr * math.cos(a), centro[1] + rr * math.sin(a), z))
            caras = [(2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2) for i in range(8)]
            _obj("fx_vena", _malla("fx_vena", v, caras, m), vena, sombra=False)

    def poner(f):
        if not ini <= f <= fin:
            _ocultar(frente)
            return
        t = f - ini
        frente.scale = (1 if t > 2 else (.6, 1.25, .95)[int(t)],) * 3
        for i, g in enumerate(rayas):
            rng = random.Random(semilla * 100 + i * 17 + int(f) // 2)
            g.scale = (rng.uniform(.92, 1.14),) * 3
            g.rotation_euler = (0, 0, rng.uniform(-.06, .06))
        rng = random.Random(semilla + int(f) // 2)
        vena.scale = (1.0 + .22 * (int(f) // 4 % 2),) * 3
        vena.rotation_euler = (0, 0, rng.uniform(-.14, .14))

    _registrar(poner)
    return raiz


def vapor_orejas(objeto, ini, fin, oreja=.25, camara=None, desplaza=(0, 0, 0), semilla=12):
    """Chorros de vapor a presión por las dos orejas. `oreja` es la distancia del centro de la cabeza a la oreja."""
    rng = random.Random(semilla)
    raiz = _anclar("fx_vapor", objeto, camara, desplaza)
    mat = _mat_bocanada("#F4F7FA", .97, relleno=.55)
    vida, paso, n = 14, 1.6, 10
    piezas = [(lado, k, _nueva_bocanada("fx_vapor_b", mat, raiz, rng), [rng.random() for _ in range(5)])
              for lado in (-1, 1) for k in range(n)]

    def poner(f):
        for lado, k, o, s in piezas:
            t = f - ini
            edad = (t - k * paso) % (n * paso)
            nacio = t - edad
            if nacio < 0 or f > fin or edad > vida or int(nacio // 16) * 16 + 12 < nacio:    # a bufidos
                _ocultar(o)
                continue
            u = edad / vida
            av = 1 - (1 - u) ** 2.2
            pos = (lado * (oreja * 1.05 + oreja * 2.7 * av), oreja * (1.5 * av * av + (s[0] - .5) * .35 * u),
                   oreja * .2)
            r = oreja * (.13 + .55 * av) * (.85 + .3 * s[1])
            _poner_bocanada(o, pos, r, 1 - _suave(.5, 1, u), _suave(.6, 1, u), .6 + .4 * s[2],
                            (s[2] * 6, s[3] * 6, s[4] * 6))
            o.visible_shadow = False

    _registrar(poner)
    return raiz


def lineas_velocidad(camara, ini, fin, cantidad=46, color="#FFFFFF", semilla=13):
    """Líneas radiales de cómic en los bordes del cuadro, cambiando cada 2 cuadros. Van pegadas a la cámara."""
    cam = _camara(camara)
    esquinas = cam.data.view_frame(scene=bpy.context.scene)
    hondo = 1.0
    k = hondo / -esquinas[0].z
    mx, my = abs(esquinas[0].x * k), abs(esquinas[0].y * k)
    lejos = max(1.0, cam.data.lens / cam.get("lente_min", cam.data.lens))              # si la lente se abre en el plano, esperan más afuera
    raiz = _vacio("fx_veloz", cam, (0, 0, -hondo))
    mat = _plano(color, .72)
    caras = [(3 * i, 3 * i + 1, 3 * i + 2) for i in range(cantidad)]
    me = _malla("fx_veloz", [(0, 0, 0)] * (cantidad * 3), caras, mat)
    o = _obj("fx_veloz", me, raiz, sombra=False)

    def poner(f):
        rng = random.Random(semilla * 1000 + int(f) // 2)
        v = []
        for i in range(cantidad):
            a = (i + rng.random()) / cantidad * math.tau
            c, s = math.cos(a) * mx, math.sin(a) * my
            fuera, dentro = (1.5, rng.uniform(.66, 1.0)) if ini <= f <= fin else (1.5 * lejos, 1.45 * lejos)     # apagadas esperan fuera del cuadro: con escala, el desenfoque las estira desde el centro
            w = rng.uniform(.004, .016) * mx * 2
            largo = math.hypot(c, s)
            px, py = -s / largo * w, c / largo * w
            v += [(c * dentro, s * dentro, 0), (c * fuera + px, s * fuera + py, 0), (c * fuera - px, s * fuera - py, 0)]
        _mover(me, v)

    _registrar(poner)
    return raiz


# ───────────────────────────── grietas ─────────────────────────────

def grietas(centro, cuadro, radio=1.6, normal=(0, 0, 1), semilla=14, crece=5):
    """Grietas en el asfalto que crecen en 5 cuadros: surco negro, labios levantados claros y losas partidas."""
    rng = random.Random(semilla)
    raiz = _vacio("fx_grietas", pos=centro)
    raiz.rotation_mode = "QUATERNION"
    raiz.rotation_quaternion = Vector((0, 0, 1)).rotation_difference(Vector(normal).normalized())
    hondo = materiales.pbr("fx_grieta_hondo", "#07070A", rugosidad=1.0)
    hondo.node_tree.nodes["Principled BSDF"].inputs["Specular IOR Level"].default_value = 0
    labio = materiales.pbr("fx_grieta_labio", "#9D9A93", rugosidad=.9, relieve=.5, escala_relieve=40)
    pared = materiales.pbr("fx_grieta_pared", "#4A4846", rugosidad=.95, relieve=.5, escala_relieve=30)
    lineas = []                                             # (puntos, distancia al centro de cada punto, ancho)

    def trazar(p, ang, largo, ancho, d0, nivel):
        pts, dist = [Vector((p[0], p[1]))], [d0]
        n = max(3, int(largo / (radio * .11)))
        lado = 1
        for i in range(n):
            lado = -lado
            a = ang + lado * rng.uniform(.12, .5)
            paso = largo / n * rng.uniform(.8, 1.2)
            pts.append(pts[-1] + Vector((math.cos(a), math.sin(a))) * paso)
            dist.append(dist[-1] + paso)
            if nivel < 1 and i in (n // 3, 2 * n // 3) and rng.random() < .8:
                trazar(pts[-1], ang + rng.choice((-1, 1)) * rng.uniform(.6, 1.1), largo * rng.uniform(.28, .45),
                       ancho * .5 * (1 - i / n * .5), dist[-1], nivel + 1)
        lineas.append((pts, dist, ancho))

    n = 8
    for i in range(n):
        a = i / n * math.tau + rng.uniform(-.25, .25)
        trazar((math.cos(a) * radio * .08, math.sin(a) * radio * .08), a, radio * rng.uniform(.65, 1.05),
               radio * rng.uniform(.04, .065), radio * .08, 0)
    anillo = [(math.cos(i / 11 * math.tau) * radio * rng.uniform(.2, .3),
               math.sin(i / 11 * math.tau) * radio * rng.uniform(.2, .3)) for i in range(11)]
    lineas.append(([Vector(p) for p in anillo + anillo[:1]], [radio * .25] * 12, radio * .018))
    maximo = max(d[-1] for _, d, _ in lineas)
    alto = radio * .022
    # perfil: (desplazamiento en anchos, altura)
    perfil = [(-1.9, 0.0), (-.95, 1.0), (-.5, .7), (0, .12), (.5, .7), (.95, 1.0), (1.9, 0.0)]
    mats_tramo = [labio, pared, hondo, hondo, pared, labio]
    caras, indices, base = [], [], 0
    for pts, _, _ in lineas:
        for i in range(len(pts) - 1):
            for j in range(6):
                a = base + i * 7 + j
                caras.append((a, a + 7, a + 8, a + 1)[::-1])
                indices.append((labio, pared, hondo).index(mats_tramo[j]))
        base += len(pts) * 7
    me = _malla("fx_grieta", [(0, 0, 0)] * base, caras, [labio, pared, hondo])
    me.polygons.foreach_set("material_index", np.array(indices, dtype=np.int32))
    o = _obj("fx_grieta", me, raiz)
    # hoyo central
    pts = [(x * .82, y * .82) for x, y in anillo]
    hoyo = _obj("fx_hoyo", _abanico("fx_hoyo", pts, alto * .3, hondo), raiz)
    losas = []
    for i in range(9):
        a = i / 9 * math.tau + rng.uniform(-.2, .2)
        d = radio * rng.uniform(.14, .3)
        r = radio * rng.uniform(.06, .12)
        base_l = [(r * rng.uniform(.6, 1.3) * math.cos(k / 5 * math.tau + a),
                   r * rng.uniform(.6, 1.3) * math.sin(k / 5 * math.tau + a)) for k in range(5)]
        v = [(x, y, 0) for x, y in base_l] + [(x * .85, y * .85, r * .35) for x, y in base_l]
        c = [(5, 6, 7, 8, 9)] + [(k, (k + 1) % 5, (k + 1) % 5 + 5, k + 5) for k in range(5)]
        m = _malla("fx_losa", v, c, [pared, labio])
        m.polygons[0].material_index = 1
        l = _obj("fx_losa", m, raiz)
        l.location = (math.cos(a) * d, math.sin(a) * d, -r * .06)
        inclina = rng.uniform(.18, .5)
        losas.append((l, -math.sin(a) * -inclina, math.cos(a) * -inclina, rng.uniform(.05, .2) * r * 3))

    def poner(f):
        t = f - cuadro
        if t < 0:
            _ocultar(o)
            _ocultar(hoyo)
            for l, *_ in losas:
                _ocultar(l)
            return
        o.scale = (1, 1, 1)
        g = min(1.0, (t + 1) / crece)
        g = 1 - (1 - g) ** 1.8
        frente = g * maximo
        v = []
        for pts, dist, ancho in lineas:
            fin_ = min(frente, dist[-1])
            ultimo = pts[0]
            prof = []
            for i, p in enumerate(pts):
                if dist[i] <= frente:
                    ultimo, d = p, dist[i]
                else:
                    if i and dist[i - 1] < frente:
                        ultimo = pts[i - 1].lerp(p, (frente - dist[i - 1]) / (dist[i] - dist[i - 1]))
                    d = frente
                prof.append((ultimo.copy(), d))
            for i, (p, d) in enumerate(prof):
                a = prof[max(0, i - 1)][0]
                b = prof[min(len(prof) - 1, i + 1)][0]
                tan = (b - a) if (b - a).length > 1e-5 else (pts[min(len(pts) - 1, i + 1)] - pts[max(0, i - 1)])
                tan = tan.normalized()
                lado = Vector((-tan.y, tan.x))
                largo_total = dist[-1]
                cerrada = dist[0] == dist[-1]
                punta = 1.0 if cerrada else max(0.0, 1 - (max(0.0, d - dist[0]) / max(1e-5, largo_total - dist[0])) ** 1.6)
                punta = 0.0 if not cerrada and frente <= dist[0] else punta
                punta *= min(1.0, max(0.0, (fin_ - d) / (radio * .18))) if frente < largo_total else 1.0
                w = ancho * punta
                for k, (off, h) in enumerate(perfil):
                    q = p + lado * (off * w)
                    v.append((q.x, q.y, .002 + h * alto * min(1.0, punta * 1.6)))
        _mover(me, v)
        brinco = math.sin(min(1.0, t / 6) * math.pi)
        s = min(1.0, (t + 1) / 3)
        hoyo.scale = (s,) * 3
        for l, rx, ry, salto in losas:
            l.scale = (s,) * 3
            l.rotation_euler = (rx * s, ry * s, 0)
            l.location.z = salto * brinco * 2

    _registrar(poner)
    return raiz


# ───────────────────────────── lluvia ─────────────────────────────

def _mat_gota(nombre, alfa, brillo):
    m, n, l = materiales.nuevo(nombre)
    if n is None:
        return m
    n.remove(n["Principled BSDF"])
    e = n.new("ShaderNodeEmission")
    e.inputs["Color"].default_value = _lineal("#D6E6FF")
    e.inputs["Strength"].default_value = brillo
    t = n.new("ShaderNodeBsdfTransparent")
    mx = n.new("ShaderNodeMixShader")
    mx.inputs[0].default_value = alfa
    l.new(t.outputs[0], mx.inputs[1])
    l.new(e.outputs[0], mx.inputs[2])
    l.new(mx.outputs[0], n["Material Output"].inputs["Surface"])
    return m


def lluvia(camara, ini, fin, cantidad=700, viento=(.6, 0), velocidad=11.0, fondo=20.0, semilla=15, cerca=1.2):
    """Trazos finos translúcidos repartidos en profundidad delante de la cámara (pegados a ella).

    `viento` = inclinación en m/s (lateral del cuadro, profundidad). `cerca` = primera gota, en metros: dentro de una
    cabina se sube a 2,6 o más para que no llueva sobre el tablero.
    """
    cam = _camara(camara)
    e = cam.data.view_frame(scene=bpy.context.scene)
    tx, ty = abs(e[0].x / e[0].z), abs(e[0].y / e[0].z)
    rng = np.random.default_rng(semilla)
    raiz = _vacio("fx_lluvia", cam)
    # más gotas cerca que lo que daría el volumen, para que se lea en el teléfono
    z = cerca + (fondo - cerca) * rng.random(cantidad) ** 1.5
    ux, fase, rap = rng.uniform(-1.25, 1.25, cantidad), rng.random(cantidad), rng.uniform(.85, 1.15, cantidad)
    largo = rng.uniform(.22, .42, cantidad)
    grupo = (z > 5).astype(int) + (z > 10).astype(int)
    mats = [_mat_gota("fx_lluvia_cerca", .34, 1.1), _mat_gota("fx_lluvia_media", .42, 1.0),
            _mat_gota("fx_lluvia_lejos", .36, .85)]
    caras = [(4 * i, 4 * i + 1, 4 * i + 2, 4 * i + 3) for i in range(cantidad)]
    me = _malla("fx_lluvia", [(0, 0, 0)] * (cantidad * 4), caras, mats)
    me.polygons.foreach_set("material_index", grupo.astype(np.int32))
    o = _obj("fx_lluvia", me, raiz, sombra=False)

    def poner(f):
        if not ini <= f <= fin:
            _ocultar(o)
            return
        o.scale = (1, 1, 1)
        inv = cam.matrix_world.to_3x3().inverted()
        caida = inv @ Vector((0, 0, -velocidad))
        caida += Vector((viento[0], 0, -viento[1]))
        d = np.array(caida.normalized())
        alto = 2 * ty * z + 2.0                              # recorrido vertical de cada gota a su profundidad
        s = (fase + (f - ini) / FPS * velocidad * rap / alto) % 1.0
        centro = np.stack((ux * tx * z, (0.5 - s) * alto, -z), axis=1)
        centro[:, 0] += (.5 - s) * alto * (-d[0] / max(.2, abs(d[1])))
        ancho = np.maximum(.0022, z * .00085)
        lado = np.cross(d, (0, 0, 1))
        lado = lado / (np.linalg.norm(lado) or 1)
        a = centro - d * (largo[:, None] / 2)
        b = centro + d * (largo[:, None] / 2)
        lw = lado * ancho[:, None]
        v = np.stack((a - lw * .25, a + lw * .25, b + lw, b - lw), axis=1)
        _mover(me, v)

    _registrar(poner)
    return raiz


def salpicaduras(zona, ini, fin, cantidad=90, suelo=0.0, tam=.13, semilla=16):
    """Coronas y ondas de las gotas al pegar en el suelo. `zona` = (x0, x1, y0, y1); `cantidad` simultáneas."""
    rng = random.Random(semilla)
    raiz = _vacio("fx_salpica")
    mat = _mat_gota("fx_salpica", .34, 1.0)
    v, caras = [], []
    for i in range(20):                                      # onda
        a = i / 20 * math.tau
        v += [(math.cos(a), math.sin(a), 0), (math.cos(a) * .88, math.sin(a) * .88, 0)]
    caras += [(2 * i, (2 * i + 2) % 40, (2 * i + 3) % 40, 2 * i + 1) for i in range(20)]
    onda = _malla("fx_onda", v, caras, mat)
    v, caras = [], []
    for i in range(6):                                       # corona: gotitas en alto
        a = i / 6 * math.tau + .3
        c, s = math.cos(a), math.sin(a)
        n = len(v)
        h = .75 + .45 * (i % 2)
        v += [(c * .3, s * .3, .15), (c * .75 - s * .09, s * .75 + c * .09, h), (c * .85, s * .85, h + .25),
              (c * .75 + s * .09, s * .75 - c * .09, h)]
        caras.append((n, n + 1, n + 2, n + 3))
    corona = _malla("fx_corona", v, caras, mat)
    piezas = []
    for i in range(cantidad):
        a = _obj("fx_onda", onda, raiz, sombra=False)
        b = _obj("fx_corona", corona, raiz, sombra=False)
        piezas.append((a, b, rng.random()))
    vida = 8

    def poner(f):
        for i, (a, b, s) in enumerate(piezas):
            t = f - ini + s * vida
            if not ini <= f <= fin:
                _ocultar(a)
                _ocultar(b)
                continue
            u = (t % vida) / vida
            g = random.Random(semilla * 7919 + i * 131 + int(t // vida))
            p = (g.uniform(zona[0], zona[1]), g.uniform(zona[2], zona[3]), suelo + .006)
            a.location = b.location = p
            r = tam * g.uniform(.7, 1.3)
            a.scale = (max(1e-4, r * (.25 + .9 * u) * (1 - _suave(.7, 1, u))),) * 2 + (1,)
            h = math.sin(u / .6 * math.pi) if u < .55 and i % 3 else 0.0     # corona solo al inicio y de pie
            h = .45 + .55 * h if h > 0 else 0.0
            b.scale = (r * (.35 + .5 * u), r * (.35 + .5 * u), r * h * .9) if h > 0 else (1e-4,) * 3
            b.rotation_euler = (0, 0, g.uniform(0, 6))

    _registrar(poner)
    return raiz


def gotas_cristal(objeto_parabrisas, ini, fin, cantidad=240, tam=.014, semilla=17):
    """Gotas sobre el parabrisas (lo siguen): van apareciendo y algunas escurren dejando rastro."""
    rng = random.Random(semilla)
    obj = objeto_parabrisas
    bpy.context.view_layer.update()
    mw = obj.matrix_world
    escala = sum(mw.to_scale()) / 3
    me = obj.data
    me.calc_loop_triangles()
    m3 = mw.to_3x3()
    tris, pesos = [], []
    for t in me.loop_triangles:
        p = [me.vertices[i].co for i in t.vertices]
        nw = (m3 @ t.normal).normalized()
        if nw.z < -.05:                                      # nada de caras que miran al suelo
            continue
        tris.append((p, t.normal.copy()))
        pesos.append(((m3 @ (p[1] - p[0])).cross(m3 @ (p[2] - p[0]))).length)
    raiz = _vacio("fx_gotas", obj)
    if not tris:
        return raiz
    m, n, l = materiales.nuevo("fx_gota_cristal")
    if n is not None:
        b = n["Principled BSDF"]
        b.inputs["Base Color"].default_value = _lineal("#AFCBE6")
        b.inputs["Roughness"].default_value = .03
        b.inputs["Emission Color"].default_value = _lineal("#BFD8F0")
        b.inputs["Emission Strength"].default_value = .3
        lw = n.new("ShaderNodeLayerWeight")
        mr = n.new("ShaderNodeMapRange")                    # centro claro, borde marcado
        mr.inputs["From Min"].default_value = .15
        mr.inputs["From Max"].default_value = .85
        mr.inputs["To Min"].default_value = .1
        mr.inputs["To Max"].default_value = .75
        l.new(lw.outputs["Facing"], mr.inputs["Value"])
        l.new(mr.outputs["Result"], b.inputs["Alpha"])
    u, caras = _icoesfera(2)
    v = np.vstack((u, u * .17 + (-.38, .22, .95)))          # la segunda bolita es el brillo
    caras = list(caras) + [tuple(i + len(u) for i in c) for c in caras]
    gota = _malla("fx_gota", v, caras, [m, _plano("#FFFFFF", .9)], suave=True)
    indices = np.repeat((0, 1), len(caras) // 2).astype(np.int32)
    gota.polygons.foreach_set("material_index", indices)
    abajo = m3.inverted() @ Vector((0, 0, -1))
    piezas = []
    for i, (p, nor) in enumerate(rng.choices(tris, weights=pesos, k=cantidad)):
        a, b_ = rng.random(), rng.random()
        if a + b_ > 1:
            a, b_ = 1 - a, 1 - b_
        punto = p[0] + (p[1] - p[0]) * a + (p[2] - p[0]) * b_ + nor * (.004 / escala)
        o = _obj("fx_gota", gota, raiz, sombra=False)
        o.rotation_mode = "QUATERNION"
        base_q = Vector((0, 0, 1)).rotation_difference(nor)
        baja = (abajo - nor * abajo.dot(nor)).normalized()
        # eje x de la gota alineado con la bajada, para estirarla al escurrir
        eje_x = base_q @ Vector((1, 0, 0))
        giro = eje_x.rotation_difference(baja)
        o.rotation_quaternion = giro @ base_q
        piezas.append((o, punto, baja, rng.random(), rng.random(), rng.random() < .14))

    def poner(f):
        for o, punto, baja, s, r, escurre in piezas:
            nace = ini + s * max(1, (fin - ini) * .7)
            t = f - nace
            if t < 0 or f > fin:
                _ocultar(o)
                continue
            d = tam * (.45 + r * r * 1.3) / escala
            pos = punto
            estira = 1.0
            if escurre and t > 10:
                k = (t - 10) % 45
                pos = punto + baja * (.18 / escala * _suave(0, 30, k) ** 1.5)
                estira = 1 + 2.4 * _suave(2, 20, k) * (1 - _suave(30, 45, k))
                d *= 1.25 * (1 - _suave(36, 45, k))
            o.location = pos - baja * (d * (estira - 1) * .8)
            crece = min(1.0, t / 3)
            o.scale = tuple(max(1e-4, q * crece) for q in (d * estira, d, d * .42))

    _registrar(poner)
    return raiz


# ───────────────────────────── luces ─────────────────────────────

def haz_faro(origen, direccion, largo=14, angulo=16, color="#FFF1C9", fuerza=1.0, semilla=18):
    """Cono de luz aditivo con gradiente y ruido que se mueve. `angulo` = apertura total en grados.

    Solo dibuja el haz: si debe alumbrar el suelo, añade un foco aparte. La raíz se puede emparentar al coche.
    """
    raiz = _vacio("fx_haz", pos=origen)
    raiz.rotation_mode = "QUATERNION"
    raiz.rotation_quaternion = Vector(direccion).normalized().to_track_quat("Z", "Y")
    r1 = largo * math.tan(math.radians(angulo) / 2)
    r0 = .09
    mats = []

    def mascara(exp):
        def f(n, l):
            sitio = n.new("ShaderNodeTexCoord").outputs["Object"]
            lejos = materiales.nodo(n, l, "SeparateXYZ", sitio, sale=2)
            cae = materiales.opera(n, l, "POWER", materiales.nodo(n, l, "MapRange", lejos, 0, largo, 1, 0), 2.0)
            canto = n.new("ShaderNodeLayerWeight").outputs["Facing"]
            borde = materiales.opera(n, l, "POWER", materiales.opera(n, l, "SUBTRACT", 1, canto), exp)
            mapa = n.new("ShaderNodeMapping")
            mapa.name = "mapa"
            mapa.inputs["Scale"].default_value = (2.2, 2.2, .28)
            l.new(sitio, mapa.inputs["Vector"])
            ru = n.new("ShaderNodeTexNoise")
            ru.inputs["Scale"].default_value = 1.0
            ru.inputs["Detail"].default_value = 3
            l.new(mapa.outputs[0], ru.inputs["Vector"])
            grano = materiales.nodo(n, l, "MapRange", ru.outputs["Fac"], .3, .7, .55, 1.25)
            # se apaga al acercarse al suelo: sin corte duro
            alto = materiales.nodo(n, l, "SeparateXYZ", n.new("ShaderNodeNewGeometry").outputs["Position"], sale=2)
            piso = materiales.nodo(n, l, "MapRange", alto, 0, .5, interpolation_type="SMOOTHSTEP")
            haz = cae
            for factor in (borde, grano, piso):
                haz = materiales.opera(n, l, "MULTIPLY", haz, factor)
            return haz
        return f

    for k, (ancho, exp, peso) in enumerate(((1.0, 3.4, .34), (.55, 2.8, .4), (.25, 2.0, .42))):
        seg, anillos = 40, 8
        v = []
        for j in range(anillos + 1):
            u = j / anillos
            r = (r0 + (r1 - r0) * u) * ancho
            v += [(r * math.cos(i / seg * math.tau), r * math.sin(i / seg * math.tau), u * largo) for i in range(seg)]
        caras = [(j * seg + i, j * seg + (i + 1) % seg, (j + 1) * seg + (i + 1) % seg, (j + 1) * seg + i)
                 for j in range(anillos) for i in range(seg)]
        mat = _mat_aditivo(f"fx_haz_{k}", color, fuerza * peso, mascara(exp))
        mats.append(mat)
        _obj("fx_haz_cono", _malla("fx_haz", v, caras, mat, suave=True), raiz, sombra=False)

    def poner(f):
        for k, m in enumerate(mats):
            m.node_tree.nodes["mapa"].inputs["Location"].default_value = (semilla + k * 3.1 + f * .012, f * .009,
                                                                          -f * .03)

    _registrar(poner)
    return raiz


def rayos_sol(origen, ini, fin, cantidad=22, radio=30, color="#FFE6A0", fuerza=1.1, camara=None, semilla=19):
    """Abanico de rayos anchos detrás de un objeto (ponlo un poco más lejos que él), girando despacio."""
    rng = random.Random(semilla)
    raiz = _anclar("fx_rayos", origen, camara)
    disco = _vacio("fx_rayos_d", raiz)

    def mascara(n, l):
        tc = n.new("ShaderNodeTexCoord")
        largo = n.new("ShaderNodeVectorMath")
        largo.operation = "LENGTH"
        l.new(tc.outputs["Object"], largo.inputs[0])
        mr = n.new("ShaderNodeMapRange")
        mr.interpolation_type = "SMOOTHSTEP"
        mr.inputs["From Min"].default_value = radio * .02
        mr.inputs["From Max"].default_value = radio
        mr.inputs["To Min"].default_value = 1
        mr.inputs["To Max"].default_value = 0
        l.new(largo.outputs["Value"], mr.inputs["Value"])
        # borde lateral suave: el UV.x va de 0 a 1 a lo ancho de cada rayo
        uv = n.new("ShaderNodeAttribute")
        uv.attribute_name = "lado"
        a = n.new("ShaderNodeMath")
        a.operation = "MULTIPLY"
        l.new(mr.outputs[0], a.inputs[0])
        l.new(uv.outputs["Fac"], a.inputs[1])
        geo = n.new("ShaderNodeNewGeometry")                # se funden antes de tocar el suelo
        sep = n.new("ShaderNodeSeparateXYZ")
        l.new(geo.outputs["Position"], sep.inputs[0])
        piso = n.new("ShaderNodeMapRange")
        piso.interpolation_type = "SMOOTHSTEP"
        piso.inputs["From Max"].default_value = 2.5
        l.new(sep.outputs["Z"], piso.inputs["Value"])
        b = n.new("ShaderNodeMath")
        b.operation = "MULTIPLY"
        l.new(a.outputs[0], b.inputs[0])
        l.new(piso.outputs[0], b.inputs[1])
        return b.outputs[0]

    mat = _mat_aditivo("fx_rayos", color, fuerza, mascara)
    v, caras, lados = [], [], []
    for i in range(cantidad):
        a = (i + rng.uniform(-.15, .15)) / cantidad * math.tau
        w = math.pi / cantidad * rng.uniform(.3, .75)
        n = len(v)
        largo = radio * rng.uniform(.75, 1.05)
        for da, lado in ((-w, 0.0), (-w * .45, 1.0), (w * .45, 1.0), (w, 0.0)):
            v.append((math.cos(a + da) * largo, math.sin(a + da) * largo, i * .001))
            lados.append(lado)
        v.append((0, 0, i * .001))
        lados.append(.6)
        caras += [(n + 4, n, n + 1), (n + 4, n + 1, n + 2), (n + 4, n + 2, n + 3)]
    me = _malla("fx_rayos", v, caras, mat)
    me.attributes.new("lado", "FLOAT", "POINT").data.foreach_set("value", np.array(lados, dtype=np.float32))
    _obj("fx_rayos_m", me, disco, sombra=False)

    def poner(f):
        if not ini <= f <= fin:
            _ocultar(disco)
            return
        t = f - ini
        s = _suave(-1, 8, t)
        disco.scale = (s,) * 3
        disco.rotation_euler = (0, 0, t / FPS * .16)

    _registrar(poner)
    return raiz
