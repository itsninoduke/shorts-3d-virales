"""Kit del formato cartoon W22: figuras de formas simples con contorno de casco invertido desigual, calcomanías de
cara que se deslizan, lugares pintados sin tinta, recetas de luz y Cycles por tiers.

Blender 5.x. Coordenadas: frente de personaje y coche = -Y; suelo XY, Z arriba. Implementación PROPIA: las cifras
vienen de especificaciones/cartoon-shorts.md; los dibujos, materiales y código son nuestros.
Los tiempos usan cuadros globales (el director los escribe en short.json) o fracciones del plano (`f(u)`).
"""
import math
import random
import sys
from pathlib import Path

import bpy
import bmesh
from mathutils import Euler, Vector

import kit_lowpoly as base

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline"))
sys.path.insert(0, str(ROOT))
from toon import tiers as _tiers, luz as _luz, personaje as _per, decales as _dec, director as _dir  # noqa: E402

iniciar, f, clave = base.iniciar, base.f, base.clave
texto, vacio, tubo, barra, visible, hexa = base.texto, base.vacio, base.tubo, base.barra, base.visible, base.hexa


def medir_cuadro():
    """Mide en el cuadro de la cámara: % de alto del personaje principal (ocupación del sujeto) y cuántas figuras caen
    dentro del encuadre. Lo lee gates.plano_vacio / ocupacion_sujeto desde shot_NN.check.json."""
    from bpy_extras.object_utils import world_to_camera_view
    sc = bpy.context.scene
    cam = sc.camera
    mejor, dentro = 0.0, 0
    for ob in bpy.data.objects:
        if ob.type != "EMPTY" or "_cara_pivote" in ob.name or ob.parent is not None and ob.parent.type == "EMPTY" and "veh_" not in ob.parent.name:
            continue
        hijos = [h for h in ob.children_recursive if h.type == "MESH"]
        if not hijos or not any(h.name.endswith("_cabeza") for h in hijos):
            continue
        ys, xs = [], []
        for h in hijos:
            for c in h.bound_box:
                v = world_to_camera_view(sc, cam, h.matrix_world @ Vector(c))
                ys.append(v.y)
                xs.append(v.x)
        top, bot = min(1.0, max(ys)), max(0.0, min(ys))
        if max(ys) > 0 and min(ys) < 1 and max(xs) > 0 and min(xs) < 1:
            dentro += 1
            mejor = max(mejor, max(0.0, top - bot))
    return {"ocupacion_sujeto": round(mejor, 3), "figuras_en_cuadro": dentro}


def revisar_personajes():
    """Las figuras toon son un solo árbol de pivotes (no piezas sueltas de kit_lowpoly): nada que revisar aquí."""
    return []
DIST_MAX = 48.0
ASSETS = ROOT / "recursos" / "cartoon-cc0"
LOOK_SOMBRA = "#8a80a8"
_ctx = {"brillo": 0.66, "receta": None, "mats": {}, "face_tex": None}


# ───────────────────────── escena y render ─────────────────────────
def limpiar():
    cam = bpy.context.scene.camera
    if cam:
        cam.parent = None
    _ctx["mats"].clear()
    try:
        import assets_cc0
        assets_cc0.reset()
    except ImportError:
        pass
    return base.limpiar()


def _cycles_dispositivo():
    s = bpy.context.scene
    try:
        pref = bpy.context.preferences.addons["cycles"].preferences
        for tipo in ("OPTIX", "CUDA", "HIP", "METAL", "ONEAPI"):
            try:
                pref.compute_device_type = tipo
                pref.get_devices()
                dev = [d for d in pref.devices if d.type == tipo]
                if dev:
                    for d in pref.devices:
                        d.use = d.type == tipo
                    s.cycles.device = "GPU"
                    return tipo
            except (TypeError, ValueError):
                continue
    except Exception:
        pass
    s.cycles.device = "CPU"
    return "CPU"


def ajustes_cartoon(res=(1080, 1920), samples=48, engine="CYCLES", tier=None):
    """Cycles por tiers (best/balanced/fast/draft/stills) y obturador 0,22. Con engine EEVEE (clay) solo ajusta el motor."""
    s = bpy.context.scene
    s.render.resolution_x, s.render.resolution_y = res
    s.render.resolution_percentage = 100
    s.render.pixel_aspect_x = s.render.pixel_aspect_y = 1
    s.render.image_settings.file_format = "PNG"
    s.render.image_settings.color_mode = "RGB"
    s.render.film_transparent = False
    s.view_settings.view_transform = "Standard"
    s.view_settings.look = "None"
    s.view_settings.gamma = 1
    if str(engine).upper() == "EEVEE":
        try:
            s.render.engine = "BLENDER_EEVEE"
        except (TypeError, ValueError):
            s.render.engine = "BLENDER_EEVEE_NEXT"
        if hasattr(s.eevee, "taa_render_samples"):
            s.eevee.taa_render_samples = samples
        return {"motor": "eevee"}
    tier = tier or {30: "stills", 50: "draft", 75: "fast"}.get(round(res[0] / _tiers.BASE[0] * 100), "best")
    t = _tiers.TIERS[tier]
    s.render.engine = "CYCLES"
    c = s.cycles
    c.samples = t["muestras"] if samples is None or samples >= t["muestras"] else samples
    c.use_adaptive_sampling = True
    c.adaptive_threshold = t["umbral"]
    c.use_denoising = True
    c.denoiser = "OPENIMAGEDENOISE"
    r = t["rebotes"]
    c.max_bounces, c.diffuse_bounces, c.glossy_bounces = r["max"], r["dif"], r["glos"]
    c.transmission_bounces, c.transparent_max_bounces = r["trans"], r["transp"]
    c.sample_clamp_indirect = t["clamp_indirecto"]
    if t["subdiv"] is not None and hasattr(c, "dicing_rate"):
        pass
    if hasattr(c, "texture_limit_render"):
        c.texture_limit_render = "OFF"
    s.render.use_persistent_data = True
    obt = _tiers.obturador(tier)
    s.render.use_motion_blur = obt > 0
    if obt > 0:
        s.render.motion_blur_shutter = obt
    disp = _cycles_dispositivo()
    return {"motor": "cycles", "tier": tier, "muestras": c.samples, "dispositivo": disp, "obturador": obt}


# ───────────────────────── materiales ─────────────────────────
def _nodo(nt, tipo, **kw):
    n = nt.nodes.new(tipo)
    for k, v in kw.items():
        setattr(n, k, v)
    return n


def _luz_forma(nt):
    """Factor 0-1 de luz de forma en espacio de cámara desde arriba-izquierda (1 = iluminado)."""
    geo = _nodo(nt, "ShaderNodeNewGeometry")
    tr = _nodo(nt, "ShaderNodeVectorTransform", vector_type="NORMAL", convert_from="WORLD", convert_to="CAMERA")
    dot = _nodo(nt, "ShaderNodeVectorMath", operation="DOT_PRODUCT")
    dot.inputs[1].default_value = tuple(Vector((-0.45, 0.55, 0.7)).normalized())
    mr = _nodo(nt, "ShaderNodeMapRange")
    mr.inputs[1].default_value, mr.inputs[2].default_value = -0.35, 0.55
    nt.links.new(geo.outputs["Normal"], tr.inputs[0])
    nt.links.new(tr.outputs[0], dot.inputs[0])
    nt.links.new(dot.outputs["Value"], mr.inputs[0])
    return mr.outputs[0]


def pintado(color, ruido=True, nombre=None):
    """Material del mundo: color plano + manchas suaves + lado de sombra pintado hacia #8a80a8; sin tinta."""
    key = ("pintado", str(color))
    if key in _ctx["mats"]:
        return _ctx["mats"][key]
    m = bpy.data.materials.new(nombre or f"Pintado_{len(_ctx['mats'])}")
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = _nodo(nt, "ShaderNodeOutputMaterial")
    dif = _nodo(nt, "ShaderNodeBsdfDiffuse")
    col = hexa(color)
    mezcla = _nodo(nt, "ShaderNodeMix", data_type="RGBA", blend_type="MIX")
    sombra_c = _nodo(nt, "ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY")
    sombra_c.inputs[7].default_value = hexa(LOOK_SOMBRA)
    mezcla.inputs[6].default_value = col
    mezcla.inputs[7].default_value = tuple(max(0, v * 0.82) for v in col[:3]) + (1,)
    if ruido:
        no = _nodo(nt, "ShaderNodeTexNoise")
        no.inputs["Scale"].default_value, no.inputs["Detail"].default_value = 1.4, 3
        mr = _nodo(nt, "ShaderNodeMapRange")
        mr.inputs[3].default_value, mr.inputs[4].default_value = 0.0, 0.5
        nt.links.new(no.outputs["Fac"], mr.inputs[0])
        nt.links.new(mr.outputs[0], mezcla.inputs[0])
    else:
        mezcla.inputs[0].default_value = 0
    nt.links.new(mezcla.outputs[2], sombra_c.inputs[6])
    lf = _luz_forma(nt)
    inv = _nodo(nt, "ShaderNodeMath", operation="SUBTRACT")
    inv.inputs[0].default_value = 1.0
    nt.links.new(lf, inv.inputs[1])
    sc = _nodo(nt, "ShaderNodeMath", operation="MULTIPLY")
    sc.inputs[1].default_value = 0.55
    nt.links.new(inv.outputs[0], sc.inputs[0])
    nt.links.new(sc.outputs[0], sombra_c.inputs[0])
    nt.links.new(sombra_c.outputs[2], dif.inputs["Color"])
    nt.links.new(dif.outputs[0], out.inputs["Surface"])
    _ctx["mats"][key] = m
    return m


def emisivo(color, fuerza=1.0, nombre=None):
    key = ("emi", str(color), fuerza)
    if key in _ctx["mats"]:
        return _ctx["mats"][key]
    m = bpy.data.materials.new(nombre or "Emisivo")
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = _nodo(nt, "ShaderNodeOutputMaterial")
    e = _nodo(nt, "ShaderNodeEmission")
    e.inputs["Color"].default_value = hexa(color)
    e.inputs["Strength"].default_value = fuerza
    nt.links.new(e.outputs[0], out.inputs["Surface"])
    _ctx["mats"][key] = m
    return m


def figura_mat(color, nombre=None):
    """Color plano AUTOILUMINADO con sombreado de forma suave (tercio lejano a 0,68x); proyecta sombra."""
    key = ("fig", str(color), _ctx["brillo"])
    if key in _ctx["mats"]:
        return _ctx["mats"][key]
    m = bpy.data.materials.new(nombre or "Figura")
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = _nodo(nt, "ShaderNodeOutputMaterial")
    e = _nodo(nt, "ShaderNodeEmission")
    col = hexa(color)
    k = _ctx["brillo"] / 0.72
    mx = _nodo(nt, "ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY")
    mx.inputs[6].default_value = tuple(v * k for v in col[:3]) + (1,)
    lf = _luz_forma(nt)
    mr = _nodo(nt, "ShaderNodeMapRange")
    mr.inputs[3].default_value, mr.inputs[4].default_value = _per.LUZ_FORMA["tercio_lejano"], 1.0
    nt.links.new(lf, mr.inputs[0])
    gris = _nodo(nt, "ShaderNodeCombineXYZ")
    for i in range(3):
        nt.links.new(mr.outputs[0], gris.inputs[i])
    mx.inputs[0].default_value = 1.0
    nt.links.new(gris.outputs[0], mx.inputs[7])
    nt.links.new(mx.outputs[2], e.inputs["Color"])
    nt.links.new(e.outputs[0], out.inputs["Surface"])
    _ctx["mats"][key] = m
    return m


def vidrio(nombre="Vidrio"):
    """Cristal: casi transparente con velo azul (se ve al conductor por dentro)."""
    key = ("vidrio",)
    if key in _ctx["mats"]:
        return _ctx["mats"][key]
    m = bpy.data.materials.new(nombre)
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = _nodo(nt, "ShaderNodeOutputMaterial")
    tr = _nodo(nt, "ShaderNodeBsdfTransparent")
    em = _nodo(nt, "ShaderNodeEmission")
    em.inputs["Color"].default_value = hexa("#a8d0ec")
    em.inputs["Strength"].default_value = 0.55
    mx = _nodo(nt, "ShaderNodeMixShader")
    mx.inputs[0].default_value = 0.2
    nt.links.new(tr.outputs[0], mx.inputs[1])
    nt.links.new(em.outputs[0], mx.inputs[2])
    nt.links.new(mx.outputs[0], out.inputs["Surface"])
    _ctx["mats"][key] = m
    return m


def _tinta_mat():
    key = ("tinta",)
    if key in _ctx["mats"]:
        return _ctx["mats"][key]
    m = bpy.data.materials.new("Tinta")
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = _nodo(nt, "ShaderNodeOutputMaterial")
    e = _nodo(nt, "ShaderNodeEmission")
    e.inputs["Color"].default_value = hexa(_per.TINTA["color"])
    tr = _nodo(nt, "ShaderNodeBsdfTransparent")
    geo = _nodo(nt, "ShaderNodeNewGeometry")
    mix = _nodo(nt, "ShaderNodeMixShader")
    nt.links.new(geo.outputs["Backfacing"], mix.inputs[0])  # casco invertido: la tinta es la cara de ATRÁS del casco (la lejana)
    nt.links.new(e.outputs[0], mix.inputs[1])  # frente (normal invertida, cara lejana del casco) = tinta
    nt.links.new(tr.outputs[0], mix.inputs[2])  # cara cercana del casco (de espaldas a la cámara) = transparente
    nt.links.new(mix.outputs[0], out.inputs["Surface"])
    _ctx["mats"][key] = m
    return m


# ───────────────────────── geometría ─────────────────────────
def _objeto(nombre, bm, mat=None, loc=(0, 0, 0), padre=None, suave=True):
    me = bpy.data.meshes.new(nombre)
    bm.to_mesh(me)
    bm.free()
    if suave:
        for p in me.polygons:
            p.use_smooth = True
    ob = bpy.data.objects.new(nombre, me)
    bpy.context.collection.objects.link(ob)
    ob.location = loc
    if mat:
        me.materials.append(mat)
    if padre:
        ob.parent = padre
    return ob


def esfera(nombre, loc, radios, mat, padre=None, seg=24):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=seg // 2, radius=1.0)
    bmesh.ops.scale(bm, vec=Vector(radios), verts=bm.verts)
    return _objeto(nombre, bm, mat, loc, padre)


def cilindro(nombre, loc, radio, alto, mat, padre=None, radio2=None, seg=16, eje="z"):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=seg, radius1=radio,
                          radius2=radio if radio2 is None else radio2, depth=alto)
    ob = _objeto(nombre, bm, mat, loc, padre)
    if eje == "x":
        ob.rotation_euler = (0, math.pi / 2, 0)
    elif eje == "y":
        ob.rotation_euler = (math.pi / 2, 0, 0)
    return ob


def caja(nombre, tam, loc, mat, padre=None):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=Vector(tam), verts=bm.verts)
    return _objeto(nombre, bm, mat, loc, padre, suave=False)


def _lathe(nombre, perfil, mat, padre=None, loc=(0, 0, 0), seg=20):
    """Torso torneado: perfil [(radio, z)] girado alrededor de Z."""
    bm = bmesh.new()
    vs = [bm.verts.new((r, 0, z)) for r, z in perfil]
    es = [bm.edges.new((a, b)) for a, b in zip(vs, vs[1:])]
    bmesh.ops.spin(bm, geom=vs + es, axis=(0, 0, 1), cent=(0, 0, 0), angle=math.tau, steps=seg)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
    # W72: el torno sale con las caras hacia DENTRO y la tinta (casco invertido) quedaba escondida: torso sin contorno
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    return _objeto(nombre, bm, mat, loc, padre)


def contorno_tinta(ob, base_m=0.011, pesos=None):
    """Contorno de casco invertido desigual: solidify hacia afuera con normales invertidas; grosor por vértice
    (lado grueso 6,5-7,4 %, fino 2,3-3 %, barbilla 6-8 % del ancho de la cara)."""
    me = ob.data
    vg = ob.vertex_groups.new(name="tinta")
    for v in me.vertices:
        p = v.co
        lado = 0.5 + 0.5 * max(-1.0, min(1.0, (p.x * 0.7 - p.z * 0.5) / max(0.2, ob.dimensions.x / 2)))  # grueso abajo-derecha
        w = pesos(p) if pesos else 0.38 + 0.62 * lado
        vg.add([v.index], max(0.05, w), "REPLACE")
    mod = ob.modifiers.new("tinta", "SOLIDIFY")
    mod.thickness = base_m * 2.2
    mod.offset = 1
    mod.use_flip_normals = True
    mod.vertex_group = "tinta"
    mod.thickness_vertex_group = 0.30
    mod.material_offset = 1
    me.materials.append(_tinta_mat())
    return ob


# ───────────────────────── figura ─────────────────────────
POSES = {  # ángulos (grados) de pivotes: brazo_i, brazo_d, pierna_i, pierna_d (x), torso_x, raiz_z, torso_giro
    "pie": dict(bi=(0, 0, 8), bd=(0, 0, -8), pi=(0, 0, 0), pd=(0, 0, 0), dz=0),
    "caminar": dict(bi=(30, 0, 8), bd=(-30, 0, -8), pi=(-25, 0, 0), pd=(25, 0, 0), dz=0.02),
    "correr": dict(bi=(60, 0, 8), bd=(-60, 0, -8), pi=(-50, 0, 0), pd=(45, 0, 0), dz=0.05, torso=12),
    "senta": dict(bi=(20, 0, 8), bd=(20, 0, -8), pi=(-85, 0, 0), pd=(-85, 0, 0), dz=-0.32),
    "agachado": dict(bi=(-50, 0, 8), bd=(-40, 0, -8), pi=(-80, 0, 0), pd=(-80, 0, 0), dz=-0.22, torso=25),
    "apisonar": dict(bi=(-35, 0, 8), bd=(-35, 0, -8), pi=(-30, 0, 0), pd=(10, 0, 0), dz=-0.06, torso=15),
    "plantar": dict(bi=(-60, 0, 8), bd=(-55, 0, -8), pi=(-70, 0, 0), pd=(-70, 0, 0), dz=-0.2, torso=30),
    "hachazo": dict(bi=(-160, 0, 8), bd=(-160, 0, -8), pi=(-12, 0, 0), pd=(12, 0, 0), dz=0, torso=-10),
    "senala": dict(bi=(0, 0, 8), bd=(-90, 0, -35), pi=(0, 0, 0), pd=(0, 0, 0), dz=0),
    "volante": dict(bi=(-70, 0, 20), bd=(-70, 0, -20), pi=(-85, 0, 0), pd=(-85, 0, 0), dz=-0.32),
    "sorprendido": dict(bi=(-20, 0, 50), bd=(-20, 0, -50), pi=(0, 0, 4), pd=(0, 0, -4), dz=0.03),
    "brazos_arriba": dict(bi=(-170, 0, 8), bd=(-170, 0, -8), pi=(0, 0, 0), pd=(0, 0, 0), dz=0),
    "tumbado": dict(bi=(0, 0, 40), bd=(0, 0, -40), pi=(0, 0, 8), pd=(0, 0, -8), dz=-0.55, torso=-85),
    "brazos_cruzados": dict(bi=(-60, 0, -40), bd=(-60, 0, 40), pi=(0, 0, 0), pd=(0, 0, 0), dz=0),
}


CADERA_Z = 0.62   # altura de la cadera: pivote del tronco


class Figura:
    """Figura de formas simples. Pivotes: raiz > (cuerpo, brazos, piernas, cara_pivote)."""

    def __init__(self, nombre, base_id="capataz", vestuario=None, loc=(0, 0, 0), escala=1.0, brillo=None):
        spec = _per.REPARTO[base_id]
        vest = vestuario or {}
        c1, c2 = vest.get("ropa", spec["ropa"])
        self.nombre, self.spec = nombre, spec
        esc = escala * vest.get("escala", 1.0)
        self.raiz = vacio(nombre, loc)
        self.raiz.scale = (esc,) * 3
        piel = figura_mat(_per.CARA_DIA)
        ropa1, ropa2 = figura_mat(c1), figura_mat(c2)
        self.cabeza = esfera(nombre + "_cabeza", (0, 0, 1.31), (0.24, 0.225, 0.235), piel, self.raiz)
        contorno_tinta(self.cabeza, 0.011)
        # torso torneado por tipo de cuerpo
        anch = {"robusto": 0.27, "ancho": 0.30, "normal": 0.22, "delgado": 0.17, "encorvado": 0.21, "chico": 0.20}.get(spec["cuerpo"], 0.22)
        perfil = [(0.02, 0.60), (anch * 0.9, 0.62), (anch, 0.78), (anch * 0.85, 0.98), (anch * 0.5, 1.07), (0.07, 1.10)]
        self.torso = _lathe(nombre + "_torso", perfil, ropa1, self.raiz)
        contorno_tinta(self.torso, 0.009)
        self.pierna_i = self._miembro("pierna_i", (0.09, 0, 0.62), 0.62, 0.05, ropa2, zapato=True)
        self.pierna_d = self._miembro("pierna_d", (-0.09, 0, 0.62), 0.62, 0.05, ropa2, zapato=True)
        self.brazo_i = self._miembro("brazo_i", (0.21, 0, 1.02), 0.50, 0.04, ropa1, mano=True)
        self.brazo_d = self._miembro("brazo_d", (-0.21, 0, 1.02), 0.50, 0.04, ropa1, mano=True)
        self.cara_pivote = vacio(nombre + "_cara_pivote", (0, 0, 1.31))
        self.cara_pivote.parent = self.raiz
        self._cara()
        self.sombrero(vest.get("sombrero", spec["sombrero"]), c2)
        # W60: el torso, la cabeza, la cara y los brazos cuelgan de UN pivote en la cadera. Antes el torso giraba sobre
        # los pies y la cabeza se separaba del cuerpo en las poses inclinadas (plantar, agachado).
        self.tronco = vacio(nombre + "_tronco", (0, 0, CADERA_Z))
        self.tronco.parent = self.raiz
        for ob in (self.torso, self.cabeza, self.cara_pivote, self.brazo_i, self.brazo_d):
            lx, ly, lz = ob.location
            ob.parent = self.tronco
            ob.matrix_parent_inverse.identity()
            ob.location = (lx, ly, lz - CADERA_Z)
        base._personajes.append(self.raiz) if hasattr(base, "_personajes") else None

    def _miembro(self, nombre, loc, largo, radio, mat, zapato=False, mano=False):
        piv = vacio(f"{self.nombre}_{nombre}", loc)
        piv.parent = self.raiz
        m = cilindro(f"{self.nombre}_{nombre}_tubo", (0, 0, -largo / 2), radio, largo, mat, piv, radio2=radio * 0.85)
        contorno_tinta(m, 0.006)
        if zapato:
            esfera(f"{nombre}_pie", (0, -0.04, -largo), (0.065, 0.11, 0.05), figura_mat("#2b1d1f"), piv)
        if mano:
            esfera(f"{nombre}_mano", (0, 0, -largo), (0.06, 0.055, 0.07), figura_mat("#f6f3ee"), piv)
        return piv

    def _cara(self):
        px = 512
        ruta = ASSETS / "atlas_toon.png"
        if not ruta.exists():  # el atlas lo genera cloud_toon.sh con python3 (Blender no trae PIL)
            ruta.parent.mkdir(parents=True, exist_ok=True)
            _dec.atlas(px).save(ruta)
        img = bpy.data.images.load(str(ruta), check_existing=True)
        m = bpy.data.materials.new(self.nombre + "_cara")
        m.use_nodes = True
        nt = m.node_tree
        for n in list(nt.nodes):
            nt.nodes.remove(n)
        out = _nodo(nt, "ShaderNodeOutputMaterial")
        tx = _nodo(nt, "ShaderNodeTexImage", image=img, interpolation="Linear")
        mp = _nodo(nt, "ShaderNodeMapping")
        mp.inputs["Scale"].default_value = (1 / _dec.COLS, 1 / _dec.FILAS, 1)
        uv = _nodo(nt, "ShaderNodeTexCoord")
        nt.links.new(uv.outputs["UV"], mp.inputs["Vector"])
        nt.links.new(mp.outputs[0], tx.inputs["Vector"])
        em = _nodo(nt, "ShaderNodeEmission")
        nt.links.new(tx.outputs["Color"], em.inputs["Color"])
        tr = _nodo(nt, "ShaderNodeBsdfTransparent")
        mix = _nodo(nt, "ShaderNodeMixShader")
        nt.links.new(tx.outputs["Alpha"], mix.inputs[0])
        nt.links.new(tr.outputs[0], mix.inputs[1])
        nt.links.new(em.outputs[0], mix.inputs[2])
        nt.links.new(mix.outputs[0], out.inputs["Surface"])
        self.mapeo = mp
        bm = bmesh.new()
        n = 12
        uvl = bm.loops.layers.uv.new("UVMap")
        w = h = 0.34
        rx, rz, ry = 0.24, 0.235, 0.225
        verts = []
        for j in range(n + 1):
            fila = []
            for i in range(n + 1):
                x, z = (i / n - 0.5) * w, (j / n - 0.5) * h
                y = -(ry * math.sqrt(max(0.02, 1 - (x / rx) ** 2 - (z / rz) ** 2))) - 0.004
                fila.append(bm.verts.new((x, y, z)))
            verts.append(fila)
        for j in range(n):
            for i in range(n):
                fc = bm.faces.new((verts[j][i], verts[j][i + 1], verts[j + 1][i + 1], verts[j + 1][i]))
                for lp, (ii, jj) in zip(fc.loops, ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1))):
                    lp[uvl].uv = (0.004 + 0.992 * ii / n, 0.004 + 0.992 * jj / n)
        ob = _objeto(self.nombre + "_cara", bm, m, (0, 0, 0), self.cara_pivote)
        self.cara = ob
        self.expresion("sonrisa", None)

    def expresion(self, nombre, c=None):
        u0, v0, _, _ = _dec.celda_uv(nombre)
        sock = self.mapeo.inputs["Location"]
        sock.default_value = (u0, v0, 0)
        if c is not None:
            sock.keyframe_insert("default_value", frame=int(c))
            base._set_interp(self.mapeo.id_data, "CONSTANT")
        return self

    def sombrero(self, tipo, color):
        mat = figura_mat(color)
        padre = self.cabeza
        z = 0.20
        if tipo in ("gorra", "piloto"):
            esfera("gorra", (0, 0.005, z), (0.255, 0.24, 0.13), mat, padre)
            esfera("visera", (0, -0.2, z - 0.02), (0.2, 0.17, 0.02), mat, padre)
        elif tipo in ("casco_obra", "casco_militar"):
            esfera("casco", (0, 0, z + 0.01), (0.27, 0.25, 0.17), mat, padre)
            cilindro("ala_casco", (0, 0, z - 0.03), 0.30, 0.03, mat, padre)
        elif tipo in ("vaquero", "pescador"):
            cilindro("ala", (0, 0, z), 0.40, 0.03, mat, padre)
            cilindro("copa", (0, 0, z + 0.12), 0.20, 0.22, mat, padre, radio2=0.17)
        elif tipo == "boina":
            esfera("boina", (0.03, 0, z), (0.28, 0.27, 0.07), mat, padre)
        elif tipo == "gorro_lana":
            esfera("gorro", (0, 0, z + 0.03), (0.26, 0.25, 0.17), mat, padre)
            esfera("pompon", (0, 0, z + 0.2), (0.06, 0.06, 0.06), figura_mat("#f4f1ea"), padre)
        elif tipo in ("bombin", "chistera", "chef", "policia", "corona"):
            alto = {"chistera": 0.36, "chef": 0.34, "corona": 0.12}.get(tipo, 0.18)
            cilindro("ala", (0, 0, z - 0.02), 0.31 if tipo != "corona" else 0.22, 0.025, mat, padre)
            cilindro("copa", (0, 0, z + alto / 2), 0.2, alto, mat, padre)

    def pose(self, nombre, c, interp="BEZIER"):
        p = POSES[nombre]
        for piv, key in ((self.brazo_i, "bi"), (self.brazo_d, "bd"), (self.pierna_i, "pi"), (self.pierna_d, "pd")):
            piv.rotation_euler = tuple(math.radians(a) for a in p[key])
            piv.keyframe_insert("rotation_euler", frame=int(c))
        self.tronco.rotation_euler = (math.radians(p.get("torso", 0)), 0, 0)
        self.tronco.keyframe_insert("rotation_euler", frame=int(c))
        self.raiz.location.z = p.get("dz", 0) + self._z0
        self.raiz.keyframe_insert("location", index=2, frame=int(c))
        base._set_interp(self.raiz, interp)
        for piv in (self.brazo_i, self.brazo_d, self.pierna_i, self.pierna_d, self.tronco):
            base._set_interp(piv, interp)
        return self

    _z0 = 0.0

    def girar_cara(self, valor, c):
        """Giro de la calcomanía sobre la cabeza (1 = ¾ = 34°); el cuerpo gira un 35 %."""
        self.cara_pivote.rotation_euler = (0, 0, math.radians(-34 * valor))
        self.cara_pivote.keyframe_insert("rotation_euler", frame=int(c))
        self.raiz.rotation_euler.z = math.radians(-34 * valor * 0.35)
        self.raiz.keyframe_insert("rotation_euler", index=2, frame=int(c))
        return self

    def en(self, loc, c=None):
        self.raiz.location = loc
        self._z0 = loc[2]
        if c is not None:
            self.raiz.keyframe_insert("location", frame=int(c))
        return self

    def punto_cabeza(self):
        bpy.context.view_layer.update()  # sin esto matrix_world va viejo y la cámara apunta al origen
        return self.raiz.matrix_world @ Vector((0, 0, 1.31 * self.raiz.scale[2]))


def figura(nombre, base_id="capataz", loc=(0, 0, 0), vestuario=None, escala=1.0):
    fg = Figura(nombre, base_id, vestuario, loc, escala)
    fg._z0 = loc[2]
    return fg


# ───────────────────────── luz y mundo ─────────────────────────
def receta_luz(id_, sol_extra=0.0, expo_extra=0.0):
    """Monta UNA receta de luz (de las 20): cielo, key desde un lado, fill a ¼ contrario, rim, aire, brillo de figuras."""
    r = _luz.receta(id_)
    _ctx["receta"], _ctx["brillo"] = r, _per.brillo_figura(r["figura"])
    s = bpy.context.scene
    w = bpy.data.worlds.new("Mundo_" + id_)
    s.world = w
    w.use_nodes = True
    nt = w.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = _nodo(nt, "ShaderNodeOutputWorld")
    bg = _nodo(nt, "ShaderNodeBackground")
    cielo = hexa(r["cielo"])
    # gradiente cenit -> horizonte
    tc = _nodo(nt, "ShaderNodeTexCoord")
    sep = _nodo(nt, "ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Generated"], sep.inputs[0])
    mr = _nodo(nt, "ShaderNodeMapRange")
    mr.inputs[1].default_value, mr.inputs[2].default_value = 0.35, 0.9
    nt.links.new(sep.outputs["Z"], mr.inputs[0])
    mix = _nodo(nt, "ShaderNodeMix", data_type="RGBA")
    mix.inputs[6].default_value = tuple(min(1, v * 1.5 + 0.12) for v in cielo[:3]) + (1,)
    mix.inputs[7].default_value = cielo
    nt.links.new(mr.outputs[0], mix.inputs[0])
    nt.links.new(mix.outputs[2], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = 1.0
    nt.links.new(bg.outputs[0], out.inputs["Surface"])
    k = r["key"]
    el, az = math.radians(k["elevacion"]), math.radians(k["azimut"])
    d = Vector((math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el)))
    luces = []
    es_sol = k["energia"] < 20
    for nombre, cfg in (("key", k), ("fill", r["fill"]), ("rim", r["rim"])):
        ld = bpy.data.lights.new("Luz_" + nombre, "SUN" if es_sol else "AREA")
        ld.color = hexa(cfg["color"])[:3]
        e = cfg["energia"] + (sol_extra if nombre == "key" else 0)
        ld.energy = e if es_sol else e
        if es_sol:
            ld.angle = math.radians(0.6 if nombre == "key" else 12)
        else:
            ld.size = 2.5
        ob = bpy.data.objects.new("Luz_" + nombre, ld)
        bpy.context.collection.objects.link(ob)
        el2, az2 = math.radians(cfg["elevacion"]), math.radians(cfg["azimut"])
        dd = Vector((math.sin(az2) * math.cos(el2), -math.cos(az2) * math.cos(el2), math.sin(el2)))
        ob.location = dd * 12 + Vector((0, 0, 1))
        ob.rotation_euler = (-dd).to_track_quat("-Z", "Y").to_euler()
        luces.append(ob)
    s.view_settings.exposure = r["exposicion"] + expo_extra
    return r


def exposicion_plano(paradas):
    bpy.context.scene.view_settings.exposure += paradas


# ───────────────────────── lugar: kit de construcción ─────────────────────────
def suelo(tam=(60, 60), color="#6a8f3a", loc=(0, 0, 0), nombre="suelo"):
    return caja(nombre, (tam[0], tam[1], 0.1), (loc[0], loc[1], -0.05 + loc[2]), pintado(color))


def carretera(largo=120, ancho=7, y0=0.0, color="#55535c"):
    caja("asfalto", (ancho, largo, 0.04), (0, y0, 0.01), pintado(color))
    caja("rodada_i", (0.9, largo, 0.005), (-ancho * 0.22, y0, 0.032), pintado("#47454e", ruido=False))
    caja("rodada_d", (0.9, largo, 0.005), (ancho * 0.22, y0, 0.032), pintado("#47454e", ruido=False))
    for i in range(int(largo // 6)):
        caja("linea", (0.12, 3.0, 0.01), (0, y0 - largo / 2 + i * 6 + 1.5, 0.05), emisivo("#e8c030", 0.7))
    for lado in (-1, 1):
        caja("borde", (0.14, largo, 0.01), (lado * (ancho / 2 - 0.3), y0, 0.05), pintado("#eae6da"))
        caja("arcen", (1.6, largo, 0.03), (lado * (ancho / 2 + 0.8), y0, 0.0), pintado("#8a7f66"))


def hierba(zona=((3.0, -20.0), (9.0, 20.0)), m2=90, semilla=17, color="#5fa03c", huecos=()):
    """Briznas de geometría explícita (césped denso, sin tinta): dos tonos y matas. zona = ((x0,y0),(x1,y1)); huecos [(x,y,r)]."""
    rnd = random.Random(semilla)
    (x0, y0), (x1, y1) = zona
    n = int(abs(x1 - x0) * abs(y1 - y0) * m2)
    claros = [bmesh.new(), bmesh.new()]
    for _ in range(n):
        x, y = rnd.uniform(x0, x1), rnd.uniform(y0, y1)
        if any((x - hx) ** 2 + (y - hy) ** 2 < hr * hr for hx, hy, hr in huecos):
            continue
        bm = claros[rnd.random() < 0.45]
        h, w, a = rnd.uniform(0.22, 0.55), 0.03, rnd.uniform(0, math.tau)
        dx, dy = math.cos(a) * w, math.sin(a) * w
        v0 = bm.verts.new((x - dx, y - dy, 0.0))
        v1 = bm.verts.new((x + dx, y + dy, 0.0))
        v2 = bm.verts.new((x + rnd.uniform(-0.09, 0.09), y + rnd.uniform(-0.09, 0.09), h))
        bm.faces.new((v0, v1, v2))
    c = hexa(color)
    claro = "#" + "".join("%02x" % min(255, int(v * 255 * 1.35)) for v in c[:3])
    a1 = _objeto("hierba", claros[0], pintado(color, ruido=False), suave=False)
    _objeto("hierba_clara", claros[1], pintado(claro, ruido=False), suave=False)
    return a1


def arbol(loc=(4, 0, 0), alto=5.0, semilla=12, hoja="#3f8a3a", tronco="#6d4a32"):
    """Árbol con tronco abocinado, ramas y copa de ~80 grumos de hojas en tres tonos (no un cubo verde)."""
    rnd = random.Random(semilla)
    k = alto / 5
    mt = pintado(tronco)
    cilindro("tronco", (loc[0], loc[1], alto * 0.3), 0.32 * k, alto * 0.6, mt, radio2=0.17 * k)
    cilindro("raiz", (loc[0], loc[1], 0.12), 0.46 * k, 0.28, mt, radio2=0.32 * k)
    c = hexa(hoja)
    tonos = [pintado(hoja)] + [pintado("#" + "".join("%02x" % min(255, int(v * 255 * f)) for v in c[:3]), ruido=False)
                                for f in (0.68, 1.32)]
    bm = [bmesh.new() for _ in tonos]
    for i in range(5):  # ramas
        a = rnd.uniform(0, math.tau)
        ex, ey, ez = loc[0] + math.cos(a) * 1.4 * k, loc[1] + math.sin(a) * 1.4 * k, alto * rnd.uniform(0.6, 0.8)
        cilindro("rama", ((loc[0] + ex) / 2, (loc[1] + ey) / 2, (alto * 0.55 + ez) / 2), 0.07 * k, 1.7 * k, mt, radio2=0.04 * k)
    for i in range(85):
        a, rr = rnd.uniform(0, math.tau), (rnd.random() ** 0.6) * 1.9 * k
        z = alto * 0.78 + (rnd.random() - 0.35) * 2.3 * k * (1 - rr / (2.4 * k)) + 0.25 * k
        cx, cy = loc[0] + math.cos(a) * rr, loc[1] + math.sin(a) * rr
        t = 2 if z > alto * 0.9 and rnd.random() < 0.6 else (1 if z < alto * 0.72 else rnd.choice((0, 0, 1, 2)))
        for _ in range(3):  # grumo de hojas = varias bolitas rotas
            bmesh.ops.create_icosphere(bm[t], subdivisions=1, radius=rnd.uniform(0.28, 0.5) * k,
                                       matrix=__import__("mathutils").Matrix.Translation(
                                           (cx + rnd.uniform(-.3, .3) * k, cy + rnd.uniform(-.3, .3) * k, z + rnd.uniform(-.25, .25) * k)))
    for b_, m_ in zip(bm, tonos):
        _objeto("hojas", b_, m_, suave=False)
    return loc


def tocon(loc=(4, 0, 0)):
    cilindro("tocon", (loc[0], loc[1], 0.35), 0.3, 0.7, pintado("#6d4a32"), radio2=0.34)


def _faros_noche(raiz, largo, cab_y):
    """Faros de verdad cuando la receta es de noche/lámpara: dos focos hacia delante + resplandor en el suelo."""
    r = _ctx.get("receta") or {}
    if r.get("banda") not in ("noche", "lampara", "neon"):
        return
    for sx in (-0.7, 0.7):
        ld = bpy.data.lights.new("faro_luz", "SPOT")
        ld.energy, ld.spot_size, ld.spot_blend, ld.color = 9000, math.radians(58), 0.6, (1.0, 0.92, 0.7)
        ob = bpy.data.objects.new("faro_luz", ld)
        bpy.context.collection.objects.link(ob)
        ob.parent = raiz
        ob.location = (sx, -largo / 2 - 0.1, 0.9)
        ob.rotation_euler = (math.radians(96), 0, 0)
    ld = bpy.data.lights.new("cabina_luz", "POINT")
    ld.energy, ld.color = 220, (0.75, 0.9, 1.0)
    ob = bpy.data.objects.new("cabina_luz", ld)
    bpy.context.collection.objects.link(ob)
    ob.parent = raiz
    ob.location = (0, cab_y, 1.7)


def vehiculo(tipo="pickup", color="#2a5db0", loc=(0, 0, 0), giro=0.0):
    """Vehículo de formas detalladas ~1,2x el tamaño real (caben las cabezas): carrocería de dos cuerpos, cabina
    ventanas oscuras con pilares, parachoques, ruedas con llanta, faros y luces traseras. La patrulla (suv blanco)
    lleva franja verde, estrella y barra de luces. Devuelve (raiz, {asiento: pos})."""
    raiz = vacio("veh_" + tipo, loc)
    raiz.rotation_euler = (0, 0, math.radians(giro))
    mat = pintado(color)
    oscuro = pintado("#23232a", ruido=False)
    cristal = vidrio()
    largo = {"pickup": 5.2, "coupe": 4.6, "suv": 5.0, "grua": 6.4, "todoterreno": 5.0}.get(tipo, 5.0)
    caja("chasis", (2.05, largo, 0.45), (0, 0, 0.55), oscuro, raiz)
    caja("carroceria", (2.1, largo * 0.98, 0.62), (0, 0, 0.93), mat, raiz)
    cab_y = {"pickup": -0.6, "grua": -1.8}.get(tipo, 0.0)
    lc = largo * (0.4 if tipo in ("pickup", "grua") else 0.58)
    caja("cabina", (1.92, lc, 0.7), (0, cab_y + (0.2 if tipo == "suv" else 0), 1.6), mat, raiz)
    caja("techo", (1.8, lc * 0.9, 0.08), (0, cab_y + (0.2 if tipo == "suv" else 0), 1.98), pintado(color, ruido=False), raiz)
    # ventanas oscuras con pilares
    caja("ventana_l", (0.04, lc * 0.82, 0.46), (-0.97, cab_y + (0.2 if tipo == "suv" else 0), 1.62), cristal, raiz)
    caja("ventana_r", (0.04, lc * 0.82, 0.46), (0.97, cab_y + (0.2 if tipo == "suv" else 0), 1.62), cristal, raiz)
    caja("parabrisas", (1.72, 0.06, 0.55), (0, cab_y - lc / 2 + (0.2 if tipo == "suv" else 0), 1.6), cristal, raiz)
    caja("luneta", (1.72, 0.06, 0.5), (0, cab_y + lc / 2 + (0.2 if tipo == "suv" else 0), 1.6), cristal, raiz)
    for sy in (-1, 1):
        caja("parachoques", (2.15, 0.22, 0.28), (0, sy * (largo / 2 + 0.02), 0.5), pintado("#8a8a92", ruido=False), raiz)
    if tipo == "grua":
        caja("plataforma", (2.0, 2.6, 0.2), (0, 1.9, 1.2), pintado("#9a9a9a"), raiz)
        caja("pluma", (0.2, 0.2, 2.4), (0, 3.0, 2.2), pintado("#e8c030", ruido=False), raiz)
    if tipo == "pickup":
        caja("caja_carga", (2.0, 2.0, 0.5), (0, 1.5, 1.25), oscuro, raiz)
    if tipo == "suv":
        caja("barra_luces", (1.4, 0.2, 0.15), (0, cab_y + 0.2, 2.1), emisivo("#ff2a2a", 2.0), raiz)
        caja("barra_azul", (0.5, 0.2, 0.15), (0.45, cab_y + 0.2, 2.1), emisivo("#2a4aff", 2.0), raiz)
        if color.lower() in ("#f2f2ee", "#ffffff", "#e8e8e8"):
            caja("franja", (2.12, largo * 0.55, 0.16), (0, 0.2, 0.92), pintado("#2c8a46", ruido=False), raiz)
            caja("estrella", (0.04, 0.5, 0.5), (1.07, -0.1, 1.15), pintado("#d8b020", ruido=False), raiz)
            caja("estrella_b", (0.04, 0.5, 0.5), (-1.07, -0.1, 1.15), pintado("#d8b020", ruido=False), raiz)
    for sx in (-1, 1):
        for sy in (-largo * 0.32, largo * 0.32):
            cilindro("rueda", (sx * 1.08, sy, 0.48), 0.48, 0.34, pintado("#1b1b1f", ruido=False), raiz, eje="x")
            cilindro("llanta", (sx * 1.26, sy, 0.48), 0.26, 0.05, pintado("#b8b8c0", ruido=False), raiz, eje="x")
    for sx in (-1, 1):
        esfera("faro", (sx * 0.7, -largo / 2 - 0.02, 0.95), (0.2, 0.06, 0.13), emisivo("#fff0b0", 6), raiz)
        esfera("luz_tras", (sx * 0.75, largo / 2 + 0.02, 0.95), (0.16, 0.05, 0.1), emisivo("#ff2020", 3), raiz)
    _faros_noche(raiz, largo, cab_y)
    return raiz, {"conductor": (-0.5, cab_y + (0.2 if tipo == "suv" else 0), 1.25), "copiloto": (0.5, cab_y, 1.25)}


def cielo_nubes(n=10, semilla=3, altura=60, color="#ffffff"):
    rnd = random.Random(semilla)
    mat = emisivo(color, 0.9)
    for _ in range(n):
        cx, cy = rnd.uniform(-80, 80), rnd.uniform(40, 120)
        for _ in range(5):
            esfera("nube", (cx + rnd.uniform(-9, 9), cy + rnd.uniform(-3, 3), altura + rnd.uniform(-3, 4)),
                   (rnd.uniform(6, 11), rnd.uniform(4, 6), rnd.uniform(2.5, 4)), mat)


def cartel_texto(cuerpo, loc, tam=0.3, fondo_c="#225a3a", ancho=2.2, alto=0.8):
    caja("cartel", (ancho, 0.08, alto), loc, pintado(fondo_c))
    texto(cuerpo, (loc[0], loc[1] - 0.06, loc[2]), tam, "#ffffff")


def anillo_nube(loc, radio=1.5):
    mat = emisivo("#f6f2ec", 0.8)
    for i in range(12):
        a = i / 12 * math.tau
        esfera("anillo", (loc[0] + math.cos(a) * radio, loc[1], loc[2] + math.sin(a) * radio), (0.5, 0.35, 0.5), mat)


# ───────────────────────── cámara ─────────────────────────
def camara_plano(cam_plan, objetivo, a, b, frente=(0.0, -1.0), ancho_cabeza=0.48, res=(1080, 1920), sensor=36.0):
    """Coloca y anima la cámara del plano a partir de los datos del director (tamaño, lente, giro, v, deriva,
    movimiento que se posa en la palabra clave). `objetivo` = punto 3D de la cabeza o del objeto."""
    cam = bpy.context.scene.camera
    cam.data.sensor_fit = "HORIZONTAL"
    cam.data.sensor_width = sensor
    cam.data.lens = cam_plan["lente"]
    cam.data.clip_start, cam.data.clip_end = 0.05, 4000
    cam.data.dof.use_dof = True
    cam.data.dof.aperture_fstop = cam_plan["f"]
    t = cam_plan["tamano"]
    ancho_cuadro = ancho_cabeza / t
    dist = min(ancho_cuadro * cam_plan["lente"] / sensor, DIST_MAX)  # más lejos el trazado pierde el suelo (se ve negro)
    giro = math.radians(cam_plan["giro"])
    incl = math.radians(cam_plan.get("inclinacion", 4))
    tgt = Vector(objetivo)

    def pos(d, extra_giro=0.0):
        g = giro + extra_giro
        return tgt + Vector((math.sin(g) * math.cos(incl) * d, -math.cos(g) * math.cos(incl) * d, math.sin(incl) * d))

    def apuntar(p):
        cam.location = p
        cam.rotation_euler = (tgt - p).to_track_quat("-Z", "Y").to_euler()
    cam.data.shift_y = (0.5 - cam_plan["v"]) * (res[1] / res[0])
    cam.data.dof.focus_distance = dist
    p0 = pos(dist)
    apuntar(p0)
    cam.keyframe_insert("location", frame=a)
    cam.keyframe_insert("rotation_euler", frame=a)
    mov = cam_plan.get("mover")
    d_fin = dist * cam_plan.get("deriva", 1.03)
    if mov:
        esc = mov["escala"]
        d1 = dist / esc
        apuntar(pos(dist * 0.995))
        cam.keyframe_insert("location", frame=mov["c0"])
        cam.keyframe_insert("rotation_euler", frame=mov["c0"])
        apuntar(pos(d1, math.radians(mov.get("giro_extra", 0))))
        cam.keyframe_insert("location", frame=mov["c1"])
        cam.keyframe_insert("rotation_euler", frame=mov["c1"])
        cam.data.dof.focus_distance = d1
        apuntar(pos(d1 * 0.99, math.radians(mov.get("giro_extra", 0))))
    else:
        apuntar(pos(d_fin))
    cam.keyframe_insert("location", frame=b)
    cam.keyframe_insert("rotation_euler", frame=b)
    base._set_interp(cam, "BEZIER")
    return cam


# ───────────────────────── reutilizados del kit anterior (gráficos sobre escena y efectos) ─────────────────────────
import kit_cartoon as _legacy  # noqa: E402

cartel, contador, velocidad, flecha_bombillas, efecto, grietas = (
    _legacy.cartel, _legacy.contador, _legacy.velocidad, _legacy.flecha_bombillas, _legacy.efecto, _legacy.grietas)


def mover(obj, desde, hasta, a, b, interp="LINEAR"):
    """Mueve un objeto entre dos puntos en cuadros globales a..b."""
    obj.location = desde
    obj.keyframe_insert("location", frame=int(a))
    obj.location = hasta
    obj.keyframe_insert("location", frame=int(b))
    base._set_interp(obj, interp)
    return obj


def pasto_junto_lente(centro, radio=3.0, m2=40, semilla=5):
    """Franja de hierba más densa (40+/m²) junto a la lente, con hueco donde pisan los actores."""
    return hierba(((centro[0] - radio, centro[1] - radio), (centro[0] + radio, centro[1] + radio)), m2, semilla)


# ═════════════════ W22 v1: assets CC0 reales (sustituyen a las formas procedurales de v0) ═════════════════
import assets_cc0 as _cc0  # noqa: E402

ARBOLES = ["tree_small_02", "jacaranda_tree", "island_tree_01", "island_tree_03", "island_tree_02"]
_banda_actual = {"v": "dia"}


def receta_luz(id_, sol_extra=0.0, expo_extra=0.0):  # noqa: F811  (reemplaza la de v0: cielo = HDRI real)
    r = _luz.receta(id_)
    _ctx["receta"], _ctx["brillo"] = r, _per.brillo_figura(r["figura"])
    _banda_actual["v"] = r["banda"]
    s = bpy.context.scene
    fuerza = {"dia": 1.0, "atardecer": 0.9, "noche": 0.10, "lampara": 0.2, "neon": 0.15}.get(r["banda"], 1.0)
    k = r["key"]
    _cc0.cielo(r["banda"], giro=math.radians(k["azimut"] + 90), fuerza=fuerza)
    el, az = math.radians(k["elevacion"]), math.radians(k["azimut"])
    es_sol = k["energia"] < 20
    for nombre, cfg in (("key", k), ("fill", r["fill"]), ("rim", r["rim"])):
        ld = bpy.data.lights.new("Luz_" + nombre, "SUN" if es_sol else "AREA")
        ld.color = hexa(cfg["color"])[:3]
        e = cfg["energia"] + (sol_extra if nombre == "key" else 0)
        if r["banda"] == "noche" and es_sol:
            e *= 2.2  # luna que SÍ ilumina: la noche no puede salir negra
        ld.energy = e
        if es_sol:
            ld.angle = math.radians(0.6 if nombre == "key" else 12)
        else:
            ld.size = 2.5
        ob = bpy.data.objects.new("Luz_" + nombre, ld)
        bpy.context.collection.objects.link(ob)
        el2, az2 = math.radians(cfg["elevacion"]), math.radians(cfg["azimut"])
        dd = Vector((math.sin(az2) * math.cos(el2), -math.cos(az2) * math.cos(el2), math.sin(el2)))
        ob.location = dd * 12 + Vector((0, 0, 1))
        ob.rotation_euler = (-dd).to_track_quat("-Z", "Y").to_euler()
    s.view_settings.exposure = r["exposicion"] + expo_extra
    return r


def suelo(tam=(60, 60), color="#6a8f3a", loc=(0, 0, 0), nombre="suelo"):  # noqa: F811
    """Suelo de pasto con textura PBR real (a 600 m no se ve negro: el plano llega al horizonte)."""
    ob = caja(nombre, (max(tam[0], 900), max(tam[1], 900), 0.1), (loc[0], loc[1], -0.05 + loc[2]),
              _cc0.material_pbr("leafy_grass", 5.0, tinte=hexa("#4fb02c") if _banda_actual["v"] in ("dia", "atardecer") else hexa("#2f5a44"), modo="VERDE"))
    return ob


def carretera(largo=120, ancho=7, y0=0.0, color="#55535c"):  # noqa: F811
    """Asfalto real (Poly Haven asphalt_02), rayas y arcenes; doble línea amarilla y bordes blancos."""
    largo = max(largo, 900)
    noche = _banda_actual["v"] in ("noche", "lampara", "neon")
    mat = _cc0.material_pbr("asphalt_02", 3.0, tinte=hexa("#aab0c0") if noche else None)
    caja("asfalto", (ancho, largo, 0.05), (0, y0, 0.01), mat)
    f_ = 0.25 if noche else 0.9
    for sx in (-0.12, 0.12):
        caja("linea_amarilla", (0.1, largo, 0.01), (sx, y0, 0.045), emisivo("#e8b820", f_))
    for lado in (-1, 1):
        caja("borde", (0.16, largo, 0.01), (lado * (ancho / 2 - 0.3), y0, 0.045), emisivo("#e8e8e0", f_))
        caja("arcen", (1.8, largo, 0.03), (lado * (ancho / 2 + 0.9), y0, 0.005), _cc0.material_pbr("gravel_road", 2.5))


def hierba(zona=((3.0, -20.0), (9.0, 20.0)), m2=90, semilla=17, color="#5fa03c", huecos=()):  # noqa: F811
    """Pasto real: matas de Poly Haven (m2 de v0 -> matas por m2 = m2/18, tope 6)."""
    return _cc0.pasto_matas(zona, por_m2=min(9.0, max(1.0, m2 / 4.0)), semilla=semilla, huecos=huecos)


def arbol(loc=(4, 0, 0), alto=5.0, semilla=12, hoja="#3f8a3a", tronco="#6d4a32"):  # noqa: F811
    _cc0.arbol(ARBOLES[semilla % len(ARBOLES)] if semilla != 12 else ARBOLES[0], loc, alto, giro=semilla * 0.7)
    return loc


def tocon(loc=(4, 0, 0)):  # noqa: F811
    _cc0.arbol("tree_stump_01", loc, 0.9)


def cielo_nubes(n=10, semilla=3, altura=60, color="#ffffff"):  # noqa: F811
    """Las nubes ya vienen en el HDRI de Poly Haven."""
    return None


def vehiculo(tipo="pickup", color="#2a5db0", loc=(0, 0, 0), giro=0.0):  # noqa: F811
    """Auto real de Kenney Car Kit (CC0), ventanillas abiertas para ver al conductor, faros de verdad de noche.
    La patrulla = police (blanco) + franja verde + estrella + barra de luces. Devuelve (raiz, {asiento: pos})."""
    es_patrulla = tipo == "suv" and color.lower() in ("#f2f2ee", "#ffffff", "#e8e8e8")
    raiz, partes = _cc0.auto("patrulla" if es_patrulla else tipo, 1.45)
    # W60: los modelos de Kenney traen el suelo en z = -0,3 (las ruedas quedaban medio enterradas): se suben a z = 0.
    for o in partes:
        if o.parent is raiz:
            o.location = (o.location[0], o.location[1], o.location[2] + KENNEY_SUBE)
    raiz.location = loc
    raiz.rotation_euler = (0, 0, math.radians(giro))
    cuerpo = next((o for o in partes if o.name.startswith("body")), None)
    if cuerpo is not None:
        _abrir_ventanillas(cuerpo)
    for o in partes:
        if o.type == "MESH" and o.data.materials:
            m = o.data.materials[0].copy()
            if m.use_nodes:
                for n in m.node_tree.nodes:
                    if n.type == "BSDF_PRINCIPLED":
                        n.inputs["Roughness"].default_value = 0.42
                        n.inputs["Metallic"].default_value = 0.0
                        n.inputs["Specular IOR Level"].default_value = 0.4
            o.data.materials[0] = m
    if not es_patrulla and tipo not in ("taxi",):
        _tinte_carroceria(partes, color)
    # Medidas del modelo (Kenney, en el espacio de la raíz, sin escala): ancho 1,5, largo 2,9, techo en z = 1,4.
    W, TECHO = KENNEY_ANCHO, KENNEY_TECHO
    if es_patrulla:
        for sx in (-1, 1):   # franja y estrella PEGADAS al costado (antes: una losa verde más ancha que el auto)
            caja("franja", (0.02, 1.5, 0.14), (sx * (W / 2 + 0.006), 0.1, 0.55 + KENNEY_SUBE), pintado("#2c8a46", ruido=False), raiz)
            caja("estrella", (0.02, 0.3, 0.3), (sx * (W / 2 + 0.012), -0.25, 0.75 + KENNEY_SUBE), emisivo("#e8c020", 1.2), raiz)
        caja("barra_base", (0.9, 0.2, 0.06), (0, 0.1, TECHO + 0.03), pintado("#1b1b1f", ruido=False), raiz)
        caja("barra_roja", (0.4, 0.16, 0.1), (-0.22, 0.1, TECHO + 0.1), emisivo("#ff2a2a", 1.2), raiz)
        caja("barra_azul", (0.4, 0.16, 0.1), (0.22, 0.1, TECHO + 0.1), emisivo("#2a4aff", 1.2), raiz)
    # interior (se ve por las ventanillas abiertas): asiento, salpicadero y volante DENTRO del casco
    caja("asiento", (0.45, 0.16, 0.45), (-0.36, 0.55, 0.95), pintado("#2b2b32", ruido=False), raiz)
    caja("salpicadero", (1.2, 0.3, 0.26), (0, -0.5, 0.98), pintado("#26262c", ruido=False), raiz)
    cilindro("volante", (-0.36, -0.36, 1.18), 0.15, 0.03, pintado("#101014", ruido=False), raiz, eje="y")
    largo = 2.9 * 1.45
    _faros_noche(raiz, largo, 0.0)
    # asiento del conductor/copiloto en unidades de la raíz; z = altura de la cadera sobre el suelo / escala de la raíz
    return raiz, {"conductor": (-0.38, 0.35, 0.51), "copiloto": (0.38, 0.35, 0.51)}


KENNEY_SUBE = 0.3      # el suelo de los GLB de Kenney está en z = -0,3
KENNEY_ANCHO = 1.5
KENNEY_TECHO = 1.4


def _abrir_ventanillas(cuerpo):
    """Corta las ventanillas laterales del carrocería (booleano) para que se vea el interior y al conductor."""
    bpy.context.view_layer.update()
    cutter = bpy.data.objects.new("corte_ventana", bpy.data.meshes.new("corte_ventana"))
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bm.to_mesh(cutter.data)
    bm.free()
    bpy.context.collection.objects.link(cutter)
    cutter.parent = cuerpo
    cutter.location = (0, -0.05, 0.78)
    cutter.scale = (2.2, 0.9, 0.3)
    md = cuerpo.modifiers.new("ventanas", "BOOLEAN")
    md.operation, md.object, md.solver = "DIFFERENCE", cutter, "EXACT"
    cutter.hide_render = True
    cutter.display_type = "WIRE"


def _tinte_carroceria(partes, color):
    c = hexa(color)
    for o in partes:
        if o.type != "MESH" or not o.name.startswith("body") or not o.data.materials:
            continue
        m = o.data.materials[0]
        if not m.use_nodes:
            continue
        nt = m.node_tree
        pb = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
        tex = next((n for n in nt.nodes if n.type == "TEX_IMAGE"), None)
        if pb is None or tex is None:
            continue
        mx = nt.nodes.new("ShaderNodeMix")
        mx.data_type, mx.blend_type = "RGBA", "COLOR"
        mx.inputs[0].default_value = 0.8
        nt.links.new(tex.outputs[0], mx.inputs[6])
        mx.inputs[7].default_value = c
        nt.links.new(mx.outputs[2], pb.inputs["Base Color"])


def trigal(x, ancho, largo, tono=0):
    """Franja de cultivo dorado (plana, con textura real teñida) a x, de `ancho` m."""
    t = [(0.95, 0.72, 0.2, 1), (0.85, 0.55, 0.15, 1), (1.0, 0.82, 0.3, 1)][tono % 3]
    caja("trigal", (ancho, largo, 0.04), (x, 0, 0.02 + 0.004 * tono),
         _cc0.material_pbr("dry_mud_field_001", 3.0, tinte=t, modo="VERDE"))
    # matas de espiga cerca del camino para que no sea una alfombra lisa


def volante(loc, radio=0.2, mat=None):
    """Volante de aro (toro) con dos radios, mirando hacia -Y (hacia el conductor)."""
    mat = mat or pintado("#121216", ruido=False)
    bm = bmesh.new()
    n, m, R, r = 28, 8, radio, radio * 0.14
    anillos = []
    for i in range(n):
        a = i / n * math.tau
        fila = []
        for j in range(m):
            b = j / m * math.tau
            fila.append(bm.verts.new(((R + r * math.cos(b)) * math.cos(a), r * math.sin(b), (R + r * math.cos(b)) * math.sin(a))))
        anillos.append(fila)
    for i in range(n):
        for j in range(m):
            try:
                bm.faces.new((anillos[i][j], anillos[(i + 1) % n][j], anillos[(i + 1) % n][(j + 1) % m], anillos[i][(j + 1) % m]))
            except ValueError:
                pass
    ob = _objeto("volante", bm, mat, loc, suave=True)
    ob.scale = (1, 1, 1)
    caja("radio_v", (radio * 1.9, 0.03, 0.035), (loc[0], loc[1], loc[2]), mat)
    caja("radio_v2", (0.035, 0.03, radio * 0.95), (loc[0], loc[1], loc[2] - radio * 0.45), mat)
    return ob


def cabina_pov(centro_x=-0.4, y=-3.4, z=1.0):
    """Interior visto desde el asiento del conductor: salpicadero con relojes, volante, marco del parabrisas y retrovisor."""
    caja("salpicadero", (2.3, 0.7, 0.45), (0, y - 0.1, z - 0.22), pintado("#4a5064", ruido=False))
    caja("visera_cuadro", (0.9, 0.45, 0.2), (centro_x, y - 0.15, z + 0.02), pintado("#394056", ruido=False))
    for dx in (-0.2, 0.2):
        cilindro("reloj", (centro_x + dx, y - 0.37, z + 0.04), 0.11, 0.02, emisivo("#e0a860", 0.35), eje="y")
        cilindro("reloj_aro", (centro_x + dx, y - 0.36, z + 0.04), 0.13, 0.01, pintado("#5a6078", ruido=False), eje="y")
    volante((centro_x, y - 0.55, z + 0.08), 0.24)
    for sx in (-1, 1):
        caja("pilar_a", (0.12, 0.12, 1.5), (sx * 1.0, y + 0.7, z + 0.7), pintado("#394056", ruido=False))
    caja("marco_alto", (2.2, 0.14, 0.14), (0, y + 0.7, z + 1.45), pintado("#394056", ruido=False))
    caja("retrovisor", (0.4, 0.06, 0.12), (0.1, y + 0.6, z + 1.3), pintado("#4a5064", ruido=False))


def niebla(densidad=0.006):
    """Niebla baja: cubo con volumen que dispersa los faros (la noche sin luz se ve plana)."""
    ob = caja("niebla", (260, 260, 14), (0, 40, 7), None)
    m = bpy.data.materials.new("Niebla")
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = _nodo(nt, "ShaderNodeOutputMaterial")
    vs = _nodo(nt, "ShaderNodeVolumeScatter")
    vs.inputs["Density"].default_value = densidad
    vs.inputs["Color"].default_value = (0.75, 0.8, 0.95, 1)
    nt.links.new(vs.outputs[0], out.inputs["Volume"])
    ob.data.materials.clear()
    ob.data.materials.append(m)
    ob.visible_shadow = False
    return ob


def faros_pov(loc, energia=22000):
    """Faros del auto propio, vistos desde la cabina: dos focos hacia +Y que pintan la carretera y la lluvia."""
    for sx in (-0.65, 0.65):
        ld = bpy.data.lights.new("faro_pov", "SPOT")
        ld.energy, ld.spot_size, ld.spot_blend, ld.color = energia, math.radians(48), 0.55, (1.0, 0.93, 0.75)
        ld.shadow_soft_size = 0.15
        ob = bpy.data.objects.new("faro_pov", ld)
        bpy.context.collection.objects.link(ob)
        ob.location = (loc[0] + sx, loc[1], loc[2])
        ob.rotation_euler = (math.radians(86), 0, 0)  # +Y y un pelo hacia abajo


def camara_pov(cam_plan, pos, mira, a, b):
    """Cámara dentro del auto, a la altura de los ojos del conductor: mira por el parabrisas; avanza un poco."""
    cam = bpy.context.scene.camera
    cam.data.sensor_fit, cam.data.sensor_width = "HORIZONTAL", 36.0
    cam.data.lens = cam_plan.get("lente", 24)
    cam.data.clip_start, cam.data.clip_end = 0.05, 4000
    cam.data.dof.use_dof = False
    cam.data.shift_y = 0.0
    p0, tgt = Vector(pos), Vector(mira)
    for c, u in ((a, 0.0), (b, 1.0)):
        p = p0 + Vector((0, 0.35 * u, 0))
        cam.location = p
        cam.rotation_euler = (tgt - p).to_track_quat("-Z", "Y").to_euler()
        cam.keyframe_insert("location", frame=c)
        cam.keyframe_insert("rotation_euler", frame=c)
    base._set_interp(cam, "LINEAR")
    return cam


# ═════════════════════════ W22 v2 ═════════════════════════
# Contorno de tinta en todo, lluvia 3D en vetas con degradado, cabina POV redondeada y autos más grandes.
_vehiculo_v1 = vehiculo
ESCALA_AUTO_V2 = 1.22


def vehiculo(tipo="pickup", color="#2a5db0", loc=(0, 0, 0), giro=0.0):  # noqa: F811
    """El auto de v1 un 22 % más grande (los jueces lo veían «en miniatura»); asientos y conductor escalan con él."""
    raiz, asientos = _vehiculo_v1(tipo, color, loc, giro)
    raiz.scale = tuple(v * ESCALA_AUTO_V2 for v in raiz.scale)
    return raiz, asientos


def redondear(ob, ancho=0.05, seg=4):
    """Bisel con normales endurecidas: la caja deja de verse como bloque."""
    ancho = min(ancho, max(0.004, min(ob.dimensions) * 0.45))
    for p in ob.data.polygons:
        p.use_smooth = True
    m = ob.modifiers.new("red", "BEVEL")
    m.width, m.segments, m.limit_method = ancho, seg, "NONE"
    try:
        m.harden_normals = True
    except Exception:
        pass
    return ob


def caja_red(nombre, tam, loc, mat, padre=None, ancho=0.06, seg=4):
    return redondear(caja(nombre, tam, loc, mat, padre), ancho, seg)


def varilla(nombre, a, b, radio, mat, seg=14):
    """Cilindro redondo entre los puntos a y b (con bolas en los extremos): pilares, radios, brazos del limpiaparabrisas."""
    va, vb = Vector(a), Vector(b)
    d = vb - va
    ob = cilindro(nombre, tuple((va + vb) / 2), radio, d.length, mat, seg=seg)
    ob.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
    esfera(nombre + "_a", tuple(va), (radio,) * 3, mat, seg=12)
    esfera(nombre + "_b", tuple(vb), (radio,) * 3, mat, seg=12)
    return ob


def volante(loc, radio=0.2, mat=None):  # noqa: F811
    """Volante redondo: aro grueso de toro, cubo abombado y tres radios de tubo."""
    mat = mat or pintado("#17171c", ruido=False)
    R, r = radio, radio * 0.17
    bm = bmesh.new()
    n, m = 40, 12
    anillos = []
    for i in range(n):
        a = i / n * math.tau
        anillos.append([bm.verts.new(((R + r * math.cos(j / m * math.tau)) * math.cos(a), r * math.sin(j / m * math.tau),
                                      (R + r * math.cos(j / m * math.tau)) * math.sin(a))) for j in range(m)])
    for i in range(n):
        for j in range(m):
            try:
                bm.faces.new((anillos[i][j], anillos[(i + 1) % n][j], anillos[(i + 1) % n][(j + 1) % m], anillos[i][(j + 1) % m]))
            except ValueError:
                pass
    aro = _objeto("volante", bm, mat, loc, suave=True)
    esfera("volante_cubo", loc, (R * 0.34, R * 0.2, R * 0.34), mat, seg=20)
    for ang in (-90, 90, 180):
        t = math.radians(ang)
        d = Vector((math.sin(t), 0, math.cos(t)))
        c = Vector(loc)
        varilla("volante_radio", tuple(c + d * R * 0.2), tuple(c + d * (R - r * 0.5)), R * 0.075, mat, seg=10)
    return aro


def cabina_pov(centro_x=-0.4, y=-3.4, z=1.0):  # noqa: F811
    """Interior visto desde el asiento: salpicadero curvo, cuadro de relojes con visera redonda, volante de tubo,
    pilares inclinados, marco del parabrisas, retrovisor y limpiaparabrisas. Todo con bordes redondeados."""
    plas = pintado("#4a5064", ruido=False)
    osc = pintado("#394056", ruido=False)
    negro = pintado("#17171c", ruido=False)
    caja_red("salpicadero", (2.4, 0.7, 0.4), (0, y - 0.1, z - 0.26), plas, ancho=0.16, seg=6)
    tab = cilindro("tablero_curvo", (0, y + 0.08, z - 0.12), 0.2, 2.34, plas, seg=24)
    tab.rotation_euler = (0, math.pi / 2, 0)
    tab.scale = (1.0, 1.35, 1.0)
    caja_red("visera_cuadro", (1.0, 0.42, 0.24), (centro_x, y - 0.12, z + 0.0), osc, ancho=0.1, seg=6)
    for dx in (-0.22, 0.22):
        cilindro("reloj", (centro_x + dx, y - 0.34, z + 0.02), 0.11, 0.03, emisivo("#e0a860", 0.35), eje="y")
        c2 = cilindro("reloj_aro", (centro_x + dx, y - 0.32, z + 0.02), 0.135, 0.03, plas, eje="y")
        c2.name = "reloj_aro"
    volante((centro_x, y - 0.6, z + 0.1), 0.27)
    # pilares A inclinados + techo en arco suave con bolas en las uniones
    for sx in (-1, 1):
        varilla("pilar_a", (sx * 1.12, y + 0.35, z - 0.1), (sx * 0.9, y + 0.95, z + 1.45), 0.065, osc)
        caja_red("puerta", (0.3, 1.5, 0.5), (sx * 1.3, y + 0.15, z - 0.12), plas, ancho=0.12, seg=5)
    varilla("marco_alto_i", (-0.9, y + 0.95, z + 1.45), (0.0, y + 0.95, z + 1.51), 0.06, osc)
    varilla("marco_alto_d", (0.0, y + 0.95, z + 1.51), (0.9, y + 0.95, z + 1.45), 0.06, osc)
    # retrovisor
    varilla("retro_brazo", (0.1, y + 0.9, z + 1.42), (0.1, y + 0.78, z + 1.28), 0.012, negro, seg=8)
    esfera("retrovisor", (0.1, y + 0.76, z + 1.25), (0.2, 0.035, 0.065), osc, seg=20)
    # W60: techo y bajos cerrados (antes se veía la carretera bajo el tablero y no había techo)
    caja("techo_cabina", (2.8, 3.4, 0.1), (0, y - 0.6, z + 1.62), osc)
    caja("bajos_tablero", (2.8, 0.3, 1.2), (0, y - 0.55, z - 0.95), negro)
    caja("piso_cabina", (2.8, 2.4, 0.1), (0, y - 1.5, z - 0.78), negro)
    # limpiaparabrisas: dos brazos finos redondeados con escobilla
    for sx, ang in ((-0.35, 26), (0.45, 18)):
        t = math.radians(ang)
        p0 = (sx, y + 0.58, z - 0.1)
        p1 = (sx + 0.62 * math.sin(t), y + 0.62, z - 0.1 + 0.62 * math.cos(t) * 0.55)
        varilla("limpia", p0, p1, 0.014, negro, seg=8)


RAD_LLUVIA = 0.55   # v3: vetas más finas


def lluvia(n=1500, semilla=3, a=1, b=60, caida=3.0):
    """Lluvia 3D: n vetas cónicas (punta arriba = cola que se desvanece) repartidas en profundidad, más largas y gruesas
    cuanto más lejos para que se lean a cualquier distancia; el campo cae `caida` m durante el plano (desenfoque real)."""
    rnd = random.Random(semilla)
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
    viento = Vector((0.1, 0.02, -1.0)).normalized()
    for _ in range(n):
        d = -4.0 + (rnd.random() ** 1.8) * 46.0
        ancho = 2.5 + 0.34 * (d + 5.0)
        cab = Vector((rnd.uniform(-1, 1) * ancho, d, rnd.uniform(0.05, 9.5 + 0.12 * d)))
        largo = min(2.4, 0.5 + 0.045 * max(d, 0.0)) * rnd.uniform(0.8, 1.3)
        rad = (0.0016 + 0.0007 * max(d, 0.0) + rnd.uniform(0, 0.0012)) * RAD_LLUVIA
        cola = cab - viento * largo
        ejex = Vector((1, 0, 0))
        ejey = viento.cross(ejex).normalized()
        ejex = ejey.cross(viento).normalized()
        anillo = [bm.verts.new(cab + ejex * rad * math.cos(k * math.pi / 2) + ejey * rad * math.sin(k * math.pi / 2)) for k in range(4)]
        punta = bm.verts.new(cola)
        for k in range(4):
            fa = bm.faces.new((anillo[k], anillo[(k + 1) % 4], punta))
            for lp in fa.loops:
                lp[uv].uv = (0.0, 0.0 if lp.vert is punta else 1.0)
    me = bpy.data.meshes.new("lluvia")
    bm.to_mesh(me)
    bm.free()
    m = bpy.data.materials.new("Lluvia")
    m.use_nodes = True
    nt = m.node_tree
    for nd in list(nt.nodes):
        nt.nodes.remove(nd)
    out = _nodo(nt, "ShaderNodeOutputMaterial")
    e = _nodo(nt, "ShaderNodeEmission")
    e.inputs["Color"].default_value = (0.78, 0.88, 1.0, 1.0)
    e.inputs["Strength"].default_value = 2.6
    tr = _nodo(nt, "ShaderNodeBsdfTransparent")
    mix = _nodo(nt, "ShaderNodeMixShader")
    uvn = _nodo(nt, "ShaderNodeUVMap")
    uvn.uv_map = "UVMap"
    sep = _nodo(nt, "ShaderNodeSeparateXYZ")
    pw = _nodo(nt, "ShaderNodeMath", operation="POWER")
    pw.inputs[1].default_value = 1.6
    nt.links.new(uvn.outputs[0], sep.inputs[0])
    nt.links.new(sep.outputs["Y"], pw.inputs[0])
    nt.links.new(pw.outputs[0], mix.inputs[0])
    nt.links.new(tr.outputs[0], mix.inputs[1])
    nt.links.new(e.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])
    me.materials.append(m)
    ob = bpy.data.objects.new("lluvia", me)
    bpy.context.collection.objects.link(ob)
    ob.visible_shadow = False
    ob.visible_glossy = False
    ob.location = (0, 0, 0)
    ob.keyframe_insert("location", frame=a)
    ob.location = (0, 0, -caida)
    ob.keyframe_insert("location", frame=b)
    base._set_interp(ob, "LINEAR")
    return ob


_TINTA_NO = ("suelo", "asfalto", "arcen", "linea", "borde", "trigal", "niebla", "gota", "lluvia", "corte_", "hierba", "pasto",
             "grass", "cielo", "nube", "hoyo", "tinta", "cara", "decal", "pupila", "ojo", "humo", "billete")


def _material_translucido(m):
    if m is None or not m.use_nodes:
        return False
    for nd in m.node_tree.nodes:
        if nd.type in ("BSDF_TRANSPARENT", "BSDF_GLASS", "VOLUME_SCATTER", "BSDF_REFRACTION"):
            return True
        if nd.type == "BSDF_PRINCIPLED":
            try:
                if nd.inputs["Alpha"].is_linked or nd.inputs["Alpha"].default_value < 0.98:
                    return True
                if nd.inputs["Transmission Weight"].default_value > 0.4:
                    return True
            except KeyError:
                pass
    return False


def _mat_transparente():
    key = ("transp",)
    if key not in _ctx["mats"]:
        m = bpy.data.materials.new("TintaHueco")
        m.use_nodes = True
        nt = m.node_tree
        for nd in list(nt.nodes):
            nt.nodes.remove(nd)
        out = _nodo(nt, "ShaderNodeOutputMaterial")
        tr = _nodo(nt, "ShaderNodeBsdfTransparent")
        nt.links.new(tr.outputs[0], out.inputs["Surface"])
        _ctx["mats"][key] = m
    return _ctx["mats"][key]


def tinta_global(px=0.0095, tope_caras=45000):
    """Contorno de tinta a TODO lo sólido: por cada objeto se crea una COPIA solo de tinta (malla evaluada, sin las caras
    de alfa/vidrio, con material transparente) hija del original, y a la copia se le aplica un casco invertido (solidify
    con normales volteadas) cuyo grosor sigue la distancia a la cámara (~3 px de línea a 768 de alto). El original no se
    toca (huecos de ventanas, hojas con alfa, animación). Funciona en Cycles y EEVEE; no usa Freestyle.
    Se salta suelo, hierba, niebla, lluvia, figuras (ya traen su tinta) y mallas compartidas por muchas instancias."""
    sc = bpy.context.scene
    cam = sc.camera
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    cp = cam.matrix_world.translation
    # W58: el grosor sigue la distancia MÍNIMA a la cámara durante el plano (antes: la del frame actual). Un auto que
    # entra desde lejos traía casco grueso (tope 0,5 m) y al llegar a cámara salía una mancha negra.
    dmin = {}
    f0, f1 = int(base._shot["f0"]), int(base._shot["f1"])
    f_ini = sc.frame_current
    for fr in sorted({f0 + round((f1 - f0) * u_ / 8) for u_ in range(9)}):
        sc.frame_set(fr)
        cpf = cam.matrix_world.translation.copy()
        for o_ in bpy.data.objects:
            if o_.type == "MESH":
                dd = (o_.matrix_world.translation - cpf).length
                dmin[o_.name] = min(dmin.get(o_.name, dd), dd)
    sc.frame_set(f_ini)
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    cp = cam.matrix_world.translation
    figuras = set()
    for ob in bpy.data.objects:
        if ob.type == "EMPTY" and any(h.name.endswith("_cabeza") for h in ob.children_recursive):
            figuras.update(h.name for h in ob.children_recursive)
    tinta, hueco = _tinta_mat(), _mat_transparente()
    n = 0
    for ob in list(bpy.data.objects):
        if ob.type != "MESH" or ob.hide_render or ob.name in figuras:
            continue
        bajo = ob.name.lower()
        if any(s_ in bajo for s_ in _TINTA_NO) or ob.data.users > 2 or any(md.name == "tinta" for md in ob.modifiers):
            continue
        if not ob.data.polygons or len(ob.data.polygons) > tope_caras or max(ob.dimensions) > 45 or max(ob.dimensions) < 0.02:
            continue
        mats = [m for m in ob.data.materials]
        if any(m is not None and m.name.startswith(("Tinta", "Lluvia", "Niebla", "Vidrio")) for m in mats):
            continue
        try:
            me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
        except Exception:
            continue
        bm = bmesh.new()
        bm.from_mesh(me)
        malos = [f for f in bm.faces if f.material_index < len(mats) and _material_translucido(mats[f.material_index])]
        if malos:
            bmesh.ops.delete(bm, geom=malos, context="FACES")
        if not bm.faces:
            bm.free()
            bpy.data.meshes.remove(me)
            continue
        d = max(0.5, (ob.matrix_world.translation - cp).length)
        if dmin.get(ob.name, d) < d - 1.0:      # se acerca a cámara durante el plano: grosor por el punto cercano, con piso 3 m
            d = max(3.0, dmin[ob.name])
        esc = max(0.05, sum(ob.matrix_world.to_scale()) / 3.0)
        grosor = max(0.012, min(0.5, d * px)) / esc
        bm.normal_update()
        acc = {}
        for v in bm.verts:
            kk = (round(v.co.x, 4), round(v.co.y, 4), round(v.co.z, 4))
            acc[kk] = acc.get(kk, Vector((0, 0, 0))) + v.normal
        for v in bm.verts:
            nn = acc[(round(v.co.x, 4), round(v.co.y, 4), round(v.co.z, 4))]
            if nn.length > 1e-6:
                v.co += nn.normalized() * grosor
        bmesh.ops.reverse_faces(bm, faces=list(bm.faces))   # casco invertido: solo se ve la pared lejana (Backfacing en el material)
        for f in bm.faces:
            f.material_index = 0
            f.smooth = True
        bm.to_mesh(me)
        bm.free()
        me.materials.clear()
        me.materials.append(tinta)
        cp_ob = bpy.data.objects.new("tinta_" + ob.name, me)
        bpy.context.collection.objects.link(cp_ob)
        cp_ob.parent = ob
        cp_ob.matrix_parent_inverse.identity()
        cp_ob.visible_shadow = False
        cp_ob.visible_glossy = False
        cp_ob.visible_diffuse = False
        cp_ob.visible_transmission = False
        cp_ob.visible_volume_scatter = False
        n += 1
    print(f"TINTA_GLOBAL {n} objetos")
    return n


# ═════════════════════════ W22 v3 ═════════════════════════
# Autos generados (imagen cartoon → Rodin) en vez de Kenney, lluvia fina y translúcida que no tapa al sujeto.
# Los .glb generados NO se versionan: van en recursos/cartoon-cc0/autos-ia/ (o W22_AUTOS_GLB). Si faltan, se usa Kenney.
_vehiculo_v2 = vehiculo
LARGO_AUTO_V3 = 4.7
_AUTO_GLB = {"patrulla": "patrulla.glb", "sedan": "sedan.glb", "pickup": "suv.glb", "suv": "suv.glb", "grua": "grua.glb"}
# (x conductor, y a lo largo, z) como fracción del auto ya escalado; el frente es -Y
_ASIENTO_V3 = {"patrulla": (-0.2, 0.02, 0.5), "sedan": (-0.2, 0.0, 0.46), "suv": (-0.2, 0.05, 0.5), "grua": (-0.2, -0.28, 0.52)}


def _dir_autos():
    import os
    p = Path(os.environ.get("W22_AUTOS_GLB") or (Path(_cc0.ruta()) / "autos-ia"))
    return p if p.is_dir() else None


def _material_glb_a_color(ob):
    """El GLB de Rodin trae la textura en Emission con base negra: se pasa a Base Color con brillo suave de dibujo."""
    for slot in ob.material_slots:
        m = slot.material
        if m is None or not m.use_nodes:
            continue
        nt = m.node_tree
        pb = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if pb is None:
            continue
        tex = next((l.from_node for l in nt.links if l.to_socket == pb.inputs["Emission Color"] and l.from_node.type == "TEX_IMAGE"), None)
        if tex is None:
            tex = next((n for n in nt.nodes if n.type == "TEX_IMAGE"), None)
        if tex is None:
            continue
        for l in list(pb.inputs["Emission Color"].links):
            nt.links.remove(l)
        pb.inputs["Emission Strength"].default_value = 0.0
        nt.links.new(tex.outputs["Color"], pb.inputs["Base Color"])
        pb.inputs["Roughness"].default_value = 0.42
        pb.inputs["Metallic"].default_value = 0.0
        if "Specular IOR Level" in pb.inputs:
            pb.inputs["Specular IOR Level"].default_value = 0.35


def vehiculo(tipo="pickup", color="#2a5db0", loc=(0, 0, 0), giro=0.0):  # noqa: F811
    """Auto generado con IA (GLB). patrulla = suv blanco; pickup/suv de color = el SUV azul; grúa; sedán."""
    d = _dir_autos()
    es_patrulla = tipo == "suv" and color.lower() in ("#f2f2ee", "#ffffff", "#e8e8e8")
    clave = "patrulla" if es_patrulla else tipo
    f = (d / _AUTO_GLB[clave]) if d is not None and clave in _AUTO_GLB else None
    if f is None or not f.exists():
        return _vehiculo_v2(tipo, color, loc, giro)
    raiz = bpy.data.objects.new("veh_" + tipo, None)
    bpy.context.collection.objects.link(raiz)
    bpy.ops.object.select_all(action="DESELECT")
    bpy.ops.import_scene.gltf(filepath=str(f))
    imp = list(bpy.context.selected_objects)
    mallas = [o for o in imp if o.type == "MESH"]
    for o in imp:
        if o.parent is None or o.parent not in imp:
            o.parent = raiz
            o.matrix_parent_inverse.identity()
    bpy.context.view_layer.update()
    # caja envolvente en el espacio de la raíz (la raíz aún sin escala)
    pts = [o.matrix_world @ Vector(c) for o in mallas for c in o.bound_box]
    mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    largo = mx.y - mn.y
    esc = LARGO_AUTO_V3 / largo
    cen = (mn + mx) / 2
    for o in imp:
        if o.parent is raiz:
            o.location = (o.location - Vector((cen.x, cen.y, mn.z)))
            o.scale = tuple(v * esc for v in o.scale)
            o.location = o.location * esc
    for o in mallas:
        _material_glb_a_color(o)
        o.name = "auto_" + o.name
    raiz.location = loc
    raiz.rotation_euler = (0, 0, math.radians(giro))
    ancho, alto = (mx.x - mn.x) * esc, (mx.z - mn.z) * esc
    ax, ay, az = _ASIENTO_V3.get(clave, (-0.2, 0.0, 0.5))
    asiento = (ax * ancho, ay * LARGO_AUTO_V3, az * alto)
    cop = (-asiento[0], asiento[1], asiento[2])
    _faros_noche(raiz, LARGO_AUTO_V3, asiento[1])
    return raiz, {"conductor": asiento, "copiloto": cop}


_lluvia_base = lluvia


def lluvia(n=1500, semilla=3, a=1, b=60, caida=3.0):  # noqa: F811
    """v3: vetas más finas (radio ×0,55), opacidad máx. 0,35 y desvanecida cerca de la cámara (no tapa al sujeto)."""
    ob = _lluvia_base(n, semilla, a, b, caida)
    m = ob.data.materials[0]
    nt = m.node_tree
    mix = next(nd for nd in nt.nodes if nd.type == "MIX_SHADER")
    pw = next(nd for nd in nt.nodes if nd.type == "MATH" and nd.operation == "POWER")
    cd = _nodo(nt, "ShaderNodeCameraData")
    rest = _nodo(nt, "ShaderNodeMath", operation="SUBTRACT")
    rest.name = "LluviaFadeDist"
    rest.inputs[1].default_value = 3.0
    div = _nodo(nt, "ShaderNodeMath", operation="DIVIDE")
    div.inputs[1].default_value = 2.0
    div.use_clamp = True
    mul = _nodo(nt, "ShaderNodeMath", operation="MULTIPLY")
    mul.inputs[1].default_value = 0.35
    mul2 = _nodo(nt, "ShaderNodeMath", operation="MULTIPLY")
    nt.links.new(cd.outputs["View Z Depth"], rest.inputs[0])
    nt.links.new(rest.outputs[0], div.inputs[0])
    nt.links.new(pw.outputs[0], mul.inputs[0])
    nt.links.new(mul.outputs[0], mul2.inputs[0])
    nt.links.new(div.outputs[0], mul2.inputs[1])
    nt.links.new(mul2.outputs[0], mix.inputs[0])
    return ob


def _fade_lluvia(dist_sujeto):
    """Fija desde dónde (m desde la cámara) empieza a verse la lluvia: un metro por delante del sujeto no se pinta."""
    m = bpy.data.materials.get("Lluvia")
    if m is None or not m.use_nodes:
        return
    nd = m.node_tree.nodes.get("LluviaFadeDist")
    if nd is not None:
        nd.inputs[1].default_value = max(0.5, dist_sujeto - 1.5)


_camara_plano_v2 = camara_plano
_camara_pov_v2 = camara_pov


def camara_plano(cam_plan, objetivo, a, b, *args, **kw):  # noqa: F811
    cam = _camara_plano_v2(cam_plan, objetivo, a, b, *args, **kw)
    _fade_lluvia(cam.data.dof.focus_distance)
    return cam


def camara_pov(cam_plan, pos, mira, a, b):  # noqa: F811
    cam = _camara_pov_v2(cam_plan, pos, mira, a, b)
    _fade_lluvia(2.5)
    return cam


# ═════════════════════════ W22 v4 ═════════════════════════
# Todo el mundo en el mismo lenguaje que el personaje: color plano autoiluminado con sombreado de forma (figura_mat),
# cielo en bandas, nubes planas, pasto bajo, árboles de bloques gordos con tinta, humo de bolas claras, gorra (no boina)
# y gráficos (flecha, carteles) encuadrados dentro del cuadro con margen.
_pintado_v3 = pintado
_receta_luz_v3 = receta_luz
_camara_plano_v3 = camara_plano
_camara_pov_v3 = camara_pov
MARGEN_GRAFICO = 0.07  # fracción del cuadro que queda libre en cada borde
_graficos = []


def _hex_a_rgb(h):
    return tuple(hexa(h)[:3])


def pintado(color, ruido=True, nombre=None):  # noqa: F811
    """v4: el mundo usa el mismo material plano que las figuras (sin PBR, sin manchas fotográficas)."""
    return figura_mat(color if isinstance(color, str) else "#" + "".join("%02x" % int(v * 255) for v in color[:3]))


def figura_manchas(c1, c2, escala=1.2, nombre="Manchas"):
    """Dos tonos planos en manchas grandes (como pasto pintado), autoiluminado con la misma forma de luz de la figura."""
    key = ("manchas", c1, c2, escala, _ctx["brillo"])
    if key in _ctx["mats"]:
        return _ctx["mats"][key]
    m = bpy.data.materials.new(nombre)
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = _nodo(nt, "ShaderNodeOutputMaterial")
    e = _nodo(nt, "ShaderNodeEmission")
    k = _ctx["brillo"] / 0.72
    tc = _nodo(nt, "ShaderNodeTexCoord")
    no = _nodo(nt, "ShaderNodeTexNoise")
    no.inputs["Scale"].default_value, no.inputs["Detail"].default_value = escala, 1.0
    nt.links.new(tc.outputs["Object"], no.inputs["Vector"])
    cr = _nodo(nt, "ShaderNodeValToRGB")
    cr.color_ramp.interpolation = "CONSTANT"
    cr.color_ramp.elements[0].color = tuple(v * k for v in _hex_a_rgb(c1)) + (1,)
    cr.color_ramp.elements[1].position = 0.5
    cr.color_ramp.elements[1].color = tuple(v * k for v in _hex_a_rgb(c2)) + (1,)
    nt.links.new(no.outputs["Fac"], cr.inputs[0])
    mx = _nodo(nt, "ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY")
    mx.inputs[0].default_value = 1.0
    nt.links.new(cr.outputs[0], mx.inputs[6])
    lf = _luz_forma(nt)
    mr = _nodo(nt, "ShaderNodeMapRange")
    mr.inputs[3].default_value, mr.inputs[4].default_value = 0.8, 1.0
    nt.links.new(lf, mr.inputs[0])
    gris = _nodo(nt, "ShaderNodeCombineXYZ")
    for i in range(3):
        nt.links.new(mr.outputs[0], gris.inputs[i])
    nt.links.new(gris.outputs[0], mx.inputs[7])
    nt.links.new(mx.outputs[2], e.inputs["Color"])
    nt.links.new(e.outputs[0], out.inputs["Surface"])
    _ctx["mats"][key] = m
    return m


def _verde_dia():
    return _banda_actual["v"] in ("dia", "atardecer")


def suelo(tam=(60, 60), color="#6a8f3a", loc=(0, 0, 0), nombre="suelo"):  # noqa: F811
    c1, c2 = ("#5dbb3b", "#69c845") if _verde_dia() else ("#2f6a52", "#357558")
    return caja(nombre, (max(tam[0], 900), max(tam[1], 900), 0.1), (loc[0], loc[1], -0.05 + loc[2]), figura_manchas(c1, c2, 0.35))


def carretera(largo=120, ancho=7, y0=0.0, color="#55535c"):  # noqa: F811
    largo = max(largo, 900)
    noche = _banda_actual["v"] in ("noche", "lampara", "neon")
    caja("asfalto", (ancho, largo, 0.05), (0, y0, 0.01), figura_mat("#4a4a58" if noche else "#6c6c7a"))
    f_ = 0.25 if noche else 0.9
    for sx in (-0.12, 0.12):
        caja("linea_amarilla", (0.1, largo, 0.01), (sx, y0, 0.045), emisivo("#e8b820", f_))
    for lado in (-1, 1):
        caja("borde", (0.16, largo, 0.01), (lado * (ancho / 2 - 0.3), y0, 0.045), emisivo("#e8e8e0", f_))
        caja("arcen", (1.8, largo, 0.03), (lado * (ancho / 2 + 0.9), y0, 0.005), figura_manchas("#78b84a", "#82c454", 0.5) if not noche else figura_mat("#2c5a48"))


def trigal(x, ancho, largo, tono=0):  # noqa: F811
    dia = [("#e8b84a", "#f0c860"), ("#d8a040", "#e8b450"), ("#f0cc62", "#f6d878")]
    noche = [("#5a5648", "#656050"), ("#4e4a40", "#585346"), ("#666050", "#716a58")]   # W72: de noche el trigo no brilla
    c = (dia if _verde_dia() else noche)[tono % 3]
    caja("trigal", (ancho, largo, 0.04), (x, 0, 0.02 + 0.004 * tono), figura_manchas(c[0], c[1], 0.5))


def hierba(zona=((3.0, -20.0), (9.0, 20.0)), m2=90, semilla=17, color="#5fa03c", huecos=()):  # noqa: F811
    """Pasto BAJO de mechones de 3 hojas (0,10-0,24 m), dos verdes planos; nunca tapa a un personaje."""
    rnd = random.Random(semilla)
    (x0, y0), (x1, y1) = zona
    area = abs(x1 - x0) * abs(y1 - y0)
    n = int(min(area * min(m2, 40) * 0.5, 9000))
    bms = [bmesh.new(), bmesh.new()]
    for _ in range(n):
        x, y = rnd.uniform(x0, x1), rnd.uniform(y0, y1)
        if any((x - hx) ** 2 + (y - hy) ** 2 < max(hr, 0.9) ** 2 for hx, hy, hr in huecos):
            continue
        bm = bms[rnd.random() < 0.4]
        for j in range(4):
            a = rnd.uniform(0, math.tau)
            h, w = rnd.uniform(0.08, 0.20), 0.06
            dx, dy = math.cos(a) * w, math.sin(a) * w
            v0 = bm.verts.new((x - dx, y - dy, 0.0))
            v1 = bm.verts.new((x + dx, y + dy, 0.0))
            v2 = bm.verts.new((x + math.cos(a + 1.5) * 0.04, y + math.sin(a + 1.5) * 0.04, h))
            bm.faces.new((v0, v1, v2))
    c1, c2 = ("#4aa52f", "#74d04c") if _verde_dia() else ("#27564a", "#2f6a58")
    a1 = _objeto("hierba", bms[0], figura_mat(c1), suave=False)
    _objeto("hierba_clara", bms[1], figura_mat(c2), suave=False)
    return a1


def arbol(loc=(4, 0, 0), alto=5.0, semilla=12, hoja="#3f8a3a", tronco="#6d4a32"):  # noqa: F811
    """Árbol de dibujo: tronco grueso abocinado con raíces, 3 ramas gordas y copa de 9 bloques redondos en 3 verdes planos."""
    rnd = random.Random(semilla)
    k = alto / 5
    dia = _verde_dia()
    mt = figura_mat("#8a5a3a" if dia else "#4a3a30")
    cilindro("tronco", (loc[0], loc[1], alto * 0.28), 0.42 * k, alto * 0.56, mt, radio2=0.24 * k)
    cilindro("raiz", (loc[0], loc[1], 0.14), 0.62 * k, 0.3, mt, radio2=0.42 * k)
    verdes = ("#3f9a3a", "#58b848", "#2f7e34") if dia else ("#1f4a3a", "#2a5e48", "#183a30")
    mats = [figura_mat(v) for v in verdes]
    for i in range(3):  # ramas gordas hacia la copa
        a = i * 2.1 + rnd.uniform(-0.3, 0.3)
        ex, ey, ez = loc[0] + math.cos(a) * 1.5 * k, loc[1] + math.sin(a) * 1.5 * k, alto * 0.78
        varilla("rama", (loc[0], loc[1], alto * 0.5), (ex, ey, ez), 0.13 * k, mt)
    bl = [(0, 0, 0.88, 1.7), (-1.5, 0.3, 0.8, 1.25), (1.5, -0.2, 0.82, 1.3), (0.3, 1.4, 0.8, 1.15), (-0.3, -1.4, 0.82, 1.15),
          (-0.8, 0.2, 1.1, 1.1), (0.9, 0.3, 1.12, 1.05), (0.1, -0.6, 1.2, 0.95), (-1.9, -0.6, 0.7, 0.85)]
    for i, (dx, dy, dz, r) in enumerate(bl):
        ob = esfera("copa", (loc[0] + dx * k, loc[1] + dy * k, alto * dz), (r * k, r * k, r * k * 0.82), mats[(0, 1, 2)[i % 3] if i < 5 else (1, 0, 1)[i % 3]], seg=16)
    return loc


def tocon(loc=(4, 0, 0)):  # noqa: F811
    cilindro("tocon", (loc[0], loc[1], 0.35), 0.38, 0.7, figura_mat("#8a5a3a"), radio2=0.44)
    esfera("tocon_tapa", (loc[0], loc[1], 0.7), (0.37, 0.37, 0.04), figura_mat("#d8b078"))


def cielo_nubes(n=12, semilla=3, altura=70, color="#ffffff"):  # noqa: F811
    """Nubes planas de dibujo: 4 bolas blancas sobre una base achatada, a 220 m en todas las direcciones."""
    if _banda_actual["v"] not in ("dia", "atardecer"):
        return None
    rnd = random.Random(semilla)
    top = emisivo("#ffffff" if _banda_actual["v"] == "dia" else "#ffe0c8", 1.0)
    bot = emisivo("#d6e6f6" if _banda_actual["v"] == "dia" else "#e8b8a8", 1.0)
    for i in range(n):
        a = i / n * math.tau + rnd.uniform(-0.2, 0.2)
        d = rnd.uniform(200, 260)
        cx, cy, cz = math.cos(a) * d, math.sin(a) * d, rnd.uniform(45, 95)
        s = rnd.uniform(0.8, 1.3)
        esfera("nube_base", (cx, cy, cz - 6 * s), (30 * s, 12 * s, 6 * s), bot)
        for j in range(4):
            esfera("nube", (cx + (j - 1.5) * 14 * s, cy + rnd.uniform(-3, 3), cz + rnd.uniform(0, 7) * s), (13 * s, 9 * s, 10 * s), top)


def _cielo_toon(banda):
    """Mundo en bandas planas: horizonte pálido → azul medio → azul franco arriba (dibujo de libro infantil)."""
    pal = {"dia": ("#cfeaf8", "#8cc8ee", "#4a9ae0"), "atardecer": ("#ffd29a", "#f29a7a", "#7a62b0")}.get(
        banda, ("#1c2848", "#121c38", "#0a1226"))
    mundo = bpy.data.worlds.new("Mundo_toon")
    bpy.context.scene.world = mundo
    mundo.use_nodes = True
    red = mundo.node_tree
    red.nodes.clear()

    def nodo(tipo):
        return red.nodes.new(tipo)

    salida, fondo, geom, ejes, giro, rampa = (nodo(t) for t in (
        "ShaderNodeOutputWorld", "ShaderNodeBackground", "ShaderNodeNewGeometry",
        "ShaderNodeSeparateXYZ", "ShaderNodeMath", "ShaderNodeValToRGB"))
    # altura = -Z de la dirección de vista; la rampa constante la parte en tres franjas
    giro.operation = "MULTIPLY"
    giro.inputs[1].default_value = -1.0
    rampa.color_ramp.interpolation = "CONSTANT"
    cortes = (0.0, 0.14, 0.42)
    rampa.color_ramp.elements[0].color = hexa(pal[0])
    for corte, col in zip(cortes[1:], pal[1:]):
        rampa.color_ramp.elements.new(corte).color = hexa(col)
    for origen, destino in ((geom.outputs["Incoming"], ejes.inputs[0]), (ejes.outputs["Z"], giro.inputs[0]),
                            (giro.outputs[0], rampa.inputs[0]), (rampa.outputs[0], fondo.inputs["Color"]),
                            (fondo.outputs[0], salida.inputs["Surface"])):
        red.links.new(origen, destino)
    fondo.inputs["Strength"].default_value = 1.0 if banda in ("dia", "atardecer") else 0.55


_cc0.cielo = lambda *a, **k: None  # v4: el cielo es de dibujo, no un HDRI


def receta_luz(id_, sol_extra=0.0, expo_extra=0.0):  # noqa: F811
    r = _receta_luz_v3(id_, sol_extra, expo_extra)
    _cielo_toon(r["banda"])
    cielo_nubes()
    return r


_TINTA_NO = _TINTA_NO + ("copa_",)


# ── humo de dibujo: bolas claras que crecen y suben, tinta de la tinta global ──
_efecto_v3 = efecto if "efecto" in globals() else None


def efecto(tipo, loc=(0, 0, 1), cantidad=24, semilla=7):  # noqa: F811
    if tipo != "humo":
        return _legacy.efecto(tipo, loc, cantidad, semilla)
    rnd = random.Random(semilla)
    clara, sombra = figura_mat("#f1f1f6"), figura_mat("#c9cbd8")
    raiz = vacio("humo", loc)
    for i in range(7):
        r = 0.34 + 0.12 * (i % 3)
        ob = esfera("humo", (rnd.uniform(-0.25, 0.25), rnd.uniform(-0.1, 0.1), 0.0), (r, r, r * 0.9), clara if i % 2 == 0 else sombra, seg=14)
        ob.parent = raiz
        clave(ob, "scale", (0.35, 0.35, 0.35), 0)
        clave(ob, "scale", (1.0, 1.0, 1.0), 1)
        s, e = (rnd.uniform(-0.2, 0.2), 0, i * 0.18), (rnd.uniform(-0.5, 0.5), 0.1, 0.9 + i * 0.32)
        clave(ob, "location", s, 0, "LINEAR")
        clave(ob, "location", e, 1, "LINEAR")
    return raiz


_TINTA_NO = tuple(s for s in _TINTA_NO if s != "humo")


# ── gorra en vez de boina ──
_sombrero_v3 = Figura.sombrero


def _sombrero_v4(self, tipo, color):
    if tipo in ("boina", "gorra"):
        _sombrero_v3(self, "gorra", "#d63a3a")
        # W72: un escudo que sobresale entero del frente (antes un panel blanco cruzaba la gorra y se veía rota)
        esfera("gorra_escudo", ESCUDO_GORRA[0], ESCUDO_GORRA[1], figura_mat("#f4f1ea"), self.cabeza)
        return None
    return _sombrero_v3(self, tipo, color)


Figura.sombrero = _sombrero_v4
ESCUDO_GORRA = ((0, -0.222, 0.245), (0.045, 0.014, 0.038))   # (centro, radios) sobre la cabeza


def asiento(loc, escala=1.0):
    """Cajón de madera bajo un personaje sentado: la pose «senta» deja la cadera a 0,30 m, nunca en el aire."""
    x, y, z = loc
    e = escala
    caja("asiento_cajon", (0.50 * e, 0.40 * e, 0.22 * e), (x, y + 0.07 * e, z + 0.11 * e), figura_mat("#b9824a"))
    caja("asiento_tapa", (0.56 * e, 0.46 * e, 0.04 * e), (x, y + 0.07 * e, z + 0.24 * e), figura_mat("#8a5a3a"))


# ── gráficos dentro del cuadro con margen ──
def _bbox_ndc(objs, cam, frames):
    sc = bpy.context.scene
    from bpy_extras.object_utils import world_to_camera_view
    xs, ys, minz = [], [], 1e9
    for fr in frames:
        sc.frame_set(int(fr))
        for o in objs:
            if o.type != "MESH":
                continue
            for c in o.bound_box:
                p = world_to_camera_view(sc, cam, o.matrix_world @ Vector(c))
                xs.append(p.x)
                ys.append(p.y)
                minz = min(minz, p.z)
    return (min(xs), max(xs), min(ys), max(ys), minz)


def encuadrar_grafico(raiz, a, b, pivote=None, solo_horizontal=False):
    """Escala y desplaza `raiz` hasta que todo su caja envolvente cabe en [margen, 1-margen] en TODOS los cuadros
    del plano (se prueban 5). Devuelve el factor de escala aplicado."""
    sc = bpy.context.scene
    cam = sc.camera
    objs = [raiz] + list(raiz.children_recursive)
    frames = [a + (b - a) * u / 4 for u in range(5)]
    m = MARGEN_GRAFICO
    esc_tot = 1.0
    f0 = sc.frame_current
    for _ in range(8):
        bpy.context.view_layer.update()
        x0, x1, y0, y1, mz = _bbox_ndc(objs, cam, frames)
        if mz <= 0:
            break
        w, h = x1 - x0, y1 - y0
        s = min(1.0, (1 - 2 * m) / max(w, 1e-3), (1 - 2 * m) / max(h, 1e-3))
        if s < 0.995:
            p0 = Vector(pivote) if pivote is not None else raiz.matrix_world.translation.copy()
            raiz.location = p0 + (Vector(raiz.location) - p0) * s
            raiz.scale = tuple(v * s for v in raiz.scale)
            esc_tot *= s
            continue
        dx = (m - x0) if x0 < m else ((1 - m - x1) if x1 > 1 - m else 0.0)
        dy = (m - y0) if y0 < m else ((1 - m - y1) if y1 > 1 - m else 0.0)
        if abs(dx) < 1e-4 and abs(dy) < 1e-4:
            break
        sc.frame_set(int(frames[2]))
        d = (cam.matrix_world.translation - raiz.matrix_world.translation).length
        ancho = 2 * d * math.tan(cam.data.angle_x / 2)
        alto = ancho * sc.render.resolution_y / sc.render.resolution_x
        R = cam.matrix_world.to_3x3()
        mov = R @ Vector((dx * ancho, 0 if solo_horizontal else dy * alto, 0))
        if solo_horizontal:
            mov.z = 0
        raiz.location = Vector(raiz.location) + mov
    sc.frame_set(f0)
    return esc_tot


def _registrar_grafico(f_orig, pivote_suelo=False):
    def f_(*args, **kw):
        antes = set(bpy.data.objects)
        raiz = f_orig(*args, **kw)
        nuevos = set(bpy.data.objects) - antes
        if raiz is not None and getattr(raiz, "name", None) is not None:
            for o in nuevos:
                if o.parent is None and o is not raiz:
                    o.parent = raiz
                    o.matrix_parent_inverse = raiz.matrix_world.inverted()
            _graficos.append((raiz, pivote_suelo))
        return raiz
    return f_


flecha_bombillas = _registrar_grafico(_legacy.flecha_bombillas)
cartel = _registrar_grafico(_legacy.cartel, True)
velocidad = _registrar_grafico(_legacy.velocidad, True)
contador = _registrar_grafico(_legacy.contador, True)


def _encuadrar_todos(a, b):
    for raiz, suelo_ in list(_graficos):
        try:
            piv = (raiz.matrix_world.translation.x, raiz.matrix_world.translation.y, 0.0) if suelo_ else None
            s = encuadrar_grafico(raiz, a, b, pivote=piv, solo_horizontal=suelo_)
            print(f"GRAFICO_ENCUADRADO {raiz.name} escala {s:.2f}")
        except Exception as ex:  # pragma: no cover
            print("GRAFICO_AVISO", raiz.name, ex)
    _graficos.clear()


def camara_plano(cam_plan, objetivo, a, b, *args, **kw):  # noqa: F811
    cam = _camara_plano_v3(cam_plan, objetivo, a, b, *args, **kw)
    _encuadrar_todos(a, b)
    return cam


def camara_pov(cam_plan, pos, mira, a, b):  # noqa: F811
    global MARGEN_GRAFICO
    cam = _camara_pov_v3(cam_plan, pos, mira, a, b)
    antes, MARGEN_GRAFICO = MARGEN_GRAFICO, 0.30   # POV: el marco del parabrisas tapa los bordes
    try:
        _encuadrar_todos(a, b)
    finally:
        MARGEN_GRAFICO = antes
    return cam


def anillo_nube(loc, radio=1.5):  # noqa: F811
    """v4: sin collar de bolas blancas (se leía como una cuerda de perlas sobre el árbol)."""
    return None
