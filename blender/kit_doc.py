"""Estudio documental y dioramas procedurales propios. Blender 3.6/4.x/5.x.

Importa este módulo desde escenas.py; iniciar(shot, fps) antes de construir.
Cada multitud comparte UNA malla: el color por objeto permite animar fracciones.
"""
import math
import bpy
from mathutils import Vector
import kit_lowpoly as base

WHITE, RED, BLUE = '#DDDFE1', '#CE493F', '#4789AD'
_meshes = {}
_clay = None
iniciar_base = base.iniciar
f = base.f
limpiar = base.limpiar
revisar_personajes = base.revisar_personajes


def iniciar(shot, fps=30):
    global _clay
    iniciar_base(shot, fps)
    _meshes.clear()
    _clay = None


def ajustes_doc(resolution=(1920,1080), fps=30, samples=64):
    if tuple(resolution) not in ((1920,1080),(2560,1440)):
        raise ValueError('Documental: 1920×1080 o 2560×1440')
    s=bpy.context.scene
    try:
        s.render.engine='BLENDER_EEVEE'
    except (TypeError,ValueError):
        s.render.engine='BLENDER_EEVEE_NEXT'
    s.render.resolution_x,s.render.resolution_y=resolution
    s.render.resolution_percentage=100
    s.render.pixel_aspect_x=s.render.pixel_aspect_y=1
    s.render.fps=fps; s.render.fps_base=1
    s.render.film_transparent=False
    s.render.use_border=False
    s.render.use_compositing=False; s.render.use_sequencer=False
    s.render.image_settings.file_format='PNG'
    s.render.image_settings.color_mode='RGB'
    s.render.image_settings.color_depth='8'
    s.render.dither_intensity=0
    s.render.filter_size=1.25
    s.view_settings.view_transform='Standard'; s.view_settings.look='None'
    s.view_settings.exposure=0; s.view_settings.gamma=1
    s.view_settings.use_curve_mapping=False
    eevee=getattr(s,'eevee',None)
    if eevee:
        for key,value in {'taa_render_samples':samples,'use_gtao':True,'gtao_distance':3,
                          'gtao_factor':1.15,'use_raytracing':True}.items():
            if hasattr(eevee,key): setattr(eevee,key,value)
    return s


def estudio(resolution=(1920,1080), fps=30):
    """Plano enorme sin horizonte visible, degradado del material y dos softboxes."""
    ajustes_doc(resolution,fps)
    base.fondo('#E8E8E8',.65)
    floor=base.piso('#E2E3E4',tam=1000,z=-.03)
    mat=floor.data.materials[0]; nodes=mat.node_tree.nodes; links=mat.node_tree.links
    geom=nodes.new('ShaderNodeNewGeometry'); sep=nodes.new('ShaderNodeSeparateXYZ')
    mapping=nodes.new('ShaderNodeMapRange')
    mapping.inputs['From Min'].default_value=-25
    mapping.inputs['From Max'].default_value=25
    ramp=nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].color=base.hexa('#D3D6D8')
    ramp.color_ramp.elements[1].color=base.hexa('#F0F1F2')
    links.new(geom.outputs['Position'],sep.inputs[0]); links.new(sep.outputs['Y'],mapping.inputs['Value'])
    links.new(mapping.outputs[0],ramp.inputs[0])
    links.new(ramp.outputs['Color'],nodes.get('Principled BSDF').inputs['Base Color'])
    for name,loc,energy,size in [('Principal',(-8,-10,16),1800,12),('Relleno',(10,5,14),1000,10)]:
        data=bpy.data.lights.new(name,'AREA'); data.energy=energy; data.shape='DISK'; data.size=size
        if hasattr(data,'use_shadow_jitter'): data.use_shadow_jitter=True
        obj=bpy.data.objects.new(name,data); bpy.context.scene.collection.objects.link(obj); obj.location=loc
        obj.rotation_euler=(Vector((0,0,0))-obj.location).to_track_quat('-Z','Y').to_euler()
    return floor


def camara_doc(span=14, target=(0,0,.7), azimuth=-55, elevation=48):
    cam=bpy.context.scene.camera
    if cam is None:
        cam=bpy.data.objects.new('Camara_documental',bpy.data.cameras.new('Camara_documental'))
        bpy.context.scene.collection.objects.link(cam)
        bpy.context.scene.camera=cam
    az,el=math.radians(azimuth),math.radians(elevation)
    cam.location=Vector(target)+Vector((math.cos(az)*math.cos(el),math.sin(az)*math.cos(el),math.sin(el)))*60
    cam.rotation_euler=(Vector(target)-cam.location).to_track_quat('-Z','Y').to_euler()
    cam.data.type='ORTHO'; cam.data.ortho_scale=span
    cam.data.clip_end=2000; cam.data.dof.use_dof=False
    return cam


def arcilla():
    global _clay
    if _clay is None:
        _clay=base.material(WHITE,rugosidad=.82,nombre='Arcilla_instancias')
        info=_clay.node_tree.nodes.new('ShaderNodeObjectInfo')
        _clay.node_tree.links.new(info.outputs['Color'],_clay.node_tree.nodes.get('Principled BSDF').inputs['Base Color'])
    return _clay


def _oval(name,loc,scale):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=16,ring_count=8,radius=1,location=loc)
    obj=bpy.context.object; obj.name=name; obj.scale=scale
    return obj


def _mesh_pose(seated=False):
    """Cabeza sin rasgos, torso y extremidades redondeadas unidos en una malla."""
    if seated in _meshes: return _meshes[seated]
    dz=-.42 if seated else 0
    pieces=[_oval('Cabeza',(0,0,1.60+dz),(.16,.14,.21)),
            _oval('Cuello',(0,0,1.36+dz),(.09,.09,.13)),
            _oval('Torso',(0,0,1.12+dz),(.24,.13,.30)),
            _oval('Cadera',(0,0,.83+dz),(.21,.14,.17))]
    for side in (-1,1):
        x=side*.13
        hip=(x,0,.85+dz)
        knee=(x,-.36,.45) if seated else (x,0,.45)
        ankle=(x,-.36,.10) if seated else (x,0,.10)
        for a,b,r in [(hip,knee,.10),(knee,ankle,.08),
                      ((side*.21,0,1.30+dz),(side*.30,-.02,.99+dz),.075),
                      ((side*.30,-.02,.99+dz),(side*.30,-.20,.82+dz),.06)]:
            pieces.append(base.barra('Miembro',a,b,r,None,lados=12))
            pieces.append(_oval('Articulacion',a,(r,r,r)))
            pieces.append(_oval('Articulacion',b,(r,r,r)))
        pieces.append(_oval('Pie',(x,ankle[1]-.07,.08),(.09,.17,.08)))
    bpy.ops.object.select_all(action='DESELECT')
    for obj in pieces: obj.select_set(True)
    bpy.context.view_layer.objects.active=pieces[0]
    bpy.ops.object.join(); obj=bpy.context.object
    bpy.context.scene.cursor.location=(0,0,0)
    bpy.ops.object.origin_set(type='ORIGIN_CURSOR')
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    mesh=obj.data; mesh.name='Maniqui_sentado' if seated else 'Maniqui_de_pie'
    mesh.materials.clear(); mesh.materials.append(arcilla())
    for polygon in mesh.polygons: polygon.use_smooth=True
    bpy.data.objects.remove(obj,do_unlink=True)
    _meshes[seated]=mesh
    return mesh


def maniqui(name='Persona',loc=(0,0,0),color=WHITE,scale=1,seated=False,rotation=0,parent=None):
    obj=bpy.data.objects.new(name,_mesh_pose(seated)); bpy.context.scene.collection.objects.link(obj)
    obj.location=loc; obj.scale=(scale,)*3; obj.rotation_euler[2]=math.radians(rotation)
    obj.color=base.hexa(color)
    if parent is not None: obj.parent=parent
    return obj


def reparto(total, rojo, azul):
    if not isinstance(total,int) or total<1 or total>20000:
        raise ValueError('Usa entre 1 y 20000 instancias')
    if not all(math.isfinite(v) and 0<=v<=100 for v in (rojo,azul)) or rojo+azul>100:
        raise ValueError('Porcentajes válidos: rojo + azul <= 100')
    nr=round(total*rojo/100); nb=min(total-nr,round(total*azul/100))
    return nr,nb,total-nr-nb


def texto_suelo_curvo(text, radius=10, size=.45, center=(0,0,.015)):
    """Letras sobre el suelo siguiendo un arco; todo procedural."""
    width=size*.6; start=-width*(len(text)-1)/(2*radius)
    result=[]
    for i,char in enumerate(text):
        angle=start+i*width/radius
        obj=base.texto(char,(center[0]+radius*math.sin(angle),center[1]-radius*math.cos(angle),center[2]),
                       tam=size,color='#646B70',rot=(0,0,math.degrees(angle)),fuente='DM-Sans-400.ttf')
        result.append(obj)
    return result


def etiqueta(text,loc,size=.9,color='#34383C'):
    obj=base.texto(text,loc,tam=size,color=color,fuente='DM-Sans-700.ttf')
    obj.rotation_euler=bpy.context.scene.camera.rotation_euler.copy()
    return obj


def multitud(total=1000,rojo=58.9,azul=20,columns=40,spacing=.75,diagonal=20,caption='De cada cien personas'):
    nr,nb,_=reparto(total,rojo,azul)
    if not isinstance(columns,int) or columns<1 or spacing<=0: raise ValueError('Rejilla inválida')
    rows=math.ceil(total/columns); root=base.vacio('Multitud')
    root.rotation_euler[2]=math.radians(diagonal)
    for i in range(total):
        obj=maniqui(f'Persona_{i:05d}',((i%columns-(columns-1)/2)*spacing,(i//columns-(rows-1)/2)*spacing,0),parent=root)
        final=RED if i<nr else BLUE if i<nr+nb else WHITE
        if final!=WHITE:
            begin=.12+.42*i/total
            base.clave(obj,'color',base.hexa(WHITE),begin)
            base.clave(obj,'color',base.hexa(final),min(.9,begin+.10))
    extent=max(columns,rows)*spacing
    camara_doc(span=extent*1.85)
    etiqueta(f'{rojo:g} %'.replace('.',','),(extent*.50,0,3),size=extent*.055,color=RED)
    etiqueta(f'{azul:g} %'.replace('.',','),(extent*.50,0,1),size=extent*.055,color=BLUE)
    texto_suelo_curvo(caption,radius=extent*.7,size=extent*.024)
    return root


def _seat(x,y,z=0,rotation=0,rocking=False):
    root=base.vacio('Mecedora' if rocking else 'Silla',(x,y,z))
    parts=[base.caja('Asiento',(.65,.65,.12),(0,0,.48),'#C2C6C9'),
           base.caja('Respaldo',(.65,.10,.65),(0,.28,.85),'#C2C6C9')]
    for a in (-.25,.25):
        for b in (-.25,.25): parts.append(base.barra('Pata',(a,b,.04),(a,b,.47),.035,'#ABB1B5',lados=12))
    if rocking:
        for a in (-.30,.30):
            pts=[(a,-.6+i*.1,.04+.12*((-.6+i*.1)/.6)**2) for i in range(13)]
            parts.append(base.tubo('Patin',pts,.04,'#9CA3A8',lados=12))
    for obj in parts: obj.parent=root
    root.rotation_euler[2]=math.radians(rotation)
    return root


def _table(x=0,y=0,z=0,width=2.6):
    base.caja('Mesa',(width,1.1,.14),(x,y,z+.83),'#CBCFD1')
    for a in (-width/2+.15,width/2-.15):
        for b in (-.4,.4): base.barra('Pata_mesa',(x+a,y+b,z),(x+a,y+b,z+.8),.055,'#ADB4B9',lados=16)


def familia():
    _table()
    for i,(x,y,rot) in enumerate([(-.8,-.9,180),(.8,-.9,180),(-.8,.9,0),(.8,.9,0)]):
        _seat(x,y,rotation=rot)
        maniqui(f'Familiar_{i}',(x,y,.05),color=RED if i==0 else BLUE if i==3 else WHITE,seated=True,rotation=rot)
    for x in (-.7,.7):
        for y in (-.25,.25): base.cilindro('Plato',.16,.025,(x,y,.925),'#E6E8E9',lados=32)
    camara_doc(span=8,target=(0,0,.65),azimuth=-65,elevation=32)


def parque():
    base.cilindro('Disco_parque',4.3,.16,(0,0,.05),'#D4D8D5',lados=96)
    for x in (-2.8,-.8):
        for y in (-.45,.45): base.barra('Soporte_columpio',(x,y,.14),(x,0,2.5),.055,'#A7B0B7',lados=16)
    base.barra('Travesano',(-3,0,2.5),(-.6,0,2.5),.065,'#A7B0B7',lados=16)
    for x in (-2.1,-1.5): base.barra('Cadena',(x,0,2.45),(x,-.1,.65),.018,'#87939B',lados=8)
    base.caja('Asiento_columpio',(.85,.36,.10),(-1.8,-.1,.62),BLUE)
    maniqui('Persona_columpio',(-1.8,-.1,.20),BLUE,.75,seated=True)
    base.caja('Plataforma',(.8,.8,.12),(1.3,.8,1.6),'#BEC5CA')
    for x in (.95,1.65): base.barra('Pilar',(x,1.1,.13),(x,1.1,2),.045,'#ADB7BF',lados=12)
    for z in (.35,.65,.95,1.25): base.barra('Escalon',(.9,1.2,z),(1.7,1.2,z),.045,'#ADB7BF',lados=12)
    base.caja('Tobogan',(.75,2,.10),(1.3,-.38,.94),BLUE,rot=(38,0,0))
    for x in (.9,1.7): base.barra('Borde_tobogan',(x,.4,1.7),(x,-1.15,.38),.06,BLUE,lados=16)
    maniqui('Persona_parque',(2.5,.6,.15),RED,rotation=30)
    maniqui('Persona_pequena',(2.5,-.5,.15),WHITE,.62)
    camara_doc(span=11,target=(0,0,.7),elevation=35)


def ciclo_vida(before='1950: 46 años',after='Hoy: 73 años'):
    for x in (-4,0,4): base.cilindro('Disco_vida',1.7,.18,(x,0,.06),'#CDD1D4',lados=64)
    # Cuna con barrotes, colchón y bebé acostado.
    base.caja('Colchon_cuna',(1.4,.7,.18),(-4,0,.55),'#E4E5E6')
    for x in (-4.7,-3.3):
        for y in (-.4,.4): base.barra('Poste_cuna',(x,y,.15),(x,y,1.2),.045,'#A4ADB4',lados=12)
    for y in (-.4,.4):
        base.barra('Baranda',(-4.7,y,1.1),(-3.3,y,1.1),.04,'#A4ADB4',lados=12)
        for j in range(8): base.barra('Barrote',(-4.6+j*.17,y,.5),(-4.6+j*.17,y,1.1),.02,'#A4ADB4',lados=8)
    baby=maniqui('Bebe',(-4.35,0,.71),BLUE,.4); baby.rotation_euler[1]=math.pi/2
    _table(0,.3,.15,1.5); _seat(0,-.65,.15,180)
    maniqui('Persona_escritorio',(0,-.65,.20),WHITE,seated=True,rotation=180)
    base.caja('Pantalla',(.7,.10,.45),(0,.5,1.2),'#777F86')
    _seat(4,0,.15,rocking=True); maniqui('Persona_mecedora',(4,0,.20),RED,seated=True)
    base.barra('Flecha_tiempo',(-5,-2,.06),(5,-2,.06),.035,'#666F77',lados=12)
    for y in (-2.3,-1.7): base.barra('Punta_tiempo',(4.5,y,.06),(5,-2,.06),.035,'#666F77',lados=12)
    camara_doc(span=15,target=(0,0,.5),azimuth=-80,elevation=32)
    etiqueta(before,(-3,-2.5,.3),.55); etiqueta(after,(3,-2.5,.3),.55)


# =====================================================================================================
# W23a · escenas 3D del documental (perspectiva, DOF, luz de ventana, interiores con muebles reales)
# =====================================================================================================
import os
import random
from pathlib import Path

CORAL, AZUL = '#B8433B', '#7F9CC4'          # rojo coral (medido en el original) y azul del grupo contrario
_PH = ([Path(os.environ['POLYHAVEN_CACHE'])] if os.environ.get('POLYHAVEN_CACHE') else []) + \
      [Path.home() / '.cache/canal-faceless/polyhaven']
FALTAN = []                                  # props que no estaban en caché (se imprimen y se anotan en NOTAS)
CLAY = bool(os.environ.get('DOC_CLAY'))      # clay: muebles y suelo en gris, figuras con su color semántico
LICENCIAS_USADAS = {}


def _buscar_gltf(pid):
    for base_ in _PH:
        carpeta = base_ / pid
        if carpeta.is_dir():
            g = next(iter(sorted(carpeta.rglob('*.gltf')) + sorted(carpeta.rglob('*.glb'))), None)
            if g:
                return g
    return None


def prop(pid, loc=(0, 0, 0), rot=0.0, alto=1.0, largo=None, color=None, padre=None, nombre=None,
         fallback=None):
    """Modelo CC0 de Poly Haven (caché) normalizado a `alto` m (o `largo` m en su dimensión horizontal mayor),
    apoyado en z=loc[2]. Si no está en caché dibuja una caja `fallback=(w,d,h,color)` y lo anota en FALTAN."""
    g = _buscar_gltf(pid)
    if g is None:
        FALTAN.append(pid)
        print(f'PROP_FALTA {pid}')
        w, d, h, c = fallback or (.6, .6, alto, '#B0B0B0')
        k = alto / h
        o = base.caja(nombre or pid, (w * k, d * k, alto), (loc[0], loc[1], loc[2] + alto / 2), color or c)
        o.rotation_euler[2] = math.radians(rot)
        if padre is not None:
            o.parent = padre
        return o
    antes = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(g))
    nuevos = [o for o in bpy.data.objects if o not in antes]
    malla = [o for o in nuevos if o.type == 'MESH']
    bpy.context.view_layer.update()
    pts = [o.matrix_world @ Vector(c) for o in malla for c in o.bound_box]
    zs, xs, ys = [p.z for p in pts], [p.x for p in pts], [p.y for p in pts]
    real_z = max(zs) - min(zs)
    real_h = max(max(xs) - min(xs), max(ys) - min(ys))
    k = (largo / real_h) if largo else (alto / real_z if real_z > 1e-6 else 1.0)
    cx, cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
    raiz = bpy.data.objects.new(nombre or pid, None)
    bpy.context.scene.collection.objects.link(raiz)
    for o in nuevos:
        if o.parent is None:
            o.parent = raiz
    raiz.scale = (k, k, k)
    th = math.radians(rot)
    # centrar en XY antes de girar: el origen del modelo no siempre es su centro
    ox, oy = -cx * k, -cy * k
    raiz.location = (loc[0] + ox * math.cos(th) - oy * math.sin(th), loc[1] + ox * math.sin(th) + oy * math.cos(th),
                     loc[2] - min(zs) * k)
    raiz.rotation_euler[2] = th
    if color is not None:
        m = base.material(color, rugosidad=.55)
        for o in malla:
            o.data.materials.clear(); o.data.materials.append(m)
    if padre is not None:
        raiz.parent = padre
    LICENCIAS_USADAS[pid] = 'CC0-1.0 (Poly Haven)'
    return raiz


def _mundo(color, fuerza):
    base.fondo(color, fuerza)


def luz_area(nombre, loc, mira, energia, tam, color='#FFFFFF', forma='RECTANGLE', tam_y=None):
    """Luz de área apuntada a `mira`."""
    datos = bpy.data.lights.new(nombre, 'AREA')
    datos.shape = forma
    datos.size = tam
    if forma == 'RECTANGLE':
        datos.size_y = tam if tam_y is None else tam_y
    datos.energy = energia
    datos.color = tuple(base.hexa(color)[:3])
    luz = bpy.data.objects.new(nombre, datos)
    bpy.context.scene.collection.objects.link(luz)
    luz.location = loc
    direccion = Vector(mira) - Vector(loc)
    luz.rotation_euler = direccion.to_track_quat('-Z', 'Y').to_euler()
    return luz


def luz_punto(nombre, loc, energia, color='#FFFFFF', radio=.12):
    d = bpy.data.lights.new(nombre, 'POINT'); d.energy = energia; d.shadow_soft_size = radio
    d.color = base.hexa(color)[:3]
    o = bpy.data.objects.new(nombre, d); bpy.context.scene.collection.objects.link(o); o.location = loc
    return o


def camara_persp(desde, mira, lente=35.0, hasta=None, mira_final=None, lente_final=None, fstop=2.8,
                 foco=None, sensor=36.0):
    """Cámara en perspectiva con profundidad de campo (G01). foco = punto (x,y,z) al que se enfoca."""
    cam = bpy.context.scene.camera
    if hasattr(cam.data, 'type'):
        cam.data.type = 'PERSP'
    cam.data.sensor_width = sensor
    cam.data.clip_start = .05; cam.data.clip_end = 300
    if hasattr(base, 'mover_camara') and hasta is not None:
        base.mover_camara(desde, hasta, mira=mira, mira_final=mira_final, lente=lente, lente_final=lente_final)
    else:
        base.camara(desde, mira, lente)
    d = Vector(foco if foco is not None else mira) - Vector(desde)
    cam.data.dof.use_dof = fstop is not None
    if fstop is not None:
        cam.data.dof.focus_distance = d.length
        cam.data.dof.aperture_fstop = fstop
    return cam


# ----------------------------------------------------------------------------- humanoide de arcilla v2
_poses = {}
_ARMS = {  # (codo, muñeca) por lado, coordenadas del personaje (x lateral, y adelante = -y, z), signo incluido
    'pie': {'L': ((-.30, -.02, .99), (-.30, -.20, .82)), 'R': ((.30, -.02, .99), (.30, -.20, .82))},
    'come': {'L': ((-.30, -.05, .62), (-.14, -.40, .80)), 'R': ((.30, -.05, .62), (.12, -.40, .80))},
    'gesto': {'L': ((-.30, -.05, .62), (-.14, -.38, .80)), 'R': ((.44, -.10, .98), (.52, -.34, 1.20))},
    'reposo': {'L': ((-.30, -.02, .62), (-.17, -.28, .55)), 'R': ((.30, -.02, .62), (.17, -.28, .55))},
    'tipea': {'L': ((-.28, -.04, .64), (-.12, -.40, .80)), 'R': ((.28, -.04, .64), (.12, -.40, .80))},
    'salta': {'L': ((-.42, -.02, 1.56), (-.52, -.02, 1.92)), 'R': ((.42, -.02, 1.56), (.52, -.02, 1.92))},
    'celebra': {'L': ((-.42, -.04, 1.50), (-.50, -.10, 1.86)), 'R': ((.34, -.06, 1.16), (.24, -.30, 1.30))},
    'agacha': {'L': ((-.30, -.22, .72), (-.18, -.46, .52)), 'R': ((.30, -.22, .72), (.18, -.46, .52))},
    'columpio': {'L': ((-.28, -.12, .98), (-.24, -.34, 1.10)), 'R': ((.28, -.12, .98), (.24, -.34, 1.10))},
    'saluda': {'L': ((-.30, -.02, .62), (-.17, -.28, .55)), 'R': ((.44, -.04, 1.12), (.50, -.10, 1.44))},
}
_POSE = {  # nombre -> (sentado, arms, inclinación adelante, piernas)
    'pie': (False, 'pie', 0, 'recto'), 'salta': (False, 'salta', 0, 'salta'), 'celebra': (False, 'celebra', 0, 'recto'),
    'saluda': (False, 'saluda', 0, 'recto'), 'agachado': (False, 'agacha', .25, 'agacha'),
    'sentado': (True, 'reposo', 0, 'sentado'), 'come': (True, 'come', .10, 'sentado'),
    'gesto': (True, 'gesto', .06, 'sentado'), 'tipea': (True, 'tipea', .12, 'sentado'),
    'mece': (True, 'reposo', -.12, 'sentado'), 'columpio': (True, 'columpio', 0, 'sentado'),
    'encorvado': (False, 'pie', .14, 'recto'),
}


def _mesh_humano(pose):
    if pose in _poses:
        return _poses[pose]
    sit, arms, lean, legs = _POSE[pose]
    dz = -.42 if sit else 0
    hipz = .83 + dz
    if legs == 'agacha':
        dz = -.38; hipz = .45
    if legs == 'salta':
        dz = .12; hipz = .95

    def L(p):  # inclinación del tronco hacia delante (−Y) por encima de la cadera
        return (p[0], p[1] - lean * max(0, p[2] - hipz), p[2])
    # proporción humana (v1): cabeza ~0,24 m de alto, hombros ~0,40 m, torso fino; antes eran muñecos gordos
    piezas = [_oval('Cabeza', L((0, 0, 1.655 + dz)), (.078, .092, .118)), _oval('Cuello', L((0, 0, 1.46 + dz)), (.05, .05, .08)),
              _oval('Torso', L((0, 0, 1.17 + dz)), (.165, .095, .27)), _oval('Hombros', L((0, 0, 1.36 + dz)), (.20, .08, .06)),
              _oval('Pecho', L((0, 0, 1.28 + dz)), (.17, .10, .13)),
              _oval('Cadera', (0, 0, .86 + dz), (.17, .105, .12))]
    for side, sg in (('L', -1), ('R', 1)):
        x = sg * .095
        hip = (x, 0, .87 + dz)
        if legs == 'sentado':
            knee, ankle = (x, -.42, .50), (x, -.44, .08)
        elif legs == 'agacha':
            hip = (x, 0, .50); knee, ankle = (x, -.40, .56), (x, -.06, .10)
        elif legs == 'salta':
            knee, ankle = (x * 1.6, -.14, .62 + dz - .12), (x * 2.2, .12, .36)
        else:
            knee, ankle = (x, 0, .46), (x, 0, .08)
        sh = L((sg * .185, 0, 1.36 + dz))
        elb, wr = _ARMS[arms][side]
        k = .86   # brazos más pegados al cuerpo
        adj = dz if legs == 'salta' else 0
        elb, wr = L((elb[0] * k, elb[1], elb[2] + adj + .04)), L((wr[0] * k, wr[1], wr[2] + adj + .04))
        for a, b, r in [(hip, knee, .066), (knee, ankle, .046), (sh, elb, .045), (elb, wr, .036)]:
            piezas.append(base.barra('Miembro', a, b, r, None, lados=12))
            piezas.append(_oval('Articulacion', a, (r, r, r)))
            piezas.append(_oval('Articulacion', b, (r, r, r)))
        piezas.append(_oval('Mano', wr, (.04, .048, .06)))
        piezas.append(_oval('Pie', (ankle[0], ankle[1] - .08, ankle[2] - .01), (.05, .13, .045)))
    bpy.ops.object.select_all(action='DESELECT')
    for obj in piezas:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = piezas[0]
    bpy.ops.object.join(); obj = bpy.context.object
    bpy.context.scene.cursor.location = (0, 0, 0)
    bpy.ops.object.origin_set(type='ORIGIN_CURSOR')
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    mesh = obj.data; mesh.name = f'Humano_{pose}'
    mesh.materials.clear(); mesh.materials.append(arcilla())
    for p_ in mesh.polygons:
        p_.use_smooth = True
    bpy.data.objects.remove(obj, do_unlink=True)
    _poses[pose] = mesh
    return mesh


# ----------------------------------------------------------------------------- humanos realistas (GLB generados, v2)
# Receta: imagen seedream (1 cr) + hyper3d_rodin_v2_5_fast_image_to_3d ta_pose=false (3 cr) por figura. Los GLB son del
# alumno (fuera de git): carpeta recursos/humanos-w23/ (o env HUMANOS_DIR) con manifest.json:
# {"pie_hombre": {"glb": "pie_hombre.glb", "alto": 1.76, "yaw": 0, "sentado": false}, ...}
import os as _os
from pathlib import Path as _Path
_HUM = {}          # id -> bpy.types.Mesh (pies en z=0, centrado en XY, mira a -Y)
_HUM_INFO = {}
GLB_ACTIVO = False  # True si hay humanos GLB cargados (las escenas omiten sillas propias)
_SIT = {'sentado', 'come', 'gesto', 'tipea', 'mece', 'columpio'}


def _hum_dir():
    d = _os.environ.get('HUMANOS_DIR')
    return _Path(d) if d else _Path(__file__).resolve().parent.parent / 'recursos' / 'humanos-w23'


def cargar_humanos():
    """Importa cada GLB una vez, hornea malla y deja solo datos de malla (instancias baratas)."""
    global GLB_ACTIVO
    d = _hum_dir(); man = d / 'manifest.json'
    if _os.environ.get('SIN_GLB') or not man.is_file():
        return False
    import json
    info = json.load(open(man, encoding="utf-8"))
    for hid, it in info.items():
        if hid in _HUM:
            continue
        path = d / it['glb']
        if not path.is_file():
            continue
        antes = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=str(path))
        nuevos = set(bpy.data.objects) - antes
        for o in nuevos:
            if o.animation_data:
                o.animation_data_clear()
        for a in list(bpy.data.actions):
            bpy.data.actions.remove(a)
        mallas = [o for o in nuevos if o.type == 'MESH']
        bpy.context.view_layer.update()
        for o in mallas:
            bpy.ops.object.select_all(action='DESELECT'); o.select_set(True)
            bpy.context.view_layer.objects.active = o
            bpy.ops.object.parent_clear(type='CLEAR_KEEP_TRANSFORM')
            for m in list(o.modifiers):
                bpy.ops.object.modifier_apply(modifier=m.name)
        bpy.ops.object.select_all(action='DESELECT')
        for o in mallas:
            o.select_set(True)
        bpy.context.view_layer.objects.active = mallas[0]
        if len(mallas) > 1:
            bpy.ops.object.join()
        ob = bpy.context.view_layer.objects.active
        mw = ob.matrix_world.copy()
        me = ob.data
        me.transform(mw)
        ob.matrix_world.identity()
        zs = [v.co.z for v in me.vertices]; xs = [v.co.x for v in me.vertices]; ys = [v.co.y for v in me.vertices]
        k = it['alto'] / (max(zs) - min(zs))
        import mathutils
        T = mathutils.Matrix.Translation((-(max(xs) + min(xs)) / 2 * k, -(max(ys) + min(ys)) / 2 * k, -min(zs) * k))
        Rz = mathutils.Matrix.Rotation(math.radians(it.get('yaw', 0)), 4, 'Z')
        S = mathutils.Matrix.Scale(k, 4)
        me.transform(Rz @ (T @ S))
        me.materials.clear(); me.materials.append(arcilla())
        for q in me.polygons:
            q.use_smooth = True
        me.name = 'Hum_' + hid
        for o in nuevos:
            if o != ob:
                bpy.data.objects.remove(o, do_unlink=True)
        bpy.data.objects.remove(ob, do_unlink=True)
        _HUM[hid] = me; _HUM_INFO[hid] = it
    GLB_ACTIVO = bool(_HUM)
    return GLB_ACTIVO


def humano(hid, loc=(0, 0, 0), rot=0.0, color=WHITE, escala=1.0, nombre='Persona', padre=None):
    """Instancia de una figura GLB. Mira a -Y con rot=0; rot en grados alrededor de Z."""
    obj = bpy.data.objects.new(nombre, _HUM[hid]); bpy.context.scene.collection.objects.link(obj)
    obj.location = loc; obj.scale = (escala,) * 3; obj.rotation_euler[2] = math.radians(rot)
    obj.color = base.hexa(color)
    if padre is not None:
        obj.parent = padre
    return obj


_ORDEN = {'pie': ['pie_hombre', 'pie_mujer', 'pie_nino'], 'sentado': ['sen_hombre', 'sen_mujer', 'sen_nina', 'sen_nino', 'sen_abuelo', 'sen_abuela']}
_cont = {'pie': 0, 'sentado': 0}


def figura(pose='pie', loc=(0, 0, 0), rot=0.0, color=WHITE, escala=1.0, nombre='Persona', padre=None, variante=None):
    """Persona. Con GLB cargados: figura realista (variante = id o None para rotar entre las que haya);
    si no, maniquí de arcilla. La figura mira hacia −Y con rot=0; rot en grados alrededor de Z."""
    if GLB_ACTIVO:
        cat = 'sentado' if pose in _SIT else 'pie'
        if variante and variante in _HUM:
            return humano(variante, loc, rot, color, escala, nombre, padre)
        ids = [h for h in _ORDEN[cat] if h in _HUM]
        if cat == 'pie' and escala < .8 and 'pie_nino' in _HUM:
            hid = 'pie_nino'; escala = escala / .72
        elif cat == 'pie':
            ad = [h for h in ids if h != 'pie_nino'] or ids
            hid = ad[_cont['pie'] % len(ad)]; _cont['pie'] += 1
        else:
            hid = ids[_cont['sentado'] % len(ids)]; _cont['sentado'] += 1
        if ids:
            return humano(hid, loc, rot, color, escala, nombre, padre)
    return _figura_maniqui(pose, loc, rot, color, escala, nombre, padre)


def _figura_maniqui(pose='pie', loc=(0, 0, 0), rot=0.0, color=WHITE, escala=1.0, nombre='Persona', padre=None):
    """Maniquí de arcilla. La figura mira hacia −Y con rot=0; rot en grados alrededor de Z."""
    obj = bpy.data.objects.new(nombre, _mesh_humano(pose)); bpy.context.scene.collection.objects.link(obj)
    obj.location = loc; obj.scale = (escala,) * 3; obj.rotation_euler[2] = math.radians(rot)
    obj.color = base.hexa(color)
    if padre is not None:
        obj.parent = padre
    return obj


_bebe_mesh = None


def bebe_envuelto(loc, rot=0.0, color='#EFE7DA'):
    """Bebé tumbado envuelto en manta (cabeza + capullo). Origen en la base."""
    global _bebe_mesh
    if _bebe_mesh is None:
        p = [_oval('Capullo', (0, 0, .09), (.11, .26, .09)), _oval('Cabeza', (0, -.22, .12), (.09, .09, .09))]
        bpy.ops.object.select_all(action='DESELECT')
        for o in p:
            o.select_set(True)
        bpy.context.view_layer.objects.active = p[0]
        bpy.ops.object.join(); obj = bpy.context.object
        bpy.context.scene.cursor.location = (0, 0, 0)
        bpy.ops.object.origin_set(type='ORIGIN_CURSOR')
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        _bebe_mesh = obj.data; _bebe_mesh.name = 'Bebe_envuelto'
        _bebe_mesh.materials.clear(); _bebe_mesh.materials.append(arcilla())
        for q in _bebe_mesh.polygons:
            q.use_smooth = True
        bpy.data.objects.remove(obj, do_unlink=True)
    o = bpy.data.objects.new('Persona_bebe', _bebe_mesh); bpy.context.scene.collection.objects.link(o)
    o.location = loc; o.rotation_euler[2] = math.radians(rot); o.color = base.hexa(color)
    return o


# ----------------------------------------------------------------------------- movimiento real (v2)
def _ult_frames():
    return base._shot['f0'], base._shot['f1'], base._shot['fps']


def vida(objs, tipo='comer', semilla=3):
    """Movimiento de figuras: comer (se inclinan al ritmo del plato), saltar (botes), multitud (paso lento de avance y balanceo)."""
    import random
    rnd = random.Random(semilla)
    f0, f1, fps = _ult_frames()
    paso = 6
    for o in objs:
        if o is None:
            continue
        fase = rnd.uniform(0, 6.28); per = rnd.uniform(1.4, 2.4) * fps
        x0, y0, z0 = o.location; r0 = o.rotation_euler[2]
        for fr in range(f0, f1 + 1, paso):
            t = (fr - f0)
            w = math.sin(fase + 2 * math.pi * t / per)
            if tipo == 'comer':
                o.rotation_euler = (math.radians(3.2) * w, 0, r0)
                o.keyframe_insert('rotation_euler', frame=fr)
            elif tipo == 'saltar':
                o.location = (x0, y0, z0 + .16 * abs(w))
                o.keyframe_insert('location', frame=fr)
            else:
                o.location = (x0, y0, z0 + .012 * abs(w))
                o.rotation_euler = (math.radians(1.8) * w, 0, r0 + math.radians(2.5) * math.sin(fase * 1.7 + t / per))
                o.keyframe_insert('location', frame=fr); o.keyframe_insert('rotation_euler', frame=fr)


def ortho_mover(cam, desde, hasta, esc0, esc1, mira=None):
    f0, f1, _ = _ult_frames()
    for fr, loc, esc in ((f0, desde, esc0), (f1, hasta, esc1)):
        cam.location = loc
        if mira is not None:
            cam.rotation_euler = (Vector(mira) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
        cam.data.ortho_scale = esc
        cam.keyframe_insert('location', frame=fr); cam.keyframe_insert('rotation_euler', frame=fr)
        cam.data.keyframe_insert('ortho_scale', frame=fr)


def persp_mover(cam, desde, mira, hasta, mira_final):
    f0, f1, _ = _ult_frames()
    for fr, loc, m in ((f0, desde, mira), (f1, hasta, mira_final)):
        cam.location = loc
        cam.rotation_euler = (Vector(m) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
        cam.keyframe_insert('location', frame=fr); cam.keyframe_insert('rotation_euler', frame=fr)
