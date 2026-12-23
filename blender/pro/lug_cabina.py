"""`lug_cabina`: interior de una patrulla SUV. Morro a +Y, conductor a la izquierda (-X), suelo de la vía en z = 0.

Partes animables: `volante` (rotation_euler.z), `aguja_velocidad` y `aguja_motor` (rotation_euler.z),
`limpia_I` y `limpia_D` (rotation_euler.z), `pinito` (balanceo en rotation_euler.y/x), material
`lug_relojes` (fuerza del emisor) y luz `luz_salpicadero`.
"""
import math
import random
from mathutils import Matrix, Vector

import materiales as mat
from lug_formas import Obra, base_plano, mirar, redondeado, vidrio

PI = math.pi
NOMBRE = "lug_cabina"

CONDUCTOR_X = -.42
CENTRO_VOLANTE = Vector((CONDUCTOR_X, .30, 1.25))
INCLINA_VOLANTE = math.radians(66)
RADIO_ARO = .20

CAMARAS = {
    "camara_subjetiva": ((-.34, -.50, 1.76), (-.26, 1.0, 1.29), 24),
    "camara_contraplano": ((-.37, 1.12, 1.74), (-.40, -.25, 1.585), 28),
}


def _materiales():
    return dict(
        cuero=mat.pbr("lug_vinilo", "#A8603A", .46, relieve=.35, escala_relieve=140, mancha=.14),
        cuero_osc=mat.pbr("lug_vinilo_osc", "#6E3A24", .5, relieve=.35, escala_relieve=140, mancha=.12),
        hilo=mat.pbr("lug_hilo", "#F0D9A8", .7),
        plastico=mat.pbr("lug_plastico", "#34303A", .55, relieve=.22, escala_relieve=260, mancha=.08),
        plastico_osc=mat.pbr("lug_plastico_osc", "#1D1B21", .42, relieve=.15, escala_relieve=260),
        crema=mat.pbr("lug_plastico_crema", "#C79F6E", .52, relieve=.2, escala_relieve=220, mancha=.1),
        techo=mat.pbr("lug_tapizado", "#D5C6A8", .85, relieve=.4, escala_relieve=180, mancha=.08),
        madera=mat.pbr("lug_madera", "#7A4524", .28, barniz=.6, mancha=.35),
        aro=mat.pbr("lug_cuero_aro", "#3A2318", .38, relieve=.45, escala_relieve=190, mancha=.45),
        cromo=mat.pbr("lug_cromo", "#D5D7DA", .18, metal=1),
        dorado=mat.pbr("lug_dorado", "#D9A53C", .28, metal=1),
        goma=mat.pbr("lug_goma", "#141316", .72, relieve=.2),
        alfombra=mat.pbr("lug_alfombra", "#2C2521", .95, relieve=.8, escala_relieve=320),
        blanco=mat.pbr("lug_pintura_blanca", "#ECEBE4", .25, barniz=1),
        verde=mat.pbr("lug_pintura_verde", "#1F6B4A", .25, barniz=1),
        cristal=vidrio("lug_cristal"),
        luneta=vidrio("lug_cristal_trasero", (.62, .75, .78)),
        espejo=mat.pbr("lug_espejo", "#AFC3CC", .03, metal=1),
        relojes=mat.luz("lug_relojes", "#FFD9A0", 1.0),
        esfera=mat.pbr("lug_esfera", "#141A22", .3, emision="#1B3A55", fuerza=.7),
        aguja=mat.luz("lug_aguja", "#FF3B22", 2.2),
        radio=mat.luz("lug_radio_pantalla", "#FFA62B", 1.6),
        led_rojo=mat.luz("lug_led_rojo", "#FF2A2A", 3),
        led_azul=mat.luz("lug_led_azul", "#2A6BFF", 3),
        domo=mat.luz("lug_domo", "#FFE4B8", .6),
        pino=mat.pbr("lug_pino", "#2E9B46", .75, relieve=.5, escala_relieve=300, emision="#0E3A18", fuerza=.25),
        cordel=mat.pbr("lug_cordel", "#EDE6D0", .8),
        carton=mat.pbr("lug_carton", "#F2A7B8", .75, mancha=.08),
        masa=mat.pbr("lug_masa", "#C9853F", .6, sss=.2, mancha=.2),
        glasa=mat.pbr("lug_glasa", "#F06A93", .22),
        chispa=mat.pbr("lug_chispa", "#FFF3C4", .4),
        papel=mat.pbr("lug_papel", "#EFEADD", .8),
        cafe=mat.pbr("lug_vaso", "#F1E9DA", .6),
        cafe_banda=mat.pbr("lug_vaso_banda", "#8C5A33", .75),
    )


# -- salpicadero ---------------------------------------------------------------
def _salpicadero(o, m):
    cima = [(.50, 1.17), (.51, 1.235), (.55, 1.265), (.70, 1.285), (.90, 1.315), (.93, 1.29), (.93, 1.17)]
    o.extruido("salpicadero", cima, -.93, .93, m["plastico"], bisel=.018)
    franja = [(.485, 1.075), (.485, 1.165), (.53, 1.19), (.62, 1.19), (.62, 1.075)]
    o.extruido("salpicadero_franja", franja, -.93, .93, m["madera"], bisel=.012)
    bajo = [(.56, .78), (.47, .99), (.47, 1.072), (.60, 1.09), (.90, 1.09), (.90, .78)]
    o.extruido("salpicadero_bajo", bajo, -.93, .93, m["crema"], bisel=.03)
    o.tubo("salpicadero_filete", [(-.93, .487, 1.175), (.93, .487, 1.175)], .007, m["cromo"])
    o.puntadas("salpicadero_costura", [[(-.9, .515, 1.243), (-.67, .515, 1.243)],
                                       [(-.17, .515, 1.243), (.9, .515, 1.243)]], m["hilo"])
    # visera del cuadro
    arco = [(CONDUCTOR_X + .175 * math.cos(a), 1.262 + .098 * math.sin(a))
            for a in (PI * i / 20 for i in range(21))]
    fuera = [(CONDUCTOR_X + .20 * math.cos(a), 1.262 + .128 * math.sin(a))
             for a in (PI * i / 20 for i in range(21))]
    o.extruido("visera", arco + fuera[::-1], .455, .60, m["plastico_osc"], eje="y", bisel=.008)
    o.puntadas("visera_costura", [[(p[0], .462, p[1] - .007) for p in fuera[1:-1]]], m["hilo"], paso=.014)
    o.puntadas("visera_costura_atras", [[(CONDUCTOR_X + .155 * math.cos(a), .604, 1.262 + .082 * math.sin(a))
                                         for a in (PI * i / 16 for i in range(17))]], m["hilo"], paso=.016)
    o.extruido("cuadro_fondo", [(CONDUCTOR_X - .175, 1.20)] + arco[::-1] + [(CONDUCTOR_X + .175, 1.20)],
               .53, .57, m["plastico_osc"], eje="y", bisel=0)
    # guantera
    o.entre("guantera", (.22, .455, .84), (.72, .50, 1.03), m["crema"], .018)
    o.entre("guantera_tirador", (.42, .44, .975), (.52, .46, 1.0), m["cromo"], .008)


def _rejilla(o, m, parte, x, z, ancho=.17, alto=.062, y=.478):
    o.entre(parte + "_marco", (x - ancho / 2, y - .012, z - alto / 2), (x + ancho / 2, y + .03, z + alto / 2),
            m["cromo"], .016)
    o.entre(parte + "_hueco", (x - ancho / 2 + .012, y - .016, z - alto / 2 + .01),
            (x + ancho / 2 - .012, y, z + alto / 2 - .01), m["plastico_osc"], .006)
    for i in range(3):
        o.caja(parte + "_lama", (ancho - .03, .012, .005), (x, y - .018, z - .016 + i * .016), m["plastico"],
               .002, rot=(.3, 0, 0))
    o.cilindro(parte + "_mando", .007, .014, (x, y - .028, z), m["cromo"], rot=(PI / 2, 0, 0), lados=12)


def _relojes(o, m):
    caras_v, caras_c = [], []
    for k, (dx, radio, aguja) in enumerate(((-.079, .068, "aguja_velocidad"), (.079, .068, "aguja_motor"))):
        base = o.vacio(f"reloj_{k}", (CONDUCTOR_X + dx, .505, 1.292), (math.radians(78), 0, 0))
        o.cilindro(f"reloj_{k}_esfera", radio, .012, (0, 0, -.004), m["esfera"], padre=base, lados=40)
        o.tubo(f"reloj_{k}_aro", [(radio * math.cos(a), radio * math.sin(a), .006)
                                  for a in (2 * PI * i / 40 for i in range(40))], .0065, m["cromo"],
               cerrado=True, padre=base)
        for i in range(11):
            a = math.radians(225 - i * 27)
            largo = .016 if i % 2 == 0 else .009
            r0, r1 = radio * .9 - largo, radio * .9
            u = Vector((math.cos(a), math.sin(a), 0))
            v = Vector((-u.y, u.x, 0)) * .0022
            n = len(caras_v)
            mundo = base.location
            giro = base.rotation_euler.to_matrix()
            caras_v += [mundo + giro @ (p + Vector((0, 0, .004))) for p in (u * r0 - v, u * r1 - v, u * r1 + v, u * r0 + v)]
            caras_c.append((n, n + 1, n + 2, n + 3))
        ag = o.vacio(aguja, (0, 0, .009), padre=base)
        ag.rotation_euler.z = math.radians(150 - k * 60)
        o.malla(aguja + "_hoja", [(-.012, -.004, 0), (radio * .78, -.0012, 0), (radio * .78, .0012, 0),
                                  (-.012, .004, 0)], [(0, 1, 2, 3)], m["aguja"], padre=ag)
        o.cilindro(aguja + "_eje", .011, .008, (0, 0, .002), m["cromo"], padre=ag, lados=16)
    o.malla("relojes", caras_v, caras_c, m["relojes"])
    for i, color in enumerate(("led_azul", "led_rojo", "relojes")):
        o.bola("testigo", .006, (CONDUCTOR_X - .03 + i * .03, .50, 1.225), m[color])


def _consola(o, m):
    o.extruido("consola", [(.50, .80), (.44, 1.07), (.60, 1.09), (.62, .80)], -.19, .19, m["plastico"], bisel=.02)
    o.entre("radio", (-.135, .44, .965), (.135, .50, 1.06), m["plastico_osc"], .012)
    o.entre("radio_pantalla", (-.065, .436, .995), (.065, .445, 1.038), m["radio"], .003)
    for i in range(7):
        o.entre("radio_marca", (-.055 + i * .018, .433, 1.0), (-.052 + i * .018, .437, 1.008 + (i % 3) * .004),
                m["plastico_osc"], 0)
    for x in (-.102, .102):
        o.cilindro("radio_perilla", .019, .03, (x, .43, 1.015), m["cromo"], rot=(PI / 2, 0, 0), lados=20)
    for i in range(5):
        o.entre("radio_tecla", (-.062 + i * .027, .43, .972), (-.042 + i * .027, .445, .984), m["cromo"], .003)
    _rejilla(o, m, "rejilla_cd", -.085, 1.128)
    _rejilla(o, m, "rejilla_cr", .10, 1.128)
    _rejilla(o, m, "rejilla_i", -.80, 1.128, .15)
    _rejilla(o, m, "rejilla_d", .80, 1.128, .15)
    # túnel con portavasos y radio de mano
    o.extruido("tunel", [(-1.0, .55), (-1.0, .86), (.30, .90), (.52, 1.0), (.55, .55)], -.14, .14, m["plastico"],
               bisel=.035)
    o.entre("tunel_tapa", (-.12, -.62, .86), (.12, -.18, .93), m["cuero"], .035)
    for y in (.16, .30):
        o.tubo("portavasos", [(.043 * math.cos(a), y + .043 * math.sin(a), .915)
                              for a in (2 * PI * i / 24 for i in range(24))], .007, m["cromo"], cerrado=True)
    o.torno("vaso", [(0, .90), (.033, .90), (.045, 1.045), (0, 1.045)], m["cafe"], pos=(0, .16, 0))
    o.torno("vaso_banda", [(.0385, .945), (.0432, 1.005)], m["cafe_banda"], pos=(0, .16, 0))
    o.torno("vaso_tapa", [(.048, 1.042), (.047, 1.058), (.028, 1.066), (0, 1.066)], m["plastico_osc"], pos=(0, .16, 0))
    o.entre("microfono", (.135, .41, .93), (.20, .455, 1.04), m["plastico_osc"], .02)
    o.entre("microfono_boton", (.198, .418, .975), (.212, .44, 1.01), m["led_rojo"], .004)
    rizo = []
    for i in range(241):
        t = i / 240
        eje = Vector((.17, .44, .93)).lerp(Vector((.12, .43, .86)), t) + Vector((math.sin(PI * t) * .08, 0,
                                                                                  -math.sin(PI * t) * .06))
        a = t * 2 * PI * 26
        rizo.append(eje + Vector((math.cos(a) * .011, math.sin(a) * .011, 0)))
    o.tubo("microfono_cable", rizo, .0035, m["goma"], lados=6)


# -- volante -------------------------------------------------------------------
def _volante(o, m):
    col = o.vacio("columna", CENTRO_VOLANTE, (INCLINA_VOLANTE, 0, 0))
    o.cilindro("columna_tubo", .038, .34, (0, 0, -.21), m["plastico_osc"], padre=col)
    o.entre("columna_funda", (-.075, -.06, -.19), (.075, .045, -.075), m["plastico"], .028, padre=col)
    for s, parte in ((-1, "palanca_i"), (1, "palanca_d")):
        o.tubo(parte, [(s * .05, -.005, -.12), (s * .15, .015, -.10), (s * .21, .02, -.085)], [.014, .011, .013],
               m["plastico_osc"], padre=col)
    vol = o.vacio("volante", padre=col)
    aro = [(RADIO_ARO * math.cos(a), RADIO_ARO * math.sin(a), 0) for a in (2 * PI * i / 72 for i in range(72))]
    o.tubo("volante_aro", aro, .0225, m["aro"], lados=16, cerrado=True, padre=vol)
    costura = []
    for i in range(145):
        a = 2 * PI * i / 144
        r = RADIO_ARO - .0232
        costura.append((r * math.cos(a), r * math.sin(a), .004))
    o.puntadas("volante_costura", [costura], m["hilo"], paso=.0125, largo=.007, grueso=.0017, padre=vol)
    for ang in (180, 0, 270):
        a = math.radians(ang)
        u = Vector((math.cos(a), math.sin(a), 0))
        v = Vector((-u.y, u.x, 0))
        pts = [u * .045 + v * .036, u * .185 + v * .019, u * .185 - v * .019, u * .045 - v * .036]
        o.extruido("volante_radio", [(p.x, p.y) for p in pts], -.014, .008, m["plastico"], eje="z", bisel=.008,
                   padre=vol)
        o.tubo("volante_radio_filete", [u * .07 + Vector((0, 0, .011)), u * .17 + Vector((0, 0, .011))], .0045,
               m["cromo"], padre=vol)
    o.torno("volante_centro", [(.07, -.02), (.068, .016), (.052, .028), (0, .032)], m["plastico_osc"], padre=vol)
    o.tubo("volante_centro_aro", [(.062 * math.cos(a), .062 * math.sin(a), .022)
                                  for a in (2 * PI * i / 40 for i in range(40))], .0045, m["dorado"],
           cerrado=True, padre=vol)
    estrella = []
    for i in range(12):
        a = PI / 2 + i * PI / 6
        r = .048 if i % 2 == 0 else .024
        estrella.append((r * math.cos(a), r * math.sin(a)))
    o.extruido("estrella", estrella, .028, .040, m["dorado"], eje="z", bisel=.003, padre=vol)
    for i in range(6):
        a = PI / 2 + i * PI / 3
        o.bola("estrella_punta", .0065, (.048 * math.cos(a), .048 * math.sin(a), .037), m["dorado"], padre=vol)
    # manos a las diez y diez
    for parte, s in (("mano_I", -1), ("mano_D", 1)):
        o.vacio(parte, (s * RADIO_ARO * math.sin(PI / 3), RADIO_ARO * math.cos(PI / 3), .012), padre=vol)


# -- parabrisas, pilares, techo -------------------------------------------------
def _vidrio_y(u, v):
    """Punto del parabrisas: u de -1 a 1 a lo ancho, v de 0 (base) a 1 (arriba)."""
    ancho = .90 - .10 * v
    x = u * ancho
    y = .93 - .50 * v + .07 * (1 - u * u)
    z = 1.31 + .80 * v + .012 * (1 - u * u)
    return Vector((x, y, z))


def _parabrisas(o, m):
    nu, nv = 24, 10
    verts = [_vidrio_y(-1 + 2 * i / nu, j / nv) for j in range(nv + 1) for i in range(nu + 1)]
    caras = [(j * (nu + 1) + i, j * (nu + 1) + i + 1, (j + 1) * (nu + 1) + i + 1, (j + 1) * (nu + 1) + i)
             for j in range(nv) for i in range(nu)]
    o.malla("parabrisas", verts, caras, m["cristal"], suave=True)
    borde = ([_vidrio_y(-1 + 2 * i / 24, 0) for i in range(25)] + [_vidrio_y(1, j / 10) for j in range(1, 11)]
             + [_vidrio_y(1 - 2 * i / 24, 1) for i in range(1, 25)] + [_vidrio_y(-1, 1 - j / 10) for j in range(1, 10)])
    o.tubo("parabrisas_junta", borde, .017, m["goma"], cerrado=True)
    for s in (-1, 1):
        pilar = [_vidrio_y(s, j / 8) + Vector((s * .048, -.015, 0)) for j in range(-1, 10)]
        o.tubo("pilar_a", pilar, .042, m["techo"], lados=16)
    o.tubo("travesano", [_vidrio_y(-1 + 2 * i / 16, 1) + Vector((0, -.045, .022)) for i in range(17)], .038,
           m["techo"], lados=14)


def _limpias(o, m):
    n = Vector((0, .80, .50)).normalized()
    giro = base_plano(n).to_euler()
    for parte, u, largo in (("limpia_I", -.52, .46), ("limpia_D", .10, .42)):
        eje = o.vacio(parte + "_eje", _vidrio_y(u, .035) + n * .03, giro)
        br = o.vacio(parte, padre=eje)
        br.rotation_euler.z = math.radians(5)
        o.cilindro(parte + "_tuerca", .018, .025, (0, 0, -.008), m["goma"], padre=br, lados=16)
        o.tubo(parte + "_brazo", [(0, 0, .004), (largo * .45, .018, .012), (largo * .7, .01, .006)], .006,
               m["goma"], lados=8, padre=br)
        o.entre(parte + "_escobilla", (largo * .28, -.012, -.01), (largo * 1.04, .012, .008), m["goma"], .006, padre=br)


def _techo(o, m):
    o.extruido("techo", [(-1.93, 2.13), (-1.90, 2.20), (.30, 2.20), (.42, 2.15), (.38, 2.12), (-1.5, 2.135)],
               -.88, .88, m["techo"], bisel=.02)
    for y in (-.12, -.75, -1.35):
        o.tubo("techo_nervio", [(-.86, y, 2.125), (0, y, 2.138), (.86, y, 2.125)], .012, m["techo"])
    for x in (CONDUCTOR_X - .02, .42):
        o.caja("visera_sol", (.42, .19, .022), (x, .26, 2.115), m["crema"], .011, rot=(.06, 0, 0))
        o.puntadas("visera_sol_costura", [[(x - .2, .175, 2.106), (x + .2, .175, 2.106)]], m["hilo"])
    o.entre("consola_techo", (-.11, -.02, 2.085), (.11, .28, 2.14), m["plastico"], .025)
    o.entre("domo", (-.06, .04, 2.078), (.06, .11, 2.09), m["domo"], .006).visible_glossy = False
    for i, color in enumerate(("led_rojo", "led_azul", "cromo", "cromo")):
        o.entre("interruptor", (-.08 + i * .045, .17, 2.072), (-.05 + i * .045, .215, 2.09), m[color], .005)
    for s in (-1, 1):
        o.tubo("agarradera", [(s * .80, -.10, 2.10), (s * .76, -.06, 2.04), (s * .76, .10, 2.04),
                              (s * .80, .14, 2.09)], .016, m["crema"])


def _retrovisor(o, m):
    o.tubo("retrovisor_brazo", [(-.04, .415, 2.105), (-.055, .40, 2.03), (-.065, .385, 1.99)], .011, m["plastico_osc"])
    base = o.vacio("retrovisor", (-.07, .375, 1.975), (math.radians(-6), 0, math.radians(14)))
    o.entre("retrovisor_caja", (-.12, -.008, -.04), (.12, .035, .04), m["plastico_osc"], .026, padre=base)
    o.entre("retrovisor_espejo", (-.107, -.012, -.029), (.107, -.006, .029), m["espejo"], .002, padre=base)
    pino = o.vacio("pinito", (-.025, .372, 1.945))
    o.tubo("pinito_cordel", [(0, 0, 0), (0, 0, -.075)], .0016, m["cordel"], lados=6, padre=pino)
    silueta = [(0, -.07), (.028, -.11), (.014, -.11), (.043, -.152), (.022, -.152), (.058, -.205), (.011, -.205),
               (.011, -.228), (-.011, -.228), (-.011, -.205), (-.058, -.205), (-.022, -.152), (-.043, -.152),
               (-.014, -.11), (-.028, -.11)]
    o.extruido("pinito_arbol", silueta, -.005, .005, m["pino"], eje="y", bisel=.0025, seg=2, padre=pino)
    pino.scale = (.85, .85, .85)
    o.cilindro("pinito_ojal", .006, .012, (0, 0, -.088), m["cordel"], rot=(PI / 2, 0, 0), padre=pino, lados=10)


# -- puertas, costados y cola ---------------------------------------------------
def _costado(o, m, s):
    lado = "i" if s < 0 else "d"
    x0, x1 = s * .93, s * 1.01
    o.entre(f"puerta_{lado}", (x0, -1.93, .55), (x1, .97, 1.36), m["crema"], .02)
    o.entre(f"puerta_{lado}_chapa", (s * 1.0, -1.97, .50), (s * 1.03, 1.0, 1.33), m["blanco"], .015)
    o.entre(f"puerta_{lado}_franja", (s * 1.025, -1.97, .98), (s * 1.04, 1.0, 1.12), m["verde"], .006)
    for y0, y1 in ((-.47, .80), (-1.40, -.62)):
        o.entre(f"panel_{lado}", (s * .895, y0, .80), (s * .93, y1, 1.20), m["cuero"], .016)
        o.puntadas(f"panel_{lado}_costura", [[(s * .892, y0 + .03, z), (s * .892, y1 - .03, z)] for z in (.83, 1.17)],
                   m["hilo"])
        o.entre(f"apoyabrazos_{lado}", (s * .83, y0 + .06, 1.07), (s * .93, y1 - .30, 1.13), m["cuero_osc"], .025)
        o.tubo(f"manija_{lado}", [(s * .89, y1 - .22, 1.17), (s * .865, y1 - .20, 1.19), (s * .865, y1 - .09, 1.19),
                                  (s * .89, y1 - .07, 1.17)], .011, m["cromo"])
    o.tubo(f"repisa_{lado}", [(s * .925, -1.9, 1.368), (s * .925, .92, 1.368)], .019, m["plastico"])
    ventanas = (
        [(.88, 1.39), (.40, 2.055), (-.47, 2.075), (-.47, 1.39)],
        [(-.64, 1.39), (-.64, 2.075), (-1.40, 2.075), (-1.43, 1.39)],
        [(-1.55, 1.39), (-1.55, 2.075), (-1.82, 2.04), (-1.92, 1.39)],
    )
    for i, v in enumerate(ventanas):
        linea = redondeado([(s * (.955 - .11 * (z - 1.39) / .7), y, z) for y, z in v], .09)
        o.tubo(f"ventanilla_{lado}_marco", linea, .019, m["goma"], cerrado=True)
        o.malla(f"ventanilla_{lado}_vidrio", linea, [tuple(range(len(linea)))], m["cristal"])
    for y0, y1, parte in ((-.64, -.47, "pilar_b"), (-1.55, -1.40, "pilar_c")):
        o.extruido(f"{parte}_{lado}", [(s * .99, 1.37), (s * .88, 2.14), (s * .83, 2.14), (s * .93, 1.37)], y0, y1,
                   m["techo"], eje="y", bisel=.025)
    o.tubo(f"marco_techo_{lado}", [(s * .80, .40, 2.11), (s * .84, -.4, 2.13), (s * .84, -1.9, 2.12)], .045,
           m["techo"])
    o.tubo(f"cinturon_{lado}", [(s * .87, -.56, 1.92), (s * .80, -.57, 1.5), (s * .72, -.55, 1.0)], .011, m["goma"])
    # espejo exterior
    o.tubo(f"espejo_ext_{lado}_brazo", [(s * .99, .80, 1.37), (s * 1.10, .78, 1.42)], .022, m["goma"])
    o.entre(f"espejo_ext_{lado}", (s * 1.07, .74, 1.37), (s * 1.23, .83, 1.55), m["blanco"], .035)
    o.entre(f"espejo_ext_{lado}_luna", (s * 1.08, .733, 1.385), (s * 1.22, .742, 1.535), m["espejo"], .008)


def _cola(o, m):
    o.entre("porton", (-.99, -2.03, .55), (.99, -1.93, 1.37), m["crema"], .03)
    o.entre("porton_chapa", (-1.01, -2.07, .50), (1.01, -2.02, 1.33), m["blanco"], .02)
    linea = redondeado([(-.82, -1.96, 1.40), (.82, -1.96, 1.40), (.74, -1.92, 2.07), (-.74, -1.92, 2.07)], .12)
    o.tubo("luneta_marco", linea, .034, m["goma"], cerrado=True)
    o.malla("luneta", linea, [tuple(range(len(linea)))], m["luneta"])
    for s in (-1, 1):
        o.extruido("pilar_d", [(s * .80, 1.37), (s * .73, 2.14), (s * .86, 2.14), (s * .97, 1.37)], -1.97, -1.86,
                   m["techo"], eje="y", bisel=.025)
    o.entre("bandeja", (-.93, -1.94, 1.27), (.93, -1.62, 1.36), m["plastico"], .025)
    for z in (1.78, 1.93):
        o.tubo("barra_separadora", [(-.83, -1.02, z - .42), (.83, -1.02, z - .42)], .012, m["plastico_osc"])
    o.entre("suelo", (-1.0, -2.0, .46), (1.0, .95, .57), m["alfombra"], .01)
    o.entre("pared_fuego", (-.95, .90, .55), (.95, .96, 1.20), m["alfombra"], .02)
    for s in (-.5, -.40, -.32):
        o.entre("pedal", (s - .03, .72, .60), (s + .03, .76, .74), m["goma"], .01)


def _asiento(o, m, x, parte, ancho=.56):
    o.caja(parte + "_base", (ancho - .06, .46, .24), (x, -.24, .71), m["plastico"], .05)
    o.caja(parte + "_cojin", (ancho, .54, .13), (x, -.23, .885), m["cuero"], .055, seg=4)
    resp = o.vacio(parte + "_respaldo", (x, -.47, .93), (math.radians(11), 0, 0))
    o.caja(parte + "_espalda", (ancho - .04, .13, .66), (0, -.02, .33), m["cuero"], .06, seg=4, padre=resp)
    caminos = []
    for s in (-1, 1):
        xa = s * (ancho / 2 - .085)
        o.caja(parte + "_oreja", (.10, .15, .56), (s * (ancho / 2 - .045), .01, .30), m["cuero_osc"], .048, seg=4,
               padre=resp)
        o.caja(parte + "_oreja_base", (.10, .50, .10), (x + s * (ancho / 2 - .02), -.23, .935), m["cuero_osc"],
               .045, seg=4)
        caminos += [[(xa - s * .016, .048, .06), (xa - s * .016, .048, .58)]]
    caminos += [[(-ancho / 2 + .11, .048, z), (ancho / 2 - .11, .048, z)] for z in (.22, .38, .54)]
    o.puntadas(parte + "_costura", caminos, m["hilo"], padre=resp)
    o.puntadas(parte + "_costura_cojin", [[(x + s * (ancho / 2 - .09), -.48, .953), (x + s * (ancho / 2 - .09), .01, .953)]
                                          for s in (-1, 1)], m["hilo"])
    for s in (-.06, .06):
        o.cilindro(parte + "_varilla", .009, .10, (s, -.02, .70), m["cromo"], padre=resp, lados=10)
    o.caja(parte + "_cabecero", (.27, .11, .17), (0, -.02, .79), m["cuero"], .052, seg=4, padre=resp)


def _banca(o, m):
    o.caja("banca_cojin", (1.66, .48, .15), (0, -1.33, .88), m["cuero"], .06, seg=4)
    o.caja("banca_base", (1.62, .42, .26), (0, -1.33, .69), m["plastico"], .04)
    o.caja("banca_espalda", (1.68, .14, .50), (0, -1.62, 1.17), m["cuero"], .065, seg=4, rot=(math.radians(9), 0, 0))
    o.puntadas("banca_costura", [[(x, -1.538, 1.0), (x, -1.578, 1.37)] for x in (-.56, -.28, 0, .28, .56)], m["hilo"])
    for x in (-.55, .55):
        o.caja("banca_cabecero", (.26, .10, .15), (x, -1.68, 1.49), m["cuero_osc"], .045, seg=4)


def _detalles(o, m):
    azar = random.Random(7)
    # caja de rosquillas en el asiento del copiloto, sobre el salpicadero
    z = 1.30
    base = o.vacio("rosquillas", (.17, .66, z), (math.radians(6), 0, math.radians(-12)))
    o.entre("rosquillas_caja", (-.15, -.10, -.005), (.15, .10, .035), m["carton"], .008, padre=base)
    o.entre("rosquillas_fondo", (-.135, -.087, .033), (.135, .087, .038), m["papel"], .002, padre=base)
    o.caja("rosquillas_tapa", (.30, .20, .008), (0, .128, .116), m["carton"], .003, rot=(math.radians(62), 0, 0),
           padre=base)
    for i, x in enumerate((-.078, .062)):
        aro = [(x + .042 * math.cos(a), .042 * math.sin(a), .058) for a in (2 * PI * j / 24 for j in range(24))]
        o.tubo("rosquilla", aro, .024, m["masa"], cerrado=True, padre=base)
        o.tubo("rosquilla_glasa", [(p[0], p[1], p[2] + .009) for p in aro], .0195, m["glasa" if i == 0 else "cuero_osc"],
               cerrado=True, padre=base)
        for _ in range(16):
            a = azar.uniform(0, 2 * PI)
            r = azar.uniform(.032, .052)
            o.caja("chispa", (.010, .0032, .0032), (x + r * math.cos(a), r * math.sin(a), .0855),
                   m[azar.choice(["chispa", "relojes", "pino"])], 0, rot=(0, 0, azar.uniform(0, PI)), padre=base)
    # libreta y bolígrafo
    o.caja("libreta", (.15, .11, .012), (.56, .64, 1.285), m["papel"], .003, rot=(.08, 0, .35))
    o.tubo("boligrafo", [(.52, .62, 1.30), (.62, .67, 1.298)], .005, m["led_azul"])


def _capo(o, m):
    o.extruido("capo", [(.97, 1.04), (.97, 1.235), (1.55, 1.215), (2.05, 1.14), (2.12, .95), (2.12, .75), (1.5, .75)],
               -.92, .92, m["blanco"], bisel=.07, seg=4)
    for x in (-.42, .42):
        o.tubo("capo_nervio", [(x, 1.0, 1.233), (x, 1.55, 1.218), (x, 2.02, 1.145)], .016, m["blanco"])
    o.entre("capo_franja", (-.12, .99, 1.232), (.12, 1.52, 1.243), m["verde"], .004)
    o.entre("parrilla_aire", (-.86, .93, 1.19), (.86, 1.0, 1.245), m["goma"], .012)


def _luces(o):
    o.area("luz_relleno", (0, -.2, 2.04), (0, -.1, 1.0), (.9, 1.3), 5.0, (1.0, .88, .74))
    # sin reflejo: en el parabrisas se veía como un rectángulo flotando en el cielo
    o.punto("luz_salpicadero", (CONDUCTOR_X, .40, 1.34), .35, (1.0, .72, .45), .06).visible_glossy = False


def _camaras(o):
    for parte, (desde, hacia, lente) in CAMARAS.items():
        v = o.vacio(parte, desde, mirar(desde, hacia))
        v.empty_display_type = "CONE"
        v["lente"] = lente


def construir():
    o = Obra(NOMBRE)
    m = _materiales()
    _salpicadero(o, m)
    _relojes(o, m)
    _consola(o, m)
    _volante(o, m)
    _parabrisas(o, m)
    _limpias(o, m)
    _techo(o, m)
    _retrovisor(o, m)
    for s in (-1, 1):
        _costado(o, m, s)
    _cola(o, m)
    _asiento(o, m, CONDUCTOR_X, "asiento_conductor")
    _asiento(o, m, .44, "asiento_copiloto")
    _banca(o, m)
    _detalles(o, m)
    _capo(o, m)
    _luces(o)
    _camaras(o)
    o.vacio("asiento", (CONDUCTOR_X, -.27, .96))
    return o
