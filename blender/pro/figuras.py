"""Personajes toon con tinta: cabeza de bola, cuerpo de judía, extremidades de goma y cara vectorial.

Cada figura es una sola malla de topología fija que se recoloca por cuadro desde una línea de tiempo de canales
(`fig.en(segundo, dur, 'rebote', mD=(...), cara='susto')`). El contorno es un casco invertido: solo se ven sus caras
traseras. Frente local -Y; izquierda del personaje +X (a la derecha de quien lo mira de frente).
"""
import functools
import math
import random
import zlib
import bpy
import numpy as np
from mathutils import Matrix, Vector
import biblioteca as bib
import materiales as mat
import rutas

TINTA = "#2B0E12"
R = .25                     # radio de cabeza (m): persona de ~1,6 m
FIGURAS = []                # vivas en la escena; `actualizar_todas(seg)` las mueve


# ------------------------------------------------------------------ curvas de tiempo
def _suave(t): return t * t * (3 - 2 * t)
def _sale(t): return 1 - (1 - t) ** 3
def _entra(t): return t ** 3
def _rebote(t):
    c = 1.9
    return 1 + (c + 1) * (t - 1) ** 3 + c * (t - 1) ** 2
def _muelle(t): return 1 - math.exp(-6.2 * t) * math.cos(13.5 * t) * (1 - t) if t < 1 else 1.0
def _anticipa(t):
    c = 1.4
    return (c + 1) * t ** 3 - c * t ** 2 if t < .5 else 1 + (c + 1) * (t - 1) ** 3 + c * (t - 1) ** 2 + (1 - t) * (-.25)
def _corte(t): return 1.0
def _lineal(t): return t


CURVAS = dict(suave=_suave, sale=_sale, entra=_entra, rebote=_rebote, muelle=_muelle, anticipa=_anticipa, corte=_corte, lineal=_lineal)

# ------------------------------------------------------------------ expresiones
_N = dict(ojo=1.0, lid=0.0, lidA=0.0, bajo=0.0, feliz=0.0, pup=1.0, mira=(0., 0.), cejaH=0.0, cejaA=0.0, cejaC=.35,
          bw=.24, bc=.10, ba=0.0, bo=0.0, bt=0.0, bd=0.0, bg=0.0, bl=0.0, by=0.0, bx=0.0, rojo=0.0, tiembla=0.0, sudor=0.0, lagr=0.0, ojoE=1.0)
CARAS = {
    "neutral": {}, "sonrie": dict(bc=.34, bw=.27, cejaH=.05), "feliz": dict(feliz=1., bc=.42, bw=.32, ba=.34, bd=1., bl=.8, cejaH=.12),
    "orgullo": dict(lid=.36, bc=.36, bw=.25, bt=.12, cejaH=.14, cejaC=.5), "ilusion": dict(ojoE=1.12, pup=1.35, bc=.44, bw=.30, ba=.40, bd=1., bl=.9, cejaH=.2),
    "susto": dict(ojoE=1.28, pup=.55, bw=.16, bo=1., ba=.46, bc=-.02, cejaH=.30, cejaA=-.22, tiembla=.4), "grito": dict(ojoE=1.32, pup=.42, bw=.25, bo=.7, ba=.72, by=-.05, bc=-.08, bl=.8, bd=1., cejaH=.34, cejaA=-.25, tiembla=1.),
    "asombro": dict(ojoE=1.2, pup=.9, bw=.11, bo=1., ba=.24, bc=0., cejaH=.26), "furia": dict(lid=.26, lidA=.55, bajo=.14, pup=.62, cejaA=.62, cejaH=-.10, cejaC=.1, bw=.30, ba=.30, bg=1., bd=1., bc=-.10, rojo=1., tiembla=.8),
    "enojo": dict(lid=.22, lidA=.42, pup=.8, cejaA=.46, cejaH=-.05, cejaC=.1, bw=.22, bc=-.26), "codicia": dict(lid=.10, bajo=.12, bc=.50, bw=.35, ba=.34, bg=1., bd=1., cejaH=.14, cejaA=.12),
    "picaro": dict(lid=.34, lidA=.16, bajo=.10, bc=.32, bw=.25, bt=.22, cejaH=.08, cejaA=.10, mira=(.6, 0.)), "aburrido": dict(lid=.52, bw=.20, bc=.0, cejaH=.0, cejaC=.05), "sereno": dict(lid=.40, bc=.24, bw=.22, cejaH=.08),
    "triste": dict(lid=.16, lidA=-.42, pup=1.15, cejaA=-.44, cejaH=.10, bw=.20, bc=-.36), "llanto": dict(lid=.10, lidA=-.5, pup=1.3, cejaA=-.55, cejaH=.14, bw=.27, ba=.36, bc=-.40, bl=.6, lagr=1., tiembla=.5),
    "boquiabierto": dict(ojoE=1.16, pup=.6, bw=.19, bo=1., ba=.90, by=-.16, bc=0., bl=.5, cejaH=.24, cejaA=-.18), "concentrado": dict(lid=.16, lidA=.12, pup=.72, cejaA=.22, cejaH=-.02, bw=.15, bc=-.10, bt=.08, sudor=.6),
    "hipnosis": dict(ojoE=1.18, pup=.8, bw=.10, bo=1., ba=.10, cejaH=.18), "dolor": dict(feliz=0., ojo=.10, cejaA=.45, cejaH=-.08, bw=.27, ba=.26, bg=1., bd=1., bc=-.12, tiembla=.6),
    "ko": dict(ojoE=1.05, bw=.20, bt=.14, bc=-.12, ba=.14, bl=1., cejaH=.1, cejaA=-.2), "silba": dict(feliz=1., bw=.055, bo=1., ba=.085, cejaH=.14), "duda": dict(lid=.18, cejaH=.14, cejaA=-.18, bw=.18, bc=-.14, bt=.2),
}
# ------------------------------------------------------------------ posturas: manos relativas al pie de la figura
_P = dict(cadera=.46, incl=(0., 0.), curva=(0., 0.), torsion=0.0, estira=1.0, cab=(0., 0., 0.), cabO=(0., 0., 0.), cabE=1.0,
          mI=(.27, -.05, .52), mD=(-.27, -.05, .52), cI=(.9, .5, -.1), cD=(-.9, .5, -.1), hI=(0., 0., -1.), hD=(0., 0., -1.), pI=(-1., 0., 0.), pD=(1., 0., 0.),
          dI=(.35, .2, 0.), dD=(.35, .2, 0.), fI=(.095, 0., 0.), fD=(-.095, 0., 0.), aI=8., aD=-8., rI=(.3, -1., .1), rD=(-.3, -1., .1), puntaI=0., puntaD=0.,
          pos=(0., 0., 0.), giro=0.0, vuelco=(0., 0.), gorro=(0., 0., 0.), gafas=(0., 0.), escala=1.0)
POSES = {
    "de_pie": {}, "jarras": dict(mI=(.215, -.10, .60), mD=(-.215, -.10, .60), cI=(1., .25, .15), cD=(-1., .25, .15), hI=(-.5, -.5, -.4), hD=(.5, -.5, -.4), pI=(-.6, .6, 0.), pD=(.6, .6, 0.), dI=(.8, .5, 0.), dD=(.8, .5, 0.), incl=(-4., 0.)),
    "abiertos": dict(mI=(.56, -.16, .98), mD=(-.56, -.16, .98), cI=(.3, .3, -1.), cD=(-.3, .3, -1.), hI=(.8, -.2, .5), hD=(-.8, -.2, .5), pI=(0., -1., .2), pD=(0., -1., .2), dI=(.05, 0., 0.), dD=(.05, 0., 0.), incl=(-6., 0.)),
    "arriba": dict(mI=(.38, -.08, 1.55), mD=(-.38, -.08, 1.55), cI=(1., .2, 0.), cD=(-1., .2, 0.), hI=(.25, 0., 1.), hD=(-.25, 0., 1.), pI=(0., -1., 0.), pD=(0., -1., 0.), dI=(.0, 0., 0.), dD=(.0, 0., 0.), estira=1.06),
    "agachado": dict(cadera=.27, incl=(26., 0.), mI=(.20, -.42, .16), mD=(-.20, -.42, .16), fI=(.14, .02, 0.), fD=(-.14, .02, 0.), rI=(.9, -1., .3), rD=(-.9, -1., .3), cab=(0., 14., 0.)),
    "sentado": dict(cadera=.05, incl=(-8., 0.), fI=(.15, -.46, .03), fD=(-.15, -.46, .03), rI=(.35, -.2, 1.), rD=(-.35, -.2, 1.), mI=(.30, -.02, .06), mD=(-.30, -.02, .06), puntaI=55., puntaD=55.),
    "silla": dict(cadera=.42, incl=(-12., 0.), fI=(.12, -.44, 0.), fD=(-.12, -.44, 0.), rI=(.2, -.6, 1.), rD=(-.2, -.6, 1.), mI=(.29, -.20, .60), mD=(-.29, -.20, .60), hI=(0., -1., -.1), hD=(0., -1., -.1), pI=(0., 0., -1.), pD=(0., 0., -1.), dI=(.6, .4, 0.), dD=(.6, .4, 0.)),
    "volante": dict(cadera=.06, incl=(-5., 0.), fI=(.12, -.46, .02), fD=(-.12, -.46, .02), rI=(.2, -.4, 1.), rD=(-.2, -.4, 1.), mI=(.155, -.40, .46), mD=(-.155, -.40, .46), cI=(.9, 0., -.8), cD=(-.9, 0., -.8), hI=(-.35, -.5, .75), hD=(.35, -.5, .75), pI=(-.4, -.8, -.2), pD=(.4, -.8, -.2), dI=(.86, .7, 0.), dD=(.86, .7, 0.)),
}
DIRECCIONES = {"hI", "hD", "pI", "pD", "cI", "cD", "rI", "rD"}


# ------------------------------------------------------------------ álgebra
def _u(v):
    v = np.asarray(v, float)
    n = math.sqrt(float(v @ v))
    return v / n if n > 1e-9 else np.array((0., 0., 1.))


def _rx(a): c, s = math.cos(a), math.sin(a); return np.array(((1, 0, 0), (0, c, -s), (0, s, c)))
def _ry(a): c, s = math.cos(a), math.sin(a); return np.array(((c, 0, s), (0, 1, 0), (-s, 0, c)))
def _rz(a): c, s = math.cos(a), math.sin(a); return np.array(((c, -s, 0), (s, c, 0), (0, 0, 1)))


def _capsula(P, r, extra=3):
    """Añade tapas redondas a una polilínea con radios."""
    P, r = np.asarray(P, float), np.asarray(r, float)
    a, b = _u(P[0] - P[1]), _u(P[-1] - P[-2])
    k = np.linspace(90, 0, extra + 1)[:-1] * math.pi / 180
    ini = [P[0] + a * r[0] * math.sin(x) for x in k]; ri = [max(r[0] * math.cos(x), 1e-5) for x in k]
    fin = [P[-1] + b * r[-1] * math.sin(x) for x in k[::-1]]; rf = [max(r[-1] * math.cos(x), 1e-5) for x in k[::-1]]
    return np.vstack([ini, P, fin]), np.concatenate([ri, r, rf])


def _anillos_tubo(P, r, ref=(.31, .17, .93)):
    n = len(P)
    T = np.empty_like(P)
    T[1:-1] = P[2:] - P[:-2]; T[0] = P[1] - P[0]; T[-1] = P[-1] - P[-2]
    T /= np.linalg.norm(T, axis=1)[:, None] + 1e-12
    U, V = np.empty_like(P), np.empty_like(P)
    u = np.cross(T[0], ref); u = u / (np.linalg.norm(u) + 1e-9)
    for i in range(n):
        u = u - T[i] * (u @ T[i]); u = u / (math.sqrt(u @ u) + 1e-9)
        U[i], V[i] = u, np.cross(T[i], u)
    return P, U * r[:, None], V * r[:, None]


def _goma(A, B, L, polo, n):
    """Curva de goma de largo L entre A y B doblada hacia `polo`; si no llega, se estira."""
    d = B - A; D = math.sqrt(d @ d) + 1e-9; dn = d / D
    L = max(L, D * 1.004)
    h = math.sqrt(max((L * .5) ** 2 - (D * .5) ** 2, 0))
    q = np.asarray(polo, float); q = q - dn * (q @ dn); q = q / (math.sqrt(q @ q) + 1e-9)
    C = (A + B) / 2 + q * h * 1.18
    t = np.linspace(0, 1, n)[:, None]
    return (1 - t) ** 3 * A + 3 * (1 - t) ** 2 * t * (C * .82 + A * .18) + 3 * (1 - t) * t ** 2 * (C * .82 + B * .18) + t ** 3 * B


# ------------------------------------------------------------------ materiales
def _mat_plano(nombre, color=None, textura=None, luz=.62, alfa=False, brillo=0.0, hondo=1.45):
    """Color plano medio autoiluminado: la escena lo tiñe sin comerse el dibujo. `nivel()` ajusta la parte propia."""
    m, n, l = mat.nuevo(nombre)
    if n is None:
        return m
    n.remove(n["Principled BSDF"])
    if textura:
        uv = n.new("ShaderNodeUVMap")
        t = n.new("ShaderNodeTexImage"); t.image = mat.imagen(rutas.img(textura)); t.extension = "EXTEND"; l.new(uv.outputs[0], t.inputs[0])
        g = n.new("ShaderNodeGamma"); g.inputs[1].default_value = hondo; l.new(t.outputs[0], g.inputs[0])
        col = g.outputs[0]
    else:
        c = n.new("ShaderNodeRGB"); c.outputs[0].default_value = tuple(x ** hondo for x in mat._color(color)[:3]) + (1.0,); col = c.outputs[0]
    e = n.new("ShaderNodeEmission"); e.name = "propia"; l.new(_volumen(n, l, col) if luz < .8 and not alfa else col, e.inputs[0]); e.inputs[1].default_value = luz * NIVEL[0]
    e["luz"] = luz
    d = n.new("ShaderNodeBsdfDiffuse"); l.new(col, d.inputs[0])
    dm = n.new("ShaderNodeMixShader"); dm.inputs[0].default_value = 1 - luz
    tr0 = n.new("ShaderNodeBsdfDiffuse"); tr0.inputs[0].default_value = (0, 0, 0, 1)
    l.new(tr0.outputs[0], dm.inputs[1]); l.new(d.outputs[0], dm.inputs[2])
    a = n.new("ShaderNodeAddShader"); l.new(e.outputs[0], a.inputs[0]); l.new(dm.outputs[0], a.inputs[1])
    s = a.outputs[0]
    if brillo:
        g = n.new("ShaderNodeBsdfGlossy"); g.inputs["Roughness"].default_value = .18
        fr = n.new("ShaderNodeFresnel"); fr.inputs[0].default_value = 1.4
        mx = n.new("ShaderNodeMixShader"); l.new(fr.outputs[0], mx.inputs[0]); l.new(s, mx.inputs[1]); l.new(g.outputs[0], mx.inputs[2]); s = mx.outputs[0]
    if alfa:
        tp = n.new("ShaderNodeBsdfTransparent"); mx = n.new("ShaderNodeMixShader")
        l.new(t.outputs[1], mx.inputs[0]); l.new(tp.outputs[0], mx.inputs[1]); l.new(s, mx.inputs[2]); s = mx.outputs[0]
    l.new(s, n["Material Output"].inputs["Surface"])
    m.cycles.emission_sampling = "NONE"
    return m


NIVEL = [2.3]


# Luz de dibujante: lado de sombra suave y sombra de contacto, para que la figura tenga volumen y no parezca una pegatina.
LADO = [(-.52, .62, .58)]                              # de dónde entra, en ejes de cámara: derecha, arriba y hacia el espectador
SOMBRA = {"dia": ("#A9B2DA", "#8488B4"), "manana": ("#B9AFD2", "#8D83AC"), "tarde": ("#B08FB4", "#805F8C"), "anochecer": ("#8A86C4", "#5A5690"), "furia": ("#A0707E", "#70404E"), "noche": ("#7C93D8", "#4C5C98")}
TONO = [SOMBRA["dia"]]


def _volumen(n, l, col):
    def capa(ent, valor, a, b, color, nombre):         # color * (sombra -> blanco) según `valor`
        mr = n.new("ShaderNodeMapRange"); mr.interpolation_type = "SMOOTHSTEP"; l.new(valor, mr.inputs[0]); mr.inputs[1].default_value, mr.inputs[2].default_value = a, b
        mx = n.new("ShaderNodeMix"); mx.data_type = "RGBA"; mx.name = nombre; l.new(mr.outputs[0], mx.inputs[0]); mx.inputs[6].default_value = mat._color(color); mx.inputs[7].default_value = (1., 1., 1., 1.)
        mu = n.new("ShaderNodeMix"); mu.data_type = "RGBA"; mu.blend_type = "MULTIPLY"; mu.inputs[0].default_value = 1.; l.new(ent, mu.inputs[6]); l.new(mx.outputs[2], mu.inputs[7])
        return mu.outputs[2]
    ge = n.new("ShaderNodeNewGeometry"); vt = n.new("ShaderNodeVectorTransform"); vt.vector_type = "NORMAL"; vt.convert_from, vt.convert_to = "WORLD", "CAMERA"; l.new(ge.outputs["Normal"], vt.inputs[0])
    dt = n.new("ShaderNodeVectorMath"); dt.operation = "DOT_PRODUCT"; dt.name = "lado"; l.new(vt.outputs[0], dt.inputs[0]); x, y, z = LADO[0]; dt.inputs[1].default_value = (x, y, -z)
    ao = n.new("ShaderNodeAmbientOcclusion"); ao.samples = 6; ao.inputs["Distance"].default_value = .16
    return capa(capa(col, dt.outputs["Value"], -.12, .52, TONO[0][0], "tono_lado"), ao.outputs["AO"], .10, .85, TONO[0][1], "tono_toca")


def lado(x, clima="dia", y=.62, z=.58):
    """Por qué lado entra la luz de dibujante (x > 0, por la derecha) y de qué color es la sombra. La llama `Toma.camara` con el sol del plano."""
    LADO[0], TONO[0] = (x, y, z), SOMBRA[clima]
    for m in bpy.data.materials:
        if m.use_nodes and "lado" in m.node_tree.nodes:
            n = m.node_tree.nodes; n["lado"].inputs[1].default_value = (x, y, -z)
            for k, c in zip(("tono_lado", "tono_toca"), TONO[0]): n[k].inputs[6].default_value = mat._color(c)


def nivel(x):
    """Brillo propio de las figuras para la luz del plano (día 2,3 · atardecer 1,3 · noche 0,55 · interior 1,2)."""
    NIVEL[0] = x
    for m in bpy.data.materials:
        if m.use_nodes and "propia" in m.node_tree.nodes:
            e = m.node_tree.nodes["propia"]
            e.inputs[1].default_value = e["luz"] * x


def _mat_tinta():
    m, n, l = mat.nuevo("tinta_casco")
    if n is None:
        return m
    n.remove(n["Principled BSDF"])
    g = n.new("ShaderNodeNewGeometry"); e = n.new("ShaderNodeEmission"); e.inputs[0].default_value = mat._color(TINTA)
    e.name = "propia"; e["luz"] = 1 / 2.3; e.inputs[1].default_value = NIVEL[0] / 2.3                                  # de noche la tinta también se apaga
    t = n.new("ShaderNodeBsdfTransparent"); mx = n.new("ShaderNodeMixShader")
    l.new(g.outputs["Backfacing"], mx.inputs[0]); l.new(t.outputs[0], mx.inputs[1]); l.new(e.outputs[0], mx.inputs[2])
    l.new(mx.outputs[0], n["Material Output"].inputs["Surface"])
    m.cycles.emission_sampling = "NONE"
    return m


def _mat_cristal(nombre, color, paso=.55):
    """Lente teñida: deja ver los ojos y guarda un brillo."""
    m, n, l = mat.nuevo(nombre)
    if n is None:
        return m
    n.remove(n["Principled BSDF"])
    tr = n.new("ShaderNodeBsdfTransparent"); tr.inputs[0].default_value = mat._color(color)
    e = n.new("ShaderNodeEmission"); e.name = "propia"; e["luz"] = .55; e.inputs[0].default_value = mat._color(color); e.inputs[1].default_value = .55 * NIVEL[0]
    mx = n.new("ShaderNodeMixShader"); mx.inputs[0].default_value = 1 - paso; mx.name = "opacidad"; l.new(tr.outputs[0], mx.inputs[1]); l.new(e.outputs[0], mx.inputs[2])
    g = n.new("ShaderNodeBsdfGlossy"); g.inputs["Roughness"].default_value = .05
    m2 = n.new("ShaderNodeMixShader"); m2.inputs[0].default_value = .10; l.new(mx.outputs[0], m2.inputs[1]); l.new(g.outputs[0], m2.inputs[2])
    l.new(m2.outputs[0], n["Material Output"].inputs["Surface"])
    m.cycles.emission_sampling = "NONE"
    return m


# ------------------------------------------------------------------ malla de topología fija
DETALLE = 2                  # subdivisiones de cuerpo y tinta: contornos curvos de cerca


def _afina(m):
    """Lo que Catmull-Clark encoge un anillo de `m` lados; se compensa al colocarlo."""
    return 6 / (4 + 2 * math.cos(2 * math.pi / m)) if DETALLE else 1.0


class _Malla:
    def __init__(self, nombre):
        self.nombre, self.caras, self.slots, self.uvs, self.mats, self.n, self.rango = nombre, [], [], [], [], 0, {}

    def slot(self, m):
        if m not in self.mats:
            self.mats.append(m)
        return self.mats.index(m)

    def anillos(self, clave, n, m, material, uv=False):
        s, a = self.slot(material), self.n
        for i in range(n - 1):
            for j in range(m):
                k = (j + 1) % m
                self.caras.append((a + i * m + j, a + i * m + k, a + (i + 1) * m + k, a + (i + 1) * m + j)); self.slots.append(s)
                self.uvs += [(j / m, i / (n - 1)), ((j + 1) / m, i / (n - 1)), ((j + 1) / m, (i + 1) / (n - 1)), (j / m, (i + 1) / (n - 1))] if uv else [(0, 0)] * 4
        self.rango[clave] = (a, n, m); self.n += n * m

    def rejilla(self, clave, n, m, material):
        """n filas por m columnas de puntos."""
        s, a = self.slot(material), self.n
        for i in range(n - 1):
            for j in range(m - 1):
                self.caras.append((a + i * m + j, a + i * m + j + 1, a + (i + 1) * m + j + 1, a + (i + 1) * m + j)); self.slots.append(s)
                self.uvs += [(j / (m - 1), i / (n - 1)), ((j + 1) / (m - 1), i / (n - 1)), ((j + 1) / (m - 1), (i + 1) / (n - 1)), (j / (m - 1), (i + 1) / (n - 1))]
        self.rango[clave] = (a, n, m); self.n += n * m

    def crear(self, col, sombra=True, curva=False):
        self.co = np.zeros((self.n, 3), np.float32)
        me = bpy.data.meshes.new(self.nombre)
        me.from_pydata(np.random.default_rng(1).normal(0, .1, (self.n, 3)).tolist(), [], self.caras)
        for m in self.mats:
            me.materials.append(m)
        me.polygons.foreach_set("material_index", self.slots)
        me.polygons.foreach_set("use_smooth", [True] * len(self.caras))
        u = me.uv_layers.new(name="UVMap"); u.data.foreach_set("uv", np.asarray(self.uvs, np.float32).ravel())
        self.o = bpy.data.objects.new(self.nombre, me); col.objects.link(self.o)
        self.o.visible_shadow = sombra
        self.cs = {}
        for _, n, m in self.rango.values():
            if m not in self.cs:
                a = np.linspace(0, 2 * math.pi, m, endpoint=False); self.cs[m] = (np.cos(a)[None, :, None] * _afina(m), np.sin(a)[None, :, None] * _afina(m)) if curva else (np.cos(a)[None, :, None], np.sin(a)[None, :, None])
        if curva and DETALLE:
            s = self.o.modifiers.new("curva", "SUBSURF"); s.levels = s.render_levels = DETALLE; s.uv_smooth = "PRESERVE_BOUNDARIES"; s.boundary_smooth = "PRESERVE_CORNERS"
        return self

    def pon_anillos(self, clave, C, U, V):
        a, n, m = self.rango[clave]
        c, s = self.cs[m]
        self.co[a:a + n * m] = (C[:, None] + c * U[:, None] + s * V[:, None]).reshape(-1, 3)

    def pon(self, clave, P):
        a, n, m = self.rango[clave]
        self.co[a:a + n * m] = np.asarray(P, np.float32).reshape(-1, 3)

    def codo(self, clave, C, tope):
        """En un codo muy cerrado los anillos de dentro se cruzan y la tinta asoma como un punto: nadie pasa del centro de la curva."""
        a, n, m = self.rango[clave]
        T = np.gradient(C, axis=0); L = np.linalg.norm(T, axis=1) + 1e-9; k = np.gradient(T / L[:, None], axis=0) / L[:, None]
        q = np.linalg.norm(k, axis=1); i = np.flatnonzero(q > 6.)
        if len(i):
            N = k[i] / q[i, None]; V = self.co[a:a + n * m].reshape(n, m, 3)
            d = np.einsum("imk,ik->im", V[i] - C[i, None], N) - tope / q[i, None]
            V[i] -= (np.maximum(d, 0.)[..., None] * N[:, None]).astype(np.float32)

    def subir(self):
        me = self.o.data
        me.vertices.foreach_set("co", self.co.ravel())
        me.update()


# ------------------------------------------------------------------ vestuario y reparto
REPARTO = {
    "gruero": dict(ropa="ropa_gruero.png", manga="#F2DFB8", mangaL=.42, puno="#E8742A", pierna="#2F66B0", bota="#8A4B22", botaL=.34, gorro="gorra", gafas=True, panza=1.12, ancho=1.05, ojos=.86),
    "sheriff": dict(ropa="ropa_sheriff.png", manga="#D3AE72", mangaL=1.0, puno="#B98F54", pierna="#5A3A22", bota="#7A4426", botaL=.45, gorro="sheriff", bigote="#4A2A1A", ceja="#4A2A1A", panza=1.10, ancho=1.12),
    "obrero": dict(ropa="ropa_obrero.png", manga="#2C4A86", mangaL=.42, puno="#3E62AC", pierna="#3E5C86", bota="#C98A3A", botaL=.34, gorro="casco", ancho=.98),
    "obrera": dict(ropa="ropa_obrero.png", manga="#2C4A86", mangaL=.42, puno="#3E62AC", pierna="#3E5C86", bota="#C98A3A", botaL=.34, gorro="casco_blanco", pestanas=True, ancho=.92),
    "viejita": dict(ropa="ropa_viejita.png", manga="#B58AD6", mangaL=1.0, puno="#FBF2E2", pierna="#F3D9C8", bota="#7A4A8C", botaL=.12, gorro="mono", gafas="finas", falda="#6A44A0", vuelo="#F6C1DC", ancho=.94, alto=.86, pestanas=True, ojos=.8),
    "conductor": dict(ropa="ropa_hawaiana.png", manga="#18A79B", mangaL=.42, puno="#FFE066", pierna="#E8DCC2", bota="#FFF4E2", botaL=.16, gorro="tupe"),
    "conductora": dict(ropa="ropa_rayas.png", manga="#FFF4E2", mangaL=1.0, puno="#2D4B8E", pierna="#C9423A", bota="#2B2B30", botaL=.2, gorro="melena", pestanas=True, ancho=.92),
    "ejecutivo": dict(ropa="ropa_traje.png", manga="#3C4657", mangaL=1.0, puno="#FAF7F0", pierna="#3C4657", bota="#20252E", botaL=.12, gorro="calvo"),
    "joven": dict(ropa="ropa_sudadera.png", manga="#E5484D", mangaL=1.0, puno="#B8323A", pierna="#38507A", bota="#FAF7F0", botaL=.2, gorro="rizos"),
    "mecanico": dict(ropa="ropa_mecanico.png", manga="#5E7D4F", mangaL=.8, puno="#6F9160", pierna="#5E7D4F", bota="#2E1B12", botaL=.34, gorro="gorro_lana", bigote="#2B2B30", ancho=1.06, panza=1.08),
}
PIEL = "#FBF8F0"
K = 49                       # columnas de las bandas de la cara
_S = -np.cos(np.linspace(0, math.pi, K))
_E = np.sqrt(np.clip(1 - _S ** 2, 0, 1))


class Figura:
    def __init__(self, tipo, nombre=None, semilla=None, **cambios):
        """`tipo` es una clave de REPARTO; `cambios` sustituye prendas o proporciones."""
        self.d = {**REPARTO[tipo], **cambios}
        self.tipo, self.nombre = tipo, nombre or tipo
        self.col = bib.coleccion("figuras")
        self.eventos, self.base = {}, {**_P, **_N}
        self.simbolos, self.caminatas, self.extras, self.agarres = [], [], [], []
        self.rnd = random.Random(semilla if semilla is not None else zlib.crc32(self.nombre.encode()) % 9999)
        t, self.parpadeos = self.rnd.uniform(.4, 1.6), []
        while t < 90:
            self.parpadeos.append(t); t += self.rnd.uniform(1.7, 3.0)
        self.fase, self.trazo, self.parpadea, self.respira = self.rnd.uniform(0, 6), 1.0, True, 1.0
        self.padre = None                           # callable(seg) -> Matrix del soporte (coche, silla)
        self.visible = True
        self._construir()
        FIGURAS.append(self)

    # -------------------------------------------------------------- línea de tiempo
    def pon(self, pose=None, cara=None, **ch):
        """Estado inicial."""
        self.base.update(self._canales(pose, cara, ch)); return self

    def _canales(self, pose, cara, ch):
        out = {}
        if pose:
            out.update({k: v for k, v in {**_P, **POSES[pose]}.items() if k not in ("pos", "giro", "vuelco", "gorro", "gafas", "escala")})
        if cara:
            out.update({**{k: v for k, v in _N.items() if k != "mira"}, **CARAS[cara]})
        out.update(ch)
        for k in ch:
            if k not in self.base:
                raise KeyError(f"canal desconocido: {k}")
        return out

    def en(self, seg, dur=.25, curva="suave", pose=None, cara=None, **ch):
        """Desde `seg` lleva los canales dados a su nuevo valor en `dur` segundos."""
        for k, v in self._canales(pose, cara, ch).items():
            self.eventos.setdefault(k, []).append((seg, max(dur, 1e-4), curva, v))
        return self

    def valor(self, k, seg):
        v = np.asarray(self.base[k], float)
        ev = sorted(self.eventos.get(k, ()), key=lambda e: e[0])
        for i, (t0, d, cur, obj) in enumerate(ev):
            if seg < t0:
                break
            hasta = min(seg, ev[i + 1][0]) if i + 1 < len(ev) else seg
            x = min(max((hasta - t0) / d, 0), 1)
            v = v + (np.asarray(obj, float) - v) * CURVAS[cur](x)
        return v if v.ndim else float(v)

    def golpe(self, seg, fuerza=1.0):
        """Aplastón y rebote de todo el cuerpo más salto del sombrero: para impactos y aterrizajes."""
        self.en(seg, .07, "sale", estira=1 - .20 * fuerza).en(seg + .07, .45, "muelle", estira=1.0)
        self.en(seg + .02, .10, "sale", gorro=(.10 * fuerza, 6. * fuerza, 0.)).en(seg + .14, .35, "muelle", gorro=(0., 0., 0.))
        return self

    def camina(self, t0, t1, desde, hacia, pasos=None, alza=.09, brazos=True):
        """Anda en línea recta con ciclo de goma; deja a la figura en `hacia`."""
        a, b = np.array((*desde, 0.)[:3], float), np.array((*hacia, 0.)[:3], float)
        dist = float(np.linalg.norm(b - a))
        self.caminatas.append((t0, t1, a, b, pasos or max(2, round(dist / .34)), alza, brazos))
        d = b - a
        g = math.degrees(math.atan2(d[0], -d[1])); g += 360 * round((float(self.valor("giro", t0)) - g) / 360)      # por el lado corto: 191° y -169° son el mismo rumbo
        self.en(t0, .12, "suave", giro=g)
        self.en(t0, .0001, "corte", pos=tuple(a)); self.en(t1, .0001, "corte", pos=tuple(b))
        return self

    def simbolo(self, t0, t1, cual, tam=1.0):
        """Cambia la pupila por `dolar`, `flecha`, `espiral`, `arbol` o `brillo` entre t0 y t1."""
        self.simbolos.append((t0, t1, cual, tam)); return self

    def agarra(self, objeto, mano="D", offset=None, t0=-1e9, t1=1e9):
        """El objeto sigue a la mano: Z local a lo largo del puño (hacia el pulgar), Y local hacia los dedos."""
        self.agarres.append((objeto, mano, offset or Matrix.Identity(4), t0, t1)); return self

    # -------------------------------------------------------------- construcción
    def _construir(self):
        d, no = self.d, self.nombre
        piel = _mat_plano("fig_piel", PIEL, luz=.60, hondo=1.0)
        tin = _mat_plano("fig_tinta", TINTA, luz=1.0); casco = _mat_tinta()
        ropa = _mat_plano("fig_" + d["ropa"], textura=d["ropa"])
        def color(c): return _mat_plano("fig_" + c, c)
        z, h = _Malla(no + "_cuerpo"), _Malla(no + "_tinta")
        for m_, cas in ((z, False), (h, True)):
            q = (lambda c: casco) if cas else color
            pi, ro = (casco, casco) if cas else (piel, ropa)
            m_.anillos("torso", 24, 32, ro, uv=True)
            m_.anillos("cabeza", 22, 40, pi)
            if d.get("falda"):
                m_.anillos("falda", 9, 32, q(d["falda"])); m_.anillos("vuelo", 4, 32, q(d.get("vuelo", d["falda"])))
            for s in "ID":
                m_.anillos("brazo" + s, 20, 10, pi); m_.anillos("manga" + s, 16, 12, q(d["manga"])); m_.anillos("puno" + s, 6, 12, q(d["puno"]))
                m_.anillos("pierna" + s, 18, 12, q(d["pierna"])); m_.anillos("cana" + s, 8, 12, q(d["bota"])); m_.anillos("zapato" + s, 13, 16, q(d["bota"]))
                m_.anillos("palma" + s, 11, 14, pi)
                for k in range(4):
                    m_.anillos(f"dedo{s}{k}", 11, 8, pi)
        z.crear(self.col, curva=True); h.crear(self.col, sombra=False, curva=True)
        h.o.visible_diffuse = h.o.visible_glossy = False      # el casco no se refleja: en un cristal saldría como picos negros
        c = _Malla(no + "_cara")
        bl, ne, bo, le, di = _mat_plano("fig_ojo", "#FFFFFF", luz=.75, hondo=1.0), _mat_plano("fig_pupila", "#190709", luz=1.0), _mat_plano("fig_boca", "#7A1420", luz=.8), _mat_plano("fig_lengua", "#F0626E", luz=.7), _mat_plano("fig_diente", "#FFFDF4", luz=.75, hondo=1.0)
        roj = _mat_plano("fig_iris_rojo", "#FF2A12", luz=1.0); ama = _mat_plano("fig_iris_amarillo", "#FFC81A", luz=1.0)
        agua = _mat_plano("fig_agua", "#7CC8F5", luz=.7, brillo=1.)
        c.rejilla("boca", 7, K, bo); c.rejilla("lengua", 4, K, le); c.rejilla("dientes", 5, K, di)
        for k in range(6):
            c.rejilla(f"raya{k}", 2, 6, tin)
        c.rejilla("filo", 2, K, tin); c.rejilla("bocaT", 2, 2 * K - 1, tin)
        for s in "ID":
            c.rejilla("ojo" + s, 7, K, bl); c.rejilla("irisA" + s, 5, K, roj); c.rejilla("irisB" + s, 5, K, ama); c.rejilla("pup" + s, 5, K, ne)
            c.rejilla("luz" + s, 3, K, bl); c.rejilla("luz2" + s, 3, K, bl); c.rejilla("ojoT" + s, 2, 2 * K - 1, tin)
            c.rejilla("ceja" + s, 2, 14, color(d.get("ceja", TINTA)) if d.get("ceja") else tin)
            if d.get("pestanas"):
                for k in range(3):
                    c.rejilla(f"pest{s}{k}", 2, 5, tin)
            for sim in ("dolar", "flecha", "espiral", "arbol", "brillo"):
                c.rejilla(f"sim_{sim}{s}", 6, 9, _mat_plano("fig_sim_" + sim, textura=f"sim_{sim}.png", luz=1.0, alfa=True))
            c.anillos("gota" + s, 9, 10, agua)
        if d.get("bigote"):
            c.rejilla("bigT", 5, 2 * K - 1, tin); c.rejilla("big", 5, 2 * K - 1, color(d["bigote"]))
        c.crear(self.col, sombra=False)
        self.z, self.h, self.c = z, h, c
        self.sombrero = SOMBREROS[d["gorro"]](self) if d.get("gorro") else None
        self.lentes = _gafas(self, d["gafas"]) if d.get("gafas") else None

    # -------------------------------------------------------------- cuadro
    def raiz(self, seg):
        p = self.valor("pos", seg); g = math.radians(self.valor("giro", seg)); v = self.valor("vuelco", seg); e = self.valor("escala", seg) * self.d.get("alto", 1.0)
        for t0, t1, a, b, n, alza, br in self.caminatas:
            if t0 <= seg < t1:
                p = a + (b - a) * (seg - t0) / (t1 - t0)
        M = Matrix.Translation(Vector(p)) @ Matrix(_rz(g).tolist()).to_4x4() @ Matrix((_rx(math.radians(v[0])) @ _ry(math.radians(v[1]))).tolist()).to_4x4() @ Matrix.Scale(e, 4)
        return (self.padre(seg) @ M) if self.padre else M

    def actualizar(self, seg):
        V = {k: self.valor(k, seg) for k in self.base}
        d, tr = self.d, self.trazo
        for o in (self.z.o, self.h.o, self.c.o):
            o.hide_render = o.hide_viewport = not self.visible
        M = self.raiz(seg)
        for o in (self.z.o, self.h.o, self.c.o):
            o.matrix_world = M
        w = seg * 2 * math.pi
        resp = math.sin(w * .42 + self.fase) * .008 * self.respira
        tb = V["tiembla"] * .006
        jit = np.array((math.sin(seg * 171), math.sin(seg * 143 + 1), math.sin(seg * 127 + 2))) * tb
        andar = next((c for c in self.caminatas if c[0] <= seg < c[1]), None)
        fI, fD, mI, mD = (np.array(V[k], float) for k in ("fI", "fD", "mI", "mD"))
        cad, puntaI, puntaD, inc = V["cadera"], V["puntaI"], V["puntaD"], np.array(V["incl"], float)
        if andar:
            t0, t1, a, b, n, alza, br = andar
            f = (seg - t0) / (t1 - t0) * n
            paso = float(np.linalg.norm(b - a)) / n
            for q, s in ((fI, 0.), (fD, 1.)):
                x = (f + s) % 2
                if x < 1:
                    q[1] = -paso * .5 + paso * x; k = 0
                else:
                    y = x - 1; q[1] = paso * .5 - paso * (1 - math.cos(y * math.pi)) / 2; q[2] += alza * math.sin(y * math.pi); k = 24 * math.sin(y * 2 * math.pi)
                if s: puntaD += k
                else: puntaI += k
            cad += .028 * abs(math.sin(f * math.pi)) - .012
            inc[0] += 5; inc[1] += 3.2 * math.sin(f * math.pi)
            if br:
                s = math.sin(f * math.pi + math.pi / 2)
                mI[1] += .20 * s; mD[1] -= .20 * s; mI[2] += .05 * abs(s); mD[2] += .05 * abs(s)
        es = V["estira"] * (1 + resp)
        an = d.get("ancho", 1.0) / math.sqrt(max(es, .3))
        lean = _rz(0) @ _rx(math.radians(inc[0])) @ _ry(math.radians(inc[1]))
        H0 = np.array((0., 0., cad)) + jit * .5
        up = lean @ np.array((0., 0., 1.))
        N0 = H0 + up * .60 * es + np.array((V["curva"][1] * .01, -V["curva"][0] * .01, 0.))
        Cc = (H0 + N0) / 2 + np.array((V["curva"][1] * .006, V["curva"][0] * .006, 0.))
        # torso
        n = self.z.rango["torso"][1]
        t = (1 - np.cos(np.linspace(0, math.pi, n))) / 2
        P = ((1 - t)[:, None] ** 2) * H0 + (2 * (1 - t) * t)[:, None] * Cc + (t[:, None] ** 2) * N0
        P = P - up * .055 * (1 - t)[:, None]
        perfil = np.clip(1 - np.abs(2 * t - 1) ** 3.0, 0, 1) ** (1 / 2.6)
        ancho = (.192 * (1 - t) + .150 * t + .022 * d.get("panza", 1.) * np.exp(-((t - .32) / .22) ** 2)) * an
        rr = np.maximum(perfil * ancho, 1e-4)
        T = np.gradient(P, axis=0); T /= np.linalg.norm(T, axis=1)[:, None] + 1e-9
        tor = np.radians(V["torsion"]) * t
        lat = np.stack([np.cos(tor), np.sin(tor), 0 * tor], -1) @ np.eye(3)
        lat = lat - T * np.sum(lat * T, 1)[:, None]; lat /= np.linalg.norm(lat, axis=1)[:, None]
        fon = np.cross(T, lat)
        panza = np.where(t < .7, d.get("panza", 1.), 1.)
        def torso(m_, g):
            m_.pon_anillos("torso", P + T * (np.where(t < .5, -g, g) * (np.abs(2 * t - 1) ** 6))[:, None], fon * ((rr + g) * .90 * panza)[:, None], -lat * (rr + g)[:, None])
        torso(self.z, 0.); torso(self.h, .0125 * tr)
        rt = _rz(math.radians(V["torsion"]))
        if d.get("falda"):
            tt = np.linspace(0, 1, 9); vai = .030 * math.sin(w * .9 + self.fase) * (1 if andar else .25)
            eje = H0 + np.outer(.14 - .37 * tt, up) + np.outer(tt ** 2 * vai, (1., .4, 0))
            rf = (.190 + .085 * tt ** 1.2) * an
            for m_, g in ((self.z, 0.), (self.h, .0115 * tr)):
                m_.pon_anillos("falda", eje, np.outer((rf + g) * .92, (0, 1., 0)), np.outer(rf + g, (1., 0, 0)))      # baja: sin este signo las caras miran adentro y la tinta la tapa de negro
                e2 = eje[-1] + np.outer(np.array((.045, .040, .004, .0)) + np.array((g, 0, 0, -g)), up); r2 = np.array((rf[-1] + .001, rf[-1] + .010, rf[-1] + .012, rf[-1] * .7)) + g
                m_.pon_anillos("vuelo", e2, np.outer(r2 * .92, (0, 1., 0)), np.outer(r2, (1., 0, 0)))
        # cabeza
        cy, cp, cr = np.radians(V["cab"])
        Rc = lean @ rt @ _rz(cy) @ _rx(-cp) @ _ry(cr)
        ce = V["cabE"]
        Cz = N0 + up * R * (.80 + .06 * (ce - 1)) + np.array(V["cabO"], float) + jit + np.array((0, 0, resp * .3))
        rad = np.array((1.0 / math.sqrt(ce), .97 / math.sqrt(ce), .985 * ce)) * R
        nc = self.z.rango["cabeza"][1]
        fi = np.linspace(-math.pi / 2 + .001, math.pi / 2 - .001, nc)
        def cabeza(m_, g):
            q = rad + g
            m_.pon_anillos("cabeza", Cz + np.outer(np.sin(fi) * q[2], Rc[:, 2]), np.outer(np.cos(fi) * q[1], Rc[:, 1]), np.outer(-np.cos(fi) * q[0], Rc[:, 0]))
        cabeza(self.z, 0.); cabeza(self.h, .0165 * tr)
        self.cab_M, self.cab_C, self.cab_R = Rc, Cz, rad
        self.manos = {}
        # brazos
        for s, sg, m, polo, hd, pd, dd in (("I", 1, mI, V["cI"], V["hI"], V["pI"], V["dI"]), ("D", -1, mD, V["cD"], V["hD"], V["pD"], V["dD"])):
            hom = N0 - up * .115 * es + lean @ rt @ np.array((sg * .128 * an, .0, 0.))
            B = np.array(m, float) + jit
            f = _u(hd); p = np.asarray(pd, float); p = _u(p - f * (p @ f)); g = np.cross(p, f) if s == "I" else np.cross(f, p)
            mu = B
            Q = _goma(hom, mu, .50, polo, 14)
            self._tubo("brazo" + s, Q, np.full(14, .0335), .0095 * tr)
            k = max(3, int(round(10 * d["mangaL"])))
            corte = d["mangaL"]; ts = np.linspace(0, corte if corte < 1 else .93, 10) * 13; i = np.clip(ts.astype(int), 0, 12); fr = (ts - i)[:, None]
            Qm = Q[i] * (1 - fr) + Q[i + 1] * fr
            rm = np.linspace(.050, .046 if corte < 1 else .042, 10)
            self._tubo("manga" + s, Qm, rm, .0095 * tr)
            e = Qm[-1] - Qm[-2]; e = _u(e)
            c0 = Qm[-1] - e * .004
            self._tubo("puno" + s, np.array((c0 - e * .012, c0 - e * .0, c0 + e * .012, c0 + e * .02)), np.array((rm[-1] + .006,) * 4) * np.array((1., 1.03, 1.03, .98)), .0085 * tr, tapas=1)
            self._mano(s, mu, f, p, g, dd, tr)
        # piernas
        for s, sg, F, polo, ang, pu in (("I", 1, fI, V["rI"], V["aI"], puntaI), ("D", -1, fD, V["rD"], V["aD"], puntaD)):
            top = H0 + lean @ np.array((sg * .092 * an, .0, .0))
            Rf = _rz(math.radians(ang)) @ _rx(math.radians(pu))
            tob = F + Rf @ np.array((0., .012, .085))
            Q = _goma(top, tob, .44, polo, 12)
            bl = d["botaL"]; q0 = 11 * (1 - bl)
            ts = np.linspace(0, q0 + .4 * (11 - q0), 12); i = np.clip(ts.astype(int), 0, 10); fr = (ts - i)[:, None]
            self._tubo("pierna" + s, Q[i] * (1 - fr) + Q[i + 1] * fr, np.linspace(.060, .050, 12), .0100 * tr)     # acaba dentro de la caña: no asoma por el talón
            ts = np.linspace(q0, 11, 6); i = np.clip(ts.astype(int), 0, 10); fr = (ts - i)[:, None]
            self._tubo("cana" + s, Q[i] * (1 - fr) + Q[i + 1] * fr, np.linspace(.071, .061, 6), .0100 * tr, tapas=1)
            self._zapato(s, F, Rf, tr)
        self._cara(V, seg, tr)
        self.z.subir(); self.h.subir(); self.c.subir()
        Mw = M @ Matrix.Translation(Vector(Cz)) @ Matrix(Rc.tolist()).to_4x4()
        self.cab_mundo = Mw
        Mh = Mw @ Matrix.Diagonal((1 / math.sqrt(ce), 1 / math.sqrt(ce), ce, 1))
        for grupo, off in ((self.sombrero, V["gorro"]), (self.lentes, V["gafas"])):
            if not grupo:
                continue
            if grupo is self.lentes:
                X = Matrix(_rx(math.radians(-off[0])).tolist()).to_4x4() @ Matrix.Translation((0, -off[1], 0))
            else:
                X = Matrix.Translation((0, 0, off[0])) @ Matrix(_rx(math.radians(-off[1])).tolist()).to_4x4() @ Matrix(_ry(math.radians(off[2])).tolist()).to_4x4()
                sube, esc = SUBE.get(self.d.get("gorro"), (0., 1.))
                X = Matrix.Translation((0, .010, sube * R)) @ X @ Matrix.Scale(esc, 4)
            for o in grupo:
                o.matrix_world = Mh @ X
                o.hide_render = o.hide_viewport = not self.visible
        for o, mano, off, t0, t1 in self.agarres:
            if t0 <= seg < t1:
                o.matrix_world = self.mano_mundo(mano) @ off
        for fx in self.extras:
            fx(seg, self)

    def mano_mundo(self, s):
        C, f, p, g = self.manos[s]
        X = np.cross(f, g)
        L = Matrix(((X[0], f[0], g[0], C[0]), (X[1], f[1], g[1], C[1]), (X[2], f[2], g[2], C[2]), (0, 0, 0, 1)))
        return self.z.o.matrix_world @ L

    def _tubo(self, clave, Q, r, g, tapas=3):
        n = self.z.rango[clave][1]
        P, q = _capsula(Q, r, tapas)
        if len(P) != n:                                  # reparte a la topología pedida
            x = np.linspace(0, len(P) - 1, n); i = np.clip(x.astype(int), 0, len(P) - 2); fr = x - i
            P = P[i] * (1 - fr)[:, None] + P[i + 1] * fr[:, None]; q = q[i] * (1 - fr) + q[i + 1] * fr
        self.z.pon_anillos(clave, *_anillos_tubo(P, q)); self.z.codo(clave, P, .94)
        a, b = _u(P[0] - P[2]), _u(P[-1] - P[-3])
        P2 = P.copy(); P2[0] = P[0] + a * g; P2[-1] = P[-1] + b * g
        self.h.pon_anillos(clave, *_anillos_tubo(P2, q + g * np.where(q < 2e-4, .02, 1.))); self.h.codo(clave, P, .86)

    def _mano(self, s, W_, f, p, g, dd, tr):
        rizo, pul, ind = dd
        k = 1.18
        C = W_ + f * .040 * k
        pv = p if s == "I" else -p                         # mismo sentido de giro en las dos manos
        fi = np.linspace(-math.pi / 2 + .001, math.pi / 2 - .001, 11)
        for m_, e in ((self.z, 0.), (self.h, .0092 * tr)):
            m_.pon_anillos("palma" + s, C + np.outer(np.sin(fi) * (.056 * k + e), f), np.outer(np.cos(fi) * (.050 * k + e), g), np.outer(np.cos(fi) * (.034 * k + e), pv))
        self.manos[s] = (C + p * .026 * k + f * .012 * k, f, p, g)
        for j, (lado, L) in enumerate(((.030, .060), (.0, .067), (-.030, .057))):
            b = C + f * .036 * k + g * lado * k
            c = max(0., min(1., rizo)) * (1 - ind if j == 0 else 1)
            a, q, pts = .10 + c * .55, b, [b]
            dirv = _u(f + g * lado * 5 * (1 - c))
            for _ in range(4):
                v = dirv * math.cos(a) + p * math.sin(a); q = q + v * L * k / 4 * (1 + .1 * c); pts.append(q); a += c * .78
            self._tubo(f"dedo{s}{j}", np.array(pts), np.array((.0195, .0195, .019, .0185, .0175)) * k, .0088 * tr)
        b = C + f * .000 * k + g * .036 * k + p * .008
        v = _u(g * (1 - .55 * pul) + f * (.75 - .1 * pul) + p * (.12 + 1.0 * pul)); v2 = _u(v * (1 - .5 * pul) + f * .25 + p * .9 * pul - g * .7 * pul)
        pts = np.array((b, b + v * .018 * k, b + v * .034 * k, b + v * .034 * k + v2 * .016 * k, b + v * .034 * k + v2 * .030 * k))
        self._tubo(f"dedo{s}3", pts, np.array((.021, .021, .0205, .0195, .018)) * k, .0088 * tr)

    def _zapato(self, s, F, Rf, tr):
        fi = np.linspace(-math.pi / 2 + .001, math.pi / 2 - .001, 13)
        C = F + Rf @ np.array((0., -.040, .046))
        a = np.linspace(0, 2 * math.pi, 16, endpoint=False)
        for m_, e in ((self.z, 0.), (self.h, .0095 * tr)):
            y = np.sin(fi)[:, None] * (.118 + e); r = np.cos(fi)[:, None]
            x = r * np.cos(a) * (.066 + e); zz = r * np.sin(a) * (.056 + e)
            zz = np.maximum(zz, -.046 - e)                     # suela plana
            zz = np.where(y < -.02, zz * .88 + .0, zz)
            Q = np.stack([x, -y + 0 * a, zz], -1) @ Rf.T + C
            m_.pon("zapato" + s, Q)

    # -------------------------------------------------------------- cara
    def _dir(self, u, v):
        cv = np.cos(v)
        return np.stack([np.sin(u) * cv, -np.cos(u) * cv, np.sin(v)], -1)

    def _proy(self, u, v, capa):
        capa = capa[..., None] if isinstance(capa, np.ndarray) and capa.ndim else capa
        q = self._dir(np.asarray(u, float), np.asarray(v, float)) * (self.cab_R + capa)
        return q @ self.cab_M.T + self.cab_C

    def _banda(self, clave, x, top, bot, capa):
        n = self.c.rango[clave][1]
        k = np.linspace(0, 1, n)[:, None]
        self.c.pon(clave, self._proy(np.repeat(x[None], n, 0), bot[None] * (1 - k) + top[None] * k, capa))

    def _linea(self, clave, x, y, w, capa, cerrada=False):
        x, y = np.asarray(x, float), np.asarray(y, float)
        if cerrada:
            dx, dy = np.roll(x[:-1], -1) - np.roll(x[:-1], 1), np.roll(y[:-1], -1) - np.roll(y[:-1], 1)
            dx, dy = np.append(dx, dx[0]), np.append(dy, dy[0])
        else:
            dx, dy = np.gradient(x), np.gradient(y)
        L = np.hypot(dx, dy) + 1e-7
        nx, ny = -dy / L * w / 2, dx / L * w / 2
        self.c.pon(clave, self._proy(np.stack([x - nx, x + nx]), np.stack([y - ny, y + ny]), capa))

    def _esconde(self, *claves):
        for k in claves:
            a, n, m = self.c.rango[k]
            self.c.co[a:a + n * m] = self.cab_C

    def _cara(self, V, seg, tr):
        d = self.d
        gros = .036 * (1 + .45 * (tr - 1))
        parp = 1.0
        if self.parpadea and V["ojo"] > .5 and V["feliz"] < .5:
            for t in self.parpadeos:
                if 0 <= seg - t < .20:
                    q = (seg - t) / .20; parp = 1 - math.sin(q * math.pi) ** .7; break
        sim = next(((q, tam) for t0, t1, q, tam in self.simbolos if t0 <= seg < t1), None)
        mira = np.array(V["mira"], float)
        for s, sg in (("I", 1), ("D", -1)):
            cx, cy = sg * .315, .09
            rx, ry = .172 * d.get("ojos", 1.) * V["ojoE"], .212 * d.get("ojos", 1.) * V["ojoE"]
            x = cx + rx * _S; top, bot = cy + ry * _E, cy - ry * _E
            if V["lid"] > 0 or V["lidA"]:
                corte = cy + ry * (1 - 2 * V["lid"]) + V["lidA"] * sg * _S * ry * .9 - max(V["lidA"], 0) * ry * .25
                top = np.maximum(np.minimum(top, corte), bot)
            if V["bajo"]:
                bot = np.minimum(np.maximum(bot, cy - ry * (1 - 2 * V["bajo"]) + .03 * _E), top)
            fe = V["feliz"]
            if fe > 0:
                bot = bot + (np.maximum(top - .012, bot) - bot) * fe
            ab = max(0., min(1., V["ojo"] * parp))
            yc = cy - .30 * ry - .16 * ry * _E
            top, bot = yc + (top - yc) * ab, yc + (bot - yc) * ab
            self._banda("ojo" + s, x, top, bot, .0010)
            self._linea("ojoT" + s, np.concatenate([x, x[::-1][1:]]), np.concatenate([top, bot[::-1][1:]]), gros * (1.0 + .5 * max(fe, 1 - ab)), .0034, True)
            def disco(clave, px, py, r, capa, ry_=None):
                xs = px + r * _S; t_, b_ = py + (ry_ or r) * _E, py - (ry_ or r) * _E
                xs = np.clip(xs, x[0], x[-1])
                lt, lb = np.interp(xs, x, top), np.interp(xs, x, bot)
                t_, b_ = np.minimum(t_, lt), np.maximum(b_, lb); m = t_ < b_
                mid = np.clip(py, lb, lt); t_, b_ = np.where(m, mid, t_), np.where(m, mid, b_)
                self._banda(clave, xs, t_, b_, capa)
            rp = .082 * V["pup"] * d.get("ojos", 1.)
            px, py = cx + mira[0] * max(rx - rp * .8, 0) - sg * .012, cy + mira[1] * max(ry - rp * .8, 0)
            if sim or ab < .12 or fe > .9:
                self._esconde("irisA" + s, "irisB" + s, "pup" + s, "luz" + s, "luz2" + s)
            else:
                if V["rojo"] > .05:
                    disco("irisA" + s, px, py, rp * 1.95 * V["rojo"], .0016); disco("irisB" + s, px, py, rp * 1.35 * V["rojo"], .0021)
                else:
                    self._esconde("irisA" + s, "irisB" + s)
                disco("pup" + s, px, py, rp, .0026, rp * 1.18)
                disco("luz" + s, px - rp * .30, py + rp * .45, rp * .34, .0031); disco("luz2" + s, px + rp * .34, py - rp * .42, rp * .16, .0031)
            for q in ("dolar", "flecha", "espiral", "arbol", "brillo"):
                k = f"sim_{q}{s}"
                puestas = self.lentes and d["gafas"] is True and abs(V["gafas"][1]) < .02 and abs(V["gafas"][0]) < 6
                if sim and sim[0] == q and (ab > .3 or puestas):
                    r = min(rx, ry) * .92 * sim[1] * (1 + .05 * math.sin(seg * 14))
                    u, v = np.meshgrid(np.linspace(-1, 1, 9), np.linspace(-1, 1, 6))
                    if q == "espiral":
                        a = -seg * 7 * sg; u, v = u * math.cos(a) - v * math.sin(a), u * math.sin(a) + v * math.cos(a)
                    self.c.pon(k, self._proy(cx + u * r, cy + v * r, .050 if puestas else .0032))      # con lentes de color el símbolo va encima del cristal
                else:
                    self._esconde(k)
            # ceja
            tb = np.linspace(-1, 1, 14)
            lar = .165 * d.get("ojos", 1.)
            by = cy + ry + .105 + V["cejaH"] * .45 + V["cejaC"] * .075 * (1 - tb ** 2) + V["cejaA"] * sg * tb * lar * .95
            if self.lentes and d["gafas"] is True:
                by = by + .055
            self._linea("ceja" + s, cx + tb * lar, by, gros * (1.75 if d.get("ceja") else 1.3) * (.55 + .45 * np.sqrt(np.clip(1 - np.abs(tb) ** 3, 0, 1))), .0068)
            if d.get("pestanas"):
                for k in range(3):
                    e = (2, 5, 8)[k] * (K - 1) // 24; i = K - 1 - e if sg == 1 else e
                    if fe > .9 or ab < .12:
                        self._esconde(f"pest{s}{k}"); continue
                    a = math.atan2(top[i] - cy, x[i] - cx) if ab > .5 else (0 if sg > 0 else math.pi)
                    q = np.linspace(0, .062, 5)
                    self._linea(f"pest{s}{k}", x[i] + np.cos(a) * q, top[i] + np.sin(a) * q + q * .25, gros * np.linspace(.9, .35, 5), .0050)
            # gotas
            su, la = V["sudor"], V["lagr"]
            if la > .05 or (su > .05 and s == "D"):
                f = (seg * (1.3 if la > .05 else .45) + (.5 if s == "D" else 0)) % 1
                gu, gv = (cx + sg * .10, cy - ry - .05 - f * .55) if la > .05 else (sg * .62, .52 - f * .5)
                self._gota("gota" + s, gu, gv, .024 * (la or su) * min(1, f * 5, (1 - f) * 5 + .05))
            else:
                self._esconde("gota" + s)
        # boca
        x0, y0, w = V["bx"], -.40 + V["by"] + (-.055 if d.get("bigote") else 0), max(V["bw"], .03)
        ap, red = max(V["ba"], 0.), V["bo"]
        x = x0 + w * _S
        base = y0 + V["bc"] * (.55 * (_S ** 2) - .25) * min(1, w / .2) + V["bt"] * w * _S * 1.1
        forma = _E ** (1.0 if red > .5 else .62)
        top = base + forma * ap * (.18 + .32 * red); bot = base - forma * ap * (.62 - .12 * red)
        self._linea("bocaT", np.concatenate([x, x[::-1][1:]]), np.concatenate([top, bot[::-1][1:]]), gros * 1.12, .0046, True)
        rayas = [f"raya{k}" for k in range(6)] + ["filo"]
        if ap < .03:
            self._esconde("boca", "lengua", "dientes", *rayas)
        else:
            self._banda("boca", x, top, bot, .0012)
            if V["bd"] > .05:
                # cuanto más redonda la boca, más fina la franja: dientes altos y blancos sobre piel blanca se leen como una nariz
                alto = (top - bot) if V["bg"] > .5 else np.minimum(top - bot, (.45 - .42 * red) * ap * V["bd"] * np.sqrt(np.clip(_E, 0, 1)))
                self._banda("dientes", x, top, top - alto, .0024)
            else:
                self._esconde("dientes")
            if V["bg"] > .5:
                for k in range(6):
                    u = (k + 1) / 7 * 2 - 1
                    xs = np.full(6, x0 + w * u); a, b = np.interp(xs[0], x, bot), np.interp(xs[0], x, top)
                    self._linea(f"raya{k}", xs, np.linspace(a, b, 6), gros * .62, .0036)
                self._linea("filo", x, (top + bot) / 2, gros * .62, .0036)
            else:
                self._esconde(*rayas)
            if V["bl"] > .05 and V["bg"] < .5:
                xl = x0 + w * .62 * _S; lt = np.interp(xl, x, bot) + ap * .30 * V["bl"] * _E; lb = np.interp(xl, x, bot) + gros * .3
                self._banda("lengua", xl, np.maximum(lt, lb), lb, .0019)
            else:
                self._esconde("lengua")
        if d.get("bigote"):
            q = np.linspace(-1, 1, 2 * K - 1); aq = np.abs(q)
            mv = V["bc"] * .05 + ap * .10
            cxm = q * .345
            cen = -.225 + mv + .055 * np.exp(-(aq / .10) ** 2) * -1 - .155 * aq ** 2.2 + .035 * np.sin(aq * math.pi)
            alt = .092 * (1 - aq ** 3.2) ** .8 * (1 - .35 * np.exp(-(aq / .07) ** 2)) + .001
            on = .010 * np.sin(q * 34) * (1 - aq)
            n = 5; k = np.linspace(-1, 1, n)[:, None]
            for clave, e, capa in (("bigT", gros * .95, .0105), ("big", 0., .0125)):
                e2 = e * np.ones_like(q); xx = cxm * (1 + e / .345 * 1.0)
                self.c.pon(clave, self._proy(np.repeat(xx[None], n, 0), cen[None] + k * (alt + e2)[None] + np.where(k < 0, on[None], 0), capa * 1.0 + .010 * (1 - k ** 2)))

    def _gota(self, clave, u, v, r):
        a, n, m = self.c.rango[clave]
        C = self._proy(u, v, .008)
        fi = np.linspace(-math.pi / 2, math.pi / 2, n)
        rr = np.cos(fi) * r * np.where(fi > 0, (1 - np.sin(fi)) ** .55, 1) + 1e-5
        zz = np.where(fi > 0, np.sin(fi) * r * 1.9, np.sin(fi) * r)
        self.c.pon_anillos(clave, C + np.outer(zz, (0, 0, 1.)), np.outer(rr, (1., 0, 0)), np.outer(rr, (0, 1., 0)))


# ------------------------------------------------------------------ sombreros
def _pieza_gorro(fig, nombre, V, F, material, g=.012, uv=None, casco=True, suave=True):
    """Malla rígida en ejes de cabeza con su contorno."""
    o = bib.malla(f"{fig.nombre}_{nombre}", V, F, material, col=fig.col, suave=suave)
    if uv is not None:
        l = o.data.uv_layers.new(name="UVMap")
        for lp in o.data.loops:
            l.data[lp.index].uv = uv[lp.vertex_index]
    objs = [o]
    if casco:
        me = o.data
        n = np.empty(len(me.vertices) * 3, np.float32); me.vertices.foreach_get("normal", n); n = n.reshape(-1, 3)
        h = bib.malla(f"{fig.nombre}_{nombre}_t", np.asarray([tuple(v) for v in V]) + n * g, F, _mat_tinta(), col=fig.col, suave=True)
        h.visible_shadow = h.visible_diffuse = h.visible_glossy = False
        objs.append(h)
    return objs


def _revolucion(perfil, m=96, forma=None, tapa=True):
    """Perfil [(r, z)] girado sobre Z; `forma(a, r, z)` -> (x, y, z) deforma."""
    V, F = [], []
    for r, z in perfil:
        for j in range(m):
            a = j / m * 2 * math.pi
            V.append(forma(a, r, z) if forma else (math.sin(a) * r, -math.cos(a) * r, z))
    for i in range(len(perfil) - 1):
        for j in range(m):
            k = (j + 1) % m
            F.append((i * m + j, i * m + k, (i + 1) * m + k, (i + 1) * m + j))
    return V, F


def _tubo_estatico(P, r, m=10, cerrado=False):
    P = np.asarray(P, float)
    if cerrado:
        P = np.vstack([P, P[:1]])
    C, U, V_ = _anillos_tubo(P, np.full(len(P), r))
    if cerrado:
        U[-1], V_[-1] = U[0], V_[0]
    a = np.linspace(0, 2 * math.pi, m, endpoint=False)
    V = (C[:, None] + np.cos(a)[None, :, None] * U[:, None] + np.sin(a)[None, :, None] * V_[:, None]).reshape(-1, 3)
    F = [(i * m + j, i * m + (j + 1) % m, (i + 1) * m + (j + 1) % m, (i + 1) * m + j) for i in range(len(P) - 1) for j in range(m)]
    return V, F


def _trazos(fig, nombre, lineas, r=.0045, color=TINTA):
    V, F = [], []
    for P in lineas:
        v, f = _tubo_estatico(P, r, 6); k = len(V)
        V += [tuple(x) for x in v]; F += [tuple(i + k for i in q) for q in f]
    return _pieza_gorro(fig, nombre, V, F, _mat_plano("fig_" + color, color, luz=1.0 if color == TINTA else .62), casco=False)


def _gorra(fig):
    neg, vis = _mat_plano("fig_gorra", "#33343C", luz=.60, brillo=0.), _mat_plano("fig_visera", "#FF7A1A", luz=.62)
    def forma(a, r, z):
        x, y = math.sin(a), -math.cos(a)
        fr = max(0, -y) ** 2 * min(r, 1.)                       # se apaga hacia la coronilla: si no, el frente cerraba más alto que la nuca, en pico y con un agujero
        return (x * r * R * 1.075, y * r * R * 1.07 - .010 * fr, z * R * (1 + .10 * fr))
    perf = [(math.cos(t), .10 + math.sin(t) * 1.02) for t in np.linspace(0, math.pi / 2 - .001, 26)]
    perf = [(1.0, .02)] + perf
    V, F = _revolucion(perf, 96, forma)
    out = _pieza_gorro(fig, "gorra", V, F, neg, .014)
    # visera curva
    V, F, n, m = [], [], 9, 49
    for lado in (0, 1):
        for i in range(n):
            t = i / (n - 1)
            for j in range(m):
                a = math.radians(-66 + 132 * j / (m - 1)); q = math.cos(a / 1.22)
                rr = R * 1.075 + .150 * t * max(q, 0) ** .62
                V.append((math.sin(a) * rr * (1 - .02 * t), -math.cos(a) * R * 1.075 - .150 * t * max(q, 0) ** .62 * (.75 + .25 * math.cos(a)), .012 + .028 * math.cos(a) ** 2 - .052 * t ** 1.4 * (1 - .55 * q) - .018 * t - lado * .013))
    for lado in (0, 1):
        for i in range(n - 1):
            for j in range(m - 1):
                k = lado * n * m; q = (k + i * m + j, k + i * m + j + 1, k + (i + 1) * m + j + 1, k + (i + 1) * m + j)
                F.append(q[::-1] if lado == 0 else q)
    for j in range(m - 1):
        a, b = (n - 1) * m + j, n * m + (n - 1) * m + j
        F.append((a, a + 1, b + 1, b))
    out += _pieza_gorro(fig, "visera", V, F, vis, .013)
    # parche del billete sobre el frente
    V, F, uv, nu, nv = [], [], [], 13, 5
    for i in range(nv):
        for j in range(nu):
            u, v = j / (nu - 1), i / (nv - 1)
            a = math.radians(-33 + 66 * u); el = math.radians(22 + 30 * v)
            q = forma(a, math.cos(el - .10), .10 + math.sin(el) * .99)
            k = 1.035
            V.append((q[0] * k, q[1] * k, q[2] * 1.01)); uv.append((u, v))
    F = [(i * nu + j, i * nu + j + 1, (i + 1) * nu + j + 1, (i + 1) * nu + j) for i in range(nv - 1) for j in range(nu - 1)]
    out += _pieza_gorro(fig, "parche", V, F, _mat_plano("fig_parche", textura="parche_billete.png", luz=.66), uv=uv, casco=False)
    cost = []
    for az in (62, 118, 180, 242, 298):
        cost.append([np.array(forma(math.radians(az), math.cos(t), .10 + math.sin(t) * 1.02)) * 1.006 for t in np.linspace(.02, 1.5, 12)])
    out += _trazos(fig, "costuras", cost, .0036, "#5A5C68")
    b = [(math.sin(a) * 0, 0, 0) for a in (0,)]
    V, F = _revolucion([(math.cos(t) * .022, R * 1.135 + math.sin(t) * .016) for t in np.linspace(-.6, 1.569, 6)], 16)
    out += _pieza_gorro(fig, "boton", V, F, vis, .008)
    return out


def _sombrero_sheriff(fig):
    fie, cin = _mat_plano("fig_fieltro", "#9A6233"), _mat_plano("fig_cinta", "#3A2317")
    base = .10 * R
    def copa(a, r, z):
        x, y = math.sin(a) * r, -math.cos(a) * r
        h = max(0, (z - .30) / .70)
        pel = 1 - .34 * h ** 2 * math.exp(-(x / .30) ** 2) * max(0, -y / max(r, .01)) ** 1.0      # pellizco delantero
        hun = -.20 * h * math.exp(-(x / .26) ** 2) * (1 if r < .75 else .6)
        return (x * R * 1.03 * (1 - .10 * h), y * R * 1.06 * pel, base + (z + hun) * R * 1.02)
    perf = [(1.03, 0)] + [(1.02 - .10 * t, t * .86) for t in np.linspace(.05, .85, 9)] + [(.86, .86), (.74, .955), (.55, 1.0), (.30, 1.0), (.10, .99), (.001, .99)]
    V, F = _revolucion(perf, 112, copa)
    out = _pieza_gorro(fig, "copa", V, F, fie, .015)
    def ala(a, r, z):
        x, y = math.sin(a), -math.cos(a)
        lad = abs(x) ** 2.2
        t = (r - 1.0) / .92
        return (x * R * r * (1.02 - .05 * t * lad), y * R * r * 1.0, base + (z + t ** 1.7 * (.62 * lad - .17 * (1 - lad))) * R)
    perf = [(1.0, .03)] + [(1.0 + .92 * t, .03) for t in np.linspace(.1, 1, 9)] + [(1.93, 0.0)] + [(1.0 + .92 * t, -.035) for t in np.linspace(1, .0, 9)]
    V, F = _revolucion(perf, 128, ala)
    out += _pieza_gorro(fig, "ala", V, F, fie, .014)
    V, F = _revolucion([(1.045, .06), (1.05, .10), (1.035, .26), (1.02, .27)], 112, copa)
    out += _pieza_gorro(fig, "cinta", V, F, cin, .006)
    # estrella dorada al frente
    pts = [(math.sin(i * math.pi / 5) * (.062 if i % 2 == 0 else .028), math.cos(i * math.pi / 5) * (.062 if i % 2 == 0 else .028)) for i in range(10)]
    y = -R * 1.12
    V = [(0, y - .016, base + .175 * R + .012)] + [(p[0], y - .004 + abs(p[0]) * .35, base + .175 * R + .012 + p[1]) for p in pts] + [(p[0], y + .012 + abs(p[0]) * .35, base + .175 * R + .012 + p[1]) for p in pts]
    F = [(0, 1 + (i + 1) % 10, 1 + i) for i in range(10)] + [(1 + i, 1 + (i + 1) % 10, 11 + (i + 1) % 10, 11 + i) for i in range(10)]
    out += _pieza_gorro(fig, "estrella", V, F, _mat_plano("fig_oro", "#FFC52E", luz=.70, brillo=1.), .008, suave=False)
    return out


def _casco_obra(fig, color="#FFC21A"):
    am = _mat_plano("fig_" + color, color, luz=.62, brillo=1.)
    def forma(a, r, z): return (math.sin(a) * r * R * 1.10, -math.cos(a) * r * R * 1.14, .05 * R + z * R)
    perf = [(math.cos(t), math.sin(t) * 1.06) for t in np.linspace(0, math.pi / 2 - .001, 26)]
    V, F = _revolucion(perf, 88, forma)
    out = _pieza_gorro(fig, "casco", V, F, am, .014)
    def ala(a, r, z):
        f = max(0, math.cos(a)) ** 3
        return (math.sin(a) * r * R * 1.10, -math.cos(a) * (r + .34 * f * (r > 1.02)) * R * 1.14, .05 * R + (z - .09 * f * (r > 1.02)) * R)
    V, F = _revolucion([(.98, .05), (1.05, .05), (1.14, .02), (1.15, -.02), (1.05, -.035), (.98, -.03)], 104, ala)
    out += _pieza_gorro(fig, "borde", V, F, am, .012)
    for x in (-.30, 0, .30):
        P = [np.array(forma(0, 0, 0)) * 0 + np.array((x * R * (1 if abs(t) < 1.3 else .9), -math.sin(t) * R * 1.13 * math.sqrt(1 - (x * .9) ** 2), .05 * R + math.cos(t) * R * 1.06 * math.sqrt(1 - (x * .9) ** 2) + .004)) for t in np.linspace(-1.2, 1.2, 18)]
        v, f = _tubo_estatico(P, .016, 8)
        out += _pieza_gorro(fig, f"nervio{x}", v, f, am, .008)
    return out


def _pelo_bola(fig, nombre, color, bolas, casco=.013):
    """Peinado de elipsoides [(x, y, z, rx, ry, rz)] en radios de cabeza."""
    V, F = [], []
    for x, y, z, a, b, c in bolas:
        v, f = _revolucion([(math.cos(t), math.sin(t)) for t in np.linspace(-1.5607, 1.5607, 20)], 36)
        k = len(V)
        V += [(p[0] * a * R + x * R, p[1] * b * R + y * R, p[2] * c * R + z * R) for p in v]; F += [tuple(i + k for i in q) for q in f]
    return _pieza_gorro(fig, nombre, V, F, _mat_plano("fig_" + color, color), casco)


def _casquete(fig, nombre, color, frente=.62, atras=-.35, grosor=1.05, onda=0.0):
    """Pelo pegado al cráneo con línea de nacimiento: alta delante, baja detrás."""
    V, F, n, m = [], [], 20, 96
    for i in range(n):
        for j in range(m):
            a = j / m * 2 * math.pi; q = (1 + math.cos(a)) / 2
            lim = atras + (frente - atras) * q ** 1.6 + onda * math.sin(a * 7)
            el = math.asin(max(-.98, min(.98, lim))); t = el + (math.pi / 2 - el) * i / (n - 1)
            g = grosor if i else 1.0
            V.append((math.sin(a) * math.cos(t) * R * g, -math.cos(a) * math.cos(t) * R * g * .98, math.sin(t) * R * g))
    for i in range(n - 1):
        for j in range(m):
            k = (j + 1) % m; F.append((i * m + j, i * m + k, (i + 1) * m + k, (i + 1) * m + j))
    return _pieza_gorro(fig, nombre, V, F, _mat_plano("fig_" + color, color))


MELENA = [(26, 47), (10, 40), (-12, 31), (-34, 20), (-50, 6), (-56, -12), (-59, -34), (-67, -51), (-86, -49), (-125, -49), (-180, -50), (-235, -49), (-272, -49), (-293, -51), (-301, -36),
          (-304, -14), (-307, 8), (-315, 25), (-325, 38), (-334, 47)]      # borde del peinado: (azimut, altura) en grados, una vuelta entera desde la raya hacia el flequillo


@functools.lru_cache(maxsize=1)
def _melena_malla():
    """Una esfera que solo tiene grosor dentro del borde del peinado, y unos mechones de tinta que nacen en la raya. Devuelve [(nombre, puntos, caras, contorno)]."""
    def di(a, e): a, e = np.radians(a), np.radians(e); return np.stack([np.sin(a) * np.cos(e), -np.cos(a) * np.cos(e), np.sin(e) * np.ones_like(a)], -1)
    def uni(X): return X / np.linalg.norm(X, axis=-1, keepdims=True)
    B = np.array(MELENA, float)
    for _ in range(4): B = np.vstack([B[:1], np.stack([B[:-1] * .75 + B[1:] * .25, B[:-1] * .25 + B[1:] * .75], 1).reshape(-1, 2), B[-1:]])      # redondea las esquinas
    L = np.r_[0, np.cumsum(np.hypot(np.diff(B[:, 0]) * np.cos(np.radians(B[:-1, 1])), np.diff(B[:, 1])))]; paso = L[-1] / 700; s = np.arange(700) * paso
    BA, BE = np.interp(s, L, B[:, 0]), np.interp(s, L, B[:, 1]); H = di(BA, BE)      # el borde, en puntos a la misma distancia
    T = uni(np.roll(H, -1, 0) - np.roll(H, 1, 0)); N = np.cross(T, H)
    raya = uni(di(26., 48.) * np.linspace(1, 0, 60)[:, None] + di(172., 60.) * np.linspace(0, 1, 60)[:, None])

    def medidas(D):      # azimut; grados hasta el borde, positivo donde hay pelo; grados hasta la raya
        az, el = np.degrees(np.arctan2(D[..., 0], -D[..., 1])), np.degrees(np.arcsin(np.clip(D[..., 2], -1, 1)))
        i = (D.astype(np.float32) @ H.T.astype(np.float32)).argmax(-1); a, b = (np.degrees(np.arcsin(np.clip((D * Q[i]).sum(-1), -1, 1))) for Q in (N, T))
        d = np.minimum(np.hypot(a, np.maximum(abs(b) - paso / 2, 0)), 25)
        d *= np.where(d < 2, np.sign(a), np.where(el > np.interp(np.where(az > 26, az - 360, az), BA[::-1], BE[::-1]), 1, -1))
        return az, d, np.degrees(np.arccos(np.clip((D @ raya.T).max(-1), -1, 1)))

    def grosor(az, borde, surco):      # abombado entre la raya y el borde; el borde se mete en la cabeza
        g = np.clip(np.minimum(borde, surco) / 20, 0, 1); c = np.clip(1 - borde / 5, 0, 1)
        return (.030 + .055 * np.exp(-((az + 14) / 36) ** 2)) * g * g * (3 - 2 * g) - .030 * np.exp(-(surco / 3.6) ** 2) - .055 * (1 - np.sqrt(1 - c ** 2)) - .090 * np.clip(-borde, 0, 8)

    def piel(D, k):      # del ecuador para arriba sigue la cabeza; para abajo cuelga
        e = np.arcsin(np.clip(D[..., 2], -1, 1)); f = np.maximum(-e / math.radians(50), 0); h = np.hypot(D[..., 0], D[..., 1]) + 1e-9
        r = np.where(e >= 0, np.cos(e), 1 - .07 * f ** 2) * (1.085 + k); z = np.where(e >= 0, np.sin(e) * (1.10 + k), -.84 * f)
        return np.stack([D[..., 0] / h * r, D[..., 1] / h * r * .99, z], -1) * R

    m, n = 264, 118; D = di(np.tile(np.arange(m) / m * 360 - 180, (n, 1)), np.tile(np.linspace(90, -60, n)[:, None], (1, m)))
    az, borde, surco = medidas(D); P = piel(D, grosor(az, borde, surco)).reshape(-1, 3); borde = borde.ravel()
    F = np.array([(i * m + j, (i + 1) * m + j, (i + 1) * m + (j + 1) % m, i * m + (j + 1) % m) for i in range(n - 1) for j in range(m)]); F = F[borde[F].max(1) > -8]
    usa, F = np.unique(np.where(F < m, 0, F), return_inverse=True); F = F.reshape(-1, 4)      # la coronilla es un solo punto: con la fila entera, el contorno dejaba un claro
    out = [("melena", P[usa], [tuple(dict.fromkeys(q)) for q in F.tolist()], .013 * np.clip((borde[usa, None] + 1) / 3, .2, 1))]      # el contorno se afina en el borde, donde la línea la pone «borde»; a cero, las dos mallas coincidían y salían dientes
    out.append(("borde", *_tubo_estatico(piel(H[::2], np.full(350, -.048)), .0052, 8, True), None))
    V, F, u, g = [], [], np.linspace(0, 1, 18)[:, None], np.linspace(0, 2 * math.pi, 6, endpoint=False)[None, :, None]
    for a, q, u0, u1, r in ((6, .02, .10, .86, .0046), (-24, .06, .10, .88, .0052), (-52, .18, .22, .84, .0044), (-84, .40, .34, .88, .0046), (-292, .34, .28, .86, .0046), (-314, .08, .16, .80, .0040),
                            (-150, .9, .40, .88, .0044), (-214, .9, .40, .88, .0044)):      # cada mechón va primero hacia su lado y luego cae: (azimut, sitio en la raya, desde, hasta, grueso)
        e = np.interp(a, BA[::-1], BE[::-1]); w = u0 + (u1 - u0) * u
        X = uni((1 - w) ** 2 * raya[int(q * 59)] + 2 * w * (1 - w) * di(float(a), max(e + 6, 46.)) + w ** 2 * di(float(a), e))
        C, U, W = _anillos_tubo(piel(X, grosor(*medidas(X)) + .010), r * np.sin(np.linspace(.05, .97, 18) * math.pi) ** .6)
        F += [(len(V) * 108 + x * 6 + y, len(V) * 108 + x * 6 + (y + 1) % 6, len(V) * 108 + (x + 1) * 6 + (y + 1) % 6, len(V) * 108 + (x + 1) * 6 + y) for x in range(17) for y in range(6)]
        V.append((C[:, None] + np.cos(g) * U[:, None] + np.sin(g) * W[:, None]).reshape(-1, 3))
    return out + [("mechones", np.concatenate(V), F, None)]


def _melena(fig, color="#C4622D"):
    """Melena corta con raya al lado."""
    tinta, out = _mat_plano("fig_" + TINTA, TINTA, luz=1.0), []
    for nombre, V, F, contorno in _melena_malla():
        out += _pieza_gorro(fig, nombre, [tuple(v) for v in V], F, tinta if contorno is None else _mat_plano("fig_" + color, color), contorno, casco=contorno is not None)
    return out


SOMBREROS = {
    "gorra": _gorra, "sheriff": _sombrero_sheriff, "casco": _casco_obra, "casco_blanco": lambda f: _casco_obra(f, "#F6F3EA"),
    "mono": lambda f: _casquete(f, "pelo", "#C9C6D4", .60, -.25, 1.06) + _pelo_bola(f, "mono", "#D8D5E2", [(0, .28, 1.12, .46, .46, .40)]),
    "tupe": lambda f: _casquete(f, "pelo", "#6B3A1E", .58, -.30, 1.05) + _pelo_bola(f, "tupe", "#6B3A1E", [(-.22, -.66, .80, .34, .32, .24), (.12, -.72, .86, .38, .34, .27), (.42, -.58, .82, .28, .28, .22)]),
    "melena": _melena,
    "calvo": lambda f: _pelo_bola(f, "sienes", "#5B5F6B", [(-.94, .10, .10, .16, .42, .30), (.94, .10, .10, .16, .42, .30), (0, .90, .05, .60, .16, .28)]),
    "rizos": lambda f: _pelo_bola(f, "rizos", "#6B3E2A", [(math.sin(a) * r, -math.cos(a) * r, z, .30, .30, .28) for z, r, n in ((.52, .88, 9), (.86, .58, 7), (1.06, .20, 3)) for a in [k / n * 2 * math.pi for k in range(n)] if not (z < .6 and math.cos(a) > .55)]),
    "gorro_lana": lambda f: _casquete(f, "lana", "#C9423A", .42, .10, 1.10) + _pieza_gorro(f, "vuelta", *_revolucion([(1.0, .28), (1.13, .30), (1.15, .42), (1.12, .54), (1.0, .55)], 44, lambda a, r, z: (math.sin(a) * r * R * .98, -math.cos(a) * r * R * .96, z * R + .04 * R * -math.cos(a) * -1)), _mat_plano("fig_#E2574C", "#E2574C")) + _pelo_bola(f, "pompon", "#FFF4E2", [(0, 0, 1.20, .20, .20, .20)]),
}


SUBE = {"gorra": (.36, .95), "sheriff": (.42, .93), "casco": (.40, .93), "casco_blanco": (.40, .93), "gorro_lana": (.06, 1.0)}   # altura (en R) y escala


def _gafas(fig, tipo=True):
    fina = tipo == "finas"
    r, rt, col = (.052, .0048, "#5C3C86") if fina else (.071, .0085, "#1E1A1C")
    armz = _mat_plano("fig_montura" + col, col, luz=.9)
    out, V, F = [], [], []
    def suma(v, f):
        k = len(V); V.extend([tuple(x) for x in v]); F.extend([tuple(i + k for i in q) for q in f])
    sep = 1.10
    centros = []
    for sg in (-1, 1):
        u, v = sg * .335, .085
        n = np.array((math.sin(u) * math.cos(v), -math.cos(u) * math.cos(v), math.sin(v)))
        n2 = _u(n * np.array((.45, 1, .5))); ax = _u(np.cross((0, 0, 1.), n2)); ay = np.cross(n2, ax)
        C = n * R * sep + np.array((0, -.004, 0)); centros.append((C, ax, ay, n2))
        suma(*_tubo_estatico([C + ax * r * math.cos(a) + ay * r * math.sin(a) for a in np.linspace(0, 2 * math.pi, 72, endpoint=False)], rt, 12, True))
        suma(*_tubo_estatico([C - ax * sg * -r if False else C + ax * r * (1 if (ax[0] * sg) > 0 else -1), np.array((sg * R * 1.05, -R * .30, .05)), np.array((sg * R * 1.045, R * .10, .045))], rt * .9, 8))
        lv, lf, k = [tuple(C + n2 * .010)], [], 72
        for i, q in enumerate((.5, .85, 1.0)):
            for j in range(k):
                a = j / k * 2 * math.pi; lv.append(tuple(C + (ax * math.cos(a) + ay * math.sin(a)) * r * q + n2 * .010 * (1 - q * q)))
        lf = [(0, 1 + j, 1 + (j + 1) % k) for j in range(k)] + [(1 + i * k + j, 1 + (i + 1) * k + j, 1 + (i + 1) * k + (j + 1) % k, 1 + i * k + (j + 1) % k) for i in range(2) for j in range(k)]
        o = _pieza_gorro(fig, f"lente{sg}", lv, lf, _mat_cristal("lente_fina" if fina else "lente_naranja", "#DCEBFF" if fina else "#FF8A1C", .82 if fina else .52), casco=False)
        o[0].visible_shadow = False; out += o
        # brillo diagonal de dibujo
        b = [C + n2 * .0125 + ax * r * (x) + ay * r * (y) for x, y in ((-.55, .30), (-.20, .62))]
        w = _u(ax * .7 - ay * .7) * r * .13
        out += _pieza_gorro(fig, f"brillo{sg}", [tuple(b[0] - w), tuple(b[0] + w), tuple(b[1] + w), tuple(b[1] - w)], [(0, 1, 2, 3)], _mat_plano("fig_brillo", "#FFF3DC", luz=.9), casco=False)
    (a, ax, ay, _), (b, *_r) = centros[0], centros[1]
    d = _u(b - a)
    suma(*_tubo_estatico([a + d * r, (a + b) / 2 + np.array((0, -.010, .012)), b - d * r], rt, 8))
    out += _pieza_gorro(fig, "montura", V, F, armz, casco=False)
    for o in out:                                            # sin sombra: en la cara parecería un segundo par de ojos
        o.visible_shadow = False
    return out


# ------------------------------------------------------------------ por cuadro
def limpiar():
    FIGURAS.clear()


def actualizar_todas(seg):
    for f in FIGURAS:
        f.actualizar(seg)


def tinta_por_camara(cam, seg, minimo=2.4):
    """Engorda la tinta de quien queda lejos: el contorno nunca baja de `minimo` px a 1920 de alto."""
    c = cam.matrix_world.translation
    k = cam.data.lens / cam.data.sensor_height * 1920
    for f in FIGURAS:
        p = f.raiz(seg).translation + Vector((0, 0, 1))
        px = .0165 * k / max((p - c).length, .1)
        f.trazo = max(1.0, min(minimo / px, 3.2))
