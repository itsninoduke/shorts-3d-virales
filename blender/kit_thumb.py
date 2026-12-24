"""Miniaturas de arcilla: escena propia, cast low-poly propio y props CC0 opcionales.

blender -b --factory-startup --disable-autoexec --python-exit-code 1 \
  -P blender/kit_thumb.py -- --plan thumb_plan.json --out render_thumb [--preview]

El manifiesto de salida lo compone pipeline/thumbnail.py (etiquetas y gate).
No requiere Pillow dentro de Blender. Compatible con el kit de planos existente.
"""
import argparse
import os
import json
import math
from pathlib import Path
import random
import sys

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"blender"))
sys.path.insert(0, str(ROOT))
import kit_lowpoly as kit
from pipeline.thumb_plan import validate_plan
from pipeline.registro import get_format

FPS_MINIATURA = get_format("miniatura")["fps"]   # del JSON del formato; la miniatura es un cuadro fijo


def _nodo(nodes, tipo, props=None, entradas=None):
    """Crea un nodo de shader con propiedades y valores de entrada ya puestos."""
    nd = nodes.new(tipo)
    for k, val in (props or {}).items():
        setattr(nd, k, val)
    for k, val in (entradas or {}).items():
        nd.inputs[k].default_value = val
    return nd


def ajustes(size=(2560, 1440), preview=False):
    scene = bpy.context.scene
    if preview:
        try:
            scene.render.engine = "BLENDER_EEVEE"
        except (TypeError, ValueError):
            scene.render.engine = "BLENDER_EEVEE_NEXT"
        if hasattr(scene, "eevee") and hasattr(scene.eevee, "taa_render_samples"):
            scene.eevee.taa_render_samples = 64
    else:
        scene.render.engine = "CYCLES"
        scene.cycles.samples = 128
        scene.cycles.use_denoising = True
        scene.cycles.seed = 71
    scene.render.resolution_x, scene.render.resolution_y = size
    scene.render.resolution_percentage = 100
    scene.render.pixel_aspect_x = scene.render.pixel_aspect_y = 1
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.film_transparent = False
    scene.render.use_border = False
    scene.render.use_compositing = False
    scene.render.use_sequencer = False
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = 0
    scene.view_settings.gamma = 1


def luz(nombre, location, energy, size):
    data = bpy.data.lights.new(nombre, "AREA")
    data.energy, data.shape, data.size = energy, "DISK", size
    obj = bpy.data.objects.new(nombre, data)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = location
    obj.rotation_euler = (Vector((0, 0, .8))-obj.location).to_track_quat("-Z", "Y").to_euler()
    return obj


def _borde_claro(hex_color, minimo=.22):
    """Igual que thumb_plan.lift_edge (aquí no se importa pipeline/): esquinas con luma >= 0,15 tras el render."""
    r, g, b = (int(hex_color[i:i+2], 16) for i in (1, 3, 5))
    luma = (.2126*r + .7152*g + .0722*b)/255
    if luma >= minimo:
        return hex_color
    k = (minimo - luma)/(1 - luma)
    return "#%02X%02X%02X" % tuple(round(v + (255 - v)*k) for v in (r, g, b))


def _material_suelo(background):
    mat = bpy.data.materials.new("Suelo_fundido")
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    nodes.clear()
    kind = background["type"]
    coord = nodes.new("ShaderNodeTexCoord")
    if kind == "radial":
        distance = nodes.new("ShaderNodeVectorMath")
        distance.operation = "DISTANCE"
        distance.inputs[1].default_value = tuple(background.get("centro", (.5, .48)))+(0,)
        # Window.z es profundidad: anularla para que el radio sea estrictamente 2D.
        flatten = nodes.new("ShaderNodeVectorMath")
        flatten.operation = "MULTIPLY"
        flatten.inputs[1].default_value = (1, 1, 0)
        links.new(coord.outputs["Window"], flatten.inputs[0])
        links.new(flatten.outputs["Vector"], distance.inputs[0])
        ramp = nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].position = .06
        ramp.color_ramp.elements[0].color = kit.hexa(background["center"])
        ramp.color_ramp.elements[1].position = background.get("radio", .63)
        ramp.color_ramp.elements[1].color = kit.hexa(_borde_claro(background["edge"]) if background.get("lift", True) else background["edge"])
        ramp.color_ramp.interpolation = "EASE"
        links.new(distance.outputs["Value"], ramp.inputs["Fac"])
        color = ramp.outputs["Color"]
    elif kind == "vertical":
        sep = _nodo(nodes, "ShaderNodeSeparateXYZ")
        links.new(coord.outputs["Window"], sep.inputs[0])
        inv = _nodo(nodes, "ShaderNodeMath", {"operation": "SUBTRACT"}, {0: 1.0})
        links.new(sep.outputs["Y"], inv.inputs[1])  # 0 arriba, 1 abajo
        ramp = _nodo(nodes, "ShaderNodeValToRGB")
        stops = background["stops"]
        ramp.color_ramp.elements[0].position = 0.0
        ramp.color_ramp.elements[0].color = kit.hexa(stops[0])
        ramp.color_ramp.elements[1].position = 1.0
        ramp.color_ramp.elements[1].color = kit.hexa(stops[-1])
        if len(stops) == 3:
            e = ramp.color_ramp.elements.new(.5)
            e.color = kit.hexa(stops[1])
        links.new(inv.outputs[0], ramp.inputs["Fac"])
        color = ramp.outputs["Color"]
        if background.get("grano"):
            noise = nodes.new("ShaderNodeTexNoise")
            noise.inputs["Scale"].default_value = background["grano"]
            noise.inputs["Detail"].default_value = 8
            links.new(coord.outputs["Object"], noise.inputs["Vector"])
            mixg = nodes.new("ShaderNodeMix")
            mixg.data_type = "RGBA"
            mixg.blend_type = "MULTIPLY"
            mixg.inputs[0].default_value = .35
            links.new(color, mixg.inputs[6])
            links.new(noise.outputs["Color"], mixg.inputs[7])
            color = mixg.outputs[2]
    elif kind == "concreto":
        # habitacion oscura: concreto con manchas y charco de luz verdeazulado al centro
        noise = _nodo(nodes, "ShaderNodeTexNoise", None, {"Scale": 1.1, "Detail": 6, "Roughness": .55})
        links.new(coord.outputs["Object"], noise.inputs["Vector"])
        ramp = _nodo(nodes, "ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].color = kit.hexa(background["oscuro"])
        ramp.color_ramp.elements[1].color = kit.hexa(background["claro"])
        ramp.color_ramp.elements[0].position = .30
        ramp.color_ramp.elements[1].position = .62
        links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
        color = ramp.outputs["Color"]
        if background.get("mota"):
            # moteado fino (alfombra/cemento verdoso) + charco de luz al centro del cuadro
            fino = _nodo(nodes, "ShaderNodeTexNoise", None, {"Scale": background["mota"], "Detail": 10, "Roughness": .7})
            links.new(coord.outputs["Object"], fino.inputs["Vector"])
            mf = _nodo(nodes, "ShaderNodeMapRange", None, {"From Min": .3, "From Max": .75, "To Min": .72, "To Max": 1.25})
            links.new(fino.outputs["Fac"], mf.inputs["Value"])
            mul = _nodo(nodes, "ShaderNodeMix", {"data_type": "RGBA", "blend_type": "MULTIPLY"}, {0: 1.0})
            links.new(color, mul.inputs[6])
            gris = _nodo(nodes, "ShaderNodeCombineXYZ")
            for k in range(3):
                links.new(mf.outputs[0], gris.inputs[k])
            links.new(gris.outputs[0], mul.inputs[7])
            color = mul.outputs[2]
            flat = _nodo(nodes, "ShaderNodeVectorMath", {"operation": "MULTIPLY"}, {1: (1, 1, 0)})
            links.new(coord.outputs["Window"], flat.inputs[0])
            dist = _nodo(nodes, "ShaderNodeVectorMath", {"operation": "DISTANCE"}, {1: tuple(background.get("charco_centro", (.5, .42)))+(0,)})
            links.new(flat.outputs[0], dist.inputs[0])
            pool = _nodo(nodes, "ShaderNodeMapRange", None, {"From Min": 0.0, "From Max": background.get("charco_radio", .62), "To Min": background.get("charco_max", 1.9), "To Max": background.get("charco_min", .22)})
            links.new(dist.outputs["Value"], pool.inputs["Value"])
            tint = _nodo(nodes, "ShaderNodeMix", {"data_type": "RGBA", "blend_type": "MULTIPLY"}, {0: 1.0})
            links.new(color, tint.inputs[6])
            g2 = _nodo(nodes, "ShaderNodeCombineXYZ")
            for k in range(3):
                links.new(pool.outputs[0], g2.inputs[k])
            links.new(g2.outputs[0], tint.inputs[7])
            color = tint.outputs[2]
            bump = _nodo(nodes, "ShaderNodeBump", None, {"Strength": .35, "Distance": .02})
            links.new(fino.outputs["Fac"], bump.inputs["Height"])
            background["_bump"] = bump
    else:
        rgb = nodes.new("ShaderNodeRGB")
        rgb.outputs[0].default_value = kit.hexa(background["color"])
        color = rgb.outputs[0]
    diffuse = nodes.new("ShaderNodeBsdfDiffuse")
    emission = nodes.new("ShaderNodeEmission")
    if "_bump" in background:
        links.new(background.pop("_bump").outputs["Normal"], diffuse.inputs["Normal"])
    links.new(color, diffuse.inputs["Color"])
    links.new(color, emission.inputs["Color"])
    mix = nodes.new("ShaderNodeMixShader")
    mix.inputs[0].default_value = background.get("emision", .72 if kind in ("radial", "vertical", "flat") else 0.0)
    links.new(diffuse.outputs[0], mix.inputs[1])
    links.new(emission.outputs[0], mix.inputs[2])
    output = nodes.new("ShaderNodeOutputMaterial")
    links.new(mix.outputs[0], output.inputs["Surface"])
    return mat


def suelo(background):
    """Plano infinito visto en picado: sin horizonte y con degradado en coordenadas de cámara.

    background.type: radial, flat, vertical (stops, grano) o concreto (habitacion en esquina)."""
    plane = kit.piso("#808080", tam=200, z=-.025)
    mat = _material_suelo(background)
    plane.data.materials.clear()
    plane.data.materials.append(mat)
    if background["type"] == "concreto":
        pared = background.get("pared", "#0C1414")
        import kit_thumb_mat as MT
        mpared = MT.arcilla("Pared", pared, rug=.95)
        esq = background.get("esquina", [.62, .0])  # x en el cuadro (0-1) e y mundo de las paredes
        xw, yw = background.get("x_pared", 4.0), background.get("y_pared", 4.0)
        # cada pared parte de la esquina (xw, yw) y se extiende hacia la camara (-x / -y)
        w1 = kit.caja("ParedFondo", (60, .2, 12), (xw-30, yw, 6), "#0C1414")
        w2 = kit.caja("ParedLado", (.2, 60, 12), (xw, yw-30, 6), "#0C1414")
        for w in (w1, w2):
            w.data.materials.clear()
            w.data.materials.append(mpared)
    return plane


def arcilla(item):
    figure = kit.personaje("Hero", pelo=None, piel=item["color"])
    figure.raiz.name = item["id"]
    for name, obj in list(figure.partes.items()):
        if name.startswith("Eye") or name == "Mouth":
            bpy.data.objects.remove(obj, do_unlink=True)
            del figure.partes[name]
            continue
        kit.pintar(obj, item["color"], rugosidad=.8)
        if obj.type == "MESH":
            bevel = obj.modifiers.new("Bordes_de_arcilla", "BEVEL")
            bevel.width, bevel.segments = .025, 3
            for polygon in obj.data.polygons:
                polygon.use_smooth = True
    pose = item["pose"]
    if pose == "cruzados":
        figure.rotar("hombro_L", (-32, -30, -15))
        figure.rotar("hombro_R", (-32, 30, 15))
        figure.rotar("codo_L", (-90, 0, -70))
        figure.rotar("codo_R", (-90, 0, 70))
    elif pose == "senalando":
        figure.rotar("hombro_R", (-85, -20, -25))
        figure.rotar("codo_R", (-12, 0, 0))
        figure.rotar("cabeza", (0, 0, -20))
    else:
        figure.rotar("cabeza", (8, 0, 25))
        figure.rotar("codo_R", (-25, 0, 0))
    figure.raiz.rotation_euler.z = math.radians(item.get("rotation", 0))
    return figure.raiz


def caja(nombre, size, location, color, bevel=.035, **kwargs):
    obj = kit.caja(nombre, size, location, color, **kwargs)
    # Aplicar escala evita biseles deformados por dimensiones no uniformes.
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if bevel:
        modifier = obj.modifiers.new("Bisel", "BEVEL")
        modifier.width, modifier.segments = bevel, 3
    return obj


def importar_asset(path):
    path = Path(path)
    if not path.is_file():
        raise ValueError(f"No existe el asset descargado: {path}")
    if path.suffix.lower() in (".gltf", ".glb"):
        bpy.ops.import_scene.gltf(filepath=str(path))
    elif path.suffix.lower() == ".blend":
        with bpy.data.libraries.load(str(path), link=False) as (source, target):
            target.objects = source.objects
        for obj in target.objects:
            if obj is not None:
                bpy.context.scene.collection.objects.link(obj)
    else:
        raise ValueError("El asset debe ser .gltf, .glb o .blend (descargador Poly Haven)")


def _sin_luces(created):
    # Un archivo de modelos no introduce sus luces o cámaras en nuestra escena.
    for obj in list(created):
        if obj.type in ("LIGHT", "CAMERA"):
            bpy.data.objects.remove(obj, do_unlink=True)
            created.remove(obj)
    return created


def _agrupar(item, created, rot_default=0):
    root = kit.vacio(item["id"])
    for obj in created:
        if obj.parent not in created:
            kit.emparentar(obj, root)
    root.rotation_euler.z = math.radians(item.get("rotation", rot_default))
    return root


def prop(item, base):
    import props_thumb as PT
    before = set(bpy.data.objects)
    kind = item["kind"]
    if kind == "asset":
        path = Path(item["path"])
        importar_asset(path if path.is_absolute() else base/path)
    elif kind == "atm":
        # Cajero legacy de cajas (planes v1 antiguos); "cajero" es el modelo con detalle.
        caja("Cajero_cuerpo", (.90, .65, 1.65), (0, 0, .825), "#505965")
        caja("Cajero_cabezal", (.98, .72, .58), (0, -.07, 1.83), "#394450", rot=(16, 0, 0))
        caja("Pantalla_bisel", (.62, .05, .35), (0, -.46, 1.89), "#111C23")
        caja("Pantalla", (.52, .018, .25), (0, -.493, 1.89), "#55BCCB", brillo=.35)
    elif kind == "cajero":
        PT.cajero()
    elif kind == "maletin":
        PT.maletin(item.get("contenido", "billetes"))
    elif kind == "celular":
        PT.celular()
    elif kind == "paquete":
        PT.paquete()
    elif kind == "billetes":
        PT.billetes(item.get("n", 190), tuple(item.get("radio", (.85, .62))), item.get("sueltos", 14), solo=item.get("solo"))
    elif kind == "carrito":
        PT.carrito()
    elif kind == "monedas":
        PT.moneda(item.get("n", 2))
    elif kind == "carton":
        PT.carton()
    created = _sin_luces(set(bpy.data.objects)-before)
    return _agrupar(item, created)


def _material_figura(color, rugosidad=.72, sheen=.35):
    """Mate saturado con algo de sheen (receta de la figura roja); sin transmision."""
    c = tuple(int(color.lstrip("#")[i:i+2], 16)/255 for i in (0, 2, 4))
    lin = tuple(v/12.92 if v <= .04045 else ((v+.055)/1.055)**2.4 for v in c)
    mat = bpy.data.materials.new("figura_mate")
    mat.use_nodes = True
    b = mat.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*lin, 1)
    b.inputs["Roughness"].default_value = rugosidad
    for k, v in (("Specular IOR Level", .2), ("Sheen Weight", sheen), ("Transmission Weight", 0), ("Coat Weight", 0)):
        if k in b.inputs:
            b.inputs[k].default_value = v
    return mat


def figura_glb(item, base):
    """Figura generada (imagen->3D, GLB propio del alumno). spec.material: mate (color de la figura) o real (texturas del GLB)."""
    spec = item.get("spec", {})
    path = Path(item["glb"])
    if not path.is_absolute():
        path = Path(base)/path
    if not path.is_file():
        raise ValueError(f"Falta el GLB de {item['id']}: {path}. Genera la figura con el paso imagen->3D (ver formatos/miniatura.md).")
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(path))
    created = _sin_luces(set(bpy.data.objects)-before)
    for obj in list(created):
        if obj.animation_data:
            obj.animation_data_clear()
    for a in list(bpy.data.actions):   # el clip «baselayer» del GLB pisa cualquier pose
        bpy.data.actions.remove(a)
    bpy.context.view_layer.update()
    # Hornea la malla en reposo y suelta el esqueleto: la caja proyectada y el render coinciden.
    for obj in [o for o in created if o.type == "MESH"]:
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.parent_clear(type="CLEAR_KEEP_TRANSFORM")
        for m in list(obj.modifiers):
            bpy.ops.object.modifier_apply(modifier=m.name)
    for obj in list(created):
        if obj.type != "MESH":
            bpy.data.objects.remove(obj, do_unlink=True)
            created.discard(obj)
    # Origen en los pies (centro de la huella, z=0): encuadrar() ancla la raiz al suelo.
    mallas = [o for o in created if o.type == "MESH"]
    bpy.context.view_layer.update()
    pts = [o.matrix_world @ Vector(c) for o in mallas for c in o.bound_box]
    cx = (min(p.x for p in pts)+max(p.x for p in pts))/2
    cy = (min(p.y for p in pts)+max(p.y for p in pts))/2
    cz = min(p.z for p in pts)
    for o in mallas:
        o.location -= Vector((cx, cy, cz))
    bpy.context.view_layer.update()
    if spec.get("material") == "holograma":
        import kit_thumb_mat as MT
        c = item["color"]
        mat = MT.holograma("figura_holo_"+item["id"], c, borde=spec.get("borde", "#D8F2FF"), opacidad=spec.get("opacidad", .74),
                           fuerza=spec.get("fuerza", 1.1), borde_fuerza=spec.get("borde_fuerza", 3.4),
                           scan=spec.get("scan", .12), scan_frec=spec.get("scan_frec", 110), borde_pot=spec.get("borde_pot", 1.1))
        for obj in created:
            if obj.type == "MESH":
                obj.data.materials.clear()
                obj.data.materials.append(mat)
                obj.visible_shadow = False
                for pol in obj.data.polygons:
                    pol.use_smooth = True
    elif spec.get("material", "mate") == "mate":
        mat = _material_figura(item["color"], spec.get("rugosidad", .72), spec.get("sheen", .35))
        for obj in created:
            if obj.type == "MESH":
                obj.data.materials.clear()
                obj.data.materials.append(mat)
    elif spec.get("material") == "real" and (spec.get("gain") or spec.get("sat")):
        # aclara/satura la textura del GLB sin tocar la malla (camiseta granate -> roja)
        for obj in created:
            if obj.type != "MESH":
                continue
            for mat in obj.data.materials:
                if not mat or not mat.use_nodes:
                    continue
                nt = mat.node_tree
                prin = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
                if prin is None:
                    continue
                for canal in ("Base Color", "Emission Color"):
                    if not prin.inputs[canal].links:
                        continue
                    src = prin.inputs[canal].links[0].from_socket
                    hs = nt.nodes.new("ShaderNodeHueSaturation")
                    hs.inputs["Value"].default_value = spec.get("gain", 1.0)
                    hs.inputs["Saturation"].default_value = spec.get("sat", 1.0)
                    nt.links.new(src, hs.inputs["Color"])
                    nt.links.new(hs.outputs["Color"], prin.inputs[canal])
    return _agrupar(item, created)


def figura(item, base=ROOT):
    if item.get("model") == "glb":
        return figura_glb(item, base)
    if item.get("model", "lowpoly") == "lowpoly":
        return arcilla(item)
    import kit_humano as H
    spec = dict(item.get("spec", {}))
    spec.setdefault("color", item.get("color", "#9A9A9A"))
    spec.setdefault("pose", item.get("pose", "relajado"))
    before = set(bpy.data.objects)
    H.humano(spec, item["id"])
    created = set(bpy.data.objects)-before
    return _agrupar(item, created)


def world_points(root):
    """Vertices en el mundo (numpy, N x 3) de todas las mallas bajo root, con modificadores evaluados."""
    import numpy as np
    dg = bpy.context.evaluated_depsgraph_get()
    chunks = []
    mallas = [o for o in root.children_recursive if o.type == "MESH"]
    for obj in mallas:
        ev = obj.evaluated_get(dg)
        me = ev.to_mesh()
        buf = np.zeros((len(me.vertices), 3))
        me.vertices.foreach_get("co", buf.reshape(-1))
        m4 = np.array(ev.matrix_world)
        chunks.append(np.dot(buf, m4[:3, :3].T)+m4[:3, 3])
        ev.to_mesh_clear()
    if not chunks:
        raise ValueError(f"El objeto {root.name} no contiene mallas")
    return np.vstack(chunks)


def _rayo_suelo(camera, scene, ndc):
    """Punto del suelo (z=0) bajo el punto del cuadro ndc=(x, y) con y hacia arriba."""
    frame = [Vector(p) for p in camera.data.view_frame(scene=scene)]
    xs = sorted({round(p.x, 6) for p in frame})
    ys = sorted({round(p.y, 6) for p in frame})
    lx = xs[0]+(xs[-1]-xs[0])*ndc[0]
    ly = ys[0]+(ys[-1]-ys[0])*ndc[1]
    z = frame[0].z
    mw = camera.matrix_world
    if camera.data.type == "ORTHO":
        o = mw @ Vector((lx, ly, 0))
        d = (mw.to_3x3() @ Vector((0, 0, -1))).normalized()
    else:
        o = mw.translation.copy()
        d = (mw.to_3x3() @ Vector((lx, ly, z))).normalized()
    if abs(d.z) < 1e-6:
        raise ValueError("La cámara debe mirar al suelo")
    t = -o.z/d.z
    return o+d*t


def _proyectado(root):
    import numpy as np
    scene, camera = bpy.context.scene, bpy.context.scene.camera
    bpy.context.view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    r = scene.render
    proj = np.array(camera.calc_matrix_camera(depsgraph, x=r.resolution_x, y=r.resolution_y))
    m = proj@np.array(camera.matrix_world.inverted())
    pts = world_points(root)
    h = np.hstack([pts, np.ones((len(pts), 1))])@m.T
    ndc = (h[:, :2]/h[:, 3:4]+1)/2
    return [float(ndc[:, 0].min()), float(ndc[:, 1].min()), float(ndc[:, 0].max()), float(ndc[:, 1].max())]


def encuadrar(root, bbox, fit="h"):
    """Escala y coloca sobre el suelo hasta que la proyeccion real de la camara coincide con la caja.

    fit h = alto, w = ancho, hw = el menor de los dos. Funciona con camara ortografica o en perspectiva."""
    from bpy_extras.object_utils import world_to_camera_view
    scene, camera = bpy.context.scene, bpy.context.scene.camera
    x, y, width, height = bbox
    for _ in range(5):
        a, b, c, d = _proyectado(root)
        sw, sh = width/max(c-a, 1e-6), height/max(d-b, 1e-6)
        k = sh if fit == "h" else sw if fit == "w" else min(sw, sh)
        root.scale *= k
        bpy.context.view_layer.update()
        root.location.z -= float(world_points(root)[:, 2].min())
        a, b, c, d = _proyectado(root)
        # objetivo: base central de la caja
        dx = (x+width/2)-(a+c)/2
        dy = (1-y-height)-b
        origen = world_to_camera_view(scene, camera, root.location)
        nuevo = _rayo_suelo(camera, scene, (origen.x+dx, origen.y+dy))
        root.location.x, root.location.y = nuevo.x, nuevo.y
        bpy.context.view_layer.update()
    if os.environ.get("W24_DEBUG"):
        print("ENC", root.name, [round(v, 3) for v in _proyectado(root)], "objetivo", [round(v, 3) for v in (x, 1-y-height, x+width, 1-y)])
    return root


def luces_plan(plan):
    cfg = plan.get("luz", {})
    kind = cfg.get("tipo", "estudio")
    if kind == "foco_cenital":
        # sala oscura: foco cenital fuerte + relleno tenue
        d = bpy.data.lights.new("Foco", "SPOT")
        d.energy, d.spot_size, d.spot_blend, d.shadow_soft_size = cfg.get("energia", 5200), math.radians(78), .9, .4
        o = bpy.data.objects.new("Foco", d)
        bpy.context.scene.collection.objects.link(o)
        o.location = cfg.get("posicion", (0.4, -.4, 7.5))
        o.rotation_euler = (Vector((0.4, 0.4, 0))-o.location).to_track_quat("-Z", "Y").to_euler()
        luz("Relleno", (-3, -5, 6), cfg.get("relleno", 380), 6)
        luz("Contorno", (5, 3, 5), cfg.get("contorno", 700), 3)
    else:
        luz("Principal_suave", cfg.get("principal", (-3, -4, 8)), cfg.get("energia", 1000), 5)
        luz("Contorno", cfg.get("contorno_pos", (4, 3, 6)), cfg.get("contorno", 1200), 3)


def material_arcilla_global(color="#B7B7B7"):
    """Etapa arcilla: usa la etapa clay de W05 (gris mate, sin texturas), tambien para el suelo y el mundo."""
    import etapa_clay
    etapa_clay.a_arcilla()
    bpy.context.scene.view_settings.exposure = -.9
    # etapa_clay deja el cielo plano; el suelo (ya gris) conserva las sombras de contacto


def construir(plan, base=ROOT, panel=None, size=None, preview=False, etapa="final"):
    """Arma una escena o columna. Devuelve los objetos para animarlos en escenas.py."""
    kit.limpiar()
    kit.iniciar({"start_frame": 1, "end_frame": 72}, FPS_MINIATURA)
    ajustes(size or plan["size"], preview)
    cam = kit.camara(plan["camera"]["location"], plan["camera"]["target"])
    if plan["camera"].get("type", "ortho") == "persp":
        cam.data.type = "PERSP"
        cam.data.lens = plan["camera"].get("lens", 50)
    else:
        cam.data.type = "ORTHO"
        cam.data.ortho_scale = plan["camera"]["ortho_scale"]
    cam.data.dof.use_dof = False
    cam.data.clip_end = 400
    cam.data.clip_start = .05
    kit.fondo(plan.get("mundo", "#FFFFFF"), fuerza=plan.get("mundo_fuerza", .25))
    luces_plan(plan)
    group = plan if panel is None else plan["panels"][panel]
    if panel is None:
        background = plan["background"]
    else:
        background = group.get("background") or {"type": "flat", "color": group["color"]}
    suelo(background)
    roots = {}
    for item in group["figures"]:
        roots[item["id"]] = encuadrar(figura(item, Path(base)), item["bbox"], item.get("fit", "h"))
        roots[item["id"]].location.z += item.get("z", 0)
    for item in group["props"]:
        roots[item["id"]] = encuadrar(prop(item, Path(base)), item["bbox"], item.get("fit", "h"))
    if etapa == "arcilla":
        material_arcilla_global()
    return roots


def cajas_verificacion(plan, roots, panel=None):
    """Caja proyectada por objeto (0-1, [izquierda, arriba, ancho, alto]) para la verificacion de cajas verdes."""
    out = {}
    for key, root in roots.items():
        a, b, c, d = _proyectado(root)
        out[key] = [a, 1-d, c-a, d-b]
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--preview", action="store_true")
    parser.add_argument("--etapa", choices=["arcilla", "color", "final"], default="final")
    parser.add_argument("--muestras", type=int, default=0)
    parser.add_argument("--escala", type=float, default=1.0, help="resolucion relativa (pruebas)")
    argv = sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    plan = validate_plan(json.loads(args.plan.read_text(encoding="utf-8")))
    size = [1280, 720] if args.preview else plan["size"]
    if args.escala != 1.0:
        size = [int(size[0]*args.escala)//2*2, int(size[1]*args.escala)//2*2]
    count = len(plan["panels"]) if plan["variant"] == "paneles" else 1
    args.out.mkdir(parents=True, exist_ok=True)
    images, boxes = [], {}
    for i in range(count):
        width = round((i+1)*size[0]/count)-round(i*size[0]/count)
        roots = construir(plan, args.plan.resolve().parent, i if count > 1 else None, [width, size[1]], args.preview, args.etapa)
        if args.muestras:
            bpy.context.scene.cycles.samples = args.muestras
        name = f"scene_{i:02}.png"
        boxes[name] = cajas_verificacion(plan, roots)
        bpy.context.scene.render.filepath = str((args.out/name).resolve())
        bpy.ops.render.render(write_still=True)
        images.append(name)
    (args.out/"render_manifest.json").write_text(json.dumps({"size": size, "images": images, "cajas": boxes, "etapa": args.etapa}), encoding="utf-8")
    print("THUMB_OK")


if __name__ == "__main__":
    main()
