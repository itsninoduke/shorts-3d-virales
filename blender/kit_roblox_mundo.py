"""Modo premium de roblox («mundo»): aldea grande con modelos y texturas reales CC0, cielo HDRI, multitudes,
personajes de bloques con ropa 3D, cámara planeada que no se detiene y Cycles. 3:4 (1080x1440).

Ejes: X ancho, Y fondo (la calle avanza hacia +Y), Z arriba. 1 unidad ≈ 30 cm; una persona mide 5,2.
escenas.py define plano_N(k, shot); cada plano empieza con k.mundo(estado) y termina con k.camara(claves).
Los assets se bajan antes con setup/descargar_mundo.py."""
import math
import os
import random
from pathlib import Path

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Matrix, Vector

import camara_mundo as cm
import kit_lowpoly as base
import kit_roblox as r6
import movimientos_premium as mv

ROOT = Path(__file__).resolve().parents[1]
RES = (1080, 1440)
ALTURA_PERSONA = 5.2
EXPOSICION = {'dia': .0, 'atardecer': .1, 'noche': .25}
SOL = {'dia': ((48, 0, -38), 3.6, (1.0, .95, .86)), 'atardecer': ((76, 0, -62), 4.2, (1.0, .62, .34)),
       'noche': ((42, 0, 34), 1.1, (.55, .66, 1.0))}
BRUMA = {'dia': ((.52, .66, .82), .0021), 'atardecer': ((.86, .52, .34), .0024), 'noche': ((.035, .055, .11), .0026)}
FUERZA_CIELO = {'dia': .95, 'atardecer': .9, 'noche': .2}

f = base.f
_S = dict(f0=1, f1=2, fps=30, estado='dia', heroe=None)
_cast, _poses, _cache = [], {}, {}
_plano = [0]


def carpeta_mundo():
    base_dir = os.environ.get('ASSETS_3D_CACHE') or ROOT / 'recursos/assets-3d/cache'
    return Path(base_dir) / 'mundo'


def limpiar():
    base.limpiar()
    _cache.clear()
    for c in list(bpy.data.collections):
        if c.name.startswith(('proto_', 'molde_')):
            bpy.data.collections.remove(c)


def iniciar(shot, fps, assets=None):
    r6.iniciar(shot, fps, assets)
    _S.update(f0=int(shot['start_frame']), f1=int(shot['end_frame']), fps=fps, estado='dia', heroe=None)
    _plano[0] = int(shot.get('id', 1))
    _cast.clear()
    _poses.clear()
    _cache.clear()


def _n():
    return max(1, _S['f1'] - _S['f0'])


def _u(fr):
    return (fr - _S['f0']) / _n()


def _link(obj, col=None):
    (col or bpy.context.scene.collection).objects.link(obj)
    return obj


def _vacio(nombre, loc=(0, 0, 0), padre=None, col=None):
    o = bpy.data.objects.new(nombre, None)
    _link(o, col)
    o.location = loc
    o.parent = padre
    return o


def _malla(nombre, verts, caras, mat, padre=None, col=None, loc=(0, 0, 0), suave=False):
    me = bpy.data.meshes.new(nombre)
    me.from_pydata(verts, [], caras)
    me.update()
    if suave:
        for p in me.polygons:
            p.use_smooth = True
    if mat:
        me.materials.append(mat)
    o = bpy.data.objects.new(nombre, me)
    _link(o, col)
    o.parent = padre
    o.location = loc
    return o


_CUBO = [(x, y, z) for x in (-.5, .5) for y in (-.5, .5) for z in (-.5, .5)]
_CARAS = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]


def bloque(nombre, tam, loc, mat, padre=None, col=None, bisel=0.0):
    o = _malla(nombre, [(x * tam[0], y * tam[1], z * tam[2]) for x, y, z in _CUBO], _CARAS, mat, padre, col, loc)
    if bisel:
        m = o.modifiers.new('bisel', 'BEVEL')
        m.width, m.segments = bisel, 2
    return o


def color(hexa, rug=.55, emite=0.0):
    clave = ('color', hexa, rug, emite)
    if clave not in _cache:
        m = bpy.data.materials.new(f'c_{hexa}_{emite}')
        m.use_nodes = True
        b = m.node_tree.nodes.get('Principled BSDF')
        c = base.hexa(hexa)
        b.inputs['Base Color'].default_value = c
        b.inputs['Roughness'].default_value = rug
        if emite:
            b.inputs['Emission Color'].default_value = c
            b.inputs['Emission Strength'].default_value = emite
        _cache[clave] = m
    return _cache[clave]


def _imagen(ruta, datos=False):
    if not ruta.is_file():
        raise FileNotFoundError(f'Falta {ruta}. Corre: python3 setup/descargar_mundo.py')
    img = bpy.data.images.load(str(ruta), check_existing=True)
    if datos:
        img.colorspace_settings.name = 'Non-Color'
    return img


def pbr(ident, escala=8.0, tinte=None):
    """Textura fotográfica de Poly Haven proyectada en caja: `escala` = unidades que cubre una repetición."""
    clave = ('pbr', ident, escala, tinte)
    if clave in _cache:
        return _cache[clave]
    d = carpeta_mundo() / 'texturas'
    m = bpy.data.materials.new(f'pbr_{ident}')
    m.use_nodes = True
    nodos, enlaces = m.node_tree.nodes, m.node_tree.links
    bsdf = nodos.get('Principled BSDF')
    geo = nodos.new('ShaderNodeNewGeometry')
    mapa = nodos.new('ShaderNodeMapping')
    mapa.inputs['Scale'].default_value = (1 / escala,) * 3
    coords = nodos.new('ShaderNodeTexCoord')
    enlaces.new(coords.outputs['Object'], mapa.inputs['Vector'])
    nodos.remove(geo)

    def tex(sufijo, datos):
        t = nodos.new('ShaderNodeTexImage')
        t.image = _imagen(d / f'{ident}_{sufijo}.jpg', datos)
        t.projection, t.projection_blend = 'BOX', .2
        enlaces.new(mapa.outputs['Vector'], t.inputs['Vector'])
        return t

    dif = tex('diff', False)
    salida = dif.outputs['Color']
    if tinte:
        mix = nodos.new('ShaderNodeMix')
        mix.data_type, mix.blend_type = 'RGBA', 'MULTIPLY'
        mix.inputs['Factor'].default_value = 1.0
        enlaces.new(salida, mix.inputs['A'])
        mix.inputs['B'].default_value = base.hexa(tinte)
        salida = mix.outputs['Result']
    enlaces.new(salida, bsdf.inputs['Base Color'])
    enlaces.new(tex('rough', True).outputs['Color'], bsdf.inputs['Roughness'])
    nm = nodos.new('ShaderNodeNormalMap')
    nm.inputs['Strength'].default_value = .7
    enlaces.new(tex('nor', True).outputs['Color'], nm.inputs['Color'])
    enlaces.new(nm.outputs['Normal'], bsdf.inputs['Normal'])
    _cache[clave] = m
    return m


# ------------------------------------------------------------------ modelos reales
def _proto(ident):
    """Colección con los objetos del .blend de Poly Haven (no se enlaza a la escena) y sus límites."""
    if ('proto', ident) in _cache:
        return _cache[('proto', ident)]
    ruta = carpeta_mundo() / 'modelos' / ident / f'{ident}.blend'
    if not ruta.is_file():
        raise FileNotFoundError(f'Falta {ruta}. Corre: python3 setup/descargar_mundo.py')
    with bpy.data.libraries.load(str(ruta), link=False) as (src, dst):
        dst.objects = list(src.objects)
    col = bpy.data.collections.new('proto_' + ident)
    mallas = [o for o in dst.objects if o is not None and o.type == 'MESH']
    # Si el archivo trae niveles de detalle, se usa solo el primero.
    if any('LOD0' in o.name for o in mallas):
        mallas = [o for o in mallas if 'LOD0' in o.name]
    mn, mx = Vector((1e9,) * 3), Vector((-1e9,) * 3)
    for o in mallas:
        col.objects.link(o)
        m, p = o.matrix_basis.copy(), o.parent
        while p is not None:
            m = p.matrix_basis @ o.matrix_parent_inverse @ m
            p = p.parent
        o.parent = None
        o.matrix_world = m
        for c in o.bound_box:
            v = m @ Vector(c)
            mn = Vector(map(min, mn, v))
            mx = Vector(map(max, mx, v))
    col.instance_offset = ((mn.x + mx.x) / 2, (mn.y + mx.y) / 2, mn.z)
    _cache[('proto', ident)] = (col, mx - mn)
    return _cache[('proto', ident)]


def modelo(ident, loc, alto, rot=0.0, padre=None):
    col, tam = _proto(ident)
    o = _vacio(f'{ident}_i', loc, padre)
    o.instance_type, o.instance_collection = 'COLLECTION', col
    esc = alto / max(tam.z, 1e-6)
    o.scale = (esc,) * 3
    o.rotation_euler.z = math.radians(rot)
    return o


# ------------------------------------------------------------------ cielo, sol, terreno
def _cielo(estado):
    import json  # noqa: F401
    sys_ids = {'dia': 'kloofendal_48d_partly_cloudy_puresky', 'atardecer': 'qwantani_sunset_puresky',
               'noche': 'qwantani_night_puresky'}
    ruta = carpeta_mundo() / 'cielos' / f'{sys_ids[estado]}.hdr'
    w = bpy.data.worlds.new('cielo')
    bpy.context.scene.world = w
    w.use_nodes = True
    nodos, enlaces = w.node_tree.nodes, w.node_tree.links
    fondo = nodos.get('Background')
    tex = nodos.new('ShaderNodeTexEnvironment')
    tex.image = _imagen(ruta)
    hsv = nodos.new('ShaderNodeHueSaturation')
    hsv.inputs['Saturation'].default_value = 1.35 if estado != 'noche' else 1.0
    hsv.inputs['Value'].default_value = .85 if estado == 'dia' else 1.0
    enlaces.new(tex.outputs['Color'], hsv.inputs['Color'])
    if estado == 'noche':
        tinte = nodos.new('ShaderNodeMix')
        tinte.data_type, tinte.blend_type = 'RGBA', 'MULTIPLY'
        tinte.inputs[0].default_value = 1.0
        tinte.inputs[7].default_value = (.30, .55, 1.5, 1)      # 6 y 7 son las entradas de color; 'A'/'B' por nombre son las float
        enlaces.new(hsv.outputs['Color'], tinte.inputs[6])
        enlaces.new(tinte.outputs[2], fondo.inputs['Color'])
    else:
        enlaces.new(hsv.outputs['Color'], fondo.inputs['Color'])
    fondo.inputs['Strength'].default_value = FUERZA_CIELO[estado]


def _sol(estado):
    rot, fuerza, rgb = SOL[estado]
    d = bpy.data.lights.new('sol', 'SUN')
    d.energy, d.color, d.angle = fuerza, rgb, math.radians(1.5)
    o = _link(bpy.data.objects.new('sol', d))
    o.rotation_euler = tuple(math.radians(a) for a in rot)


def altura_suelo(x, y):
    """Plano en la aldea (radio 90 alrededor de la calle), colinas suaves hacia el horizonte."""
    r = math.hypot(x, y - 35)
    k = max(0.0, min(1.0, (r - 95) / 130))
    ondas = math.sin(x * .031) * math.cos(y * .027) + .6 * math.sin(x * .012 + y * .017 + 2)
    return k * k * (3 - 2 * k) * (16 + 13 * ondas)


def _terreno():
    n, lado = 150, 900.0
    verts = []
    for j in range(n + 1):
        for i in range(n + 1):
            x, y = -lado / 2 + lado * i / n, -lado / 2 + 35 + lado * j / n
            verts.append((x, y, altura_suelo(x, y)))
    caras = [(j * (n + 1) + i, j * (n + 1) + i + 1, (j + 1) * (n + 1) + i + 1, (j + 1) * (n + 1) + i)
             for j in range(n) for i in range(n)]
    _malla('suelo', verts, caras, pbr('leafy_grass', 14.0), suave=True)
    bloque('calle', (15, 190, .3), (0, 45, -.08), pbr('cobblestone_floor_04', 9.0))
    bloque('plaza', (44, 30, .26), (0, 38, -.085), pbr('cobblestone_floor_04', 9.0))


def mundo(estado='dia', aldea=True, bosque=True):
    """Construye cielo, sol, terreno y (opcional) la aldea y el bosque del horizonte. Determinista."""
    _S['estado'] = estado
    _cielo(estado)
    _sol(estado)
    _terreno()
    if aldea:
        _aldea(estado)
    if bosque:
        _bosque()


PAREDES = (('painted_plaster_wall', '#F2D9A6'), ('painted_plaster_wall', '#D98B6B'), ('brick_wall_001', None),
           ('painted_plaster_wall', '#A9CBD9'), ('brown_planks_05', None), ('painted_plaster_wall', '#EFE7D2'))
TECHOS = ('clay_roof_tiles_02', 'grey_roof_tiles', 'clay_roof_tiles_02')


def casa(loc, rot=0.0, estilo=0, ancho=13.0, fondo=11.0, alto=8.5, padre=None, luces=False):
    """Casa con muros y techo de textura fotográfica; la puerta mira a -Y local."""
    raiz = _vacio('casa', loc, padre)
    raiz.rotation_euler.z = math.radians(rot)
    tex, tinte = PAREDES[estilo % len(PAREDES)]
    muro = pbr(tex, 7.0, tinte)
    madera = pbr('brown_planks_05', 4.0, '#8A6A4A')
    bloque('muros', (ancho, fondo, alto), (0, 0, alto / 2), muro, raiz)
    bloque('zocalo', (ancho + .5, fondo + .5, 1.0), (0, 0, .5), pbr('brick_wall_001', 5.0, '#8C8C8C'), raiz)
    h, v = 4.6, 1.2
    a2, f2 = ancho / 2 + v, fondo / 2 + v
    _malla('techo', [(-a2, -f2, alto), (a2, -f2, alto), (a2, 0, alto + h), (-a2, 0, alto + h), (-a2, f2, alto), (a2, f2, alto)],
           [(0, 1, 2, 3), (3, 2, 5, 4)], pbr(TECHOS[estilo % 3], 6.0), raiz)
    for sx in (-ancho / 2, ancho / 2):
        _malla('hastial', [(sx, -fondo / 2, alto), (sx, fondo / 2, alto), (sx, 0, alto + h - .45)], [(0, 1, 2)], muro, raiz)
    bloque('cumbrera', (ancho + 2 * v, .5, .4), (0, 0, alto + h), madera, raiz, bisel=.1)
    bloque('puerta', (2.8, .3, 5.6), (-ancho * .22, -fondo / 2 - .1, 2.8), madera, raiz, bisel=.08)
    bloque('pomo', (.3, .3, .3), (-ancho * .22 + .8, -fondo / 2 - .3, 2.7), color('#D9B44A', .25), raiz, bisel=.1)
    vidrio = color('#FFC873', .15, 4.0) if luces else color('#35506B', .08)
    for x, z in ((ancho * .2, 4.0), (ancho * .2 + 3.4, 4.0), (-ancho * .22, 7.3)):
        bloque('marco', (2.7, .25, 2.5), (x, -fondo / 2 - .05, z), color('#F4EEDF'), raiz, bisel=.06)
        bloque('vidrio', (2.1, .2, 1.9), (x, -fondo / 2 - .2, z), vidrio, raiz)
        bloque('cruz_v', (.16, .12, 1.9), (x, -fondo / 2 - .34, z), color('#F4EEDF'), raiz)
        bloque('cruz_h', (2.1, .12, .16), (x, -fondo / 2 - .34, z), color('#F4EEDF'), raiz)
        bloque('repisa', (3.1, .7, .25), (x, -fondo / 2 - .3, z - 1.4), madera, raiz, bisel=.05)
    for sx in (-1, 1):
        bloque('ventana_lado', (.25, 2.4, 2.2), (sx * ancho / 2, 0, 4.0), vidrio, raiz)
    bloque('chimenea', (1.6, 1.6, 4.2), (ancho * .28, fondo * .2, alto + h * .72), pbr('brick_wall_001', 3.0), raiz, bisel=.05)
    return raiz


# (x, y, rotación, estilo): la puerta de cada casa mira a la calle.
PARCELAS = [(-19, -6, 90, 0), (19, 0, -90, 1), (-20, 14, 90, 2), (20, 20, -90, 3), (-27, 37, 90, 4), (28, 41, -90, 0),
            (-19, 61, 90, 1), (20, 63, -90, 2), (-21, 82, 90, 5), (19, 85, -90, 4), (-40, 4, 120, 3), (41, 12, -115, 5),
            (-45, 66, 65, 0), (44, 70, -60, 1), (-15, 108, 12, 2), (12, 116, -8, 3), (-36, 100, 40, 4), (37, 103, -35, 0)]


def _aldea(estado):
    rng = random.Random(7)
    for i, (x, y, rot, est) in enumerate(PARCELAS):
        casa((x, y, 0), rot, est, ancho=rng.uniform(11, 14.5), alto=rng.uniform(7.5, 9.5), luces=estado == 'noche')
    for y in range(-8, 100, 22):
        for x in (-8.6, 8.6):
            modelo('street_lamp_01', (x, y + (3 if x > 0 else 0), 0), 10.5, rot=90 if x < 0 else -90)
            if estado == 'noche':
                luz = bpy.data.lights.new('farol', 'POINT')
                luz.energy, luz.color, luz.shadow_soft_size = 900, (1.0, .64, .3), .4
                _link(bpy.data.objects.new('farol', luz)).location = (x * .9, y + (3 if x > 0 else 0), 9.2)
    utiles = (('wooden_barrels_01', 3.6), ('wooden_crate_01', 1.9), ('painted_wooden_bench', 2.6), ('wooden_bucket_01', 1.5),
              ('wooden_picnic_table', 2.6), ('boulder_01', 2.0), ('tree_stump_01', 2.0), ('shrub_02', 2.6), ('flower_gazania', 1.4))
    for i in range(110):
        ident, alto = utiles[i % len(utiles)] if i < 70 else utiles[7 + i % 2]
        x = rng.choice((-1, 1)) * rng.uniform(12.6, 16.5)      # pegados a las casas: la calle y la plaza quedan libres
        y = rng.uniform(-14, 100)
        if 24 < y < 60:
            x *= 1.22
        modelo(ident, (x, y, 0), alto * rng.uniform(.85, 1.2), rot=rng.uniform(0, 360))


def _bosque():
    """Anillo de árboles reales hasta el horizonte (instancias: la malla se guarda una sola vez)."""
    rng = random.Random(11)
    puestos = 0
    while puestos < 190:
        x, y = rng.uniform(-260, 260), rng.uniform(-60, 330)
        if -52 < x < 52 and -40 < y < 132:
            continue
        modelo('jacaranda_tree', (x, y, altura_suelo(x, y) - .4), rng.uniform(17, 30), rot=rng.uniform(0, 360))
        puestos += 1


# ------------------------------------------------------------------ árboles que caminan
def _tubo(nombre, puntos, radios, mat, padre=None, lados=9):
    verts, caras = [], []
    pts = [Vector(p) for p in puntos]
    for i, (p, r) in enumerate(zip(pts, radios)):
        eje = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
        a = eje.orthogonal().normalized()
        b = eje.cross(a)
        for k in range(lados):
            t = 2 * math.pi * k / lados
            verts.append(tuple(p + (a * math.cos(t) + b * math.sin(t)) * r))
    for i in range(len(pts) - 1):
        for k in range(lados):
            caras.append((i * lados + k, i * lados + (k + 1) % lados, (i + 1) * lados + (k + 1) % lados, (i + 1) * lados + k))
    caras.append(tuple(range((len(pts) - 1) * lados, len(pts) * lados)))
    return _malla(nombre, verts, caras, mat, padre, suave=True)


def _cara_arbol(tronco, alto, corteza, boca):
    """Cara grande por encima de las raíces: nudo de corteza, ojos ámbar con pupila, cejas y boca. -Y es el frente."""
    cz, fy = alto * .2, -alto * .062
    nudo = base.esfera('nudo', 1.0, (0, 0, 0), corteza, sub=3)
    nudo.parent, nudo.location, nudo.scale = tronco, (0, -alto * .012, cz), (alto * .074, alto * .058, alto * .085)
    ojos, felices = [], []
    ambar, negro = color('#FFC53D', .25, 1.4), color('#160D07', .5)
    for lado in (-1, 1):
        x = lado * alto * .031
        o = base.esfera('ojo', alto * .023, (0, 0, 0), ambar, sub=3)
        o.parent, o.location, o.scale = tronco, (x, fy, cz + alto * .018), (1, .55, 1.15)
        pupila = base.esfera('pupila', alto * .010, (0, 0, 0), negro, sub=3)
        pupila.parent, pupila.location = o, (-lado * alto * .002, -alto * .021, 0)
        ojos.append(o)
        ceja = _tubo('ceja', [(x - lado * alto * .024, fy - alto * .012, cz + alto * .047), (x, fy - alto * .02, cz + alto * .056),
                              (x + lado * alto * .028, fy - alto * .004, cz + alto * .05)],
                     [alto * .006, alto * .008, alto * .004], color('#3B2414', .9), tronco)
        ceja['ceja'] = 1
        arco = _tubo('ojo_feliz', [(x + alto * .022 * math.cos(math.pi * i / 8), fy - alto * .016, cz + alto * .008 + alto * .022 * math.sin(math.pi * i / 8))
                                   for i in range(9)], [alto * .0058] * 9, ambar, tronco)
        arco.hide_render = arco.hide_viewport = True
        felices.append(arco)
    zb, fb = cz - alto * .04, -alto * .068
    if boca == 'sonrisa':
        pts = [(alto * .04 * (i / 4 - 1), fb, zb + alto * .022 * (i / 4 - 1) ** 2 - alto * .006) for i in range(9)]
        _tubo('boca', pts, [alto * .004] + [alto * .0085] * 7 + [alto * .004], negro, tronco)
    else:
        hueco_boca = base.esfera('boca', 1.0, (0, 0, 0), color('#070402', 1.0), sub=3)
        hueco_boca.parent, hueco_boca.location = tronco, (0, fb + alto * .012, zb)
        hueco_boca.location = (0, fb + alto * .004, zb)
        hueco_boca.scale = (alto * .027, alto * .008, alto * .017)
    return ojos, felices


def arbol(loc, alto=22.0, rot=0.0, patas=6, ojos=False, semilla=1, levantado=0.0, alcance=1.0, frente=False, copa=0.0, hueco=False, boca='abierta'):
    """Jacaranda real sobre raíces-pata. levantado=0 plantado (las raíces quedan bajo tierra); 1 = de pie para caminar."""
    rng = random.Random(semilla)
    if ojos and not copa:
        copa = alto * .15       # las ramas del modelo quedan por encima de la cara
    raiz = _vacio('arbol', loc)
    raiz.rotation_euler.z = math.radians(rot)
    tronco = _vacio('arbol_tronco', (0, 0, 0), raiz)
    modelo('jacaranda_tree', (0, 0, copa), alto, rot=rng.uniform(0, 360), padre=tronco)
    zanca = alto * .2
    corteza = pbr('bark_brown_02', alto * .1, '#B89878')
    _tubo('fuste', [(0, 0, -alto * .06), (0, 0, alto * .02), (0, 0, alto * .12), (0, 0, alto * .3 + copa)], [alto * .01, alto * .052, alto * .05 if not ojos else alto * .056, alto * .006 if not ojos else alto * .026], corteza, tronco, 14)
    piernas = []
    for i in range(patas):
        ang = 2 * math.pi * (i + rng.uniform(-.15, .15)) / patas
        if frente:           # una raíz apunta exactamente hacia -Y (para abrazarla)
            ang = -math.pi / 2 + 2 * math.pi * i / patas
        if hueco:            # deja libres 100 grados hacia -Y: ahí cabe quien abraza el tronco
            ang = math.radians(-40 + 260 * i / max(1, patas - 1))
        cadera = _vacio(f'cadera{i}', (0, 0, alto * .09), tronco)
        cadera.rotation_euler.z = ang
        largo = alto * rng.uniform(.2, .27) * alcance
        h = alto * .09
        _tubo(f'raiz{i}', [(0, 0, 0), (largo * .35, 0, h * .75), (largo * .75, 0, -zanca * .45),
                           (largo, rng.uniform(-.4, .4), -zanca - h + alto * .012), (largo * 1.22, rng.uniform(-.6, .6), -zanca - h + .05)],
              [alto * .06, alto * .042, alto * .034, alto * .027, alto * .008], corteza, cadera)
        piernas.append((cadera, ang, i % 2))
    cuencas, felices = [], []
    if ojos:
        cuencas, felices = _cara_arbol(tronco, alto, corteza, boca)
    a = dict(raiz=raiz, tronco=tronco, piernas=piernas, alto=alto, zanca=zanca, ojos=cuencas, felices=felices)
    raiz.location.z = loc[2] + levantado * zanca
    a['base_z'] = loc[2]
    return a


def caminar_arbol(a, desde=None, hasta=None, u0=0.0, u1=1.0, ciclo=1.6, nivel=1.0, zancada=1.0):
    """El árbol avanza paso a paso entre dos puntos (x, y) con bamboleo del tronco."""
    r = a['raiz']
    desde = Vector((desde or (r.location.x, r.location.y)))
    hasta = Vector((hasta or tuple(desde)))
    fase = random.Random(int(desde.x * 13 + desde.y * 7)).random()
    for fr in range(f(u0), f(u1) + 1):
        t = (fr - f(u0)) / max(1, f(u1) - f(u0))
        s = (fr - _S['f0']) / _S['fps']
        p = desde.lerp(hasta, t)
        golpe = abs(math.sin(2 * math.pi * (s / ciclo + fase)))
        r.location = (p.x, p.y, a['base_z'] + nivel * a['zanca'] + golpe * a['alto'] * .018)
        r.keyframe_insert('location', frame=fr)
        a['tronco'].rotation_euler = (math.radians(3.5 * math.sin(2 * math.pi * (s / ciclo + fase))),
                                      math.radians(2.5 * math.cos(2 * math.pi * (s / ciclo + fase))), 0)
        a['tronco'].keyframe_insert('rotation_euler', frame=fr)
        for cadera, ang, par in a['piernas']:
            q = math.sin(2 * math.pi * (s / ciclo + fase) + math.pi * par)
            cadera.rotation_euler = (0, math.radians(-13 * zancada * max(0, q)), ang + math.radians(9 * zancada * q))
            cadera.keyframe_insert('rotation_euler', frame=fr)


def levantar_arbol(a, u0=0.0, u1=.5, desde=0.0, hasta=1.0, temblor=True):
    """Sale de la tierra (o se sienta, con desde=1, hasta=0)."""
    r = a['raiz']
    x, y = r.location.x, r.location.y
    for fr in range(_S['f0'], _S['f1'] + 1):
        t = max(0.0, min(1.0, (_u(fr) - u0) / max(1e-6, u1 - u0)))
        k = desde + (hasta - desde) * t * t * (3 - 2 * t)
        t_mov = 1.0 if 0 < t < 1 else 0.0
        s = (fr - _S['f0']) / _S['fps']
        r.location = (x + (.14 * math.sin(s * 47) * t_mov if temblor else 0), y, a['base_z'] + k * a['zanca'])
        r.keyframe_insert('location', frame=fr)
        a['tronco'].rotation_euler = (math.radians(2.5 * math.sin(s * 2.1) + 4 * t_mov * math.sin(s * 5)), math.radians(2 * math.sin(s * 1.7)), 0)
        a['tronco'].keyframe_insert('rotation_euler', frame=fr)
        for i, (cadera, ang, par) in enumerate(a['piernas']):
            cadera.rotation_euler = (0, math.radians(-18 * math.sin(math.pi * t) * (1 if i % 2 else .5)), ang + math.radians(3 * math.sin(s * 3 + i)))
            cadera.keyframe_insert('rotation_euler', frame=fr)


def dormir_ojos(a, u=.5):
    """Cierra los ojos en u: desaparecen los abiertos y quedan dos arcos contentos (^ ^)."""
    fr = f(u)
    for lista, antes in ((a['ojos'], False), (a.get('felices', []), True)):
        for o in lista:
            for cuando, oculto in ((max(_S['f0'], fr - 1), antes), (fr, not antes)):
                for parte in (o, *o.children):
                    parte.hide_render = parte.hide_viewport = oculto
                    parte.keyframe_insert('hide_render', frame=cuando)
                    parte.keyframe_insert('hide_viewport', frame=cuando)


def cuerda(desde, hasta, radio=.3, comba=1.4):
    """Soga trenzada: tres cabos retorcidos sobre una curva con peso, de dos tonos."""
    a, b = Vector(desde), Vector(hasta)
    largo = (b - a).length
    paso = radio * 7.5                       # longitud de una vuelta de la trenza
    n = max(24, int(largo / paso * 8))
    eje = [a.lerp(b, i / n) - Vector((0, 0, comba * math.sin(math.pi * i / n))) for i in range(n + 1)]
    lado = (b - a).orthogonal().normalized()
    otro = (b - a).normalized().cross(lado)
    cabos = []
    for k, tono in enumerate(('#E4C58A', '#9C7440', '#C9A36A')):
        pts = []
        for i, c in enumerate(eje):
            fase = 2 * math.pi * (k / 3 + largo * i / n / paso)
            pts.append(c + (lado * math.cos(fase) + otro * math.sin(fase)) * radio * .55)
        cabos.append(_tubo('cuerda', pts, [radio * .6] * len(pts), color(tono, .95), lados=6))
    return cabos


def estaca(loc):
    bloque('estaca', (.6, .6, 2.6), (loc[0], loc[1], 1.0), pbr('brown_planks_05', 3.0), bisel=.12)
    vueltas = [(loc[0] + .46 * math.cos(i * math.pi / 5), loc[1] + .46 * math.sin(i * math.pi / 5), 1.45 + i * .018) for i in range(31)]
    _tubo('nudo', vueltas, [.12] * len(vueltas), color('#C9A36A', .95), lados=6)


# ------------------------------------------------------------------ personas
PIELES = ('#F3C75B', '#E8B04B', '#F0C27A', '#C98E55', '#9A6436')
TORSOS = ('#D8352B', '#2563C9', '#2E9E57', '#F2A91F', '#7E3FB8', '#EDEDED', '#14897F', '#E2607C', '#40454F', '#B5651D')
PIERNAS = ('#263859', '#3B3B42', '#6B4A2B', '#1F4E3D', '#4A3A6A')
PELOS = ('#3A2313', '#6B3F1E', '#15130F', '#C8952E', '#8E2B17')
PRENDAS = ('chaqueta', 'capucha', 'gorro', 'bufanda', 'mochila', 'delantal')


def persona(nombre, loc=(0, 0, 0), rot=0.0, piel='#F3C75B', torso='#D8352B', piernas='#263859', pelo='#3A2313',
            prendas=(), prenda_color='#20242C', cara='sonrisa', escala=1.0, col=None, registrar=True):
    """Personaje de bloques (6 partes) con prendas 3D encima. loc = suelo bajo los pies; mira hacia -Y con rot=0."""
    raiz = _vacio(nombre, (loc[0], loc[1], loc[2] + 2 * escala), col=col)
    raiz.scale = (escala,) * 3
    raiz.rotation_euler.z = math.radians(rot)
    cuerpo = _vacio(nombre + '_cuerpo', (0, 0, 0), raiz, col)
    m_torso, m_piel, m_pierna = color(torso), color(piel, .45), color(piernas)
    bloque('torso', (2, 1, 2), (0, 0, 1), m_torso, cuerpo, col, .06)
    cabeza = _vacio('cabeza_pivote', (0, 0, 2.0), cuerpo, col)
    bpy.ops.mesh.primitive_cylinder_add(vertices=40, radius=.6, depth=1.2)
    cil = bpy.context.object
    for c in list(cil.users_collection):
        c.objects.unlink(cil)
    _link(cil, col)
    cil.parent, cil.location = cabeza, (0, 0, .62)
    cil.data.materials.append(m_piel)
    bev = cil.modifiers.new('bisel', 'BEVEL')
    bev.width, bev.segments = .14, 4
    decal = r6._decal(cil, cara)
    if col is not None:
        for c in list(decal.users_collection):
            c.objects.unlink(decal)
        col.objects.link(decal)
    m_pelo = color(pelo, .7)
    prendas = tuple(prendas)
    if 'gorro' not in prendas and 'capucha' not in prendas:
        bloque('pelo', (1.34, 1.3, .34), (0, .04, 1.2), m_pelo, cabeza, col, .14)
        bloque('nuca', (1.3, .3, .85), (0, .56, .74), m_pelo, cabeza, col, .1)
    m_pr = color(prenda_color, .7)
    if 'gorro' in prendas:
        bloque('gorro', (1.4, 1.4, .5), (0, 0, 1.3), m_pr, cabeza, col, .2)
        bloque('doblez', (1.46, 1.46, .18), (0, 0, 1.07), color('#EFE9DA', .8), cabeza, col, .06)
        bloque('pompon', (.38, .38, .38), (0, 0, 1.68), color('#EFE9DA', .8), cabeza, col, .17)
    if 'capucha' in prendas:
        bloque('cap_arriba', (1.52, 1.4, .28), (0, .08, 1.34), m_pr, cabeza, col, .14)
        bloque('cap_atras', (1.52, .34, 1.4), (0, .68, .66), m_pr, cabeza, col, .14)
        for x in (-.74, .74):
            bloque('cap_lado', (.2, 1.2, 1.3), (x, .14, .66), m_pr, cabeza, col, .08)
        bloque('cordon_i', (.08, .06, .7), (-.3, -.62, 1.35), color('#F4F1E8'), cuerpo, col)
        bloque('cordon_d', (.08, .06, .7), (.3, -.62, 1.35), color('#F4F1E8'), cuerpo, col)
    if 'chaqueta' in prendas or 'capucha' in prendas:
        for x in (-.66, .66):
            bloque('solapa', (.86, 1.16, 2.04), (x, 0, 1.0), m_pr, cuerpo, col, .09)
        bloque('cremallera', (.07, .08, 1.9), (0, -.55, .95), color('#C9CED6', .3), cuerpo, col)
        for x in (-.62, .62):
            bloque('bolsillo', (.6, .08, .45), (x, -.6, .5), m_pr, cuerpo, col, .03)
    if 'bufanda' in prendas:
        bloque('bufanda', (1.5, 1.34, .36), (0, 0, 2.0), color('#D8402F', .8), cuerpo, col, .15)
        bloque('punta', (.42, .14, 1.0), (.4, -.66, 1.5), color('#D8402F', .8), cuerpo, col, .05)
    if 'mochila' in prendas:
        bloque('mochila', (1.55, .7, 1.6), (0, .86, 1.05), color('#8A5A2B', .8), cuerpo, col, .2)
        for x in (-.62, .62):
            bloque('correa', (.2, .1, 1.9), (x, -.54, 1.05), color('#5C3A18', .8), cuerpo, col)
    if 'delantal' in prendas:
        bloque('delantal', (1.5, .12, 2.2), (0, -.62, .35), color('#F2EBDD', .8), cuerpo, col, .03)
    miembros = {}
    for parte, x, z in (('brazo_i', -1.5, 1.8), ('brazo_d', 1.5, 1.8), ('pierna_i', -.5, 0), ('pierna_d', .5, 0)):
        piv = _vacio(f'{nombre}_{parte}', (x, 0, z), cuerpo if 'brazo' in parte else raiz, col)
        brazo = 'brazo' in parte
        bloque(parte, (1, 1, 2), (0, 0, -.8 if brazo else -1), m_piel if brazo else m_pierna, piv, col, .05)
        if brazo:
            manga = m_pr if ('chaqueta' in prendas or 'capucha' in prendas) else m_torso
            bloque('manga', (1.08, 1.08, 1.25 if manga is m_pr else .7), (0, 0, -.42 if manga is m_pr else -.15), manga, piv, col, .06)
        else:
            bloque('zapato', (1.05, 1.16, .42), (0, -.06, -1.8), color('#1B1B1F', .5), piv, col, .1)
        miembros[parte] = piv
    p = dict(nombre=nombre, raiz=raiz, cuerpo=cuerpo, cabeza=cabeza, miembros=miembros, rot=rot,
             origen=Vector(raiz.location), escala=escala, decal=decal)
    if registrar:
        _cast.append(p)
    return p


def heroe(loc, rot=0.0, cara='sonrisa', **kw):
    """Tito: niño con sudadera roja; se reconoce en cualquier plano. Queda marcado para medir su tamaño."""
    opciones = dict(piel='#F3C75B', torso='#EDEDED', piernas='#263859', pelo='#6B3F1E', prendas=('capucha', 'mochila'),
                    prenda_color='#E3261E', escala=.82)
    opciones.update(kw)
    p = persona('tito', loc, rot, cara=cara, **opciones)
    _S['heroe'] = p
    return p


def cara(p, expresion, u=0.0):
    """Cambia la cara a partir del instante u (claves de visibilidad)."""
    nueva = r6._decal(p['decal'].parent, expresion)
    for o, antes, despues in ((p['decal'], False, True), (nueva, True, False)):
        for fr, oculto in ((_S['f0'], antes if u > 0 else despues), (f(u), despues)):
            o.hide_render = oculto
            o.keyframe_insert('hide_render', frame=fr)
    p['decal'] = nueva


def _aplicar(p, pose, origen, rumbo, fr):
    rad = lambda v: tuple(math.radians(a) for a in v)
    e = p['escala']
    p['raiz'].location = (origen.x, origen.y, origen.z + (pose['salto'] - pose['baja']) * e)
    p['raiz'].rotation_euler = (0, 0, math.radians(rumbo) + math.radians(pose['cuerpo'][2]))
    p['cuerpo'].rotation_euler = rad((pose['cuerpo'][0], pose['cuerpo'][1], 0))
    p['cabeza'].rotation_euler = rad(pose['cabeza'])
    for nombre, piv in p['miembros'].items():
        piv.rotation_euler = rad(pose[nombre])
    for o in (p['raiz'], p['cuerpo'], p['cabeza'], *p['miembros'].values()):
        o.keyframe_insert('rotation_euler', frame=fr)
    p['raiz'].keyframe_insert('location', frame=fr)


def actua(p, tramos, hasta=None, rumbo=None, fase=0.0):
    """tramos = [(u, movimiento)]: cambia de movimiento en cada u (mezcla de 5 cuadros). `hasta` (x, y[, z]) desplaza
    a la persona durante todo el plano; `rumbo` fija hacia dónde mira (grados) o sigue su desplazamiento."""
    tramos = sorted(tramos)
    origen = Vector(p['origen'])
    fin = Vector(origen)
    if hasta:
        fin.x, fin.y = hasta[0], hasta[1]
        if len(hasta) > 2:
            fin.z = hasta[2] + 2 * p['escala']
    r = p['rot'] if rumbo is None else rumbo
    if hasta and rumbo is None and (fin - origen).xy.length > .2:
        r = math.degrees(math.atan2(fin.x - origen.x, -(fin.y - origen.y)))
    for fr in range(_S['f0'], _S['f1'] + 1):
        u, s = _u(fr), (fr - _S['f0']) / _S['fps']
        i = max([k for k, (a, _) in enumerate(tramos) if a <= u] or [0])
        pose = mv.mover(tramos[i][1], s, fase)
        desde_cambio = fr - f(tramos[i][0])
        if i and desde_cambio < 5:
            ant, w = mv.mover(tramos[i - 1][1], s, fase), (desde_cambio + 1) / 6
            pose = {k: (tuple(a + (b - a) * w for a, b in zip(ant[k], pose[k])) if isinstance(pose[k], tuple) else ant[k] + (pose[k] - ant[k]) * w)
                    for k in pose}
        _aplicar(p, pose, origen.lerp(fin, u), r, fr)


def recorrer(p, puntos):
    """puntos = [(u, (x, y))]: posición por tramos (lineal). Se llama después de `actua`; conserva saltos y agachadas."""
    origen = Vector(p['origen'])
    alturas = {}
    for fr in range(_S['f0'], _S['f1'] + 1):
        bpy.context.scene.frame_set(fr)
        alturas[fr] = p['raiz'].location.z
    for fr in range(_S['f0'], _S['f1'] + 1):
        u = _u(fr)
        i = max([k for k, (a, _) in enumerate(puntos) if a <= u] or [0])
        a, pa = puntos[i]
        b, pb = puntos[min(i + 1, len(puntos) - 1)]
        t = 0 if b <= a else min(1.0, (u - a) / (b - a))
        p['raiz'].location = (pa[0] + (pb[0] - pa[0]) * t, pa[1] + (pb[1] - pa[1]) * t, alturas.get(fr, origen.z))
        p['raiz'].keyframe_insert('location', frame=fr)


def mirar(p, punto):
    """Rumbo (grados) para que la persona mire hacia `punto`."""
    return math.degrees(math.atan2(punto[0] - p['origen'].x, -(punto[1] - p['origen'].y)))


def al_azar(rng):
    return dict(piel=rng.choice(PIELES), torso=rng.choice(TORSOS), piernas=rng.choice(PIERNAS), pelo=rng.choice(PELOS),
                prendas=tuple(rng.sample(PRENDAS, rng.choice((1, 1, 2)))), prenda_color=rng.choice(TORSOS),
                cara=rng.choice(('sonrisa', 'neutra', 'sorpresa', 'sonrisa', 'presumido')))


def multitud(n, zona, movimientos, mira=None, variantes=8, semilla=3, evitar=()):
    """n personas instanciadas en `zona` (x0, x1, y0, y1); cada variante actúa con un movimiento distinto.
    mira = (x, y) hacia donde miran (±35°). `evitar` = [(x, y, radio)] zonas libres (cámara, héroe)."""
    rng = random.Random(semilla)
    moldes = []
    for v in range(min(variantes, n)):
        col = bpy.data.collections.new(f'molde_{semilla}_{v}_{len(bpy.data.collections)}')
        p = persona(f'm{semilla}_{v}', (0, 0, 0), 0, col=col, registrar=False, **al_azar(rng))
        actua(p, [(0, movimientos[v % len(movimientos)]), (.5, movimientos[(v + 1 + v % 2) % len(movimientos)])], fase=rng.random() * 3)
        moldes.append(col)
    puestos, intentos, lugares = 0, 0, []
    while puestos < n and intentos < n * 30:
        intentos += 1
        x, y = rng.uniform(zona[0], zona[1]), rng.uniform(zona[2], zona[3])
        if any(math.hypot(x - a, y - b) < r for a, b, r in (*evitar, *[(a, b, 2.7) for a, b in lugares])):
            continue
        o = _vacio(f'persona_{puestos}', (x, y, altura_suelo(x, y)))
        o.instance_type, o.instance_collection = 'COLLECTION', moldes[puestos % len(moldes)]
        rumbo = math.degrees(math.atan2(mira[0] - x, -(mira[1] - y))) if mira else rng.uniform(0, 360)
        o.rotation_euler.z = math.radians(rumbo + rng.uniform(-30, 30))
        o.scale = (rng.uniform(.88, 1.08),) * 3
        lugares.append((x, y))
        puestos += 1
    return puestos


# ------------------------------------------------------------------ texto y aire
def letrero(texto, loc, rot=0.0, ancho=11.0, tam=1.7, detalle=None, luz=False):
    """Cartel de tablones encalados con letras Anton; `detalle` añade una tablilla debajo."""
    raiz = _vacio('letrero', loc)
    raiz.rotation_euler.z = math.radians(rot)
    madera = pbr('brown_planks_05', 4.0, '#7A5A3A')
    lineas = texto.split('\n')
    alto = tam * 1.3 * len(lineas) + .9
    for x in (-ancho / 2 + .8, ancho / 2 - .8):
        bloque('poste', (.6, .6, loc[2] + alto / 2), (x, .45, -(loc[2]) / 2 + alto / 4), madera, raiz, bisel=.08)
    bloque('borde', (ancho + .7, .35, alto + .7), (0, .2, 0), color('#2B3A4A'), raiz, bisel=.1)
    bloque('tabla', (ancho, .4, alto), (0, .05, 0), color('#F4EFE2', .8), raiz, bisel=.06)
    fuente = bpy.data.fonts.load(str(ROOT / 'recursos/fonts/Anton-400.ttf'), check_existing=True)

    def linea(t, z, size, mat):
        c = bpy.data.curves.new('t', 'FONT')
        c.body, c.font, c.size = t, fuente, size
        c.align_x, c.align_y, c.extrude = 'CENTER', 'CENTER', .06
        c.materials.append(mat)
        o = _link(bpy.data.objects.new('texto', c))
        o.parent, o.location = raiz, (0, -.22, z)
        o.rotation_euler.x = math.radians(90)
        bpy.context.view_layer.update()
        if o.dimensions.x > ancho * .9:
            o.scale.x = o.scale.y = ancho * .9 / o.dimensions.x

    for i, t in enumerate(lineas):
        linea(t, tam * 1.3 * ((len(lineas) - 1) / 2 - i), tam, color('#B3231B' if i else '#1D2530', .6))
    if detalle:
        bloque('tablilla', (ancho * .72, .35, 2.0), (0, .05, -alto / 2 - 1.3), color('#D8B47A', .8), raiz, bisel=.06)
        linea(detalle, -alto / 2 - 1.3, 1.45, color('#2A1D10', .6))
    if luz:
        d = bpy.data.lights.new('foco', 'AREA')
        d.energy, d.color, d.size = 260, (1.0, .85, .6), 4
        o = _link(bpy.data.objects.new('foco', d))
        o.parent, o.location = raiz, (0, -4, alto)
        o.rotation_euler.x = math.radians(45)
    return raiz


def hojas(centro, radio=14.0, n=140, tono=('#8E6AD8', '#B493F0', '#6FA84B'), caida=2.2, semilla=5):
    """Pétalos y hojas en el aire, todos con el mismo viento (+X)."""
    rng = random.Random(semilla)
    mats = [color(c, .8) for c in tono]
    moldes = [bpy.data.meshes.new(f'hoja{i}') for i in range(len(mats))]
    for me, m in zip(moldes, mats):
        me.from_pydata([(-.22, 0, 0), (0, -.12, .02), (.22, 0, 0), (0, .12, .02)], [], [(0, 1, 2, 3)])
        me.materials.append(m)
    alto = 2 * radio
    for i in range(n):
        o = _link(bpy.data.objects.new('hoja', moldes[i % len(moldes)]))
        x, y, z = (centro[0] + rng.uniform(-radio, radio), centro[1] + rng.uniform(-radio, radio), rng.uniform(0, alto))
        vel, giro = rng.uniform(.6, 1.4), rng.uniform(1.5, 4)
        for fr in list(range(_S['f0'], _S['f1'] + 1, 4)) + [_S['f1']]:
            s = (fr - _S['f0']) / _S['fps']
            o.location = (x + 1.7 * s * vel + .6 * math.sin(s * giro + i), y + .5 * math.cos(s * giro + i), max(.1, (z - caida * s * vel)))
            o.rotation_euler = (s * giro + i, s * giro * .7, i)
            o.keyframe_insert('location', frame=fr)
            o.keyframe_insert('rotation_euler', frame=fr)


def relleno(loc, mira, fuerza=2500, tono=(1.0, .72, .45), tam=12.0):
    """Luz suave de apoyo para que la cara y el tronco no queden a contraluz."""
    d = bpy.data.lights.new('relleno', 'AREA')
    d.energy, d.color, d.size = fuerza, tono, tam
    o = _link(bpy.data.objects.new('relleno', d))
    o.location = loc
    o.rotation_euler = (Vector(mira) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
    return o


def luciernagas(centro, radio=16.0, n=90, semilla=9):
    rng = random.Random(semilla)
    mat = color('#FFE27A', .4, 14.0)
    molde = base.esfera('luz_molde', .032, (0, 0, -50), mat, sub=2)
    for i in range(n):
        o = _link(bpy.data.objects.new('luciernaga', molde.data))
        x, y, z = (centro[0] + rng.uniform(-radio, radio), centro[1] + rng.uniform(-radio, radio), rng.uniform(.8, 9))
        for fr in list(range(_S['f0'], _S['f1'] + 1, 6)) + [_S['f1']]:
            s = (fr - _S['f0']) / _S['fps']
            o.location = (x + math.sin(s * 1.3 + i), y + math.cos(s * .9 + i * 2), z + .5 * math.sin(s * 2 + i))
            o.keyframe_insert('location', frame=fr)


def polvo(centro, u0=0.0, n=26, radio=5.0, semilla=2):
    """Golpe de polvo y piedras al salir o sentarse las raíces (sin volúmenes: piezas sólidas)."""
    rng = random.Random(semilla)
    mats = [pbr('cobblestone_floor_04', 2.0, '#8B6F52'), color('#6E5238', 1.0)]
    for i in range(n):
        o = base.esfera('piedra', rng.uniform(.15, .55), (0, 0, -9), mats[i % 2], sub=1)
        ang, v, vz = rng.uniform(0, 2 * math.pi), rng.uniform(2, 7), rng.uniform(5, 13)
        ox, oy = centro[0] + math.cos(ang) * radio, centro[1] + math.sin(ang) * radio
        for fr in range(_S['f0'], _S['f1'] + 1):
            s = max(0.0, (_u(fr) - u0) * _n() / _S['fps'] - (i % 7) * .08)
            z = vz * s - 9.8 * s * s
            o.location = (ox + math.cos(ang) * v * s, oy + math.sin(ang) * v * s, max(.15, z) if s > 0 and z > -.5 else (.2 if s > 0 else -2))
            o.rotation_euler = (s * 4, s * 3, i)
            o.keyframe_insert('location', frame=fr)
            o.keyframe_insert('rotation_euler', frame=fr)


# ------------------------------------------------------------------ cámara y render
def camara(claves, f_stop=None, foco=None):
    """Claves de camara_mundo (u, pos, mira, lente) horneadas cuadro a cuadro. Sin claves fijas: el gate lo mide."""
    total = _S['f1'] - _S['f0'] + 1
    poses = cm.trayectoria(claves, total)
    cam = base.camara(poses[0][0], poses[0][1], poses[0][2])
    cam.animation_data_clear()
    cam.data.animation_data_clear()
    cam.data.sensor_fit, cam.data.sensor_height = 'VERTICAL', cm.SENSOR_V
    cam.data.clip_start, cam.data.clip_end = .1, 4000
    for c in list(cam.constraints):
        cam.constraints.remove(c)
    for i, (pos, mira, lente) in enumerate(poses):
        fr = _S['f0'] + i
        cam.location = pos
        cam.rotation_euler = (Vector(mira) - Vector(pos)).to_track_quat('-Z', 'Y').to_euler()
        cam.data.lens = lente
        cam.keyframe_insert('location', frame=fr)
        cam.keyframe_insert('rotation_euler', frame=fr)
        cam.data.keyframe_insert('lens', frame=fr)
        if f_stop:
            cam.data.dof.focus_distance = (Vector(foco or mira) - Vector(pos)).length
            cam.data.dof.keyframe_insert('focus_distance', frame=fr)
    cam.data.dof.use_dof = bool(f_stop)
    if f_stop:
        cam.data.dof.aperture_fstop = f_stop
    _poses[_plano[0]] = [[list(p), list(m), l] for p, m, l in poses]
    return cam


def poses_camara():
    return dict(_poses)


def _bruma(estado):
    """Perspectiva aérea en cada material: con la distancia se mezcla con el color del horizonte (sin volúmenes)."""
    rgb, dens = BRUMA[estado]
    for m in bpy.data.materials:
        if not m.use_nodes or m.get('bruma'):
            continue
        nt = m.node_tree
        salida = next((n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL' and n.inputs['Surface'].is_linked), None)
        if salida is None:
            continue
        m['bruma'] = True
        origen = salida.inputs['Surface'].links[0].from_socket
        dist = nt.nodes.new('ShaderNodeCameraData')
        luz = nt.nodes.new('ShaderNodeLightPath')

        rampa = nt.nodes.new('ShaderNodeMapRange')       # cerca de la cámara no hay bruma; crece hasta el horizonte
        rampa.clamp = True
        for entrada, valor in (('From Min', 45.0), ('From Max', 45.0 + 1.25 / (dens * 2.2)), ('To Min', 0.0), ('To Max', .85)):
            rampa.inputs[entrada].default_value = valor
        nt.links.new(dist.outputs['View Distance'], rampa.inputs['Value'])
        factor = _solo_en_camara(nt, rampa.outputs['Result'], luz.outputs['Is Camera Ray'])
        _fundir_con_horizonte(nt, factor, origen, salida.inputs['Surface'], rgb)


def _solo_en_camara(nt, cantidad, es_de_camara):
    """La bruma no debe teñir sombras ni reflejos: se anula fuera de los rayos de cámara."""
    producto = nt.nodes.new('ShaderNodeMath')
    producto.operation = 'MULTIPLY'
    for hueco, origen in zip(producto.inputs, (cantidad, es_de_camara)):
        nt.links.new(origen, hueco)
    return producto.outputs['Value']


def _fundir_con_horizonte(nt, factor, material, destino, rgb):
    horizonte = nt.nodes.new('ShaderNodeEmission')
    horizonte.inputs['Color'].default_value = (*rgb, 1)
    velo = nt.nodes.new('ShaderNodeMixShader')
    entradas = (factor, material, horizonte.outputs['Emission'])
    for hueco, origen in zip(velo.inputs, entradas):
        nt.links.new(origen, hueco)
    nt.links.new(velo.outputs['Shader'], destino)


def _gpu():
    prefs = bpy.context.preferences.addons['cycles'].preferences
    for tipo in ('OPTIX', 'METAL', 'CUDA'):
        try:
            prefs.compute_device_type = tipo
        except TypeError:
            continue
        prefs.get_devices()
        usados = [d for d in prefs.devices if d.type == tipo]
        if usados:
            for d in prefs.devices:
                d.use = d.type == tipo
            bpy.context.scene.cycles.device = 'GPU'
            print(f'MUNDO_GPU {tipo} {usados[0].name}')
            return tipo
    print('MUNDO_GPU CPU')
    return 'CPU'


def _contraste_medio(vista):
    """El nombre del aspecto cambia según la versión de Blender; si ninguno existe, se queda el neutro."""
    disponibles = ('AgX - Medium High Contrast', 'Medium High Contrast')
    for nombre in disponibles:
        try:
            vista.look = nombre
            return
        except TypeError:
            pass


def ajustes_mundo(samples=48, res=RES):
    s = bpy.context.scene
    estado = _S['estado']
    _bruma(estado)
    s.render.engine = 'CYCLES'
    _gpu()
    c = s.cycles
    c.samples, c.use_adaptive_sampling, c.adaptive_threshold = samples, True, .025
    c.use_denoising, c.denoiser = True, 'OPENIMAGEDENOISE'
    for attr, val in (('denoising_use_gpu', True), ('max_bounces', 5), ('diffuse_bounces', 2), ('glossy_bounces', 3),
                      ('transparent_max_bounces', 24), ('sample_clamp_indirect', 6.0)):
        if hasattr(c, attr):
            setattr(c, attr, val)
    salida = {'resolution_x': res[0], 'resolution_y': res[1], 'resolution_percentage': 100, 'fps': _S['fps'],
              'use_persistent_data': True, 'use_motion_blur': True, 'motion_blur_shutter': .4, 'film_transparent': False}
    for ajuste, valor in salida.items():
        setattr(s.render, ajuste, valor)
    imagen = s.render.image_settings
    imagen.file_format = 'PNG'
    imagen.color_mode = 'RGB'
    v = s.view_settings
    v.view_transform = 'AgX'
    _contraste_medio(v)
    v.exposure = EXPOSICION[estado]
    return s


def medir_cuadro():
    """Alto del héroe (cabeza-pies / alto del cuadro) y si su centro cae dentro."""
    p, cam = _S['heroe'], bpy.context.scene.camera
    if not p or not cam:
        return {}
    bpy.context.view_layer.update()
    raiz = p['raiz'].matrix_world
    ys, xs = [], []
    for z in (-2.0, 3.3):
        v = world_to_camera_view(bpy.context.scene, cam, raiz @ Vector((0, 0, z)))
        ys.append(v.y)
        xs.append(v.x)
    return {'heroe_alto': round(abs(ys[1] - ys[0]), 3), 'heroe_en_cuadro': bool(0 < sum(xs) / 2 < 1 and 0 < sum(ys) / 2 < 1)}


def revisar_personajes(tolerancia=.02):
    errores = []
    for p in _cast:
        for nombre, piv in p['miembros'].items():
            if abs(piv.location.z - (1.8 if 'brazo' in nombre else 0)) > tolerancia:
                errores.append(f"{p['nombre']}: pivote desplazado {nombre}")
    return errores
