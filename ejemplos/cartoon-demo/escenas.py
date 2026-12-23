"""Ocho planos originales de prueba (12 s); no requiere assets ni servicios.

El kit se elige con --format cartoon. Añade funciones o entradas a PLANOS para
una historia completa de 35–70 planos. Todos los movimientos usan tiempo local.
"""


def exterior(k, noche=False):
    k.iluminar(noche)
    k.carretera(largo=90, mojada=noche)
    k.hierba((4.8, 0, 0), (3, 28), 7000)
    k.hierba((-4.8, 0, 0), (3, 28), 7000, semilla=18)
    k.hierba((10, 4, 0), (7, 35), 3500, trigo=True)
    k.arbol((4, 2, 0))


def plano_1(k, shot):
    exterior(k)
    k.personaje("Nico", (3, -1, 0), "sonrisa")
    k.contador(7, (4.9, 1, 2))
    k.velocidad(25, (-3.5, 3, 2.5))
    k.camara("dolly", (2.8, 0, 1.7), distancia=8)


def plano_2(k, shot):
    exterior(k)
    nico = k.personaje("Nico", expresion="neutral")
    nico.expresion("neutral", 0).expresion("dientes", .55)
    k.camara("cara", (0, 0, 1.85))


def plano_3(k, shot):
    exterior(k)
    k.pueblo()
    coche = k.coche((1.5, 3, 0))
    conductor = k.personaje("Lola", (0, .1, .70), "sorpresa", escala=.6)
    conductor.raiz.parent = coche
    k.clave(coche, "location", (1.5, 3, 0), 0, "LINEAR")
    k.clave(coche, "location", (1.5, -1, 0), 1, "LINEAR")
    k.camara("seguimiento", (0, 0, 1.2), distancia=7, sujeto=coche)


def plano_4(k, shot):
    exterior(k)
    k.coche((1.5, 2, 0), "policia")
    k.personaje("Bruno", (0, -1, 0), "enfado")
    k.flecha_bombillas((4, 0, 2.2))
    k.camara("orbita", (0, -1, 1.5), distancia=5.5)


def plano_5(k, shot):
    exterior(k)
    k.coche((1.6, 0, 0), "remolque", color="#BD3037")
    k.personaje("Teo", (3, -1, 0), "abierta")
    k.grietas((2, -1, .04))
    k.efecto("impacto", (2, -1, 1))
    k.efecto("humo", (1, 0, 1), 12)
    k.camara("cenital", (2, 0, 0), distancia=12, lente=35)


def plano_6(k, shot):
    k.iluminar()
    k.taller()
    k.coche((0, 1, 0), "policia")
    k.personaje("Inés", (-1.7, -1, 0), "bigote")
    k.personaje("Nico", (1.6, -1, 0), "gafas", accesorio="sol")
    k.camara("dolly", (0, 0, 1.5), distancia=8)


def plano_7(k, shot):
    exterior(k)
    k.personaje("Vera", expresion="furia", accesorio=None)
    k.efecto("radial", (0, .6, 1.8), 48)
    k.efecto("billetes", (0, -.3, .5), 12)
    k.contador(0, (3.8, 1, 2.2))
    k.camara("dolly", (0, 0, 1.6), distancia=5)


def plano_8(k, shot):
    exterior(k, noche=True)
    coche = k.coche((1.5, 2, 0), "policia")
    k.clave(coche, "location", (1.5, 2, 0), 0, "LINEAR")
    k.clave(coche, "location", (1.5, -1, 0), 1, "LINEAR")
    k.efecto("lluvia", (0, -2, 0), 220)
    cartel = k.cartel("MIRA LA CARRETERA", (1.5, -10, 3))
    cartel.rotation_euler.z = 3.141592653589793
    k.camara("pov", sujeto=coche)


PLANOS = {1: plano_1, 2: plano_2, 3: plano_3, 4: plano_4,
          5: plano_5, 6: plano_6, 7: plano_7, 8: plano_8}
