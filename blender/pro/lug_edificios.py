"""Trae los edificios GLB, los endereza (muros paralelos a los ejes) y los normaliza.

Queda: fachada mirando a -Y en y = 0, centrado en x = 0, base en z = 0, con el alto pedido en metros.
Como script (`run.sh lug_edificios.py`) saca las cuatro caras de cada uno para elegir el frente.
"""
import math
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bpy
import numpy as np
from mathutils import Matrix, Vector
import rutas  # noqa: E402

GLB = Path(os.environ.get("CARTOON_EDIFICIOS", str(rutas.LIB / "glb/edificios")))


def importar(nombre):
    """Importa `<nombre>.glb` y devuelve un solo objeto de malla con la transformación aplicada."""
    antes = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(GLB / f"{nombre}.glb"))
    nuevos = [o for o in bpy.data.objects if o not in antes]
    mallas = [o for o in nuevos if o.type == "MESH"]
    bpy.context.view_layer.update()
    for o in mallas:
        mundo = o.matrix_world.copy()
        o.parent = None
        o.rotation_mode = "XYZ"
        o.data.transform(mundo)
        o.matrix_world = Matrix.Identity(4)
    for o in nuevos:
        if o.type != "MESH":
            bpy.data.objects.remove(o)
    if len(mallas) > 1:
        with bpy.context.temp_override(active_object=mallas[0], selected_editable_objects=mallas):
            bpy.ops.object.join()
    return mallas[0]


def _vertices(o):
    v = np.empty(len(o.data.vertices) * 3, np.float32)
    o.data.vertices.foreach_get("co", v)
    return v.reshape(-1, 3)


def _normales(o):
    n = len(o.data.polygons)
    nor, area = np.empty(n * 3, np.float32), np.empty(n, np.float32)
    o.data.polygons.foreach_get("normal", nor)
    o.data.polygons.foreach_get("area", area)
    return nor.reshape(-1, 3), area


def enderezar(o):
    """Giro en Z que alinea los muros (normales horizontales) con los ejes."""
    nor, area = _normales(o)
    muro = np.abs(nor[:, 2]) < .25
    ang = np.arctan2(nor[muro, 1], nor[muro, 0]) % (math.pi / 2)
    hist, bordes = np.histogram(ang, bins=180, range=(0, math.pi / 2), weights=area[muro])
    hist = np.convolve(np.concatenate([hist[-3:], hist, hist[:3]]), np.ones(5) / 5, "same")[3:-3]
    pico = int(np.argmax(hist))
    centro = (bordes[pico] + bordes[pico + 1]) / 2
    dif = (ang - centro + math.pi / 4) % (math.pi / 2) - math.pi / 4
    cerca = np.abs(dif) < math.radians(4)
    fino = centro + float(np.average(dif[cerca], weights=area[muro][cerca]))
    o.data.transform(Matrix.Rotation(-fino, 4, "Z"))


def plano_fachada(o):
    """y del muro principal que mira a -Y (no el toldo ni los escalones)."""
    nor, area = _normales(o)
    centros = np.empty(len(o.data.polygons) * 3, np.float32)
    o.data.polygons.foreach_get("center", centros)
    centros = centros.reshape(-1, 3)
    v = _vertices(o)
    alto = v[:, 2].max() - v[:, 2].min()
    sel = (nor[:, 1] < -.9) & (centros[:, 2] > v[:, 2].min() + alto * .12)
    hist, bordes = np.histogram(centros[sel, 1], bins=120, weights=area[sel])
    fuertes = np.nonzero(hist > hist.max() * .35)[0]
    i = int(fuertes[0]) if len(fuertes) else int(np.argmax(hist))
    return float((bordes[i] + bordes[i + 1]) / 2)


def normalizar(o, cara, alto):
    """`cara` (0-3) es cuántos cuartos de vuelta hay que dar para que el frente mire a -Y."""
    o.data.transform(Matrix.Rotation(cara * math.pi / 2, 4, "Z"))
    v = _vertices(o)
    k = alto / float(v[:, 2].max() - v[:, 2].min())
    o.data.transform(Matrix.Scale(k, 4))
    v = _vertices(o)
    medio = v[v[:, 2] > v[:, 2].min() + alto * .5]
    x = float(medio[:, 0].min() + medio[:, 0].max()) / 2
    o.data.transform(Matrix.Translation((-x, -plano_fachada(o), -float(v[:, 2].min()))))
    o.data.update()
    return o


def _vistas():
    import lug_pruebas as p
    p.escena_vacia()
    p.preparar_render(16, 500, 500)
    p.mundo("#C8CCD2", .9)
    p.sol(2.5, elevacion=45, azimut=25)
    salida = p.SALIDA / "edificios"
    salida.mkdir(parents=True, exist_ok=True)
    for ruta in sorted(GLB.glob("*.glb")):
        o = importar(ruta.stem)
        enderezar(o)
        v = _vertices(o)
        o.data.transform(Matrix.Translation((-float(v[:, 0].mean()), -float(v[:, 1].mean()), -float(v[:, 2].min()))))
        v = _vertices(o)
        tam = float(max(v.max(0) - v.min(0)))
        alto = float(v[:, 2].max())
        cam = p.camara((0, -tam * 4, alto / 2), (0, 0, alto / 2), 50)
        cam.data.type = "ORTHO"
        cam.data.ortho_scale = tam * 1.15
        for cara in range(4):
            o.rotation_euler.z = cara * math.pi / 2
            bpy.context.scene.camera = cam
            bpy.context.scene.render.filepath = str(salida / f"{ruta.stem}_{cara}.png")
            bpy.ops.render.render(write_still=True)
        dim = v.max(0) - v.min(0)
        print("MEDIDA", ruta.stem, [round(float(x), 3) for x in dim], len(o.data.polygons))
        bpy.data.objects.remove(o)


if __name__ == "__main__":
    _vistas()
