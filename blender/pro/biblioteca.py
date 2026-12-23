"""Biblioteca de piezas: guarda cada asset como .blend y lo trae a la escena con sus partes por nombre.

Un archivo `<nombre>.blend` contiene una colección `<nombre>`; dentro, un Empty raíz `<nombre>` y todo emparentado a él.
Las partes se piden sin prefijo: la pieza `veh_sheriff` con el objeto `veh_sheriff_rueda_DI` da `pieza["rueda_DI"]`.
"""
import re
import bpy
from mathutils import Vector
import rutas

_SUFIJO = re.compile(r"\.\d{3,}$")


class Pieza:
    def __init__(self, nombre, raiz, objetos):
        self.nombre, self.raiz, self.objetos = nombre, raiz, objetos
        self.partes = {}
        for o in objetos:
            base = _SUFIJO.sub("", o.name)
            if base.startswith(nombre + "_"):
                base = base[len(nombre) + 1:]
            self.partes[base] = o

    def __getitem__(self, parte):
        return self.partes[parte]

    def __contains__(self, parte):
        return parte in self.partes

    def poner(self, x=0.0, y=0.0, z=0.0, giro=0.0, escala=1.0):
        """Coloca la raíz. `giro` en radianes alrededor de Z."""
        self.raiz.location = (x, y, z)
        self.raiz.rotation_euler = (0.0, 0.0, giro)
        self.raiz.scale = (escala,) * 3
        return self

    def mundo(self, parte):
        bpy.context.view_layer.update()
        return self.partes[parte].matrix_world.translation.copy()

    def ocultar(self, si=True):
        for o in self.objetos:
            o.hide_render = o.hide_viewport = si


def coleccion(nombre, padre=None):
    c = bpy.data.collections.get(nombre) or bpy.data.collections.new(nombre)
    padre = padre or bpy.context.scene.collection
    if c.name not in padre.children:
        padre.children.link(c)
    return c


def raiz_nueva(nombre):
    """Colección y Empty raíz para construir una pieza desde cero."""
    c = coleccion(nombre)
    r = bpy.data.objects.new(nombre, None)
    r.empty_display_size = .3
    c.objects.link(r)
    return c, r


def malla(nombre, vertices, caras, material=None, col=None, padre=None, suave=False):
    """Objeto de malla desde listas o arreglos; `material` puede ser uno o una lista."""
    me = bpy.data.meshes.new(nombre)
    me.from_pydata([tuple(v) for v in vertices], [], [tuple(int(i) for i in c) for c in caras])
    me.validate(verbose=False)
    for m in (material if isinstance(material, (list, tuple)) else [material]):
        if m:
            me.materials.append(m)
    if suave:
        me.shade_smooth()
    o = bpy.data.objects.new(nombre, me)
    (col or bpy.context.scene.collection).objects.link(o)
    if padre:
        o.parent = padre
    return o


def guardar(nombre):
    """Guarda la colección `nombre` como biblioteca, con imágenes empaquetadas."""
    c = bpy.data.collections[nombre]
    rutas.LIB.mkdir(parents=True, exist_ok=True)
    for im in bpy.data.images:
        if im.source == "FILE" and not im.packed_file and im.has_data:
            im.pack()
    destino = str(rutas.LIB / f"{nombre}.blend")
    bpy.data.libraries.write(destino, {c}, fake_user=True, compress=False)
    return destino


def traer(nombre, col=None):
    """Añade una copia de la pieza a la escena y devuelve `Pieza`."""
    with bpy.data.libraries.load(str(rutas.LIB / f"{nombre}.blend"), link=False) as (origen, destino):
        destino.collections = [nombre]
    c = destino.collections[0]
    (col or bpy.context.scene.collection).children.link(c)
    objetos = list(c.all_objects)
    raiz = next(o for o in objetos if o.type == "EMPTY" and _SUFIJO.sub("", o.name) == nombre)
    return Pieza(nombre, raiz, objetos)


def hijos_de(raiz):
    """La raíz y todo lo que cuelga de ella, rama por rama."""
    return [raiz, *(o for hijo in reversed(tuple(raiz.children)) for o in hijos_de(hijo))]


def caja(objetos):
    """Mínimo y máximo en mundo de una lista de objetos."""
    bpy.context.view_layer.update()
    pts = [o.matrix_world @ Vector(v) for o in objetos if o.type == "MESH" for v in o.bound_box]
    return Vector(map(min, zip(*pts))), Vector(map(max, zip(*pts)))
