"""
create_lowpoly_scene.py — Crea la escena base low-poly para canal faceless ES.
Correr con: blender --background --python create_lowpoly_scene.py

Genera:
  - scene_lowpoly_base.blend: escena con cámara 9:16, blue void, iluminación studio,
    un personaje placeholder (maniquí low-poly), y compositing básico.
"""

import bpy
import math
import os

# --- LIMPIAR ESCENA ---
bpy.ops.wm.read_homefile(use_empty=True)
scene = bpy.context.scene
scene.name = "LowPoly_Base"

# --- CONFIGURACIÓN DE RENDER (EEVEE, 270x480 → upscale 6x = 1620x2880 ≈ 1080x1920) ---
scene.render.engine = 'BLENDER_EEVEE'
scene.render.resolution_x = 270
scene.render.resolution_y = 480
scene.render.resolution_percentage = 100
scene.render.fps = 30
scene.render.image_settings.file_format = 'PNG'

# EEVEE settings for PSX/low-poly look
scene.eevee.use_raytracing = False
scene.eevee.shadow_ray_count = 1

# --- WORLD: BLUE VOID (RGB ~82, 164, 222 from outlier analysis) ---
world = bpy.data.worlds.new("BlueVoid")
scene.world = world
world.use_nodes = True
bg = world.node_tree.nodes["Background"]
bg.inputs["Color"].default_value = (82/255, 164/255, 222/255, 1.0)
bg.inputs["Strength"].default_value = 1.0

# --- CÁMARA 9:16 ---
bpy.ops.object.camera_add(location=(0, -4.5, 1.2))
cam = bpy.context.object
cam.name = "Camera_916"
cam.rotation_euler = (math.radians(82), 0, 0)
cam.data.lens = 50
cam.data.clip_start = 0.1
cam.data.clip_end = 100
scene.camera = cam

# --- ILUMINACIÓN STUDIO (3-point) ---
# Key light
bpy.ops.object.light_add(type='AREA', location=(2, -3, 3))
key = bpy.context.object
key.name = "Key_Light"
key.data.energy = 150
key.data.size = 2
key.rotation_euler = (math.radians(50), 0, math.radians(30))

# Fill light
bpy.ops.object.light_add(type='AREA', location=(-2.5, -2, 2))
fill = bpy.context.object
fill.name = "Fill_Light"
fill.data.energy = 60
fill.data.size = 3
fill.rotation_euler = (math.radians(50), 0, math.radians(-40))

# Rim light
bpy.ops.object.light_add(type='AREA', location=(0, 3, 3))
rim = bpy.context.object
rim.name = "Rim_Light"
rim.data.energy = 80
rim.data.size = 1.5
rim.rotation_euler = (math.radians(-45), 0, math.radians(180))

# --- PISO (opcional, para sombras) ---
bpy.ops.mesh.primitive_plane_add(size=20, location=(0, 0, -0.01))
floor = bpy.context.object
floor.name = "Floor"
floor_mat = bpy.data.materials.new("Floor_Mat")
floor_mat.use_nodes = True
floor_mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (82/255, 164/255, 222/255, 1.0)
floor_mat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 1.0
floor.data.materials.append(floor_mat)

# --- PERSONAJE PLACEHOLDER (maniquí low-poly) ---
# Cabeza
bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=0.25, location=(0, 0, 1.65))
head = bpy.context.object
head.name = "Hero_Head"

# Cuerpo
bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 1.1))
body = bpy.context.object
body.name = "Hero_Body"
body.scale = (0.35, 0.2, 0.45)
bpy.ops.object.transform_apply(scale=True)

# Brazos
for side, x in [("L", 0.45), ("R", -0.45)]:
    bpy.ops.mesh.primitive_cube_add(size=1, location=(x, 0, 1.1))
    arm = bpy.context.object
    arm.name = f"Hero_Arm_{side}"
    arm.scale = (0.1, 0.1, 0.35)
    bpy.ops.object.transform_apply(scale=True)

# Piernas
for side, x in [("L", 0.15), ("R", -0.15)]:
    bpy.ops.mesh.primitive_cube_add(size=1, location=(x, 0, 0.35))
    leg = bpy.context.object
    leg.name = f"Hero_Leg_{side}"
    leg.scale = (0.12, 0.12, 0.35)
    bpy.ops.object.transform_apply(scale=True)

# Material del personaje
hero_mat = bpy.data.materials.new("Hero_Skin")
hero_mat.use_nodes = True
bsdf = hero_mat.node_tree.nodes["Principled BSDF"]
bsdf.inputs["Base Color"].default_value = (0.9, 0.75, 0.6, 1.0)  # piel
bsdf.inputs["Roughness"].default_value = 0.8

for obj_name in ["Hero_Head", "Hero_Body", "Hero_Arm_L", "Hero_Arm_R", "Hero_Leg_L", "Hero_Leg_R"]:
    obj = bpy.data.objects[obj_name]
    obj.data.materials.append(hero_mat)

# Parent all hero parts
bpy.ops.object.select_all(action='DESELECT')
for obj_name in ["Hero_Head", "Hero_Body", "Hero_Arm_L", "Hero_Arm_R", "Hero_Leg_L", "Hero_Leg_R"]:
    bpy.data.objects[obj_name].select_set(True)
bpy.context.view_layer.objects.active = bpy.data.objects["Hero_Body"]
bpy.ops.object.parent_set(type='OBJECT')

# --- MARCA DE FRAME (para títulos/caption overlay area) ---
# Empty en la zona de subtítulos (bottom 20%)
bpy.ops.object.empty_add(type='PLAIN_AXES', location=(0, 0, 0.3))
marker = bpy.context.object
marker.name = "Caption_Zone"
marker.empty_display_size = 0.5

# Empty en la zona del título (top 15%)
bpy.ops.object.empty_add(type='PLAIN_AXES', location=(0, 0, 2.2))
title_marker = bpy.context.object
title_marker.name = "Title_Zone"
title_marker.empty_display_size = 0.5

# --- GUARDAR ---
output_dir = os.path.dirname(os.path.abspath(__file__))
output_path = os.path.join(output_dir, "scene_lowpoly_base.blend")
bpy.ops.wm.save_as_mainfile(filepath=output_path)
print(f"\n=== Escena guardada: {output_path} ===")
print(f"    Render: {scene.render.resolution_x}x{scene.render.resolution_y} EEVEE")
print(f"    Blue void: RGB(82, 164, 222)")
print(f"    Personaje: maniquí low-poly (6 piezas)")
print(f"    Luces: 3-point studio")
print(f"    Uso: upscale 6x con NEAREST para look PSX")
