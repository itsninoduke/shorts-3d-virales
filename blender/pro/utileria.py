"""Utilería del motor cartoon pro: cada pieza es `construir_<nombre>()` y se guarda como `uti_<nombre>.blend`.

Uso en la caja:  run.sh utileria.py flecha no_choques dias   (sin nombres: todas)
Las funciones de animación aceptan la `Pieza` de `biblioteca.traer` o la raíz que devuelve `construir_*`.
"""
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

import biblioteca
import materiales as mat
import rutas

PI = math.pi
FRENTE = Matrix.Rotation(PI / 2, 4, "X")   # lleva el eje +Z local hacia -Y (hacia la cámara)


# ---------------------------------------------------------------- geometría básica: todo devuelve (V, F)

def transformar(V, matriz=None, t=None):
    V = np.asarray(V, float).reshape(-1, 3)
    if matriz is not None:
        m = np.array(matriz)
        V = V @ m[:3, :3].T + m[:3, 3]
    if t is not None:
        V = V + np.asarray(t, float)
    return V


def rot(rx=0.0, ry=0.0, rz=0.0):
    return Matrix.Rotation(rz, 4, "Z") @ Matrix.Rotation(ry, 4, "Y") @ Matrix.Rotation(rx, 4, "X")


def caja(dim, centro=(0, 0, 0), giro=None):
    x, y, z = (d / 2 for d in dim)
    V = [(sx * x, sy * y, sz * z) for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)]
    F = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    return transformar(V, giro, centro), F


def prisma(contorno, y0, y1):
    """Extruye en Y un contorno cerrado de puntos (x, z)."""
    n = len(contorno)
    V = [(x, y0, z) for x, z in contorno] + [(x, y1, z) for x, z in contorno]
    F = [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))]
    F += [(i, i + n, (i + 1) % n + n, (i + 1) % n) for i in range(n)]
    return np.array(V, float), F


def marco(exterior, interior, y0, y1):
    """Marco entre dos contornos (x, z) con la misma cantidad de puntos."""
    n = len(exterior)
    V = []
    for y in (y0, y1):
        V += [(x, y, z) for x, z in exterior] + [(x, y, z) for x, z in interior]
    F = []
    for i in range(n):
        j = (i + 1) % n
        e0, i0, e1, i1 = 0, n, 2 * n, 3 * n
        F += [(e0 + i, e0 + j, i0 + j, i0 + i), (e1 + i, i1 + i, i1 + j, e1 + j),
              (e0 + i, e1 + i, e1 + j, e0 + j), (i0 + i, i0 + j, i1 + j, i1 + i)]
    return np.array(V, float), F


def rect_redondo(ancho, alto, r, cx=0.0, cz=0.0, n=8):
    pts = []
    for k, (sx, sz) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1))):
        ox, oz = cx + sx * (ancho / 2 - r), cz + sz * (alto / 2 - r)
        for i in range(n + 1):
            a = (k + i / n) * PI / 2
            pts.append((ox + r * math.cos(a), oz + r * math.sin(a)))
    return pts


def circulo(r, n=24, cx=0.0, cz=0.0):
    return [(cx + r * math.cos(2 * PI * i / n), cz + r * math.sin(2 * PI * i / n)) for i in range(n)]


def torno(perfil, n=24, centro=(0, 0, 0), giro=None):
    """Sólido de revolución sobre Z desde un perfil de puntos (radio, z). Radio 0 cierra el extremo."""
    V, F, anillos = [], [], []
    for r, z in perfil:
        if r <= 1e-6:
            anillos.append([len(V)])
            V.append((0, 0, z))
        else:
            anillos.append(list(range(len(V), len(V) + n)))
            V += [(r * math.cos(2 * PI * i / n), r * math.sin(2 * PI * i / n), z) for i in range(n)]
    for a, b in zip(anillos, anillos[1:]):
        for i in range(n):
            j = (i + 1) % n
            if len(a) > 1 and len(b) > 1:
                F.append((a[i], a[j], b[j], b[i]))
            elif len(a) > 1:
                F.append((a[i], a[j], b[0]))
            elif len(b) > 1:
                F.append((a[0], b[j], b[i]))
    return transformar(V, giro, centro), F


def cilindro(p0, p1, r, n=20, r1=None):
    p0, p1 = Vector(p0), Vector(p1)
    d = p1 - p0
    q = Vector((0, 0, 1)).rotation_difference(d.normalized()).to_matrix().to_4x4()
    return torno([(0, 0), (r, 0), (r if r1 is None else r1, d.length), (0, d.length)], n, p0, q)


def tubo(puntos, r, n=12, cerrado=False, tapas=True):
    """Barrido circular por una polilínea. `r` puede ser un número o una lista por punto."""
    P = [Vector(p) for p in puntos]
    m = len(P)
    radios = r if isinstance(r, (list, tuple)) else [r] * m
    T = []
    for i in range(m):
        a = P[(i - 1) % m] if (cerrado or i > 0) else P[i]
        b = P[(i + 1) % m] if (cerrado or i < m - 1) else P[i]
        T.append((b - a).normalized())
    u = T[0].orthogonal().normalized()
    V, F = [], []
    for i in range(m):
        if i:
            u = T[i - 1].rotation_difference(T[i]) @ u
        u = (u - T[i] * u.dot(T[i])).normalized()
        w = T[i].cross(u)
        V += [tuple(P[i] + (u * math.cos(a) + w * math.sin(a)) * radios[i])
              for a in (2 * PI * k / n for k in range(n))]
    for i in range(m if cerrado else m - 1):
        j = (i + 1) % m
        F += [(i * n + k, i * n + (k + 1) % n, j * n + (k + 1) % n, j * n + k) for k in range(n)]
    if tapas and not cerrado:
        F += [tuple(range(n - 1, -1, -1)), tuple(range((m - 1) * n, m * n))]
    return np.array(V, float), F


def suavizar_ruta(puntos, pasos=8):
    """Catmull-Rom abierto por los puntos dados."""
    P = [Vector(p) for p in puntos]
    P = [P[0] * 2 - P[1]] + P + [P[-1] * 2 - P[-2]]
    salida = []
    for i in range(1, len(P) - 2):
        a, b, c, d = P[i - 1:i + 3]
        for s in range(pasos):
            t = s / pasos
            salida.append(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t
                                 + (3 * b - a - 3 * c + d) * t ** 3))
    salida.append(P[-2])
    return salida


def bolita(r, centro=(0, 0, 0), n=10, escala=(1, 1, 1)):
    k = max(4, n // 2)
    perfil = [(r * math.sin(PI * i / k), -r * math.cos(PI * i / k)) for i in range(k + 1)]
    V, F = torno(perfil, n)
    return V * np.array(escala) + np.array(centro), F


def biselar(V, F, ancho, seg=2, angulo=30.0):
    bm = bmesh.new()
    vs = [bm.verts.new(tuple(v)) for v in V]
    for f in F:
        try:
            bm.faces.new([vs[i] for i in f])
        except ValueError:
            pass
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if ancho:
        lim = math.radians(angulo)
        aristas = [e for e in bm.edges if len(e.link_faces) == 2 and e.calc_face_angle(0) > lim]
        bmesh.ops.bevel(bm, geom=aristas, offset=ancho, segments=seg, profile=.5, affect="EDGES",
                        clamp_overlap=True)
    bm.verts.ensure_lookup_table()
    bm.verts.index_update()
    V2 = np.array([v.co for v in bm.verts], float)
    F2 = [tuple(v.index for v in f.verts) for f in bm.faces]
    bm.free()
    return V2, F2


class Acum:
    """Junta varias mallas con distintos materiales en un solo objeto."""

    def __init__(self):
        self.V, self.F, self.M, self.mats, self.n = [], [], [], [], 0

    def add(self, geo, material, bisel=0.0, seg=2):
        V, F = biselar(geo[0], geo[1], bisel, seg)
        if material not in self.mats:
            self.mats.append(material)
        k = self.mats.index(material)
        self.V.append(V)
        self.F += [tuple(i + self.n for i in f) for f in F]
        self.M += [k] * len(F)
        self.n += len(V)
        return self

    def objeto(self, nombre, col, padre, origen=(0, 0, 0), suave=True):
        V = np.concatenate(self.V) - np.array(origen, float)
        me = bpy.data.meshes.new(nombre)
        me.from_pydata(V.tolist(), [], self.F)
        for m in self.mats:
            me.materials.append(m)
        me.polygons.foreach_set("material_index", np.array(self.M, np.int32))
        o = bpy.data.objects.new(nombre, me)
        col.objects.link(o)
        o.parent = padre
        o.location = origen
        if suave:
            me.shade_smooth()
            me.set_sharp_from_angle(angle=math.radians(40))
            mod = o.modifiers.new("normales", "WEIGHTED_NORMAL")
            mod.keep_sharp = True
            mod.weight = 80
        me.update()
        return o


def vacio(nombre, col, padre, pos=(0, 0, 0), tam=.08):
    o = bpy.data.objects.new(nombre, None)
    o.empty_display_size = tam
    col.objects.link(o)
    o.parent = padre
    o.location = pos
    return o


# ---------------------------------------------------------------- letras

def _fuente(nombre):
    return bpy.data.fonts.load(rutas.fuente(nombre), check_existing=True)


def _curva_a_malla(cadena, fuente, extr, bisel):
    cu = bpy.data.curves.new("letras", "FONT")
    cu.body, cu.font, cu.size = cadena, _fuente(fuente), 1.0
    cu.resolution_u = 8
    cu.extrude, cu.bevel_depth, cu.bevel_resolution = extr, bisel, 2
    cu.offset = -bisel
    o = bpy.data.objects.new("letras", cu)
    bpy.context.scene.collection.objects.link(o)
    me = bpy.data.meshes.new_from_object(o.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    V = np.array([v.co for v in me.vertices], float)
    F = [tuple(p.vertices) for p in me.polygons]
    bpy.data.objects.remove(o)
    bpy.data.curves.remove(cu)
    bpy.data.meshes.remove(me)
    return V, F


def texto(cadena, alto, fondo=.012, fuente="Anton-400.ttf", ancho=None, centro=(0, 0, 0), bisel=None):
    """Letras en relieve mirando a -Y. `alto` = altura de mayúscula; `centro` = centro de las mayúsculas, cara trasera.
    Si la línea pasa de `ancho` se comprime en X. Las tildes quedan por encima de `alto`."""
    cap = _curva_a_malla("H", fuente, 0, 0)[0][:, 1].max()
    s = alto / cap
    b = min(alto * .022, fondo * .45) if bisel is None else bisel
    V, F = _curva_a_malla(cadena, fuente, max(fondo / 2 - b, 0) / s, b / s)
    V = V * s
    V[:, 0] -= (V[:, 0].max() + V[:, 0].min()) / 2
    V[:, 1] -= alto / 2
    V[:, 2] -= V[:, 2].min()
    largo = np.ptp(V[:, 0])
    if ancho and largo > ancho:
        V[:, 0] *= ancho / largo
    return transformar(V, FRENTE, centro), F


# ---------------------------------------------------------------- materiales propios

def esmalte(nombre, color, rug=.26):
    return mat.pbr(nombre, color, rugosidad=rug, barniz=.8, relieve=.04, escala_relieve=18, mancha=.06)


def rojo():
    return esmalte("uti_rojo", "#AC0509")


def rojo_feria():
    """Rojo hondo: aguanta la luz de las bombillas sin irse a rosa."""
    return esmalte("uti_rojo_feria", "#A80409")


def crema():
    return esmalte("uti_crema", "#F6E7BE", .34)


def blanco():
    return esmalte("uti_blanco", "#F4F3EE", .3)


def acero(nombre="uti_acero", color="#9BA3A8", rug=.34):
    return mat.pbr(nombre, color, rugosidad=rug, metal=1.0, relieve=.05, escala_relieve=25, mancha=.12)


def negro(nombre="uti_negro", rug=.45):
    return mat.pbr(nombre, "#121316", rugosidad=rug)


def veteado(nombre, claro, oscuro, rug=.55, estira=(14, 14, 1.2)):
    """Madera: ruido estirado a lo largo de Z que mezcla dos tonos."""
    m, n, l = mat.nuevo(nombre)
    if n is None:
        return m
    b = n["Principled BSDF"]
    tc, mp, ru, rp = (n.new(t) for t in ("ShaderNodeTexCoord", "ShaderNodeMapping",
                                         "ShaderNodeTexNoise", "ShaderNodeValToRGB"))
    mp.inputs["Scale"].default_value = estira
    ru.inputs["Scale"].default_value = 2.4
    ru.inputs["Detail"].default_value = 7
    ru.inputs["Distortion"].default_value = .7
    e = rp.color_ramp.elements
    e[0].position, e[0].color = .38, mat._color(oscuro)
    e[1].position, e[1].color = .62, mat._color(claro)
    l.new(tc.outputs["Object"], mp.inputs["Vector"])
    l.new(mp.outputs[0], ru.inputs["Vector"])
    l.new(ru.outputs["Fac"], rp.inputs[0])
    l.new(rp.outputs[0], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = rug
    bu = n.new("ShaderNodeBump")
    bu.inputs["Strength"].default_value = .25
    bu.inputs["Distance"].default_value = .008
    l.new(ru.outputs["Fac"], bu.inputs["Height"])
    l.new(bu.outputs["Normal"], b.inputs["Normal"])
    return m


def madera(nombre="uti_madera", claro="#B9814A", oscuro="#7A4C27"):
    return veteado(nombre, claro, oscuro)


def foco(nombre, color="#FFC66B", fuerza=4.0, base="#FFF1CF"):
    """Vidrio de bombilla: Principled con emisión animable."""
    return mat.pbr(nombre, base, rugosidad=.18, barniz=.6, emision=color, fuerza=fuerza)


def _socket(material):
    return material.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"]


# ---------------------------------------------------------------- piezas compartidas

def bombilla(vidrios, cuerpos, pos, r, material):
    """Portalámparas cromado y domo de vidrio mirando a -Y."""
    cuerpos.add(torno([(0, 0), (r * 1.32, 0), (r * 1.3, r * .3), (r * .95, r * .36), (0, r * .36)], 14, pos, FRENTE),
                acero("uti_cromo", "#D8DADC", .18))
    domo = [(r * .92 * math.cos(a), r * .3 + r * 1.02 * math.sin(a)) for a in (i * PI / 10 for i in range(5))]
    vidrios.add(torno([(0, r * .2), (r * .92, r * .2)] + domo[1:] + [(0, r * 1.32)], 14, pos, FRENTE), material)


def remache(ac, pos, r, material):
    ac.add(torno([(0, 0), (r, 0), (r * .85, r * .45), (r * .45, r * .7), (0, r * .75)], 10, pos, FRENTE), material)


def repartir(puntos, paso, margen=0.0):
    """Puntos equiespaciados a lo largo de una polilínea (x, z)."""
    P = np.array(puntos, float)
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]
    n = max(2, int(round((s[-1] - 2 * margen) / paso)) + 1)
    u = np.linspace(margen, s[-1] - margen, n)
    return np.c_[np.interp(u, s, P[:, 0]), np.interp(u, s, P[:, 1])]


def _partes(pieza):
    if hasattr(pieza, "partes"):
        return pieza
    return biblioteca.Pieza(pieza.name.split(".")[0], pieza, biblioteca.hijos_de(pieza))


def _luces(pieza, prefijo="bombillas_"):
    p = _partes(pieza)
    claves = sorted(k for k in p.partes if k.startswith(prefijo))
    return [[m for m in p[k].data.materials if m.name.startswith("uti_") and "_luz" in m.name][0] for k in claves]


def bombillas(pieza, fuerza):
    """Fija la intensidad de todas las bombillas (0 = apagadas)."""
    for m in _luces(pieza):
        _socket(m).default_value = fuerza


def animar_bombillas(pieza, cuadro_ini, cuadro_fin, periodo=6, fuerza=9.0, base=.6):
    """Luz que corre: cada grupo se enciende un tercio del `periodo` (en cuadros)."""
    luces = _luces(pieza)
    for c in range(int(cuadro_ini), int(cuadro_fin) + 1):
        turno = int(((c - cuadro_ini) % periodo) * len(luces) / periodo)
        for g, m in enumerate(luces):
            s = _socket(m)
            s.default_value = fuerza if g == turno else base
            s.keyframe_insert("default_value", frame=c)


# ---------------------------------------------------------------- flecha de feria

def construir_flecha(radio_tronco=.56):
    """Arco en C con punta a +X. Origen en la punta. El tronco va en el vacío `tronco` (+0.30, +0.78)."""
    N = "uti_flecha"
    col, raiz = biblioteca.raiz_nueva(N)
    R, HW, CX, CZ, D = .99, .24, -.97, .99, .07
    angulos = np.linspace(math.radians(55), math.radians(270), 72)

    def banda(desplazo, x_fin):
        """Línea desplazada `desplazo` del eje (+ hacia fuera) desde el inicio del arco hasta `x_fin`."""
        r = R + desplazo
        return [(CX + r * math.cos(a), CZ + r * math.sin(a)) for a in angulos] + [(x_fin, CZ - r)]

    rm, cm, ac_acero = rojo_feria(), crema(), acero()
    cromo_ = acero("uti_cromo", "#D8DADC", .18)

    cuerpo = Acum()
    contorno = banda(HW, -.76) + [(-.82, -.60), (0, 0), (-.82, .60)] + banda(-HW, -.76)[::-1]
    cuerpo.add(prisma(contorno, -D, D), rm, .022, 3)
    franja = banda(.074, -.66) + [(-.66, -.24), (-.27, 0), (-.66, .24)] + banda(-.074, -.66)[::-1]
    cuerpo.add(prisma(franja, -D - .016, -D + .01), cm, .006)
    for d in (.088, -.088):    # filete cromado a cada lado de la franja
        cuerpo.add(tubo([(x, -D - .006, z) for x, z in banda(d, -.66)], .008, 8), cromo_)
    cuerpo.objeto(N + "_cuerpo", col, raiz)
    tubo_neon = Acum()
    vidrio = foco(N + "_neon", "#FF1E10", 0.0, "#C4120C")
    tubo_neon.add(tubo([(x, -D - .034, z) for x, z in banda(0, -.17)], .019, 12), vidrio)
    tubo_neon.add(tubo([(-.52, -D - .034, .235), (-.17, -D - .034, 0), (-.52, -D - .034, -.235)], .019, 12), vidrio)
    tubo_neon.objeto(N + "_neon", col, raiz)

    vidrios = [Acum() for _ in range(3)]
    casquillos = Acum()
    luz = [foco(f"{N}_luz{i}") for i in range(3)]
    bordes = [banda(.166, -.75) + [(-.75, -.48), (-.13, -.008)],
              banda(-.166, -.75) + [(-.75, .48), (-.13, .008)]]
    total = 0
    for camino in bordes:
        for i, (x, z) in enumerate(repartir(camino, .176, .05)):
            bombilla(vidrios[i % 3], casquillos, (x, -D, z), .037, luz[i % 3])
            total += 1
    casquillos.objeto(N + "_casquillos", col, raiz)
    for i, v in enumerate(vidrios):
        v.objeto(f"{N}_bombillas_{i}", col, raiz)

    rem = Acum()
    for d in (.04, -.04):
        for x, z in repartir(banda(d, -.62), .2, .09):
            remache(rem, (x, -D - .016, z), .012, cromo_)
    for d in (.14, -.14):
        for x, z in repartir(banda(d, -.7), .29, .04):
            rem.add(torno([(0, 0), (.022, 0), (.012, .014), (0, .016)], 10, (x, D, z), rot(-PI / 2)), cromo_)
    rem.objeto(N + "_remaches", col, raiz)

    # soportes y abrazaderas alrededor del tronco
    TX, TY = .30, .78
    soportes, aros = Acum(), Acum()
    oscuro = acero("uti_acero_oscuro", "#5E666C", .4)
    for z_aro, desde in ((1.72, (-.42, 1.82)), (.22, (-.78, .01))):
        rr = radio_tronco
        perfil = [(rr, -.055), (rr + .028, -.055), (rr + .028, .055), (rr, .055), (rr, -.055)]
        aros.add(torno(perfil, 56, (TX, TY, z_aro)), ac_acero, .006)
        ang = math.atan2(desde[0] - TX, -(TY))           # punto del aro que mira a la flecha
        enganche = Vector((TX + (rr + .02) * math.sin(ang), TY - (rr + .02) * math.cos(ang), z_aro))
        origen = Vector((desde[0], D, desde[1]))
        codo = Vector((origen.x, D + .11, origen.z))
        soportes.add(tubo([origen, codo, enganche], .032, 10), oscuro)
        soportes.add(caja((.13, .025, .13), (origen.x, D + .012, origen.z)), oscuro, .006)
        for dx in (-.042, .042):
            for dz in (-.042, .042):
                remache(soportes, (origen.x + dx, D + .001, origen.z + dz), .011, cromo_)
        soportes.add(caja((.14, .07, .1), enganche, rot(0, 0, ang)), oscuro, .008)
        for s in (-1, 1):   # orejas con perno de cierre
            a2 = ang + s * .62
            p = (TX + (rr + .045) * math.sin(a2), TY - (rr + .045) * math.cos(a2), z_aro)
            aros.add(caja((.075, .05, .1), p, rot(0, 0, a2)), ac_acero, .008)
            aros.add(cilindro((p[0], p[1], z_aro - .07), (p[0], p[1], z_aro + .07), .016, 8), oscuro, .003)
    soportes.objeto(N + "_soportes", col, raiz)
    aros.objeto(N + "_abrazaderas", col, raiz)
    vacio(N + "_tronco", col, raiz, (TX, TY, 0), .3)
    raiz["bombillas_total"] = total
    return raiz


# ---------------------------------------------------------------- letrero NO CHOQUES

def construir_no_choques():
    """Letrero de 1,0 x 1,25 m. Origen en el centro del borde inferior, cara a -Y."""
    N = "uti_no_choques"
    col, raiz = biblioteca.raiz_nueva(N)
    W, H, B = 1.0, 1.25, .11
    cz = H / 2
    rm = rojo_feria()
    cm = mat.pbr(f"{N}_brillo_fondo", "#F6E7BE", rugosidad=.34, barniz=.8, emision="#FFE3A8", fuerza=0.0)
    cromo_ = acero("uti_cromo", "#D8DADC", .18)
    cuerpo = Acum()
    cuerpo.add(prisma(rect_redondo(W - .04, H - .04, .08, 0, cz), -.02, .05), rm, .012)
    cuerpo.add(marco(rect_redondo(W, H, .1, 0, cz), rect_redondo(W - 2 * B, H - 2 * B, .045, 0, cz), -.072, .04),
               rm, .018, 3)
    cuerpo.add(prisma(rect_redondo(W - 2 * B + .02, H - 2 * B + .02, .05, 0, cz), -.032, -.02), cm)
    cuerpo.add(marco(rect_redondo(W - 2 * B + .012, H - 2 * B + .012, .05, 0, cz),
                     rect_redondo(W - 2 * B - .022, H - 2 * B - .022, .036, 0, cz), -.046, -.03), cromo_, .004)
    for x in (-.3, .3):   # orejas traseras para colgarlo
        cuerpo.add(marco(circulo(.05, 20, x, H + .025), circulo(.024, 20, x, H + .025), .0, .025), cromo_, .004)
    cuerpo.objeto(N + "_cuerpo", col, raiz)

    letras, no = Acum(), Acum()
    tinta = mat.pbr(f"{N}_brillo_letra", "#A8040C", rugosidad=.30, barniz=.5, emision="#D0060F", fuerza=0.0)
    tinta_no = mat.pbr(f"{N}_brillo_no", "#A8040C", rugosidad=.30, barniz=.5, emision="#D0060F", fuerza=0.0)
    util = W - 2 * B - .07
    lineas = (("NO", .29, util), ("CHOQUES", .25, util), ("CON ESTE", .095, util * .9), ("ÁRBOL", .165, util * .8))
    huecos = (.03, .045, .07)
    z = H - B - .04
    for i, (t, alto, ancho) in enumerate(lineas):
        geo = texto(t, alto, .032, ancho=ancho, centro=(0, -.032, z - alto / 2))
        if t == "NO":
            V = geo[0]
            V[:, 0] *= min(1.5, ancho * .72 / np.ptp(V[:, 0]))
        (no if t == "NO" else letras).add(geo, tinta_no if t == "NO" else tinta)
        z -= alto + (huecos[i] if i < 3 else 0)
    for s in (-1, 1):
        for dz in (0, .045):
            no.add(caja((.075, .012, .018), (s * .3, -.036, H - B - .17 - dz * 1.4), rot(0, -s * (.25 + dz * 6), 0)),
                   tinta_no, .004)
    letras.objeto(N + "_letras", col, raiz, suave=False)
    no.objeto(N + "_no", col, raiz, suave=False)

    vidrios = [Acum() for _ in range(3)]
    casquillos = Acum()
    luz = [foco(f"{N}_luz{i}") for i in range(3)]
    camino = rect_redondo(W - B, H - B, .07, 0, cz)
    pts = repartir(camino + camino[:1], .098)[:-1]
    for i, (x, zz) in enumerate(pts):
        bombilla(vidrios[i % 3], casquillos, (x, -.072, zz), .024, luz[i % 3])
    casquillos.objeto(N + "_casquillos", col, raiz)
    for i, v in enumerate(vidrios):
        v.objeto(f"{N}_bombillas_{i}", col, raiz)
    return raiz


def iluminar_letrero(pieza, si=True):
    """Brillo propio del fondo y las letras para que NO CHOQUES se lea de noche."""
    p = _partes(pieza)
    for parte in ("cuerpo", "letras", "no"):
        for m in p[parte].data.materials:
            if "_brillo_" in m.name:
                _socket(m).default_value = (.30 if "_fondo" in m.name else .25) if si else 0.0


def apagar_no(pieza, cuadros, prendido):
    """Enciende y apaga solo el «NO»: `prendido(cuadro)`. Apagado queda como tubo sin gas, casi del color del fondo."""
    m = [m for m in _partes(pieza)["no"].data.materials if "_brillo_no" in m.name][0]
    b = m.node_tree.nodes["Principled BSDF"]
    for c in cuadros:
        si = prendido(c)
        for k, v in (("Base Color", mat._color("#A8040C" if si else "#CDB98C")), ("Emission Color", mat._color("#D0060F" if si else "#E9CF92")),
                     ("Emission Strength", .55 if si else .16)):
            b.inputs[k].default_value = v
            b.inputs[k].keyframe_insert("default_value", frame=c)


def neon(pieza, fuerza, cuadro=None):
    """Tubo rojo que recorre la flecha (0 = apagado). Con `cuadro` deja la clave puesta."""
    s = _socket([m for m in _partes(pieza)["neon"].data.materials if m.name.startswith("uti_flecha_neon")][0])
    s.default_value = fuerza
    if cuadro is not None:
        s.keyframe_insert("default_value", frame=cuadro)


# ---------------------------------------------------------------- días sin choques

def _tarjeta_digito(n, mitad, ancho, alto, y, grosor):
    """Media tarjeta (mitad +1 arriba, -1 abajo) con su trozo de cifra; centrada en el eje de giro."""
    g = .006
    pts = rect_redondo(ancho, alto / 2 - g, .035, 0, mitad * (alto / 4 + g / 2))
    carta = prisma(pts, y, y + grosor)
    V, F = texto(str(n), alto * .76, .004, ancho=ancho * .74, centro=(0, y - .0008, 0), bisel=0)
    bm = bmesh.new()
    vs = [bm.verts.new(tuple(v)) for v in V]
    for f in F:
        try:
            bm.faces.new([vs[i] for i in f])
        except ValueError:
            pass
    bmesh.ops.bisect_plane(bm, geom=list(bm.verts) + list(bm.edges) + list(bm.faces), plane_co=(0, 0, mitad * g),
                           plane_no=(0, 0, mitad), clear_inner=True)
    bm.verts.index_update()
    cifra = (np.array([v.co for v in bm.verts], float), [tuple(v.index for v in f.verts) for f in bm.faces])
    bm.free()
    return carta, cifra


def construir_dias():
    """Cartel de obra sobre dos postes, alto total 2,1 m. Origen en el suelo entre los postes."""
    N = "uti_dias"
    col, raiz = biblioteca.raiz_nueva(N)
    W, z0, z1 = 1.15, .6, 2.1
    mad, rm = madera(), rojo()
    metal = acero()
    chapa = esmalte("uti_chapa_clara", "#E9E6DC", .4)

    postes = Acum()
    for x in (-.43, .43):
        postes.add(caja((.11, .1, 1.98), (x, .095, .99)), mad, .014)
        postes.add(caja((.135, .125, .03), (x, .095, 1.995)), mad, .008)
        postes.add(torno([(0, 0), (.17, 0), (.12, .035), (.085, .055), (0, .06)], 14, (x, .095, 0)),
                   mat.pbr("uti_tierra", "#6B4A2E", rugosidad=.95, relieve=.8, escala_relieve=30, mancha=.3))
    postes.add(caja((1.0, .05, .09), (0, .16, .42), rot(0, .09, 0)), mad, .01)
    postes.objeto(N + "_postes", col, raiz)

    tablero = Acum()
    tablero.add(prisma(rect_redondo(W, z1 - z0, .05, 0, (z0 + z1) / 2), -.015, .045), chapa, .012)
    tablero.add(marco(rect_redondo(W, z1 - z0, .05, 0, (z0 + z1) / 2),
                      rect_redondo(W - .07, z1 - z0 - .07, .028, 0, (z0 + z1) / 2), -.035, -.01), negro(), .008)
    alto_cab = .44
    tablero.add(prisma(rect_redondo(W - .09, alto_cab, .025, 0, z1 - .045 - alto_cab / 2), -.028, -.01), rm, .006)
    for x in (-W / 2 + .075, W / 2 - .075):
        for z in (z0 + .075, z1 - .075):
            remache(tablero, (x, -.035, z), .022, metal)
    # caja del visor
    AN, AL, zc = .74, .86, .6 + .5
    tablero.add(marco(rect_redondo(AN + .13, AL + .1, .06, 0, zc), rect_redondo(AN + .02, AL + .02, .04, 0, zc),
                      -.09, -.01), negro("uti_negro_visor", .35), .012)
    tablero.add(prisma(rect_redondo(AN + .02, AL + .02, .04, 0, zc), -.022, -.014), negro("uti_fondo_visor", .7))
    for s in (-1, 1):
        x = s * (AN / 2 + .032)
        tablero.add(cilindro((x - .045, -.092, zc), (x + .045, -.092, zc), .03, 16), metal, .006)
    tablero.objeto(N + "_tablero", col, raiz)

    letras = Acum()
    bl = blanco()
    letras.add(texto("DÍAS", .185, .02, centro=(0, -.028, z1 - .045 - .172), ancho=W - .2), bl)
    letras.add(texto("SIN CHOQUES", .125, .02, centro=(0, -.028, z1 - .045 - .352), ancho=W - .17), bl)
    letras.objeto(N + "_letras", col, raiz, suave=False)

    carta = mat.pbr("uti_aleta", "#1B1D21", rugosidad=.42, relieve=.05)
    tinta = mat.pbr("uti_cifra", "#F7F5EC", rugosidad=.4)
    eje = (0, -.058, zc)
    aleta = vacio(N + "_aleta", col, raiz, eje)
    for n in range(10):
        entero, partes = Acum(), {}
        for nombre, mitad in (("arriba", 1), ("abajo", -1)):
            c, t = _tarjeta_digito(n, mitad, AN, AL, 0, .02)
            una = Acum().add(c, carta, .003, 1).add(t, tinta)
            partes[nombre] = una
            entero.add(c, carta, .003, 1).add(t, tinta)
        for o in (entero.objeto(f"{N}_digito_{n}", col, raiz, suave=False),
                  partes["arriba"].objeto(f"{N}_arriba_{n}", col, raiz, suave=False),
                  partes["abajo"].objeto(f"{N}_abajo_{n}", col, raiz, suave=False)):
            o.location = eje
        c, t = _tarjeta_digito(n, 1, AN, AL, -.008, .006)
        Acum().add(c, carta).add(t, tinta).objeto(f"{N}_frente_{n}", col, aleta, suave=False)
        c, t = _tarjeta_digito(n, -1, AN, AL, -.008, .006)
        media_vuelta = rot(PI)
        Acum().add((transformar(c[0], media_vuelta), c[1]), carta).add(
            (transformar(t[0], media_vuelta), t[1]), tinta).objeto(f"{N}_dorso_{n}", col, aleta, suave=False)
    poner_dias(raiz, 0)
    return raiz


def _visor(p, visibles, cuadro=None):
    """Deja visibles solo las tarjetas de `visibles` (nombres de parte)."""
    for k, o in p.partes.items():
        if k.split("_")[0] in ("digito", "arriba", "abajo", "frente", "dorso"):
            o.hide_render = o.hide_viewport = k not in visibles
            if cuadro is not None:
                o.keyframe_insert("hide_render", frame=cuadro)
                o.keyframe_insert("hide_viewport", frame=cuadro)


def poner_dias(pieza, n):
    """Muestra la cifra `n` (0 a 9), sin animación."""
    p = _partes(pieza)
    _visor(p, {f"digito_{int(n) % 10}"})
    p["aleta"].rotation_euler = (0, 0, 0)


def voltear_dias(pieza, cuadro, de, a, duracion=5):
    """La aleta cae de la cifra `de` a la cifra `a` entre `cuadro` y `cuadro + duracion`."""
    p = _partes(pieza)
    de, a = int(de) % 10, int(a) % 10
    eje = p["aleta"]

    def angulo(c, valor):
        eje.rotation_euler = (valor, 0, 0)
        eje.keyframe_insert("rotation_euler", frame=c)

    _visor(p, {f"digito_{de}"}, cuadro - 1)
    angulo(cuadro - 1, 0)
    for i in range(duracion):
        _visor(p, {f"arriba_{a}", f"abajo_{de}", f"frente_{de}", f"dorso_{a}"}, cuadro + i)
        t = i / duracion
        angulo(cuadro + i, PI * (t ** 1.7) * .97 + .03 * PI * t)
    _visor(p, {f"digito_{a}"}, cuadro + duracion)
    angulo(cuadro + duracion, 0)


# ---------------------------------------------------------------- ayudas para cintas, láminas y lofts

def loft(secciones, tapas=True):
    """Une secciones cerradas (listas de puntos 3D con la misma cantidad)."""
    m, n = len(secciones), len(secciones[0])
    V = [p for s in secciones for p in s]
    F = [(i * n + k, i * n + (k + 1) % n, (i + 1) * n + (k + 1) % n, (i + 1) * n + k)
         for i in range(m - 1) for k in range(n)]
    if tapas:
        F += [tuple(range(n - 1, -1, -1)), tuple(range((m - 1) * n, m * n))]
    return np.array(V, float), F


def trocear(geo, paso, eje=0):
    """Corta la malla en rebanadas para poder doblarla."""
    V, F = geo
    bm = bmesh.new()
    vs = [bm.verts.new(tuple(v)) for v in V]
    for f in F:
        try:
            bm.faces.new([vs[i] for i in f])
        except ValueError:
            pass
    normal = Vector((0, 0, 0))
    normal[eje] = 1
    for x in np.arange(V[:, eje].min() + paso, V[:, eje].max() - 1e-4, paso):
        bmesh.ops.bisect_plane(bm, geom=list(bm.verts) + list(bm.edges) + list(bm.faces),
                               plane_co=normal * float(x), plane_no=normal)
    bm.verts.index_update()
    salida = (np.array([v.co for v in bm.verts], float), [tuple(v.index for v in f.verts) for f in bm.faces])
    bm.free()
    return salida


def mapear(geo, funcion, paso):
    """Lleva geometría plana (x a lo largo, z a lo ancho, -y hacia fuera) a una superficie curva."""
    V, F = trocear(geo, paso)
    return np.array([funcion(*v) for v in V], float), F


def estrella(r, cx=0.0, cz=0.0, interior=.45, puntas=5):
    return [(cx + (r if i % 2 == 0 else r * interior) * math.sin(PI * i / puntas),
             cz + (r if i % 2 == 0 else r * interior) * math.cos(PI * i / puntas)) for i in range(2 * puntas)]


def aluminio():
    return mat.pbr("uti_aluminio", "#D4D8DB", rugosidad=.27, metal=1.0, relieve=.03, mancha=.05)


def plastico(nombre, color, rug=.38):
    return mat.pbr(nombre, color, rugosidad=rug, barniz=.25, relieve=.04, escala_relieve=120)


# ---------------------------------------------------------------- radar de velocidad

_CIFRAS = {0: "01110 10001 10011 10101 11001 10001 01110", 1: "00100 01100 00100 00100 00100 00100 01110",
           2: "01110 10001 00001 00110 01000 10000 11111", 3: "11110 00001 00001 01110 00001 00001 11110",
           4: "00010 00110 01010 10010 11111 00010 00010", 5: "11111 10000 11110 00001 00001 10001 01110",
           6: "00110 01000 10000 11110 10001 10001 01110", 7: "11111 00001 00010 00100 01000 01000 01000",
           8: "01110 10001 10001 01110 10001 10001 01110", 9: "01110 10001 10001 01111 00001 00010 01100"}


LED = 2.4                                                    # brillo de las cifras: se leen a pleno sol


def construir_radar():
    """Señal «TU VELOCIDAD» con LED ámbar. Origen al pie del poste."""
    N = "uti_radar"
    col, raiz = biblioteca.raiz_nueva(N)
    W, z0, H = 1.0, 1.15, 1.3
    cz = z0 + H / 2
    metal, chapa = acero(), negro("uti_panel_negro", .5)
    a = Acum()
    a.add(cilindro((0, .1, 0), (0, .1, 2.72), .055), metal)
    a.add(torno([(0, 0), (.19, 0), (.17, .07), (.08, .1), (0, .1)], 20, (0, .1, 0)),
          mat.pbr("uti_hormigon", "#A9A69E", rugosidad=.9, relieve=.5, mancha=.2), .008)
    a.add(prisma(rect_redondo(W, H, .09, 0, cz), -.05, .05), chapa, .015)
    a.add(marco(rect_redondo(W - .05, H - .05, .07, 0, cz), rect_redondo(W - .1, H - .1, .048, 0, cz), -.058, -.045),
          blanco(), .003)
    a.add(prisma(rect_redondo(W - .16, .66, .04, 0, z0 + .41), -.056, -.045), negro("uti_visor_led", .2), .004)
    for z in (z0 + .3, z0 + 1.0):
        a.add(caja((.2, .07, .08), (0, .065, z)), metal, .012)
    a.objeto(N + "_cuerpo", col, raiz)
    t = Acum()
    bl = blanco()
    t.add(texto("TU", .16, .016, centro=(0, -.05, z0 + H - .19)), bl)
    t.add(texto("VELOCIDAD", .17, .016, centro=(0, -.05, z0 + H - .42), ancho=W - .18), bl)
    t.objeto(N + "_letras", col, raiz, suave=False)

    solar = Acum()
    inc = rot(math.radians(38))
    centro = Vector((0, .08, 2.78))
    solar.add(caja((.62, .42, .035), centro, inc), aluminio(), .006)
    celda = mat.pbr("uti_celda", "#14264F", rugosidad=.15, barniz=1.0)
    for i in range(5):
        for j in range(3):
            local = Vector(((i - 2) * .115, (j - 1) * .125, .019))
            solar.add(caja((.103, .113, .006), centro + inc @ local, inc), celda, .001, 1)
    solar.add(cilindro((0, .1, 2.6), (0, .08, 2.77), .03), metal)
    solar.objeto(N + "_panel_solar", col, raiz)

    led = foco(f"{N}_luz0", "#FFB000", LED, "#FFA000")
    apagado = mat.pbr("uti_led_apagado", "#3A2A14", rugosidad=.35)
    paso, r = .067, .031
    fondo = Acum()
    for pos, x0 in enumerate((-.21, .21)):
        puntos = [(x0 + (i - 2) * paso, z0 + .41 + (3 - j) * paso * 1.18) for j in range(7) for i in range(5)]
        for x, z in puntos:
            fondo.add(torno([(0, 0), (r * .8, 0), (0, .004)], 8, (x, -.056, z), FRENTE), apagado)
        for n, patron in _CIFRAS.items():
            d = Acum()
            for (x, z), bit in zip(puntos, patron.replace(" ", "")):
                if bit == "1":
                    d.add(torno([(0, 0), (r, 0), (r * .8, .009), (0, .012)], 10, (x, -.06, z), FRENTE), led)
            d.objeto(f"{N}_cifra{pos}_{n}", col, raiz)
    fondo.objeto(N + "_led_fondo", col, raiz)
    poner_velocidad(raiz, 45)
    return raiz


def poner_velocidad(pieza, n, cuadro=None):
    """Muestra `n` (0 a 99). Con `cuadro`, deja la clave puesta."""
    p = _partes(pieza)
    n = max(0, min(99, int(round(n))))
    visibles = {f"cifra1_{n % 10}"} | ({f"cifra0_{n // 10}"} if n >= 10 else set())
    for k, o in p.partes.items():
        if k.startswith("cifra"):
            o.hide_render = o.hide_viewport = k not in visibles
            if cuadro is not None:
                o.keyframe_insert("hide_render", frame=cuadro)
                o.keyframe_insert("hide_viewport", frame=cuadro)


def parpadear_velocidad(pieza, cuadro_ini, cuadro_fin, periodo=8, fuerza=LED):
    """Las cifras encienden y apagan cada medio `periodo`."""
    p = _partes(pieza)
    m = next(o for k, o in p.partes.items() if k.startswith("cifra")).data.materials[0]
    s = _socket(m)
    for c in range(int(cuadro_ini), int(cuadro_fin) + 1):
        s.default_value = fuerza if (c - cuadro_ini) % periodo < periodo / 2 else fuerza * .32
        s.keyframe_insert("default_value", frame=c)


# ---------------------------------------------------------------- sillas de playa

def _tejido(ac, origen, eu, ev, ancho, largo, nu, nv):
    """Cintas entretejidas verdes y blancas sobre el plano (eu, ev)."""
    verde = mat.pbr("uti_cinta_verde", "#17915A", rugosidad=.7, relieve=.5, escala_relieve=260)
    clara = mat.pbr("uti_cinta_blanca", "#EDEFE6", rugosidad=.7, relieve=.5, escala_relieve=260)
    o, eu, ev = Vector(origen), Vector(eu).normalized(), Vector(ev).normalized()
    n = eu.cross(ev).normalized()
    for direccion in (0, 1):
        cant, otro = (nu, nv) if direccion == 0 else (nv, nu)
        L_cant, L_otro = (ancho, largo) if direccion == 0 else (largo, ancho)
        a, b = (eu, ev) if direccion == 0 else (ev, eu)
        w = L_cant / cant * .46
        for i in range(cant):
            c = (i + .5) * L_cant / cant
            secciones = []
            for k in range(otro * 6 + 1):
                t = k / 6 / otro
                alza = .0045 * math.sin(PI * t * otro) * (1 if (i + direccion) % 2 else -1)
                base = o + a * c + b * (t * L_otro) + n * alza
                secciones.append([base - a * w - n * .0016, base + a * w - n * .0016,
                                  base + a * w + n * .0016, base - a * w + n * .0016])
            ac.add(loft(secciones), verde if i % 2 == 0 else clara)


def construir_silla():
    """Silla de playa plegable, asiento a 0,34 m, mira a -Y. Vacío `asiento` = cadera."""
    N = "uti_silla"
    col, raiz = biblioteca.raiz_nueva(N)
    al = aluminio()
    goma = mat.goma("uti_goma")
    blanco_p = plastico("uti_plastico_blanco", "#EDECE6")
    t, tejido = Acum(), Acum()
    X, r = .29, .016
    for x in (-X, X):
        t.add(tubo(suavizar_ruta([(x, -.25, .015), (x, -.215, .32), (x, -.23, .525)], 8), r, 10), al)
        t.add(tubo(suavizar_ruta([(x, .31, .015), (x, .2, .33), (x, .02, .52)], 8), r, 10), al)
        t.add(tubo([(x, -.23, .335), (x, .215, .335)], r, 10), al)
        t.add(tubo(suavizar_ruta([(x * .9, .19, .335), (x * .9, .27, .58), (x * .9, .355, .815)], 8), r, 10), al)
        t.add(caja((.07, .55, .032), (x, -.005, .548)), blanco_p, .012, 3)
        for y in (-.215, .215):
            t.add(bolita(.024, (x, y, .335)), blanco_p)
    for y in (-.25, .31):
        t.add(tubo([(-X, y, .016), (X, y, .016)], r, 10), al)
        for x in (-X, X):
            t.add(bolita(.022, (x, y, .02)), goma)
    for y, z, x in ((-.225, .335, X), (.215, .335, X), (.355, .815, X * .9), (.215, .41, X * .9)):
        t.add(tubo([(-x, y, z), (x, y, z)], r, 10), al)
    t.objeto(N + "_tubos", col, raiz)
    _tejido(tejido, (-.262, -.22, .345), (1, 0, 0), (0, 1, 0), .524, .425, 9, 7)
    _tejido(tejido, (-.245, .212, .415), (1, 0, 0), (0, .14, .405), .49, .395, 8, 6)
    tejido.objeto(N + "_cintas", col, raiz)
    vacio(N + "_asiento", col, raiz, (0, 0, .36))
    return raiz


def construir_silla_plegada():
    """La silla cerrada, plana, para llevar bajo el brazo. Origen en el centro."""
    N = "uti_silla_plegada"
    col, raiz = biblioteca.raiz_nueva(N)
    al = aluminio()
    blanco_p = plastico("uti_plastico_blanco", "#EDECE6")
    t, tejido = Acum(), Acum()
    for y, ancho, alto, dz in ((-.035, .53, .86, 0), (.0, .58, .66, -.08), (.035, .58, .55, -.12)):
        pts = [(x, y, z + dz) for x, z in rect_redondo(ancho, alto, .07, n=6)]
        t.add(tubo(pts, .016, 10, cerrado=True), al)
    for x in (-.3, .3):
        t.add(caja((.035, .075, .5), (x, .002, -.05)), blanco_p, .012, 3)
        for z in (-.3, .2):
            t.add(cilindro((x * .92, -.055, z), (x * .92, .055, z), .02, 12), blanco_p, .004)
    t.objeto(N + "_tubos", col, raiz)
    _tejido(tejido, (-.247, -.04, -.0), (1, 0, 0), (0, 0, 1), .494, .395, 8, 6)
    _tejido(tejido, (-.247, -.04, -.405), (1, 0, 0), (0, 0, 1), .494, .375, 8, 6)
    tejido.objeto(N + "_cintas", col, raiz)
    return raiz


# ---------------------------------------------------------------- herramientas

def construir_hacha():
    """Hacha de 0,95 m. Origen en el agarre, mango en Z, filo hacia +Y."""
    N = "uti_hacha"
    col, raiz = biblioteca.raiz_nueva(N)
    fresno = veteado("uti_fresno", "#E2B87C", "#B9854C", .38, (26, 26, 1.6))
    mango = Acum()
    perfil = [(-.19, .004, .03, .02), (-.182, .002, .043, .027), (-.15, -.004, .036, .023), (-.09, -.006, .027, .019),
              (0, -.004, .027, .019), (.14, .008, .028, .019), (.32, .016, .027, .018), (.5, .006, .027, .018),
              (.62, -.002, .031, .02), (.72, 0, .033, .021), (.765, 0, .031, .019)]
    mango.add(loft([[(rx * math.cos(2 * PI * k / 18), yc + ry * math.sin(2 * PI * k / 18), z) for k in range(18)]
                    for z, yc, ry, rx in perfil]), fresno, .004)
    mango.V = [v * np.array((1, 1, .96)) for v in mango.V]    # deja el total en 0,95 m
    mango.objeto(N + "_mango", col, raiz)

    def seccion(y, abajo, arriba, gx):
        zc, m = (abajo + arriba) / 2, (arriba - abajo) / 2
        return [(-gx, y, zc - m), (gx, y, zc - m), (gx * 1.12, y, zc), (gx, y, zc + m), (-gx, y, zc + m),
                (-gx * 1.12, y, zc)]

    cabeza = Acum()
    roja = esmalte("uti_rojo_hacha", "#C51219", .28)
    cabeza.add(loft([seccion(*s) for s in ((-.075, .625, .745, .026), (-.045, .615, .755, .034),
                                          (.03, .618, .752, .034), (.08, .605, .758, .024),
                                          (.13, .565, .775, .015), (.158, .545, .787, .0105))]), roja, .007)
    filo = acero("uti_filo", "#E3E7EA", .16)
    cabeza.add(loft([seccion(*s) for s in ((.158, .545, .787, .0105), (.188, .528, .797, .006),
                                          (.21, .535, .79, .0008))]), filo, .0012, 1)
    cabeza.add(caja((.05, .05, .012), (0, 0, .768)), acero("uti_acero_oscuro", "#5E666C", .4), .004)
    cabeza.V = [v * np.array((1, 1, .96)) for v in cabeza.V]
    cabeza.objeto(N + "_cabeza", col, raiz)
    vacio(N + "_filo", col, raiz, (0, .21, .635))
    return raiz


def construir_pala():
    """Pala de 1,1 m de pie sobre la punta. Origen en la punta; vacío `agarre`."""
    N = "uti_pala"
    col, raiz = biblioteca.raiz_nueva(N)
    hoja = acero("uti_hoja_pala", "#8F979D", .36)
    a = Acum()
    secciones = []
    for z, w in ((0, .012), (.025, .055), (.07, .092), (.13, .105), (.25, .11), (.285, .108)):
        frente = [(w * (i / 4 - 1), -.035 * (i / 4 - 1) ** 2 + .0, z) for i in range(9)]
        secciones.append([(x, y - .004 + .02, zz) for x, y, zz in frente] +
                         [(x, y + .004 + .02, zz) for x, y, zz in frente[::-1]])
    V, F = loft(secciones)
    V[:, 1] = -V[:, 1]
    a.add((V, F), hoja, .002, 1)
    a.add(torno([(0, .27), (.03, .27), (.024, .42), (0, .42)], 16, (0, 0, 0)), hoja, .004)
    for x in (-.075, .075):
        a.add(caja((.07, .03, .014), (x, .002, .287)), hoja, .004)
    fresno = veteado("uti_fresno", "#E2B87C", "#B9854C", .38, (26, 26, 1.6))
    a.add(cilindro((0, 0, .4), (0, 0, .97), .019), fresno)
    negro_p = plastico("uti_plastico_negro", "#1B1D20")
    a.add(cilindro((0, 0, .93), (0, 0, .99), .027), negro_p, .006)
    for s in (-1, 1):
        a.add(tubo(suavizar_ruta([(0, 0, .96), (s * .06, 0, 1.02), (s * .065, 0, 1.085)], 8), .017, 10), negro_p)
    a.add(cilindro((-.078, 0, 1.09), (.078, 0, 1.09), .021), fresno, .006)
    a.objeto(N + "_cuerpo", col, raiz)
    vacio(N + "_agarre", col, raiz, (0, 0, .75))
    return raiz


def construir_regadera():
    """Regadera con el pico hacia +X. Vacíos `boca` (sale el agua) y `agarre`."""
    N = "uti_regadera"
    col, raiz = biblioteca.raiz_nueva(N)
    verde = esmalte("uti_verde_regadera", "#1E9E86", .26)
    laton = mat.pbr("uti_laton", "#D9A93A", rugosidad=.25, metal=1.0)
    a = Acum()
    V, F = torno([(0, 0), (.115, 0), (.125, .012), (.13, .1), (.12, .21), (.11, .225), (.1, .222), (.097, .19),
                  (0, .19)], 40)
    a.add((V * np.array((1.12, .84, 1)), F), verde, .004)
    for z, r in ((.012, .127), (.218, .116)):
        a.add(tubo([(1.12 * r * math.cos(t), .84 * r * math.sin(t), z)
                    for t in (2 * PI * i / 40 for i in range(40))], .008, 8, cerrado=True), verde)
    a.add(tubo(suavizar_ruta([(.11, 0, .05), (.2, 0, .12), (.33, 0, .25)], 10),
               [.036 - .019 * i / 20 for i in range(21)], 14), verde)
    q = Vector((0, 0, 1)).rotation_difference(Vector((.72, 0, .69)).normalized()).to_matrix().to_4x4()
    a.add(torno([(0, 0), (.02, 0), (.055, .055), (.055, .072), (0, .072)], 24, (.322, 0, .242), q), laton, .004)
    punta = Vector((.322, 0, .242)) + q @ Vector((0, 0, .074))
    for rr, n in ((0, 1), (.018, 6), (.036, 12)):
        for i in range(n):
            p = punta + q @ Vector((rr * math.cos(2 * PI * i / n), rr * math.sin(2 * PI * i / n), 0))
            a.add(bolita(.0045, p, 8), negro())
    a.add(tubo(suavizar_ruta([(.06, 0, .21), (.02, 0, .325), (-.08, 0, .34), (-.135, 0, .25), (-.12, 0, .2)], 10),
               .014, 10), verde)
    a.add(tubo(suavizar_ruta([(-.135, 0, .18), (-.205, 0, .15), (-.195, 0, .07), (-.13, 0, .045)], 10), .013, 10),
          verde)
    a.add(tubo([(.12, 0, .2), (.24, 0, .175)], .007, 8), verde)
    a.objeto(N + "_cuerpo", col, raiz)
    vacio(N + "_boca", col, raiz, punta)
    vacio(N + "_agarre", col, raiz, (-.04, 0, .345))
    return raiz


# ---------------------------------------------------------------- dinero

def _diseno_billete():
    """Billete plano de 0,34 x 0,16 en (x, z), de fantasía. Devuelve [(geo, material)]."""
    W, H = .34, .16
    base = mat.pbr("uti_billete_verde", "#8FD17A", rugosidad=.7, relieve=.15, mancha=.06)
    claro = mat.pbr("uti_billete_claro", "#D9F3C2", rugosidad=.7)
    oscuro = mat.pbr("uti_billete_tinta", "#176A34", rugosidad=.6)
    oro = mat.pbr("uti_billete_oro", "#F2B705", rugosidad=.4, metal=.3)
    piezas = [(prisma(rect_redondo(W, H, .012, n=3), -.0007, .0007), base)]
    for cara in (1, -1):
        def capa(contorno, k):
            y = -.0007 - .0002 * k
            return prisma(contorno, y, y + .0003)
        lote = [(marco(rect_redondo(W - .016, H - .016, .008, n=3), rect_redondo(W - .032, H - .032, .004, n=3),
                       -.0011, -.0007), oscuro),
                (capa(circulo(.058, 40), 1), claro),
                (texto("100", .056, .0004, centro=(0, -.0012, 0), bisel=0), oscuro),
                (capa(estrella(.034, -.11, 0), 1), oscuro), (capa(estrella(.025, -.11, -.001), 3), oro),
                (capa(circulo(.03, 24, .112, 0), 1), oscuro), (capa(circulo(.023, 24, .112, 0), 3), claro),
                (capa(estrella(.017, .112, 0), 5), oscuro)]
        for x in (-.12, .12):
            for z in (-.049, .049):
                lote.append((texto("100", .02, .0004, centro=(x, -.0012, z), bisel=0), oscuro))
        for geo, m in lote:
            V, F = geo
            if cara < 0:
                V = V * np.array((-1, -1, 1))
            piezas.append(((V, F), m))
    return piezas


def construir_billete():
    """Tres billetes con curvaturas distintas, de cara a -Y, origen de cada uno en su centro."""
    N = "uti_billete"
    col, raiz = biblioteca.raiz_nueva(N)
    curvas = (lambda x, y, z: (x * .97, y + 1.4 * x * x - .012, z),
              lambda x, y, z: (x * .98, y + .022 * math.sin(x * 2 * PI / .3), z),
              lambda x, y, z: (x, y * math.cos(x * 4.2) - z * math.sin(x * 4.2) + .7 * x * x,
                               y * math.sin(x * 4.2) + z * math.cos(x * 4.2)))
    diseno = _diseno_billete()
    for i, f in enumerate(curvas):
        a = Acum()
        for geo, m in diseno:
            a.add(mapear(geo, f, .012), m)
        a.objeto(f"{N}_billete_{i}", col, raiz, suave=False).location = ((i - 1) * .42, 0, 0)
    return raiz


def construir_fajo():
    """Fajo acostado con faja de papel. Origen en la base."""
    N = "uti_fajo"
    col, raiz = biblioteca.raiz_nueva(N)
    a = Acum()
    canto = mat.pbr("uti_billete_claro", "#D9F3C2", rugosidad=.7)
    hoja = mat.pbr("uti_billete_verde", "#8FD17A", rugosidad=.7, relieve=.15, mancha=.06)
    rnd = random.Random(7)
    for i in range(14):
        a.add(caja((.34, .16, .0042), (rnd.uniform(-.004, .004), rnd.uniform(-.003, .003), .0025 + i * .0046),
                   rot(0, 0, rnd.uniform(-.012, .012))), hoja if i % 2 else canto, .0008, 1)
    arriba = 14 * .0046 + .001
    for (V, F), m in _diseno_billete():
        frente = V[:, 1].max() <= 0.0001
        if frente:
            a.add((np.c_[V[:, 0], V[:, 2], arriba - V[:, 1]], F), m)
    papel = mat.pbr("uti_faja", "#F3C63F", rugosidad=.55)
    a.add(caja((.06, .172, .006), (.062, 0, arriba + .0035)), papel, .002)
    for y in (-.084, .084):
        a.add(caja((.06, .006, arriba + .004), (.062, y, (arriba + .004) / 2)), papel, .002)
    a.objeto(N + "_cuerpo", col, raiz, suave=False)
    return raiz


# ---------------------------------------------------------------- jardín

def _ruido(P, escala, semilla=0):
    """Ruido barato y determinista para deformar."""
    r = np.random.RandomState(semilla)
    out = np.zeros(len(P))
    for k in range(4):
        d = r.normal(size=(3, 3))
        d /= np.linalg.norm(d, axis=1)[:, None]
        for eje in d:
            out += np.sin((P @ eje) * escala * (1.7 ** k) + r.uniform(0, 6.28)) / (1.8 ** k)
    return out / 4


def _tierra():
    return mat.pbr("uti_tierra", "#6B4A2E", rugosidad=.95, relieve=.8, escala_relieve=30, mancha=.3)


def _terron(ac, pos, r, semilla, material):
    V, F = bolita(r, (0, 0, 0), 12)
    V = V * (1 + .35 * _ruido(V, 2.6 / r, semilla))[:, None]
    ac.add((V * np.array((1, 1, .75)) + np.array(pos), F), material)


def _hoja(punto, direccion, largo, ancho, giro):
    """Hoja redondeada con un pliegue en la nervadura."""
    d = Vector(direccion).normalized()
    lado = d.orthogonal().normalized()
    lado.rotate(Matrix.Rotation(giro, 3, d))
    n = d.cross(lado).normalized()
    p = Vector(punto)
    V, F = [], []
    k = 7
    for i in range(k):
        t = i / (k - 1)
        w = ancho * math.sin(PI * min(.96, t * .9 + .05)) ** .7
        c = p + d * (largo * t) - n * (largo * .12 * t * t)
        V += [c - lado * w + n * w * .28, c, c + lado * w + n * w * .28]
    for i in range(k - 1):
        b = i * 3
        F += [(b, b + 1, b + 4, b + 3), (b + 1, b + 2, b + 5, b + 4)]
    return np.array(V, float), F


def construir_planton():
    """Arbolito de 0,9 m con cepellón de yute. Origen en la base."""
    N = "uti_planton"
    col, raiz = biblioteca.raiz_nueva(N)
    rnd = random.Random(11)
    base, copa = Acum(), Acum()
    yute = mat.pbr("uti_yute", "#C49A63", rugosidad=.95, relieve=1.0, escala_relieve=110, mancha=.22)
    V, F = torno([(0, 0), (.1, 0), (.165, .05), (.175, .11), (.14, .18), (.07, .215), (.05, .25), (.075, .275),
                  (.052, .268), (0, .24)], 40)
    ang = np.arctan2(V[:, 1], V[:, 0])
    V[:, :2] *= (1 + .045 * np.sin(ang * 9 + V[:, 2] * 25) * np.clip((V[:, 2] - .03) * 8, 0, 1))[:, None]
    base.add((V, F), yute, .004)
    cuerda = mat.pbr("uti_cuerda", "#7A5631", rugosidad=.9)
    for z in (.232, .248):
        base.add(tubo([(.059 * math.cos(t), .059 * math.sin(t), z) for t in (2 * PI * i / 24 for i in range(24))],
                      .008, 8, cerrado=True), cuerda)
    corteza = veteado("uti_corteza", "#8A6240", "#57391F", .8, (30, 30, 3))
    tronco = suavizar_ruta([(0, 0, .2), (.012, 0, .38), (-.008, .006, .54), (.006, 0, .7)], 8)
    base.add(tubo(tronco, [.022 - .013 * i / (len(tronco) - 1) for i in range(len(tronco))], 12), corteza)
    nudos = [(0, 0, .73)]
    for i, (z, a) in enumerate(((.46, .2), (.52, 2.6), (.6, 4.4), (.65, 1.3), (.69, 5.6))):
        punta = (.15 * math.cos(a), .15 * math.sin(a), z + .11)
        base.add(tubo(suavizar_ruta([(0, 0, z), (punta[0] * .6, punta[1] * .6, z + .04), punta], 6), .007, 8),
                 corteza)
        nudos.append(punta)
    base.objeto(N + "_tronco", col, raiz)
    verdes = [mat.pbr(f"uti_hoja{i}", c, rugosidad=.5, sss=.1) for i, c in enumerate(("#3F9B33", "#66BC3E", "#2E7F31"))]
    for nudo in nudos:
        for _ in range(30):
            d = Vector((rnd.gauss(0, 1), rnd.gauss(0, 1), rnd.gauss(.25, .8))).normalized()
            p = Vector(nudo) + d * rnd.uniform(.015, .085)
            copa.add(_hoja(p, d + Vector((0, 0, -.35)), rnd.uniform(.065, .09), rnd.uniform(.026, .034),
                           rnd.uniform(-1.2, 1.2)), rnd.choice(verdes))
    o = copa.objeto(N + "_hojas", col, raiz, suave=False)
    o.data.shade_smooth()
    return raiz


def construir_monton():
    """Hoyo recién cavado (centro en el origen) con su montón de tierra al lado (+X)."""
    N = "uti_monton"
    col, raiz = biblioteca.raiz_nueva(N)
    tierra = _tierra()
    oscura = mat.pbr("uti_tierra_hoyo", "#1D120A", rugosidad=1.0, relieve=.6, escala_relieve=40)
    a, h = Acum(), Acum()
    h.add(torno([(0, .004), (.1, .004), (.2, .006)], 48), oscura)
    V, F = torno([(.195, .002), (.215, .03), (.245, .068), (.29, .07), (.35, .03), (.41, .0)], 64)
    f = 1 + .22 * _ruido(V, 16, 3)
    V[:, 2] *= f
    V[:, :2] *= (1 + .06 * _ruido(V, 11, 4))[:, None]
    h.add((V, F), tierra)
    h.objeto(N + "_hoyo", col, raiz)
    perfil = [(.36, 0), (.34, .03), (.27, .1), (.2, .17), (.12, .24), (.05, .285), (0, .295)]
    fino = [tuple(np.array(p) + (np.array(q) - np.array(p)) * t / 4) for p, q in zip(perfil, perfil[1:])
            for t in range(4)] + [perfil[-1]]
    V, F = torno(fino, 56)
    V = V * (1 + .09 * _ruido(V, 18, 5) + .05 * _ruido(V, 45, 6))[:, None]
    V[:, 2] = np.maximum(V[:, 2], 0)
    a.add((V + np.array((.68, .06, 0)), F), tierra)
    rnd = random.Random(5)
    for i in range(34):
        t = rnd.uniform(0, 2 * PI)
        d = rnd.uniform(.32, .47)
        centro = (.68, .06) if i % 2 else (0, 0)
        _terron(a, (centro[0] + d * math.cos(t), centro[1] + d * math.sin(t), .012), rnd.uniform(.014, .034), i,
                tierra)
    a.objeto(N + "_monton", col, raiz)
    return raiz


# ---------------------------------------------------------------- escalera, panel, cono, sombrilla, nevera

def construir_escalera():
    """Escalera de tijera de aluminio de 2,3 m, peldaños hacia -Y."""
    N = "uti_escalera"
    col, raiz = biblioteca.raiz_nueva(N)
    al = aluminio()
    azul = plastico("uti_plastico_azul", "#1565C0")
    a = Acum()
    H = 2.25
    for s in (-1, 1):
        for y0, y1, x0, x1 in ((-.62, -.09, .34, .22), (.62, .09, .34, .22)):
            p0, p1 = Vector((s * x0, y0, .03)), Vector((s * x1, y1, H))
            largo = (p1 - p0).length
            q = Vector((0, 0, 1)).rotation_difference((p1 - p0).normalized()).to_matrix().to_4x4()
            a.add(caja((.035, .075, largo), (p0 + p1) / 2, q), al, .012)
            a.add(caja((.06, .11, .05), (s * x0, y0, .025)), azul, .014)
    for i in range(1, 8):
        z = i * .28
        t = (z - .03) / (H - .03)
        y, x = -.62 + .53 * t, .34 - .12 * t
        a.add(caja((2 * x, .11, .03), (0, y, z)), al, .008)
        for dy in (-.03, 0, .03):
            a.add(caja((2 * x - .05, .01, .006), (0, y + dy, z + .017)), acero(), .002, 1)
    for z in (.5, 1.3):
        t = (z - .03) / (H - .03)
        y, x = .62 - .53 * t, .34 - .12 * t
        a.add(cilindro((-x, y, z), (x, y, z), .016), al)
    for s in (-1, 1):
        a.add(tubo([(s * .265, -.3, 1.32), (s * .265, .3, 1.32)], .011, 8), acero())
    a.add(caja((.52, .26, .06), (0, 0, H + .02)), azul, .025, 3)
    a.objeto(N + "_cuerpo", col, raiz)
    vacio(N + "_cima", col, raiz, (0, 0, H + .05))
    return raiz


def construir_panel_control():
    """Caja gris en poste: luces `luz_roja/ambar/verde` y `palanca` que gira sobre Y."""
    N = "uti_panel_control"
    col, raiz = biblioteca.raiz_nueva(N)
    gris = esmalte("uti_gris_caja", "#8D969D", .35)
    metal = acero()
    a = Acum()
    a.add(cilindro((0, .08, 0), (0, .08, .9), .05), metal)
    a.add(torno([(0, 0), (.17, 0), (.15, .05), (.07, .08), (0, .08)], 20, (0, .08, 0)), metal, .008)
    a.add(caja((.62, .22, .78), (0, .03, 1.24)), gris, .035, 3)
    a.add(caja((.54, .02, .7), (0, -.082, 1.24)), esmalte("uti_gris_puerta", "#A8B0B6", .35), .008)
    a.add(caja((.68, .3, .04), (0, .0, 1.655)), gris, .012)
    for x in (-.24, .24):
        for z in (.93, 1.55):
            remache(a, (x, -.092, z), .016, metal)
    for x, color in zip((-.17, 0, .17), ("roja", "ambar", "verde")):
        a.add(torno([(0, 0), (.072, 0), (.068, .025), (.056, .03), (.054, .012), (0, .012)], 24, (x, -.092, 1.475),
                    FRENTE), acero("uti_cromo", "#D8DADC", .18), .003)
    ranura = [(.2 * math.sin(t), 1.02 + .2 * math.cos(t)) for t in np.linspace(-1.0, 1.0, 20)]
    a.add(tubo([(x, -.093, z) for x, z in ranura], .016, 8), negro())
    a.add(cilindro((0, -.09, 1.02), (0, -.15, 1.02), .06), metal, .008)
    a.objeto(N + "_cuerpo", col, raiz)
    for x, color, c, apagada in zip((-.17, 0, .17), ("roja", "ambar", "verde"), ("#FF1505", "#FF9000", "#10E030"),
                                    ("#4A0D0A", "#4A3206", "#08361A")):
        l = Acum()
        m = foco(f"{N}_luz_{color}", c, 0.0, apagada)
        l.add(torno([(0, 0), (.054, 0), (.05, .022), (.035, .04), (.015, .048), (0, .05)], 24, (x, -.1, 1.475), FRENTE),
              m)
        l.objeto(f"{N}_luz_{color}", col, raiz)
    pal = Acum()
    eje = (0, -.165, 1.02)
    pal.add(cilindro((0, -.165, 1.02), (0, -.165, 1.29), .022), acero("uti_cromo", "#D8DADC", .18), .004)
    pal.add(bolita(.062, (0, -.165, 1.32), 24), rojo())
    pal.add(cilindro((0, -.14, 1.02), (0, -.195, 1.02), .045), rojo(), .008)
    pal.objeto(N + "_palanca", col, raiz, origen=eje).rotation_euler = (0, -.75, 0)
    luces_panel(raiz, ("roja",))
    return raiz


def luces_panel(pieza, encendidas=(), cuadro=None, fuerza=1.6):
    """Enciende las luces nombradas («roja», «ambar», «verde»)."""
    p = _partes(pieza)
    for color in ("roja", "ambar", "verde"):
        s = _socket(p["luz_" + color].data.materials[0])
        s.default_value = fuerza if color in encendidas else 0.0
        if cuadro is not None:
            s.keyframe_insert("default_value", frame=cuadro)


def mover_palanca(pieza, cuadro, angulo=.75, duracion=6):
    """Lleva la palanca desde su posición actual hasta `angulo` (-0,75 izquierda, 0,75 derecha)."""
    o = _partes(pieza)["palanca"]
    o.keyframe_insert("rotation_euler", frame=cuadro)
    o.rotation_euler = (0, angulo, 0)
    o.keyframe_insert("rotation_euler", frame=cuadro + duracion)


def construir_cono():
    N = "uti_cono"
    col, raiz = biblioteca.raiz_nueva(N)
    naranja = plastico("uti_naranja", "#F4560A", .4)
    banda = mat.pbr("uti_reflectante", "#EEF1F2", rugosidad=.25, metal=.35, relieve=.3, escala_relieve=300)
    a = Acum()
    a.add(prisma(rect_redondo(.42, .42, .06), 0, .04), negro("uti_base_cono", .7))
    V = a.V.pop()
    a.V.append(np.c_[V[:, 0], V[:, 2], V[:, 1]])
    r = lambda z: .14 - (z - .04) / .66 * .105
    cortes = (.04, .24, .34, .44, .52, .7)
    for i, (z0, z1) in enumerate(zip(cortes, cortes[1:])):
        perfil = [(r(z0), z0), (r(z1), z1)]
        a.add(torno(perfil, 32), banda if i % 2 else naranja)
    a.add(torno([(r(.7), .7), (.028, .722), (.016, .722), (.014, .69), (0, .69)], 32), naranja)
    a.add(torno([(.165, .04), (.15, .062), (.138, .066)], 32), naranja)
    a.objeto(N + "_cuerpo", col, raiz)
    return raiz


def construir_sombrilla():
    """Sombrilla abierta roja y blanca, 2,2 m. Origen al pie del palo; `copa` gira y se inclina."""
    N = "uti_sombrilla"
    col, raiz = biblioteca.raiz_nueva(N)
    al = aluminio()
    palo = Acum()
    palo.add(cilindro((0, 0, 0), (0, 0, 2.18), .022), al)
    palo.add(cilindro((0, 0, .9), (0, 0, 1.02), .034), plastico("uti_plastico_blanco", "#EDECE6"), .008)
    palo.add(torno([(0, 0), (.12, 0), (.1, .045), (.03, .07), (0, .07)], 20), _tierra(), .006)
    palo.objeto(N + "_palo", col, raiz)
    copa = Acum()
    telas = [mat.pbr("uti_lona_roja", "#B4060D", rugosidad=.7, relieve=.3, escala_relieve=200, sss=.05),
             mat.pbr("uti_lona_blanca", "#F5F1E6", rugosidad=.7, relieve=.3, escala_relieve=200, sss=.05)]
    R, n, k = 1.05, 8, 10
    punto = lambda t, a_: (R * t * math.cos(a_), R * t * math.sin(a_), 2.17 - .42 * t ** 1.9)
    for g in range(n):
        V, F = [], []
        for i in range(k + 1):
            t = i / k
            for j in range(9):
                u = j / 8
                a0, a1 = 2 * PI * g / n, 2 * PI * (g + 1) / n
                p0, p1 = np.array(punto(t, a0)), np.array(punto(t, a1))
                p = p0 + (p1 - p0) * u
                comba = math.sin(PI * u) * t
                p[2] += comba * .035
                p[:2] *= 1 + comba * .025 - (math.sin(PI * u) * .05 if i == k else 0)
                V.append(p)
        for i in range(k):
            F += [(i * 9 + j, i * 9 + j + 1, (i + 1) * 9 + j + 1, (i + 1) * 9 + j) for j in range(8)]
        falda = len(V)
        for j in range(9):
            p = V[k * 9 + j].copy()
            p[2] -= .06 + .05 * math.sin(PI * j / 8)
            V.append(p)
        F += [(k * 9 + j, k * 9 + j + 1, falda + j + 1, falda + j) for j in range(8)]
        copa.add((np.array(V), F), telas[g % 2])
        a0 = 2 * PI * g / n
        copa.add(tubo([punto(t, a0) for t in np.linspace(0, 1.02, 12)], .008, 6), al)
        copa.add(tubo([(0, 0, 1.78), tuple(np.array(punto(.55, a0)) - (0, 0, .015))], .008, 6), al)
        copa.add(bolita(.018, punto(1.02, a0), 8), al)
    copa.add(torno([(0, 2.15), (.05, 2.16), (.035, 2.2), (.012, 2.22), (.025, 2.25), (0, 2.27)], 16), telas[0])
    copa.objeto(N + "_copa", col, raiz, origen=(0, 0, 1.9))
    return raiz


def construir_nevera():
    """Nevera portátil roja con latas. Abrir con `abrir_nevera(pieza, 0..1)`."""
    N = "uti_nevera"
    col, raiz = biblioteca.raiz_nueva(N)
    roja = plastico("uti_nevera_roja", "#AE0508", .3)
    bl = plastico("uti_plastico_blanco", "#EDECE6")
    a = Acum()
    W, D, H = .56, .34, .3
    planta = lambda w, d, r, z: [(x, y, z) for x, y in rect_redondo(w, d, r, n=6)]
    a.add(loft([planta(W - .06, D - .05, .05, 0), planta(W - .02, D - .01, .06, .03), planta(W, D, .065, H),
                planta(W - .05, D - .05, .045, H), planta(W - .09, D - .09, .035, .07)], tapas=False), roja, .006)
    a.add((np.array(planta(W - .06, D - .05, .05, 0)), [tuple(range(27, -1, -1))]), roja)
    a.add((np.array(planta(W - .09, D - .09, .035, .07)), [tuple(range(28))]), bl)
    hielo = mat.pbr("uti_hielo", "#D6F1FA", rugosidad=.08, barniz=1.0, sss=.3)
    rnd = random.Random(3)
    for i in range(46):
        a.add(caja((.05, .05, .045), (rnd.uniform(-.2, .2), rnd.uniform(-.09, .09), rnd.uniform(.11, .2)),
                   rot(rnd.random(), rnd.random(), rnd.random())), hielo, .011)
    colores = ("#1668C9", "#F2B705", "#2E9E4F", "#C8102E", "#6A2C91", "#F26B1D")
    for i, c in enumerate(colores):
        x, y = (i % 3 - 1) * .14, (i // 3 - .5) * .11
        lata = plastico(f"uti_lata{i}", c, .25)
        a.add(torno([(0, 0), (.026, 0), (.033, .01), (.033, .11), (.027, .122), (0, .122)], 20, (x, y, .165 + (i % 2) * .02)),
              lata, .002)
        a.add(torno([(0, 0), (.025, 0), (.022, .004), (0, .002)], 20, (x, y, .287 + (i % 2) * .02)), aluminio())
    for s in (-1, 1):
        a.add(caja((.035, .16, .045), (s * (W / 2 + .012), 0, .23)), bl, .014)
    a.add(caja((.09, .02, .06), (0, -D / 2 - .004, .262)), bl, .008)
    a.objeto(N + "_cuerpo", col, raiz)
    t = Acum()
    t.add(loft([planta(W + .02, D + .02, .07, H + .004), planta(W + .025, D + .025, .072, H + .04),
                planta(W - .03, D - .03, .06, H + .075)]), bl, .012, 3)
    t.add(loft([planta(W - .14, D - .13, .035, H + .072), planta(W - .16, D - .15, .03, H + .088)]), roja, .006)
    t.objeto(N + "_tapa", col, raiz, origen=(0, D / 2 + .01, H + .01))
    return raiz


def abrir_nevera(pieza, apertura=1.0):
    """0 cerrada, 1 abierta del todo."""
    _partes(pieza)["tapa"].rotation_euler = (-1.9 * apertura, 0, 0)


# ---------------------------------------------------------------- pórtico y letrero del sheriff

def construir_autopista():
    """Pórtico con cartel verde de 7 x 2,4 m. Origen en el suelo, en el eje de la calzada."""
    N = "uti_autopista"
    col, raiz = biblioteca.raiz_nueva(N)
    metal = acero("uti_galvanizado", "#AEB6BA", .42)
    verde = mat.pbr(f"{N}_luz_verde", "#0B6B3E", rugosidad=.45, emision="#0B6B3E", fuerza=0.0)
    letra = mat.pbr(f"{N}_luz_letra", "#F4F7F2", rugosidad=.35, emision="#FFFFFF", fuerza=0.0)
    a = Acum()
    W, H, z0 = 7.0, 2.4, 4.9
    cz = z0 + H / 2
    for x in (-6.0, 6.0):
        a.add(cilindro((x, .25, 0), (x, .25, 7.05), .17, 24), metal, .01)
        a.add(caja((.6, .6, .28), (x, .25, .14)), mat.pbr("uti_hormigon", "#A9A69E", rugosidad=.9, relieve=.5, mancha=.2),
              .04)
    for z in (z0 + .35, z0 + H - .35):
        for y in (.12, .5):
            a.add(cilindro((-6.0, y, z), (6.0, y, z), .06, 12), metal)
    zs = (z0 + .35, z0 + H - .35)
    for i in range(12):
        x = -6 + i
        a.add(tubo([(x, .12, zs[i % 2]), (x + 1, .12, zs[(i + 1) % 2])], .028, 8), metal)
        a.add(tubo([(x, .12, zs[0]), (x, .12, zs[1])], .028, 8), metal)
    a.objeto(N + "_estructura", col, raiz)
    c = Acum()
    c.add(prisma(rect_redondo(W, H, .2, 0, cz), -.03, .06), verde, .012)
    c.add(marco(rect_redondo(W - .1, H - .1, .16, 0, cz), rect_redondo(W - .24, H - .24, .1, 0, cz), -.045, -.025),
          letra, .006)
    c.objeto(N + "_cartel", col, raiz)
    t = Acum()
    t.add(texto("FIJACIÓN DEL", .56, .03, "Archivo-Black-400.ttf", W - .75, (0, -.04, cz + .63)), letra)
    t.add(texto("OBJETIVO", .56, .03, "Archivo-Black-400.ttf", W - .75, (0, -.04, cz - .14)), letra)
    zf = cz - .52
    t.add(prisma([(-.16, zf), (-.16, zf - .24), (-.38, zf - .24), (0, zf - .56), (.38, zf - .24), (.16, zf - .24),
                  (.16, zf)], -.055, -.03), letra, .008)
    t.objeto(N + "_letras", col, raiz, suave=False)
    f = Acum()
    for i, x in enumerate((-2.4, 0, 2.4)):
        f.add(tubo([(x, .1, z0 + H - .1), (x, -.1, z0 + H + .28), (x, -.75, z0 + H + .28)], .03, 8), metal)
        f.add(caja((.42, .22, .12), (x, -.82, z0 + H + .25), rot(math.radians(-32))), negro("uti_carcasa", .4), .03)
        f.add(caja((.34, .15, .012), (x, -.787, z0 + H + .198), rot(math.radians(-32))),
              foco(f"{N}_luz_foco", "#FFF2D0", .2, "#FFF2D0"), .002)
        luz = bpy.data.lights.new(f"{N}_foco_{i}", "AREA")
        luz.shape, luz.size, luz.size_y = "RECTANGLE", .5, .16
        luz.color, luz.energy = (1, .93, .8), 0.0
        o = bpy.data.objects.new(f"{N}_foco_{i}", luz)
        col.objects.link(o)
        o.parent = raiz
        o.location = (x, -.95, z0 + H + .12)
        o.rotation_euler = (math.radians(40), 0, 0)
    f.objeto(N + "_lamparas", col, raiz)
    return raiz


def encender_focos(pieza, si=True):
    """Focos del pórtico y un brillo propio en el cartel para que se lea de noche."""
    p = _partes(pieza)
    for k, o in p.partes.items():
        if k.startswith("foco_"):
            o.data.energy = 45.0 if si else 0.0
    for parte in ("cartel", "letras", "lamparas"):
        for m in p[parte].data.materials:
            if "_luz_" in m.name:
                fuerza = {"verde": .12, "letra": .55, "foco": 14.0}[m.name.split("_luz_")[1].split(".")[0]]
                _socket(m).default_value = fuerza if si else 0.0


def construir_cartel_sheriff():
    """Letrero de madera tallada sobre dos postes. Origen en el suelo."""
    N = "uti_cartel_sheriff"
    col, raiz = biblioteca.raiz_nueva(N)
    tabla = veteado("uti_tabla", "#A8713F", "#754621", .55, (1.4, 14, 16))
    tabla2 = veteado("uti_tabla_oscura", "#6E4222", "#472811", .6, (1.4, 14, 16))
    poste = madera()
    oro = mat.pbr("uti_oro", "#FFC52E", rugosidad=.22, metal=.35, barniz=1.0, emision="#FFB000", fuerza=.12)
    a = Acum()
    W = 1.9
    for x in (-.78, .78):
        a.add(caja((.14, .13, 1.98), (x, .11, .99)), poste, .02)
        a.add(torno([(0, 0), (.11, 0), (.085, .07), (0, .14)], 4, (x, .11, 1.98), rot(0, 0, PI / 4)), poste, .012)
    zc = 1.34
    for i in range(4):
        a.add(caja((W - .06 + (i % 2) * .05, .06, .236), ((i % 2) * .012 - .006, 0, zc - .36 + i * .24)), tabla, .016)

    def placa(w, h, r, cz):
        pts = []
        for x, z, a0 in ((w / 2, h / 2, PI), (-w / 2, h / 2, 1.5 * PI), (-w / 2, -h / 2, 0), (w / 2, -h / 2, .5 * PI)):
            pts += [(x + r * math.cos(a0 + i / 10 * PI / 2), cz + z + r * math.sin(a0 + i / 10 * PI / 2))
                    for i in range(11)]
        return pts

    a.add(marco(placa(W + .07, 1.02, .13, zc), placa(W - .09, .86, .09, zc), -.07, -.02), tabla2, .016)
    for x in (-.86, .86):
        for dz in (-.36, .36):
            remache(a, (x, -.072, zc + dz), .026, acero("uti_hierro", "#3B3E42", .45))
    a.objeto(N + "_tablero", col, raiz)
    t = Acum()
    crema_ = crema()
    t.add(texto("OFICINA DEL", .17, .035, "Rubik-700.ttf", 1.15, (0, -.03, zc + .245)), crema_)
    t.add(texto("SHERIFF", .34, .045, "Anton-400.ttf", 1.6, (0, -.03, zc - .14)), oro)
    for x in (-.7, .7):
        t.add(prisma(estrella(.115, x, zc + .245), -.06, -.028), oro, .012)
        for i in range(5):
            t.add(bolita(.022, (x + .115 * math.sin(2 * PI * i / 5), -.047, zc + .245 + .115 * math.cos(2 * PI * i / 5)), 10),
                  oro)
        t.add(marco(circulo(.042, 16, x, zc + .245), circulo(.026, 16, x, zc + .245), -.072, -.05), oro, .004)
    t.objeto(N + "_letras", col, raiz, suave=False)
    return raiz


# ---------------------------------------------------------------- trozos de choque, vidrios y cinta

def construir_trozos():
    """12 piezas sueltas `trozo_00`...`trozo_11`, cada una con su origen en el centro y apoyada en z = 0."""
    N = "uti_trozos"
    col, raiz = biblioteca.raiz_nueva(N)
    pintura = mat.pbr(f"{N}_pintura", "#2E6FD0", rugosidad=.28, barniz=1.0)
    gris = plastico("uti_plastico_gris", "#2B2E33", .55)
    metal = acero("uti_cromo", "#D8DADC", .2)
    chapa = acero()
    rnd = random.Random(21)
    piezas = []
    for i in range(5):
        r = np.random.RandomState(30 + i)
        n = 9
        borde = [(rnd.uniform(.07, .19) * math.cos(2 * PI * k / n) * 1.3,
                  rnd.uniform(.05, .13) * math.sin(2 * PI * k / n)) for k in range(n)]
        V, F = prisma(borde, -.004, .004)
        V = np.c_[V[:, 0], V[:, 2], V[:, 1]]
        V, F = trocear(trocear((V, F), .025, 0), .025, 1)
        V[:, 2] += 1.8 * (i % 2 * 2 - 1) * V[:, 0] ** 2 + .03 * _ruido(V, 22, 40 + i) + np.abs(V[:, 1]) * r.uniform(.1, .5)
        a = Acum()
        a.add((V, F), pintura)
        a.add((V - np.array((0, 0, .004)), F), chapa)
        piezas.append(a)
    tapa = Acum()
    tapa.add(torno([(0, .035), (.04, .05), (.06, .034), (.13, .026), (.15, .04), (.175, .034), (.185, .008),
                    (.175, 0), (0, .012)], 40), metal)
    for k in range(7):
        t = 2 * PI * k / 7
        tapa.add(caja((.075, .026, .012), (.1 * math.cos(t), .1 * math.sin(t), .032), rot(0, 0, t)), negro(), .005)
    piezas.append(tapa)
    defensa = Acum()
    arco = [(-.34, 0), (-.2, -.07), (0, -.095), (.18, -.075), (.3, -.02)]
    ruta = suavizar_ruta([(x, y, 0) for x, y in arco], 6)
    secciones = []
    for i, p in enumerate(ruta):
        d = (ruta[min(i + 1, len(ruta) - 1)] - ruta[max(i - 1, 0)]).normalized()
        lado = Vector((-d.y, d.x, 0))
        diente = .035 * ((i * 7) % 3 - 1) if i in (0, len(ruta) - 1) else 0
        secciones.append([p + lado * u + Vector((0, 0, v + diente * (1 if v > .05 else 0))) for u, v in
                          ((-.035, 0), (.02, 0), (.05, .04), (.05, .09), (.015, .13), (-.035, .11))])
    defensa.add(loft(secciones), pintura, .006)
    defensa.add(tubo([p + Vector((0, .055, .065)) for p in ruta[3:-3]], .011, 8), metal)
    piezas.append(defensa)
    espejo = Acum()
    V, F = bolita(.085, (0, 0, 0), 28, (1.35, .75, .9))
    V[:, 1] = np.minimum(V[:, 1], .012)
    espejo.add((V + np.array((0, 0, .077)), F), pintura, .004)
    espejo.add(prisma(rect_redondo(.19, .112, .045, 0, .077), .012, .019), mat.pbr("uti_espejo", "#CFE3EC", rugosidad=.03,
                                                                                   metal=1.0), .002)
    espejo.add(tubo([(-.09, -.01, .05), (-.15, -.005, .025), (-.19, 0, .022)], .022, 10), gris)
    piezas.append(espejo)
    placa = Acum()
    V, F = prisma(rect_redondo(.34, .17, .016), -.004, .004)
    V = np.c_[V[:, 0], V[:, 2], V[:, 1]]
    V, F = trocear((V, F), .02)
    V[:, 2] += .9 * np.maximum(V[:, 0] - .03, 0) ** 1.5
    placa.add((V, F), blanco())
    for x in (-.12, .0):
        placa.add(cilindro((x, .06, .0), (x, .06, .007), .009, 12), chapa)
    V, F = marco(rect_redondo(.31, .14, .012), rect_redondo(.295, .125, .008), 0, .003)
    V = np.c_[V[:, 0], V[:, 2], V[:, 1] + .0035]
    V, F = trocear((V, F), .02)
    V[:, 2] += .9 * np.maximum(V[:, 0] - .03, 0) ** 1.5
    placa.add((V, F), negro())
    piezas.append(placa)
    tuerca = Acum()
    hexa = circulo(.036, 6)
    V, F = marco(hexa, circulo(.018, 6), 0, .028)
    tuerca.add((np.c_[V[:, 0], V[:, 2], V[:, 1]], F), chapa, .004)
    piezas.append(tuerca)
    muelle = Acum()
    muelle.add(tubo([((i / 24) * .032 - .11, .045 * math.cos(2 * PI * i / 24), .045 * math.sin(2 * PI * i / 24) + .053)
                     for i in range(24 * 7 + 1)], .008, 8), acero("uti_muelle", "#596068", .35))
    piezas.append(muelle)
    faro = Acum()
    faro.add(torno([(0, 0), (.075, 0), (.085, .02), (.082, .03), (0, .012)], 32), metal, .002)
    faro.add(torno([(.072, .02), (.06, .042), (.035, .056), (0, .062)], 32),
             mat.pbr("uti_faro", "#EAF6FF", rugosidad=.05, barniz=1.0, emision="#EAF6FF", fuerza=.3))
    piezas.append(faro)
    for i, ac in enumerate(piezas):
        V = np.concatenate(ac.V)
        centro = (V.max(0) + V.min(0)) / 2
        dz = -V[:, 2].min()
        o = ac.objeto(f"{N}_trozo_{i:02d}", col, raiz, origen=centro)
        o.location = ((i % 4 - 1.5) * .55, (i // 4 - 1) * .4, centro[2] + dz)
    return raiz


def pintar_trozos(pieza, color):
    """`color` en '#RRGGBB'. Para usar dos colores, trae la pieza dos veces."""
    p = _partes(pieza)
    for m in p["trozo_00"].data.materials:
        if "_pintura" in m.name:
            m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = mat._color(color)


def construir_vidrios():
    """30 cubitos `vidrio_00`...`vidrio_29` de vidrio templado, esparcidos en 1 x 0,7 m."""
    N = "uti_vidrios"
    col, raiz = biblioteca.raiz_nueva(N)
    m = mat.pbr("uti_vidrio", "#BFF0EA", rugosidad=.04, barniz=1.0, emision="#7FD8D0", fuerza=.12)
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Transmission Weight"].default_value = .85
    b.inputs["IOR"].default_value = 1.5
    rnd = random.Random(9)
    for i in range(30):
        d = [rnd.uniform(.018, .034) for _ in range(3)]
        V, F = caja(d)
        V = V + np.array([[rnd.uniform(-.004, .004) for _ in range(3)] for _ in V])
        V = transformar(V, rot(rnd.uniform(-.3, .3), rnd.uniform(-.3, .3), rnd.uniform(0, 6.28)))
        a = Acum().add((V, F), m, .0025, 1)
        o = a.objeto(f"{N}_vidrio_{i:02d}", col, raiz, suave=False)
        o.location = (rnd.gauss(0, .2), rnd.gauss(0, .13), -V[:, 2].min())
    return raiz


def _cinta(funcion, largo, alto=.12):
    """Cinta amarilla con «OTRA VEZ» repetido, doblada según `funcion(s, y, t)`."""
    amarillo = mat.pbr("uti_cinta_amarilla", "#FFD21A", rugosidad=.42, barniz=.3)
    tinta = mat.pbr("uti_cinta_tinta", "#111113", rugosidad=.5)
    a = Acum()
    a.add(mapear(prisma([(0, -alto / 2), (largo, -alto / 2), (largo, alto / 2), (0, alto / 2)], -.0012, .0012),
                 funcion, .045), amarillo)
    frase = texto("OTRA VEZ", alto * .6, .0008, "Archivo-Black-400.ttf", bisel=0)
    ancho = np.ptp(frase[0][:, 0])
    hueco = alto * 1.25
    n = max(1, int(largo // (ancho + hueco)))
    paso = largo / n
    for i in range(n):
        for cara in (1, -1):
            V = frase[0].copy()
            V[:, 1] = -.0017 + V[:, 1] * .2
            if cara < 0:
                V *= np.array((-1, -1, 1))
            V[:, 0] += paso * (i + .5) - hueco / 2
            a.add(mapear((V, frase[1]), funcion, .03), tinta)
            x = paso * (i + 1) - hueco / 2 - alto * .2
            raya = [(x - alto * .28, -alto * .38), (x, -alto * .38), (x + alto * .36, alto * .38),
                    (x + alto * .08, alto * .38)]
            y0 = -.0019 if cara > 0 else .0014
            a.add(mapear(prisma(raya, y0, y0 + .0005), funcion, .03), tinta)
    return a


def construir_cinta():
    """`vueltas`: cinta enrollada a un tronco de 1,1 m centrado en el origen. `tira`: 6 m ondulada por +X."""
    N = "uti_cinta"
    col, raiz = biblioteca.raiz_nueva(N)
    R = .57

    def enrollar(s, y, t):
        a = s / R
        r = R - y + .004 * (s / R / (2 * PI)) + .006 * math.sin(s * 9)
        h = .74 + .128 * (a / (2 * PI)) + .035 * math.sin(a + .6)
        return (r * math.sin(a - PI), -r * math.cos(a - PI), h + t)

    largo = 2 * PI * R * 3
    _cinta(enrollar, largo).objeto(N + "_vueltas", col, raiz)

    def ondear(s, y, t):
        giro = .75 * math.sin(s * 2.1)
        cae = -.22 * math.sin(PI * s / 6.0)
        return (s + .7, y * math.cos(giro) - t * math.sin(giro) + .16 * math.sin(s * 3.1),
                .9 + cae + .07 * math.sin(s * 4.3) + y * math.sin(giro) + t * math.cos(giro))

    _cinta(ondear, 6.0).objeto(N + "_tira", col, raiz, origen=(.7, 0, .9))
    return raiz


# ---------------------------------------------------------------- generación

def generar(nombre):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    random.seed(sum(map(ord, nombre)))
    np.random.seed(sum(map(ord, nombre)))
    globals()["construir_" + nombre]()
    print("GUARDADO", biblioteca.guardar("uti_" + nombre))


def nombres():
    return [k[len("construir_"):] for k in globals() if k.startswith("construir_")]


if __name__ == "__main__":
    pedidos = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    for nombre_ in pedidos or nombres():
        generar(nombre_.removeprefix("uti_"))
