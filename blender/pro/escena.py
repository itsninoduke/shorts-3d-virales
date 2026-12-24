"""Escena base: motor, color, cielo pintado, sol y acabado de cámara para el estilo cartoon pro."""
import math
import os
import bpy
from mathutils import Vector
import materiales as mat
import rutas

# clima: imagen de cielo, giro del panorama, luz difusa del cielo, sol (color, fuerza, tamaño), bruma, exposición
CLIMAS = {
    "dia": dict(img="cielo_dia.png", cielo=1.0, difusa=("#A9CBF2", 1.55), sol=("#FFF0D2", 5.4, .7), bruma=("#DCE9F2", .0), expo=0.0),
    "manana": dict(img="cielo_dia.png", cielo=1.0, difusa=("#B4CFEF", 1.40), sol=("#FFE2B0", 5.8, .8), bruma=("#F2E6CF", .0), expo=0.0),
    "tarde": dict(img="cielo_tarde.png", cielo=.95, difusa=("#B98BB0", .85), sol=("#FF9A4A", 5.4, 1.2), bruma=("#F0A060", .0), expo=0.0),
    "anochecer": dict(img="cielo_anochecer.png", cielo=.80, difusa=("#6470C4", 1.05), sol=("#9A96FF", 1.4, 4.0), bruma=("#3A2F55", .0), expo=0.0),
    "furia": dict(img="cielo_furia.png", cielo=1.25, difusa=("#96414C", .62), sol=("#FF7A50", 1.7, 2.0), bruma=("#5A1A1A", .0), expo=0.0),
    "noche": dict(img="cielo_noche.png", cielo=1.5, difusa=("#4668B4", .95), sol=("#A9C2FF", 1.35, 2.5), bruma=("#22365E", .0), expo=0.0),
}


def limpiar():
    bpy.ops.wm.read_factory_settings(use_empty=True)


GPUS = ("OPTIX", "CUDA", "HIP", "METAL", "ONEAPI")


def elegir_gpu(pedida=None):
    """Activa la primera GPU que haya en la máquina y devuelve su tipo; sin ninguna, `None` (CPU: el mismo cuadro, mucho más lento)."""
    p = bpy.context.preferences.addons["cycles"].preferences
    pedida = pedida or os.environ.get("CARTOON_GPU")
    for tipo in ([pedida] if pedida else GPUS):
        try:
            p.compute_device_type = tipo
        except TypeError:               # este Blender no trae ese motor
            continue
        p.get_devices()
        if any(d.type == tipo for d in p.devices):
            for d in p.devices:
                d.use = d.type == tipo
            return tipo
    p.compute_device_type = "NONE"
    print("AVISO: no hay GPU para Cycles; se dibuja con la CPU", flush=True)
    return None


def motor(res=(1080, 1920), muestras=64, fps=30, gpu=None, borroso=True):
    s = bpy.context.scene
    s.render.engine = "CYCLES"
    gpu = elegir_gpu(gpu)
    c = s.cycles
    c.device = "GPU" if gpu else "CPU"
    c.samples = muestras
    c.use_adaptive_sampling = True
    c.adaptive_threshold = .02
    c.adaptive_min_samples = 16
    c.use_denoising = True
    c.denoiser = "OPENIMAGEDENOISE"
    c.denoising_use_gpu = bool(gpu)
    c.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    c.max_bounces = 8
    c.diffuse_bounces = 3
    c.glossy_bounces = 3
    c.transmission_bounces = 4
    c.transparent_max_bounces = 24
    c.sample_clamp_indirect = 4
    c.sample_clamp_direct = 0
    c.caustics_reflective = c.caustics_refractive = False
    c.blur_glossy = 1.0
    s.render.use_persistent_data = True
    s.render.resolution_x, s.render.resolution_y = res
    s.render.resolution_percentage = 100
    s.render.fps = fps
    s.render.use_motion_blur = borroso
    s.render.motion_blur_shutter = .45
    s.view_settings.view_transform = "AgX"
    s.view_settings.look = "AgX - Medium High Contrast"
    s.view_settings.exposure = 0
    s.render.image_settings.file_format = "PNG"
    s.render.image_settings.color_mode = "RGB"
    s.render.image_settings.compression = 15
    return s


def cielo(clima="dia", giro=0.0, alto=66.0, ancho=150.0, fuerza=None, otro=None, base=.012):
    """Panorama pintado para cámara y reflejos; luz difusa lisa del mismo tono para iluminar sin ruido.

    `giro`: grados de azimut que quedan en el centro de la imagen (0 = +Y). `ancho`/`alto`: grados que cubre. `base`: a qué
    altura de la imagen (0 a 1) cae el horizonte; con lente larga solo se ve la bruma de abajo, y subirla trae el azul.
    `otro`: segundo clima al que se pasa animando el nodo `cambio` de 0 a 1.
    """
    k = CLIMAS[clima]
    s = bpy.context.scene
    w = bpy.data.worlds.new("cielo_" + clima)
    s.world = w
    w.use_nodes = True
    n, l = w.node_tree.nodes, w.node_tree.links
    n.clear()
    tc = n.new("ShaderNodeTexCoord")
    rota = n.new("ShaderNodeVectorRotate"); rota.name = "rota"; rota.rotation_type = "Z_AXIS"
    rota.inputs["Angle"].default_value = math.radians(giro)
    l.new(tc.outputs["Generated"], rota.inputs["Vector"])
    sep = n.new("ShaderNodeSeparateXYZ")
    l.new(rota.outputs[0], sep.inputs[0])
    az = n.new("ShaderNodeMath"); az.operation = "ARCTAN2"
    l.new(sep.outputs[0], az.inputs[0]); l.new(sep.outputs[1], az.inputs[1])
    u = n.new("ShaderNodeMath"); u.operation = "MULTIPLY_ADD"; u.name = "u"
    l.new(az.outputs[0], u.inputs[0]); u.inputs[1].default_value = 1 / math.radians(ancho); u.inputs[2].default_value = .5
    cl = n.new("ShaderNodeClamp"); cl.inputs[1].default_value = -1; cl.inputs[2].default_value = 1
    l.new(sep.outputs[2], cl.inputs[0])
    el = n.new("ShaderNodeMath"); el.operation = "ARCSINE"; l.new(cl.outputs[0], el.inputs[0])
    v = n.new("ShaderNodeMath"); v.operation = "MULTIPLY_ADD"; v.name = "v"
    l.new(el.outputs[0], v.inputs[0]); v.inputs[1].default_value = 1 / math.radians(alto); v.inputs[2].default_value = base
    mx = n.new("ShaderNodeMath"); mx.operation = "MAXIMUM"; mx.inputs[1].default_value = .012; l.new(v.outputs[0], mx.inputs[0])
    uv = n.new("ShaderNodeCombineXYZ"); l.new(u.outputs[0], uv.inputs[0]); l.new(mx.outputs[0], uv.inputs[1])

    def panorama(archivo, f):
        im = n.new("ShaderNodeTexImage"); im.image = mat.imagen(rutas.img(archivo)); im.extension = "MIRROR"
        l.new(uv.outputs[0], im.inputs[0])
        # el PNG ya viene «revelado»: se linealiza y se sube para que AgX no lo apague
        gm = n.new("ShaderNodeGamma"); gm.inputs[1].default_value = 1.12; l.new(im.outputs[0], gm.inputs[0])
        sat = n.new("ShaderNodeHueSaturation"); sat.inputs["Saturation"].default_value = 1.18; l.new(gm.outputs[0], sat.inputs["Color"])
        b = n.new("ShaderNodeBackground"); l.new(sat.outputs[0], b.inputs[0]); b.inputs[1].default_value = f * 1.25
        return b

    def lisa(c):
        b = n.new("ShaderNodeBackground"); b.inputs[0].default_value = mat._color(c[0]); b.inputs[1].default_value = c[1]
        return b
    b1, b2 = panorama(k["img"], fuerza or k["cielo"]), lisa(k["difusa"])
    if otro:
        q = CLIMAS[otro]; cambio = n.new("ShaderNodeValue"); cambio.name = "cambio"; cambio.outputs[0].default_value = 0.0

        def pasa(a, b):
            x = n.new("ShaderNodeMixShader")
            for i, o in enumerate((cambio, a, b)): l.new(o.outputs[0], x.inputs[i])
            return x
        b1, b2 = pasa(b1, panorama(q["img"], q["cielo"])), pasa(b2, lisa(q["difusa"]))
    lp = n.new("ShaderNodeLightPath")
    o1 = n.new("ShaderNodeMath"); o1.operation = "MAXIMUM"; l.new(lp.outputs["Is Camera Ray"], o1.inputs[0]); l.new(lp.outputs["Is Glossy Ray"], o1.inputs[1])
    ms = n.new("ShaderNodeMixShader"); l.new(o1.outputs[0], ms.inputs[0]); l.new(b2.outputs[0], ms.inputs[1]); l.new(b1.outputs[0], ms.inputs[2])
    out = n.new("ShaderNodeOutputWorld"); l.new(ms.outputs[0], out.inputs[0])
    w.cycles.sampling_method = "MANUAL"
    w.cycles.sample_map_resolution = 256
    s.view_settings.exposure = k["expo"]
    w["giro"], w["ancho"] = float(giro), float(ancho)
    return w


def frente(azimut):
    """Lleva la costura del panorama a la espalda de una cámara que mira hacia `azimut`, sin mover el dibujo."""
    w = bpy.context.scene.world
    if w is None or "giro" not in w:
        return
    n = w.node_tree.nodes
    n["rota"].inputs["Angle"].default_value = math.radians(azimut)
    n["u"].inputs[2].default_value = .5 + ((azimut - w["giro"] + 180) % 360 - 180) / w["ancho"]


def rumbo_sol(azimut, altura):
    """Giro del sol para que la luz venga de `azimut` (grados desde +Y hacia +X) a `altura` grados."""
    a, e = math.radians(azimut), math.radians(altura)
    return Vector((math.sin(a) * math.cos(e), math.cos(a) * math.cos(e), math.sin(e))).to_track_quat("Z", "Y").to_euler()


def sol(clima="dia", azimut=140.0, altura=42.0, fuerza=None):
    """Sol direccional. `azimut`: de dónde viene, en grados desde +Y hacia +X. `altura` en grados."""
    k = CLIMAS[clima]["sol"]
    d = bpy.data.lights.new("sol", "SUN")
    d.color = mat._color(k[0])[:3]
    d.energy = fuerza if fuerza is not None else k[1]
    d.angle = math.radians(k[2])
    o = bpy.data.objects.new("sol", d)
    bpy.context.scene.collection.objects.link(o)
    o.rotation_euler = rumbo_sol(azimut, altura)
    return o


def luz_area(nombre, pos, hacia, tam=2.0, fuerza=100.0, color="#FFFFFF"):
    d = bpy.data.lights.new(nombre, "AREA")
    d.shape = "DISK"; d.size = tam; d.energy = fuerza; d.color = mat._color(color)[:3]
    o = bpy.data.objects.new(nombre, d)
    bpy.context.scene.collection.objects.link(o)
    o.location = pos
    o.rotation_euler = (Vector(pos) - Vector(hacia)).to_track_quat("Z", "Y").to_euler()
    return o


def camara(pos, mira, lente=32.0, foco=None, apertura=None):
    s = bpy.context.scene
    d = bpy.data.cameras.new("camara")
    d.sensor_fit = "VERTICAL"
    d.sensor_height = 36.0 * 1.0   # cuadro vertical: la lente se lee como en un sensor de 36 mm de alto
    d.sensor_width = 20.25
    d.lens = lente
    d.clip_start, d.clip_end = .03, 3000
    o = bpy.data.objects.new("camara", d)
    s.collection.objects.link(o)
    s.camera = o
    apuntar(o, pos, mira)
    if foco is not None:
        d.dof.use_dof = True
        d.dof.focus_distance = foco if isinstance(foco, (int, float)) else (Vector(foco) - Vector(pos)).length
        d.dof.aperture_fstop = apertura or 2.8
    return o


def apuntar(cam, pos, mira, ladeo=0.0, cuadro=None):
    cam.location = pos
    q = (Vector(mira) - Vector(pos)).to_track_quat("-Z", "Y")
    e = q.to_euler("XYZ")
    if ladeo:
        from mathutils import Matrix
        e = (q.to_matrix() @ Matrix.Rotation(math.radians(ladeo), 3, "Z")).to_euler("XYZ")
    if cuadro is not None and cam.animation_data:
        e.make_compatible(cam.rotation_euler)
    cam.rotation_euler = e
    if cuadro is not None:
        cam.keyframe_insert("location", frame=cuadro)
        cam.keyframe_insert("rotation_euler", frame=cuadro)
