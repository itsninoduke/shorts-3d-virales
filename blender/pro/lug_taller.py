"""`lug_taller`: taller mecánico de 9 x 8 x 4,6 m. Coche en (0, 0) con el morro a -Y; cámara en -Y.

Luces por separado (animables): `luz_lampara_0..2`, `luz_porton`, `luz_relleno`; focos `taller_foco_0..2`.
Partes: `lampara_0..2` (origen en el techo, para balancear), `reloj_aguja_h`, `reloj_aguja_m` (rotation_euler.y),
`porton` (cortina enrollable: location.z), `carro`, `gato`, `elevador_brazos` (location.z), `coche` (vacío).
"""
import math
import random

from mathutils import Vector

import materiales as mat
from lug_formas import Obra, mirar, redondeado

PI = math.pi
NOMBRE = "lug_taller"
FONDO = 4.0
LADO = 4.5
ALTO = 4.6
FRENTE = -7.6
PORTON = (-2.25, 1.05, 3.35)  # x0, x1, alto

CAMARAS = {
    "camara_0": ((.0, -6.7, 1.75), (0, .5, 1.55), 30),
    "camara_1": ((-2.9, -5.2, 2.2), (.1, 1.4, 1.35), 30),
    "camara_2": ((2.5, -4.0, 1.05), (-.7, 1.6, 1.65), 26),
}


def _hormigon():
    """Hormigón pulido: nubes suaves, brillo desigual y manchas de aceite."""
    m, n, l = mat.nuevo("taller_hormigon")
    if n is None:
        return m
    b = n["Principled BSDF"]
    tc = n.new("ShaderNodeTexCoord")

    def ruido(escala, detalle=6):
        r = n.new("ShaderNodeTexNoise")
        r.inputs["Scale"].default_value = escala
        r.inputs["Detail"].default_value = detalle
        l.new(tc.outputs["Object"], r.inputs["Vector"])
        return r.outputs["Fac"]

    def rampa(origen, paradas):
        r = n.new("ShaderNodeValToRGB")
        e = r.color_ramp.elements
        while len(e) < len(paradas):
            e.new(.5)
        for el, (pos, color) in zip(e, paradas):
            el.position, el.color = pos, mat._color(color)
        l.new(origen, r.inputs["Fac"])
        return r.outputs["Color"]

    base = rampa(ruido(.9, 9), [(.32, "#6E6B66"), (.68, "#A19C93")])
    mezcla = n.new("ShaderNodeMix")
    mezcla.data_type = "RGBA"
    aceite = rampa(ruido(.62, 3), [(.71, "#000000"), (.77, "#FFFFFF")])
    l.new(aceite, mezcla.inputs["Factor"])
    l.new(base, mezcla.inputs["A"])
    mezcla.inputs["B"].default_value = mat._color("#2F2A24")
    l.new(mezcla.outputs["Result"], b.inputs["Base Color"])
    mr = n.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value, mr.inputs["From Max"].default_value = .35, .65
    mr.inputs["To Min"].default_value, mr.inputs["To Max"].default_value = .12, .42
    l.new(ruido(1.7), mr.inputs["Value"])
    l.new(mr.outputs["Result"], b.inputs["Roughness"])
    bu = n.new("ShaderNodeBump")
    bu.inputs["Strength"].default_value = .15
    bu.inputs["Distance"].default_value = .01
    l.new(ruido(40), bu.inputs["Height"])
    l.new(bu.outputs["Normal"], b.inputs["Normal"])
    return m


def _materiales():
    return dict(
        suelo=_hormigon(),
        bloque_a=mat.pbr("taller_bloque_verde", "#3E7A74", .75, relieve=.6, escala_relieve=35, mancha=.16),
        bloque_b=mat.pbr("taller_bloque_verde2", "#478580", .75, relieve=.6, escala_relieve=35, mancha=.16),
        bloque_c=mat.pbr("taller_bloque_crema", "#DCCDA8", .8, relieve=.6, escala_relieve=35, mancha=.14),
        bloque_d=mat.pbr("taller_bloque_crema2", "#D2C19A", .8, relieve=.6, escala_relieve=35, mancha=.14),
        junta=mat.pbr("taller_junta", "#8E836C", .95),
        naranja=mat.pbr("taller_naranja", "#E0702A", .4, barniz=.4, mancha=.1),
        acero=mat.pbr("taller_acero", "#8D939B", .32, metal=1, mancha=.2),
        acero_o=mat.pbr("taller_acero_oscuro", "#3C4046", .42, metal=.85, mancha=.2),
        cromo=mat.pbr("taller_cromo", "#D6D8DB", .14, metal=1),
        chapa=mat.pbr("taller_porton", "#B9BFC2", .38, metal=.75, mancha=.14),
        amarillo=mat.pbr("taller_amarillo", "#F2B705", .36, barniz=.6, mancha=.14),
        rojo=mat.pbr("taller_rojo", "#C22A20", .3, barniz=.8, mancha=.1),
        azul=mat.pbr("taller_azul", "#1F5C9E", .35, barniz=.6, mancha=.14),
        verde=mat.pbr("taller_verde", "#1E6A45", .3, barniz=.7),
        blanco=mat.pbr("taller_blanco", "#EDE8DA", .45, mancha=.1),
        negro=mat.pbr("taller_negro", "#151517", .5, mancha=.1),
        goma=mat.pbr("taller_goma", "#141416", .82, relieve=.3, escala_relieve=80, mancha=.2),
        madera=mat.pbr("taller_madera", "#B07B45", .55, relieve=.3, escala_relieve=45, mancha=.35),
        madera_o=mat.pbr("taller_madera_oscura", "#6B4426", .5, mancha=.3),
        tablero=mat.pbr("taller_tablero", "#C9A06C", .8, relieve=.3, escala_relieve=90, mancha=.14),
        carton=mat.pbr("taller_carton", "#A77F52", .9, mancha=.2),
        trapo=mat.pbr("taller_trapo", "#B3372D", .95, relieve=1, escala_relieve=60),
        pantalla_int=mat.pbr("taller_pantalla_dentro", "#F4E8C8", .5),
        cielo=mat.luz("taller_cielo", "#9CC8F2", 1.5),
        campo=mat.pbr("taller_fuera_hierba", "#8CA848", .9, relieve=1, escala_relieve=6, mancha=.3,
                      emision="#8CA848", fuerza=.45),
        via=mat.pbr("taller_fuera_via", "#77757A", .9, emision="#77757A", fuerza=.3),
        copa=mat.pbr("taller_fuera_copa", "#4F822C", .9, relieve=1, escala_relieve=5, mancha=.3,
                     emision="#4F822C", fuerza=.25),
    )


# -- obra ------------------------------------------------------------------------
def _bloques(o, m, parte, ancho, mapa, hueco=None):
    """Muro de bloques de 40 x 20 cm. `mapa(u, z, fondo)` da la posición; u recorre `ancho`."""
    azar = random.Random(len(parte) + int(ancho * 10))
    filas = int(ALTO / .2 + .5)
    for f in range(filas):
        z0, z1 = f * .2, (f + 1) * .2
        u = -(f % 2) * .2
        material = ("bloque_a", "bloque_b") if f < 7 else ("bloque_c", "bloque_d")
        while u < ancho - .01:
            a, b = max(u, 0), min(u + .4, ancho)
            u += .4
            tramos = [(a, b)]
            if hueco and z0 < hueco[2] - .01:
                tramos = [(x, y) for x, y in ((a, min(b, hueco[0])), (max(a, hueco[1]), b)) if y - x > .02]
            for x, y in tramos:
                o.entre(parte, mapa(x + .006, z0 + .006, 0), mapa(y - .006, z1 - .006, -.06),
                        m[azar.choice(material)], .008, 1)


def _obra(o, m):
    o.entre("suelo", (-LADO - .3, FRENTE, -.2), (LADO + .3, FONDO + .2, 0), m["suelo"], 0)
    hueco = (PORTON[0] + LADO, PORTON[1] + LADO, PORTON[2])
    _bloques(o, m, "muro_fondo", 2 * LADO, lambda u, z, d: (-LADO + u, FONDO - d, z), hueco)
    _bloques(o, m, "muro_i", FONDO - FRENTE, lambda u, z, d: (-LADO + d, FRENTE + u, z))
    _bloques(o, m, "muro_d", FONDO - FRENTE, lambda u, z, d: (LADO - d, FRENTE + u, z))
    x0, x1, h = PORTON
    for a, b in ((-LADO, x0), (x1, LADO)):
        o.entre("junta_fondo", (a, FONDO + .045, 0), (b, FONDO + .1, ALTO), m["junta"], 0)
    o.entre("junta_fondo", (x0, FONDO + .045, h), (x1, FONDO + .1, ALTO), m["junta"], 0)
    for s in (-1, 1):
        o.entre("junta_lado", (s * (LADO + .045), FRENTE, 0), (s * (LADO + .1), FONDO, ALTO), m["junta"], 0)
        o.entre("franja", (s * (LADO - .012), FRENTE, 1.40), (s * LADO, FONDO, 1.48), m["naranja"], 0)
    for a, b in ((-LADO, x0 - .1), (x1 + .1, LADO)):
        o.entre("franja", (a, FONDO - .012, 1.40), (b, FONDO, 1.48), m["naranja"], 0)
    o.entre("techo", (-LADO - .3, FRENTE, ALTO), (LADO + .3, FONDO + .2, ALTO + .15), m["negro"], 0)
    for y in (-4.4, -1.6, 1.2, 3.4):
        o.entre("viga", (-LADO, y - .06, ALTO - .22), (LADO, y + .06, ALTO), m["acero_o"], .012)
        o.entre("viga_ala", (-LADO, y - .10, ALTO - .24), (LADO, y + .10, ALTO - .21), m["acero_o"], .006)
    # líneas pintadas del puesto de trabajo
    for x in (-2.05, 2.05):
        o.entre("linea", (x - .05, -3.2, 0), (x + .05, 2.6, .003), m["amarillo"], 0)
    for i in range(16):
        x = -2.05 + i * .262
        o.caja("cebra", (.11, .30, .003), (x + .06, -3.35, .002), m["amarillo" if i % 2 else "negro"], 0,
               rot=(0, 0, -.6))


def _porton(o, m):
    x0, x1, h = PORTON
    y = FONDO
    for x in (x0, x1):
        o.entre("porton_guia", (x - .09, y - .10, 0), (x + .09, y + .06, h + .1), m["acero_o"], .012)
        for i in range(8):
            o.entre("porton_aviso", (x - .092, y - .112, .08 + i * .22), (x + .092, y - .098, .19 + i * .22),
                    m["amarillo"], .002)
    o.cilindro("porton_rollo", .19, x1 - x0 + .1, ((x0 + x1) / 2, y - .06, h + .14), m["chapa"],
               rot=(0, PI / 2, 0))
    o.entre("porton_cajon", (x0 - .12, y - .28, h + .26), (x1 + .12, y + .05, h + .42), m["acero_o"], .02)
    cortina = o.vacio("porton", (0, 0, 0))
    for i in range(4):
        z = h - .09 - i * .105
        o.entre("porton_lama", (x0 + .05, y - .035, z - .048), (x1 - .05, y, z + .048), m["chapa"], .022,
                padre=cortina)
    o.entre("porton_tope", (x0 + .05, y - .05, h - .52), (x1 - .05, y + .01, h - .44), m["amarillo"], .012,
            padre=cortina)
    # lo que se ve fuera
    o.entre("fuera_suelo", (-14, FONDO + .1, -.25), (14, 40, -.01), m["campo"], 0)
    o.entre("fuera_patio", (x0 - .5, FONDO, -.2), (x1 + .5, 8.5, .0), m["via"], 0)
    o.malla("fuera_cielo", [(-30, 40, -1), (30, 40, -1), (30, 40, 26), (-30, 40, 26)], [(0, 1, 2, 3)], m["cielo"])
    azar = random.Random(5)
    for x, yy in ((-4.5, 24), (-2.2, 30), (1.6, 27), (-7, 18)):
        o.cilindro("fuera_tronco", .18, 2.0, (x, yy, 1.0), m["madera_o"], lados=10)
        for _ in range(6):
            o.bola("fuera_copa", azar.uniform(.8, 1.3),
                   (x + azar.uniform(-.9, .9), yy + azar.uniform(-.5, .5), 2.7 + azar.uniform(-.4, .9)), m["copa"])
    for i in range(14):
        o.cilindro("fuera_estaca", .06, 1.1, (-8 + i * 1.2, 13, .5), m["madera"], lados=8)
    for z in (.65, .95):
        o.tubo("fuera_tabla", [(-8, 13, z), (7.6, 13, z)], .035, m["madera"], lados=6)


def _letrero(o, m):
    cx = (PORTON[0] + PORTON[1]) / 2
    z = 4.10
    o.entre("letrero_marco", (cx - 1.06, FONDO - .10, z - .31), (cx + 1.06, FONDO - .02, z + .31), m["amarillo"], .04)
    o.entre("letrero_fondo", (cx - .99, FONDO - .12, z - .245), (cx + .99, FONDO - .06, z + .245), m["azul"], .02)
    o.texto("letrero_letras", "TALLER", .42, (cx, FONDO - .14, z), m["blanco"], ancho=1.75, grueso=.05)
    for s in (-1, 1):
        o.cilindro("letrero_tornillo", .022, .03, (cx + s * 1.02, FONDO - .11, z), m["cromo"], rot=(PI / 2, 0, 0))


def _reloj(o, m):
    c = Vector((2.05, FONDO - .05, 3.55))
    o.cilindro("reloj_caja", .34, .07, c, m["rojo"], rot=(PI / 2, 0, 0), lados=48, bisel=.02)
    o.cilindro("reloj_cara", .29, .02, c + Vector((0, -.035, 0)), m["blanco"], rot=(PI / 2, 0, 0), lados=48)
    for i in range(12):
        a = i * PI / 6
        o.caja("reloj_marca", (.018, .006, .06 if i % 3 == 0 else .035),
               c + Vector((math.sin(a) * .235, -.048, math.cos(a) * .235)), m["negro"], 0, rot=(0, a, 0))
    for parte, largo, grueso, ang, dy in (("reloj_aguja_h", .14, .024, -60, -.055), ("reloj_aguja_m", .22, .015, 60, -.064)):
        ag = o.vacio(parte, c + Vector((0, dy, 0)), (0, math.radians(ang), 0))
        o.entre(parte + "_hoja", (-grueso / 2, -.003, -.03), (grueso / 2, .003, largo), m["negro"], .002, padre=ag)
    o.cilindro("reloj_eje", .022, .02, c + Vector((0, -.07, 0)), m["cromo"], rot=(PI / 2, 0, 0))


# -- herramientas ----------------------------------------------------------------
def _llave(o, m, x, z, largo, y):
    o.tubo("llave_mango", [(x, y, z), (x, y, z - largo)], .016 + largo * .012, m["cromo"], lados=8)
    r = .028 + largo * .08
    boca = [(x + r * math.sin(a), y, z + r * .8 + r * math.cos(a)) for a in
            (math.radians(35 + i * 29) for i in range(11))]
    o.tubo("llave_boca", boca, .015 + largo * .01, m["cromo"], lados=8)
    o.tubo("llave_ojo", [(x + r * .75 * math.cos(a), y, z - largo - r * .6 + r * .75 * math.sin(a))
                         for a in (2 * PI * i / 14 for i in range(14))], .014 + largo * .009, m["cromo"],
           lados=8, cerrado=True)


def _tablero(o, m):
    x0, x1, z0, z1 = 1.45, 3.95, 1.55, 3.0
    y = FONDO - .05
    o.entre("tablero_marco", (x0 - .06, y - .01, z0 - .06), (x1 + .06, y + .04, z1 + .06), m["madera_o"], .015)
    o.entre("tablero_fondo", (x0, y - .03, z0), (x1, y, z1), m["tablero"], .004)
    yh = y - .065
    for i, largo in enumerate((.46, .40, .34, .29, .24, .19)):
        _llave(o, m, x0 + .14 + i * .15, z1 - .20, largo, yh)
    for i in range(6):
        x = x0 + 1.12 + i * .11
        o.cilindro("destornillador_mango", .028, .14, (x, yh, z1 - .20), m[("rojo", "amarillo", "azul")[i % 3]],
                   lados=12, bisel=.012)
        o.cilindro("destornillador_punta", .009, .17, (x, yh, z1 - .35), m["cromo"], lados=8)
    for x, mango in ((x1 - .50, "madera"), (x1 - .22, "azul")):
        o.tubo("martillo_mango", [(x, yh, z1 - .14), (x, yh, z1 - .62)], [.022, .032], m[mango])
        o.entre("martillo_cabeza", (x - .11, yh - .035, z1 - .17), (x + .09, yh + .035, z1 - .08), m["acero_o"], .02)
    # serrucho, alicates, aro de cable
    o.extruido("serrucho_hoja", [(x0 + .12, z0 + .28), (x0 + .80, z0 + .40), (x0 + .80, z0 + .52), (x0 + .12, z0 + .56)],
               yh, yh + .01, m["acero"], eje="y", bisel=0)
    o.tubo("serrucho_mango", [(p.x, p.y, p.z) for p in redondeado(
        [(x0 + .80, yh, z0 + .34), (x0 + 1.00, yh, z0 + .36), (x0 + .98, yh, z0 + .58), (x0 + .80, yh, z0 + .55)], .06)],
        .025, m["rojo"], cerrado=True)
    for i in range(2):
        x = x0 + 1.22 + i * .20
        o.tubo("alicate_a", [(x - .06, yh, z0 + .18), (x - .02, yh, z0 + .40), (x + .025, yh, z0 + .56)], .017,
               m["rojo" if i else "azul"])
        o.tubo("alicate_b", [(x + .06, yh, z0 + .18), (x + .02, yh, z0 + .40), (x - .025, yh, z0 + .56)], .017,
               m["rojo" if i else "azul"])
        o.cilindro("alicate_eje", .022, .04, (x, yh, z0 + .42), m["cromo"], rot=(PI / 2, 0, 0))
    for k in range(4):
        o.tubo("cable_rollo", [(x1 - .42 + (.22 - k * .012) * math.cos(a), yh - k * .012,
                                z0 + .40 + (.22 - k * .012) * math.sin(a)) for a in (2 * PI * i / 28 for i in range(28))],
               .016, m["naranja"], cerrado=True, lados=8)


def _banco(o, m):
    o.entre("banco_tapa", (1.35, FONDO - .80, .90), (4.05, FONDO - .06, .99), m["madera"], .02)
    for x in (1.45, 2.7, 3.95):
        for y in (FONDO - .72, FONDO - .15):
            o.entre("banco_pata", (x - .04, y - .04, 0), (x + .04, y + .04, .90), m["acero_o"], .012)
    o.entre("banco_balda", (1.42, FONDO - .74, .28), (3.98, FONDO - .12, .33), m["acero_o"], .01)
    for i, x in enumerate((1.62, 2.08, 3.45)):
        o.entre("banco_caja", (x, FONDO - .65, .33), (x + .38, FONDO - .25, .62),
                m[("carton", "azul", "carton")[i]], .015)
    # tornillo de banco
    o.entre("prensa_base", (1.55, FONDO - .76, .99), (1.80, FONDO - .52, 1.07), m["azul"], .02)
    for y in (FONDO - .75, FONDO - .62):
        o.entre("prensa_boca", (1.52, y, 1.07), (1.83, y + .07, 1.20), m["azul"], .018)
    o.tubo("prensa_eje", [(1.67, FONDO - .92, 1.10), (1.67, FONDO - .55, 1.10)], .022, m["cromo"])
    o.tubo("prensa_barra", [(1.56, FONDO - .91, 1.14), (1.78, FONDO - .91, 1.06)], .011, m["cromo"])
    o.entre("caja_herr", (2.55, FONDO - .62, .99), (3.15, FONDO - .30, 1.20), m["rojo"], .035)
    o.tubo("caja_herr_asa", [(2.70, FONDO - .46, 1.20), (2.72, FONDO - .46, 1.29), (2.98, FONDO - .46, 1.29),
                             (3.0, FONDO - .46, 1.20)], .018, m["negro"])
    for i, c in enumerate(("amarillo", "verde", "blanco")):
        o.cilindro("lata", .07, .20, (3.35 + i * .19, FONDO - .35, 1.09), m[c], bisel=.008)
        o.cilindro("lata_tapa", .072, .018, (3.35 + i * .19, FONDO - .35, 1.195), m["cromo"])


def _estanteria(o, m):
    azar = random.Random(9)
    x0, x1, y0, y1 = -4.38, -2.55, FONDO - .62, FONDO - .08
    for x in (x0, x1):
        for y in (y0, y1):
            o.entre("estante_poste", (x - .025, y - .025, 0), (x + .025, y + .025, 2.75), m["azul"], .006)
    for z in (.22, .86, 1.50, 2.14, 2.72):
        o.entre("estante_balda", (x0, y0, z), (x1, y1, z + .035), m["acero"], .006)
    colores = ["rojo", "amarillo", "azul", "verde", "blanco", "naranja", "negro", "acero"]
    for z in (.255, .895, 1.535, 2.175):
        x = x0 + .08
        while x < x1 - .12:
            tipo = azar.random()
            if tipo < .5:
                r, h = azar.uniform(.07, .11), azar.uniform(.18, .36)
                o.cilindro("bote", r, h, (x + r, y0 + .2 + azar.uniform(-.05, .08), z + h / 2),
                           m[azar.choice(colores)], bisel=.01, lados=20)
                o.cilindro("bote_tapa", r * .45, .03, (x + r, y0 + .2, z + h + .012), m["cromo"], lados=16)
                x += 2 * r + .03
            elif tipo < .8:
                w, h = azar.uniform(.2, .34), azar.uniform(.18, .40)
                o.entre("caja", (x, y0 + .06, z), (min(x + w, x1 - .04), y1 - .1, z + h), m["carton"], .012)
                o.entre("caja_cinta", (x + w * .4, y0 + .054, z), (x + w * .55, y1 - .09, z + h + .004),
                        m["naranja"], .002)
                x += w + .04
            else:
                o.entre("garrafa", (x, y0 + .08, z), (x + .20, y0 + .36, z + .30), m[azar.choice(colores[:4])], .05)
                o.cilindro("garrafa_tapon", .035, .06, (x + .05, y0 + .2, z + .33), m["negro"], lados=12)
                x += .25


def _neumatico(o, m, parte, pos, rot=(0, 0, 0)):
    b = o.vacio(parte, pos, rot)
    perfil = [(.19, -.10), (.27, -.125), (.34, -.115), (.37, -.08), (.375, .08), (.34, .115), (.27, .125), (.19, .10),
              (.17, 0), (.19, -.10)]
    o.torno(parte + "_goma", perfil, m["goma"], lados=48, padre=b)
    for i in range(36):
        a = i * PI / 18
        o.caja(parte + "_taco", (.014, .045, .17), (.374 * math.cos(a), .374 * math.sin(a), 0), m["goma"], .004,
               rot=(0, 0, a), padre=b)
    for z in (-.122, .122):
        o.tubo(parte + "_anillo", [(.28 * math.cos(a), .28 * math.sin(a), z) for a in (2 * PI * i / 40 for i in range(40))],
               .006, m["goma"], cerrado=True, padre=b, lados=6)


def _neumaticos(o, m):
    azar = random.Random(4)
    for i in range(5):
        _neumatico(o, m, "neumatico", (-2.75 + azar.uniform(-.03, .03), 2.35 + azar.uniform(-.03, .03), .125 + i * .245),
                   (0, 0, azar.uniform(0, PI)))
    for i in range(3):
        _neumatico(o, m, "neumatico", (-3.6, 1.7, .125 + i * .245), (0, 0, azar.uniform(0, PI)))
    _neumatico(o, m, "neumatico_apoyado", (-2.3, 1.85, .37), (PI / 2 - .25, 0, .5))


def _carro(o, m):
    b = o.vacio("carro", (2.55, .1, 0), (0, 0, -.45))
    o.entre("carro_cuerpo", (-.45, -.27, .18), (.45, .27, 1.0), m["rojo"], .03, padre=b)
    o.entre("carro_tapa", (-.47, -.29, 1.0), (.47, .29, 1.06), m["negro"], .018, padre=b)
    z = .24
    for h in (.22, .17, .12, .09, .09):
        o.entre("carro_cajon", (-.41, -.285, z), (.41, -.265, z + h), m["rojo"], .008, padre=b)
        o.entre("carro_tirador", (-.36, -.305, z + h - .04), (.36, -.283, z + h - .015), m["cromo"], .008, padre=b)
        z += h + .015
    for x in (-.38, .38):
        for y in (-.2, .2):
            o.cilindro("carro_rueda", .085, .06, (x, y, .085), m["goma"], rot=(PI / 2, 0, 0), padre=b, bisel=.02)
            o.cilindro("carro_buje", .03, .07, (x, y, .085), m["cromo"], rot=(PI / 2, 0, 0), padre=b)
    o.tubo("carro_asa", [(.45, -.2, .92), (.56, -.2, .95), (.56, .2, .95), (.45, .2, .92)], .018, m["cromo"], padre=b)
    for i in range(4):
        o.tubo("carro_herr", [(-.3 + i * .09, -.1, 1.08), (-.24 + i * .09, .14, 1.08)], .014, m["cromo"], padre=b)
    o.entre("carro_trapo", (.1, -.30, .97), (.36, .02, 1.085), m["trapo"], .03, padre=b)


def _elevador(o, m):
    brazos = o.vacio("elevador_brazos")
    for s in (-1, 1):
        x = s * 1.72
        o.entre("elevador_base", (x - .28, .45, 0), (x + .28, 1.15, .045), m["acero_o"], .012)
        o.entre("elevador_columna", (x - .11, .66, .04), (x + .11, .94, 2.95), m["amarillo"], .022)
        o.entre("elevador_canal", (x - s * .112 - .015, .73, .25), (x - s * .112 + .015, .87, 2.75), m["negro"], .004)
        o.entre("elevador_tapa", (x - .14, .63, 2.95), (x + .14, .97, 3.08), m["negro"], .03)
        for i in range(5):
            o.caja("elevador_raya", (.225, .006, .07), (x, .657, .14 + i * .14), m["negro"], 0, rot=(0, s * .55, 0))
        o.entre("elevador_carro", (x - .15, .63, .30), (x + .15, .97, .62), m["acero_o"], .025, padre=brazos)
        for dy in (-1.0, .85):
            fin = (x - s * .62, .8 + dy, .36)
            o.tubo("elevador_brazo", [(x - s * .1, .8 + math.copysign(.1, dy), .36), fin], .05, m["acero_o"],
                   padre=brazos)
            o.cilindro("elevador_taco", .075, .07, (fin[0], fin[1], .41), m["goma"], padre=brazos)
        o.tubo("elevador_manguera", [(x, .9, 3.06), (x + s * .12, .93, 2.9), (x + s * .11, .93, .1)], .016, m["negro"])
    o.entre("elevador_pasacables", (-1.44, .70, 0), (1.44, .90, .025), m["acero_o"], .012)


def _suelto(o, m):
    # gato de taller
    g = o.vacio("gato", (-2.0, -1.5, 0), (0, 0, .7))
    for x in (-.16, .16):
        o.extruido("gato_lado", [(-.42, .07), (-.42, .15), (.18, .26), (.38, .16), (.38, .07)], x - .02, x + .02,
                   m["rojo"], bisel=.008, padre=g)
        for y, r in ((-.36, .055), (.32, .085)):
            o.cilindro("gato_rueda", r, .05, (x * 1.2, y, r), m["negro"], rot=(0, PI / 2, 0), padre=g, bisel=.012)
    o.entre("gato_centro", (-.15, -.2, .08), (.15, .3, .17), m["rojo"], .03, padre=g)
    o.cilindro("gato_plato", .08, .05, (0, -.16, .27), m["negro"], padre=g)
    o.tubo("gato_mango", [(0, .34, .16), (0, .78, .72)], .024, m["cromo"], padre=g)
    o.tubo("gato_puno", [(0, .70, .62), (0, .81, .76)], .034, m["negro"], padre=g)
    # bidones
    for x, y, color in ((3.95, 2.35, "azul"), (3.75, 1.65, "verde")):
        o.cilindro("bidon", .29, .92, (x, y, .46), m[color], bisel=.03)
        for z in (.30, .62, .91):
            o.tubo("bidon_aro", [(x + .295 * math.cos(a), y + .295 * math.sin(a), z)
                                 for a in (2 * PI * i / 32 for i in range(32))], .012, m[color], cerrado=True, lados=8)
        o.cilindro("bidon_tapon", .04, .03, (x + .12, y, .93), m["cromo"])
    o.torno("embudo", [(.02, .93), (.025, 1.0), (.12, 1.12), (.11, 1.12), (.015, 1.0)], m["rojo"], pos=(3.95, 2.35, 0))
    # cono, trapo y llaves en el suelo
    o.entre("cono_base", (2.05, -2.0, 0), (2.39, -1.66, .035), m["negro"], .012)
    o.torno("cono", [(.13, .03), (.09, .22), (.055, .42), (.025, .52), (0, .53)], m["naranja"], pos=(2.22, -1.83, 0))
    o.torno("cono_franja", [(.096, .20), (.074, .32)], m["blanco"], pos=(2.22, -1.83, 0))
    o.tubo("llave_suelo", [(-1.5, -2.3, .02), (-1.15, -2.45, .02)], .02, m["cromo"])
    for dx, dz in ((-1.52, -2.29), (-1.13, -2.46)):
        o.tubo("llave_suelo_aro", [(dx + .04 * math.cos(a), dz + .04 * math.sin(a), .018)
                                   for a in (2 * PI * i / 12 for i in range(12))], .016, m["cromo"], cerrado=True, lados=8)
    # extintor y calendario sin texto
    o.cilindro("extintor", .10, .46, (-4.32, -.2, 1.10), m["rojo"], bisel=.06)
    o.cilindro("extintor_boca", .035, .09, (-4.32, -.2, 1.38), m["negro"])
    o.tubo("extintor_tubo", [(-4.32, -.2, 1.40), (-4.20, -.22, 1.33), (-4.21, -.24, 1.05)], .016, m["negro"])
    o.entre("cuadro_elec", (-4.45, .7, 1.7), (-4.34, 1.35, 2.55), m["acero"], .02)
    o.tubo("tubo_elec", [(-4.4, 1.0, 2.55), (-4.4, 1.0, 4.2), (-4.4, 3.8, 4.2)], .028, m["acero"])
    o.tubo("manguera_aire", [(4.42, 1.0 + .0, 2.4)] + [(4.36, 1.0 + .30 * math.sin(a), 2.1 + .30 * math.cos(a))
                                                   for a in (i * PI / 6 for i in range(40))], .018, m["amarillo"])
    o.vacio("coche", (0, 0, 0), (0, 0, PI))


def _lamparas(o, m):
    for i, (x, y) in enumerate(((-1.55, -.9), (1.55, -.9), (-3.05, 2.3))):
        b = o.vacio(f"lampara_{i}", (x, y, ALTO - .2))
        caida = -.95
        o.tubo("lampara_cable", [(0, 0, 0), (0, 0, caida + .2)], .008, m["negro"], lados=6, padre=b)
        o.cilindro("lampara_casquillo", .065, .14, (0, 0, caida + .16), m["acero_o"], padre=b)
        o.torno("lampara_pantalla", [(.36, caida - .14), (.33, caida - .02), (.22, caida + .08), (.08, caida + .12),
                                     (.05, caida + .13)], m["verde"], padre=b)
        o.torno("lampara_dentro", [(.355, caida - .139), (.32, caida - .035), (.21, caida + .055), (.06, caida + .095)],
                m["pantalla_int"], padre=b)
        o.tubo("lampara_canto", [(.36 * math.cos(a), .36 * math.sin(a), caida - .14)
                                 for a in (2 * PI * k / 40 for k in range(40))], .012, m["cromo"], cerrado=True, padre=b)
        o.bola("lampara_foco", .085, (0, 0, caida - .04), mat.luz(f"taller_foco_{i}", "#FFC978", 9.0), padre=b)
        o.area(f"luz_lampara_{i}", (0, 0, caida - .16), (0, 0, -9), (.45, .45), 70.0, (1.0, .72, .42), padre=b)


def _luces(o):
    cx = (PORTON[0] + PORTON[1]) / 2
    o.area("luz_porton", (cx, FONDO + .4, 2.0), (cx + .3, -3, .6), (3.1, 2.8), 230.0, (.62, .78, 1.0))
    o.area("luz_relleno", (-1.0, -6.8, 3.6), (0, 0, 1.0), (4.0, 2.0), 70.0, (1.0, .9, .8))


def construir():
    o = Obra(NOMBRE)
    m = _materiales()
    _obra(o, m)
    _porton(o, m)
    _letrero(o, m)
    _reloj(o, m)
    _tablero(o, m)
    _banco(o, m)
    _estanteria(o, m)
    _neumaticos(o, m)
    _carro(o, m)
    _elevador(o, m)
    _suelto(o, m)
    _lamparas(o, m)
    _luces(o)
    for parte, (desde, hacia, lente) in CAMARAS.items():
        v = o.vacio(parte, desde, mirar(desde, hacia))
        v["lente"] = lente
    return o
