"""Intérprete de plan para el formato cartoon W22: short.json + lugares/<n>/construir.py -> escena de un plano.

Un `escenas.py` de short solo necesita:
    from escenas_toon import PLANOS_DE
    PLANOS = PLANOS_DE(__file__)
Cada lugar trae `lugares/<nombre>/construir.py` con `construir(k, plano) -> {punto: (x, y, z)}` (el ÚNICO código que
escribe el agente por historia, con el kit de kit_toon).
"""
import importlib.util
import json
import math
from pathlib import Path

POSE_BEAT = {"plantar": "plantar", "apisonar": "apisonar", "pie": "pie", "caminar": "caminar", "conducir": "volante",
             "senta": "senta", "hachazo": "hachazo", "sorprendido": "sorprendido", "tumbado": "tumbado",
             "senala": "senala", "brazos_arriba": "brazos_arriba"}
MOV_POSE = {"caminar": "caminar", "entrar_corriendo": "correr", "golpe_herramienta": "hachazo", "sentarse": "senta",
            "levantarse": "pie", "trepar": "agachado", "lanzar": "brazos_arriba", "doble_toma": "sorprendido",
            "asentir": "pie", "golpe_mesa": "apisonar", "paso_atras": "caminar", "risa": "brazos_arriba",
            "llevar_objeto": "caminar"}


def _cargar(path):
    spec = importlib.util.spec_from_file_location("lugar_" + Path(path).parent.name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _montar(k, short_dir, plano_id, shot=None):
    short_dir = Path(short_dir)
    plan = json.loads((short_dir / "short.json").read_text(encoding="utf-8"))
    p = next(x for x in plan["planos"] if x["id"] == plano_id)
    lug = p["set"]["lugar"]
    mod = _cargar(short_dir / "lugares" / lug / "construir.py")
    k.receta_luz(p["set"]["receta_luz"], expo_extra=p.get("exposicion", 0.0))
    puntos = mod.construir(k, p) or {}
    figs = {}
    a, b = p["a"], p["b"]
    for ac in p["actores"]:
        rep = plan["reparto"].get(ac["id"], {"base": "capataz"})
        pos = ac.get("en") or puntos.get("actor", (0, 0))
        z = pos[2] if len(pos) > 2 else 0
        fg = k.figura(ac["id"], rep.get("base", "capataz"), (pos[0], pos[1], z), rep.get("vestuario"))
        figs[ac["id"]] = fg
        pose0 = POSE_BEAT.get(ac["beats"][0].get("pose", "pie"), "pie")
        fg.pose(pose0, a)
        fg.expresion(ac["beats"][0].get("cara", "sonrisa"), a)
        for bt in ac["beats"]:
            fg.expresion(bt.get("cara", "sonrisa"), bt.get("cara_c", bt["c"]))
        mov = ac.get("movimiento")
        if mov:
            pose_m = MOV_POSE.get(mov["nombre"], "pie")
            cl = mov["claves"]
            fg.pose(pose0, max(a, cl[0]["c"]))
            fg.pose(pose_m, cl[min(len(cl) - 1, 1)]["c"])
            fg.pose(pose_m if mov["nombre"] in ("sentarse", "hachazo") else pose0, min(b, cl[-1]["c"]))
        if ac.get("mover"):
            (x0, y0), (x1, y1) = ac["mover"][0], ac["mover"][-1]
            fg.en((x0, y0, z), a)
            fg.en((x1, y1, z), b)
            k.base._set_interp(fg.raiz, "LINEAR")
        sit = puntos.get("asiento_" + ac["id"])
        conduce = isinstance(p.get("vehiculo"), dict) and p["vehiculo"].get("conductor") == ac["id"]
        se_sienta = pose0 == "senta" or (mov and MOV_POSE.get(mov["nombre"]) == "senta")
        if se_sienta and not (sit or conduce or ac.get("mover") or puntos.get("sin_asiento")):
            k.asiento((pos[0], pos[1], z), fg.raiz.scale[2])   # W72: nadie sentado en el aire
        if sit:
            fg.raiz.parent = puntos.get("_vehiculo_raiz")
            fg.raiz.location = sit
    veh = p.get("vehiculo")
    veh_tgt = None
    if isinstance(veh, dict):
        d0, d1 = veh.get("desde", [0, 0]), veh.get("hasta", veh.get("desde", [0, 0]))
        raiz, asientos = k.vehiculo(veh.get("tipo", "suv"), veh.get("color", "#e8e8e8"), (d0[0], d0[1], 0), veh.get("giro", 0))
        if d0 != d1:
            k.mover(raiz, (d0[0], d0[1], 0), (d1[0], d1[1], 0), a, b)
            # W60: la cámara apunta al punto medio del recorrido (antes miraba donde el auto empieza y lo cortaba)
            veh_tgt = ((d0[0] + d1[0]) / 2, (d0[1] + d1[1]) / 2, 1.7)
        if veh.get("roll") or veh.get("elev"):   # W60: auto volcado (ruedas arriba) o subido a un elevador: giro sobre su eje largo y altura
            raiz.rotation_euler = (math.radians(veh.get("roll", 0)), 0, math.radians(veh.get("giro", 0)))
            raiz.location = (d0[0], d0[1], veh.get("elev", 1.1))
        for ac in p["actores"]:
            if ac["id"] == veh.get("conductor") and ac["id"] in figs:
                # W60: el auto va escalado (1,45 x 1,22): el conductor cuelga de un asiento con la escala inversa
                # (antes salía 1,77 veces más grande que el resto y asomaba por el techo)
                fg = figs[ac["id"]]
                asiento = k.bpy.data.objects.new("asiento_" + ac["id"], None)
                k.bpy.context.collection.objects.link(asiento)
                asiento.parent = raiz
                asiento.location = asientos["conductor"]
                asiento.scale = tuple(1.0 / v for v in raiz.scale)
                fg.raiz.parent = asiento
                fg.raiz.location.x = fg.raiz.location.y = 0.0
    for ef in p.get("efectos", []):
        if ef in ("billetes", "impacto", "lluvia", "radial"):  # v2: sin «humo» (bolas grises flotando)
            k.efecto(ef, tuple(puntos.get("efecto", (0, 0, 1))))
    if p.get("cartel") and p.get("variante") not in ("flecha", "tocon"):  # v4: la flecha de bombillas ya lleva su propio cartel
        k.cartel(p["cartel"], tuple(p.get("cartel_pos") or puntos.get("cartel", (4, 0, 2.5))), tam=p.get("cartel_tam", 0.27))
    obj = p.get("objetivo")
    mov_ac = next((ac for ac in p["actores"] if ac.get("mover") and ac["id"] == (obj if isinstance(obj, str) else p["actores"][0]["id"])), None)
    if mov_ac is not None:  # actor que camina: la cámara mira el punto medio de su trayecto
        (x0, y0), (x1, y1) = mov_ac["mover"][0], mov_ac["mover"][-1]
        tgt = ((x0 + x1) / 2, (y0 + y1) / 2, 1.3)
    elif veh_tgt is not None and (obj is None or (isinstance(obj, str) and obj in figs)):
        tgt = veh_tgt
    elif isinstance(obj, str) and obj in figs:
        tgt = tuple(figs[obj].punto_cabeza())
    elif obj == "cartel" and p.get("cartel_pos"):
        tgt = tuple(p["cartel_pos"])
    elif isinstance(obj, str) and obj in puntos:
        tgt = puntos[obj]
    elif p["actores"]:
        tgt = tuple(figs[p["actores"][0]["id"]].punto_cabeza())
    else:
        tgt = puntos.get("centro", (0, 0, 1.2))
    cam = dict(p["camara"])
    if p.get("variante") in ("pov", "cabina") and puntos.get("cam_pov"):
        k.camara_pov(cam, puntos["cam_pov"], puntos.get("mira_pov", tgt), a, b)
        return figs
    k.camara_plano(cam, tgt, a, b, ancho_cabeza=0.48 if p["actores"] else puntos.get("ancho_ref", 1.0))
    import os
    if os.environ.get("W22_DEBUG"):
        c_ = k.bpy.context.scene.camera
        print("DBG cam", tuple(round(x, 2) for x in c_.location), "tgt", tuple(round(x, 2) for x in tgt),
              {i: (tuple(round(x, 2) for x in f_.raiz.location), tuple(round(x, 2) for x in f_.raiz.rotation_euler)) for i, f_ in figs.items()})
    return figs


def montar(k, short_dir, plano_id, shot=None):
    """Monta el plano y le pone el contorno de tinta a todo lo sólido (W22 v2)."""
    figs = _montar(k, short_dir, plano_id, shot)
    if hasattr(k, "tinta_global"):
        k.tinta_global()
    return figs


def PLANOS_DE(escenas_py):
    short = Path(escenas_py).resolve().parent
    plan = json.loads((short / "short.json").read_text(encoding="utf-8"))
    out = {}
    for i, p in enumerate(plan["planos"], 1):
        out[i] = (lambda k, shot, pid=p["id"]: montar(k, short, pid, shot))
    return out
