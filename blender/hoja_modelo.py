"""Hoja de revisión de modelos: cada uno de frente y de lado, junto a una figura gris de 1,75 m (barra de 10 cm si
es pequeño). Uso:  blender -b -P blender/hoja_modelo.py -- salida.png carpeta_modelo [carpeta_modelo…]
"""
import json
import math
import sys
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kit_premium as P  # noqa: E402


def una(carpeta, png, giro):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    d = Path(carpeta)
    ficha = json.loads((d / "licencia.json").read_text(encoding="utf-8"))
    archivo = next(iter(sorted(d.rglob("*.glb")) + sorted(d.rglob("*.gltf"))))
    nuevos = P._importar(archivo)
    for o in nuevos:
        o.animation_data_clear()
    medida = float(ficha["medida_m"])
    P._colocar(d.name, nuevos, (0, 0, 0), giro, medida, ficha.get("eje", "alto"))
    gris = P.mat("#8a8a8a", .8)
    if medida < .4:
        P.caja("barra_10cm", (.1, .02, .02), (medida, 0, .01), gris)
        alto = medida * 1.3
    else:
        P.cilindro("persona", .17, 1.75, (medida * .6 + .45, 0, .875), gris)
        alto = max(1.9, medida)
    sc = bpy.context.scene
    def poner(nombre, dato, **propiedades):
        o = bpy.data.objects.new(nombre, dato)
        for clave, v in propiedades.items():
            setattr(o, clave, v)
        sc.collection.objects.link(o)
        return o

    lente = bpy.data.cameras.new("cam")
    lente.type, lente.ortho_scale = "ORTHO", alto * 1.5
    sc.camera = poner("cam", lente, location=(.2 if medida >= .4 else medida * .4, -8, alto * .45),
                      rotation_euler=(math.radians(90), 0, 0))
    foco = bpy.data.lights.new("sol", "SUN")
    foco.energy = 3
    poner("sol", foco, rotation_euler=(math.radians(45), 0, math.radians(25)))
    P._mundo((.8, .82, .85), .7)
    sc.render.engine = "CYCLES"
    sc.cycles.samples = 8
    P._gpu(sc)
    sc.render.resolution_x = sc.render.resolution_y = 360
    sc.view_settings.view_transform = "Standard"
    sc.render.filepath = str(png)
    bpy.ops.render.render(write_still=True)


def main():
    args = sys.argv[sys.argv.index("--") + 1:]
    salida, carpetas = Path(args[0]), args[1:]
    fotos = []
    for c in carpetas:
        for giro in (0, 90):
            png = salida.parent / f"_hoja_{Path(c).name}_{giro}.png"
            una(c, png, giro)
            fotos.append((Path(c).name, giro, png))
    hoja = bpy.data.images.new("hoja", 720, 360 * len(carpetas))
    import numpy as np
    lienzo = np.ones((360 * len(carpetas), 720, 4), np.float32)
    for i, (_, giro, png) in enumerate(fotos):
        img = bpy.data.images.load(str(png))
        px = np.array(img.pixels[:], np.float32).reshape(360, 360, 4)
        fila = len(carpetas) - 1 - i // 2              # la imagen de Blender empieza abajo
        lienzo[fila * 360:(fila + 1) * 360, (i % 2) * 360:(i % 2 + 1) * 360] = px
    hoja.pixels.foreach_set(lienzo.ravel())
    hoja.filepath_raw = str(salida)
    hoja.file_format = "PNG"
    hoja.save()
    print("HOJA_OK", salida, "orden:", [Path(c).name for c in carpetas])


if __name__ == "__main__":
    main()
