"""escenas.py — brazo-dormido (low-poly). Una función por plano: plano_N(kit, shot).

Tiempos en fracción del plano (u: 0 = inicio, 1 = final). Los subtítulos van entre el
66 y el 82 % de la altura: el sujeto vive en el 62 % de arriba del cuadro.
"""
import math
import random

import bpy
from mathutils import Matrix

NOCHE = "#2B3A6B"
PARED_NOCHE = "#5B6CB8"
PISO_MADERA = "#7A4E32"
PIEL = "#EBC29A"
PIEL_HEROE = "#E9AE80"
NERVIO = "#FFD23F"
ROJO = "#FF3B3B"
AZUL_VOID = "#52A4DE"
PLACA = "#1B1F3B"


def _cuarto(kit, luz_lampara=True, ventana=True, sombras=True):
    kit.fondo(NOCHE, 1.0)
    kit.piso(PISO_MADERA)
    kit.pared(PARED_NOCHE, y=1.2, alto=5)
    kit.caja("Pared_lado", (0.1, 6, 5), (-2.6, -1.5, 2.5), "#3F4E8C")
    if ventana:
        kit.caja("Ventana", (0.9, 0.05, 0.9), (1.2, 1.14, 1.9), "#0E1838")
        kit.esfera("Luna", 0.18, (1.35, 1.1, 2.05), "#FFF3B0", sub=2, brillo=4.0)
    kit.luces(sol=3.2, relleno=1.3, color_sol="#DCE7FF", color_relleno="#FFD9A8", angulo=(55, 0, 25),
              sombras=sombras)
    if luz_lampara:
        # Solo la luz cálida: el objeto lámpara quedaba recortado en el borde del cuadro.
        kit.foco((-1.75, 0.3, 1.1), "#FFC878", energia=120, radio=0.0, sombra=False)


def _brazo_rojo(kit, heroe, u0=0.0, u1=1.0, latidos=4, lado="R", mano=False):
    """Pinta de rojo brillante el brazo aplastado y lo hace latir (la mano queda color piel)."""
    m = kit.material(ROJO, brillo=1.0, nombre="BrazoRojo")
    partes = [f"ArmUp_{lado}", f"ArmLo_{lado}"] + ([f"Hand_{lado}"] if mano else [])
    for k in partes:
        kit.pintar(heroe.partes[k], m)
    vals, us = [], []
    for i in range(latidos * 2 + 1):
        vals.append(2.6 if i % 2 else 1.2)
        us.append(u0 + (u1 - u0) * i / (latidos * 2))
    kit.brillo_animado(m, vals, us)
    return m


def _flecha_abajo(kit, loc, color="#FFFFFF", tam=1.0):
    """Flecha que empuja hacia abajo (peso)."""
    g = kit.vacio("Flecha", loc)
    kit.emparentar(kit.caja("Flecha_palo", (0.07 * tam, 0.07 * tam, 0.22 * tam),
                            (loc[0], loc[1], loc[2] + 0.16 * tam), color, brillo=1.2), g)
    kit.emparentar(kit.cono("Flecha_punta", 0.14 * tam, 0.18 * tam, loc, color, rot=(180, 0, 0),
                            lados=4, brillo=1.2), g)
    return g


# 1 — Gancho: se quedó dormido sentado en el sofá con la cabeza apoyada en su propio brazo (codo
# en el reposabrazos, la mano bajo la mejilla). De frente, cuerpo entero y unido; el brazo
# aplastado, mano incluida, late en rojo.
def plano_1(kit, shot):
    _cuarto(kit, luz_lampara=True, ventana=False, sombras=False)
    tela, oscura = "#6E9A72", "#557C5A"           # sofá verde: la camiseta azul se separa
    kit.caja("Sofa_asiento", (1.5, 0.75, 0.26), (0.0, 0.05, 0.37), tela)
    kit.caja("Sofa_base", (1.6, 0.8, 0.24), (0.0, 0.05, 0.12), oscura)
    kit.caja("Sofa_respaldo", (1.6, 0.22, 0.62), (0.0, 0.44, 0.78), oscura)
    for x in (-0.8, 0.8):                          # reposabrazos a la altura del codo
        kit.caja("Sofa_brazo", (0.22, 0.8, 0.3), (x, 0.05, 0.53), "#86B48A")
    h = kit.personaje("Hero", piel=PIEL_HEROE)
    h.sentar(alto_cadera=0.55, muslo=0.42)
    h.raiz.location = (-0.46, -0.02, 0.55 - 0.97)
    h.raiz.rotation_euler = (0, math.radians(LADO_1), 0)    # se ladea hacia el reposabrazos
    h.rotar("hombro_R", BRAZO_1[0])                # codo en el reposabrazos...
    h.rotar("codo_R", BRAZO_1[1])                  # ...y el antebrazo sube bajo la mejilla
    h.rotar("hombro_L", (-25, 0, 0))               # la otra mano descansa en el regazo
    h.rotar("codo_L", (-60, 0, 0))
    h.rotar("cabeza", CABEZA_1)                    # la cabeza cae sobre la mano
    h.ojos(0.0)
    for k in ("EyeW_L", "EyeW_R"):
        kit.pintar(h.partes[k], "#2A1A12")
    for k in ("EyeP_L", "EyeP_R"):
        h.partes[k].hide_render = True
    h.boca(0.25)
    m = kit.material("#E3001B", brillo=1.0, nombre="BrazoRojo1")    # rojo intenso, no salmón
    for k in ("ArmUp_R", "ArmLo_R", "Hand_R"):
        kit.pintar(h.partes[k], m)
        h.partes[k].scale = (1.3, 1.3, 1.0)        # brazo más grueso: se lee en el teléfono
    kit.brillo_animado(m, [0.6, 1.8, 0.6, 1.8, 0.6, 1.8, 0.6], [0, 0.17, 0.33, 0.5, 0.67, 0.83, 1.0])
    kit.foco((-1.0, -1.3, 1.4), "#FFE2C0", energia=50, radio=0.0, sombra=False)   # relleno: cara limpia
    kit.zzz((-0.95, -0.15, 1.42), 0.0, 1.0, tam=0.22, brillo=3.0, rot=(90, 0, -35))
    # tres cuartos desde su lado derecho: hombro, codo en el reposabrazos, antebrazo y mano de perfil
    kit.mover_camara((-1.45, -1.55, 1.32), (-1.32, -1.4, 1.3), mira=(-0.5, 0, 0.92),
                     mira_final=(-0.5, 0, 0.93), lente=30)


LADO_1 = 0
BRAZO_1 = ((-40, 0, 25), (-120, 0, 0))
CABEZA_1 = (10, -30, 0)


# 2 — Rayos X: primer plano del brazo en radiografía (hombro arriba a la izquierda, mano abajo
# a la derecha): huesos blancos y la arteria roja por la que siguen corriendo glóbulos grandes.
def _por_tramos(pts, t):
    """Punto a la fracción t (0..1) de una polilínea."""
    largos = [math.dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1)]
    obj = t * sum(largos)
    for i, l in enumerate(largos):
        if obj <= l or i == len(largos) - 1:
            k = min(1.0, obj / l) if l else 0.0
            return tuple(pts[i][j] + (pts[i + 1][j] - pts[i][j]) * k for j in range(3))
        obj -= l


def plano_2(kit, shot):
    kit.fondo("#0A1A33", 1.0)
    kit.luces(sol=1.2, relleno=0.6, sombras=False)
    rx = kit.material("#5FD8FF", brillo=0.7, alfa=0.38, nombre="RayosX")
    borde = kit.material("#9BEBFF", brillo=1.6, alfa=0.55, nombre="RayosX_borde")
    S, E, W = (-0.48, 0.0, 1.78), (-0.1, 0.0, 1.34), (0.16, 0.0, 0.94)
    kit.esfera("Hombro", 0.2, S, rx, sub=2)
    kit.caja("Torso_rx", (0.5, 0.25, 0.9), (-0.8, 0.06, 1.95), rx, rot=(0, -10, 0))
    kit.barra("Brazo_rx", S, E, 0.17, rx, lados=10)
    kit.esfera("Codo_rx", 0.165, E, rx, sub=2)
    kit.barra("Antebrazo_rx", E, W, 0.14, rx, lados=10)
    for nombre, a, b, r in (("Borde_sup", S, E, 0.175), ("Borde_inf", E, W, 0.145)):
        o = kit.barra(nombre, a, b, r, borde, lados=10)
        o.scale = (1.0, 1.0, 0.98)
    kit.mano("Mano_rx", (W[0] + 0.02, 0.0, W[2] + 0.01), escala=1.8, color=rx, rot=(0, 147, 0))
    hueso = kit.material("#E8F4FF", brillo=0.7, nombre="Hueso")
    kit.barra("Humero", (S[0] + 0.04, 0.02, S[2] - 0.05), (E[0] - 0.03, 0.02, E[2] + 0.04), 0.045, hueso, lados=6)
    kit.barra("Radio", (E[0] + 0.03, 0.02, E[2] - 0.04), (W[0] - 0.04, 0.02, W[2] + 0.05), 0.032, hueso, lados=6)
    kit.barra("Cubito", (E[0] - 0.02, 0.04, E[2] - 0.05), (W[0] - 0.09, 0.04, W[2] + 0.04), 0.026, hueso, lados=6)
    ruta = [(S[0] + 0.06, -0.12, S[2] - 0.02), (E[0] + 0.05, -0.12, E[2]), (W[0] + 0.02, -0.12, W[2] + 0.02)]
    kit.tubo("Arteria", ruta, 0.04, ROJO, brillo=2.2)
    for i in range(8):                     # glóbulos grandes que avanzan por la arteria (sin salirse)
        g = kit.esfera(f"Globulo_{i}", 0.05, ruta[0], "#FF4D4D", sub=1, brillo=2.0)
        g.scale = (1.0, 0.6, 1.0)
        t0 = 0.02 + 0.08 * i
        for k in range(5):
            u = k / 4
            pt = _por_tramos(ruta, t0 + 0.34 * u)
            kit.clave(g, "location", (pt[0], -0.16, pt[2]), u, "LINEAR")
    # palomita verde + rótulo: sí llega sangre
    check = kit.vacio("Check", (0.3, -0.3, 1.54))
    a = kit.caja("Check_a", (0.06, 0.03, 0.16), (0.22, -0.3, 1.5), "#3CFF7A", rot=(0, -45, 0), brillo=2.5)
    b = kit.caja("Check_b", (0.06, 0.03, 0.32), (0.35, -0.3, 1.57), "#3CFF7A", rot=(0, 30, 0), brillo=2.5)
    kit.emparentar(a, check)
    kit.emparentar(b, check)
    kit.clave(check, "scale", (0.01, 0.01, 0.01), 0.12)
    kit.clave(check, "scale", (1.25, 1.25, 1.25), 0.3)
    kit.clave(check, "scale", (1.0, 1.0, 1.0), 0.4)
    kit.rotulo("SANGRE", (0.25, -0.32, 1.86), tam=0.17, color="#3CFF7A", fondo="#06301A")
    kit.mover_camara((-0.04, -2.3, 1.08), (-0.04, -2.1, 1.06), mira=(-0.04, 0, 1.0), lente=30)


def _brazo_lateral(kit, z, piel=PIEL):
    """Brazo acostado de lado a lado: codo a la izquierda, mano a la derecha (cabe entero)."""
    kit.cilindro("Brazo", 0.26, 1.7, (-0.5, 0.08, z), piel, rot=(0, 90, 0), lados=10)
    kit.esfera("Codo", 0.27, (-1.35, 0.08, z), piel, sub=1)
    kit.mano("Mano", (0.35, 0.08, z), escala=1.7, color=piel, rot=(0, 90, 0))


def _corte_brazo(kit, peso_z=1.05, rotulo_nervio=True):
    """Brazo acostado de frente a cámara con el nervio amarillo en la piel (3 tramos) y el
    bloque TU PESO (oscuro, contrasta con el fondo) encima."""
    kit.fondo(AZUL_VOID, 1.0)
    kit.luces(sol=2.8, relleno=1.1)
    kit.piso("#F2E6D0", z=-0.2)
    z = 0.25
    _brazo_lateral(kit, z)
    tramos = []
    for nombre, x0, x1 in (("Nervio_izq", -1.4, -0.82), ("Nervio_centro", -0.82, 0.02),
                           ("Nervio_der", 0.02, 0.45)):
        mat = kit.material(NERVIO, brillo=1.4, nombre=nombre)
        t = kit.cilindro(nombre, 0.08, x1 - x0, ((x0 + x1) / 2, -0.16, z), mat, rot=(0, 90, 0), lados=8)
        tramos.append(t)
    extra = ()
    if rotulo_nervio:
        nervio = kit.rotulo("NERVIO", (0.24, -0.45, 1.08), tam=0.16, color=NERVIO, fondo=PLACA)
        palo = kit.caja("Flecha_palo", (0.03, 0.03, 0.4), (0.28, -0.35, 0.7), NERVIO, brillo=1.0)
        punta = kit.cono("Flecha_nervio", 0.07, 0.16, (0.28, -0.35, 0.42), NERVIO, rot=(180, 0, 0), lados=4,
                         brillo=1.0)
        extra = (nervio, palo, punta)
    peso = kit.vacio("PesoGrupo", (-0.4, 0, peso_z))
    kit.emparentar(kit.caja("Peso", (0.9, 0.7, 0.75), (-0.4, 0, peso_z), "#2B2F3A"), peso)
    kit.emparentar(kit.rotulo("TU PESO", (-0.4, -0.42, peso_z), tam=0.25, color="#FFFFFF", fondo="#14161C",
                              brillo=1.0, margen=0.12), peso)
    return tramos, peso, extra


def _camara_corte(kit):
    # de frente y un poco alta: los rótulos miran a cámara; el antebrazo y la mano enteros
    return kit.mover_camara((-0.2, -2.7, 0.95), (-0.2, -2.55, 0.9), mira=(-0.2, 0, 0.32), lente=30)


# Brazo acostado en la cama, en diagonal (codo arriba a la izquierda, mano abajo a la derecha),
# visto desde arriba y de frente. Tres tramos (brazo y nervio): el del medio es el que aplasta
# el peso. Lo comparten los planos 3 y 4 (mismo brazo, mismo peso).
CODO = (-0.6, 0.3)
MUNECA = (0.35, -0.1)
R_BRAZO = 0.17
SABANA = "#9DB8E8"
PESO_COLOR = "#30343F"
PITCH = 55           # grados que la cámara mira hacia abajo en los planos 3 y 4


Z_NERVIO = R_BRAZO * 1.35


def _lado(p, k=0.9):
    """Desplaza un punto hacia el costado del brazo que mira a cámara (-Y)."""
    dx, dy = MUNECA[0] - CODO[0], MUNECA[1] - CODO[1]
    n = math.hypot(dx, dy)
    nx, ny = dy / n, -dx / n            # perpendicular hacia -Y
    if ny > 0:
        nx, ny = -nx, -ny
    return (p[0] + nx * R_BRAZO * k, p[1] + ny * R_BRAZO * k, p[2])


def _punto(t, z=0.0):
    return (CODO[0] + (MUNECA[0] - CODO[0]) * t, CODO[1] + (MUNECA[1] - CODO[1]) * t, z)


def _cama_brazo(kit):
    kit.fondo(NOCHE, 1.0)
    kit.luces(sol=2.6, relleno=1.5, color_sol="#FFF4E0", color_relleno="#DDE8FF", angulo=(30, 0, 20))
    kit.caja("Sabana", (6, 6, 0.1), (0, 0.5, -0.05), SABANA)
    piel = kit.material(PIEL, brillo=0.12, nombre="PielBrazo")
    tramos, nervios = [], []
    for nombre, t0, t1 in (("izq", 0.0, 0.3), ("centro", 0.3, 0.72), ("der", 0.72, 1.0)):
        tramos.append(kit.barra(f"Brazo_{nombre}", _punto(t0, R_BRAZO), _punto(t1, R_BRAZO), R_BRAZO, piel,
                                lados=12))
        mat = kit.material(NERVIO, brillo=1.6, nombre=f"Nervio_{nombre}")
        nervios.append(kit.barra(f"Nervio_{nombre}", _lado(_punto(t0, Z_NERVIO)), _lado(_punto(t1, Z_NERVIO)),
                                 0.065, mat, lados=8))
    kit.esfera("Codo", R_BRAZO * 1.02, _punto(0.0, R_BRAZO), piel, sub=2)
    ang = math.degrees(math.atan2(MUNECA[1] - CODO[1], MUNECA[0] - CODO[0]))
    kit.mano("Mano", _punto(1.0, R_BRAZO * 0.55), escala=1.9, color=piel, rot=(90, 0, ang + 90))
    return tramos, nervios


def _peso(kit, z):
    """Bloque TU PESO sobre el tramo del medio; el rótulo va pintado en la cara de arriba."""
    cx, cy, _ = _punto(0.51)
    g = kit.vacio("PesoGrupo", (cx, cy, z))
    kit.emparentar(kit.caja("Peso", (0.68, 0.3, 0.44), (cx, cy + 0.04, z), PESO_COLOR), g)
    kit.emparentar(kit.texto("TU PESO", (cx, cy + 0.04, z + 0.222), tam=0.19, color="#FFFFFF", rot=(0, 0, 0),
                             brillo=0.8), g)
    return g


def _aplastar(kit, tramo, nervio, u0, u1, color=ROJO):
    """El tramo del medio se aplasta (baja y se ensancha) y su nervio se achata y se pone rojo."""
    loc = tuple(tramo.location)
    kit.clave(tramo, "scale", (1, 1, 1), u0)
    kit.clave(tramo, "scale", (1.25, 0.5, 1), u1)          # eje local Y = vertical en este brazo
    kit.clave(tramo, "location", loc, u0)
    kit.clave(tramo, "location", (loc[0], loc[1], R_BRAZO * 0.5), u1)
    loc = tuple(nervio.location)
    kit.clave(nervio, "scale", (1, 1, 1), u0)
    kit.clave(nervio, "scale", (1.6, 0.45, 1), u1)
    kit.clave(nervio, "location", loc, u0)
    kit.clave(nervio, "location", (loc[0], loc[1], R_BRAZO * 0.62), u1)
    m = nervio.data.materials[0]
    kit.color_animado(m, [NERVIO, NERVIO, color], [0.0, u0, u1])
    kit.brillo_animado(m, [1.6, 1.6, 4.0], [0.0, u0, u1])


def _camara_cama(kit, dist0, dist1, objetivo=(-0.1, 0.05, 0.25), lente=30, giro=0.0):
    """Desde arriba (PITCH grados). giro = grados alrededor del eje vertical: con 30 el brazo
    queda en diagonal y llena más alto del cuadro vertical."""
    p, g = math.radians(PITCH), math.radians(giro)
    d = (-math.sin(g) * math.cos(p), math.cos(g) * math.cos(p), -math.sin(p))
    pos = lambda k: tuple(objetivo[i] - d[i] * k for i in range(3))
    return kit.camara_libre(pos(dist0), pos(dist1), rot=(90 - PITCH, 0, giro), lente=lente)


# 3 — Con tu peso aplastas un nervio: el bloque cae sobre el brazo, el tramo del medio se
# aplasta y el nervio se pone rojo.
def plano_3(kit, shot):
    tramos, nervios = _cama_brazo(kit)
    peso = _peso(kit, 0.0)
    z_apoyo = R_BRAZO + 0.22
    kit.clave(peso, "location", (peso.location[0], peso.location[1], 2.6), 0.0)
    kit.clave(peso, "location", (peso.location[0], peso.location[1], z_apoyo + 0.02), 0.3, "LINEAR")
    kit.clave(peso, "location", (peso.location[0], peso.location[1], z_apoyo), 0.42)
    _aplastar(kit, tramos[1], nervios[1], 0.3, 0.42, color="#FF9A1F")
    # cartel abajo a la izquierda del brazo (fuera del peso), con flecha al tramo amarillo visible
    nx, ny, nz = _lado(_punto(0.76, Z_NERVIO))
    lx, ly, lz = nx - 0.1, ny - 0.62, 0.36
    kit.rotulo("NERVIO", (lx, ly, lz), tam=0.2, color=NERVIO, fondo=PLACA, rot=(90 - PITCH, 0, 25))
    punta = (nx - 0.03, ny - 0.06, nz + 0.02)
    kit.barra("Flecha_nervio_palo", (lx + 0.2, ly + 0.08, lz + 0.12), punta, 0.022, NERVIO, brillo=1.2)
    px, py, _ = _punto(0.51)
    for i in range(8):                            # destello rojo donde el peso pisa el nervio
        ang = math.radians(i * 45)
        d = kit.caja(f"Destello_{i}", (0.03, 0.03, 0.16), (px + 0.5 * math.cos(ang), py - 0.12, 0.16 + 0.3 * math.sin(ang)),
                     ROJO, brillo=4.0, rot=(0, 90 - i * 45, 0))
        kit.visible(d, 0.42)
    m = kit.caja("Manta_borde", (2.6, 1.0, 0.3), (0.5, -1.6, 0.15), "#E8743B", rot=(0, 0, 25))
    m.modifiers.new("Bevel", "BEVEL").width = 0.1
    for o in bpy.data.objects:                    # lo que flota no deja sombras sueltas en la sábana
        if o.name.startswith(("Rotulo", "Texto", "Flecha", "Destello")):
            o.visible_shadow = False
    cam = _camara_cama(kit, 2.25, 2.12, objetivo=(0.13, -0.36, 0.15), giro=25)
    kit.temblor(cam, 0.05, 0.3, 0.5)


# 4 — Le cortas el oxígeno y deja de mandar señales al cerebro. El mismo brazo y el mismo peso
# del plano 3, con la cámara más atrás: las señales salen de la mano, se frenan contra el peso;
# el nervio sigue hasta el cerebro (arriba) pero ya va gris y el cerebro se apaga.
def plano_4(kit, shot):
    tramos, nervios = _cama_brazo(kit)
    for o in tramos[1:2]:
        o.scale = (1.25, 0.5, 1)
        o.location.z = R_BRAZO * 0.5
    nervios[1].scale = (1.6, 0.45, 1)
    nervios[1].location.z = R_BRAZO * 0.62
    kit.pintar(nervios[1], ROJO, brillo=3.0)
    muerto = kit.material("#8A909C", nombre="NervioMuerto")
    kit.pintar(nervios[0], muerto)
    _peso(kit, R_BRAZO + 0.22)
    # el nervio sube del codo al cerebro, ya apagado
    ex, ey, _ = _punto(0.0)
    kit.tubo("Nervio_al_cerebro", [(ex, ey, 2 * R_BRAZO), (ex - 0.12, ey + 0.1, 0.6), (ex - 0.1, ey + 0.4, 1.0),
                                   (-0.12, 0.92, 1.1)], 0.045, "#8A909C")
    # cerebro de perfil (silueta clásica): lóbulo grande, cerebelo y tronco; rosa que se apaga
    mc = kit.material("#FF8FB1", brillo=1.0, nombre="Cerebro")
    cz, cy = 1.32, 0.95
    cerebro = kit.vacio("Cerebro_grupo", (0.0, cy, cz))
    piezas = [kit.esfera("Cerebro_lobulo", 0.3, (0.0, cy, cz), mc, sub=2),
              kit.esfera("Cerebro_cerebelo", 0.13, (0.26, cy, cz - 0.17), mc, sub=2),
              kit.barra("Cerebro_tronco", (0.14, cy, cz - 0.16), (0.1, cy, cz - 0.36), 0.06, mc, lados=6)]
    piezas[0].scale = (1.35, 0.9, 0.95)
    piezas[1].scale = (1.3, 0.9, 0.8)
    for j, (dz, amp) in enumerate(((0.16, 0.04), (0.03, 0.045), (-0.1, 0.035))):   # surcos ondulados
        largo = 0.34 - abs(dz) * 0.6
        pts = [(-largo + 2 * largo * k / 6, cy - 0.29, cz + dz + (amp if k % 2 else -amp)) for k in range(7)]
        piezas.append(kit.tubo(f"Pliegue_cerebro_{j}", pts, 0.018, "#B0587E", brillo=0.6))
    piezas.append(kit.tubo("Pliegue_cerebro_cisura", [(-0.12, cy - 0.27, cz - 0.15), (0.05, cy - 0.29, cz - 0.04),
                                                      (0.22, cy - 0.26, cz + 0.02)], 0.02, "#B0587E", brillo=0.6))
    for o in piezas:
        o.visible_shadow = False
        kit.emparentar(o, cerebro)
    cerebro.rotation_euler = (math.radians(-(90 - PITCH)), 0, 0)   # la cara lateral mira a la cámara
    kit.color_animado(mc, ["#FF8FB1", "#FF8FB1", "#9A9AA6"], [0.0, 0.3, 0.75])
    kit.brillo_animado(mc, [1.2, 1.2, 0.1], [0.0, 0.3, 0.75])
    kit.rotulo("CEREBRO", (-0.5, cy - 0.4, cz + 0.36), tam=0.17, color="#FFFFFF", fondo=PLACA,
               rot=(90 - PITCH, 0, 0))
    # X grande sobre el camino cortado
    x = kit.texto("X", (ex - 0.1, ey + 0.1, 0.9), tam=0.4, color=ROJO, brillo=3.0, rot=(90 - PITCH, 0, 0))
    kit.visible(x, 0.12)
    kit.parpadeo(x, 0.12, 1.0, veces=4, a=1.0, b=1.2)
    # O2 tachado, a la derecha del peso (sin pisarlo)
    o2x, o2y, o2z = 0.7, 0.3, 0.85
    kit.esfera("O2_bola", 0.21, (o2x, o2y, o2z), "#1F7FCC", sub=2, brillo=0.5).visible_shadow = False
    kit.texto("O2", (o2x, o2y - 0.2, o2z + 0.15), tam=0.24, color="#FFFFFF", brillo=1.2,
              rot=(90 - PITCH, 0, 0))
    tacha = kit.caja("O2_tacha", (0.5, 0.02, 0.03), (o2x, o2y - 0.12, o2z + 0.21), ROJO, brillo=3.0,
                     rot=(90 - PITCH, -40, 0))                # detrás de las letras: el O2 se sigue leyendo
    kit.visible(tacha, 0.2)
    # señales: salen de la mano y se amontonan contra el peso
    for i in range(5):
        p = kit.esfera(f"Senal_{i}", 0.075, _punto(1.0, 0.4), "#FFE34A", sub=1, brillo=5.0)
        a = 0.02 + i * 0.1
        tope = 0.75 + 0.05 * i
        kit.clave(p, "location", _lado(_punto(1.02, Z_NERVIO + 0.05)), a, "LINEAR")
        kit.clave(p, "location", _lado(_punto(tope, Z_NERVIO + 0.05)), a + 0.12 + 0.03 * i, "LINEAR")
        kit.clave(p, "scale", (0.01, 0.01, 0.01), max(0.0, a - 0.01), "CONSTANT")
        kit.clave(p, "scale", (1, 1, 1), a, "CONSTANT")
    for o in bpy.data.objects:                    # lo que flota no ensucia la sábana con sombras
        if o.name.startswith(("Pliegue_cerebro", "Nervio_al", "Cerebro", "Texto", "Rotulo", "O2", "Senal")):
            o.visible_shadow = False
    _camara_cama(kit, 3.4, 3.25, objetivo=(0.05, 0.22, 0.3))


# 5 — Lo sientes muerto, como si no fuera tuyo. De pie junto a la cama, a tres cuartos desde el
# lado sano: el brazo sano entero (hombro, codo, mano) sostiene por debajo el brazo derecho, pálido,
# hasta ponerlo horizontal; la mano muerta cuelga floja. Lo suelta y el brazo cae como un péndulo.
def plano_5(kit, shot):
    _cuarto(kit, ventana=False, sombras=False)
    kit.caja("Cama_marco", (2.3, 1.2, 0.35), (0.75, 0.45, 0.175), "#8B5A3C")
    kit.caja("Cama_colchon", (2.2, 1.14, 0.25), (0.75, 0.45, 0.475), "#E8D9B5")
    h = kit.personaje("Hero", piel=PIEL_HEROE)
    muerto = kit.material("#C9AEA6", brillo=0.05, nombre="BrazoMuerto")   # piel apagada, gris rosado
    for k in ("ArmUp_R", "ArmLo_R", "Hand_R"):
        h.partes[k].hide_render = True
    # brazo a medida, más grueso, con muñeca (la mano cae floja)
    x = -0.235
    camisa = h.partes["Torso"].data.materials[0]
    kit.emparentar(kit.esfera("Muerto_hombro", 0.085, (x, 0, 1.3), muerto, sub=1), h.hombro_R)
    kit.emparentar(kit.barra("Muerto_manga", (x, 0, 1.36), (x, 0, 1.17), 0.09, camisa, lados=8),
                   h.hombro_R)                                # manga azul: es SU brazo
    kit.emparentar(kit.barra("Muerto_sup", (x, 0, 1.31), (x, 0, 1.03), 0.07, muerto, lados=8), h.hombro_R)
    kit.emparentar(kit.esfera("Muerto_codo", 0.08, (x, 0, 1.04), muerto, sub=1), h.codo_R)
    kit.emparentar(kit.barra("Muerto_ante", (x, 0, 1.04), (x, 0, 0.77), 0.062, muerto, lados=8), h.codo_R)
    muneca = kit.vacio("Muneca_R", (x, 0, 0.77))
    kit.emparentar(muneca, h.codo_R)
    mano = kit.mano("Muerta_mano", (x, 0, 0.79), escala=1.1, color=muerto, rot=(180, 0, 90))   # palma hacia la cámara
    kit.emparentar(mano, muneca)
    h.raiz.rotation_euler = (0, 0, math.radians(-60))     # tres cuartos: el brazo sano del lado de cámara
    h.raiz.location = (0.3, -0.45, 0)
    for u, hom in [(0.0, 0), (0.14, 0), (0.3, -88), (0.47, -90), (0.5, -90), (0.58, 12), (0.66, -16),
                   (0.74, 9), (0.82, -5), (0.9, 3), (1.0, 0)]:
        h.rotar("hombro_R", (hom, 0, 0), u=u, interp="LINEAR" if 0.5 <= u <= 0.58 else "BEZIER")
    for u, ang in [(0.0, 0), (0.14, 0), (0.3, 85), (0.5, 88), (0.58, 0), (1.0, 0)]:
        kit.clave(muneca, "rotation_euler", (math.radians(ang), 0, 0), u)   # la mano cuelga floja
    for u, hom, gz, codo in [(0.0, 0, 0, 0), (0.14, -40, -20, -20), (0.3, -74, -44, -6), (0.5, -74, -44, -6),
                             (0.62, -45, -20, -20), (1.0, -10, 0, -10)]:
        h.rotar("hombro_L", (hom, 0, gz), u=u)        # la mano sana sostiene el antebrazo muerto por debajo
        h.rotar("codo_L", (codo, 0, 0), u=u)
    h.rotar("cabeza", (8, 0, 50), u=0.0)               # la cara mira a la cámara y al brazo
    h.rotar("cabeza", (16, 0, 45), u=0.45)
    h.rotar("cabeza", (18, 0, 45), u=0.7)
    h.ojos(1.15)
    for k in ("EyeW_L", "EyeW_R", "EyeP_L", "EyeP_R"):  # ojos planos: con la cabeza girada no
        h.partes[k].scale[1] = 0.3                     # sobresalen de la cara como gafas
    h.boca(0.45)
    kit.mover_camara((0.1, -2.6, 1.45), (0.1, -2.45, 1.44), mira=(0.1, -0.45, 1.3), lente=35)


# 6 — Te mueves: el peso sale volando (inclinado, con líneas de velocidad) y el nervio se
# despierta de golpe: el tramo aplastado recupera su forma y brilla con un destello.
# Mismo brazo y cama de los planos 3 y 4; la cámara más baja y de lado.
def plano_6(kit, shot):
    tramos, nervios = _cama_brazo(kit)
    z_apoyo = R_BRAZO + 0.22
    peso = _peso(kit, z_apoyo)
    px, py, _ = _punto(0.51)
    for i, dx in enumerate((-0.18, 0.0, 0.18)):          # estelas debajo del peso mientras sube
        e = kit.caja(f"Estela_{i}", (0.035, 0.035, 0.5), (px + dx, py - 0.05, z_apoyo - 0.55), "#FFFFFF", brillo=2.0)
        kit.emparentar(e, peso)
        kit.visible(e, 0.12, 0.7)
    kit.clave(peso, "location", (px, py, z_apoyo), 0.0)
    kit.clave(peso, "location", (px, py, z_apoyo), 0.1)
    kit.clave(peso, "location", (px - 0.1, py + 0.1, 1.0), 0.32)
    kit.clave(peso, "location", (px - 0.6, py + 0.5, 3.6), 0.8)
    kit.clave(peso, "rotation_euler", (0, 0, 0), 0.1)
    kit.clave(peso, "rotation_euler", (math.radians(18), math.radians(-32), math.radians(10)), 0.6)
    t, n = tramos[1], nervios[1]
    for o, z_plano in ((t, R_BRAZO * 0.5), (n, R_BRAZO * 0.62)):
        z_ok = R_BRAZO if o is t else Z_NERVIO
        kit.clave(o, "scale", (1.25, 0.5, 1) if o is t else (1.6, 0.45, 1), 0.1)
        kit.clave(o, "scale", (0.9, 1.25, 1), 0.28)      # rebota
        kit.clave(o, "scale", (1, 1, 1), 0.45)
        kit.clave(o, "location", (o.location[0], o.location[1], z_plano), 0.1)
        kit.clave(o, "location", (o.location[0], o.location[1], z_ok), 0.28)
    for nv in nervios:
        m = nv.data.materials[0]
        kit.color_animado(m, [ROJO if nv is n else NERVIO, "#FFF27A", NERVIO], [0.1, 0.3, 0.7])
        kit.brillo_animado(m, [1.6, 3.6, 2.6], [0.1, 0.3, 0.7])
    # destello radial alrededor del punto que se libera, en el plano que mira a la cámara
    for i in range(10):
        ang = math.radians(i * 36 + 10)
        r = kit.caja(f"Rayo_{i}", (0.035, 0.035, 0.22), (px + 0.42 * math.cos(ang), py - 0.05,
                                                        2 * R_BRAZO + 0.15 + 0.3 * math.sin(ang)),
                     "#FFF06A", brillo=4.0, rot=(0, 90 - math.degrees(ang), 0))
        # kit.caja usa la escala como tamaño: las claves van en metros, no en factores
        kit.clave(r, "scale", (0.0001, 0.0001, 0.0001), 0.2)
        kit.clave(r, "scale", (0.035, 0.035, 0.22), 0.3)
        kit.clave(r, "scale", (0.035, 0.035, 0.3), 0.6)
        kit.clave(r, "scale", (0.0001, 0.0001, 0.0001), 0.9)
    p = math.radians(38)
    obj = (0.05, 0.2, 0.25)
    d = (math.cos(p), -math.sin(p))
    cam = kit.camara_libre((obj[0], obj[1] - d[0] * 3.0, obj[2] - d[1] * 3.0),
                           (obj[0], obj[1] - d[0] * 2.8, obj[2] - d[1] * 2.8), rot=(90 - 38, 0, 0), lente=30)
    kit.temblor(cam, 0.06, 0.28, 0.6)


# 7 — Dispara señales solo, sin que nada lo toque: rayos que salen del nervio al aire vacío.
def plano_7(kit, shot):
    kit.fondo("#13234A", 1.0)
    kit.luces(sol=2.6, relleno=1.2)
    z = 1.6
    _brazo_lateral(kit, z)
    mn = kit.material(NERVIO, brillo=2.5, nombre="Nervio7")
    kit.cilindro("Nervio", 0.07, 1.85, (-0.47, -0.14, z), mn, rot=(0, 90, 0), lados=8)
    kit.brillo_animado(mn, [2.0, 4.5, 2.0, 4.5, 2.0, 4.5, 2.0], [0, 0.17, 0.33, 0.5, 0.67, 0.83, 1.0])
    rnd = random.Random(7)
    for i in range(40):
        x = rnd.uniform(-1.0, 0.35)
        lado = 1 if i % 5 else -1            # casi todas suben: abajo van los subtítulos
        pts, px, pz = [], 0.0, 0.0
        for k in range(4 if lado > 0 else 2):     # los de abajo, cortos: no llegan a los subtítulos
            pts.append((px, 0.0, pz))
            px += rnd.uniform(-0.09, 0.09) + (0.07 if k % 2 else -0.07)
            pz += lado * rnd.uniform(0.13, 0.2)
        rayo = kit.tubo(f"Rayo_{i}", pts, 0.026, rnd.choice(["#FFF26B", "#FFFFFF", "#FFB13B"]), brillo=5.0)
        rayo.location = (x, -0.24, z + lado * 0.1)
        t0 = rnd.uniform(0.0, 0.8)
        kit.clave(rayo, "scale", (0.01, 0.01, 0.01), max(0.0, t0 - 0.01), "CONSTANT")
        kit.clave(rayo, "scale", (1, 1, 1), t0 + 0.05, "LINEAR")
        kit.clave(rayo, "scale", (1.25, 1.25, 1.25), t0 + 0.2, "LINEAR")
        kit.clave(rayo, "scale", (0.01, 0.01, 0.01), t0 + 0.26, "LINEAR")
    kit.mover_camara((-0.12, -2.62, 1.95), (0.02, -2.48, 1.9), mira=(-0.1, 0, 1.62),
                     mira_final=(0.02, 0, 1.62), lente=30)


# 8 — Ese disparo es el hormigueo. Plano medio: el brazo rojo estirado, cubierto de hormigas
# grandes (con patas) que lo recorren y chispas; cara de susto con la boca abierta.
def plano_8(kit, shot):
    kit.fondo(AZUL_VOID, 1.0)
    kit.luces(sol=2.8, relleno=1.0, sombras=False)
    kit.piso("#F2E6D0")
    h = kit.personaje("Hero", piel=PIEL_HEROE, loc=(0.2, 0, 0), rot=(0, 0, 35))
    h.rotar("hombro_R", (0, 80, 0))                 # brazo derecho estirado de lado
    h.rotar("codo_R", (0, 0, 0))
    h.rotar("hombro_L", (0, -10, 0), u=0.0)        # el otro brazo tiembla, pegado al cuerpo
    h.rotar("hombro_L", (0, -16, 0), u=0.5)
    h.rotar("hombro_L", (0, -10, 0), u=1.0)
    h.ojos(1.4)
    kit.pintar(h.partes["Mouth"], "#3A1010")
    h.boca(0.3, u=0.0)
    h.boca(1.0, u=0.2)
    h.rotar("cabeza", (0, -14, 0), u=0.0)          # mira su brazo
    h.rotar("cabeza", (0, -20, 0), u=1.0)
    _brazo_rojo(kit, h, 0.0, 1.0, latidos=5)
    # hormigas: cabeza, tórax y abdomen + 6 patas, caminando hacia la mano
    for i in range(4):
        hormiga = kit.vacio(f"Hormiga_{i}", (0, 0, 0))
        for j, (dz, r) in enumerate(((-0.055, 0.045), (0.0, 0.032), (0.05, 0.04))):
            kit.emparentar(kit.esfera(f"H{i}_{j}", r, (0, 0, dz), "#111111", sub=1), hormiga)
        for j, dz in enumerate((-0.03, 0.0, 0.03)):
            kit.emparentar(kit.caja(f"H{i}_pata{j}", (0.13, 0.012, 0.012), (0, 0, dz), "#111111",
                                    rot=(0, 20 * (j - 1), 0)), hormiga)
        hormiga.parent = h.hombro_R
        z0 = -0.08 - 0.14 * i
        kit.clave(hormiga, "location", (0.0, -0.08, z0), 0.0, "LINEAR")
        kit.clave(hormiga, "location", (0.0, -0.08, z0 - 0.08), 1.0, "LINEAR")
    rnd = random.Random(8)
    for i in range(30):                             # chispas del nervio alrededor del brazo
        x = -0.1 - rnd.uniform(0.0, 0.55)
        z = 1.25 + rnd.choice((-1, 1)) * rnd.uniform(0.1, 0.22)
        c = kit.caja(f"Chispa_{i}", (0.022, 0.022, rnd.uniform(0.06, 0.12)), (x, -0.25, z), "#FFE34A",
                     brillo=4.0, rot=(0, rnd.uniform(-70, 70), 0))
        t0 = rnd.uniform(0.0, 0.8)
        kit.visible(c, t0, min(1.0, t0 + 0.2))
    kit.mover_camara((-0.08, -2.3, 1.4), (-0.08, -2.12, 1.4), mira=(-0.1, 0, 1.2), lente=30)


# 9 — Remate: dormido sentado en una silla, de frente, con el brazo izquierdo colgando POR
# ENCIMA del respaldo (la axila contra el borde) y latiendo en rojo. En la pared, el
# calendario pasa semanas: se arranca la hoja (con el número viejo) y aparece el siguiente.
def plano_9(kit, shot):
    _cuarto(kit, luz_lampara=False, ventana=False, sombras=False)
    kit.foco((0.9, -1.2, 2.2), "#FFC878", energia=80, radio=0.0, sombra=False)
    kit.caja("Alfombra", (1.7, 1.5, 0.012), (0.05, -0.15, 0.006), "#C0504D")
    madera, oscura = "#9B6B45", "#6E4428"
    kit.caja("Asiento", (0.62, 0.6, 0.07), (0, 0.02, 0.5), madera)
    for (x, y) in ((-0.27, -0.25), (0.27, -0.25), (-0.27, 0.29), (0.27, 0.29)):
        kit.caja("Pata", (0.06, 0.06, 0.5), (x, y, 0.25), oscura)
    for x in (-0.27, 0.27):
        kit.caja("Respaldo_palo", (0.06, 0.06, 0.45), (x, 0.3, 0.75), oscura)
    kit.caja("Respaldo", (0.66, 0.07, 0.12), (0, 0.3, 0.92), madera)
    h = kit.personaje("Hero", piel=PIEL_HEROE)
    h.sentar(alto_cadera=0.55, muslo=0.42)
    h.raiz.location = (0, 0.02, 0.55 - 0.97)
    h.rotar("hombro_R", (-22, 0, 0))            # este descansa en el muslo
    h.rotar("codo_R", (-62, 0, 0))
    h.rotar("hombro_L", (118, 0, -45), u=0.0)     # por encima del respaldo...
    h.rotar("hombro_L", (114, 0, -45), u=0.5)
    h.rotar("hombro_L", (118, 0, -45), u=1.0)
    h.rotar("codo_L", (-98, 0, 0))              # ...y el antebrazo cuelga muerto por detrás
    h.rotar("cabeza", (16, 22, 0))              # cabeza caída hacia el hombro
    h.ojos(0.0)
    for k in ("EyeW_L", "EyeW_R"):
        kit.pintar(h.partes[k], "#2A1A12")
    for k in ("EyeP_L", "EyeP_R"):
        h.partes[k].hide_render = True
    h.boca(0.25)
    m = _brazo_rojo(kit, h, 0.0, 1.0, latidos=3, lado="L", mano=True)
    kit.brillo_animado(m, [2.2, 4.0, 2.2, 4.0, 2.2, 4.0, 2.2], [0, 0.17, 0.33, 0.5, 0.67, 0.83, 1.0])
    kit.zzz((0.25, -0.3, 1.55), 0.0, 0.9, tam=0.15, brillo=3.0, rot=(90, 0, 20))
    # calendario en la pared, arriba a la izquierda del personaje
    cx, cy, cz = -0.55, 1.14, 2.02
    kit.caja("Calendario", (0.78, 0.05, 0.74), (cx, cy, cz), "#FFFFFF")
    kit.caja("Calendario_top", (0.78, 0.06, 0.16), (cx, cy - 0.01, cz + 0.29), ROJO)
    kit.texto("SEMANAS", (cx, cy - 0.04, cz - 0.25), tam=0.17, color="#1A1A1A", espaciado=1.05)
    cambios = [0.1, 0.32, 0.54, 0.76]          # cuándo aparece 1, 2, 3 y 4
    for i, u0 in enumerate(cambios):
        t = kit.texto(str(i + 1), (cx, cy - 0.04, cz + 0.02), tam=0.36, color="#1A1A1A")
        kit.visible(t, u0, cambios[i + 1] if i < 3 else None)
        if i == 0:
            continue
        # la hoja vieja (con su número) se arranca hacia arriba a la izquierda y sale del cuadro
        hoja = kit.vacio(f"Hoja_{i}", (cx, cy - 0.06, cz - 0.04))
        kit.emparentar(kit.caja(f"Hoja_papel_{i}", (0.74, 0.012, 0.52), (cx, cy - 0.06, cz - 0.04), "#F7F7F2"), hoja)
        kit.emparentar(kit.texto(str(i), (cx, cy - 0.075, cz + 0.02), tam=0.36, color="#1A1A1A"), hoja)
        kit.visible(hoja, u0, u0 + 0.12)
        kit.clave(hoja, "location", (cx, cy - 0.06, cz - 0.04), u0, "LINEAR")
        kit.clave(hoja, "location", (cx - 0.9, cy - 0.5, cz + 0.75), u0 + 0.11, "LINEAR")
        kit.clave(hoja, "rotation_euler", (0, 0, 0), u0, "LINEAR")
        kit.clave(hoja, "rotation_euler", (math.radians(-70), math.radians(30), math.radians(35)), u0 + 0.11,
                  "LINEAR")
    kit.mover_camara((1.55, -2.1, 1.4), (1.4, -1.95, 1.36), mira=(0.0, 0.15, 1.05),
                     mira_final=(0.0, 0.15, 1.05), lente=28)
