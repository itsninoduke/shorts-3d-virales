"""Kit propio del formato `informacional-corte` («qué hay debajo de…»): mundo cortado en sección.

Blender 4.2+ / Cycles. Unidades: metros. Todo es procedural (materiales por nodos, sin texturas externas), así que
viaja en el paquete de la nube sin sorpresas. Convención de escena:

  · la cara de corte mira a la cámara: plano y = 0; el mundo cortado vive en y >= 0 (hacia el fondo);
  · la superficie del terreno está en z = 0; el suelo baja hasta z = -alto;
  · +x = derecha de la imagen. La máquina avanza hacia +x.

Piezas: terreno_corte (capas con onda, humus con raíces, grava y clastos), roca con cavidad de túnel (`tunel`), agua
subterránea (`agua_subterranea`), tuberías vistas de frente (`tuberia_corte`), tuneladora cortada por la mitad
(`tuneladora`, cara negra con contorno blanco), cinta, anillos de hormigón, operarios (`personas_trabajando`), ciudad en
superficie (`avenida`, `edificio`, `coche`), etiquetas 3D con línea guía (`etiqueta`), cielo y luz de día, y cámaras
de explicador (`camara_explainer`). `etapa_clay()` pasa todo a arcilla gris para la prueba de movimiento.
"""
import json
import math
import os
import platform
import random
from pathlib import Path

import bpy
import bmesh
import geom_rotulo as GR
from mathutils import Vector, noise

AQUI = Path(__file__).resolve().parent
_shot = {"start_frame": 1, "end_frame": 72, "fps": None, "id": 0}
_poses = {}          # {plano: [poses]} para camara.json (qa_camara)
_etiquetas = {}      # {plano: [u de aparición]} para etiquetas.json (golpe de SFX al aparecer cada etiqueta)
_rotulos = []        # rótulos del plano en curso: se reencuadran en zona segura al crear la cámara
_personas = {"n": 0, "movimiento": None}

# Colores medidos en la referencia (brief F9 §1). Perfiles de suelo de arriba abajo; `g` = fracción del alto del corte.
PERFILES = {
    "urbano": [
        {"nombre": "asfalto", "color": "#3A3C40", "color2": "#55575C", "g": .022, "textura": "asfalto", "onda": 0},
        {"nombre": "relleno", "color": "#8A7A66", "color2": "#A99A84", "g": .05, "textura": "grava", "onda": .01},
        {"nombre": "humus", "color": "#54433E", "color2": "#6B4A32", "g": .05, "textura": "humus", "onda": .012},
        {"nombre": "arcilla", "color": "#704B30", "color2": "#C7A27C", "g": .15, "textura": "arcilla", "onda": .02},
        {"nombre": "grava", "color": "#A89A86", "color2": "#8B7F70", "g": .13, "textura": "grava", "onda": .02},
        {"nombre": "roca", "color": "#6B6A70", "color2": "#2A292F", "g": .598, "textura": "roca", "onda": .008},
    ],
    "colina": [
        {"nombre": "humus", "color": "#54433E", "color2": "#6B4A32", "g": .06, "textura": "humus", "onda": .02},
        {"nombre": "arcilla", "color": "#704B30", "color2": "#C7A27C", "g": .18, "textura": "arcilla", "onda": .03},
        {"nombre": "grava", "color": "#A89A86", "color2": "#8B7F70", "g": .16, "textura": "grava", "onda": .03},
        {"nombre": "roca", "color": "#757B75", "color2": "#403F45", "g": .60, "textura": "roca", "onda": .01},
    ],
    "desierto": [
        {"nombre": "arena", "color": "#D9B382", "color2": "#E8C99A", "g": .25, "textura": "arcilla", "onda": .03},
        {"nombre": "grava", "color": "#A89A86", "color2": "#8B7F70", "g": .20, "textura": "grava", "onda": .03},
        {"nombre": "roca", "color": "#8A6F5A", "color2": "#4D3C33", "g": .55, "textura": "roca", "onda": .01},
    ],
    "roca": [
        {"nombre": "humus", "color": "#54433E", "color2": "#6B4A32", "g": .04, "textura": "humus", "onda": .01},
        {"nombre": "roca", "color": "#757B75", "color2": "#403F45", "g": .96, "textura": "roca", "onda": .008},
    ],
}


# ------------------------------------------------------------------ núcleo (mismo contrato que los otros kits)
def iniciar(shot, fps, assets=None):
    _shot.update(shot, fps=fps, assets=assets)
    _shot["id"] = int(shot.get("id", shot.get("index", 0) + 1 if "index" in shot else 0))
    _personas.update(n=0, movimiento=None)


def f(u):
    return round(_shot["start_frame"] + max(0, min(1, u)) * (_shot["end_frame"] - _shot["start_frame"]))


def segundos():
    return max(.1, (_shot["end_frame"] - _shot["start_frame"] + 1) / (_shot["fps"] or 30))


def limpiar():
    sc = bpy.context.scene
    for ob in list(sc.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    for coll in (bpy.data.meshes, bpy.data.curves, bpy.data.materials, bpy.data.cameras, bpy.data.lights):
        for b in list(coll):
            if b.users == 0:
                coll.remove(b)
    _poses.clear()
    _etiquetas.clear()
    _rotulos.clear()


def revisar_personajes():
    return []     # los operarios son jerarquías de piezas unidas a su cadera: no hay piezas sueltas que medir


def hexa(c):
    if isinstance(c, (tuple, list)):
        return tuple(c[:3]) + (1.0,)
    c = c.lstrip("#")
    lin = [((int(c[i:i + 2], 16) / 255 + .055) / 1.055) ** 2.4 if int(c[i:i + 2], 16) / 255 > .04045
           else int(c[i:i + 2], 16) / 255 / 12.92 for i in (0, 2, 4)]
    return (lin[0], lin[1], lin[2], 1.0)


def _enlazar(ob):
    bpy.context.scene.collection.objects.link(ob)
    return ob


def _curvas(owner):
    act = owner.animation_data.action if owner.animation_data else None
    if not act:
        return []
    cs = list(getattr(act, "fcurves", []))
    for layer in getattr(act, "layers", []):
        for strip in layer.strips:
            for bag in getattr(strip, "channelbags", []):
                cs.extend(bag.fcurves)
    return cs


def lineal(obj):
    """Interpolación lineal en todas las claves del objeto, de su data y de su árbol de nodos."""
    for owner in (obj, getattr(obj, "data", None), getattr(obj, "node_tree", None)):
        if owner is not None:
            for c in _curvas(owner):
                for k in c.keyframe_points:
                    k.interpolation = "LINEAR"


def clave(obj, prop, valor, u, indice=-1):
    setattr(obj, prop, valor)
    obj.keyframe_insert(data_path=prop, frame=f(u), index=indice)


# ------------------------------------------------------------------ render
def ajustes_corte(preview=False, resolucion=1080, muestras=96, dispositivo="auto", clay=False):
    """Cycles. Final en NVIDIA con OptiX; en Mac solo vista previa. Variables de banco: CORTE_RES (ancho), CORTE_SPP,
    CORTE_DENOISER (OPENIMAGEDENOISE si OptiX no arranca en la caja)."""
    ancho_env = int(os.environ.get("CORTE_RES", "0") or 0)
    backend = dispositivo.upper() if dispositivo != "auto" else ("METAL" if platform.system() == "Darwin" else "OPTIX")
    if not preview and not clay and not ancho_env and platform.system() == "Darwin":
        raise RuntimeError("En Mac usa --preview; el final requiere NVIDIA con OptiX")
    s = bpy.context.scene
    s.render.engine = "CYCLES"
    nombres = []
    if backend != "CPU":
        prefs = bpy.context.preferences.addons["cycles"].preferences
        try:
            prefs.compute_device_type = backend
            prefs.get_devices()
            for dev in prefs.devices:
                dev.use = dev.type == backend
                if dev.use:
                    nombres.append(dev.name)
        except (TypeError, ValueError, RuntimeError):
            nombres = []
        if not nombres:
            if not (preview or clay or ancho_env):
                raise RuntimeError("No hay GPU OptiX disponible; se cancela el render final")
            backend = "CPU"
    s.cycles.device = "CPU" if backend == "CPU" else "GPU"
    s.cycles.samples = int(os.environ.get("CORTE_SPP", 0) or 0) or (16 if (preview or clay) else muestras)
    s.cycles.use_denoising = True
    s.cycles.denoiser = os.environ.get("CORTE_DENOISER") or ("OPTIX" if backend == "OPTIX" else "OPENIMAGEDENOISE")
    s.cycles.use_adaptive_sampling = True
    s.cycles.adaptive_threshold = .04 if (preview or clay) else .02
    s.cycles.max_bounces = 5 if (preview or clay) else 7
    s.cycles.diffuse_bounces, s.cycles.glossy_bounces = 3, 3
    s.cycles.transmission_bounces, s.cycles.volume_bounces = 6, 1
    s.cycles.transparent_max_bounces = 10
    s.cycles.sample_clamp_indirect = 8
    for atr in ("caustics_reflective", "caustics_refractive"):
        if hasattr(s.cycles, atr):
            setattr(s.cycles, atr, False)
    if hasattr(s.cycles, "volume_step_rate"):
        s.cycles.volume_step_rate = 3.0
    s.render.use_persistent_data = True
    ancho = ancho_env or (540 if (preview or clay) else resolucion)
    s.render.resolution_x, s.render.resolution_y = ancho, ancho * 16 // 9
    s.render.resolution_percentage = 100
    s.render.fps, s.render.fps_base = _shot["fps"] or 30, 1
    s.render.image_settings.file_format = "PNG"
    s.render.image_settings.color_mode = "RGB"
    s.render.film_transparent = False
    s.render.use_motion_blur = not (preview or clay)
    s.render.motion_blur_shutter = .25
    s.render.filter_size = 1.0
    try:
        s.view_settings.view_transform = "AgX"
        try:
            s.view_settings.look = "AgX - Medium High Contrast"
        except TypeError:
            s.view_settings.look = "None"
    except TypeError:
        s.view_settings.view_transform = "Standard"
    s.view_settings.exposure = 0
    return {"backend": backend, "devices": nombres or ["CPU"], "engine": "CYCLES", "samples": s.cycles.samples,
            "resolution": [s.render.resolution_x, s.render.resolution_y], "blender": bpy.app.version_string}


def etapa_clay(activa=True):
    """Arcilla gris #B8B4AC rugosidad .9 sobre todo, luz plana, 540x960. Conserva geometría, animación y cámara."""
    if not activa:
        return
    import etapa_clay as E          # el handler render_pre compartido por todos los formatos
    E.GRIS = (.72, .706, .675, 1.0)
    E.a_arcilla()
    if E.a_arcilla not in bpy.app.handlers.render_pre:
        bpy.app.handlers.render_pre.append(E.a_arcilla)


# ------------------------------------------------------------------ materiales procedurales
def _nodos(mat):
    mat.use_nodes = True
    nt = mat.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    return nt


def _principled(nt, base=(.5, .5, .5, 1), rough=.8, metal=0.0):
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bs = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bs.inputs["Base Color"].default_value = base
    bs.inputs["Roughness"].default_value = rough
    bs.inputs["Metallic"].default_value = metal
    nt.links.new(bs.outputs["BSDF"], out.inputs["Surface"])
    return bs, out


def material(nombre, color, rugosidad=.7, metal=0.0, emision=0.0, alfa=1.0):
    m = bpy.data.materials.get(nombre)
    if m is not None:
        return m
    m = bpy.data.materials.new(nombre)
    nt = _nodos(m)
    bs, out = _principled(nt, hexa(color), rugosidad, metal)
    if emision:
        bs.inputs["Emission Color"].default_value = hexa(color)
        bs.inputs["Emission Strength"].default_value = emision
    if alfa < 1:
        bs.inputs["Alpha"].default_value = alfa
    return m


def _bump(nt, bs, alto, fuerza):
    """Relieve: `alto` (salida de textura) -> Bump -> normal del Principled."""
    b = nt.nodes.new("ShaderNodeBump")
    b.inputs[1].default_value = fuerza
    for origen, destino in ((alto, b.inputs["Height"]), (b.outputs["Normal"], bs.inputs["Normal"])):
        nt.links.new(origen, destino)
    return b


def _ruido(nt, escala=None, detalle=None, rug=None):
    n = nt.nodes.new("ShaderNodeTexNoise")
    for clave, v in (("Scale", escala), ("Detail", detalle), ("Roughness", rug)):
        if v is not None:
            n.inputs[clave].default_value = v
    return n


def _mat_o_nuevo(nombre):
    previo = bpy.data.materials.get(nombre)
    return (previo, True) if previo else (bpy.data.materials.new(nombre), False)


def _ramp(nt, c1, c2, pos=(0.0, 1.0)):
    r = nt.nodes.new("ShaderNodeValToRGB")
    r.color_ramp.elements[0].position, r.color_ramp.elements[1].position = pos
    r.color_ramp.elements[0].color, r.color_ramp.elements[1].color = hexa(c1), hexa(c2)
    return r


def _mezcla(nt, modo, fac, a, b):
    """Mezcla de colores (ShaderNodeMix RGBA). a y b pueden ser un socket de salida o una tupla de color."""
    m = nt.nodes.new("ShaderNodeMix")
    m.data_type, m.blend_type = "RGBA", modo
    m.inputs[0].default_value = fac
    for idx, v in ((6, a), (7, b)):
        if isinstance(v, tuple):
            m.inputs[idx].default_value = v
        else:
            nt.links.new(v, m.inputs[idx])
    return m.outputs[2]


def _manchas(nt, mp, color, escala, fuerza, detalle=6, gris=("#7E7A74", "#FFFFFF"), pos=(.3, .75)):
    """Variación de tono a gran escala (multiplica el color): rompe la uniformidad de cada estrato."""
    nz = _ruido(nt, escala, detalle, .6)
    nt.links.new(mp.outputs["Vector"], nz.inputs["Vector"])
    r = _ramp(nt, gris[0], gris[1], pos)
    nt.links.new(nz.outputs["Fac"], r.inputs["Fac"])
    return _mezcla(nt, "MULTIPLY", fuerza, color, r.outputs["Color"])


def mat_suelo(tipo, color, color2, escala=1.0, nombre=None):
    """Capas de suelo con textura procedural (v1): estratos con bandas distorsionadas, manchas de tono, guijarros con
    tono propio, roca fracturada con vetas de cuarzo, asfalto con áridos. Relieve en dos escalas y rugosidad variable."""
    nombre = nombre or f"suelo_{tipo}_{color}"
    m = bpy.data.materials.get(nombre)
    if m is not None:
        return m
    m = bpy.data.materials.new(nombre)
    nt = _nodos(m)
    bs, out = _principled(nt, hexa(color), .92)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    nz = _ruido(nt, detalle=12, rug=.62)
    vo = nt.nodes.new("ShaderNodeTexVoronoi")
    nt.links.new(mp.outputs["Vector"], vo.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], nz.inputs["Vector"])
    rampa = _ramp(nt, color, color2)
    bump = nt.nodes.new("ShaderNodeBump")
    base_s = {"humus": 5.0, "arcilla": 2.2, "grava": 3.0, "roca": 1.6, "asfalto": 9.0}.get(tipo, 3.0) * escala
    nz.inputs["Scale"].default_value = base_s * (1.6 if tipo == "roca" else 3)
    vo.inputs["Scale"].default_value = base_s * (2.6 if tipo == "grava" else .6 if tipo == "roca" else 1.4)
    if tipo == "arcilla":
        mp.inputs["Scale"].default_value = (1.0, 1.0, 5.0)        # vetas horizontales
    elif tipo == "roca":
        mp.inputs["Scale"].default_value = (1.0, 1.0, 1.7)
    nt.links.new(nz.outputs["Fac"], rampa.inputs["Fac"])
    color_final, altura = rampa.outputs["Color"], nz.outputs["Fac"]
    rug_fac = nz.outputs["Fac"]
    if tipo == "grava":                       # guijarros: celdas de voronoi con tono propio
        vo.feature = "F1"
        vo.inputs["Randomness"].default_value = 1.0
        bw = nt.nodes.new("ShaderNodeRGBToBW")
        nt.links.new(vo.outputs["Color"], bw.inputs["Color"])
        rg = _ramp(nt, "#6F675B", "#EADFCC", (.1, .9))
        nt.links.new(bw.outputs["Val"], rg.inputs["Fac"])
        color_final = _mezcla(nt, "MULTIPLY", .95, rampa.outputs["Color"], rg.outputs["Color"])
        altura = vo.outputs["Distance"]
    elif tipo == "roca":                      # grietas + estratos + vetas de cuarzo
        vo.feature = "DISTANCE_TO_EDGE"
        grietas = _ramp(nt, "#2A292E", "#FFFFFF", (0.0, .04))
        nt.links.new(vo.outputs["Distance"], grietas.inputs["Fac"])
        color_final = _mezcla(nt, "MULTIPLY", 1.0, rampa.outputs["Color"], grietas.outputs["Color"])
        wv = nt.nodes.new("ShaderNodeTexWave")
        wv.wave_type, wv.bands_direction = "BANDS", "Z"
        wv.inputs["Scale"].default_value, wv.inputs["Distortion"].default_value, wv.inputs["Detail"].default_value = 2.4, 2.5, 3.0
        mp2 = nt.nodes.new("ShaderNodeMapping")
        mp2.inputs["Scale"].default_value = (.35, .35, 1.0)
        nt.links.new(tc.outputs["Object"], mp2.inputs["Vector"])
        nt.links.new(mp2.outputs["Vector"], wv.inputs["Vector"])
        est = _ramp(nt, "#8D8A92", "#FFFFFF", (.25, .8))
        nt.links.new(wv.outputs["Fac"], est.inputs["Fac"])
        color_final = _mezcla(nt, "MULTIPLY", .75, color_final, est.outputs["Color"])
        vn = _ruido(nt, 3.2, 8, .7)
        nt.links.new(mp.outputs["Vector"], vn.inputs["Vector"])
        veta = nt.nodes.new("ShaderNodeMath")                  # cinta estrecha de ruido curva de nivel del ruido en .5: la veta
        veta.operation, veta.inputs[1].default_value = "PINGPONG", .25
        nt.links.new(vn.outputs["Fac"], veta.inputs[0])
        vm = nt.nodes.new("ShaderNodeMapRange")
        vm.inputs["From Min"].default_value, vm.inputs["From Max"].default_value = .0, .006
        vm.inputs["To Min"].default_value, vm.inputs["To Max"].default_value = .6, .0
        vm.clamp = True
        # ping-pong(ruido, .25) vale 0 en 0, .5 y 1: una línea fina por curva de nivel -> veta clara
        nt.links.new(veta.outputs["Value"], vm.inputs["Value"])
        mz = nt.nodes.new("ShaderNodeMix")
        mz.data_type, mz.blend_type = "RGBA", "SCREEN"
        nt.links.new(vm.outputs["Result"], mz.inputs[0])
        nt.links.new(color_final, mz.inputs[6])
        mz.inputs[7].default_value = (.85, .83, .8, 1)
        color_final = mz.outputs[2]
        altura = vo.outputs["Distance"]
        rug_fac = vo.outputs["Distance"]
    elif tipo == "arcilla":                   # bandas de arcilla distorsionadas (ocre / óxido / crema)
        wv = nt.nodes.new("ShaderNodeTexWave")
        wv.wave_type, wv.bands_direction = "BANDS", "Z"
        wv.inputs["Scale"].default_value, wv.inputs["Distortion"].default_value, wv.inputs["Detail"].default_value = 5.0, 1.6, 3.0
        wv.inputs["Detail Scale"].default_value = 1.2
        mp3 = nt.nodes.new("ShaderNodeMapping")
        mp3.inputs["Scale"].default_value = (.05, .05, 1.0)
        nt.links.new(tc.outputs["Object"], mp3.inputs["Vector"])
        nt.links.new(mp3.outputs["Vector"], wv.inputs["Vector"])
        bandas = _ramp(nt, color, color2, (.15, .85))
        nt.links.new(wv.outputs["Fac"], bandas.inputs["Fac"])
        color_final = _mezcla(nt, "OVERLAY", .6, bandas.outputs["Color"], rampa.outputs["Color"])
        rug_fac = wv.outputs["Fac"]
    elif tipo == "humus":                     # materia orgánica: motas claras y oscuras
        vo.feature = "F1"
        vo.inputs["Scale"].default_value = 38.0
        bw = nt.nodes.new("ShaderNodeRGBToBW")
        nt.links.new(vo.outputs["Color"], bw.inputs["Color"])
        mot = _ramp(nt, "#5C4636", "#C9B79A", (.7, .93))
        nt.links.new(bw.outputs["Val"], mot.inputs["Fac"])
        color_final = _mezcla(nt, "MULTIPLY", .55, rampa.outputs["Color"], mot.outputs["Color"])
    elif tipo == "asfalto":                   # áridos claros
        vo.feature = "F1"
        vo.inputs["Scale"].default_value = 95.0
        bw = nt.nodes.new("ShaderNodeRGBToBW")
        nt.links.new(vo.outputs["Color"], bw.inputs["Color"])
        ar = _ramp(nt, "#E4E4E8", "#FFFFFF", (.0, 1.0))
        ar2 = _ramp(nt, "#6A6C72", "#FFFFFF", (.2, .85))
        nt.links.new(bw.outputs["Val"], ar2.inputs["Fac"])
        color_final = _mezcla(nt, "MULTIPLY", .5, rampa.outputs["Color"], ar2.outputs["Color"])
    color_final = _manchas(nt, mp, color_final, base_s * .22, .55 if tipo != "asfalto" else .25)
    nt.links.new(color_final, bs.inputs["Base Color"])
    nt.links.new(altura, bump.inputs["Height"])
    bump.inputs["Strength"].default_value = {"roca": 1.2, "grava": 1.0, "humus": .8, "arcilla": .5, "asfalto": .35}.get(tipo, .5)
    bump.inputs["Distance"].default_value = .07
    # relieve fino encima: segunda escala de ruido
    fino = _ruido(nt, base_s * 14, 8, .65)
    nt.links.new(mp.outputs["Vector"], fino.inputs["Vector"])
    bump2 = nt.nodes.new("ShaderNodeBump")
    bump2.inputs["Strength"].default_value, bump2.inputs["Distance"].default_value = .45, .02
    nt.links.new(fino.outputs["Fac"], bump2.inputs["Height"])
    nt.links.new(bump2.outputs["Normal"], bump.inputs["Normal"])
    nt.links.new(bump.outputs["Normal"], bs.inputs["Normal"])
    rr = nt.nodes.new("ShaderNodeMapRange")
    rr.inputs["To Min"].default_value, rr.inputs["To Max"].default_value = .62 if tipo in ("roca", "grava") else .82, 1.0
    nt.links.new(rug_fac, rr.inputs["Value"])
    nt.links.new(rr.outputs["Result"], bs.inputs["Roughness"])
    return m


def mat_clasto():
    """Piedras incrustadas: gris-marrón distinto por objeto (Object Info > Random)."""
    m = bpy.data.materials.get("clasto")
    if m is not None:
        return m
    m = bpy.data.materials.new("clasto")
    nt = _nodos(m)
    bs, out = _principled(nt, (.4, .38, .36, 1), .75)
    oi = nt.nodes.new("ShaderNodeObjectInfo")
    r = _ramp(nt, "#6E655B", "#B6AA96")
    nt.links.new(oi.outputs["Random"], r.inputs["Fac"])
    nt.links.new(r.outputs["Color"], bs.inputs["Base Color"])
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.inputs["Scale"].default_value = 7.0
    _bump(nt, bs, vor.outputs["Distance"], .35)
    return m


# ------------------------------------------------------------------ geometría con bmesh
def _objeto(nombre, bm, mat=None, suave=False):
    me = bpy.data.meshes.new(nombre)
    bm.to_mesh(me)
    bm.free()
    me.update()
    ob = bpy.data.objects.new(nombre, me)
    _enlazar(ob)
    if mat is not None:
        me.materials.append(mat)
    if suave:
        for p in me.polygons:
            p.use_smooth = True
    return ob


def _cara_y(x, z, amp, semilla):
    """Desplazamiento en y de la cara de corte (desmenuzada): solo depende de (x, z), así las capas vecinas casan."""
    p = Vector((x * .55 + semilla * 13.1, z * .55 + 3.7, 0.0))
    p2 = Vector((x * 2.3 + 9.1, z * 2.3 + semilla, 5.0))
    return amp * (noise.fractal(p, .5, 2.0, 4) * .8 + noise.noise(p2) * .25)


def _quad(bm, a, b, c, d):
    try:
        bm.faces.new((a, b, c, d))
    except ValueError:
        pass


def _capa_malla(nombre, xs, tops, bots, fondo, amp, semilla, mat, filas=6):
    """Una capa de suelo como bloque: cara frontal rugosa (y = jitter), trasera plana, superficie arriba y abajo.
    Las cavidades (túnel, tuberías) se excavan después con `excavar` (Booleano EXACT)."""
    bm = bmesh.new()
    n = len(xs)
    frente = []
    for i in range(n):
        col = []
        for j in range(filas + 1):
            z = bots[i] + (tops[i] - bots[i]) * j / filas
            col.append(bm.verts.new((xs[i], _cara_y(xs[i], z, amp, semilla), z)))
        frente.append(col)
    for i in range(n - 1):
        for j in range(filas):
            _quad(bm, frente[i][j], frente[i + 1][j], frente[i + 1][j + 1], frente[i][j + 1])
    top_b = [bm.verts.new((xs[i], fondo, tops[i])) for i in range(n)]
    bot_b = [bm.verts.new((xs[i], fondo, bots[i])) for i in range(n)]
    for i in range(n - 1):
        _quad(bm, top_b[i + 1], top_b[i], bot_b[i], bot_b[i + 1])                       # trasera
        _quad(bm, frente[i][-1], frente[i + 1][-1], top_b[i + 1], top_b[i])             # superficie superior
        _quad(bm, frente[i + 1][0], frente[i][0], bot_b[i], bot_b[i + 1])               # inferior
    _quad(bm, frente[0][0], frente[0][-1], top_b[0], bot_b[0])                           # lados
    _quad(bm, frente[-1][-1], frente[-1][0], bot_b[-1], top_b[-1])
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    return _objeto(nombre, bm, mat)


def terreno_corte(ancho=40.0, fondo=26.0, alto=34.0, perfil="urbano", capas=None, ruido=.15, semilla=1):
    """Bloque de terreno con la cara frontal cortada y estratificada. Devuelve {"capas": {nombre: ob}, "borde": f(x, nombre)}.
    Capa = {"nombre","color","color2","g"(fracción del alto),"textura","onda"}. `ruido` = rugosidad de la cara (m)."""
    capas = capas or PERFILES[perfil]
    random.seed(semilla)
    n = max(40, int(ancho * 4))
    xs = [-ancho / 2 + ancho * i / (n - 1) for i in range(n)]
    total = sum(c["g"] for c in capas)
    # fronteras ondulantes (ruido de baja frecuencia), una por capa; la superficie queda plana en z = 0
    acum, bordes = 0.0, [[0.0] * n]
    for k, c in enumerate(capas):
        acum += c["g"] / total * alto
        fila = []
        for i in range(n):
            amp = c.get("onda", .02) * alto
            ond = noise.noise(Vector((xs[i] * .11 + semilla * 3.3, k * 7.7, 0.0))) * amp * 2 if k < len(capas) - 1 else 0.0
            fila.append(-(acum + ond))
        bordes.append(fila)
    objs, esc = {}, 1.0
    for k, c in enumerate(capas):
        mat = mat_suelo(c["textura"], c["color"], c["color2"], esc)
        objs[c["nombre"]] = _capa_malla(f"Capa_{c['nombre']}", xs, bordes[k], bordes[k + 1], fondo, ruido, semilla, mat, filas=6)
    t = {"capas": objs, "bordes": bordes, "xs": xs, "alto": alto, "ancho": ancho, "fondo": fondo, "total": total}

    def borde(nombre, x, abajo=False):
        idx = [c["nombre"] for c in capas].index(nombre) + (1 if abajo else 0)
        i = min(range(n), key=lambda q: abs(xs[q] - x))
        return bordes[idx][i]

    t["borde"] = borde
    clastos(t, capas, semilla)
    raices(t, "humus" if any(c["nombre"] == "humus" for c in capas) else capas[0]["nombre"], semilla)
    return t


def excavar(t, x0, x1, zc, R, nombre="Cavidad"):
    """Excava en las capas de suelo un cilindro de eje x (radio R, centro y = 0, z = zc, de x0 a x1): queda un hueco
    semicircular en la cara de corte. Booleano EXACT sobre las capas que el cilindro toca."""
    cil = _cil(nombre, ((x0 + x1) / 2, 0, zc), R, x1 - x0, "x", None, seg=48)
    cil.hide_render = True
    cil.hide_viewport = True
    tocadas = []
    for k, (nm, ob) in enumerate(t["capas"].items()):
        if t["bordes"][k + 1][len(t["xs"]) // 2] - 1.0 < zc + R and t["bordes"][k][len(t["xs"]) // 2] + 1.0 > zc - R:
            md = ob.modifiers.new(nombre, "BOOLEAN")
            md.operation, md.solver, md.object = "DIFFERENCE", "EXACT", cil
            tocadas.append(nm)
    return tocadas


def clastos(t, capas, semilla=1):
    """Piedras redondas incrustadas en la cara, más grandes y más densas en grava y roca. Una sola malla."""
    random.seed(semilla + 40)
    bm = bmesh.new()
    dens = {"grava": 3.4, "roca": .35, "arcilla": .8, "relleno": 1.6, "humus": .5}
    for k, c in enumerate(capas):
        d = dens.get(c["nombre"])
        if not d:
            continue
        area = t["ancho"] * (t["bordes"][k][len(t["xs"]) // 2] - t["bordes"][k + 1][len(t["xs"]) // 2])
        for _ in range(int(area * d * .35)):
            x = random.uniform(-t["ancho"] / 2 + .3, t["ancho"] / 2 - .3)
            i = min(range(len(t["xs"])), key=lambda q: abs(t["xs"][q] - x))
            z = random.uniform(t["bordes"][k + 1][i] + .15, t["bordes"][k][i] - .1)
            r = random.uniform(.05, .2 if c["nombre"] != "roca" else .32) * (1.5 if c["nombre"] == "grava" else 1.0)
            y = _cara_y(x, z, .15, semilla) * .6
            m = bmesh.ops.create_icosphere(bm, subdivisions=1, radius=1.0)
            vs = m["verts"]
            sx, sy, sz = random.uniform(.8, 1.2), random.uniform(.6, 1.0), random.uniform(.7, 1.1)
            for v in vs:
                v.co = Vector((v.co.x * sx * r + x, v.co.y * sy * r + y, v.co.z * sz * r + z)) * 1.0
    ob = _objeto("Clastos", bm, mat_clasto(), suave=True)
    return ob


def raices(t, capa, semilla=1):
    """Raíces finas que cuelgan del humus (curvas con bisel)."""
    random.seed(semilla + 77)
    cu = bpy.data.curves.new("Raices", "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth, cu.bevel_resolution = .018, 2
    n = len(t["xs"])
    names = list(t["capas"].keys())
    k = names.index(capa)
    for _ in range(int(t["ancho"] * 2.2)):
        x = random.uniform(-t["ancho"] / 2 + .3, t["ancho"] / 2 - .3)
        i = min(range(n), key=lambda q: abs(t["xs"][q] - x))
        z0 = t["bordes"][k][i] - .03
        largo = random.uniform(.25, .9)
        sp = cu.splines.new("POLY")
        pts = 7
        sp.points.add(pts - 1)
        for p in range(pts):
            u = p / (pts - 1)
            sp.points[p].co = (x + math.sin(u * 5 + x) * .08 * u + random.uniform(-.01, .01),
                               _cara_y(x, z0 - u * largo, .15, semilla) - .05, z0 - u * largo, 1)
    ob = bpy.data.objects.new("Raices", cu)
    _enlazar(ob)
    ob.data.materials.append(material("raiz", "#B89A6A", .8))
    return ob


# ------------------------------------------------------------------ cielo, fondo y luz
def _mundo(nombre):
    w = bpy.data.worlds.new(nombre)
    w.use_nodes = True
    bpy.context.scene.world = w
    nt = w.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    return w, nt


def fondo_cielo(cenit="#0979BD", horizonte="#9CCBEA", fuerza=1.0, elevacion=42.0, polvo=1.6):
    """Cielo de día: Nishita físico (sin disco solar: el sol es la luz `Sol`). Si esta versión de Blender no lo trae,
    degradado por altura (cenit #0979BD, horizonte claro). Las nubes son objetos aparte (`nubes`)."""
    w, nt = _mundo("Cielo")
    salida_mundo = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = float(fuerza)
    out = salida_mundo
    nt.links.new(bg.outputs[0], out.inputs[0])
    try:
        sk = nt.nodes.new("ShaderNodeTexSky")
        sk.sky_type = "NISHITA"
        sk.sun_elevation = math.radians(elevacion)
        sk.sun_rotation = math.radians(-28)
        sk.sun_disc = False
        sk.air_density, sk.dust_density, sk.ozone_density = 1.2, polvo, 1.0
        nt.links.new(sk.outputs["Color"], bg.inputs["Color"])
        return w
    except (RuntimeError, TypeError, AttributeError):
        for n in list(nt.nodes):
            if n not in (bg, out):
                nt.nodes.remove(n)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])
    mp = nt.nodes.new("ShaderNodeMapRange")
    mp.inputs["From Min"].default_value, mp.inputs["From Max"].default_value = -.05, .55
    mp.clamp = True
    nt.links.new(sep.outputs["Z"], mp.inputs["Value"])
    r = _ramp(nt, horizonte, cenit)
    nt.links.new(mp.outputs["Result"], r.inputs["Fac"])
    nt.links.new(r.outputs["Color"], bg.inputs["Color"])
    return w


def fondo_aislado(color_centro="#7FC4E0", color_borde="#3E9DC4", ambiente=.9):
    """Fondo liso en degradado radial que ve la cámara (turquesa) y luz ambiente blanca suave para el resto de rayos."""
    w, nt = _mundo("Aislado")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Location"].default_value = (-.5, -.5, 0)
    nt.links.new(tc.outputs["Window"], mp.inputs["Vector"])
    gr = nt.nodes.new("ShaderNodeTexGradient")
    gr.gradient_type = "QUADRATIC_SPHERE"
    nt.links.new(mp.outputs["Vector"], gr.inputs["Vector"])
    inv = nt.nodes.new("ShaderNodeMath")
    inv.operation, inv.inputs[0].default_value = "SUBTRACT", 1.0
    nt.links.new(gr.outputs["Fac"], inv.inputs[1])
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value, mr.inputs["From Max"].default_value = .25, 1.0
    mr.clamp = True
    nt.links.new(gr.outputs["Fac"], mr.inputs["Value"])
    ramp = _ramp(nt, color_centro, color_borde)
    nt.links.new(mr.outputs["Result"], ramp.inputs["Fac"])
    bgc = nt.nodes.new("ShaderNodeBackground")
    nt.links.new(ramp.outputs["Color"], bgc.inputs["Color"])
    bga = nt.nodes.new("ShaderNodeBackground")
    bga.inputs["Color"].default_value = hexa("#EAF3F8")
    bga.inputs["Strength"].default_value = ambiente
    lp = nt.nodes.new("ShaderNodeLightPath")
    mx = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(lp.outputs["Is Camera Ray"], mx.inputs["Fac"])
    nt.links.new(bga.outputs["Background"], mx.inputs[1])
    nt.links.new(bgc.outputs["Background"], mx.inputs[2])
    out = nt.nodes.new("ShaderNodeOutputWorld")
    nt.links.new(mx.outputs["Shader"], out.inputs["Surface"])
    return w


def luz_dia(preset="sol", intensidad=1.0):
    """Luces del día brillante: sol cálido #FFF4E0 + relleno azul. «lab» = interior claro frío; «estudio» = caja de luz."""
    sc = bpy.context.scene
    if preset == "sol":
        ang = (math.radians(52), 0, math.radians(-28))
        e_sol, col_sol, e_rel = 4.6, "#FFF4E0", 1250
    elif preset == "tarde":
        ang = (math.radians(78), 0, math.radians(-58))
        e_sol, col_sol, e_rel = 5.0, "#FFC890", 500
    elif preset == "lab":
        ang = (math.radians(35), 0, math.radians(-15))
        e_sol, col_sol, e_rel = 2.4, "#F2F7FF", 1500
    else:
        ang = (math.radians(45), 0, math.radians(-20))
        e_sol, col_sol, e_rel = 3.0, "#FFFFFF", 1200
    sol = bpy.data.lights.new("Sol", "SUN")
    sol.energy, sol.color, sol.angle = e_sol * intensidad, hexa(col_sol)[:3], math.radians(3.5)
    o = bpy.data.objects.new("Sol", sol)
    _enlazar(o)
    o.rotation_euler = ang
    rel = bpy.data.lights.new("Relleno", "AREA")
    rel.energy, rel.color, rel.size = e_rel * 1.8 * intensidad, hexa("#BFD8FF")[:3], 30
    o2 = bpy.data.objects.new("Relleno", rel)
    _enlazar(o2)
    o2.location = (-12, -26, 14)
    o2.rotation_euler = (math.radians(70), 0, math.radians(-25))
    return sol, rel


def foco(loc, energia=300, color="#FFE9C4", radio=.3, nombre="Foco"):
    l = bpy.data.lights.new(nombre, "POINT")
    l.energy, l.color, l.shadow_soft_size = energia, hexa(color)[:3], radio
    o = bpy.data.objects.new(nombre, l)
    _enlazar(o)
    o.location = loc
    return o


def nubes(n=5, zona=(-60, 60, 70, 140, 26, 52), semilla=3):
    """Nubes volumétricas (volumen con ruido). Se llaman «nube…»: el clay las oculta."""
    random.seed(semilla)
    m = bpy.data.materials.new("nube_vol")
    nt = _nodos(m)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    vol = nt.nodes.new("ShaderNodeVolumePrincipled")
    vol.inputs["Color"].default_value = (1, 1, 1, 1)
    vol.inputs["Density"].default_value = 0.0
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value, nz.inputs["Detail"].default_value = 1.4, 8
    tcn = nt.nodes.new("ShaderNodeTexCoord")
    nt.links.new(tcn.outputs["Object"], nz.inputs["Vector"])
    rr = nt.nodes.new("ShaderNodeMapRange")
    rr.inputs["From Min"].default_value, rr.inputs["From Max"].default_value = .45, .8
    rr.inputs["To Max"].default_value = .22
    rr.clamp = True
    nt.links.new(nz.outputs["Fac"], rr.inputs["Value"])
    nt.links.new(rr.outputs["Result"], vol.inputs["Density"])
    nt.links.new(vol.outputs["Volume"], out.inputs["Volume"])
    x0, x1, y0, y1, z0, z1 = zona
    for i in range(n):
        bpy.ops.mesh.primitive_cube_add(size=1)
        ob = bpy.context.active_object
        ob.name = f"nube_{i}"
        ob.location = (random.uniform(x0, x1), random.uniform(y0, y1), random.uniform(z0, z1))
        ob.scale = (random.uniform(28, 48), random.uniform(14, 22), random.uniform(7, 11))
        ob.data.materials.append(m)
        ob.visible_shadow = False
    return m


# ------------------------------------------------------------------ primitivas con corte explícito (cara negra + contorno)
MAT = {}


def _m(nombre, color, rug=.6, metal=0.0, emision=0.0):
    if nombre not in MAT or MAT[nombre].name not in bpy.data.materials:
        MAT[nombre] = material(nombre, color, rug, metal, emision)
    return MAT[nombre]


def _pintura(nombre, color, gasto="#6A6E74", rug=.3):
    """Pintura industrial con desgaste: el ruido fino deja asomar el acero en bordes y golpes (más rugoso/metálico)."""
    m, existia = _mat_o_nuevo(nombre)
    if existia:
        return m
    nt = _nodos(m)
    bs, out = _principled(nt, hexa(color), rug, 0.0)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    nz = _ruido(nt, 9, 14, .7)
    nt.links.new(mp.outputs["Vector"], nz.inputs["Vector"])
    gast = nt.nodes.new("ShaderNodeMapRange")
    gast.inputs["From Min"].default_value, gast.inputs["From Max"].default_value = .66, .74
    gast.clamp = True
    nt.links.new(nz.outputs["Fac"], gast.inputs["Value"])
    suc = _manchas(nt, mp, hexa(color), 1.1, .5, 7, ("#6E6A64", "#FFFFFF"), (.3, .8))
    col = _mezcla(nt, "MIX", 0.0, suc, hexa(gasto))
    # el factor del mix es el desgaste
    mix_node = col.node
    nt.links.remove(mix_node.inputs[0].links[0]) if mix_node.inputs[0].links else None
    nt.links.new(gast.outputs["Result"], mix_node.inputs[0])
    nt.links.new(col, bs.inputs["Base Color"])
    rr = nt.nodes.new("ShaderNodeMapRange")
    rr.inputs["To Min"].default_value, rr.inputs["To Max"].default_value = rug, .3
    nt.links.new(gast.outputs["Result"], rr.inputs["Value"])
    nt.links.new(rr.outputs["Result"], bs.inputs["Roughness"])
    nt.links.new(gast.outputs["Result"], bs.inputs["Metallic"])
    _bump(nt, bs, nz.outputs["Fac"], .25)
    return m


def _acero(nombre, color="#8A8F96", rug=.16):
    """Acero cepillado: rayas finas a lo largo de x (ruido estirado) en rugosidad y relieve."""
    m, existia = _mat_o_nuevo(nombre)
    if existia:
        return m
    nt = _nodos(m)
    bs, out = _principled(nt, hexa(color), rug, 1.0)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1.0, 22.0, 22.0)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    nz = _ruido(nt, 30, 6, .6)
    nt.links.new(mp.outputs["Vector"], nz.inputs["Vector"])
    rr = nt.nodes.new("ShaderNodeMapRange")
    rr.inputs["To Min"].default_value, rr.inputs["To Max"].default_value = rug * .7, rug * 1.6
    nt.links.new(nz.outputs["Fac"], rr.inputs["Value"])
    nt.links.new(rr.outputs["Result"], bs.inputs["Roughness"])
    _bump(nt, bs, nz.outputs["Fac"], .12)
    return m


def _mat_corte():
    return _m("corte_negro", "#0A0A0A", .9), _m("corte_contorno", "#FFFFFF", .8, emision=.35)


def _cap(x0, x1, z0, z1, grosor=.08, y=0.0):
    """Cara de corte plana: rectángulo negro #0A0A0A con contorno blanco (rectángulo mayor detrás)."""
    negro, blanco = _mat_corte()
    for (a0, a1, b0, b1, yy, mt, nm) in ((x0, x1, z0, z1, y - .002, negro, "CorteNegro"),
                                         (x0 - grosor, x1 + grosor, z0 - grosor, z1 + grosor, y + .006, blanco, "CorteContorno")):
        bm = bmesh.new()
        v = [bm.verts.new((a0, yy, b0)), bm.verts.new((a1, yy, b0)), bm.verts.new((a1, yy, b1)), bm.verts.new((a0, yy, b1))]
        bm.faces.new(v)
        bmesh.ops.reverse_faces(bm, faces=list(bm.faces))     # normal hacia -y (a cámara)
        _objeto(nm, bm, mt)


def _semi_tubo(nombre, x0, x1, zc, R, grosor, mat, mat_in=None, seg=40, caps=True, yc=0.0, tapas=False):
    """Medio tubo (y >= yc) a lo largo de x, centro en z = zc. Con `grosor` es una carcasa (cara de corte = 2 tiras negras)."""
    bm = bmesh.new()
    ri = R - grosor
    anillo = lambda r, xx: [bm.verts.new((xx, yc + r * math.sin(math.pi * k / seg), zc + r * math.cos(math.pi * k / seg))) for k in range(seg + 1)]
    ext0, ext1 = anillo(R, x0), anillo(R, x1)
    for k in range(seg):
        _quad(bm, ext0[k], ext1[k], ext1[k + 1], ext0[k + 1])
    if grosor > 0:
        in0, in1 = anillo(ri, x0), anillo(ri, x1)
        for k in range(seg):
            _quad(bm, in1[k], in0[k], in0[k + 1], in1[k + 1])
        if tapas:
            for k in range(seg):
                _quad(bm, ext0[k + 1], ext0[k], in0[k], in0[k + 1])
                _quad(bm, ext1[k], ext1[k + 1], in1[k + 1], in1[k])
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    ob = _objeto(nombre, bm, mat, suave=True)
    if mat_in is not None:
        ob.data.materials.append(mat_in)
    if caps:
        if grosor > 0:
            _cap(x0, x1, zc + ri, zc + R, y=yc)
            _cap(x0, x1, zc - R, zc - ri, y=yc)
        else:
            _cap(x0, x1, zc - R, zc + R, y=yc)
    return ob


def _semi_disco(nombre, x, zc, R, esp, mat, seg=40):
    """Placa semicircular (mamparo) de espesor `esp` en x; su cara de corte es un rectángulo negro."""
    bm = bmesh.new()
    c0 = [bm.verts.new((x - esp / 2, R * math.sin(math.pi * k / seg), zc + R * math.cos(math.pi * k / seg))) for k in range(seg + 1)]
    c1 = [bm.verts.new((x + esp / 2, R * math.sin(math.pi * k / seg), zc + R * math.cos(math.pi * k / seg))) for k in range(seg + 1)]
    o0, o1 = bm.verts.new((x - esp / 2, 0, zc)), bm.verts.new((x + esp / 2, 0, zc))
    for k in range(seg):
        _quad(bm, c0[k], c1[k], c1[k + 1], c0[k + 1])
        bm.faces.new((o0, c0[k + 1], c0[k]))
        bm.faces.new((o1, c1[k], c1[k + 1]))
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    ob = _objeto(nombre, bm, mat, suave=True)
    _cap(x - esp / 2, x + esp / 2, zc - R, zc + R)
    return ob


def cortar(obj_o_coleccion, plano="Y", pos=0.0, relleno="#0A0A0A", contorno="#FFFFFF", grosor_contorno=0.005):
    """Corte genérico de una malla cerrada con Booleano EXACT: cara de relleno plana + contorno (casco invertido blanco).
    Para mallas abiertas o muy densas usa los semi-tubos del kit (corte explícito), que no necesitan Booleano."""
    obs = obj_o_coleccion if isinstance(obj_o_coleccion, (list, tuple)) else [obj_o_coleccion]
    neg, blanco = material("corte_relleno_" + relleno, relleno, .9), material("corte_contorno_" + contorno, contorno, .8, emision=.35)
    sal = []
    for ob in obs:
        bpy.context.view_layer.objects.active = ob
        caja = bpy.data.objects.new("_cortador", bpy.data.meshes.new("_cortador"))
        _enlazar(caja)
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1000.0)
        bmesh.ops.translate(bm, verts=bm.verts, vec=(0, pos - 500.0, 0) if plano == "Y" else (0, 0, pos - 500.0))
        bm.to_mesh(caja.data)
        bm.free()
        caja.data.materials.append(neg)
        caja.hide_render = True
        hull = ob.copy()
        hull.data = ob.data.copy()
        _enlazar(hull)
        hull.scale = tuple(s * (1 + grosor_contorno) for s in ob.scale)
        hull.data.materials.clear()
        hull.data.materials.append(blanco)
        for tgt in (ob, hull):
            md = tgt.modifiers.new("Corte", "BOOLEAN")
            md.operation, md.solver, md.object = "DIFFERENCE", "EXACT", caja
            md.material_mode = "TRANSFER" if hasattr(md, "material_mode") else None
        sal += [ob, hull]
    return sal


def animar_corte(obj, u0=0.0, u1=1.0, desde=-10.0, hasta=10.0):
    """Revela el corte deslizando el plano: anima el objeto cortador (`_cortador`) en y."""
    for md in getattr(obj, "modifiers", []):
        if md.type == "BOOLEAN" and md.object is not None:
            clave(md.object, "location", (0, desde, 0), u0)
            clave(md.object, "location", (0, hasta, 0), u1)
            lineal(md.object)


# ------------------------------------------------------------------ construcciones: túnel, tuneladora, tuberías, agua
def tunel(t, zc, R, x0, x1, x_cola, grosor=.38, anillo=1.5):
    """Túnel en la roca de x0 a x1: excava la cavidad (frente de excavación en x1) y coloca el revestimiento de dovelas
    de hormigón de x0 a x_cola (anillos con junta; cara de corte negra con contorno blanco)."""
    tocadas = excavar(t, x0 - 1, x1, zc, R, "Tunel")
    hormigon = mat_hormigon()
    anillos, x = [], x0
    while x + anillo <= x_cola + 1e-6:
        anillos.append(_semi_tubo(f"Anillo_{len(anillos)}", x + .02, x + anillo - .02, zc, R - .02, grosor, hormigon, hormigon, seg=28))
        x += anillo
    return {"anillos": anillos, "x_fin_revestimiento": x, "capas_excavadas": tocadas}


def mat_hormigon():
    """Hormigón (v1): paneles de encofrado con juntas, poros oscuros, manchas de humedad que gotean y óxido en las juntas."""
    m, existia = _mat_o_nuevo("hormigon")
    if existia:
        return m
    nt = _nodos(m)
    bs, out = _principled(nt, hexa("#B9B6AF"), .85)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    ruido = _ruido(nt, 14, 12, .6)
    nt.links.new(mp.outputs["Vector"], ruido.inputs["Vector"])
    rampa = _ramp(nt, "#B1AEA6", "#E2DED4")
    nt.links.new(ruido.outputs["Fac"], rampa.inputs["Fac"])
    color = rampa.outputs["Color"]
    # poros: celdas pequeñas oscuras
    vo = nt.nodes.new("ShaderNodeTexVoronoi")
    vo.inputs["Scale"].default_value = 70.0
    nt.links.new(mp.outputs["Vector"], vo.inputs["Vector"])
    poros = nt.nodes.new("ShaderNodeMapRange")
    poros.inputs["From Min"].default_value, poros.inputs["From Max"].default_value = .05, .16
    poros.clamp = True
    poros.inputs["To Min"].default_value, poros.inputs["To Max"].default_value = .62, 1.0
    nt.links.new(vo.outputs["Distance"], poros.inputs["Value"])
    gp = nt.nodes.new("ShaderNodeCombineColor")
    for k in ("Red", "Green", "Blue"):
        nt.links.new(poros.outputs["Result"], gp.inputs[k])
    color = _mezcla(nt, "MULTIPLY", .8, color, gp.outputs["Color"])
    # manchas de humedad en vetas verticales
    mp2 = nt.nodes.new("ShaderNodeMapping")
    mp2.inputs["Scale"].default_value = (3.0, 3.0, .35)
    nt.links.new(tc.outputs["Object"], mp2.inputs["Vector"])
    nz2 = _ruido(nt, 1.6, 8, .65)
    nt.links.new(mp2.outputs["Vector"], nz2.inputs["Vector"])
    hum = _ramp(nt, "#8E8B84", "#FFFFFF", (.38, .68))
    nt.links.new(nz2.outputs["Fac"], hum.inputs["Fac"])
    color = _mezcla(nt, "MULTIPLY", .85, color, hum.outputs["Color"])
    # juntas de encofrado cada ~1,3 m en x y 0,9 m en z, con óxido
    br = nt.nodes.new("ShaderNodeTexBrick")
    for clave_, v in (("Scale", 1.0), ("Mortar Size", .008), ("Mortar Smooth", .2), ("Brick Width", 1.5), ("Row Height", 1.5),
                      ("Color1", (1, 1, 1, 1)), ("Color2", (1, 1, 1, 1)), ("Mortar", (.3, .27, .24, 1))):
        br.inputs[clave_].default_value = v
    br.offset = 0.0
    nt.links.new(tc.outputs["Object"], br.inputs["Vector"])
    color = _mezcla(nt, "MULTIPLY", 1.0, color, br.outputs["Color"])
    nt.links.new(color, bs.inputs["Base Color"])
    _bump(nt, bs, ruido.outputs["Fac"], .35)
    return m


def _caja(nombre, cen, dim, mat, bisel=0.0):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    esc, pos = Vector(dim), Vector(cen)
    for v in bm.verts:
        v.co = Vector(c * e + p for c, e, p in zip(v.co, esc, pos))
    ob = _objeto(nombre, bm, mat)
    if bisel:
        md = ob.modifiers.new("b", "BEVEL")
        md.width, md.segments = bisel, 2
    return ob


def _caja_cortada(nombre, x0, x1, z0, z1, y1, mat):
    """Caja que cruza la cara de corte: de y = 0 a y1, con su cara frontal negra y contorno blanco."""
    ob = _caja(nombre, ((x0 + x1) / 2, y1 / 2, (z0 + z1) / 2), (x1 - x0, y1, z1 - z0), mat)
    _cap(x0, x1, z0, z1)
    return ob


def _cil(nombre, cen, r, largo, eje, mat, seg=24, r2=None):
    """Cilindro/cono con su origen en el centro `cen` (así rota y escala sobre sí mismo)."""
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r, radius2=r if r2 is None else r2, depth=largo)
    rot = {"x": (0, math.pi / 2, 0), "y": (math.pi / 2, 0, 0), "z": (0, 0, 0)}[eje]
    bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0), matrix=__import__("mathutils").Euler(rot).to_matrix())
    ob = _objeto(nombre, bm, mat, suave=True)
    ob.location = cen
    return ob


def tuneladora(x_frente, zc, R, avance=0.0, u0=0.0, u1=1.0, giro=True, x_ini=-22.0):
    """Tuneladora cortada por la mitad: cabeza con discos de acero (gira), escudo, cola y tren de apoyo.
    La cara de corte es negra con contorno blanco y el interior (motores, cilindros, cinta, erector) queda a la vista.
    `avance` (m) la desplaza hacia +x durante el plano. Devuelve la lista de objetos y el pivote animado."""
    naranja, acero, azul = _pintura("tbm_naranja", "#E5731F"), _acero("tbm_acero", "#6C7077"), _pintura("tbm_azul", "#2D5FA8", "#5A6068")
    amar, gris = _pintura("tbm_amarillo", "#F2C500", "#7A746A"), _acero("tbm_gris", "#9AA0A6", .4)
    piv = bpy.data.objects.new("TBM_pivote", None)
    _enlazar(piv)
    piv.location = (0, 0, 0)
    partes = []
    r = R - .10
    # cabeza de corte: placa gruesa (cara negra) + discos de corte y dientes delante
    cab = _semi_disco("TBM_cabeza", x_frente - .55, zc, r, 1.1, acero)
    partes.append(cab)
    discos = []
    for anillo_r, nd in ((.5, 3), (1.3, 6), (2.1, 8), (2.9, 11), (3.6, 13)):
        if anillo_r > r - .15:
            continue
        for k in range(nd):
            ang = math.pi * (k + .5) / nd if nd > 1 else math.pi / 2
            yy, zz = anillo_r * math.sin(ang), zc + anillo_r * math.cos(ang)
            if yy < .12 and nd > 1:
                continue
            d = _cil(f"TBM_disco_{anillo_r}_{k}", (x_frente + .12, yy, zz), .34, .30, "x", _acero("tbm_disco", "#D5DADF", .22), seg=16)
            discos.append(d)
            buje = _cil(f"TBM_buje_{anillo_r}_{k}", (x_frente + .30, yy, zz), .13, .18, "x", _acero("tbm_buje", "#2A2C30", .5), seg=12)
            buje.parent = None
            discos.append(buje)
    partes += discos
    # escudo
    xs0, xs1 = x_frente - 1.1 - 4.2, x_frente - 1.1
    escudo = _semi_tubo("TBM_escudo", xs0, xs1, zc, r, .26, naranja, acero)
    partes.append(escudo)
    # cola
    xc0, xc1 = xs0 - 3.0, xs0
    cola = _semi_tubo("TBM_cola", xc0, xc1, zc, r - .12, .22, naranja, acero)
    partes.append(cola)
    # interior visible (todo en y > 0 para no cruzar la cara de corte)
    for k in range(7):                                # cilindros de empuje amarillos en corona
        ang = math.pi * (k + .5) / 7
        yy, zz = (r - .55) * math.sin(ang), zc + (r - .55) * math.cos(ang)
        if yy > .35:
            partes.append(_cil(f"TBM_empuje_{k}", ((xs0 + xs1) / 2, yy, zz), .13, 3.6, "x", amar, seg=12))
    for k, (yy, zz) in enumerate(((1.2, zc + 1.2), (1.2, zc - .4), (2.2, zc + .4))):          # motores azules
        partes.append(_cil(f"TBM_motor_{k}", (x_frente - 1.9, yy, zz), .55, 1.3, "x", azul, seg=20))
    partes.append(_cil("TBM_erector_brazo", (xc0 + 1.4, .9, zc + r - 1.5), .09, 2.2, "z", gris, seg=10))
    partes.append(_caja("TBM_erector_base", (xc0 + 1.4, .9, zc + r - 2.7), (.6, .4, .3), amar))
    # cabina
    partes.append(_caja("TBM_cabina", (xc0 + 2.0, 1.6, zc - r + 1.6), (1.4, 1.2, 1.4), _m("tbm_cabina", "#D9DEE3", .4)))
    partes.append(_caja("TBM_cabina_vidrio", (xc0 + 2.0, 1.0, zc - r + 1.7), (1.0, .05, .7), _m("vidrio_azul", "#8FC6E8", .1)))
    # suelo interior y tren de apoyo (pórticos)
    piso = zc - r + .55
    partes.append(_caja_cortada("TBM_cubierta", x_ini, x_frente - 1.1, piso - .09, piso + .09, 3.5, gris))
    for k in range(3):
        xp = xc0 - 2.6 - k * 4.2
        partes.append(_caja(f"TBM_portico_{k}", (xp, 1.6, zc + .1), (.35, .35, r * 1.5), naranja))
        partes.append(_caja(f"TBM_traviesa_{k}", (xp, 1.6, zc + r - .9), (.35, 3.0, .3), naranja))
        partes.append(_caja(f"TBM_cuadro_{k}", (xp + .8, 1.4, piso + .9), (.9, .9, 1.6), azul))
    # cinta transportadora: de la cabeza hacia atrás, con escombros que avanzan
    cinta = cinta_transportadora(x_frente - 1.8, xc0 - 14.0, zc - 1.5, 2.2, y=.6, u0=u0, u1=u1)
    partes += cinta
    partes += _detalles_tbm(x_frente, zc, r, xs0, xs1, xc0, piso, x_ini)
    # escombros delante de la cabeza
    random.seed(11)
    bm = bmesh.new()
    for _ in range(26):
        m = bmesh.ops.create_icosphere(bm, subdivisions=1, radius=random.uniform(.12, .4))
        dx, dz = random.uniform(.2, 1.3), random.uniform(zc - r + .1, zc - r + .9)
        for v in m["verts"]:
            v.co += Vector((x_frente + dx, random.uniform(.2, 2.5), dz))
    partes.append(_objeto("TBM_escombros", bm, mat_clasto(), suave=True))
    for o in partes:
        if o.parent is None:
            o.parent = piv
    if avance:
        clave(piv, "location", (0, 0, 0), u0)
        clave(piv, "location", (avance, 0, 0), u1)
        lineal(piv)
    if giro:                                                # el giro se ve en los discos: cada uno rota sobre su eje
        for d in discos:
            d.rotation_mode = "XYZ"
            clave(d, "rotation_euler", (0, 0, 0), u0, 0)
            clave(d, "rotation_euler", (math.tau * max(2, segundos()), 0, 0), u1, 0)
            lineal(d)
    return partes, piv


def _detalles_tbm(x_frente, zc, r, xs0, xs1, xc0, piso, x_ini):
    """Pernos en las bridas, carriles con traviesas en el piso, tubería de servicio y luminarias a lo largo del túnel."""
    acero_osc = _acero("tbm_perno", "#3C3F44", .45)
    bm = bmesh.new()
    for xb in (x_frente - 1.12, xs0, xs0 - 3.0 + .02):
        rb = r - .02
        for k in range(34):
            ang = math.pi * (k + .5) / 34
            yy, zz = rb * math.sin(ang), zc + rb * math.cos(ang)
            if yy < .15:
                continue
            c = bmesh.ops.create_cone(bm, cap_ends=True, segments=8, radius1=.085, radius2=.085, depth=.10)
            for v in c["verts"]:
                v.co = Vector((v.co.z + xb, v.co.y * 1.0 + yy - .06 * math.sin(ang) * 0, v.co.x + zz))
    partes = [_objeto("TBM_pernos", bm, acero_osc, suave=True)]
    # carriles y traviesas
    bm = bmesh.new()
    x = x_ini
    while x < x_frente - 1.6:
        _bm_caja(bm, (x, 1.6, piso + .115), (.16, 2.6, .05))
        x += .75
    partes.append(_objeto("TBM_traviesas", bm, _m("traviesa", "#6B5A48", .9), suave=False))
    for yy in (.65, 2.45):
        partes.append(_caja(f"TBM_carril_{yy}", ((x_ini + x_frente - 1.6) / 2, yy, piso + .15), (x_frente - 1.6 - x_ini, .07, .06), _acero("carril", "#7B7F85", .38)))
    # tubería de servicio y ducto de ventilación pegados al revestimiento (radio interior ~3,6 m), solo en la zona revestida
    def en_pared(grados, dist):
        a_ = math.radians(grados)
        return dist * math.sin(a_), zc + dist * math.cos(a_)
    ducto = (1.55, zc + 2.55)
    largo, cx = (xc0 - x_ini) + 1.0, (x_ini + xc0) / 2 - .5
    partes.append(_cil("TBM_ducto", (cx, ducto[0], ducto[1]), .46, largo, "x", _acero("tbm_ducto", "#C9CED3", .5), seg=20))
    for nm, grados, rad, col in (("tubo_aire", 52, .10, "#D9A21B"), ("tubo_agua", 60, .09, "#3A7BC4"), ("cable", 68, .06, "#222428")):
        yy, zz = en_pared(grados, 3.36)
        partes.append(_cil(f"TBM_{nm}", (cx, yy, zz), rad, largo, "x", _m(f"tbm_{nm}", col, .45, .1), seg=12))
    luz = _m("luminaria", "#FFF6DC", .3, emision=14.0)         # luminarias: barras emisivas cada 3 m
    yl, zl = en_pared(24, 3.4)
    for k in range(int((xc0 - x_ini) // 3)):
        partes.append(_caja(f"TBM_lampara_{k}", (xc0 - 1.5 - k * 3.0, yl, zl), (1.2, .12, .08), luz))
    return partes


def _bm_caja(bm, cen, dim):
    cubo = bmesh.ops.create_cube(bm, size=1.0)
    ancho, largo, alto = dim
    for vert in cubo["verts"]:
        x, y, z = vert.co
        vert.co = Vector((cen[0] + x * ancho, cen[1] + y * largo, cen[2] + z * alto))


def cinta_transportadora(x0, x1, z, ancho, y=.6, u0=0.0, u1=1.0):
    """Cinta con textura animada y escombros que se desplazan hacia atrás (-x)."""
    m = bpy.data.materials.get("cinta")
    if m is None:
        m = bpy.data.materials.new("cinta")
        nt = _nodos(m)
        bs, out = _principled(nt, hexa("#1B1C1F"), .9)
        tc = nt.nodes.new("ShaderNodeTexCoord")
        mp = nt.nodes.new("ShaderNodeMapping")
        nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
        wv = nt.nodes.new("ShaderNodeTexWave")
        wv.inputs["Scale"].default_value, wv.inputs["Distortion"].default_value = 3.0, 0
        mp.inputs["Scale"].default_value = (1, 0, 0)
        nt.links.new(mp.outputs["Vector"], wv.inputs["Vector"])
        r = _ramp(nt, "#15161A", "#3A3C42", (.45, .55))
        nt.links.new(wv.outputs["Color"], r.inputs["Fac"])
        nt.links.new(r.outputs["Color"], bs.inputs["Base Color"])
        mp.inputs["Location"].default_value = (0, 0, 0)
        mp.inputs["Location"].keyframe_insert("default_value", frame=f(u0))
        mp.inputs["Location"].default_value = (-8, 0, 0)
        mp.inputs["Location"].keyframe_insert("default_value", frame=f(u1))
        lineal(nt)
    largo = abs(x1 - x0)
    cx = (x0 + x1) / 2
    banda = _caja("Cinta_banda", (cx, y, z), (largo, ancho * .8, .12), m)
    lat = _m("cinta_estructura", "#F2C500", .5)
    patas = [_caja(f"Cinta_lat_{s}", (cx, y + s * ancho * .45, z - .05), (largo, .08, .26), lat) for s in (-1, 1)] if y > ancho else \
            [_caja("Cinta_lat_fondo", (cx, y + ancho * .45, z - .05), (largo, .08, .26), lat)]
    escombros = []
    random.seed(5)
    clasto = mat_clasto()
    for k in range(26):
        xx = x0 - (k / 26) * largo
        bm = bmesh.new()
        r_ = random.uniform(.2, .42)
        mm = bmesh.ops.create_icosphere(bm, subdivisions=2, radius=r_)
        for v in mm["verts"]:
            v.co.z *= .7
            v.co *= random.uniform(.82, 1.14)
        ob = _objeto(f"Escombro_{k}", bm, clasto, suave=True)
        ob.location = (xx, y + random.uniform(-ancho * .25, ancho * .25), z + .2)
        # recorre -x con la cinta; envuelve para repetir
        dx = (u1 - u0) * segundos() * 2.0
        clave(ob, "location", (xx, ob.location.y, z + .14), u0)
        clave(ob, "location", (xx - dx, ob.location.y, z + .14), u1)
        lineal(ob)
        escombros.append(ob)
    return [banda] + patas + escombros


def agua_subterranea(x0, x1, z0, z1, y=-.07, u0=0.0, u1=1.0):
    """Bolsa de agua subterránea: losa translúcida azul con vetas de corriente animadas, delante de la cara de la grava."""
    m = bpy.data.materials.get("agua_sub")
    if m is None:
        m = bpy.data.materials.new("agua_sub")
        nt = _nodos(m)
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        pr = nt.nodes.new("ShaderNodeBsdfPrincipled")
        pr.inputs["Base Color"].default_value = hexa("#2F9AE8")
        pr.inputs["Roughness"].default_value = .08
        pr.inputs["Emission Color"].default_value = hexa("#7FD0FF")
        tr = nt.nodes.new("ShaderNodeBsdfTransparent")
        tc = nt.nodes.new("ShaderNodeTexCoord")
        mp = nt.nodes.new("ShaderNodeMapping")
        mp.inputs["Scale"].default_value = (.18, 1, 1.0)
        nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
        wv = nt.nodes.new("ShaderNodeTexWave")
        wv.wave_profile = "SIN"
        wv.inputs["Scale"].default_value, wv.inputs["Distortion"].default_value, wv.inputs["Detail"].default_value = 2.0, 2.2, 1.0
        nt.links.new(mp.outputs["Vector"], wv.inputs["Vector"])
        r = _ramp(nt, "#FFFFFF", "#FFFFFF", (0.0, 1.0))
        r.color_ramp.elements[0].color = (0, 0, 0, 1)
        r.color_ramp.elements[0].position, r.color_ramp.elements[1].position = .35, .9
        nt.links.new(wv.outputs["Fac"], r.inputs["Fac"])
        mul = nt.nodes.new("ShaderNodeMath")
        mul.operation, mul.inputs[1].default_value = "MULTIPLY", .4
        nt.links.new(r.outputs["Color"], mul.inputs[0])
        nt.links.new(mul.outputs["Value"], pr.inputs["Emission Strength"])
        mx = nt.nodes.new("ShaderNodeMixShader")
        mx.inputs["Fac"].default_value = .82
        nt.links.new(tr.outputs["BSDF"], mx.inputs[1])
        nt.links.new(pr.outputs["BSDF"], mx.inputs[2])
        nt.links.new(mx.outputs["Shader"], out.inputs["Surface"])
        mp.inputs["Location"].default_value = (0, 0, 0)
        mp.inputs["Location"].keyframe_insert("default_value", frame=f(u0))
        mp.inputs["Location"].default_value = (-6, 0, 0)
        mp.inputs["Location"].keyframe_insert("default_value", frame=f(u1))
        lineal(nt)
    ob = _caja("Agua_subterranea", ((x0 + x1) / 2, y, (z0 + z1) / 2), (x1 - x0, .10, z1 - z0), m, bisel=.04)
    return ob


def tuberia_corte(x, z, R, tipo="agua", y=-.34, largo=.2):
    """Tubería vista de frente (eje en y): aro con el borde saliendo de la cara, interior oscuro u agua."""
    col = {"agua": "#3B84C4", "gas": "#F2C500", "cloaca": "#B9B4AA", "cable": "#E0702A"}[tipo]
    mt = _m(f"tuberia_{tipo}", col, .5, .1 if tipo != "cloaca" else 0)
    bm = bmesh.new()
    seg, ri = 36, R * .82
    a0 = [bm.verts.new((x + R * math.cos(math.tau * k / seg), y, z + R * math.sin(math.tau * k / seg))) for k in range(seg)]
    a1 = [bm.verts.new((x + R * math.cos(math.tau * k / seg), y + largo, z + R * math.sin(math.tau * k / seg))) for k in range(seg)]
    b0 = [bm.verts.new((x + ri * math.cos(math.tau * k / seg), y, z + ri * math.sin(math.tau * k / seg))) for k in range(seg)]
    b1 = [bm.verts.new((x + ri * math.cos(math.tau * k / seg), y + largo, z + ri * math.sin(math.tau * k / seg))) for k in range(seg)]
    for k in range(seg):
        j = (k + 1) % seg
        _quad(bm, a0[k], a0[j], a1[j], a1[k])
        _quad(bm, b1[k], b1[j], b0[j], b0[k])
        _quad(bm, b0[k], b0[j], a0[j], a0[k])
    ob = _objeto(f"Tuberia_{tipo}", bm, mt, suave=True)
    interior = _m("tuberia_interior_agua", "#2A78B8", .1, emision=.4) if tipo == "agua" else _m("tuberia_interior", "#0C0C0E", .9)
    disco = _cil(f"Tuberia_fondo_{tipo}", (x, y + largo + .02, z), ri, .02, "y", interior, seg=24)
    return [ob, disco]


def tuberia_larga(x0, x1, z, R, tipo="agua", costillas=True, u0=0.0, u1=1.0):
    """Tubería con el eje en el plano de corte: medio tubo con costillas, interior a la vista y agua corriendo."""
    col = {"agua": "#3B84C4", "gas": "#F2C500", "cloaca": "#B9B4AA", "cable": "#E0702A"}[tipo]
    mt = _m(f"tuberia_{tipo}", col, .45, .1)
    flujo_m = mat_flujo("#52B6F5" if tipo == "agua" else "#E6E2D0", u0, u1)
    ob = _semi_tubo(f"TuberiaL_{tipo}", x0, x1, z, R, .10, mt, flujo_m, seg=28)
    obs = [ob]
    if costillas:
        n = int((x1 - x0) / (R * 1.4))
        for k in range(n):
            xx = x0 + (k + .5) * (x1 - x0) / n
            obs.append(_semi_tubo(f"Costilla_{k}", xx - .06, xx + .06, z, R + .06, 0, mt, caps=False, seg=20))
    return obs


def mat_flujo(color, u0=0.0, u1=1.0, nombre=None):
    nombre = nombre or f"flujo_{color}"
    m = bpy.data.materials.get(nombre)
    if m:
        return m
    m = bpy.data.materials.new(nombre)
    nt = _nodos(m)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bs = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bs.inputs["Base Color"].default_value = hexa(color)
    bs.inputs["Roughness"].default_value = .15
    bs.inputs["Emission Color"].default_value = hexa(color)
    bs.inputs["Emission Strength"].default_value = .3
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (.6, 1, 4)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    nz = _ruido(nt, 3, 4)
    nt.links.new(mp.outputs["Vector"], nz.inputs["Vector"])
    _bump(nt, bs, nz.outputs["Fac"], .6)
    nt.links.new(bs.outputs["BSDF"], out.inputs["Surface"])
    mp.inputs["Location"].default_value = (0, 0, 0)
    mp.inputs["Location"].keyframe_insert("default_value", frame=f(u0))
    mp.inputs["Location"].default_value = (-5, 0, 0)
    mp.inputs["Location"].keyframe_insert("default_value", frame=f(u1))
    lineal(nt)
    return m


# ------------------------------------------------------------------ ciudad en superficie
def mat_ventanas(color_muro="#D8D2C6", color_vidrio="#5B8DB8", nombre=None):
    nombre = nombre or f"ventanas_{color_muro}"
    m = bpy.data.materials.get(nombre)
    if m:
        return m
    m = bpy.data.materials.new(nombre)
    nt = _nodos(m)
    bs, out = _principled(nt, hexa(color_muro), .6)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (.42, .22, 1.0)
    mp.inputs["Rotation"].default_value = (math.pi / 2, 0, 0)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    # ventana = celda clara de una malla; el muro es el resto
    wv = nt.nodes.new("ShaderNodeTexBrick")
    ajustes_malla = {"Scale": 1.0, "Mortar Size": .22, "Mortar Smooth": .02, "Brick Width": 1.0, "Row Height": 1.0,
                     "Color1": hexa(color_vidrio), "Color2": hexa(color_vidrio), "Mortar": hexa(color_muro)}
    for clave, valor in ajustes_malla.items():
        wv.inputs[clave].default_value = valor
    wv.offset = 0.0
    nt.links.new(mp.outputs["Vector"], wv.inputs["Vector"])
    nt.links.new(wv.outputs["Color"], bs.inputs["Base Color"])
    inv = nt.nodes.new("ShaderNodeMath")
    inv.operation, inv.inputs[1].default_value = "SUBTRACT", 1.0
    inv.inputs[0].default_value = 1.0
    nt.links.new(wv.outputs["Fac"], inv.inputs[1])
    nt.links.new(inv.outputs["Value"], bs.inputs["Metallic"])        # el vidrio refleja; el muro no
    return m


def edificio(x, y, ancho, prof, alto, color="#D8D2C6", vidrio="#5B8DB8", z=0.0):
    ob = _caja(f"Edificio_{x:.0f}_{y:.0f}", (x, y, z + alto / 2), (ancho, prof, alto), mat_ventanas(color, vidrio), bisel=.05)
    ob.data.update()
    return ob


def coche(x, y, color="#D43F3A", z=0.0, escala=1.0, x_fin=None, u0=0.0, u1=1.0, sentido=1):
    """Coche de cajas biseladas con ruedas; si hay `x_fin` cruza la imagen durante el plano."""
    cuerpo, vidrio, goma = _m(f"coche_{color}", color, .3, .3), _m("coche_vidrio", "#223244", .05), _m("goma", "#141414", .9)
    raiz = bpy.data.objects.new("Coche", None)
    _enlazar(raiz)
    s = escala
    piezas = [_caja("carro", (0, 0, .62 * s), (4.2 * s, 1.8 * s, .75 * s), cuerpo, .12 * s),
              _caja("cabina", (-.15 * s, 0, 1.2 * s), (2.3 * s, 1.55 * s, .6 * s), vidrio, .15 * s)]
    for dx in (-1.35, 1.35):
        for dy in (-.9, .9):
            piezas.append(_cil("rueda", (dx * s, dy * s, .38 * s), .38 * s, .28 * s, "y", goma, seg=14))
    for p in piezas:
        p.parent = raiz
    raiz.location = (x, y, z)
    if sentido < 0:
        raiz.rotation_euler = (0, 0, math.pi)
    if x_fin is not None:
        clave(raiz, "location", (x, y, z), u0)
        clave(raiz, "location", (x_fin, y, z), u1)
        lineal(raiz)
    return raiz


def arbol(x, y, h=5.0):
    """Tronco con ramas y copa de varias masas de hojas con color propio por objeto."""
    random.seed(int(x * 7 + y * 13) % 997)
    tr = _cil("tronco", (x, y, h * .25), .22, h * .5, "z", _m("tronco", "#5B4030", .9), seg=8)
    hoja = _mat_hoja()
    cp = bmesh.new()
    for k in range(7):
        ang = k * 2.4
        dx, dy = math.cos(ang) * h * .16 * (k > 0), math.sin(ang) * h * .16 * (k > 0)
        dz = h * (.66 + .06 * (k % 3)) + (h * .12 if k == 0 else 0)
        mm = bmesh.ops.create_icosphere(cp, subdivisions=3, radius=h * random.uniform(.17, .24))
        for v in mm["verts"]:
            n = noise.noise(Vector((v.co.x * 3 + k, v.co.y * 3, v.co.z * 3))) * h * .035
            v.co = Vector((v.co.x * 1.0 + x + dx, v.co.y + y + dy, v.co.z * .85 + dz)) + v.co.normalized() * n
    ob = _objeto("copa", cp, hoja, suave=True)
    return [tr, ob]


def _mat_hoja():
    m, existia = _mat_o_nuevo("hoja")
    if existia:
        return m
    nt = _nodos(m)
    bs, out = _principled(nt, hexa("#3F8F32"), .7)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nz = _ruido(nt, 6, 8, .6)
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    oi = nt.nodes.new("ShaderNodeObjectInfo")
    r = _ramp(nt, "#2F6E26", "#7FBF45")
    nt.links.new(nz.outputs["Fac"], r.inputs["Fac"])
    nt.links.new(r.outputs["Color"], bs.inputs["Base Color"])
    _bump(nt, bs, nz.outputs["Fac"], .5)
    return m


def farola(x, y, h=7.0):
    pos = _cil("poste", (x, y, h / 2), .09, h, "z", _m("poste", "#5A5F66", .5, .7), seg=8)
    cab = _caja("farol", (x + .5, y, h), (1.1, .3, .15), _m("farol", "#FFF2C8", .4, emision=3.0))
    return [pos, cab]


def avenida(x0=-60, x1=60, y_acera=2.2, y_calzada=(2.2, 13.2), y_fondo=26.0):
    """Superficie de la ciudad: acera junto al corte, calzada con líneas y acera del fondo, y pasto lejano."""
    cal0, cal1 = y_calzada
    sup = bpy.data.materials.new("superficie_acera")
    ac = _m("acera", "#C9C5BC", .85)
    asf = mat_suelo("asfalto", "#3A3C40", "#55575C", 1.0, "asfalto_superficie")
    pasto = _m("pasto", "#6FA84A", .9)
    _caja("Acera_frente", ((x0 + x1) / 2, y_acera / 2, .06), (x1 - x0, y_acera, .12), ac)
    _caja("Calzada", ((x0 + x1) / 2, (cal0 + cal1) / 2, .035), (x1 - x0, cal1 - cal0, .07), asf)
    _caja("Acera_fondo", ((x0 + x1) / 2, (cal1 + y_fondo) / 2, .06), (x1 - x0, y_fondo - cal1, .12), ac)
    blanca = _m("linea_vial", "#F5F5F0", .6)
    xs = x0
    while xs < x1:
        _caja("raya", (xs + 1.5, (cal0 + cal1) / 2, .08), (3.0, .22, .02), blanca)
        xs += 6.0
    _caja("Cesped", ((x0 + x1) / 2, y_fondo + 20, .05), (x1 - x0, 40, .1), pasto)


def ciudad(semilla=4, x0=-60, x1=60, y0=28.0):
    """Edificios a lo largo del fondo con alturas distintas, árboles y farolas."""
    random.seed(semilla)
    paleta = ["#D8D2C6", "#C9BFAE", "#E6DCCB", "#BFC5C9", "#D2B8A3", "#A8B4BD"]
    x = x0
    while x < x1:
        w = random.uniform(8, 15)
        edificio(x + w / 2, y0 + random.uniform(0, 5), w, random.uniform(9, 14), random.uniform(14, 52),
                 random.choice(paleta), random.choice(["#5B8DB8", "#6C9CC4", "#4F7FA6"]))
        x += w + random.uniform(.6, 2.5)
    for k in range(10):
        arbol(x0 + 6 + k * (x1 - x0) / 10, 15.2, random.uniform(4.2, 6.2))
        farola(x0 + 3 + k * (x1 - x0) / 10, 2.6)


# ------------------------------------------------------------------ operarios
def operario(loc=(0, 0, 0), escala=1.0, oficio="parado", u0=0.0, u1=1.0, rot_z=0.0, nombre="Operario", camisa="#FF7A00"):
    """Operario completo: botas, pantalón, chaleco naranja con bandas, camisa, casco blanco/amarillo, manos. Cadera, hombros y
    cadera articulados: el oficio anima ciclos de 24-48 cuadros (biblioteca propia, sin Mixamo)."""
    piel, chal, casco = _m("piel", "#E2B48C", .6), _m(f"chaleco_{camisa}", camisa, .6), _m("casco", "#FFD21F", .4)
    pant, bota, banda = _m("pantalon", "#243B57", .8), _m("bota", "#2A2018", .8), _m("banda_reflect", "#E8F0F4", .3, emision=.6)
    raiz = bpy.data.objects.new(nombre, None)
    _enlazar(raiz)
    s = escala
    raiz.location, raiz.rotation_euler = loc, (0, 0, rot_z)
    cad = bpy.data.objects.new(nombre + "_cadera", None)
    _enlazar(cad)
    cad.parent, cad.location = raiz, (0, 0, .95 * s)

    def pieza(ob, padre, pos, rot=(0, 0, 0)):
        ob.parent = padre
        ob.matrix_parent_inverse = padre.matrix_world.inverted()
        ob.location = pos
        ob.rotation_euler = rot
        return ob

    def pivote(nm, padre, pos):
        p = bpy.data.objects.new(nombre + "_" + nm, None)
        _enlazar(p)
        p.parent = padre
        p.location = pos
        return p

    torso = _caja(nombre + "_torso", (0, 0, .3 * s), (.42 * s, .24 * s, .62 * s), chal, .05 * s)
    torso.parent = cad
    for dz in (.16, .38):
        b = _caja(nombre + "_banda", (0, -.125 * s, dz * s), (.43 * s, .01 * s, .05 * s), banda)
        b.parent = cad
    cab = _cil(nombre + "_cabeza", (0, 0, .78 * s), .105 * s, .21 * s, "z", piel, seg=14)
    cab.parent = cad
    cs = _cil(nombre + "_casco", (0, 0, .87 * s), .125 * s, .13 * s, "z", casco, seg=14)
    cs.parent = cad
    ala = _caja(nombre + "_visera", (0, -.11 * s, .83 * s), (.26 * s, .12 * s, .02 * s), casco)
    ala.parent = cad
    piernas, brazos = [], []
    for lado in (-1, 1):
        pv = pivote(f"pierna{lado}", cad, (lado * .11 * s, 0, 0))
        _cil(nombre + "_muslo", (0, 0, -.45 * s), .075 * s, .9 * s, "z", pant, seg=10).parent = pv
        bt = _caja(nombre + "_bota", (0, -.04 * s, -.93 * s), (.13 * s, .26 * s, .12 * s), bota)
        bt.parent = pv
        piernas.append(pv)
        av = pivote(f"brazo{lado}", cad, (lado * .27 * s, 0, .55 * s))
        _cil(nombre + "_brazo", (0, 0, -.27 * s), .055 * s, .54 * s, "z", chal, seg=10).parent = av
        _cil(nombre + "_mano", (0, 0, -.57 * s), .06 * s, .1 * s, "z", piel, seg=10).parent = av
        brazos.append(av)
    animar_oficio(oficio, raiz, cad, piernas, brazos, u0, u1, s)
    _personas["n"] += 1
    _personas["movimiento"] = "propio"
    return raiz


def _ciclo(ob, prop, valores, u0, u1, ciclos=1):
    """Claves de un ciclo (lista de rotaciones) repetido `ciclos` veces entre u0 y u1."""
    n = len(valores)
    for c in range(ciclos):
        for k, v in enumerate(valores + [valores[0]]):
            u = u0 + (u1 - u0) * (c + k / n) / ciclos
            ob.rotation_euler = v
            ob.keyframe_insert("rotation_euler", frame=f(u))
    lineal(ob)


def animar_oficio(oficio, raiz, cad, piernas, brazos, u0, u1, s):
    """Biblioteca propia de oficios (ciclos de 24-48 cuadros): caminar, palear, cavar, senalar, inspeccionar, llevar_carga,
    operar_maquina, soldar, reaccion_asco, reaccion_sorpresa, parado."""
    d = math.radians
    dur = max(.2, (u1 - u0) * segundos())
    ciclos = max(1, round(dur / 1.1))
    if oficio == "caminar":
        _ciclo(piernas[0], "rotation_euler", [(d(28), 0, 0), (0, 0, 0), (d(-28), 0, 0), (0, 0, 0)], u0, u1, ciclos * 2)
        _ciclo(piernas[1], "rotation_euler", [(d(-28), 0, 0), (0, 0, 0), (d(28), 0, 0), (0, 0, 0)], u0, u1, ciclos * 2)
        _ciclo(brazos[0], "rotation_euler", [(d(-22), 0, 0), (0, 0, 0), (d(22), 0, 0), (0, 0, 0)], u0, u1, ciclos * 2)
        _ciclo(brazos[1], "rotation_euler", [(d(22), 0, 0), (0, 0, 0), (d(-22), 0, 0), (0, 0, 0)], u0, u1, ciclos * 2)
        y0 = raiz.location.y
        clave(raiz, "location", tuple(raiz.location), u0)
        clave(raiz, "location", (raiz.location.x + dur * .9 * math.cos(raiz.rotation_euler.z), y0, raiz.location.z), u1)
        lineal(raiz)
    elif oficio in ("palear", "cavar"):
        _ciclo(cad, "rotation_euler", [(d(18), 0, 0), (d(2), 0, 0), (d(-4), 0, 0), (d(2), 0, 0)], u0, u1, ciclos * 2)
        for b in brazos:
            _ciclo(b, "rotation_euler", [(d(-55), 0, 0), (d(-20), 0, 0), (d(10), 0, 0), (d(-20), 0, 0)], u0, u1, ciclos * 2)
        _herramienta("pala", brazos[1], s)
    elif oficio == "senalar":
        brazos[1].rotation_euler = (d(-5), 0, d(-95))
        brazos[1].keyframe_insert("rotation_euler", frame=f(u0))
        brazos[1].rotation_euler = (d(-12), 0, d(-100))
        brazos[1].keyframe_insert("rotation_euler", frame=f(u1))
        lineal(brazos[1])
    elif oficio == "inspeccionar":
        for b in brazos:
            b.rotation_euler = (d(-70), 0, 0)
            b.keyframe_insert("rotation_euler", frame=f(u0))
            b.rotation_euler = (d(-85), 0, d(8))
            b.keyframe_insert("rotation_euler", frame=f(u1))
            lineal(b)
        cad.rotation_euler = (d(15), 0, 0)
        cad.keyframe_insert("rotation_euler", frame=f(u0))
    elif oficio == "llevar_carga":
        for b in brazos:
            b.rotation_euler = (d(-80), 0, 0)
            b.keyframe_insert("rotation_euler", frame=f(u0))
        _caja("carga", (0, -.38 * s, .4 * s), (.5 * s, .35 * s, .3 * s), _m("carga", "#B5894E", .8)).parent = cad
    elif oficio == "operar_maquina":
        _ciclo(brazos[1], "rotation_euler", [(d(-55), 0, 0), (d(-70), 0, 0), (d(-55), 0, 0)], u0, u1, ciclos)
        brazos[0].rotation_euler = (d(-50), 0, 0)
        brazos[0].keyframe_insert("rotation_euler", frame=f(u0))
    elif oficio == "soldar":
        for b in brazos:
            _ciclo(b, "rotation_euler", [(d(-60), 0, d(4)), (d(-64), 0, d(-4))], u0, u1, ciclos * 3)
    elif oficio == "reaccion_asco":
        brazos[0].rotation_euler = (d(-120), 0, d(20))
        brazos[0].keyframe_insert("rotation_euler", frame=f(u0))
        cad.rotation_euler = (d(-8), 0, 0)
        cad.keyframe_insert("rotation_euler", frame=f(u0))
    elif oficio == "reaccion_sorpresa":
        for b in brazos:
            b.rotation_euler = (d(-20), 0, d(-40 if b is brazos[1] else 40))
            b.keyframe_insert("rotation_euler", frame=f(u0))
    for ob in (cad, raiz):
        lineal(ob)


def _herramienta(tipo, brazo, s):
    mango = _cil("mango", (0, 0, -.55 * s), .02 * s, 1.2 * s, "z", _m("mango", "#8B5A3C", .8), seg=6)
    hoja = _caja("hoja_pala", (0, -.04 * s, -1.15 * s), (.22 * s, .03 * s, .26 * s), _m("acero_pala", "#9BA3AA", .3, .9))
    mango.parent = brazo
    hoja.parent = brazo


def _glbs_humanos():
    d = _shot.get("assets")
    if not d:
        return []
    return sorted(Path(d).glob("*.glb"))


# postura que trae cada figura (índice = orden alfabético de humanos/*.glb) y oficios que le van
HUMANO_PARA = {"senalar": 2, "operar_maquina": 1, "inspeccionar": 1, "caminar": 0, "llevar_carga": 0, "palear": 0, "parado": 0}


def humano_glb(idx, loc, altura, rot_z=0.0, nombre="Operario", espejo=False, u0=0.0, u1=1.0):
    """Figura humana de imagen -> 3D (GLB en `humanos/` del short): se escala a `altura` m, los pies quedan en `loc` y mira a
    la cámara (-y). Mueve el cuerpo con un balanceo suave (peso y respiración) entre u0 y u1. None si no hay GLB."""
    archivos = _glbs_humanos()
    if not archivos:
        return None
    antes = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(archivos[idx % len(archivos)]))
    nuevos = [o for o in bpy.data.objects if o not in antes]
    mallas = [o for o in nuevos if o.type == "MESH"]
    if not mallas:
        for o in nuevos:
            bpy.data.objects.remove(o, do_unlink=True)
        return None
    bpy.context.view_layer.update()
    pts = [o.matrix_world @ Vector(c) for o in mallas for c in o.bound_box]
    z0, z1 = min(p.z for p in pts), max(p.z for p in pts)
    cx, cy = (min(p.x for p in pts) + max(p.x for p in pts)) / 2, (min(p.y for p in pts) + max(p.y for p in pts)) / 2
    raiz = bpy.data.objects.new(nombre, None)
    _enlazar(raiz)
    ajuste = bpy.data.objects.new(nombre + "_ajuste", None)
    _enlazar(ajuste)
    ajuste.parent = raiz
    k = altura / max(.01, z1 - z0)
    ajuste.scale = (-k if espejo else k, k, k)
    ajuste.location = ((cx * k if espejo else -cx * k), -cy * k, -z0 * k)
    for o in nuevos:
        if o.parent is None:
            o.parent = ajuste
    for o in mallas:
        for mt in o.data.materials:
            if mt and mt.use_nodes:
                for nd in mt.node_tree.nodes:
                    if nd.type == "BSDF_PRINCIPLED":
                        nd.inputs["Metallic"].default_value = 0.0
                        nd.inputs["Roughness"].default_value = max(.55, nd.inputs["Roughness"].default_value)
        o.visible_shadow = True
    raiz.location, raiz.rotation_euler = loc, (0, 0, rot_z)
    # balanceo: ±2,5° de giro y 1,5 cm de respiración, con fase propia por figura
    fase = (_personas["n"] * .37) % 1
    for u, dz, g in ((u0, 0, -2.5), (u0 + (u1 - u0) * (.5 + fase * .2), altura * .008, 2.5), (u1, 0, -2.5)):
        raiz.location = (loc[0], loc[1], loc[2] + dz)
        raiz.rotation_euler = (0, 0, rot_z + math.radians(g))
        raiz.keyframe_insert("location", frame=f(u))
        raiz.keyframe_insert("rotation_euler", frame=f(u))
    lineal(raiz)
    _personas["n"] += 1
    _personas["movimiento"] = "propio"
    return raiz


def personas_trabajando(oficio, loc, n=1, escala=1.0, u0=0.0, u1=1.0, separacion=.9, rot_z=0.0):
    """Grupo de `n` operarios haciendo un oficio (ver animar_oficio). Si el short trae `humanos/*.glb` usa esas figuras
    (imagen -> 3D); si no, el operario de bloques. Anota `persona` y `movimiento` para shots.json."""
    out = []
    glb = _glbs_humanos()
    for i in range(n):
        pos = (loc[0] + i * separacion * escala, loc[1] + (i % 2) * .5, loc[2])
        if glb:
            idx = HUMANO_PARA.get(oficio, 0) if i == 0 else (HUMANO_PARA.get(oficio, 0) + i) % len(glb)
            r = humano_glb(idx, pos, 1.8 * escala, rot_z, nombre=f"Operario_{_personas['n']}", espejo=(oficio == "senalar"), u0=u0, u1=u1)
            if r is not None:
                out.append(r)
                continue
        out.append(operario(pos, escala, oficio, u0, u1, rot_z, nombre=f"Operario_{_personas['n']}"))
    return out


# ------------------------------------------------------------------ dovela con volumen
def _dovela_malla(nombre, R=3.98, grosor=.38, ancho=1.5, tau=math.radians(30), n=16):
    """Dovela prefabricada: losa curva maciza con eje x en el origen y el arco abajo (cóncava hacia arriba). Bordes biselados,
    junta de goma en los cantos, bolsillos de pernos en la cara interior y un inserto de izado en el centro."""
    hormigon = mat_hormigon()
    goma = _m("junta_goma", "#101114", .85)
    bm = bmesh.new()
    a = ancho / 2
    v = {}
    for i in range(n + 1):
        t = -tau + 2 * tau * i / n
        for rk, r in (("o", R), ("i", R - grosor)):
            for sk, x in (("a", -a), ("b", a)):
                v[(i, rk, sk)] = bm.verts.new((x, r * math.sin(t), -r * math.cos(t)))
    for i in range(n):
        _quad(bm, v[(i, "o", "a")], v[(i, "o", "b")], v[(i + 1, "o", "b")], v[(i + 1, "o", "a")])
        _quad(bm, v[(i, "i", "b")], v[(i, "i", "a")], v[(i + 1, "i", "a")], v[(i + 1, "i", "b")])
        _quad(bm, v[(i, "i", "a")], v[(i, "o", "a")], v[(i + 1, "o", "a")], v[(i + 1, "i", "a")])
        _quad(bm, v[(i, "o", "b")], v[(i, "i", "b")], v[(i + 1, "i", "b")], v[(i + 1, "o", "b")])
    _quad(bm, v[(0, "o", "a")], v[(0, "i", "a")], v[(0, "i", "b")], v[(0, "o", "b")])
    _quad(bm, v[(n, "i", "a")], v[(n, "o", "a")], v[(n, "o", "b")], v[(n, "i", "b")])
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    ob = _objeto(nombre, bm, hormigon, suave=False)
    md = ob.modifiers.new("bisel", "BEVEL")
    md.width, md.segments, md.angle_limit = .045, 3, math.radians(35)
    md.limit_method = "ANGLE"
    hijos = []
    # junta de goma: tira fina sobresaliendo .03 en cada borde circunferencial (x = ±a)
    for sx in (-1, 1):
        bj = bmesh.new()
        w = bj.verts
        fila = []
        for i in range(n + 1):
            t = -tau + 2 * tau * i / n
            fila.append([bj.verts.new((sx * (a + .03), r * math.sin(t), -r * math.cos(t))) for r in (R - .05, R - grosor + .05)] +
                        [bj.verts.new((sx * (a - .06), r * math.sin(t), -r * math.cos(t))) for r in (R - .05, R - grosor + .05)])
        for i in range(n):
            for c0, c1 in ((0, 1), (1, 3), (3, 2), (2, 0)):
                _quad(bj, fila[i][c0], fila[i][c1], fila[i + 1][c1], fila[i + 1][c0])
        bmesh.ops.recalc_face_normals(bj, faces=list(bj.faces))
        hijos.append(_objeto(f"{nombre}_junta{sx}", bj, goma))
    # bolsillos de pernos en la cara interior y casquillo de izado
    for tk in (-.62, .62):
        for sx in (-1, 1):
            t = tau * tk
            r = R - grosor
            bo = _caja(f"{nombre}_bolsillo", (sx * (a - .22), r * math.sin(t), -r * math.cos(t)), (.2, .2, .09), _m("bolsillo", "#17181B", .9))
            bo.rotation_euler = (t, 0, 0)
            hijos.append(bo)
    iz = _cil(f"{nombre}_izado", (0, (R - grosor) * 0, -(R - grosor) + .02), .13, .12, "z", _acero("tbm_acero", "#6C7077"), seg=14)
    hijos.append(iz)
    for h in hijos:
        h.parent = ob
    return ob


def dovela(x, zc, R=3.98, angulo=75.0, hacia_dentro=1.6, grosor=.38, ancho=1.5, tau=30.0, nombre="Dovela", u0=0.0, u1=1.0, deriva=.5):
    """Dovela maciza suspendida en el interior del túnel, en el tramo de la cola (la coloca el erector). `angulo` = dirección
    de su puesto en el anillo (0 = clave, 90 = pared del fondo, 180 = solera); `hacia_dentro` m la separan de su puesto y
    se acerca `deriva` m a él durante el plano."""
    ob = _dovela_malla(nombre, R, grosor, ancho, math.radians(tau))
    al = math.radians(angulo)
    ob.rotation_euler = (math.pi - al, 0, 0)
    d0, d1 = hacia_dentro, max(.2, hacia_dentro - deriva)
    for u, d in ((u0, d0), (u1, d1)):
        ob.location = (x, -d * math.sin(al), zc - d * math.cos(al))
        ob.keyframe_insert("location", frame=f(u))
    lineal(ob)
    return ob


def suelo_ciudad(extension=700.0):
    """Suelo plano y barrio lejano de cajas para que ninguna vista aérea enseñe el vacío bajo la ciudad."""
    pasto = _m("pasto_lejano", "#7A9B5A", .95)
    _caja("SueloLejano", (0, extension / 2 + 2, -.06), (extension * 2, extension, .08), pasto)
    random.seed(31)
    paleta = [_m(f"lejano_{k}", c, .8) for k, c in enumerate(("#B9B4AA", "#A8AEB3", "#C7BCAB", "#9CA6AE"))]
    for k in range(70):
        x = random.uniform(-260, 260)
        y = random.uniform(70, 330)
        _caja(f"Lejano_{k}", (x, y, 0), (random.uniform(10, 22), random.uniform(10, 18), random.uniform(20, 90) * 2), random.choice(paleta))


# ------------------------------------------------------------------ etiquetas 3D con línea guía
def etiqueta(texto, ancla, pos, u0=0.0, u1=1.0, acento=None, tam=.9, fondo="#0A0A0A"):
    """Etiqueta 3D legible: cartel oscuro con texto blanco (Figtree ExtraBold) + línea guía blanca + punto en el ancla.
    La línea se dibuja de la ancla al cartel entre u0 y u0+0,15 y el cartel aparece con un pequeño rebote."""
    fuente = bpy.data.fonts.load(str(AQUI.parent / "recursos/fonts/Figtree-800.ttf"), check_existing=True) \
        if (AQUI.parent / "recursos/fonts/Figtree-800.ttf").exists() else None
    cu = bpy.data.curves.new("Etiqueta", "FONT")
    cu.body, cu.size, cu.align_x, cu.align_y, cu.extrude = texto, tam, "CENTER", "CENTER", 0.0
    if fuente:
        cu.font = fuente
    tx = bpy.data.objects.new("EtiquetaTexto", cu)
    _enlazar(tx)
    tx.rotation_euler = (math.pi / 2, 0, 0)
    tx.visible_shadow = False        # sin sombra: evita letras dobles sobre la placa
    tx.data.materials.append(_m("etiqueta_txt", acento or "#FFFFFF", .4, emision=2.2))
    ancho = max(1.6, len(texto) * tam * .56 + .7)
    placa = _caja("EtiquetaPlaca", (0, .06, 0), (ancho, .06, tam * 1.5), _m("etiqueta_placa", fondo, .7), bisel=.12)
    padre = bpy.data.objects.new("Etiqueta", None)
    _enlazar(padre)
    padre.location = pos
    tx.parent = placa.parent = padre
    tx.location = (0, -.05, 0)
    # línea guía y punto
    a, b = Vector(ancla), Vector(pos)
    e = Vector(GR.extremo_linea(a, b, ancho, tam * 1.5))     # la línea termina en el borde de la placa, no en su centro
    d = e - a
    lin = _cil("EtiquetaLinea", (0, 0, 0), .035, d.length, "z", _m("etiqueta_linea", "#FFFFFF", .4, emision=1.5), seg=6)
    lin.rotation_euler = Vector((0, 0, 1)).rotation_difference(d.normalized()).to_euler()
    pt = bmesh.new()
    bmesh.ops.create_icosphere(pt, subdivisions=2, radius=.16)
    for v in pt.verts:
        v.co += a
    punto = _objeto("EtiquetaPunto", pt, _m("etiqueta_punto", "#FFD21F", .4, emision=2.5), suave=True)
    _etiquetas.setdefault(_shot["id"], []).append(round(float(u0), 3))
    # animación: aparición
    ua, ub = u0, min(u1, u0 + .18)
    for ob, base in ((padre, (1, 1, 1)), (punto, (1, 1, 1))):
        clave(ob, "scale", (.001, .001, .001), ua)
        clave(ob, "scale", tuple(1.12 * c for c in base), ub)
        clave(ob, "scale", base, min(u1, ub + .06))
    lin.scale = (1, 1, .001)
    lin.location = a
    lin.keyframe_insert("location", frame=f(ua))
    lin.keyframe_insert("scale", frame=f(ua))
    lin.scale = (1, 1, 1)
    lin.location = (a + e) / 2
    lin.keyframe_insert("location", frame=f(ub))
    lin.keyframe_insert("scale", frame=f(ub))
    lineal(padre), lineal(lin), lineal(punto)
    _rotulos.append(dict(padre=padre, lin=lin, a=a, b=b, ancho=ancho, alto=tam * 1.5, ua=ua, ub=ub, largo0=max(d.length, .01)))
    return padre


def _ajustar_rotulos(cam, margen_x=.07, y_min=.42, y_max=.93, hueco=.05):
    """Zona segura: cada cuadro, el rótulo se desplaza en el plano de la cámara lo justo para quedar entero dentro de
    [margen_x, 1-margen_x] en horizontal y sobre la banda de subtítulos (y >= y_min) en vertical. Los rótulos que se
    pisan o quedan pegados se separan en vertical. La línea guía sigue al rótulo y termina en el borde de su placa."""
    from bpy_extras.object_utils import world_to_camera_view as w2c
    sc = bpy.context.scene
    f0, f1 = _shot["start_frame"], _shot["end_frame"]
    est = {}                                   # fotograma -> {índice de rótulo: estado en pantalla}
    for k, r in enumerate(_rotulos):
        for fr in range(f(r["ua"]), f1 + 1):
            sc.frame_set(fr)
            q = cam.matrix_world.to_quaternion()
            der, arr = q @ Vector((1, 0, 0)), q @ Vector((0, 1, 0))
            b = r["b"]
            c0 = w2c(sc, cam, b)
            if c0.z <= 0:
                continue
            ux = w2c(sc, cam, b + der).x - c0.x          # NDC por unidad de mundo (horizontal)
            uy = w2c(sc, cam, b + arr).y - c0.y
            if not ux or not uy:
                continue
            hw = r["ancho"] * .5 * 1.12 * abs(ux)
            hh = r["alto"] * .5 * 1.12 * abs(uy)
            if hw * 2 < 1 - 2 * margen_x:
                cx = min(max(c0.x, margen_x + hw), 1 - margen_x - hw)
            else:
                cx = .5
            cy = min(max(c0.y, y_min + hh), y_max - hh)
            est.setdefault(fr, {})[k] = dict(cx=cx, cy=cy, hw=hw, hh=hh, ux=ux, uy=uy, c0=c0, der=der, arr=arr)
    offs = {k: {} for k in range(len(_rotulos))}
    for fr, grupo in est.items():
        GR.separar(list(grupo.values()), hueco, y_min, y_max)       # modifica cy en sitio
        for k, e in grupo.items():
            offs[k][fr] = e["der"] * ((e["cx"] - e["c0"].x) / e["ux"]) + e["arr"] * ((e["cy"] - e["c0"].y) / e["uy"])
    for k, r in enumerate(_rotulos):
        marcos = sorted(offs[k])
        suav = {}
        for i, fr in enumerate(marcos):                    # media móvil de 5 cuadros contra tirones
            ventana = [offs[k][m] for m in marcos[max(0, i - 2):i + 3]]
            suav[fr] = sum(ventana, Vector((0, 0, 0))) / len(ventana)
        previo = None
        for fr in marcos:
            sc.frame_set(fr)
            q = cam.matrix_world.to_quaternion()
            der, arr = q @ Vector((1, 0, 0)), q @ Vector((0, 1, 0))
            nb = r["b"] + suav[fr]
            r["padre"].location = nb
            r["padre"].keyframe_insert("location", frame=fr)
            e = Vector(GR.extremo_linea(r["a"], nb, r["ancho"], r["alto"], tuple(der), tuple(arr)))
            d = e - r["a"]
            r["lin"].location = (r["a"] + e) / 2
            r["lin"].scale = (1, 1, max(d.length, .01) / r["largo0"])
            rot = Vector((0, 0, 1)).rotation_difference(d.normalized()) if d.length > 1e-6 else None
            if rot is not None:
                r["lin"].rotation_euler = rot.to_euler("XYZ", previo) if previo else rot.to_euler()
                previo = r["lin"].rotation_euler.copy()
            for prop in ("location", "scale", "rotation_euler"):
                r["lin"].keyframe_insert(prop, frame=fr)
        lineal(r["padre"]), lineal(r["lin"])
    sc.frame_set(f0)


# ------------------------------------------------------------------ cámara de explicador
def _poses_tabla(desde, hasta, mira, mira_fin, lente, n):
    import camara_3danim as C
    return C.travelling(desde, hasta, mira, mira_fin or mira, lens=lente, n=n)


def camara_explainer(tipo, desde, hasta=None, mira=(0, 0, 0), mira_fin=None, lente=35.0, lente_fin=None, dof=None):
    """tipo: quieta (empuje imperceptible), dolly, paneo, descenso, cenital, pov, grua. Lente 28-50 mm. Guarda las poses
    por cuadro para qa_camara (camara.json). `dof`=(distancia, f/) solo para primerísimos planos."""
    import camara_3danim as C
    n = _shot["end_frame"] - _shot["start_frame"] + 1
    if tipo == "quieta":
        d, m_ = Vector(desde), Vector(mira)
        hasta = tuple(d + (m_ - d) * .015)
    elif hasta is None:
        raise ValueError(f"la cámara «{tipo}» necesita `hasta`")
    poses = _poses_tabla(tuple(desde), tuple(hasta), tuple(mira), tuple(mira_fin) if mira_fin else None,
                         (lente, lente_fin or lente), n)
    data = bpy.data.cameras.new("Camara")
    cam = bpy.data.objects.new("Camara", data)
    _enlazar(cam)
    data.clip_start, data.clip_end, data.sensor_fit = .05, 2000, "AUTO"
    if dof is None and tipo != "grua":        # estudio: profundidad de campo suave por defecto (foco en el punto de mira)
        dof = ((Vector(mira) - Vector(desde)).length, 2.8)
    if dof:
        data.dof.use_dof, data.dof.focus_distance, data.dof.aperture_fstop = True, dof[0], dof[1]
    bpy.context.scene.camera = cam
    C.aplicar(cam, poses, _shot["start_frame"])
    _poses[_shot["id"]] = [{k: (list(v) if isinstance(v, tuple) else v) for k, v in p.items()} for p in poses]
    _ajustar_rotulos(cam)
    return cam


def poses_camara():
    return dict(_poses)


def etiquetas_log():
    return {k: list(v) for k, v in _etiquetas.items()}


# ------------------------------------------------------------------ extras de escena (física barata, partículas, mundos)
def relleno_fisico(modelo, n, zona, u0=0.0, u1=1.0, semilla=5, suelo_z=None):
    """Caída por fórmula (sin simulación acumulativa): n piezas caen desde la zona (x0,x1,y0,y1,z0,z1) con semilla fija y
    rebotan una vez en `suelo_z`. `modelo` es un material o color."""
    random.seed(semilla)
    mt = modelo if isinstance(modelo, bpy.types.Material) else _m(f"rell_{modelo}", modelo, .7)
    x0, x1, y0, y1, z0, z1 = zona
    suelo = z0 if suelo_z is None else suelo_z
    obs = []
    for k in range(n):
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=1, radius=random.uniform(.12, .3))
        o = _objeto(f"Rell_{k}", bm, mt, suave=True)
        x, y = random.uniform(x0, x1), random.uniform(y0, y1)
        zi = random.uniform(z0 + (z1 - z0) * .4, z1)
        t0 = random.uniform(0, .5)
        h = zi - suelo
        tc = math.sqrt(2 * max(h, .1) / 9.8) / max(.2, (u1 - u0) * segundos())
        clave(o, "location", (x, y, zi), u0 + t0 * (u1 - u0))
        clave(o, "location", (x + random.uniform(-.2, .2), y, suelo + .15), min(u1, u0 + (t0 + tc) * (u1 - u0)))
        clave(o, "location", (x + random.uniform(-.5, .5), y, suelo + .15), u1)
        obs.append(o)
    return obs


def flujo(puntos, material, velocidad=1.0, radio=.12):
    """Tubo de flujo (agua/lodo): curva con bisel y textura que corre."""
    cu = bpy.data.curves.new("Flujo", "CURVE")
    cu.dimensions, cu.bevel_depth = "3D", radio
    sp = cu.splines.new("POLY")
    sp.points.add(len(puntos) - 1)
    for p, c in zip(sp.points, puntos):
        p.co = (*c, 1)
    ob = bpy.data.objects.new("Flujo", cu)
    _enlazar(ob)
    ob.data.materials.append(material)
    return ob


def particulas_micro(n, zona, semilla=9, color="#E8E2D0", u0=0.0, u1=1.0):
    """Motas flotantes (polvo/bacterias): n esferas pequeñas con deriva lenta y semilla fija."""
    random.seed(semilla)
    x0, x1, y0, y1, z0, z1 = zona
    mt = _m(f"mota_{color}", color, .5, emision=.3)
    obs = []
    for k in range(n):
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=1, radius=random.uniform(.03, .07))
        o = _objeto(f"Mota_{k}", bm, mt, suave=True)
        p = (random.uniform(x0, x1), random.uniform(y0, y1), random.uniform(z0, z1))
        clave(o, "location", p, u0)
        clave(o, "location", (p[0] + random.uniform(-.6, .6), p[1], p[2] + random.uniform(-.2, .8)), u1)
        obs.append(o)
    return obs


def mundo(nombre, semilla=1):
    """Carga un mundo desde recursos/assets-3d/mundos/<nombre>/ (catálogo.json: id, fuente, URL, licencia). Si falta un
    modelo pone una proforma de cajas y avisa `MODELO_FALTA <id>` (el gate no se rompe)."""
    base = AQUI.parent / "recursos/assets-3d/mundos" / nombre
    cat = base / "catalogo.json"
    if not cat.exists():
        print(f"MODELO_FALTA {nombre}")
        return _caja(f"Proforma_{nombre}", (0, 8, 1.5), (4, 4, 3), _m("proforma", "#C9C5BC", .9))
    for it in json.loads(cat.read_text(encoding="utf-8")).get("modelos", []):
        p = base / it["archivo"]
        if p.exists():
            bpy.ops.import_scene.gltf(filepath=str(p))
        else:
            print(f"MODELO_FALTA {it['id']}")
            _caja(f"Proforma_{it['id']}", tuple(it.get("pos", (0, 8, 1))), (2, 2, 2), _m("proforma", "#C9C5BC", .9))
    return base


def escena_base(cielo=True):
    """Cielo + sol + nubes: el arranque de cualquier plano de exterior."""
    fondo_cielo()
    luz_dia("sol")
