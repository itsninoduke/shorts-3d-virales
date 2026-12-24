"""Constructor de planos del low-poly largo (W20): lugares vestidos, props reales y cámara de 2 claves lineales.

Lee shot["spec"] y shot["camara_claves"] (pipeline/lowpoly_spec.py). Sin tramado, sin cuantización y sin vibración
de vértices: el aspecto PSX sale de 270x480, 1 muestra, filtro 0, texturas Closest y ampliación por píxel entero.
Props: modelos reales de Poly Haven (CC0) si el alumno los bajó (setup/descargar_psx.py --polyhaven <id>);
si no, cajas del tamaño real para que el plano se pueda revisar y el clay no dependa de la red.
"""
import sys
import math
import json
from pathlib import Path

from mathutils import Quaternion
import bpy

QUI = Path(__file__).resolve().parent      # carpeta de blender/
sys.path.insert(0, str(QUI))
HERE = QUI
import kit_lowpoly as kit  # noqa: E402
import sets_psx as sets  # noqa: E402
import cast_psx as cast  # noqa: E402
import special_psx as special  # noqa: E402

ROOT = HERE.parent
import os  # noqa: E402
PH_DIRS = [Path(os.environ["POLYHAVEN_CACHE"])] if os.environ.get("POLYHAVEN_CACHE") else []
PH_DIRS += [ROOT / "recursos" / "psx" / "polyhaven", Path.home() / ".cache/canal-faceless/polyhaven"]
PERSONAJE = {"protagonista": "nino", "amigo": "amigo", "medico": "medico", "mujer": "mujer", "anciano": "anciano"}
CATALOGO = json.loads((ROOT / "recursos" / "props_largo.json").read_text(encoding="utf-8"))["props"]
BOX = sets.box


# ------------------------------------------------------------------ actuación (W10): frase -> clip horneado -> rig
MOV_FRASE = {
    1: ["saltar_y_caer_en_pose"], 2: ["saludar", "caminar_alegre"], 3: ["saltar"], 4: ["estirarse"], 5: ["senalizar_arriba"],
    6: ["esperar"], 7: ["esperar"], 8: ["esperar"], 9: ["esperar"], 12: ["agacharse"], 13: ["agacharse"],
    14: ["dolor_cabeza"], 16: ["tropezar_y_recuperarse", "mirar_asustado", "mirar_asustado"],
    17: ["llorar"], 18: ["sentado_esperando"], 19: ["sentado_esperando"], 20: ["sentado_esperando"],
    21: ["quedarse_tumbado", "cruzar_brazos", "mirar_alrededor"],
    22: ["dolor_cuello", "pulgar_arriba"], 23: ["retorcerse"], 24: ["dolor_cabeza"], 25: ["mirar_asustado"],
    26: ["mirar_arriba"], 27: ["mirar_arriba"], 28: ["comer_con_la_mano"], 29: ["desplomarse", "mirar_asustado"],
    30: ["caer_de_espaldas"], 31: ["caminar"], 32: ["esperar"], 33: ["dolor_pie"], 34: ["dolor_cabeza"],
    35: ["levantar_peso", "levantar_peso"], 36: ["retar"], 37: ["pensar"], 38: ["caer_hacia_delante"],
    39: ["esperar"], 40: ["caer_hacia_delante"], 42: ["quedarse_tumbado"], 43: ["caminar", "senalar"],
}


# v3: acciones a medias del original (1: salto encogido a través del techo; 12: sentadilla honda con los brazos arriba;
# 23: caída boca abajo que se retuerce). (fracción del plano, pose, altura de la raíz, giro X de la raíz, giro Z de la raíz)
import os as _os  # noqa: E402
_V23 = float(_os.environ.get("W20_V23", "90"))
POSES_V3 = {
    "tuck": {"hips": (12, 0, 0), "thigh.L": (82, 0, 8), "thigh.R": (88, 0, -8), "shin.L": (-112, 0, 0), "shin.R": (-118, 0, 0),
             "upper_arm.L": (40, 0, 18), "upper_arm.R": (40, 0, -18), "forearm.L": (105, 0, 0), "forearm.R": (105, 0, 0),
             "spine": (14, 0, 0), "head": (-8, 0, 0)},
    "crouch1": {"hips": (35, 0, 0), "thigh.L": (70, 0, 0), "thigh.R": (70, 0, 0), "shin.L": (-95, 0, 0), "shin.R": (-95, 0, 0),
                "upper_arm.L": (50, 0, 10), "upper_arm.R": (50, 0, -10), "forearm.L": (60, 0, 0), "forearm.R": (60, 0, 0)},
    "sentadilla": {"hips": (38, 0, 0), "thigh.L": (96, 0, 10), "thigh.R": (96, 0, -10), "shin.L": (-128, 0, 0), "shin.R": (-128, 0, 0),
                   "upper_arm.L": (0, 0, 150), "upper_arm.R": (0, 0, -150), "forearm.L": (35, 0, 0), "forearm.R": (35, 0, 0),
                   "spine": (-8, 0, 0), "head": (-12, 0, 0)},
    "boca_abajo_a": {"thigh.L": (-55, 0, 0), "shin.L": (-75, 0, 0), "thigh.R": (10, 0, -8),
                     "upper_arm.L": (150, 0, 25), "upper_arm.R": (60, 0, -35), "forearm.R": (60, 0, 0), "head": (-30, 0, 0)},
    "abierto": {"thigh.L": (-18, 0, 22), "thigh.R": (-18, 0, -22), "shin.L": (-25, 0, 0), "shin.R": (-25, 0, 0),
                "upper_arm.L": (0, 0, 105), "upper_arm.R": (0, 0, -105), "forearm.L": (20, 0, 0), "forearm.R": (20, 0, 0),
                "head": (-10, 0, 0)},
    "boca_abajo_b": {"thigh.R": (-55, 0, 0), "shin.R": (-75, 0, 0), "thigh.L": (10, 0, 8),
                     "upper_arm.R": (150, 0, -25), "upper_arm.L": (60, 0, 35), "forearm.L": (60, 0, 0), "head": (-30, 0, 0)},
}
ACCION_V3 = {
    1: [(0.0, "crouch1", -.30, 0, 0), (.30, "tuck", .70, 0, 0), (1.0, "tuck", 1.55, 0, 0)],
    12: [(0.0, "crouch1", -.28, 0, 0), (.25, "sentadilla", -.46, 0, 0), (.8, "sentadilla", -.46, 0, 0), (1.0, "sentadilla", -.40, 0, 0)],
    23: [(0.0, "boca_abajo_a", .10, _V23, 0), (.5, "boca_abajo_b", .10, _V23, 0), (1.0, "boca_abajo_a", .10, _V23, 0)],
    # W56: hundimientos y caídas del original
    13: [(0.0, "crouch1", -.30, 0, 0), (1.0, "crouch1", -.30, 0, 0)],
    16: [(0.0, "crouch1", -.34, 0, 0), (1.0, "crouch1", -.38, 0, 0)],
    30: [(0.0, "abierto", .20, -_V23, 0), (1.0, "abierto", .20, -_V23, 0)],
    43: [(0.0, "abierto", .34, -_V23, 0), (1.0, "abierto", .34, -_V23, 0)],
    29: [(0.0, "sentadilla", -.12, 0, 0), (1.0, "sentadilla", -.12, 0, 0)],
}


def accion_v3(c, shot_id, f0, f1):
    import math as _m
    from motion_psx import POSES
    POSES.update(POSES_V3)
    for fr, nombre, z, rx, rz in ACCION_V3[shot_id]:
        frame = f0 + fr * (f1 - f0)
        vals = POSES[nombre]
        for bone in c.rig.pose.bones:
            bone.rotation_mode = "XYZ"
            v = vals.get(bone.name, (0, 0, 0))
            if bone.name == "root":
                v = (rx, 0, rz)
                bone.location = (0, z, 0)
            else:
                bone.location = (0, 0, 0)
            bone.rotation_euler = tuple(_m.radians(a) for a in v)
            bone.keyframe_insert(data_path="rotation_euler", frame=frame)
            bone.keyframe_insert(data_path="location", frame=frame)
    act = c.rig.animation_data.action
    import kit_lowpoly as _k
    for curve in _k._fcurves(act):
        for key in curve.keyframe_points:
            key.interpolation = "LINEAR"
    c.rig["psx_motion_source"] = "v3 manual"
    return True


def actuar(c, shot_id, i, start_frame):
    """Aplica el clip de la biblioteca de 228 movimientos (frase por plano y actor). True si lo aplicó."""
    frases = MOV_FRASE.get(shot_id)
    if not frases or i >= len(frases):
        return False
    try:
        sys.path.insert(0, str(ROOT))
        from pipeline import motion as lib
        import retarget
        sel = lib.seleccionar(frases[i], tomas=1)
        if not sel and frases[i].replace("_", " ") != frases[i]:
            sel = lib.seleccionar(frases[i].replace("_", " "), tomas=1)
        if not sel:
            return False
        retarget.aplicar(c.rig, sel["tomas"][0], "humano_lowpoly", inicio=start_frame)
        c.rig["psx_motion_source"] = "W10:" + sel["clip"]["nombre"]
        print(f"MOTION plano {shot_id}: «{frases[i]}» -> {sel['clip']['nombre']}")
        return True
    except Exception as exc:  # noqa: BLE001
        import traceback
        print(f"AVISO motion plano {shot_id}: {exc} :: " + traceback.format_exc().splitlines()[-3].strip())
        return False


# ------------------------------------------------------------------ props reales
def prop(nombre, loc=(0, 0, 0), rot=0.0, alto=None, color=None):
    """Prop por rol del catálogo. Imprime el tamaño real y corrige la escala (algunos modelos vienen x10)."""
    ficha = CATALOGO[nombre]
    alto = alto or ficha["alto"]
    archivo = None
    for base in PH_DIRS:
        carpeta = base / ficha["id"]
        if carpeta.is_dir():
            archivo = next(iter(sorted(carpeta.rglob("*.gltf")) + sorted(carpeta.rglob("*.glb"))), None)
            if archivo:
                break
    if archivo is None:
        w, d, h, c = ficha["fallback"]
        esc = alto / h
        return BOX(f"{nombre}_caja", (w * esc, d * esc, alto), (loc[0], loc[1], loc[2] + alto / 2), color or c)
    antes = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(archivo))
    nuevos = [o for o in bpy.data.objects if o not in antes]
    malla = [o for o in nuevos if o.type == "MESH"]
    for o in malla:                                   # texturas sin filtro: aspecto PSX
        for m in o.data.materials:
            for n in (m.node_tree.nodes if m and m.use_nodes else []):
                if n.type == "TEX_IMAGE":
                    n.interpolation = "Closest"
    zs = [(o.matrix_world @ v.co).z for o in malla for v in o.data.vertices]
    real = (max(zs) - min(zs)) if zs else alto
    k = alto / real if real > 1e-6 else 1.0
    print(f"PROP {nombre} ({ficha['id']}): alto real {real:.2f} m -> escala x{k:.3f}")
    raiz = bpy.data.objects.new(nombre + "_raiz", None)
    bpy.context.scene.collection.objects.link(raiz)
    for o in nuevos:
        if o.parent is None:
            o.parent = raiz
    raiz.scale = (k, k, k)
    raiz.location = (loc[0], loc[1], loc[2] - min(zs) * k if zs else loc[2])
    raiz.rotation_euler[2] = math.radians(rot)
    return raiz


def vestir(items):
    for it in items:
        prop(*it[:1], **(it[1] if len(it) > 1 else {}))


# ------------------------------------------------------------------ lugares (v1: vestidos con props reales de Poly Haven)
PAPEL_SET = {"sala": "papel_durazno", "escalera": "papel_menta", "comedor": "papel_amarillo"}
_room_orig = sets.room


def _vestir_room(nombre):
    def room(floor="madera", wall=None, alto=7.0):
        return _room_orig(floor, wall or PAPEL_SET.get(nombre, "papel"), alto)
    sets.room = room


def _cuadro(x, z, y=2.32):
    prop("cuadro", (x, y, z), rot=0)


def sala_v1():
    sets.room()
    prop("sofa", (0, 1.65, 0), 0)
    prop("sillon", (-2.5, 1.2, 0), 35)
    prop("mesa_centro", (0, .2, 0), 0)
    prop("planta", (2.7, 1.9, 0))
    prop("lampara_techo", (0, 1.0, 2.75))
    prop("estanteria", (2.9, 2.0, 0), 0)
    _cuadro(-1.4, 1.9)
    prop("espejo", (1.3, 2.31, 1.45))
    prop("jarron", (-3.0, 1.8, 0))
    prop("mecedora", (2.1, .3, 0), -40)
    prop("lampara_mesa", (-1.9, 1.9, .5))


def escalera_v1():
    sets.escalera()
    prop("planta", (-2.8, 1.9, 0))
    prop("jarron2", (-2.2, 1.9, 0))
    prop("espejo", (-2.6, 2.31, 1.5))
    prop("planta2", (2.8, 1.9, 0))


def consultorio_v1():
    sets.consultorio()
    prop("archivador", (-2.6, 1.9, 0))
    prop("planta", (3.0, 2.0, 0))
    prop("reloj", (1.4, 2.30, 2.3))
    prop("escritorio", (-1.6, 1.6, 0))
    prop("planta2", (-3.0, 1.0, 0))


TORRE = {"alto": 0}   # W56: plano 5, rascacielos central muy alto (contrapicado)


def calle_v1():
    box = BOX
    box("Suelo", (30, 24, .2), (0, 4, -.1), sets.texture_material("adoquin", 14))
    colores = ["#8A6A4A", "#A38B6A", "#7E6249", "#B09A7A", "#6F7A8A"]
    for i, x in enumerate(range(-9, 10, 3)):
        h = 8 + (i * 5) % 7
        torre = x == 0 and TORRE["alto"]
        if torre:
            h = TORRE["alto"]
        ancho, ncol = (5.4, 5) if torre else (2.9, 3)
        box("Edificio", (ancho, 2.2, h), (x, 6.4, h / 2), colores[i % 5])
        for col in range(ncol):
            for row in range(int(h / .95)):
                box("Ventana", (.6, .04, .55), (x + (col - (ncol - 1) / 2) * .9, 5.28, .9 + row * .95), "#F0EBD0" if (col * 3 + row) % 4 == 0 else "#3F6FB0")
    for x in (-3.2, 3.4):
        prop("farola", (x, 3.0, 0))
    prop("papelera", (-4.5, 3.3, 0))
    prop("hidrante", (4.6, 3.2, 0))
    prop("banco_calle", (-1.0, 2.9, 0))
    prop("maceta", (3.9, 2.7, 0))
    prop("arbusto", (-4.0, 2.6, 0))
    sets.car(-2.2, 3.6, "#5B7BB0")
    sets.car(2.6, 3.8, "#C23B33")
    sets.cielo(suelo=False)


FILAS_PARKING = 38


def parking():
    BOX("Asfalto", (40, 30, .2), (0, 6, -.1), sets.texture_material("cemento", 6))
    for x in range(-12, 13, 3):
        BOX("Linea", (.12, 3.2, .01), (x, 0, .01), "#D8C23A" if x % 6 == 0 else "#E8E8E8")
    if CTX["sid"] == 37:                        # W56: edificio bajo y a la izquierda: cielo arriba y a la derecha, como el original
        BOX("Edificio", (16, 1.5, 11), (-6.0, 9.5, 5.5), "#A9B6C2")
        filas, cols = 11, range(0, 18)
    else:
        BOX("Edificio", (30, 1.5, 38), (0, 9.5, 19), "#A9B6C2")
        filas, cols = FILAS_PARKING, range(32)
    for r_ in range(min(FILAS_PARKING, filas)):
        for c_ in cols:
            BOX("Ventana", (.5, .05, .55), (-14.4 + c_ * .9, 8.72, .8 + r_ * .95), "#4A78B8" if (r_ * 3 + c_) % 7 else "#F2EFD8")
    cerca = CTX["sid"] == 36                    # W56: plano 36, furgoneta y coche a los lados del protagonista
    BOX("Furgoneta", (2.0, 4.6, 1.9), (3.3, 2.6, .95) if cerca else (3.2, 4.5, .95), "#2E4F9A")
    BOX("Coche", (1.8, 4.2, 1.35), (-3.3, 2.4, .68) if cerca else (-3.4, 4.2, .68), "#E8E8E8")
    BOX("Coche_2", (1.8, 4.2, 1.35), (-7.5, 5.0, .68), "#B5463C")
    BOX("Bloque_hormigon", (1.4, .5, .5), (-1.0, 3.2, .25), "#8E8A82")
    BOX("Bloque_hormigon", (1.4, .5, .5), (.5, 3.2, .25), "#7F7B73")
    prop("papelera", (6.5, 3.0, 0))
    prop("hidrante", (-5.5, 2.8, 0))
    prop("farola", (8.0, 3.5, 0))
    prop("caja_madera", (5.2, 2.2, 0))
    sets.cielo(suelo=False)


def jardin_v1():
    BOX("Cesped", (40, 40, .2), (0, 0, -.1), sets.texture_material("cesped", 8))
    gris = sets.texture_material("cemento", 1)
    for i in range(61):
        BOX("Tabla_valla", (.14, .08, 1.5), (-6 + i * .2, 2.4, .75), "#9A9890" if i % 2 else "#8E8C85")
    for z in (.35, 1.15):
        BOX("Travesano", (12.2, .07, .10), (0, 2.34, z), "#7C7A74")
    prop("arbol_2", (-3.2, 5.0, 0))
    prop("arbol_2", (3.6, 6.0, 0), 90)
    prop("arbol_2", (-6.5, 7.0, 0), 200)
    prop("gnomo", (2.2, 1.2, 0))
    prop("banco", (-2.8, 1.3, 0), 20)
    prop("arbusto", (3.9, 2.0, 0))
    prop("maceta", (-1.2, 1.6, 0))
    prop("arbusto", (-2.0, 2.0, 0))
    prop("roca", (3.2, 0.2, 0), 30, alto=.4)
    sets.cielo(suelo=False)


CTX = {"sid": 0}


def comedor_v1():
    """W56: comedor con mesa REDONDA y mantel blanco, tarta, vasos y seis comensales sentados (planos 28 y 29)."""
    sets.room()
    sid = CTX["sid"]
    cx, cy = (0.0, 1.0) if sid == 29 else (0.0, .7)
    BOX("Mesa_pata", (.22, .22, .72), (cx, cy, .36), "#6F5135")
    kit.cilindro("Mantel", 1.12, .06, (cx, cy, .77), "#F4F2EC", lados=18)
    kit.cilindro("Mantel_cae", 1.0, .52, (cx, cy, .52), "#ECE9E1", lados=18)
    prop("tarta", (cx, cy, .80), alto=.22)
    import random as _r
    rr = _r.Random(11)
    for k in range(6):                                            # vasos y platos
        ang = k * math.tau / 6 + .5
        kit.cilindro("Plato", .13, .012, (cx + math.cos(ang) * .62, cy + math.sin(ang) * .62, .805), "#D8D6CB", lados=14)
        kit.cilindro("Vaso", .04, .11, (cx + math.cos(ang + .35) * .78, cy + math.sin(ang + .35) * .78, .86),
                     "#CFE6F2", lados=8)
    prop("planta", (2.8, 1.8, 0))
    prop("gabinete", (-2.9, 1.9, 0))
    prop("jarron", (-2.9, 1.9, 1.4))
    prop("espejo", (1.9, 2.31, 1.5))
    _cuadro(-1.6, 1.7)
    kit.cilindro("Reloj_pared", .22, .05, (1.0, 2.28, 3.0), "#F2F0E8", rot=(90, 0, 0), lados=14)
    roles = [("mujer", 90), ("anciano", 30), ("amigo", -30), ("medico", -90), ("mujer", -150), ("anciano", 150)]
    for rol, grados in roles:
        fi = math.radians(grados)
        theta = grados - 90
        px, py = cx + math.cos(fi) * 1.38, cy + math.sin(fi) * 1.38
        prop("silla_blanca", (cx + math.cos(fi) * 1.62, cy + math.sin(fi) * 1.62, 0), theta)
        try:
            c = cast.personaje(rol, loc=(px, py, 0), rot=theta, character=PERSONAJE.get(rol))
        except Exception:  # noqa: BLE001
            c = cast.personaje("nino", loc=(px, py, 0), rot=theta)
        c.expression("sonrisa" if sid == 28 else "susto")
        c.pose("sentado")
        c.rig.location.z = -.40 * (c.rig.scale[2])


def azotea():
    sets.texture_material("cemento", 6)
    BOX("Azotea", (14, 14, .2), (0, 2, -.1), sets.texture_material("cemento", 6))
    BOX("Pretil", (14, .3, .9), (0, 8.9, .45), "#8C8A84")
    for x in (-3, 2.5):
        BOX("Aire_acond", (1.6, 1.1, 1.0), (x, 3.5, .5), "#B8BAB6")
        kit.cilindro("Ventilador", .4, .12, (x, 3.5, 1.05), "#555555", lados=10)
    sets.cielo(suelo=False)
    prop("caja_carton", (2.0, 1.0, 0))


def sotano():
    BOX("Suelo", (12, 12, .2), (0, 1, -.1), sets.texture_material("cemento", 5))
    BOX("Pared", (12, .2, 6), (0, 5.4, 3), sets.texture_material("cemento", 3))
    BOX("Pared_l", (.2, 12, 6), (-4.4, 1, 3), sets.texture_material("cemento", 3))
    BOX("Pared_r", (.2, 12, 6), (4.4, 1, 3), sets.texture_material("cemento", 3))
    for x, y in ((-2.5, 3.8), (-1.6, 4.3), (2.6, 4.0)):
        prop("barril", (x, y, 0))
    for x, y in ((1.2, 4.6), (1.9, 4.5), (-3.3, 2.0)):
        prop("caja_carton", (x, y, 0))
    prop("caja_madera", (3.4, 2.2, 0))
    kit.cilindro("Tuberia", .35, 6, (-1.2, 3.5, 4.5), "#7E8A94", lados=10)


def _persona(x, y, rng, k=1.5):
    """Peatón low-poly: cuerpo, cabeza y piernas (exagerado k veces para que se lea desde arriba)."""
    camisa = rng.choice(["#C0392B", "#2E86C1", "#F1C40F", "#27AE60", "#8E44AD", "#ECF0F1", "#E67E22", "#16A085"])
    piel = rng.choice(["#E8B895", "#C68B64", "#8D5A3B", "#F1CDA8"])
    kit.cilindro("Gente_cuerpo", .17 * k, .62 * k, (x, y, .72 * k), camisa, lados=6)
    kit.esfera("Gente_cabeza", .14 * k, (x, y, 1.2 * k), piel, sub=1)
    for dx in (-.07, .07):
        kit.barra("Gente_pierna", (x + dx * k, y, .42 * k), (x + dx * k, y, .02), .055 * k, "#2B2F3A", lados=5)


def _coche(x, y, color, eje="x", k=1.5):
    ancho, largo = (1.45 * k, .72 * k) if eje == "x" else (.72 * k, 1.45 * k)
    BOX("Coche", (ancho, largo, .36 * k), (x, y, .3 * k), color)
    cab = (.7 * k, .62 * k, .32 * k) if eje == "x" else (.62 * k, .7 * k, .32 * k)
    BOX("Cabina", cab, (x, y, .62 * k), "#5E7180")
    for dx in (-.48, .48):
        for dy in (-.38, .38):
            px, py = (x + dx * k, y + dy * k) if eje == "x" else (x + dy * k, y + dx * k)
            kit.cilindro("Rueda", .17 * k, .10 * k, (px, py, .18 * k), "#25282C", rot=(90, 0, 0) if eje == "x" else (0, 90, 0), lados=8)


def ciudad_cubos():
    """Ciudad low-poly vista desde arriba: calles con rayas y coches, aceras con gente, árboles y bloques de colores con ventanas."""
    import random
    r = random.Random(5)
    BOX("Asfalto", (46, 40, .2), (0, 10, -.1), sets.texture_material("cemento", 8))
    for x in (-9, -3, 3, 9):                                     # rayas de las calles verticales
        for y in range(-2, 26, 2):
            BOX("Raya", (.12, .8, .01), (x, y, .02), "#E8E4D0")
    for y in (-2, 4, 10, 16, 22):
        for x in range(-14, 15, 2):
            BOX("Raya", (.8, .12, .01), (x, y, .02), "#E8E4D0")
    paleta = ["#E8E4DA", "#D9C9AE", "#B8C4CF", "#C9B3A6", "#9FB0A0", "#F2F2F0", "#D8A48F", "#A9B7D0"]
    for cx in (-12, -6, 0, 6, 12):
        for cy in (1, 7, 13, 19):
            BOX("Acera", (4.4, 4.4, .12), (cx, cy, .0), "#BDB9AF")
            for _ in range(r.choice((1, 2, 2, 3))):
                w, d = r.uniform(1.2, 2.2), r.uniform(1.2, 2.0)
                h = min(r.uniform(2.2, 5.5) + (cy - 1) * .22 + r.uniform(0, 3.0), 2.6 + (cy - 1) * .5)
                bx, by = cx + r.uniform(-.8, .8), cy + r.uniform(-.8, .8)
                col = r.choice(paleta)
                BOX("Cubo", (w, d, h), (bx, by, h / 2), col)
                n_c = 2 if w < 1.8 else 3
                for fila in range(max(1, int(h / 1.25))):
                    for c_ in range(n_c):
                        wx = bx + (c_ - (n_c - 1) / 2) * (w / (n_c + .4))
                        BOX("Ventana", (.32, .04, .5), (wx, by - d / 2 - .02, .8 + fila * 1.25), "#3F5F86" if (fila + c_) % 3 else "#F2E9B8")
            for _ in range(2):                                  # árbol en la acera
                tx, ty = cx + r.choice((-1.9, 1.9)), cy + r.uniform(-1.9, 1.9)
                kit.cilindro("Tronco", .06, .6, (tx, ty, .35), "#6A5033", lados=5)
                kit.esfera("Copa", .42, (tx, ty, .9), "#3F7D3B", sub=2)
    for cx in (-12, -6, 0, 6, 12):                              # gente por las aceras y cruces
        for cy in (1, 7, 13, 19):
            for _ in range(4):
                lado = r.choice((-2.0, 2.0))
                if r.random() < .5:
                    _persona(cx + lado, cy + r.uniform(-1.9, 1.9), r)
                else:
                    _persona(cx + r.uniform(-1.9, 1.9), cy + lado, r)
    colores = ["#C23B33", "#2F5DA8", "#E3C23A", "#E8E8E8", "#3D8B5A", "#D07A2D", "#7C4DA0"]
    for x in (-9, -3, 3, 9):                                    # coches en las calles verticales
        for y in r.sample(range(0, 22, 3), 4):
            _coche(x + r.choice((-.35, .35)), y + r.uniform(0, 1), r.choice(colores), "y")
    for y in (-2, 4, 10, 16, 22):
        for x in r.sample(range(-12, 13, 4), 3):
            _coche(x + r.uniform(0, 1), y + r.choice((-.35, .35)), r.choice(colores), "x")
    sets.cielo(suelo=False)


SETS_NUEVOS = {"azotea": azotea, "sotano": sotano, "parking": parking, "ciudad_cubos": ciudad_cubos,
               "sala": sala_v1, "escalera": escalera_v1, "consultorio": consultorio_v1, "calle": calle_v1,
               "jardin": jardin_v1, "comedor": comedor_v1}
SETS_KIT = {"aeropuerto": sets.aeropuerto}


def construir_set(nombre, camara_claves=None):
    if nombre.startswith("agua_"):
        return "agua", {"azul": "azul", "verde": "verde", "roja": "rojo", "morada": "morado"}[nombre.split("_", 1)[1]]
    if nombre == "resilina":
        special.micro_mundo("nervio", "rojo")
        return "micro", None
    _vestir_room(nombre)
    if nombre == "cielo":
        sets.cielo(suelo=False)
    elif nombre in SETS_NUEVOS:
        SETS_NUEVOS[nombre]()
    elif nombre in SETS_KIT:
        SETS_KIT[nombre]()
    else:
        raise ValueError(f"Lugar desconocido: {nombre}")
    return "set", None


# ------------------------------------------------------------------ criaturas y marcas propias
def pulga(loc=(0, 0, 1.25), escala=1.0):
    """Pulga gorda de lado (muy facetada): abdomen en 7 placas, tórax y cabeza con ojo, cerdas, antena y seis patas articuladas
    (cadera, fémur, rodilla, tibia, tarso) con las traseras más grandes; burbuja rosa de resilina."""
    x, y, z = loc
    e = escala
    marron, claro, oscuro = "#8E5A33", "#B27A47", "#5E3A1E"
    paja, juntas = "#D2A36C", "#9C7040"
    for i in range(7):
        t = i / 6
        r = .52 - abs(t - .45) * .22
        seg = kit.esfera("Pulga_seg", r * e, (x + (t - .5) * 1.6 * e, y, z + .06 * e), marron if i % 2 else claro, sub=3)
        seg.scale = (.62, 1.05, 1.25)
        if i % 2 == 0:
            kit.toro("Pulga_placa", r * .92 * e, .035 * e, (x + (t - .5) * 1.6 * e, y, z + .06 * e), oscuro, rot=(0, 90, 0))
    for k in range(14):                                       # cerdas sobre el lomo
        t = k / 13
        bx = x + (t - .5) * 1.5 * e
        kit.cono("Pulga_cerda", .028 * e, .22 * e, (bx, y, z + (.60 - abs(t - .45) * .25) * e), "#3E2412", lados=4)
    torax = kit.esfera("Pulga_torax", .36 * e, (x - .78 * e, y, z + .02 * e), "#7A4B28", sub=3)
    torax.scale = (.85, .95, 1.0)
    cab = kit.esfera("Pulga_cabeza", .27 * e, (x - 1.08 * e, y, z - .04 * e), "#6B3F22", sub=3)
    cab.scale = (1.2, .9, 1.0)
    kit.esfera("Pulga_ojo", .075 * e, (x - 1.16 * e, y - .2 * e, z + .03 * e), "#111111", sub=2)
    kit.esfera("Pulga_ojo_luz", .025 * e, (x - 1.19 * e, y - .26 * e, z + .06 * e), "#FFFFFF", sub=1)
    kit.cono("Pulga_pico", .07 * e, .34 * e, (x - 1.42 * e, y, z - .12 * e), "#4A2A14", rot=(0, -78, 0), lados=6)
    kit.barra("Pulga_antena", (x - 1.1 * e, y - .05 * e, z + .22 * e), (x - 1.3 * e, y - .08 * e, z + .52 * e), .018 * e, "#5A3219", lados=5)
    kit.barra("Pulga_antena", (x - 1.3 * e, y - .08 * e, z + .52 * e), (x - 1.6 * e, y - .08 * e, z + .62 * e), .014 * e, "#5A3219", lados=5)
    kit.esfera("Pulga_resilina", .17 * e, (x + .1 * e, y - .42 * e, z + .02 * e), "#F2A0C8", sub=2)

    def pata(cx, dy, g, fx, fy, grosor):
        """cadera -> fémur -> rodilla -> tibia -> tarso, con esferas en las articulaciones."""
        a = (x + cx * e, y + dy * e, z - .28 * e)
        k1 = (x + (cx + g[0]) * e, y + (dy + fy * .5) * e, z + g[1] * e)
        k2 = (x + (cx + g[2]) * e, y + (dy + fy) * e, z + g[3] * e)
        f_ = (x + (cx + fx) * e, y + (dy + fy) * e, z - 1.12 * e)
        t_ = (x + (cx + fx + .24 * (1 if fx >= 0 else -1)) * e, y + (dy + fy) * e, z - 1.16 * e)
        kit.esfera("Pulga_cadera", grosor * 1.5 * e, a, juntas, sub=2)
        kit.barra("Pulga_femur", a, k1, grosor * 1.15 * e, paja, lados=7)
        kit.esfera("Pulga_rodilla", grosor * 1.35 * e, k1, juntas, sub=2)
        kit.barra("Pulga_tibia", k1, k2, grosor * .8 * e, paja, lados=7)
        kit.esfera("Pulga_tobillo", grosor * 1.0 * e, k2, juntas, sub=1)
        kit.barra("Pulga_tarso", k2, f_, grosor * .55 * e, paja, lados=6)
        kit.barra("Pulga_garra", f_, t_, grosor * .5 * e, "#6B4A28", lados=5)
    # patas del lado visible (cámara en -y): delanteras, medias y traseras (grandes, dobladas hacia atrás)
    pata(-.62, -.16, (-.28, -.05, -.46, -.75), -.5, -.28, .05)
    pata(-.12, -.18, (.05, -.02, .02, -.85), .05, -.32, .055)
    pata(.5, -.2, (.55, .55, .95, -.1), .85, -.38, .09)
    for cx, g, fx in ((-.55, (-.2, -.1, -.4, -.8), -.45), (0.0, (.1, -.05, .08, -.9), .1), (.55, (.5, .5, .9, -.15), .8)):
        pata(cx, .22, g, fx, .3, .04)                         # lado lejano, más fino


def elefante(loc=(0, 0, 0), e=.8):
    """Elefante gris low-poly de lado (cabeza a -x): cuerpo y cabeza facetados, orejas, colmillos, trompa articulada, patas y cola."""
    x, y, z = loc
    g, g2, g3 = "#7E7E82", "#6E6E72", "#8D8D91"
    P = lambda dx, dy, dz: (x + dx * e, y + dy * e, z + dz * e)
    cuerpo = kit.esfera("Elef_cuerpo", 1, P(0, 0, 2.0), g, sub=3)
    cuerpo.scale = (1.75 * e, .95 * e, 1.0 * e)
    grupa = kit.esfera("Elef_grupa", 1, P(.9, 0, 2.15), g, sub=2)
    grupa.scale = (.95 * e, .9 * e, .95 * e)
    cab = kit.esfera("Elef_cabeza", .8 * e, P(-1.75, 0, 2.25), g, sub=3)
    cab.scale = (1.0, .85, 1.05)
    frente = kit.esfera("Elef_frente", .55 * e, P(-1.7, 0, 2.7), g3, sub=2)
    frente.scale = (.9, .8, .8)
    pts = [P(-2.25, 0, 2.05), P(-2.7, 0, 1.55), P(-2.9, 0, 1.0), P(-2.8, 0, .5), P(-2.55, 0, .2)]
    rad = [.30, .25, .20, .16, .12]
    for i in range(4):
        kit.barra("Elef_trompa", pts[i], pts[i + 1], rad[i] * e, g2, lados=8)
        kit.esfera("Elef_trompa_art", rad[i + 1] * 1.05 * e, pts[i + 1], g2, sub=1)
    for lado in (-1, 1):
        oreja = kit.esfera("Elef_oreja", 1, P(-1.35, lado * .92, 2.4), g3, sub=2)
        oreja.scale = (.22 * e, .75 * e, .85 * e)
        kit.barra("Elef_colmillo", P(-2.1, lado * .38, 1.7), P(-2.75, lado * .5, 1.25), .07 * e, "#EDE8D8", lados=6)
        kit.esfera("Elef_ojo", .07 * e, P(-2.18, lado * .5, 2.4), "#161616", sub=1)
        for dx in (-1.05, 1.1):
            kit.cilindro("Elef_pata", .32 * e, 1.5 * e, P(dx, lado * .5, .75), g2, lados=8)
            pie = kit.esfera("Elef_pie", .36 * e, P(dx, lado * .5, .12), "#5E5E62", sub=1)
            pie.scale = (1.0, 1.0, .55)
    kit.barra("Elef_cola", P(1.8, 0, 2.45), P(2.15, 0, 1.4), .06 * e, g2, lados=5)


def x_roja(centro=(0, -.9, 1.3), tam=.9):
    for a, b in (((-1, 1), (1, -1)), ((-1, -1), (1, 1))):
        kit.barra("X_roja", (centro[0] + a[0] * tam, centro[1], centro[2] + a[1] * tam),
                  (centro[0] + b[0] * tam, centro[1], centro[2] + b[1] * tam), .09, "#E5524C", lados=4)


def impacto_v2(loc, seed=1, suelo="#6E6A60", agujero=False):
    """Grietas con relieve como en el original: ramas gruesas que se afinan, losas levantadas y escombros que vuelan."""
    import random
    rng = random.Random(seed)
    x0, y0, _ = loc
    if agujero:
        kit.cilindro("Agujero", .95, .03, (x0, y0, .02), "#0B0A09", lados=10)
    for i in range(8):                                       # ramas de grieta, andar aleatorio que se afina
        ang = i * math.tau / 8 + rng.uniform(-.25, .25)
        px, py = x0, y0
        n = 7
        largo = rng.uniform(1.1, 2.0)
        for j in range(n):
            ang += rng.uniform(-.4, .4)
            qx, qy = px + math.cos(ang) * largo / n, py + math.sin(ang) * largo / n
            r_ = .05 * (1 - j / n) + .012
            kit.barra("Grieta", (px, py, .02), (qx, qy, .02), r_, "#14120F", lados=4)
            if j == 2 and rng.random() < .75:
                a2 = ang + rng.choice((-1, 1)) * rng.uniform(.5, .9)
                kit.barra("Grieta_rama", (px, py, .02), (px + math.cos(a2) * .5, py + math.sin(a2) * .5, .02), .018, "#14120F", lados=4)
            px, py = qx, qy
    for i in range(10):                                      # losas levantadas
        a_ = rng.uniform(0, math.tau)
        d_ = rng.uniform(.35, 1.0)
        w_ = rng.uniform(.25, .55)
        kit.caja("Losa", (w_, w_ * rng.uniform(.7, 1.2), .07), (x0 + math.cos(a_) * d_, y0 + math.sin(a_) * d_, .05 + rng.uniform(0, .08)),
                 suelo if i % 3 else "#8C8878", rot=(rng.uniform(-18, 18), rng.uniform(-18, 18), rng.uniform(0, 90)))
    for i in range(20):                                      # escombros: trozos angulosos que vuelan
        a_ = rng.uniform(0, math.tau)
        d_ = rng.uniform(.5, 1.4)
        t_ = rng.uniform(.07, .2)
        o = kit.caja("Escombro", (t_, t_ * rng.uniform(.7, 1.3), t_ * rng.uniform(.6, 1.1)), (x0, y0, .1),
                     "#7A6D4A" if i % 2 else "#8E8B80")
        for u in (0, .25, .5, .75, 1.):
            kit.clave(o, "location", (x0 + math.cos(a_) * d_ * u, y0 + math.sin(a_) * d_ * u,
                                      .12 + 4 * u * (1 - u) * rng.uniform(.5, 1.1)), u, "LINEAR")
            kit.clave(o, "rotation_euler", (u * rng.uniform(1, 4), u * rng.uniform(1, 4), u * 2), u, "LINEAR")


def efectos(sid, spec, objetivo):
    """Efectos de la tabla del original: estela y anillo, flechas, estrellas, grietas, escombros, mazo, llama, etiqueta."""
    x0, y0, z0 = objetivo
    if sid == 1:
        techo_roto()
    if sid == 5:                                   # W56: calle desde abajo: farolas y coches grandes en primer plano
        BOX("Suelo_cerca", (30, 22, .2), (0, -20, -.1), sets.texture_material("adoquin", 14))
        prop("farola", (-2.6, -6.0, 0), alto=4.2)
        prop("farola", (2.8, -6.5, 0), alto=4.2)
        sets.car(-1.2, -4.6, "#C23B33")
        sets.car(2.0, -3.6, "#5B7BB0")
    if sid == 17:
        lagrimas(None)
    if sid == 39:
        kit.cilindro("Almohadilla", 1.3, .16, (0, 0, .62), "#E070B0", lados=14)
        for dx in (-.8, .5, .1):
            kit.cilindro("Almohadilla_hoyuelo", .1, .02, (dx, -.7 if dx else .9, .71), "#C95A98", lados=8)
    if sid == 9:
        pad = kit.esfera("Almohadilla_aplastada", .8, (.15, -.2, .55), "#F074B8", sub=2)
        pad.scale = (1.9, 1.0, .30)
    if sid == 32:
        terrones(x0, y0, n=22, seed=32, radio=.9, alto=1.2)
    if sid == 33:
        terrones(x0, y0, n=18, seed=33, radio=.85, alto=1.3)
    if sid == 35:
        terrones(x0, y0, n=16, seed=35, radio=.75, alto=.9)
        for dx in (-2.1, -1.5, -.9, .75):
            kit.cilindro("Poste", .075, 1.05, (x0 + dx, y0 + .1, .52), "#9A968C", lados=6)
    if sid == 34:
        terrones(x0, y0, n=12, seed=34, radio=.6, alto=.5)
    if sid == 43:
        crater(x0, y0, 1.35)
    if sid == 10:                                  # almohadilla: dos bloques marrones, disco rosa y 4 flechas
        kit.esfera("Almohadilla", .6, (0, 0, 1.4), "#F074B8", sub=2).scale = (1.5, .8, .6)
        BOX("Pared_sup", (4, 1.2, .6), (0, 0, 2.7), "#7A4A2A")
        BOX("Pared_inf", (4, 1.2, .6), (0, 0, .1), "#7A4A2A")
        for ax, az, rot in ((-.45, 2.2, 180), (.45, 2.2, 180), (-.45, .4, 0), (.45, .4, 0)):
            ic = special.icono("flecha", (ax, -.7, az))
            ic.rotation_euler = (0, math.radians(0 if az > 1.5 else 180), 0)
            ic.scale = (1.0, 1.0, 1.0)
    if sid == 11:                                  # estela rosa vertical + anillo en el suelo
        kit.barra("Estela", (0, 0, -.4), (0, 0, 4.0), .012, "#F4A6D0", lados=4)
        kit.toro("Anillo", .5, .03, (0, 0, .05), "#F4A6D0", rot=(0, 0, 0))
    if sid == 25:
        for i, dx in enumerate((-.5, -.2, .2, .5)):
            ic = special.icono("flecha", (dx, -.6, 2.4 - (i % 2) * .5))
            ic.scale = (1.1, 1.1, 1.1)
    if sid == 34:
        for k, ang in enumerate((0, 72, 144, 216, 288)):
            r_ = .42
            ic = special.icono("estrella", (x0 + math.cos(math.radians(ang)) * r_, y0 - .5, 1.12 + math.sin(math.radians(ang)) * .10))
            ic.scale = (.55, .55, .55)
    if sid in (26, 29, 30, 42, 16):
        impacto_v2((x0, y0, 0.02), seed=sid, agujero=sid in (29, 30))
    if sid == 29:                                  # W56: agujero grande y centrado en el suelo, con tablas rotas
        kit.cilindro("Agujero_grande", 1.45, .04, (x0, y0, .03), "#07060A", lados=11)
        for i in range(9):
            a_ = i * math.tau / 9
            kit.caja("Tabla_rota", (.7, .16, .06), (x0 + math.cos(a_) * 1.45, y0 + math.sin(a_) * 1.45, .12),
                     "#8A5A33", rot=(0, 20, math.degrees(a_)))
    if sid == 33:                                  # W56: mazo cayendo con la cabeza hacia abajo, justo sobre el prota
        pass
    if sid == 35:                                  # el amigo lo levanta con las dos manos
        prop("mazo", (x0 + 2.05, y0 + .25, 1.55), 20, alto=1.4)
    if sid in (18, 19):                            # asiento eyectable: sillón de verdad y columna de fuego
        prop("sillon", (x0, y0 + .05, 0), 180, alto=1.0)
        kit.cono("Llama", .4, 3.0 if sid == 19 else 1.6, (x0, y0, -1.5 if sid == 19 else -.8), "#F28A1E", rot=(180, 0, 0), lados=8)
    if sid == 18:                                  # W56: caza gris de perfil debajo del asiento
        caza(x0, y0)
    if sid == 27:
        sotano()
    if sid == 21:
        hangar_y_cazas()
        for px in (-1.1, 1.1):
            kit.caja("Gorra_piloto", (.3, .32, .10), (px, .70, 1.66), "#5F6B3F")
    if sid == 22:
        consulta_extra()
    if sid == 33:                                  # W56: mazo de madera gigante a punto de caer sobre la cabeza
        kit.barra("Mazo_mango", (x0 - .2, y0 - .2, 2.6), (x0 + 1.9, y0 - .2, 4.4), .09, "#6E4524", lados=6)
        kit.caja("Mazo_cabeza", (1.3, .8, .8), (x0 - .2, y0 - .2, 2.6), "#9A6A38", rot=(0, 51, 0))
        for sg in (-1, 1):
            kit.caja("Mazo_banda", (.14, .84, .84), (x0 - .2 + sg * .28, y0 - .2, 2.6 - sg * .35), "#D9D4C4", rot=(0, 51, 0))
    if sid == 22:
        BOX("Etiqueta_precio", (.72, .05, .36), (.05, -.75, 1.95), "#F2F0E8")
        kit.texto("$$$$", (.05, -.79, 1.87), tam=.22, color="#D42A22")
        kit.barra("Cordel", (.05, -.75, 2.13), (.5, -.6, 2.45), .012, "#303030", lados=4)


# ------------------------------------------------------------------ W56: atrezo que faltaba (planos bajo 7 del critic)
def sotano():
    """Plano 27: bajo la losa del suelo (ya subida) queda el sótano abierto: suelo, paredes, barril y cajas."""
    BOX("Losa_suelo", (7, 7, .3), (0, 0, 1.25 - .15), "#8A5E34")
    BOX("Suelo_sotano", (9, 14, .1), (0, -1.5, -.05), sets.texture_material("cemento", 4))
    BOX("Pared_sotano", (7.4, .2, 1.3), (0, 3.55, .65), "#5C5F66")
    BOX("Pared_sotano_lat", (.2, 7.4, 1.3), (-3.6, 0, .65), "#52555C")
    BOX("Pared_sotano_lat", (.2, 7.4, 1.3), (3.6, 0, .65), "#52555C")
    kit.cilindro("Barril", .38, .95, (-1.7, -1.4, .48), "#3A6EA5", lados=10)
    kit.cilindro("Barril_aro", .395, .06, (-1.7, -1.4, .62), "#22456B", lados=10)
    kit.cilindro("Barril", .38, .95, (-1.0, -.6, .48), "#B0432F", lados=10)
    BOX("Caja", (.8, .8, .7), (1.5, -1.2, .35), "#BD975C")
    BOX("Caja", (.7, .7, .6), (2.0, -.4, .3), "#A9844C")
    BOX("Caja", (.6, .6, .5), (1.6, -1.2, .95), "#C8A468")


def hangar_y_cazas():
    """Plano 21: hangar al fondo de la pista y dos cazas."""
    for x0_ in (-2.5,):
        fus = kit.esfera("Caza_fus", 1, (x0_, 6.5, 1.5), "#9BA1A8", sub=2)
        fus.scale = (.7, 3.4, .62)
        kit.cono("Caza_morro", .62, 1.8, (x0_, 3.6, 1.5), "#7E858C", rot=(90, 0, 0), lados=10)
        BOX("Caza_ala", (5.2, 1.8, .12), (x0_, 6.8, 1.4), "#868D94")
        BOX("Caza_deriva", (.14, 1.5, 2.3), (x0_, 9.6, 2.7), "#C23B33")
        BOX("Caza_estab", (2.6, 1.2, .1), (x0_, 9.6, 1.7), "#868D94")
        kit.esfera("Caza_cabina", .45, (x0_, 5.2, 2.0), "#5C86B8", sub=2).scale = (.9, 1.6, .8)


def consulta_extra():
    """Plano 22: negatoscopio con radiografía en la pared, collarín blanco, camilla."""
    BOX("Negatoscopio", (1.3, .12, .95), (-.45, 1.55, 2.6), "#2A2F35")
    BOX("Negatoscopio_luz", (1.14, .06, .8), (-.45, 1.48, 2.6), "#DDF0FF")
    for k in range(5):
        kit.barra("Radio_costilla", (-.9, 1.44, 2.8 - k * .11), (-.0, 1.44, 2.8 - k * .11), .016, "#7A8A99", lados=4)
    kit.barra("Radio_columna", (-.45, 1.44, 2.2), (-.45, 1.44, 2.95), .026, "#6B7886", lados=4)
    kit.cilindro("Collarin", .125, .26, (-.74, -.04, 1.46), "#FFFFFF", lados=12)
    BOX("Camilla", (.9, 1.9, .12), (2.6, 1.3, .6), "#C9D6E0")
    BOX("Camilla_pata", (.7, 1.6, .5), (2.6, 1.3, .3), "#8A99A6")


def terrones(x0, y0, n=18, seed=3, radio=.8, vuelo=True, alto=1.0):
    """Tierra removida: disco oscuro y terrones marrones, parte de ellos en el aire (hundimientos 32-35)."""
    import random
    rng = random.Random(seed)
    kit.cilindro("Tierra", radio * 1.2, .05, (x0, y0, .03), "#5B3E24", lados=12)
    for i in range(n):
        a = rng.uniform(0, math.tau)
        d = rng.uniform(.3, 1.05) * radio
        t = rng.uniform(.1, .24)
        z = .08 + (rng.uniform(.2, alto) if vuelo and i % 2 else 0)
        kit.caja("Terron", (t, t * rng.uniform(.7, 1.2), t * rng.uniform(.6, 1.0)),
                 (x0 + math.cos(a) * d, y0 + math.sin(a) * d - .12, z), "#7A5632" if i % 2 else "#4E3520",
                 rot=(rng.uniform(0, 60), rng.uniform(0, 60), rng.uniform(0, 90)))


def techo_roto():
    """Plano 1: losa de hormigón con un hueco irregular (se ve el cielo), borde roto y trozos de yeso cayendo."""
    import random
    rng = random.Random(7)
    BOX("Techo_roto", (7.4, .3, 4.6), (0, 2.1, 5.0), sets.texture_material("cemento", 3))
    kit.cilindro("Hueco_cielo", .95, .05, (0, 1.93, 3.35), "#86B9E8", rot=(90, 0, 0), lados=9)
    for i in range(16):
        a = i * math.tau / 16 + rng.uniform(-.15, .15)
        kit.caja("Borde_hueco", (rng.uniform(.28, .5), .16, rng.uniform(.18, .3)),
                 (math.cos(a) * 1.02, 1.86, 3.35 + math.sin(a) * 1.02), "#9C998F", rot=(0, rng.uniform(-40, 40), math.degrees(a)))
    for i in range(30):
        t = rng.uniform(.08, .26)
        kit.caja("Yeso", (t, t * rng.uniform(.6, 1.2), t * rng.uniform(.6, 1.1)),
                 (rng.uniform(-1.8, 1.8), rng.uniform(.1, 1.8), rng.uniform(.4, 3.1)),
                 "#F1EEE6" if i % 3 else "#C9C5BA", rot=(rng.uniform(0, 80), rng.uniform(0, 80), rng.uniform(0, 80)))


def velocimetro(valor=120):
    """Plano 41: velocímetro 3D legible: aro oscuro, cara gris clara, números blancos grandes y aguja naranja en `valor`."""
    kit.fondo_agua(paleta="azul")
    kit.cilindro("Aro", 1.02, .14, (0, 0, 1.5), "#23282D", rot=(90, 0, 0), lados=32)
    kit.cilindro("Cara", .93, .03, (0, -.085, 1.5), "#8C949C", rot=(90, 0, 0), lados=32)
    for v in range(0, 161, 20):
        ang = math.radians(-135 + v / 160 * 270)
        sx, sz = math.sin(ang), math.cos(ang)
        kit.barra("Marca", (sx * .74, -.12, 1.5 + sz * .74), (sx * .87, -.12, 1.5 + sz * .87), .022, "#FFFFFF", lados=4)
        if v % 40 == 0:
            kit.texto(str(v), (sx * .55, -.14, 1.5 + sz * .55), tam=.24, color="#FFFFFF")
    ang = math.radians(-135 + valor / 160 * 270)
    sx, sz = math.sin(ang), math.cos(ang)
    pivote = kit.vacio("Aguja_pivote", (0, -.15, 1.5))
    aguja = kit.barra("Aguja", (0, -.15, 1.5), (0, -.15, 1.5 + .78), .035, "#F28A1E", lados=4)
    kit.emparentar(aguja, pivote)
    kit.clave(pivote, "rotation_euler", (0, math.radians(-135), 0), 0, "LINEAR")    # sale del cero (abajo a la izquierda)
    kit.clave(pivote, "rotation_euler", (0, ang, 0), .30, "LINEAR")
    kit.clave(pivote, "rotation_euler", (0, ang, 0), 1, "LINEAR")
    kit.cilindro("Eje", .09, .06, (0, -.16, 1.5), "#F28A1E", rot=(90, 0, 0), lados=12)


def crater(x, y, r=1.3):
    """Plano 43: cráter en el asfalto: bol oscuro con borde de losas levantadas y escombros en el aire."""
    import random
    rng = random.Random(43)
    kit.cilindro("Crater", r, .08, (x, y, .04), "#251F1A", lados=14)
    kit.cilindro("Crater_fondo", r * .72, .1, (x, y, .02), "#17120F", lados=12)
    for i in range(14):
        a = i * math.tau / 14 + rng.uniform(-.1, .1)
        w = rng.uniform(.35, .6)
        kit.caja("Losa_borde", (w, w * rng.uniform(.6, 1.0), .12), (x + math.cos(a) * r * 1.05, y + math.sin(a) * r * 1.05, .12),
                 "#8A8578" if i % 2 else "#6F6A5E", rot=(rng.uniform(-25, 25), rng.uniform(-25, 25), math.degrees(a)))
    for i in range(18):
        a = rng.uniform(0, math.tau)
        d = rng.uniform(.4, 1.8)
        t = rng.uniform(.1, .26)
        kit.caja("Escombro", (t, t, t * .8), (x + math.cos(a) * d, y + math.sin(a) * d - .2, rng.uniform(.3, 2.0)),
                 "#8E8B80" if i % 2 else "#6A5F46", rot=(rng.uniform(0, 80), rng.uniform(0, 80), rng.uniform(0, 80)))


def caza(x0, y0):
    """Plano 18: caza gris de perfil (nariz a -x), cabina, ala, cola y tobera; el asiento sale hacia arriba."""
    fus = kit.esfera("Fuselaje", 1, (x0, y0 + .6, -1.7), "#A9AEB4", sub=2)
    fus.scale = (3.2, .62, .5)
    kit.cono("Morro", .5, 1.4, (x0 - 3.85, y0 + .6, -1.62), "#8E949A", rot=(0, -90, 0), lados=10)
    kit.esfera("Cabina", .42, (x0 - .6, y0 + .55, -1.2), "#5C86B8", sub=2).scale = (1.5, .8, .8)
    BOX("Ala", (2.6, 3.4, .1), (x0 + .5, y0 + 1.7, -1.78), "#8F959B")
    BOX("Ala_atras", (2.6, 3.4, .1), (x0 + .5, y0 - .55, -1.78), "#8F959B")
    BOX("Deriva", (1.3, .1, 1.3), (x0 + 3.1, y0 + .6, -.95), "#4B6A8A")
    BOX("Estabilizador", (1.2, 1.6, .08), (x0 + 3.1, y0 + .6, -1.65), "#8F959B")
    kit.cilindro("Tobera", .34, .5, (x0 + 3.45, y0 + .6, -1.7), "#2D3338", rot=(0, 90, 0), lados=10)


def lagrimas(c):
    """Plano 17: lágrimas azules por las mejillas y cejas caídas, para que se lea llanto."""
    for lado in (-1, 1):
        for k in range(6):
            kit.esfera("Lagrima", .017 - k * .0015, (lado * (.052 + k * .003), -.14, 1.55 - k * .032), "#8CCBFF", sub=1, brillo=1.2)


def bascula_extra():
    """Plano 13: número en la esfera, plataforma ancha de báscula de baño con borde y columna."""
    for v, ang in ((0, 0), (25, 60), (50, 120), (75, 180), (100, 240), (125, 300)):
        a = math.radians(ang)
        kit.texto(str(v), (math.sin(a) * .42, -.115, 1.5 + math.cos(a) * .42), tam=.13, color="#1E262B")
    BOX("Plataforma_gorda", (2.5, 1.1, .16), (0, 0, .66), "#E9ECE6")
    BOX("Plataforma_borde", (2.62, 1.18, .07), (0, 0, .56), "#9BA3A0")


# ------------------------------------------------------------------ cámara
def _roll(cam, grados):
    """Giro sobre el eje de visión en la clave final (se interpola lineal con el resto)."""
    if not grados:
        return
    anterior = cam.rotation_euler.copy()
    q = cam.rotation_euler.to_quaternion() @ Quaternion((0, 0, 1), math.radians(grados))
    cam.rotation_euler = q.to_euler("XYZ", anterior)
    cam.keyframe_insert("rotation_euler", frame=kit.f(1))
    kit._set_interp(cam, "LINEAR")


def poner_camara(claves, objetivo=(0, 0, 0)):
    a, b = claves[0], claves[-1]
    t = objetivo
    mov = lambda v: tuple(v[i] + t[i] for i in range(3))
    fija = a["pos"] == b["pos"] and a["mira"] == b["mira"] and a["roll"] == b["roll"]
    cam = kit.camara_psx(mov(a["pos"]), None if fija else mov(b["pos"]), mira=mov(a["mira"]), mira_final=mov(b["mira"]),
                         lente=a["focal"], lente_final=b["focal"])
    cam.data.sensor_fit = "VERTICAL"
    cam.data.sensor_height = 36
    if not fija:
        _roll(cam, b["roll"])
    return cam


# ------------------------------------------------------------------ encuadre por plano (composición del original)
ENC_TIPO = {"wide": ((2.2, -4.2, 2.1), (0, .8, 1.15), 35.0), "medium": ((0, -3.4, 1.3), (0, 0, 1.0), 35.0),
            "extreme_close": ((0, -.8, 1.58), (0, 0, 1.52), 50.0)}
ENC_ID = {3: ((0, -1.4, .22), (0, 0, .36), 36.0), 34: ((0, -2.1, 1.0), (0, 0, .85), 40.0),
          4: ((0, -4.6, 1.3), (0, 0, 2.2), 35.0),
          5: ((0, -14.0, .4), (0, 6, 14.6), 28.0), 13: ((0, -4.3, 1.5), (0, 0, 1.3), 35.0),
          15: ((0, -3.9, 1.5), (0, 0, 1.5), 35.0), 41: ((0, -3.9, 1.5), (0, 0, 1.5), 35.0), 17: ((0, -.95, 1.50), (0, 0, 1.52), 46.0),
          18: ((0, -10.5, 1.4), (0, 0, 1.2), 35.0), 19: ((0, -3.6, 1.2), (0, 0, 1.05), 35.0),
          20: ((0, -2.3, .95), (0, 0, .9), 35.0), 24: ((0, -2.0, 1.25), (0, 0, 1.25), 35.0),
          21: ((0, -5.2, 1.3), (0, 0, .9), 35.0), 22: ((0, -3.5, 1.25), (0, 0, 1.3), 37.0),
          23: ((0, -3.2, 2.4), (0, -.8, .5), 35.0), 36: ((0, -5.3, 1.3), (0, 0, 1.0), 35.0), 32: ((0, -1.25, .22), (0, 0, .3), 35.0),
          37: ((1.5, -10.0, .5), (0, 4, 9.5), 28.0), 40: ((0, -5.0, 6.5), (0, 1.0, 2.5), 35.0),
          12: ((.6, -3.5, 1.2), (0, 0, 1.0), 35.0), 25: ((0, -4.2, 1.3), (0, 0, 1.0), 35.0),
          2: ((0, -4.6, 1.25), (0, 0, 1.0), 35.0), 16: ((-.4, -5.4, 1.4), (-.4, 0, 1.1), 35.0), 10: ((0, -3.3, 1.3), (0, 0, 1.3), 35.0),
          26: ((0, -3.0, .6), (0, -1.4, .2), 35.0),
          31: ((.3, -3.8, 1.2), (0, 0, 1.0), 35.0), 33: ((0, -4.6, 1.5), (0, 0, 1.7), 35.0),
          35: ((0, -4.6, 1.3), (0, 0, 1.0), 35.0), 43: ((.2, -4.4, 1.7), (.2, 0, .35), 35.0), 30: ((0, -3.4, 2.3), (0, 0, .35), 35.0),
          27: ((0, -5.2, 1.3), (0, 0, 2.1), 22.0), 29: ((0, -4.4, 3.4), (0, .3, .3), 35.0)}
ZEXTRA = {4: 1.3, 5: 27.0, 37: 13.5, 40: 3.0, 18: 0.0}
Z_ACT = {35: [-.82, 0.0], 34: [-.98], 33: [-.30], 29: [.35, 0.0], 27: [1.25]}          # W56: enterrados / hundidos (por actor)
ESCALA_ACT = {37: 2.4, 5: 2.3, 27: 1.15, 43: 1.7}                                # W56: figura legible en plano diminuto
POS_ID = {23: (-.2, -1.3), 26: (0, -1.4)}
POS_ACT = {2: [(-.85, 0), (1.05, .25)], 16: [(-1.0, 0), (.85, -.3), (1.0, 0)], 21: [(-.2, -.6), (-1.1, .7), (1.1, .7)],
           22: [(-.7, 0), (.7, 0)], 29: [(0.0, -.7), (1.0, .2)], 35: [(-.9, 0), (.9, .3)], 43: [(.2, 0), (-1.1, .8)]}
CAMBIAR_LUZ = {30: "sala"}
SOLO_VERTICAL = {4}
MOV_K = {2: .12, 20: .1, 43: .3, 30: .3, 5: .25, 27: .25, 17: .2, 21: .5, 22: .5, 33: .3}          # W56: menos paneo para que no salgan del encuadre
CENTRO_ID = {43: (.2, 0, 0)}


def _sid(shot):
    """Número de plano para los ajustes a medida: solo si el plan viene de una tabla de calco; en el tuyo, ninguno (0)."""
    return shot.get("id") if (shot.get("spec") or {}).get("tabla_calco") else 0


def reencuadrar(shot, claves):
    """Reemplaza la base de la cámara por el encuadre del original, conservando el movimiento relativo de las claves."""
    sid = _sid(shot)
    base = ENC_ID.get(sid) or ENC_TIPO.get(shot.get("cam_type"))
    if not base or shot.get("cam_type") == "top" and sid not in ENC_ID:
        return claves
    pos, mira, focal = base
    k0 = claves[0]
    out = []
    solo_z = sid in SOLO_VERTICAL
    kmov = MOV_K.get(sid, 1.0)
    for k in claves:
        d_pos = tuple((k["pos"][i] - k0["pos"][i]) * kmov for i in range(3))
        d_mira = tuple((k["mira"][i] - k0["mira"][i]) * kmov for i in range(3))
        if solo_z:
            d_pos, d_mira = (0, 0, d_pos[2]), (0, 0, d_mira[2])
        out.append(dict(k, pos=tuple(pos[i] + d_pos[i] for i in range(3)),
                        mira=tuple(mira[i] + d_mira[i] for i in range(3)), focal=focal))
    return out


# ------------------------------------------------------------------ plano
def construir(_kit, shot):
    spec = shot.get("spec") or {}
    sid = _sid(shot)
    obj = spec.get("objeto", "")
    CTX["sid"] = sid
    TORRE["alto"] = 27.0 if sid == 5 else 0
    kit.fondo("#7FB2E5" if spec.get("set") in ("jardin", "calle", "azotea", "cielo", "parking", "ciudad_cubos", "aeropuerto") else "#9C9488")
    global FILAS_PARKING
    FILAS_PARKING = 5 if sid == 42 else 38              # el 42 mira desde arriba: sin ventanas que no se ven
    if sid == 41:                                      # W56: velocímetro 3D legible (cara gris, números blancos, aguja naranja a 120)
        tipo, extra = "dato", None
        velocimetro(120)
    elif obj in ("bascula", "cronometro", "reloj"):    # objeto_dato monta su propio fondo de agua
        tipo, extra = "dato", None
        special.objeto_dato(obj, vueltas=1.2)
        if obj == "bascula":
            bascula_extra()
    else:
        tipo, extra = construir_set(spec.get("set", "sala"))
        if sid == 27:                                  # W56: corte transversal del suelo: sala arriba, sótano abierto debajo
            for o in list(bpy.data.objects):
                if o.parent is None and o.type not in ("CAMERA", "LIGHT"):
                    o.location.z += 1.25
    primero = None
    idx_actor = 0
    if obj == "pulga":
        if sid == 11:                                  # W56: ya despegó: diminuta arriba, queda la estela
            pulga((0, 0, 2.6), .22)
            for k in range(9):                         # chispas de energía junto a la estela
                kit.esfera("Chispa", .035, ((-1) ** k * (.12 + .03 * k), -.2, .6 + .3 * k), "#FFE08A", sub=1, brillo=1.5)
        else:
            pulga((-.08, 0, .75 if sid == 38 else 1.25), .5)
    centros = []
    for j, a in enumerate(spec.get("actores", [])):
        if a.get("who") in ("pulga",):
            continue
        if a.get("who") == "elefante":
            if sid == 16:                                # W56: cae SOBRE los hombros del prota agachado
                elefante((-.75, .08, .3), .55)
            else:
                elefante((.6, 2.2, 1.0), .68)
            continue
        if obj == "rayos_x":
            continue
        if sid in (28,) or (sid == 29 and a.get("who") == "familia"):
            continue                                     # los comensales los monta comedor_v1 (mesa redonda, seis sentados)
        pl = POS_ACT.get(sid)
        x, y = (pl[j] if pl and j < len(pl) else None) or POS_ID.get(sid) or a.get("pos", [0, 0])
        centros.append((x, y))
        rol = a.get("rol", "protagonista")
        if sid == 21 and str(a.get("who", "")).startswith("piloto"):
            rol = "anciano"                              # pilotos de caqui, no el amigo de verde
        za = Z_ACT.get(sid)
        zact = za[j] if za and j < len(za) else ZEXTRA.get(sid, 0.0)
        rot_a = a.get("rot", 0)
        if sid == 2 and a.get("who") == "amigo":        # W56: el amigo sube la escalera (de espaldas, sobre el peldaño)
            x, y, zact, rot_a = 1.0, -.05, .86, 160
        try:
            c = cast.personaje(rol, loc=(x, y, zact), rot=rot_a, character=PERSONAJE.get(rol))
        except Exception as exc:  # noqa: BLE001  (personaje de foto ausente: cara procedural)
            print(f"AVISO personaje {rol}: {exc}")
            c = cast.personaje(rol, loc=(x, y, zact), rot=rot_a)
        if sid in ESCALA_ACT:
            c.rig.scale = tuple(v * ESCALA_ACT[sid] for v in c.rig.scale)
        c.expression(a.get("cara", "neutra"))
        if obj == "bascula":
            c.rig.location = (0, -.45, .66)
            c.rig.scale = tuple(v * .62 for v in c.rig.scale)
        if sid in ACCION_V3 and idx_actor == 0 and accion_v3(c, sid, int(shot.get("start_frame", 1)), int(shot.get("end_frame", 30))):
            pass
        elif not actuar(c, sid, idx_actor, int(shot.get("start_frame", 1))):
            try:
                c.motion(a.get("mov", "idle"))
            except Exception as exc:  # movimiento ausente: pose neutra, el plano sigue revisable
                print(f"AVISO movimiento {a.get('mov')}: {exc}")
        idx_actor += 1
        primero = primero or (x, y, 0)
    if tipo == "agua":
        kit.fondo_agua(extra)
        if obj == "rayos_x":
            c = special.rayos_x(columna_verde=(sid == 24), columna_roja=(sid == 20))
            if not actuar(c, sid, 0, int(shot.get("start_frame", 1))):
                try:
                    c.motion("idle")
                except Exception:
                    pass
            if sid == 20:                                   # el asiento eyectable del original
                prop("sillon", (0, .35, -.12), 180, alto=1.1)
    if spec.get("x_roja"):
        x_roja((0, -1.3, 1.25), 1.15)
    objetivo = primero or (0, 0, 0)
    centro = (sum(c[0] for c in centros) / len(centros), sum(c[1] for c in centros) / len(centros), 0) if centros else objetivo
    efectos(sid, spec, objetivo)
    claves = shot.get("camara_claves")
    if claves:
        claves = reencuadrar(shot, claves)
        poner_camara(claves, CENTRO_ID.get(sid) or (centro if sid not in ENC_ID or tipo == "set" and primero else (0, 0, 0)))
    else:
        sets.camera(shot.get("cam_type", "medium"), target=objetivo)
    if sid in CAMBIAR_LUZ:
        shot["luz"] = CAMBIAR_LUZ[sid]
    if spec.get("flash") == "negro":
        shot["grade"] = False
    return shot
