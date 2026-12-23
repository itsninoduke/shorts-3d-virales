"""Reparto PSX con rig propio, geometría humana y caras proyectadas.

Unidades: metros, Z arriba, frente -Y. Los assets MakeHuman son opcionales;
no se importa código ni se necesita instalar el complemento MPFB.
"""
import json
import math
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector
try:
    from . import kit_lowpoly as kit
except ImportError:
    import kit_lowpoly as kit

ROOT = Path(__file__).resolve().parents[1]
EXPRESSIONS = ("neutra", "susto", "dolor", "llanto", "sonrisa", "ojos_x")
ROLES = {
    "protagonista": {"shirt": "#AD2225", "pants": "#18191D", "hair": "#30251F", "height": 1.76},
    "medico": {"shirt": "#DEDCD0", "pants": "#404B55", "hair": "#49352B", "height": 1.79},
    "amigo": {"shirt": "#32823D", "pants": "#B0A180", "hair": "#68533E", "height": 1.77},
    "anciano": {"shirt": "#8B826D", "pants": "#4A4441", "hair": "#C4C2B9", "height": 1.68},
    "nino": {"shirt": "#C79942", "pants": "#354969", "hair": "#594130", "height": 1.24},
    "mujer": {"shirt": "#3F628A", "pants": "#393433", "hair": "#4B3026", "height": 1.65},
}
ALIASES = {"Hero":"protagonista", "Doctor":"medico", "Kid":"nino", "niño":"nino"}


def bones():
    result = {
        "root": ((0,0,0),(0,0,.18),None),
        "hips": ((0,0,.88),(0,0,1.04),"root"),
        "spine": ((0,0,1.04),(0,0,1.29),"hips"),
        "chest": ((0,0,1.29),(0,0,1.46),"spine"),
        "neck": ((0,0,1.46),(0,0,1.53),"chest"),
        "head": ((0,0,1.53),(0,0,1.76),"neck"),
    }
    for side,sign in (("L",1),("R",-1)):
        result.update({
            "upper_arm."+side: ((sign*.22,0,1.44),(sign*.34,0,1.17),"chest"),
            "forearm."+side: ((sign*.34,0,1.17),(sign*.39,-.015,.94),"upper_arm."+side),
            "hand."+side: ((sign*.39,-.015,.94),(sign*.41,-.02,.79),"forearm."+side),
            "thigh."+side: ((sign*.105,0,.92),(sign*.11,0,.51),"hips"),
            "shin."+side: ((sign*.11,0,.51),(sign*.11,0,.10),"thigh."+side),
            "foot."+side: ((sign*.11,0,.10),(sign*.11,-.18,.05),"shin."+side),
        })
    return result


def geometry(role="protagonista"):
    """Malla triangulada reproducible (~2.800 tris); testeable sin ejecutar bpy."""
    role = ALIASES.get(role,role)
    if role not in ROLES:
        raise ValueError(f"Rol desconocido: {role}")
    verts, faces, slots, weights, uvs = [],[],[],[],[]

    def volume(center, radius, bone, slot, segments=12, rings=7, tilt=0., cap=False):
        start = len(verts)
        # Polos únicos evitan triángulos degenerados.
        def point(x,y,z):
            c,s = math.cos(tilt),math.sin(tilt)
            return (center[0]+c*x+s*z,center[1]+y,center[2]-s*x+c*z)
        verts.append(point(0,0,-radius[2])); weights.append(bone); uvs.append((.5,0))
        for j in range(1,rings):
            latitude = -math.pi/2 + math.pi*j/rings
            for i in range(segments):
                angle = 2*math.pi*i/segments-math.pi
                x = radius[0]*math.sin(angle)*math.cos(latitude)
                y = -radius[1]*math.cos(angle)*math.cos(latitude)
                z = radius[2]*math.sin(latitude)
                # Mandíbula y nariz: silueta humana, sin cabeza esférica de juguete.
                if bone == "head" and slot == 4:
                    if z < -.02:
                        x *= .86
                    y -= .016*max(0.,math.cos(angle))**12*math.exp(-(z/.035)**2)
                verts.append(point(x,y,z)); weights.append(bone)
                uvs.append((i/segments,j/rings))
        top = len(verts)
        verts.append(point(0,0,radius[2])); weights.append(bone); uvs.append((.5,1))
        for i in range(segments):
            a,b = start+1+i,start+1+(i+1)%segments
            faces.append((start,b,a)); slots.append(slot)
            for j in range(rings-2):
                a,b = start+1+j*segments+i,start+1+j*segments+(i+1)%segments
                c,d = a+segments,b+segments
                faces.extend(((a,b,c),(b,d,c))); slots.extend((slot,slot))
            a,b = start+1+(rings-2)*segments+i,start+1+(rings-2)*segments+(i+1)%segments
            faces.append((a,b,top)); slots.append(slot)

    waist = .155 if role == "mujer" else .18
    volume((0,0,1.235),(waist,.112,.245),"spine",0,16,10)
    volume((0,0,1.40),(.228,.115,.105),"chest",0,16,6)
    volume((0,0,.945),(.178,.115,.14),"hips",1,12,6)
    volume((0,0,1.49),(.052,.055,.065),"neck",2,12,5)
    head_radius = (.096,.10,.128) if role != "nino" else (.108,.109,.14)
    volume((0,-.004,1.63),head_radius,"head",4,16,12)
    volume((0,.012,1.715),(.097,.098,.045),"head",3,12,5)
    if role == "mujer":
        volume((0,.071,1.59),(.105,.053,.14),"head",3,12,6)
    for side,sign in (("L",1),("R",-1)):
        for name,radius,slot in (("upper_arm",(.067,.072,.17),0),
                                 ("forearm",(.051,.054,.14),0),
                                 ("hand",(.039,.027,.082),2),
                                 ("thigh",(.092,.097,.24),1),
                                 ("shin",(.061,.065,.23),1)):
            a,b,_ = bones()[name+"."+side]
            center = tuple((x+y)/2 for x,y in zip(a,b))
            tilt = math.atan2(a[0]-b[0],a[2]-b[2])
            volume(center,radius,name+"."+side,slot,12,7,tilt)
        volume((sign*.11,-.067,.065),(.064,.133,.063),"foot."+side,5,12,6)
        volume((sign*.099,.003,1.625),(.017,.025,.036),"head",2,8,5)
        # Pulgar visible separado del contorno de la palma.
        volume((sign*.365,-.029,.865),(.018,.025,.042),"hand."+side,2,8,5)
    if role == "medico":
        volume((0,0,1.02),(.205,.13,.24),"hips",0,12,6)
    return {"vertices":verts,"faces":faces,"slots":slots,"bones":weights,"uv":uvs}


def fallback_face(name):
    """Textura de diagnóstico propia; no pretende ser una fotografía."""
    size=128
    image=bpy.data.images.new("Cara_procedural_"+name,width=size,height=size)
    pixels=[]
    for y in range(size):
        for x in range(size):
            color=(.64,.44,.31,1.)
            if 40 < y < 107 and 39 < x < 90:
                color=(.76,.57,.43,1.)
            eyes = ((x-52)**2+(y-78)**2<8 or (x-76)**2+(y-78)**2<8)
            if eyes or (60<x<68 and 58<y<63):
                color=(.12,.08,.06,1.)
            if name == "susto" and ((x-64)/8)**2+((y-50)/12)**2<1:
                color=(.16,.035,.025,1.)
            if name == "sonrisa" and 54<x<75 and 47<y<51:
                color=(.83,.81,.71,1.)
            if name in ("dolor","llanto") and 51<x<78 and abs(y-(55-abs(x-64)*.25))<2:
                color=(.26,.10,.08,1.)
            if name == "llanto" and (x in (51,52,76,77)) and 54<y<76:
                color=(.3,.6,.8,1.)
            if name == "ojos_x" and any(abs(abs(x-c)-abs(y-78))<2 and abs(x-c)<6 for c in (52,76)):
                color=(.08,.06,.04,1.)
            pixels.extend(color)
    image.pixels.foreach_set(pixels)
    image.pack()
    return image


def _textured(path,nombre,extension="REPEAT",fallback="#FFFFFF"):
    image=bpy.data.images.load(str(path),check_existing=True)
    if max(image.size)>512:
        image.scale(512,512)
    m=kit.material(fallback,nombre=nombre)
    tex=m.node_tree.nodes.new("ShaderNodeTexImage")
    tex.image=image; tex.interpolation="Closest"; tex.extension=extension
    m.node_tree.links.new(tex.outputs["Color"],m.node_tree.nodes["Principled BSDF"].inputs["Base Color"])
    return m


def _fundir_en_piel(m,skin,rx=.34,ry=.42,desde=.80):
    """v2.1: la foto se funde con el color de piel fuera de un óvalo (adiós collar negro y borde de rectángulo):
    UV -> elipse centrada en el óvalo del atlas -> factor 1 dentro, 0 fuera -> mezcla piel/foto."""
    tree=m.node_tree; nodes=tree.nodes
    tex=next(n for n in nodes if n.type=="TEX_IMAGE")
    bsdf=nodes["Principled BSDF"]
    uv=nodes.new("ShaderNodeUVMap")
    mp=nodes.new("ShaderNodeMapping"); mp.vector_type="POINT"
    mp.inputs["Scale"].default_value=(1/rx,1/ry,1.)
    mp.inputs["Location"].default_value=(-.5/rx,-.5/ry,0.)
    ln=nodes.new("ShaderNodeVectorMath"); ln.operation="LENGTH"
    rg=nodes.new("ShaderNodeMapRange"); rg.clamp=True
    rg.inputs["From Min"].default_value=1.0; rg.inputs["From Max"].default_value=desde
    rg.inputs["To Min"].default_value=0.0; rg.inputs["To Max"].default_value=1.0
    mix=nodes.new("ShaderNodeMix"); mix.data_type="RGBA"
    mix.inputs[6].default_value=kit.hexa(skin)
    tree.links.new(uv.outputs["UV"],mp.inputs["Vector"])
    tree.links.new(mp.outputs["Vector"],ln.inputs[0])
    tree.links.new(ln.outputs["Value"],rg.inputs["Value"])
    tree.links.new(rg.outputs["Result"],mix.inputs[0])
    tree.links.new(tex.outputs["Color"],mix.inputs[7])
    tree.links.new(mix.outputs[2],bsdf.inputs["Base Color"])
    return m


def _blur(a,k):
    """Desenfoque gaussiano separable en numpy puro (Blender no trae scipy)."""
    r=int(k*3); x=np.arange(-r,r+1); w=np.exp(-.5*(x/k)**2); w/=w.sum()
    for ax in (0,1):
        pad=[(0,0)]*a.ndim; pad[ax]=(r,r); b=np.pad(a,pad,mode="edge")
        out=np.zeros_like(a)
        for i,wi in enumerate(w):
            sl=[slice(None)]*a.ndim; sl[ax]=slice(i,i+a.shape[ax]); out+=wi*b[tuple(sl)]
        a=out
    return a


def _hex_de(c):
    return "#%02X%02X%02X"%tuple(int(round(max(0,min(1,v))*255)) for v in c[:3])


def _cara_horneada(path,nombre,piel_fallback):
    """v4 (W20 final): la foto se hornea con máscara de borde suave (óvalo de cara + barba, sin camiseta negra
    bajo la barbilla) y el exterior toma el color de piel MEDIDO en las mejillas de la propia foto.
    Devuelve (imagen, color_piel_hex). Así foto y malla (cuello, orejas, manos) comparten tono."""
    image=bpy.data.images.load(str(path),check_existing=False)
    if max(image.size)>512:
        image.scale(512,512)
    w,h=image.size
    a=np.array(image.pixels[:],dtype=np.float64).reshape(h,w,4)
    yy,xx=np.mgrid[0:h,0:w]; u=(xx+.5)/w; v=(yy+.5)/h          # v=0 abajo (como la UV)
    # piel medida: dos parches de mejilla (debajo de las gafas, a ambos lados de la nariz)
    patches=[(u>.27)&(u<.37)&(v>.40)&(v<.50),(u>.63)&(u<.73)&(v>.40)&(v<.50)]
    pm=np.concatenate([a[m][:,:3] for m in patches]); piel=np.median(pm,axis=0)
    ell=lambda cu,cv,rx,ry:(((u-cu)/rx)**2+((v-cv)/ry)**2)
    arriba=ell(.5,.56,.395,.40)<1.0
    abajo=ell(.5,.30,.205,.285)<1.0
    t=np.clip((v-.27)/.10,0,1); t=t*t*(3-2*t)                      # rampa suave: sin banda a media cara
    m=np.maximum(abajo.astype(np.float64),arriba.astype(np.float64)*t)
    m=np.clip(_blur(m,w*.016)*1.12-.04,0,1)
    out=a.copy(); out[...,:3]=a[...,:3]*m[...,None]+piel*(1-m[...,None]); out[...,3]=1
    image.pixels.foreach_set(out.reshape(-1).astype(np.float32)); image.name=nombre; image.update()
    return image,_hex_de(piel)


def neck_material(skin,shirt_hex,zmin,zmax,z0=1.40,z1=1.53):
    """v3: cuello en degradado vertical: arriba piel en sombra bajo la barbilla, abajo el rojo de la camisa;
    así el cuello no se lee como un bloque de otro color pegado a la cara."""
    m=kit.material(skin,nombre="Cuello_sombra"); tree=m.node_tree; nodes=tree.nodes
    bsdf=nodes["Principled BSDF"]
    tc=nodes.new("ShaderNodeTexCoord"); sep=nodes.new("ShaderNodeSeparateXYZ")
    rg=nodes.new("ShaderNodeMapRange"); rg.clamp=True
    span=max(zmax-zmin,1e-6)
    rg.inputs["From Min"].default_value=(z0-zmin)/span; rg.inputs["From Max"].default_value=(z1-zmin)/span
    mix=nodes.new("ShaderNodeMix"); mix.data_type="RGBA"
    sk=kit.hexa(skin); sh=kit.hexa(shirt_hex)
    mix.inputs[6].default_value=(sh[0]*.8,sh[1]*.8,sh[2]*.8,1)
    mix.inputs[7].default_value=(sk[0]*.80,sk[1]*.80,sk[2]*.80,1)
    tree.links.new(tc.outputs["Generated"],sep.inputs[0]); tree.links.new(sep.outputs["Z"],rg.inputs["Value"])
    tree.links.new(rg.outputs["Result"],mix.inputs[0]); tree.links.new(mix.outputs[2],bsdf.inputs["Base Color"])
    return m


def _cara_semi_plana(m,tex,base=.45,emision=.55):
    """v4: la foto lleva parte de su luz como emisión: la oclusión de Cycles en las arrugas de la malla
    (comisuras, barbilla) ya no dibuja rayas negras sobre la cara."""
    t=m.node_tree; n=t.nodes; b=n["Principled BSDF"]
    mix=n.new("ShaderNodeMix"); mix.data_type="RGBA"; mix.inputs[0].default_value=base
    mix.inputs[6].default_value=(0,0,0,1)
    t.links.new(tex.outputs["Color"],mix.inputs[7]); t.links.new(mix.outputs[2],b.inputs["Base Color"])
    t.links.new(tex.outputs["Color"],b.inputs["Emission Color"]); b.inputs["Emission Strength"].default_value=emision


def face_materials(character=None,skin="#BB8966"):
    directory = ROOT/"recursos/psx/personajes"/(character or "protagonista")
    mats=[]; piel=None
    for name in EXPRESSIONS:
        path=directory/f"{name}.png"
        if path.is_file():
            image,hexa=_cara_horneada(path,f"CaraH_{character}_{name}",skin)
            piel=piel or hexa                      # el tono de «neutra» manda en cuello, orejas y manos
            m=kit.material("#FFFFFF",nombre=f"Cara_{character}_{name}")
            tex=m.node_tree.nodes.new("ShaderNodeTexImage")
            tex.image=image; tex.interpolation="Closest"; tex.extension="EXTEND"
            _cara_semi_plana(m,tex)
            mats.append(m)
        else:
            image=fallback_face(name)
            m=kit.material("#FFFFFF",nombre=f"Cara_{character}_{name}")
            tex=m.node_tree.nodes.new("ShaderNodeTexImage")
            tex.image=image; tex.interpolation="Closest"; tex.extension="REPEAT"
            m.node_tree.links.new(tex.outputs["Color"],m.node_tree.nodes["Principled BSDF"].inputs["Base Color"])
            mats.append(m)
    face_materials.piel=piel
    return mats, (directory/"neutra.png").is_file()


def character_meta(character):
    path=ROOT/"recursos/psx/personajes"/(character or "")/"character.json"
    return json.loads(path.read_text(encoding="utf-8")) if character and path.is_file() else {}


def clothing_materials(character,cfg):
    """Camisa y pantalón con pliegues pintados si el personaje los tiene; si no, color plano."""
    directory=ROOT/"recursos/psx/personajes"/(character or "")
    shirt=pants=None
    if character and (directory/"camisa.png").is_file():
        shirt=_textured(directory/"camisa.png",f"Camisa_{character}")
    if character and (directory/"pantalon.png").is_file():
        pants=_textured(directory/"pantalon.png",f"Pantalon_{character}")
    return shirt or kit.material(cfg["shirt"]),pants or kit.material(cfg["pants"])


def find_base(base=None):
    """Ruta de la malla humana: la indicada, la de setup/descargar_psx o la caché de W03."""
    if base not in (None,False):
        return Path(base)
    import os
    candidates=[ROOT/"recursos/psx/makehuman/base.obj",
                Path(os.environ.get("ASSETS_3D_CACHE") or ROOT/"recursos/assets-3d/cache")/"mh-base/base.obj",
                ROOT/"recursos/assets-3d/cache/mh-base/base.obj"]   # la que viaja dentro del paquete de la nube
    return next((c for c in candidates if c.is_file()),None)


# ---------------------------------------------------------------- cuerpo MakeHuman
# Articulaciones medidas en base.obj (m, escalado a 1,76): la base viene en A-pose con
# piernas abiertas y brazos adelantados; se recoloca a un reposo colgante que coincide con el rig.
MESH_JOINTS = {"shoulder": (.177,-.015,1.417), "elbow": (.331,-.014,1.232), "wrist": (.43,-.165,1.133),
               "tip": (.512,-.298,1.006), "hip": (.115,-.02,.92), "knee": (.167,-.03,.472),
               "ankle": (.232,-.002,.080), "toe": (.232,-.22,.03)}
ARM_DIRS = ((.21,-.02,-.977),(.15,-.22,-.96),(.05,-.12,-.99))   # brazo, antebrazo, mano en reposo
SKIN_BONES = ("neck","hand.L","hand.R")
TORSO_BONES = ("root","hips","spine","chest","neck","head")


def _unit(v):
    v=np.asarray(v,float); return v/np.linalg.norm(v)


def _side(point,sign):
    return (point[0]*sign,point[1],point[2])


def mesh_bones():
    """Esqueleto en la pose original de la malla (solo para recolocar)."""
    result=bones()
    for side,sign in (("L",1),("R",-1)):
        j={k:_side(v,sign) for k,v in MESH_JOINTS.items()}
        result.update({"upper_arm."+side:(j["shoulder"],j["elbow"],"chest"),
                       "forearm."+side:(j["elbow"],j["wrist"],"upper_arm."+side),
                       "hand."+side:(j["wrist"],j["tip"],"forearm."+side),
                       "thigh."+side:(j["hip"],j["knee"],"hips"),
                       "shin."+side:(j["knee"],j["ankle"],"thigh."+side),
                       "foot."+side:(j["ankle"],j["toe"],"shin."+side)})
    return result


def fitted_bones():
    """Rig del cuerpo importado: mismos huesos y nombres, brazos y piernas colgando
    con las longitudes de la malla."""
    result=bones(); src=mesh_bones()
    for side,sign in (("L",1),("R",-1)):
        shoulder=np.array(src["upper_arm."+side][0]); head=shoulder
        for name,direction in zip(("upper_arm","forearm","hand"),ARM_DIRS):
            a,b,parent=src[name+"."+side]
            length=np.linalg.norm(np.array(b)-np.array(a))
            d=_unit((direction[0]*sign,direction[1],direction[2]))
            tail=head+d*length
            result[name+"."+side]=(tuple(head),tuple(tail),"chest" if name=="upper_arm" else
                                   ("upper_arm." if name=="forearm" else "forearm.")+side)
            head=tail
        hip=np.array([sign*.105,-.02,.92]); head=hip
        for name in ("thigh","shin"):
            a,b,_=src[name+"."+side]
            length=np.linalg.norm(np.array(b)-np.array(a))
            tail=head+np.array([sign*.003,-.007,-1.])*length if name=="thigh" else head+np.array([0,.02,-1.])*length
            result[name+"."+side]=(tuple(head),tuple(tail),"hips" if name=="thigh" else "thigh."+side)
            head=tail
        toe_len=np.linalg.norm(np.array(src["foot."+side][1])-np.array(src["foot."+side][0]))
        result["foot."+side]=(tuple(head),(head[0],head[1]-toe_len*.95,head[2]-.04),"shin."+side)
    return result


def _seg_dist(P,a,b):
    a,b=np.asarray(a,float),np.asarray(b,float); ab=b-a
    t=np.clip(((P-a)@ab)/max(ab@ab,1e-12),0,1)
    return np.linalg.norm(P-(a+t[:,None]*ab),axis=1)


def soft_weights(P,skeleton,sigma=.022,keep=3):
    """Pesos suaves por distancia relativa al hueso más cercano; devuelve (nombres, W[N,n])."""
    names=[n for n in skeleton if n!="root"]
    D=np.stack([_seg_dist(P,skeleton[n][0],skeleton[n][1]) for n in names],1)
    W=np.exp(-((D-D.min(1,keepdims=True))/sigma)**2)
    if keep<len(names):
        cut=np.sort(W,1)[:,-keep][:,None]; W=np.where(W>=cut,W,0)
    return names,W/W.sum(1,keepdims=True)


def _rot_between(a,b):
    a,b=_unit(a),_unit(b); v=np.cross(a,b); c=float(a@b)
    if c<-.999999:
        axis=_unit(np.cross(a,(1,0,0)) if abs(a[0])<.9 else np.cross(a,(0,1,0)))
        return 2*np.outer(axis,axis)-np.eye(3)
    k=np.array([[0,-v[2],v[1]],[v[2],0,-v[0]],[-v[1],v[0],0]])
    return np.eye(3)+k+k@k/(1+c)


def repose(P):
    """Lleva brazos y piernas de la A-pose de la malla al reposo colgante del rig (LBS suave)."""
    src,dst=mesh_bones(),fitted_bones()
    names,W=soft_weights(P,src)
    out=np.zeros_like(P)
    for i,n in enumerate(names):
        a,b,_=src[n]; c,d,_=dst[n]
        if n.split(".")[0] in ("hips","spine","chest","neck","head"):
            moved=P
        elif n.startswith("foot"):
            moved=P-np.array(a)+np.array(c)
        else:
            R=_rot_between(np.array(b)-np.array(a),np.array(d)-np.array(c))
            moved=(P-np.array(a))@R.T+np.array(c)
        out+=W[:,i:i+1]*moved
    return out


def load_base_full(path):
    """OBJ MakeHuman: cuerpo + ojos (sin helpers ni joints), escalado a 1,76 m y centrado."""
    verts,faces,eyes,group=[],[],[],"body"
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        parts=line.split()
        if not parts:
            continue
        if parts[0]=="v":
            x,y,z=map(float,parts[1:4]); verts.append((x,-z,y))
        elif parts[0]=="g":
            group=" ".join(parts[1:]).lower()
        elif parts[0]=="f":
            idx=tuple((int(p.split("/")[0])-1 if int(p.split("/")[0])>0 else len(verts)+int(p.split("/")[0])) for p in parts[1:])
            if group in ("helper-l-eye","helper-r-eye"):
                eyes.append(idx)
            elif not any(tag in group for tag in ("helper","joint","ground")):
                faces.append(idx)
    used=sorted({i for f in faces for i in f})
    if not used:
        raise ValueError("Base MakeHuman vacía")
    V=np.array(verts,float)
    body=V[used]; low,high=body[:,2].min(),body[:,2].max()
    if high-low<=0:
        raise ValueError("Base MakeHuman sin altura")
    scale=1.76/(high-low); center=(body[:,0].min()+body[:,0].max())/2
    V=np.c_[(V[:,0]-center)*scale,V[:,1]*scale,(V[:,2]-low)*scale]
    return V,faces,eyes


def head_slot_masks(centers,normals):
    """Polígonos de cabeza -> (pelo/gorra, oreja). Pelo: parte trasera, coronilla y laterales altos;
    orejas: piel. El resto (y delante del plano de la cara) lleva la foto."""
    x,y,z=centers[:,0],centers[:,1],centers[:,2]
    behind=y>-.06
    ear=behind&(np.abs(x)>.07)&(z<1.665)
    hair=(behind&~ear)|((normals[:,2]>.8)&(z>1.70))|((z>1.655)&(np.abs(x)>.05))
    return hair&~ear,ear


def classify(centers,normals,dominant):
    """Material por polígono: 0 camisa, 1 pantalón, 2 piel, 3 pelo, 4 cara, 5 zapato."""
    z=centers[:,2]; slot=np.zeros(len(z),int)
    base=np.array([n.split(".")[0] for n in dominant])
    slot[np.isin(base,("hips","thigh","shin"))]=1
    slot[(base=="hips")&(z>.98)]=0
    slot[np.isin(base,("hand","neck"))]=2
    slot[(base=="foot")]=1
    slot[(base=="foot")&(z<.115)]=5
    head=(base=="head")|(z>1.49)
    hair,ear=head_slot_masks(centers,normals)
    slot[head]=np.where(hair[head],3,np.where(ear[head],2,4))
    slot[(slot==3)&(z<1.575)]=2                      # v2.1: nuca y cuello trasero en piel, no en pelo negro
    slot[(base=="head")&(z<1.49)]=2
    return slot


def vertex_uv(P,skeleton,dominant):
    """UV por vértice: cilindro vertical para el torso, cilindro sobre el eje en las extremidades."""
    u=np.zeros(len(P)); v=np.zeros(len(P)); base=np.array([n.split(".")[0] for n in dominant])
    torso=np.isin(base,("hips","spine","chest","neck","head","root","foot"))
    u[torso]=.5+np.arctan2(P[torso,0],-(P[torso,1]+.01))/(2*math.pi)
    v[torso]=(P[torso,2]-.9)/.62
    for n in set(dominant):
        if n.split(".")[0] in ("hips","spine","chest","neck","head","root","foot"):
            continue
        m=np.array(dominant)==n
        a,b=np.array(skeleton[n][0]),np.array(skeleton[n][1]); axis=_unit(b-a)
        e1=_unit(np.array((0,-1,0))-axis*axis[1]); e2=np.cross(axis,e1)
        rel=P[m]-a; t=rel@axis; rad=rel-np.outer(t,axis)
        u[m]=.5+np.arctan2(rad@e2,rad@e1)/(2*math.pi); v[m]=.8-t*1.4
    return u,v


def head_uv(P):
    from_x=(P[:,0]-.0)  # el atlas de character_psx cubre x en [-0,11; 0,11] y z en [1,47; 1,77]
    return (from_x+.11)/.22,(P[:,2]-1.47)/.30


def make_rig(name,skeleton=None):
    skeleton=skeleton or bones()
    data=bpy.data.armatures.new(name+"_Rig")
    rig=bpy.data.objects.new(name+"_Rig",data)
    bpy.context.collection.objects.link(rig)
    bpy.ops.object.select_all(action="DESELECT")
    rig.select_set(True); bpy.context.view_layer.objects.active=rig
    bpy.ops.object.mode_set(mode="EDIT")
    for key,(head,tail,parent) in skeleton.items():
        bone=data.edit_bones.new(key); bone.head=head; bone.tail=tail
        if parent:
            bone.parent=data.edit_bones[parent]
        bone.align_roll(Vector((0,-1,0)))
    bpy.ops.object.mode_set(mode="OBJECT")
    for bone in rig.pose.bones:
        bone.rotation_mode="XYZ"
    return rig


def attach(obj,rig,assignments):
    groups={name:obj.vertex_groups.new(name=name) for name in bones()}
    for i,name in enumerate(assignments):
        groups[name].add([i],1.,"REPLACE")
    mod=obj.modifiers.new("Rig_PSX","ARMATURE"); mod.object=rig
    obj.parent=rig


def attach_soft(obj,rig,names,W):
    groups={name:obj.vertex_groups.new(name=name) for name in bones()}
    for i in range(W.shape[0]):
        for j in np.nonzero(W[i]>1e-4)[0]:
            groups[names[j]].add([i],float(W[i,j]),"REPLACE")
    mod=obj.modifiers.new("Rig_PSX","ARMATURE"); mod.object=rig
    obj.parent=rig


def load_base(path):
    """Lee solo geometría OBJ CC0 (MakeHuman Y arriba, frente +Z); lista de vértices y caras."""
    V,faces,_=load_base_full(path)
    used=sorted({i for f in faces for i in f}); mapping={v:i for i,v in enumerate(used)}
    return [tuple(map(float,V[i])) for i in used],[tuple(mapping[i] for i in f) for f in faces]


def nearest_bone(point,skeleton=None):
    p=Vector(point); skeleton=skeleton or bones()
    best=(float("inf"),"hips")
    for name,(a,b,_) in skeleton.items():
        if name=="root":
            continue
        a,b=Vector(a),Vector(b); direction=b-a
        t=max(0.,min(1.,(p-a).dot(direction)/direction.length_squared))
        best=min(best,((p-a-t*direction).length,name))
    return best[1]


# Triángulos del cuerpo importado (objetivo, máximo). El modo premium lo sube (kit_premium.personaje).
DETALLE = {"presupuesto": 3600, "maximo": 4000}

CELL = {"cuerpo": .05, "cabeza": .0165, "mano": .0135}   # lado de celda (m) por región


def regions(P,skeleton):
    """0 cuerpo, 1 cabeza (cara), 2 mano: decide cuánto detalle conserva cada zona."""
    names,W=soft_weights(P,skeleton,keep=1)
    dom=np.array([names[int(np.argmax(w))] for w in W])
    region=np.zeros(len(P),int)
    region[(dom=="head")&(P[:,2]>1.50)]=1
    region[np.char.startswith(dom,"hand")]=2
    return region


def limb_groups(P,skeleton):
    """Código por extremidad (0 torso/cabeza, 1-2 brazos, 3-4 piernas): impide que la
    simplificación junte el brazo con el torso o una pierna con la otra."""
    names,W=soft_weights(P,skeleton,keep=1)
    dom=[names[int(np.argmax(w))] for w in W]
    codes={"upper_arm.L":1,"forearm.L":1,"hand.L":1,"upper_arm.R":2,"forearm.R":2,"hand.R":2,
           "thigh.L":3,"shin.L":3,"foot.L":3,"thigh.R":4,"shin.R":4,"foot.R":4}
    return np.array([codes.get(n,0) for n in dom])


def cluster_simplify(P,faces,region,scale=1.,limb=None):
    """Simplificación por agrupación de vértices en celdas de tamaño por región (rejilla uniforme:
    triángulos parejos en piernas y torso, detalle en cara y manos). Devuelve (V, triángulos)."""
    size=np.array([CELL["cuerpo"],CELL["cabeza"],CELL["mano"]])[region]*scale
    cells=np.floor(P/size[:,None]).astype(np.int64)
    key=np.c_[region,cells] if limb is None else np.c_[region,limb,cells]
    _,inverse=np.unique(key,axis=0,return_inverse=True)
    inverse=inverse.ravel(); n=inverse.max()+1
    sums=np.zeros((n,3)); np.add.at(sums,inverse,P); count=np.bincount(inverse,minlength=n)
    V=sums/count[:,None]
    tris=set()
    for f in faces:
        ids=[inverse[i] for i in f]
        for k in range(1,len(ids)-1):
            t=(ids[0],ids[k],ids[k+1])
            if len(set(t))==3:
                tris.add(tuple(t))
    # sin triángulos duplicados con otro orden de vértices
    seen,out=set(),[]
    for t in tris:
        key3=tuple(sorted(t))
        if key3 in seen:
            continue
        seen.add(key3); out.append(t)
    return V,out,inverse


def simplify_to_budget(P,faces,region,budget,limb=None):
    low,high=.5,6.
    best=None
    for _ in range(14):
        mid=(low+high)/2
        V,tris,inv=cluster_simplify(P,faces,region,mid,limb)
        if len(tris)>budget:
            low=mid
        else:
            high=mid; best=(V,tris,inv)
        if best and budget*.93<=len(tris)<=budget:
            break
    return best if best else cluster_simplify(P,faces,region,high,limb)


def imported_body(path,materials,rig_factory,budget=None,character_dir=None):
    """Cuerpo MakeHuman reposado, decimado conservando manos y cabeza, con huesos y UV propios.
    rig_factory(skeleton) crea el rig ya ajustado. Devuelve (objeto, rig)."""
    budget=budget or DETALLE["presupuesto"]
    V,faces,eyes=load_base_full(path)
    used=sorted({i for f in faces+eyes for i in f}); mapping={v:i for i,v in enumerate(used)}
    P=repose(V[used])
    allfaces=[tuple(mapping[i] for i in f) for f in faces+eyes]
    skeleton=fitted_bones()
    region=regions(P,skeleton)
    P0=V[used]
    names,W0=soft_weights(P0,mesh_bones())          # pesos en la pose original (brazos separados del torso)
    Vs,tris,inverse=simplify_to_budget(P,allfaces,region,budget,limb_groups(P0,mesh_bones()))
    W=np.zeros((len(Vs),len(names))); np.add.at(W,inverse,W0)
    W=W/np.maximum(W.sum(1,keepdims=True),1e-9)
    mesh=bpy.data.meshes.new("MakeHuman_PSX"); mesh.from_pydata([tuple(p) for p in Vs],[],tris); mesh.update()
    obj=bpy.data.objects.new("MakeHuman_PSX",mesh); bpy.context.collection.objects.link(obj)
    bpy.ops.object.select_all(action="DESELECT"); obj.select_set(True); bpy.context.view_layer.objects.active=obj
    mesh=obj.data
    P=np.array([tuple(v.co) for v in mesh.vertices])
    rig=rig_factory(skeleton)
    dominant=[names[int(np.argmax(w))] for w in W]
    # materiales y UV por polígono
    count=len(mesh.polygons)
    centers=np.zeros(count*3); normals=np.zeros(count*3)
    mesh.polygons.foreach_get("center",centers); mesh.polygons.foreach_get("normal",normals)
    centers=centers.reshape(-1,3); normals=normals.reshape(-1,3)
    tri=np.zeros(count*3,int); mesh.polygons.foreach_get("vertices",tri); tri=tri.reshape(-1,3)
    # polígono: hueso dominante = el más frecuente entre sus 3 vértices
    poly_dom=[max((dominant[i] for i in row),key=[dominant[i] for i in row].count) for row in tri]
    slots=classify(centers,normals,poly_dom)
    if len(materials)>6:                              # v3: cuello con degradado (material 6)
        pdom=np.array([d.split(".")[0] for d in poly_dom])
        cuello=(slots==2)&(centers[:,2]>1.36)&(centers[:,2]<1.60)&np.isin(pdom,("neck","head","chest"))
        slots[cuello]=6
        for pi in np.where(cuello)[0]:
            mesh.polygons[int(pi)].use_smooth=True
    import os as _o
    if _o.environ.get("W20_DBG"):
        materials=[kit.material(c,brillo=1.0,nombre="dbg"+c) for c in ("#FF0000","#0000FF","#FFFF00","#00FF00","#FF00FF","#00FFFF","#FFFFFF")][:len(materials)]
    for m in materials:
        mesh.materials.append(m)
    mesh.polygons.foreach_set("material_index",slots.tolist())
    u,v=vertex_uv(P,skeleton,dominant)
    hu,hv=head_uv(P)
    head_vert=np.zeros(len(P),bool)
    for row,slot in zip(tri,slots):
        if slot in (3,4):
            head_vert[row]=True
    layer=mesh.uv_layers.new(name="Cara_proyectada")
    for pi,poly in enumerate(mesh.polygons):
        row=tri[pi]
        if slots[pi] in (3,4):
            coords=[(hu[i],hv[i]) for i in row]
        else:
            coords=[(u[i],v[i]) for i in row]
            if max(c[0] for c in coords)-min(c[0] for c in coords)>.5:
                coords=[(c[0]+1 if c[0]<.5 else c[0],c[1]) for c in coords]
        for li,(cu,cv) in zip(poly.loop_indices,coords):
            layer.data[li].uv=(cu,cv)
    attach_soft(obj,rig,names,W)
    mesh["psx_slots"]=[int(x) for x in np.bincount(slots,minlength=6)]
    mesh["psx_zrange"]=[float(P[:,2].min()),float(P[:,2].max())]
    return obj,rig


class Character:
    def __init__(self,rig,mesh,faces,photographic):
        self.rig,self.mesh,self.face_materials=rig,mesh,faces
        self.photographic=photographic

    def expression(self,name="neutra"):
        if name not in EXPRESSIONS:
            raise ValueError(f"Expresión desconocida: {name}")
        self.mesh.data.materials[4]=self.face_materials[EXPRESSIONS.index(name)]
        return self

    def pose(self,name,frame=None):
        try:
            from .motion_psx import pose
        except ImportError:
            from motion_psx import pose
        pose(self,name,frame)
        return self

    def motion(self,name,start=None,end=None,motions_dir=None):
        try:
            from .motion_psx import animate
        except ImportError:
            from motion_psx import animate
        animate(self,name,start or kit.f(0),end or kit.f(1),motions_dir=motions_dir)
        return self

    @property
    def triangles(self):
        return sum(len(p.vertices)-2 for p in self.mesh.data.polygons)


def personaje(role="protagonista",loc=(0,0,0),rot=0.,character=None,base=None):
    role=ALIASES.get(role,role)
    cfg=dict(ROLES[role])
    meta=character_meta(character)
    if meta.get("piel"):
        skin=meta["piel"]
    else:
        skin="#BB8966"
    if meta.get("pelo"):
        cfg["hair"]=meta["pelo"]
    face_mats,photographic=face_materials(character or role,skin)
    if photographic and getattr(face_materials,"piel",None):
        skin=face_materials.piel                 # piel igualada con la foto
    shirt,pants=clothing_materials(character,cfg)
    materials=[shirt,pants,kit.material(skin),kit.material(cfg["hair"]),face_mats[0],kit.material("#222122")]
    if photographic:
        materials.append(neck_material(skin,cfg["shirt"],0.0,1.76))
    base_path=None if base is False else find_base(base)
    if base not in (None,False) and not base_path.is_file():
        raise ValueError(f"No existe la base humana indicada: {base_path}")
    if base_path is not None and base_path.is_file():
        obj,rig=imported_body(base_path,materials,lambda sk:make_rig(role,sk))
        body="MakeHuman"
    else:
        rig=make_rig(role)
        data=geometry(role)
        mesh=bpy.data.meshes.new(role+"_PSX"); mesh.from_pydata(data["vertices"],[],data["faces"]); mesh.update()
        obj=bpy.data.objects.new(role+"_PSX",mesh); bpy.context.collection.objects.link(obj)
        for material in materials:
            mesh.materials.append(material)
        uv=mesh.uv_layers.new(name="Cara_proyectada")
        for i,p in enumerate(mesh.polygons):
            p.material_index=data["slots"][i]
            coords=[data["uv"][mesh.loops[li].vertex_index] for li in p.loop_indices]
            seam=max(c[0] for c in coords)-min(c[0] for c in coords)>.5
            for li,(u,v) in zip(p.loop_indices,coords):
                uv.data[li].uv=(u+1 if seam and u<.5 else u,v)
        attach(obj,rig,data["bones"])
        body="procedural"
    rig.location=loc; rig.rotation_euler[2]=math.radians(rot)
    rig.scale=(cfg["height"]/1.76,)*3
    character_obj=Character(rig,obj,face_mats,photographic)
    if not 1500<=character_obj.triangles<=DETALLE["maximo"]:
        raise ValueError(f"Presupuesto PSX fuera de 1500–4000: {character_obj.triangles}")
    obj["psx_triangles"]=character_obj.triangles
    obj["psx_body"]=body
    obj["psx_face_photo"]=bool(photographic)
    obj["psx_face_source"]="foto local" if photographic else "procedural: prepara una foto con studio.py character new"
    print(f"PSX_CAST {role}: {character_obj.triangles} triángulos; cuerpo: {body}; cara: {obj['psx_face_source']}")
    if role=="anciano":
        character_obj.pose("encorvado")
    return character_obj
