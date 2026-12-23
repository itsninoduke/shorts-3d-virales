"""Lugar «llanura»: un buzón solo en medio del trigo, con un árbol a lo lejos."""
import math


def _sobre(k, x, y, z, giro=0.0):
    """Sobre blanco con su sello rojo."""
    s = k.caja("buzon_sobre", (0.24, 0.02, 0.16), (x, y, z), k.figura_mat("#fbf8ee"))
    s.rotation_euler = (0, math.radians(giro), 0)
    sello = k.caja("buzon_sello", (0.05, 0.012, 0.05), (0, -0.014, 0), k.figura_mat("#d63a3a"), s)
    return s, sello


def _buzon(k, abierto, cartas):
    madera, azul = k.figura_mat("#8a5a3a"), k.figura_mat("#2a6fd6")
    k.caja("buzon_poste", (0.12, 0.12, 1.0), (0, 0, 0.5), madera)
    k.caja("buzon_cuerpo", (0.52, 0.62, 0.26), (0, 0, 1.13), azul)
    k.cilindro("buzon_lomo", (0, 0, 1.26), 0.26, 0.62, azul, eje="y")
    k.caja("buzon_bandera_asta", (0.03, 0.05, 0.42), (0.30, -0.05, 1.36), k.figura_mat("#d63a3a"))
    k.caja("buzon_bandera", (0.03, 0.22, 0.13), (0.30, 0.04, 1.51), k.figura_mat("#d63a3a"))
    if abierto:  # tapa bajada y boca oscura: se ve que no hay nada dentro
        k.cilindro("buzon_boca", (0, -0.312, 1.24), 0.21, 0.012, k.figura_mat("#14213d"), eje="y")
        tapa = k.caja("buzon_tapa", (0.46, 0.36, 0.03), (0, -0.47, 0.99), azul)
        tapa.rotation_euler = (math.radians(12), 0, 0)
    else:
        k.caja("buzon_ranura", (0.26, 0.012, 0.05), (0, -0.316, 1.30), k.figura_mat("#14213d"))
    if cartas:
        for x, z, giro in ((-0.14, 1.36, -24), (0.02, 1.40, 6), (0.15, 1.33, 27), (-0.04, 1.17, -8)):
            _sobre(k, x, -0.335 - 0.004 * abs(giro) / 9, z, giro)


def construir(k, plano):
    k.suelo((900, 900))
    for lado in (-1, 1):
        x = 3.0
        for i in range(8):
            ancho = 40 if i % 2 == 0 else 28
            k.trigal(lado * (x + ancho / 2), ancho, 900, tono=i % 3)
            x += ancho
    for x0, x1 in ((-3.0, -1.7), (1.4, 3.0)):
        k.hierba(((x0, -4), (x1, 14)), 40, semilla=19)
    k.arbol((6.5, 16, 0), alto=6.0, semilla=13)
    beat = plano.get("beat")
    _buzon(k, abierto=beat == 7, cartas=beat in (1, 2, 3))
    if beat == 8:  # la carta, metida en la gorra del granjero
        _sobre(k, -0.72, -0.17, 1.55, 24)
    return {"buzon": (0, 0, 1.2), "centro": (0, 0, 1.2), "actor": (-0.85, 0.1), "ancho_ref": 1.0}
