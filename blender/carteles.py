"""Rectángulos en pantalla de los carteles con texto, para que los subtítulos no los tapen.

Cartel = todo objeto de texto (FONT) visible de la escena, junto con su placa (los hermanos del rótulo).
Salida: carteles.json = {"planos": {id: {cuadro: [[x0, y0, x1, y1], ...]}}}, en fracciones del cuadro con
el origen arriba a la izquierda. Se escribe al renderizar el plano (o con `build_shots.py --mode carteles`).
"""
import json
from pathlib import Path

PASO = 2            # se proyecta 1 de cada 2 cuadros (y siempre el último)
ALTO_MINIMO = .012  # un texto más bajo que esto no se lee: no hace falta esquivarlo


def _piezas(texto):
    """El texto y su placa. Si cuelga de un rótulo (vacío «Rotulo»), todas sus mallas."""
    padre = texto.parent
    if padre is not None and padre.name.startswith("Rotulo"):
        return [texto] + [h for h in padre.children if h.type == "MESH"]
    return [texto]


def rectangulos(scene):
    """Rectángulos de los carteles en el cuadro actual de la escena."""
    from bpy_extras.object_utils import world_to_camera_view
    from mathutils import Vector
    camara = scene.camera
    out = []
    for ob in scene.objects:
        if ob.type != "FONT" or ob.hide_render:
            continue
        xs, ys = [], []
        for pieza in _piezas(ob):
            for esquina in pieza.bound_box:
                v = world_to_camera_view(scene, camara, pieza.matrix_world @ Vector(esquina))
                if v.z <= 0:      # detrás de la cámara
                    continue
                xs.append(v.x)
                ys.append(1 - v.y)
        if not xs:
            continue
        x0, x1 = max(0.0, min(xs)), min(1.0, max(xs))
        y0, y1 = max(0.0, min(ys)), min(1.0, max(ys))
        if x1 > x0 and y1 - y0 >= ALTO_MINIMO:
            out.append([round(x0, 4), round(y0, 4), round(x1, 4), round(y1, 4)])
    return out


def exportar(scene, ruta, plano_id, paso=PASO):
    """Proyecta todo el plano (frame_start..frame_end) y lo funde en `ruta` (un proceso por plano)."""
    cuadros = list(range(scene.frame_start, scene.frame_end + 1, paso))
    if cuadros[-1] != scene.frame_end:
        cuadros.append(scene.frame_end)
    datos_plano = {}
    for fr in cuadros:
        scene.frame_set(fr)
        datos_plano[str(fr)] = rectangulos(scene)
    ruta = Path(ruta)
    try:
        datos = json.loads(ruta.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        datos = {"planos": {}}
    datos.setdefault("planos", {})[str(plano_id)] = datos_plano
    ruta.write_text(json.dumps(datos), encoding="utf-8")
    scene.frame_set(scene.frame_start)
