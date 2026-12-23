"""Texto a movimiento (W10): biblioteca de clips con ficha, búsqueda por significado y tomas por semilla.

Los clips se describen como claves de pose (pose, tiempo, desplazamiento de cadera) y se hornean a 30 cuadros
por segundo con anticipación, sobrepaso y asentado. Las rotaciones están en un esqueleto canónico de 16
articulaciones; `retarget_clip` las lleva a cada rig (humano low-poly, R6, palitos de caricatura, maniquí y
humano realista). Un modelo generativo local es opcional (`generador_local`) y nunca se asume instalado.
Sin bpy: todo lo de este archivo se prueba en cualquier máquina; blender/retarget.py lo aplica a un rig real.
"""
import json
import math
import random
import re
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INDEX_PATH = ROOT / "recursos/motion/indice.json"
FPS = 30

# Fases del cambio de pose, en cuadros: el gesto llega a su pico en el cuadro de la clave y se asienta 3 después.
ANTICIPACION, GESTO, ASENTADO, SOBREPASO, RETROCESO = 3, 6, 3, 1.10, -0.06
VENTANA = ANTICIPACION + GESTO + ASENTADO  # 12 cuadros hasta quedar quieto

JOINTS = ["hips", "spine", "chest", "neck", "head",
          "upper_arm.L", "forearm.L", "hand.L", "upper_arm.R", "forearm.R", "hand.R",
          "thigh.L", "shin.L", "foot.L", "thigh.R", "shin.R", "foot.R"]
# Convención: (adelante+, giro a la izquierda+, abducción hacia afuera+ en L y − en R), en grados.
Z0 = (0, 0, 0)


def _p(**kw):
    return {k.replace("_", ".", 1) if k[-2:] in ("_L", "_R") else k: v for k, v in kw.items()}


def _fix(d):
    out = {}
    for k, v in d.items():
        k = re.sub(r"^(upper_arm|forearm|hand|thigh|shin|foot)_([LR])$", r"\1.\2", k)
        out[k] = tuple(v)
    return out


POSES = {name: _fix(v) for name, v in {
    "neutra": {}, "atencion": {"head": (8, 0, 0)},
    "mirar_arriba": {"head": (-28, 0, 0)}, "mirar_abajo": {"head": (32, 0, 0)},
    "mirar_izquierda": {"head": (0, 35, 0)}, "mirar_derecha": {"head": (0, -35, 0)},
    "paso_izquierdo": {"thigh_L": (28, 0, 0), "thigh_R": (-25, 0, 0), "shin_R": (-26, 0, 0),
                       "upper_arm_L": (-18, 0, 0), "upper_arm_R": (18, 0, 0)},
    "paso_derecho": {"thigh_R": (28, 0, 0), "thigh_L": (-25, 0, 0), "shin_L": (-26, 0, 0),
                     "upper_arm_R": (-18, 0, 0), "upper_arm_L": (18, 0, 0)},
    "agachado": {"hips": (20, 0, 0), "thigh_L": (58, 0, 0), "thigh_R": (58, 0, 0),
                 "shin_L": (-75, 0, 0), "shin_R": (-75, 0, 0)},
    "salto": {"upper_arm_L": (0, 0, 120), "upper_arm_R": (0, 0, -120), "shin_L": (-22, 0, 0), "shin_R": (-22, 0, 0)},
    "caida": {"spine": (24, 0, 0), "upper_arm_L": (0, 0, 65), "upper_arm_R": (0, 0, -65),
              "thigh_L": (20, 0, -15), "thigh_R": (-15, 0, 20)},
    "sentado": {"thigh_L": (90, 0, 0), "thigh_R": (90, 0, 0), "shin_L": (-90, 0, 0), "shin_R": (-90, 0, 0)},
    "senalar": {"upper_arm_R": (86, 0, 0), "forearm_R": (8, 0, 0), "head": (0, -8, 0)},
    "manos_cabeza": {"upper_arm_L": (0, 0, 122), "upper_arm_R": (0, 0, -122),
                     "forearm_L": (105, 0, 0), "forearm_R": (105, 0, 0)},
    "dolor": {"spine": (40, 0, 0), "head": (18, 0, 0), "upper_arm_L": (48, 0, 25), "upper_arm_R": (48, 0, -25),
              "forearm_L": (95, 0, 0), "forearm_R": (95, 0, 0)},
    "celebrar": {"upper_arm_L": (0, 0, 155), "upper_arm_R": (0, 0, -155), "forearm_L": (25, 0, 0), "forearm_R": (25, 0, 0)},
    "empujar": {"spine": (18, 0, 0), "upper_arm_L": (80, 0, 0), "upper_arm_R": (80, 0, 0),
                "forearm_L": (25, 0, 0), "forearm_R": (25, 0, 0)},
    "cargar": {"upper_arm_L": (40, 0, 20), "upper_arm_R": (40, 0, -20), "forearm_L": (85, 0, 0), "forearm_R": (85, 0, 0)},
    "tropezar": {"spine": (48, 0, 8), "thigh_L": (55, 0, 0), "shin_L": (-80, 0, 0), "upper_arm_R": (110, 0, 0)},
    "tumbado": {"hips": (-90, 0, 0)},
    "encorvado": {"spine": (18, 0, 0), "neck": (12, 0, 0), "head": (-15, 0, 0)},
    "brazos_cruzados": {"upper_arm_L": (35, 0, 40), "upper_arm_R": (35, 0, -40),
                        "forearm_L": (120, 0, 0), "forearm_R": (120, 0, 0)},
    "saludar": {"upper_arm_R": (0, 0, -130), "forearm_R": (50, 0, 0)},
    "arrodillado": {"thigh_L": (70, 0, 0), "shin_L": (-90, 0, 0), "shin_R": (-125, 0, 0)},
    "llorar": {"head": (28, 0, 0), "upper_arm_L": (65, 0, 18), "forearm_L": (125, 0, 0), "spine": (12, 0, 0)},
    # oficios
    "cavar_arriba": {"spine": (-8, 0, 0), "upper_arm_L": (110, 0, 12), "upper_arm_R": (105, 0, -12),
                     "forearm_L": (30, 0, 0), "forearm_R": (30, 0, 0), "thigh_L": (12, 0, 0), "thigh_R": (-8, 0, 0)},
    "cavar_abajo": {"hips": (10, 0, 0), "spine": (42, 0, 0), "upper_arm_L": (60, 0, 8), "upper_arm_R": (62, 0, -8),
                    "forearm_L": (20, 0, 0), "forearm_R": (20, 0, 0), "thigh_L": (38, 0, 0), "thigh_R": (30, 0, 0),
                    "shin_L": (-45, 0, 0), "shin_R": (-40, 0, 0), "head": (-20, 0, 0)},
    "palear_carga": {"hips": (6, 0, 0), "spine": (30, 0, 0), "upper_arm_L": (45, 0, 10), "upper_arm_R": (50, 0, -8),
                     "forearm_L": (25, 0, 0), "forearm_R": (30, 0, 0), "thigh_L": (26, 0, 0), "thigh_R": (22, 0, 0),
                     "shin_L": (-34, 0, 0), "shin_R": (-30, 0, 0)},
    "palear_tiro": {"spine": (6, 25, 0), "upper_arm_L": (70, 25, 10), "upper_arm_R": (95, 25, -10),
                    "forearm_L": (35, 0, 0), "forearm_R": (35, 0, 0), "thigh_L": (14, 0, 0), "thigh_R": (-10, 0, 0)},
    "soldar": {"spine": (22, 0, 0), "head": (28, 0, 0), "upper_arm_L": (62, 0, 8), "upper_arm_R": (70, 0, -8),
               "forearm_L": (62, 0, 0), "forearm_R": (48, 0, 0)},
    "operar_mando": {"spine": (8, 0, 0), "upper_arm_L": (38, 0, 12), "upper_arm_R": (42, 0, -12),
                     "forearm_L": (75, 0, 0), "forearm_R": (80, 0, 0), "head": (10, 0, 0)},
    "inspeccionar": {"spine": (20, 0, 0), "head": (14, -12, 0), "upper_arm_L": (30, 0, 15), "forearm_L": (100, 0, 0),
                     "upper_arm_R": (20, 0, -10), "thigh_L": (10, 0, 0)},
    "senal_alto": {"upper_arm_R": (0, 0, -165), "forearm_R": (8, 0, 0), "head": (-6, 0, 0)},
    "senal_lado": {"upper_arm_R": (0, 0, -95), "upper_arm_L": (0, 0, 95), "head": (0, -10, 0)},
    "senal_parar": {"upper_arm_R": (95, 0, -10), "forearm_R": (-10, 0, 0), "hand_R": (-70, 0, 0), "head": (0, 6, 0)},
    "cargar_hombro": {"spine": (-6, 0, 0), "upper_arm_R": (0, 0, -150), "forearm_R": (120, 0, 0), "upper_arm_L": (20, 0, 15),
                      "thigh_L": (10, 0, 0), "head": (0, 12, 0)},
    "cargar_pesado": {"spine": (-14, 0, 0), "upper_arm_L": (55, 0, 12), "upper_arm_R": (55, 0, -12),
                      "forearm_L": (95, 0, 0), "forearm_R": (95, 0, 0), "hips": (-4, 0, 0)},
    # emociones y vida diaria
    "hombros": {"upper_arm_L": (10, 0, 35), "upper_arm_R": (10, 0, -35), "forearm_L": (70, 0, 0), "forearm_R": (70, 0, 0),
                "head": (0, 0, 10)},
    "pensar": {"upper_arm_R": (50, 0, -10), "forearm_R": (130, 0, 0), "head": (6, 10, 0), "upper_arm_L": (30, 0, 25),
               "forearm_L": (100, 0, 0)},
    "rascar_cabeza": {"upper_arm_R": (0, 0, -140), "forearm_R": (115, 0, 0), "head": (0, -8, 6)},
    "cara_palma": {"upper_arm_R": (70, 0, -5), "forearm_R": (140, 0, 0), "head": (24, 0, 0), "spine": (10, 0, 0)},
    "aplaudir": {"upper_arm_L": (55, 0, 5), "upper_arm_R": (55, 0, -5), "forearm_L": (60, 0, 0), "forearm_R": (60, 0, 0)},
    "aplaudir_abierto": {"upper_arm_L": (45, 0, 38), "upper_arm_R": (45, 0, -38), "forearm_L": (60, 0, 0), "forearm_R": (60, 0, 0)},
    "gesto_a": {"upper_arm_R": (50, 0, -22), "forearm_R": (70, 0, 0), "head": (0, 6, 0)},
    "gesto_b": {"upper_arm_L": (45, 0, 25), "upper_arm_R": (40, 0, -25), "forearm_L": (65, 0, 0), "forearm_R": (70, 0, 0)},
    "gesto_c": {"upper_arm_R": (80, 0, -12), "forearm_R": (35, 0, 0), "upper_arm_L": (15, 0, 14), "head": (-4, -8, 0)},
    "miedo": {"spine": (-12, 0, 0), "upper_arm_L": (60, 0, 20), "upper_arm_R": (60, 0, -20), "forearm_L": (120, 0, 0),
              "forearm_R": (120, 0, 0), "head": (-10, 0, 0), "thigh_L": (14, 0, 0), "thigh_R": (14, 0, 0),
              "shin_L": (-26, 0, 0), "shin_R": (-26, 0, 0)},
    "encogerse": {"spine": (26, 0, 0), "head": (20, 0, 0), "upper_arm_L": (45, 0, 10), "upper_arm_R": (45, 0, -10),
                  "forearm_L": (130, 0, 0), "forearm_R": (130, 0, 0), "thigh_L": (16, 0, 0), "thigh_R": (16, 0, 0),
                  "shin_L": (-30, 0, 0), "shin_R": (-30, 0, 0)},
    "triste_pie": {"spine": (16, 0, 0), "head": (26, 0, 0), "upper_arm_L": (-6, 0, 6), "upper_arm_R": (-6, 0, -6)},
    "furia": {"spine": (14, 0, 0), "head": (14, 0, 0), "upper_arm_L": (30, 0, 20), "upper_arm_R": (30, 0, -20),
              "forearm_L": (95, 0, 0), "forearm_R": (95, 0, 0)},
    "dedo": {"upper_arm_R": (100, 0, -8), "forearm_R": (4, 0, 0), "spine": (8, 0, 0), "head": (6, 0, 0)},
    "golpe_puno": {"spine": (8, -20, 0), "upper_arm_R": (95, 0, -6), "forearm_R": (5, 0, 0), "upper_arm_L": (45, 0, 15),
                   "forearm_L": (110, 0, 0), "thigh_L": (18, 0, 0), "thigh_R": (-12, 0, 0)},
    "empujon": {"spine": (14, 0, 0), "upper_arm_L": (95, 0, 8), "upper_arm_R": (95, 0, -8), "thigh_L": (24, 0, 0),
                "thigh_R": (-16, 0, 0)},
    "burla": {"head": (-10, 0, 14), "upper_arm_L": (20, 0, 28), "upper_arm_R": (20, 0, -28), "forearm_L": (50, 0, 0),
              "forearm_R": (50, 0, 0)},
    "dar_espalda": {"hips": (0, 170, 0)},
    "comer_boca": {"upper_arm_R": (60, 0, -6), "forearm_R": (125, 0, 0), "head": (8, 0, 0)},
    "comer_plato": {"spine": (14, 0, 0), "upper_arm_R": (40, 0, -6), "forearm_R": (70, 0, 0), "head": (24, 0, 0)},
    "beber": {"upper_arm_R": (70, 0, -8), "forearm_R": (138, 0, 0), "head": (-20, 0, 0)},
    "escribir": {"spine": (14, 0, 0), "head": (28, 0, 0), "upper_arm_L": (40, 0, 8), "upper_arm_R": (45, 0, -8),
                 "forearm_L": (80, 0, 0), "forearm_R": (82, 0, 0)},
    "sentado_hablar": {"spine": (4, 0, 0), "thigh_L": (90, 0, 0), "thigh_R": (90, 0, 0), "shin_L": (-90, 0, 0),
                       "shin_R": (-90, 0, 0), "upper_arm_R": (45, 0, -18), "forearm_R": (80, 0, 0)},
    "sentado_triste": {"spine": (24, 0, 0), "head": (32, 0, 0), "thigh_L": (90, 0, 0), "thigh_R": (90, 0, 0),
                       "shin_L": (-90, 0, 0), "shin_R": (-90, 0, 0), "upper_arm_L": (20, 0, 6), "upper_arm_R": (20, 0, -6)},
    "sentado_cruzado": {"thigh_L": (90, 0, 0), "thigh_R": (96, 0, 12), "shin_L": (-90, 0, 0), "shin_R": (-60, 0, 0),
                        "upper_arm_L": (35, 0, 20), "forearm_L": (95, 0, 0)},
    "sentado_atras": {"spine": (-12, 0, 0), "head": (-8, 0, 0), "thigh_L": (90, 0, 0), "thigh_R": (90, 0, 0),
                      "shin_L": (-90, 0, 0), "shin_R": (-90, 0, 0), "upper_arm_L": (20, 0, 30), "upper_arm_R": (20, 0, -30)},
    "recostado_codo": {"spine": (12, 0, 0), "thigh_L": (90, 0, 0), "thigh_R": (90, 0, 0), "shin_L": (-90, 0, 0),
                       "shin_R": (-90, 0, 0), "upper_arm_R": (30, 0, -20), "forearm_R": (100, 0, 0), "head": (6, 12, 0)},
    "caer_atras": {"hips": (-30, 0, 0), "spine": (-22, 0, 0), "upper_arm_L": (0, 0, 120), "upper_arm_R": (0, 0, -120),
                   "thigh_L": (20, 0, 0), "thigh_R": (10, 0, 0)},
    "sentado_suelo": {"hips": (8, 0, 0), "thigh_L": (82, 0, 8), "thigh_R": (82, 0, -8), "shin_L": (-12, 0, 0),
                      "shin_R": (-12, 0, 0), "upper_arm_L": (14, 0, 10), "upper_arm_R": (14, 0, -10)},
    "estirar": {"spine": (-10, 0, 0), "upper_arm_L": (0, 0, 170), "upper_arm_R": (0, 0, -170), "head": (-14, 0, 0)},
    "bostezar": {"spine": (-8, 0, 0), "head": (-16, 0, 0), "upper_arm_R": (60, 0, -14), "forearm_R": (130, 0, 0)},
    "teclear": {"spine": (10, 0, 0), "thigh_L": (90, 0, 0), "thigh_R": (90, 0, 0), "shin_L": (-90, 0, 0), "shin_R": (-90, 0, 0),
                "upper_arm_L": (45, 0, 8), "upper_arm_R": (45, 0, -8), "forearm_L": (60, 0, 0), "forearm_R": (60, 0, 0),
                "head": (14, 0, 0)},
}.items()}

# Acción base: fases (tiempo normalizado, pose, dx, dy, dz de cadera en metros; -Y es el frente), segundos, bucle,
# categoría, emoción, etiquetas de acción, descripción y cara recomendada.
def A(cat, nombre, seg, fases, emocion="neutral", etiquetas=(), desc="", cara="neutra", bucle=False, mueve=0.0,
      aire=False, suelo=False, sinonimos=()):
    return dict(cat=cat, nombre=nombre, seg=seg, fases=fases, emocion=emocion, etiquetas=list(etiquetas),
                desc=desc, cara=cara, bucle=bucle, mueve=mueve, aire=aire, suelo=suelo, sinonimos=list(sinonimos))

def _loop(*poses):
    n = len(poses)
    return [(i / n, p, 0, 0, 0) for i, p in enumerate(poses)] + [(1, poses[0], 0, 0, 0)]

BASES = [
 # --- cotidiano
 A("cotidiano", "esperar", 3, _loop("neutra", "atencion"), etiquetas=["esperar", "quieto", "neutra", "respirar"], desc="espera de pie respirando", bucle=True),
 A("cotidiano", "mirar_alrededor", 3, [(0, "neutra", 0, 0, 0), (.3, "mirar_izquierda", 0, 0, 0), (.65, "mirar_derecha", 0, 0, 0), (1, "neutra", 0, 0, 0)], etiquetas=["mirar", "buscar", "girar_cabeza"], desc="gira la cabeza a los lados buscando algo", sinonimos=["observar", "vigilar"]),
 A("cotidiano", "mirar_arriba", 2.5, [(0, "neutra", 0, 0, 0), (.4, "mirar_arriba", 0, 0, 0), (.8, "mirar_arriba", 0, 0, 0), (1, "neutra", 0, 0, 0)], etiquetas=["mirar", "arriba", "alzar"], desc="levanta la vista al cielo o al techo"),
 A("cotidiano", "senalar", 2.5, [(0, "neutra", 0, 0, 0), (.3, "senalar", 0, 0, 0), (.8, "senalar", 0, 0, 0), (1, "neutra", 0, 0, 0)], etiquetas=["senalar", "indicar", "apuntar"], desc="extiende el brazo y señala", sinonimos=["apunta", "indica"]),
 A("cotidiano", "saludar", 2.5, [(0, "neutra", 0, 0, 0), (.25, "saludar", 0, 0, 0), (.5, "gesto_a", 0, 0, 0), (.75, "saludar", 0, 0, 0), (1, "neutra", 0, 0, 0)], emocion="alegria", etiquetas=["saludar", "hola", "mano"], desc="levanta la mano y saluda", cara="sonrisa"),
 A("cotidiano", "pensar", 3, [(0, "neutra", 0, 0, 0), (.3, "pensar", 0, 0, 0), (.85, "pensar", 0, 0, 0), (1, "neutra", 0, 0, 0)], etiquetas=["pensar", "dudar", "mano_barbilla"], desc="se lleva la mano a la barbilla y piensa", sinonimos=["reflexiona", "duda"]),
 A("cotidiano", "encogerse_hombros", 2, [(0, "neutra", 0, 0, 0), (.3, "hombros", 0, 0, 0), (.75, "hombros", 0, 0, 0), (1, "neutra", 0, 0, 0)], etiquetas=["hombros", "no_se", "duda"], desc="se encoge de hombros: ni idea", sinonimos=["ni idea"]),
 A("cotidiano", "rascarse_cabeza", 2.5, [(0, "neutra", 0, 0, 0), (.3, "rascar_cabeza", 0, 0, 0), (.6, "rascar_cabeza", .0, 0, 0), (1, "neutra", 0, 0, 0)], emocion="confusion", etiquetas=["rascar", "confundido"], desc="se rasca la cabeza confundido"),
 A("cotidiano", "cruzar_brazos", 3, [(0, "neutra", 0, 0, 0), (.3, "brazos_cruzados", 0, 0, 0), (.9, "brazos_cruzados", 0, 0, 0), (1, "neutra", 0, 0, 0)], etiquetas=["brazos_cruzados", "esperar"], desc="cruza los brazos y espera"),
 A("cotidiano", "agacharse", 2, [(0, "neutra", 0, 0, 0), (.45, "agachado", 0, 0, 0), (1, "agachado", 0, 0, 0)], etiquetas=["agachado", "agacharse", "bajar", "cuclillas"], desc="se agacha hasta quedar en cuclillas", sinonimos=["agacha", "en cuclillas", "baja"]),
 A("cotidiano", "levantarse_de_cuclillas", 2, [(0, "agachado", 0, 0, 0), (.55, "neutra", 0, 0, 0), (1, "neutra", 0, 0, 0)], etiquetas=["levantarse", "subir", "erguirse"], desc="se pone de pie desde cuclillas"),
 A("cotidiano", "recoger_objeto", 3, [(0, "neutra", 0, 0, 0), (.35, "cavar_abajo", 0, 0, 0), (.6, "cavar_abajo", 0, 0, 0), (1, "neutra", 0, 0, 0)], etiquetas=["recoger", "coger", "agachado", "suelo"], desc="se inclina y recoge algo del suelo", sinonimos=["levanta", "agarra"]),
 A("cotidiano", "bostezar", 3, [(0, "neutra", 0, 0, 0), (.4, "bostezar", 0, 0, 0), (.8, "bostezar", 0, 0, 0), (1, "neutra", 0, 0, 0)], emocion="cansancio", etiquetas=["bostezar", "sueno", "cansado"], desc="bosteza tapándose la boca", cara="neutra"),
 A("cotidiano", "estirarse", 3, [(0, "neutra", 0, 0, 0), (.4, "estirar", 0, 0, 0), (.8, "estirar", 0, 0, 0), (1, "neutra", 0, 0, 0)], etiquetas=["estirar", "desperezarse"], desc="estira los brazos hacia arriba"),
 A("cotidiano", "escribir_de_pie", 4, [(0, "neutra", 0, 0, 0), (.25, "escribir", 0, 0, 0), (.75, "escribir", 0, 0, 0), (1, "neutra", 0, 0, 0)], etiquetas=["escribir", "apuntar"], desc="anota algo mirando hacia abajo"),
 A("cotidiano", "dar_la_espalda", 2, [(0, "neutra", 0, 0, 0), (.5, "dar_espalda", 0, 0, 0), (1, "dar_espalda", 0, 0, 0)], emocion="desprecio", etiquetas=["espalda", "girar", "ignorar"], desc="gira y da la espalda a cámara"),
 # --- hablar
 A("hablar", "hablar_gesto_a", 3, [(0, "neutra", 0, 0, 0), (.25, "gesto_a", 0, 0, 0), (.55, "gesto_c", 0, 0, 0), (.8, "gesto_a", 0, 0, 0), (1, "neutra", 0, 0, 0)], etiquetas=["hablar", "explicar", "gesto"], desc="explica con un brazo", bucle=False, sinonimos=["explica", "cuenta"]),
 A("hablar", "hablar_gesto_b", 3, [(0, "neutra", 0, 0, 0), (.25, "gesto_b", 0, 0, 0), (.6, "gesto_c", 0, 0, 0), (1, "gesto_b", 0, 0, 0)], etiquetas=["hablar", "explicar", "dos_manos"], desc="explica con las dos manos abiertas"),
 A("hablar", "hablar_enfatico", 3, [(0, "gesto_b", 0, 0, 0), (.3, "dedo", 0, 0, 0), (.55, "gesto_c", 0, 0, 0), (.8, "dedo", 0, 0, 0), (1, "gesto_b", 0, 0, 0)], emocion="enfasis", etiquetas=["hablar", "enfatizar", "dedo"], desc="enfatiza cada idea con el dedo"),
 A("hablar", "presentar", 3, [(0, "neutra", 0, 0, 0), (.3, "senal_lado", 0, 0, 0), (.8, "gesto_b", 0, 0, 0), (1, "neutra", 0, 0, 0)], etiquetas=["presentar", "mostrar", "ofrecer"], desc="abre los brazos para presentar algo"),
 A("hablar", "contar_secreto", 3, [(0, "neutra", 0, 0, 0), (.3, "encorvado", 0, 0, .0), (.8, "encorvado", 0, 0, 0), (1, "neutra", 0, 0, 0)], etiquetas=["hablar", "secreto", "susurrar"], desc="se inclina como contando un secreto"),
 A("hablar", "hablar_pensando", 3.5, [(0, "pensar", 0, 0, 0), (.4, "gesto_a", 0, 0, 0), (.8, "pensar", 0, 0, 0), (1, "pensar", 0, 0, 0)], etiquetas=["hablar", "pensar", "dudar"], desc="habla dudando, mano en la barbilla"),
 A("hablar", "preguntar", 2.5, [(0, "neutra", 0, 0, 0), (.3, "gesto_b", 0, 0, 0), (.8, "hombros", 0, 0, 0), (1, "neutra", 0, 0, 0)], etiquetas=["preguntar", "duda"], desc="abre las manos para preguntar"),
 A("hablar", "negar_con_cabeza", 2, [(0, "neutra", 0, 0, 0), (.2, "mirar_izquierda", 0, 0, 0), (.45, "mirar_derecha", 0, 0, 0), (.7, "mirar_izquierda", 0, 0, 0), (1, "neutra", 0, 0, 0)], etiquetas=["negar", "no"], desc="niega con la cabeza", sinonimos=["dice que no"]),
 A("hablar", "asentir", 2, [(0, "neutra", 0, 0, 0), (.2, "atencion", 0, 0, 0), (.4, "mirar_abajo", 0, 0, 0), (.7, "atencion", 0, 0, 0), (1, "neutra", 0, 0, 0)], etiquetas=["asentir", "si", "afirmar"], desc="asiente con la cabeza", sinonimos=["dice que si"]),
 # --- dolor
 A("dolor", "dolor_espalda", 3, [(0, "neutra", 0, 0, 0), (.3, "encorvado", 0, 0, 0), (.6, "dolor", 0, 0, -.04), (1, "encorvado", 0, 0, 0)], emocion="dolor", etiquetas=["dolor", "espalda", "encorvado"], desc="se agarra la espalda con dolor", cara="dolor", sinonimos=["le duele", "duele"]),
 A("dolor", "dolor_golpe", 2.5, [(0, "neutra", 0, 0, 0), (.2, "dolor", 0, .1, -.05), (.6, "dolor", 0, 0, -.06), (1, "encorvado", 0, 0, 0)], emocion="dolor", etiquetas=["dolor", "golpe", "auch"], desc="recibe un golpe y se dobla", cara="dolor"),
 A("dolor", "dolor_pie", 3, [(0, "neutra", 0, 0, 0), (.25, "tropezar", 0, 0, 0), (.6, "dolor", 0, 0, -.03), (1, "encorvado", 0, 0, 0)], emocion="dolor", etiquetas=["dolor", "pie", "saltar_a_la_pata"], desc="se agarra el pie dolorido", cara="dolor"),
 A("dolor", "dolor_cabeza", 3, [(0, "neutra", 0, 0, 0), (.3, "manos_cabeza", 0, 0, 0), (.8, "manos_cabeza", 0, 0, 0), (1, "encorvado", 0, 0, 0)], emocion="dolor", etiquetas=["dolor", "cabeza", "manos_cabeza"], desc="se agarra la cabeza de dolor", cara="dolor", sinonimos=["jaqueca"]),
 A("dolor", "dolor_estomago", 3, [(0, "neutra", 0, 0, 0), (.3, "dolor", 0, 0, -.02), (.7, "encogerse", 0, 0, 0), (1, "dolor", 0, 0, 0)], emocion="dolor", etiquetas=["dolor", "estomago", "doblarse"], desc="se dobla agarrándose el estómago", cara="dolor"),
 A("dolor", "dolor_mano", 2.5, [(0, "neutra", 0, 0, 0), (.25, "cara_palma", 0, 0, 0), (.6, "dolor", 0, 0, 0), (1, "encorvado", 0, 0, 0)], emocion="dolor", etiquetas=["dolor", "mano", "quemarse"], desc="se sacude la mano dolorida", cara="dolor"),
 A("dolor", "retorcerse", 3, [(0, "dolor", 0, 0, 0), (.3, "encogerse", 0, 0, 0), (.6, "dolor", 0, 0, 0), (1, "encogerse", 0, 0, 0)], emocion="dolor", etiquetas=["dolor", "retorcerse"], desc="se retuerce en el sitio", cara="dolor"),
 # --- caminar
 A("caminar", "caminar", 1, _loop("paso_izquierdo", "neutra", "paso_derecho", "neutra"), etiquetas=["caminar", "andar", "paso"], desc="caminar normal", bucle=True, mueve=1.3, sinonimos=["anda", "camina"]),
 A("caminar", "caminar_triste", 1.3, [(0, "triste_pie", 0, 0, 0), (.25, "paso_izquierdo", 0, 0, 0), (.5, "triste_pie", 0, 0, 0), (.75, "paso_derecho", 0, 0, 0), (1, "triste_pie", 0, 0, 0)], emocion="tristeza", etiquetas=["caminar", "triste", "arrastrar_pies"], desc="camina con la cabeza baja", bucle=True, mueve=1.0, cara="llanto"),
 A("caminar", "caminar_alegre", .9, [(0, "paso_izquierdo", 0, 0, .02), (.25, "celebrar", 0, 0, 0), (.5, "paso_derecho", 0, 0, .02), (.75, "celebrar", 0, 0, 0), (1, "paso_izquierdo", 0, 0, .02)], emocion="alegria", etiquetas=["caminar", "alegre", "saltito"], desc="camina saltando de alegría", bucle=True, mueve=1.5, cara="sonrisa"),
 A("caminar", "caminar_sigiloso", 1.4, [(0, "agachado", 0, 0, 0), (.25, "paso_izquierdo", 0, 0, -.12), (.5, "agachado", 0, 0, 0), (.75, "paso_derecho", 0, 0, -.12), (1, "agachado", 0, 0, 0)], emocion="miedo", etiquetas=["caminar", "sigilo", "agachado"], desc="camina agachado sin hacer ruido", bucle=True, mueve=.7, sinonimos=["de puntillas", "sigilosamente"]),
 A("caminar", "caminar_cargando", 1.2, [(0, "cargar", 0, 0, 0), (.25, "paso_izquierdo", 0, 0, 0), (.5, "cargar", 0, 0, 0), (.75, "paso_derecho", 0, 0, 0), (1, "cargar", 0, 0, 0)], etiquetas=["caminar", "cargar", "llevar"], desc="camina con un peso en los brazos", bucle=True, mueve=1.0),
 A("caminar", "correr", .6, [(0, "paso_izquierdo", 0, 0, .05), (.25, "salto", 0, 0, .12), (.5, "paso_derecho", 0, 0, .05), (.75, "salto", 0, 0, .12), (1, "paso_izquierdo", 0, 0, .05)], etiquetas=["correr", "huir", "prisa"], desc="corre rápido", bucle=True, mueve=4.0, aire=True, sinonimos=["corre", "huye"]),
 A("caminar", "caminar_borracho", 1.6, [(0, "paso_izquierdo", .05, 0, 0), (.25, "tropezar", -.05, 0, 0), (.5, "paso_derecho", .05, 0, 0), (.75, "neutra", -.05, 0, 0), (1, "paso_izquierdo", .05, 0, 0)], etiquetas=["caminar", "tambalear", "mareado"], desc="camina tambaleándose", bucle=True, mueve=.8),
 # --- contento
 A("contento", "celebrar", 2.5, [(0, "neutra", 0, 0, 0), (.3, "celebrar", 0, 0, 0), (.45, "salto", 0, 0, .25), (.7, "celebrar", 0, 0, 0), (1, "celebrar", 0, 0, 0)], emocion="alegria", etiquetas=["celebrar", "victoria", "brazos_arriba"], desc="levanta los brazos y celebra", cara="sonrisa", aire=True, sinonimos=["festeja", "gana"]),
 A("contento", "aplaudir", 2.5, _loop("aplaudir_abierto", "aplaudir", "aplaudir_abierto", "aplaudir"), emocion="alegria", etiquetas=["aplaudir", "palmas", "ovacion"], desc="aplaude contento", cara="sonrisa", bucle=True),
 A("contento", "saltar_de_alegria", 1.4, [(0, "neutra", 0, 0, 0), (.2, "agachado", 0, 0, -.1), (.45, "celebrar", 0, 0, .3), (.8, "agachado", 0, 0, -.08), (1, "neutra", 0, 0, 0)], emocion="alegria", etiquetas=["saltar", "alegria", "brincar"], desc="salta con los puños arriba", cara="sonrisa", aire=True),
 A("contento", "reir", 2.5, _loop("encorvado", "atencion", "encorvado", "atencion"), emocion="alegria", etiquetas=["reir", "carcajada", "risa"], desc="se ríe a carcajadas inclinándose", cara="sonrisa", bucle=True, sinonimos=["se rie"]),
 A("contento", "bailar", 2, _loop("paso_izquierdo", "celebrar", "paso_derecho", "celebrar"), emocion="alegria", etiquetas=["bailar", "ritmo", "fiesta"], desc="baila con ritmo", cara="sonrisa", bucle=True),
 A("contento", "chocar_los_cinco", 2, [(0, "neutra", 0, 0, 0), (.3, "senal_alto", 0, 0, 0), (.55, "senal_alto", 0, 0, 0), (1, "neutra", 0, 0, 0)], emocion="alegria", etiquetas=["chocar", "cinco", "mano_arriba"], desc="levanta la mano para chocar los cinco", cara="sonrisa"),
 A("contento", "pulgar_arriba", 2, [(0, "neutra", 0, 0, 0), (.3, "senalar", 0, 0, 0), (.75, "senalar", 0, 0, 0), (1, "neutra", 0, 0, 0)], emocion="alegria", etiquetas=["aprobar", "pulgar", "ok"], desc="aprueba con el brazo extendido", cara="sonrisa"),
 A("contento", "respirar_aliviado", 3, [(0, "encorvado", 0, 0, 0), (.4, "estirar", 0, 0, 0), (.75, "atencion", 0, 0, 0), (1, "neutra", 0, 0, 0)], emocion="alivio", etiquetas=["aliviado", "suspirar"], desc="suspira aliviado", cara="sonrisa"),
 # --- grosero
 A("grosero", "senalar_con_dedo", 2.5, [(0, "neutra", 0, 0, 0), (.3, "dedo", 0, 0, 0), (.8, "dedo", 0, 0, 0), (1, "neutra", 0, 0, 0)], emocion="enfado", etiquetas=["senalar", "acusar", "dedo"], desc="señala acusando con el dedo", cara="dolor", sinonimos=["acusa"]),
 A("grosero", "empujar_a_alguien", 2, [(0, "neutra", 0, 0, 0), (.35, "empujon", 0, -.12, 0), (.6, "empujon", 0, -.15, 0), (1, "neutra", 0, 0, 0)], emocion="enfado", etiquetas=["empujar", "empujon", "pelea"], desc="empuja con las dos manos", cara="dolor"),
 A("grosero", "burlarse", 2.5, [(0, "neutra", 0, 0, 0), (.3, "burla", 0, 0, 0), (.6, "gesto_c", 0, 0, 0), (1, "burla", 0, 0, 0)], emocion="burla", etiquetas=["burlar", "reirse_de", "chulo"], desc="se burla con aire chulo", cara="sonrisa", sinonimos=["se rie de"]),
 A("grosero", "golpear", 2, [(0, "golpe_puno", 0, 0, 0), (.35, "golpe_puno", 0, -.2, 0), (.6, "golpe_puno", 0, -.05, 0), (1, "neutra", 0, 0, 0)], emocion="enfado", etiquetas=["golpear", "puno", "pegar"], desc="lanza un puñetazo", cara="dolor", sinonimos=["pega", "puñetazo"]),
 A("grosero", "enfadarse", 3, [(0, "neutra", 0, 0, 0), (.25, "furia", 0, 0, 0), (.75, "furia", 0, 0, 0), (1, "furia", 0, 0, 0)], emocion="enfado", etiquetas=["enfado", "furia", "rabia"], desc="aprieta los puños furioso", cara="dolor", sinonimos=["se enfada", "furioso"]),
 A("grosero", "ignorar", 2.5, [(0, "neutra", 0, 0, 0), (.3, "dar_espalda", 0, 0, 0), (.6, "brazos_cruzados", 0, 0, 0), (1, "brazos_cruzados", 0, 0, 0)], emocion="desprecio", etiquetas=["ignorar", "despreciar"], desc="da la espalda y cruza los brazos", cara="neutra"),
 A("grosero", "gritar", 2.5, [(0, "neutra", 0, 0, 0), (.25, "furia", 0, 0, 0), (.5, "mirar_arriba", 0, 0, 0), (1, "furia", 0, 0, 0)], emocion="enfado", etiquetas=["gritar", "chillar", "furia"], desc="grita con los puños cerrados", cara="susto", sinonimos=["chilla", "grita"]),
 A("grosero", "retar", 2.5, [(0, "neutra", 0, 0, 0), (.3, "furia", 0, -.08, 0), (.75, "golpe_puno", 0, -.08, 0), (1, "furia", 0, 0, 0)], emocion="enfado", etiquetas=["retar", "pelea", "desafiar"], desc="se planta y reta a pelear", cara="dolor"),
 # --- asustado
 A("asustado", "susto_brusco", 2, [(0, "neutra", 0, 0, 0), (.15, "miedo", 0, .08, .12), (.6, "miedo", 0, .05, 0), (1, "miedo", 0, 0, 0)], emocion="miedo", etiquetas=["susto", "sobresalto", "miedo"], desc="se sobresalta de golpe", cara="susto", aire=True, sinonimos=["se asusta", "se sobresalta"]),
 A("asustado", "temblar", 2.5, _loop("miedo", "encogerse", "miedo", "encogerse"), emocion="miedo", etiquetas=["temblar", "miedo", "frio"], desc="tiembla de miedo", cara="susto", bucle=True),
 A("asustado", "retroceder", 2, [(0, "neutra", 0, 0, 0), (.3, "miedo", 0, .15, 0), (1, "miedo", 0, .55, 0)], emocion="miedo", etiquetas=["retroceder", "atras", "miedo"], desc="retrocede con las manos al frente", cara="susto", mueve=.55),
 A("asustado", "esconderse", 2.5, [(0, "neutra", 0, 0, 0), (.4, "encogerse", 0, 0, -.2), (1, "encogerse", 0, 0, -.2)], emocion="miedo", etiquetas=["esconderse", "agachado", "miedo"], desc="se encoge para esconderse", cara="susto"),
 A("asustado", "huir_corriendo", 1.2, [(0, "miedo", 0, 0, 0), (.3, "paso_izquierdo", 0, .3, .05), (.6, "salto", 0, .8, .1), (1, "paso_derecho", 0, 1.4, .05)], emocion="miedo", etiquetas=["huir", "correr", "miedo"], desc="sale corriendo espantado", cara="susto", mueve=1.4, aire=True),
 A("asustado", "paralizado", 3, [(0, "neutra", 0, 0, 0), (.15, "miedo", 0, 0, 0), (1, "miedo", 0, 0, 0)], emocion="miedo", etiquetas=["paralizado", "quieto", "miedo"], desc="se queda helado", cara="susto"),
 A("asustado", "cubrirse_la_cara", 2.5, [(0, "neutra", 0, 0, 0), (.25, "manos_cabeza", 0, 0, 0), (1, "encogerse", 0, 0, 0)], emocion="miedo", etiquetas=["cubrirse", "proteger", "miedo"], desc="se cubre la cabeza con los brazos", cara="susto"),
 A("asustado", "mirar_asustado", 3, [(0, "miedo", 0, 0, 0), (.3, "mirar_izquierda", 0, 0, 0), (.65, "mirar_derecha", 0, 0, 0), (1, "miedo", 0, 0, 0)], emocion="miedo", etiquetas=["mirar", "miedo", "vigilar"], desc="mira a todos lados con miedo", cara="susto"),
 # --- sentado
 A("sentado", "sentarse", 2, [(0, "neutra", 0, 0, 0), (.4, "agachado", 0, 0, -.1), (1, "sentado", 0, 0, -.4)], etiquetas=["sentarse", "sentado", "silla"], desc="se sienta en una silla", sinonimos=["se sienta", "toma asiento"]),
 A("sentado", "levantarse_de_silla", 2, [(0, "sentado", 0, 0, -.4), (.5, "agachado", 0, 0, -.1), (1, "neutra", 0, 0, 0)], etiquetas=["levantarse", "silla", "pararse"], desc="se levanta de la silla", sinonimos=["se levanta", "se para"]),
 A("sentado", "sentado_hablando", 3, [(0, "sentado", 0, 0, -.4), (.3, "sentado_hablar", 0, 0, -.4), (.7, "gesto_a", 0, 0, -.4), (1, "sentado_hablar", 0, 0, -.4)], etiquetas=["sentado", "hablar"], desc="sentado habla con una mano", cara="neutra"),
 A("sentado", "sentado_esperando", 3, _loop("sentado", "sentado_atras"), etiquetas=["sentado", "esperar", "aburrido"], desc="sentado, espera aburrido", bucle=True),
 A("sentado", "sentado_triste", 3, [(0, "sentado", 0, 0, -.4), (.4, "sentado_triste", 0, 0, -.4), (1, "sentado_triste", 0, 0, -.4)], emocion="tristeza", etiquetas=["sentado", "triste"], desc="sentado, cabizbajo", cara="llanto"),
 A("sentado", "sentado_escribiendo", 4, _loop("teclear", "escribir", "teclear", "escribir"), etiquetas=["sentado", "teclear", "ordenador", "escribir"], desc="teclea en un ordenador", bucle=True, sinonimos=["trabaja", "teclea"]),
 A("sentado", "sentado_cruzar_piernas", 3, [(0, "sentado", 0, 0, -.4), (.4, "sentado_cruzado", 0, 0, -.4), (1, "sentado_cruzado", 0, 0, -.4)], etiquetas=["sentado", "cruzar_piernas", "relajado"], desc="cruza las piernas sentado"),
 A("sentado", "sentado_recostado", 3, [(0, "sentado", 0, 0, -.4), (.4, "recostado_codo", 0, 0, -.4), (1, "recostado_codo", 0, 0, -.4)], etiquetas=["sentado", "recostarse", "relajado"], desc="se recuesta con el codo apoyado"),
 A("sentado", "sentarse_en_el_suelo", 2.5, [(0, "neutra", 0, 0, 0), (.4, "agachado", 0, 0, 0), (1, "sentado_suelo", 0, 0, -.62)], etiquetas=["sentarse", "suelo"], desc="se sienta en el suelo", suelo=True),
 # --- triste
 A("triste", "llorar", 3, _loop("llorar", "encogerse", "llorar", "encogerse"), emocion="tristeza", etiquetas=["llorar", "llanto", "triste"], desc="llora tapándose la cara", cara="llanto", bucle=True, sinonimos=["llora", "sollozar"]),
 A("triste", "cabeza_baja", 3, [(0, "neutra", 0, 0, 0), (.4, "triste_pie", 0, 0, 0), (1, "triste_pie", 0, 0, 0)], emocion="tristeza", etiquetas=["triste", "cabeza_baja", "derrotado"], desc="baja la cabeza derrotado", cara="llanto"),
 A("triste", "arrodillarse", 2.5, [(0, "neutra", 0, 0, 0), (.5, "agachado", 0, 0, -.1), (1, "arrodillado", 0, 0, -.3)], emocion="tristeza", etiquetas=["arrodillarse", "rendirse"], desc="cae de rodillas", cara="llanto", sinonimos=["se arrodilla"]),
 A("triste", "abrazarse", 3, [(0, "neutra", 0, 0, 0), (.4, "brazos_cruzados", 0, 0, 0), (1, "encogerse", 0, 0, 0)], emocion="tristeza", etiquetas=["abrazarse", "consolarse"], desc="se abraza a sí mismo", cara="llanto"),
 A("triste", "suspirar", 3, [(0, "atencion", 0, 0, 0), (.4, "estirar", 0, 0, 0), (.8, "triste_pie", 0, 0, 0), (1, "triste_pie", 0, 0, 0)], emocion="tristeza", etiquetas=["suspirar", "resignarse"], desc="suspira resignado", cara="neutra"),
 A("triste", "mirar_al_suelo", 3, [(0, "neutra", 0, 0, 0), (.4, "mirar_abajo", 0, 0, 0), (1, "mirar_abajo", 0, 0, 0)], emocion="tristeza", etiquetas=["mirar", "suelo", "triste"], desc="mira al suelo sin ganas", cara="neutra"),
 A("triste", "cara_en_las_manos", 3, [(0, "neutra", 0, 0, 0), (.4, "cara_palma", 0, 0, 0), (1, "llorar", 0, 0, 0)], emocion="tristeza", etiquetas=["triste", "cara_palma", "frustrado"], desc="se tapa la cara con la mano", cara="llanto", sinonimos=["facepalm"]),
 # --- caída
 A("caida", "caer_hacia_delante", 1.6, [(0, "neutra", 0, 0, 0), (.3, "tropezar", 0, -.1, 0), (.6, "caida", 0, -.4, .1), (1, "tumbado", 0, -.9, -.78)], emocion="dolor", etiquetas=["caer", "caida", "tropezar"], desc="tropieza y cae de bruces", cara="susto", suelo=True, aire=True, sinonimos=["se cae", "tropieza"]),
 A("caida", "caer_de_espaldas", 1.6, [(0, "neutra", 0, 0, 0), (.3, "caer_atras", 0, .2, .05), (1, "tumbado", 0, .7, -.78)], emocion="dolor", etiquetas=["caer", "espaldas", "resbalar"], desc="resbala y cae de espaldas", cara="susto", suelo=True, aire=True),
 A("caida", "levantarse_del_suelo", 3, [(0, "tumbado", 0, 0, -.78), (.4, "arrodillado", 0, 0, -.3), (.75, "agachado", 0, 0, 0), (1, "neutra", 0, 0, 0)], etiquetas=["levantarse", "suelo", "incorporarse"], desc="se levanta del suelo con esfuerzo", suelo=True),
 A("caida", "caer_de_rodillas", 1.5, [(0, "neutra", 0, 0, 0), (.4, "arrodillado", 0, 0, -.2), (1, "arrodillado", 0, 0, -.3)], emocion="dolor", etiquetas=["caer", "rodillas"], desc="cae de rodillas"),
 A("caida", "tropezar_y_recuperarse", 1.5, [(0, "paso_izquierdo", 0, 0, 0), (.3, "tropezar", 0, -.1, -.03), (.65, "caida", 0, -.15, 0), (1, "neutra", 0, 0, 0)], emocion="susto", etiquetas=["tropezar", "recuperarse", "casi_caer"], desc="casi se cae y se recupera", cara="susto", sinonimos=["traspies"]),
 A("caida", "desplomarse", 2, [(0, "neutra", 0, 0, 0), (.4, "encogerse", 0, 0, -.15), (1, "tumbado", 0, 0, -.78)], emocion="dolor", etiquetas=["desmayarse", "desplomarse", "caer"], desc="se desploma desmayado", cara="ojos_x", suelo=True, sinonimos=["se desmaya"]),
 A("caida", "quedarse_tumbado", 3, [(0, "tumbado", 0, 0, -.78), (1, "tumbado", 0, 0, -.78)], emocion="dolor", etiquetas=["tumbado", "noqueado", "suelo"], desc="queda tumbado inmóvil", cara="ojos_x", suelo=True, sinonimos=["noqueado"]),
 # --- salto
 A("salto", "saltar", 1.2, [(0, "neutra", 0, 0, 0), (.2, "agachado", 0, 0, -.12), (.5, "salto", 0, 0, .45), (.85, "agachado", 0, 0, -.12), (1, "neutra", 0, 0, 0)], etiquetas=["saltar", "brinco", "salto"], desc="salta en vertical", aire=True, sinonimos=["salta", "brinca"]),
 A("salto", "saltar_hacia_delante", 1.4, [(0, "neutra", 0, 0, 0), (.2, "agachado", 0, 0, -.12), (.55, "salto", 0, -.7, .4), (.9, "agachado", 0, -1.4, -.12), (1, "neutra", 0, -1.4, 0)], etiquetas=["saltar", "obstaculo", "avanzar"], desc="salta hacia delante", aire=True, mueve=1.4),
 A("salto", "saltar_y_caer_en_pose", 1.6, [(0, "neutra", 0, 0, 0), (.25, "agachado", 0, 0, -.14), (.55, "celebrar", 0, 0, .5), (.85, "agachado", 0, 0, -.18), (1, "agachado", 0, 0, -.18)], etiquetas=["saltar", "heroe", "aterrizar"], desc="salta y aterriza en cuclillas", aire=True),
 A("salto", "saltar_de_miedo", 1.1, [(0, "neutra", 0, 0, 0), (.2, "miedo", 0, .1, .35), (.7, "miedo", 0, .15, 0), (1, "miedo", 0, .15, 0)], emocion="miedo", etiquetas=["saltar", "susto"], desc="da un brinco del susto", cara="susto", aire=True),
 A("salto", "saltar_la_cuerda", .7, _loop("salto", "agachado"), etiquetas=["saltar", "cuerda", "juego"], desc="salta una y otra vez", bucle=True, aire=True),
 A("salto", "saltar_obstaculo", 1.3, [(0, "paso_izquierdo", 0, 0, 0), (.4, "salto", 0, -.5, .55), (.8, "paso_derecho", 0, -1.1, .05), (1, "paso_derecho", 0, -1.2, 0)], etiquetas=["saltar", "obstaculo", "vallar"], desc="salta un obstáculo corriendo", aire=True, mueve=1.2),
 # --- comer
 A("comer", "comer_con_la_mano", 3, _loop("comer_boca", "neutra", "comer_boca", "neutra"), etiquetas=["comer", "mordisco", "hamburguesa"], desc="se lleva la comida a la boca", bucle=True, sinonimos=["come", "muerde"]),
 A("comer", "comer_sentado", 3.5, _loop("comer_plato", "sentado_hablar", "comer_plato", "sentado_hablar"), etiquetas=["comer", "sentado", "plato", "cuchara"], desc="come sentado a la mesa", bucle=True),
 A("comer", "beber", 3, [(0, "neutra", 0, 0, 0), (.3, "beber", 0, 0, 0), (.8, "beber", 0, 0, 0), (1, "neutra", 0, 0, 0)], etiquetas=["beber", "tomar", "vaso"], desc="bebe de un vaso", sinonimos=["bebe", "toma"]),
 A("comer", "atragantarse", 2.5, [(0, "neutra", 0, 0, 0), (.25, "dolor", 0, 0, 0), (.6, "manos_cabeza", 0, 0, 0), (1, "encorvado", 0, 0, 0)], emocion="dolor", etiquetas=["atragantar", "ahogarse", "toser"], desc="se atraganta y tose", cara="susto"),
 A("comer", "relamerse", 2.5, [(0, "neutra", 0, 0, 0), (.4, "comer_boca", 0, 0, 0), (1, "atencion", 0, 0, 0)], emocion="alegria", etiquetas=["relamerse", "delicioso", "rico"], desc="se frota la barriga, delicioso", cara="sonrisa"),
 A("comer", "comer_con_prisa", 2, _loop("comer_boca", "comer_plato", "comer_boca", "comer_plato"), emocion="prisa", etiquetas=["comer", "prisa", "devorar"], desc="devora la comida con prisa", bucle=True),
 A("comer", "rechazar_comida", 2, [(0, "neutra", 0, 0, 0), (.3, "senal_parar", 0, 0, 0), (.7, "mirar_derecha", 0, 0, 0), (1, "neutra", 0, 0, 0)], emocion="asco", etiquetas=["rechazar", "asco", "no"], desc="rechaza la comida con la mano", cara="dolor"),
 # --- oficios
 A("oficio", "cavar", 2.4, _loop("cavar_arriba", "cavar_abajo", "cavar_arriba", "cavar_abajo"), etiquetas=["cavar", "excavar", "pala", "oficio"], desc="cava con una pala", bucle=True, sinonimos=["excava", "cava"]),
 A("oficio", "palear", 2.8, _loop("palear_carga", "palear_tiro"), etiquetas=["palear", "pala", "tierra", "oficio"], desc="carga y tira palas de tierra", bucle=True),
 A("oficio", "soldar", 3, [(0, "neutra", 0, 0, 0), (.25, "soldar", 0, 0, 0), (.9, "soldar", 0, 0, 0), (1, "neutra", 0, 0, 0)], etiquetas=["soldar", "soldadura", "oficio", "mascara"], desc="suelda inclinado sobre la pieza", sinonimos=["suelda"]),
 A("oficio", "operar_maquina", 3.5, [(0, "neutra", 0, 0, 0), (.25, "operar_mando", 0, 0, 0), (.6, "operar_mando", 0, 0, 0), (1, "operar_mando", 0, 0, 0)], etiquetas=["operar", "maquina", "mando", "oficio"], desc="maneja los mandos de una máquina", sinonimos=["opera", "maneja"]),
 A("oficio", "inspeccionar", 3.5, [(0, "neutra", 0, 0, 0), (.3, "inspeccionar", 0, 0, 0), (.65, "mirar_izquierda", 0, 0, 0), (1, "inspeccionar", 0, 0, 0)], etiquetas=["inspeccionar", "revisar", "mirar", "oficio"], desc="se inclina a revisar algo de cerca", sinonimos=["revisa", "examina"]),
 A("oficio", "cargar_a_hombro", 2.5, _loop("cargar_hombro", "paso_izquierdo", "cargar_hombro", "paso_derecho"), etiquetas=["cargar", "hombro", "llevar", "oficio"], desc="carga algo pesado al hombro", bucle=True, mueve=.9),
 A("oficio", "levantar_peso", 3, [(0, "neutra", 0, 0, 0), (.3, "cavar_abajo", 0, 0, 0), (.7, "cargar_pesado", 0, 0, 0), (1, "cargar_pesado", 0, 0, 0)], etiquetas=["cargar", "levantar", "peso", "caja", "oficio"], desc="levanta una caja pesada", sinonimos=["levanta caja"]),
 A("oficio", "senalizar_parar", 3, [(0, "neutra", 0, 0, 0), (.25, "senal_parar", 0, 0, 0), (.9, "senal_parar", 0, 0, 0), (1, "neutra", 0, 0, 0)], etiquetas=["senal", "parar", "alto", "oficio", "trafico"], desc="hace la señal de parar", sinonimos=["señala alto"]),
 A("oficio", "senalizar_avanzar", 3, _loop("senal_lado", "gesto_a", "senal_lado", "gesto_a"), etiquetas=["senal", "avanzar", "guiar", "oficio", "trafico"], desc="guía con los brazos para avanzar", bucle=True),
 A("oficio", "senalizar_arriba", 3, [(0, "neutra", 0, 0, 0), (.3, "senal_alto", 0, 0, 0), (.9, "senal_alto", 0, 0, 0), (1, "neutra", 0, 0, 0)], etiquetas=["senal", "arriba", "izar", "oficio", "grua"], desc="levanta el brazo para indicar a la grúa", sinonimos=["grúa"]),
 A("oficio", "martillar", 2, _loop("cavar_arriba", "cavar_abajo", "cavar_arriba", "cavar_abajo"), etiquetas=["martillar", "clavar", "golpear", "oficio"], desc="martillea con golpes secos", bucle=True),
 A("oficio", "empujar_carretilla", 2.4, _loop("empujar", "paso_izquierdo", "empujar", "paso_derecho"), etiquetas=["empujar", "carretilla", "oficio"], desc="empuja una carretilla", bucle=True, mueve=1.0),
]

CATEGORIAS = {"cotidiano": 28, "hablar": 20, "dolor": 18, "caminar": 18, "contento": 16, "grosero": 16, "asustado": 16,
              "sentado": 16, "triste": 14, "caida": 14, "salto": 12, "comer": 12, "oficio": 28}
VARIANTES = [("", 1.0, 1.0, False), ("_espejo", 1.0, 1.0, True), ("_lento", 1.45, .85, False),
             ("_rapido", .7, 1.1, False), ("_fuerte", 1.0, 1.3, False), ("_suave", 1.2, .65, False)]


def _hash_seed(text):
    return sum((i + 1) * ord(c) for i, c in enumerate(text)) % 100000


def espejo_pose(pose):
    out = {}
    for joint, (rx, ry, rz) in pose.items():
        if joint.endswith(".L"):
            out[joint[:-2] + ".R"] = (rx, -ry, -rz)
        elif joint.endswith(".R"):
            out[joint[:-2] + ".L"] = (rx, -ry, -rz)
        else:
            out[joint] = (rx, -ry, -rz) if joint in ("hips", "spine", "chest", "neck", "head") else (rx, ry, rz)
    return out


def construir_indice():
    """Genera la ficha de los clips: cada acción base y sus variantes de espejo, velocidad e intensidad."""
    clips, por_cat = [], {}
    for b in BASES:
        por_cat.setdefault(b["cat"], []).append(b)
    for cat, total in CATEGORIAS.items():
        bases = por_cat[cat]
        nuevos = []
        for suf, escala_t, amp, mir in VARIANTES:
            for b in bases:
                if len(nuevos) >= total:
                    break
                nombre = b["nombre"] + suf
                seg = round(b["seg"] * escala_t, 2)
                etiquetas = sorted(set(b["etiquetas"]) | {b["emocion"]} | ({"espejo"} if mir else set())
                                   | ({"lento"} if suf == "_lento" else set()) | ({"rapido"} if suf == "_rapido" else set()))
                poses = {p for _, p, *_ in b["fases"]}
                etiquetas = sorted(set(etiquetas) | {p for p in poses if p not in ("neutra", "atencion")})
                nuevos.append({
                    "nombre": nombre, "categoria": cat, "base": b["nombre"], "variante": suf.strip("_") or "base",
                    "descripcion": b["desc"] + {"": "", "_espejo": " (al otro lado)", "_lento": " (despacio)",
                                                "_rapido": " (rápido)", "_fuerte": " (con más fuerza)",
                                                "_suave": " (con suavidad)"}[suf],
                    "segundos": seg, "cuadros": int(round(seg * FPS)), "fps": FPS,
                    "emocion": b["emocion"], "etiquetas": etiquetas, "sinonimos": b["sinonimos"],
                    "poses": sorted(poses), "cara": b["cara"], "bucle": b["bucle"], "mueve_m": b["mueve"],
                    "aire": b["aire"], "suelo": b["suelo"], "inicio_activo": round(b["fases"][min(1, len(b["fases"]) - 1)][0] * seg, 2),
                    "amplitud": amp, "espejo": mir,
                    "claves": [[round(t, 3), p, dx, dy, dz] for t, p, dx, dy, dz in b["fases"]],
                    "fuente": "claves propias (procedural)",
                })
        if len(nuevos) < total:
            raise ValueError(f"categoría {cat}: faltan bases ({len(nuevos)} de {total})")
        clips.extend(nuevos)
    nombres = [c["nombre"] for c in clips]
    assert len(set(nombres)) == len(nombres), "nombres de clip repetidos"
    return {"version": 1, "fps": FPS, "total": len(clips),
            "categorias": {c: sum(1 for x in clips if x["categoria"] == c) for c in CATEGORIAS},
            "clips": clips}


def escribir_indice(path=INDEX_PATH):
    data = construir_indice()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return data


def cargar_indice(path=INDEX_PATH):
    if not Path(path).exists():
        return construir_indice()
    return json.loads(Path(path).read_text(encoding="utf-8"))


# ------------------------------------------------------------------ búsqueda por significado
SINONIMOS = {
    "agacha": "agachado", "agacharse": "agachado", "agachar": "agachado", "cuclillas": "agachado", "baja": "agachado",
    "salta": "saltar", "brinca": "saltar", "brinco": "saltar", "corre": "correr", "huye": "huir", "camina": "caminar",
    "anda": "caminar", "andar": "caminar", "sienta": "sentarse", "sentar": "sentarse", "siente": "sentarse",
    "levanta": "levantarse", "para": "parar", "cae": "caer", "tropieza": "tropezar", "llora": "llorar", "ríe": "reir",
    "rie": "reir", "come": "comer", "bebe": "beber", "cava": "cavar", "excava": "cavar", "suelda": "soldar",
    "señala": "senalar", "senala": "senalar", "apunta": "senalar", "saluda": "saludar", "habla": "hablar",
    "explica": "hablar", "grita": "gritar", "golpea": "golpear", "pega": "golpear", "empuja": "empujar",
    "carga": "cargar", "inspecciona": "inspeccionar", "revisa": "inspeccionar", "opera": "operar", "maneja": "operar",
    "asusta": "susto", "asustado": "susto", "miedo": "susto", "enfada": "enfado", "furioso": "enfado", "triste": "triste",
    "contento": "alegria", "feliz": "alegria", "alegre": "alegria", "dolor": "dolor", "duele": "dolor",
    "espera": "esperar", "piensa": "pensar", "duda": "pensar", "baila": "bailar", "aplaude": "aplaudir",
    "tumba": "tumbado", "desmaya": "desplomarse", "arrodilla": "arrodillarse", "estira": "estirarse",
    "mira": "mirar", "busca": "mirar", "gira": "girar", "tiembla": "temblar", "esconde": "esconderse", "retrocede": "retroceder",
}
RELLENO = {"el", "la", "los", "las", "un", "una", "unos", "unas", "se", "su", "sus", "de", "del", "al", "a", "en", "y", "o", "que",
           "con", "por", "para", "como", "muy", "lo", "le", "les", "me", "te", "ya", "y"}


def _norm(texto):
    t = unicodedata.normalize("NFD", texto.lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn")


def _raiz(palabra):
    p = _norm(palabra)
    if p not in SINONIMOS and p.endswith(("an", "en")) and p[:-1] in SINONIMOS:    # «sueldan» -> «suelda»
        p = p[:-1]
    p = SINONIMOS.get(p, p)
    p = _norm(p)
    for suf in ("ndose", "arse", "erse", "irse", "mente", "ando", "iendo", "aron", "ieron", "ado", "ido", "ada", "ida",
                "ando", "ar", "er", "ir", "an", "en", "as", "es", "os", "a", "e", "o", "s"):
        if p.endswith(suf) and len(p) - len(suf) >= 4:
            return p[:-len(suf)]
    return p


def _palabras(texto):
    return [w for w in re.findall(r"[a-zñáéíóúü]+", _norm(texto)) if w not in RELLENO]


def puntuar(clip, consulta):
    raices = [_raiz(w) for w in _palabras(consulta)]
    if not raices:
        return 0.0
    etiquetas = {_raiz(e) for e in clip["etiquetas"]}
    nombre = {_raiz(w) for w in re.split(r"[_\s]", clip["nombre"])}
    desc = {_raiz(w) for w in _palabras(clip["descripcion"])}
    sinon = {_raiz(w) for s in clip.get("sinonimos", []) for w in _palabras(s)}
    puntos = 0.0
    for r in raices:
        puntos += 3.0 * (r in etiquetas) + 2.5 * (r in nombre) + 1.5 * (r in sinon) + 1.0 * (r in desc)
        puntos += 1.2 * (_raiz(clip["categoria"]) == r) + 1.0 * (_raiz(clip["emocion"]) == r)
    puntos /= len(raices) ** .5
    if puntos and clip.get("variante", "base") == "base":
        puntos += .25
    return puntos


def buscar(consulta, indice=None, n=5, categoria=None):
    indice = indice or cargar_indice()
    puntuados = [(puntuar(c, consulta), c) for c in indice["clips"] if not categoria or c["categoria"] == categoria]
    puntuados = [x for x in puntuados if x[0] > 0]
    puntuados.sort(key=lambda x: (-x[0], x[1]["nombre"]))
    return [dict(c, puntos=round(p, 2)) for p, c in puntuados[:n]]


# ------------------------------------------------------------------ horneado
def _mezcla(a, b, t):
    return tuple(x + (y - x) * t for x, y in zip(a, b))


def _suave(u):
    u = max(0.0, min(1.0, u))
    return u * u * (3 - 2 * u)


def curva_gesto(f, f0, f1):
    """Progreso 0..1.1 del cambio de pose: anticipación, gesto con sobrepaso al 110 % y asentado.
    f0 = cuadro donde arranca la anticipación; f1 = cuadro de la clave (pico del gesto)."""
    gesto = f1 - f0
    if gesto <= 1:
        return 1.0 if f >= f1 else 0.0
    ant = min(ANTICIPACION, gesto * .25)
    if f <= f0:
        return 0.0
    if f < f0 + ant:
        return RETROCESO * _suave((f - f0) / ant)
    if f < f1:
        u = (f - f0 - ant) / max(f1 - f0 - ant, 1e-6)
        return RETROCESO + (SOBREPASO - RETROCESO) * _suave(u)
    asentar = ASENTADO
    if f < f1 + asentar:
        return SOBREPASO + (1.0 - SOBREPASO) * _suave((f - f1) / asentar)
    return 1.0


def _ver_pose(nombre, mirror, amplitud):
    p = POSES[nombre]
    if mirror:
        p = espejo_pose(p)
    return {j: tuple(v * amplitud for v in p.get(j, Z0)) for j in JOINTS}


def hornear(clip, semilla=0, fps=FPS):
    """Clip -> rotaciones por cuadro para las 17 articulaciones y desplazamiento de cadera.
    La semilla cambia tiempos (±8 %), amplitud (±12 %) y el temblor de respiración, así que cada toma difiere."""
    rng = random.Random(f"{clip['nombre']}:{semilla}")
    seg = clip["segundos"] * (1 + (rng.uniform(-.06, .06) if semilla else 0))
    n = max(2, int(round(seg * fps)))
    amp = clip.get("amplitud", 1.0) * (1 + (rng.uniform(-.12, .12) if semilla else 0))
    claves = []
    for i, (t, pose, dx, dy, dz) in enumerate(clip["claves"]):
        jit = rng.uniform(-.04, .04) if (semilla and 0 < i < len(clip["claves"]) - 1) else 0
        claves.append((max(0.0, min(1.0, t + jit)) * (n - 1), pose, (dx, dy, dz)))
    claves.sort(key=lambda k: k[0])
    mir = clip.get("espejo", False)
    destinos = [(_ver_pose(p, mir, amp), r) for _, p, r in claves]
    frames = {j: [] for j in JOINTS}
    root = []
    fases = [(rng.uniform(0, 6.28), rng.uniform(.8, 1.6)) for _ in JOINTS]
    for f in range(n):
        # clave de partida y clave de llegada
        i = 0
        while i + 1 < len(claves) and claves[i + 1][0] <= f:
            i += 1
        a_pose, a_root = destinos[i]
        if i + 1 < len(claves):
            b_pose, b_root = destinos[i + 1]
            k0, k1 = claves[i][0], claves[i + 1][0]
            hueco = k1 - k0
            ventana = min(VENTANA - ASENTADO, hueco)           # cuadros de cambio antes de la clave
            f0 = max(k0, k1 - ventana)
            s = curva_gesto(f, f0, k1) if f < k1 else 1.0
            if i + 1 == len(claves) - 1 and clip.get("bucle"):
                s = min(s, 1.0)
        else:
            b_pose, b_root, s = a_pose, a_root, 0.0
        for j, joint in enumerate(JOINTS):
            va, vb = a_pose[joint], b_pose[joint]
            v = tuple(x + (y - x) * s for x, y in zip(va, vb))
            ph, fr = fases[j]
            resp = 1.1 * math.sin(ph + f / fps * fr * 2) if joint in ("spine", "chest", "head", "neck") else .0
            frames[joint].append(tuple(round(c, 3) for c in (v[0] + resp * (1 if semilla else .6), v[1], v[2])))
        root.append(tuple(round(x + (y - x) * min(s, 1.0), 4) for x, y in zip(a_root, b_root)))
    # tras la última clave se mantiene la última pose (spec: si el clip se acaba, última pose)
    return {"nombre": clip["nombre"], "semilla": semilla, "fps": fps, "cuadros": n, "joints": frames, "root": root,
            "aire": clip.get("aire", False), "suelo": clip.get("suelo", False), "cara": clip.get("cara", "neutra"),
            "bucle": clip.get("bucle", False)}


# ------------------------------------------------------------------ rigs y retarget
RIGS = {
    "humano_lowpoly": {"modo": "local", "cadera": .92, "muslo": .41, "pierna": .41, "tobillo": .10, "mapa": {j: [(j, 1.0)] for j in JOINTS}},
    "maniqui": {"modo": "local", "cadera": .92, "muslo": .41, "pierna": .41, "tobillo": .10,
                "mapa": {j: [(j, 1.0)] for j in JOINTS if not j.startswith("hand.")}},
    "r6": {"modo": "mundo", "cadera": .60, "muslo": .60, "pierna": 0.0, "tobillo": 0.0, "rigido": .35,
           "mapa": {"hips": [("Torso", 1.0)], "spine": [("Torso", .55)], "chest": [("Torso", .45)], "neck": [("Head", .3)],
                    "head": [("Head", .8)],
                    "upper_arm.L": [("Left Arm", 1.0)], "forearm.L": [("Left Arm", .4)],
                    "upper_arm.R": [("Right Arm", 1.0)], "forearm.R": [("Right Arm", .4)],
                    "thigh.L": [("Left Leg", 1.0)], "shin.L": [("Left Leg", .35)],
                    "thigh.R": [("Right Leg", 1.0)], "shin.R": [("Right Leg", .35)]}},
    "palitos": {"modo": "local", "cadera": .55, "muslo": .27, "pierna": .27, "tobillo": 0.01,
                "mapa": {"hips": [("pelvis", 1.0)], "spine": [("torso", .6)], "chest": [("torso", .4)], "neck": [("cabeza", .3)],
                           "head": [("cabeza", .7)], "upper_arm.L": [("brazo.L", 1.0)], "forearm.L": [("antebrazo.L", 1.0)],
                           "upper_arm.R": [("brazo.R", 1.0)], "forearm.R": [("antebrazo.R", 1.0)],
                           "thigh.L": [("muslo.L", 1.0)], "shin.L": [("pierna.L", 1.0)],
                           "thigh.R": [("muslo.R", 1.0)], "shin.R": [("pierna.R", 1.0)]}},
    "humano_realista": {"modo": "mundo", "cadera": .98, "muslo": .44, "pierna": .44, "tobillo": .09,
                        "mapa": {j: [(m, 1.0)] for j, m in {
                            "hips": "mixamorig:Hips", "spine": "mixamorig:Spine", "chest": "mixamorig:Spine2",
                            "neck": "mixamorig:Neck", "head": "mixamorig:Head",
                            "upper_arm.L": "mixamorig:LeftArm", "forearm.L": "mixamorig:LeftForeArm", "hand.L": "mixamorig:LeftHand",
                            "upper_arm.R": "mixamorig:RightArm", "forearm.R": "mixamorig:RightForeArm", "hand.R": "mixamorig:RightHand",
                            "thigh.L": "mixamorig:LeftUpLeg", "shin.L": "mixamorig:LeftLeg", "foot.L": "mixamorig:LeftFoot",
                            "thigh.R": "mixamorig:RightUpLeg", "shin.R": "mixamorig:RightLeg", "foot.R": "mixamorig:RightFoot"}.items()}},
}


def retarget_clip(baked, rig):
    """Rotaciones canónicas -> {hueso del rig: [(rx, ry, rz) por cuadro]} sumando las articulaciones que comparten hueso."""
    if rig not in RIGS:
        raise ValueError(f"Rig desconocido: {rig}. Rigs: {', '.join(RIGS)}")
    salida = {}
    for joint, destinos in RIGS[rig]["mapa"].items():
        for hueso, peso in destinos:
            if not peso:
                continue
            serie = baked["joints"][joint]
            if hueso not in salida:
                salida[hueso] = [(0.0, 0.0, 0.0)] * len(serie)
            salida[hueso] = [tuple(a + b * peso for a, b in zip(acc, v)) for acc, v in zip(salida[hueso], serie)]
    return salida


def _altura_tobillo(rig, cadera_z, joints, i, lado):
    r = RIGS[rig]
    rot_h = joints["hips"][i][0]
    # inclinar la pelvis hacia delante (+) echa los muslos hacia atrás: el ángulo de la pierna es muslo menos cadera
    muslo = joints["thigh." + lado][i][0] - rot_h
    if r.get("rigido"):                      # pierna de una pieza (R6): el hueso del muslo absorbe parte de la rodilla
        t = s = math.radians(muslo + r["rigido"] * joints["shin." + lado][i][0])
    else:
        t, s = math.radians(muslo), math.radians(muslo + joints["shin." + lado][i][0])
    # la pierna cuelga: la flexión hacia delante acorta su altura con el coseno del ángulo acumulado
    return cadera_z - r["muslo"] * math.cos(t) - r["pierna"] * math.cos(s)


def altura_pies(baked, rig="humano_lowpoly"):
    """Altura de la parte baja del pie en cada cuadro (m), con la cadera colocada por el clip."""
    r = RIGS[rig]
    out = []
    for i in range(baked["cuadros"]):
        z = r["cadera"] + baked["root"][i][2]
        out.append(min(_altura_tobillo(rig, z, baked["joints"], i, "L"),
                       _altura_tobillo(rig, z, baked["joints"], i, "R")) - r["tobillo"])
    return out


def anclar_al_suelo(baked, rig="humano_lowpoly"):
    """Ajusta la cadera para que los pies pisen z = 0. En el aire solo se sube si se hunde; tumbado no se toca."""
    if baked.get("suelo"):
        return baked
    alturas = altura_pies(baked, rig)
    root = []
    for (x, y, z), h in zip(baked["root"], alturas):
        dz = -h if not baked.get("aire") else max(0.0, -h)
        root.append((x, y, round(z + dz, 4)))
    return dict(baked, root=root)


# ------------------------------------------------------------------ caras y parpadeo
def parpadeos(cuadros, estilo="caricatura", semilla=0, fps=FPS):
    """Cuadros donde la cara está en parpadeo. caricatura: cada 2-3 s, 4 cuadros; roblox: 3 cuadros a los 8-22 y luego cada 40-70."""
    rng = random.Random(semilla)
    marcas = []
    if estilo == "roblox":
        f, dur = rng.randint(8, 22), 3
        while f < cuadros:
            marcas += list(range(f, min(f + dur, cuadros)))
            f += dur + rng.randint(40, 70)
    else:
        f, dur = int(rng.uniform(2, 3) * fps), 4
        while f < cuadros:
            marcas += list(range(f, min(f + dur, cuadros)))
            f += dur + int(rng.uniform(2, 3) * fps)
    return marcas


def cambios_de_cara(cuadros, caras, estilo="caricatura", semilla=0, fps=FPS):
    """Lista [(cuadro, cara)] sin más de un cambio cada ~2 s en caricatura; en roblox, mínimo 9-14 cuadros entre parejas."""
    rng = random.Random(semilla)
    sep = int(2 * fps) if estilo != "roblox" else rng.randint(9, 14)
    out, f, i = [], 0, 0
    while f < cuadros and i < len(caras):
        out.append((f, caras[i]))
        f += max(sep, int(rng.uniform(sep, sep * 1.6)))
        i += 1
    return out


# ------------------------------------------------------------------ modelo generativo local (opcional)
def generador_local(descripcion, segundos=3, tomas=3):
    """Gancho para un generador de texto a movimiento local (necesita GPU NVIDIA y ~16 GB de memoria)."""
    import importlib.util
    ruta = Path.home() / ".fabrica/modelos/texto-a-movimiento"
    if not ruta.exists() or importlib.util.find_spec("torch") is None:
        raise RuntimeError(
            "Sin GPU local de movimiento: no hay un modelo generativo instalado (necesita una GPU NVIDIA con CUDA y ~16 GB). "
            "Se usa la biblioteca de clips; para generar movimiento nuevo alquila una GPU en la nube o instala el modelo "
            f"en {ruta}.")
    raise NotImplementedError("Modelo detectado, pero el puente de generación aún no está conectado.")


def seleccionar(consulta, tomas=3, indice=None, rig="humano_lowpoly", semilla_base=1):
    """Mejor clip para la frase y `tomas` versiones horneadas por semilla, ya ancladas al suelo."""
    candidatos = buscar(consulta, indice=indice, n=3)
    if not candidatos:
        return None
    clip = candidatos[0]
    resultado = []
    for i in range(tomas):
        baked = anclar_al_suelo(hornear(clip, semilla=semilla_base + i), rig)
        resultado.append(baked)
    return {"clip": clip, "tomas": resultado, "alternativas": [c["nombre"] for c in candidatos[1:]], "rig": rig}


def guardar_tomas(carpeta, consulta, seleccion):
    carpeta = Path(carpeta)
    carpeta.mkdir(parents=True, exist_ok=True)
    nombre = re.sub(r"[^a-z0-9]+", "_", _norm(consulta)).strip("_")[:40] or "motion"
    archivos = []
    for i, toma in enumerate(seleccion["tomas"], 1):
        p = carpeta / f"{nombre}_toma{i}.json"
        p.write_text(json.dumps(dict(toma, rig=seleccion["rig"], retarget=retarget_clip(toma, seleccion["rig"]),
                                     consulta=consulta, clip=seleccion["clip"]["nombre"]), ensure_ascii=False), encoding="utf-8")
        archivos.append(p)
    return archivos
