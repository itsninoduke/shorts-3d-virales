"""Ocho sets PSX propios. Texturas periódicas ≤512 px y muestreo Closest."""
import math
from pathlib import Path

import bpy
try:
    from . import kit_lowpoly as kit
    from .cast_psx import personaje
except ImportError:
    import kit_lowpoly as kit
    from cast_psx import personaje

TEXTURES = ("papel", "madera", "ajedrez", "cesped", "cemento", "nubes", "papel_durazno", "papel_menta", "papel_amarillo", "adoquin")
PAPELES = {"papel_durazno": ((.95,.74,.6),(.86,.62,.47)), "papel_menta": ((.62,.86,.76),(.48,.74,.63)),
           "papel_amarillo": ((.96,.91,.55),(.86,.8,.4))}


def texture_pixel(kind,x,y,size=128):
    """Periódico en ambos ejes, también en el primer/último píxel."""
    x,y=x%(size-1),y%(size-1)
    u,v=x/(size-1),y/(size-1)
    grain=((x*73+y*151+x*y*19)%31)/255
    if kind=="papel":
        # Roseta geométrica original, repetida en cuatro cuadrantes.
        a,b=(u*4)%1-.5,(v*4)%1-.5
        r=math.hypot(a,b); angle=math.atan2(b,a)
        motif=abs(r-(.23+.055*math.cos(6*angle)))<.025 or (abs(a)<.012 and abs(b)<.39)
        return (.57,.54,.67) if not motif else (.71,.68,.79)
    if kind in PAPELES:
        a,b=(u*4)%1-.5,(v*4)%1-.5
        r=math.hypot(a,b); angle=math.atan2(b,a)
        motif=abs(r-(.23+.055*math.cos(6*angle)))<.03 or (abs(a)<.014 and abs(b)<.39)
        return PAPELES[kind][1] if motif else PAPELES[kind][0]
    if kind=="madera":
        seam=(int(y)%32<2 or (int(x)+(int(y)//32)*37)%64<2)
        wave=.035*math.sin(2*math.pi*(12*u+2*math.sin(2*math.pi*v)))
        return (.24,.16,.09) if seam else (.44+wave+grain,.31+wave,.18+wave)
    if kind=="adoquin":                      # W56: plaza de adoquines marrones, como el original
        c=(.42,.30,.20) if (int(u*4)+int(v*4))%2 else (.62,.47,.32)
        return (c[0]+grain,c[1]+grain,c[2]+grain)
    if kind=="ajedrez":
        c=.28 if (int(u*4)+int(v*4))%2 else .61
        return (c+grain,c+grain,c+grain)
    if kind=="cesped":
        return (.18+grain,.34+grain+.03*math.sin(2*math.pi*u),.09+grain*.4)
    if kind=="cemento":
        return (.39+grain,.38+grain,.35+grain)
    if kind=="nubes":
        cloud=max(0.,math.sin(2*math.pi*u)+.5*math.cos(4*math.pi*v)+.2*math.sin(6*math.pi*(u+v))-.15)
        cloud=min(1.,cloud)
        return tuple(a*(1-cloud)+.84*cloud for a in (.29,.49,.68))
    raise ValueError(f"Textura desconocida: {kind}")


def texture_material(kind,repeat=3,size=128):
    if kind not in TEXTURES or not 16<=size<=512:
        raise ValueError("Textura desconocida o tamaño fuera de 16–512")
    mat=bpy.data.materials.new("PSX_"+kind); mat.use_nodes=True
    path=Path(__file__).resolve().parents[1]/"recursos/psx/texturas"/(kind+".png")
    if path.is_file():
        image=bpy.data.images.load(str(path),check_existing=True)
        if max(image.size)>512:
            factor=512/max(image.size); image.scale(round(image.size[0]*factor),round(image.size[1]*factor))
    else:
        image=bpy.data.images.new("Tile_"+kind,width=size,height=size)
        image.pixels.foreach_set([c for y in range(size) for x in range(size)
                                  for c in (*texture_pixel(kind,x,y,size),1.)])
        image.pack()
    tree=mat.node_tree
    coord=tree.nodes.new("ShaderNodeTexCoord")
    mapping=tree.nodes.new("ShaderNodeVectorMath"); mapping.operation="MULTIPLY"
    mapping.inputs[1].default_value=(repeat,repeat,repeat)
    tex=tree.nodes.new("ShaderNodeTexImage"); tex.image=image
    tex.interpolation="Closest"; tex.extension="REPEAT"; tex.projection="BOX"
    tree.links.new(coord.outputs["Generated"],mapping.inputs[0])
    tree.links.new(mapping.outputs["Vector"],tex.inputs["Vector"])
    bsdf=tree.nodes["Principled BSDF"]; bsdf.inputs["Roughness"].default_value=.95
    tree.links.new(tex.outputs["Color"],bsdf.inputs["Base Color"])
    return mat


def box(name,size,loc,material):
    return kit.caja(name,size,loc,material)


def kenney_prop(name,loc=(0,0,0),width=1.):
    """Importa un GLB local por nombre exacto; None permite el fallback propio."""
    root=Path(__file__).resolve().parents[1]/"recursos/psx/kenney"
    path=next((p for p in sorted(root.rglob("*.glb")) if p.stem.casefold()==name.casefold()),None)
    if path is None:
        return None
    from mathutils import Vector
    before=set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(path))
    objects=set(bpy.data.objects)-before
    meshes=[o for o in objects if o.type=="MESH"]
    if not meshes:
        raise ValueError(f"El prop Kenney {name} no contiene mallas")
    points=[o.matrix_world@Vector(corner) for o in meshes for corner in o.bound_box]
    low=[min(p[i] for p in points) for i in range(3)]
    high=[max(p[i] for p in points) for i in range(3)]
    factor=width/max(.001,high[0]-low[0])
    parent=kit.vacio("Kenney_"+name)
    for obj in objects:
        if obj.parent not in objects:
            kit.emparentar(obj,parent)
    parent.scale=(factor,)*3
    parent.location=(loc[0]-(low[0]+high[0])/2*factor,
                     loc[1]-(low[1]+high[1])/2*factor,loc[2]-low[2]*factor)
    kit.texturas_psx()
    return parent


def room(floor="madera",wall="papel",alto=7.0):
    floor_mat=texture_material(floor,4)
    wall_mat=texture_material(wall,3)
    objects=[box("Suelo",(7,7,.10),(0,0,-.055),floor_mat),
             box("Pared_fondo",(7,.12,alto),(0,2.4,alto/2),wall_mat),
             box("Pared_lateral",(.12,7,alto),(-3.5,0,alto/2),wall_mat)]
    for x in (-3.43,3.43):
        objects.append(box("Zocalo",(.07,7,.12),(x,0,.06),"#756047"))
    return objects


def picture(x,z,width=.6):
    box("Marco",(width,.065,width*.75),(x,2.30,z),"#826537")
    box("Lienzo",(width*.86,.03,width*.61),(x,2.255,z),"#ACB2B4")
    box("Paisaje_tierra",(width*.86,.012,width*.25),(x,2.232,z-width*.15),"#627349")
    sun=kit.esfera("Paisaje_sol",width*.09,(x+width*.20,2.21,z+width*.12),"#D3B66A",sub=1)
    sun.scale.y=.08


def chair(x,y):
    box("Asiento",(.45,.45,.07),(x,y,.46),"#8C7554")
    box("Respaldo",(.45,.06,.50),(x,y+.20,.74),"#786044")
    for dx in (-.18,.18):
        for dy in (-.18,.18):
            box("Pata_silla",(.045,.045,.45),(x+dx,y+dy,.225),"#70563E")


def sala():
    room()
    sofa=texture_material("madera",2)
    box("Sofa_base",(2.2,.82,.25),(0,1.45,.25),sofa)
    box("Sofa_respaldo",(2.2,.18,.65),(0,1.79,.66),sofa)
    for x in (-.72,0,.72):
        box("Cojin",(.69,.68,.13),(x,1.40,.43),"#7A725C")
    for x in (-1.13,1.13):
        box("Reposabrazos",(.20,.86,.50),(x,1.45,.48),sofa)
    for x,z in ((-1.8,1.7),(.9,2.1)):
        picture(x,z)
    kit.cilindro("Pie_lampara",.035,1.6,(1.7,1.6,.8),"#655C40",lados=8)
    kit.cono("Pantalla",.30,.38,(1.7,1.6,1.70),"#CEC7B1",lados=10)
    box("Mesa_baja",(.95,.65,.09),(-.6,-.8,.41),texture_material("madera",1))


def escalera():
    room("ajedrez")
    wood=texture_material("madera",3)
    for i in range(10):
        y=-1.7+i*.35; height=(i+1)*.18
        box("Peldano",(1.15,.36,height),(.95,y,height/2),wood)
        kit.barra("Balaustre",(.33,y,height),(.33,y,height+.85),.025,"#D7D5C9")
    kit.barra("Pasamanos",(.33,-1.7,1.03),(.33,1.45,2.65),.04,"#6A4533")
    picture(-1.3,1.8)


def consultorio():
    room("ajedrez","cemento")
    box("Camilla",(.85,1.8,.15),(1.65,.5,.73),"#B4C0BA")
    for x in (1.3,2.0):
        for y in (-.2,1.2):
            kit.cilindro("Pata_camilla",.025,.68,(x,y,.34),"#7C8589")
    box("Placa_rayos_x",(.8,.06,1.05),(0.,2.27,1.75),"#172B3B")
    for i in range(10):
        z=1.34+i*.065
        kit.esfera("Vertebra_placa",.022,(0,2.22,z+.1),"#CBCFC7")
        if i>3:
            width=.22-(i-7)**2*.006
            kit.barra("Costilla_placa",(-width,2.22,z+.12),(width,2.22,z+.12),.012,"#CBCFC7")
    box("Armario",(.6,.45,1.4),(1.9,1.7,.7),"#CBD0C8")


def tree(x,y,height=3.):
    kit.cilindro("Tronco",.09,height*.65,(x,y,height*.325),"#66533A",lados=7)
    for dx,dy,dz,r in ((0,0,.76,.54),(-.25,0,.65,.44),(.23,.1,.72,.43)):
        crown=kit.esfera("Copa",height*r,(x+dx,y+dy,height*dz),"#42643B",sub=1)
        crown.scale=(.65,.65,.75)


def car(x,y,color="#426D8D"):
    box("Coche",(1.45,.72,.36),(x,y,.4),color)
    box("Cabina",(.72,.64,.34),(x-.1,y,.72),"#5E7180")
    for dx in (-.48,.48):
        for dy in (-.38,.38):
            kit.cilindro("Rueda",.19,.10,(x+dx,y+dy,.22),"#25282C",rot=(90,0,0),lados=10)


def calle():
    box("Asfalto",(20,12,.10),(0,1,-.05),texture_material("cemento",6))
    for x in (-5,-2.6,0,2.6,5):
        height=5+(int(abs(x)*10)%3)
        box("Edificio",(2.2,1.8,height),(x,4,height/2),"#73766F")
        for col in range(3):
            for row in range(7):
                box("Ventana",(.43,.035,.47),(x+(col-1)*.63,3.08,.7+row*.72),
                    "#BBC4B8" if (col+row)%3 else "#4E6D84")
    for x in (-2.8,2.8):
        kit.cilindro("Farola",.045,3.1,(x,1.5,1.55),"#4D5358")
        kit.esfera("Luz_farola",.19,(x,1.5,3.1),"#CCCBB5",sub=2)
    car(-2,2,"#647A9F"); car(2,2,"#819473")


def jardin():
    box("Cesped",(16,16,.10),(0,0,-.05),texture_material("cesped",8))
    wood=texture_material("madera",1)
    for i in range(41):
        box("Tabla_valla",(.14,.08,1.5),(-4+i*.2,2.4,.75),wood)
    for z in (.35,1.15):
        box("Travesano",(8.2,.07,.10),(0,2.34,z),wood)
    for x,y in ((-2.6,3.6),(2.9,4.2),(-4.2,4.8)):
        tree(x,y)
    cielo(suelo=False)


def nube(x,y,z,s=1.0):
    """Nube low-poly con volumen: racimo de esferas facetadas y panza gris azulada (no una elipse plana)."""
    for dx,dy,dz,r in ((0,0,0,1.0),(-1.15,.15,-.12,.78),(1.2,-.05,-.08,.84),(.35,-.2,.6,.72),(-.55,.05,.52,.62),
                       (1.95,.1,-.28,.5),(-1.95,.1,-.28,.52),(.9,.25,.45,.5)):
        c=kit.esfera("Nube",r*s,(x+dx*s,y+dy*s,z+dz*s),"#F4F7F9",sub=2)
        c.scale=(1.0,.82,.86)
    pan=kit.esfera("Nube_panza",1.0*s,(x,y+.05*s,z-.5*s),"#C4D0DC",sub=2)
    pan.scale=(2.0,.9,.36)


def cielo(suelo=False):
    # Fondo geométrico: ajustes_psx puede sustituir el World sin borrar el cielo.
    # v2: pantalla enorme (sin bordes blancos al mirar arriba/abajo) + nubes grandes por todo el encuadre
    sky=box("Cielo",(200,.2,150),(0,45,30),texture_material("nubes",6))
    sky2=box("Cielo_alto",(200,150,.2),(0,45,70),texture_material("nubes",6))
    sky3=box("Cielo_bajo",(200,150,.2),(0,45,-30),texture_material("nubes",6))
    for i in range(13):
        nube(-32+i*5.4,13+(i%4)*4.5,1.5+(i%5)*3.4,1.1+(i%3)*.35)
    if suelo:
        box("Azotea",(5,5,.2),(0,0,-.1),texture_material("cemento"))
    return sky


def comedor(familia=True):
    room()
    box("Mesa",(2.0,1.0,.10),(0,.7,.76),texture_material("madera",2))
    for x in (-.85,.85):
        for y in (.3,1.1):
            box("Pata_mesa",(.07,.07,.72),(x,y,.36),"#6F5135")
    for x in (-.65,.65):
        for y in (-.15,1.55):
            chair(x,y)
    for x in (-.6,.6):
        for y in (.45,.95):
            kit.cilindro("Plato",.14,.015,(x,y,.825),"#D0CDBB",lados=16)
    if familia:
        for role,loc,rot in (("mujer",(-.65,1.55,0),0),("anciano",(.65,1.55,0),0),
                             ("nino",(-.65,-.15,0),180),("amigo",(.65,-.15,0),180)):
            actor=personaje(role,loc=loc,rot=rot)
            actor.pose("sentado")
            actor.rig.location.z=-.40*(ROLES_HEIGHT(role)/1.76)
    picture(-1.6,1.7)


def ROLES_HEIGHT(role):
    return {"mujer":1.65,"anciano":1.68,"nino":1.24,"amigo":1.77}[role]


def aeropuerto():
    box("Pista",(30,50,.12),(0,8,-.06),texture_material("cemento",8))
    for y in range(-8,25,3):
        box("Marca_pista",(.12,1.4,.012),(0,y,.015),"#C6C7BE")
    box("Terminal",(12,3,3),(0,15,1.5),"#949E9E")
    for x in range(-5,6):
        box("Ventanal",(.75,.04,1.7),(x,13.47,1.5),"#4E6B78")
    body=kit.esfera("Fuselaje",1,(3,6,1.2),"#CDD0CA",sub=2); body.scale=(.48,3.,.48)
    box("Alas",(6,1.0,.09),(3,6,1.15),"#BEC2BE")
    box("Cola",(.1,.8,1.1),(3,8.4,1.6),"#496B8B")
    cielo()


SETS={"sala":sala,"escalera":escalera,"consultorio":consultorio,"calle":calle,
      "jardin":jardin,"cielo":cielo,"comedor":comedor,"aeropuerto":aeropuerto}
CAMERAS={
    "medium": ((0,-1.85,1.35),(0,0,1.25),50),
    "feet": ((0,-.65,.10),(0,0,.27),32),
    "extreme_close": ((0,-.48,1.63),(0,0,1.63),60),
    "top": ((0,-.001,5),(0,0,.6),35),
    "wide": ((3,-6,3.1),(0,.6,1.1),35),
}


def camera(name="medium",target=(0,0,0),height=1.76):
    loc,look,lens=CAMERAS[name]
    factor=height/1.76
    loc=tuple(target[i]+v*factor for i,v in enumerate(loc))
    look=tuple(target[i]+v*factor for i,v in enumerate(look))
    cam=kit.camara_psx(loc,tuple(v+(.018 if i==0 else 0) for i,v in enumerate(loc)),mira=look,lente=lens)
    cam.data.sensor_fit="VERTICAL"; cam.data.sensor_height=36
    return cam
