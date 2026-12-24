"""Ocho planos originales de prueba (12 s): la historia «Fue un oso» en corto.

No requiere assets ni servicios. El kit se elige con --format cartoon. Añade
funciones o entradas a PLANOS para una historia completa de 35–70 planos.
Todos los movimientos usan tiempo local.
"""
import math

DE_LADO = math.pi/2   # el coche mira hacia -Y; con este giro enseña el costado


def exterior(k, noche=False):
    k.iluminar(noche)
    k.carretera(largo=90, mojada=noche)
    k.hierba((4.8, 0, 0), (3, 28), 7000)
    k.hierba((-4.8, 0, 0), (3, 28), 7000, semilla=18)
    k.hierba((10, 4, 0), (7, 35), 3500, trigo=True)
    k.arbol((4, 2, 0))


def patrulla(k, loc, rayada=True, numeros=False):
    """Coche de policía de costado; las cuatro rayas miran a la cámara."""
    x, y, _ = loc
    k.coche(loc, "policia").rotation_euler.z = DE_LADO
    if rayada:
        for i in range(4):
            a = x-.62+i*.27
            k.tubo("Raya", [(a, y-.93, 1.30), (a+.1, y-1.0, .95), (a+.2, y-1.0, .62)], .022, "#1E2125")
            if numeros:
                k.texto(str(i+1), (a, y-1.05, 1.5), tam=.3, color="#D3222E")


def rastrillo(k, loc):
    x, y, z = loc
    k.barra("Mango", (x, y, z), (x, y, z+1.75), .035, "#9A6B3C", lados=16)
    k.barra("Travesaño", (x-.27, y, z+1.75), (x+.27, y, z+1.75), .035, "#50565C", lados=16)
    for i in range(4):
        k.barra("Púa", (x-.24+i*.16, y, z+1.75), (x-.24+i*.16, y-.05, z+2.05), .025, "#50565C", lados=12)


def trampa(k, loc, radio=1.15):
    """Cepo gigante visto desde arriba: dos mandíbulas con dientes y el plato en el centro."""
    x, y, z = loc
    vuelta = [i*math.tau/32 for i in range(33)]
    k.tubo("Aro", [(x+radio*math.cos(a), y+radio*math.sin(a), z) for a in vuelta], .09, "#50565C", lados=12)
    k.tubo("Dientes", [(x+radio*(.62 if i % 2 else .95)*math.cos(a), y+radio*(.62 if i % 2 else .95)*math.sin(a), z+.08)
                       for i, a in enumerate(vuelta)], .055, "#D7DCE0", lados=8)
    k.barra("Eje", (x-radio*1.35, y, z), (x+radio*1.35, y, z), .08, "#50565C", lados=16)
    k.barra("Plato", (x, y, z), (x, y, z+.14), .3, "#8E979E", lados=32)


def plano_1(k, shot):
    exterior(k)
    patrulla(k, (-.35, 1.2, 0))
    k.personaje("Nico", (1.0, -.9, 0), "sorpresa")
    rastrillo(k, (.12, -1.2, .1))
    k.camara("dolly", (0, 0, 1.35), distancia=9)


def plano_2(k, shot):
    exterior(k)
    nico = k.personaje("Nico", expresion="neutral")
    nico.expresion("neutral", 0).expresion("dientes", .55)
    k.camara("cara", (0, 0, 1.77))


def plano_3(k, shot):
    exterior(k)
    k.pueblo()
    coche = k.coche((1.5, 3, 0))
    conductora = k.personaje("Lola", (0, .1, .70), "sorpresa", escala=.6)
    conductora.raiz.parent = coche
    k.clave(coche, "location", (1.5, 3, 0), 0)
    k.clave(coche, "location", (1.5, -1, 0), .6)     # frena: el último tercio va parada
    k.flecha_bombillas((-.9, 5, 4.2), "OJO\nAL OSO")
    k.camara("seguimiento", (-.8, 0, 1.5), distancia=6, lente=28, sujeto=coche)   # abierta, para que se vea el pueblo


def plano_4(k, shot):
    exterior(k)
    patrulla(k, (0, 2.6, 0))
    k.cartel("CARRETERA\nCERRADA", (0, .6, 3.55), "#B3262E", .27)
    k.personaje("Bruno", (0, -1, 0), "enfado")
    k.camara("orbita", (0, -1, 1.7), distancia=7)


def plano_5(k, shot):
    exterior(k)
    k.coche((1.7, -3.2, 0), "remolque", color="#BD3037")
    trampa(k, (-1.2, -3.9, .12))
    trampa(k, (1.2, -7.2, .12))
    k.personaje("Teo", (-1.1, -6.9, 0), "abierta", accesorio="gorra")   # desde arriba, sin gorra solo se ve un óvalo blanco
    k.efecto("billetes", (-1.1, -6.9, 1.4), 14)
    k.texto("TRAMPAS", (-1.25, -2.2, .05), tam=.6, color="#FFFFFF", rot=(0, 0, 0))
    k.camara("cenital", (0, -6.1, 0), distancia=12, lente=40)   # el subtítulo cae por debajo de Teo, sobre asfalto vacío


def plano_6(k, shot):
    k.iluminar()
    k.taller()
    k.cartel("CLIENTES HOY\n0", (0, 3.5, 3.5), "#393D3E", .3)
    k.personaje("Nico", (.2, -1, 0), "triste")
    k.camara("dolly", (0, 0, 1.9), distancia=10)


def plano_7(k, shot):
    exterior(k)
    patrulla(k, (.78, 1.2, 0), numeros=True)
    k.personaje("Vera", (-.56, -.4, 0), "sorpresa", accesorio=None)
    k.camara("dolly", (0, 0, 1.4), distancia=6)


def plano_8(k, shot):
    exterior(k, noche=True)
    coche = k.coche((1.5, 2, 0), "policia")
    k.clave(coche, "location", (1.5, 2, 0), 0, "LINEAR")
    k.clave(coche, "location", (1.5, -1, 0), 1, "LINEAR")
    k.efecto("lluvia", (0, -2, 0), 220)
    k.cartel("¿HAS VISTO\nAL OSO?", (1.25, -8.5, 2.5), "#B3262E", .3).rotation_euler.z = math.pi
    k.camara("pov", sujeto=coche)


PLANOS = {1: plano_1, 2: plano_2, 3: plano_3, 4: plano_4,
          5: plano_5, 6: plano_6, 7: plano_7, 8: plano_8}
