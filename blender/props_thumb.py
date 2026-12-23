"""Props con detalle para miniaturas (cajero, billetes, maletin con espuma y pistolas, carrito, monedas, carton).

Dentro de Blender. Cada funcion devuelve una lista de objetos; kit_thumb los agrupa bajo un vacio.
Geometria propia (sin assets de terceros). Los ejes: frente del objeto = -Y, base en z=0.
"""
import math
import random

import bpy
import bmesh
import numpy as np
from mathutils import Vector

import kit_thumb_mat as M


def _obj(nombre, bm, mat=None, smooth=True, bevel=0.0):
    me = bpy.data.meshes.new(nombre)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(nombre, me)
    bpy.context.scene.collection.objects.link(ob)
    if mat is not None:
        me.materials.append(mat)
    for p in me.polygons:
        p.use_smooth = smooth
    if bevel:
        m = ob.modifiers.new("Bisel", "BEVEL")
        m.width, m.segments, m.limit_method = bevel, 3, "ANGLE"
    return ob


def caja(nombre, size, loc, mat, bevel=.01, rot=(0, 0, 0), smooth=False):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x *= size[0]
        v.co.y *= size[1]
        v.co.z *= size[2]
    ob = _obj(nombre, bm, mat, smooth=smooth, bevel=bevel)
    ob.location = loc
    ob.rotation_euler = tuple(math.radians(a) for a in rot)
    return ob


def cilindro(nombre, radio, alto, loc, mat, rot=(0, 0, 0), seg=24, bevel=0):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=radio, radius2=radio, depth=alto)
    ob = _obj(nombre, bm, mat, smooth=True, bevel=bevel)
    ob.location = loc
    ob.rotation_euler = tuple(math.radians(a) for a in rot)
    return ob


def prisma(nombre, contorno, alto, mat, loc=(0, 0, 0), rot=(0, 0, 0), bevel=.004):
    """Contorno 2D (x, y) extruido en z."""
    bm = bmesh.new()
    vs = [bm.verts.new((x, y, 0)) for x, y in contorno]
    f = bm.faces.new(vs)
    r = bmesh.ops.extrude_face_region(bm, geom=[f])
    verts = [e for e in r["geom"] if isinstance(e, bmesh.types.BMVert)]
    for v in verts:
        v.co.z += alto
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    ob = _obj(nombre, bm, mat, smooth=False, bevel=bevel)
    ob.location = loc
    ob.rotation_euler = tuple(math.radians(a) for a in rot)
    return ob


def _textura_billete():
    img = bpy.data.images.get("billete_w24")
    if img:
        return img
    w, h = 192, 80
    a = np.zeros((h, w, 4), dtype=np.float32)
    base = np.array([.34, .60, .38, 1])
    a[:] = base
    a[:6, :] = a[-6:, :] = np.array([.18, .36, .22, 1])
    a[:, :6] = a[:, -6:] = np.array([.18, .36, .22, 1])
    yy, xx = np.mgrid[0:h, 0:w]
    ov = ((xx-w/2)/30)**2+((yy-h/2)/24)**2 < 1
    a[ov] = np.array([.26, .47, .30, 1])
    a[(yy > 14) & (yy < 18) & (xx > 12) & (xx < w-12)] = np.array([.24, .44, .28, 1])
    a[(yy > h-18) & (yy < h-14) & (xx > 12) & (xx < w-12)] = np.array([.24, .44, .28, 1])
    img = bpy.data.images.new("billete_w24", w, h)
    img.pixels = a.ravel().tolist()
    img.pack()
    return img


def _mat_billete():
    m = bpy.data.materials.get("Billete_w24") or bpy.data.materials.new("Billete_w24")
    if m.use_nodes and m.node_tree.nodes.get("TexBillete"):
        return m
    m.use_nodes = True
    n, l = m.node_tree.nodes, m.node_tree.links
    b = n.get("Principled BSDF")
    tex = n.new("ShaderNodeTexImage")
    tex.image = _textura_billete()
    tex.interpolation = "Linear"
    coord = n.new("ShaderNodeTexCoord")
    l.new(coord.outputs["UV"], tex.inputs["Vector"])
    l.new(tex.outputs["Color"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = .55
    return m


def billetes(n=190, radio=(.85, .62), sueltos=14, seed=71, solo=None):
    """Monton de billetes entre dos puntos: lista de objetos (un solo mesh unido para ir ligero)."""
    rng = random.Random(seed)
    if solo == "pila":
        sueltos = 0
    elif solo == "sueltos":
        n = 0
        sueltos = sueltos or 18
    bm = bmesh.new()
    mat = _mat_billete()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    def uno(x, y, z, rot, tilt):
        v = [(-.098, -.042), (.098, -.042), (.098, .042), (-.098, .042)]
        pts = []
        c, s = math.cos(rot), math.sin(rot)
        for vx, vy in v:
            px, py = vx*c-vy*s, vx*s+vy*c
            pts.append(bm.verts.new((x+px, y+py, z+(vx*tilt[0]+vy*tilt[1]))))
        f = bm.faces.new(pts)
        for lp, uv in zip(f.loops, ((0, 0), (1, 0), (1, 1), (0, 1))):
            lp[uv_layer].uv = uv
    for i in range(n):
        r = math.sqrt(rng.random())
        a = rng.uniform(0, math.tau)
        x, y = radio[0]*r*math.cos(a), radio[1]*r*math.sin(a)
        h = (1-r)*.07*rng.uniform(.6, 1.2)+.004
        uno(x, y, h, rng.uniform(0, math.pi), (rng.uniform(-.25, .25), rng.uniform(-.25, .25)))
    for i in range(sueltos):
        # sueltos hacia delante-izquierda
        x = rng.uniform(-1.0, 1.0)
        y = rng.uniform(-.7, .7)
        uno(x, y, .003, rng.uniform(0, math.pi), (0, 0))
    ob = _obj("Billetes", bm, mat, smooth=False)
    return [ob]


def cajero():
    """Cajero automatico: cuerpo gris pizarra con laca, cabezal con marco cromado y pantalla."""
    obs = []
    pizarra = M.laca("CajeroCuerpo", "#3F4652", rug=.28, coat=.9)
    oscuro = M.laca("CajeroOscuro", "#232830", rug=.22, coat=.7)
    cromo = M.metal("CajeroCromo", "#D8DCE2", rug=.12)
    obs.append(caja("Cuerpo", (.82, .70, 1.12), (0, 0, .56), pizarra, bevel=.014))
    # cabezal inclinado
    cab = prisma("Cabezal", [(-.43, -.38), (.43, -.38), (.43, .35), (-.43, .35)], .62, oscuro, loc=(0, 0, 1.12), bevel=.02)
    cab.rotation_euler.x = math.radians(0)
    obs.append(cab)
    # cara frontal inclinada (panel)
    panel = caja("Panel", (.78, .06, .46), (0, -.405, 1.52), oscuro, bevel=.01, rot=(-12, 0, 0))
    obs.append(panel)
    marco = caja("Marco", (.80, .035, .50), (0, -.43, 1.52), cromo, bevel=.02, rot=(-12, 0, 0))
    obs.append(marco)
    pant = caja("Pantalla", (.60, .02, .34), (0, -.453, 1.56), M.emisivo("Pantalla", "#2C9C97", 1.25), bevel=.004, rot=(-12, 0, 0))
    obs.append(pant)
    oscuro_ui = M.emisivo("PantallaUI", "#BDEDE6", 1.8)
    for i in range(2):
        for j in range(3):
            x = -.17+j*.17
            z = 1.60-i*.11
            obs.append(caja("UI", (.12, .01, .06), (x, -.465-.01*i, z), oscuro_ui, bevel=.002, rot=(-12, 0, 0)))
    # teclado
    obs.append(caja("Teclado", (.34, .22, .035), (0, -.40, 1.30), cromo, bevel=.008, rot=(-18, 0, 0)))
    tecla = M.laca("Tecla", "#1A1D22", rug=.4, coat=0)
    for i in range(12):
        obs.append(caja("Tecla", (.06, .05, .022), ((i % 3-1)*.09, -.425-(i//3)*.013, 1.31-(i//3)*.04), tecla, bevel=.004, rot=(-18, 0, 0)))
    # ranura de billetes con luz roja
    obs.append(caja("Ranura", (.46, .04, .06), (0, -.37, .96), oscuro, bevel=.008))
    obs.append(caja("Luz", (.40, .012, .014), (0, -.395, .975), M.emisivo("LuzRoja", "#FF3B30", 4), bevel=0))
    # tarjetero
    obs.append(caja("Tarjetero", (.14, .03, .05), (.27, -.43, 1.32), tecla, bevel=.006))
    # barras cromadas laterales
    for x in (-.425, .425):
        obs.append(cilindro("Tubo", .016, .56, (x, -.39, 1.50), cromo, rot=(-12, 0, 0)))
    # rotulo ATM en relieve sobre la puerta, bisel cromado de la ranura y bandeja de recibo
    obs.append(texto3d("ATM", .15, (.20, -.355, .74), cromo, rot=(90, 0, 0), ext=.012))
    obs.append(caja("RanuraBisel", (.52, .05, .09), (0, -.375, .965), cromo, bevel=.012))
    obs.append(caja("RanuraHueco", (.44, .06, .035), (0, -.382, .965), oscuro, bevel=.004))
    obs.append(caja("Bandeja", (.30, .10, .02), (-.12, -.40, 1.255), cromo, bevel=.006, rot=(-18, 0, 0)))
    obs.append(caja("FrisoPuerta", (.76, .012, .012), (0, -.356, .30), cromo, bevel=.003))
    obs.append(caja("LuzTarjeta", (.12, .01, .012), (.27, -.455, 1.352), M.emisivo("LuzVerde", "#35F07A", 4), bevel=0, rot=(-18, 0, 0)))
    return obs


def texto3d(txt, tam, loc, mat, rot=(0, 0, 0), ext=.01):
    """Texto en relieve (fuente por defecto de Blender); lo convierte a malla."""
    cu = bpy.data.curves.new("txt", "FONT")
    cu.body, cu.size, cu.extrude, cu.align_x = txt, tam, ext, "CENTER"
    ob = bpy.data.objects.new("Texto_"+txt, cu)
    bpy.context.scene.collection.objects.link(ob)
    ob.data.materials.append(mat)
    ob.location = loc
    ob.rotation_euler = tuple(math.radians(a) for a in rot)
    return ob


def maletin():
    obs = []
    negro = M.laca("MaletinNegro", "#171F20", rug=.45, coat=.15)
    espuma = M.tela("Espuma", "#3D4547", rug=.95, bump=.05, escala=60)
    gris = M.metal("MaletinHerrajes", "#8F979C", rug=.3)
    # base y borde
    obs.append(caja("Base", (1.55, .52, .17), (0, 0, .085), negro, bevel=.02))
    obs.append(caja("Fondo", (1.43, .42, .06), (0, 0, .17), M.arcilla("FondoE", "#303638"), bevel=.004))
    obs.append(espuma_piramides((1.40, .40), (0, 0, .20), espuma))
    # tapa abierta ~110 grados, inclinada hacia atras: la espuma de la tapa queda de cara a la camara
    al = math.radians(-110)
    ext = Vector((0, -math.cos(al), -math.sin(al)))      # de la bisagra hacia el borde libre de la tapa
    inn = Vector((0, math.sin(al), -math.cos(al)))       # normal de la cara interior (con espuma)
    bis = Vector((0, .26, .19))
    centro = bis+ext*.26
    obs.append(caja("Tapa", (1.55, .52, .17), tuple(centro-inn*.085), negro, bevel=.02, rot=(-110, 0, 0)))
    obs.append(espuma_piramides((1.40, .42), tuple(centro+inn*.088), espuma, rot=(-110, 0, 0)))
    obs.append(caja("TapaMarco", (1.56, .045, .05), tuple(bis+ext*.52+inn*.0), gris, bevel=.01, rot=(-110, 0, 0)))
    for x in (-.62, 0, .62):
        obs.append(caja("Cierre", (.10, .05, .06), (x, -.26, .14), gris, bevel=.01))
    obs.append(caja("Asa", (.34, .06, .05), (0, -.29, .10), negro, bevel=.012))
    for x in (-.72, .72):
        obs.append(caja("Bisagra", (.08, .05, .06), (x, .24, .21), negro, bevel=.01))
    # pistolas amarillas
    amarillo = M.laca("PistolaAmarilla", "#F1ED4D", rug=.35, coat=.2)
    for dx, rz in ((-.30, 12), (.30, -8)):
        obs.extend(pistola((dx, -.02, .205), rz, amarillo))
    return obs


def espuma_piramides(tam, centro, mat, rot=(0, 0, 0), paso=.034, alto=.95):
    nx, ny = int(tam[0]/paso), int(tam[1]/paso)
    bm = bmesh.new()
    for i in range(nx):
        for j in range(ny):
            x = -tam[0]/2+(i+.5)*paso
            y = -tam[1]/2+(j+.5)*paso
            b = [bm.verts.new((x+dx*paso/2, y+dy*paso/2, 0)) for dx, dy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
            t = bm.verts.new((x, y, paso*alto))
            for k in range(4):
                bm.faces.new((b[k], b[(k+1) % 4], t))
    ob = _obj("Espuma", bm, mat, smooth=False)
    ob.location = centro
    ob.rotation_euler = tuple(math.radians(a) for a in rot)
    return ob


def pistola(loc, rot_z, mat):
    cuerpo = [(-.115, -.012), (.115, -.012), (.115, .017), (-.115, .017)]
    corredera = prisma("Corredera", cuerpo, .03, mat, bevel=.004)
    mango = prisma("Mango", [(-.105, -.012), (-.062, -.012), (-.082, -.085), (-.125, -.085)], .028, mat, bevel=.004)
    guarda = prisma("Guarda", [(-.052, -.012), (-.005, -.012), (-.005, -.042), (-.04, -.042)], .012, mat, bevel=.003)
    cañon = cilindro("Canon", .008, .05, (.14, .0, .015), mat, rot=(0, 90, 0), seg=10)
    root = []
    for o, dz in ((corredera, .0), (mango, .0), (guarda, .006), (cañon, 0)):
        root.append(o)
    # apoyadas planas: giro de la pieza en z y posicion
    for o in root:
        o.location.x += loc[0]
        o.location.y += loc[1]
        o.location.z += loc[2]
        o.rotation_euler.z = math.radians(rot_z)
    return root


def moneda(n=2):
    oro = M.metal("Moneda", "#C99A4A", rug=.28)
    obs = []
    pos = [(0, 0), (.065, -.03), (.12, .0)][:n]
    for x, y in pos:
        obs.append(cilindro("Moneda", .022, .004, (x, y, .003), oro, seg=24))
    return obs


def carton():
    cart = M.tela("Carton", "#A98458", rug=.9, bump=.3, escala=150)
    return [caja("Carton", (.80, .60, .012), (0, 0, .006), cart, bevel=.004, rot=(0, 0, 12))]


def _media_cana(nombre, radio, largo, loc, mat, rot=(0, 0, 0), n=18):
    """Semicilindro hueco (capota del cochecito), eje en X."""
    bm = bmesh.new()
    filas = []
    for x in (-largo/2, largo/2):
        filas.append([bm.verts.new((x, radio*math.cos(math.pi*i/n), radio*math.sin(math.pi*i/n))) for i in range(n+1)])
    for i in range(n):
        bm.faces.new((filas[0][i], filas[0][i+1], filas[1][i+1], filas[1][i]))
    ob = _obj(nombre, bm, mat, smooth=True)
    sol = ob.modifiers.new("Grosor", "SOLIDIFY")
    sol.thickness = .012
    ob.location = loc
    ob.rotation_euler = tuple(math.radians(v) for v in rot)
    return ob


def carrito():
    """Cochecito de bebe: cuna redondeada, capota de media caña, chasis tubular, manillar y cuatro ruedas. Frente = -Y."""
    obs = []
    tela = M.tela("CarritoTela", "#2A2E35", rug=.9, bump=.3, escala=500)
    claro = M.tela("CarritoForro", "#4A505A", rug=.95, bump=.2, escala=420)
    metal = M.metal("CarritoTubo", "#20232A", rug=.3)
    goma = M.arcilla("CarritoRueda", "#101113", rug=.7)
    obs.append(caja("Cuna", (.50, .86, .30), (0, .04, .50), tela, bevel=.11, smooth=True))
    obs.append(caja("Colchon", (.40, .70, .05), (0, .05, .655), claro, bevel=.02, smooth=True))
    obs.append(_media_cana("Capota", .26, .46, (0, -.20, .66), tela, rot=(0, 0, 90)))
    obs.append(caja("Cesta", (.40, .62, .09), (0, .02, .17), M.tela("CarritoCesta", "#1D2026", rug=.9), bevel=.03))
    for x in (-.22, .22):
        obs.append(cilindro("Tubo", .013, .52, (x, .00, .27), metal, rot=(90, 0, 0)))
        obs.append(cilindro("Pata", .013, .30, (x, -.34, .20), metal))
        obs.append(cilindro("Pata", .013, .30, (x, .34, .20), metal))
        obs.append(cilindro("Asa", .013, .60, (x, .48, .84), metal, rot=(-24, 0, 0)))
    obs.append(cilindro("Manillar", .017, .50, (0, .56, 1.12), metal, rot=(0, 90, 0)))
    for x in (-.24, .24):
        for y, r in ((-.34, .085), (.36, .105)):
            obs.append(cilindro("Rueda", r, .045, (x, y, r), goma, rot=(0, 90, 0), seg=24))
            obs.append(cilindro("Buje", r*.45, .052, (x, y, r), metal, rot=(0, 90, 0), seg=12))
    return obs
