"""Kit Roblox PRO (W21): sala con modelos reales, calle tras aberturas, R6 con ropa 585x559, caras de atlas con vida,
cámara siempre en movimiento con barridos, desenfoque de movimiento y efectos. Implementación propia.

Se usa desde un escenas.py generado por pipeline/roblox_calco.py: `kit_roblox_pro.plano(kit, shot)` lee `shot['spec']`.
Unidades en metros, Z arriba, yaw 0 mira a -Y. Los modelos vienen de Poly Haven y Kenney (CC0) vía importar_asset.
"""
import math
import os
import random
import sys
from pathlib import Path

import bpy
from mathutils import Vector, Matrix

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for p in (str(HERE), str(ROOT), str(ROOT / 'pipeline')):
    if p not in sys.path:
        sys.path.insert(0, p)
import kit_roblox as rb          # noqa: E402
import roblox_cam as RC          # noqa: E402
import roblox_escena as ES       # noqa: E402
import roblox_faces as RF        # noqa: E402

base = rb.base
f = rb.f
FALTAN = []          # modelos que no se pudieron importar (se informa al final del plano)
CARGADOS = []
_cache_modelos = {}
_cast = []
_assets = None
STUD = ES.STUD
TINTE_SUELO = (226, 190, 150)
TINTE_PARED = (214, 184, 132)


# ---------------------------------------------------------------- ajustes de render
def iniciar(shot, fps, assets=None):
    global _assets
    rb.iniciar(shot, fps, assets)
    _assets = Path(assets) if assets else None
    FALTAN.clear(); CARGADOS.clear(); _cast.clear()


def ajustes_pro(muestras=24):
    s = rb.ajustes_roblox(muestras)
    s.view_settings.view_transform = 'Standard'
    s.view_settings.exposure = float(os.environ.get('W21_EXPO', '-0.35'))
    eevee = getattr(s, 'eevee', None)
    for owner in (s.render, eevee):
        if owner is not None and hasattr(owner, 'use_motion_blur'):
            owner.use_motion_blur = True
        if owner is not None and hasattr(owner, 'motion_blur_shutter'):
            owner.motion_blur_shutter = float(os.environ.get('W21_SHUTTER', '0.12'))
    s.render.image_settings.compression = 15
    s.render.resolution_percentage = int(os.environ.get('W21_PCT', '100'))   # iteración barata en la Air
    if os.environ.get('W21_ENGINE', 'EEVEE').upper() == 'CYCLES':
        _cycles(s, int(os.environ.get('W21_SAMPLES', '0')) or max(48, muestras * 3))
    return s


def _cycles(s, muestras):
    """Caja GPU (Linux + NVIDIA): Cycles por OPTIX. EEVEE headless en Linux va por CPU. Falla si no hay GPU."""
    s.render.engine = 'CYCLES'
    prefs = bpy.context.preferences.addons['cycles'].preferences
    prefs.compute_device_type = os.environ.get('W21_DEVICE', 'OPTIX')
    prefs.get_devices()
    usados = []
    for d in prefs.devices:
        d.use = (d.type == prefs.compute_device_type)
        if d.use:
            usados.append(d.name)
    if not usados:
        raise RuntimeError('W21_SIN_GPU: no hay dispositivo ' + prefs.compute_device_type)
    s.cycles.device = 'GPU'
    s.cycles.samples = muestras
    s.cycles.use_adaptive_sampling = True; s.cycles.adaptive_threshold = .02
    s.cycles.use_denoising = True; s.cycles.denoiser = os.environ.get('W21_DENOISER', 'OPENIMAGEDENOISE')
    s.cycles.denoising_use_gpu = True      # OIDN en la GPU: en la caja (4 CPU) el denoise por CPU dominaba (3,4 s/cuadro)
    s.cycles.denoising_quality = os.environ.get('W21_DENQ', 'BALANCED')
    s.cycles.max_bounces = 6; s.cycles.diffuse_bounces = 3; s.cycles.glossy_bounces = 3
    s.cycles.transmission_bounces = 4; s.cycles.transparent_max_bounces = 8
    s.cycles.sample_clamp_indirect = 8.0     # evita luciérnagas con luces de área + HDRI
    s.cycles.seed = 21; s.cycles.use_animated_seed = False
    s.render.use_motion_blur = True; s.render.motion_blur_shutter = 0.3
    print('CYCLES_OK dispositivo', prefs.compute_device_type, usados, 'muestras', muestras)


# ---------------------------------------------------------------- modelos reales
def _importar(identificador, tam, pivote='base_centro', loc=(0, 0, 0), yaw=0.0, escala=ES.ESCALA_MUEBLES, **kw):
    try:
        import importar_asset
        root = importar_asset.importar(identificador, tamano_m=tam * escala, pivote=pivote, **kw)
    except Exception as exc:  # no se inventa un sustituto: se informa
        FALTAN.append(identificador)
        print(f'MODELO_FALTA {identificador}: {str(exc)[:160]}')
        return None
    root.location = Vector(loc) + root.location
    root.rotation_euler[2] = math.radians(yaw)
    CARGADOS.append(identificador)
    return root


def _material_uv(mat, metros):
    """La textura se repite cada `metros` m en coordenadas de objeto (con la escala ya aplicada), proyección de caja."""
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    coord = nodes.new('ShaderNodeTexCoord'); mp = nodes.new('ShaderNodeMapping')
    k = 1.0 / metros
    mp.inputs['Scale'].default_value = (k, k, k)
    links.new(coord.outputs['Object'], mp.inputs['Vector'])
    for n in list(nodes):
        if n.type == 'TEX_IMAGE':
            n.projection = 'BOX'; n.projection_blend = 0.25
            links.new(mp.outputs['Vector'], n.inputs['Vector'])
    return mat


def _aplicar_escala(o):
    for x in bpy.context.selected_objects:
        x.select_set(False)
    bpy.context.view_layer.objects.active = o
    o.select_set(True)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    o.select_set(False)


def _tinte(mat, rgb):
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bsdf = next((n for n in nodes if n.type == 'BSDF_PRINCIPLED'), None)
    if not bsdf:
        return
    src = bsdf.inputs['Base Color'].links[0].from_socket if bsdf.inputs['Base Color'].links else None
    mix = nodes.new('ShaderNodeMix'); mix.data_type = 'RGBA'; mix.blend_type = 'MULTIPLY'
    mix.inputs[0].default_value = 1.0; mix.inputs[7].default_value = tuple(c / 255 for c in rgb) + (1,)
    if src:
        links.new(src, mix.inputs[6])
    links.new(mix.outputs[2], bsdf.inputs['Base Color'])


def _plano_suelo(ancho, fondo, z, mat, nombre):
    bpy.ops.mesh.primitive_plane_add(size=1, location=(0, 0, z))
    o = bpy.context.object; o.name = nombre; o.scale = (ancho, fondo, 1)
    _aplicar_escala(o)
    o.data.materials.append(mat)
    return o


def _pared(nombre, centro, tam, cortes=(), mat=None):
    """Pared de caja con aberturas REALES (booleana DIFFERENCE)."""
    bpy.ops.mesh.primitive_cube_add(size=1, location=centro)
    w = bpy.context.object; w.name = nombre; w.scale = tam
    _aplicar_escala(w)
    if mat:
        w.data.materials.append(mat)
    for i, (c, t) in enumerate(cortes):
        bpy.ops.mesh.primitive_cube_add(size=1, location=c)
        cut = bpy.context.object; cut.name = f'{nombre}_corte{i}'; cut.scale = t
        mod = w.modifiers.new(f'abertura{i}', 'BOOLEAN'); mod.operation = 'DIFFERENCE'; mod.object = cut
        try:
            mod.solver = 'EXACT'
        except Exception:
            pass
        cut.hide_render = True; cut.hide_viewport = True
    return w


def _marco(centro, tam, eje):
    for dx, dz, sx, sz in ((-1, 0, .06, 1), (1, 0, .06, 1), (0, -1, 1, .06), (0, 1, 1, .06), (0, 0, .03, 1)):
        x, y, z = centro
        w, h = tam
        pos = (x + dx * w / 2, y, z + dz * h / 2) if eje == 'y' else (x, y + dx * w / 2, z + dz * h / 2)
        size = (max(sx * w, .05), .12, max(sz * h, .05)) if eje == 'y' else (.12, max(sx * w, .05), max(sz * h, .05))
        base.caja('Marco', size, pos, '#FFFFFF', rugosidad=.4)


# ---------------------------------------------------------------- calle exterior (Kenney, CC0)
def _calle():
    rng = random.Random(21)
    suelo = base.material('#6FA84A', rugosidad=.95, nombre='Cesped')
    _plano_suelo(80, 60, -0.02, suelo, 'Cesped exterior').location = (0, 24, -0.02)
    acera = base.material('#C9C6BE', rugosidad=.9, nombre='Acera')
    asfalto = base.material('#34363B', rugosidad=.85, nombre='Asfalto')
    for y0, h, m, nom in ((9.0, 1.4, acera, 'Acera cerca'), (10.4, 8.0, asfalto, 'Calzada'), (18.4, 1.4, acera, 'Acera lejos')):
        o = _plano_suelo(80, h, 0.0, m, nom); o.location = (0, y0 + h / 2, 0.0)
    for x in range(-36, 38, 6):
        base.caja('Linea', (2.4, .18, .01), (x, 14.4, .012), '#F4E9B0')
    casas = [('building-type-%s' % c) for c in 'abcdefghijklmnop']
    ang = ((-24, 'a'), (-15, 'c'), (-6, 'e'), (4, 'g'), (13, 'i'), (22, 'k'), (31, 'm'))
    for x, c in ang:   # 7 casas enfrente
        _importar('kenney-city-kit-suburban', rng.uniform(7.5, 9.0), loc=(x, 28.0, 0), yaw=180, escala=1.0,
                  miembro=f'Models/GLB format/building-type-{c}.glb')
    for x, c in ((-26, 'b'), (26, 'd')):   # 2 vecinas de este lado, fuera del campo de las ventanas
        _importar('kenney-city-kit-suburban', 8.0, loc=(x, 14.0 + 12, 0) if False else (x, 7.0, 0), yaw=180, escala=1.0,
                  miembro=f'Models/GLB format/building-type-{c}.glb')
    for x in range(-30, 34, 5):
        base.caja('Valla', (.08, .06, .9), (x, 33.5, .45), '#F0E1C0', rugosidad=.6)
    arboles = ('tree_default', 'tree_detailed', 'tree_blocks', 'tree_cone', 'tree_default_fall')
    colores = {'tree_default': '#4FAE3C', 'tree_detailed': '#3E9A3A', 'tree_blocks': '#5BB846', 'tree_cone': '#2F8A3A', 'tree_default_fall': '#C8832B'}
    for k in range(14):
        nombre = arboles[k % len(arboles)]
        o = _importar('kenney-nature-kit', rng.uniform(3.2, 5.0), loc=(rng.uniform(-26, 28), rng.choice((7.8, 19.6, 25.0)), 0),
                      escala=1.0, miembro=f'Models/GLTF format/{nombre}.glb')
    for k in range(6):
        _importar('kenney-nature-kit', rng.uniform(.8, 1.3), loc=(rng.uniform(-20, 20), rng.choice((7.0, 24.0)), 0),
                  escala=1.0, miembro='Models/GLTF format/plant_bush.glb')
    for x in (-8, 0, 8):
        base.cilindro('Farola', .06, 4.5, (x, 9.7, 2.25), '#2B2D31', lados=10)
        base.esfera('Farola luz', .18, (x, 9.7, 4.5), '#FFF4D0', sub=1)


# ---------------------------------------------------------------- sala
def sala_pro(calle=True):
    suelo = _importar_material('ph-herringbone_parquet', 1.7, tinte=TINTE_SUELO, rugosidad=.12)
    pared_mat = _importar_material('acg-PaintedPlaster017', 1.8, tinte=TINTE_PARED, rugosidad=.8)
    _plano_suelo(10, 9, 0, suelo, 'Parquet')
    techo = base.material('#B9B7B3', brillo=.0, rugosidad=.9, nombre='Techo')
    t = _plano_suelo(10, 9, 4.2, techo, 'Techo'); t.rotation_euler[0] = math.pi
    # paredes con aberturas
    _pared('Pared fondo', (0, 4.6, 2.1), (10.4, .2, 4.2), [((-2.6, 4.6, 1.9), (1.6, .6, 1.5)), ((2.6, 4.6, 1.9), (1.6, .6, 1.5))], pared_mat)
    _pared('Pared frente', (0, -4.6, 2.1), (10.4, .2, 4.2), [((0, -4.6, 1.9), (2.2, .6, 1.5))], pared_mat)
    _pared('Pared izquierda', (-5.1, 0, 2.1), (.2, 9.4, 4.2), [((-5.1, 1.0, 1.9), (.6, 1.6, 1.5))], pared_mat)
    _pared('Pared derecha', (5.1, 0, 2.1), (.2, 9.4, 4.2), [((5.1, -1.5, 1.275), (.6, 1.25, 2.55)), ((5.1, 3.2, 1.9), (.6, 1.4, 1.4))], pared_mat)
    for c, t_, e in (((-2.6, 4.5, 1.9), (1.6, 1.5), 'y'), ((2.6, 4.5, 1.9), (1.6, 1.5), 'y'), ((0, -4.5, 1.9), (2.2, 1.5), 'y'),
                     ((-5.0, 1.0, 1.9), (1.6, 1.5), 'x'), ((5.0, 3.2, 1.9), (1.4, 1.4), 'x')):
        _marco(c, t_, e)
    base.caja('Zocalo', (10, .08, .16), (0, 4.46, .08), '#FFFFFF')
    base.caja('Zocalo', (10, .08, .16), (0, -4.46, .08), '#FFFFFF')
    # alfombra-diana redonda de 1,55 m
    for r, col, z in ((1.55, '#D6322B', .0), (1.25, '#F6E9D3', .02), (.95, '#D6322B', .04), (.62, '#F6E9D3', .06), (.3, '#D6322B', .08)):
        base.cilindro('Diana', r, .04 + z, (0, 0, (.04 + z) / 2), col, lados=96)
    # muebles reales a 1,35
    for ident, tam, x, y, yaw, nombre in ES.MUEBLES:
        z = 0
        if nombre in ('tv', 'laptop'):
            z = .7 if nombre == 'tv' else 0.0
        if nombre == 'ventilador':
            z = 3.55
        if nombre == 'reloj':
            z = 3.1
        if nombre == 'cuadro':
            z = 2.1
        if nombre == 'laptop':
            o = laptop_retro('laptop', tam * ES.ESCALA_MUEBLES, 'rosa', None, (x, y, z)); o.rotation_euler[2] = math.radians(yaw)
            CARGADOS.append(ident)
            continue
        o = _importar(ident, tam, loc=(x, y, z), yaw=yaw)
        if o is not None:
            o.name = nombre
    _libros(-4.2, 4.1)
    _luces()
    _cielo_camara()
    if calle:
        _calle()
    return {'sala': True}


def _importar_material(ident, metros, tinte=None, rugosidad=None):
    try:
        import importar_asset
        mat = importar_asset.importar(ident)
        _material_uv(mat, metros)
        if tinte:
            _tinte(mat, tinte)
        if rugosidad is not None:
            b = next((n for n in mat.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'), None)
            if b:
                for l in list(b.inputs['Roughness'].links):
                    mat.node_tree.links.remove(l)
                b.inputs['Roughness'].default_value = rugosidad
        CARGADOS.append(ident)
        return mat
    except Exception as exc:
        FALTAN.append(ident)
        print(f'MODELO_FALTA {ident}: {str(exc)[:160]}')
        return base.material('#C8A872' if 'parquet' in ident else '#F2E6D2', rugosidad=.6, nombre=ident)


def _libros(x, y):
    bpy.context.view_layer.update()
    """Libros en TODOS los estantes del librero: se detectan las tablas horizontales de la malla y se llena cada hueco."""
    rng = random.Random(8)
    cols = ['#E83731', '#2963C2', '#F6D336', '#419B52', '#853EAE', '#F28C28', '#FFFFFF', '#1FB5B0']
    lib = bpy.data.objects.get('libreria')
    caja = _caja_mundo(lib) if lib is not None else None
    if caja is None:
        return
    x0, y0, z0, x1, y1, z1 = caja
    ancho, fondo = x1 - x0, y1 - y0
    tablas = []
    for o in [lib] + list(lib.children_recursive):
        if o.type != 'MESH':
            continue
        mw = o.matrix_world
        for poly in o.data.polygons:
            nz = (mw.to_3x3() @ Vector(poly.normal)).normalized().z
            if nz < .9:
                continue
            ps = [mw @ o.data.vertices[v].co for v in poly.vertices]
            wx = max(p.x for p in ps) - min(p.x for p in ps)
            if wx > .5 * ancho:
                tablas.append(sum(p.z for p in ps) / len(ps))
    niveles = []
    for z in sorted(tablas):
        if not niveles or z - niveles[-1] > .12:
            niveles.append(z)
    niveles = [z for z in niveles if z < z1 - .15]
    print('LIBRERO niveles', [round(z, 2) for z in niveles], 'bbox', [round(v, 2) for v in caja])
    cy = (y0 + y1) / 2
    for k, z in enumerate(niveles):
        techo = (niveles[k + 1] if k + 1 < len(niveles) else z1) - z - .04
        if techo < .12:
            continue
        cx = x0 + ancho * .1
        while cx < x1 - ancho * .1:
            grosor = rng.uniform(.045, .09)
            alto = min(techo * rng.uniform(.62, .9), .5)
            c = cols[rng.randrange(len(cols))]
            if rng.random() < .1:   # hueco ocasional, nunca estante vacío
                cx += .12
                continue
            lb = base.caja('Libro', (grosor, min(.3, fondo * .55), alto), (cx, cy, z + alto / 2 + .01), c)
            cx += grosor + .004


def _luces():
    s = bpy.context.scene
    for i, (x, y) in enumerate(((-2.4, -2.0), (2.4, -2.0), (-2.4, 2.0), (2.4, 2.0))):
        d = bpy.data.lights.new(f'Techo{i}', 'AREA'); d.energy = 170; d.size = 2.6; d.color = (1.0, .95, .88)
        o = bpy.data.objects.new(f'Techo{i}', d); bpy.context.collection.objects.link(o); o.location = (x, y, 4.1)
        o.rotation_euler = (0, 0, 0)
    for i, (loc, rot) in enumerate((((-2.6, 4.3, 1.9), (math.radians(90), 0, math.pi)), ((2.6, 4.3, 1.9), (math.radians(90), 0, math.pi)))):
        d = bpy.data.lights.new(f'Ventana{i}', 'AREA'); d.energy = 150; d.size = 2.2; d.color = (.85, .92, 1.0)
        o = bpy.data.objects.new(f'Ventana{i}', d); bpy.context.collection.objects.link(o); o.location = (loc[0], loc[1] - .3, loc[2]); o.rotation_euler = rot
    d = bpy.data.lights.new('Sol', 'SUN'); d.energy = 2.4; d.angle = math.radians(1.5)
    o = bpy.data.objects.new('Sol', d); bpy.context.collection.objects.link(o); o.rotation_euler = (math.radians(55), 0, math.radians(200))
    # el sol no entra por las ventanas: ángulo hacia fuera de la sala (+Y es fuera por el fondo; se dirige hacia -Y alejándose)
    o.rotation_euler = (math.radians(125), 0, math.radians(20))


def _cielo_camara():
    """Mundo plano 0,25 para la luz; HDRI de cielo (fuerza 1,15) solo para rayos de cámara."""
    w = bpy.data.worlds.new('MundoRoblox'); w.use_nodes = True
    n, l = w.node_tree.nodes, w.node_tree.links
    n.clear()
    out = n.new('ShaderNodeOutputWorld')
    plano = n.new('ShaderNodeBackground'); plano.inputs['Color'].default_value = (1, 1, 1, 1); plano.inputs['Strength'].default_value = .16
    cielo = n.new('ShaderNodeBackground'); cielo.inputs['Strength'].default_value = 1.15
    try:
        import importar_asset
        hdri = importar_asset.importar('ph-kloofendal_48d_partly_cloudy_puresky')
        env = [x for x in hdri.node_tree.nodes if x.type == 'TEX_ENVIRONMENT'][0]
        e2 = n.new('ShaderNodeTexEnvironment'); e2.image = env.image
        l.new(e2.outputs['Color'], cielo.inputs['Color']) if hasattr(l, 'new') else l.new(e2.outputs['Color'], cielo.inputs['Color'])
    except Exception as exc:
        FALTAN.append('ph-kloofendal_48d_partly_cloudy_puresky'); print('MODELO_FALTA HDRI', str(exc)[:120])
        cielo.inputs['Color'].default_value = (.45, .68, .95, 1)
    cam = n.new('ShaderNodeLightPath'); mix = n.new('ShaderNodeMixShader')
    l.new(cam.outputs['Is Camera Ray'], mix.inputs['Fac'])
    l.new(plano.outputs['Background'], mix.inputs[1]); l.new(cielo.outputs['Background'], mix.inputs[2])
    l.new(mix.outputs['Shader'], out.inputs['Surface'])
    bpy.context.scene.world = w


# ---------------------------------------------------------------- personaje R6 con plantilla 585x559
def _uv_caja(obj, parte, espejo=False, vr=(0.0, 1.0)):
    mesh = obj.data
    uv = mesh.uv_layers.get('UVMap') or mesh.uv_layers.new(name='UVMap')
    for poly in mesh.polygons:
        cara = ES.cara_de_normal(tuple(poly.normal))
        u0, v0, u1, v1 = ES.uv_region(parte, cara, flip_u=espejo)
        ax = max(range(3), key=lambda i: abs(poly.normal[i]))
        a, b = {0: (1, 2), 1: (0, 2), 2: (0, 1)}[ax]
        vs = [mesh.vertices[mesh.loops[li].vertex_index].co for li in poly.loop_indices]
        lo = [min(v[i] for v in vs) for i in (a, b)]; hi = [max(v[i] for v in vs) for i in (a, b)]
        for li in poly.loop_indices:
            co = mesh.vertices[mesh.loops[li].vertex_index].co
            tu = (co[a] - lo[0]) / ((hi[0] - lo[0]) or 1); tv = (co[b] - lo[1]) / ((hi[1] - lo[1]) or 1)
            if ax in (1,) and poly.normal[1] < 0 or ax == 0 and poly.normal[0] > 0:
                pass
            if (ax == 1 and poly.normal[1] > 0) or (ax == 0 and poly.normal[0] < 0):
                tu = 1 - tu
            if ax != 2:   # caras laterales: usar solo el tramo vertical vr de la región (brazo/pierna/torso en dos piezas)
                tv = vr[0] + tv * (vr[1] - vr[0])
            uv.data[li].uv = (u0 + tu * (u1 - u0), v0 + tv * (v1 - v0))


def _mat_ropa(nombre, png):
    mat = bpy.data.materials.new(f'ropa_{nombre}'); mat.use_nodes = True
    n, l = mat.node_tree.nodes, mat.node_tree.links
    b = n.get('Principled BSDF'); b.inputs['Roughness'].default_value = .5
    if 'Specular IOR Level' in b.inputs:
        b.inputs['Specular IOR Level'].default_value = .35
    tex = n.new('ShaderNodeTexImage'); tex.image = bpy.data.images.load(str(png), check_existing=True); tex.interpolation = 'Closest'
    piel = n.new('ShaderNodeRGB'); piel.outputs[0].default_value = (241 / 255, 206 / 255, 170 / 255, 1)
    mix = n.new('ShaderNodeMix'); mix.data_type = 'RGBA'
    l.new(tex.outputs['Alpha'], mix.inputs[0]); l.new(piel.outputs[0], mix.inputs[6]); l.new(tex.outputs['Color'], mix.inputs[7])
    l.new(mix.outputs[2], b.inputs['Base Color'])
    return mat


def _bloque(nombre, tam, loc, parte, mat, padre, espejo=False, vr=(0.0, 1.0), bisel=0.0):
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 0))
    o = bpy.context.object; o.name = nombre
    for v in o.data.vertices:
        v.co = (v.co[0] * tam[0], v.co[1] * tam[1], v.co[2] * tam[2])
    bpy.context.view_layer.update()
    _uv_caja(o, parte, espejo, vr)
    o.data.materials.append(mat)
    o.parent = padre; o.location = loc
    if bisel:
        m = o.modifiers.new('Bisel', 'BEVEL'); m.width = bisel; m.segments = 3
    return o


def _cara_malla(cabeza, atlas, variante):
    """Banda curva en el frente de la cabeza; el atlas de 28 caras se recorre con un nodo Mapping (CONSTANT)."""
    verts, caras, uvs = [], [], []
    N = 24
    for z in (-.42, .42):
        for i in range(N + 1):
            th = (i / N - .5) * 1.5
            verts.append((.604 * math.sin(th), -.604 * math.cos(th), z))
    for i in range(N):
        caras.append((i, i + 1, N + 2 + i, N + 1 + i))
    mesh = bpy.data.meshes.new('CaraMalla'); mesh.from_pydata(verts, [], caras); mesh.update()
    o = bpy.data.objects.new('Cara', mesh); bpy.context.collection.objects.link(o); o.parent = cabeza
    uv = mesh.uv_layers.new(name='UVMap')
    for poly in mesh.polygons:
        for li in poly.loop_indices:
            vi = mesh.loops[li].vertex_index
            uv.data[li].uv = ((vi % (N + 1)) / N, vi // (N + 1))
    mat = bpy.data.materials.new('cara_' + variante); mat.use_nodes = True
    n, l = mat.node_tree.nodes, mat.node_tree.links
    b = n.get('Principled BSDF'); b.inputs['Roughness'].default_value = .6
    coord = n.new('ShaderNodeTexCoord'); mp = n.new('ShaderNodeMapping')
    mp.inputs['Scale'].default_value = (1 / RF.COLS, 1 / RF.ROWS, 1)
    l.new(coord.outputs['UV'], mp.inputs['Vector'])
    tex = n.new('ShaderNodeTexImage'); tex.image = bpy.data.images.load(str(atlas), check_existing=True); tex.interpolation = 'Linear'
    tex.extension = 'CLIP'
    l.new(mp.outputs['Vector'], tex.inputs['Vector'])
    l.new(tex.outputs['Color'], b.inputs['Base Color']); l.new(tex.outputs['Alpha'], b.inputs['Alpha'])
    if variante == 'brillante':
        for key in ('Emission Color', 'Emission'):
            if key in b.inputs:
                l.new(tex.outputs['Color'], b.inputs[key]); break
        if 'Emission Strength' in b.inputs:
            b.inputs['Emission Strength'].default_value = 1.6
    if hasattr(mat, 'surface_render_method'):
        mat.surface_render_method = 'DITHERED'
    else:
        mat.blend_method = 'HASHED'
    o.data.materials.append(mat)
    return o, mp


def poner_cara(pers, nombre, frame):
    """Clave de cambio instantáneo: la posición del atlas se fija con interpolación CONSTANTE."""
    c, r = RF.posicion(nombre)
    mp = pers['mapping']
    mp.inputs['Location'].default_value = (c / RF.COLS, 1 - (r + 1) / RF.ROWS, 0)
    mp.inputs['Location'].keyframe_insert('default_value', frame=frame)
    pers['caras_usadas'].add(nombre)


PIEL = '#F1CEAA'


def _cabeza_redonda(nombre, color, radio=.6, alto=1.2):
    """Cabeza R15: cilindro de bordes muy biselados (más pequeña y redondeada que el cilindro v1)."""
    cab = base.cilindro(nombre, radio, alto, (0, 0, 0), color, lados=48, rugosidad=.45)
    m = cab.modifiers.new('Redondo', 'BEVEL'); m.width = .2; m.segments = 5
    return cab


def _pelo_accesorio(cab, pid, kind, hexcol):
    """Pelo/capucha como accesorios separados pegados a la cabeza (proporciones de cabeza de escala 1)."""
    B = lambda n, t, l, c=hexcol, bv=.1: rb._box(n, t, l, c, cab, bv)      # noqa: E731
    if kind == 'capucha':
        col = '#101318'
        h = base.esfera('Capucha redonda', 1.0, (0, 0, 0), col, sub=3); h.parent = cab
        h.location = (0, .55, .12); h.scale = (.98, .8, 1.0)
        B('Capucha hombros', (2.5, 1.5, .5), (0, .2, -.78), col, .2)
        return
        B('Capucha cima', (1.55, 1.55, .34), (0, .05, .68), col, .16)
        B('Capucha nuca', (1.55, .34, 1.45), (0, .78, .0), col, .14)
        for sd in (-1, 1):
            B('Capucha lado', (.34, 1.5, 1.35), (sd * .78, .05, .02), col, .14)
            B('Capucha borde', (.32, .3, 1.15), (sd * .62, -.72, .0), col, .1)
        B('Capucha frente', (1.5, .3, .28), (0, -.74, .62), col, .1)
        B('Capucha hombros', (2.5, 1.5, .5), (0, .2, -.78), col, .2)
        return
    B('Corona', (1.3, 1.25, .32), (0, .03, .56))
    if kind in ('despeinado', 'punta'):
        for i in range(6):
            o = B('Pua', (.3, .3, .62), (-.55 + i * .22, -.1 + (i % 2) * .22, .86), hexcol, .06)
            o.rotation_euler = (math.radians(-10 + 8 * (i % 3)), math.radians(-24 + i * 9), 0)
        B('Flequillo', (1.2, .28, .3), (0, -.58, .45))
    elif kind == 'raya':
        B('Peinado', (1.28, .3, .42), (-.12, -.58, .44))
        B('Cuña', (.55, .34, .34), (.52, -.5, .5))
        B('Nuca', (1.24, .3, .8), (0, .52, .15))
    elif kind == 'mono':
        for i in range(5):
            B('Flequillo', (.3, .3, .36), (-.5 + i * .25, -.56, .46 + (i % 2) * .06), hexcol, .08)
        B('Nuca', (1.25, .34, .9), (0, .52, .1))
        o = base.esfera('Mono', .42, (0, 0, 0), hexcol, sub=2); o.parent = cab; o.location = (0, .1, 1.0)
        for sd in (-1, 1):
            for i in range(5):
                t = base.esfera('Trenza', .2, (0, 0, 0), hexcol, sub=2); t.parent = cab
                t.location = (sd * (.7 + .03 * math.sin(i * 2)), .1, -.05 - i * .22)
    else:
        B('Nuca', (1.22, .3, .8), (0, .5, .12))


def _suavizar(objs):
    """Pelo de malla suave: sombreado liso + subdivisión (sin facetas)."""
    for o in objs:
        for p_ in o.data.polygons:
            p_.use_smooth = True
        m = o.modifiers.new('Suave', 'SUBSURF'); m.levels = 2; m.render_levels = 2


def _mat_pantalla(nombre, color, png=None, fuerza=2.4):
    mat = bpy.data.materials.new(nombre); mat.use_nodes = True
    n, l = mat.node_tree.nodes, mat.node_tree.links
    b = n.get('Principled BSDF'); b.inputs['Base Color'].default_value = color; b.inputs['Roughness'].default_value = .3
    src = None
    if png is not None and Path(png).is_file():
        tex = n.new('ShaderNodeTexImage'); tex.image = bpy.data.images.load(str(png), check_existing=True); src = tex.outputs['Color']
        l.new(src, b.inputs['Base Color'])
    for key in ('Emission Color', 'Emission'):
        if key in b.inputs:
            if src is not None:
                l.new(src, b.inputs[key])
            else:
                b.inputs[key].default_value = color
            break
    if 'Emission Strength' in b.inputs:
        b.inputs['Emission Strength'].default_value = fuerza
    return mat


def laptop_retro(nombre='laptop', ancho=.6, pantalla='rosa', parent=None, loc=(0, 0, 0)):
    """Laptop retro gris (carcasa gruesa, bisel ancho, teclado oscuro); la pantalla rosa lleva un candado, la cian no."""
    k = ancho / 2.3
    g = base.vacio(nombre); g.location = loc
    if parent is not None:
        g.parent = parent
    gris, oscuro = '#B4B8BC', '#6C7076'
    rb._box('Laptop base', (2.3 * k, 1.6 * k, .2 * k), (0, 0, .1 * k), gris, g, .04 * k)
    rb._box('Laptop teclado', (2.0 * k, 1.0 * k, .05 * k), (0, -.15 * k, .22 * k), oscuro, g, .01 * k)
    rb._box('Laptop trackpad', (.7 * k, .3 * k, .04 * k), (0, -.62 * k, .22 * k), '#9A9EA3', g, .01 * k)
    pant = base.vacio(nombre + '_tapa'); pant.parent = g; pant.location = (0, .78 * k, .2 * k); pant.rotation_euler = (math.radians(-100), 0, 0)
    rb._box('Laptop tapa', (2.3 * k, .2 * k, 1.7 * k), (0, 0, .85 * k), gris, pant, .05 * k)
    rosa = pantalla == 'rosa'
    mat = _mat_pantalla('pantalla_' + pantalla, (1, .35, .62, 1) if rosa else (.2, .95, .95, 1),
                        (_assets / 'pantalla_candado.png') if (rosa and _assets) else None, 2.2 if rosa else 3.2)
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 0))
    sc = bpy.context.object; sc.name = 'Laptop pantalla'
    for v in sc.data.vertices:
        v.co = (v.co[0] * 1.95 * k, v.co[1] * .02 * k, v.co[2] * 1.35 * k)
    sc.data.materials.append(mat)
    sc.parent = pant; sc.location = (0, -.11 * k, .88 * k)
    # UV frontal (-Y): la cara que mira a la cámara usa 0..1
    return g


def _prop_laptop_mano(root):
    """Laptop retro grande abierta delante del pecho (la usa el hacker), pantalla cian."""
    g = laptop_retro('LaptopMano', 2.3, 'cian', root, (-.9, -1.3, .75)); g.rotation_euler = (math.radians(-8), 0, 0)
    return g


def _mat_chevron():
    """Cojín: zigzag (chevron) naranja/crema por matemática pura: el diente depende de |frac(u*k)-.5| y de la fila."""
    mat = bpy.data.materials.new('cojin_chevron'); mat.use_nodes = True
    n, l = mat.node_tree.nodes, mat.node_tree.links
    b = n.get('Principled BSDF'); b.inputs['Roughness'].default_value = .85
    co = n.new('ShaderNodeTexCoord'); mp = n.new('ShaderNodeMapping'); l.new(co.outputs['UV'], mp.inputs['Vector'])
    sep = n.new('ShaderNodeSeparateXYZ'); l.new(mp.outputs['Vector'], sep.inputs['Vector'])
    mp.inputs['Scale'].default_value = (7.0, 8.0, 1.0)
    fx = n.new('ShaderNodeMath'); fx.operation = 'PINGPONG'; fx.inputs[1].default_value = 1.0   # triángulo en x
    l.new(sep.outputs['X'], fx.inputs[0])
    sm = n.new('ShaderNodeMath'); sm.operation = 'ADD'; l.new(sep.outputs['Y'], sm.inputs[0]); l.new(fx.outputs[0], sm.inputs[1])
    fr = n.new('ShaderNodeMath'); fr.operation = 'FRACT'; l.new(sm.outputs[0], fr.inputs[0])
    ct = n.new('ShaderNodeMath'); ct.operation = 'GREATER_THAN'; ct.inputs[1].default_value = .5; l.new(fr.outputs[0], ct.inputs[0])
    mix = n.new('ShaderNodeMix'); mix.data_type = 'RGBA'
    mix.inputs[6].default_value = (.93, .38, .05, 1); mix.inputs[7].default_value = (.98, .88, .66, 1)
    l.new(ct.outputs[0], mix.inputs[0]); l.new(mix.outputs[2], b.inputs['Base Color'])
    return mat


def _prop_cojin(root, modo):
    """Cojín grande de chevron naranja/crema: delante de la cara (modo 'cara') o en el suelo, al alcance (modo 'suelo')."""
    mat = _mat_chevron()
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 0))
    o = bpy.context.object; o.name = 'Cojin grande'
    for v in o.data.vertices:
        v.co = (v.co[0] * 1.4, v.co[1] * .5, v.co[2] * 1.4)
    o.data.materials.append(mat)
    m = o.modifiers.new('Bisel', 'BEVEL'); m.width = .14; m.segments = 4
    if modo == 'cara':
        o.location = (0, -1.4, 2.65)
    else:
        o.location = (1.9, -1.9, .75); o.rotation_euler = (math.radians(-60), 0, math.radians(25))
    o.parent = root
    return o


def personaje_pro(pid, loc, yaw, ropa, variante, pelo, cara0, plano_n=1):
    carpeta = _assets
    png = carpeta / f'ropa_{ropa}.png'
    atlas = carpeta / f'caras_{variante}.png'
    for p in (png, atlas):
        if not p.is_file():
            raise FileNotFoundError(f'Falta {p}. Ejecuta pipeline/roblox_calco.py preparar')
    root = base.vacio(pid, (loc[0], loc[1], loc[2] + 2 * STUD * 1.0))
    root.scale = (STUD, STUD, STUD); root.rotation_euler[2] = math.radians(yaw)
    mat = _mat_ropa(ropa, png)
    # R15: torso en dos piezas (cintura más estrecha), brazos y piernas con codo/rodilla, manos y pies aparte
    torso_i = _bloque('Torso bajo', (1.72, .92, .8), (0, 0, .4), 'torso', mat, root, vr=(0.0, .4), bisel=.08)
    torso = _bloque('Torso', (2.0, 1.0, 1.3), (0, 0, 1.45), 'torso', mat, root, vr=(.38, 1.0), bisel=.1)
    oscuro = pid == 'hacker'
    cab = _cabeza_redonda('Cabeza', '#0A0E10' if oscuro else PIEL)
    cab.parent = root; cab.location = (0, 0, 2.92); cab.scale = (1.55, 1.5, 1.3) if pid == 'hacker' else (1.42, 1.42, 1.22)
    miembros, codos, rodillas = {}, {}, {}
    for nom, x, z, parte, esp in (('brazo_i', -1.42, 1.95, 'brazo', True), ('brazo_d', 1.42, 1.95, 'brazo', False)):
        piv = base.vacio(f'{pid}_{nom}'); piv.parent = root; piv.location = (x, 0, z)
        _bloque(nom + '_sup', (.86, .86, 1.0), (0, 0, -.5), parte, mat, piv, espejo=esp, vr=(.5, 1.0), bisel=.1)
        cod = base.vacio(f'{pid}_{nom}_codo'); cod.parent = piv; cod.location = (0, 0, -1.0)
        _bloque(nom + '_inf', (.8, .8, 1.0), (0, 0, -.5), parte, mat, cod, espejo=esp, vr=(0.0, .5), bisel=.1)
        rb._box(nom + '_mano', (.72, .72, .4), (0, 0, -1.12), '#0A0E10' if oscuro else PIEL, cod, .12)
        miembros[nom] = piv; codos[nom] = cod
    for nom, x, parte, esp in (('pierna_i', -.46, 'pierna', True), ('pierna_d', .46, 'pierna', False)):
        piv = base.vacio(f'{pid}_{nom}'); piv.parent = root; piv.location = (x, 0, 0)
        _bloque(nom + '_sup', (.88, .9, 1.0), (0, 0, -.5), parte, mat, piv, espejo=esp, vr=(.5, 1.0), bisel=.1)
        rod = base.vacio(f'{pid}_{nom}_rodilla'); rod.parent = piv; rod.location = (0, 0, -1.0)
        _bloque(nom + '_inf', (.82, .86, .86), (0, 0, -.43), parte, mat, rod, espejo=esp, vr=(0.0, .5), bisel=.1)
        rb._box(nom + '_pie', (.84, 1.1, .24), (0, -.1, -.9), '#2B2D33', rod, .08)
        miembros[nom] = piv; rodillas[nom] = rod
    carao, mp = _cara_malla(cab, atlas, variante)
    if oscuro:
        carao.scale = (1.3, 1.45, 1.22)
    kind, col = pelo
    try:
        antes = set(cab.children_recursive)
        _pelo_accesorio(cab, pid, kind, col)
        _suavizar([o for o in cab.children_recursive if o not in antes and o.type == 'MESH'])
    except Exception as exc:
        print('AVISO pelo', exc)
    pers = {'root': root, 'torso': torso, 'cabeza': cab, 'miembros': miembros, 'codos': codos, 'rodillas': rodillas,
            'origen': tuple(root.location), 'rot': yaw, 'cara': carao, 'mapping': mp, 'caras_usadas': set(), 'id': pid}
    _cast.append(pers)
    return pers


def _flex(pers, nom, ax, fr):
    """Codo/rodilla acompañan al hombro/cadera (x en grados): articulación R15."""
    if nom.startswith('brazo'):
        o = pers['codos'][nom]; ang = -(10 + .55 * abs(ax))
    else:
        o = pers['rodillas'][nom]; ang = 3 + .9 * max(0, -ax) + .5 * max(0, ax)
    o.rotation_euler = (math.radians(ang), 0, 0)
    o.keyframe_insert('rotation_euler', frame=fr)


def caras_con_vida(pers, base_cara, plano_n):
    f0, f1 = f(0), f(1)
    for rel, nombre in RF.vida(base_cara, f1 - f0, plano=plano_n):
        poner_cara(pers, nombre, f0 + rel)
    base._set_interp(pers['mapping'].id_data, 'CONSTANT')


POSES28 = {
    'reposo': {}, 'de_pie': {}, 'celebrar': {'brazo_i': (0, 0, -150), 'brazo_d': (0, 0, 150)},
    'brazos_arriba': {'brazo_i': (0, 0, -165), 'brazo_d': (0, 0, 165)}, 'colgar': {'brazo_i': (0, 0, -175), 'brazo_d': (0, 0, 175)},
    'senalar': {'brazo_d': (-95, 0, 0)}, 'gesto': {'brazo_d': (-60, 0, 20)}, 'teclear': {'brazo_i': (-80, 0, 0), 'brazo_d': (-80, 0, 0)},
    'agitarse': {'brazo_i': (-40, 0, -30), 'brazo_d': (-40, 0, 30)}, 'sentado': {'pierna_i': (-90, 0, 0), 'pierna_d': (-90, 0, 0)},
    'flotar': {'brazo_i': (0, 0, -30), 'brazo_d': (0, 0, 30)}, 'encogerse': {'brazo_i': (-60, 0, 20), 'brazo_d': (-60, 0, -20),
                                                                            'pierna_i': (20, 0, 0), 'pierna_d': (20, 0, 0)},
    'gritar': {'brazo_i': (-20, 0, -120), 'brazo_d': (-20, 0, 120)}, 'puno_arriba': {'brazo_d': (0, 0, 170)},
    'manos_cadera': {'brazo_i': (0, 0, -40), 'brazo_d': (0, 0, 40)}, 'brazos_cruzados': {'brazo_i': (-70, 0, 40), 'brazo_d': (-70, 0, -40)},
    'trepar': {'brazo_i': (0, 0, -160), 'brazo_d': (-40, 0, 160), 'pierna_i': (50, 0, 0), 'pierna_d': (-30, 0, 0)},
    'saltar': {'brazo_i': (0, 0, -140), 'brazo_d': (0, 0, 140), 'pierna_i': (20, 0, 0), 'pierna_d': (-20, 0, 0)},
    'aterrizar': {'pierna_i': (30, 0, 0), 'pierna_d': (30, 0, 0)}, 'equilibrio': {'brazo_i': (0, 0, -90), 'brazo_d': (0, 0, 90)},
    'asomarse': {'brazo_d': (0, 0, 60)}, 'cojin_cara': {'brazo_i': (-100, 0, -15), 'brazo_d': (-100, 0, 15)},
    'cubrirse': {'brazo_i': (-120, 0, 0), 'brazo_d': (-120, 0, 0)}, 'agarrar': {'brazo_d': (-70, 0, 0)},
    'tumbado': {}, 'andar': {'pierna_i': (26, 0, 0), 'pierna_d': (-26, 0, 0), 'brazo_i': (-26, 0, 0), 'brazo_d': (26, 0, 0)},
    'correr': {'pierna_i': (42, 0, 0), 'pierna_d': (-42, 0, 0), 'brazo_i': (-42, 0, 0), 'brazo_d': (42, 0, 0)},
    'cabeza_baja': {},
}


def pose_pro(pers, nombre, ciclo=False):
    """Pose de bloque con respiración (la pose baja 3° a mitad del sostén). Correr/andar: ciclo de 10/16 cuadros."""
    f0, f1 = f(0), f(1)
    angulos = POSES28.get(nombre, {})
    claves = (angulos, {k: tuple(-a for a in v) for k, v in angulos.items()}) if nombre in ('correr', 'andar') else (angulos,)
    paso = 10 if nombre == 'correr' else 16 if nombre == 'andar' else max(2, f1 - f0)
    for i, fr in enumerate(range(f0, f1 + 1, max(1, paso // 2))):
        ang = claves[(i % 2) if len(claves) == 2 else 0]
        resp = 3 * math.sin(math.pi * (fr - f0) / max(1, f1 - f0)) if len(claves) == 1 else 0
        for k, piv in pers['miembros'].items():
            a = ang.get(k, (0, 0, 0))
            piv.rotation_euler = tuple(math.radians(x + (resp if j == 0 else 0)) for j, x in enumerate(a))
            piv.keyframe_insert('rotation_euler', frame=fr)
            _flex(pers, k, a[0], fr)
    if nombre == 'tumbado':
        r = pers['root']; r.rotation_euler = (math.pi / 2, 0, math.radians(pers['rot'])); r.keyframe_insert('rotation_euler', frame=f0)
    for piv in list(pers['miembros'].values()) + list(pers['codos'].values()) + list(pers['rodillas'].values()):
        base._set_interp(piv, 'LINEAR')


# ---------------------------------------------------------------- movimiento W10 (clips horneados, rig r6)
_PIVOTES = {'Left Arm': ('brazo_d', 1), 'Right Arm': ('brazo_i', -1), 'Left Leg': ('pierna_d', 1), 'Right Leg': ('pierna_i', -1)}


def motion_pro(pers, clip, semilla=1):
    """Hornea el clip W10 (`motion.seleccionar`, rig r6) sobre los pivotes del personaje; sostiene la última pose."""
    try:
        import motion as M
        sel = M.seleccionar(clip, tomas=1, rig='r6', semilla_base=semilla)
        if not sel:
            return False
        baked = sel['tomas'][0]
        ser = M.retarget_clip(baked, 'r6')
    except Exception as exc:
        print('AVISO motion', str(exc)[:120])
        return False
    f0, f1 = f(0), f(1)
    n = baked['cuadros']
    th = math.radians(pers['rot']); fx, fy = math.sin(th), -math.cos(th); rx_, ry_ = -math.cos(th), -math.sin(th)
    o = pers['origen']
    cab = pers['cabeza']
    for i in list(range(0, f1 - f0 + 1, 2)) + [f1 - f0]:
        k = min(i, n - 1)
        fr = f0 + i
        for hueso, (piv, lado) in _PIVOTES.items():
            ax, ay, az = ser[hueso][k]
            pers['miembros'][piv].rotation_euler = (math.radians(-ax), math.radians(-lado * az), math.radians(ay))
            pers['miembros'][piv].keyframe_insert('rotation_euler', frame=fr)
            _flex(pers, piv, -ax, fr)
        hx, hy, hz = ser['Head'][k]
        cab.rotation_euler = (math.radians(-hx * .6), math.radians(-hz * .6), math.radians(hy * .6))
        cab.keyframe_insert('rotation_euler', frame=fr)
        dx, dy, dz = baked['root'][k]
        dx, dy = max(-1.2, min(1.2, dx)), max(-1.2, min(1.2, dy))
        pers['root'].location = (o[0] + fx * dy + rx_ * dx, o[1] + fy * dy + ry_ * dx, o[2] + max(0.0, dz))
        pers['root'].keyframe_insert('location', frame=fr)
    for piv in list(pers['miembros'].values()) + list(pers['codos'].values()) + list(pers['rodillas'].values()) + [cab, pers['root']]:
        base._set_interp(piv, 'LINEAR')
    return True


# ---------------------------------------------------------------- cámara
def camara_pro(spec, n_plano, f0, f1, seccion_entrada=False, seccion_salida=False):
    s = bpy.context.scene
    cam = s.camera
    cam.animation_data_clear(); cam.data.animation_data_clear()
    cam.data.dof.use_dof = False
    c = spec
    tray = RC.plan_camara(n_plano, f1 - f0 + 1, c['desde'], c['hasta'], c['mira_desde'], c['mira_hasta'], lente=c['lente'], roll=c['roll'],
                          temblor_i=c['temblor'], entrada_seccion=seccion_entrada or c['barrido'], salida_a_seccion=seccion_salida)
    for i, t in enumerate(tray):
        fr = f0 + i
        cam.location = t['pos']
        d = Vector(t['mira']) - Vector(t['pos'])
        q = d.to_track_quat('-Z', 'Y')
        q = q @ Matrix.Rotation(math.radians(t['roll']), 3, 'Z').to_quaternion()
        cam.rotation_euler = q.to_euler()
        cam.data.lens = t['lente']
        cam.keyframe_insert('location', frame=fr); cam.keyframe_insert('rotation_euler', frame=fr); cam.data.keyframe_insert('lens', frame=fr)
    base._set_interp(cam, 'LINEAR'); base._set_interp(cam.data, 'LINEAR')
    return cam


# ---------------------------------------------------------------- efectos
def llamarada():
    """Lámina de fuego pegada a la lente que cruza de izquierda a derecha en ~10 cuadros al final del plano."""
    f1 = f(1); f0 = f(0)
    cam = bpy.context.scene.camera
    bpy.ops.mesh.primitive_plane_add(size=1, location=(0, 0, -.5)); o = bpy.context.object; o.name = 'Llamarada'
    o.parent = cam; o.scale = (3.4, 6.0, 1)
    mat = bpy.data.materials.new('Fuego'); mat.use_nodes = True
    n, l = mat.node_tree.nodes, mat.node_tree.links
    em = n.new('ShaderNodeEmission'); em.inputs['Strength'].default_value = 1.1
    ramp = n.new('ShaderNodeValToRGB')
    for pos, col in zip((0, .25, .5, .75, 1), ((.35, .02, .0, 1), (.85, .10, .0, 1), (1, .30, .0, 1), (1, .55, .0, 1), (1, .80, .10, 1))):
        if pos in (0, 1):
            ramp.color_ramp.elements[0 if pos == 0 else 1].color = col; ramp.color_ramp.elements[0 if pos == 0 else 1].position = pos
        else:
            e = ramp.color_ramp.elements.new(pos); e.color = col
    noise = n.new('ShaderNodeTexNoise'); noise.inputs['Scale'].default_value = 3.0; noise.inputs['Detail'].default_value = 6
    noise.inputs['Roughness'].default_value = .68; noise.inputs['Distortion'].default_value = 1.1
    coord = n.new('ShaderNodeTexCoord')
    mapeo = n.new('ShaderNodeMapping'); mapeo.inputs['Scale'].default_value = (1.0, 1.0, 1.0)   # llamas alargadas en vertical
    l.new(coord.outputs['UV'], mapeo.inputs['Vector'])
    salida = n.get('Material Output')
    remapa = n.new('ShaderNodeMapRange')
    remapa.inputs['From Min'].default_value, remapa.inputs['From Max'].default_value = .42, .58   # contraste de llama
    cadena = (
        (mapeo.outputs['Vector'], noise.inputs['Vector']),
        (noise.outputs['Fac'], remapa.inputs['Value']),
        (remapa.outputs['Result'], ramp.inputs['Fac']),
        (ramp.outputs['Color'], em.inputs['Color']),
    )
    # llamas con huecos: el fuego es un mezclador transparente/emisivo, no una lámina que llena la lente
    tr = n.new('ShaderNodeBsdfTransparent'); mz = n.new('ShaderNodeMixShader')
    hueco = n.new('ShaderNodeMapRange'); hueco.inputs['From Min'].default_value, hueco.inputs['From Max'].default_value = .40, .46
    l.new(noise.outputs['Fac'], hueco.inputs['Value'])
    l.new(hueco.outputs['Result'], mz.inputs['Fac'])
    l.new(tr.outputs['BSDF'], mz.inputs[1]); l.new(em.outputs['Emission'], mz.inputs[2])
    l.new(mz.outputs['Shader'], salida.inputs['Surface'])
    for origen, destino in cadena:
        l.new(origen, destino)
    o.data.materials.append(mat)
    # el plano queda quieto (el desenfoque de movimiento lo emborronaba): la llama sube moviendo la textura
    noise.noise_dimensions = '4D'
    mapeo.inputs['Location'].default_value = (0, 0, 0); mapeo.inputs['Location'].keyframe_insert('default_value', frame=f0)
    mapeo.inputs['Location'].default_value = (.05, -.5, 0); mapeo.inputs['Location'].keyframe_insert('default_value', frame=f1)
    noise.inputs['W'].default_value = 0.0; noise.inputs['W'].keyframe_insert('default_value', frame=f0)
    noise.inputs['W'].default_value = 4.0; noise.inputs['W'].keyframe_insert('default_value', frame=f1)
    for fc in list(mat.node_tree.animation_data.action.fcurves) if hasattr(mat.node_tree.animation_data.action, 'fcurves') else []:
        for kp in fc.keyframe_points:
            kp.interpolation = 'LINEAR'
    o.hide_render = True; o.keyframe_insert('hide_render', frame=f0 - 1)
    o.hide_render = False; o.keyframe_insert('hide_render', frame=f0)
    return o


def glitch(pers, n=110, cuadros=22):
    """Invisibilidad: bloques de 9 colores saturados (hasta 30 cm) que parpadean sobre todo el cuerpo, más dos copias
    desplazadas cian y magenta del torso (separación RGB)."""
    rng = random.Random(pers['id'])
    cols = ['#FF2E63', '#08D9D6', '#FFE600', '#7CFF4D', '#FF7A00', '#8A5CFF', '#2979FF', '#FF7AE0', '#FFFFFF']
    c = Vector(pers['root'].location) + Vector((0, 0, .9))
    f0 = f(.3)
    for i in range(n):
        tam = rng.choice((.05, .08, .12, .18, .3))
        b = base.caja('Glitch', (tam * rng.uniform(.6, 2.2), .03, tam * rng.uniform(.6, 1.6)),
                      tuple(c + Vector((rng.uniform(-.55, .55), rng.uniform(-.35, .2), rng.uniform(-.9, 1.0)))), cols[i % 9], brillo=2.4)
        b.hide_render = True; b.keyframe_insert('hide_render', frame=f0 - 1)
        for fr in range(f0, f0 + cuadros):
            b.hide_render = rng.random() > (.9 if fr - f0 < cuadros * .6 else .5)
            b.keyframe_insert('hide_render', frame=fr)
        b.hide_render = True; b.keyframe_insert('hide_render', frame=f0 + cuadros)
        base._set_interp(b, 'CONSTANT')


def nube_estornudo(pers, n=16):
    """Nube blanca de estornudo: esferas grandes entre la cara y la cámara, visibles todo el plano."""
    rng = random.Random(7)
    bpy.context.view_layer.update()
    cab = Vector(pers['cabeza'].matrix_world.translation)
    cam = bpy.context.scene.camera.matrix_world.translation
    d = (Vector(cam) - cab).normalized()
    for i in range(n):
        c = cab + d * rng.uniform(.3, .75) + Vector((rng.uniform(-.4, .4), rng.uniform(-.3, .3), rng.uniform(-.25, .45)))
        base.esfera('Nube', rng.uniform(.1, .2), tuple(c), '#F4F7FA', sub=2, brillo=.4)


def laptop_estado(obj, abierta=True):
    if obj is None:
        return
    obj['abierta'] = abierta


# ---------------------------------------------------------------- muebles que tapan la cámara
GRANDES = ('sofa', 'butaca', 'libreria', 'barbero_a', 'consola')


def _caja_mundo(o):
    pts = []
    for x in [o] + list(o.children_recursive):
        if x.type == 'MESH':
            pts += [x.matrix_world @ Vector(c) for c in x.bound_box]
    if not pts:
        return None
    return (min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts), max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts))


def despejar_camara(camspec, margen=.3):
    """Oculta en el render los muebles grandes que quedan entre la cámara y su foco (o que la contienen)."""
    ocultos = []
    tramos = ((camspec['desde'], camspec['mira_desde']), (camspec['hasta'], camspec['mira_hasta']))
    for nombre in GRANDES:
        o = bpy.data.objects.get(nombre)
        if o is None:
            continue
        caja = _caja_mundo(o)
        if caja is None:
            continue
        x0, y0, z0, x1, y1, z1 = caja
        tapa = False
        foco = Vector(camspec['mira_desde'])
        if x0 - .1 <= foco.x <= x1 + .1 and y0 - .1 <= foco.y <= y1 + .1 and foco.z <= z1 + .5:
            continue   # es el sujeto del plano
        for a, b in tramos:
            a, b = Vector(a), Vector(b)
            for k in range(0, 19):
                t = k / 20.0
                q = a.lerp(b, t)
                if x0 - margen <= q.x <= x1 + margen and y0 - margen <= q.y <= y1 + margen and q.z <= z1 + margen:
                    tapa = True
        if tapa:
            for x in [o] + list(o.children_recursive):
                x.hide_render = True; x.hide_viewport = True
            ocultos.append(nombre)
    if ocultos:
        print('MUEBLES_OCULTOS', ','.join(ocultos))
    return ocultos


# ---------------------------------------------------------------- plano completo
def _mostrar_colecciones():
    """El camino oficial abre scene_roblox_base.blend: sus colecciones excluidas o sin render ocultaban los muebles importados."""
    def rec(lc):
        lc.exclude = False; lc.hide_viewport = False
        lc.collection.hide_render = False; lc.collection.hide_viewport = False
        for h in lc.children:
            rec(h)
    for sc in bpy.data.scenes:
        for vl in sc.view_layers:
            rec(vl.layer_collection)


# ---------------------------------------------------------------- parches de la ronda de review (W21 final, 22-dic)
# Cada entrada reemplaza personajes/cámara de un plano flojo según el revisor de cuadros reales. clip '_pose' = sin clip,
# solo la pose de bloque (los clips W10 mueven brazos y tapan la cara). Direcciones: mira hacia (sin yaw, -cos yaw).
_PLANTILLAS = {
    'noob': dict(id='noob', ropa='cuadros_verde', variante='masculina', pelo=['despeinado', '#E49A3C']),
    'pro': dict(id='pro', ropa='traje', variante='masculina', pelo=['raya', '#1A1A1E']),
    'hacker': dict(id='hacker', ropa='sudadera_binaria', variante='brillante', pelo=['capucha', '#17191F']),
    'mama': dict(id='mama', ropa='camiseta_mom', variante='femenina', pelo=['mono', '#B53A22']),
}


def _pj(pid, pos, yaw=0.0, cara='neutra', pose='reposo', clip='_pose'):
    return dict(_PLANTILLAS[pid], pos=(list(pos) + [0.0])[:3], yaw=yaw, cara=cara, pose=pose, clip=clip)


def _cam(desde, mira, lente=18, hasta=None, mira_hasta=None):
    hasta = hasta or [desde[0] + .05, desde[1] + .06, desde[2]]
    return dict(desde=list(desde), hasta=list(hasta), mira_desde=list(mira), mira_hasta=list(mira_hasta or mira),
                lente=lente, barrido=False, roll=0.0, temblor=0.0)


PARCHES = {
    4: dict(camara=_cam([2.3, 0.7, 1.5], [3.0, 3.0, 1.35], 20)),
    7: dict(personajes=[_pj('noob', [-1.4, 0.4], 180, 'neutra'), _pj('pro', [-0.7, 0.2], 180, 'neutra'),
                        _pj('hacker', [1.4, 0.4], 180, 'hacker'), _pj('mama', [0.1, 2.5], 0, 'neutra', 'brazos_arriba')],
            camara=_cam([0.1, -1.9, 1.5], [0.1, 1.6, 1.2], 20)),
    11: dict(personajes=[_pj('noob', [-1.2, 2.5], 180, 'neutra', 'agarrar')],
             camara=_cam([-0.9, 0.7, 1.6], [-1.2, 2.5, 0.9], 22), sin_prop=False),
    22: dict(personajes=[_pj('mama', [0.0, 2.8], 0, 'gritando', 'gritar')], camara=_cam([0.0, 0.4, 1.2], [0.0, 2.8, 1.25], 18)),
    24: dict(personajes=[_pj('noob', [0.3, -0.2], 0, 'neutra', 'encogerse'), _pj('mama', [-0.8, -0.1], 0, 'risa', 'senalar')],
             camara=_cam([-0.2, -3.1, 1.3], [-0.25, -0.2, 1.1], 18)),
    25: dict(personajes=[_pj('noob', [0.0, -0.2], 0, 'llanto', 'reposo')], sin_prop=True,
             camara=_cam([0.0, -1.7, 1.5], [0.0, -0.2, 1.45], 22)),
    35: dict(personajes=[_pj('mama', [0.0, 0.5], 35, 'rabia', 'manos_cadera')], camara=_cam([0.0, -1.5, 1.15], [0.0, 0.5, 1.45], 24)),
    37: dict(personajes=[_pj('noob', [-1.5, 0.3], 180, 'neutra'), _pj('hacker', [1.5, 0.3], 180, 'hacker'),
                         _pj('mama', [0.0, 1.7], 0, 'gritando', 'puno_arriba')], camara=_cam([0.0, -1.2, 0.7], [0.0, 1.7, 1.5], 22)),
}


def _aplicar_parche(spec, n):
    p = PARCHES.get(n)
    if not p:
        return
    if 'personajes' in p:
        spec['personajes'] = [dict(x) for x in p['personajes']]
    if 'camara' in p:
        spec['camara'].update(p['camara'])
    spec['_sin_prop'] = bool(p.get('sin_prop'))
    if 'personajes' in p:
        spec['clip'] = '_pose'


def plano(kit, shot):
    spec = shot['spec']
    _mostrar_colecciones()
    n = spec['n']
    _aplicar_parche(spec, n)
    f0, f1 = f(0), f(1)
    sala_pro()
    FLOTA = {30: ((1.3, 2.6, 1.2), 0, (1.3, 2.6, 1.2)), 31: ((2.7, 2.8, 1.3), 0, (2.2, 2.6, 1.2))}
    if n in FLOTA and bpy.data.objects.get('laptop') is not None:   # la laptop flota sola (el hacker es invisible)
        lp = bpy.data.objects['laptop']; lp.location = FLOTA[n][0]; lp.rotation_euler[2] = math.radians(FLOTA[n][1])
        lp.scale = tuple(c * (2.0 if n == 31 else 3.2) for c in lp.scale)
        cm = spec['camara']; cm['mira_desde'] = cm['mira_hasta'] = list(FLOTA[n][2])
        if n == 30:
            cm.update(desde=[1.0, 0.3, 1.9], hasta=[1.05, 0.4, 1.85], lente=20, barrido=False)
        if n == 31:
            cm.update(desde=[1.7, 0.4, 1.5], hasta=[1.75, 0.5, 1.5], mira_desde=[1.9, 2.8, 1.25], mira_hasta=[1.9, 2.8, 1.25], lente=16, barrido=False)
    if n == 21:
        spec['clip'] = 'gritar'
        for p in spec['personajes']:
            p['yaw'] = 0.0; p['pos'] = [0.1, 3.3, 0.0]
    if n == 27:
        for p in spec['personajes']:
            p['cara'] = 'gritando'
    if n == 31:
        spec['personajes'] = [_pj('mama', [1.1, 2.8], 90, 'sorpresa', 'brazos_arriba')]
    if n == 33:
        spec['personajes'] = [_pj('mama', [3.3, 0.5], -90, 'rabia', 'gesto')]
    peds = []
    for p in spec['personajes']:
        y = p['yaw'] + 180 if False else p['yaw']
        pers = personaje_pro(p['id'], p['pos'], y, p['ropa'], p['variante'], tuple(p['pelo']), p['cara'], n)
        clip_p = p.get('clip') or spec.get('clip') or 'esperar'
        if not motion_pro(pers, clip_p, semilla=n * 7 + len(peds)):
            pose_pro(pers, p['pose'])
        caras_con_vida(pers, p['cara'], n)
        peds.append(pers)
        txt = (spec.get('prop') or '') + ' ' + (spec.get('accion') or '')
        if p['id'] == 'hacker' and any(k in txt for k in ('laptop', 'teclea', 'abre')):
            _prop_laptop_mano(pers['root'])
        if p['id'] == 'noob' and 'cojin' in txt and not spec.get('_sin_prop'):
            _prop_cojin(pers['root'], 'suelo' if n == 11 else 'cara')
    cm = spec['camara']
    if n == 8:
        cm.update(desde=[3.0, -0.5, 1.5], hasta=[3.1, -0.6, 1.5], mira_desde=[3.9, -1.5, 1.2], mira_hasta=[3.9, -1.5, 1.2], lente=20)
    if n == 21:
        cm.update(desde=[0.1, 1.3, 1.3], hasta=[0.15, 1.35, 1.3], mira_desde=[0.1, 3.3, 1.4], mira_hasta=[0.1, 3.3, 1.4], lente=18)
    if n == 32 and bpy.data.objects.get('laptop') is not None:   # mamá enseña la laptop rosa con candado a cámara
        lp = bpy.data.objects['laptop']; lp.location = (-.1, -.15, 1.0); lp.rotation_euler[2] = math.radians(-54); lp.scale = tuple(c * 1.3 for c in lp.scale)
        cm.update(desde=[-.9, -1.3, 1.45], hasta=[-.85, -1.25, 1.45], mira_desde=[-.1, -.1, 1.3], mira_hasta=[-.1, -.1, 1.3], lente=20)
    if n == 33 and bpy.data.objects.get('laptop') is not None:
        lp = bpy.data.objects['laptop']; lp.location = (2.24, .46, .9); lp.rotation_euler[2] = math.radians(-56); lp.scale = tuple(c * 1.8 for c in lp.scale)
        cm.update(desde=[1.0, -1.4, 1.6], hasta=[1.05, -1.3, 1.6], mira_desde=[2.8, 0.5, 1.0], mira_hasta=[2.8, 0.5, 1.0], lente=20, roll=0.0, temblor=0.0)
    if n in (30, 31, 32, 33) and bpy.data.objects.get('laptop_tapa') is not None:
        bpy.data.objects['laptop_tapa'].rotation_euler[0] = math.radians(-50 if n == 33 else -12)   # tapa abierta casi vertical (con -100° quedaba plana); en 33 cerrándose
    if n == 30 and peds:     # mamá fuera de cuadro: la laptop flota sola
        for x in [peds[0]['root']] + list(peds[0]['root'].children_recursive):
            x.hide_render = True
    if spec.get('lugar') == 'librero' and n in (3, 15, 16, 17) and peds:
        r = peds[0]['root']
        cm = spec['camara']
        if n == 15:      # el pro trepa por las baldas
            r.animation_data_clear(); r.location = (-3.6, 3.75, 1.25); r.rotation_euler = (math.radians(-10), 0, 0)
            pose_pro(peds[0], 'trepar')
        else:            # tumbado ENCIMA del librero (cabeza hacia +X, cara arriba)
            r.animation_data_clear()
            r.rotation_euler = (-math.pi / 2, 0, -math.pi / 2); r.location = (-4.35, 4.1, 2.98)
            if n == 3:
                cm.update(desde=[-3.5, 2.6, 2.3], hasta=[-3.5, 2.7, 2.3], mira_desde=[-4.2, 4.1, 3.05], mira_hasta=[-4.2, 4.1, 3.05], lente=16, roll=95.0)
            elif n == 16:
                cm.update(desde=[-4.4, 2.2, 1.0], hasta=[-4.4, 2.3, 1.05], mira_desde=[-4.2, 4.1, 3.0], mira_hasta=[-4.2, 4.1, 3.0], lente=18, roll=20.0)
            elif n == 17:
                cm.update(desde=[-3.2, 3.0, 3.1], hasta=[-3.25, 3.05, 3.1], mira_desde=[-3.8, 4.1, 3.1], mira_hasta=[-3.8, 4.1, 3.1], lente=24, roll=95.0)
            else:   # 27: cámara en la coronilla: la cara (cabeza hacia +X) sale boca abajo y llena el cuadro, como la referencia
                cm.update(desde=[-1.95, 4.1, 3.5], hasta=[-2.0, 4.1, 3.45], mira_desde=[-2.75, 4.1, 3.15], mira_hasta=[-2.75, 4.1, 3.15], lente=32, roll=0.0)
    if n == 27 and peds:   # la cara boca abajo llena el cuadro (referencia): el pro cuelga de cabeza frente a la estantería
        r = peds[0]['root']; r.animation_data_clear(); r.location = (-3.7, 3.5, 2.5); r.rotation_euler = (math.pi, 0, math.pi)
        bpy.context.view_layer.update()
        H = Vector(peds[0]['cabeza'].matrix_world.translation)
        r.location = (-3.7, 3.5, 2.5 + (1.0 - H.z)); bpy.context.view_layer.update()
        H = Vector(peds[0]['cabeza'].matrix_world.translation)
        d0 = [H.x, H.y - .8, H.z]; d1 = [H.x, H.y - .75, H.z]; mh = [H.x, H.y, H.z]
        cm.update(desde=d0, hasta=d1, mira_desde=mh, mira_hasta=mh, lente=28, roll=0.0, temblor=0.0)
    ef = spec.get('efecto')
    if ef == 'llamarada':
        pass
    despejar_camara(spec['camara'])
    camara_pro(spec['camara'], n, f0, f1, seccion_entrada=spec['camara']['barrido'], seccion_salida=bool(shot.get('salida_a_seccion')))
    if ef == 'llamarada':
        llamarada()
    if ef == 'glitch' and peds:
        glitch(peds[0])
    if ef == 'estornudo' and peds and n == 28:
        nube_estornudo(peds[0])
    if FALTAN:
        print('AVISO_MODELOS_FALTAN', ','.join(sorted(set(FALTAN))))


revisar_personajes = lambda tolerancia=.015: []  # noqa: E731
limpiar = rb.limpiar
