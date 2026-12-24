"""Seis planos de comprobación de miniaturas (3 s cada uno).

Cada callback devuelve un thumb_plan. render_demo.py los envía al kit de Blender
y añade sus etiquetas con Pillow. La miniatura final sigue siendo una imagen.
"""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from pipeline.thumb_plan import default_plan


def plano_1(kit=None, shot=None):
    return default_plan()


def plano_2(kit=None, shot=None):
    plan = default_plan()
    plan["figures"][0].update(color="#176BDF", pose="senalando", rotation=95)
    plan["labels"][0].update(text="MIRA", background="#1557D0", bbox=[.12, .11, .21, .15])
    return plan


def plano_3(kit=None, shot=None):
    plan = default_plan()
    plan["figures"][0].update(color="#B8BEC8", pose="cruzados", rotation=-15)
    plan["props"] = [{"id": "paquete", "kind": "paquete", "rotation": 5, "bbox": [.56, .47, .32, .42]}]
    plan["labels"][0].update(text="VECINO", bbox=[.05, .13, .27, .14])
    plan["labels"][1].update(text="PAQUETE", bbox=[.62, .20, .30, .13], target=[.73, .52])
    return plan


def plano_4(kit=None, shot=None):
    plan = plano_3()
    plan["figures"] = [
        {"id": "azul_1", "model": "lowpoly", "color": "#176BDF", "pose": "mirando", "rotation": 0,
         "bbox": [.18, .31, .19, .50]},
        {"id": "azul_2", "model": "lowpoly", "color": "#176BDF", "pose": "senalando", "rotation": 95,
         "bbox": [.36, .22, .19, .46]},
        {"id": "rojo", "model": "lowpoly", "color": "#E82A35", "pose": "cruzados", "rotation": -15,
         "bbox": [.71, .34, .19, .59]},
    ]
    plan["props"][0]["bbox"] = [.34, .60, .33, .31]
    plan["labels"] = [
        {"text": "FAMILIA", "bbox": [.10, .08, .29, .13], "background": "#1557D0", "color": "#FFFFFF", "target": [.28, .38]},
        {"text": "VECINO", "bbox": [.65, .12, .29, .13], "background": "#DF101A", "color": "#FFFFFF", "target": [.81, .43]},
    ]
    return plan


def plano_5(kit=None, shot=None):
    return default_plan(2)


def plano_6(kit=None, shot=None):
    return default_plan(3)


PLANOS = {1: plano_1, 2: plano_2, 3: plano_3, 4: plano_4, 5: plano_5, 6: plano_6}
