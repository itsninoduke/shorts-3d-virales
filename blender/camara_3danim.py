"""Cámara del 3d-animado (W25b): la pose es una función pura del cuadro. Sin bpy: se prueba en tests.

Una pose es un dict {"pos": (x,y,z), "tgt": (x,y,z), "lens": mm, "roll": grados}. Los movimientos se describen
con claves (u, pos, tgt, lens) en u = 0..1 y se muestrean con Catmull-Rom; luego se suaviza con media móvil
(ventana de 15-21 cuadros, como pide la gramática «empuja, asienta, empuja») y se añade el vaivén de mano
(ruido Perlin de 2 octavas: 0,6 Hz + 1,7 Hz con peso 0,35) y, si toca, un látigo (whip).
`aplicar()` (con bpy) vuelca las poses como claves por cuadro; el desenfoque de movimiento sale de ahí.
"""
import math
import random


# ---------------------------------------------------------------- álgebra mínima
def suma(a, b):
    return tuple(x + y for x, y in zip(a, b))


def resta(a, b):
    return tuple(x - y for x, y in zip(a, b))


def mul(a, k):
    return tuple(x * k for x in a)


def norma(a):
    return math.sqrt(sum(x * x for x in a))


def unit(a):
    n = norma(a) or 1.0
    return tuple(x / n for x in a)


def lerp(a, b, t):
    return a + (b - a) * t


def lerpv(a, b, t):
    return tuple(lerp(x, y, t) for x, y in zip(a, b))


def smooth(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def _cr(p0, p1, p2, p3, t):
    t2, t3 = t * t, t * t * t
    return 0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2 + (-p0 + 3 * p1 - 3 * p2 + p3) * t3)


def _crv(p0, p1, p2, p3, t):
    return tuple(_cr(a, b, c, d, t) for a, b, c, d in zip(p0, p1, p2, p3))


# ---------------------------------------------------------------- tablas de claves
def tabla(claves, n):
    """claves: [(u, pos, tgt, lens)] crecientes en u (0..1). Devuelve n poses (Catmull-Rom por claves)."""
    if len(claves) < 2 or claves[0][0] != 0 or claves[-1][0] != 1:
        raise ValueError("Las claves de cámara deben cubrir u=0..1")
    out = []
    for i in range(n):
        u = i / max(1, n - 1)
        k = 0
        while k < len(claves) - 2 and u > claves[k + 1][0]:
            k += 1
        u0, u1 = claves[k][0], claves[k + 1][0]
        t = (u - u0) / (u1 - u0) if u1 > u0 else 0.0
        a, b = claves[max(0, k - 1)], claves[k]
        c, d = claves[k + 1], claves[min(len(claves) - 1, k + 2)]
        vec = [(_crv(a[j], b[j], c[j], d[j], t)) if j < 3 else _cr(a[j], b[j], c[j], d[j], t) for j in (1, 2)]
        lens = _cr(a[3], b[3], c[3], d[3], t)
        out.append({"pos": vec[0], "tgt": vec[1], "lens": lens, "roll": 0.0})
    return out


def media_movil(poses, ventana=15):
    """Suaviza pos, tgt y lente con media móvil centrada (bordes reflejados)."""
    n, h = len(poses), ventana // 2
    out = []
    for i in range(n):
        idx = [min(n - 1, max(0, i + j)) for j in range(-h, h + 1)]
        w = len(idx)
        pos = tuple(sum(poses[k]["pos"][c] for k in idx) / w for c in range(3))
        tgt = tuple(sum(poses[k]["tgt"][c] for k in idx) / w for c in range(3))
        lens = sum(poses[k]["lens"] for k in idx) / w
        roll = sum(poses[k]["roll"] for k in idx) / w
        out.append({"pos": pos, "tgt": tgt, "lens": lens, "roll": roll})
    return out


# ---------------------------------------------------------------- ruido de mano (Perlin 1D de 2 octavas)
def _perlin1(seed):
    rng = random.Random(seed)
    g = [rng.uniform(-1, 1) for _ in range(256)]

    def f(x):
        i = math.floor(x)
        t = x - i
        a, b = g[i % 256] * t, g[(i + 1) % 256] * (t - 1)
        s = t * t * t * (t * (t * 6 - 15) + 10)
        return lerp(a, b, s) * 2
    return f


def vaiven(poses, grados=0.2, metros=0.004, fps=30, seed=7):
    """Vaivén de mano continuo en el tiempo: 0,6 Hz + 1,7 Hz (peso 0,35) en yaw, pitch y los tres ejes."""
    if not (grados or metros):
        return poses
    n = [_perlin1(seed + k) for k in range(5)]
    out = []
    for i, p in enumerate(poses):
        t = i / fps

        def r(k):
            return n[k](t * 0.6) + 0.35 * n[k](t * 1.7 + 31.7)
        d = resta(p["tgt"], p["pos"])
        dist = norma(d) or 1.0
        fwd = unit(d)
        right = unit((fwd[1] * 1 - fwd[2] * 0, -fwd[0] * 1 + fwd[2] * 0, 0.0)) if abs(fwd[2]) < .98 else (1.0, 0.0, 0.0)
        up = (right[1] * fwd[2] - right[2] * fwd[1], right[2] * fwd[0] - right[0] * fwd[2],
              right[0] * fwd[1] - right[1] * fwd[0])
        yaw, pit = math.radians(grados) * r(0), math.radians(grados) * r(1)
        tgt = suma(p["pos"], suma(mul(fwd, dist), suma(mul(right, math.tan(yaw) * dist), mul(up, math.tan(pit) * dist))))
        off = suma(mul(right, metros * r(2)), suma(mul(up, metros * r(3)), mul(fwd, metros * r(4))))
        out.append({"pos": suma(p["pos"], off), "tgt": tgt, "lens": p["lens"], "roll": p["roll"] + grados * .5 * r(1)})
    return out


def latigo(poses, f0, f1, grados=25.0, eje="yaw"):
    """Látigo: giro rápido de f0 a f1 (cuadros del plano) que sale con curva suave; deja la dirección de salida igual."""
    out = [dict(p) for p in poses]
    for i in range(max(0, f0), min(len(out), f1 + 1)):
        t = (i - f0) / max(1, f1 - f0)
        a = math.radians(grados) * math.sin(math.pi * t) ** 2 * (1 if eje == "yaw" else .0)
        p = out[i]
        d = resta(p["tgt"], p["pos"])
        c, s = math.cos(a), math.sin(a)
        nd = (d[0] * c - d[1] * s, d[0] * s + d[1] * c, d[2])
        out[i] = {**p, "tgt": suma(p["pos"], nd), "roll": p["roll"] + grados * .2 * math.sin(math.pi * t)}
    return out


# ---------------------------------------------------------------- movimientos con nombre → claves
def travelling(desde, hasta, tgt_desde, tgt_hasta, lens=(50, 50), n=90):
    """Travelling lineal con arrastre suave (ease in-out)."""
    return tabla([(0, desde, tgt_desde, lens[0]), (.5, lerpv(desde, hasta, .5), lerpv(tgt_desde, tgt_hasta, .5),
                                                   lerp(*lens, .5)), (1, hasta, tgt_hasta, lens[1])], n)


def dolly_cenital(centro, dist0, dist1, az0=-90.0, elev0=12.0, lens=(40, 35), n=60, tgt_z=0.0, ease=2.0):
    """Dolly hacia delante con giro de la cámara hacia el suelo hasta quedar cenital (elev 90°) sobre `centro`."""
    claves = []
    for k in range(7):
        u = k / 6
        e = smooth(u ** (1 / ease))
        elev = math.radians(lerp(elev0, 89.0, e))
        d = lerp(dist0, dist1, smooth(u))
        az = math.radians(az0)
        pos = (centro[0] + d * math.cos(elev) * math.cos(az), centro[1] + d * math.cos(elev) * math.sin(az),
               tgt_z + d * math.sin(elev))
        claves.append((u, pos, (centro[0], centro[1], tgt_z), lerp(*lens, u)))
    return tabla(claves, n)


def grua(centro, alt0, alt1, radio0, radio1, az0=-90.0, az1=-90.0, lens=(35, 35), n=90, tgt_z=0.0):
    """Grúa: la cámara sube (o baja) en arco; el objetivo queda en `centro`."""
    claves = []
    for k in range(7):
        u = k / 6
        s = smooth(u)
        az = math.radians(lerp(az0, az1, s))
        r = lerp(radio0, radio1, s)
        claves.append((u, (centro[0] + r * math.cos(az), centro[1] + r * math.sin(az), lerp(alt0, alt1, s)),
                       (centro[0], centro[1], tgt_z), lerp(*lens, u)))
    return tabla(claves, n)


def dron(ruta, mira_adelante=12.0, retraso=1.0, altura=(30, 60), lens=(32, 32), n=120, atras=18.0):
    """Vuelo de dron: cámara detrás y encima del punto de la ruta que va avanzando (se retrasa respecto a la punta)."""
    claves = []
    m = len(ruta) - 1
    for k in range(m + 1):
        u = k / m
        p = ruta[k]
        q = ruta[min(m, k + 1)] if k < m else suma(ruta[k], resta(ruta[k], ruta[k - 1]))
        d = unit(resta(q, p))
        pos = suma(resta(p, mul(d, atras * retraso)), (0, 0, lerp(*altura, smooth(u))))
        claves.append((u, pos, suma(p, mul(d, mira_adelante)), lerp(*lens, u)))
    return tabla(claves, n)


def orbita(centro, dist0, dist1, az0, az1, elev0, elev1, lens=(50, 50), n=120, log=True):
    """Órbita con distancia logarítmica; el objetivo queda en `centro`."""
    claves = []
    for k in range(9):
        u = k / 8
        s = smooth(u) if not log else u
        d = math.exp(lerp(math.log(dist0), math.log(dist1), s)) if log else lerp(dist0, dist1, s)
        az, el = math.radians(lerp(az0, az1, u)), math.radians(lerp(elev0, elev1, u))
        claves.append((u, (centro[0] + d * math.cos(el) * math.cos(az), centro[1] + d * math.cos(el) * math.sin(az),
                           centro[2] + d * math.sin(el)), centro, lerp(*lens, u)))
    return tabla(claves, n)


def componer(trozos, mezcla=0):
    """Une listas de poses (una por tramo) con `mezcla` cuadros de fundido de posición entre tramos."""
    out = list(trozos[0])
    for t in trozos[1:]:
        if mezcla:
            for j in range(mezcla):
                a = out[len(out) - mezcla + j]
                b = t[j]
                s = smooth((j + 1) / (mezcla + 1))
                out[len(out) - mezcla + j] = {"pos": lerpv(a["pos"], b["pos"], s), "tgt": lerpv(a["tgt"], b["tgt"], s),
                                              "lens": lerp(a["lens"], b["lens"], s), "roll": lerp(a["roll"], b["roll"], s)}
            out.extend(t[mezcla:])
        else:
            out.extend(t)
    return out


def distancia_sujeto(poses, sujeto):
    """Distancia cámara-objeto por cuadro (para audio_data.json y f-stop). `sujeto` = punto fijo o función(i)->punto."""
    f = sujeto if callable(sujeto) else (lambda i: sujeto)
    return [round(norma(resta(p["pos"], f(i))), 4) for i, p in enumerate(poses)]


def fstop(d):
    """f = 3,2 + (9-3,2)·clamp((ln d − ln 0,3)/(ln 60 − ln 0,3)): cerca = poco campo; aéreos nítidos."""
    t = (math.log(max(d, 1e-3)) - math.log(.3)) / (math.log(60) - math.log(.3))
    return 3.2 + (9 - 3.2) * max(0.0, min(1.0, t))


def desenfoque_claves(i, k):
    """Subcuadros de la cámara para el desenfoque de movimiento: f−0,25, f, f+0,25 (interpolación lineal)."""
    return i + k * .25


# ---------------------------------------------------------------- medidas para el gate
def series(poses):
    """Canales escalares para medir jerk: posición (x,y,z), vector de mirada unitario (fx,fy,fz; continuo incluso
    en cenital, donde yaw no está definido) y log(lente)."""
    ch = {"x": [], "y": [], "z": [], "fx": [], "fy": [], "fz": [], "lens": []}
    for p in poses:
        f = unit(resta(p["tgt"], p["pos"]))
        ch["x"].append(p["pos"][0]); ch["y"].append(p["pos"][1]); ch["z"].append(p["pos"][2])
        ch["fx"].append(f[0]); ch["fy"].append(f[1]); ch["fz"].append(f[2])
        ch["lens"].append(math.log(max(1e-3, p["lens"])))
    return ch


def _diff(v):
    return [b - a for a, b in zip(v, v[1:])]


def jerk(poses):
    """Jerk adimensional: media de |d3| / (media |d1| + ruido de resolución). Un plano suave da < 0,05; un temblor ≫ 0,3."""
    ch = series(poses)
    peor = 0.0
    for nombre, v in ch.items():
        d1 = _diff(v)
        if len(d1) < 6:
            continue
        d3 = _diff(_diff(d1))
        escala = sum(abs(x) for x in d1) / len(d1)
        if escala < 1e-9:
            continue
        peor = max(peor, (sum(abs(x) for x in d3) / len(d3)) / escala)
    return peor


def congelado_max(poses, umbral=1e-4):
    """Racha más larga (cuadros) en que la cámara no se mueve ni gira ni cambia de lente."""
    mejor = racha = 0
    for a, b in zip(poses, poses[1:]):
        mov = norma(resta(a["pos"], b["pos"])) / (norma(resta(a["pos"], a["tgt"])) or 1) + abs(a["lens"] - b["lens"]) / 100
        da = norma(resta(unit(resta(a["tgt"], a["pos"])), unit(resta(b["tgt"], b["pos"]))))
        if mov + da < umbral:
            racha += 1
            mejor = max(mejor, racha)
        else:
            racha = 0
    return mejor


# ---------------------------------------------------------------- bpy
def aplicar(cam, poses, f0, shutter=.25):
    """Vuelca las poses como claves por cuadro (interpolación lineal) y devuelve la lista para camara.json."""
    import bpy
    from mathutils import Vector
    prev = None
    for i, p in enumerate(poses):
        cam.location = p["pos"]
        d = Vector(p["tgt"]) - Vector(p["pos"])
        q = d.to_track_quat("-Z", "Y")
        e = q.to_euler("XYZ", prev) if prev is not None else q.to_euler()
        prev = e.copy()
        if p.get("roll"):
            e.rotate_axis("Z", math.radians(p["roll"]))
        cam.rotation_euler = e
        cam.data.lens = p["lens"]
        fr = f0 + i
        cam.keyframe_insert("location", frame=fr)
        cam.keyframe_insert("rotation_euler", frame=fr)
        cam.data.keyframe_insert("lens", frame=fr)
    for owner in (cam, cam.data):
        act = owner.animation_data.action if owner.animation_data else None
        if act:
            curves = list(getattr(act, "fcurves", []))
            for layer in getattr(act, "layers", []):
                for strip in layer.strips:
                    for bag in getattr(strip, "channelbags", []):
                        curves.extend(bag.fcurves)
            for c in curves:
                for k in c.keyframe_points:
                    k.interpolation = "LINEAR"
    bpy.context.scene.render.motion_blur_shutter = shutter
    return poses
