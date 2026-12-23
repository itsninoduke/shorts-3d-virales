"""Fondo PROPIO para resulta-que: parkour de bloques en primera persona, en bucle perfecto.

    blender -b -P blender/parkour_voxel.py -- SALIDA.mp4 [--segundos 36] [--ancho 720] [--prueba]

Geometría, texturas (16×16 generadas aquí), recorrido y cielo son nuestros: ficha «propio». Sin assets de ningún juego.
"""
import math
import random
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import bpy
from mathutils import Vector

ARGS = sys.argv[sys.argv.index("--") + 1:]
SALIDA = Path(ARGS[0]).resolve()
SEG = float(ARGS[ARGS.index("--segundos") + 1]) if "--segundos" in ARGS else 36.0
ANCHO = int(ARGS[ARGS.index("--ancho") + 1]) if "--ancho" in ARGS else 720
PRUEBA = "--prueba" in ARGS
FPS = 30
CIELO = (0.36, 0.62, 0.95)
rng = random.Random(82)


# ---------------------------------------------------------------- texturas y materiales
def lineal(c):
    return tuple(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c)


def textura(nombre, pintar):
    img = bpy.data.images.new(nombre, 16, 16, alpha=True)
    r = random.Random(nombre)
    px = []
    for y in range(16):
        for x in range(16):
            c = pintar(x, y, r)
            px += [max(0, min(1, v / 255)) for v in c] + [1.0]
    img.pixels = px
    img.pack()
    return img


def ruido(base, v=18):
    def f(x, y, r):
        d = r.uniform(-v, v)
        return [b + d for b in base]
    return f


def pasto_lado(x, y, r):
    borde = 12 + (x * 7 % 3)
    return ruido((92, 170, 62))(x, y, r) if y >= borde else ruido((134, 96, 64))(x, y, r)


def tablas(x, y, r):
    d = r.uniform(-9, 9)
    junta = y % 4 == 0 or (x == (3 if (y // 4) % 2 else 11))
    return [c * (0.7 if junta else 1) + d for c in (178, 135, 80)]


def ladrillo(x, y, r):
    d = r.uniform(-10, 10)
    if y % 4 == 0 or (x + (y // 4) % 2 * 4) % 8 == 0:
        return [190 + d] * 3
    return [168 + d, 74 + d, 56 + d]


def piedra(x, y, r):
    d = r.uniform(-14, 14) + (18 if (x * 5 + y * 3) % 11 < 2 else 0)
    return [128 + d] * 3


def lana(color):
    def f(x, y, r):
        d = r.uniform(-7, 7) - (14 if (x + y) % 4 == 0 else 0)
        return [c + d for c in color]
    return f


def tronco(x, y, r):
    d = r.uniform(-8, 8) - (26 if x % 4 == 0 else 0)
    return [112 + d, 82 + d, 48 + d]


def material(nombre, img=None, color=None, niebla=True):
    m = bpy.data.materials.new(nombre)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    N, L = nt.nodes.new, nt.links.new
    if img:
        t = N("ShaderNodeTexImage")
        t.image, t.interpolation = img, "Closest"
        base = t.outputs["Color"]
    else:
        t = N("ShaderNodeRGB")
        t.outputs[0].default_value = (*lineal(color), 1)
        base = t.outputs[0]
    geo = N("ShaderNodeNewGeometry")
    dot = N("ShaderNodeVectorMath")
    dot.operation = "DOT_PRODUCT"
    dot.inputs[1].default_value = (0.20, -0.12, 0.55)
    L(geo.outputs["Normal"], dot.inputs[0])
    luz = N("ShaderNodeMath")
    luz.operation = "ADD"
    luz.inputs[1].default_value = 0.52
    L(dot.outputs["Value"], luz.inputs[0])
    if not niebla:                                      # nubes: casi planas, nunca negras por debajo
        dot.inputs[1].default_value, luz.inputs[1].default_value = (0.03, -0.02, 0.08), 0.92
    mult = N("ShaderNodeVectorMath")
    mult.operation = "SCALE"
    L(base, mult.inputs[0])
    suelo = N("ShaderNodeMath")                         # las caras que miran abajo (arcos) no salen negras
    suelo.operation = "MAXIMUM"
    suelo.inputs[1].default_value = 0.34
    L(luz.outputs[0], suelo.inputs[0])
    L(suelo.outputs[0], mult.inputs["Scale"])
    color_out = mult.outputs[0]
    if niebla:
        cam = N("ShaderNodeCameraData")
        rango = N("ShaderNodeMapRange")
        rango.inputs["From Min"].default_value = 28
        rango.inputs["From Max"].default_value = 95
        L(cam.outputs["View Distance"], rango.inputs["Value"])
        mez = N("ShaderNodeMix")
        mez.data_type = "RGBA"
        L(rango.outputs[0], mez.inputs["Factor"])
        L(color_out, mez.inputs[6])
        mez.inputs[7].default_value = (*lineal((0.66, 0.80, 0.98)), 1)
        color_out = mez.outputs[2]
    em = N("ShaderNodeEmission")
    L(color_out, em.inputs["Color"])
    out = N("ShaderNodeOutputMaterial")
    L(em.outputs[0], out.inputs["Surface"])
    return m


# ---------------------------------------------------------------- bloques
CARAS = [((1, 0, 0), [(1, 0, 0), (1, 1, 0), (1, 1, 1), (1, 0, 1)]), ((-1, 0, 0), [(0, 1, 0), (0, 0, 0), (0, 0, 1), (0, 1, 1)]),
         ((0, 1, 0), [(1, 1, 0), (0, 1, 0), (0, 1, 1), (1, 1, 1)]), ((0, -1, 0), [(0, 0, 0), (1, 0, 0), (1, 0, 1), (0, 0, 1)]),
         ((0, 0, 1), [(0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]), ((0, 0, -1), [(0, 1, 0), (1, 1, 0), (1, 0, 0), (0, 0, 0)])]


def mallar(bloques, materiales):
    """bloques: {(x,y,z): tipo}. Solo caras visibles, una malla."""
    verts, caras, uvs, mats = [], [], [], []
    nombres = list(materiales)
    for (x, y, z), tipo in bloques.items():
        for (nx, ny, nz), esquinas in CARAS:
            if (x + nx, y + ny, z + nz) in bloques:
                continue
            mat = tipo
            if tipo == "pasto":
                mat = "pasto_top" if nz == 1 else "tierra" if nz == -1 else "pasto_lado"
            i = len(verts)
            verts += [(x + a, y + b, z + c) for a, b, c in esquinas]
            caras.append((i, i + 1, i + 2, i + 3))
            uvs += [(0, 0), (1, 0), (1, 1), (0, 1)]
            mats.append(nombres.index(mat))
    me = bpy.data.meshes.new("mundo")
    me.from_pydata(verts, [], caras)
    for n in nombres:
        me.materials.append(materiales[n])
    capa = me.uv_layers.new(name="UVMap")
    for i, uv in enumerate(uvs):
        capa.data[i].uv = uv
    for poly, m in zip(me.polygons, mats):
        poly.material_index = m
    bpy.context.collection.objects.link(bpy.data.objects.new("mundo", me))


# ---------------------------------------------------------------- recorrido periódico
def recorrido(periodo):
    """Apoyos (x, y, z_superficie, es_carrera). Empieza y acaba en el mismo sitio relativo."""
    pts, y, x, z = [(0, 0, 0, False)], 0, 0, 0
    while y < periodo - 14:
        carrera = rng.random() < 0.28
        paso = rng.randint(5, 7) if carrera else rng.randint(3, 4)
        if not carrera:
            x = max(-4, min(4, x + rng.choice([-2, -1, 1, 2])))
            z = max(-2, min(3, z + rng.choice([-1, 0, 0, 1])))
        y += paso
        pts.append((x, y, z, carrera))
    while y < periodo:                                  # vuelta suave al origen
        falta = periodo - y
        paso = falta if falta <= 4 else 4 if falta >= 7 else falta // 2
        y += paso
        k = (periodo - y) / 14
        pts.append((round(x * k), y, round(z * k), False))
    pts[-1] = (0, periodo, 0, False)
    return pts


def mundo(pts, periodo):
    bloques = {}
    tipos = ["pasto", "piedra", "tablas", "lana_roja", "lana_azul", "lana_amarilla", "ladrillo", "pasto"]

    def caja(x0, y0, z0, x1, y1, z1, t):
        for X in range(x0, x1):
            for Y in range(y0, y1):
                for Z in range(z0, z1):
                    bloques[(X, Y, Z)] = t

    r = random.Random(5)
    plataformas = []
    for i, (x, y, z, carrera) in enumerate(pts[1:], 1):
        t = tipos[r.randrange(len(tipos))]
        largo = 5 if carrera else r.choice([1, 1, 2])
        ancho = 3 if carrera else r.choice([1, 2, 2])
        plataformas.append((x - ancho // 2, y - largo + 1, z, ancho, largo, t))
    deco = []
    for y in range(0, periodo, 9):                      # torres y árboles a los lados
        lado = r.choice([-1, 1])
        x = lado * r.randint(8, 17)
        z = r.randint(-12, -2)
        deco.append(("isla", x, y + r.randint(0, 5), z, r.randint(3, 6), r.random()))
    for y in range(0, periodo, 13):                     # suelo lejano: islas muy abajo, dan vértigo
        deco.append(("isla", r.randint(-22, 14), y, r.randint(-30, -18), r.randint(6, 11), r.random() * 0.6))
    for y in range(6, periodo, 29):
        deco.append(("arco", 0, y, 0, r.choice(["ladrillo", "piedra", "tablas"]), r.random()))
    for d in (-periodo, 0, periodo, 2 * periodo):
        for x, y, z, ancho, largo, t in plataformas:
            caja(x, y + d, z - 1, x + ancho, y + d + largo, z, t)
        for item in deco:
            if item[0] == "isla":
                _, x, y, z, s, azar = item
                y += d
                caja(x - s // 2, y, z - 1, x + s // 2 + 1, y + s, z, "pasto")
                caja(x - s // 2 + 1, y + 1, z - 3, x + s // 2, y + s - 1, z - 1, "tierra")
                if azar < 0.6:
                    caja(x, y + s // 2, z, x + 1, y + s // 2 + 1, z + 4, "tronco")
                    caja(x - 2, y + s // 2 - 2, z + 4, x + 3, y + s // 2 + 3, z + 6, "hojas")
                    caja(x - 1, y + s // 2 - 1, z + 6, x + 2, y + s // 2 + 2, z + 7, "hojas")
                else:
                    caja(x, y + 1, z, x + 2, y + 3, z + int(4 + azar * 8), "ladrillo" if azar < 0.8 else "piedra")
            else:
                _, _, y, _, t, azar = item
                y += d
                z = 8 + int(azar * 3)
                caja(-7, y, -6, -6, y + 1, z, t)
                caja(6, y, -6, 7, y + 1, z, t)
                caja(-7, y, z, 7, y + 1, z + 1, t)
    for x, y, z, _ in pts:                              # nunca un bloque en los ojos
        for d in (-periodo, 0, periodo):
            for X in (x - 1, x, x + 1):
                for Y in (y + d - 1, y + d, y + d + 1):
                    for Z in (z + 1, z + 2, z + 3):
                        bloques.pop((X, Y, Z), None)
    return bloques


def camino(pts, frames, periodo):
    """Posición del ojo por cuadro: saltos parabólicos y carreras con cabeceo."""
    seg = []
    for (x0, y0, z0, _), (x1, y1, z1, carrera) in zip(pts, pts[1:]):
        d = math.hypot(x1 - x0, y1 - y0)
        seg.append(((x0, y0, z0), (x1, y1, z1), carrera, d / (1.0 if not carrera else 1.12) + 0.25))
    total = sum(s[3] for s in seg)
    out = []
    for f in range(frames):
        u = f / frames * total
        for a, b, carrera, peso in seg:
            if u < peso:
                k = u / peso
                p = Vector(a).lerp(Vector(b), k)
                if carrera and a[2] == b[2]:
                    p.z += abs(math.sin(k * math.pi * 4)) * 0.16
                else:
                    p.z += math.sin(k * math.pi) * 1.15
                out.append(p + Vector((0.5, 0.5, 1.65)))
                break
            u -= peso
    return out


def suavizar(vals, n):
    N = len(vals)
    return [sum(vals[(i + k) % N] for k in range(-n, n + 1)) / (2 * n + 1) for i in range(N)]


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    mats = {
        "pasto_top": textura("pasto_top", ruido((100, 184, 66), 22)), "pasto_lado": textura("pasto_lado", pasto_lado),
        "tierra": textura("tierra", ruido((134, 96, 64))), "piedra": textura("piedra", piedra),
        "tablas": textura("tablas", tablas), "ladrillo": textura("ladrillo", ladrillo),
        "lana_roja": textura("lana_roja", lana((205, 60, 62))), "lana_azul": textura("lana_azul", lana((58, 110, 214))),
        "lana_amarilla": textura("lana_amarilla", lana((240, 196, 50))),
        "tronco": textura("tronco", tronco), "hojas": textura("hojas", ruido((52, 128, 48), 34)),
    }
    materiales = {n: material(n, img) for n, img in mats.items()}
    frames = int(SEG * FPS)
    periodo = int(SEG * 7.4)
    pts = recorrido(periodo)
    mundo_b = mundo(pts, periodo)
    mallar(mundo_b, materiales)
    nube = material("nube", color=(0.98, 0.99, 1.0), niebla=False)
    r = random.Random(11)
    base = [(r.uniform(-70, 70), r.uniform(0, periodo), r.uniform(22, 34), r.uniform(8, 18), r.uniform(6, 12)) for _ in range(28)]
    for d in (-periodo, 0, periodo, 2 * periodo):
        for x, y, z, w, h in base:
            bpy.ops.mesh.primitive_cube_add(size=1, location=(x, y + d, z))
            o = bpy.context.object
            o.scale = (w, h, 2.2)
            o.data.materials.append(nube)
    ojos = camino(pts, frames, periodo)
    xs = suavizar([p.x for p in ojos], 12)
    zs = suavizar([p.z for p in ojos], 7)
    giro = suavizar([math.atan2(ojos[(i + 16) % frames].x - p.x, 9.0) for i, p in enumerate(ojos)], 12)
    cam = bpy.data.cameras.new("cam")
    cam.sensor_fit = "VERTICAL"
    cam.angle_y = math.radians(86)
    cam.clip_end = 260
    co = bpy.data.objects.new("cam", cam)
    sc.collection.objects.link(co)
    sc.camera = co
    for i, p in enumerate(ojos):
        sc.frame_set(i + 1)
        co.location = ((p.x + xs[i]) / 2, p.y, (p.z * 2 + zs[i]) / 3)
        baja = (ojos[(i + 4) % frames].z - p.z)
        co.rotation_euler = (math.radians(90 - 21) + baja * 0.05, 0, -giro[i] * 0.8)
        co.keyframe_insert("location")
        co.keyframe_insert("rotation_euler")
    w = bpy.data.worlds.new("cielo")
    sc.world = w
    w.use_nodes = True
    nt = w.node_tree
    bg = nt.nodes["Background"]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value, mr.inputs["From Max"].default_value = -0.1, 0.7
    nt.links.new(tc.outputs["Generated"], sep.inputs[0])
    nt.links.new(sep.outputs["Z"], mr.inputs["Value"])
    nt.links.new(mr.outputs[0], ramp.inputs["Fac"])
    ramp.color_ramp.elements[0].color = (*lineal((0.66, 0.80, 0.98)), 1)
    ramp.color_ramp.elements[1].color = (*lineal(CIELO), 1)
    nt.links.new(ramp.outputs[0], bg.inputs["Color"])
    sc.render.engine = "BLENDER_EEVEE" if bpy.app.version >= (5, 0, 0) else "BLENDER_EEVEE_NEXT"
    sc.eevee.taa_render_samples = 4
    sc.view_settings.view_transform = "Standard"
    sc.render.resolution_x, sc.render.resolution_y = ANCHO, ANCHO * 16 // 9
    sc.render.image_settings.file_format = "JPEG"
    sc.render.image_settings.quality = 94
    sc.frame_start, sc.frame_end = 1, frames
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    if PRUEBA:
        for f in (1, frames // 3, frames * 2 // 3):
            sc.frame_set(f)
            sc.render.filepath = str(SALIDA.with_name(f"{SALIDA.stem}_{f:04d}.jpg"))
            bpy.ops.render.render(write_still=True)
        return
    tmp = Path(tempfile.mkdtemp(prefix="parkour_"))
    sc.render.filepath = str(tmp / "f_")
    bpy.ops.render.render(animation=True)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-framerate", str(FPS), "-i", str(tmp / "f_%04d.jpg"), "-c:v", "libx264",
                    "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p", str(SALIDA)], check=True)
    shutil.rmtree(tmp)


main()
