"""Etapa clay: arcilla gris sin texturas. Se pasa a Blender con -P ANTES de build_shots.py.

    blender -b escena.blend -P etapa_clay.py -P build_shots.py -- ...

Instala un handler render_pre que sustituye todos los materiales por uno gris mate y apaga las texturas del mundo,
así que el plano se arma normal y se renderiza en arcilla. No toca archivos .blend en disco.
"""
import os
import re

import bpy

# Arcilla clara y mate; agua azul-gris plana; cielo gris claro liso (valores del plan de calco).
GRIS = (0.62, 0.60, 0.57, 1.0)
CIELO = (0.78, 0.80, 0.83, 1.0)
# Escenas de interior muy iluminadas (roblox v2): CLAY_ESCALA oscurece gris y cielo, CLAY_EXPOSICION baja la exposición.
_K = float(os.environ.get("CLAY_ESCALA", "1"))
if _K != 1:
    GRIS = tuple(c * _K for c in GRIS[:3]) + (1.0,)
    CIELO = tuple(c * _K for c in CIELO[:3]) + (1.0,)
_EXPO = float(os.environ.get("CLAY_EXPOSICION", "0"))
AGUA = (0.46, 0.56, 0.64, 1.0)
PALABRAS_AGUA = {"water", "agua", "sea", "mar", "lake", "lago", "river", "rio", "pond", "pool", "piscina", "ocean", "oceano", "puddle", "charco"}
VOLUMENES = ("nube", "atmosfera", "lluvia")      # W25: los volúmenes no se vuelven gris sólido: fuera del clay


def _material(nombre="_clay", color=GRIS):
    mat = bpy.data.materials.get(nombre)
    if mat is None:
        mat = bpy.data.materials.new(nombre)
        mat.use_nodes = True
        bsdf = mat.node_tree.nodes.get("Principled BSDF")
        if bsdf:
            bsdf.inputs["Base Color"].default_value = color
            bsdf.inputs["Roughness"].default_value = 0.9
            if "Specular IOR Level" in bsdf.inputs:
                bsdf.inputs["Specular IOR Level"].default_value = 0.1
    return mat


def _es_humano_glb(ob):
    p = ob
    while p is not None:
        if str(getattr(p, "name", "")).startswith("Hombre"):
            return True
        p = getattr(p, "parent", None)
    return False


def es_agua(ob, material=None):
    """Un objeto o su material se llaman como agua: va en azul-gris, no en gris arcilla."""
    nombres = [ob.name.lower()] + ([material.name.lower()] if material is not None else [])
    return any(t in PALABRAS_AGUA for n in nombres for t in re.split(r"[^a-z]+", n))


def a_arcilla(*_):
    mat = _material()
    agua = _material("_clay_agua", AGUA)
    for ob in bpy.data.objects:
        if ob.type not in {"MESH", "CURVE", "SURFACE", "META", "FONT"}:
            continue
        if ob.name.lower().startswith(VOLUMENES):
            ob.hide_render = True
            continue
        if _es_humano_glb(ob):
            ob.hide_render = False      # W25 v1: el humano (glTF) se queda con su textura: sustituir su material animado cuelga Blender
            continue
        if not ob.material_slots:
            ob.data.materials.append(agua if es_agua(ob) else mat)
        for slot in ob.material_slots:
            antes = slot.material
            if antes is not None and antes.name.startswith("Tinta"):
                continue      # W22 v2: el contorno de tinta se queda negro en el clay
            arbol = getattr(antes, "node_tree", None)
            if arbol is not None and getattr(arbol, "animation_data", None) is not None:
                continue      # W25 v1: un material con claves en sus nodos (desvanecer, aparecer) no se sustituye en el handler
            slot.material = agua if es_agua(ob, antes) else mat
    if _EXPO:
        bpy.context.scene.view_settings.exposure = _EXPO   # absoluto: el handler corre en cada cuadro
    world = bpy.context.scene.world
    if world and world.use_nodes:
        for node in world.node_tree.nodes:
            if node.type == "TEX_ENVIRONMENT":
                node.mute = True
            if node.type == "BACKGROUND":
                node.inputs["Color"].default_value = CIELO


if a_arcilla not in bpy.app.handlers.render_pre:
    bpy.app.handlers.render_pre.append(a_arcilla)
