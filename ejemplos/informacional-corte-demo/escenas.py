"""«Así se construye un túnel bajo una ciudad»: 12 planos del formato informacional-corte.

Recibe kit_corte desde build_shots. Convención: cara de corte en y = 0 (cámara en y < 0), superficie en z = 0, +x a la derecha.
El mundo es el mismo en casi todos los planos (`mundo`); el plano 3 aísla la tuneladora sobre fondo turquesa.
Dejar esta carpeta como plantilla: cambia el suelo, la máquina y las etiquetas por las de tu tema.
"""
Z_T, R_T, X_FRENTE, X_INI = -19.0, 4.0, 6.0, -22.0


def mundo(kit, shot, tuberias=True, ciudad=True, avance=0.0, coches=False, operarios=(), aislado=False, hora="dia", ancho=44):
    """Terreno cortado + túnel + tuneladora (+ ciudad arriba). Devuelve el dict del terreno."""
    if aislado:
        kit.fondo_aislado()
        kit.luz_dia("estudio")
        t = None
    else:
        kit.fondo_cielo(elevacion=42.0 if hora == "dia" else 13.0, polvo=1.6 if hora == "dia" else 3.2)
        kit.luz_dia("sol" if hora == "dia" else "tarde")
        t = kit.terreno_corte(ancho, 26, 34, "urbano", semilla=4)
        if tuberias:
            kit.excavar(t, -23, 23, -6.7, .9, "ExcavTuberia")
        kit.tunel(t, Z_T, R_T, X_INI, X_FRENTE + .7, -2.5)
        if ciudad:
            kit.avenida()
            kit.ciudad()
            kit.suelo_ciudad()
            kit.nubes(4)
        if tuberias:
            kit.tuberia_larga(-22, 22, -6.7, .9, "agua", u0=0, u1=1)
            kit.tuberia_corte(9.0, -3.3, .32, "gas")
            kit.tuberia_corte(-12.0, -1.5, .26, "cable")
            kit.agua_subterranea(-15, 11, -12.4, -10.0, u0=0, u1=1)
    if not aislado:
        for x in (X_FRENTE - 2.5, -4.0, -12.0):
            kit.foco((x, 3.5, Z_T + R_T - 1.3), 900, "#FFE2B0", .5, "Foco_tunel")
    kit.tuneladora(X_FRENTE, Z_T, R_T, avance=avance, x_ini=X_INI)
    for oficio, x, esc in operarios:
        kit.personas_trabajando(oficio, (x, .6, Z_T - R_T + .74), 1, esc * 1.8)
    if coches and not aislado:
        for cx, cy, col, f in ((-30, 4.6, "#D43F3A", 1), (-26, 9.0, "#2E6FB5", -1), (-14, 4.6, "#F2C500", 1)):
            kit.coche(cx, cy, col, x_fin=cx + 60 * f, sentido=f)
    return t


def plano_1(kit, shot):               # hook: cámara que desciende desde la avenida hasta el corte
    mundo(kit, shot, coches=True)
    kit.camara_explainer("descenso", (0, -28, 9), (0, -29, -3), mira=(0, 4, 1.0), mira_fin=(0, 0, -4), lente=32)


def plano_2(kit, shot):               # general: el corte entero con la máquina en la roca
    mundo(kit, shot, operarios=(("caminar", -9, 1.0), ("senalar", -5, 1.0), ("operar_maquina", 1.2, 1.0)))
    kit.etiqueta("TUNELADORA", (4.0, -.3, -15.4), (-5.5, -2.2, -13.0), u0=.45, u1=1.0, tam=1.5)
    kit.camara_explainer("dolly", (-3, -38, -7.5), (0, -33, -9.0), mira=(0, 0, -11.2), mira_fin=(1.5, 0, -12.6), lente=30)


def plano_3(kit, shot):               # medio: la máquina cortada sobre fondo liso, interior a la vista
    mundo(kit, shot, ciudad=False, operarios=(("operar_maquina", -3.6, 1.0), ("senalar", -1.2, 1.0)))
    kit.etiqueta("CABEZA DE CORTE", (6.3, -.3, -20.5), (2.2, -2.2, -14.2), u0=.2, u1=1.0, tam=.55)
    kit.camara_explainer("dolly", (0.5, -14.5, -18.4), (3.0, -12.0, -18.8), mira=(1.5, 0, -19.0), mira_fin=(3.2, 0, -19.2), lente=34)


def plano_4(kit, shot):               # humus: descenso por la cara, raíces colgando
    mundo(kit, shot, ciudad=False)
    kit.etiqueta("HUMUS · 30 cm", (-2.9, -.4, -3.3), (-2.1, -2.2, -5.2), u0=.3, u1=1.0, acento="#FFD21F", tam=.30)
    kit.camara_explainer("descenso", (-2, -11, -4.3), (-2, -11, -6.6), mira=(-2, 0, -4.4), mira_fin=(-2, 0, -6.7), lente=45)


def plano_5(kit, shot):               # arcilla y la tubería de agua, paneo
    mundo(kit, shot, ciudad=False)
    kit.etiqueta("ARCILLA", (-8, -.4, -8.4), (-5.2, -2.5, -9.4), u0=.1, u1=1.0, tam=.7)
    kit.etiqueta("TUBERÍA DE AGUA", (1.0, -.3, -6.7), (1.5, -2.0, -4.2), u0=.45, u1=1.0, tam=.75)
    kit.camara_explainer("paneo", (-8, -16, -6.6), (6, -16, -7.0), mira=(-8, 0, -6.8), mira_fin=(6, 0, -7.0), lente=40)


def plano_6(kit, shot):               # agua subterránea en la grava
    mundo(kit, shot, ciudad=False)
    kit.etiqueta("AGUA SUBTERRÁNEA", (-3, -.4, -11.2), (-1.0, -2.5, -8.4), u0=.25, u1=1.0, tam=.55)
    kit.camara_explainer("dolly", (-1, -18, -10.9), (0, -14, -11.2), mira=(-1, 0, -11.0), mira_fin=(0, 0, -11.2), lente=38)


def plano_7(kit, shot):               # roca dura: bajada hasta el techo del túnel
    mundo(kit, shot, ciudad=False)
    kit.etiqueta("ROCA DURA", (-3.0, -.4, -13.6), (-1.0, -2.4, -11.4), u0=.2, u1=1.0, tam=.8)
    kit.camara_explainer("descenso", (0, -19, -11.5), (2, -17, -14.6), mira=(0, 0, -12.8), mira_fin=(1.5, 0, -15.6), lente=35)


def plano_8(kit, shot):               # la cabeza gira: el frente de la máquina con los discos de acero contra la roca
    mundo(kit, shot, ciudad=False, avance=.6, operarios=(("senalar", 0.2, 1.0),))
    kit.relleno_fisico("#8F8579", 30, (6.4, 8.4, -2.0, 0.0, -19.0, -15.0), u0=.1, u1=1.0, suelo_z=-22.2)
    kit.etiqueta("DISCOS DE ACERO", (6.4, -.3, -18.2), (6.6, -5.5, -16.4), u0=.2, u1=1.0, tam=.24)
    kit.camara_explainer("dolly", (5.6, -15.0, -21.0), (6.8, -12.0, -20.2), mira=(6.4, 0, -19.0), mira_fin=(6.4, 0, -18.8), lente=34)


def plano_9(kit, shot):               # la cinta saca los escombros: primer plano de la banda y las piedras
    mundo(kit, shot, ciudad=False)
    kit.etiqueta("CINTA", (-0.5, -.3, -19.9), (-0.8, -2.2, -17.9), u0=.1, u1=1.0, tam=.5)
    kit.camara_explainer("paneo", (2.0, -9.0, -18.6), (-3.0, -9.0, -18.6), mira=(2.0, 0, -20.4), mira_fin=(-3.0, 0, -20.4), lente=38)


def plano_10(kit, shot):              # anillos de hormigón y el equipo que los coloca
    mundo(kit, shot, ciudad=False, operarios=(("senalar", -8.2, 1.0), ("operar_maquina", -3.6, 1.0), ("inspeccionar", -9.6, 1.0)))
    kit.dovela(-6.0, Z_T, angulo=70, hacia_dentro=1.7, deriva=.6)
    kit.etiqueta("ANILLOS", (-6.0, -.3, -15.3), (-6.5, -2.2, -13.6), u0=.2, u1=1.0, tam=.5)
    kit.camara_explainer("dolly", (-12.0, -13, -18.2), (-8.5, -11, -18.6), mira=(-6.5, 0, -19.6), mira_fin=(-5.6, 0, -19.8), lente=32)


def plano_11(kit, shot):              # diez metros al día: regla y la máquina que avanza
    mundo(kit, shot, ciudad=True, avance=.9)
    kit.etiqueta("10 m al día", (8.0, -.3, -19.0), (10.5, -2.4, -11.5), u0=.1, u1=1.0, acento="#FFD21F", tam=1.3)
    kit.camara_explainer("paneo", (0, -34, -9), (4, -33, -9.4), mira=(2, 0, -12.0), mira_fin=(5, 0, -12.6), lente=30)


def plano_12(kit, shot):              # remate: arriba nadie se entera (vista aérea al atardecer, otro ángulo y otra luz que el plano 1)
    mundo(kit, shot, coches=True, hora="tarde", ancho=140)
    kit.camara_explainer("grua", (-44, -22, 10), (-30, -40, 24), mira=(-6, 9, 0.5), mira_fin=(0, 11, 1.5), lente=30)


def plano_8b(kit, shot):              # la roca arrancada cae al fondo del frente, vista baja y de lado
    mundo(kit, shot, ciudad=False, avance=.5)
    kit.relleno_fisico("#A39A8C", 26, (6.4, 8.8, 1.0, 3.0, -19.0, -15.5), u0=0.0, u1=1.0, suelo_z=-22.4, semilla=9)
    kit.etiqueta("ROCA NUEVA", (7.2, -.3, -21.0), (11.5, -2.2, -23.0), u0=.15, u1=1.0, tam=.5)
    kit.camara_explainer("dolly", (-1.0, -20.0, -11.0), (3.5, -15.0, -13.5), mira=(5.5, 0, -19.5), mira_fin=(6.0, 0, -20.5), lente=28)


def plano_pieza(kit, shot):           # una dovela de hormigón maciza que baja el erector, de cerca y de lado
    mundo(kit, shot, ciudad=False, operarios=(("senalar", -3.4, 1.0), ("inspeccionar", -4.7, 1.0)))
    kit.dovela(-1.2, Z_T, angulo=75, hacia_dentro=1.7, deriva=.6)
    kit.etiqueta("DOVELA", (-1.2, -.3, -17.4), (-3.4, -2.2, -16.9), u0=.2, u1=1.0, tam=.3)
    kit.camara_explainer("dolly", (-9.5, -7.0, -17.3), (-7.2, -5.2, -17.7), mira=(-1.2, 1.8, -19.5), mira_fin=(-1.2, 1.8, -19.5), lente=32, dof=(10.5, 3.2))


PLANOS = {1: plano_1, 2: plano_2, 3: plano_3, 4: plano_4, 5: plano_5, 6: plano_6, 7: plano_7, 8: plano_8,
          9: plano_8b, 10: plano_9, 11: plano_10, 12: plano_pieza, 13: plano_11, 14: plano_12}
