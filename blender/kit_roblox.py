"""Kit R6 procedural. Coordenadas: X ancho, Y fondo, Z altura; cara hacia -Y.

Las texturas se generan FUERA de Blender con pipeline/roblox_textures.py.
Sin rig externo, sin descargas ni dependencia de Pillow dentro de Blender.
"""
import math
import random
from pathlib import Path

import bpy
from mathutils import Vector
import kit_lowpoly as base

EXPRESIONES = ('neutra','sonrisa','sorpresa','grito','malvada','llanto',
               'ojos_blancos','estornudo','enfado','presumido','asustado','dormido')
ROPAS = ('blanca','cuadros','mom','traje','hacker')
ACCESORIOS = ('marron','trenzas','capucha','gorra','ninguno')
DIMENSIONES = {'cabeza':(1.2,1.2,1.2),'torso':(2,1,2),'miembro':(1,1,2)}
CAST = {'noob':('blanca','marron'), 'pro':('cuadros','gorra'),
        'mama':('mom','trenzas'), 'hacker':('hacker','capucha'), 'agente':('traje','marron')}
_shot = {'f0':1,'f1':1,'fps':None}   # fps lo fija iniciar() desde el JSON del formato
_assets = None
_cast = []

limpiar = base.limpiar
f = base.f
caja = base.caja
cilindro = base.cilindro
material = base.material


def iniciar(shot, fps, assets=None):
    global _assets
    base.iniciar(shot,fps)
    _shot.update(f0=int(shot['start_frame']),f1=int(shot['end_frame']),fps=fps)
    _assets = Path(assets) if assets else Path(__file__).resolve().parents[1]/'recursos/roblox-generado'
    _cast.clear()


def ajustes_roblox(samples=64):
    s=bpy.context.scene
    try: s.render.engine='BLENDER_EEVEE'
    except (TypeError,ValueError): s.render.engine='BLENDER_EEVEE_NEXT'
    s.render.resolution_x,s.render.resolution_y=1080,1920
    s.render.resolution_percentage=100
    s.render.pixel_aspect_x=s.render.pixel_aspect_y=1
    s.render.fps=_shot['fps']; s.render.fps_base=1
    s.render.image_settings.file_format='PNG'; s.render.image_settings.color_mode='RGB'
    s.render.image_settings.color_depth='8'
    s.render.film_transparent=False; s.render.use_border=False
    s.render.filter_size=1.0
    s.render.use_compositing=False; s.render.use_sequencer=False
    s.view_settings.view_transform='Standard'; s.view_settings.look='None'
    s.view_settings.exposure=0; s.view_settings.gamma=1
    s.view_settings.use_curve_mapping=False
    eevee=getattr(s,'eevee',None)
    for key,value in dict(taa_render_samples=samples,taa_samples=32,use_ssr=True,
                          use_gtao=True,gtao_distance=3,use_raytracing=True).items():
        if eevee is not None and hasattr(eevee,key): setattr(eevee,key,value)
    if eevee is not None and hasattr(eevee,'ray_tracing_method'):
        eevee.ray_tracing_method='SCREEN'
    for owner in (s.render,eevee):
        if owner is not None and hasattr(owner,'use_motion_blur'): owner.use_motion_blur=False
    cam=s.camera
    if cam:
        cam.data.type='PERSP'; cam.data.clip_start=.02; cam.data.clip_end=200
        cam.data.sensor_fit='VERTICAL'; cam.data.sensor_height=36; cam.data.sensor_width=36
        cam.data.shift_x=cam.data.shift_y=0
        cam.data.dof.use_dof=False
    return s


def _local(obj,parent,loc):
    obj.parent=parent; obj.location=loc
    return obj


def _box(name,size,loc,color,parent=None,bevel=0):
    obj=caja(name,size,loc,color,rugosidad=.48)
    # Vértices con tamaño real: evita biseles deformados por escala no uniforme.
    for v in obj.data.vertices:
        for i in range(3): v.co[i]*=size[i]
    obj.scale=(1,1,1)
    if parent: _local(obj,parent,loc)
    if bevel:
        mod=obj.modifiers.new('Bordes','BEVEL'); mod.width=bevel; mod.segments=3
    return obj


def _texture(name,face=False):
    path=_assets/name
    if not path.is_file():
        raise FileNotFoundError(f'Falta {path}. Ejecuta pipeline/roblox_textures.py --out {str(_assets)!r}')
    mat=bpy.data.materials.new(name); mat.use_nodes=True
    nodes,links=mat.node_tree.nodes,mat.node_tree.links
    bsdf=nodes.get('Principled BSDF'); bsdf.inputs['Roughness'].default_value=.5
    tex=nodes.new('ShaderNodeTexImage'); tex.image=bpy.data.images.load(str(path),check_existing=True)
    tex.interpolation='Linear'; tex.extension='EXTEND'
    links.new(tex.outputs['Color'],bsdf.inputs['Base Color'])
    if face and name == 'cara_malvada.png':
        emission = bsdf.inputs.get('Emission Color')
        if emission is None:
            emission = bsdf.inputs.get('Emission')
        if emission is not None:
            links.new(tex.outputs['Color'], emission)
        if 'Emission Strength' in bsdf.inputs:
            bsdf.inputs['Emission Strength'].default_value = 1.5
    if face:
        links.new(tex.outputs['Alpha'],bsdf.inputs['Alpha'])
        if hasattr(mat,'surface_render_method'): mat.surface_render_method='DITHERED'
        else: mat.blend_method='HASHED'
    return mat


def _cloth(obj,name):
    """UV por cara; pecho en -Y, imagen entera sin costuras sobre el logo."""
    uv=obj.data.uv_layers.active or obj.data.uv_layers.new(name='UVMap')
    coords=[v.co for v in obj.data.vertices]
    ext=[max(abs(v[i]) for v in coords) for i in range(3)]
    for poly in obj.data.polygons:
        axis=max(range(3),key=lambda i:abs(poly.normal[i]))
        a,b=(0,2) if axis==1 else (1,2) if axis==0 else (0,1)
        for li in poly.loop_indices:
            v=coords[obj.data.loops[li].vertex_index]
            uv.data[li].uv=(v[a]/(2*ext[a])+.5,v[b]/(2*ext[b])+.5)
    obj.data.materials.clear(); obj.data.materials.append(_texture(f'ropa_{name}.png'))


def _decal(parent,expression):
    # Banda curvada a 0.008 unidades de la cabeza; no flota como una tarjeta.
    vertices,faces,uvs=[],[],[]
    for z in (-.48,.48):
        for i in range(33):
            theta=(i/32-.5)*1.8
            vertices.append((.608*math.sin(theta),-.608*math.cos(theta),z))
    for i in range(32): faces.append((i,i+1,34+i,33+i))
    mesh=bpy.data.meshes.new('Decal'); mesh.from_pydata(vertices,[],faces); mesh.update()
    obj=bpy.data.objects.new('Cara',mesh); bpy.context.collection.objects.link(obj)
    _local(obj,parent,(0,0,0))
    uv=mesh.uv_layers.new(name='UVMap')
    for poly in mesh.polygons:
        for li in poly.loop_indices:
            vi=mesh.loops[li].vertex_index
            uv.data[li].uv=(vi%33/32,vi//33)
    obj.data.materials.append(_texture(f'cara_{expression}.png',True))
    return obj


def accesorio(head,name):
    if name not in ACCESORIOS: raise ValueError(f'Accesorio desconocido: {name}')
    if name=='ninguno': return
    color={'marron':'#684027','trenzas':'#C9491C','capucha':'#17191F','gorra':'#2266B4'}[name]
    _box('Corona pelo',(1.30,1.20,.30),(0,.03,.53),color,head,.12)
    if name in ('marron','trenzas'):
        for i in range(5):
            piece=_box('Flequillo',(.28,.32,.34),(-.50+i*.25,-.48,.43+(i%2)*.08),color,head,.07)
            piece.rotation_euler[1]=math.radians(-20+i*10)
        _box('Nuca',(1.22,.30,.80),(0,.51,.12),color,head,.10)
    if name=='trenzas':
        for side in (-1,1):
            for i in range(7):
                o=base.esfera('Trenza',.19,(0,0,0),color,sub=2)
                _local(o,head,(side*(.64+.05*math.sin(i*2)),.16,-.1-i*.21))
            _box('Lazo',(.34,.23,.12),(side*.64,.16,-1.35),'#F9C84E',head)
    elif name=='capucha':
        for side in (-1,1): _box('Capucha lateral',(.24,1.16,1.2),(side*.67,.08,-.02),color,head,.10)
        _box('Capucha nuca',(1.4,.25,1.25),(0,.60,0),color,head,.10)
    elif name=='gorra':
        _box('Visera',(1.4,.65,.12),(0,-.73,.48),color,head,.05)


def personaje(nombre='noob',loc=(0,0,0),ropa=None,pelo=None,expresion='neutra',rot=0):
    """loc es el suelo bajo los pies; root está en la cadera a z+2."""
    default=CAST.get(nombre,CAST['noob']); ropa=ropa or default[0]; pelo=pelo or default[1]
    if ropa not in ROPAS or expresion not in EXPRESIONES: raise ValueError('Ropa o expresión desconocida')
    root=base.vacio(nombre,(loc[0],loc[1],loc[2]+2)); root.rotation_euler[2]=math.radians(rot)
    torso=_box('Torso',DIMENSIONES['torso'],(0,0,1),'#EEEEEE',root)
    _cloth(torso,ropa)
    head=cilindro('Cabeza',.6,1.2,(0,0,0),'#F3C75B',lados=48,rugosidad=.48)
    _local(head,root,(0,0,2.6))
    bevel=head.modifiers.new('Cabeza redondeada','BEVEL'); bevel.width=.12; bevel.segments=4
    for poly in head.data.polygons: poly.use_smooth=len(poly.vertices)==4
    parts={}
    for part,x,z in (('brazo_i',-1.5,1.8),('brazo_d',1.5,1.8),('pierna_i',-.5,0),('pierna_d',.5,0)):
        pivot=_local(base.vacio(nombre+'_'+part),root,(x,0,z))
        center=(0,0,-.8 if 'brazo' in part else -1)
        leg_color = '#17191E' if ropa in ('traje', 'hacker') else '#2454B7'
        limb=_box(part,DIMENSIONES['miembro'],center,'#F3C75B' if 'brazo' in part else leg_color,pivot)
        if 'brazo' in part:
            # Tela en la mitad superior: manos visibles, seis bloques de cuerpo.
            sleeve=_box('Manga',(1.008,1.008,1.18),(0,0,-.39),'#FFFFFF',pivot)
            _cloth(sleeve,ropa)
        else:
            if ropa == 'cuadros':
                _cloth(limb, ropa)
            _box('Zapato',(1.015,1.035,.25),(0,-.01,-1.88),'#16191C',pivot)
        parts[part]=pivot
    doll=dict(root=root,torso=torso,cabeza=head,miembros=parts,origen=tuple(root.location),rot=rot,
              cara=_decal(head,expresion),expresion=expresion)
    accesorio(head,pelo)
    _cast.append(doll)
    return doll


def cara(persona,expresion):
    if expresion not in EXPRESIONES: raise ValueError('Expresión desconocida')
    materials=persona['cara'].data.materials
    materials.clear(); materials.append(_texture(f'cara_{expresion}.png',True))
    persona['expresion']=expresion


POSES={
    'neutra':{},
    'brazos_arriba':{'brazo_i':(0,160,0),'brazo_d':(0,-160,0)},  # sobre Y: suben por los lados
    'agacharse':{'pierna_i':(0,35,0),'pierna_d':(0,-35,0),'brazo_i':(-55,0,0),'brazo_d':(-55,0,0)},
    'correr_a':{'pierna_i':(38,0,0),'pierna_d':(-38,0,0),'brazo_i':(-48,0,0),'brazo_d':(48,0,0)},
    'correr_b':{'pierna_i':(-38,0,0),'pierna_d':(38,0,0),'brazo_i':(48,0,0),'brazo_d':(-48,0,0)},
    'tumbarse':{},
    'sostener':{'brazo_i':(-78,0,0),'brazo_d':(-78,0,0)},
    'abrazar':{'brazo_i':(-50,0,35),'brazo_d':(-50,0,-35)},
    'senalar':{'brazo_d':(-90,0,0)},
}


def ease_out(t):
    return 1-(1-max(0,min(1,t)))**3


def _keys(obj,prop,start_value,end_value,start_frame,frames):
    for j in range(frames+1):
        v=tuple(a+(b-a)*ease_out(j/frames) for a,b in zip(start_value,end_value)) if frames else end_value
        setattr(obj,prop,v); obj.keyframe_insert(data_path=prop,frame=start_frame+j)
    base._set_interp(obj,'LINEAR')


def pose(persona,nombre,u=0,cuadros=4,altura_mueble=0,brazos=None):
    """Transición horneada ease-out de 3–6 cuadros, 0 para una pose inicial.

    `tumbarse` deja el cuerpo boca arriba y la cabeza hacia +Y (con rot=90, hacia -X). `brazos` toma los
    brazos de otra pose: pose(p,'tumbarse',brazos='abrazar') duerme abrazando lo que tenga en el pecho.
    """
    if nombre not in POSES or brazos not in (None,*POSES): raise ValueError(f'Pose desconocida: {nombre}, {brazos}')
    if cuadros not in (0,3,4,5,6): raise ValueError('Usa 0 o 3–6 cuadros de transición')
    start=f(u)
    if start+cuadros>f(1): raise ValueError('La transición excede el plano')
    bpy.context.scene.frame_set(start)
    for key,obj in persona['miembros'].items():
        origen=POSES[brazos] if brazos and 'brazo' in key else POSES[nombre]
        target=tuple(math.radians(x) for x in origen.get(key,(0,0,0)))
        _keys(obj,'rotation_euler',tuple(obj.rotation_euler),target,start,cuadros)
    head = persona['cabeza']
    _keys(head, 'location', tuple(head.location), (0, -.1 if nombre == 'tumbarse' else 0, 2.6), start, cuadros)
    root=persona['root']; target=list(persona['origen'])
    if nombre=='agacharse': target[2]-=.35
    if nombre=='tumbarse': target[2]=altura_mueble+.525
    _keys(root,'location',tuple(root.location),target,start,cuadros)
    rotation=(-math.pi/2 if nombre=='tumbarse' else 0,0,math.radians(persona['rot']))
    _keys(root,'rotation_euler',tuple(root.rotation_euler),rotation,start,cuadros)


def saltar(persona,u0=.1,u1=.85,altura=1.4,desplazamiento=(0,0,0)):
    """Salta en el sitio o, con `desplazamiento`, cae en otro punto: (0,3,1.4) lo sube al sofá que tiene detrás."""
    first,last=f(u0),f(u1)
    if last-first<6: raise ValueError('El salto necesita al menos 6 cuadros')
    root=persona['root']; origin=persona['origen']
    for frame in range(first,last+1):
        t=(frame-first)/(last-first)
        root.location=tuple(origin[i]+desplazamiento[i]*t+(4*altura*t*(1-t) if i==2 else 0) for i in range(3))
        root.keyframe_insert('location',frame=frame)
    base._set_interp(root,'LINEAR')


def correr(persona,desplazamiento=(0,-2,0),paso=6,brazos=None):
    """Alterna piernas y brazos mientras avanza; `brazos='sostener'` corre con algo en las manos."""
    if paso not in (3,4,5,6): raise ValueError('Paso de carrera: 3–6 cuadros')
    if brazos: pose(persona,brazos,cuadros=0)
    for i,frame in enumerate(range(f(0),f(1)-paso+1,paso)):
        pose(persona,'correr_a' if i%2==0 else 'correr_b',
             (frame-f(0))/(f(1)-f(0)),cuadros=paso,brazos=brazos)
    root=persona['root']; origin=persona['origen']
    # Sustituye las claves de posición creadas por pose con desplazamiento lineal.
    for frame in range(f(0),f(1)+1):
        t=(frame-f(0))/max(1,f(1)-f(0))
        root.location=tuple(origin[i]+desplazamiento[i]*t for i in range(3))
        root.keyframe_insert('location',frame=frame)
    base._set_interp(root,'LINEAR')


def camara(desde=(3,-5,3),mira=(0,0,3),lente=21,push=0,golpe=.3,cuadros=4):
    if not 18<=lente<=24: raise ValueError('Lente Roblox: 18–24 mm')
    if not 0<=push<1: raise ValueError('push debe estar entre 0 y 1, sin incluir 1')
    cam=base.camara(desde,mira,lente)
    cam.animation_data_clear(); cam.data.animation_data_clear()
    cam.data.type='PERSP'; cam.data.dof.use_dof=False
    if push:
        if cuadros not in (3,4,5,6) or f(golpe)+cuadros>f(1): raise ValueError('Push de 3–6 cuadros dentro del plano')
        cam.keyframe_insert('location',frame=f(0))
        target=Vector(mira); end=target+(Vector(desde)-target)*(1-push)
        _keys(cam,'location',desde,tuple(end),f(golpe),cuadros)
    return cam


def reaccion(persona,push=.15):
    bpy.context.view_layer.update()
    center=persona['cabeza'].matrix_world.translation
    # Cámara acompaña la orientación de la cara, incluso tumbada.
    direction=persona['cabeza'].matrix_world.to_quaternion() @ Vector((0,-1,0))
    return camara(tuple(center+direction*1.35),tuple(center),18,push)


def _light(name,kind,loc,energy,color,size=6):
    data=bpy.data.lights.new(name,kind); data.energy=energy; data.color=base.hexa(color)[:3]
    if kind=='AREA': data.shape='DISK'; data.size=size
    obj=bpy.data.objects.new(name,data); bpy.context.collection.objects.link(obj); obj.location=loc
    obj.rotation_euler=(Vector((0,1,1))-obj.location).to_track_quat('-Z','Y').to_euler()
    return obj


def _room(patio=False):
    base.fondo('#B6DAF6',.65)
    _light('Techo cálido','AREA',(0,1,9),1800,'#FFF0D5',9)
    _light('Relleno cámara','AREA',(0,-9,6),1100,'#FFF8ED',8)
    _light('Ventana','AREA',(-7,3,6),1500,'#FFF6DF',5)
    if patio:
        _box('Césped',(24,24,.2),(0,0,-.15),'#57AC3D')
        for x in range(-10,11,2): _box('Valla',(.14,.2,3),(x,8,1.5),'#EFD9AE')
        for z in (1,2): _box('Travesaño',(22,.18,.15),(0,8,z),'#F3DCB4')
    else:
        wood=material('#B97E3E',rugosidad=.18,nombre='Parquet brillante')
        nodes,links=wood.node_tree.nodes,wood.node_tree.links
        coord=nodes.new('ShaderNodeTexCoord'); mapping=nodes.new('ShaderNodeVectorMath'); mapping.operation='MULTIPLY'
        mapping.inputs[1].default_value=(1,30,4); links.new(coord.outputs['Generated'],mapping.inputs[0])
        noise=nodes.new('ShaderNodeTexNoise'); noise.inputs['Scale'].default_value=8
        links.new(mapping.outputs[0],noise.inputs['Vector'])
        ramp=nodes.new('ShaderNodeValToRGB'); ramp.color_ramp.elements[0].color=base.hexa('#9A5E2F')
        ramp.color_ramp.elements[1].color=base.hexa('#E7B869')
        links.new(noise.outputs['Fac'],ramp.inputs[0]); links.new(ramp.outputs['Color'],nodes.get('Principled BSDF').inputs['Base Color'])
        for x in range(-10,10,2):
            for y in range(-10,10,4): _box('Parquet',(1.985,3.985,.15),(x+1,y+2,-.075),wood)
        _box('Pared fondo',(20,.25,9),(0,9,4.5),'#C69450')
        _box('Pared lateral',(.25,20,9),(-10,0,4.5),'#D9B06C')
        _box('Rodapié',(20,.3,.18),(0,8.8,.12),'#FFF1D6')
        ventana((-5,8.7,4.7)); ventana((5,8.7,4.7))
        cilindro('Lámpara techo',1.2,.25,(0,1,8.4),'#FFE9BA',lados=32)
        cilindro('Cable lámpara',.04,.6,(0,1,8.8),'#554737',lados=12)
    return {}


def ventana(loc):
    x,y,z=loc
    _box('Cielo ventana',(3.6,.12,3.8),(x,y,z),material('#65B8ED',brillo=.4))
    for dx in (-1,1):
        _box('Tronco',(.16,.15,1.9),(x+dx,y-.10,z-.8),'#84542C')
        crown=base.esfera('Árbol',.8,(x+dx,y-.18,z+.15),'#3C9C39',sub=2); crown.scale.y=.2
    for dx in (-1.9,0,1.9): _box('Marco vertical',(.12,.25,4.1),(x+dx,y-.3,z),'#FCF5DF')
    for dz in (-2,0,2): _box('Marco horizontal',(3.9,.25,.12),(x,y-.3,z+dz),'#FCF5DF')


def alfombra(loc=(0,0,.03)):
    for radius,col,offset in ((3.7,'#D6322B',0),(3.25,'#FFF6E5',.008),(2.97,'#D6322B',.016),
                              (1.7,'#FFF6E5',.024),(1.45,'#D6322B',.032)):
        cilindro('Alfombra anillos',radius,.025,(loc[0],loc[1],loc[2]+offset),col,lados=96)


def libreria(loc=(6,5,0)):
    x,y,z=loc
    for dx in (-3,3): _box('Librería lateral',(.22,1.2,5),(x+dx,y,z+2.5),'#AF8458')
    _box('Librería fondo',(6.2,.12,5),(x,y+.55,z+2.5),'#6C5037')
    rng=random.Random(203)
    colors=['#E83731','#2963C2','#F6D336','#419B52','#853EAE']
    for level in range(5):
        h=z+.12+level*1.12
        _box('Estante',(6.3,1.25,.16),(x,y,h),'#B88C61')
        if level<4:
            for j in range(21): _box('Libro',(.22,.8,rng.uniform(.65,.9)),(x-2.8+j*.27,y-.1,h+.52),colors[j%5])
    return z+4.68


def sofa(loc=(-5,3,0)):
    x,y,z=loc
    _box('Sofá base',(6,2.1,.8),(x,y,z+.7),'#C8222B',bevel=.15)
    _box('Sofá respaldo',(6,.6,2.3),(x,y+.8,z+1.8),'#D92C32',bevel=.15)
    for dx in (-2.8,2.8): _box('Sofá brazo',(.55,2.3,1.5),(x+dx,y,z+1.4),'#B61D29',bevel=.12)
    for dx in (-1.8,0,1.8): _box('Cojín',(1.7,1.7,.3),(x+dx,y-.1,z+1.25),'#EE4140',bevel=.12)
    return z+1.4


def barbero(loc=(5,-2,0)):
    x,y,z=loc
    metal=material('#ADB8C0',rugosidad=.16)
    metal.node_tree.nodes.get('Principled BSDF').inputs['Metallic'].default_value=.8
    cilindro('Base barbero',1.2,.2,(x,y,z+.1),metal,lados=48)
    cilindro('Hidráulico',.23,1.2,(x,y,z+.7),metal,lados=24)
    _box('Asiento barbero',(2.2,1.8,.4),(x,y,z+1.5),'#202127',bevel=.12)
    _box('Respaldo barbero',(2.2,.45,2.2),(x,y+.65,z+2.6),'#26282C',bevel=.15)
    for dx in (-1.2,1.2): _box('Brazo barbero',(.2,1.8,.15),(x+dx,y,z+2),metal)
    _box('Reposapiés',(1.8,.8,.12),(x,y-1.2,z+.7),metal)


def peluda(loc=(-5,-3,0)):
    x,y,z=loc
    _box('Alfombra blanca',(4,3,.08),(x,y,z+.04),'#FFFAE8')
    rng=random.Random(91)
    # Una malla con mechones cruzados; evita miles de objetos y partículas.
    verts,faces=[],[]
    for _ in range(1000):
        px,py=x+rng.uniform(-2,2),y+rng.uniform(-1.5,1.5); h=rng.uniform(.04,.13)
        n=len(verts); verts.extend([(px-.025,py,z+.07),(px+.025,py,z+.07),(px+.02,py+.02,z+.07+h)])
        faces.append((n,n+1,n+2))
    mesh=bpy.data.meshes.new('Mechones'); mesh.from_pydata(verts,[],faces); mesh.update()
    obj=bpy.data.objects.new('Alfombra peluda',mesh); bpy.context.collection.objects.link(obj)
    obj.data.materials.append(material('#FFFBEF'))


def sala():
    _room(); alfombra(); sofa(); height=libreria(); barbero(); peluda()
    return {'sofa':(-5,2.6,1.4),'libreria':(6,5,height),'barbero':(5,-2,1.7)}   # en el sofá, delante del respaldo


def dormitorio():
    _room(); peluda((0,0,0))
    _box('Cama marco',(5,6,.6),(0,4,.7),'#7B5135')
    _box('Colchón',(4.8,5.8,.6),(0,4,1.3),'#F8EED5',bevel=.16)
    _box('Manta',(4.85,3.8,.15),(0,3,1.65),'#5D4FC8',bevel=.08)
    for x in (-1.2,1.2): _box('Almohada',(2,1.2,.35),(x,6,1.75),'#FFFDF2',bevel=.15)
    _box('Mesita',(1.6,1.5,1.7),(4,5,.85),'#B48249')
    return {'cama':(0,4,1.82),'almohada':(-1.2,6,1.93)}


def cocina():
    _room()
    for x in (-5,-2,1,4):
        _box('Mueble cocina',(2.9,2.2,2.4),(x,6,1.2),'#3A9FA5')
        _box('Encimera',(3,2.3,.18),(x,6,2.5),'#FFF4DA')
        _box('Tirador',(.65,.12,.1),(x,4.85,1.9),'#D6DBDD')
    _box('Frigorífico',(2.6,2.3,5.5),(7,5,2.75),'#F3F1E8',bevel=.1)
    for x in (-2.6,-1.4):
        for y in (5.5,6.4): cilindro('Hornillo',.42,.04,(x,y,2.62),'#282A30',lados=32)
    _box('Mesa',(5,3,.25),(0,0,2.4),'#A9743A')   # más oscura que la piel, para que no se confundan
    for x in (-2,2):
        for y in (-1,1): _box('Pata mesa',(.18,.18,2.3),(x,y,1.15),'#7D502C')
    return {'mesa':(0,0,2.53),'hornillo':(-2,5.95,2.64)}


def patio():
    _room(True)
    _box('Camino',(3,18,.08),(0,0,0),'#DCC399')
    for x,y in ((-6,4),(6,5),(-7,-4)):
        cilindro('Tronco',.35,4,(x,y,2),'#8A582E',lados=12)
        base.esfera('Copa',2.2,(x,y,4.5),'#3D932D',sub=2)
    return {'sofa':(8.2,.6,sofa((8.2,1,0)))}   # a un lado: en el centro atravesaba a quien pasa por el camino


def router(persona=None,loc=(0,0,0),luz='#38EA67',senal=0,aplastado=False,pecho=False):
    """Router original. Con persona va derecho en sus manos (pose `sostener`) o, con pecho=True, contra el pecho
    (pose `abrazar`). Sin persona queda suelto y apoyado en `loc`. `senal` dibuja de 0 a 3 ondas encima."""
    if not 0<=senal<=3: raise ValueError('senal: de 0 a 3 ondas')
    alto=.22 if aplastado else .46
    body=_box('Router',(2,.95,alto),(0,0,0),'#5D6B82',bevel=.06)
    if persona and pecho:
        _local(body,persona['root'],(0,-1,.42))
    elif persona:
        # Contrapesa el giro del brazo: las luces miran al frente y las antenas, hacia arriba.
        _local(body,persona['miembros']['brazo_d'],(-1.5,.12,-1.62))
        body.rotation_euler[0]=math.radians(-POSES['sostener']['brazo_d'][0])
    else:
        body.location=(loc[0],loc[1],loc[2]+alto/2)
    for side in (-1,1):
        antenna=cilindro('Antena',.06,1.1,(0,0,0),'#15171C',lados=16)
        lean=math.radians(side*(62 if aplastado and not pecho else 8))   # contra el pecho, dobladas atraviesan los brazos
        _local(antenna,body,(side*.72+.55*math.sin(lean),.3,alto/2+.55*math.cos(lean)))
        antenna.rotation_euler[1]=lean
    glow=material(luz,brillo=2.5,nombre='Luz router')
    for x in (-.66,-.33,0,.33): _box('LED router',(.18,.04,.12),(x,-.48,0),glow,body)
    base_z,frente=(alto/2+.12,-.3) if pecho else (alto/2+1,.3)   # en el pecho, las ondas no tapan la cara
    for i in range(senal):
        radius=.42+.34*i
        arc=[(radius*math.sin(a),0,radius*math.cos(a)) for a in (math.radians(-48+96*k/16) for k in range(17))]
        wave=base.tubo('Onda',arc,.07,luz,brillo=2.5,lados=10); _local(wave,body,(0,frente,base_z))
    return body


def fuego(loc=(0,0,0),radio=.8):
    """Llamas de cocina: un anillo de lenguas naranjas con el corazón amarillo por fuera, apoyado en `loc`."""
    cilindro('Brasa',radio,.05,loc,material('#FF4A0A',brillo=1.6,nombre='Brasa'),lados=40)
    naranja=material('#FF5A12',brillo=1.3,nombre='Llama naranja'); amarillo=material('#FFD23F',brillo=2,nombre='Llama amarilla')
    for i in range(12):
        a=2*math.pi*i/12; alto=(.82,.5,.66)[i%3]; ladeo=(.22,-.16,.1,-.24)[i%4]
        # El amarillo asoma por delante del naranja: dentro de él, que es opaco, no se vería nunca.
        for r,h,mat,fuera in ((.2,alto,naranja,0),(.12,alto*.6,amarillo,.13)):
            lengua=base.cono('Llama',r,h,(loc[0]+(radio+fuera)*math.cos(a),loc[1]+(radio+fuera)*math.sin(a),loc[2]+h/2),mat,lados=12)
            lengua.rotation_euler=(-ladeo*math.sin(a),ladeo*math.cos(a),0)


def revisar_personajes(tolerancia=.015):
    """Comprueba pivotes y dimensiones, sin falsos avisos por manos o pelo."""
    errors=[]
    for p in _cast:
        for name,obj in p['miembros'].items():
            expected_z=1.8 if 'brazo' in name else 0
            if obj.parent is not p['root'] or abs(obj.location.z-expected_z)>tolerancia:
                errors.append(f"{p['root'].name}: pivote desplazado {name}")
        if p['cabeza'].parent is not p['root']:
            errors.append(f"{p['root'].name}: cabeza sin raíz")
    return errors
