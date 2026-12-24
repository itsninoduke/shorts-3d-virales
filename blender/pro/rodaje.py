"""Rodaje: arma una toma completa (cámara, luz, mundo, coches y figuras) con tiempos en segundos de la voz.

Cada plano es una función que recibe una `Toma`. El cuadro local 1 es `ini`; `t.c(seg)` pasa de segundos a cuadro.
Coches y cámara llevan una clave por cuadro (con desenfoque de movimiento correcto) y las figuras se hornean igual.
"""
import math
import random
import bpy
import numpy as np
from mathutils import Matrix, Vector
import biblioteca as bib
import efectos as fx
import escena
import figuras as fg
import materiales as mat
import mundo
import utileria as uti
import vehiculos as veh

FPS = 30
ARBOL = (-8.0, 0.0)
NIVEL = {"dia": 2.3, "manana": 2.2, "tarde": 1.5, "anochecer": 1.05, "furia": 1.35, "noche": .80}
PLANOS = {}


def plano(num, ini, fin, **k):
    """Registra un plano: `num` ordena, `ini`/`fin` en segundos globales; extras: clima, res, muestras."""
    def deco(f):
        PLANOS[num] = dict(f=f, ini=ini, fin=fin, **k)
        return f
    return deco


def rumbo(desde, hacia):
    """Giro en grados de una figura en `desde` para mirar a `hacia`."""
    return math.degrees(math.atan2(hacia[0] - desde[0], -(hacia[1] - desde[1])))


def _v(p, seg):
    return np.asarray(p(seg) if callable(p) else p, float)


class Toma:
    def __init__(self, ini, fin, clima="dia", res=(1080, 1920), muestras=48, escala=1.0, **_):
        escena.limpiar(); fx.limpiar(); fg.limpiar()
        self.g0, self.g1 = round(ini * FPS), round(fin * FPS)
        self.ini, self.fin, self.n, self.clima = self.g0 / FPS, self.g1 / FPS, self.g1 - self.g0, clima
        s = escena.motor((round(res[0] * escala / 2) * 2, round(res[1] * escala / 2) * 2), muestras)
        s.render.motion_blur_shutter = .30
        s.frame_start, s.frame_end = 1, self.n
        self.s, self.coches, self.cada, self.cam, self.cabezas = s, [], [], None, []
        self.nivel, self.az, self.rumbo = NIVEL.get(clima, 1.4), 225, 0.0

    def c(self, seg):
        return round((seg - self.ini) * FPS) + 1

    def seg(self, cuadro):
        return self.ini + (cuadro - 1) / FPS

    def claves(self):
        """Cuadros con clave: dos de margen a cada lado, los mismos para cámara, figuras y coches.

        Si uno acaba antes que otro, su curva se frena en el último cuadro y lo que viajaba junto sale emborronado."""
        return range(-1, self.n + 3)

    # ------------------------------------------------------------------ luz y cámara
    def expone(self, ev):
        """Sube o baja la exposición de este plano, en pasos de diafragma."""
        bpy.context.scene.view_settings.exposure += ev

    def luz(self, az=225, al=40, giro=0, sol=None, cielo=None, otro=None, panorama=(150., 66., .012)):
        """`az`: de dónde viene el sol, desde +Y hacia +X. `giro`: azimut hacia el que mira la cámara. `otro`: clima al que se puede pasar.

        `panorama`: (grados de ancho, grados de alto, altura del horizonte en la imagen). Con lente larga el cuadro solo ve la
        bruma de abajo y el cielo sale gris: comprímelo (90, 20, .02) para que entren el azul y las nubes.
        """
        escena.cielo(self.clima, giro=giro, fuerza=cielo, otro=otro, ancho=panorama[0], alto=panorama[1], base=panorama[2])
        self.sol = escena.sol(self.clima, az, al, sol)
        self.az = az
        if self.cam: self._lado()

    def _lado(self):
        """La sombra de las figuras cae como la del suelo, se llame antes a `luz` o a `camara`. En una órbita manda el rumbo medio: así no salta de lado a mitad de plano."""
        x = math.sin(math.radians(self.az - self.rumbo)); fg.lado(.56 * math.copysign(max(abs(x), .55), x), self.clima)

    def pasa(self, clima, seg=None, dur=.12, sol=None, vuelve=False):
        """El clima cambia a la vista: cielo, sol y brillo de las figuras pasan a `clima` desde `seg` (None = todo el plano).

        `sol`: (azimut, altura) al que baja el sol, para que las sombras corran como en un día acelerado.
        `vuelve`: al revés, el plano empieza en `clima` y regresa al suyo. Va después de `mundo` y pide `luz(..., otro=clima)`."""
        q = escena.CLIMAS[clima]["sol"]; o, d = self.sol, self.sol.data
        c0, c1, e0, e1 = np.array(d.color), np.array(mat._color(q[0])[:3]), d.energy, q[1]
        g0 = o.rotation_euler.to_quaternion(); g1 = escena.rumbo_sol(*sol).to_quaternion() if sol else g0
        def u(s):
            x = 1.0 if seg is None else min(max((s - seg) / dur, 0), 1)
            return 1 - x if vuelve else x
        v = self.s.world.node_tree.nodes["cambio"].outputs[0]
        hz = [m.node_tree.nodes["furia"] for m in bpy.data.materials if m.name.startswith("horizonte_")]
        for z in hz: z.inputs[mundo.TINTE].default_value = mundo.HORIZONTE_A[clima]
        o.rotation_mode = "QUATERNION"
        for f in self.claves():
            x = u(self.seg(f)); d.color, d.energy = c0 + (c1 - c0) * x, e0 + (e1 - e0) * x
            o.rotation_quaternion = g0.slerp(g1, x)
            for a, k in ((d, "color"), (d, "energy"), (o, "rotation_quaternion")): a.keyframe_insert(k, frame=f)
            for z in (v, *(h.inputs[0] for h in hz)): z.default_value = x; z.keyframe_insert("default_value", frame=f)
        n0 = self.nivel
        self.cada.append(lambda s: fg.nivel(n0 + (NIVEL[clima] - n0) * u(s)))

    def furia(self, seg=None, dur=.12, vuelve=False):
        """La rabia apaga el mundo: cielo rojo, sol bajo y figuras más oscuras desde `seg` (None = todo el plano)."""
        self.pasa("furia", seg, dur, vuelve=vuelve)

    def camara(self, claves, apertura=5.6, foco=None, golpes=(), pulso=1.0, sigue=None):
        """`claves`: [(seg, pos, mira, lente[, ladeo[, curva]])]. `pos` y `mira` pueden ser funciones de seg.

        `golpes`: [(seg, fuerza en metros)] sacude al impacto. `sigue`: objeto con .M(seg) al que va montada.
        """
        cl = [(*k, 0.0, "suave")[:6] if len(k) == 4 else (*k, "suave")[:6] for k in claves]
        self.cam = cam = escena.camara((0, 0, 1), (0, 1, 1), cl[0][3])
        cam["lente_min"] = min(k[3] for k in cl)                # los efectos pegados al cuadro esperan fuera también con la lente más abierta
        d = cam.data
        d.dof.use_dof = apertura is not None
        d.dof.aperture_fstop = apertura or 8
        r = random.Random(self.g0 + 5); fase = [r.uniform(0, 9) for _ in range(6)]
        previa, rumbos = None, np.zeros(2)
        for f in self.claves():
            g = self.seg(f)
            i = max(k for k in range(len(cl)) if k == 0 or cl[k][0] <= g)
            a = cl[i]; b = cl[min(i + 1, len(cl) - 1)]
            x = 0 if a is b else min(max((g - a[0]) / max(b[0] - a[0], 1e-4), 0), 1)
            x = fg.CURVAS[b[5]](x)
            P, Q = (_v(a[k], g) * (1 - x) + _v(b[k], g) * x for k in (1, 2))
            le, la = a[3] * (1 - x) + b[3] * x, a[4] * (1 - x) + b[4] * x
            dist = float(np.linalg.norm(Q - P))
            w = g * 2 * math.pi
            P = P + np.array([math.sin(w * .31 + fase[0]), math.sin(w * .27 + fase[1]), math.sin(w * .36 + fase[2])]) * .004 * pulso * dist ** .5
            Q = Q + np.array([math.sin(w * .23 + fase[3]), math.sin(w * .33 + fase[4]), math.sin(w * .29 + fase[5])]) * .003 * pulso * dist ** .5
            for gs, fu in golpes:
                h = g - gs
                if 0 <= h < .6:
                    e = fu * math.exp(-h * 8.5)
                    # unas diez oscilaciones por segundo: tres cuadros por vaivén. Más rápido, cada cuadro salta al lado contrario y parece un parpadeo
                    v = np.array([math.sin(h * 62 + 1), math.sin(h * 54 + 2.2), math.sin(h * 68)]) * e
                    P = P + v * .7; Q = Q - v * .6; la += math.degrees(e) * .16 * math.sin(h * 47)
            if sigue is not None:
                M = sigue.M(g); P, Q = np.array(M @ Vector(P)), np.array(M @ Vector(Q))
            rumbos += (Q - P)[:2] / dist
            q = (Vector(Q) - Vector(P)).to_track_quat("-Z", "Y").to_matrix() @ Matrix.Rotation(math.radians(la), 3, "Z")
            # la terna de ángulos más cercana a la del cuadro anterior: la otra equivalente hace que el desenfoque barra media vuelta
            previa = e = q.to_euler("XYZ", previa) if previa else q.to_euler("XYZ")
            cam.location, cam.rotation_euler, d.lens = P, e, le
            d.dof.focus_distance = float(np.linalg.norm((_v(foco, g) if foco is not None else Q) - P))
            for o, k in ((cam, "location"), (cam, "rotation_euler"), (d, "lens"), (d, "dof.focus_distance")):
                o.keyframe_insert(k, frame=f)
        self.rumbo = math.degrees(math.atan2(rumbos[0], rumbos[1])); escena.frente(self.rumbo); self._lado()
        return cam

    # ------------------------------------------------------------------ mundo
    def mundo(self, arbol=True, mojado=None, evitar=(), pisada=(), trigo=True, densidad=1.0, lados=(-1, 1), valla=True,
              huecos=(), corte=False, hierba=True, horizonte=True, viento=.14, lejos=170.0):
        """Carretera, campo y árbol. `corte`: solo queda el tocón. `lejos`: hasta dónde llega la hierba (vistas aéreas: 460)."""
        mundo.carretera(mojado=(1.0 if self.clima == "noche" else 0.0) if mojado is None else mojado)
        mundo.terreno()
        v = mundo.vistas_de(self.cam, sorted({1, self.n // 3 + 1, 2 * self.n // 3 + 1, self.n}))
        if hierba:
            mundo.hierba(v, densidad=densidad, evitar=[(*ARBOL, .72), *evitar], pisada=pisada, lados=lados, viento=viento, hasta=lejos)
        if trigo:
            mundo.trigo(v, lados=lados, viento=viento * .7)
        if valla:
            mundo.valla(huecos=huecos)
        if horizonte:
            mundo.horizonte(self.clima)
        self.suelo = mundo.alto_suelo(*ARBOL)
        self.arbol = None
        if arbol or corte:
            self.arbol = bib.traer("mun_arbol").poner(*ARBOL, self.suelo)
            for o in self.arbol.objetos:
                o.cycles.use_motion_blur = False
            if corte:
                for k in ("tronco", "ramas", "copa"):
                    if k in self.arbol:
                        self.arbol[k].hide_render = True
        return self

    def tumbar(self, seg, dur, hacia=90.0, grados=88.0):
        """El árbol cae girando sobre el corte. `hacia`: azimut de la caída, desde +Y hacia +X."""
        p = bpy.data.objects.new("bisagra", None); self.s.collection.objects.link(p)
        p.location = (*ARBOL, self.suelo + .60)
        bpy.context.view_layer.update()
        for k in ("tronco", "ramas", "copa"):
            o = self.arbol[k]; m = o.matrix_world.copy(); o.parent = p; o.matrix_parent_inverse = p.matrix_world.inverted(); o.matrix_world = m
        self.arbol["tronco"].cycles.use_motion_blur = self.arbol["ramas"].cycles.use_motion_blur = True
        self.caida = (seg + .45 * dur, seg + dur + .12)      # solo aquí se paga el desenfoque de las hojas
        a = math.radians(hacia); eje = Vector((math.cos(a), -math.sin(a), 0)) * -1
        p.rotation_mode = "QUATERNION"
        for f in self.claves():
            x = min(max((self.seg(f) - seg) / dur, 0), 1)
            g = grados * (x ** 2.6)
            h = self.seg(f) - seg - dur
            if h > 0:
                g -= 5.0 * math.exp(-h * 7) * abs(math.sin(h * 15))
            p.rotation_quaternion = Matrix.Rotation(math.radians(g), 3, eje).to_quaternion()
            p.keyframe_insert("rotation_quaternion", frame=f)
        return p

    # ------------------------------------------------------------------ piezas
    def pieza(self, nombre, x=0., y=0., z=None, giro=0.0, escala=1.0):
        p = bib.traer(nombre)
        return p.poner(x, y, mundo.alto_suelo(x, y) if z is None else z, math.radians(giro), escala)

    def anima(self, objeto, f, *canales):
        """Clave por cuadro: `f(seg)` devuelve dict con location, rotation_euler o scale."""
        for k in self.claves():
            for canal, v in f(self.seg(k)).items():
                setattr(objeto, canal, v)
                objeto.keyframe_insert(canal, frame=k)

    def fig(self, tipo, x=0., y=0., mira=None, pose=None, cara=None, z=None, nombre=None, **ch):
        """Figura de pie sobre el suelo. `mira`: punto al que da la cara (por defecto, la cámara)."""
        if mira is None:                                     # antes de crear la figura: al crearla puede cambiar el cuadro y con él la cámara
            mira = tuple(self.cam.location) if self.cam else (x, y - 1)
        f = fg.Figura(tipo, nombre=nombre or f"{tipo}{len(fg.FIGURAS)}")
        z = (max(mundo.alto_suelo(x, y), .0) if abs(x) > 3.7 else .03) if z is None else z
        giro = ch.pop("giro", None)
        f.pon(pose, cara, pos=(x, y, z), giro=rumbo((x, y), mira) if giro is None else giro, **ch)
        return f

    def cabeza(self, f):
        """Vacío pegado al centro de la cabeza de `f`, para colgarle efectos."""
        e = bpy.data.objects.new("cabeza_" + f.nombre, None); self.s.collection.objects.link(e)
        self.cabezas.append((e, f)); return e

    def con_arbol(self, piezas, bisagra):
        """Lo que va clavado al tronco cae con él. La bisagra ya trae sus claves, así que el reposo se toma de su sitio y no de su giro."""
        bpy.context.view_layer.update()
        for p in piezas:
            o = p.raiz; m = o.matrix_world.copy(); o.parent = bisagra
            o.matrix_parent_inverse = Matrix.Translation(bisagra.location).inverted(); o.matrix_basis = m

    def muesca(self, claves, hacia=(-.35, .94), alto=.66, abre=.30, radio=.56):
        """Boca del hacha en el tronco: [(seg, hondo en metros)]. `hacia`: dirección (x, y) en que entra el filo."""
        d = Vector((*hacia, 0)).normalized()
        clara = self.arbol["tocon"].data.materials[1]        # la misma madera con anillos de la tapa del tocón
        V = [(x, y, z) for x in (-1.1, 1.1) for y, z in ((0, -.02), (-1.6, abre * 1.7), (-1.6, -.05))]      # piso plano y techo en rampa, como corta un leñador
        F = [(2, 1, 0), (3, 4, 5), (1, 4, 3, 0), (2, 5, 4, 1), (0, 3, 5, 2)]
        c = bib.malla("pro_cuna", V, F, clara, self.s.collection)
        c.hide_render = True; c.display_type = "WIRE"
        c.rotation_euler = (0, 0, math.atan2(-d.x, d.y))
        base = Vector((*ARBOL, self.suelo + alto)) - d * radio
        self.anima(c, lambda s: dict(location=base + d * max((h for g, h in claves if s >= g), default=-.6)))
        for k in ("tronco", "tocon"):
            m = self.arbol[k].modifiers.new("muesca", "BOOLEAN"); m.object = c; m.operation = "DIFFERENCE"; m.solver = "EXACT"; m.material_mode = "TRANSFER"
        return c

    def sombra(self, seg, dur, centro, ancho=5.0, alto=11.0, lejos=14.0):
        """Algo grande pasa entre el sol y `centro`: placa invisible para la cámara que lo tapa desde `seg`."""
        sol = self.sol.matrix_world.to_quaternion() if False else self.sol.rotation_euler.to_quaternion()
        n = sol @ Vector((0, 0, 1)); lado = Vector((0, 0, 1)).cross(n).normalized()
        V = [(x, y, 0) for x, y in ((-ancho, -alto), (ancho, -alto), (ancho, alto), (-ancho, alto))]
        o = bib.malla("pro_sombra", V, [(0, 1, 2, 3)], mat.pbr("pro_sombra", "#101010"), self.s.collection)
        o.visible_camera = o.visible_glossy = o.visible_diffuse = False
        o.rotation_euler = self.sol.rotation_euler
        c = Vector(centro) + n * lejos
        self.anima(o, lambda s: dict(location=c + lado * (ancho + 1.0) * (2 * (1 - min(max((s - seg) / dur, 0), 1)))))
        return o

    def cerrar(self):
        """Hornea figuras y objetos agarrados para que el desenfoque de movimiento sea correcto."""
        fg.nivel(self.nivel)
        self.bases = [(f, dict(f.base)) for f in fg.FIGURAS]
        objs = {}
        for f in fg.FIGURAS:
            for o in [f.z.o, f.h.o, f.c.o, *(f.sombrero or []), *(f.lentes or []), *[a[0] for a in f.agarres]]:
                objs[o] = None
                if o.rotation_mode != "QUATERNION":
                    o.rotation_mode = "QUATERNION"
        for k in self.claves():
            self.s.frame_set(k)
            g = self.seg(k)
            self.mueve(g)
            fg.actualizar_todas(g)
            for e, f in self.cabezas:
                e.location = f.cab_mundo.translation; e.keyframe_insert("location", frame=k)
            for o in objs:
                p, q, e = o.matrix_world.decompose()
                if objs[o] is not None and q.dot(objs[o]) < 0:
                    q.negate()
                objs[o] = q.copy()
                o.location, o.rotation_quaternion, o.scale = p, q, e
                for c in ("location", "rotation_quaternion", "scale"):
                    o.keyframe_insert(c, frame=k)
        self.s.frame_set(1)

    def mueve(self, g):
        """Corre las funciones por cuadro partiendo siempre del estado inicial: el orden de los cuadros no importa."""
        for f, b in self.bases:
            f.base = dict(b)
        for fun in self.cada:
            fun(g)

    def poner(self, cuadro):
        """Deja la escena lista para renderizar ese cuadro."""
        self.s.frame_set(cuadro)
        g = self.seg(cuadro)
        if getattr(self, "caida", None):
            self.arbol["copa"].cycles.use_motion_blur = self.caida[0] <= g <= self.caida[1]
        self.mueve(g)
        fg.tinta_por_camara(self.cam, g)       # antes de dibujar: si va después, el grosor sale con la cámara del cuadro anterior
        fg.actualizar_todas(g)


# ---------------------------------------------------------------------- coches
class Coche:
    """Vehículo con trayectoria propia. `f(seg) -> (x, y, z, giro°, cabeceo°, alabeo°)`; cabeceo + = morro arriba."""

    def __init__(self, t, nombre, x=0., y=0., giro=0., cristal=True):
        self.t, self.v = t, bib.traer("veh_" + nombre)
        self.r = self.v.raiz
        self.f = lambda s: (x, y, .03 if abs(x) < 3.7 else mundo.alto_suelo(x, y), giro, 0., 0.)
        self.golpe, self.pivote = None, 1.4
        bpy.context.view_layer.update()                      # sin esto las matrices recién traídas son la identidad
        for k in ("faros", "pilotos", "sirena_roja", "sirena_azul", "ambar"):
            veh.encender(self.v, k, 0.0)
        veh.pegar_gomas(self.v)
        self.cenefa = self._cenefa(nombre)
        if self.cenefa: self.v.objetos.append(self.cenefa); self.v.partes["cenefa"] = self.cenefa      # `ocultar` y `esconde` también la quitan
        t.coches.append(self)

    def _cenefa(self, nombre):
        """Banda negra del borde del parabrisas, como la de un coche de verdad: de cerca, el corte de la chapa se veía en picos.

        Va pegada al cristal por rayos lanzados desde el frente; en las esquinas de arriba es más ancha. No se deforma: si el choque hunde la chapa, desaparece en el golpe."""
        poli = veh.CONFIG.get(nombre, {}).get("parabrisas")
        if not poli or "cristales" not in self.v or "carroceria" not in self.v: return None
        P = np.array(poli, float); centro, medio = P.mean(0), (P[:, 1].min() + P[:, 1].max()) / 2; semi = np.abs(P[:, 0] - centro[0]).max()
        A, D = [], []
        for a, b in zip(P, np.roll(P, -1, 0)):
            d = (b - a) / np.hypot(*(b - a)); m = np.array((-d[1], d[0])); m = m if m @ (centro - (a + b) / 2) > 0 else -m
            pasos = max(2, int(np.hypot(*(b - a)) / .02))
            for k in range(pasos):
                q = a + (b - a) * k / pasos
                A.append(q); D.append(m * (.004 + .050 * min(abs(q[0] - centro[0]) / semi, 1.) ** 3 if a[1] > medio and b[1] > medio else .030))
        A, D = np.array(A), np.array(D)
        for _ in range(10):                                  # la misma curva redondeada que sigue la goma
            A, D = ((np.roll(M, 1, 0) + 2 * M + np.roll(M, -1, 0)) / 4 for M in (A, D))
        dg = bpy.context.evaluated_depsgraph_get(); piezas = [self.v[k].evaluated_get(dg) for k in ("cristales", "carroceria")]
        filas, vs, caras = 4, [], []
        for q, d in zip(A, D):
            for j in range(filas):
                x, z = q + d * j / (filas - 1)
                toques = [(p, n) for ok, p, n, _i in (o.ray_cast((x, 8., z), (0., -1., 0.)) for o in piezas) if ok]
                if not toques: return None
                p, n = max(toques, key=lambda h: h[0].y)
                vs.append(p + (n if n.y > 0 else -n) * .004)
        for i in range(len(A)):
            i2 = (i + 1) % len(A)
            caras += [(i * filas + j, i * filas + j + 1, i2 * filas + j + 1, i2 * filas + j) for j in range(filas - 1)]
        return bib.malla("pro_cenefa", vs, caras, mat.pbr("pro_cenefa", "#07080A", rugosidad=.16), self.t.s.collection, self.r, True)

    def M(self, s):
        x, y, z, g, cab, ala = self.f(s)
        return (Matrix.Translation((x, y, z)) @ Matrix.Rotation(math.radians(g), 4, "Z") @ Matrix.Translation((0, self.pivote, 0))
                @ Matrix.Rotation(math.radians(cab), 4, "X") @ Matrix.Rotation(math.radians(ala), 4, "Y") @ Matrix.Translation((0, -self.pivote, 0)))

    def punto(self, s, p):
        return self.M(s) @ Vector(p)

    def ruta(self, puntos, tiembla=.004):
        """[(seg, x, y[, giro])]: pasa por los puntos con curva suave; sin giro, el morro sigue la trayectoria."""
        T = np.array([p[0] for p in puntos], float); P = np.array([p[1:3] for p in puntos], float)
        if np.any(np.diff(T) <= 0): raise ValueError("ruta: los segundos de los puntos tienen que ir en aumento, sin repetir")
        D = np.gradient(P, T, axis=0) if len(T) > 2 else np.repeat((P[1:] - P[:-1]) / (T[1] - T[0]), 2, 0)
        giros = [p[3] if len(p) > 3 else None for p in puntos]

        def pos(s):
            if s <= T[0]: return P[0] + D[0] * (s - T[0]), D[0]
            if s >= T[-1]: return P[-1] + (D[-1] * 0 if giros[-1] is not None else D[-1]) * (s - T[-1]), D[-1]
            i = int(np.searchsorted(T, s) - 1); h = T[i + 1] - T[i]; u = (s - T[i]) / h
            a, b, c, d = 2 * u ** 3 - 3 * u ** 2 + 1, u ** 3 - 2 * u ** 2 + u, -2 * u ** 3 + 3 * u ** 2, u ** 3 - u ** 2
            q = a * P[i] + b * h * D[i] + c * P[i + 1] + d * h * D[i + 1]
            e = 1e-3 if u < .999 else -1e-3; u2 = u + e        # al final del tramo se mide hacia atrás: con u2 = u no hay rumbo y el coche gira a 0°
            a, b, c, d = 2 * u2 ** 3 - 3 * u2 ** 2 + 1, u2 ** 3 - 2 * u2 ** 2 + u2, -2 * u2 ** 3 + 3 * u2 ** 2, u2 ** 3 - u2 ** 2
            q2 = a * P[i] + b * h * D[i] + c * P[i + 1] + d * h * D[i + 1]
            return q, (q2 - q) / (e * h)

        def f(s):
            q, d = pos(s)
            if all(g is not None for g in giros):
                g = float(np.interp(s, T, giros))
            else:
                g = math.degrees(math.atan2(-d[0], d[1])) if np.hypot(*d) > .05 else (giros[-1] or 0)
            v = float(np.hypot(*d))
            z = np.interp(abs(q[0]), (3.4, 4.6), (.03, 0)) + (mundo.alto_suelo(q[0], q[1]) if abs(q[0]) > 4.2 else 0)
            return q[0], q[1], z + tiembla * min(v, 12) / 12 * math.sin(s * 77), g, .35 * min(v, 12) / 12 * math.sin(s * 41), .3 * min(v, 12) / 12 * math.sin(s * 33)
        self.f = f
        return self

    def choca(self, seg, giro=16.0, vel=22.0, curva=0.0, contra=ARBOL, radio=.62, lado=0.0, salto=9.0, dura=2, hunde=True, empina=0.0, caida=.7, alza=0.0, sobre=0.0, tarda=.28):
        """Embiste `contra` en `seg` llegando con rumbo `giro`. `curva`: grados/s que venía girando. `salto`: cola arriba, grados.

        `empina` > 0 deja el coche parado de morro ese ángulo durante `caida` segundos (choque contra el tocón);
        `alza` lo sube a la vez para que el morro no se hunda en la tierra y `sobre` lo adelanta esos metros, hasta quedar encima. `tarda`: segundos que le toma levantarse.
        """
        if self.cenefa and hunde:                            # la chapa se arruga y la banda no: se va en el golpe
            self.t.cada.append(lambda s, o=self.cenefa, ya=self.cenefa.hide_render: setattr(o, "hide_render", ya or s >= seg))
        r = self.r; a = math.radians(giro); d = np.array((-math.sin(a), math.cos(a))); lat = np.array((math.cos(a), math.sin(a)))
        C = np.array(contra, float) - lat * lado
        toque, fondo = C - d * (r["frente"] + radio), C - d * (r["tronco_y"] + (radio - .55) if hunde else r["frente"] + radio)
        paso = 1 / 120
        tabla, p, g = [(seg, *toque, giro)], toque.copy(), giro
        for k in range(1, 480):
            g = giro - curva * k * paso; b = math.radians(g); p = p - np.array((-math.sin(b), math.cos(b))) * vel * paso
            tabla.append((seg - k * paso, *p, g))
        tb = np.array(tabla[::-1])

        def f(s):
            if s <= seg:
                x, y, g = (float(np.interp(s, tb[:, 0], tb[:, i])) for i in (1, 2, 3))
                z = mundo.alto_suelo(x, y) if abs(x) > 4.2 else .03
                return x, y, z + .02 * math.sin(s * 77) * min(vel, 15) / 15, g, .5 * math.sin(s * 41) * min(vel, 15) / 15, 0.
            h = s - seg
            k = min(h * FPS / dura, 1.0)
            q = toque + (fondo - toque) * (1 - (1 - k) ** 2) - d * .16 * (1 - math.exp(-max(h - dura / FPS, 0) * 9))
            if empina:
                sube = fg._sale(min(h / tarda, 1)); baja = fg._entra(min(max((h - caida) / .20, 0), 1)); reb = max(h - caida - .20, 0)
                cab = -empina * sube * (1 - baja) - (6 * math.exp(-reb * 7) * abs(math.sin(reb * 14)) if reb > 0 else 0) - 1.2 * math.sin(h * 21) * sube * (1 - baja)
            else:
                cab = -salto * math.exp(-h * 5.5) * abs(math.sin(min(h * 9.5, 40))) * (1 if h < 1.2 else 0)
            ala = salto * .25 * math.exp(-h * 6) * math.sin(h * 24)
            z = (mundo.alto_suelo(*q) if abs(q[0]) > 4.2 else .03) + (alza * sube * (1 - baja) if empina else 0)
            if empina: q = q + d * sobre * sube * (1 - baja)
            return q[0], q[1], z, giro, cab, ala
        self.f, self.golpe = f, seg
        self.pivote = r["frente"] - .75
        c = self.t.c(seg)
        if hunde:
            veh.chocar(self.v, c, dura, lado, float(hunde))
        return self

    def chocado(self, giro=16.0, contra=ARBOL, radio=.62, lado=0.0, cab=0.0):
        """Ya estrellado desde antes de que empiece el plano."""
        self.choca(self.t.ini - 3.0, giro, 10, 0, contra, radio, lado)
        return self

    def hornear(self, rueda=True):
        """Una clave por cuadro de cuerpo y ruedas. Llamar después de fijar la trayectoria."""
        o = self.r; o.rotation_mode = "XYZ"; previa, metros, ant = None, 0.0, None
        ds, cs = [], []
        for k in self.t.claves():
            s = self.t.seg(k); m = self.M(s)
            previa = e = m.to_euler("XYZ", previa) if previa else m.to_euler("XYZ")
            o.location, o.rotation_euler = m.translation, e
            o.keyframe_insert("location", frame=k); o.keyframe_insert("rotation_euler", frame=k)
            q = np.array(self.f(s)[:2]); a = math.radians(self.f(s)[3])
            if ant is not None: metros += float((q - ant) @ np.array((-math.sin(a), math.cos(a))))
            ant = q; ds.append(metros); cs.append(k)
        if rueda:
            veh.rodar(self.v, cs, ds)
        return self

    def sube(self, tipo, cara="neutral", copiloto=False, **ch):
        """Sienta a una figura al volante. Las manos van al aro."""
        f = fg.Figura(tipo, nombre=f"{tipo}_c{len(fg.FIGURAS)}")
        as_ = Vector(self._local("asiento"))
        an = Vector(self._local("volante_ancla")) - as_
        self.talla = ch.get("escala", 1.0)
        self.aro = np.array((0., -an.y - .02, an.z + .02)) / self.talla
        base = dict(estira=.70, cadera=.02, cab=(0., 4., 0.))
        f.pon("volante", cara, **{**base, **ch})
        self.gira(f, None, 0)
        if copiloto: as_.x = -as_.x
        X = Matrix.Translation(as_) @ Matrix.Rotation(math.pi, 4, "Z")
        f.padre = lambda s: self.M(s) @ X
        self.quien = f
        return f

    def _local(self, parte):
        o, m = self.v[parte], Matrix.Identity(4)
        while o is not None and o != self.r:
            m = o.matrix_local @ m; o = o.parent
        return m.translation.copy()

    def gira(self, f, seg, grados, dur=.3, curva="suave", rueda=True):
        """Gira el volante `grados` (+ = izquierda) con las manos pegadas al aro."""
        c, r = self.aro, .175 / self.talla
        ch = {}
        for m, a in (("mI", 38), ("mD", 142)):
            b = math.radians(a - grados)
            ch[m] = (c[0] + r * math.cos(b), c[1] + .10 - .10 * math.sin(b), c[2] + r * math.sin(b) * .9)
        if seg is None: f.pon(**ch)
        else:
            f.en(seg, dur, curva, **ch)
            if rueda:
                veh.direccion(self.v, 0.0, self.t.c(seg)); veh.direccion(self.v, math.radians(grados) / 6, self.t.c(seg + dur))

    def sin_ventana(self, y0=-.42, y1=1.05):
        """Baja el cristal del conductor para que pueda asomarse."""
        import bmesh
        o, M = self.v["cristales"], Matrix.Identity(4)
        q = o
        while q is not None and q != self.r:
            M = q.matrix_local @ M; q = q.parent
        o.data = o.data.copy(); b = bmesh.new(); b.from_mesh(o.data); b.faces.ensure_lookup_table()
        fuera, vistas = [], set()
        for f0 in b.faces:                                       # isla por isla: así no muerde el borde de la ventanilla de atrás
            if f0.index in vistas: continue
            pila, isla = [f0], []; vistas.add(f0.index)
            while pila:
                q = pila.pop(); isla.append(q)
                for g in (g for e in q.edges for g in e.link_faces if g.index not in vistas): vistas.add(g.index); pila.append(g)
            den = [f for f in isla if (lambda c: c.x < -.50 and y0 < c.y < y1 and abs((M.to_3x3() @ f.normal).x) > .55)(M @ f.calc_center_median())]
            ys = [(M @ v.co).y for f in den for v in f.verts]
            if ys and max(ys) - min(ys) > .30: fuera += den
        bmesh.ops.delete(b, geom=fuera, context="FACES"); b.to_mesh(o.data); b.free()

    def pierde(self, partes, seg, velocidad=(0., -2., 5.), abanico=.5, semilla=5):
        """En `seg` las `partes` (sirenas, tapacubos…) se desprenden y salen volando; en el coche dejan de verse."""
        fuera = [self.v[k] for k in partes if k in self.v]
        o = self.punto(seg, self._local(partes[0]))
        fx.escombros(tuple(o), self.t.c(seg), fuera, velocidad=velocidad, abanico=abanico, suelo=mundo.alto_suelo(o.x, o.y), cantidad=len(fuera), semilla=semilla, ocultar_originales=False)
        def quita(s):
            for q in fuera: q.hide_render = s >= seg
        self.t.cada.append(quita)

    def esconde(self, *partes):
        """Quita de la vista piezas que tapan la acción: `esconde("visera")` borra también `visera_costura`."""
        for k, o in self.v.partes.items():
            if any(k == p or k.startswith(p + "_") for p in partes) and k != "visera_sol": o.hide_render = True

    def humea(self, ini, fin, columna=False):
        p = self.punto(self.t.fin, (0, self.r["frente"] - .75, self.r["alto_capo"] + .02))
        fx.humo_capo(tuple(p), self.t.c(ini), self.t.c(fin))
        if columna:
            fx.humo_columna(tuple(p), self.t.c(ini), self.t.c(fin))

    def luces(self, faros=0., pilotos=0., ambar=0.):
        for k, v in (("faros", faros), ("pilotos", pilotos), ("ambar", ambar)):
            veh.encender(self.v, k, v)

    def focos(self, fuerza=900.0, angulo=44, color="#FFE7B8", y=None, z=.72, x=.68, baja=.055, haz=0.0, largo=16):
        """Faros que alumbran de verdad (dos focos emparentados al coche). `haz` > 0 dibuja además el cono."""
        y = self.r.get("frente", 2.2) + .04 if y is None else y
        for lado in (-1, 1):
            d = bpy.data.lights.new("faro_luz", "SPOT")
            d.energy, d.color, d.spot_size, d.spot_blend, d.shadow_soft_size = fuerza, mat._color(color)[:3], math.radians(angulo), .55, .06
            o = bpy.data.objects.new("faro_luz", d); self.t.s.collection.objects.link(o)
            o.parent = self.r; o.location = (lado * x, y, z)
            o.rotation_euler = Vector((lado * .03, 1, -baja)).to_track_quat("-Z", "Z").to_euler()
            if haz:
                h = fx.haz_faro((lado * x, y, z), (lado * .03, 1, -baja * .6), largo=largo, angulo=13, color=color, fuerza=haz, semilla=18 + lado)
                h.parent = self.r
        return self

    def sirena(self, fuerza=3.0, periodo=8):
        for k in range(1, self.t.n + 1):
            on = (k // (periodo // 2)) % 2
            veh.encender(self.v, "sirena_roja", fuerza if on else .15, k); veh.encender(self.v, "sirena_azul", .15 if on else fuerza, k)


class Cabina(Coche):
    """Interior de la patrulla en marcha: mismo manejo que un coche, con volante, relojes y limpiaparabrisas a la vista."""

    def __init__(self, t, noche=False):
        self.t, self.v = t, bib.traer("lug_cabina")
        self.r, self.golpe, self.pivote = self.v.raiz, None, 0.0
        self.f = lambda s: (1.8, 0., .0, 0., 0., 0.)
        bpy.context.view_layer.update()
        self.giros = [(-99., 0.)]
        self.Wv, self.mI, self.mD = self._matriz("volante"), Vector(self.v["mano_I"].location), Vector(self.v["mano_D"].location)
        for k in ("luz_salpicadero", "luz_relleno"):
            if k in self.v:
                self.v[k].data.energy = {"luz_salpicadero": 3.0, "luz_relleno": 5.0}[k] if noche else self.v[k].data.energy
        for o in self.r.children_recursive:                      # de noche el espejo refleja la carretera, no el techo claro
            if noche and "retrovisor_espejo" in o.name:
                b = o.data.materials[0].node_tree.nodes["Principled BSDF"]; b.inputs["Base Color"].default_value = (.016, .034, .075, 1); b.inputs["Roughness"].default_value = .22
        t.coches.append(self)

    def _matriz(self, parte):
        o, m = self.v[parte], Matrix.Identity(4)
        while o is not None and o != self.r:
            m = o.matrix_local @ m; o = o.parent
        return m.copy()

    def volante(self, claves):
        """[(seg, grados)]: + = izquierda. Gira el aro; las manos lo siguen."""
        self.giros = claves
        v = self.v["volante"]; z0 = v.rotation_euler.z
        for k in self.t.claves():
            v.rotation_euler.z = z0 + math.radians(self.angulo(self.t.seg(k))); v.keyframe_insert("rotation_euler", index=2, frame=k)

    def angulo(self, s):
        g = self.giros
        if s <= g[0][0]: return g[0][1]
        for a, b in zip(g, g[1:]):
            if s < b[0]:
                return a[1] + (b[1] - a[1]) * fg._suave((s - a[0]) / (b[0] - a[0]))
        return g[-1][1]

    def sube(self, tipo, cara="neutral", cabeza=True, **ch):
        f = fg.Figura(tipo, nombre=f"{tipo}_c{len(fg.FIGURAS)}")
        if tipo != "sheriff":                                    # coche de calle: sin estrella en el volante ni rosquillas
            for o in self.r.children_recursive:
                if any(k in o.name for k in ("estrella", "rosquilla", "chispa")): o.hide_render = True
        as_ = Vector(self._local("asiento"))
        X = Matrix.Translation(as_) @ Matrix.Rotation(math.pi, 4, "Z")
        f.pon("volante", cara, **{**dict(estira=.72, cadera=.02, cab=(0., 4., 0.)), **ch})
        if not cabeza:
            f.pon(cabO=(0., 0., -40.))
        f.padre = lambda s: self.M(s) @ X
        inv = X.inverted(); agarre = {c + m: tuple(f.base[c + m]) for c in "hp" for m in "ID"}
        def manos(s):
            R = Matrix.Rotation(math.radians(self.angulo(s)), 4, "Z")
            for m, p in (("I", self.mI), ("D", self.mD)):       # el puño abraza el aro: su centro va sobre el tubo y gira con él
                q = inv @ (self.Wv @ R @ p); eje = (inv.to_3x3() @ self.Wv.to_3x3() @ Vector((0, 0, 1))).normalized()
                G = Matrix.Rotation(math.radians(self.angulo(s)) * .8, 3, eje); h, pl = (G @ Vector(agarre[c + m]).normalized() for c in "hp")
                f.base["h" + m], f.base["p" + m] = tuple(h), tuple(pl); q = q - h * .058 - pl * .022 - Vector(f.valor("pos", s)); f.base["m" + m] = (q.x, q.y + .012, q.z)
        self.t.cada.append(manos)
        self.quien = f
        return f

    def limpia(self, ini, periodo=.62, arco=78):
        """Limpiaparabrisas en marcha desde `ini`."""
        for p in ("limpia_I", "limpia_D"):
            o = self.v[p]; z0 = o.rotation_euler.z
            for k in self.t.claves():
                h = max(self.t.seg(k) - ini, 0)
                o.rotation_euler.z = z0 + math.radians(arco) * (.5 - .5 * math.cos(h * 2 * math.pi / periodo)); o.keyframe_insert("rotation_euler", index=2, frame=k)

    def bambolea(self, amp=5.0):
        o = self.v["pinito"]
        self.t.anima(o, lambda s: dict(rotation_euler=(math.radians(amp * math.sin(s * 5.1)), math.radians(amp * 1.3 * math.sin(s * 4.3 + 1)), 0)))


# ---------------------------------------------------------------------- utilería propia de los planos
def mazo():
    """Martillo de cabeza cuadrada; origen en el agarre, mango en Z, golpea hacia +Y."""
    c, r = bib.raiz_nueva("pro_mazo")
    V, F = uti.cilindro((0, 0, -.14), (0, 0, .34), .017, 12)
    bib.malla("pro_mazo_mango", V, F, uti.madera(), c, r, True)
    V, F = uti.biselar(*uti.caja((.085, .20, .095), (0, .01, .37)), .012)
    bib.malla("pro_mazo_cabeza", V, F, uti.acero(), c, r)
    return bib.Pieza("pro_mazo", r, [r, *r.children])


def andador():
    """Andador de tubo con pelotas de tenis. Mira a -Y; origen en el suelo entre las patas."""
    c, r = bib.raiz_nueva("pro_andador")
    ac = uti.aluminio(); V, F = [], []
    def suma(g):
        k = len(V); V.extend(g[0]); F.extend(tuple(i + k for i in q) for q in g[1])
    for x in (-.27, .27):
        suma(uti.tubo(uti.suavizar_ruta([(x, .20, .04), (x, .17, .62), (x, .10, .80), (x, -.10, .80), (x, -.17, .62), (x, -.22, .04)], 6), .014))
    for z in (.36, .60):
        suma(uti.tubo([(-.27, -.185, z), (.27, -.185, z)], .012))
    bib.malla("pro_andador_tubos", V, F, ac, c, r, True)
    V, F = [], []
    for x in (-.27, .27):
        for y in (.20, -.22):
            suma(uti.bolita(.042, (x, y, .042), 14))
    bib.malla("pro_andador_bolas", V, F, uti.plastico("pro_tenis", "#CDE83A", .8), c, r, True)
    V, F = [], []
    for x in (-.27, .27):
        suma(uti.cilindro((x, .09, .80), (x, -.09, .80), .021, 14))
    bib.malla("pro_andador_puños", V, F, uti.plastico("pro_goma", "#3B3440"), c, r, True)
    return bib.Pieza("pro_andador", r, [r, *r.children])


def senal_curva(linea="PRÓXIMA CURVA", km="340 KM", icono="curva"):
    """Rombo amarillo con icono (`curva` o `arbol`) y placa de dos líneas. Cara a -Y, origen al pie."""
    c, r = bib.raiz_nueva("pro_curva")
    pieza = lambda n, g, m, s=False: bib.malla("pro_curva_" + n, g[0], g[1], m, c, r, s)
    pieza("poste", uti.cilindro((0, .05, 0), (0, .05, 2.75), .035, 14), uti.acero(), True)
    am, ne = uti.esmalte("pro_amarillo", "#FFC21A") if icono == "arbol" else uti.esmalte("pro_amarillo_sol", "#E89400"), uti.esmalte("pro_negro", "#17130F")
    def rombo(l, y0, y1, m, n):
        g = uti.prisma([(x * math.cos(math.pi / 4) - z * math.sin(math.pi / 4), x * math.sin(math.pi / 4) + z * math.cos(math.pi / 4) + 2.20) for x, z in uti.rect_redondo(l, l, .09)], y0, y1)
        pieza(n, g, m)
    rombo(1.10, .0, .03, ne, "borde"); rombo(1.02, -.008, .02, am, "fondo")
    if icono == "arbol":
        pieza("tronco", uti.prisma([(-.055, 1.82), (.055, 1.82), (.045, 2.12), (-.045, 2.12)], -.02, 0), ne)
        for i, (x, z, q) in enumerate(((0, 2.34, .20), (-.17, 2.20, .15), (.17, 2.20, .15))):
            pieza(f"copa{i}", uti.prisma([(x + q * math.cos(a), z + q * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 22)[:-1]], -.02 - i * .001, 0), ne)
    P = [(-.13, 1.86), (-.13, 2.12), (-.10, 2.24), (.0, 2.31), (.12, 2.32)]
    w = .055; izq, der = [], []
    for i, (x, z) in enumerate(P):
        a, b = P[max(i - 1, 0)], P[min(i + 1, len(P) - 1)]
        dx, dz = b[0] - a[0], b[1] - a[1]; L = math.hypot(dx, dz); izq.append((x - dz / L * w, z + dx / L * w)); der.append((x + dz / L * w, z - dx / L * w))
    if icono == "curva":
        pieza("flecha", uti.prisma(izq + der[::-1], -.02, 0), ne)
        pieza("punta", uti.prisma([(.10, 2.46), (.33, 2.32), (.10, 2.18)], -.02, 0), ne)
    pieza("placa_borde", uti.prisma(uti.rect_redondo(1.34, .62, .05, 0, 1.18), 0., .03), ne)
    pieza("placa", uti.prisma(uti.rect_redondo(1.28, .56, .04, 0, 1.18), -.008, .02), am)
    pieza("t1", uti.texto(linea, .125, .012, ancho=1.12, centro=(0, -.012, 1.31)), ne)
    pieza("t2", uti.texto(km, .205, .012, ancho=1.0, centro=(0, -.012, 1.06)), ne)
    return bib.Pieza("pro_curva", r, [r, *r.children])


def cartel_tocon():
    """Tablero sobre dos estacas: NO CHOQUES CON ESTE, «ÁRBOL» tachado y «TOCÓN» a brochazos. Cara a -Y, origen al pie."""
    c, r = bib.raiz_nueva("pro_cartel")
    pieza = lambda n, g, m, s=False: bib.malla("pro_cartel_" + n, g[0], g[1], m, c, r, s)
    ma, bl = uti.madera(), uti.esmalte("pro_cartel_crema", "#F3E3B4", .5)
    ne, ro = uti.esmalte("pro_cartel_tinta", "#241A16", .5), uti.esmalte("pro_cartel_brocha", "#C40A10", .22)
    for x in (-.46, .46):
        pieza(f"estaca{x > 0}", uti.biselar(*uti.caja((.09, .07, 1.95), (x, .075, .975)), .008), ma)
    zc, W, H = 1.42, 1.36, 1.22
    pieza("borde", uti.biselar(*uti.prisma(uti.rect_redondo(W, H, .05, 0, zc), -.005, .04), .008), ro)
    pieza("tabla", uti.prisma(uti.rect_redondo(W - .09, H - .09, .035, 0, zc), -.018, .0), bl)
    pieza("t1", uti.texto("NO CHOQUES", .225, .014, ancho=W - .20, centro=(0, -.018, zc + .385)), ne)
    pieza("t2", uti.texto("CON ESTE", .115, .014, ancho=W - .34, centro=(0, -.018, zc + .165)), ne)
    pieza("t3", uti.texto("ÁRBOL", .165, .014, ancho=.74, centro=(0, -.018, zc - .055)), ne)
    # tachón: dos brochazos torcidos con las puntas gastadas
    al = random.Random(4)
    for k, (a, dz) in enumerate(((.075, .02), (-.10, -.015))):
        P = [(x, zc - .055 + dz + a * x + al.uniform(-.006, .006)) for x in np.linspace(-.47, .47, 14)]
        g = [.017 + .012 * math.sin(math.pi * i / 13) + al.uniform(-.003, .003) for i in range(14)]
        pieza(f"tachon{k}", uti.prisma([(x, z - q) for (x, z), q in zip(P, g)] + [(x, z + q) for (x, z), q in zip(P[::-1], g[::-1])], -.042 - .004 * k, -.030), ro)
    # letras a mano: cada una con su giro, su tamaño y su goteo
    x = -.50
    for i, (l, gi, al_, dz) in enumerate((("T", -6, .275, .0), ("O", 5, .26, -.012), ("C", -4, .285, .012), ("Ó", 7, .25, -.02), ("N", -5, .28, .008))):
        V, F = uti.texto(l, al_, .016, "Archivo-Black-400.ttf", centro=(0, 0, 0))
        V = np.asarray(V, float); V[:, 0] *= .80; an = math.radians(gi); co, se = math.cos(an), math.sin(an)
        w = np.ptp(V[:, 0]); X, Z = V[:, 0] * co - V[:, 2] * se, V[:, 0] * se + V[:, 2] * co
        V = np.c_[X + x + w / 2, V[:, 1] - .018, Z + zc - .37 + dz]; pieza(f"mano{i}", (V, F), ro); x += w + .016
    for x, z, h in ((-.37, zc - .50, .10), (.02, zc - .50, .065), (.40, zc - .50, .12)):
        pieza(f"gota{x}", uti.prisma([(x - .010, z + .03), (x - .013, z - h + .013), (x, z - h), (x + .013, z - h + .013), (x + .010, z + .03)], -.032, -.018), ro)
    return bib.Pieza("pro_cartel", r, [r, *r.children])


def brillo(t, pos, seg, tam=.45, dura=.30, color="#FFFFFF"):
    """Destello blanco de cuatro puntas que nace, gira y se apaga: metal limpio, filo, estrella de sheriff."""
    raiz = fx._anclar("pro_brillo", pos, t.cam)
    V = [(0, 0, 0)] + [((1 if i % 2 == 0 else .13) * math.cos(i * math.pi / 4) * (1 if i % 4 else .62), (1 if i % 2 == 0 else .13) * math.sin(i * math.pi / 4), 0) for i in range(8)]
    o = fx._obj("pro_brillo_estrella", fx._malla("pro_brillo", V, [(0, i + 1, (i + 1) % 8 + 1) for i in range(8)], fx._plano(color)), raiz, sombra=False)
    o.location = (0, 0, .25)
    def f(s):
        u = (s - seg) / dura
        k = tam * math.sin(math.pi * u) ** .7 if 0 < u < 1 else .0001
        return dict(scale=(k, k, k), rotation_euler=(0, 0, .5 * u))
    t.anima(o, f)
    return raiz


def linterna_faro():
    """Linterna de faro (balcón, vidrios, lámpara y cúpula) para plantarla en la copa. Origen en la base."""
    c, r = bib.raiz_nueva("pro_faro")
    pieza = lambda n, g, m, s=True: bib.malla("pro_faro_" + n, g[0], g[1], m, c, r, s)
    bl, ro_ = uti.esmalte("pro_faro_blanco", "#F4F1EA"), uti.esmalte("pro_faro_rojo", "#D8261E")
    for i in range(4):
        r0, r1 = 1.05 - .09 * i, 1.05 - .09 * (i + 1)
        pieza(f"franja{i}", uti.torno([(0, i * .62), (r0, i * .62), (r1, (i + 1) * .62), (0, (i + 1) * .62)], 32), ro_ if i % 2 == 0 else bl)
    pieza("balcon", uti.torno([(0, 2.44), (1.12, 2.44), (1.12, 2.58), (0, 2.58)], 32), uti.negro())
    for k in range(12):
        a = k / 12 * 2 * math.pi; x, y = 1.06 * math.cos(a), 1.06 * math.sin(a)
        pieza(f"baranda{k}", uti.cilindro((x, y, 2.55), (x, y, 2.98), .022, 8), uti.negro())
    pieza("pasamano", uti.torno([(1.04, 2.96), (1.09, 2.96), (1.09, 3.0), (1.04, 3.0), (1.04, 2.96)], 32), uti.negro())
    lam = uti.foco("pro_faro_lampara", "#FFE9A8", 26.0)
    pieza("lampara", uti.torno([(0, 2.62), (.34, 2.62), (.40, 3.0), (.34, 3.42), (0, 3.42)], 24), lam)
    for k in range(8):
        a = k / 8 * 2 * math.pi; x, y = .66 * math.cos(a), .66 * math.sin(a)
        pieza(f"parteluz{k}", uti.cilindro((x, y, 2.58), (x, y, 3.50), .03, 8), uti.negro())
    pieza("cupula", uti.torno([(.82, 3.48), (.80, 3.56), (.62, 3.86), (.30, 4.08), (.10, 4.14), (.10, 4.26), (.05, 4.50), (0, 4.50)], 32), ro_)
    return bib.Pieza("pro_faro", r, [r, *r.children])


def hachazos(f, golpes, listo=.16):
    """Hachazos en diagonal desde el hombro izquierdo. El hacha va agarrada a la mano derecha por su origen."""
    g0, f0 = np.array((.34, .52, .78)), np.array((.2, -.80, .45)); g1, f1 = np.array((0., -1., 0.)), np.array((-.8, 0., -.6))
    p0, p1 = np.cross(g0, f0), np.cross(g1, f1)
    M0, M1 = np.array((.36, .24, 1.60)), np.array((-.02, -.46, .74))        # arriba van por fuera de la cara
    arriba = dict(mD=tuple(M0), mI=tuple(M0 - g0 * .20), hD=tuple(f0), hI=tuple(f0), pD=tuple(p0), pI=tuple(-p0), dI=(1., 1., 0.), dD=(1., 1., 0.), incl=(-9., 7.), torsion=16.)
    abajo = dict(mD=tuple(M1), mI=tuple(M1 - g1 * .20), hD=tuple(f1), hI=tuple(f1), pD=tuple(p1), pI=tuple(-p1), incl=(15., -4.), torsion=-16.)
    f.pon(**arriba)
    for i, g in enumerate(golpes):
        if i: f.en(g - .30, .16, "suave", **arriba, estira=1.05)
        f.en(g - .09, .03, "suave", estira=1.08).en(g - .07, .07, "entra", **abajo, estira=.95).en(g + .03, .12, "rebote", estira=1.0)
    return f


def bebida(fig, mano="D", t0=-1e9, t1=1e9, tam=1.65):
    """Vaso grande en el puño, para que asome por encima y por debajo del guante."""
    va = vaso(); fig.agarra(va.raiz, mano, Matrix.Translation((0, 0, -.068 * tam)) @ Matrix.Scale(tam, 4), t0, t1)
    return va


def vaso(color="#FF9A1F"):
    """Vaso con jugo, hielo, rodaja y pajita. Origen en la base."""
    c, r = bib.raiz_nueva("pro_vaso")
    V, F = uti.torno([(0, 0), (.034, 0), (.044, .125), (.040, .125), (.032, .012), (0, .012)], 24)
    vi = mat.pbr("pro_vidrio", "#DDF1F5", rugosidad=.08, barniz=.6); vi.node_tree.nodes["Principled BSDF"].inputs["Alpha"].default_value = .22
    bib.malla("pro_vaso_vidrio", V, F, vi, c, r, True).visible_shadow = False
    V, F = uti.torno([(0, .012), (.0325, .013), (.0405, .104), (0, .104)], 24)
    bib.malla("pro_vaso_jugo", V, F, uti.plastico("pro_jugo_" + color.strip("#"), color, .2), c, r, True)
    V, F = uti.tubo([(.0, .0, .03), (.012, .0, .15), (.03, .0, .19)], .0055, 8)
    bib.malla("pro_vaso_pajita", V, F, uti.plastico("pro_pajita", "#E5484D"), c, r, True)
    V, F = uti.cilindro((-.042, -.004, .125), (-.042, .004, .125), .028, 20)
    bib.malla("pro_vaso_rodaja", V, F, uti.plastico("pro_limon", "#FFD93B"), c, r)
    return bib.Pieza("pro_vaso", r, [r, *r.children])


def aplaude(t, f, ini, fin, freq=5.0, alto=.80):
    """Palmas a la altura del pecho entre `ini` y `fin`."""
    def fun(s):
        if ini <= s < fin:
            a = abs(math.sin((s - ini) * math.pi * freq)); z = alto + .03 * a
            f.base.update(mI=(.045 + .17 * a, -.36, z), mD=(-.045 - .17 * a, -.36, z), hI=(-.1, -.5, .85), hD=(.1, -.5, .85), pI=(-1., -.1, 0.), pD=(1., -.1, 0.), dI=(.05, .3, 0.), dD=(.05, .3, 0.))
    t.cada.append(fun)


def martilla(f, golpes, sube=.15, alto=1.02, lejos=.50, mano="D"):
    """Martillazos con anticipación. Herramienta con el mango en el puño."""
    m, h, p = "m" + mano, "h" + mano, "p" + mano; sg = -1 if mano == "D" else 1
    arriba = {m: (sg * .30, .02, alto + .46), h: (0., -.75, .66), p: (-sg * 1., 0., 0.)}
    abajo = {m: (sg * .17, -lejos, alto), h: (0., -.62, -.78), p: (-sg * 1., 0., 0.)}
    f.pon(**{**arriba, "d" + mano: (1., 1., 0.)})
    for g in golpes:
        f.en(g - .20, .12, "suave", **arriba, incl=(-7., 0.)).en(g - .055, .055, "entra", **abajo, incl=(11., 0.), estira=.97).en(g + .02, .10, "sale", estira=1.0)
    return f


def rodadora(radio=.34, semilla=3):
    """Arbusto rodante del desierto: maraña de ramas en bola. Origen en el centro."""
    rng = np.random.default_rng(semilla)
    cu = bpy.data.curves.new("rodadora", "CURVE"); cu.dimensions = "3D"; cu.bevel_depth = .0075; cu.bevel_resolution = 1
    cu.materials.append(mat.pbr("pro_rama_seca", "#A9824C", rugosidad=.9))
    for _ in range(70):
        p = rng.normal(size=3); p /= np.linalg.norm(p); d = np.cross(p, rng.normal(size=3)); d /= np.linalg.norm(d)
        sp = cu.splines.new("POLY"); sp.points.add(9)
        for k, q in enumerate(sp.points):
            a = (k / 9 - .5) * rng.uniform(1.6, 3.0)
            v = (p * math.cos(a) + d * math.sin(a)) * radio * (1 + .14 * math.sin(k * 1.7 + p[0] * 9)) * rng.uniform(.82, 1.02); q.co = (*v, 1)
    o = bpy.data.objects.new("rodadora", cu); bpy.context.scene.collection.objects.link(o)
    return o


def piedras(t, centro, seg, cantidad=18, radio=1.2, alto=1.3, libre=.42, color="#8C7466", tam=(.03, .085), semilla=4):
    """Piedras y terrones que se despegan del suelo en `seg` y quedan flotando alrededor de `centro`. `libre`: radio sin piedras."""
    rng = np.random.default_rng(semilla); m = mat.pbr("pro_piedra", color, rugosidad=.95, relieve=.7, escala_relieve=26, mancha=.35)
    raiz = bpy.data.objects.new("piedras", None); t.s.collection.objects.link(raiz)
    for i in range(cantidad):
        V, F = uti.bolita(1.0, (0, 0, 0), 7); V = np.asarray(V, float)
        V = V * (1 + .30 * np.sin(V @ rng.normal(0, 2.6, 3) + rng.uniform(0, 6)))[:, None] * rng.uniform(.62, 1.0, 3)
        o = bib.malla(f"pro_piedra_{i}", V, F, m, t.s.collection); o.parent = raiz
        a = i * 2.399 + rng.uniform(-.3, .3); r = libre + (radio - libre) * math.sqrt((i + .5) / cantidad); q_ = rng.uniform(*tam)
        x, y = centro[0] + r * math.cos(a), centro[1] + r * math.sin(a); z = mundo.alto_suelo(x, y)
        h, d, v, w, f = alto * rng.uniform(.35, 1.0), rng.uniform(0, .22), rng.uniform(2.2, 4.0), rng.normal(0, 2.4, 3), rng.uniform(0, 6)
        def pos(s, x=x, y=y, z=z, h=h, d=d, v=v, w=w, f=f, k=q_):
            q = max(s - seg - d, 0); u = 1 - math.exp(-q * v)
            return dict(location=(x + .02 * math.sin(s * 7 + f), y, z - k * 1.2 + (h + k) * u + .035 * math.sin(s * 5.2 + f) * u), rotation_euler=tuple(w * q), scale=(k,) * 3)
        t.anima(o, pos)
    return raiz


def pala_mano(fig, objeto, mano="D", sube=0.0, giro=0.0, t0=-1e9, t1=1e9):
    """Agarra `objeto` por su origen con desplazamiento a lo largo del puño y giro sobre su eje."""
    fig.agarra(objeto, mano, Matrix.Translation((0, 0, sube)) @ Matrix.Rotation(math.radians(giro), 4, "Z"), t0, t1)


def aqui(fig, seg, p):
    """Punto del mundo en coordenadas de la figura (para llevar una mano a un objeto)."""
    return tuple(fig.raiz(seg).inverted() @ Vector(p))
