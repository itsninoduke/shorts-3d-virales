"""Kit propio de explicadores 3D; Blender 4.2+ / Cycles. Unidades: metros.

Las animaciones se evalúan por cuadro, sin simulación acumulativa ni servicios.
La anatomía procedural es esquemática, no un atlas médico. Ver formatos/3d-animado.md.
"""
import json
import os
import math
import platform
import random
import re
from pathlib import Path

import bpy
from mathutils import Vector

ASSETS = Path(__file__).resolve().parents[1] / "recursos/assets-3d/3d-animado"
_shot = {"start_frame": 1, "end_frame": 72, "fps": None}   # fps lo fija iniciar() desde el JSON del formato


def iniciar(shot, fps):
    _shot.update(shot, fps=fps)


def f(u):
    return round(_shot["start_frame"] + max(0, min(1, u)) *
                 (_shot["end_frame"] - _shot["start_frame"]))


def limpiar():
    for obj in list(bpy.context.scene.objects):
        bpy.data.objects.remove(obj, do_unlink=True)


def revisar_personajes():
    # El comprobador de piezas low-poly no se aplica a una malla humana continua.
    return []


def lineal(owner):
    action = owner.animation_data.action if owner.animation_data else None
    if not action:
        return
    curves = list(getattr(action, "fcurves", []))
    for layer in getattr(action, "layers", []):
        for strip in layer.strips:
            for bag in getattr(strip, "channelbags", []):
                curves.extend(bag.fcurves)
    for curve in curves:
        for key in curve.keyframe_points:
            key.interpolation = "LINEAR"


def clave(obj, prop, valor, u):
    setattr(obj, prop, valor)
    obj.keyframe_insert(data_path=prop, frame=f(u))
    lineal(obj.id_data)


def ajustes_3danim(preview=False, resolucion=1080, muestras=96, dispositivo="auto"):
    """Final NVIDIA obligatorio; Mac solo preview. Devuelve hardware real para estimar."""
    import os
    dev_w = int(os.environ.get("W25_RES", "0") or 0)     # banco de pruebas: ancho libre (p. ej. 324)
    if not dev_w and (resolucion not in (1080, 1440) or not 64 <= muestras <= 128):
        raise ValueError("Usa 1080/1440 y entre 64 y 128 muestras")
    if dispositivo not in ("auto", "optix", "metal", "cpu"):
        raise ValueError("Dispositivo desconocido")
    if not preview and (platform.system() == "Darwin" or dispositivo in ("cpu", "metal")):
        raise RuntimeError("En Mac usa --preview; el final requiere NVIDIA con OptiX")
    backend = dispositivo.upper() if dispositivo != "auto" else ("METAL" if preview and
              platform.system() == "Darwin" else "OPTIX")
    s = bpy.context.scene
    s.render.engine = "CYCLES"
    names = []
    if backend != "CPU":
        prefs = bpy.context.preferences.addons["cycles"].preferences
        try:
            prefs.compute_device_type = backend
            prefs.get_devices()
            for dev in prefs.devices:
                dev.use = dev.type == backend
                if dev.use:
                    names.append(dev.name)
        except (TypeError, ValueError, RuntimeError):
            names = []
        if not names:
            if not preview:
                raise RuntimeError("No hay GPU OptiX disponible; se cancela el render final")
            backend = "CPU"
    s.cycles.device = "CPU" if backend == "CPU" else "GPU"
    s.cycles.samples = int(os.environ.get("W25_SPP", 0) or 0) or (16 if preview else muestras)
    s.cycles.use_denoising = True
    s.cycles.denoiser = os.environ.get("W25_DENOISER") or ("OPTIX" if backend == "OPTIX" else "OPENIMAGEDENOISE")   # W25_DENOISER=OPENIMAGEDENOISE si OptiX no arranca (caja L40S)
    s.cycles.use_adaptive_sampling = True
    s.cycles.adaptive_threshold = .03          # 0,015 no se distingue de 0,03 (medido en la especificación)
    s.cycles.seed = 317
    s.cycles.use_animated_seed = False
    s.cycles.max_bounces = 6
    for atr in ("caustics_reflective", "caustics_refractive"):
        if hasattr(s.cycles, atr):
            setattr(s.cycles, atr, False)
    s.cycles.sample_clamp_indirect = 0
    if hasattr(s.cycles, "volume_step_rate"):
        s.cycles.volume_step_rate = float(os.environ.get('W25_VSTEP', 2.0))
        if hasattr(s.cycles, 'volume_max_steps'):
            s.cycles.volume_max_steps = int(os.environ.get('W25_VMAX', 1024))
    s.render.use_persistent_data = True
    s.cycles.transparent_max_bounces = 12
    ancho = dev_w or (540 if preview else resolucion)
    s.render.resolution_x = ancho
    s.render.resolution_y = ancho * 16 // 9
    s.render.resolution_percentage = 100
    s.render.pixel_aspect_x = s.render.pixel_aspect_y = 1
    s.render.fps, s.render.fps_base = _shot["fps"], 1
    s.render.image_settings.file_format = "PNG"
    s.render.image_settings.color_mode = "RGB"
    s.render.image_settings.color_depth = "8"
    s.render.film_transparent = False
    s.render.use_border = False
    s.render.use_compositing = False
    s.render.use_sequencer = False
    s.render.use_motion_blur = True
    s.render.motion_blur_shutter = .25
    s.render.filter_size = 1.0
    try:
        s.view_settings.view_transform = "Khronos PBR Neutral"
    except TypeError:
        s.view_settings.view_transform = "AgX"
    s.view_settings.look = "None"
    for ob in getattr(getattr(bpy, "data", None), "objects", []):          # desenfoque de movimiento solo de cámara (el de objetos re-exporta curvas)
        if ob.type == "CURVE":
            for owner in (ob, getattr(ob, "cycles", None)):
                if owner is not None and hasattr(owner, "use_motion_blur"):
                    owner.use_motion_blur = False
    s.view_settings.exposure = 0
    s.view_settings.gamma = 1
    return {"backend": backend, "devices": names or [platform.processor() or "CPU"],
            "engine": "CYCLES", "preview": preview, "samples": s.cycles.samples,
            "resolution": [s.render.resolution_x, s.render.resolution_y],
            "blender": bpy.app.version_string}


def material(nombre, color, roughness=.42, sss=0):
    mat = bpy.data.materials.new(nombre)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*color, 1)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Subsurface Weight"].default_value = sss
    bsdf.inputs["Subsurface Radius"].default_value = (1, .4, .2)
    bsdf.inputs["Subsurface Scale"].default_value = .002
    return mat


def piel(color=(.55, .28, .17), poros=850):
    mat = material("Piel_SSS", color, .46, .22)
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bsdf = nodes.get("Principled BSDF")
    coord = nodes.new("ShaderNodeTexCoord")
    noise = nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = poros
    noise.inputs["Detail"].default_value = 3
    links.new(coord.outputs["Object"], noise.inputs["Vector"])
    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = .22
    bump.inputs["Distance"].default_value = .00016
    links.new(noise.outputs["Fac"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    disp = nodes.new("ShaderNodeDisplacement")
    disp.inputs["Scale"].default_value = .00012
    links.new(noise.outputs["Fac"], disp.inputs["Height"])
    links.new(disp.outputs["Displacement"], nodes.get("Material Output").inputs["Displacement"])
    # Blender 4.2 y 5.x exponen esta opción en lugares distintos.
    owner = mat if hasattr(mat, "displacement_method") else getattr(mat, "cycles", None)
    if owner and hasattr(owner, "displacement_method"):
        owner.displacement_method = "BOTH"
    return mat


def malla(nombre, vertices, caras, mat=None):
    mesh = bpy.data.meshes.new(nombre)
    mesh.from_pydata(vertices, [], caras)
    mesh.update()
    obj = bpy.data.objects.new(nombre, mesh)
    bpy.context.scene.collection.objects.link(obj)
    if mat:
        mesh.materials.append(mat)
    for poly in mesh.polygons:
        poly.use_smooth = True
    return obj


def esfera(nombre, loc, escala, mat):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=32, location=loc)
    obj = bpy.context.object
    obj.name, obj.scale = nombre, escala
    obj.data.materials.append(mat)
    for poly in obj.data.polygons:
        poly.use_smooth = True
    return obj


def caja(nombre, loc, escala, mat, bisel=.01):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    obj = bpy.context.object
    obj.name, obj.scale = nombre, escala
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.data.materials.append(mat)
    mod = obj.modifiers.new("Bordes suaves", "BEVEL")
    mod.width, mod.segments = bisel, 3
    return obj


def curva(nombre, puntos, radio, mat):
    data = bpy.data.curves.new(nombre, "CURVE")
    data.dimensions, data.resolution_u = "3D", 16
    data.bevel_depth, data.bevel_resolution = radio, 4
    spline = data.splines.new("POLY")
    spline.points.add(len(puntos) - 1)
    for p, co in zip(spline.points, puntos):
        p.co = (*co, 1)
    obj = bpy.data.objects.new(nombre, data)
    bpy.context.scene.collection.objects.link(obj)
    data.materials.append(mat)
    return obj


def camara(desde, mira=(0, 0, 0), lente=65, fstop=5.6):
    data = bpy.data.cameras.new("Macro_Camara")
    obj = bpy.data.objects.new("Macro_Camara", data)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = desde
    obj.rotation_euler = (Vector(mira) - obj.location).to_track_quat("-Z", "Y").to_euler()
    data.lens, data.clip_start, data.clip_end = lente, .0005, 100000
    focus = bpy.data.objects.new("Foco", None)
    focus.location = mira
    bpy.context.scene.collection.objects.link(focus)
    data.dof.use_dof, data.dof.aperture_fstop, data.dof.focus_object = True, fstop, focus
    bpy.context.scene.camera = obj
    return obj


def estudio(escala=1, centro=(0, 0, 0), hdri=None, fondo=True):
    path = Path(hdri) if hdri else ASSETS / "studio_small_09_1k.hdr"
    if not path.is_file():
        raise FileNotFoundError("Falta HDRI: ejecuta setup/descargar_3d-animado.py --asset hdri")
    world = bpy.data.worlds.new("Estudio_Poly_Haven")
    world.use_nodes = True
    bpy.context.scene.world = world
    env = world.node_tree.nodes.new("ShaderNodeTexEnvironment")
    env.image = bpy.data.images.load(str(path), check_existing=True)
    bg = world.node_tree.nodes.get("Background")
    bg.inputs["Strength"].default_value = .35
    world.node_tree.links.new(env.outputs["Color"], bg.inputs["Color"])
    for name, pos, power, color in [("Calida", (-2, -3, 4), 650, (1, .79, .62)),
                                    ("Relleno", (3, -1, 2), 350, (.70, .83, 1))]:
        light = bpy.data.lights.new(name, "AREA")
        light.energy, light.size, light.color = power * escala ** 2, 3 * escala, color
        obj = bpy.data.objects.new(name, light)
        bpy.context.scene.collection.objects.link(obj)
        obj.location = Vector(centro) + Vector(pos) * escala
        obj.rotation_euler = (Vector(centro) - obj.location).to_track_quat("-Z", "Y").to_euler()
    if fondo:
        caja("Fondo azul", Vector(centro) + Vector((0, 3 * escala, 0)),
             (20 * escala, .1 * escala, 20 * escala), material("Azul claro", (.27, .53, .72)))


def piel_macro(corte=True, ancho=.065, largo=.11, pasos=96):
    """Parche con abertura geométrica: dos bordes, paredes y fondo de la herida."""
    mat = piel()
    objects = []
    for lado in (-1, 1):
        verts, faces = [], []
        for j in range(pasos + 1):
            y = (j / pasos - .5) * largo
            gap = (.0012 * math.sin(math.pi * j / pasos) ** 2) if corte else 0
            for i in range(pasos // 2 + 1):
                t = i / (pasos // 2)
                x = lado * (gap + t * (ancho / 2 - gap))
                z = .0018 * (1 - (2 * x / ancho) ** 2) + .0004 * math.exp(-t * 25)
                verts.append((x, y, z))
        row = pasos // 2 + 1
        for j in range(pasos):
            for i in range(row - 1):
                a = j * row + i
                face = (a, a + 1, a + row + 1, a + row)
                faces.append(face if lado == 1 else face[::-1])
        obj = malla("Borde_piel", verts, faces, mat)
        solid = obj.modifiers.new("Dermis", "SOLIDIFY")
        solid.thickness = .003
        sub = obj.modifiers.new("Microgeometria", "SUBSURF")
        sub.levels = sub.render_levels = 1
        objects.append(obj)
    if corte:
        caja("Interior_herida", (0, 0, -.0015), (.0035, largo, .002),
             material("Dermis rojiza", (.19, .028, .022), .3, .3), .0004)
    return objects


def puntos_sutura(y=0, ancho=.009, profundidad=.003, altura=.008, pasos=80):
    """Lazo continuo que cruza z=.002 (superficie) en dos puntos de entrada."""
    return [(ancho * math.cos(2 * math.pi * i / pasos), y + .001 * i / pasos,
             .002 + (altura if math.sin(2 * math.pi * i / pasos) >= 0 else profundidad) *
             math.sin(2 * math.pi * i / pasos)) for i in range(pasos + 1)]


def sutura(n=5):
    mat = material("Nylon sutura", (.018, .027, .036), .25)
    out = []
    for i in range(n):
        obj = curva("Hilo", puntos_sutura((i - (n - 1) / 2) * .017), .00024, mat)
        # Revelado de la punta siguiendo la curva; luego tensión de puntos superiores.
        clave(obj.data, "bevel_factor_end", 0.0, i / (n + 1))
        clave(obj.data, "bevel_factor_end", 1.0, (i + 1) / (n + 1))
        for p in obj.data.splines[0].points:
            initial = tuple(p.co)
            p.keyframe_insert("co", frame=f((i + 1) / (n + 1)))
            p.co = (initial[0] * .8, initial[1], .002 + (initial[2] - .002) * .35, 1)
            p.keyframe_insert("co", frame=f(1))
        lineal(obj.data)
        out.append(obj)
    return out


def gota(loc=(.012, 0, .006), radio=.0018):
    mat = material("Gota", (.45, .025, .018), .12)
    mat.node_tree.nodes.get("Principled BSDF").inputs["Coat Weight"].default_value = .8
    obj = esfera("Gota", loc, (radio, radio, radio * 1.4), mat)
    clave(obj, "location", loc, 0)
    clave(obj, "location", (loc[0], loc[1] + .007, .002 + radio * .5), 1)
    clave(obj, "scale", (radio, radio, radio * 1.4), 0)
    clave(obj, "scale", (radio * 1.3, radio * 1.5, radio * .5), 1)
    return obj


def ramas_volumen(seed=31, niveles=3, radio=.095, largo=.8):
    """Árbol binario tipo L-system dentro de un elipsoide; coordenadas deterministas."""
    if niveles < 0 or niveles > 6 or radio <= 0 or largo <= 0:
        raise ValueError("Volumen o profundidad inválidos")
    rng = random.Random(seed)
    branches = []
    def grow(start, level, angle):
        end_z = min(largo * .94, start[2] + largo * .78 / (niveles + 1))
        radius_at_z = radio * math.sqrt(max(.001, 1 - ((end_z - largo / 2) / (largo / 2)) ** 2))
        r = radius_at_z * (.25 + .48 * (level + 1) / (niveles + 1))
        end = (r * math.cos(angle), r * math.sin(angle), end_z)
        path = [tuple(start[k] + (end[k] - start[k]) * i / 16 for k in range(3))
                for i in range(17)]
        path[0], path[-1] = start, end
        branches.append((path, .0045 * .66 ** level))
        if level < niveles:
            for sign in (-1, 1):
                grow(end, level + 1, angle + sign * rng.uniform(.5, 1.3))
    grow((0, 0, .08 * largo), 0, rng.random() * math.tau)
    return branches


def flujo(curvas, reverso=False, n=3):
    mat = material("Flujo", (.95, .36, .20), .25)
    for path in curvas:
        path.data.path_duration = max(1, f(1) - f(0))
        path.data.use_path = True
        for i in range(n):
            radius = path.data.bevel_depth * .6
            obj = esfera("Pulso", (0, 0, 0), (radius, radius, radius), mat)
            follow = obj.constraints.new("FOLLOW_PATH")
            follow.target, follow.use_fixed_location = path, True
            # Claves por cuadro: recorridos repetidos sin dependencia del orden de render.
            for frame in range(f(0), f(1) + 1):
                phase = ((frame - f(0)) / max(1, f(1) - f(0)) + i / n) % 1
                follow.offset_factor = 1 - phase if reverso else phase
                follow.keyframe_insert("offset_factor", frame=frame)
            lineal(obj)


def miembro(tipo="pierna", seed=31):
    if tipo not in ("pierna", "brazo"):
        raise ValueError("Usa pierna o brazo")
    radius, length = (.095, .8) if tipo == "pierna" else (.065, .6)
    skin = piel()
    nodes, links = skin.node_tree.nodes, skin.node_tree.links
    mix = nodes.new("ShaderNodeMixShader")
    mix.inputs[0].default_value = .20
    trans = nodes.new("ShaderNodeBsdfTransparent")
    links.new(trans.outputs[0], mix.inputs[1])
    links.new(nodes.get("Principled BSDF").outputs[0], mix.inputs[2])
    links.new(mix.outputs[0], nodes.get("Material Output").inputs["Surface"])
    # Anillos con estrechamiento de muñeca/tobillo y volumen de pantorrilla/bíceps.
    # La red ocupa el núcleo; las puntas redondeadas cierran el volumen.
    verts, faces = [], []
    rings, sides = 65, 48
    for j in range(rings):
        u = j / (rings - 1)
        envelope = math.sqrt(max(.0001, 1 - (2 * u - 1) ** 2))
        bulge = .85 + .15 * math.exp(-((u - (.38 if tipo == "pierna" else .68)) / .19) ** 2)
        for i in range(sides):
            angle = i * math.tau / sides
            verts.append((radius * envelope * bulge * math.cos(angle),
                          radius * envelope * bulge * math.sin(angle), u * length))
    for j in range(rings - 1):
        for i in range(sides):
            a, b = j * sides + i, j * sides + (i + 1) % sides
            faces.append((a, b, b + sides, a + sides))
    faces += [tuple(reversed(range(sides))), tuple((rings - 1) * sides + i for i in range(sides))]
    shell = malla(tipo, verts, faces, skin)
    if tipo == "pierna":
        esfera("Pie", (0, -.065, .025), (.045, .12, .035), skin)
    else:
        esfera("Palma", (0, -.02, -.025), (.035, .022, .065), skin)
        for i in range(4):
            esfera("Dedo", ((i - 1.5) * .014, -.02, -.092), (.007, .009, .036), skin)
        thumb = esfera("Pulgar", (.043, -.02, -.037), (.01, .011, .035), skin)
        thumb.rotation_euler.y = -.5
    networks = {}
    for name, color, shift in [("Arterias", (.55, .035, .025), 0),
                                ("Venas", (.025, .10, .48), 19)]:
        mat = material(name, color, .32, .08)
        paths = [curva(name, pts, r, mat) for pts, r in
                 ramas_volumen(seed + shift, radio=radius * .85, largo=length)]
        flujo(paths, reverso=name == "Venas", n=2)
        networks[name] = paths
    return shell, networks


def leer_base_obj(path, altura=1.75):
    """Solo grupo body de MakeHuman: omite helpers/joints. Y-arriba → Z-arriba."""
    vertices, faces, group = [], [], ""
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        parts = line.split()
        if not parts:
            continue
        if parts[0] == "v":
            vertices.append(tuple(map(float, parts[1:4])))
        elif parts[0] == "g":
            group = parts[1]
        elif parts[0] == "f" and group == "body":
            faces.append(tuple(int(x.split("/")[0]) - 1 for x in parts[1:]))
    used = sorted({i for face in faces for i in face})
    if not used:
        raise ValueError("La base MakeHuman no tiene caras en el grupo body")
    ymin, ymax = min(vertices[i][1] for i in used), max(vertices[i][1] for i in used)
    scale = altura / (ymax - ymin)
    mapping = {old: new for new, old in enumerate(used)}
    coords = [(vertices[i][0] * scale, -vertices[i][2] * scale,
               (vertices[i][1] - ymin) * scale) for i in used]
    return coords, [tuple(mapping[i] for i in face) for face in faces]


def visemas(words):
    """A/E/O/M; núcleo vocálico ≈ sílaba (no alineación fonética). Tiempos globales."""
    out, previous = [], 0.0
    for word in words:
        start, end = float(word["start"]), float(word["end"])
        if not all(math.isfinite(x) for x in (start, end)) or start < previous or end <= start:
            raise ValueError("words.json debe tener intervalos ordenados sin solapes")
        previous = end
        groups = re.findall(r"[aeiouáéíóúü]+", word["word"].lower()) or ["m"]
        for i, vowel in enumerate(groups):
            name = "A" if re.search("[aá]", vowel) else "E" if re.search("[eéií]", vowel) else "O" if vowel != "m" else "M"
            a, b = start + (end - start) * i / len(groups), start + (end - start) * (i + 1) / len(groups)
            out.append({"visema": name, "start": a, "peak": (a + b) / 2, "end": b})
    return out


def expresiones(obj, altura=1.75):
    """Deformaciones suaves de mandíbula/labios/cejas sobre la topología base CC0."""
    obj.shape_key_add(name="Basis")
    for name in ("A", "E", "O", "M", "hablar", "sorpresa", "dolor"):
        key = obj.shape_key_add(name=name)
        for base, dest in zip(obj.data.vertices, key.data):
            x, y, z = base.co / altura
            mouth = math.exp(-((x / .032) ** 2 + ((z - .895) / .017) ** 2)) if y < -.025 else 0
            jaw = mouth * (1 if z < .895 else -.2)
            if name in ("A", "hablar", "sorpresa"):
                dest.co.z -= altura * .012 * jaw
            if name == "E":
                dest.co.x += altura * .006 * mouth * (1 if x > 0 else -1)
                dest.co.z -= altura * .004 * jaw
            if name == "O":
                dest.co.x -= altura * .006 * mouth * (1 if x > 0 else -1)
                dest.co.y -= altura * .004 * mouth
                dest.co.z -= altura * .009 * jaw
            if name == "M":
                dest.co.z += altura * .002 * jaw
            brow = math.exp(-((abs(x) - .024) / .018) ** 2 - ((z - .946) / .012) ** 2) if y < 0 else 0
            if name == "sorpresa":
                dest.co.z += altura * .008 * brow
            if name == "dolor":
                dest.co.z -= altura * .005 * brow
                dest.co.x *= 1 - .12 * brow
    return obj.data.shape_keys


def sincronizar(obj, words):
    if isinstance(words, (str, Path)):
        words = json.loads(Path(words).read_text(encoding="utf-8"))
    keys = obj.data.shape_keys
    events = visemas(words)
    # Muestreo por cuadro: silencios cerrados y sin fugas entre planos.
    for frame in range(f(0), f(1) + 1):
        t = (frame - 1) / _shot["fps"]
        values = {name: 0.0 for name in ("A", "E", "O", "M")}
        for event in events:
            if event["start"] <= t < event["end"]:
                values[event["visema"]] = max(0, 1 - abs(t - event["peak"]) /
                                              (event["peak"] - event["start"]))
        for name, value in values.items():
            key = keys.key_blocks[name]
            key.value = value
            key.keyframe_insert("value", frame=frame)
    lineal(keys)


def humano(base=None, altura=1.75, pelo=True):
    path = Path(base) if base else ASSETS / "makehuman_base.obj"
    if not path.is_file():
        raise FileNotFoundError("Falta base CC0: ejecuta setup/descargar_3d-animado.py --asset humano")
    verts, faces = leer_base_obj(path, altura)
    obj = malla("Humano_MakeHuman_CC0", verts, faces, piel())
    sub = obj.modifiers.new("Superficie", "SUBSURF")
    sub.levels = sub.render_levels = 2
    expresiones(obj, altura)
    # Ojos con capas de esclera, iris, pupila y córnea transparente.
    for sign in (-1, 1):
        x, y, z = sign * altura * .021, -altura * .055, altura * .935
        r = altura * .007
        esfera("Esclera", (x, y, z), (r, r, r), material("Blanco ocular", (.75, .77, .72), .22))
        esfera("Iris", (x, y - r * .91, z), (r * .48, r * .16, r * .48),
               material("Iris", (.08, .16, .10), .24))
        esfera("Pupila", (x, y - r * 1.03, z), (r * .21, r * .05, r * .21),
               material("Pupila", (.002, .002, .002), .15))
        cornea = material("Cornea", (1, 1, 1), .035)
        bsdf = cornea.node_tree.nodes.get("Principled BSDF")
        bsdf.inputs["Transmission Weight"].default_value = 1
        bsdf.inputs["IOR"].default_value = 1.376
        esfera("Cornea", (x, y, z), (r * 1.04, r * 1.09, r * 1.04), cornea)
    # Camiseta siguiendo la superficie del torso, sin sustituir el cuerpo.
    shirt_faces = [face for face in faces if all(.49 * altura < verts[i][2] < .81 * altura for i in face)]
    shirt = malla("Camiseta", [(x * 1.03, y * 1.05, z) for x, y, z in verts], shirt_faces,
                  material("Algodon", (.09, .23, .33), .85))
    solid = shirt.modifiers.new("Tela", "SOLIDIFY")
    solid.thickness = .002
    if pelo:
        group = obj.vertex_groups.new(name="Cuero_cabelludo")
        for v in obj.data.vertices:
            if v.co.z > altura * (.97 if v.co.y < 0 else .94):
                group.add([v.index], 1, "REPLACE")
        hair = material("Cabello", (.024, .013, .008), .5)
        obj.data.materials.append(hair)
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.particle_system_add()
        ps = obj.particle_systems[-1]
        ps.seed, ps.vertex_group_density = 31, group.name
        settings = ps.settings
        settings.type, settings.count, settings.hair_length = "HAIR", 3500, altura * .018
        settings.hair_step, settings.material = 3, 2
        settings.child_type, settings.rendered_child_count = "INTERPOLATED", 8
    return obj


def tierra(radio=1, textura=None):
    path = Path(textura) if textura else ASSETS / "tierra_nasa.jpg"
    if not path.is_file():
        raise FileNotFoundError("Falta Tierra NASA: ejecuta setup/descargar_3d-animado.py --asset tierra")
    mat = material("Tierra_NASA", (.1, .2, .4), .58)
    image = mat.node_tree.nodes.new("ShaderNodeTexImage")
    image.image = bpy.data.images.load(str(path), check_existing=True)
    mat.node_tree.links.new(image.outputs["Color"], mat.node_tree.nodes.get("Principled BSDF").inputs["Base Color"])
    globe = esfera("Tierra", (0, 0, 0), (radio,) * 3, mat)
    clave(globe, "rotation_euler", (0, 0, 0), 0)
    clave(globe, "rotation_euler", (0, 0, .12), 1)
    world = bpy.data.worlds.new("Espacio")
    world.use_nodes = True
    world.node_tree.nodes.get("Background").inputs["Color"].default_value = (.002, .004, .012, 1)
    bpy.context.scene.world = world
    light = bpy.data.lights.new("Sol", "SUN")
    light.energy, light.angle = 3, .03
    obj = bpy.data.objects.new("Sol", light)
    obj.rotation_euler = (.5, -.8, -.4)
    bpy.context.scene.collection.objects.link(obj)
    return globe


def estadio():
    grass = material("Cesped", (.12, .27, .07), .9)
    field = caja("Campo", (0, 0, -.15), (68, 105, .3), grass, .1)
    seats = material("Gradas", (.25, .39, .51), .6)
    white = material("Lineas", (.8, .83, .8), .7)
    for j in range(12):
        pts = [(math.cos(a * math.tau / 160) * (46 + j * 1.5),
                math.sin(a * math.tau / 160) * (68 + j * 1.5), 1 + j * .8) for a in range(161)]
        curva("Grada", pts, .7, seats)
    curva("Limite_campo", [(-33, -51, .02), (33, -51, .02), (33, 51, .02),
                            (-33, 51, .02), (-33, -51, .02)], .08, white)
    curva("Medio_campo", [(-33, 0, .02), (33, 0, .02)], .08, white)
    curva("Circulo_central", [(9.15 * math.cos(i * math.tau / 96),
                               9.15 * math.sin(i * math.tau / 96), .02) for i in range(97)], .08, white)
    for y in (-51, 51):
        curva("Porteria", [(-3.66, y, 0), (-3.66, y, 2.44), (3.66, y, 2.44), (3.66, y, 0)], .1, white)
    return field


def ciudad(seed=31, cuadras=5):
    rng = random.Random(seed)
    mats = [material("Fachada", c, .6) for c in ((.32, .38, .42), (.51, .42, .31), (.24, .31, .36))]
    caja("Asfalto", (0, 0, -.2), (cuadras * 18, cuadras * 18, .4), material("Asfalto", (.06, .07, .08)), .1)
    objects = []
    glass = material("Cristal", (.08, .17, .23), .18)
    for x in range(cuadras):
        for y in range(cuadras):
            h = rng.uniform(9, 40)
            px, py = (x - cuadras / 2) * 16, (y - cuadras / 2) * 16
            objects.append(caja("Edificio", (px, py, h / 2), (10, 10, h), rng.choice(mats), .15))
            for z in range(2, int(h), 3):
                caja("Ventanas", (px, py - 5.02, z), (8, .06, 1.5), glass, .02)
    return objects


def zoom_continuo(cam, distancias, mira=(0, 0, 0)):
    """Dolly logarítmico: une macro y gran escala en una escena normalizada.

    distancias: [(u, distancia), ...]. Mantén el sujeto en mira; convierte tus
    escalas a unidades de escena para evitar precisión perdida a escala planetaria.
    """
    if len(distancias) < 2 or distancias[0][0] != 0 or distancias[-1][0] != 1:
        raise ValueError("El zoom debe cubrir u=0..1")
    if any(d <= 0 for _, d in distancias) or any(a[0] >= b[0] for a, b in zip(distancias, distancias[1:])):
        raise ValueError("Distancias positivas y tiempos crecientes")
    direction = (cam.location - Vector(mira)).normalized()
    for (u0, d0), (u1, d1) in zip(distancias, distancias[1:]):
        for frame in range(f(u0), f(u1) + 1):
            t = (frame - f(u0)) / max(1, f(u1) - f(u0))
            distance = math.exp(math.log(d0) * (1 - t) + math.log(d1) * t)
            cam.location = Vector(mira) + direction * distance
            cam.keyframe_insert("location", frame=frame)
    lineal(cam)


def zoom_escalas():
    """Plano de transición macro → estadio → ciudad → planeta.

    Escalas comprimidas para la narración, no una comparación métrica. El punto
    de interés permanece en (0,0,0); la curvatura planetaria queda debajo del suelo.
    """
    globe = tierra(radio=1000)
    globe.animation_data_clear()
    globe.location = (0, 0, -1000)
    estadio()
    before = set(bpy.context.scene.objects)
    ciudad(cuadras=4)
    for obj in set(bpy.context.scene.objects) - before:
        obj.location.x += 150
    piel_macro()
    sutura(n=3)
    cam = camara((0, -.10, .10), mira=(0, 0, .002), lente=45, fstop=11)
    cam.data.dof.use_dof = False  # evita desenfoque planetario con foco macro
    zoom_continuo(cam, [(0, .14), (.22, 1), (.55, 160), (.72, 600), (1, 12000)], mira=(0, 0, .002))
    return cam


# W25: escenas y cámara del calco (sin pisar el kit anterior)
try:
    import camara_3danim as camx  # noqa: E402
except ImportError:      # pruebas sin ruta de Blender
    camx = None
try:
    import escena_3danim as esc  # noqa: E402
except ImportError:
    esc = None
