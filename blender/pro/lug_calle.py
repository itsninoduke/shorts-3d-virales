"""`lug_calle`: calle principal de un pueblo de llanura. Corre en Y de -60 a 0 y se abre al campo en +Y.

Partes útiles: vacíos `aparcado_0..3` (morro ya orientado), `campo` (suelo y vía más allá del pueblo, se puede
ocultar), globos de farola con material `calle_globo` (fuerza animable), vacíos `camara_0..2`.
"""
import math
import random

import bpy
from mathutils import Vector

import materiales as mat
import rutas
import lug_edificios as ed
from lug_formas import Obra, mirar

PI = math.pi
NOMBRE = "lug_calle"
FACHADA = 8.8
BORDILLO = 6.0
ACERA_Z = .15

# rótulo = (centro x, centro z, ancho, alto) en fracciones del ancho y del alto de la fachada
EDIFICIOS = {
    "cafe": dict(cara=3, alto=8.6, rotulo=(.0, .48, .58, .085), texto="CAFÉ", fondo="#F3E6C4", tinta="#5A2E17"),
    "ferreteria": dict(cara=3, alto=8.8, rotulo=(.0, .43, .74, .085), texto="FERRETERÍA", fondo="#F1E7CF",
                       tinta="#27455A"),
    "barberia": dict(cara=3, alto=8.7, rotulo=(.0, .47, .56, .10), texto="BARBERÍA", fondo="#F6F1E6",
                     tinta="#A3262A"),
    "banco": dict(cara=3, alto=9.4, rotulo=(.0, .425, .70, .075), texto="BANCO", fondo="#E8DDC2", tinta="#4A3618"),
    "comidas": dict(cara=0, alto=8.3, rotulo=(.0, .47, .56, .13), texto="COMIDAS", fondo="#C63A30",
                    tinta="#FFF3D6"),
    "farmacia": dict(cara=3, alto=8.6, rotulo=(.0, .46, .76, .085), texto="FARMACIA", fondo="#F1E7CF",
                     tinta="#1F6B4A"),
    "taller": dict(cara=3, alto=6.6, rotulo=(.0, .73, .46, .17), texto="TALLER", fondo="#F6F1E6", tinta="#1F3F66"),
    "sheriff": dict(cara=0, alto=5.6, rotulo=(.0, .74, .66, .21), texto="OFICINA DEL\nSHERIFF", fondo="#5A3A22",
                    tinta="#F4D58A"),
}

# orden de los edificios por acera, desde el final del pueblo (y = 0) hacia la cámara; la izquierda es x < 0
IZQUIERDA = ["comidas", "taller", "barberia", "banco", "cafe", "sheriff", "ferreteria", "farmacia"]
DERECHA = ["cafe", "sheriff", "farmacia", "ferreteria", "banco", "comidas", "barberia", "taller"]
JUNTA = -.15

CAMARAS = {
    "camara_0": ((1.0, -55.0, 3.2), (0, -10, 4.6), 34),
    "camara_1": ((-2.0, -37.0, 1.9), (5.4, -20, 3.6), 28),
    "camara_2": ((5.6, -23.5, 1.6), (-8.0, -20.5, 3.7), 24),
}


def _materiales():
    return dict(
        asfalto=_asfalto(),
        amarillo=mat.pbr("calle_amarillo", "#F0B323", .6, mancha=.18),
        blanco=mat.pbr("calle_blanco", "#E9E7DF", .6, mancha=.18),
        acera=mat.pbr("calle_acera", "#B9B1A2", .85, relieve=.5, escala_relieve=18, mancha=.2),
        acera2=mat.pbr("calle_acera2", "#ADA596", .85, relieve=.5, escala_relieve=18, mancha=.2),
        bordillo=mat.pbr("calle_bordillo", "#CFC9BB", .8, relieve=.4, escala_relieve=25, mancha=.15),
        tierra=mat.pbr("calle_tierra", "#9C8462", .95, relieve=1, escala_relieve=9, mancha=.3),
        hierba=mat.pbr("calle_hierba", "#7E9E3C", .9, relieve=1, escala_relieve=7, mancha=.4),
        trigo=mat.pbr("calle_trigo", "#CBA94E", .9, relieve=1, escala_relieve=5, mancha=.3),
        grava=mat.pbr("calle_grava", "#8D867A", .95, relieve=1, escala_relieve=45, mancha=.3),
        hierro=mat.pbr("calle_hierro", "#22342F", .38, metal=.7, barniz=.4),
        globo=mat.luz("calle_globo", "#FFF1CF", 1.3),
        laton=mat.pbr("calle_laton", "#C79A45", .3, metal=1),
        madera=mat.pbr("calle_madera", "#9A5B2C", .55, relieve=.4, escala_relieve=50, mancha=.3),
        poste=mat.pbr("calle_poste", "#5E4734", .9, relieve=1, escala_relieve=30, mancha=.3),
        cable=mat.pbr("calle_cable", "#151515", .5),
        rojo=mat.pbr("calle_rojo", "#C4271E", .35, barniz=.6, mancha=.12),
        barro=mat.pbr("calle_barro", "#B05E38", .75, mancha=.2),
        verde=mat.pbr("calle_hoja", "#4E8A2C", .7, relieve=1, escala_relieve=60, mancha=.3),
        flor_r=mat.pbr("calle_flor_roja", "#E0352B", .6),
        flor_a=mat.pbr("calle_flor_amarilla", "#F5C21B", .6),
        flor_m=mat.pbr("calle_flor_rosa", "#E56AA0", .6),
        silo=mat.pbr("calle_silo", "#D9D4C6", .7, relieve=.3, escala_relieve=4, mancha=.14),
        silo_t=mat.pbr("calle_silo_techo", "#8E9499", .4, metal=.8, mancha=.15),
        rotulo_marco=mat.pbr("calle_rotulo_marco", "#3A2A1E", .45, barniz=.3, mancha=.2),
    )


def _asfalto():
    m, n, l = mat.nuevo("calle_asfalto")
    if n is None:
        return m
    b = n["Principled BSDF"]
    carpeta = rutas.CC0 / "texturas" / "asphalt_02"
    color = next(iter(sorted(carpeta.glob("*diff*"))), None) or next(iter(sorted(carpeta.glob("*[Cc]olor*"))), None)
    tc, mp = n.new("ShaderNodeTexCoord"), n.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (.35, .35, .35)
    l.new(tc.outputs["Object"], mp.inputs["Vector"])
    b.inputs["Roughness"].default_value = .82
    if not color:
        b.inputs["Base Color"].default_value = (.07, .072, .078, 1)
        return m
    t = n.new("ShaderNodeTexImage")
    t.image = mat.imagen(str(color))
    t.image.pack()
    l.new(mp.outputs["Vector"], t.inputs["Vector"])
    hs = n.new("ShaderNodeHueSaturation")
    hs.inputs["Saturation"].default_value = .5
    hs.inputs["Value"].default_value = .8
    l.new(t.outputs["Color"], hs.inputs["Color"])
    # la textura sola grita grietas: se mezcla con un gris liso
    mz = n.new("ShaderNodeMix")
    mz.data_type = "RGBA"
    mz.inputs["Factor"].default_value = .55
    mz.inputs["B"].default_value = (.085, .087, .095, 1)
    l.new(hs.outputs["Color"], mz.inputs["A"])
    l.new(mz.outputs["Result"], b.inputs["Base Color"])
    bu = n.new("ShaderNodeBump")
    bu.inputs["Strength"].default_value = .2
    bu.inputs["Distance"].default_value = .02
    l.new(t.outputs["Color"], bu.inputs["Height"])
    l.new(bu.outputs["Normal"], b.inputs["Normal"])
    return m


def _plano(o, parte, x0, x1, y0, y1, z, material):
    """Rectángulo plano con coordenadas de objeto en metros (para texturas)."""
    return o.malla(parte, [(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)], [(0, 1, 2, 3)], material)


def _suelo(o, m):
    _plano(o, "calzada", -BORDILLO, BORDILLO, -90, 0, 0, m["asfalto"])
    for x in (-.14, .14):
        o.entre("doble_amarilla", (x - .065, -90, 0), (x + .065, 0, .006), m["amarillo"], 0)
    # aparcamiento en ángulo
    for s in (-1, 1):
        for i in range(19):
            y = -57 + i * 3.0
            o.caja("aparcamiento", (3.0, .11, .005), (s * 4.55, y, .004), m["blanco"], 0, rot=(0, 0, s * .6))
    azar = random.Random(11)
    for s in (-1, 1):
        o.entre("acera_base", (s * BORDILLO, -90, -.2), (s * 11.5, 0, ACERA_Z - .03), m["bordillo"], 0)
        y = -90.0
        while y < -.05:
            largo = min(1.8, -y)
            o.entre("bordillo", (s * BORDILLO, y + .012, 0), (s * (BORDILLO + .22), y + largo - .012, ACERA_Z + .012),
                    m["bordillo"], .035, 2)
            y += largo
        y = -66.0
        while y < -.05:
            largo = min(1.3, -y)
            for x0, x1 in ((BORDILLO + .23, 7.48), (7.50, FACHADA + .4)):
                o.entre("losa", (s * x0, y + .008, ACERA_Z - .05), (s * x1, y + largo - .008, ACERA_Z),
                        m[azar.choice(["acera", "acera", "acera2"])], .012, 1)
            y += largo


def _campo(o, m):
    base = o.vacio("campo")
    for parte, x0, x1, y0, y1, z, material in (
            ("campo_i", -600, -11.5, -600, 600, -.02, m["hierba"]),
            ("campo_d", 11.5, 600, -600, 600, -.02, m["hierba"]),
            ("campo_fondo", -11.5, 11.5, 0, 600, -.02, m["hierba"]),
            ("campo_atras", -11.5, 11.5, -600, -90, -.02, m["tierra"]),
            ("trigo_i", -300, -16, 14, 300, -.01, m["trigo"]),
            ("trigo_d", 16, 300, 30, 300, -.01, m["trigo"])):
        _plano(o, parte, x0, x1, y0, y1, z, material).parent = base
    _plano(o, "via_fondo", -3.6, 3.6, 0, 500, 0, m["asfalto"]).parent = base
    for s in (-1, 1):
        _plano(o, "arcen", s * 3.6, s * 5.4, 0, 500, -.006, m["grava"]).parent = base
        o.entre("borde_blanco", (s * 3.39, 0, 0), (s * 3.51, 500, .006), m["blanco"], 0, padre=base)
    for x in (-.14, .14):
        o.entre("doble_fondo", (x - .065, 0, 0), (x + .065, 500, .006), m["amarillo"], 0, padre=base)
    for s in (-1, 1):
        for i in range(60):
            y = 3 + i * 4.0
            o.cilindro("estaca", .06, 1.2, (s * 7.6, y, .55), m["poste"], lados=8, padre=base)
        for z in (.7, 1.02):
            o.tubo("alambre", [(s * 7.6, 3, z), (s * 7.6, 240, z)], .006, m["cable"], lados=4, padre=base)


def _rotulo(o, m, parte, obj, datos, ancho, alto, frente):
    cx, cz, fw, fh = datos["rotulo"]
    w, h, x, z = fw * ancho, fh * alto, cx * ancho, cz * alto
    # saliente real en la zona del rótulo: se apoya sobre la tabla del modelo
    ys = []
    for i in range(7):
        for j in range(3):
            hit, pos, _, _ = obj.ray_cast((x - w / 2 + w * i / 6, -6, z - h / 2 + h * j / 2), (0, 1, 0))
            if hit:
                ys.append(pos.y)
    ys.sort()
    # por delante de todo lo que sobresalga de la tabla (estrella, apliques), sin irse hasta un toldo
    y = (max(ys[0], ys[len(ys) // 2] - .45) if ys else 0.0) - .02
    fondo = mat.pbr(f"calle_rotulo_{datos['texto'][:6]}", datos["fondo"], .55, mancha=.14)
    tinta = mat.pbr(f"calle_tinta_{datos['texto'][:6]}", datos["tinta"], .4, barniz=.3)
    lineas = datos["texto"].count("\n") + 1
    o.entre(parte + "_marco", (x - w / 2 - .09, y - .02, z - h / 2 - .09), (x + w / 2 + .09, y + .10, z + h / 2 + .09),
            m["rotulo_marco"], .03, padre=frente)
    o.entre(parte + "_tabla", (x - w / 2, y - .045, z - h / 2), (x + w / 2, y, z + h / 2), fondo, .015, padre=frente)
    o.texto(parte + "_letras", datos["texto"], h * (.86 if lineas == 1 else .50), (x, y - .06, z), tinta,
            ancho=w * .90, grueso=.05, padre=frente, interlinea=.95)


def _molde(o, cual):
    """Importa y normaliza un edificio; devuelve su malla y el ancho de la fachada (sin la losa del pie)."""
    d = EDIFICIOS[cual]
    obj = ed.importar(cual)
    ed.enderezar(obj)
    ed.normalizar(obj, d["cara"], d["alto"])
    xs = [v.co.x for v in obj.data.vertices if v.co.z > d["alto"] * .7]
    malla = obj.data
    malla.name = o.n("malla_" + cual)
    bpy.data.objects.remove(obj)
    return malla, max(xs) - min(xs)


def _edificios(o, m):
    moldes = {}
    for lado, lista in ((-1, IZQUIERDA), (1, DERECHA)):
        borde = -.4
        for i, cual in enumerate(lista):
            if cual not in moldes:
                moldes[cual] = _molde(o, cual)
            malla, ancho = moldes[cual]
            y = borde - ancho / 2
            borde -= ancho + JUNTA
            parte = f"edif_{'i' if lado < 0 else 'd'}{i}_{cual}"
            # la fachada mira a la calle: -Y local pasa a +X en la acera izquierda y a -X en la derecha
            z = ACERA_Z - .13 + (i % 2) * .004
            frente = o.vacio(parte, (lado * FACHADA, y, z), (0, 0, lado * -PI / 2))
            casa = o.objeto(parte + "_casa", malla, frente)
            bpy.context.view_layer.update()
            _rotulo(o, m, parte, casa, EDIFICIOS[cual], ancho, EDIFICIOS[cual]["alto"], frente)


# -- mobiliario ------------------------------------------------------------------
def _farola(o, m, x, y):
    b = o.vacio("farola", (x, y, ACERA_Z))
    o.torno("farola_pie", [(.20, 0), (.20, .08), (.13, .16), (.10, .55), (.075, .70), (.055, 3.3), (.085, 3.36),
                           (.05, 3.45)], m["hierro"], lados=16, padre=b)
    o.torno("farola_copa", [(.05, 3.44), (.15, 3.52), (.13, 3.55)], m["hierro"], lados=16, padre=b)
    o.bola("farola_globo", .24, (0, 0, 3.74), m["globo"], padre=b)
    o.torno("farola_tapa", [(.14, 3.92), (.10, 4.01), (.02, 4.05), (.03, 4.12), (0, 4.14)], m["hierro"], lados=16,
            padre=b)


def _banco_calle(o, m, x, y, s):
    b = o.vacio("banco", (x, y, ACERA_Z), (0, 0, s * PI / 2))
    for i in range(3):
        o.entre("banco_asiento", (-.85, -.22 + i * .15, .42), (.85, -.09 + i * .15, .47), m["madera"], .015, padre=b)
    for i in range(3):
        o.entre("banco_respaldo", (-.85, .24, .55 + i * .15), (.85, .285, .68 + i * .15), m["madera"], .015, padre=b)
    for xx in (-.78, .78):
        o.tubo("banco_pata", [(xx, -.24, 0), (xx, -.20, .42), (xx, .24, .42), (xx, .30, 1.02)], .032, m["hierro"],
               padre=b)
        o.tubo("banco_pata2", [(xx, .30, 0), (xx, .22, .42)], .032, m["hierro"], padre=b)


def _maceta(o, m, x, y, azar):
    b = o.vacio("maceta", (x, y, ACERA_Z))
    o.torno("maceta_barro", [(0, 0), (.24, 0), (.34, .50), (.37, .52), (.37, .58), (.30, .58), (0, .54)], m["barro"],
            lados=20, padre=b)
    for _ in range(9):
        a, r = azar.uniform(0, 2 * PI), azar.uniform(0, .22)
        o.bola("mata", azar.uniform(.11, .17), (r * math.cos(a), r * math.sin(a), azar.uniform(.60, .74)), m["verde"],
               padre=b)
    color = m[azar.choice(["flor_r", "flor_a", "flor_m"])]
    for _ in range(14):
        a, r = azar.uniform(0, 2 * PI), azar.uniform(0, .30)
        o.bola("flor", .055, (r * math.cos(a), r * math.sin(a), .90 - r * r * 1.6 + azar.uniform(-.03, .05)), color,
               padre=b)


def _boca(o, m, x, y):
    b = o.vacio("boca", (x, y, ACERA_Z))
    o.torno("boca_cuerpo", [(0, 0), (.20, 0), (.20, .08), (.14, .10), (.13, .52), (.18, .54), (.18, .60), (.14, .62),
                            (.12, .74), (.06, .80), (0, .81)], m["rojo"], lados=20, padre=b)
    o.cilindro("boca_tuerca", .045, .08, (0, 0, .83), m["laton"], lados=6, padre=b)
    for s in (-1, 1):
        o.cilindro("boca_salida", .07, .12, (0, s * .16, .38), m["rojo"], rot=(PI / 2, 0, 0), padre=b)
        o.cilindro("boca_tapon", .05, .04, (0, s * .235, .38), m["laton"], rot=(PI / 2, 0, 0), lados=8, padre=b)
    o.cilindro("boca_frente", .09, .12, (-math.copysign(.16, x), 0, .40), m["rojo"], rot=(0, PI / 2, 0), padre=b)


def _mobiliario(o, m):
    azar = random.Random(23)
    for i in range(5):
        _farola(o, m, -6.55, -50 + i * 11.5)
        _farola(o, m, 6.55, -45 + i * 11.5)
    for x, y in ((-8.0, -36.4), (-8.0, -16.6), (8.0, -26.8), (8.0, -47.0)):
        _banco_calle(o, m, x, y, 1 if x > 0 else -1)
    for x, y in ((-8.2, -46.5), (-8.2, -26.4), (-8.2, -7.0), (8.2, -37.0), (8.2, -17.2), (8.2, -7.2),
                 (-8.2, -34.4), (8.2, -29.0), (7.0, -1.0), (-7.0, -1.0)):
        _maceta(o, m, x, y, azar)
    for x, y in ((6.6, -31.0), (-6.6, -13.0)):
        _boca(o, m, x, y)
    for i, (x, y) in enumerate(((-4.5, -38.5), (4.5, -29.5), (-4.5, -17.5), (4.5, -11.5))):
        # morro hacia la acera, en el ángulo de las líneas
        o.vacio(f"aparcado_{i}", (x, y, 0), (0, 0, PI / 2 + .6 if x < 0 else -PI / 2 - .6))


def _silo(o, m):
    b = o.vacio("silo", (-17.0, 26.0, 0))
    for i, (x, y) in enumerate(((0, 0), (-4.6, 0), (0, 4.6), (-4.6, 4.6))):
        o.torno("silo_tubo", [(2.35, 0), (2.35, 17.0), (2.45, 17.05), (2.45, 17.3), (2.3, 17.35)], m["silo"],
                lados=40, pos=(x, y, 0), padre=b)
        o.torno("silo_cono", [(2.3, 17.3), (.5, 18.7), (0, 18.75)], m["silo_t"], lados=40, pos=(x, y, 0), padre=b)
        for z in (3.4, 6.8, 10.2, 13.6):
            o.torno("silo_faja", [(2.36, z), (2.40, z + .04), (2.36, z + .16)], m["silo_t"], lados=40, pos=(x, y, 0),
                    padre=b)
    o.entre("silo_torre", (-3.6, .9, 17.0), (-.8, 3.9, 22.6), m["silo"], .08, padre=b)
    o.extruido("silo_torre_techo", [(-4.0, 22.5), (-2.2, 24.0), (-.4, 22.5)], .6, 4.2, m["silo_t"], eje="y",
               bisel=.05, padre=b)
    o.entre("silo_ventana", (-2.6, .85, 20.3), (-1.8, .92, 21.3), m["cable"], .03, padre=b)
    o.tubo("silo_bajante", [(-.9, .7, 21.0), (2.6, -.8, 15.0), (3.6, -1.2, 2.0)], .28, m["silo_t"], padre=b)
    o.entre("silo_caseta", (1.8, -3.0, 0), (6.0, .5, 3.4), m["rojo"], .06, padre=b)
    o.extruido("silo_caseta_techo", [(1.6, 3.35), (3.9, 4.9), (6.2, 3.35)], -3.2, .7, m["silo_t"], eje="y",
               bisel=.05, padre=b)


def _postes(o, m):
    ys = [-64, -44, -24, -4, 16, 36, 56, 76, 96, 126, 166]
    x = 11.0
    for i, y in enumerate(ys):
        xx = x if y < 0 else 8.6
        o.cilindro("poste_luz", .15, 10.0, (xx, y, 5.0), m["poste"], lados=10)
        o.entre("poste_cruceta", (xx - .85, y - .07, 9.45), (xx + .85, y + .07, 9.6), m["poste"], .02)
        for dx in (-.7, 0, .7):
            o.cilindro("poste_aislador", .04, .14, (xx + dx, y, 9.7), m["silo_t"], lados=8)
        if i:
            py = ys[i - 1]
            px = x if py < 0 else 8.6
            for dx in (-.7, 0, .7):
                a, b = Vector((px + dx, py, 9.76)), Vector((xx + dx, y, 9.76))
                o.tubo("cable", [a.lerp(b, t / 10) - Vector((0, 0, math.sin(PI * t / 10) * .45)) for t in range(11)],
                       .016, m["cable"], lados=4)


def construir():
    o = Obra(NOMBRE)
    m = _materiales()
    _suelo(o, m)
    _campo(o, m)
    _edificios(o, m)
    _mobiliario(o, m)
    _silo(o, m)
    _postes(o, m)
    for parte, (desde, hacia, lente) in CAMARAS.items():
        v = o.vacio(parte, desde, mirar(desde, hacia))
        v["lente"] = lente
    return o
