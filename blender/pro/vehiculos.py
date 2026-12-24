"""Vehículos del motor cartoon pro: construye las bibliotecas `veh_<nombre>` desde los GLB propios y las anima.

Construir (solo para rehacer la biblioteca):   CARTOON_GLB=<carpeta con los GLB> blender -b -P vehiculos.py -- sheriff grua suv hatch cupe sedan
Usar en una escena:
    v = biblioteca.traer("veh_sheriff").poner(1.8, -10, 0)
    vehiculos.rodar(v, (1, 48), 20.0)            # avanza el giro de las ruedas
    vehiculos.direccion(v, 0.3, 10)              # ruedas delanteras, radianes (+ = izquierda)
    vehiculos.encender(v, "sirena_roja", 3, 12)  # faros, pilotos, sirena_roja, sirena_azul, ambar (2 a 4 va bien)
    vehiculos.chocar(v, 40, duracion=2, lado=0)  # lado: x del tronco en metros (+ = derecha del conductor)
`lado` se mide en el eje X del vehículo. El tronco queda con el centro en `v.raiz["tronco_y"]` metros del origen.
"""
import math
import os
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

AQUI = os.path.dirname(os.path.abspath(__file__))
if AQUI not in sys.path:
    sys.path.insert(0, AQUI)
import biblioteca  # noqa: E402
import materiales  # noqa: E402
import rutas  # noqa: E402

GLB = os.environ.get("CARTOON_GLB", str(rutas.LIB / "glb"))
RADIO_TRONCO = .55


# --------------------------------------------------------------------------- animación (uso en escenas)

def _clave(dato, ruta, cuadro):
    if cuadro is not None:
        dato.keyframe_insert(ruta, frame=cuadro)


def encender(pieza, parte, fuerza, cuadro=None):
    """Fuerza de emisión de `faros`, `pilotos`, `sirena_roja`, `sirena_azul` o `ambar` (0 = apagada)."""
    if parte not in pieza:
        return
    for m in pieza[parte].data.materials:
        if not m.name.split(".")[0].endswith("_" + parte):      # caras apagadas que comparten la pieza
            continue
        s = m.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"]
        s.default_value = fuerza
        _clave(s, "default_value", cuadro)


def _ruedas(pieza, cuales=("DI", "DD", "TI", "TD")):
    return [pieza[f"rueda_{c}"] for c in cuales if f"rueda_{c}" in pieza]


def rodar(pieza, cuadros, metros):
    """`cuadros`: lista de cuadros; `metros`: distancia total (se reparte) o una distancia por cuadro."""
    cuadros = list(cuadros)
    if not isinstance(metros, (list, tuple)):
        a, b = cuadros[0], cuadros[-1]
        metros = [metros * (c - a) / max(b - a, 1) for c in cuadros]
    for o in _ruedas(pieza):
        for c, d in zip(cuadros, metros):
            o.rotation_euler.x = -d / o["radio"]
            o.keyframe_insert("rotation_euler", index=0, frame=c)


def direccion(pieza, angulo, cuadro=None):
    for o in _ruedas(pieza, ("DI", "DD")):
        o.rotation_euler.z = angulo
        if cuadro is not None:
            o.keyframe_insert("rotation_euler", index=2, frame=cuadro)
    if "volante" in pieza:
        v = pieza["volante"]
        v.rotation_euler.z = angulo * 6
        if cuadro is not None:
            v.keyframe_insert("rotation_euler", index=2, frame=cuadro)


# --------------------------------------------------------------------------- campo de choque

def _suave(t):
    t = np.clip(t, 0, 1)
    return t * t * (3 - 2 * t)


def _hash(i, j, k, semilla):
    h = (i * 73856093) ^ (j * 19349663) ^ (k * 83492791) ^ (semilla * 2654435761)
    h = (h ^ (h >> 13)) * 1274126177
    return ((h ^ (h >> 16)) & 0xFFFF) / 32767.5 - 1.0


def _facetas(p, celda, semilla):
    """Ruido lineal por tetraedros: caras planas grandes y aristas marcadas (chapa, no plastilina)."""
    q = p / celda
    base = np.floor(q).astype(np.int64)
    f = q - base
    orden = np.argsort(-f, axis=1, kind="stable")
    fs = np.take_along_axis(f, orden, 1)
    pesos = np.stack([1 - fs[:, 0], fs[:, 0] - fs[:, 1], fs[:, 1] - fs[:, 2], fs[:, 2]], 1)
    esquina = base.copy()
    filas = np.arange(len(p))
    salida = np.zeros((len(p), 3))
    for n in range(4):
        for eje in range(3):
            salida[:, eje] += pesos[:, n] * _hash(esquina[:, 0], esquina[:, 1], esquina[:, 2], semilla + eje * 7)
        if n < 3:
            esquina[filas, orden[:, n]] += 1
    return salida


def _pico(t, a, m, b):
    """Triángulo: 0 en a, 1 en m, 0 en b (pliegue de arista viva)."""
    return np.clip(np.where(t < m, (t - a) / (m - a), (b - t) / (b - m)), 0, 1)


def deformar(p, frente, alto_capo, lado=0.0, semilla=11):
    """Puntos (N,3) en espacio del vehículo -> (puntos arrugados, intensidad 0..1)."""
    x, y, z = p[:, 0], p[:, 1], p[:, 2]
    R, hundido = RADIO_TRONCO, .75
    y0 = frente - 1.55                         # desde aquí se comprime
    dx = x - lado
    centro_y = frente - hundido + R
    dentro = np.abs(dx) < R
    raiz = np.sqrt(np.clip(R * R - dx * dx, 0, None))
    fondo = hundido - R + raiz                 # cuánto hay que hundir para no atravesar el tronco
    orilla = (hundido - R) * np.clip(1 - (np.abs(dx) - R) / .55, 0, 1)
    D = np.where(dentro, fondo, orilla) + .06
    t = np.clip((y - y0) / (frente - y0), 0, 1.15)
    q = p.copy()
    q[:, 1] = y - D * t ** 1.15
    peso = _suave(t * 1.7) * np.clip(D / hundido + .25, 0, 1)
    # capó en tienda de campaña: dos pliegues de arista viva y uno en diagonal
    arriba = _suave((z - (alto_capo - .28)) / .22) * (1 - _suave((z - (alto_capo + .12)) / .18))
    ancho = np.clip(1 - (np.abs(dx) / 1.15) ** 2, 0, 1)
    yq = y + .16 * np.abs(dx)
    tienda = _pico(yq, frente - 1.55, frente - 1.18, frente - .85) - .75 * _pico(yq, frente - .95, frente - .6, frente + .1)
    q[:, 2] += arriba * ancho * tienda * .28
    # guardabarros abiertos
    flanco = _suave((np.abs(x) - .45) / .35) * _pico(y, frente - 1.3, frente - .35, frente + .3)
    q[:, 0] += np.sign(x) * flanco * .16 * np.clip(D / .5 + .35, 0, 1)
    # pliegues facetados
    ruido = _facetas(p, .27, semilla) * .10 + _facetas(p, .12, semilla + 3) * .012
    q += ruido * (peso * _suave((y - y0 - .25) / .5))[:, None]
    # defensa colgando: la parte baja del morro cae de un lado
    cuelga = _suave((y - (frente - .42)) / .2) * (1 - _suave((z - .62) / .2))
    q[:, 2] -= cuelga * .22 * _suave((x + .9) / 1.7)
    q[:, 2] = np.maximum(q[:, 2], np.minimum(z, .06))
    # nada atraviesa el tronco
    ys = centro_y - raiz
    choca = dentro & (q[:, 1] > ys) & (y > y0)
    q[:, 1] = np.where(choca, ys + (q[:, 1] - ys) * .04, q[:, 1])
    return q, np.clip(np.linalg.norm(q - p, axis=1) * 2.6, 0, 1)


def _coords(me):
    co = np.empty(len(me.vertices) * 3, np.float32)
    me.vertices.foreach_get("co", co)
    return co.reshape(-1, 3).astype(np.float64)


def _marcar_pliegues(me, antes, despues, grados=24):
    """Aristas vivas donde el golpe dobla la chapa (en la malla intacta casi no se notan: allí es plana)."""
    nf = len(me.polygons)
    tri = np.array([p.vertices[:3] for p in me.polygons])
    le = np.empty(len(me.loops), np.int32)
    me.loops.foreach_get("edge_index", le)
    total = np.empty(nf, np.int32)
    me.polygons.foreach_get("loop_total", total)
    cara = np.repeat(np.arange(nf), total)
    orden = np.argsort(le, kind="stable")
    ar, ca = le[orden], cara[orden]
    par_ = np.nonzero(ar[1:] == ar[:-1])[0]

    def coseno(co):
        n = np.cross(co[tri[:, 1]] - co[tri[:, 0]], co[tri[:, 2]] - co[tri[:, 0]])
        n /= np.linalg.norm(n, axis=1)[:, None] + 1e-12
        return (n[ca[par_]] * n[ca[par_ + 1]]).sum(1)

    lim = math.cos(math.radians(grados))
    viva = (coseno(despues) < lim) & (coseno(antes) > math.cos(math.radians(14)))
    a = me.attributes.get("sharp_edge") or me.attributes.new("sharp_edge", "BOOLEAN", "EDGE")
    v = np.zeros(len(me.edges), bool)
    a.data.foreach_get("value", v)
    v[ar[par_][viva]] = True
    a.data.foreach_set("value", v)


def _clave_forma(o, frente, alto_capo, lado):
    """Crea o rehace la clave `choque` de un objeto (en espacio del vehículo)."""
    me = o.data
    if not me.shape_keys:
        o.shape_key_add(name="Basis", from_mix=False)
    k = me.shape_keys.key_blocks.get("choque") or o.shape_key_add(name="choque", from_mix=False)
    M = np.array(o.matrix_basis)
    co = np.empty(len(me.vertices) * 3, np.float32)
    me.shape_keys.key_blocks["Basis"].data.foreach_get("co", co)
    p = co.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3]
    q, fuerza = deformar(p, frente, alto_capo, lado)
    inv = np.linalg.inv(M)
    k_co = (q @ inv[:3, :3].T + inv[:3, 3]).astype(np.float32).ravel()
    k.data.foreach_set("co", k_co)
    if len(me.polygons) > 20000:
        _marcar_pliegues(me, co.reshape(-1, 3), np.array(k_co).reshape(-1, 3))
    a = me.attributes.get("arrugado") or me.attributes.new("arrugado", "FLOAT", "POINT")
    a.data.foreach_set("value", fuerza.astype(np.float32))
    return k


def _deformables(pieza):
    return [o for o in pieza.objetos if o.type == "MESH" and o.get("choca")]


def enderezar(pieza, cuadro, valores=((0, 1.0), (3, -.10), (6, .07), (9, 0.0))):
    """Chapa que vuelve a su sitio de un golpe: claves (cuadros después, cuánto choque queda)."""
    for o in _deformables(pieza):
        k = o.data.shape_keys.key_blocks["choque"]
        k.slider_min = -.3
        for c, v in valores:
            k.value = v
            k.keyframe_insert("value", frame=cuadro + c)
    for m in {m for o in _deformables(pieza) for m in o.data.materials if m}:
        n = m.node_tree.nodes.get("dano") if m.use_nodes else None
        if n:
            for c, v in valores:
                n.outputs[0].default_value = max(v, 0.0)
                n.outputs[0].keyframe_insert("default_value", frame=cuadro + c)


def pegar_gomas(pieza, sobra=.03):
    """Devuelve a la chapa las gomas de las ventanillas que se fueron al retrovisor.

    La goma se proyectó desde el costado y, donde el espejo tapa la esquina de la ventanilla, se le pegó: de frente salían dos
    tubos negros del montante al espejo. Cada goma lateral se ajusta a una superficie suave y lo que sobresale vuelve a ella."""
    o = next((q for q in pieza.objetos if q.type == "MESH" and "_juntas" in q.name), None)
    if o is None: return 0
    me = o.data; n = len(me.vertices); P = np.empty(n * 3); me.vertices.foreach_get("co", P); P = P.reshape(-1, 3)
    E = np.empty(len(me.edges) * 2, np.int64); me.edges.foreach_get("vertices", E); E = E.reshape(-1, 2)
    grupo = np.arange(n)                                     # cada goma es una pieza suelta de la malla
    while True:
        m = np.minimum(grupo[E[:, 0]], grupo[E[:, 1]]); antes = grupo.copy()
        np.minimum.at(grupo, E[:, 0], m); np.minimum.at(grupo, E[:, 1], m); grupo = grupo[grupo]
        if (grupo == antes).all(): break
    nuevo = P.copy()
    for g in np.unique(grupo):
        i = np.flatnonzero(grupo == g); q = P[i]
        if abs(q[:, 0].mean()) < .35 or len(i) < 60: continue                                     # solo costados: parabrisas y luneta van centrados
        lado = np.sign(q[:, 0].mean()); fuera, y, z = q[:, 0] * lado, q[:, 1] - q[:, 1].mean(), q[:, 2] - q[:, 2].mean()
        A = np.stack([np.ones(len(i)), y, z, y * y, y * z, z * z], 1); buenos = fuera <= np.median(fuera) + .10
        for _ in range(8):
            c = np.linalg.lstsq(A[buenos], fuera[buenos], rcond=None)[0]; r = fuera - A @ c
            buenos = np.abs(r) < max(.02, 2.0 * np.median(np.abs(r[buenos])))
            if buenos.sum() < 30: break
        else:
            nuevo[i, 0] = lado * np.where(r > sobra, A @ c + .012, fuera)
    movidos = int((np.abs(nuevo - P).max(1) > 1e-6).sum())
    if movidos:
        for k in (me.shape_keys.key_blocks if me.shape_keys else ()):
            K = np.empty(n * 3); k.data.foreach_get("co", K); K = K.reshape(-1, 3); K[:, 0] += nuevo[:, 0] - P[:, 0]; k.data.foreach_set("co", K.ravel())
        me.vertices.foreach_set("co", nuevo.ravel()); me.update()
    return movidos


def chocar(pieza, cuadro, duracion=2, lado=0.0, cuanto=1.0):
    """Claves del choque: intacto en `cuadro`, aplastado en `cuadro + duracion`. `cuanto` < 1 = golpe flojo."""
    r = pieza.raiz
    for o in _deformables(pieza):
        if abs(lado - r.get("lado", 0.0)) > 1e-4:
            _clave_forma(o, r["frente"], r["alto_capo"], lado)
        k = o.data.shape_keys.key_blocks["choque"]
        for c, v in ((cuadro, 0.0), (cuadro + duracion, cuanto)):
            k.value = v
            k.keyframe_insert("value", frame=c)
    r["lado"] = lado
    for m in {m for o in _deformables(pieza) for m in o.data.materials if m}:
        n = m.node_tree.nodes.get("dano") if m.use_nodes else None
        if n:
            for c, v in ((cuadro, 0.0), (cuadro + duracion, cuanto)):
                n.outputs[0].default_value = v
                n.outputs[0].keyframe_insert("default_value", frame=c)
    if "grietas_cristal" in pieza and cuanto > .6:
        g = pieza["grietas_cristal"]
        for c, v in ((cuadro, True), (cuadro + 1, False)):
            g.hide_render = g.hide_viewport = v
            g.keyframe_insert("hide_render", frame=c)
            g.keyframe_insert("hide_viewport", frame=c)


# --------------------------------------------------------------------------- medidas (píxeles de vistas orto, 250 px/m)

def izq(u, v):
    return ((800 - u) / 250, 1.3 - (v - 400) / 250)


def der(u, v):
    return ((u - 800) / 250, 1.3 - (v - 400) / 250)


def fre(u, v):
    return ((400 - u) / 250, 1.3 - (v - 400) / 250)


def tra(u, v):
    return ((u - 400) / 250, 1.3 - (v - 400) / 250)


def L(f, *pts):
    return [f(*p) for p in pts]


def caja_px(f, u0, v0, u1, v1):
    return L(f, (u0, v0), (u1, v0), (u1, v1), (u0, v1))


CONFIG = {
    "sheriff": dict(
        largo=4.55,
        ejes=(1.276, -1.308), radio=.354, rueda_x=(.57, .90),
        alto_capo=1.05,
        lateral=dict(
            delantero=L(izq, (680, 405), (700, 385), (727, 365), (753, 355), (787, 351), (844, 351), (828, 436), (683, 441)),
            trasero=L(izq, (883, 346), (1037, 346), (1050, 357), (1064, 400), (1058, 417), (1047, 426), (877, 432)),
            baul=L(izq, (1097, 341), (1232, 341), (1257, 410), (1248, 423), (1153, 426), (1142, 420))),
        parabrisas=L(fre, (257, 339), (300, 334), (400, 331), (500, 334), (545, 339), (569, 419), (470, 420), (400, 420), (300, 420), (233, 419)),
        luneta=L(tra, (266, 325), (306, 325), (306, 353), (327, 353), (327, 338), (473, 338), (473, 353), (494, 353), (494, 325), (534, 325), (548, 405), (252, 405)),
        abiertas=("delantero",),
        faros=[caja_px(fre, 233, 488, 294, 540), caja_px(fre, 506, 488, 567, 540)],
        pilotos=[caja_px(tra, 205, 455, 245, 517), caja_px(tra, 555, 455, 596, 517), caja_px(tra, 361, 320, 440, 337)],
        sirenas={"sirena_azul": ((.13, .66), (-.46, -.14), (1.672, 1.85)),
                 "sirena_roja": ((-.66, -.13), (-.46, -.14), (1.672, 1.85))},
        # borrar rótulos corruptos: (vista, polígono, muestra de color)
        borrar=[("izq", caja_px(izq, 608, 482, 1003, 606), caja_px(izq, 880, 572, 990, 590)),
                ("der", caja_px(der, 597, 482, 992, 606), caja_px(der, 640, 572, 760, 590)),
                ("tra", caja_px(tra, 250, 522, 312, 542), caja_px(tra, 320, 522, 370, 542)),
                ("tra", caja_px(tra, 488, 534, 558, 556), caja_px(tra, 430, 560, 480, 575)),
                ("tra", caja_px(tra, 376, 437, 424, 466), caja_px(tra, 300, 440, 350, 450)),
                ("fre", caja_px(fre, 372, 499, 429, 534), caja_px(fre, 330, 545, 370, 555))],
        faro_liso=True,
        rotulos=[("estrella", "izq", (737, 520), .165), ("texto", "izq", (888, 520), "SHERIFF", .165, .84),
                 ("estrella", "der", (905, 520), .165), ("texto", "der", (752, 520), "SHERIFF", .165, .84),
                 ("estrella", "fre", (400, 517), .095, "placa")],
        alisar=[("fre", caja_px(fre, 232, 486, 296, 542)), ("fre", caja_px(fre, 504, 486, 568, 542)),
                ("fre", caja_px(fre, 368, 496, 433, 537)), ("tra", caja_px(tra, 372, 434, 428, 469))],
        conductor=dict(y=.02, z=.66, x=-.38),
        volante=(-.38, .50, 1.02),
        tablero=(.60, 1.02),       # y del borde hacia el conductor, z de arriba
        piso=.42, fondo=-1.95, ancho=.70,
    ),
}


def circulo(f, u, v, ru, rv=None, n=16):
    rv = rv or ru
    return [f(u + ru * math.cos(2 * math.pi * i / n), v + rv * math.sin(2 * math.pi * i / n)) for i in range(n)]


def par(f, pts):
    """Polígono de píxeles y su espejo (frente y cola son simétricos)."""
    return [L(f, *pts), L(f, *[(800 - u, v) for u, v in pts])]


CONFIG["suv"] = dict(
    largo=4.95, ejes=(1.348, -1.364), radio=.374, rueda_x=(.63, .93), alto_capo=1.12,
    lateral=dict(
        delantero=L(izq, (598, 410), (650, 373), (700, 349), (760, 339), (839, 336), (822, 426), (680, 433), (677, 397), (616, 396)),
        trasero=L(izq, (881, 332), (1057, 333), (1058, 416), (878, 423)),
        baul=L(izq, (1092, 335), (1160, 335), (1190, 344), (1217, 383), (1180, 401), (1098, 408))),
    parabrisas=L(fre, (237, 330), (320, 326), (400, 325), (480, 326), (563, 330), (580, 417), (470, 415), (400, 413), (300, 415), (220, 417)),
    luneta=L(tra, (248, 348), (400, 345), (552, 348), (558, 374), (540, 398), (400, 400), (262, 398), (242, 374)),
    abiertas=(),
    faros=par(fre, [(192, 464), (222, 466), (285, 493), (290, 519), (200, 515), (191, 490)]),
    pilotos=par(tra, [(194, 405), (233, 405), (234, 437), (296, 441), (296, 456), (232, 453), (195, 450)]),
    borrar=[("tra", caja_px(tra, 383, 445, 417, 466), caja_px(tra, 335, 447, 375, 462)),
            ("tra", caja_px(tra, 240, 503, 282, 520), caja_px(tra, 300, 505, 340, 520))],
    conductor=dict(y=.10, z=.70, x=-.40), volante=(-.40, .60, 1.07), tablero=(.70, 1.09), piso=.45, fondo=-2.05, ancho=.74)

CONFIG["hatch"] = dict(
    largo=3.85, ejes=(1.152, -1.268), radio=.313, rueda_x=(.55, .82), alto_capo=.92,
    lateral=dict(
        delantero=L(izq, (716, 457), (735, 425), (760, 398), (910, 398), (896, 476), (744, 484), (742, 457)),
        trasero=L(izq, (944, 398), (1092, 397), (1117, 440), (1112, 461), (938, 472))),
    parabrisas=L(fre, (265, 399), (400, 398), (537, 399), (558, 471), (470, 477), (400, 475), (300, 476), (243, 471)),
    luneta=L(tra, (297, 403), (503, 403), (509, 454), (291, 454)),
    abiertas=(),
    faros=[circulo(fre, 255, 540, 28, 30), circulo(fre, 545, 540, 28, 30)],
    pilotos=[circulo(tra, 245, 512, 19, 38), circulo(tra, 555, 512, 19, 38)],
    borrar=[("tra", caja_px(tra, 370, 620, 430, 640), caja_px(tra, 300, 600, 360, 615)),
            ("tra", caja_px(tra, 488, 558, 545, 572), caja_px(tra, 440, 580, 480, 595))],
    conductor=dict(y=-.12, z=.45, x=-.36), volante=(-.36, .32, .83), tablero=(.42, .90), piso=.27, fondo=-1.55, ancho=.66)

CONFIG["sedan"] = dict(
    largo=4.65, ejes=(1.272, -1.34), radio=.325, rueda_x=(.59, .87), alto_capo=.93,
    lateral=dict(
        delantero=L(izq, (660, 446), (700, 417), (740, 400), (790, 391), (845, 389), (826, 478), (689, 486), (685, 455), (668, 448)),
        trasero=L(izq, (884, 390), (960, 391), (1030, 399), (1078, 421), (1112, 449), (1112, 461), (1092, 467), (871, 474))),
    parabrisas=L(fre, (250, 393), (400, 391), (548, 393), (573, 477), (470, 475), (400, 474), (300, 475), (230, 477)),
    luneta=L(tra, (264, 392), (400, 390), (531, 392), (545, 450), (400, 452), (249, 450)),
    abiertas=(),
    faros=par(fre, [(208, 536), (250, 540), (296, 551), (302, 577), (250, 580), (209, 571)]),
    pilotos=par(tra, [(217, 485), (262, 486), (328, 508), (322, 524), (216, 523)]),
    borrar=[("tra", caja_px(tra, 382, 475, 430, 495), caja_px(tra, 330, 478, 370, 490)),
            ("fre", caja_px(fre, 362, 553, 438, 577), caja_px(fre, 310, 560, 350, 572)),
            ("tra", caja_px(tra, 275, 537, 310, 553), caja_px(tra, 320, 537, 350, 553)),
            ("tra", caja_px(tra, 488, 538, 535, 556), caja_px(tra, 440, 538, 475, 556))],
    alisar=[("tra", caja_px(tra, 382, 475, 430, 495))],
    conductor=dict(y=.08, z=.47, x=-.38), volante=(-.38, .52, .86), tablero=(.62, .92), piso=.27, fondo=-1.55, ancho=.70)

CONFIG["cupe"] = dict(
    largo=4.5, ejes=(1.256, -1.216), radio=.312, rueda_x=(.62, .91), alto_capo=.83,
    lateral=dict(
        delantero=L(izq, (690, 465), (716, 433), (760, 417), (800, 412), (903, 412), (884, 484), (702, 491), (700, 465)),
        trasero=L(izq, (928, 415), (990, 420), (1060, 436), (1126, 465), (1090, 477), (916, 483))),
    parabrisas=L(fre, (262, 401), (400, 397), (538, 401), (578, 487), (400, 485), (218, 487)),
    luneta=L(tra, (262, 407), (400, 404), (538, 407), (546, 460), (400, 462), (254, 460)),
    abiertas=(),
    faros=par(fre, [(192, 543), (250, 552), (301, 569), (298, 583), (230, 579), (193, 565)]),
    pilotos=par(tra, [(212, 494), (262, 500), (328, 512), (322, 528), (240, 534), (214, 522)]),
    repintar="#F2B21B",
    negro=[("fre", L(fre, (300, 606), (500, 606), (490, 668), (310, 668))),
           ("fre", L(fre, (306, 571), (494, 571), (486, 592), (314, 592))),
           ("fre", L(fre, (198, 607), (262, 611), (280, 660), (206, 654))),
           ("fre", L(fre, (602, 607), (538, 611), (520, 660), (594, 654))),
           ("tra", L(tra, (232, 622), (568, 622), (545, 668), (255, 668))),
           ("izq", L(izq, (590, 660), (1012, 656), (1012, 690), (590, 690))),
           ("der", L(der, (588, 656), (1010, 660), (1010, 690), (588, 690)))],
    placas=[("fre", L(fre, (360, 604), (440, 604), (440, 640), (360, 640))),
            ("tra", L(tra, (358, 520), (442, 520), (442, 556), (358, 556)))],
    ruedas_de="hatch", radio_junta=.017,
    conductor=dict(y=-.02, z=.42, x=-.38), volante=(-.38, .42, .80), tablero=(.52, .86), piso=.23, fondo=-1.35, ancho=.68)

CONFIG["grua"] = dict(
    largo=5.7, ejes=(1.964, -1.444), radio=.41, rueda_x=(.60, 1.06), alto_capo=1.36,
    lateral=dict(delantero=L(izq, (558, 326), (599, 264), (750, 261), (751, 379), (600, 380), (600, 330))),
    parabrisas=L(fre, (222, 251), (400, 247), (579, 251), (612, 360), (470, 357), (400, 356), (300, 357), (188, 360)),
    luneta=L(tra, (206, 264), (594, 264), (596, 355), (204, 355)),
    luneta_y=(-.22, .18),
    abiertas=("delantero",), pasos_negros=True,
    faros=[caja_px(fre, 167, 430, 238, 498), caja_px(fre, 562, 430, 633, 498)],
    pilotos=[caja_px(tra, 201, 518, 242, 570), caja_px(tra, 560, 518, 601, 570)],
    sirenas={"ambar": ((-.68, .68), (-.48, .04), (2.012, 2.24))},
    borrar=[("izq", caja_px(izq, 556, 448, 740, 540), caja_px(izq, 560, 555, 760, 578)),
            ("der", caja_px(der, 860, 448, 1044, 540), caja_px(der, 840, 555, 1040, 578))],
    rotulos=[("texto", "izq", (646, 473), "GR\u00daAS", .19, .82), ("texto", "izq", (646, 522), "24 HORAS", .105, .80),
             ("texto", "der", (954, 473), "GR\u00daAS", .19, .82), ("texto", "der", (954, 522), "24 HORAS", .105, .80)],
    conductor=dict(y=.40, z=.90, x=-.40), volante=(-.40, .86, 1.30), tablero=(1.0, 1.36), piso=.66, fondo=.02, ancho=.76,
    banca=False)


# --------------------------------------------------------------------------- construcción

def _cargar(n, cfg):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=f"{GLB}/{n}.glb")
    o = next(o for o in bpy.context.scene.objects if o.type == "MESH")
    me = o.data
    me.transform(o.matrix_world)
    co = _coords(me)
    mn, mx = co.min(0), co.max(0)
    esc = cfg["largo"] / (mx[1] - mn[1])
    c = (mn + mx) / 2
    cfg["dy"] = -sum(cfg["ejes"]) / 2
    me.transform(Matrix.Translation((0, cfg["dy"], 0)) @ Matrix.Scale(esc, 4) @ Matrix.Rotation(math.pi, 4, "Z")
                 @ Matrix.Translation((-c[0], -c[1], -mn[2])))
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=2e-4)
    nueva = bpy.data.meshes.new(f"veh_{n}_carroceria")
    bm.to_mesh(nueva)
    bm.free()
    mat = me.materials[0]
    nueva.materials.append(mat)
    if "custom_normal" in nueva.attributes:            # las normales importadas no dejan ver los pliegues
        print("quito custom_normal")
        nueva.attributes.remove(nueva.attributes["custom_normal"])
    nueva.shade_smooth()
    bpy.data.objects.remove(o)
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    col, raiz = biblioteca.raiz_nueva(f"veh_{n}")
    ob = bpy.data.objects.new(f"veh_{n}_carroceria", nueva)
    col.objects.link(ob)
    ob.parent = raiz
    for im in bpy.data.images:
        if im.name.startswith("texture_pbr"):
            clave = "mr" if "metallic" in im.name else "normal" if "normal" in im.name else "albedo"
            im.name = f"veh_{n}_{clave}"
    mat.name = f"veh_{n}_pintura"
    return col, raiz, ob


def _decimar(o, caras):
    md = o.modifiers.new("d", "DECIMATE")
    md.ratio = min(1.0, caras / len(o.data.polygons))
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(o.evaluated_get(dg), depsgraph=dg)
    o.modifiers.clear()
    viejo = o.data
    o.data = me
    nombre = viejo.name
    bpy.data.meshes.remove(viejo)
    me.name = nombre
    me.shade_smooth()


class _Sup:
    """Superficie original para proyectar juntas, rótulos y grietas. Vistas: izq, der, fre, tra."""
    EJE = {"izq": (0, -1), "der": (0, 1), "fre": (1, 1), "tra": (1, -1)}

    def __init__(self, me, dy):
        self.bvh = BVHTree.FromPolygons([v.co.copy() for v in me.vertices], [list(p.vertices) for p in me.polygons])
        self.dy = dy

    def punto(self, vista, a, z, desde=None):
        """Primer impacto mirando desde la vista. `a` es y (laterales) o x (frente y cola), en medidas de vista."""
        eje, s = self.EJE[vista]
        o = Vector((0, 0, z))
        if eje == 0:
            o.y, o.x = a + self.dy, 5 * s
            d = Vector((-s, 0, 0))
        else:
            o.x, o.y = a, 8 * s if desde is None else desde
            d = Vector((0, -s, 0))
        hit, normal, _, _ = self.bvh.ray_cast(o, d)
        if hit is None:
            return None, None
        if normal.dot(d) > 0:
            normal = -normal
        return hit, normal


def _en_poligono(u, v, poli):
    dentro = np.zeros(u.shape, bool)
    for (x0, y0), (x1, y1) in zip(poli, poli[1:] + poli[:1]):
        if y0 == y1:
            continue
        cruza = (y0 > v) != (y1 > v)
        dentro ^= cruza & (u < x0 + (v - y0) * (x1 - x0) / (y1 - y0))
    return dentro


def _datos_caras(me):
    n = len(me.polygons)
    c = np.empty(n * 3, np.float32)
    nor = np.empty(n * 3, np.float32)
    me.polygons.foreach_get("center", c)
    me.polygons.foreach_get("normal", nor)
    return c.reshape(-1, 3), nor.reshape(-1, 3)


def _mascara_vista(c, nor, vista, dy, minimo=.12, rango=None):
    eje, s = _Sup.EJE[vista]
    m = nor[:, eje] * s > minimo
    if eje == 0:
        return m & (c[:, 0] * s > .45), c[:, 1] - dy, c[:, 2]
    if rango:
        return m & (c[:, 1] - dy > rango[0]) & (c[:, 1] - dy < rango[1]), c[:, 0], c[:, 2]
    return m & ((c[:, 1] - dy) * s > (.9 if vista == "tra" else .3)), c[:, 0], c[:, 2]


def _borrar_rotulos(o, cfg):
    """Pinta en las texturas (albedo, normal, metal-rugosidad) las zonas con letras corruptas."""
    me = o.data
    me.calc_loop_triangles()
    nt = len(me.loop_triangles)
    tv = np.empty(nt * 3, np.int32)
    tl = np.empty(nt * 3, np.int32)
    me.loop_triangles.foreach_get("vertices", tv)
    me.loop_triangles.foreach_get("loops", tl)
    tv, tl = tv.reshape(-1, 3), tl.reshape(-1, 3)
    uv = np.empty(len(me.loops) * 2, np.float32)
    me.uv_layers.active.uv.foreach_get("vector", uv)
    uv = uv.reshape(-1, 2)
    P = _coords(me)[tv]                                  # (T,3,3)
    nor = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])
    nor /= np.linalg.norm(nor, axis=1)[:, None] + 1e-12
    cen = P.mean(1)
    imgs = {k: next(i for i in bpy.data.images if i.name.endswith("_" + k)) for k in ("albedo", "normal", "mr")}
    pix = {}
    for k, im in imgs.items():
        a = np.empty(im.size[0] * im.size[1] * 4, np.float32)
        im.pixels.foreach_get(a)
        pix[k] = a.reshape(im.size[1], im.size[0], 4)
    H, W = pix["albedo"].shape[:2]

    def texeles(vista, poli):
        m, a, z = _mascara_vista(cen, nor, vista, cfg["dy"], .05)
        pa = np.array(poli)
        mn, mx = pa.min(0) - .08, pa.max(0) + .08
        ids = np.nonzero(m & (a > mn[0]) & (a < mx[0]) & (z > mn[1]) & (z < mx[1]))[0]
        eje = _Sup.EJE[vista][0]
        ys, xs, sa, sz = [], [], [], []
        for i in ids:
            T = uv[tl[i]] * (W, H) - .5
            x0, y0 = np.floor(T.min(0) - 2).astype(int)
            x1, y1 = np.ceil(T.max(0) + 2).astype(int)
            if x1 - x0 > 600 or y1 - y0 > 600:
                continue
            X, Y = np.meshgrid(np.arange(max(x0, 0), min(x1 + 1, W)), np.arange(max(y0, 0), min(y1 + 1, H)))
            e1, e2 = T[1] - T[0], T[2] - T[0]
            det = e1[0] * e2[1] - e1[1] * e2[0]
            if abs(det) < 1e-8:
                continue
            dx, dy_ = X - T[0, 0], Y - T[0, 1]
            b1 = (dx * e2[1] - dy_ * e2[0]) / det
            b2 = (e1[0] * dy_ - e1[1] * dx) / det
            holg = 1.6 / math.sqrt(abs(det))
            d = (b1 >= -holg) & (b2 >= -holg) & (b1 + b2 <= 1 + holg)
            if not d.any():
                continue
            p3 = P[i, 0] + b1[d][:, None] * (P[i, 1] - P[i, 0]) + b2[d][:, None] * (P[i, 2] - P[i, 0])
            pa_ = p3[:, 1] - cfg["dy"] if eje == 0 else p3[:, 0]
            ok = _en_poligono(pa_, p3[:, 2], poli)
            ys.append(Y[d][ok])
            xs.append(X[d][ok])
            sa.append(pa_[ok])
            sz.append(p3[ok, 2])
        if not ys:
            return np.zeros(0, int), np.zeros(0, int), np.zeros(0), np.zeros(0)
        return np.concatenate(ys), np.concatenate(xs), np.concatenate(sa), np.concatenate(sz)

    for vista, poli, muestra in cfg.get("borrar", []):
        ty, tx = texeles(vista, poli)[:2]
        if not len(ty):
            print("borrar: sin texeles", vista, poli[0])
            continue
        if len(muestra) == 3 and isinstance(muestra[0], float):     # color fijo (carcasa de faro)
            for k, col_ in (("albedo", muestra), ("normal", (.5, .5, 1.0)), ("mr", (1.0, .22, .85))):
                pix[k][ty, tx, :3] = col_
            continue
        my, mx_ = texeles(vista, muestra)[:2]
        ref = np.median(pix["albedo"][my, mx_, :3], axis=0)
        # anillo alrededor: solo lo que se parece a la muestra; se ajusta un plano (degradado suave)
        pa = np.array(poli)
        mid = (pa.min(0) + pa.max(0)) / 2
        grande = [tuple(q + np.sign(q - mid) * .06) for q in pa]
        ry, rx, ra, rz = texeles(vista, grande)
        fuera = ~_en_poligono(ra, rz, poli)
        buenos = fuera & (np.abs(pix["albedo"][ry, rx, :3] - ref).max(1) < .09)
        ay, ax, aa, az = texeles(vista, poli)
        for k in pix:
            if buenos.sum() > 400:
                A = np.stack([np.ones(buenos.sum()), ra[buenos], rz[buenos]], 1)
                coef = np.linalg.lstsq(A, pix[k][ry[buenos], rx[buenos], :3], rcond=None)[0]
                val = np.stack([np.ones(len(aa)), aa, az], 1) @ coef
                med = np.median(pix[k][ry[buenos], rx[buenos], :3], axis=0)
                pix[k][ay, ax, :3] = np.clip(val, med - .05, med + .05)
            else:
                pix[k][ty, tx, :3] = np.median(pix[k][my, mx_, :3], axis=0)
    for k, im in imgs.items():
        im.pixels.foreach_set(pix[k].ravel())
        im.update()
        im.pack()


def _separar(o, mascara, nombre, col, padre):
    """Pasa las caras marcadas a un objeto nuevo (conserva UV)."""
    def copia(quitar):
        bm = bmesh.new()
        bm.from_mesh(o.data)
        bm.faces.ensure_lookup_table()
        fuera = [f for f, q in zip(bm.faces, quitar) if q]
        bmesh.ops.delete(bm, geom=fuera, context="FACES")
        me = bpy.data.meshes.new(nombre)
        bm.to_mesh(me)
        bm.free()
        for m in o.data.materials:
            me.materials.append(m)
        me.shade_smooth()
        return me
    parte = copia(~mascara)
    resto = copia(mascara)
    viejo, n = o.data, o.data.name
    o.data = resto
    bpy.data.meshes.remove(viejo)
    resto.name = n
    q = bpy.data.objects.new(nombre, parte)
    col.objects.link(q)
    q.parent = padre
    return q


def _ruedas_separadas(n, cfg, cuerpo, col, raiz):
    yD, yT = (e + cfg["dy"] for e in cfg["ejes"])
    r, (x0, x1) = cfg["radio"], cfg["rueda_x"]
    for eje, yc in (("D", yD), ("T", yT)):
        for lado, s in (("I", -1), ("D", 1)):
            me = cuerpo.data
            co = _coords(me)
            dentro = ((co[:, 0] * s > x0 - .03) & (co[:, 0] * s < x1 + .04)
                      & (np.hypot(co[:, 1] - yc, co[:, 2] - r) < r + .014))
            mask = np.array([all(dentro[i] for i in p.vertices) for p in me.polygons])
            q = _separar(cuerpo, mask, f"veh_{n}_rueda_{eje}{lado}", col, raiz)
            v = _coords(q.data)
            centro = Vector((float((v[:, 0].min() + v[:, 0].max()) / 2), float(yc), float(r)))
            q.data.transform(Matrix.Translation(-centro))
            q.location = centro
            q["radio"] = r
            _buje(q, s, x1 - x0, r)
    for eje, yc in (("D", yD), ("T", yT)):
        for s in (-1, 1):
            _arco(n, f"{eje}{'I' if s < 0 else 'D'}", s, yc, r, x0, x1, col, raiz, choca=eje == "D")


def _anillo(bm, x, radio, n=40):
    vuelta = np.arange(n) * (math.tau / n)
    return [bm.verts.new((x, y, z)) for y, z in zip(radio * np.cos(vuelta), radio * np.sin(vuelta))]


def _buje(rueda, s, ancho, r):
    """Cierra la cara interior de la rueda (queda abierta al separarla) con un tambor oscuro."""
    mat = materiales.pbr("veh_goma_interior", "#0B0C0D", rugosidad=.85)
    me = rueda.data
    me.materials.append(mat)
    idx = len(me.materials) - 1
    bm = bmesh.new()
    bm.from_mesh(me)
    x_in, x_med = -s * (ancho / 2 - .02), s * .02
    a, b, c = _anillo(bm, x_in, r * .93), _anillo(bm, x_med, r * .9), _anillo(bm, x_in, r * .45)
    caras = []
    for i in range(40):
        j = (i + 1) % 40
        caras.append(bm.faces.new((a[i], a[j], b[j], b[i])))
        caras.append(bm.faces.new((a[j], a[i], c[i], c[j])))
    caras.append(bm.faces.new(c))
    caras.append(bm.faces.new(b))
    for f in caras:
        f.material_index = idx
    bm.to_mesh(me)
    bm.free()


def _objeto(col, raiz, nombre, bm, mats, suave=True, choca=False):
    me = bpy.data.meshes.new(nombre)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(m)
    if suave:
        me.shade_smooth()
        me.set_sharp_from_angle(angle=math.radians(38))
    o = bpy.data.objects.new(nombre, me)
    col.objects.link(o)
    o.parent = raiz
    o["choca"] = choca
    return o


def _arco(n, suf, s, yc, r, x0, x1, col, raiz, choca):
    """Paso de rueda negro: medio tubo y tapa interior."""
    mat = materiales.pbr("veh_paso_rueda", "#060607", rugosidad=.95)
    bm = bmesh.new()
    ra, pasos = r + .045, 24
    filas = []
    for x in (x0 - .06, (x0 + x1) / 2, x1 - .045):
        filas.append([bm.verts.new((s * x, yc + ra * math.cos(a), r + ra * math.sin(a)))
                      for a in np.linspace(-.12, math.pi + .12, pasos)])
    for a, b in zip(filas, filas[1:]):
        for i in range(pasos - 1):
            bm.faces.new((a[i], a[i + 1], b[i + 1], b[i]))
    bm.faces.new(filas[0])
    _objeto(col, raiz, f"veh_{n}_paso_{suf}", bm, [mat], choca=choca)


def _plano_de_vista(vista, p0, p1, dy):
    """Plano de corte que contiene la arista p0-p1 (en coordenadas de vista) y la dirección de la mirada."""
    eje, _ = _Sup.EJE[vista]
    if eje == 0:
        a, b = Vector((0, p0[0] + dy, p0[1])), Vector((0, p1[0] + dy, p1[1]))
        d = Vector((1, 0, 0))
    else:
        a, b = Vector((p0[0], 0, p0[1])), Vector((p1[0], 0, p1[1]))
        d = Vector((0, 1, 0))
    return a, (b - a).normalized().cross(d), b


def _cortar(o, vista, poli, dy, minimo, rango=None):
    """Bisela la malla por el contorno para que el borde quede limpio; devuelve la máscara de caras de dentro."""
    bm = bmesh.new()
    bm.from_mesh(o.data)
    eje, s = _Sup.EJE[vista]

    def vale(f):
        c = f.calc_center_median()
        f.normal_update()
        if f.normal[eje] * s <= minimo:
            return False
        if eje == 0:
            return c.x * s > .42
        if rango:
            return rango[0] < c.y - dy < rango[1]
        return (c.y - dy) * s > (.9 if vista == "tra" else .25)

    for p0, p1 in zip(poli, poli[1:] + poli[:1]):
        co, no, fin = _plano_de_vista(vista, p0, p1, dy)
        arista = fin - co
        largo2 = arista.length_squared
        caras = []
        for f in bm.faces:
            c = f.calc_center_median()
            d = c - co
            d[eje] = 0
            t = max(0, min(1, d.dot(arista) / largo2))
            if (d - arista * t).length < .045 and vale(f):
                caras.append(f)
        if caras:
            geom = list({v for f in caras for v in f.verts}) + list({e for f in caras for e in f.edges}) + caras
            bmesh.ops.bisect_plane(bm, geom=geom, plane_co=co, plane_no=no, dist=1e-5)
    bm.to_mesh(o.data)
    bm.free()
    c, nor = _datos_caras(o.data)
    m, a, z = _mascara_vista(c, nor, vista, dy, minimo, rango)
    return m & _en_poligono(a, z, poli)


def _junta(n, nombre, vista, poli, sup, col, raiz, radio=.011, desde=None):
    """Goma fina que sigue el contorno de la ventana, pegada a la chapa: tapa el corte."""
    pts = []
    for p0, p1 in zip(poli, poli[1:] + poli[:1]):
        pasos = max(2, int(math.dist(p0, p1) / .015))
        for i in range(pasos):
            t = i / pasos
            a, z = p0[0] + (p1[0] - p0[0]) * t, p0[1] + (p1[1] - p0[1]) * t
            hit, normal = sup.punto(vista, a, z, desde)
            if hit is not None:
                pts.append(hit + normal * .003)
    if len(pts) < 4:
        return None
    A = np.array(pts)
    for _ in range(10):
        A = (np.roll(A, 1, 0) + 2 * A + np.roll(A, -1, 0)) / 4
    bm = bmesh.new()
    anillos, K, N = [], 6, len(A)
    for i in range(N):
        t = Vector(A[(i + 1) % N] - A[i - 1]).normalized()
        u = t.orthogonal().normalized()
        v = t.cross(u)
        if anillos:
            u = (prev - t * prev.dot(t)).normalized()
            v = t.cross(u)
        prev = u
        anillos.append([bm.verts.new(Vector(A[i]) + (u * math.cos(k * 2 * math.pi / K) + v * math.sin(k * 2 * math.pi / K)) * radio)
                        for k in range(K)])
    for i in range(N):
        a, b = anillos[i], anillos[(i + 1) % N]
        # la torsión al cerrar el anillo se corrige emparejando el vértice más cercano
        off = min(range(K), key=lambda o_: (a[0].co - b[o_].co).length) if i == N - 1 else 0
        for k in range(K):
            bm.faces.new((a[k], a[(k + 1) % K], b[(k + 1 + off) % K], b[(k + off) % K]))
    return _objeto(col, raiz, nombre, bm, [materiales.pbr("veh_junta", "#0D0E10", rugosidad=.55)], choca=True)


def _unir(objetos, nombre):
    """Une mallas sin bpy.ops; conserva materiales y UV."""
    base = objetos[0]
    mats = []
    bm = bmesh.new()
    for o in objetos:
        inicio = len(bm.faces)
        bm.from_mesh(o.data)
        bm.faces.ensure_lookup_table()
        for f in bm.faces[inicio:]:
            m = o.data.materials[f.material_index]
            if m not in mats:
                mats.append(m)
            f.material_index = mats.index(m)
    me = bpy.data.meshes.new(nombre)
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(m)
    viejas = [o.data for o in objetos]
    base.data = me
    for o in objetos[1:]:
        bpy.data.objects.remove(o)
    for v in viejas:
        bpy.data.meshes.remove(v)
    me.name = base.name = nombre
    return base


def _ventanas(n, cfg, cuerpo, col, raiz, sup):
    vidrios, juntas = [], []
    lista = []
    for clave, poli in cfg["lateral"].items():
        for vista in ("izq", "der"):
            lista.append((f"{clave}_{vista}", vista, poli, clave in cfg["abiertas"], .25))
    lista.append(("parabrisas", "fre", cfg["parabrisas"], False, .12))
    lista.append(("luneta", "tra", cfg["luneta"], False, .12))
    for nombre, vista, poli, abierta, minimo in lista:
        # en la vista derecha la y de la vista es la misma: el coche es simétrico
        rango = cfg.get("luneta_y") if nombre == "luneta" else None
        mask = _cortar(cuerpo, vista, poli, cfg["dy"], .5 if rango else minimo, rango)
        if not mask.any():
            print("ventana vacía", nombre)
            continue
        q = _separar(cuerpo, mask, f"veh_{n}_v_{nombre}", col, raiz)
        print("ventana", nombre, int(mask.sum()))
        if abierta:
            me = q.data
            bpy.data.objects.remove(q)
            bpy.data.meshes.remove(me)
        else:
            vidrios.append(q)
        desde = cfg["dy"] + rango[0] if rango else None
        j = _junta(n, f"veh_{n}_j_{nombre}", vista, poli, sup, col, raiz, cfg.get("radio_junta", .011), desde)
        if j:
            juntas.append(j)
    cr = _unir(vidrios, f"veh_{n}_cristales")
    cr.data.materials.clear()
    cr.data.materials.append(materiales.cristal("veh_cristal", "#CFDEE3", .95))
    cr.data.polygons.foreach_set("material_index", np.zeros(len(cr.data.polygons), np.int32))
    cr["choca"] = True
    g = _unir(juntas, f"veh_{n}_juntas")
    g["choca"] = True


def _abombar(me):
    """Cada faro queda como un cristal liso: se suaviza sin mover el borde y se adelanta un poco."""
    bm = bmesh.new()
    bm.from_mesh(me)
    dentro = [v for v in bm.verts if not v.is_boundary]
    for _ in range(25):
        bmesh.ops.smooth_vert(bm, verts=dentro, factor=.6, use_axis_x=True, use_axis_y=True, use_axis_z=True)
    for v in dentro:
        v.co.y += .012
    bm.to_mesh(me)
    bm.free()


# metros desde el morro (o la cola) hasta donde llegan los faros y pilotos de cada coche
HONDO_LUCES = {"suv": dict(faros=.74, pilotos=.48), "hatch": dict(faros=.32), "sedan": dict(faros=.61), "cupe": dict(faros=.54),
               "sheriff": dict(faros=.60, pilotos=.60), "grua": dict(faros=.40, pilotos=1.50)}


def _pasos_negros(n, cfg, cuerpo):
    """Interior de los pasos de rueda en negro mate cuando la textura los trae blancos (`pasos_negros=True`)."""
    me = cuerpo.data
    c, nor = _datos_caras(me)
    me.materials.append(materiales.pbr("veh_paso_rueda", "#060607", rugosidad=.95))
    k = len(me.materials) - 1
    idx = np.empty(len(me.polygons), np.int32)
    me.polygons.foreach_get("material_index", idx)
    x = np.abs(c[:, 0])
    for ey in cfg["ejes"]:
        v = np.c_[np.zeros(len(c)), ey - c[:, 1], cfg["radio"] - c[:, 2]]
        d = np.linalg.norm(v, axis=1)
        hacia = (v * nor).sum(1) / np.maximum(d, 1e-6)
        idx[(d < .74) & (x > .25) & (x < .955) & ((hacia > .25) | ((np.abs(nor[:, 0]) > .6) & (x < .80) & (d < .60)))] = k
    me.polygons.foreach_set("material_index", idx)
    me.update()


def _luces(n, cfg, cuerpo, col, raiz):
    base = cuerpo.data.materials[0]

    def material(nombre, color=None, tinte=1.0):
        m = base.copy()
        m.name = f"veh_{n}_{nombre}"
        nt = m.node_tree
        b = nt.nodes["Principled BSDF"]
        e = b.inputs["Emission Color"]
        if cfg.get("repintar") or (cfg.get("faro_liso") and nombre == "faros"):
            rojo = nombre == "pilotos"
            b.inputs["Base Color"].default_value = materiales._color("#7A0A0A" if rojo else "#AEB8C2")
            b.inputs["Metallic"].default_value = .4 if rojo else 1.0
            b.inputs["Roughness"].default_value = .08 if rojo else .16
            b.inputs["Coat Weight"].default_value = 1.0
            for entrada in ("Base Color", "Roughness", "Metallic", "Normal"):
                for li in list(b.inputs[entrada].links):
                    nt.links.remove(li)
            e.default_value = materiales._color("#FF1508" if rojo else "#FFF1CF")
            b.inputs["Emission Strength"].default_value = 0.0
            return m
        tex = next(x for x in nt.nodes if x.type == "TEX_IMAGE" and x.image.name.endswith("_albedo"))
        for li in list(e.links):
            nt.links.remove(li)
        if color:
            mx = nt.nodes.new("ShaderNodeMix")
            mx.data_type, mx.blend_type = "RGBA", "MIX"
            mx.inputs[0].default_value = tinte
            nt.links.new(tex.outputs["Color"], mx.inputs[6])
            mx.inputs[7].default_value = materiales._color(color)
            nt.links.new(mx.outputs[2], e)
        else:
            nt.links.new(tex.outputs["Color"], e)
        b.inputs["Emission Strength"].default_value = 0.0
        return m

    def sacar(nombre, mask, mat):
        if not mask.any():
            print("luz vacía", nombre)
            return
        q = _separar(cuerpo, mask, f"veh_{n}_{nombre}", col, raiz)
        q.data.materials.clear()
        q.data.materials.append(mat)
        q.data.polygons.foreach_set("material_index", np.zeros(len(q.data.polygons), np.int32))
        q["choca"] = True
        if nombre == "faros" and cfg.get("faro_liso"):
            _abombar(q.data)

    for nombre, vista, color, tinte in (("faros", "fre", "#FFF1CF", .7), ("pilotos", "tra", "#FF0500", .96)):
        polis = cfg.get(nombre)
        if not polis:
            continue
        total = None
        for poli in polis:
            m = _cortar(cuerpo, vista, poli, cfg["dy"], .05)
            total = m if total is None else np.concatenate([total, np.zeros(len(m) - len(total), bool)]) | m
        # los cortes renumeran las caras: se recalcula todo al final
        c, nor = _datos_caras(cuerpo.data)
        total = np.zeros(len(c), bool)
        for poli in polis:
            mv, a, z = _mascara_vista(c, nor, vista, cfg["dy"], -.35)     # los faros envuelven la esquina
            total |= mv & _en_poligono(a, z, poli)
        if total.any():                                                      # caras del paso de rueda que caen en la misma vista: no son luz
            y = c[:, 1] * (1 if vista == "fre" else -1)
            total &= y > y[total].max() - HONDO_LUCES.get(n, {}).get(nombre, .75)
        sacar(nombre, total, material(nombre, color, tinte))
    colores = {"sirena_roja": "#FF1206", "sirena_azul": "#0B4BFF", "ambar": "#FF9A00"}
    for nombre, (rx, ry, rz) in cfg.get("sirenas", {}).items():
        c, _ = _datos_caras(cuerpo.data)
        y = c[:, 1] - cfg["dy"]
        m = (c[:, 0] > rx[0]) & (c[:, 0] < rx[1]) & (y > ry[0]) & (y < ry[1]) & (c[:, 2] > rz[0]) & (c[:, 2] < rz[1])
        sacar(nombre, m, material(nombre, colores[nombre], .8))


# ---------- rótulos

def _estrella(radio):
    bm = bmesh.new()
    pts = [(radio * (1 if i % 2 == 0 else .44) * math.sin(i * math.pi / 5),
            radio * (1 if i % 2 == 0 else .44) * math.cos(i * math.pi / 5)) for i in range(10)]
    c = bm.verts.new((0, 0, 0))
    v = [bm.verts.new((x, y, 0)) for x, y in pts]
    for i in range(10):
        bm.faces.new((c, v[i], v[(i + 1) % 10]))
    for i in range(5):                                  # bolitas en las puntas
        a = i * 2 * math.pi / 5
        cx, cy = radio * math.sin(a), radio * math.cos(a)
        bola = [bm.verts.new((cx + radio * .11 * math.cos(k * math.pi / 6), cy + radio * .11 * math.sin(k * math.pi / 6), 0.0004))
                for k in range(12)]
        bm.faces.new(bola)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    bmesh.ops.subdivide_edges(bm, edges=bm.edges, cuts=6, use_grid_fill=True)
    return bm


def _texto(texto, alto, ancho_max):
    cu = bpy.data.curves.new("t", "FONT")
    cu.body = texto
    cu.font = bpy.data.fonts.load(rutas.fuente("Archivo-Black-400.ttf"), check_existing=True)
    cu.size = alto / .72
    cu.align_x, cu.align_y = "CENTER", "BOTTOM_BASELINE"
    cu.space_character = 1.06
    o = bpy.data.objects.new("t", cu)
    bpy.context.scene.collection.objects.link(o)
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(o.evaluated_get(dg), depsgraph=dg)
    bpy.data.objects.remove(o)
    bm = bmesh.new()
    bm.from_mesh(me)
    bpy.data.meshes.remove(me)
    xs = [v.co.x for v in bm.verts]
    ancho = max(xs) - min(xs)
    k = min(1.0, ancho_max / ancho)
    for v in bm.verts:
        v.co.x = (v.co.x - (max(xs) + min(xs)) / 2) * k
        v.co.y -= alto / 2
    bmesh.ops.triangulate(bm, faces=bm.faces)
    for _ in range(3):
        largas = [e for e in bm.edges if e.calc_length() > .02]
        if largas:
            bmesh.ops.subdivide_edges(bm, edges=largas, cuts=2)
            bmesh.ops.triangulate(bm, faces=bm.faces)
    return bm


def _pegar(bm, vista, centro, sup, separacion):
    """Proyecta una malla plana (x a la derecha, y arriba) sobre la chapa vista desde `vista`."""
    f = {"izq": izq, "der": der, "fre": fre, "tra": tra}[vista]
    a0, z0 = f(*centro)
    sentido = {"izq": -1, "der": 1, "fre": -1, "tra": 1}[vista]
    ultimo = None
    for v in bm.verts:
        hit, normal = sup.punto(vista, a0 + v.co.x * sentido, z0 + v.co.y)
        if hit is None:
            hit, normal = ultimo
        ultimo = (hit, normal)
        eje, s = _Sup.EJE[vista]
        hit = hit.copy()
        hit[eje] += s * (separacion + v.co.z)
        v.co = hit


def _plantar(bm, vista, centro, sup, separacion):
    """Placa plana delante de lo más saliente (parrillas y defensas, donde proyectar deforma)."""
    f = {"izq": izq, "der": der, "fre": fre, "tra": tra}[vista]
    a0, z0 = f(*centro)
    eje, s = _Sup.EJE[vista]
    hits = [sup.punto(vista, a0 + dx, z0 + dz)[0] for dx in (-.08, -.04, 0, .04, .08) for dz in (-.06, 0, .06)]
    fondo = max(h[eje] * s for h in hits if h is not None) * s
    sentido = {"izq": -1, "der": 1, "fre": -1, "tra": 1}[vista]
    for v in bm.verts:
        p = Vector((0, 0, z0 + v.co.y))
        p[1 - eje] = a0 + v.co.x * sentido + (sup.dy if eje == 0 else 0)
        p[eje] = fondo + s * (separacion + v.co.z)
        v.co = p


def _alisar(o, cfg):
    """Aplana relieves con pinta de emblema."""
    for vista, poli in cfg.get("alisar", []):
        bm = bmesh.new()
        bm.from_mesh(o.data)
        eje, s = _Sup.EJE[vista]
        hondo = [(v.co.y - cfg["dy"]) * s for v in bm.verts if _en_poligono(np.array(v.co.x), np.array(v.co.z), poli)]
        lim = max(hondo) - .12
        vs = [v for v in bm.verts if (v.co.y - cfg["dy"]) * s > lim
              and _en_poligono(np.array(v.co.x), np.array(v.co.z), poli)]
        for _ in range(80):
            bmesh.ops.smooth_vert(bm, verts=vs, factor=.6, use_axis_y=True)
        bm.to_mesh(o.data)
        bm.free()


def _rotulos(n, cfg, col, raiz, sup):
    oro = materiales.pbr("veh_oro", "#E7AE2C", rugosidad=.28, metal=.85)
    borde = materiales.pbr("veh_oro_borde", "#3A2A08", rugosidad=.5)
    blanco = materiales.pbr("veh_rotulo_blanco", "#F6F5EF", rugosidad=.35, barniz=.5)
    sombra = materiales.pbr("veh_rotulo_sombra", "#0C1712", rugosidad=.5)
    partes = []
    for i, r in enumerate(cfg.get("rotulos", [])):
        if r[0] == "estrella":
            _, vista, centro, radio = r[:4]
            capas = [(_estrella(radio * 1.13), borde, .004), (_estrella(radio), oro, .007)]
        else:
            _, vista, centro, texto, alto, ancho = r
            s = _texto(texto, alto, ancho)
            capas = [(_texto(texto, alto, ancho), blanco, .007)]
            for v in s.verts:
                v.co.x += .009
                v.co.y -= .011
            capas.insert(0, (s, sombra, .004))
        for k, (bm, mat, sep) in enumerate(capas):
            if "placa" in r:
                _plantar(bm, vista, centro, sup, sep)
            else:
                _pegar(bm, vista, centro, sup, sep)
            partes.append(_objeto(col, raiz, f"veh_{n}_r{i}_{k}", bm, [mat], suave=False, choca=True))
    if partes:
        _unir(partes, f"veh_{n}_rotulos")["choca"] = True


# ---------- interior

def _caja(bm, centro, tam, bisel=.03, giro_x=0.0, mat=0):
    g = bmesh.ops.create_cube(bm, size=1.0)
    verts = g["verts"]
    bmesh.ops.scale(bm, vec=tam, verts=verts)
    if bisel:
        aristas = list({e for v in verts for e in v.link_edges})
        r = bmesh.ops.bevel(bm, geom=aristas, offset=min(bisel, min(tam) * .45), segments=3, profile=.6, affect="EDGES")
        verts = list({v for f in r["faces"] for v in f.verts} | {v for v in verts if v.is_valid})
    caras = {f for v in verts for f in v.link_faces}
    for f in caras:
        f.material_index = mat
    todos = list({v for f in caras for v in f.verts})
    bmesh.ops.rotate(bm, verts=todos, matrix=Matrix.Rotation(giro_x, 3, "X"))
    bmesh.ops.translate(bm, verts=todos, vec=centro)


def _interior(n, cfg, col, raiz):
    gris = materiales.pbr("veh_tapiz", "#34363B", rugosidad=.82, relieve=.2, escala_relieve=90)
    negro = materiales.pbr("veh_plastico_int", "#17181B", rugosidad=.5)
    claro = materiales.pbr("veh_tapiz_claro", "#55585E", rugosidad=.85)
    d = cfg["dy"]
    c = cfg["conductor"]
    cy, cz, W = c["y"] + d, c["z"], cfg["ancho"]
    ty, tz = cfg["tablero"]
    piso, fondo = cfg["piso"], cfg["fondo"] + d
    bm = bmesh.new()
    # piso y mamparas
    _caja(bm, (0, (fondo + ty + .55 + d) / 2, piso - .03), (W * 2, ty + d + .55 - fondo, .06), .02, mat=1)
    _caja(bm, (0, ty + d + .50, (piso + tz) / 2 - .05), (W * 1.9, .05, tz - piso - .1), .02, mat=1)
    # salpicadero
    _caja(bm, (0, ty + d + .14, tz - .11), (W * 1.92, .30, .20), .08, mat=1)
    _caja(bm, (c["x"], ty + d + .03, tz - .01), (.40, .14, .10), .045, mat=1)
    _caja(bm, (0, ty + d - .03, tz - .28), (.34, .12, .26), .04, mat=0)
    _caja(bm, (0, cy + .2, piso + .14), (.22, .75, .26), .06, mat=0)
    # asientos delanteros
    for s in (-1, 1):
        x = s * abs(c["x"])
        _caja(bm, (x, cy + .05, cz - .13), (.50, .50, .14), .06, mat=0)
        _caja(bm, (x, cy + .05, (piso + cz - .2) / 2), (.34, .40, max(cz - .2 - piso, .04)), .02, mat=1)
        _caja(bm, (x, cy - .28, cz + .20), (.50, .14, .66), .065, math.radians(12), 0)
        _caja(bm, (x, cy - .28, cz + .21), (.30, .16, .50), .06, math.radians(12), 2)
        _caja(bm, (x, cy - .38, cz + .60), (.24, .11, .17), .05, math.radians(8), 0)
    by = cy - .98
    if cfg.get("banca", True):
        _caja(bm, (0, by + .06, cz - .12), (W * 1.75, .48, .17), .07, mat=0)
        _caja(bm, (0, by - .26, cz + .22), (W * 1.75, .15, .62), .07, math.radians(14), 0)
        for s in (-1, 1):
            _caja(bm, (s * .34, by - .36, cz + .58), (.24, .10, .15), .045, mat=0)
    o = _objeto(col, raiz, f"veh_{n}_interior", bm, [gris, negro, claro], choca=True)

    vx, vy, vz = cfg["volante"]
    vy += d
    incl = math.radians(68)
    bm = bmesh.new()
    R, r, N, K = .175, .024, 40, 10
    aro = [[bm.verts.new(((R + r * math.cos(k * 2 * math.pi / K)) * math.cos(i * 2 * math.pi / N),
                          (R + r * math.cos(k * 2 * math.pi / K)) * math.sin(i * 2 * math.pi / N),
                          r * math.sin(k * 2 * math.pi / K))) for k in range(K)] for i in range(N)]
    for i in range(N):
        a, b = aro[i], aro[(i + 1) % N]
        for k in range(K):
            bm.faces.new((a[k], b[k], b[(k + 1) % K], a[(k + 1) % K]))
    _caja(bm, (0, 0, -.012), (R * 2, .045, .028), .012)
    _caja(bm, (0, -R / 2, -.012), (.045, R, .028), .012)
    _caja(bm, (0, 0, 0), (.12, .10, .05), .022)
    _caja(bm, (0, 0, -.16), (.05, .05, .30), .015)
    v = _objeto(col, raiz, f"veh_{n}_volante", bm, [negro])
    v.location = (vx, vy, vz)
    v.rotation_mode = "ZYX"
    v.rotation_euler = (incl, 0, 0)

    def vacio(nombre, pos):
        e = bpy.data.objects.new(f"veh_{n}_{nombre}", None)
        e.empty_display_size = .15
        e.location = pos
        col.objects.link(e)
        e.parent = raiz

    # relleno suave bajo el techo: el conductor se lee desde fuera también a contraluz
    luz = bpy.data.lights.new(f"veh_{n}_luz_cabina", "AREA")
    luz.energy, luz.color, luz.shape, luz.size, luz.size_y = 7.0, (1.0, .96, .9), "RECTANGLE", W * 1.2, .5
    lo = bpy.data.objects.new(f"veh_{n}_luz_cabina", luz)
    col.objects.link(lo)
    lo.parent = raiz
    lo.location = (0, cy + .28, cz + .86)
    lo.rotation_euler = (math.radians(-32), 0, 0)
    lo.visible_camera = lo.visible_glossy = lo.visible_transmission = False

    vacio("asiento", (c["x"], cy, cz))
    vacio("volante_ancla", (vx, vy, vz))
    return o


def _grietas(n, cfg, col, raiz, sup, lado=0.0):
    """Telaraña de líneas claras sobre el parabrisas; oculta hasta el choque."""
    rng = np.random.default_rng(23)
    poli = cfg["parabrisas"]
    pa = np.array(poli)
    x0, z0 = pa.min(0)
    x1, z1 = pa.max(0)
    centro = np.array([cfg["conductor"]["x"] * -.55, z0 + (z1 - z0) * .42])
    lineas = []
    angulos = np.sort(rng.uniform(0, 2 * math.pi, 13))
    radios = []
    for a in angulos:
        p = centro.copy()
        pts = [p.copy()]
        ang = a
        for _ in range(int(rng.integers(7, 14))):
            ang += rng.normal(0, .18)
            p = p + .065 * np.array([math.cos(ang), math.sin(ang)])
            pts.append(p.copy())
        lineas.append(pts)
        radios.append(pts)
    for anillo in (2, 4, 7):
        for a, b in zip(radios, radios[1:] + radios[:1]):
            if rng.random() < .75 and len(a) > anillo and len(b) > anillo:
                m = (a[anillo] + b[anillo]) / 2 + rng.normal(0, .012, 2)
                lineas.append([a[anillo], m, b[anillo]])
    bm = bmesh.new()
    for pts in lineas:
        finos = []
        for p, q in zip(pts, pts[1:]):
            for t in np.linspace(0, 1, 5)[:-1]:
                finos.append(p + (q - p) * t)
        finos.append(pts[-1])
        prev = None
        for i, p in enumerate(finos):
            if not _en_poligono(np.array(p[0]), np.array(p[1]), poli):
                prev = None
                continue
            d = finos[min(i + 1, len(finos) - 1)] - finos[max(i - 1, 0)]
            d = d / (np.linalg.norm(d) + 1e-9)
            w = .0018 * (1 - .65 * i / len(finos))
            par = []
            for s in (-1, 1):
                q = p + s * w * np.array([-d[1], d[0]])
                hit, _n = sup.punto("fre", q[0], q[1])
                par.append(None if hit is None else bm.verts.new(hit + Vector((0, .006, .004))))
            if None in par:
                prev = None
                continue
            if prev:
                bm.faces.new((prev[0], par[0], par[1], prev[1]))
            prev = par
    m = materiales.pbr("veh_grieta", "#E8F2F5", rugosidad=.2, emision="#DDEBF0", fuerza=.25)
    o = _objeto(col, raiz, f"veh_{n}_grietas_cristal", bm, [m], suave=False, choca=True)
    o.hide_render = o.hide_viewport = True
    return o


def _material_carroceria(m, n):
    """Interior gris por la cara de atrás y raspones con chapa desnuda donde se arruga."""
    nt = m.node_tree
    nodos, l = nt.nodes, nt.links
    pintura = nodos["Principled BSDF"]
    salida = next(x for x in nodos if x.type == "OUTPUT_MATERIAL")

    def mat(op, *valores):
        return materiales.opera(nodos, l, op, *valores)

    for li in list(pintura.inputs["Roughness"].links):      # pintura de dibujo animado: sin espejo ruidoso
        origen = li.from_socket
        nt.links.remove(li)
        l.new(mat("MAXIMUM", origen, .26), pintura.inputs["Roughness"])

    dano = nodos.new("ShaderNodeValue")
    dano.name = "dano"
    dano.outputs[0].default_value = 0.0
    at = nodos.new("ShaderNodeAttribute")
    at.attribute_name = "arrugado"
    tc = nodos.new("ShaderNodeTexCoord")
    mp = nodos.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (9, 2.2, 14)       # rayas alargadas a lo largo del golpe
    l.new(tc.outputs["Object"], mp.inputs["Vector"])
    ru = nodos.new("ShaderNodeTexNoise")
    ru.inputs["Scale"].default_value = 1.0
    ru.inputs["Detail"].default_value = 7
    ru.inputs["Roughness"].default_value = .68
    l.new(mp.outputs[0], ru.inputs["Vector"])
    raspa = mat("GREATER_THAN", mat("ADD", ru.outputs["Fac"], mat("MULTIPLY", at.outputs["Fac"], .10)), .785)
    zona = mat("GREATER_THAN", at.outputs["Fac"], .45)
    f = mat("MULTIPLY", mat("MULTIPLY", raspa, zona), dano.outputs[0])
    chapa = nodos.new("ShaderNodeBsdfPrincipled")
    chapa.inputs["Base Color"].default_value = materiales._color("#5E6268")
    chapa.inputs["Metallic"].default_value = .45
    chapa.inputs["Roughness"].default_value = .6
    m1 = nodos.new("ShaderNodeMixShader")
    l.new(f, m1.inputs[0])
    l.new(pintura.outputs[0], m1.inputs[1])
    l.new(chapa.outputs[0], m1.inputs[2])
    dentro = nodos.new("ShaderNodeBsdfPrincipled")
    dentro.inputs["Base Color"].default_value = materiales._color("#303237")
    dentro.inputs["Roughness"].default_value = .9
    geo = nodos.new("ShaderNodeNewGeometry")
    m2 = nodos.new("ShaderNodeMixShader")
    l.new(geo.outputs["Backfacing"], m2.inputs[0])
    l.new(m1.outputs[0], m2.inputs[1])
    l.new(dentro.outputs[0], m2.inputs[2])
    l.new(m2.outputs[0], salida.inputs["Surface"])


def _repintar(n, cfg, cuerpo, col, raiz, sup):
    """Textura inservible: carrocería de color plano, zonas negras y placas cortadas por contorno."""
    me = cuerpo.data
    bm = bmesh.new()
    bm.from_mesh(me)
    for _ in range(6):
        bmesh.ops.smooth_vert(bm, verts=[v for v in bm.verts if not v.is_boundary], factor=.45,
                              use_axis_x=True, use_axis_y=True, use_axis_z=True)
    bm.to_mesh(me)
    bm.free()
    pintura = materiales.pbr(f"veh_{n}_pintura_plana", cfg["repintar"], rugosidad=.3, metal=.35, barniz=1.0)
    negro = materiales.pbr(f"veh_{n}_negro", "#101113", rugosidad=.42)
    blanco = materiales.pbr(f"veh_{n}_placa", "#E9EBEC", rugosidad=.4)
    me.materials.clear()
    me.materials.append(pintura)
    me.polygons.foreach_set("material_index", np.zeros(len(me.polygons), np.int32))
    for clave, mat in (("negro", negro), ("placas", blanco)):
        for vista, poli in cfg.get(clave, []):
            mask = _cortar(cuerpo, vista, poli, cfg["dy"], .08)
            if mat.name not in [m.name for m in cuerpo.data.materials]:
                cuerpo.data.materials.append(mat)
            idx = [m.name for m in cuerpo.data.materials].index(mat.name)
            mi = np.empty(len(cuerpo.data.polygons), np.int32)
            cuerpo.data.polygons.foreach_get("material_index", mi)
            mi[mask] = idx
            cuerpo.data.polygons.foreach_set("material_index", mi)


def _ruedas_prestadas(n, cfg, col, raiz):
    """Cambia las ruedas propias por las de otro vehículo ya construido (textura limpia)."""
    de, sufijos = cfg["ruedas_de"], ("DI", "DD", "TI", "TD")
    with bpy.data.libraries.load(str(rutas.LIB / f"veh_{de}.blend"), link=False) as (_o, destino):
        destino.objects = [f"veh_{de}_rueda_{s}" for s in sufijos]     # de una vez: comparten texturas
    for suf, o in zip(sufijos, destino.objects):
        vieja = bpy.data.objects[f"veh_{n}_rueda_{suf}"]
        pos, me_vieja = vieja.location.copy(), vieja.data
        ancho = float(np.ptp(_coords(me_vieja)[:, 0]))
        bpy.data.objects.remove(vieja)
        bpy.data.meshes.remove(me_vieja)
        k = cfg["radio"] / o["radio"]
        o.data.transform(Matrix.Diagonal((ancho / float(np.ptp(_coords(o.data)[:, 0])), k, k, 1)))
        o.name = o.data.name = f"veh_{n}_rueda_{suf}"
        col.objects.link(o)
        o.parent = raiz
        o.location = pos
        o["radio"] = cfg["radio"]


def construir(n):
    cfg = dict(CONFIG[n])
    col, raiz, cuerpo = _cargar(n, cfg)
    _decimar(cuerpo, cfg.get("caras", 230000))
    _alisar(cuerpo, cfg)
    sup = _Sup(cuerpo.data, cfg["dy"])
    if not cfg.get("repintar"):
        _borrar_rotulos(cuerpo, cfg)
    _ruedas_separadas(n, cfg, cuerpo, col, raiz)
    if cfg.get("repintar"):
        _repintar(n, cfg, cuerpo, col, raiz, sup)
    _ventanas(n, cfg, cuerpo, col, raiz, sup)
    _luces(n, cfg, cuerpo, col, raiz)
    if cfg.get("faro_liso"):                               # marco oscuro que encuadra cada faro
        for i, poli in enumerate(cfg["faros"]):
            _junta(n, f"veh_{n}_marco_faro_{i}", "fre", poli, sup, col, raiz, .012)
    _rotulos(n, cfg, col, raiz, sup)
    _interior(n, cfg, col, raiz)
    _grietas(n, cfg, col, raiz, sup)
    cuerpo["choca"] = True
    for m in cuerpo.data.materials:
        _material_carroceria(m, n)
    if cfg.get("pasos_negros"):
        _pasos_negros(n, cfg, cuerpo)
    if cfg.get("ruedas_de"):
        _ruedas_prestadas(n, cfg, col, raiz)
    frente = float(_coords(cuerpo.data)[:, 1].max())
    for o in col.objects:
        if o.type == "MESH" and o.name.endswith("_faros"):
            frente = max(frente, float(_coords(o.data)[:, 1].max()))
    raiz["frente"], raiz["alto_capo"], raiz["lado"] = frente, cfg["alto_capo"], 0.0
    raiz["tronco_y"] = frente - .75 + RADIO_TRONCO
    for o in col.objects:
        if o.type == "MESH" and o.get("choca"):
            _clave_forma(o, frente, cfg["alto_capo"], 0.0).value = 0.0
    for m in list(bpy.data.materials):
        if not m.users:
            bpy.data.materials.remove(m)
    destino = biblioteca.guardar(f"veh_{n}")
    print("GUARDADO", destino, {o.name: len(o.data.polygons) for o in col.objects if o.type == "MESH"})


if __name__ == "__main__":
    for nombre in (sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []):
        construir(nombre)
