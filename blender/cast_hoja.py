"""Hoja de pruebas del reparto PSX: seis expresiones en primer plano, cuerpo entero y poses.

Uso (Blender):  blender -b -P cast_hoja.py -- <carpeta_salida> <personaje> [<personaje2> ...]
Guarda PNG a 540x960 (270x480 x2) y un resumen cast_hoja.json con triángulos y material por polígono.
"""
import json
import sys
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kit_lowpoly as kit  # noqa: E402
import cast_psx as cast  # noqa: E402

CLOSE = ((0, -.52, 1.62), (0, 0, 1.62), 60)
BODY = ((0, -3.0, .95), (0, 0, .92), 40)
MEDIO = ((0, -1.9, 1.25), (0, 0, 1.2), 50)
# Plano de cara con camisa: la cabeza llena ~40 % del alto y la camisa el resto.
BUSTO = ((0, -.88, 1.47), (0, 0, 1.47), 50)


def shot(path, build, camera):
    kit.limpiar()
    kit.fondo("#52A4DE")
    kit.iniciar({"start_frame": 1, "end_frame": 2, "id": 1}, 30)
    build()
    kit.camara_psx(camera[0], mira=camera[1], lente=camera[2])
    bpy.context.scene.camera.data.sensor_fit = "VERTICAL"
    bpy.context.scene.camera.data.sensor_height = 36
    kit.ajustes_psx("sala")
    scene = bpy.context.scene
    scene.render.resolution_percentage = 200
    scene.frame_set(1)
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)


def main():
    argv = sys.argv[sys.argv.index("--") + 1:]
    out = Path(argv[0]); out.mkdir(parents=True, exist_ok=True)
    report = {}
    for name in argv[1:]:
        for expr in cast.EXPRESSIONS:
            shot(out / f"{name}_{expr}.png", lambda: cast.personaje(character=name).expression(expr), CLOSE)
        for expr in cast.EXPRESSIONS:
            shot(out / f"{name}_busto_{expr}.png", lambda: cast.personaje(character=name).expression(expr), BUSTO)
        holder = {}
        def build_body():
            holder["c"] = cast.personaje(character=name).expression("neutra")
        shot(out / f"{name}_cuerpo.png", build_body, BODY)
        report[name] = {"triangulos": holder["c"].triangles,
                        "slots": list(holder["c"].mesh.data.get("psx_slots", [])),
                        "cuerpo": holder["c"].mesh.get("psx_body")}
        shot(out / f"{name}_medio.png", lambda: cast.personaje(character=name).expression("sonrisa").pose("senalar"), MEDIO)
        for pose in ("celebrar", "senalar", "agachado"):
            shot(out / f"{name}_pose_{pose}.png", lambda: cast.personaje(character=name).expression("sonrisa").pose(pose), BODY)
    (out / "cast_hoja.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("CAST_HOJA_OK", json.dumps(report))


main()
