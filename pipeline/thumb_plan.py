"""Contrato de miniaturas; solo biblioteca estándar, también se importa en Blender.

Las cajas usan [izquierda, arriba, ancho, alto], normalizadas a 0–1.
En paneles, las cajas de objetos son locales a su columna; las etiquetas son globales.
"""
import math
import re


POSES_HUMANO = ("relajado", "bolsillos", "espalda", "senalar_R", "empujar", "de_la_mano",
                "sentado_cruzado", "sentado_bebe", "mirar_abajo")
MODOS_HUMANO = ("arcilla", "holograma", "real")
PROPS = ("celular", "paquete", "atm", "maletin", "billetes", "asset", "cajero", "carrito", "monedas", "carton")
MALETIN = ("billetes", "pistolas", "vacio")
FONDOS = ("radial", "flat", "vertical", "concreto")
EDGE_MIN_LUMA = .22  # el borde del degradado radial no puede hundir las esquinas (qa_thumb: esquinas >= 0,15)


def lift_edge(hex_color, minimum=EDGE_MIN_LUMA):
    """Aclara hacia el gris azulado un borde demasiado oscuro; no toca los que ya cumplen."""
    r, g, b = (int(hex_color[i:i+2], 16) for i in (1, 3, 5))
    luma = (.2126*r + .7152*g + .0722*b)/255
    if luma >= minimum:
        return hex_color.upper()
    k = (minimum - luma)/(1 - luma)
    r, g, b = (round(v + (255 - v)*k) for v in (r, g, b))
    return f"#{r:02X}{g:02X}{b:02X}"


def validar_fondo(background):
    if background.get("type") not in FONDOS:
        raise ValueError("background.type debe ser radial, flat, vertical o concreto")
    t = background["type"]
    if t == "radial":
        keys = ("center", "edge")
    elif t == "flat":
        keys = ("color",)
    elif t == "vertical":
        keys = ()
        stops = background.get("stops")
        if not isinstance(stops, list) or len(stops) not in (2, 3):
            raise ValueError("background.stops necesita 2 o 3 colores")
        for c in stops:
            color(c)
    else:
        keys = ("oscuro", "claro")
    for k in keys:
        color(background[k])


def default_plan(panel_count=0):
    plan = {
        "version": 1, "size": [2560, 1440], "variant": "escena",
        "background": {"type": "radial", "center": "#B8BCC6", "edge": "#2F3644"},
        "camera": {"location": [6, -9, 8], "target": [0, 0, 1], "ortho_scale": 9},
        "figures": [{"id": "figura_1", "model": "lowpoly", "color": "#F28C28",
                     "pose": "mirando", "rotation": 70, "bbox": [.31, .26, .20, .64]}],
        "props": [{"id": "celular", "kind": "celular", "rotation": 8, "bbox": [.56, .20, .30, .66]}],
        "labels": [
            {"text": "TÚ", "bbox": [.17, .11, .16, .15], "background": "#DF101A",
             "color": "#FFFFFF", "target": [.36, .38]},
            {"text": "ALGORITMO", "bbox": [.60, .05, .32, .13], "background": "#FFFFFF",
             "color": "#101010", "target": [.70, .27]},
        ],
        "panels": [], "font": "recursos/fonts/Anton-400.ttf",
        "notes": ["Geometría propia; sustituye los props por assets CC0 si lo necesitas."],
    }
    if panel_count:
        if panel_count not in (2, 3):
            raise ValueError("Elige 2 o 3 paneles")
        plan.update(variant="paneles", figures=[], props=[], labels=[])
        for i, (title, color, pose) in enumerate(zip(
                ("MAÑANA", "TARDE", "NOCHE"), ("#B4561A", "#1E7A5A", "#5B3E8C"),
                ("mirando", "cruzados", "senalando"))):
            if i >= panel_count:
                break
            plan["panels"].append({"title": title, "color": color,
                "figures": [{"id": f"figura_{i+1}", "model": "lowpoly", "color": "#D9DEE6",
                             "pose": pose, "rotation": -15, "bbox": [.13, .27, .74, .68]}],
                "props": []})
    return plan


def number(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{name}: se requiere un número finito")
    return value


def color(value):
    if not isinstance(value, str) or not re.fullmatch(r"#[0-9A-Fa-f]{6}", value):
        raise ValueError(f"Color inválido: {value!r}; usa #RRGGBB")


def box(value):
    if not isinstance(value, (list, tuple)) or len(value) != 4:
        raise ValueError("bbox debe ser [izquierda, arriba, ancho, alto]")
    x, y, w, h = [number(v, "bbox") for v in value]
    if not (0 <= x < 1 and 0 <= y < 1 and w > 0 and h > 0 and x+w <= 1.000001 and y+h <= 1.000001):
        raise ValueError(f"bbox fuera del cuadro: {value}")


def text_blocks(plan):
    blocks = list(plan.get("labels", []))
    panels = plan.get("panels", []) if plan["variant"] == "paneles" else []
    for i, panel in enumerate(panels):
        blocks.append({"text": panel["title"], "bbox": [(i+.06)/len(panels), .065, .88/len(panels), .14],
                       "background": None, "color": "#FFFFFF"})
    return blocks


def validate_plan(plan):
    if not isinstance(plan, dict) or plan.get("version") != 1:
        raise ValueError("thumb_plan.json debe tener version: 1")
    if plan.get("variant") not in ("escena", "paneles"):
        raise ValueError("variant debe ser escena o paneles")
    size = plan.get("size")
    if not isinstance(size, list) or len(size) != 2 or any(type(v) is not int for v in size):
        raise ValueError("size debe contener dos enteros")
    if size[0] < 1280 or size[1] < 720 or size[0]*9 != size[1]*16 or max(size) > 8192:
        raise ValueError("size exige 16:9, mínimo 1280x720 y máximo 8192 px")
    background = plan["background"]
    validar_fondo(background)
    cam = plan["camera"]
    for key in ("location", "target"):
        if len(cam[key]) != 3:
            raise ValueError(f"camera.{key} requiere tres coordenadas")
        for v in cam[key]:
            number(v, key)
    if cam.get("type", "ortho") not in ("ortho", "persp"):
        raise ValueError("camera.type debe ser ortho o persp")
    if cam["location"][2] <= cam["target"][2]:
        raise ValueError("La cámara debe mirar desde arriba")
    if cam.get("type", "ortho") == "ortho" and number(cam["ortho_scale"], "ortho_scale") <= 0:
        raise ValueError("La cámara ortográfica necesita ortho_scale positivo")
    if cam.get("type") == "persp" and not 15 <= number(cam.get("lens", 50), "lens") <= 200:
        raise ValueError("camera.lens debe estar entre 15 y 200 mm")
    panels = plan.get("panels", [])
    if plan["variant"] == "paneles" and len(panels) not in (2, 3):
        raise ValueError("Se requieren 2 o 3 paneles")
    if plan["variant"] == "escena" and panels:
        raise ValueError("Una escena no puede contener paneles")
    groups = panels if plan["variant"] == "paneles" else [plan]
    ids = set()
    for group in groups:
        if group in panels:
            color(group["color"])
        if group in panels and group.get("background"):
            validar_fondo(group["background"])
        for kind in ("figures", "props"):
            if not isinstance(group.get(kind), list):
                raise ValueError(f"{kind} debe ser una lista")
            for item in group[kind]:
                if not isinstance(item.get("id"), str) or not item["id"] or item["id"] in ids:
                    raise ValueError("Cada objeto necesita un id único")
                ids.add(item["id"])
                box(item["bbox"])
                number(item.get("rotation", 0), "rotation")
                if item.get("fit", "h") not in ("h", "w", "hw"):
                    raise ValueError("fit debe ser h, w o hw")
                if kind == "figures":
                    color(item["color"])
                    if item.get("model") == "humano":
                        if item.get("pose") not in POSES_HUMANO:
                            raise ValueError("Figura humano: pose desconocida; usa "+", ".join(POSES_HUMANO))
                        modo = item.get("spec", {}).get("modo", "real")
                        if modo not in MODOS_HUMANO:
                            raise ValueError("spec.modo debe ser arcilla, holograma o real")
                    elif item.get("model") == "glb":
                        if not item.get("glb"):
                            raise ValueError("Figura glb: indica la ruta glb (la generas tú; no se distribuye)")
                    elif item.get("model") != "lowpoly" or item.get("pose") not in ("mirando", "cruzados", "senalando"):
                        raise ValueError("Figura: model=lowpoly (pose=mirando, cruzados o senalando) o model=humano")
                elif item.get("kind") not in PROPS:
                    raise ValueError("Prop desconocido: usa "+", ".join(PROPS))
                elif item.get("kind") == "maletin" and item.get("contenido", "billetes") not in MALETIN:
                    raise ValueError("maletin.contenido: usa "+", ".join(MALETIN))
                elif item["kind"] == "asset" and not item.get("path"):
                    raise ValueError("Un prop asset requiere path")
    blocks = text_blocks(plan)
    if not 1 <= len(blocks) <= 3:
        raise ValueError("Se requieren de 1 a 3 bloques de texto, incluidos los títulos de panel")
    for block in blocks:
        if not isinstance(block.get("text"), str) or not block["text"].strip() or len(block["text"]) > 80:
            raise ValueError("Texto vacío o mayor que 80 caracteres")
        box(block["bbox"])
        color(block["color"])
        if block.get("background") is not None:
            color(block["background"])
        if "target" in block:
            target = block["target"]
            if len(target) != 2 or not all(0 <= number(v, "target") <= 1 for v in target):
                raise ValueError("target necesita dos coordenadas entre 0 y 1")
    if not ids:
        raise ValueError("Añade al menos una figura o prop")
    return plan
