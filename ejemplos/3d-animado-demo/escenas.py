"""Ocho planos técnicos de 2,5 s. No es un guion listo para publicar.

Recibe kit_3danim desde build_shots; no importa ni modifica el kit low-poly.
Extiende PLANOS cuando escribas tu short de 30-60 s.
"""
from pathlib import Path


def plano_1(kit, shot):
    kit.estudio(escala=.07)
    kit.piel_macro()
    kit.sutura()
    kit.gota()
    cam = kit.camara((.055, -.08, .10), mira=(0, 0, .002), lente=65, fstop=8)
    kit.zoom_continuo(cam, [(0, .14), (1, .11)], mira=(0, 0, .002))


def plano_2(kit, shot):
    kit.estudio(escala=.04)
    kit.piel_macro()
    kit.sutura(n=3)
    kit.camara((.03, -.025, .065), mira=(0, 0, .002), lente=75, fstop=8)


def plano_3(kit, shot):
    kit.estudio(centro=(0, 0, .4))
    kit.miembro("pierna")
    kit.camara((.35, -1.8, .5), mira=(0, 0, .4), lente=58)


def plano_4(kit, shot):
    kit.estudio(centro=(0, 0, .3))
    kit.miembro("brazo", seed=49)
    kit.camara((.15, -1.3, .4), mira=(0, 0, .3), lente=60)


def plano_5(kit, shot):
    kit.estudio(centro=(0, 0, 1.6))
    person = kit.humano()
    kit.sincronizar(person, Path(__file__).with_name("words.json"))
    key = person.data.shape_keys.key_blocks["sorpresa"]
    kit.clave(key, "value", 0, 0)
    kit.clave(key, "value", .55, .5)
    kit.clave(key, "value", 0, 1)
    kit.camara((0, -.95, 1.62), mira=(0, -.03, 1.60), lente=75)


def plano_6(kit, shot):
    kit.tierra()
    cam = kit.camara((0, -5, 1.2), lente=50, fstop=11)
    kit.zoom_continuo(cam, [(0, 5.2), (1, 4.5)])


def plano_7(kit, shot):
    kit.estudio(escala=80, fondo=False)
    kit.estadio()
    kit.camara((100, -140, 170), lente=38, fstop=11)


def plano_8(kit, shot):
    kit.zoom_escalas()


PLANOS = {1: plano_1, 2: plano_2, 3: plano_3, 4: plano_4,
          5: plano_5, 6: plano_6, 7: plano_7, 8: plano_8}
