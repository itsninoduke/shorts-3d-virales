"""Formas de apoyo para los lugares: cajas biseladas, tubos, tornos, extrusiones, textos y luces.

Todo cuelga de una `Obra`: colección y raíz propias, y cada objeto lleva el prefijo de la pieza.
"""
import math
import bmesh
import bpy
from mathutils import Matrix, Vector

import biblioteca
import materiales
import rutas

_FUENTES = {}


class Obra:
    """Lo que se está construyendo: nombre, colección y Empty raíz."""

    def __init__(self, nombre):
        self.nombre = nombre
        self.col, self.raiz = biblioteca.raiz_nueva(nombre)

    def n(self, parte):
        return f"{self.nombre}_{parte}"

    def objeto(self, parte, datos, padre=None, pos=None, rot=None):
        o = bpy.data.objects.new(self.n(parte), datos)
        self.col.objects.link(o)
        o.parent = padre or self.raiz
        if pos is not None:
            o.location = pos
        if rot is not None:
            o.rotation_euler = rot
        return o

    def vacio(self, parte, pos=(0, 0, 0), rot=(0, 0, 0), padre=None):
        o = self.objeto(parte, None, padre, pos, rot)
        o.empty_display_size = .08
        return o

    def de_bm(self, parte, bm, mat, padre=None, pos=None, rot=None, suave=True):
        me = bpy.data.meshes.new(self.n(parte))
        bm.normal_update()
        bm.to_mesh(me)
        bm.free()
        for m in (mat if isinstance(mat, (list, tuple)) else [mat]):
            me.materials.append(m)
        if suave:
            me.shade_smooth()
            me.set_sharp_from_angle(angle=math.radians(42))
        return self.objeto(parte, me, padre, pos, rot)

    def malla(self, parte, vertices, caras, mat, padre=None, pos=None, rot=None, suave=False):
        me = bpy.data.meshes.new(self.n(parte))
        me.from_pydata([tuple(v) for v in vertices], [], [tuple(c) for c in caras])
        me.validate(verbose=False)
        for m in (mat if isinstance(mat, (list, tuple)) else [mat]):
            me.materials.append(m)
        if suave:
            me.shade_smooth()
        return self.objeto(parte, me, padre, pos, rot)

    # -- sólidos -------------------------------------------------------------
    def caja(self, parte, dim, pos, mat, bisel=.01, seg=3, rot=None, padre=None):
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1)
        bmesh.ops.scale(bm, vec=dim, verts=bm.verts)
        _biselar(bm, min(bisel, min(dim) * .45), seg)
        return self.de_bm(parte, bm, mat, padre, pos, rot)

    def entre(self, parte, a, b, mat, bisel=.01, seg=3, padre=None):
        """Caja por sus dos esquinas opuestas."""
        dim = [abs(j - i) for i, j in zip(a, b)]
        return self.caja(parte, dim, [(i + j) / 2 for i, j in zip(a, b)], mat, bisel, seg, padre=padre)

    def extruido(self, parte, puntos, a0, a1, mat, eje="x", bisel=.02, seg=3, padre=None, pos=None, rot=None):
        """Polígono 2D extruido entre a0 y a1. eje x: puntos (y, z); eje y: (x, z); eje z: (x, y)."""
        hacer = {"x": lambda a, p: (a, p[0], p[1]), "y": lambda a, p: (p[0], a, p[1]),
                 "z": lambda a, p: (p[0], p[1], a)}[eje]
        bm = bmesh.new()
        v0 = [bm.verts.new(hacer(a0, p)) for p in puntos]
        v1 = [bm.verts.new(hacer(a1, p)) for p in puntos]
        k = len(puntos)
        bm.faces.new(v0)
        bm.faces.new(v1[::-1])
        for i in range(k):
            bm.faces.new((v0[i], v1[i], v1[(i + 1) % k], v0[(i + 1) % k]))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        if bisel:
            _biselar(bm, bisel, seg)
        return self.de_bm(parte, bm, mat, padre, pos, rot)

    def tubo(self, parte, puntos, radio, mat, lados=12, cerrado=False, padre=None, pos=None, rot=None):
        """Barrido circular por una línea de puntos. `radio` puede ser una lista, uno por punto."""
        pts = [Vector(p) for p in puntos]
        k = len(pts)
        radios = radio if isinstance(radio, (list, tuple)) else [radio] * k
        tangentes = []
        for i in range(k):
            a = pts[i - 1] if (i > 0 or cerrado) else pts[i]
            b = pts[(i + 1) % k] if (i < k - 1 or cerrado) else pts[i]
            tangentes.append((b - a).normalized())
        lado = tangentes[0].orthogonal().normalized()
        anillos = []
        for i in range(k):
            t = tangentes[i]
            lado = (lado - t * lado.dot(t)).normalized()
            otro = t.cross(lado)
            anillos.append([pts[i] + (lado * math.cos(f) + otro * math.sin(f)) * radios[i]
                            for f in (2 * math.pi * j / lados for j in range(lados))])
        verts = [v for a in anillos for v in a]
        caras = []
        for i in range(k if cerrado else k - 1):
            i2 = (i + 1) % k
            for j in range(lados):
                j2 = (j + 1) % lados
                caras.append((i * lados + j, i * lados + j2, i2 * lados + j2, i2 * lados + j))
        if not cerrado:
            caras.append(tuple(range(lados))[::-1])
            caras.append(tuple((k - 1) * lados + j for j in range(lados)))
        o = self.malla(parte, verts, caras, mat, padre, pos, rot, suave=True)
        o.data.set_sharp_from_angle(angle=math.radians(50))
        return o

    def torno(self, parte, perfil, mat, lados=32, padre=None, pos=None, rot=None):
        """Sólido de revolución alrededor de Z. `perfil` = [(radio, z), ...] de abajo arriba."""
        verts, caras = [], []
        for j in range(lados):
            f = 2 * math.pi * j / lados
            c, s = math.cos(f), math.sin(f)
            verts += [(r * c, r * s, z) for r, z in perfil]
        k = len(perfil)
        for j in range(lados):
            j2 = (j + 1) % lados
            for i in range(k - 1):
                caras.append((j * k + i, j2 * k + i, j2 * k + i + 1, j * k + i + 1))
        o = self.malla(parte, verts, caras, mat, padre, pos, rot, suave=True)
        o.data.set_sharp_from_angle(angle=math.radians(40))
        return o

    def cilindro(self, parte, radio, alto, pos, mat, rot=None, lados=32, bisel=.004, padre=None):
        b = min(bisel, radio * .4, alto * .4)
        h = alto / 2
        perfil = [(0, -h), (radio - b, -h), (radio - b * .3, -h + b * .3), (radio, -h + b), (radio, h - b),
                  (radio - b * .3, h - b * .3), (radio - b, h), (0, h)]
        return self.torno(parte, perfil, mat, lados, padre, pos, rot)

    def bola(self, parte, radio, pos, mat, padre=None, escala=(1, 1, 1)):
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=3, radius=radio)
        bmesh.ops.scale(bm, vec=escala, verts=bm.verts)
        return self.de_bm(parte, bm, mat, padre, pos)

    def puntadas(self, parte, caminos, mat, paso=.018, largo=.011, grueso=.0022, padre=None):
        """Costuras: guiones cortos a lo largo de cada camino, todo en una sola malla."""
        verts, caras = [], []
        for camino in caminos:
            pts = [Vector(p) for p in camino]
            for a, b in zip(pts, pts[1:]):
                d = b - a
                t = d.normalized()
                u = t.orthogonal().normalized() * grueso
                w = t.cross(u).normalized() * grueso
                for i in range(int(d.length / paso)):
                    c = a + t * (i * paso + paso / 2)
                    base = len(verts)
                    for e in (-largo / 2, largo / 2):
                        verts += [c + t * e + u, c + t * e + w, c + t * e - u, c + t * e - w]
                    for j in range(4):
                        caras.append((base + j, base + (j + 1) % 4, base + 4 + (j + 1) % 4, base + 4 + j))
                    caras += [(base + 3, base + 2, base + 1, base), (base + 4, base + 5, base + 6, base + 7)]
        return self.malla(parte, verts, caras, mat, padre)

    # -- texto y luces -------------------------------------------------------
    def texto(self, parte, cuerpo, alto, pos, mat, fuente="Archivo-Black-400.ttf", ancho=None, grueso=.015,
              rot=(math.pi / 2, 0, 0), padre=None, interlinea=1.0):
        """Rótulo con volumen, centrado. `ancho` es el máximo en metros: se encoge si no cabe."""
        c = bpy.data.curves.new(self.n(parte), "FONT")
        if fuente not in _FUENTES or _FUENTES[fuente].name not in bpy.data.fonts:
            _FUENTES[fuente] = bpy.data.fonts.load(rutas.fuente(fuente), check_existing=True)
            _FUENTES[fuente].pack()
        c.font = _FUENTES[fuente]
        c.body = cuerpo
        c.size = alto
        c.space_line = interlinea
        c.align_x, c.align_y = "CENTER", "CENTER"
        c.extrude = grueso / 2
        c.bevel_depth = min(alto * .015, grueso * .3)
        c.bevel_resolution = 1
        c.materials.append(mat)
        o = self.objeto(parte, c, padre, pos, rot)
        if ancho:
            bpy.context.view_layer.update()
            real = o.dimensions.x
            if real > ancho:
                o.scale = (ancho / real,) * 2 + (1,)
        return o

    def area(self, parte, pos, hacia, tam, vatios, color=(1, 1, 1), padre=None):
        d = bpy.data.lights.new(self.n(parte), "AREA")
        d.shape = "RECTANGLE"
        d.size, d.size_y = tam
        d.energy, d.color = vatios, color
        o = self.objeto(parte, d, padre, pos)
        o.rotation_euler = mirar(pos, hacia)
        return o

    def punto(self, parte, pos, vatios, color=(1, 1, 1), radio=.05, padre=None):
        d = bpy.data.lights.new(self.n(parte), "POINT")
        d.energy, d.color, d.shadow_soft_size = vatios, color, radio
        return self.objeto(parte, d, padre, pos)


def _biselar(bm, ancho, seg):
    bordes = [e for e in bm.edges if len(e.link_faces) == 2 and e.calc_face_angle(0) > math.radians(20)]
    bmesh.ops.bevel(bm, geom=bordes, offset=ancho, segments=seg, profile=.5, affect="EDGES", clamp_overlap=True)


def mirar(desde, hacia):
    """Euler para que -Z local (cámara o luz) apunte de `desde` a `hacia`."""
    return (Vector(hacia) - Vector(desde)).to_track_quat("-Z", "Y").to_euler()


def redondeado(puntos, radio, pasos=6):
    """Redondea las esquinas de un polígono cerrado 3D."""
    pts = [Vector(p) for p in puntos]
    salida = []
    for i, p in enumerate(pts):
        a, b = pts[i - 1], pts[(i + 1) % len(pts)]
        r = min(radio, (a - p).length * .45, (b - p).length * .45)
        p0 = p + (a - p).normalized() * r
        p1 = p + (b - p).normalized() * r
        for k in range(pasos + 1):
            t = k / pasos
            salida.append(p0 * (1 - t) ** 2 + p * 2 * t * (1 - t) + p1 * t ** 2)
    return salida


def densificar(puntos, paso=.1, cerrado=True):
    pts = [Vector(p) for p in puntos]
    salida = []
    pares = zip(pts, pts[1:] + pts[:1]) if cerrado else zip(pts, pts[1:])
    for a, b in pares:
        k = max(1, int((b - a).length / paso))
        salida += [a.lerp(b, i / k) for i in range(k)]
    if not cerrado:
        salida.append(pts[-1])
    return salida


def base_plano(normal, arriba=(0, 0, 1)):
    """Matriz 3x3 cuyo Z local es `normal` y cuyo Y local tira hacia `arriba`."""
    frente = Vector(normal).normalized()
    lado = Vector(arriba).cross(frente).normalized()
    alto = frente.cross(lado)
    return Matrix([(lado[i], alto[i], frente[i]) for i in range(3)])


def vidrio(nombre, tinte=(.86, .93, .95), base=.025, canto=.35):
    """Vidrio fino que se ve igual por las dos caras (el `mat.cristal` común se vuelve espejo por detrás)."""
    m, n, l = materiales.nuevo(nombre)
    if n is None:
        return m
    n.remove(n["Principled BSDF"])
    t = n.new("ShaderNodeBsdfTransparent")
    t.inputs["Color"].default_value = (*tinte, 1)
    g = n.new("ShaderNodeBsdfGlossy")
    g.inputs["Roughness"].default_value = .02
    lw = n.new("ShaderNodeLayerWeight")
    pw = n.new("ShaderNodeMath")
    pw.operation = "POWER"
    pw.inputs[1].default_value = 4
    mr = n.new("ShaderNodeMapRange")
    mr.inputs["To Min"].default_value = base
    mr.inputs["To Max"].default_value = canto
    mx = n.new("ShaderNodeMixShader")
    l.new(lw.outputs["Facing"], pw.inputs[0])
    l.new(pw.outputs[0], mr.inputs["Value"])
    l.new(mr.outputs["Result"], mx.inputs[0])
    l.new(t.outputs[0], mx.inputs[1])
    l.new(g.outputs[0], mx.inputs[2])
    l.new(mx.outputs[0], n["Material Output"].inputs["Surface"])
    return m
