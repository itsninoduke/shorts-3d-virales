"""Blender simulado para las pruebas: ejecuta los kits de verdad y dice dónde queda cada pieza, sin abrir Blender.

Tiene padres, giros XYZ, claves (interpolación lineal) y mallas. No tiene luz, materiales ni modificadores: con él se
comprueba que un plano se construye, que nadie atraviesa un mueble y que lo que va en las manos sigue en las manos.
El aspecto se mira en las fotos fijas.

    with blender_simulado() as mundo:
        kit = mundo.kit("kit_roblox")
        kit.limpiar(); kit.iniciar(dict(start_frame=1, end_frame=36), 30, assets=carpeta)
        ...
        mundo.cuadro(20)
        puntos = mundo.vertices(objeto)      # en coordenadas del mundo
"""
import contextlib
import importlib
import math
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import patch

import numpy as np

BLENDER = Path(__file__).resolve().parents[1] / "blender"


def _giro(eje, angulo):
    e = np.asarray(eje, float)
    k = np.array([[0, -e[2], e[1]], [e[2], 0, -e[0]], [-e[1], e[0], 0]])
    return np.eye(3) + math.sin(angulo) * k + (1 - math.cos(angulo)) * k @ k


def _euler(e):      # orden XYZ de Blender
    return _giro((0, 0, 1), e[2]) @ _giro((0, 1, 0), e[1]) @ _giro((1, 0, 0), e[0])


class Vector(np.ndarray):
    def __new__(cls, v=(0, 0, 0)):
        return np.array([float(c) for c in v]).view(cls)
    x = property(lambda s: float(s[0]), lambda s, v: s.__setitem__(0, v))
    y = property(lambda s: float(s[1]), lambda s, v: s.__setitem__(1, v))
    z = property(lambda s: float(s[2]), lambda s, v: s.__setitem__(2, v))
    length = property(lambda s: float(np.linalg.norm(s)))

    def normalized(self):
        return self / self.length

    def to_track_quat(self, eje, _arriba):
        """El eje local Z (o -Z) apunta a este vector y el Y local queda lo más arriba posible."""
        z = np.array(self) / self.length * (-1 if eje[0] == "-" else 1)
        arriba = np.array([0., 0, 1] if abs(z[2]) < .9999 else [0., 1, 0])
        y = arriba - z * (arriba @ z)
        y /= np.linalg.norm(y)
        return Giro(np.column_stack([np.cross(y, z), y, z]))


class Giro:
    def __init__(self, r):
        self.r = r

    def __matmul__(self, v):
        return Vector(self.r @ np.array(list(v)))

    def to_euler(self):
        r = self.r
        return Vector((math.atan2(r[2, 1], r[2, 2]), math.asin(max(-1, min(1, -r[2, 0]))), math.atan2(r[1, 0], r[0, 0])))


class Matrix:
    def __init__(self, m=None):
        self.m = np.eye(4) if m is None else np.array(m, float)
    translation = property(lambda s: Vector(s.m[:3, 3]))

    def copy(self):
        return Matrix(self.m)

    def inverted(self):
        return Matrix(np.linalg.inv(self.m))

    def to_quaternion(self):
        return Giro(self.m[:3, :3] / np.linalg.norm(self.m[:3, :3], axis=0))

    def __matmul__(self, v):
        return Matrix(self.m @ v.m) if isinstance(v, Matrix) else Vector((self.m @ np.append(np.array(list(v)), 1))[:3])


class Comodin:
    """Acepta cualquier atributo, índice o llamada: materiales, luces, ajustes de render."""
    def __init__(self, **k):
        self.__dict__.update(k)

    def __setattr__(self, n, v):        # un vector asignado con una tupla se puede cambiar luego por componentes
        self.__dict__[n] = list(v) if n == "default_value" and isinstance(v, tuple) else v

    def __getattr__(self, n):
        if n.startswith("__"):
            raise AttributeError(n)
        self.__dict__[n] = Comodin()
        return self.__dict__[n]

    def __call__(self, *a, **k):
        return Comodin()

    def __getitem__(self, i):
        return self.__dict__.setdefault("_i", {}).setdefault(i, Comodin())

    def __setitem__(self, i, v):
        self.__dict__.setdefault("_i", {})[i] = v

    def __contains__(self, i):
        return True

    def __iter__(self):
        return iter(())

    def get(self, n, _defecto=None):
        return self[n]


class ConClaves:
    def __init__(self):
        self.claves, self.animation_data = {}, None

    def keyframe_insert(self, data_path, frame, index=-1):
        valor = getattr(self, data_path)
        self.claves.setdefault(data_path, {})[int(frame)] = np.array(valor, float)

    def animation_data_clear(self):
        self.claves.clear()

    def poner(self, cuadro):
        for prop, claves in self.claves.items():
            fr = sorted(claves)
            v = np.array([np.interp(cuadro, fr, c) for c in np.array([np.atleast_1d(claves[k]) for k in fr]).T])
            setattr(self, prop, tuple(v) if len(v) > 1 else float(v[0]))


class Malla:
    def __init__(self, nombre="", vertices=(), caras=()):
        self.name, self.materials, self.uv_layers = nombre, [], Comodin()
        self.from_pydata(vertices, (), caras)

    def from_pydata(self, vertices, _aristas, caras):
        self.vertices = [SimpleNamespace(co=[float(c) for c in v], index=i) for i, v in enumerate(vertices)]
        self.loops, self.polygons = [], []
        for cara in caras:
            indices = list(range(len(self.loops), len(self.loops) + len(cara)))
            self.loops += [SimpleNamespace(vertex_index=i) for i in cara]
            p = [np.array(self.vertices[i].co) for i in cara[:3]]
            n = np.cross(p[1] - p[0], p[2] - p[0])
            self.polygons.append(SimpleNamespace(vertices=cara, loop_indices=indices, use_smooth=False,
                                                 normal=tuple(n / (np.linalg.norm(n) or 1))))

    def update(self):
        pass


class Puntos(list):     # un punto de curva nuevo trae uno; `add` suma los demás
    def __init__(self):
        super().__init__([SimpleNamespace(co=None)])

    def add(self, n):
        self.extend(SimpleNamespace(co=None) for _ in range(n))


class Trazos(list):
    def new(self, _tipo):
        self.append(SimpleNamespace(points=Puntos(), bezier_points=Puntos()))
        return self[-1]


class Curva:
    def __init__(self, nombre, tipo):
        self.name, self.tipo, self.body, self.size, self.materials, self.splines = nombre, tipo, "", 1., [], Trazos()


class DatosCamara(ConClaves):
    def __init__(self):
        super().__init__()
        self.lens, self.dof = 50., Comodin()


def _campo(nombre):
    def poner(s, v):
        s.__dict__[nombre] = Vector(v)
        s.mundo.al_dia = False
    return property(lambda s: s.__dict__[nombre], poner)


class Objeto(ConClaves):
    location, rotation_euler, scale = _campo("_loc"), _campo("_rot"), _campo("_esc")

    def __init__(self, nombre, datos, mundo):
        super().__init__()
        self.name, self.data, self.mundo, self.parent, self.matrix_parent_inverse, self.enlazado = nombre, datos, mundo, None, Matrix(), False
        self.location, self.rotation_euler, self.scale = (0, 0, 0), (0, 0, 0), (1, 1, 1)
        self.modifiers, self.constraints = Comodin(), Comodin()
    children = property(lambda s: [o for o in s.mundo.objetos if o.parent is s])
    type = property(lambda s: {Malla: "MESH", type(None): "EMPTY"}.get(type(s.data), "OTRO"))

    @property
    def dimensions(self):
        if isinstance(self.data, Curva):
            lineas = self.data.body.split("\n")
            return Vector((max(map(len, lineas)) * self.data.size * .62, len(lineas) * self.data.size, 0))
        v = np.array([p.co for p in self.data.vertices])
        return Vector((v.max(0) - v.min(0)) * self.scale)

    def _antes(self):
        return self.parent._matriz() @ self.matrix_parent_inverse.m if self.parent else np.eye(4)

    def _matriz(self):
        m = np.eye(4)
        m[:3, :3], m[:3, 3] = _euler(self.rotation_euler) * np.array(self.scale), self.location
        return self._antes() @ m

    @property
    def matrix_world(self):
        """En Blender es la de la última actualización: leerla después de mover algo, sin update(), da la vieja."""
        assert self.mundo.al_dia, f"{self.name}: matrix_world sin bpy.context.view_layer.update()"
        return Matrix(self._matriz())

    @matrix_world.setter
    def matrix_world(self, m):
        base = Matrix(np.linalg.inv(self._antes()) @ m.m)
        self.scale = np.linalg.norm(base.m[:3, :3], axis=0)
        self.location, self.rotation_euler = base.translation, base.to_quaternion().to_euler()


class Objetos(list):
    def __init__(self, mundo):
        super().__init__()
        self.mundo = mundo

    def new(self, nombre, datos):
        self.append(Objeto(nombre, datos, self.mundo))
        return self[-1]

    def remove(self, o, do_unlink=True):
        list.remove(self, o)


class Mundo:
    def __init__(self):
        self.objetos, self.al_dia = Objetos(self), True
        self.escena = Comodin(camera=None, world=None, frame_current=1, frame_set=self.cuadro)
        coleccion = SimpleNamespace(objects=SimpleNamespace(link=lambda o: setattr(o, "enlazado", True)))
        self.escena.collection = coleccion
        self.contexto = SimpleNamespace(scene=self.escena, object=None, collection=coleccion,
                                        view_layer=SimpleNamespace(update=lambda: setattr(self, "al_dia", True)))
        nuevo = lambda f: SimpleNamespace(new=f, load=lambda *a, **k: Comodin())
        self.bpy = ModuleType("bpy")
        self.bpy.types = SimpleNamespace(Material=Comodin)
        self.bpy.context = self.contexto
        self.bpy.data = SimpleNamespace(
            objects=self.objetos, meshes=nuevo(Malla), curves=nuevo(Curva), cameras=nuevo(lambda n: DatosCamara()),
            **{k: nuevo(lambda n, *a: Comodin(name=n)) for k in ("materials", "lights", "images", "worlds", "fonts")})
        self.bpy.ops = SimpleNamespace(mesh=SimpleNamespace(
            primitive_cube_add=self.cubo, primitive_plane_add=self.plano, primitive_cylinder_add=self.cilindro,
            primitive_cone_add=self.cono, primitive_ico_sphere_add=self.esfera, primitive_uv_sphere_add=self.esfera,
            primitive_torus_add=self.toro),
            object=SimpleNamespace(transform_apply=self.aplicar))
        self.mathutils = ModuleType("mathutils")
        self.mathutils.Vector, self.mathutils.Matrix = Vector, Matrix

    def kit(self, nombre):
        return importlib.import_module(nombre)

    def cuadro(self, n):
        self.escena.frame_current = n
        for o in self.objetos:
            o.poner(n)
            if isinstance(o.data, ConClaves):
                o.data.poner(n)
        self.al_dia = True

    def vertices(self, *objetos):
        """Vértices en el mundo de esos objetos."""
        out = []
        for o in objetos:
            m, v = o._matriz(), np.array([p.co for p in o.data.vertices])
            out.append(v @ m[:3, :3].T + m[:3, 3])
        return np.vstack(out)

    def nombrados(self, *nombres):
        return [o for o in self.objetos if o.name in nombres]

    # mallas básicas
    def _malla(self, vertices, caras, location):
        o = self.contexto.object = self.objetos.new("", Malla("", vertices, caras))
        o.location, o.enlazado, self.al_dia = location, True, True

    def cubo(self, size=1, location=(0, 0, 0)):
        h = size / 2
        self._malla([(x, y, z) for x in (-h, h) for y in (-h, h) for z in (-h, h)],
                    [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)], location)

    def plano(self, size=1, location=(0, 0, 0)):
        h = size / 2
        self._malla([(-h, -h, 0), (h, -h, 0), (h, h, 0), (-h, h, 0)], [(0, 1, 2, 3)], location)

    def cono(self, vertices=32, radius1=1, radius2=0, depth=2, location=(0, 0, 0)):
        n = vertices
        aros = [(r * math.sin(2 * math.pi * i / n), r * math.cos(2 * math.pi * i / n), z)
                for r, z in ((radius1, -depth / 2), (radius2, depth / 2)) for i in range(n)]
        self._malla(aros, [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)], location)

    def cilindro(self, vertices=32, radius=1, depth=2, location=(0, 0, 0)):
        self.cono(vertices, radius, radius, depth, location)

    def esfera(self, radius=1, location=(0, 0, 0), **_):
        n, m = 16, 8
        v = [(radius * math.sin(math.pi * j / m) * math.cos(2 * math.pi * i / n),
              radius * math.sin(math.pi * j / m) * math.sin(2 * math.pi * i / n), radius * math.cos(math.pi * j / m))
             for j in range(m + 1) for i in range(n)]
        self._malla(v, [(j * n + i, j * n + (i + 1) % n, (j + 1) * n + (i + 1) % n, (j + 1) * n + i)
                        for j in range(1, m - 1) for i in range(n)], location)

    def toro(self, major_radius=1, minor_radius=.25, location=(0, 0, 0), major_segments=48, minor_segments=12):
        n, m = major_segments, minor_segments
        aro = lambda i: (math.cos(2 * math.pi * i / n), math.sin(2 * math.pi * i / n))
        v = [((major_radius + minor_radius * math.cos(2 * math.pi * j / m)) * aro(i)[0],
              (major_radius + minor_radius * math.cos(2 * math.pi * j / m)) * aro(i)[1],
              minor_radius * math.sin(2 * math.pi * j / m)) for i in range(n) for j in range(m)]
        self._malla(v, [(i * m + j, (i + 1) % n * m + j, (i + 1) % n * m + (j + 1) % m, i * m + (j + 1) % m)
                        for i in range(n) for j in range(m)], location)

    def aplicar(self, location=False, rotation=False, scale=True):
        o = self.contexto.object
        for v in o.data.vertices:
            v.co = [c * k for c, k in zip(v.co, o.scale)]
        o.scale = (1, 1, 1)


@contextlib.contextmanager
def blender_simulado():
    """Dentro del bloque, `import bpy` y los kits usan el Blender simulado; al salir no queda rastro en sys.modules."""
    mundo = Mundo()
    limpios = {k: v for k, v in sys.modules.items() if not k.startswith("kit_")}
    with patch.dict(sys.modules, {"bpy": mundo.bpy, "mathutils": mundo.mathutils}), patch.object(sys, "path", [str(BLENDER), *sys.path]):
        for k in [k for k in sys.modules if k not in limpios and k.startswith("kit_")]:
            del sys.modules[k]
        yield mundo
