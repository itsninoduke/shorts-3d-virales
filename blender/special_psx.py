"""Rayos X ilustrativos, micro-mundos, instrumentos e iconos PSX propios."""
import math
import random

import bpy
try:
    from . import kit_lowpoly as kit
    from .cast_psx import personaje, bones, attach
except ImportError:
    import kit_lowpoly as kit
    from cast_psx import personaje, bones, attach


def group(name,objects,loc=(0,0,0)):
    root=kit.vacio(name)
    for obj in objects:
        kit.emparentar(obj,root)
    root.location=loc
    return root


def ellipsoid(name,center,scale,color,sub=2,**kw):
    obj=kit.esfera(name,1,center,color,sub=sub,**kw); obj.scale=scale
    return obj


def rayos_x(loc=(0,0,0),columna_verde=False,character=None,columna_roja=False):
    """Anatomía esquemática para visualización; no es un modelo clínico."""
    actor=personaje(character=character)
    shell=kit.material("#D8442A",brillo=.55,alfa=.55,nombre="Cuerpo_transparente_PSX")
    for i in range(len(actor.mesh.data.materials)):
        actor.mesh.data.materials[i]=shell
    parts=[]
    for name,(a,b,_) in bones().items():
        if name in ("root","head","spine","chest","hips"):
            continue
        obj=kit.barra("Hueso_"+name,a,b,.03,"#E8E2C0",lados=8)
        parts.append((obj,name))
    parts.append((ellipsoid("Craneo",(0,0,1.63),(.079,.084,.102),"#E8E2C0"),"head"))
    parts.append((ellipsoid("Pelvis",(0,0,.94),(.135,.065,.075),"#E8E2C0"),"hips"))
    for i in range(16):
        z=1.0+i*.03
        resaltada=columna_verde or columna_roja
        color="#69DC4D" if columna_verde else "#FF3326" if columna_roja else "#E8E2C0"
        obj=ellipsoid("Vertebra",(0,.025,z),((.06 if columna_verde else .045) if (columna_roja or columna_verde) else .04,(.06 if columna_verde else .045) if (columna_roja or columna_verde) else .04,.03 if (columna_roja or columna_verde) else .024),color,sub=1,brillo=1.6 if columna_roja else 3.0 if columna_verde else 0)
        parts.append((obj,"spine" if z<1.29 else "chest"))
        if resaltada:
            halo=kit.material(color,brillo=.8,alfa=.08,nombre="Halo_columna_PSX")
            glow=ellipsoid("Halo_vertebra",(0,.025,z),(.047,.047,.033),halo,sub=1)
            parts.append((glow,"spine" if z<1.29 else "chest"))
    if columna_roja:                       # W56: columna resaltada (barra roja que se ve a través de las costillas)
        for name,(za,zb,bone) in {"b1":(1.0,1.29,"spine"),"b2":(1.29,1.52,"chest")}.items():
            bar=kit.barra("Columna_roja_"+name,(0,-.05,za),(0,-.05,zb),.032,"#FF2A1E",lados=8,brillo=1.8)
            parts.append((bar,bone))
    for i in range(7):
        z=1.15+i*.04; width=.17-abs(i-4)*.012
        for side in (-1,1):
            points=[(0,.02,z+.015),(side*width*.7,.07,z),
                    (side*width,-.01,z-.015),(side*width*.6,-.085,z-.025),(0,-.095,z-.02)]
            # Segmentos de malla, deformables por el mismo rig.
            for a,b in zip(points,points[1:]):
                obj=kit.barra("Costilla",a,b,.017,"#E8E2C0",lados=6)
                parts.append((obj,"chest" if z>1.28 else "spine"))
    for x in (-.075,.075):
        parts.append((ellipsoid("Pulmon",(x,-.02,1.32),(.055,.052,.102),"#AD6565"),"chest"))
    parts.append((ellipsoid("Corazon",(.035,-.081,1.25),(.041,.035,.052),"#8E3033"),"chest"))
    parts.append((ellipsoid("Higado",(-.05,-.02,1.13),(.087,.052,.043),"#7A4941"),"spine"))
    for i in range(5):
        parts.append((ellipsoid("Intestino",((i%2)*.025,-.035,1.02+i*.021),(.069,.037,.015),"#A27862",sub=1),"hips"))
    for obj,bone in parts:
        attach(obj,actor.rig,[bone]*len(obj.data.vertices))
    actor.rig.location=loc
    return actor


def micro_mundo(objeto="nervio",paleta="rojo"):
    kit.fondo_agua(paleta=paleta)
    before=set(bpy.data.objects)
    if objeto=="pesa":
        kit.esfera("Pesa",.65,(0,0,1.3),"#474E55",sub=2)
        kit.toro("Asa",.26,.065,(0,0,2.0),"#474E55",rot=(90,0,0))
    elif objeto=="nervio":
        kit.barra("Nervio",(0,0,-.2),(0,0,3.2),.11,"#D4C94B",lados=9)
        for i in range(7):
            orb=kit.esfera("Senal",.075,((i%2-.5)*.10,-.12,.15+i*.40),"#D8DDD3",sub=1,brillo=.3)
            kit.clave(orb,"location",tuple(orb.location),0,"LINEAR")
            kit.clave(orb,"location",(orb.location.x,orb.location.y,orb.location.z+.3),1,"LINEAR")
    elif objeto=="pulga":
        ellipsoid("Abdomen",(0,0,1.5),(.62,.29,.38),"#956232")
        for i in range(5):
            kit.toro("Segmento",.32,.04,(-.3+i*.16,0,1.5),"#AD7D4B",rot=(0,90,0))
        for side in (-1,1):
            for i in range(3):
                a=(-.3+i*.3,side*.20,1.35); b=(a[0]-.2,side*.55,.95); c=(a[0]+.1,side*.7,.65)
                kit.barra("Pata_pulga",a,b,.035,"#B18D4E"); kit.barra("Pata_pulga",b,c,.025,"#B18D4E")
    elif objeto=="globulo":
        cell=kit.toro("Globulo",.48,.21,(0,0,1.5),"#AE2F38",rot=(70,10,0))
        cell.scale.z=.48
    else:
        raise ValueError(f"Micro-mundo desconocido: {objeto}")
    return group("Micro_"+objeto,set(bpy.data.objects)-before)


def objeto_dato(tipo="reloj",vueltas=1.):
    if tipo not in ("reloj","cronometro","bascula"):
        raise ValueError(f"Instrumento desconocido: {tipo}")
    kit.fondo_agua(paleta="azul")
    before=set(bpy.data.objects)
    center=(0,0,1.5)
    radius=.88 if tipo!="bascula" else .60
    if tipo=="bascula":
        kit.caja("Base_bascula",(2.,.60,.20),(0,0,.55),"#B8BDB3")
        kit.caja("Soporte_bascula",(.13,.18,.8),(0,.15,.9),"#7A8787")
    kit.cilindro("Borde",radius+.07,.12,center,"#303C45",rot=(90,0,0),lados=32)
    kit.cilindro("Esfera",radius,.025,(0,-.078,1.5),"#3C4248" if tipo=="reloj" else "#F4F4F0",rot=(90,0,0),lados=32)
    for i in range(12):
        angle=i*math.tau/12
        a=(math.sin(angle)*radius*.85,-.10,1.5+math.cos(angle)*radius*.85)
        b=(math.sin(angle)*radius*.95,-.10,1.5+math.cos(angle)*radius*.95)
        kit.barra("Marca",a,b,.012,"#27323A",lados=4)
    if tipo=="cronometro":
        kit.toro("Anilla",.18,.045,(0,0,2.61),"#6A7479",rot=(90,0,0))
        kit.caja("Boton",(.25,.18,.12),(0,0,2.49),"#7C8586")
    needles=[]
    for length,width,color,turn in ((.76,.014,"#B72E30",vueltas),(.55,.024,"#27343B",vueltas/12)):
        if tipo=="bascula" and needles:
            break
        pivot=kit.vacio("Aguja_pivote",(0,-.14,1.5))
        needle=kit.barra("Aguja",(0,-.14,1.5),(0,-.14,1.5+radius*length),width,color,lados=4)
        kit.emparentar(needle,pivot)
        kit.clave(pivot,"rotation_euler",(0,0,0),0,"LINEAR")
        kit.clave(pivot,"rotation_euler",(0,turn*math.tau,0),1,"LINEAR")
        needles.append(pivot)
    # Solo las raíces, para no deshacer la jerarquía de las agujas.
    objects=set(bpy.data.objects)-before
    return group("Dato_"+tipo,[o for o in objects if o.parent not in objects])


def flat_mesh(name,points,color,depth=.06):
    vertices=[(x,y,z) for y in (-depth/2,depth/2) for x,z in points]
    n=len(points)
    faces=[tuple(range(n-1,-1,-1)),tuple(range(n,n*2))]
    faces += [(i,(i+1)%n,(i+1)%n+n,i+n) for i in range(n)]
    mesh=bpy.data.meshes.new(name); mesh.from_pydata(vertices,[],faces); mesh.update()
    obj=bpy.data.objects.new(name,mesh); bpy.context.collection.objects.link(obj)
    kit.pintar(obj,color)
    return obj


def icono(tipo="flecha",loc=(0,0,0),overlay=False):
    before=set(bpy.data.objects)
    if tipo=="flecha":
        flat_mesh("Flecha",[(-.09,.45),(.09,.45),(.09,.05),(.24,.05),(0,-.25),(-.24,.05),(-.09,.05)],"#DCDD36")
    elif tipo=="estrella":
        points=[(math.sin(i*math.pi/5)*(.30 if i%2==0 else .13),
                 math.cos(i*math.pi/5)*(.30 if i%2==0 else .13)) for i in range(10)]
        flat_mesh("Estrella",points,"#E0D84E")
    elif tipo=="precio":
        kit.caja("Etiqueta",(.9,.07,.35),(0,0,0),"#91BB45")
        kit.texto("$$$$",(-.38,-.05,-.10),tam=.26,color="#25351C")
    elif tipo=="martillo":
        kit.barra("Mango",(0,0,-.4),(0,0,.25),.045,"#8B673D")
        kit.caja("Cabeza_martillo",(.40,.18,.20),(0,0,.25),"#788084")
    else:
        raise ValueError(f"Icono desconocido: {tipo}")
    root=group("Icono_"+tipo,set(bpy.data.objects)-before,loc)
    if overlay:
        cam=bpy.context.scene.camera
        root.parent=cam
        # loc=(x,y,profundidad) normalizada para el encuadre vertical.
        x,y,depth=loc
        if depth<=0:
            raise ValueError("La profundidad del icono debe ser positiva")
        h=2*depth*math.tan(cam.data.angle_y/2)
        ratio=bpy.context.scene.render.resolution_x/bpy.context.scene.render.resolution_y
        root.location=((x-.5)*h*ratio,(.5-y)*h,-depth)
        root.rotation_euler=(-math.pi/2,0,0)
        root.scale=(h*.18,)*3
    return root


def impacto(loc=(0,0,0),seed=17):
    rng=random.Random(seed)
    pieces=[]
    for i in range(9):
        angle=i*math.tau/9
        points=[(loc[0]+math.cos(angle+.09*j)*j*.16,
                 loc[1]+math.sin(angle+.09*j)*j*.16,loc[2]+.009) for j in range(5)]
        for a,b in zip(points,points[1:]):
            pieces.append(kit.barra("Grieta",a,b,.012,"#292822",lados=4))
    for i in range(12):
        angle=rng.random()*math.tau; distance=rng.uniform(.3,.9)
        obj=kit.esfera("Escombro",rng.uniform(.04,.13),loc,"#786A48",sub=1)
        for u in (0,.25,.5,.75,1.):
            position=(loc[0]+math.cos(angle)*distance*u,loc[1]+math.sin(angle)*distance*u,
                      loc[2]+.06+4*u*(1-u)*rng.uniform(.4,.6))
            kit.clave(obj,"location",position,u,"LINEAR")
            kit.clave(obj,"rotation_euler",(u*2,u*3,u),u,"LINEAR")
        pieces.append(obj)
    return pieces
