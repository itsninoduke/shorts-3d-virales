"""Aplica un clip horneado (pipeline/motion.py) a un rig de Blender y comprueba que los pies pisan el suelo.

Uso (Blender):  blender -b -P retarget.py -- <carpeta_salida> <clip.json|nombre> [<nombre> ...]
Genera una hoja con el mismo movimiento en el humano low-poly y en un R6 (dos rigs) y un resumen JSON
con la altura mínima del cuerpo en cada cuadro medido.
"""
import json
import math
import sys
from pathlib import Path

import bpy
import mathutils

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

from pipeline import motion  # noqa: E402


def rest_quaternion(bone):
    return bone.bone.matrix_local.to_quaternion()


def mundo_a_local(bone, euler_deg):
    """Giro canónico (adelante+, giro a la izquierda+, abducción+) -> cuaternión local del hueso."""
    rx, ry, rz = (math.radians(v) for v in euler_deg)
    arriba = bone.bone.matrix_local.to_3x3() @ mathutils.Vector((0, 1, 0))   # dirección del hueso en reposo
    eje_x = mathutils.Vector((1, 0, 0)) if arriba.z >= 0 else mathutils.Vector((-1, 0, 0))
    d = (mathutils.Quaternion((0, 0, 1), ry) @ mathutils.Quaternion((0, -1, 0), rz) @ mathutils.Quaternion(eje_x, rx))
    q = rest_quaternion(bone)
    return q.inverted() @ d @ q


def aplicar(rig, baked, nombre_rig, inicio=1):
    """Pone una clave por cuadro en cada hueso mapeado; mueve el objeto del rig con el desplazamiento de cadera."""
    config = motion.RIGS[nombre_rig]
    series = motion.retarget_clip(baked, nombre_rig)
    base = rig.location.copy()
    faltan = [b for b in series if b not in rig.pose.bones]
    if faltan:
        raise ValueError("Faltan huesos en el rig: " + ", ".join(faltan))
    for i in range(baked["cuadros"]):
        frame = inicio + i
        for hueso, serie in series.items():
            pb = rig.pose.bones[hueso]
            if config["modo"] == "local":
                pb.rotation_mode = "XYZ"
                pb.rotation_euler = tuple(math.radians(v) for v in serie[i])
                pb.keyframe_insert("rotation_euler", frame=frame)
            else:
                pb.rotation_mode = "QUATERNION"
                pb.rotation_quaternion = mundo_a_local(pb, serie[i])
                pb.keyframe_insert("rotation_quaternion", frame=frame)
        dx, dy, dz = baked["root"][i]
        rig.location = (base.x + dx, base.y + dy, base.z + dz)
        rig.keyframe_insert("location", frame=frame)
    return base


def altura_minima(objetos):
    """Punto más bajo (z mundial) de las mallas del personaje en el cuadro actual."""
    deps = bpy.context.evaluated_depsgraph_get()
    bajo = 1e9
    for obj in objetos:
        if obj.type != "MESH":
            continue
        ev = obj.evaluated_get(deps)
        mesh = ev.to_mesh()
        for v in mesh.vertices:
            bajo = min(bajo, (ev.matrix_world @ v.co).z)
        ev.to_mesh_clear()
    return bajo


def construir_r6(nombre="R6", loc=(0, 0, 0)):
    """R6 de cajas con esqueleto de seis huesos, coordenadas en metros (cadera a 0,6 m)."""
    bpy.ops.object.armature_add(location=loc)
    rig = bpy.context.object
    rig.name = nombre
    bpy.ops.object.mode_set(mode="EDIT")
    arm = rig.data
    for b in list(arm.edit_bones):
        arm.edit_bones.remove(b)
    piezas = {  # hueso: (cabeza, cola, centro de la caja, dimensiones, color)
        "Torso": ((0, 0, .6), (0, 0, 1.2), (0, 0, .9), (.6, .3, .6), (.12, .35, .75)),
        "Head": ((0, 0, 1.2), (0, 0, 1.5), (0, 0, 1.35), (.3, .3, .3), (.95, .8, .1)),
        "Left Arm": ((.45, 0, 1.2), (.45, 0, .6), (.45, 0, .9), (.3, .3, .6), (.95, .8, .1)),
        "Right Arm": ((-.45, 0, 1.2), (-.45, 0, .6), (-.45, 0, .9), (.3, .3, .6), (.95, .8, .1)),
        "Left Leg": ((.15, 0, .6), (.15, 0, 0), (.15, 0, .3), (.3, .3, .6), (.15, .6, .2)),
        "Right Leg": ((-.15, 0, .6), (-.15, 0, 0), (-.15, 0, .3), (.3, .3, .6), (.15, .6, .2)),
    }
    for nombre_hueso, (cabeza, cola, _, _, _) in piezas.items():
        eb = arm.edit_bones.new(nombre_hueso)
        eb.head, eb.tail = cabeza, cola
        eb.roll = 0
        if nombre_hueso != "Torso":
            eb.parent = arm.edit_bones["Torso"]
    bpy.ops.object.mode_set(mode="OBJECT")
    mallas = []
    for nombre_hueso, (_, _, centro, dim, color) in piezas.items():
        bpy.ops.mesh.primitive_cube_add(location=centro)
        caja = bpy.context.object
        caja.scale = tuple(d / 2 for d in dim)
        bpy.ops.object.transform_apply(scale=True)
        caja.name = nombre_hueso + "_caja"
        import kit_lowpoly as kit
        caja.data.materials.append(kit.material("#%02X%02X%02X" % tuple(int(c * 255) for c in color), nombre=nombre_hueso))
        grupo = caja.vertex_groups.new(name=nombre_hueso)
        grupo.add(list(range(len(caja.data.vertices))), 1.0, "REPLACE")
        mod = caja.modifiers.new("Armature", "ARMATURE")
        mod.object = rig
        caja.parent = rig
        mallas.append(caja)
    rig["r6_mallas"] = [m.name for m in mallas]
    return rig, mallas


def mallas_de(rig):
    return [o for o in bpy.data.objects if o.type == "MESH" and (o.parent == rig or any(
        m.type == "ARMATURE" and m.object == rig for m in o.modifiers))]


def hoja(salida, nombres, cuadros_por_clip=4, semilla=1):
    """Renderiza el mismo clip en el humano low-poly y en el R6, lado a lado, y mide la altura de los pies."""
    import kit_lowpoly as kit
    import cast_psx as cast
    salida = Path(salida)
    salida.mkdir(parents=True, exist_ok=True)
    indice = motion.cargar_indice()
    informe = {}
    for nombre in nombres:
        clip = next((c for c in indice["clips"] if c["nombre"] == nombre), None) or motion.buscar(nombre, indice, n=1)[0]
        kit.limpiar()
        kit.fondo("#52A4DE")
        kit.iniciar({"start_frame": 1, "end_frame": 2, "id": 1}, 30)
        humano = cast.personaje(role="protagonista", loc=(-.9, 0, 0), rot=0)
        humano.expression("neutra")
        r6, mallas_r6 = construir_r6("R6", loc=(.9, 0, 0))
        bake_h = motion.anclar_al_suelo(motion.hornear(clip, semilla), "humano_lowpoly")
        bake_r = motion.anclar_al_suelo(motion.hornear(clip, semilla), "r6")
        aplicar(humano.rig, bake_h, "humano_lowpoly")
        aplicar(r6, bake_r, "r6")
        n = bake_h["cuadros"]
        bpy.context.scene.frame_end = n
        mallas_h = mallas_de(humano.rig)
        minimos = {"humano_lowpoly": [], "r6": []}
        for f in range(1, n + 1):
            bpy.context.scene.frame_set(f)
            minimos["humano_lowpoly"].append(round(altura_minima(mallas_h), 4))
            minimos["r6"].append(round(altura_minima(mallas_r6), 4))
        kit.camara_psx((0, -5.4, 1.15), mira=(0, 0, .85), lente=40)
        bpy.context.scene.camera.data.sensor_fit = "HORIZONTAL"
        kit.ajustes_psx("sala")
        scene = bpy.context.scene
        scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage = 360, 270, 300
        marcos = sorted({1 + round(i * (n - 1) / max(cuadros_por_clip - 1, 1)) for i in range(cuadros_por_clip)})
        for f in marcos:
            scene.frame_set(f)
            scene.render.filepath = str(salida / f"{clip['nombre']}_{f:03d}.png")
            bpy.ops.render.render(write_still=True)
        suelo = {r: {"min": min(v), "max": max(v)} for r, v in minimos.items()}
        informe[clip["nombre"]] = {"cuadros": n, "marcos": marcos, "altura_minima_m": suelo,
                                   "aire": clip["aire"], "suelo": clip["suelo"]}
    (salida / "retarget_hoja.json").write_text(json.dumps(informe, ensure_ascii=False, indent=2), encoding="utf-8")
    print("RETARGET_HOJA_OK", json.dumps(informe))


def main():
    argv = sys.argv[sys.argv.index("--") + 1:]
    hoja(argv[0], argv[1:])


if __name__ == "__main__" and "--" in sys.argv:
    main()
