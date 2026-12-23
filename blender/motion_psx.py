"""25 poses y 12 ciclos en huesos; retarget opcional de FBX locales del alumno."""
import math
from pathlib import Path

import bpy
try:
    from . import kit_lowpoly as kit
except ImportError:
    import kit_lowpoly as kit

# Rotaciones locales XYZ en grados. Cada pose reinicia TODOS los huesos.
POSES = {'neutra': {},
 'atencion': {'head': (8, 0, 0)},
 'mirar_arriba': {'head': (-28, 0, 0)},
 'mirar_abajo': {'head': (32, 0, 0)},
 'mirar_izquierda': {'head': (0, 35, 0)},
 'mirar_derecha': {'head': (0, -35, 0)},
 'paso_izquierdo': {'thigh.L': (28, 0, 0),
                    'thigh.R': (-25, 0, 0),
                    'shin.R': (-26, 0, 0),
                    'upper_arm.L': (-18, 0, 0),
                    'upper_arm.R': (18, 0, 0)},
 'paso_derecho': {'thigh.R': (28, 0, 0),
                  'thigh.L': (-25, 0, 0),
                  'shin.L': (-26, 0, 0),
                  'upper_arm.R': (-18, 0, 0),
                  'upper_arm.L': (18, 0, 0)},
 'agachado': {'hips': (20, 0, 0),
              'thigh.L': (58, 0, 0),
              'thigh.R': (58, 0, 0),
              'shin.L': (-75, 0, 0),
              'shin.R': (-75, 0, 0)},
 'salto': {'upper_arm.L': (0, 0, 120), 'upper_arm.R': (0, 0, -120), 'shin.L': (-22, 0, 0), 'shin.R': (-22, 0, 0)},
 'caida': {'spine': (24, 0, 0),
           'upper_arm.L': (0, 0, 65),
           'upper_arm.R': (0, 0, -65),
           'thigh.L': (20, 0, -15),
           'thigh.R': (-15, 0, 20)},
 'sentado': {'thigh.L': (90, 0, 0), 'thigh.R': (90, 0, 0), 'shin.L': (-90, 0, 0), 'shin.R': (-90, 0, 0)},
 'senalar': {'upper_arm.R': (86, 0, 0), 'forearm.R': (8, 0, 0), 'head': (0, -8, 0)},
 'manos_cabeza': {'upper_arm.L': (0, 0, 122),
                  'upper_arm.R': (0, 0, -122),
                  'forearm.L': (105, 0, 0),
                  'forearm.R': (105, 0, 0)},
 'dolor': {'spine': (40, 0, 0),
           'head': (18, 0, 0),
           'upper_arm.L': (48, 0, 25),
           'upper_arm.R': (48, 0, -25),
           'forearm.L': (95, 0, 0),
           'forearm.R': (95, 0, 0)},
 'celebrar': {'upper_arm.L': (0, 0, 155),
              'upper_arm.R': (0, 0, -155),
              'forearm.L': (25, 0, 0),
              'forearm.R': (25, 0, 0)},
 'empujar': {'spine': (18, 0, 0),
             'upper_arm.L': (80, 0, 0),
             'upper_arm.R': (80, 0, 0),
             'forearm.L': (25, 0, 0),
             'forearm.R': (25, 0, 0)},
 'cargar': {'upper_arm.L': (40, 0, 20),
            'upper_arm.R': (40, 0, -20),
            'forearm.L': (85, 0, 0),
            'forearm.R': (85, 0, 0)},
 'tropezar': {'spine': (48, 0, 8), 'thigh.L': (55, 0, 0), 'shin.L': (-80, 0, 0), 'upper_arm.R': (110, 0, 0)},
 'tumbado': {'root': (-90, 0, 0)},
 'encorvado': {'spine': (18, 0, 0), 'neck': (12, 0, 0), 'head': (-15, 0, 0)},
 'brazos_cruzados': {'upper_arm.L': (35, 0, 40),
                     'upper_arm.R': (35, 0, -40),
                     'forearm.L': (120, 0, 0),
                     'forearm.R': (120, 0, 0)},
 'saludar': {'upper_arm.R': (0, 0, -130), 'forearm.R': (50, 0, 0)},
 'arrodillado': {'thigh.L': (70, 0, 0), 'shin.L': (-90, 0, 0), 'shin.R': (-125, 0, 0)},
 'llorar': {'head': (28, 0, 0), 'upper_arm.L': (65, 0, 18), 'forearm.L': (125, 0, 0), 'spine': (12, 0, 0)}}

# (fase, pose, desplazamiento del hueso raíz); segundos de un ciclo.
CYCLES = {
    "idle": (2.0,[(0,"neutra",0),(.5,"atencion",.008),(1,"neutra",0)]),
    "caminar": (1.0,[(0,"paso_izquierdo",0),(.25,"neutra",.025),(.5,"paso_derecho",0),(.75,"neutra",.025),(1,"paso_izquierdo",0)]),
    "saltar": (1.2,[(0,"neutra",0),(.2,"agachado",-.12),(.5,"salto",.45),(.85,"agachado",-.12),(1,"neutra",0)]),
    "caer": (1.0,[(0,"salto",.55),(.5,"caida",.25),(1,"tumbado",.15)]),
    "sentarse": (1.0,[(0,"neutra",0),(.45,"agachado",-.15),(1,"sentado",-.40)]),
    "senalar": (1.6,[(0,"neutra",0),(.3,"senalar",0),(.8,"senalar",0),(1,"neutra",0)]),
    "manos_cabeza": (1.5,[(0,"neutra",0),(.3,"manos_cabeza",0),(.8,"manos_cabeza",.01),(1,"neutra",0)]),
    "dolor": (1.5,[(0,"encorvado",0),(.4,"dolor",-.04),(.65,"dolor",-.02),(1,"encorvado",0)]),
    "celebrar": (1.0,[(0,"celebrar",0),(.4,"salto",.18),(.75,"celebrar",0),(1,"celebrar",0)]),
    "empujar": (1.6,[(0,"cargar",0),(.45,"empujar",0),(.75,"empujar",0),(1,"cargar",0)]),
    "cargar": (1.8,[(0,"cargar",0),(.5,"cargar",.035),(1,"cargar",0)]),
    "tropezar": (1.2,[(0,"paso_izquierdo",0),(.35,"tropezar",-.05),(.7,"caida",-.1),(1,"tumbado",.15)]),
}
ONE_SHOT={"caer","sentarse","tropezar"}
FBX_NAMES={"idle":"Idle","caminar":"Walking","saltar":"Jump","caer":"Falling",
           "sentarse":"Sitting","senalar":"Pointing","manos_cabeza":"HandsOnHead",
           "dolor":"Pain","celebrar":"Cheering","empujar":"Pushing","cargar":"Carrying","tropezar":"Stumbling"}


def pose(character,name,frame=None,root_z=0.):
    values=POSES[name]
    for bone in character.rig.pose.bones:
        bone.rotation_mode="XYZ"
        bone.rotation_euler=tuple(math.radians(v) for v in values.get(bone.name,(0,0,0)))
        bone.location=(0,0,0)
        # root apunta a Z: su eje local Y es la altura mundial.
        if bone.name=="root":
            bone.location.y=root_z
        if frame is not None:
            bone.keyframe_insert(data_path="rotation_euler",frame=frame)
            bone.keyframe_insert(data_path="location",frame=frame)


def cycle_keys(name,start,end,fps):
    seconds,phases=CYCLES[name]
    if end<=start or fps<=0:
        raise ValueError("El ciclo necesita al menos dos cuadros y fps positivos")
    period=min(seconds*fps,end-start) if name in ONE_SHOT else seconds*fps
    keys={}
    offset=float(start)
    while offset<end:
        for phase,pose_name,z in phases:
            frame=offset+phase*period
            if frame<=end:
                keys[frame]=(pose_name,z)
        if name in ONE_SHOT:
            break
        offset+=period
    if end not in keys:
        if name in ONE_SHOT:
            keys[end]=(phases[-1][1],phases[-1][2])
        else:
            # Interpolación hasta el siguiente punto del ciclo, sin un salto al final.
            phase=((end-start)%period)/period
            for (a,pa,za),(b,pb,zb) in zip(phases,phases[1:]):
                if a<=phase<=b:
                    keys[end]=(pa,za,pb,zb,(phase-a)/(b-a))
                    break
    return sorted(keys.items())


def find_fbx(name,directory):
    expected={name.casefold(),FBX_NAMES[name].casefold()}
    return next((p for p in sorted(Path(directory).glob("*"))
                 if p.suffix.lower()==".fbx" and p.stem.casefold() in expected),None)


def retarget(character,path,start,end):
    """Hornea deltas de orientación mundial, corrigiendo reposo y jerarquía.

    Acepta FBX Mixamo estándar con armature; no copia F-curves de un rig distinto.
    Root motion se deja en el lugar, para conservar el encuadre del plano.
    """
    before=set(bpy.data.objects)
    scene=bpy.context.scene
    saved_frame=scene.frame_current
    try:
        bpy.ops.import_scene.fbx(filepath=str(path))
        imported=set(bpy.data.objects)-before
        source=next((o for o in imported if o.type=="ARMATURE" and o.animation_data and o.animation_data.action),None)
        if source is None:
            raise ValueError(f"{path.name}: falta armature con acción")
        mapping={"hips":"Hips","spine":"Spine","chest":"Spine2","neck":"Neck","head":"Head"}
        for side,english in (("L","Left"),("R","Right")):
            for target,src in (("upper_arm","Arm"),("forearm","ForeArm"),("hand","Hand"),
                               ("thigh","UpLeg"),("shin","Leg"),("foot","Foot")):
                mapping[target+"."+side]=english+src
        source_bones={b.name.split(":")[-1]:b for b in source.pose.bones}
        missing=set(mapping.values())-set(source_bones)
        if missing:
            raise ValueError("FBX incompatible, faltan huesos: "+", ".join(sorted(missing)))
        lo,hi=source.animation_data.action.frame_range
        rig=character.rig
        for frame in range(int(start),int(end)+1):
            src_frame=lo+(frame-start)%(max(1.,hi-lo))
            scene.frame_set(int(src_frame),subframe=src_frame%1)
            for name,src_name in mapping.items():
                src=source_bones[src_name]; target=rig.pose.bones[name]
                source_rest=(source.matrix_world@src.bone.matrix_local).to_quaternion()
                source_pose=(source.matrix_world@src.matrix).to_quaternion()
                delta=source_pose@source_rest.inverted()
                target_rest=(rig.matrix_world@target.bone.matrix_local).to_quaternion()
                desired=rig.matrix_world.to_quaternion().inverted()@delta@target_rest
                if target.parent:
                    local_rest=target.parent.bone.matrix_local.inverted()@target.bone.matrix_local
                    local=local_rest.to_quaternion().inverted()@target.parent.matrix.to_quaternion().inverted()@desired
                else:
                    local=target.bone.matrix_local.to_quaternion().inverted()@desired
                target.rotation_mode="QUATERNION"; target.rotation_quaternion=local
                target.keyframe_insert(data_path="rotation_quaternion",frame=frame)
                bpy.context.view_layer.update()
    finally:
        for obj in set(bpy.data.objects)-before:
            bpy.data.objects.remove(obj,do_unlink=True)
        scene.frame_set(saved_frame)


def animate(character,name,start,end,fps=None,motions_dir=None):
    if name not in CYCLES:
        raise ValueError(f"Ciclo desconocido: {name}")
    directory=motions_dir or Path(__file__).resolve().parents[1]/"recursos/motions"
    fbx=find_fbx(name,directory)
    if fbx:
        retarget(character,fbx,start,end)
        character.rig["psx_motion_source"]=fbx.name
    else:
        for frame,key in cycle_keys(name,start,end,fps or bpy.context.scene.render.fps):
            if len(key)==2:
                pose(character,key[0],frame,key[1])
            else:
                a,za,b,zb,t=key
                pose(character,a,None,za*(1-t)+zb*t)
                for bone in character.rig.pose.bones:
                    av=POSES[a].get(bone.name,(0,0,0)); bv=POSES[b].get(bone.name,(0,0,0))
                    bone.rotation_euler=tuple(math.radians(x*(1-t)+y*t) for x,y in zip(av,bv))
                    bone.keyframe_insert(data_path="rotation_euler",frame=frame)
                    bone.keyframe_insert(data_path="location",frame=frame)
        character.rig["psx_motion_source"]="keyframes propios"
    action=character.rig.animation_data.action
    for curve in kit._fcurves(action):
        for key in curve.keyframe_points:
            key.interpolation="LINEAR"
    return character
