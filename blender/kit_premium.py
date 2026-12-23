"""kit_premium — modo PREMIUM del low-poly: luz de juego moderno, lugares vivos y órganos reales en rayos X.

Es un extra OPCIONAL (meta.json «premium»: true). build_shots.py llama a `acabado(shot, muestras)` después de la
función del plano; las escenas usan los ayudantes de abajo (sala, prop, modelo, polvo, organos, camara…).
Unidades en metros, Z arriba, el frente de la sala mira a -Y (abierto: ahí va la cámara). Ver formatos/low-poly.md.

Ajustes por plano en shot["premium"] (todos opcionales):
  luz: "sala" | "exterior" | "noche" | "rayos_x"     ambiente, sol, principal, contra, charco, relleno (multiplicadores)
  dof: false | número f                              neblina: densidad        tinte: [r,g,b]
"""
import json
import math
import os
import random
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

try:
    from . import kit_lowpoly as kit
    from . import cast_psx as cast
except ImportError:
    import kit_lowpoly as kit
    import cast_psx as cast

ROOT = Path(__file__).resolve().parents[1]
TINTE = (1.0, 0.87, 0.72)
BASE = {"ambiente": .24, "sol": 1.9, "principal": 1.0, "contra": 1.0, "charco": 1.0, "relleno": 1.0, "neblina": 0.0}
PRESETS = {
    "sala": {"sol": .25, "mundo": (.32, .30, .30), "color_sol": (1, .92, .82)},
    "exterior": {"sol": 1.9, "ambiente": .5, "charco": 0.0, "mundo": (.22, .42, .85), "color_sol": (1, .91, .76)},
    "atardecer": {"sol": 2.3, "ambiente": .42, "charco": 0.0, "mundo": (.95, .42, .14), "color_sol": (1, .62, .32)},
    "noche": {"sol": .25, "ambiente": .2, "charco": .55, "mundo": (.08, .11, .24), "color_sol": (.55, .68, 1)},
    "rayos_x": {"sol": 0.0, "ambiente": .5, "charco": .25, "contra": 1.4, "relleno": .7,
                "mundo": (.010, .030, .085), "color_sol": (1, 1, 1)},
}
LAMPARAS = ("lámpara", "lampara", "colgante", "araña", "bombilla", "farol", "aplique", "luminaria",
            "lamp", "lantern", "chandelier", "bulb", "sconce")
_estado = {"short": None}


# ---------------------------------------------------------------- materiales
def mat(color, rugosidad=.55, metal=0.0, emision=0.0, alfa=1.0, nombre=None):
    """Material PBR simple (color "#rrggbb" o tupla lineal)."""
    m = bpy.data.materials.new(nombre or "P_mat")
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    col = kit.hexa(color)
    b.inputs["Base Color"].default_value = col
    b.inputs["Roughness"].default_value = rugosidad
    b.inputs["Metallic"].default_value = metal
    if emision > 0:
        b.inputs["Emission Color"].default_value = col
        b.inputs["Emission Strength"].default_value = emision
    if alfa < 1:
        b.inputs["Alpha"].default_value = alfa
    return m


def mat_tablas(c1, c2, largo=1.2, ancho=.16, rugosidad=.45):
    """Piso de tablas (procedural: no hay texturas que puedan perderse al viajar a la nube)."""
    m = mat(c1, rugosidad)
    t = m.node_tree
    n = t.nodes
    b = n["Principled BSDF"]
    geo = n.new("ShaderNodeNewGeometry")
    lad = n.new("ShaderNodeTexBrick")
    lad.inputs["Color1"].default_value = kit.hexa(c1)
    lad.inputs["Color2"].default_value = kit.hexa(c2)
    lad.inputs["Mortar"].default_value = tuple(v * .35 for v in kit.hexa(c1)[:3]) + (1,)
    lad.inputs["Scale"].default_value = 1.0
    lad.inputs["Brick Width"].default_value = largo
    lad.inputs["Row Height"].default_value = ancho
    lad.inputs["Mortar Size"].default_value = .004
    t.links.new(geo.outputs["Position"], lad.inputs["Vector"])
    t.links.new(lad.outputs["Color"], b.inputs["Base Color"])
    return m


def mat_ruido(c1, c2, escala=6.0, rugosidad=.85, relieve=.15):
    """Pared, pasto, tierra o tela: dos tonos mezclados con ruido y un relieve suave."""
    m = mat(c1, rugosidad)
    t = m.node_tree
    n = t.nodes
    b = n["Principled BSDF"]
    geo = n.new("ShaderNodeNewGeometry")
    ru = n.new("ShaderNodeTexNoise")
    ru.inputs["Scale"].default_value = escala
    ru.inputs["Detail"].default_value = 4
    mez = n.new("ShaderNodeMix")
    mez.data_type = "RGBA"
    mez.inputs[6].default_value = kit.hexa(c1)
    mez.inputs[7].default_value = kit.hexa(c2)
    bump = n.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = relieve
    t.links.new(geo.outputs["Position"], ru.inputs["Vector"])
    t.links.new(ru.outputs["Fac"], mez.inputs[0])
    t.links.new(mez.outputs[2], b.inputs["Base Color"])
    t.links.new(ru.outputs["Fac"], bump.inputs["Height"])
    t.links.new(bump.outputs["Normal"], b.inputs["Normal"])
    return m


def _pintar(obj, m):
    obj.data.materials.clear()
    obj.data.materials.append(m)
    return obj


# ---------------------------------------------------------------- geometría de arquitectura y efectos
def caja(nombre, tam, loc, material, rot=0.0, bisel=.008):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    o = bpy.context.object
    o.name = nombre
    o.scale = tam
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    o.rotation_euler[2] = math.radians(rot)
    if bisel:
        b = o.modifiers.new("bisel", "BEVEL")
        b.width = min(bisel, min(tam) * .3)
        b.segments = 2
    return _pintar(o, material)


def esfera(nombre, radio, loc, material, escala=(1, 1, 1), sub=3):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=sub, radius=radio, location=loc)
    o = bpy.context.object
    o.name = nombre
    o.scale = escala
    for p in o.data.polygons:
        p.use_smooth = True
    return _pintar(o, material)


def cilindro(nombre, radio, alto, loc, material, lados=32):
    bpy.ops.mesh.primitive_cylinder_add(vertices=lados, radius=radio, depth=alto, location=loc)
    o = bpy.context.object
    o.name = nombre
    return _pintar(o, material)


def vacio(nombre, loc=(0, 0, 0)):
    o = bpy.data.objects.new(nombre, None)
    bpy.context.scene.collection.objects.link(o)
    o.location = loc
    return o


def sala(ancho=5.0, fondo=4.0, alto=2.8, pared="#8a6f5c", pared2=None, piso=("#8b5a36", "#6f4428"),
         techo="#3f3a3a", piso_tipo="tablas", zocalo="#3a2a22"):
    """Cuarto abierto por delante (-Y): piso, pared del fondo, laterales, techo más oscuro y zócalo."""
    mp = mat_ruido(pared, pared2 or pared, 3.0, .92, .08)
    y1 = fondo / 2
    piso_m = mat_tablas(*piso) if piso_tipo == "tablas" else mat_tablas(piso[0], piso[1], .42, .42, .25)
    caja("piso", (ancho, fondo + 3, .08), (0, -1.5, -.04), piso_m, bisel=0)
    caja("pared_fondo", (ancho, .1, alto), (0, y1 + .05, alto / 2), mp, bisel=0)
    for s in (-1, 1):
        caja(f"pared_{'izq' if s < 0 else 'der'}", (.1, fondo, alto), (s * (ancho / 2 + .05), 0, alto / 2), mp, bisel=0)
    caja("techo", (ancho, fondo, .08), (0, 0, alto + .04), mat(techo, .95), bisel=0)
    z = mat(zocalo, .6)
    caja("zocalo_fondo", (ancho, .03, .12), (0, y1 - .015, .06), z)
    for s in (-1, 1):
        caja("zocalo_lado", (.03, fondo, .12), (s * (ancho / 2 - .015), 0, .06), z)


def exterior(suelo=("#5d7a3a", "#46602a"), radio=30.0, escala=2.0):
    """Suelo grande de exterior (pasto, tierra, calle); el cielo lo pone el preset «exterior»."""
    caja("suelo", (radio * 2, radio * 2, .1), (0, 0, -.05), mat_ruido(*suelo, escala, .95, .4), bisel=0)


def ventana(loc, ancho=1.1, alto=1.2, cielo="#9fc4e8", marco="#e9e1d2", luz=2.2):
    """Ventana con cielo brillante y marco: da profundidad al fondo."""
    x, y, z = loc
    caja("ventana_cielo", (ancho, .02, alto), (x, y, z), mat(cielo, .3, emision=luz), bisel=0)
    mm = mat(marco, .5)
    for dx in (-ancho / 2, 0, ancho / 2):
        caja("ventana_marco", (.05, .06, alto + .08), (x + dx, y - .02, z), mm)
    for dz in (-alto / 2, 0, alto / 2):
        caja("ventana_marco", (ancho + .08, .06, .05), (x, y - .02, z + dz), mm)


# ---------------------------------------------------------------- modelos reales
def _dirs_polyhaven():
    env = os.environ.get("POLYHAVEN_CACHE")
    return ([Path(env)] if env else []) + [ROOT / "recursos/psx/polyhaven", Path.home() / ".cache/canal-faceless/polyhaven"]


def _importar(archivo):
    antes = set(bpy.data.objects)
    if archivo.suffix.lower() == ".obj":
        bpy.ops.wm.obj_import(filepath=str(archivo), forward_axis="Y", up_axis="Z")   # sin girar ejes
    else:
        bpy.ops.import_scene.gltf(filepath=str(archivo))
    return [o for o in bpy.data.objects if o not in antes]


def _puntos(objs):
    bpy.context.view_layer.update()
    return [o.matrix_world @ Vector(c) for o in objs if o.type == "MESH" for c in o.bound_box]


def _colocar(nombre, nuevos, loc, rot, medida, eje):
    """Escala a la medida real (eje «alto», «largo» o «ancho»), centra en planta y apoya la base en loc.z."""
    pts = _puntos(nuevos)
    if not pts:
        raise ValueError(f"{nombre}: el modelo no trae mallas")
    lo = Vector(tuple(min(p[i] for p in pts) for i in range(3)))
    hi = Vector(tuple(max(p[i] for p in pts) for i in range(3)))
    d = hi - lo
    actual = {"alto": d.z, "largo": max(d.x, d.y), "ancho": d.x}[eje]
    k = medida / actual if medida and actual > 1e-6 else 1.0
    raiz = vacio(nombre, loc)
    eje_local = vacio(nombre + "_base")
    eje_local.parent = raiz
    centro = Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, lo.z))
    eje_local.scale = (k, k, k)
    eje_local.location = -centro * k
    for o in nuevos:
        if o.parent is None:
            o.parent = eje_local
    raiz.rotation_euler[2] = math.radians(rot)
    return raiz


def prop(pid, loc=(0, 0, 0), rot=0.0, alto=None, nombre=None, eje="alto"):
    """Modelo de Poly Haven (CC0) por id. `alto` en metros; sin él se respeta el tamaño del archivo."""
    for base in _dirs_polyhaven():
        d = base / pid
        archivo = next(iter(sorted(d.rglob("*.gltf")) + sorted(d.rglob("*.glb"))), None) if d.is_dir() else None
        if archivo:
            return _colocar(nombre or pid, _importar(archivo), loc, rot, alto, eje)
    raise ValueError(f"Falta el modelo de Poly Haven «{pid}»: python3 setup/descargar_premium.py --polyhaven {pid}")


def modelo(nombre, loc=(0, 0, 0), rot=0.0, medida=None):
    """Modelo de shorts/<slug>/assets/modelos/<nombre>/ (lo deja setup/descargar_premium.py, con licencia.json)."""
    d = Path(_estado["short"]) / "assets/modelos" / nombre
    ficha = json.loads((d / "licencia.json").read_text(encoding="utf-8"))
    archivo = next(iter(sorted(d.rglob("*.glb")) + sorted(d.rglob("*.gltf"))), None)
    if archivo is None:
        raise ValueError(f"{d}: no hay .glb ni .gltf")
    nuevos = _importar(archivo)
    for o in nuevos:                       # poses quietas: la animación del archivo movería el apoyo
        o.animation_data_clear()
    return _colocar(nombre, nuevos, loc, rot + float(ficha.get("giro", 0)),
                    medida or float(ficha["medida_m"]), ficha.get("eje", "alto"))


def _volumen(o):
    """El pulmón del archivo son ramas sueltas: su envolvente convexa, suavizada, se lee como pulmón."""
    bm = bmesh.new()
    bm.from_mesh(o.data)
    salida = bmesh.ops.convex_hull(bm, input=bm.verts, use_existing_faces=False)
    caras = [g for g in salida["geom"] if isinstance(g, bmesh.types.BMFace)]
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f not in set(caras)], context="FACES")
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(o.data)
    bm.free()
    r = o.modifiers.new("cerrar", "REMESH")
    r.mode, r.voxel_size = "VOXEL", 5.0                      # milímetros
    r.use_smooth_shade = True
    q = o.modifiers.new("suave", "SMOOTH")
    q.factor, q.iterations = .8, 6


def organos(nombres, centro, escala=1.0, referencia="costillas", colores=None):
    """Órganos reales de BodyParts3D (CC BY 4.0) en coordenadas comunes: se centran según `referencia`.

    Devuelve {nombre: raíz}. Solo existen los órganos del archivo: si falta uno, no se inventa."""
    d = Path(_estado["short"]) / "assets/organos"
    tonos = {"costillas": ("#d9c9a3", .0), "diafragma": ("#ff6a45", .25), "pulmon_izq": ("#e8868f", .12),
             "pulmon_der": ("#e8868f", .12), "estomago": ("#e3a46f", .1), "traquea": ("#cfe3ea", .15),
             "corazon": ("#a81f2a", .15), "esofago": ("#c97e74", .1), "cerebro": ("#e7a6a0", .15)}
    tonos.update(colores or {})
    ref = d / f"{referencia}.obj"
    if not ref.is_file():
        raise ValueError(f"Falta {ref}: python3 setup/descargar_premium.py --organos {d.parent.parent}")
    tmp = _importar(ref)
    pts = _puntos(tmp)
    c = Vector(tuple((min(p[i] for p in pts) + max(p[i] for p in pts)) / 2 for i in range(3)))
    for o in tmp:
        bpy.data.objects.remove(o, do_unlink=True)
    out = {}
    for n in nombres:
        nuevos = _importar(d / f"{n}.obj")
        if n == "diafragma":                    # la malla del archivo cuelga en jirones: se lee mejor una cúpula
            nuevos = _cupula(nuevos)
        elif n == "traquea":                    # el archivo la corta en el pecho: se prolonga hasta la garganta
            nuevos = list(nuevos) + _subida_traquea(nuevos, c.z + (1.50 - centro[2]) / (.001 * escala))
        color, brillo = tonos.get(n, ("#d08080", .1))
        material = mat(color, .45, emision=brillo, nombre=f"Organo_{n}")
        if n == "costillas":
            material.node_tree.nodes["Principled BSDF"].inputs["Alpha"].default_value = .72
        if n.startswith("pulmon"):
            for o in nuevos:
                _volumen(o)
        raiz = vacio("organo_" + n, centro)
        k = .001 * escala                                  # BodyParts3D viene en milímetros
        for o in nuevos:
            o.parent = raiz
            o.matrix_parent_inverse = Matrix.Identity(4)
            o.scale = (k, k, k)
            o.location = -c * k
            _pintar(o, material)
            for p in o.data.polygons:
                p.use_smooth = True
        out[n] = raiz
    return out


def _malla(nombre, verts, caras):
    me = bpy.data.meshes.new(nombre)
    me.from_pydata(verts, [], caras)
    o = bpy.data.objects.new(nombre, me)
    bpy.context.scene.collection.objects.link(o)
    return o


def _cupula(originales, aros=18, gajos=64):
    """Cúpula lisa (mm) con la huella del diafragma original: centro tendinoso apenas hundido."""
    pts = _puntos(originales)
    lo = [min(p[i] for p in pts) for i in range(3)]
    hi = [max(p[i] for p in pts) for i in range(3)]
    for o in originales:
        bpy.data.objects.remove(o, do_unlink=True)
    cx, cy = (lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2
    rx, ry = (hi[0] - lo[0]) * .49, (hi[1] - lo[1]) * .47
    alto = (hi[2] - lo[2]) * .42
    base = hi[2] - alto
    verts, caras = [(cx, cy, base + alto * .86)], []
    for i in range(1, aros + 1):
        r = i / aros
        for j in range(gajos):
            a = j * math.tau / gajos
            x = cx + rx * r * math.cos(a)
            z = base + alto * (1 - r * r) ** .55 - alto * .14 * math.exp(-((x - cx) / (rx * .24)) ** 2) * (1 - r * r)
            verts.append((x, cy + ry * r * math.sin(a), z))
    for j in range(gajos):
        caras.append((0, 1 + j, 1 + (j + 1) % gajos))
    for i in range(aros - 1):
        a0, a1 = 1 + i * gajos, 1 + (i + 1) * gajos
        for j in range(gajos):
            caras.append((a0 + j, a1 + j, a1 + (j + 1) % gajos, a0 + (j + 1) % gajos))
    o = _malla("diafragma_cupula", verts, caras)
    g = o.modifiers.new("grosor", "SOLIDIFY")
    g.thickness, g.offset = 7.0, 0.0
    return [o]


def _subida_traquea(originales, z_fin, lados=24):
    """Tubo anillado (mm) desde el extremo superior de la tráquea hasta la laringe, bajo el mentón."""
    pts = _puntos(originales)
    z_max = max(p[2] for p in pts)
    punta = [p for p in pts if p[2] > z_max - 12]
    cx = sum(p[0] for p in punta) / len(punta)
    cy = sum(p[1] for p in punta) / len(punta)
    radio = max(7.0, (max(p[0] for p in punta) - min(p[0] for p in punta)) / 2)
    z0 = z_max - 10
    n = max(8, int((z_fin - z0) / 2.5))
    verts, caras = [], []
    for i in range(n + 1):
        u = i / n
        r = radio * (1.0 + .10 * (i % 4 < 2)) * (1.35 if u > .9 else 1.0)       # anillos y laringe
        y = cy + (-20.0 - cy) * u * u
        for j in range(lados):
            a = j * math.tau / lados
            verts.append((cx + r * math.cos(a), y + r * math.sin(a), z0 + (z_fin - z0) * u))
    for i in range(n):
        for j in range(lados):
            a0, a1 = i * lados, (i + 1) * lados
            caras.append((a0 + j, a0 + (j + 1) % lados, a1 + (j + 1) % lados, a1 + j))
    return [_malla("traquea_subida", verts, caras)]


# Maniquí de cristal: silueta neutra hecha de elipsoides fundidos; sin cara y sin anatomía de superficie.
# Cada cadena es una lista de (x, y, z, radio_x, radio_y, radio_z) en metros; se interpola entre puntos.
_TRONCO = [(0, -.02, 1.455, .085, .062, .045), (0, -.028, 1.415, .165, .092, .05), (0, -.03, 1.33, .170, .118, .07),
           (0, -.03, 1.20, .150, .118, .08), (0, -.028, 1.06, .140, .106, .08), (0, -.02, .95, .156, .108, .07),
           (0, -.018, .89, .140, .098, .05)]
_CUELLO = [(0, -.015, 1.46, .052, .052, .04), (0, -.012, 1.545, .044, .046, .04)]
_CABEZA = [(0, -.012, 1.64, .082, .094, .112), (0, -.012, 1.64, .082, .094, .112)]
_BRAZO = [(.135, -.02, 1.415, .066, .060, .055), (.200, -.015, 1.30, .048, .048, .05), (.238, -.012, 1.14, .040, .040, .045),
          (.270, -.02, .98, .034, .034, .04), (.292, -.025, .87, .024, .022, .035), (.300, -.028, .80, .030, .018, .055)]
_PIERNA = [(.078, -.018, .90, .088, .088, .07), (.090, -.018, .72, .068, .068, .08), (.098, -.02, .50, .050, .050, .06),
           (.103, -.015, .32, .052, .050, .08), (.108, -.012, .09, .034, .034, .04), (.110, -.055, .035, .045, .090, .030)]


def _mat_cristal(borde="#cfeaff", centro="#3d78b8"):
    """Vidrio casi incoloro: transparente de frente, con borde claro por ángulo de visión (fresnel)."""
    m = bpy.data.materials.new("Cristal")
    m.use_nodes = True
    t = m.node_tree
    t.nodes.clear()
    peso = _sombreador(t, "LayerWeight", valores={"Blend": .5}).outputs["Facing"]
    filo = _mate(t, "POWER", peso, 3.0)
    color = _mezcla(t, filo, kit.hexa(centro), kit.hexa(borde))
    luz_borde = _sombreador(t, "Emission", {"Color": color}, {"Strength": 1.25})
    claro = _sombreador(t, "BsdfTransparent", valores={"Color": (1, 1, 1, 1)})
    factor = _mate(t, "ADD", _mate(t, "MULTIPLY", filo, .80), .05)
    mezcla = t.nodes.new("ShaderNodeMixShader")
    t.links.new(factor, mezcla.inputs[0])
    t.links.new(claro.outputs[0], mezcla.inputs[1])
    t.links.new(luz_borde.outputs[0], mezcla.inputs[2])
    sal = _sombreador(t, "OutputMaterial")
    t.links.new(mezcla.outputs[0], sal.inputs["Surface"])
    return m


def maniqui(nombre="maniqui"):
    """Cuerpo de cristal para los rayos X: 1,75 m, mira a la cámara, de pie con los brazos sueltos."""
    cadenas = [_TRONCO, _CUELLO, _CABEZA]
    for base in (_BRAZO, _PIERNA):
        for s in (-1, 1):
            cadenas.append([(x * s, *resto) for x, *resto in base])
    bm = bmesh.new()
    for cadena in cadenas:
        for a, b in zip(cadena, cadena[1:]):
            pasos = max(1, int(Vector(a[:3]).__sub__(Vector(b[:3])).length / .012))
            for k in range(pasos + 1):
                v = [a[i] + (b[i] - a[i]) * k / pasos for i in range(6)]
                mtx = Matrix.LocRotScale(Vector(v[:3]), None, Vector(v[3:]))
                bmesh.ops.create_icosphere(bm, subdivisions=2, radius=1.0, matrix=mtx)
    me = bpy.data.meshes.new(nombre)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(nombre, me)
    bpy.context.scene.collection.objects.link(o)
    r = o.modifiers.new("fundir", "REMESH")
    r.mode, r.voxel_size = "VOXEL", .007
    r.use_smooth_shade = True
    q = o.modifiers.new("suave", "SMOOTH")
    q.factor, q.iterations = .8, 14
    me.materials.append(_mat_cristal())
    return o


# ---------------------------------------------------------------- personajes
def _nodo(t, tipo, op=None, **entradas):
    """Nodo de matemáticas/mezcla con entradas por índice (i0, i1…); acepta valores o sockets."""
    n = t.nodes.new(tipo)
    if op:
        n.operation = op
    for clave, v in entradas.items():
        e = n.inputs[int(clave[1:])]
        if isinstance(v, (int, float, tuple)):
            e.default_value = v
        else:
            t.links.new(v, e)
    return n


def _mate(t, op, a, b=0.0):
    return _nodo(t, "ShaderNodeMath", op, i0=a, i1=b).outputs[0]


def _sombreador(t, tipo, enlaces=None, valores=None, **propiedades):
    """Crea un nodo de sombreado, fija sus propiedades, conecta entradas y asigna valores."""
    n = t.nodes.new("ShaderNode" + tipo)
    for nombre, v in propiedades.items():
        setattr(n, nombre, v)
    for entrada, salida in (enlaces or {}).items():
        t.links.new(salida, n.inputs[entrada])
    for entrada, v in (valores or {}).items():
        n.inputs[entrada].default_value = v
    return n


def _rampa(t, valor, desde, hasta):
    """0 antes de `desde`, 1 después de `hasta`, con curva suave (admite desde > hasta)."""
    return _sombreador(t, "MapRange", {"Value": valor}, {"From Min": desde, "From Max": hasta},
                       interpolation_type="SMOOTHSTEP").outputs["Result"]


def _mezcla(t, factor, a, b):
    n = _sombreador(t, "Mix", {0: factor}, data_type="RGBA")
    for i, v in ((6, a), (7, b)):
        if isinstance(v, tuple):
            n.inputs[i].default_value = v
        else:
            t.links.new(v, n.inputs[i])
    return n.outputs[2]


def _atributo(t, nombre, salida="Fac"):
    n = t.nodes.new("ShaderNodeAttribute")
    n.attribute_name = nombre
    return n.outputs[salida]


def _ejes(t):
    sep = t.nodes.new("ShaderNodeSeparateXYZ")
    t.links.new(_atributo(t, "reposo", "Vector"), sep.inputs[0])
    return sep.outputs["X"], sep.outputs["Y"], sep.outputs["Z"]


def _acabar(t, color, rugosidad):
    b = t.nodes["Principled BSDF"]
    t.links.new(color, b.inputs["Base Color"])
    t.links.new(color, b.inputs["Emission Color"])
    b.inputs["Emission Strength"].default_value = .06
    b.inputs["Roughness"].default_value = rugosidad


def _mat_cabeza(imagen, piel, pelo, nombre):
    """Cabeza continua: piel, pelo y foto se funden en el shader (sin bordes por polígono)."""
    m = mat(piel, .6, nombre=nombre)
    t = m.node_tree
    x, y, z = _ejes(t)
    u = _mate(t, "ADD", _mate(t, "DIVIDE", x, .22), .5)
    v = _mate(t, "DIVIDE", _mate(t, "SUBTRACT", z, 1.47), .30)
    uv = t.nodes.new("ShaderNodeCombineXYZ")
    t.links.new(u, uv.inputs[0])
    t.links.new(v, uv.inputs[1])
    tex = t.nodes.new("ShaderNodeTexImage")
    tex.name = "foto"
    tex.image, tex.extension = imagen, "EXTEND"
    t.links.new(uv.outputs[0], tex.inputs["Vector"])
    du = _mate(t, "POWER", _mate(t, "DIVIDE", _mate(t, "SUBTRACT", u, .5), .275), 2.0)
    dv = _mate(t, "POWER", _mate(t, "DIVIDE", _mate(t, "SUBTRACT", v, .53), .41), 2.0)
    foto = _mate(t, "MULTIPLY", _rampa(t, _mate(t, "ADD", du, dv), 1.14, .68), _rampa(t, y, .015, -.035))
    foto = _mate(t, "MULTIPLY", foto, _rampa(t, v, .90, .84))      # sobre el flequillo la foto ya es fondo
    reposo = _atributo(t, "reposo", "Vector")
    borde = _sombreador(t, "TexNoise", {"Vector": reposo}, {"Scale": 130.0}).outputs["Fac"]
    z = _mate(t, "ADD", z, _mate(t, "MULTIPLY", _mate(t, "SUBTRACT", borde, .5), .028))
    arriba = _rampa(t, z, 1.694, 1.714)
    atras = _mate(t, "MULTIPLY", _rampa(t, y, -.035, -.005), _rampa(t, z, 1.585, 1.615))
    lados = _mate(t, "MULTIPLY", _rampa(t, _mate(t, "ABSOLUTE", x), .046, .066), _rampa(t, z, 1.655, 1.700))
    cabello = _mate(t, "MAXIMUM", _mate(t, "MAXIMUM", arriba, atras), lados)
    hebra = t.nodes.new("ShaderNodeVectorMath")
    hebra.operation = "MULTIPLY"
    t.links.new(reposo, hebra.inputs[0])
    hebra.inputs[1].default_value = (300.0, 45.0, 45.0)
    veta = _sombreador(t, "TexNoise", {"Vector": hebra.outputs[0]}, {"Scale": 1.0}).outputs["Fac"]
    r, g, b = kit.hexa(pelo)[:3]
    tono = _mezcla(t, _rampa(t, veta, .36, .64), (r * .55, g * .55, b * .55, 1.0), (r * 1.6, g * 1.55, b * 1.5, 1.0))
    base = _mezcla(t, cabello, kit.hexa(piel), tono)
    _acabar(t, _mezcla(t, foto, base, tex.outputs["Color"]), .82)
    return m


def _mat_cuerpo(camisa, pantalon, piel, nombre):
    """Cuerpo en un solo material: prendas cortadas por altura de reposo (bordes limpios a cualquier distancia)."""
    m = mat(camisa, .78, nombre=nombre)
    t = m.node_tree
    x, y, z = _ejes(t)
    brazo, mano = _atributo(t, "brazo"), _atributo(t, "mano")

    def paso(valor, corte):
        return _mate(t, "GREATER_THAN", valor, corte)

    def debajo(corte):
        return _mate(t, "LESS_THAN", z, corte)

    def oscuro(color, k):
        c = kit.hexa(color)
        return (c[0] * k, c[1] * k, c[2] * k, 1.0)

    torso = _mate(t, "SUBTRACT", 1.0, paso(brazo, .5))
    color = _mezcla(t, _mate(t, "MULTIPLY", torso, _mate(t, "MULTIPLY", paso(z, 1.438), _mate(t, "LESS_THAN",
                   _mate(t, "ABSOLUTE", x), .085))), kit.hexa(camisa), oscuro(camisa, .6))       # cuello
    color = _mezcla(t, _mate(t, "MULTIPLY", torso, debajo(.985)), color, kit.hexa(pantalon))
    color = _mezcla(t, _mate(t, "MULTIPLY", torso, _mate(t, "MULTIPLY", debajo(1.008), paso(z, .982))), color,
                    oscuro(pantalon, .45))                                                            # cinturón
    color = _mezcla(t, _mate(t, "MULTIPLY", torso, debajo(.11)), color, kit.hexa("#1c1a1d"))          # zapatos
    cuello = _mate(t, "MULTIPLY", _mate(t, "MULTIPLY", torso, paso(z, 1.458)),
                   _mate(t, "LESS_THAN", _mate(t, "ABSOLUTE", x), .072))
    color = _mezcla(t, _mate(t, "MAXIMUM", cuello, paso(mano, .5)), color, kit.hexa(piel))
    ruido = _sombreador(t, "TexNoise", {"Vector": _atributo(t, "reposo", "Vector")}, {"Scale": 90.0})
    relieve = _sombreador(t, "Bump", {"Height": ruido.outputs["Fac"]}, {"Strength": .22, "Distance": .004})
    t.links.new(relieve.outputs["Normal"], t.nodes["Principled BSDF"].inputs["Normal"])
    _acabar(t, color, .78)
    return m


def _color_pelo(imagen):
    """Color del pelo medido en el flequillo de la propia foto (para que la coronilla no cambie de tono)."""
    w, h = imagen.size
    px = imagen.pixels
    muestras = []
    for fu in (.42, .46, .5, .54, .58):
        for fv in (.81, .83, .85):
            i = (int(fv * h) * w + int(fu * w)) * 4
            muestras.append(tuple(px[i:i + 3]))
    muestras.sort(key=sum)
    r, g, b = muestras[len(muestras) // 3]
    return "#%02X%02X%02X" % (int(r * 255), int(g * 255), int(b * 255))


def _zapatos(p):
    """Zapatos de verdad (la base MakeHuman trae el pie desnudo), pegados al hueso del pie."""
    cuero = mat("#2a201b", .45, nombre="Zapato")
    for lado in ("L", "R"):
        ids = [v.co for v in p.mesh.data.vertices if v.co.z < .09 and (v.co.x > 0) == (lado == "L")]
        if not ids:
            continue
        lo = [min(q[i] for q in ids) for i in range(3)]
        hi = [max(q[i] for q in ids) for i in range(3)]
        bpy.ops.mesh.primitive_uv_sphere_add(segments=20, ring_count=12, location=(0, 0, 0))
        o = bpy.context.active_object
        o.name = "zapato_" + lado
        centro = Vector(((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, .045))
        radios = ((hi[0] - lo[0]) / 2 + .012, (hi[1] - lo[1]) / 2 + .015, .055)
        for v in o.data.vertices:
            q = Vector((v.co.x * radios[0], v.co.y * radios[1], max(v.co.z * radios[2], -.045)))
            v.co = centro + q
        for f in o.data.polygons:
            f.use_smooth = True
        o.data.materials.append(cuero)
        o.vertex_groups.new(name="foot." + lado).add(list(range(len(o.data.vertices))), 1.0, "REPLACE")
        o.modifiers.new("Rig", "ARMATURE").object = p.rig
        o.parent = p.rig


def boca(p, abre=1.0):
    """Boca abierta en «o» (el hipo): geometría limpia sobre la cara neutra, pegada al hueso de la cabeza."""
    frente = [v.co for v in p.mesh.data.vertices if v.co.z > 1.5 and abs(v.co.x) < .012 and v.co.y < 0]
    nariz = min(frente, key=lambda c: c.y)
    z = nariz.z - .05
    y = min((c.y for c in frente if abs(c.z - z) < .012), default=nariz.y + .02)
    for nombre, radios, color, adelante in (("labio", (.018, .006, .02), "#9c5a50", 0.002),
                                           ("hueco", (.009, .006, .011), "#2a0b0a", .004)):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=14, location=(0, 0, 0))
        o = bpy.context.active_object
        o.name = "zapato_boca_" + nombre                     # prefijo que los rayos X no recolorean
        centro = Vector((0, y - .001 - adelante, z))
        for v in o.data.vertices:
            v.co = centro + Vector((v.co.x * radios[0] * abre, v.co.y * radios[1], v.co.z * radios[2] * abre))
        for f in o.data.polygons:
            f.use_smooth = True
        o.data.materials.append(mat(color, .5, nombre="Boca_" + nombre))
        o.vertex_groups.new(name="head").add(list(range(len(o.data.vertices))), 1.0, "REPLACE")
        o.modifiers.new("Rig", "ARMATURE").object = p.rig
        o.parent = p.rig


def vestir(p, cara, prendas=None):
    """Cambia los materiales PSX por dos continuos (cabeza y cuerpo) y da un poco de volumen al pelo."""
    malla = p.mesh.data
    ficha = cast.character_meta(cara)
    piel = getattr(cast.face_materials, "piel", None) or ficha.get("piel") or "#BB8966"
    pelo = ficha.get("pelo") or "#39261E"
    ropa = ficha.get("ropa") or {}
    bm = bmesh.new()                                   # la simplificación PSX deja caras volteadas y picos en el pecho
    bm.from_mesh(malla)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    pecho = lambda v: 1.15 < v.co.z < 1.45 and abs(v.co.x) < .15 and v.co.y < -.05
    malos = {v for e in bm.edges if all(pecho(v) for v in e.verts)
             and (len(e.link_faces) != 2 or e.calc_face_angle(0) > 1.2) for v in e.verts}
    if malos:                       # pliegues en «V» del pecho (vienen de la malla base): se aplanan sin tocar caras
        puntos = [v.co.copy() for v in malos]
        frente = [v for v in bm.verts if 1.05 < v.co.z < 1.50 and abs(v.co.x) < .19 and v.co.y < -.03]
        for signo in (1, -1):
            lado = [q for q in puntos if q.x * signo > 0]
            dist = {v: min((math.hypot(v.co.x - q.x, v.co.z - q.z) for q in lado), default=9) for v in frente}
            anillo = [v for v in frente if .03 < dist[v] < .085]
            dentro = [v for v in frente if dist[v] <= .03]
            if len(anillo) < 6 or not dentro:
                continue
            base = lambda q: (1.0, q.x, q.z, q.x * q.x, q.z * q.z, q.x * q.z)
            coef = np.linalg.lstsq(np.array([base(v.co) for v in anillo]), np.array([v.co.y for v in anillo]),
                                   rcond=None)[0]
            for v in dentro:
                v.co.y = float(np.dot(coef, base(v.co)))
    torso = [v for v in bm.verts if 1.0 < v.co.z < 1.47 and abs(v.co.x) < .17]
    for _ in range(30):                                # pecho liso: camisa recta, sin relieve del cuerpo base
        bmesh.ops.smooth_vert(bm, verts=torso, factor=.5, use_axis_x=False, use_axis_y=True, use_axis_z=False)
    escote = [v for v in bm.verts if 1.27 < v.co.z < 1.46 and abs(v.co.x) < .13 and v.co.y < -.02]
    for _ in range(12):                                # muescas de la simplificación bajo el cuello
        bmesh.ops.smooth_vert(bm, verts=escote, factor=.5, use_axis_x=True, use_axis_y=True, use_axis_z=True)
    peto = [v for v in bm.verts if 1.20 < v.co.z < 1.44 and abs(v.co.x) < .12 and v.co.y < -.04]
    if len(peto) > 12:                                 # los pliegues que quedan hacen sombra: pechera continua
        base = lambda q: (1.0, q.z, q.x * q.x, q.z * q.z, q.x ** 4)
        coef = np.linalg.lstsq(np.array([base(v.co) for v in peto]), np.array([v.co.y for v in peto]), rcond=None)[0]
        for v in peto:
            peso = min(1.0, (.12 - abs(v.co.x)) / .03, (v.co.z - 1.20) / .03, (1.44 - v.co.z) / .02)
            v.co.y += (float(np.dot(coef, base(v.co))) - v.co.y) * max(0.0, peso)
    for v in bm.verts:                                 # torso recto: la malla base afina la cintura
        if .95 < v.co.z < 1.32 and abs(v.co.x) < .19:
            v.co.x *= 1.0 + .11 * math.sin(math.pi * (v.co.z - .95) / .37) ** 2
    cara_frente = [v for v in bm.verts if v.co.z > 1.50 and v.co.y < -.02 and abs(v.co.x) < .06]
    for _ in range(7):
        bmesh.ops.smooth_vert(bm, verts=cara_frente, factor=.5, use_axis_x=True, use_axis_y=True, use_axis_z=True)
    bm.to_mesh(malla)
    bm.free()
    malla.update()
    n = len(malla.vertices)
    grupos = [g.name.split(".")[0] for g in p.mesh.vertex_groups]
    dom = [grupos[max(v.groups, key=lambda g: g.weight).group] if v.groups else "hips" for v in malla.vertices]
    co = [v.co.copy() for v in malla.vertices]
    atr = malla.attributes.new("reposo", "FLOAT_VECTOR", "POINT")
    atr.data.foreach_set("vector", [c for q in co for c in q])
    for nombre, huesos in (("brazo", ("upper_arm", "forearm", "hand")), ("mano", ("hand",))):
        a = malla.attributes.new(nombre, "FLOAT", "POINT")
        a.data.foreach_set("value", [1.0 if d in huesos else 0.0 for d in dom])
    normales = [v.normal.copy() for v in malla.vertices]
    for i in range(n):                                         # volumen de pelo en coronilla y nuca
        q = co[i]
        if dom[i] == "head" and (q.z > 1.70 or (q.y > 0 and q.z > 1.61)):
            k = min(1.0, max(0.0, (q.z - 1.61) / .08)) * .6
            malla.vertices[i].co = q + normales[i] * .02 * k
    idx = cast.EXPRESSIONS.index(p.expresion_premium)
    foto = next(x.image for x in p.face_materials[idx].node_tree.nodes if x.type == "TEX_IMAGE")
    pelo = _color_pelo(foto) or pelo
    cabeza = _mat_cabeza(foto, piel, pelo, f"Cara_premium_{p.rig.name}")
    camisa, pantalon = prendas or (ropa.get("color") or "#2F7D3D", ropa.get("pantalon") or "#1D1F25")
    cuerpo = _mat_cuerpo(camisa, pantalon, piel,
                         f"Cuerpo_premium_{p.rig.name}")
    indices = [1 if all(co[i].z > 1.475 and abs(co[i].x) < .11 for i in f.vertices)
               and sum(co[i].z for i in f.vertices) / len(f.vertices) > 1.49 else 0 for f in malla.polygons]
    malla.materials.clear()
    malla.materials.append(cuerpo)
    malla.materials.append(cabeza)
    malla.polygons.foreach_set("material_index", indices)
    for f in malla.polygons:
        f.use_smooth = True


def personaje(cara, expr="neutra", mov="idle", loc=(0, 0, 0), rot=0.0, rol=None, prendas=None):
    """Persona con cara de foto (recursos/psx/personajes/<cara>/). `rot` en grados: 0 mira a la cámara."""
    cast.DETALLE.update(presupuesto=15000, maximo=30000)      # premium: malla casi completa, sin facetas
    p = cast.personaje(rol or (cara if cara in cast.ROLES else "protagonista"), character=cara, loc=loc,
                       rot=math.radians(rot))
    if expr not in cast.EXPRESSIONS:
        raise ValueError(f"Expresión desconocida: {expr}")
    p.expresion_premium = expr
    if p.photographic:
        vestir(p, cara, prendas)
        _zapatos(p)
    else:
        p.expression(expr)
    s = p.mesh.modifiers.new("suave", "SUBSURF")
    s.levels = s.render_levels = 1
    if mov:
        p.motion(mov)
    return p


def luz(preset):
    """Cambia el preset de luz del plano (p. ej. «atardecer»)."""
    bpy.context.scene["premium_luz"] = preset


def pose_mezcla(p, *poses, extra=None):
    """Suma varias poses de huesos (p. ej. «sentado» + «cargar»): la posterior manda en cada hueso."""
    valores = {}
    for nombre in poses:
        valores.update(cast_poses()[nombre])
    valores.update(extra or {})
    for b in p.rig.pose.bones:
        b.rotation_mode = "XYZ"
        b.rotation_euler = tuple(math.radians(v) for v in valores.get(b.name, (0, 0, 0)))


def cast_poses():
    try:
        from .motion_psx import POSES
    except ImportError:
        from motion_psx import POSES
    return POSES


def mano(p, lado="R"):
    """Posición en el mundo de la mano, después de posar."""
    bpy.context.view_layer.update()
    return p.rig.matrix_world @ p.rig.pose.bones["hand." + lado].tail


def tubo(puntos, radio, material, nombre="tubo"):
    c = bpy.data.curves.new(nombre, "CURVE")
    c.dimensions, c.bevel_depth, c.use_fill_caps = "3D", radio, True
    sp = c.splines.new("BEZIER")
    sp.bezier_points.add(len(puntos) - 1)
    for bp, q in zip(sp.bezier_points, puntos):
        bp.co = q
        bp.handle_left_type = bp.handle_right_type = "AUTO"
    o = bpy.data.objects.new(nombre, c)
    o.data.materials.append(material)
    bpy.context.scene.collection.objects.link(o)
    return o


def flecha(desde, hasta, color="#ffd23f", grosor=.012):
    """Flecha brillante (cilindro + punta) para mostrar hacia dónde se mueve algo."""
    a, b = Vector(desde), Vector(hasta)
    d = b - a
    m = mat(color, .4, emision=1.6, nombre="Flecha")
    cuerpo = cilindro("flecha", grosor, d.length * .65, tuple(a + d * .325), m, 16)
    bpy.ops.mesh.primitive_cone_add(vertices=24, radius1=grosor * 2.6, depth=d.length * .38,
                                    location=a + d * .81)
    punta = bpy.context.active_object
    punta.data.materials.append(m)
    for o in (cuerpo, punta):
        o.rotation_mode = "QUATERNION"
        o.rotation_quaternion = d.to_track_quat("Z", "Y")
    return cuerpo, punta


def enfocar(loc):
    """Pone el foco de la lente en este punto (insertos: por defecto enfoca la cara)."""
    bpy.context.scene["premium_foco"] = list(loc)


# ---------------------------------------------------------------- vida
def polvo(centro=(0, 0, 1.4), radio=(1.8, 1.4, 1.1), n=90, tam=.0035, semilla=3, color="#ffe9c4"):
    n, tam = max(12, int(n * .35)), tam * .65
    """Motas de polvo que flotan (obligatorias en interiores)."""
    rng = random.Random(semilla)
    m = mat(color, .5, emision=.35, nombre="Polvo")
    base = esfera("mota", tam, centro, m, sub=1)
    motas = [base]
    for _ in range(n - 1):
        o = base.copy()
        bpy.context.scene.collection.objects.link(o)
        motas.append(o)
    for o in motas:
        p = Vector(tuple(centro[i] + rng.uniform(-radio[i], radio[i]) for i in range(3)))
        deriva = Vector((rng.uniform(-.09, .09), rng.uniform(-.05, .05), rng.uniform(-.02, .12)))
        k = rng.uniform(.5, 1.5)
        o.scale = (k, k, k)
        for u, q in ((0, p), (1, p + deriva)):
            o.location = q
            o.keyframe_insert("location", frame=kit.f(u))


def girar(obj, vueltas=1.0, eje=2):
    base = obj.rotation_euler[eje]
    for i in range(9):
        obj.rotation_euler[eje] = base + vueltas * 2 * math.pi * i / 8
        obj.keyframe_insert("rotation_euler", index=eje, frame=kit.f(i / 8))


def mover(obj, claves):
    """claves = [(u, (x,y,z)), …]"""
    for u, p in claves:
        obj.location = p
        obj.keyframe_insert("location", frame=kit.f(u))


def mecer(obj, grados=4.0, veces=2.0, eje=1, fase=0.0):
    base = obj.rotation_euler[eje]
    for i in range(17):
        obj.rotation_euler[eje] = base + math.radians(grados) * math.sin(fase + veces * 2 * math.pi * i / 16)
        obj.keyframe_insert("rotation_euler", index=eje, frame=kit.f(i / 16))


def latir(obj, claves):
    """claves = [(u, escala_x, escala_y, escala_z), …] sobre la raíz de un órgano."""
    for u, *s in claves:
        obj.scale = s
        obj.keyframe_insert("scale", frame=kit.f(u))


def burbujas(centro, n=20, radio=.05, alto=.35, semilla=5, color="#fff2d0", tam=.003):
    rng = random.Random(semilla)
    m = mat(color, .1, emision=.6)
    for i in range(n):
        x, y = centro[0] + rng.uniform(-radio, radio), centro[1] + rng.uniform(-radio, radio)
        o = esfera("burbuja", tam * rng.uniform(.5, 1.6), (x, y, centro[2]), m, sub=1)
        z0 = centro[2] + rng.uniform(0, alto)
        mover(o, [(0, (x, y, z0)), (1, (x + rng.uniform(-.03, .03), y, z0 + rng.uniform(.1, alto)))])


def senal(puntos, color="#ffd84a", grosor=.0035, u0=0.0, u1=.7, brillo=2.5):
    """Línea luminosa fina que avanza (señal nerviosa)."""
    c = bpy.data.curves.new("senal", "CURVE")
    c.dimensions = "3D"
    c.bevel_depth = grosor
    s = c.splines.new("BEZIER")
    s.bezier_points.add(len(puntos) - 1)
    for p, co in zip(s.bezier_points, puntos):
        p.co = co
        p.handle_left_type = p.handle_right_type = "AUTO"
    o = bpy.data.objects.new("senal", c)
    bpy.context.scene.collection.objects.link(o)
    c.materials.append(mat(color, .4, emision=brillo))
    c.bevel_factor_end = 0.0
    c.keyframe_insert("bevel_factor_end", frame=kit.f(u0))
    c.bevel_factor_end = 1.0
    c.keyframe_insert("bevel_factor_end", frame=kit.f(u1))
    return o


def vaso(loc, radio=.04, alto=.14):
    """Vaso de refresco (vidrio, líquido ámbar, pajita y burbujas): sin marcas."""
    x, y, z = loc
    vidrio = mat("#eef6ff", .04)
    vidrio.node_tree.nodes["Principled BSDF"].inputs["Transmission Weight"].default_value = 1.0
    cilindro("vaso", radio, alto, (x, y, z + alto / 2), vidrio, 48)
    cilindro("refresco", radio * .9, alto * .78, (x, y, z + alto * .41), mat("#7a2e0c", .15, emision=.25), 48)
    p = cilindro("pajita", .004, alto * 1.35, (x + radio * .35, y, z + alto * .75), mat("#d93a3a", .35), 12)
    p.rotation_euler[1] = math.radians(12)
    burbujas((x, y - radio * .92, z + alto * .06), 22, radio * .4, alto * .4, tam=.0015)


def foco(loc, color="#ff6a3a", watts=6.0, radio=.05):
    """Luz puntual de color para señalar dónde está el problema."""
    l = bpy.data.lights.new("foco_premium", "POINT")
    l.color = kit.hexa(color)[:3]
    l.energy = watts
    l.shadow_soft_size = radio
    o = bpy.data.objects.new("foco_premium", l)
    bpy.context.scene.collection.objects.link(o)
    o.location = loc
    return o


# ---------------------------------------------------------------- cámara
def camara(desde, mira, lente=45.0, hasta=None, mira_final=None, lente_final=None):
    """Dos claves: quieta si no se da destino; acercamiento lento si se da."""
    return kit.camara_psx(desde, hasta, mira=mira, mira_final=mira_final, lente=lente, lente_final=lente_final)


def golpe(u=.45, factor=1.14, temblor=.018, dur=.22):
    """Zoom de golpe y sacudida en el cuadro del gag (llamar DESPUÉS de camara)."""
    cam = bpy.context.scene.camera
    sc = bpy.context.scene
    antes = kit.f(u) - 1
    sc.frame_set(antes)
    base_lente = cam.data.lens
    base = cam.location.copy()
    cam.data.keyframe_insert("lens", frame=antes)
    cam.location = base
    cam.keyframe_insert("location", frame=antes)
    rng = random.Random(int(u * 1000))
    fin = kit.f(min(1.0, u + dur))
    for i, fr in enumerate(range(antes + 1, fin + 1)):
        amort = 1 - i / max(1, fin - antes)
        cam.data.lens = base_lente * factor
        cam.data.keyframe_insert("lens", frame=fr)
        cam.location = base + Vector((rng.uniform(-1, 1), 0, rng.uniform(-1, 1))) * temblor * amort
        cam.keyframe_insert("location", frame=fr)
    cam.location = base
    cam.keyframe_insert("location", frame=fin + 1)


# ---------------------------------------------------------------- acabado (luz, lente, motor)
def preparar(short):
    """build_shots la llama antes de la función del plano: dónde buscar assets del short."""
    _estado["short"] = str(short)
    for clave in ("premium_foco", "premium_luz"):
        if clave in bpy.context.scene:
            del bpy.context.scene[clave]


def _mundo(color, fuerza, motas=False):
    w = bpy.context.scene.world or bpy.data.worlds.new("Mundo")
    bpy.context.scene.world = w
    w.use_nodes = True
    t = w.node_tree
    t.nodes.clear()
    bg = _sombreador(t, "Background", valores={"Color": (*color, 1), "Strength": fuerza})
    sal = _sombreador(t, "OutputWorld")
    if motas:                                                # azul marino de estudio con motas suaves
        tc = t.nodes.new("ShaderNodeTexCoord")
        vor = t.nodes.new("ShaderNodeTexVoronoi")
        vor.inputs["Scale"].default_value = 38
        rampa = t.nodes.new("ShaderNodeMapRange")
        rampa.inputs["From Min"].default_value = 0.0
        rampa.inputs["From Max"].default_value = .11
        rampa.inputs["To Min"].default_value = 1.0
        rampa.inputs["To Max"].default_value = 0.0
        rampa.clamp = True
        mez = t.nodes.new("ShaderNodeMix")
        mez.data_type = "RGBA"
        mez.inputs[6].default_value = (*color, 1)
        mez.inputs[7].default_value = (.10, .22, .42, 1)
        t.links.new(tc.outputs["Generated"], vor.inputs["Vector"])
        t.links.new(vor.outputs["Distance"], rampa.inputs["Value"])
        t.links.new(rampa.outputs["Result"], mez.inputs[0])
        t.links.new(mez.outputs[2], bg.inputs["Color"])
        bg.inputs["Strength"].default_value = 1.0
    t.links.new(bg.outputs[0], sal.inputs["Surface"])


def _area(nombre, loc, mira, watts, color, tam, sombra=True):
    l = bpy.data.lights.new(nombre, "AREA")
    l.energy = watts
    l.color = color
    l.size = tam
    l.use_shadow = sombra
    o = bpy.data.objects.new(nombre, l)
    bpy.context.scene.collection.objects.link(o)
    o.location = loc
    o.rotation_euler = (Vector(mira) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    return o


def _punto_de_interes(cam):
    """Cara (hueso head) más centrada en el cuadro; si no hay, lo que mira la cámara a 2,5 m."""
    mundo = cam.matrix_world
    adelante = mundo.to_quaternion() @ Vector((0, 0, -1))
    mejor = None
    for o in bpy.data.objects:
        if o.type != "ARMATURE" or "head" not in o.pose.bones:
            continue
        h = o.matrix_world @ ((o.pose.bones["head"].head + o.pose.bones["head"].tail) / 2)
        v = h - mundo.translation
        if v.length < 1e-3:
            continue
        ang = adelante.angle(v)
        if ang < math.radians(20) and (mejor is None or ang < mejor[0]):
            mejor = (ang, h)
    return mejor[1] if mejor else mundo.translation + adelante * 2.5


def _lamparas(limite=2):
    """Lámparas por nombre: sus materiales brillan y dan luz cálida; solo las 2 más cercanas a cámara con sombra."""
    cam = bpy.context.scene.camera
    raices = [o for o in bpy.data.objects
              if o.type in ("EMPTY", "MESH") and o.parent is None and not o.get("premium_apagada")
              and any(k in o.name.lower() for k in LAMPARAS)]
    halladas = []
    for r in raices:
        familia = [r, *r.children_recursive]
        pts = _puntos(familia)
        if not pts:
            continue
        lo = Vector(tuple(min(p[i] for p in pts) for i in range(3)))
        hi = Vector(tuple(max(p[i] for p in pts) for i in range(3)))
        for o in familia:
            for m in (o.data.materials if o.type == "MESH" else []):
                if m and m.use_nodes and m.node_tree.nodes.get("Principled BSDF"):
                    b = m.node_tree.nodes["Principled BSDF"]
                    b.inputs["Emission Color"].default_value = (1.0, .80, .55, 1)
                    b.inputs["Emission Strength"].default_value = 1.6
        centro = (lo + hi) / 2
        halladas.append(Vector((centro.x, centro.y - .05, lo.z + (hi.z - lo.z) * .7)))
    halladas.sort(key=lambda p: (p - cam.matrix_world.translation).length)
    for i, p in enumerate(halladas):
        l = bpy.data.lights.new("practica", "POINT")
        l.color = (1.0, .72, .45)
        l.energy = 45.0
        l.shadow_soft_size = .12
        l.use_shadow = i < limite
        o = bpy.data.objects.new("practica", l)
        bpy.context.scene.collection.objects.link(o)
        o.location = p


def _materiales():
    for m in bpy.data.materials:
        if not (m.use_nodes and m.node_tree):
            continue
        for n in m.node_tree.nodes:
            if n.type == "TEX_IMAGE":
                n.interpolation = "Linear"              # nada de píxel PSX: textura filtrada
        if m.name.startswith("Cara_premium"):
            m.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value = .36
        elif m.name.startswith("Cara_"):                # la foto recibe la luz de la escena, sin brillar sola
            b = m.node_tree.nodes.get("Principled BSDF")
            if b:
                b.inputs["Emission Strength"].default_value = .10
                b.inputs["Roughness"].default_value = .6
            for n in m.node_tree.nodes:
                if n.type == "MIX" and n.data_type == "RGBA":
                    n.inputs[0].default_value = .88
    for o in bpy.data.objects:
        if o.type == "MESH" and o.vertex_groups:         # personajes: sombreado suave
            o.data.polygons.foreach_set("use_smooth", [True] * len(o.data.polygons))


def _neblina(densidad):
    m = bpy.data.materials.new("Neblina")
    m.use_nodes = True
    t = m.node_tree
    t.nodes.clear()
    vol = _sombreador(t, "VolumePrincipled", valores={"Density": densidad})
    sal = _sombreador(t, "OutputMaterial")
    t.links.new(vol.outputs[0], sal.inputs["Volume"])
    caja("neblina", (9, 9, 4), (0, 0, 2), m, bisel=0)


def _gpu(sc):
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for tipo in ("OPTIX", "CUDA", "METAL"):
        try:
            prefs.compute_device_type = tipo
            prefs.get_devices()
        except (TypeError, RuntimeError):
            continue
        usados = [d for d in prefs.devices if d.type != "CPU"]
        if usados:
            for d in prefs.devices:
                d.use = d.type != "CPU"
            sc.cycles.device = "GPU"
            print(f"CYCLES_LISTO {tipo} {[d.name for d in usados]}")
            return
    print("CYCLES_LISTO CPU")


def acabado(shot, muestras):
    """Motor, luz de 5 puntos, prácticas, lente y color. Corre después de la función del plano."""
    sc = bpy.context.scene
    cam = sc.camera
    cfg = dict(shot.get("premium") or {})
    preset = sc.get("premium_luz") or cfg.get("luz") or {"noche": "noche", "exterior": "exterior", "rayos_x": "rayos_x"}.get(shot.get("luz"), "sala")
    v = {**BASE, **{k: x for k, x in PRESETS[preset].items() if k in BASE}, **{k: cfg[k] for k in BASE if k in cfg}}
    p = PRESETS[preset]

    sc.render.engine = "CYCLES"
    sc.cycles.samples = muestras if not v["neblina"] else int(muestras * 1.5)
    sc.cycles.use_adaptive_sampling = True
    sc.cycles.adaptive_threshold = .02
    sc.cycles.use_denoising = True
    sc.cycles.denoiser = "OPENIMAGEDENOISE"
    sc.cycles.max_bounces = 6
    sc.cycles.sample_clamp_indirect = 8.0
    sc.render.use_persistent_data = True
    sc.render.film_transparent = False
    sc.view_settings.view_transform = "AgX"
    try:
        sc.view_settings.look = "AgX - Medium High Contrast"
    except TypeError:
        pass
    sc.view_settings.exposure = float(cfg.get("exposicion", 0.0))
    _gpu(sc)
    _materiales()

    for o in [o for o in bpy.data.objects if o.type == "LIGHT" and not o.name.startswith(("foco_premium", "practica"))]:
        bpy.data.objects.remove(o, do_unlink=True)
    sc.frame_set(kit.f(.5))
    bpy.context.view_layer.update()
    pedido = sc.get("premium_foco")
    foco_p = Vector(pedido) if pedido else _punto_de_interes(cam)
    m = cam.matrix_world
    derecha = m.to_quaternion() @ Vector((1, 0, 0))
    hacia_cam = (m.translation - foco_p)
    hacia_cam.z = 0
    hacia_cam.normalize()
    tinte = tuple(cfg.get("tinte") or TINTE)
    # La escala de cada luz sigue a la distancia: un inserto macro no se quema.
    d = max(.45, min(1.6, (m.translation - foco_p).length / 2.6))
    d2 = d * d
    _mundo(p["mundo"], v["ambiente"] * (2.2 if preset == "exterior" else 1.3), motas=False)
    if v["sol"]:
        s = bpy.data.lights.new("sol", "SUN")
        s.energy = v["sol"] * 1.5
        s.color = p["color_sol"]
        s.angle = math.radians(2)
        o = bpy.data.objects.new("sol", s)
        sc.collection.objects.link(o)
        o.rotation_euler = (math.radians(48), 0, math.radians(32))
    _area("principal", foco_p + (derecha * 1.3 + hacia_cam * 1.1 + Vector((0, 0, .7))) * d, foco_p,
          42 * v["principal"] * d2, tinte, .7 * d)
    _area("contra", foco_p + (-derecha * .8 - hacia_cam * .9 + Vector((0, 0, .9))) * d, foco_p,
          55 * v["contra"] * d2, (.55, .72, 1.0), .5 * d)
    if v["charco"]:
        _area("charco", Vector((foco_p.x, foco_p.y, min(2.7, foco_p.z + 1.4 * d))), (foco_p.x, foco_p.y, 0),
              60 * v["charco"] * d2, (1.0, .80, .58), .9 * d, sombra=False)
    _area("relleno", m.translation + Vector((0, 0, .2)), foco_p, 11 * v["relleno"] * d2, (.86, .9, 1.0), 2.0 * d,
          sombra=False)
    _lamparas()
    if v["neblina"]:
        _neblina(v["neblina"])

    dof = cfg.get("dof", True)
    cam.data.dof.use_dof = bool(dof)
    if dof:
        dist = (m.translation - foco_p).length
        auto = 1.8 if dist > 1.6 else (2.8 if dist > .7 else 8.0)
        cam.data.dof.aperture_fstop = float(dof) if not isinstance(dof, bool) else auto
        # El foco sigue a la cara en los acercamientos: distancia en el primer y el último cuadro.
        for u in (0.0, .5, 1.0):
            sc.frame_set(kit.f(u))
            bpy.context.view_layer.update()
            cam.data.dof.focus_distance = (cam.matrix_world.translation - foco_p).length
            cam.data.dof.keyframe_insert("focus_distance", frame=kit.f(u))
    cam.data.clip_start = .02
