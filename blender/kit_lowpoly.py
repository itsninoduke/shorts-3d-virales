"""kit_lowpoly.py — piezas para armar planos low-poly en Blender (bpy).

Lo usa build_shots.py. Cada short tiene su escenas.py con una función por
plano que recibe (kit, shot). Todo el tiempo se escribe en FRACCIONES del
plano (u = 0.0 al inicio, 1.0 al final): si cambian los tiempos de la voz,
la animación se reacomoda sola.

Ejemplo mínimo dentro de escenas.py:

    def plano_1(kit, shot):
        kit.fondo("#52A4DE")
        kit.piso("#F2E6D0")
        heroe = kit.personaje("Hero", loc=(0, 0, 0))
        kit.camara((0, -4, 1.4), mira=(0, 0, 1.1), lente=40)
        kit.mover_camara((0, -3.2, 1.5), u0=0, u1=1)
"""
import math
import random
import re
from pathlib import Path

import os
import bpy
from mathutils import Matrix, Vector

BLENDER_DIR = Path(__file__).resolve().parent
SKILL_ROOT = BLENDER_DIR.parent
CAST_BLEND = BLENDER_DIR / "cast_lowpoly.blend"
FONTS_DIR = SKILL_ROOT / "recursos" / "fonts"

_shot = {"f0": 1, "f1": 72, "fps": None}   # fps lo fija iniciar() desde el JSON del formato
_mats = {}
_personajes = []


# ─── tiempo ──────────────────────────────────────────────────────────

def iniciar(shot: dict, fps: int):
    """Lo llama build_shots.py antes de la función del plano."""
    _shot["f0"] = int(shot["start_frame"])
    _shot["f1"] = int(shot["end_frame"])
    _shot["fps"] = fps
    _mats.clear()
    _personajes.clear()
    random.seed(int(shot.get("id", 1)) * 7919)


def f(u: float) -> int:
    """Fracción del plano (0..1) -> frame global."""
    u = max(0.0, min(1.0, u))
    return int(round(_shot["f0"] + u * (_shot["f1"] - _shot["f0"])))


def segundos(u0: float, u1: float) -> float:
    return (f(u1) - f(u0)) / _shot["fps"]


def clave(obj, prop: str, valor, u: float, interp: str = "BEZIER"):
    """Pone obj.prop = valor y guarda keyframe en la fracción u."""
    target = obj
    path = prop
    if "." in prop:
        head, path = prop.rsplit(".", 1)
        for part in head.split("."):
            target = getattr(target, part)
    setattr(target, path, valor)
    target.keyframe_insert(data_path=path, frame=f(u))
    ad = obj.animation_data if hasattr(obj, "animation_data") else None
    _set_interp(target, interp)
    return obj


def _set_interp(idblock, interp):
    ad = getattr(idblock, "animation_data", None)
    if not ad or not ad.action:
        return
    for fc in _fcurves(ad.action):
        for kp in fc.keyframe_points:
            kp.interpolation = interp


def _fcurves(action):
    """fcurves en Blender 4.x (action.fcurves) y 5.x (slotted actions)."""
    if hasattr(action, "fcurves"):
        try:
            return list(action.fcurves)
        except Exception:
            pass
    out = []
    for layer in getattr(action, "layers", []):
        for strip in layer.strips:
            for bag in getattr(strip, "channelbags", []):
                out.extend(bag.fcurves)
    return out


# ─── materiales ──────────────────────────────────────────────────────

def hexa(c):
    if isinstance(c, (tuple, list)):
        return tuple(c) + ((1.0,) if len(c) == 3 else ())
    c = c.lstrip("#")
    r, g, b = (int(c[i:i + 2], 16) / 255 for i in (0, 2, 4))
    lin = lambda v: v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    return (lin(r), lin(g), lin(b), 1.0)


def material(color, brillo: float = 0.0, rugosidad: float = 0.9, alfa: float = 1.0, nombre=None):
    """Material plano. brillo > 0 = emisión (para nervios, señales, rayos X)."""
    key = (str(color), brillo, rugosidad, alfa, nombre)
    if key in _mats:
        return _mats[key]
    m = bpy.data.materials.new(nombre or f"M_{len(_mats)}")
    m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    col = hexa(color)
    b.inputs["Base Color"].default_value = col
    b.inputs["Roughness"].default_value = rugosidad
    if brillo > 0:
        b.inputs["Emission Color"].default_value = col
        b.inputs["Emission Strength"].default_value = brillo
    if alfa < 1.0:
        b.inputs["Alpha"].default_value = alfa
        if hasattr(m, "surface_render_method"):
            m.surface_render_method = "BLENDED"
        else:
            m.blend_method = "BLEND"
    _mats[key] = m
    return m


def pintar(obj, color, **kw):
    m = color if isinstance(color, bpy.types.Material) else material(color, **kw)
    if obj.data and hasattr(obj.data, "materials"):
        obj.data.materials.clear()
        obj.data.materials.append(m)
    return obj


# ─── escena ──────────────────────────────────────────────────────────

def limpiar():
    """Borra todo menos la cámara y deja el mundo listo."""
    cam = bpy.context.scene.camera
    for o in list(bpy.data.objects):
        if o is not cam:
            bpy.data.objects.remove(o, do_unlink=True)
    if cam is None:
        data = bpy.data.cameras.new("Camera_916")
        cam = bpy.data.objects.new("Camera_916", data)
        bpy.context.scene.collection.objects.link(cam)
        bpy.context.scene.camera = cam
    cam.animation_data_clear()
    cam.data.animation_data_clear()
    cam.data.clip_start = 0.02
    cam.data.clip_end = 200
    return cam


def fondo(color="#52A4DE", fuerza: float = 1.0):
    """Color del mundo (por defecto el blue void de los virales)."""
    w = bpy.context.scene.world or bpy.data.worlds.new("Mundo")
    bpy.context.scene.world = w
    w.use_nodes = True
    bg = w.node_tree.nodes.get("Background")
    bg.inputs["Color"].default_value = hexa(color)
    bg.inputs["Strength"].default_value = fuerza
    return w


def luces(sol=3.0, relleno=0.6, color_sol="#FFF4E0", color_relleno="#BFD8FF", angulo=(50, 0, 30),
          sombras=True):
    """Sol con sombra + relleno suave. Devuelve (sol, relleno).

    sombras=False: luz plana sin sombras (como la PS1). Úsalo en cuartos con pared y cama
    cerca: a 270x480 las sombras de EEVEE salen tramadas (puntos sucios en pared y ropa)."""
    s = bpy.data.lights.new("Sol", "SUN")
    s.energy = sol
    s.color = hexa(color_sol)[:3]
    s.angle = math.radians(2)  # sombra dura = look PSX y sin ruido
    if hasattr(s, "use_shadow"):
        s.use_shadow = sombras
    so = bpy.data.objects.new("Sol", s)
    so.rotation_euler = tuple(math.radians(a) for a in angulo)
    bpy.context.scene.collection.objects.link(so)
    r = bpy.data.lights.new("Relleno", "SUN")
    r.energy = relleno
    r.color = hexa(color_relleno)[:3]
    if hasattr(r, "use_shadow"):
        r.use_shadow = False
    ro = bpy.data.objects.new("Relleno", r)
    ro.rotation_euler = (math.radians(60), 0, math.radians(-150))
    bpy.context.scene.collection.objects.link(ro)
    return so, ro


def foco(loc, color="#FFFFFF", energia=50.0, radio=0.1, sombra=True):
    """Luz puntual. sombra=False: solo luz de relleno (a 270x480 las sombras de un foco
    salen tramadas, como puntos sucios en la pared)."""
    l = bpy.data.lights.new("Foco", "POINT")
    l.energy = energia
    l.color = hexa(color)[:3]
    l.shadow_soft_size = radio
    if hasattr(l, "use_shadow"):
        l.use_shadow = sombra
    o = bpy.data.objects.new("Foco", l)
    o.location = loc
    bpy.context.scene.collection.objects.link(o)
    return o


# ─── estilo PSX (opt-in) ─────────────────────────────────────────────

def ajustes_psx(preset="sala"):
    """Aplicar DESPUÉS de construir el plano: sobrescribe luces y postprocesado.

    No guarda ni modifica los archivos de textura originales. Una sola muestra
    y filtro mínimo eliminan el suavizado; dither=0 evita grano de cuantización.
    """
    if preset not in ("sala", "micro", "oscuro"):
        raise ValueError(f"Preset PSX desconocido: {preset}")
    s = bpy.context.scene
    # 4.2–4.5 usan EEVEE_NEXT; 3.x y 5.x usan EEVEE.
    try:
        s.render.engine = "BLENDER_EEVEE"
    except (TypeError, ValueError):
        s.render.engine = "BLENDER_EEVEE_NEXT"
    s.render.resolution_x, s.render.resolution_y = 270, 480
    if os.environ.get("CF_RES"):                     # solo revisión: p. ej. CF_RES=540x960
        s.render.resolution_x, s.render.resolution_y = (int(v) for v in os.environ["CF_RES"].split("x"))
    s.render.resolution_percentage = 100
    s.render.pixel_aspect_x = s.render.pixel_aspect_y = 1
    s.render.fps_base = 1
    s.render.image_settings.file_format = "PNG"
    s.render.image_settings.color_mode = "RGB"
    s.render.image_settings.color_depth = "8"
    s.render.film_transparent = False
    s.render.use_border = False
    prop = s.render.bl_rna.properties["filter_size"]
    s.render.filter_size = max(0.0, prop.hard_min)
    s.render.dither_intensity = 0
    s.render.use_compositing = False
    s.render.use_sequencer = False
    if hasattr(s.render, "use_freestyle"):
        s.render.use_freestyle = False
    for owner in (s.render, getattr(s, "eevee", None)):
        if owner is None:
            continue
        for key, value in {"use_motion_blur": False, "taa_render_samples": 1, "taa_samples": 1,
                           "use_taa_reprojection": False, "use_bloom": False,
                           "use_raytracing": False, "use_gtao": True}.items():
            if hasattr(owner, key):
                setattr(owner, key, value)
        if hasattr(owner, "gtao_distance"):
            owner.gtao_distance = 0.6          # oclusión ambiental con distancia 0,6 (original)
    for camera in bpy.data.cameras:
        camera.dof.use_dof = False
    s.view_settings.view_transform = "Standard"
    s.view_settings.look = "None"
    s.view_settings.exposure = 0
    s.view_settings.gamma = 1
    s.view_settings.use_curve_mapping = False
    if hasattr(s.view_settings, "use_white_balance"):
        s.view_settings.use_white_balance = False
    s.display_settings.display_device = "sRGB"
    texturas_psx()
    luz_psx(preset)


def psx_cycles(muestras=4, dispositivo="OPTIX"):
    """Misma imagen PSX pero con Cycles en GPU (EEVEE headless en Linux va por CPU). Aplicar DESPUÉS de ajustes_psx.
    Sin rebotes (luz directa + cielo, parecido a EEVEE con oclusión), sin denoise, filtro mínimo, texturas Closest."""
    s = bpy.context.scene
    s.render.engine = "CYCLES"
    c = s.cycles
    c.samples = muestras
    c.use_denoising = False
    c.max_bounces = 0
    c.diffuse_bounces = c.glossy_bounces = c.transmission_bounces = c.volume_bounces = 0
    c.transparent_max_bounces = 8
    c.use_adaptive_sampling = False
    s.view_settings.exposure = 0.36                  # Cycles queda más oscuro que EEVEE sin rebotes; 0,36 mantiene el p99 de luma < 0,97 (qa_look)
    c.pixel_filter_type = "BOX"
    c.filter_width = 0.01
    gpu = False
    if dispositivo != "CPU":
        try:
            pref = bpy.context.preferences.addons["cycles"].preferences
            pref.compute_device_type = dispositivo
            pref.get_devices()
            for d in pref.devices:
                d.use = d.type != "CPU"
            gpu = any(d.use for d in pref.devices)
            c.device = "GPU" if gpu else "CPU"
            print("CYCLES_DEVICES", dispositivo, [(d.name, d.type, d.use) for d in pref.devices])
        except Exception as exc:  # noqa: BLE001
            print("AVISO cycles gpu:", exc)
    print("CYCLES_LISTO", c.device, dispositivo if gpu else "CPU")


def texturas_psx():
    """Closest y lado mayor ≤512 en materiales, mundos y grupos de nodos."""
    visited, resized = set(), set()
    def visit(tree):
        if tree is None or tree.as_pointer() in visited:
            return
        visited.add(tree.as_pointer())
        for node in tree.nodes:
            if node.type in ("TEX_IMAGE", "TEX_ENVIRONMENT"):
                node.interpolation = "Closest"
                image = node.image
                if image and image.as_pointer() not in resized:
                    resized.add(image.as_pointer())
                    width, height = image.size
                    if max(width, height) > 512:
                        factor = 512 / max(width, height)
                        image.scale(max(1, round(width * factor)), max(1, round(height * factor)))
            if node.type == "GROUP":
                visit(node.node_tree)
    for owner in list(bpy.data.materials) + list(bpy.data.worlds):
        visit(owner.node_tree)


def luz_psx(preset="sala"):
    """Mundo neutro y un único sol suave; reemplaza la iluminación del plano."""
    if preset not in ("sala", "micro", "oscuro"):
        raise ValueError(f"Preset PSX desconocido: {preset}")
    for obj in list(bpy.context.scene.objects):
        if obj.type == "LIGHT":
            bpy.data.objects.remove(obj, do_unlink=True)
    world = bpy.data.worlds.new("Mundo_PSX")
    world.use_nodes = True
    bpy.context.scene.world = world
    bg = world.node_tree.nodes.get("Background")
    gray, strength = (1.0, 1.0) if preset == "sala" else (.6, .8) if preset == "micro" else (.02, 1.0)
    bg.inputs["Color"].default_value = (gray, gray, gray + (.01 if preset == "oscuro" else 0), 1)
    bg.inputs["Strength"].default_value = strength
    light = bpy.data.lights.new("Sol_PSX", "SUN")
    light.energy = {"sala": 1.2, "micro": 1.0, "oscuro": 0.0}[preset]
    light.angle = math.radians(20)
    # Con una muestra, las sombras suaves estocásticas introducen grano.
    light.use_shadow = False
    sun = bpy.data.objects.new("Sol_PSX", light)
    sun.rotation_euler = tuple(math.radians(v) for v in ((55, 0, -25) if preset == "sala" else (50, 0, 30)))
    bpy.context.scene.collection.objects.link(sun)
    return sun


def fondo_agua(paleta="azul", distancia=100.0, velocidad=.012):
    """Plano emisivo detrás del sujeto, ligado a cámara; ruido 4D diagonal.

    Usa shot['grade']=False al montar este plano. Las claves de W avanzan por
    fotograma de forma determinista; no usa handlers ni estado acumulativo.
    El tamaño sigue lente/ortho_scale/shift con drivers, también durante zooms.
    """
    colors = {"rojo": "#C23A33", "azul": "#2A45D8", "morado": "#782FC0", "verde": "#3F972E"}
    if paleta not in colors:
        raise ValueError(f"Paleta de agua desconocida: {paleta}")
    cam = bpy.context.scene.camera
    if not cam or cam.data.type not in ("PERSP", "ORTHO"):
        raise ValueError("fondo_agua requiere cámara perspectiva u ortográfica")
    if not cam.data.clip_start < distancia < cam.data.clip_end:
        raise ValueError("El agua debe estar dentro del rango de recorte de la cámara")
    bpy.ops.mesh.primitive_plane_add(size=2)
    plane = bpy.context.object
    plane.name = f"Agua_PSX_{paleta}"
    plane.parent = cam
    plane.matrix_parent_inverse = Matrix.Identity(4)
    plane.location = (0, 0, -distancia)
    plane.rotation_euler = (0, 0, 0)
    s = bpy.context.scene
    # Estas expresiones respetan sensor_fit y la relación de aspecto de Blender.
    def driver(path, axis, expression):
        d = plane.driver_add(path, axis).driver
        props = {"lens": (cam.data, "lens"), "sw": (cam.data, "sensor_width"),
                 "sh": (cam.data, "sensor_height"), "ortho": (cam.data, "ortho_scale"),
                 "sx": (cam.data, "shift_x"), "sy": (cam.data, "shift_y"),
                 "rx": (s, "render.resolution_x"), "ry": (s, "render.resolution_y"),
                 "px": (s, "render.pixel_aspect_x"), "py": (s, "render.pixel_aspect_y")}
        for name, (owner, data_path) in props.items():
            var = d.variables.new()
            var.name, var.type = name, "SINGLE_PROP"
            var.targets[0].id_type = "SCENE" if owner is s else "CAMERA"
            var.targets[0].id = owner
            var.targets[0].data_path = data_path
        d.expression = expression
    aspect = "(rx*px/(ry*py))"
    fit = cam.data.sensor_fit
    horizontal = "True" if fit == "HORIZONTAL" else "False" if fit == "VERTICAL" else f"({aspect}>=1)"
    sensor = "sh" if fit == "VERTICAL" else "sw"
    extent = "ortho" if cam.data.type == "ORTHO" else f"({distancia}*{sensor}/lens)"
    driver("scale", 0, f"1.05*{extent}/2*(1 if {horizontal} else {aspect})")
    driver("scale", 1, f"1.05*{extent}/2*(1/{aspect} if {horizontal} else 1)")
    driver("location", 0, f"sx*{extent}")
    driver("location", 1, f"sy*{extent}")
    mat = bpy.data.materials.new(f"Agua_PSX_{paleta}")
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    nodes.clear()
    uv = nodes.new("ShaderNodeTexCoord")
    mapping = nodes.new("ShaderNodeMapping")
    mapping.inputs["Rotation"].default_value[2] = math.radians(32)
    mapping.inputs["Scale"].default_value = (5.0, 16.0, 1.0)
    links.new(uv.outputs["UV"], mapping.inputs["Vector"])
    warp = nodes.new("ShaderNodeTexNoise")
    warp.noise_dimensions = "4D"
    warp.inputs["Scale"].default_value = 2.2
    warp.inputs["Detail"].default_value = 1.0
    links.new(mapping.outputs["Vector"], warp.inputs["Vector"])
    amount = nodes.new("ShaderNodeVectorMath")
    amount.operation = "SCALE"
    amount.inputs["Scale"].default_value = .65
    links.new(warp.outputs["Color"], amount.inputs[0])
    add = nodes.new("ShaderNodeVectorMath")
    add.operation = "ADD"
    links.new(mapping.outputs["Vector"], add.inputs[0])
    links.new(amount.outputs["Vector"], add.inputs[1])
    noise = nodes.new("ShaderNodeTexNoise")
    noise.noise_dimensions = "4D"
    noise.inputs["Scale"].default_value = 3.5
    noise.inputs["Detail"].default_value = 1.0
    noise.inputs["Roughness"].default_value = .35
    links.new(add.outputs["Vector"], noise.inputs["Vector"])
    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = "EASE"
    ramp.color_ramp.elements[0].position = .30
    ramp.color_ramp.elements[0].color = hexa("#0A0F6B")
    ramp.color_ramp.elements[1].position = .62
    ramp.color_ramp.elements[1].color = hexa(colors[paleta])
    links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    emission = nodes.new("ShaderNodeEmission")
    emission.inputs["Strength"].default_value = 1
    links.new(ramp.outputs["Color"], emission.inputs["Color"])
    output = nodes.new("ShaderNodeOutputMaterial")
    links.new(emission.outputs[0], output.inputs["Surface"])
    plane.data.materials.append(mat)
    for node in (warp, noise):
        for fr in (_shot["f0"], _shot["f1"]):
            node.inputs["W"].default_value = (fr - _shot["f0"]) * velocidad
            node.inputs["W"].keyframe_insert("default_value", frame=fr)
    _set_interp(mat.node_tree, "LINEAR")
    return plane


# ─── primitivas ──────────────────────────────────────────────────────

def _post(o, nombre, color, rot, **kw):
    o.name = nombre
    if rot:
        o.rotation_euler = tuple(math.radians(a) for a in rot)
    if color is not None:
        pintar(o, color, **kw)
    return o


def caja(nombre, tam, loc, color="#CCCCCC", rot=None, **kw):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    o = bpy.context.object
    o.scale = tam
    return _post(o, nombre, color, rot, **kw)


def cilindro(nombre, radio, largo, loc, color="#CCCCCC", rot=None, lados=8, **kw):
    bpy.ops.mesh.primitive_cylinder_add(vertices=lados, radius=radio, depth=largo, location=loc)
    return _post(bpy.context.object, nombre, color, rot, **kw)


def barra(nombre, a, b, radio, color="#CCCCCC", lados=8, **kw):
    """Cilindro de un punto a otro (brazos, huesos, cables). Su eje local Z va de a a b."""
    va, vb = Vector(a), Vector(b)
    d = vb - va
    bpy.ops.mesh.primitive_cylinder_add(vertices=lados, radius=radio, depth=d.length,
                                        location=(va + vb) / 2)
    o = bpy.context.object
    o.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
    return _post(o, nombre, color, None, **kw)


def cono(nombre, radio, largo, loc, color="#CCCCCC", rot=None, lados=8, **kw):
    bpy.ops.mesh.primitive_cone_add(vertices=lados, radius1=radio, depth=largo, location=loc)
    return _post(bpy.context.object, nombre, color, rot, **kw)


def esfera(nombre, radio, loc, color="#CCCCCC", sub=1, **kw):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=sub, radius=radio, location=loc)
    return _post(bpy.context.object, nombre, color, None, **kw)


def toro(nombre, r1, r2, loc, color="#CCCCCC", rot=None, **kw):
    bpy.ops.mesh.primitive_torus_add(major_radius=r1, minor_radius=r2, location=loc,
                                     major_segments=16, minor_segments=6)
    return _post(bpy.context.object, nombre, color, rot, **kw)


def piso(color="#E8DCC8", tam=40.0, z=0.0):
    bpy.ops.mesh.primitive_plane_add(size=tam, location=(0, 0, z))
    return _post(bpy.context.object, "Piso", color, None)


def pared(color="#F4C9A8", y=2.0, alto=6.0, ancho=20.0):
    return caja("Pared", (ancho, 0.1, alto), (0, y, alto / 2), color)


def tubo(nombre, puntos, radio, color="#FFD23F", brillo=0.0, lados=6):
    """Tubo por una lista de puntos (nervios, venas, cables)."""
    cu = bpy.data.curves.new(nombre, "CURVE")
    cu.dimensions = "3D"
    cu.resolution_u = 4
    cu.bevel_depth = radio
    cu.bevel_resolution = max(0, (lados - 4) // 2)
    sp = cu.splines.new("POLY")
    sp.points.add(len(puntos) - 1)
    for p, xyz in zip(sp.points, puntos):
        p.co = (*xyz, 1.0)
    o = bpy.data.objects.new(nombre, cu)
    bpy.context.scene.collection.objects.link(o)
    cu.materials.append(material(color, brillo=brillo))
    return o


def texto(cuerpo, loc, tam=0.3, color="#FFFFFF", rot=(90, 0, 0), fuente="Anton-400.ttf",
          grosor=0.0, brillo=0.0, centrar=True, espaciado=1.08):
    """Texto (con tildes y ñ). Por defecto mira a la cámara frontal (-Y).

    grosor=0 (plano): a 270x480 el extruido se ve como un borde oscuro que funde las letras.
    espaciado: separación entre letras (1.0 = la de la fuente).
    Para que se lea sobre cualquier fondo usa rotulo() (texto + placa).
    """
    # Anton no trae subíndices ni superíndices: saldrían como cuadros vacíos (O₂ -> O□).
    cuerpo = cuerpo.translate(str.maketrans("₀₁₂₃₄₅₆₇₈₉⁰¹²³⁴⁵⁶⁷⁸⁹", "01234567890123456789"))
    cu = bpy.data.curves.new("Texto", "FONT")
    cu.body = cuerpo
    fp = FONTS_DIR / fuente
    if fp.exists():
        cu.font = bpy.data.fonts.load(str(fp), check_existing=True)
    cu.size = tam
    cu.extrude = grosor
    cu.space_character = espaciado
    if centrar:
        cu.align_x = "CENTER"
        cu.align_y = "CENTER"
    o = bpy.data.objects.new("Texto", cu)
    bpy.context.scene.collection.objects.link(o)
    o.location = loc
    o.rotation_euler = tuple(math.radians(a) for a in rot)
    cu.materials.append(material(color, brillo=brillo))
    return o


def rotulo(cuerpo, loc, tam=0.3, color="#FFFFFF", fondo="#1B1F3B", rot=(90, 0, 0),
           margen=0.35, brillo=0.6, **kw):
    """Texto sobre una placa de color (etiquetas: NERVIO, SANGRE...). Se lee sobre cualquier fondo.

    Devuelve un vacío padre: anímalo (clave, visible) y se mueven texto y placa juntos.
    """
    raiz = vacio("Rotulo", loc)
    raiz.rotation_euler = tuple(math.radians(a) for a in rot)
    t = texto(cuerpo, (0, 0, 0), tam=tam, color=color, rot=(0, 0, 0), brillo=brillo, **kw)
    t.parent = raiz
    bpy.context.view_layer.update()
    ancho = t.dimensions.x + tam * margen * 2
    alto = tam * (1.0 + margen * 2)
    bpy.ops.mesh.primitive_plane_add(size=1, location=(0, 0, 0))
    placa = _post(bpy.context.object, "Rotulo_placa", fondo, None)
    placa.scale = (ancho, alto, 1)
    placa.location = (0, 0, -0.01)   # detrás del texto (eje local Z = hacia la cámara)
    placa.parent = raiz
    return raiz


def vacio(nombre, loc=(0, 0, 0)):
    o = bpy.data.objects.new(nombre, None)
    o.location = loc
    bpy.context.scene.collection.objects.link(o)
    return o


def emparentar(hijo, padre):
    """Emparenta sin mover al hijo."""
    # matrix_world de objetos recién creados/movidos no se recalcula hasta actualizar.
    bpy.context.view_layer.update()
    mw = hijo.matrix_world.copy()
    hijo.parent = padre
    hijo.matrix_parent_inverse = padre.matrix_world.inverted()
    hijo.matrix_world = mw
    return hijo


# ─── personajes del cast ─────────────────────────────────────────────

def _bbox(o):
    cs = [o.matrix_world @ Vector(c) for c in o.bound_box]
    return (Vector([min(c[i] for c in cs) for i in range(3)]),
            Vector([max(c[i] for c in cs) for i in range(3)]))


def _remap_z(o, z0, z1):
    zs = [v.co.z for v in o.data.vertices]
    a, b = min(zs), max(zs)
    for v in o.data.vertices:
        v.co.z = z0 + (v.co.z - a) / (b - a) * (z1 - z0)


def _shift_x(o, dx):
    for v in o.data.vertices:
        v.co.x += dx


class Personaje:
    """Personaje del cast con articulaciones simples.

    Atributos: raiz, cabeza, hombro_L/R, codo_L/R, cadera_L/R (empties que se rotan),
    partes (dict nombre -> objeto). Rotaciones en grados.
    """

    def __init__(self, nombre, partes, piv):
        self.nombre = nombre
        self.partes = partes
        for k, v in piv.items():
            setattr(self, k, v)

    def rotar(self, articulacion, grados, u=None, interp="BEZIER"):
        e = getattr(self, articulacion)
        rot = tuple(math.radians(a) for a in grados)
        if u is None:
            e.rotation_euler = rot
        else:
            clave(e, "rotation_euler", rot, u, interp)
        return e

    def ojos(self, abiertos=1.0, u=None):
        """abiertos=0 cierra los ojos (dormido), 1 normal, 1.4 sorpresa."""
        for k in ("EyeW_L", "EyeW_R", "EyeP_L", "EyeP_R"):
            o = self.partes.get(k)
            if not o:
                continue
            # profundidad 0.6: el cast trae los ojos muy salidos y de perfil parecen gafas
            s = (1.0, 0.6, max(0.08, abiertos))
            if abiertos > 1:
                # sorpresa: crecen en ancho y alto, no en profundidad (si no, salen de la
                # cara como gafas flotantes)
                s = (abiertos, 0.6, abiertos)
            if u is None:
                o.scale = s
            else:
                clave(o, "scale", s, u)

    def boca(self, abierta=0.0, u=None):
        o = self.partes.get("Mouth")
        if not o:
            return
        s = (1.0 - 0.3 * abierta, 1.0, 1.0 + 3.0 * abierta)
        if u is None:
            o.scale = s
        else:
            clave(o, "scale", s, u)

    def color_parte(self, parte, color, **kw):
        pintar(self.partes[parte], color, **kw)

    def sentar(self, alto_cadera=0.55, muslo=0.45):
        """Piernas dobladas en ángulo recto (sentado en silla, cama o sofá).

        El cast trae cada pierna de una pieza (sin rodilla): se ocultan Leg y Foot y se arman
        muslo, pierna y pie. alto_cadera = altura de la cadera sobre el suelo; coloca la raíz
        en z = alto_asiento - 0.97 para que la cadera quede sobre el asiento.
        """
        leg, foot = self.partes.get("Leg_L"), self.partes.get("Foot_L")
        m_leg = leg.data.materials[0] if leg and leg.data.materials else material("#5A6170")
        m_pie = foot.data.materials[0] if foot and foot.data.materials else m_leg
        for k in ("Leg_L", "Leg_R", "Foot_L", "Foot_R"):
            if k in self.partes:
                self.partes[k].hide_render = True
        for lado in ("L", "R"):
            cad = getattr(self, f"cadera_{lado}").location     # local a la raíz
            x, zc = cad.x, cad.z - 0.03
            suelo = cad.z - alto_cadera
            alto_pierna = zc - suelo - 0.06
            piezas = {
                f"Muslo_{lado}": ((0.14, muslo + 0.08, 0.15), (x, -muslo / 2, zc), m_leg),
                f"Pierna_{lado}": ((0.13, 0.13, alto_pierna + 0.04), (x, -muslo, suelo + 0.06 + alto_pierna / 2), m_leg),
                f"Pie_{lado}": ((0.13, 0.24, 0.08), (x, -muslo - 0.06, suelo + 0.04), m_pie),
            }
            for nombre, (tam, loc, mat) in piezas.items():
                o = caja(f"{self.nombre}_{nombre}", tam, (0, 0, 0), mat)
                o.parent = self.raiz
                o.matrix_parent_inverse = Matrix.Identity(4)
                o.location = loc
                self.partes[nombre] = o
        return self


def nombre_parte(nombre_objeto, prefijo):
    """'Hero_Torso.001' -> 'Torso': Blender añade .001 al anexar un personaje que ya está en la escena
    (miniaturas con varias figuras del mismo cast); sin quitarlo faltaba la clave 'Torso'."""
    return re.sub(r"\.\d{3,}$", "", nombre_objeto)[len(prefijo):]


def personaje(nombre="Hero", loc=(0, 0, 0), rot=(0, 0, 0), escala=1.0, pelo="#3A2A1E", piel=None):
    """Trae un personaje de cast_lowpoly.blend (Hero, Doctor, Scientist, Worker, Kid).

    Cierra los huecos entre piezas (el cast viene "flotante") y crea
    articulaciones: hombros, codos, caderas y cabeza.
    pelo: color del casquete de pelo (None = calvo). piel: recolorea cabeza, cuello y manos.
    """
    pref = nombre + "_"
    with bpy.data.libraries.load(str(CAST_BLEND), link=False) as (src, dst):
        dst.objects = [n for n in src.objects if n.startswith(pref)]
    partes = {}
    for o in dst.objects:
        if o is None:
            continue
        bpy.context.scene.collection.objects.link(o)
        partes[nombre_parte(o.name, pref)] = o
    # Los objetos recién anexados no tienen matrix_world calculada hasta actualizar.
    bpy.context.view_layer.update()
    # Desemparentar y llevar todo al origen (cada personaje vive en otra X del blend).
    if "Torso" not in partes:
        raise ValueError(f"El cast no trae {pref}Torso; piezas encontradas: {sorted(partes)}")
    torso = partes["Torso"]
    for o in partes.values():
        mw = o.matrix_world.copy()
        o.parent = None
        o.matrix_world = mw
    bpy.context.view_layer.update()
    for o in partes.values():
        mw = o.matrix_world.copy()
        o.data = o.data.copy()
        o.data.transform(mw)
        o.location = (0, 0, 0)
        o.rotation_euler = (0, 0, 0)
        o.scale = (1, 1, 1)
    bpy.context.view_layer.update()
    cx = sum(_bbox(torso)[i].x for i in range(2)) / 2
    for o in partes.values():
        _shift_x(o, -cx)
        o.data.update()

    # Orígenes de ojos y boca en su centro para poder escalarlos (parpadear, gritar).
    for k in ("EyeW_L", "EyeW_R", "EyeP_L", "EyeP_R", "Mouth"):
        o = partes.get(k)
        if o:
            b0, b1 = _bbox(o)
            c = (b0 + b1) / 2
            o.data.transform(Matrix.Translation(-c))
            o.location = c
    bpy.context.view_layer.update()

    T0, T1 = _bbox(torso)
    th = T1.z - T0.z
    piv = {}
    for lado, s in (("L", 1), ("R", -1)):
        up, lo, hand = partes[f"ArmUp_{lado}"], partes[f"ArmLo_{lado}"], partes[f"Hand_{lado}"]
        a0, a1 = _bbox(up)
        w = a1.x - a0.x
        target_cx = s * (T1.x + w / 2 - 0.005)
        dx = target_cx - (a0.x + a1.x) / 2
        for o in (up, lo, hand):
            _shift_x(o, dx)
        h0, h1 = _bbox(hand)
        top = T1.z - 0.02
        elbow = top - 0.44 * th * 1.6
        _remap_z(up, elbow - 0.02, top)
        _remap_z(lo, h1.z - 0.03, elbow + 0.03)
        leg = partes[f"Leg_{lado}"]
        l0, l1 = _bbox(leg)
        foot = partes.get(f"Foot_{lado}")
        if foot:
            # El cast trae los pies separados de las piernas: la pierna baja hasta
            # meterse un poco en el pie (igual que brazos y torso), y el pie se centra en X.
            f0, f1 = _bbox(foot)
            _shift_x(foot, (l0.x + l1.x) / 2 - (f0.x + f1.x) / 2)
            foot.data.update()
            l0 = Vector((l0.x, l0.y, f1.z - 0.03))
        _remap_z(leg, l0.z, T0.z + 0.05)
        for o in (up, lo, hand, leg):
            o.data.update()
        piv[f"hombro_{lado}"] = vacio(f"{nombre}_hombro_{lado}", (target_cx, 0, top - 0.04))
        piv[f"codo_{lado}"] = vacio(f"{nombre}_codo_{lado}", (target_cx, 0, elbow))
        lc = (l0.x + l1.x) / 2
        piv[f"cadera_{lado}"] = vacio(f"{nombre}_cadera_{lado}", (lc, 0, T0.z + 0.02))
        emparentar(piv[f"codo_{lado}"], piv[f"hombro_{lado}"])
        emparentar(up, piv[f"hombro_{lado}"])
        emparentar(lo, piv[f"codo_{lado}"])
        emparentar(hand, piv[f"codo_{lado}"])
        emparentar(leg, piv[f"cadera_{lado}"])
        if f"Foot_{lado}" in partes:
            emparentar(partes[f"Foot_{lado}"], piv[f"cadera_{lado}"])
    # El cuello del cast flota ~4 cm sobre el torso: se estira hacia abajo hasta meterse en él.
    neck = partes["Neck"]
    _n0, _n1 = _bbox(neck)
    _remap_z(neck, T1.z - 0.02, _n1.z)
    neck.data.update()
    n0, _ = _bbox(neck)
    piv["cabeza"] = vacio(f"{nombre}_cabeza", (0, 0, n0.z + 0.03))
    for k in ("Head", "EyeW_L", "EyeW_R", "EyeP_L", "EyeP_R", "Mouth"):
        if k in partes:
            emparentar(partes[k], piv["cabeza"])
    if piel:
        mp = material(piel, nombre=f"{nombre}_Piel")
        for k in ("Head", "Neck", "Hand_L", "Hand_R", "ArmLo_L", "ArmLo_R"):
            if k in partes:
                pintar(partes[k], mp)
    if pelo:
        h0, h1 = _bbox(partes["Head"])
        r = (h1.x - h0.x) / 2
        hc = (h0 + h1) / 2
        cap = esfera(f"{nombre}_Pelo", r * 1.06, (hc.x, hc.y + 0.04 * r, hc.z + 0.32 * r), pelo, sub=2)
        cap.scale = (1.0, 1.0, 0.72)
        partes["Pelo"] = cap
        emparentar(cap, piv["cabeza"])
    raiz = vacio(f"{nombre}_raiz", (0, 0, 0))
    for k in list(piv.values()):
        if k.parent is None:
            emparentar(k, raiz)
    for k in ("Torso", "Neck"):
        emparentar(partes[k], raiz)
    emparentar(piv["cabeza"], raiz)
    raiz.location = loc
    raiz.rotation_euler = tuple(math.radians(a) for a in rot)
    raiz.scale = (escala,) * 3
    piv["raiz"] = raiz
    p = Personaje(nombre, partes, piv)
    _personajes.append(p)
    return p


# Piezas que tienen que tocarse en un personaje entero (para el gate de stills).
_UNIONES = [("Neck", "Torso"), ("Head", "Neck")] + [
    par for lado in ("L", "R") for par in (
        (f"Foot_{lado}", f"Leg_{lado}"), (f"Leg_{lado}", "Torso"), (f"ArmUp_{lado}", "Torso"),
        (f"ArmLo_{lado}", f"ArmUp_{lado}"), (f"Hand_{lado}", f"ArmLo_{lado}"))]


def _hueco(a, b):
    """Distancia entre las cajas (en mundo) de dos objetos; 0 si se tocan."""
    a0, a1 = _bbox(a)
    b0, b1 = _bbox(b)
    d = [max(0.0, b0[i] - a1[i], a0[i] - b1[i]) for i in range(3)]
    return math.sqrt(sum(x * x for x in d))


def revisar_personajes(tolerancia=0.015):
    """Lista de piezas separadas en el cuadro actual (pies flotando, brazos sueltos...).

    Lo usa build_shots.py al sacar cada still; stills_check.py falla si hay alguna.
    """
    bpy.context.view_layer.update()
    out = []
    for p in _personajes:
        for a, b in _UNIONES:
            oa, ob = p.partes.get(a), p.partes.get(b)
            if not oa or not ob or oa.hide_render or ob.hide_render:
                continue
            g = _hueco(oa, ob)
            if g > tolerancia:
                out.append(f"{p.nombre}: {a} separado de {b} ({g * 100:.1f} cm)")
    return out


# ─── cámara ──────────────────────────────────────────────────────────

def _mirar(cam, objetivo):
    d = Vector(objetivo) - cam.location
    cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()


def camara(loc, mira=(0, 0, 1), lente=35.0, u=None):
    cam = bpy.context.scene.camera
    cam.location = loc
    _mirar(cam, mira)
    cam.data.lens = lente
    if u is not None:
        cam.keyframe_insert("location", frame=f(u))
        cam.keyframe_insert("rotation_euler", frame=f(u))
        cam.data.keyframe_insert("lens", frame=f(u))
    return cam


def camara_libre(desde, hasta, rot=(0, 0, 0), lente=35.0, lente_final=None, u0=0.0, u1=1.0,
                 interp="BEZIER"):
    """Cámara con giro fijo en grados (no apunta a un punto): planos cenitales o casi cenitales
    donde se quiere que el 'arriba' del cuadro sea un eje concreto. rot=(0, 0, 0) mira hacia
    abajo (-Z) con +Y arriba del cuadro; rot=(0, -40, 0) además inclina hacia +X."""
    cam = bpy.context.scene.camera
    r = tuple(math.radians(a) for a in rot)
    for u, loc, lens in ((u0, desde, lente), (u1, hasta, lente_final or lente)):
        clave(cam, "location", loc, u, interp)
        clave(cam, "rotation_euler", r, u, interp)
        clave(cam.data, "lens", lens, u, interp)
    return cam


def mover_camara(desde, hasta, mira=(0, 0, 1), mira_final=None, lente=35.0, lente_final=None,
                 u0=0.0, u1=1.0, interp="BEZIER"):
    """Movimiento de cámara (push-in, pan, dolly) entre u0 y u1."""
    cam = camara(desde, mira, lente, u=u0)
    camara(hasta, mira_final or mira, lente_final or lente, u=u1)
    _set_interp(cam, interp)
    _set_interp(cam.data, interp)
    return cam


def camara_psx(desde, hasta=None, mira=(0, 0, 1), mira_final=None, lente=35.0, lente_final=None):
    """Exactamente dos claves LINEAR, inicio/fin. hasta=None produce plano fijo.

    Elimina animación anterior de cámara/lente; no añade frenado en el corte.
    Posición, rotación Euler y lente interpolan linealmente entre los extremos.
    """
    cam = bpy.context.scene.camera
    cam.animation_data_clear()
    cam.data.animation_data_clear()
    cam.rotation_mode = "XYZ"
    cam.data.dof.use_dof = False
    if _shot["f1"] <= _shot["f0"]:
        raise ValueError("camara_psx necesita un plano de al menos dos cuadros")
    camara(desde, mira, lente, u=0)
    initial_rotation = cam.rotation_euler.copy()
    camara(desde if hasta is None else hasta, mira if mira_final is None else mira_final,
           lente if lente_final is None else lente_final)
    cam.rotation_euler.make_compatible(initial_rotation)
    cam.keyframe_insert("location", frame=f(1))
    cam.keyframe_insert("rotation_euler", frame=f(1))
    cam.data.keyframe_insert("lens", frame=f(1))
    _set_interp(cam, "LINEAR")
    _set_interp(cam.data, "LINEAR")
    return cam


def temblor(obj, fuerza=0.03, u0=0.0, u1=1.0, cada=2):
    """Sacudida (impacto, susto). Mete claves aleatorias de ubicación."""
    base = obj.location.copy()
    fr0, fr1 = f(u0), f(u1)
    for fr in range(fr0, fr1 + 1, cada):
        k = 1.0 - (fr - fr0) / max(1, fr1 - fr0)
        obj.location = base + Vector([random.uniform(-1, 1) * fuerza * k for _ in range(3)])
        obj.keyframe_insert("location", frame=fr)
    obj.location = base
    obj.keyframe_insert("location", frame=fr1 + 1)
    return obj


def parpadeo(obj, u0, u1, veces=4, prop="scale", a=1.0, b=1.4):
    """Pulso repetido (latido, alarma, chispa) en escala."""
    n = max(1, veces * 2)
    for i in range(n + 1):
        v = a if i % 2 == 0 else b
        clave(obj, prop, (v, v, v), u0 + (u1 - u0) * i / n)
    return obj


def visible(obj, desde_u, hasta_u=None):
    """Aparece en desde_u (y desaparece en hasta_u)."""
    for o in [obj] + list(obj.children_recursive):
        o.hide_render = True
        o.keyframe_insert("hide_render", frame=max(1, f(desde_u) - 1))
        o.hide_render = False
        o.keyframe_insert("hide_render", frame=f(desde_u))
        if hasta_u is not None:
            o.hide_render = True
            o.keyframe_insert("hide_render", frame=f(hasta_u))
    return obj


def brillo_animado(mat, valores, us, interp="BEZIER"):
    """Anima la emisión de un material: valores[i] en la fracción us[i] (latidos, apagones)."""
    sock = mat.node_tree.nodes.get("Principled BSDF").inputs["Emission Strength"]
    if tuple(mat.node_tree.nodes.get("Principled BSDF").inputs["Emission Color"].default_value)[:3] == (0, 0, 0):
        mat.node_tree.nodes.get("Principled BSDF").inputs["Emission Color"].default_value = \
            mat.node_tree.nodes.get("Principled BSDF").inputs["Base Color"].default_value
    for v, u in zip(valores, us):
        sock.default_value = v
        sock.keyframe_insert("default_value", frame=f(u))
    _set_interp(mat.node_tree, interp)
    return mat


def color_animado(mat, colores, us, interp="BEZIER"):
    """Anima el color de un material (un cerebro que se apaga a gris, un nervio que se pone rojo)."""
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    for c, u in zip(colores, us):
        col = hexa(c)
        for k in ("Base Color", "Emission Color"):
            bsdf.inputs[k].default_value = col
            bsdf.inputs[k].keyframe_insert("default_value", frame=f(u))
    _set_interp(mat.node_tree, interp)
    return mat


def mano(nombre, loc, escala=1.0, color="#EBC29A", rot=(0, 0, 0)):
    """Mano low-poly (palma + 4 dedos + pulgar) con los dedos hacia +Z. Devuelve el vacío padre.

    Sirve para que un cilindro se lea como brazo (rayos X, cortes). color puede ser un material.
    """
    raiz = vacio(nombre, (0, 0, 0))
    piezas = [caja(f"{nombre}_palma", (0.17, 0.07, 0.16), (0, 0, 0.08), None)]
    for i in range(4):
        x = -0.06 + 0.04 * i
        largo = 0.11 if i in (1, 2) else 0.09
        piezas.append(caja(f"{nombre}_dedo{i}", (0.034, 0.06, largo), (x, 0, 0.16 + largo / 2), None))
    piezas.append(caja(f"{nombre}_pulgar", (0.035, 0.06, 0.09), (0.1, 0, 0.07), None, rot=(0, -40, 0)))
    for o in piezas:
        pintar(o, color)
        emparentar(o, raiz)
    raiz.location = loc
    raiz.rotation_euler = tuple(math.radians(a) for a in rot)
    raiz.scale = (escala,) * 3
    return raiz


def zzz(loc, u0=0.0, u1=1.0, color="#FFFFFF", tam=0.22, brillo=1.5, rot=(90, 0, 0)):
    """Tres Z que suben y crecen (personaje dormido). brillo alto = se leen en cuartos oscuros;
    rot = hacia dónde miran (por defecto a la cámara frontal, -Y)."""
    out = []
    for i in range(3):
        t = texto("Z", (loc[0] + 0.12 * i, loc[1], loc[2] + 0.18 * i), tam=tam * (0.7 + 0.25 * i),
                  color=color, brillo=brillo, rot=rot)
        a = u0 + (u1 - u0) * i / 3.0
        clave(t, "location", (loc[0] + 0.12 * i, loc[1], loc[2] + 0.18 * i), a)
        clave(t, "location", (loc[0] + 0.12 * i + 0.15, loc[1], loc[2] + 0.18 * i + 0.45), min(1.0, a + 0.6))
        out.append(t)
    return out


def cama(x=0.0, y=0.0, largo=2.3, ancho=1.2, color_marco="#8B5A3C", color_colchon="#F4F1EA",
         color_almohada="#FFFFFF", color_manta="#E85D75"):
    """Cama low-poly. Cabecera en -X. Devuelve la altura del colchón."""
    caja("Cama_marco", (largo, ancho, 0.35), (x, y, 0.175), color_marco)
    caja("Cama_cabecera", (0.12, ancho, 1.0), (x - largo / 2, y, 0.5), color_marco)
    caja("Cama_colchon", (largo - 0.1, ancho - 0.06, 0.25), (x, y, 0.475), color_colchon)
    caja("Cama_almohada", (0.45, 0.75, 0.14), (x - largo / 2 + 0.35, y + 0.1, 0.67), color_almohada)
    return 0.6
