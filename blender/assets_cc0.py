"""Assets CC0 reales para el formato cartoon (W22 v1): árboles y pasto de Poly Haven, asfalto/pasto PBR, cielos HDRI
y autos de Kenney. Se descargan con `setup/descargar_escena_cartoon.py` (no van en el zip).
Ruta: variable W22_CC0 o recursos/cartoon-cc0. Si falta un asset se levanta RuntimeError: NO hay vuelta silenciosa
a formas procedurales."""
import glob
import math
import os
import random
from pathlib import Path

import bpy
from mathutils import Vector, Matrix

ROOT = Path(__file__).resolve().parents[1]
_cache = {}


def _vaciar_y_crear(arbol, *tipos):
    """Deja el árbol de nodos sin nada y devuelve un nodo nuevo por cada tipo pedido."""
    arbol.nodes.clear()
    return [arbol.nodes.new(t) for t in tipos]


def ruta():
    p = Path(os.environ.get("W22_CC0") or ROOT / "recursos" / "cartoon-cc0")
    if not p.exists():
        raise RuntimeError(f"Faltan los assets CC0 ({p}). Corre python3 setup/descargar_escena_cartoon.py")
    return p


def _colgar(ob, coleccion=None):
    (coleccion or bpy.context.collection).objects.link(ob)


def reset():
    _cache.clear()


def traer_objetos(blend, aceptar, clave=""):
    """Copia (no enlaza) del .blend los objetos cuyo nombre cumple `aceptar`. Devuelve la lista, ya en la escena."""
    key = ("blend", str(blend), clave)
    if key not in _cache:
        with bpy.data.libraries.load(str(blend), link=False) as (src, dst):
            dst.objects = [n for n in src.objects if aceptar(n)]
        _cache[key] = [o for o in dst.objects if o is not None]
    return _cache[key]


def _lod0(n):
    return "LOD1" not in n and "LOD2" not in n and "LOD3" not in n and "geometry" not in n


def _bbox(obs):
    pts = [o.matrix_world @ Vector(c) for o in obs for c in o.bound_box]
    return (Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts))),
            Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts))))


def arbol(nombre, loc=(0, 0, 0), alto=6.0, giro=0.0, lod=1):
    """Árbol real de Poly Haven (LOD0) escalado a `alto` m, con base en loc. Hojas en tarjetas con textura real."""
    d = ruta() / "polyhaven" / nombre
    blend = next(iter(sorted(glob.glob(str(d / "*_1k.blend")) + glob.glob(str(d / "*_2k.blend")))), None)
    if not blend:
        raise RuntimeError("Falta el árbol " + nombre)
    def _malla_completa(n):  # solo el árbol ya realizado (copa con hojas reales), no las piezas fuente
        return n.endswith(f"_LOD{lod}") and not any(x in n for x in ("leaves_", "branches_", "twig", "geometry"))
    base = traer_objetos(blend, _malla_completa, f"lod{lod}") or traer_objetos(blend, lambda n: n == nombre, "exacto")
    if not base:
        raise RuntimeError("El árbol " + nombre + " no trae malla completa")
    raiz = bpy.data.objects.new("arbol_" + nombre, None)
    _colgar(raiz)
    nuevos = []
    for o in base:
        c = o.copy()
        _colgar(c)
        c.parent = None
        nuevos.append(c)
    bpy.context.view_layer.update()
    mn, mx = _bbox(nuevos)
    h = max(mx.z - mn.z, 1e-3)
    k = alto / h
    cx, cy = (mn.x + mx.x) / 2, (mn.y + mx.y) / 2
    for c in nuevos:
        c.parent = raiz
        c.matrix_parent_inverse = Matrix.Identity(4)
        c.location = (c.location.x - cx, c.location.y - cy, c.location.z - mn.z)
    raiz.scale = (k, k, k)
    raiz.rotation_euler = (0, 0, giro)
    raiz.location = (loc[0], loc[1], loc[2] if len(loc) > 2 else 0.0)
    return raiz


def pasto_matas(zona, por_m2=2.5, semilla=17, huecos=(), escala=(2.2, 3.8), nombre="grass_medium_02"):
    """Matas de pasto real (instancias enlazadas) repartidas en zona ((x0,y0),(x1,y1))."""
    d = ruta() / "polyhaven" / nombre
    blend = next(iter(glob.glob(str(d / "*_1k.blend")) + glob.glob(str(d / "*_2k.blend"))), None)
    if not blend:
        raise RuntimeError("Falta el pasto " + nombre)
    objs = traer_objetos(blend, lambda n: n[-2:] in ("_a", "_b", "_c", "_d", "_e") and "geo" not in n, "matas")
    if not objs:
        raise RuntimeError("El pasto no trae matas utilizables")
    for o in objs:
        for m in {m for m in o.data.materials if m}:
            if not m.get("verde"):
                verdear(m)
                m["verde"] = 1
    rnd = random.Random(semilla)
    (x0, y0), (x1, y1) = zona
    n = int(abs(x1 - x0) * abs(y1 - y0) * por_m2)
    col = bpy.data.collections.new("pasto")
    bpy.context.scene.collection.children.link(col)
    for _ in range(n):
        x, y = rnd.uniform(x0, x1), rnd.uniform(y0, y1)
        if any((x - hx) ** 2 + (y - hy) ** 2 < hr * hr for hx, hy, hr in huecos):
            continue
        o = rnd.choice(objs)
        c = bpy.data.objects.new("mata", o.data)  # instancia: comparte malla
        c.location = (x, y, 0)
        s = rnd.uniform(*escala)
        c.scale = (s, s, s * rnd.uniform(0.9, 1.4))
        c.rotation_euler = (0, 0, rnd.uniform(0, math.tau))
        col.objects.link(c)
    return col


def material_pbr(asset, escala_m=4.0, tinte=None, modo="MULTIPLY", fac=1.0):
    key = ("pbr", asset, escala_m, tinte, modo, fac)
    if key in _cache:
        return _cache[key]
    d = ruta() / "texturas" / asset
    m = bpy.data.materials.new("PBR_" + asset)
    m.use_nodes = True
    nt = m.node_tree
    out, pb, tc, mp = _vaciar_y_crear(nt, "ShaderNodeOutputMaterial", "ShaderNodeBsdfPrincipled",
                                      "ShaderNodeTexCoord", "ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1 / escala_m,) * 3
    nt.links.new(tc.outputs["Object"], mp.inputs[0])

    def tex(sufijo, no_color=False):
        fs = sorted(glob.glob(str(d / f"*_{sufijo}.*")))
        if not fs:
            return None
        t = nt.nodes.new("ShaderNodeTexImage")
        t.image = bpy.data.images.load(fs[0])
        if no_color:
            t.image.colorspace_settings.name = "Non-Color"
        t.projection = "BOX"
        t.projection_blend = 0.2
        nt.links.new(mp.outputs[0], t.inputs[0])
        return t
    di, ro, no = tex("diff"), tex("rough", True), tex("nor", True)
    if di:
        if tinte and modo != "VERDE":
            mx = nt.nodes.new("ShaderNodeMix")
            mx.data_type, mx.blend_type = "RGBA", modo
            mx.inputs[0].default_value = fac
            nt.links.new(di.outputs[0], mx.inputs[6])
            mx.inputs[7].default_value = tinte
            nt.links.new(mx.outputs[2], pb.inputs["Base Color"])
        else:
            nt.links.new(di.outputs[0], pb.inputs["Base Color"])
    if ro:
        nt.links.new(ro.outputs[0], pb.inputs["Roughness"])
    if no:
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nt.links.new(no.outputs[0], nm.inputs["Color"])
        nt.links.new(nm.outputs[0], pb.inputs["Normal"])
    pb.inputs["Specular IOR Level"].default_value = 0.25
    nt.links.new(pb.outputs[0], out.inputs["Surface"])
    if modo == "VERDE":
        verdear(m, tuple(tinte) if tinte else (0.45, 0.95, 0.18, 1.0))
    _cache[key] = m
    return m


def cielo(banda, giro=0.0, fuerza=1.0, tinte=None):
    """Mundo con HDRI de Poly Haven según la banda de la receta: dia / atardecer / noche (lampara y neon = noche)."""
    import json
    mapa = json.loads((ruta() / "hdri.json").read_text(encoding="utf-8"))
    clave = {"dia": "dia", "atardecer": "atardecer"}.get(banda, "noche")
    f = sorted(glob.glob(str(ruta() / "hdri" / (mapa[clave] + "_*.hdr"))))
    if not f:
        raise RuntimeError("Falta el HDRI " + mapa[clave])
    w = bpy.data.worlds.new("Mundo_hdri")
    bpy.context.scene.world = w
    w.use_nodes = True
    nt = w.node_tree
    out, bg, env = _vaciar_y_crear(nt, "ShaderNodeOutputWorld", "ShaderNodeBackground", "ShaderNodeTexEnvironment")
    env.image = bpy.data.images.load(f[0])
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Rotation"].default_value = (0, 0, giro)
    nt.links.new(tc.outputs["Generated"], mp.inputs[0])
    nt.links.new(mp.outputs[0], env.inputs[0])
    if tinte:
        mx = nt.nodes.new("ShaderNodeMix")
        mx.data_type, mx.blend_type = "RGBA", "MULTIPLY"
        mx.inputs[0].default_value = 1.0
        mx.inputs[7].default_value = tinte
        nt.links.new(env.outputs[0], mx.inputs[6])
        nt.links.new(mx.outputs[2], bg.inputs["Color"])
    else:
        nt.links.new(env.outputs[0], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = fuerza
    nt.links.new(bg.outputs[0], out.inputs["Surface"])
    return w


GLB = {"suv": "suv", "patrulla": "police", "sedan": "sedan", "taxi": "taxi", "pickup": "truck", "coupe": "sedan-sports",
       "todoterreno": "suv", "grua": "tractor", "van": "van", "camion": "truck-flat"}


def auto(tipo, escala=1.45):
    """Auto real de Kenney Car Kit (CC0). Devuelve (raiz, carroceria, [ruedas]). Frente = -Y (se gira 180° si hace falta)."""
    nombre = GLB.get(tipo, tipo)
    f = ruta() / "kenney-car-kit" / "Models" / "GLB format" / f"{nombre}.glb"
    if not f.exists():
        raise RuntimeError("Falta el auto " + nombre)
    contenedor = bpy.data.objects.new("veh_" + tipo, None)
    contenedor.scale = (escala,) * 3
    _colgar(contenedor)
    bpy.ops.object.select_all(action="DESELECT")
    bpy.ops.import_scene.gltf(filepath=str(f))
    importados = list(bpy.context.selected_objects)
    list(map(lambda o: setattr(o, "parent", contenedor), (o for o in importados if o.parent is None)))
    return contenedor, importados


def verdear(mat, tinte=(0.45, 0.95, 0.18, 1.0), ganancia=1.5):
    """Convierte el color de una textura seca (los escaneos de Poly Haven salen pajizos) en verde vivo conservando su
    luminancia: BN de la textura x verde. Funciona sobre el nodo que alimenta Base Color."""
    if not mat or not mat.use_nodes:
        return
    nt = mat.node_tree
    pb = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if pb is None:
        return
    enlace = pb.inputs["Base Color"].links
    if not enlace:
        return
    origen = enlace[0].from_socket
    bw = nt.nodes.new("ShaderNodeRGBToBW")
    nt.links.new(origen, bw.inputs[0])
    mx = nt.nodes.new("ShaderNodeMix")
    mx.data_type, mx.blend_type = "RGBA", "MULTIPLY"
    mx.inputs[0].default_value = 1.0
    gs = nt.nodes.new("ShaderNodeCombineXYZ")
    for i in range(3):
        nt.links.new(bw.outputs[0], gs.inputs[i])
    mx.inputs[7].default_value = tuple(v * ganancia for v in tinte[:3]) + (1.0,)
    nt.links.new(gs.outputs[0], mx.inputs[6])
    nt.links.new(mx.outputs[2], pb.inputs["Base Color"])
