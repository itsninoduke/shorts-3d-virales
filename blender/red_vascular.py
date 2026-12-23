"""Red vascular densa de cuerpo entero (W25 v1): colonización del espacio (Runions et al. 2007, idea pública) dentro de un volumen.

Sin bpy: se prueba en tests. Entrada: nube de atractores dentro del cuerpo y troncos semilla (arterias grandes que siguen
los huesos). Salida: lista de ramas [(puntos, radios, profundidad)] lista para curvas Blender. Radios por ley de la
tubería (r^e = suma r_hijo^e, e = 2,4), con el radio de punta fijo.

Determinista con `semilla`. Si mathutils está disponible (dentro de Blender) usa su KDTree; si no, fuerza bruta en numpy.
"""
import math
import random

import numpy as np

try:
    from mathutils.kdtree import KDTree as _KD
except Exception:                      # fuera de Blender
    _KD = None


def _vecinos(nodos, ptos, radio):
    """Para cada punto, índice del nodo más cercano dentro de `radio` (o -1)."""
    if len(ptos) == 0:
        return np.zeros(0, dtype=int)
    if _KD is not None:
        kd = _KD(len(nodos))
        for i, p in enumerate(nodos):
            kd.insert(tuple(p), i)
        kd.balance()
        out = np.full(len(ptos), -1, dtype=int)
        for j, q in enumerate(ptos):
            hit = kd.find(tuple(q))
            if hit[1] is not None and hit[2] <= radio:
                out[j] = hit[1]
        return out
    N = np.asarray(nodos)
    out = np.full(len(ptos), -1, dtype=int)
    for a in range(0, len(ptos), 512):
        P = np.asarray(ptos[a:a + 512])
        d = np.linalg.norm(P[:, None, :] - N[None, :, :], axis=2)
        k = d.argmin(axis=1)
        ok = d[np.arange(len(P)), k] <= radio
        out[a:a + 512] = np.where(ok, k, -1)
    return out


def colonizar(atractores, troncos, paso=.02, influencia=.10, muerte=.022, radio_punta=.0014, exponente=2.4,
              max_iter=220, semilla=1, sesgo=.12, valido=None):
    """atractores: [(x,y,z)]. troncos: [(puntos, radio_inicio, radio_fin)] cadenas ya fijas (radio mínimo en esos nodos).
    Devuelve (nodos[n,3], padre[n], radio[n], es_tronco[n])."""
    rng = np.random.default_rng(semilla)
    nodos, padre, minimo = [], [], []
    for pts, r0, r1 in troncos:
        prev = -1
        L = len(pts)
        for i, p in enumerate(pts):
            nodos.append(tuple(p))
            padre.append(prev)
            minimo.append(r0 + (r1 - r0) * i / max(1, L - 1))
            prev = len(nodos) - 1
    es_tronco = [True] * len(nodos)
    A = np.asarray(atractores, dtype=float).copy()
    for it in range(max_iter):
        if len(A) == 0:
            break
        idx = _vecinos(nodos, A, influencia)
        sel = idx >= 0
        if not sel.any():
            break
        N = np.asarray(nodos)
        dirs = {}
        for j in np.nonzero(sel)[0]:
            n = int(idx[j])
            v = A[j] - N[n]
            d = np.linalg.norm(v)
            if d > 1e-9:
                dirs.setdefault(n, np.zeros(3))
                dirs[n] += v / d
        crecio = False
        for n, s in dirs.items():
            nrm = np.linalg.norm(s)
            if nrm < 1e-9:
                continue
            d = s / nrm + (rng.random(3) - .5) * sesgo
            d /= np.linalg.norm(d)
            q = N[n] + d * paso
            if valido is not None and not valido(q):
                continue
            nodos.append(tuple(q))
            padre.append(n)
            minimo.append(0.0)
            es_tronco.append(False)
            crecio = True
        if not crecio:
            break
        # matar atractores alcanzados
        Nn = np.asarray(nodos)
        cerca = _vecinos(nodos, A, muerte)
        A = A[cerca < 0]
    nodos = np.asarray(nodos)
    padre = np.asarray(padre)
    n = len(nodos)
    es_tronco_l = list(es_tronco)
    # ley de la tubería: radios desde las puntas hacia la raíz (orden inverso: los hijos siempre tienen índice mayor)
    acum = np.zeros(n)
    tiene_hijos = np.zeros(n, dtype=bool)
    for i in range(n - 1, -1, -1):
        if padre[i] >= 0:
            tiene_hijos[padre[i]] = True
    radio = np.zeros(n)
    for i in range(n - 1, -1, -1):
        r = (acum[i] ** (1.0 / exponente)) if tiene_hijos[i] else radio_punta
        r = max(r, radio_punta)
        radio[i] = r
        if padre[i] >= 0:
            acum[padre[i]] += r ** exponente
    for i in range(n):       # de la raíz a las puntas: el tronco manda y una rama nunca es más gruesa que su padre
        if es_tronco_l[i]:
            radio[i] = max(minimo[i], radio_punta)
        else:
            radio[i] = max(radio_punta, min(radio[i], .9 * radio[padre[i]]))
    return nodos, padre, radio, np.asarray(es_tronco)


def ramas(nodos, padre, radio, es_tronco=None, cada=1):
    """Descompone el árbol en polilíneas (cada rama sale del punto de su padre). Devuelve [(pts, radios, profundidad)].
    Profundidad = número de bifurcaciones hasta la raíz (0 = tronco)."""
    n = len(nodos)
    hijos = [[] for _ in range(n)]
    for i, p in enumerate(padre):
        if p >= 0:
            hijos[int(p)].append(i)
    prof = np.zeros(n, dtype=int)
    out = []
    raices = [i for i in range(n) if padre[i] < 0]
    pila = [(r, None, 0) for r in raices]       # (nodo inicial, nodo padre donde conecta, profundidad)
    while pila:
        ini, conecta, d = pila.pop()
        pts, rad = [], []
        if conecta is not None:
            pts.append(tuple(nodos[conecta]))
            rad.append(float(radio[conecta]))
        cur = ini
        while True:
            pts.append(tuple(nodos[cur]))
            rad.append(float(radio[cur]))
            hs = hijos[cur]
            if not hs:
                break
            # sigue por el hijo de mayor radio; los demás abren ramas nuevas
            hs = sorted(hs, key=lambda h: -radio[h])
            for h in hs[1:]:
                pila.append((h, cur, d + 1))
            cur = hs[0]
        if len(pts) >= 2:
            if cada > 1 and len(pts) > 4:
                keep = list(range(0, len(pts) - 1, cada)) + [len(pts) - 1]
                pts = [pts[k] for k in keep]
                rad = [rad[k] for k in keep]
            out.append((pts, rad, d))
    return out


# ---------------------------------------------------------------- volumen del cuerpo
def capsula_dentro(a, b, r):
    a, b = np.asarray(a, float), np.asarray(b, float)
    ab = b - a
    den = float(ab @ ab) or 1.0

    def f(p):
        p = np.asarray(p, float)
        t = np.clip(((p - a) @ ab) / den, 0, 1)
        return np.linalg.norm(p - (a + ab * t)) <= r
    return f


def volumen_humano(J, altura=1.78):
    """Volumen aproximado (unión de cápsulas) a partir de juntas {nombre: (x,y,z)} (claves de escena_3danim._alias_juntas).
    Sirve para los tests y como respaldo si no hay malla."""
    h = altura
    caps = [
        (J["pelvis"], J["chest"], .16 * h / 1.78 * 1.0),
        (J["chest"], J["neck"], .17),
        (J["neck"], J["head"], .075),
        ((J["head"][0], J["head"][1], J["head"][2] + .08), J["head"], .095),
    ]
    for s in ("l", "r"):
        caps += [(J[f"{s}-hip"], J[f"{s}-knee"], .085), (J[f"{s}-knee"], J[f"{s}-ankle"], .055),
                 (J[f"{s}-ankle"], J[f"{s}-foot"], .045),
                 (J[f"{s}-shoulder"], J[f"{s}-elbow"], .05), (J[f"{s}-elbow"], J[f"{s}-wrist"], .04),
                 (J[f"{s}-wrist"], J[f"{s}-hand"], .035)]
    fs = [capsula_dentro(a, b, r) for a, b, r in caps]
    return lambda p: any(f(p) for f in fs)


def muestrear_dentro(dentro, caja_min, caja_max, n, semilla=2, max_intentos=60):
    rng = np.random.default_rng(semilla)
    lo, hi = np.asarray(caja_min, float), np.asarray(caja_max, float)
    out = []
    intentos = 0
    while len(out) < n and intentos < n * max_intentos:
        pts = lo + (hi - lo) * rng.random((2048, 3))
        for p in pts:
            intentos += 1
            if dentro(p):
                out.append(tuple(p))
                if len(out) >= n:
                    break
    return out
