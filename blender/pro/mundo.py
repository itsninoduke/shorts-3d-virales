"""Mundo exterior: carretera, arcenes, hierba y trigo instanciados, valla y horizonte pintado.

Todo se genera con numpy y se instancia con nodos de geometría: decenas de miles de matas pesan lo mismo que seis.
La hierba se reparte según lo que ve la cámara (`vistas`), densa cerca y rala lejos.
"""
import math
import bpy
import numpy as np
from mathutils import Matrix, Vector
import biblioteca as bib
import materiales as mat
import rutas

TEX = rutas.CC0 / "texturas"
BORDE, ARCEN, VALLA = 3.6, 5.5, 13.5       # |x| donde acaban calzada, arcén y verde


# ------------------------------------------------------------------ nodos de ayuda
def _mapa(n, l, vec, escala):
    m = n.new("ShaderNodeMapping")
    m.inputs["Scale"].default_value = escala if isinstance(escala, tuple) else (escala,) * 3
    l.new(vec, m.inputs["Vector"])
    return m.outputs[0]


def _tex(n, l, vec, ruta, datos=False):
    t = n.new("ShaderNodeTexImage")
    t.image = mat.imagen(str(ruta), datos)
    l.new(vec, t.inputs[0])
    return t.outputs[0]


def _ruido(n, l, vec, escala, detalle=4.0, rug=.55):
    t = n.new("ShaderNodeTexNoise")
    for clave, valor in (("Vector", vec), ("Scale", escala), ("Detail", detalle), ("Roughness", rug)):
        mat.enchufa(l, t.inputs[clave], valor)
    return t.outputs["Fac"]


_m = mat.opera


def _mezcla(n, l, fac, a, b, modo="MIX"):
    m = n.new("ShaderNodeMix")
    m.data_type, m.blend_type = "RGBA", modo
    for i, valor in zip((0, 6, 7), (fac, a, b)):         # factor, color A y color B
        mat.enchufa(l, m.inputs[i], valor)
    return m.outputs[2]


def _rampa(n, l, fac, a, b):
    """Interpolación suave de 0 a 1 entre a y b."""
    return mat.nodo(n, l, "MapRange", fac, a, b, interpolation_type="SMOOTHSTEP")


# ------------------------------------------------------------------ calzada
def material_asfalto(mojado=0.0, desde=-1e4, hasta=1e4, ancho=BORDE, bordes=True):
    m, n, l = mat.nuevo(f"asfalto_{mojado:.2f}_{ancho:.1f}")
    if n is None:
        return m
    b = n["Principled BSDF"]
    g = n.new("ShaderNodeNewGeometry").outputs["Position"]
    s = n.new("ShaderNodeSeparateXYZ"); l.new(g, s.inputs[0])
    x, y = s.outputs[0], s.outputs[1]
    ax = _m(n, l, "ABSOLUTE", x)
    v1, v2 = _mapa(n, l, g, .42), _mapa(n, l, g, .131)
    a1, a2 = _tex(n, l, v1, TEX / "asphalt_02/asphalt_02_diff.jpg"), _tex(n, l, v2, TEX / "asphalt_02/asphalt_02_diff.jpg")
    grande = _ruido(n, l, g, .35, 5)
    base = _mezcla(n, l, .5, a1, a2)
    hs = n.new("ShaderNodeHueSaturation"); hs.inputs["Saturation"].default_value = .35; hs.inputs["Value"].default_value = .62
    l.new(base, hs.inputs["Color"])
    base = _mezcla(n, l, 1.0, hs.outputs[0], (.86, .90, 1.0, 1), "MULTIPLY")
    # rodadas más oscuras y pulidas por donde pasan las ruedas
    rod = _m(n, l, "SUBTRACT", _m(n, l, "ABSOLUTE", _m(n, l, "SUBTRACT", ax, ancho * .5)), .78)
    rod = _m(n, l, "ABSOLUTE", rod)
    rod = _m(n, l, "SUBTRACT", 1.0, _rampa(n, l, rod, .05, .42))
    base = _mezcla(n, l, _m(n, l, "MULTIPLY", rod, .30), base, (.018, .019, .022, 1))
    base = _mezcla(n, l, _rampa(n, l, grande, .42, .72), base, _mezcla(n, l, .22, base, (.30, .28, .26, 1)))
    # grietas selladas con brea
    vo = n.new("ShaderNodeTexVoronoi"); vo.feature = "DISTANCE_TO_EDGE"
    nv = n.new("ShaderNodeTexNoise"); nv.inputs["Scale"].default_value = 1.1; nv.inputs["Detail"].default_value = 5; l.new(g, nv.inputs["Vector"])
    ad = n.new("ShaderNodeVectorMath"); ad.operation = "MULTIPLY_ADD"; l.new(nv.outputs["Color"], ad.inputs[0]); ad.inputs[1].default_value = (.7, .7, 0); l.new(g, ad.inputs[2])
    vo.inputs["Scale"].default_value = .16; l.new(ad.outputs[0], vo.inputs["Vector"])
    brea = _m(n, l, "SUBTRACT", 1.0, _rampa(n, l, vo.outputs[0], .002, .0085))
    base = _mezcla(n, l, _m(n, l, "MULTIPLY", brea, .85), base, (.012, .012, .014, 1))
    # pintura
    gasto = _m(n, l, "MULTIPLY", _rampa(n, l, _ruido(n, l, g, 7.0, 8, .7), .30, .44), _rampa(n, l, _ruido(n, l, g, 42.0, 4, .7), .25, .42))
    def banda(c, w):
        d = _m(n, l, "ABSOLUTE", _m(n, l, "SUBTRACT", ax, c))
        return _m(n, l, "SUBTRACT", 1.0, _rampa(n, l, d, w / 2 - .006, w / 2 + .006))
    am = _m(n, l, "MULTIPLY", banda(.115, .10), gasto)
    base = _mezcla(n, l, am, base, (.62, .27, .0, 1))      # hondo: el sol lo lava a beige si se pinta claro
    pint = am
    if bordes:
        bl = _m(n, l, "MULTIPLY", banda(ancho - .19, .12), gasto)
        base = _mezcla(n, l, bl, base, (.80, .80, .77, 1))
        pint = _m(n, l, "MAXIMUM", am, bl)
    r1 = _tex(n, l, v1, TEX / "asphalt_02/asphalt_02_rough.jpg", True)
    rr = n.new("ShaderNodeSeparateColor"); l.new(r1, rr.inputs[0])
    rug = _m(n, l, "MULTIPLY_ADD", rr.outputs[0], .35, .52)
    rug = _m(n, l, "SUBTRACT", rug, _m(n, l, "MULTIPLY", brea, .35))
    if mojado:
        charco = _rampa(n, l, _ruido(n, l, _mapa(n, l, g, (1, .35, 1)), .55, 4), .36, .56)
        rug = _m(n, l, "MULTIPLY", rug, _m(n, l, "SUBTRACT", 1.0, _m(n, l, "MULTIPLY_ADD", charco, .42 * mojado, .52 * mojado)))
        base = _mezcla(n, l, .45 * mojado, base, (.006, .008, .012, 1))
    l.new(rug, b.inputs["Roughness"])
    l.new(base, b.inputs["Base Color"])
    nm = n.new("ShaderNodeNormalMap"); nm.inputs["Strength"].default_value = .55 * (1 - .75 * mojado)
    l.new(_tex(n, l, v1, TEX / "asphalt_02/asphalt_02_nor.jpg", True), nm.inputs["Color"])
    bu = n.new("ShaderNodeBump"); bu.inputs["Strength"].default_value = .35; bu.inputs["Distance"].default_value = .004
    l.new(_m(n, l, "SUBTRACT", pint, brea), bu.inputs["Height"]); l.new(nm.outputs[0], bu.inputs["Normal"])
    l.new(bu.outputs[0], b.inputs["Normal"])
    b.inputs["Specular IOR Level"].default_value = .5 + .3 * mojado
    return m


def carretera(y0=-900.0, y1=900.0, mojado=0.0, ancho=BORDE, bordes=True):
    """Banda de asfalto con UV por posición. Se subdivide cerca de y = 0 para que el sombreado no se estire."""
    ys = np.concatenate([np.linspace(y0, -40, 30)[:-1], np.linspace(-40, 80, 61)[:-1], np.linspace(80, y1, 20)])
    xs = np.array([-ancho, -ancho / 2, 0, ancho / 2, ancho])
    v = [(x, y, .035 * (1 - (x / ancho) ** 2)) for y in ys for x in xs]
    k = len(xs)
    c = [(j * k + i, j * k + i + 1, (j + 1) * k + i + 1, (j + 1) * k + i) for j in range(len(ys) - 1) for i in range(k - 1)]
    return bib.malla("calzada", v, c, material_asfalto(mojado, ancho=ancho, bordes=bordes), suave=True)


# ------------------------------------------------------------------ terreno
def _alto(x, y, rng_fase=0.0):
    """Relieve suave del campo; cero junto a la calzada."""
    ax = np.abs(x)
    t = np.clip((ax - BORDE) / 3.0, 0, 1)
    onda = .10 * np.sin(x * .55 + 1.3 + rng_fase) * np.sin(y * .23 + .7) + .06 * np.sin(x * 1.1 + y * .51)
    cuneta = -.16 * np.exp(-((ax - 6.6) / 1.1) ** 2)
    return -.012 + t * (onda + .05) + cuneta


def alto_suelo(x, y):
    return float(_alto(np.asarray(float(x)), np.asarray(float(y))))


def material_suelo():
    m, n, l = mat.nuevo("suelo")
    if n is None:
        return m
    b = n["Principled BSDF"]
    g = n.new("ShaderNodeNewGeometry").outputs["Position"]
    s = n.new("ShaderNodeSeparateXYZ"); l.new(g, s.inputs[0])
    ax = _m(n, l, "ABSOLUTE", s.outputs[0])
    borde = _m(n, l, "ADD", ax, _m(n, l, "MULTIPLY_ADD", _ruido(n, l, g, 1.3, 6, .65), 1.5, -.75))
    vg = _mapa(n, l, g, .38)
    grava = _tex(n, l, vg, TEX / "gravel_road/gravel_road_diff.jpg")
    hs = n.new("ShaderNodeHueSaturation"); hs.inputs["Saturation"].default_value = .42; hs.inputs["Value"].default_value = 1.75; l.new(grava, hs.inputs["Color"])
    verde = _tex(n, l, _mapa(n, l, g, .5), TEX / "leafy_grass/leafy_grass_diff.jpg")
    verde = _mezcla(n, l, .55, verde, (.050, .105, .018, 1))
    trigo = _mezcla(n, l, _ruido(n, l, _mapa(n, l, g, (3.2, .5, 1)), 1.0, 5), (.42, .25, .070, 1), (.68, .45, .15, 1))
    grv = _mezcla(n, l, 1.0, hs.outputs[0], (1.0, .93, .82, 1), "MULTIPLY")
    c = _mezcla(n, l, _rampa(n, l, borde, ARCEN - .55, ARCEN + .15), grv, verde)
    c = _mezcla(n, l, _rampa(n, l, borde, VALLA + .2, VALLA + 1.6), c, trigo)
    l.new(c, b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = .92
    b.inputs["Specular IOR Level"].default_value = .2
    nm = n.new("ShaderNodeNormalMap"); nm.inputs["Strength"].default_value = .9
    l.new(_tex(n, l, vg, TEX / "gravel_road/gravel_road_nor.jpg", True), nm.inputs["Color"])
    l.new(nm.outputs[0], b.inputs["Normal"])
    return m


def terreno(y0=-900.0, y1=900.0, lejos=900.0, trigo=True):
    objs = []
    ys = np.concatenate([np.linspace(y0, -40, 60)[:-1], np.linspace(-40, 80, 200)[:-1], np.linspace(80, y1, 60)])
    xs = np.concatenate([np.linspace(BORDE - .02, 16, 64)[:-1], np.geomspace(16, lejos, 26)])
    for lado in (-1, 1):
        X, Y = np.meshgrid(xs * lado, ys)
        Z = _alto(X, Y)
        v = np.stack([X, Y, Z], -1).reshape(-1, 3)
        k = len(xs)
        J, I = np.meshgrid(np.arange(len(ys) - 1), np.arange(k - 1), indexing="ij")
        a = (J * k + I).ravel()
        q = np.stack([a, a + 1, a + k + 1, a + k], -1)
        if lado < 0:
            q = q[:, ::-1]
        objs.append(bib.malla(f"terreno_{'I' if lado < 0 else 'D'}", v, q, material_suelo(), suave=True))
        if trigo:
            objs.append(_manto_trigo(lado, y0, y1, lejos))
    return objs


def material_manto():
    m, n, l = mat.nuevo("manto_trigo")
    if n is None:
        return m
    b = n["Principled BSDF"]
    g = n.new("ShaderNodeNewGeometry").outputs["Position"]
    fino = _ruido(n, l, _mapa(n, l, g, (9, 2.2, 9)), 1.0, 7, .75)
    surco = _ruido(n, l, _mapa(n, l, g, (1.15, .02, 1)), 1.0, 2)
    largo = _ruido(n, l, _mapa(n, l, g, (.03, .012, 1)), 1.0, 3)
    c = _mezcla(n, l, _rampa(n, l, fino, .30, .72), (.34, .185, .045, 1), (.86, .60, .23, 1))
    c = _mezcla(n, l, _m(n, l, "MULTIPLY", _rampa(n, l, surco, .56, .40), .42), c, (.27, .145, .038, 1))
    c = _mezcla(n, l, _m(n, l, "MULTIPLY", _rampa(n, l, largo, .4, .7), .35), c, (.92, .70, .34, 1))
    l.new(c, b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = .85
    b.inputs["Specular IOR Level"].default_value = .15
    bu = n.new("ShaderNodeBump"); bu.inputs["Strength"].default_value = 1.0; bu.inputs["Distance"].default_value = .12
    l.new(fino, bu.inputs["Height"]); l.new(bu.outputs[0], b.inputs["Normal"])
    return m


def _manto_trigo(lado, y0, y1, lejos):
    """Superficie alta del cultivo: da la masa del trigo lejos; el borde cercano lo tapan las matas."""
    ys = np.concatenate([np.linspace(y0, -40, 60)[:-1], np.linspace(-40, 80, 160)[:-1], np.linspace(80, y1, 60)])
    xs = np.concatenate([[VALLA + 1.9], np.linspace(VALLA + 2.5, 30, 40)[:-1], np.geomspace(30, lejos, 22)])
    X, Y = np.meshgrid(xs * lado, ys)
    r = np.random.default_rng(5 if lado > 0 else 6)
    Z = _alto(X, Y) + .60 + r.normal(0, .035, X.shape) + .05 * np.sin(np.abs(X) * 3.1)
    Z[:, 0] = _alto(X[:, 0], Y[:, 0]) - .05                # faldón: el borde baja al suelo
    v = np.stack([X, Y, Z], -1).reshape(-1, 3)
    k = len(xs)
    J, I = np.meshgrid(np.arange(len(ys) - 1), np.arange(k - 1), indexing="ij")
    a = (J * k + I).ravel()
    q = np.stack([a, a + 1, a + k + 1, a + k], -1)
    if lado < 0:
        q = q[:, ::-1]
    return bib.malla(f"manto_{'I' if lado < 0 else 'D'}", v, q, material_manto(), suave=True)


# ------------------------------------------------------------------ matas
def material_brizna(nombre, abajo, medio, punta, trans=.45, brillo=.35):
    """Color por altura de brizna (UV.y) con variación por mata; translúcida para que el sol la encienda."""
    m, n, l = mat.nuevo(nombre)
    if n is None:
        return m
    b = n["Principled BSDF"]
    uv = n.new("ShaderNodeUVMap")
    s = n.new("ShaderNodeSeparateXYZ"); l.new(uv.outputs[0], s.inputs[0])
    cr = n.new("ShaderNodeValToRGB")
    e = cr.color_ramp.elements
    e[0].position, e[0].color = 0.0, mat._color(abajo)
    e[1].position, e[1].color = 1.0, mat._color(punta)
    c = e.new(.45); c.color = mat._color(medio)
    l.new(s.outputs[1], cr.inputs[0])
    oi = n.new("ShaderNodeObjectInfo")
    g = n.new("ShaderNodeNewGeometry").outputs["Position"]
    zona = _ruido(n, l, _mapa(n, l, g, .35), 1.0, 3)
    hs = n.new("ShaderNodeHueSaturation")
    l.new(_m(n, l, "MULTIPLY_ADD", oi.outputs["Random"], .055, .475), hs.inputs["Hue"])
    l.new(_m(n, l, "MULTIPLY_ADD", oi.outputs["Random"], .25, .92), hs.inputs["Saturation"])
    l.new(_m(n, l, "ADD", _m(n, l, "MULTIPLY_ADD", oi.outputs["Random"], .45, .55), _m(n, l, "MULTIPLY", zona, .45)), hs.inputs["Value"])
    l.new(cr.outputs[0], hs.inputs["Color"])
    l.new(hs.outputs[0], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = brillo + .12
    b.inputs["Specular IOR Level"].default_value = .35
    t = n.new("ShaderNodeBsdfTranslucent")
    h2 = n.new("ShaderNodeHueSaturation"); h2.inputs["Saturation"].default_value = 1.1; h2.inputs["Value"].default_value = 1.5
    l.new(hs.outputs[0], h2.inputs["Color"]); l.new(h2.outputs[0], t.inputs[0])
    mx = n.new("ShaderNodeMixShader"); mx.inputs[0].default_value = trans
    l.new(b.outputs[0], mx.inputs[1]); l.new(t.outputs[0], mx.inputs[2])
    l.new(mx.outputs[0], n["Material Output"].inputs["Surface"])
    return m


def _mata(nombre, semilla, material, col, briznas=22, radio=.12, alto=(.20, .46), ancho=(.008, .015), curva=.55, tramos=4, espiga=0.0):
    """Mata de briznas: tiras curvas que se afinan. Con `espiga` (m) llevan cabeza de trigo."""
    r = np.random.default_rng(semilla)
    V, F, U = [], [], []
    for _ in range(briznas):
        a, d = r.uniform(0, 2 * math.pi), radio * math.sqrt(r.uniform())
        base = np.array([math.cos(a) * d, math.sin(a) * d, -.03])
        h, w = r.uniform(*alto), r.uniform(*ancho)
        cae = (a + r.normal(0, .8))
        dirv = np.array([math.cos(cae), math.sin(cae), 0])
        lat = np.array([-dirv[1], dirv[0], 0])
        giro = r.uniform(-.7, .7)
        lat = lat * math.cos(giro) + dirv * math.sin(giro)
        k = r.uniform(.25, 1.0) * curva
        i0 = len(V)
        for j in range(tramos + 1):
            t = j / tramos
            p = base + dirv * (k * h * t ** 2.1) + np.array([0, 0, h * (t - .22 * k * t ** 3)])
            ww = w * (1 - t) ** .75 if not espiga else w * .45
            if j == tramos and not espiga:
                V.append(p); U.append((.5, 1.0))
            else:
                V += [p - lat * ww, p + lat * ww]; U += [(0, t), (1, t)]
        for j in range(tramos):
            q = i0 + 2 * j
            if j == tramos - 1 and not espiga:
                F.append((q, q + 1, q + 2))
            else:
                F.append((q, q + 1, q + 3, q + 2))
        if espiga:
            top = np.array(V[-1]) * .5 + np.array(V[-2]) * .5
            eje = (np.array(V[-1]) + np.array(V[-2]) - np.array(V[-3]) - np.array(V[-4])); eje /= np.linalg.norm(eje)
            eje = eje + dirv * .35; eje /= np.linalg.norm(eje)
            lados = [np.cross(eje, [0, 0, 1.0]) + 1e-6]
            lados[0] = lados[0] / np.linalg.norm(lados[0]); lados.append(np.cross(eje, lados[0]))
            for lz in lados:
                i1 = len(V)
                perf = [(0, .15), (.18, .9), (.5, 1.0), (.82, .7), (1.0, .05)]
                for t, q in perf:
                    p = top + eje * espiga * t
                    V += [p - lz * .014 * q, p + lz * .014 * q]; U += [(0, .75 + .25 * t), (1, .75 + .25 * t)]
                for j in range(len(perf) - 1):
                    F.append((i1 + 2 * j, i1 + 2 * j + 1, i1 + 2 * j + 3, i1 + 2 * j + 2))
    o = bib.malla(nombre, V, F, material, col=col, suave=True)
    uvl = o.data.uv_layers.new(name="UVMap")
    U = np.array(U)
    idx = np.empty(len(o.data.loops), dtype=np.int32); o.data.loops.foreach_get("vertex_index", idx)
    uvl.data.foreach_set("uv", U[idx].astype(np.float32).ravel())
    return o


def familia_hierba():
    """Colección (fuera de escena) con 7 matas verdes: 5 comunes, una alta con espigas y una de flores."""
    nombre = "fam_hierba"
    if nombre in bpy.data.collections:
        return bpy.data.collections[nombre]
    c = bpy.data.collections.new(nombre)
    v = material_brizna("brizna_verde", "#1C3A0E", "#4F8420", "#A9CE48")
    v2 = material_brizna("brizna_lima", "#24440F", "#699A2A", "#CBE06A")
    for i in range(5):
        _mata(f"mata_{i}", 11 + i, v if i % 2 else v2, c, briznas=24 + 3 * i, radio=.13 + .01 * i, alto=(.16, .34 + .05 * i))
    _mata("mata_5", 31, v2, c, briznas=16, radio=.10, alto=(.34, .62), ancho=(.006, .010), curva=.75)
    _mata("mata_6", 41, v, c, briznas=30, radio=.17, alto=(.08, .20), ancho=(.010, .017), curva=.9)
    return c


def familia_trigo():
    nombre = "fam_trigo"
    if nombre in bpy.data.collections:
        return bpy.data.collections[nombre]
    c = bpy.data.collections.new(nombre)
    m = material_brizna("brizna_trigo", "#5E3A10", "#B98330", "#F6D27C", trans=.35)
    for i in range(4):
        _mata(f"trigo_{i}", 61 + i, m, c, briznas=15, radio=.16, alto=(.52, .78), ancho=(.006, .009), curva=.35, tramos=4, espiga=.13)
    return c


def grupo_instancias(col, viento=.14, velocidad=1.0):
    """Nodos que reparten la colección sobre los puntos y la mecen con un viento que recorre el campo."""
    nombre = f"instancias_{col.name}_{viento:.2f}"
    if nombre in bpy.data.node_groups:
        return bpy.data.node_groups[nombre]
    g = bpy.data.node_groups.new(nombre, "GeometryNodeTree")
    g.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    g.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    n, l = g.nodes, g.links
    ent, sal = n.new("NodeGroupInput"), n.new("NodeGroupOutput")
    def attr(nom, tipo):
        a = n.new("GeometryNodeInputNamedAttribute"); a.data_type = tipo; a.inputs["Name"].default_value = nom
        return next(s for s in a.outputs if s.enabled and s.name == "Attribute")
    ci = n.new("GeometryNodeCollectionInfo")
    ci.inputs["Collection"].default_value = col
    ci.inputs["Separate Children"].default_value = True
    ci.inputs["Reset Children"].default_value = True
    ip = n.new("GeometryNodeInstanceOnPoints")
    l.new(ent.outputs[0], ip.inputs["Points"])
    l.new(ci.outputs[0], ip.inputs["Instance"])
    ip.inputs["Pick Instance"].default_value = True
    l.new(attr("idx", "INT"), ip.inputs["Instance Index"])
    l.new(attr("esc", "FLOAT_VECTOR"), ip.inputs["Scale"])
    er = n.new("FunctionNodeEulerToRotation"); l.new(attr("rot", "FLOAT_VECTOR"), er.inputs[0])
    if viento:
        t = n.new("GeometryNodeInputSceneTime")
        pos = n.new("GeometryNodeInputPosition")
        vec = lambda cuenta, *v: mat.nodo(n, l, "VectorMath", *v, operation=cuenta)
        corre = mat.opera(n, l, "MULTIPLY", t.outputs["Seconds"], -.55 * velocidad)          # la ráfaga cruza el campo
        no = n.new("ShaderNodeTexNoise"); no.inputs["Scale"].default_value = 1.0; no.inputs["Detail"].default_value = 2.5
        mat.enchufa(l, no.inputs["Vector"], vec("MULTIPLY_ADD", pos.outputs[0], (.32,) * 3, mat.nodo(n, l, "CombineXYZ", corre, corre)))
        ladeo = vec("MULTIPLY", vec("SUBTRACT", no.outputs["Color"], (.42, .42, .5)), (viento * 3.2, viento * 3.2, 0))
        e2 = n.new("FunctionNodeEulerToRotation"); l.new(ladeo, e2.inputs[0])
        rr = n.new("FunctionNodeRotateRotation"); rr.rotation_space = "GLOBAL"
        l.new(er.outputs[0], rr.inputs[0]); l.new(e2.outputs[0], rr.inputs[1])
        l.new(rr.outputs[0], ip.inputs["Rotation"])
    else:
        l.new(er.outputs[0], ip.inputs["Rotation"])
    l.new(ip.outputs[0], sal.inputs[0])
    return g


def sembrar(nombre, puntos, rot, esc, idx, col, viento=.14, padre=None, velocidad=1.0):
    """Objeto de puntos con atributos y su modificador de instancias."""
    me = bpy.data.meshes.new(nombre)
    k = len(puntos)
    me.vertices.add(k)
    me.vertices.foreach_set("co", np.asarray(puntos, np.float32).ravel())
    a = me.attributes.new("rot", "FLOAT_VECTOR", "POINT"); a.data.foreach_set("vector", np.asarray(rot, np.float32).ravel())
    esc = np.asarray(esc, np.float32)
    if esc.ndim == 1:
        esc = np.repeat(esc[:, None], 3, 1)
    a = me.attributes.new("esc", "FLOAT_VECTOR", "POINT"); a.data.foreach_set("vector", esc.ravel())
    a = me.attributes.new("idx", "INT", "POINT"); a.data.foreach_set("value", np.asarray(idx, np.int32))
    o = bpy.data.objects.new(nombre, me)
    bpy.context.scene.collection.objects.link(o)
    md = o.modifiers.new("instancias", "NODES")
    md.node_group = grupo_instancias(col, viento, velocidad)
    o.cycles.use_motion_blur = False                       # miles de instancias con movimiento hacen a OptiX 13 veces más lento
    if padre:
        o.parent = padre
    return o


# ------------------------------------------------------------------ reparto según la cámara
def vistas_de(cam, cuadros):
    """Matrices de mundo a cámara y tangentes de medio ángulo en los cuadros dados."""
    s = bpy.context.scene
    act = s.frame_current
    out = []
    for f in cuadros:
        s.frame_set(int(f))
        mw = np.array(cam.matrix_world.inverted())
        r = s.render.resolution_x / s.render.resolution_y
        tv = (cam.data.sensor_height / 2) / cam.data.lens
        out.append((mw, tv * r, tv, np.array(cam.matrix_world.translation)))
    s.frame_set(act)
    return out


def _visible(P, vistas, margen=1.18, cerca=2.6):
    ok = np.zeros(len(P), bool)
    d = np.full(len(P), 1e9)
    H = np.c_[P, np.ones(len(P))]
    for mw, th, tv, c in vistas:
        q = H @ mw.T
        z = -q[:, 2]
        dist = np.linalg.norm(P - c, axis=1)
        dentro = (z > .05) & (np.abs(q[:, 0]) < th * margen * z + .7) & (np.abs(q[:, 1]) < tv * margen * z + .9)
        ok |= dentro | (dist < cerca)
        d = np.minimum(d, dist)
    return ok, d


def _reparto(rng, x0, x1, y0, y1, dens):
    k = int((x1 - x0) * (y1 - y0) * dens)
    return np.c_[rng.uniform(x0, x1, k), rng.uniform(y0, y1, k)]


def hierba(vistas, semilla=3, densidad=1.0, evitar=(), hasta=170.0, viento=.14, lados=(-1, 1), pisada=()):
    """Verde de los dos lados. `evitar`: [(x, y, radio)] sin hierba; `pisada`: [(x, y, radio)] hierba corta."""
    rng = np.random.default_rng(semilla)
    P = []
    # anillos por distancia a la cámara: denso cerca, ralo lejos
    cams = np.array([v[3] for v in vistas])
    for lado in lados:
        for r0, r1, dens, esc in ((0, 6, 62, .92), (6, 14, 34, 1.0), (14, 32, 14, 1.18), (32, 75, 5.0, 1.55), (75, min(hasta, 170), 1.5, 2.1), (170, hasta, .8, 3.0)):
            if r1 <= r0: continue
            q = _reparto(rng, ARCEN - .75, VALLA + 1.2, cams[:, 1].min() - r1, cams[:, 1].max() + r1, dens * densidad)
            q[:, 0] *= lado
            dist = np.min(np.linalg.norm(q[:, None, :] - cams[None, :, :2], axis=2), axis=1)
            q = q[(dist >= r0) & (dist < r1)]
            P.append(np.c_[q, np.full(len(q), esc)])
    P = np.concatenate(P)
    x, y, esc = P[:, 0], P[:, 1], P[:, 2]
    # borde irregular con la grava
    borde = ARCEN - .45 + .38 * np.sin(y * 1.7) * np.sin(y * .61 + 1) + rng.normal(0, .16, len(y))
    keep = np.abs(x) > borde
    for ex, ey, er in evitar:
        keep &= np.hypot(x - ex, y - ey) > er * rng.uniform(.85, 1.1, len(x))
    x, y, esc = x[keep], y[keep], esc[keep]
    z = _alto(x, y)
    P3 = np.c_[x, y, z]
    ok, d = _visible(P3, vistas)
    P3, esc = P3[ok], esc[ok]
    k = len(P3)
    x, y = P3[:, 0], P3[:, 1]
    # manchas altas y bajas: la hierba no es una alfombra
    manto = .5 + .5 * np.sin(x * .9 + 2.1 * np.sin(y * .31)) * np.sin(y * .47 + 1.7)
    alto = (.72 + .62 * manto) * rng.uniform(.78, 1.22, k)
    cerca_via = np.clip((np.abs(x) - (ARCEN - .5)) / 1.6, .45, 1)
    alto *= cerca_via
    for ex, ey, er in pisada:
        alto *= np.clip(np.hypot(x - ex, y - ey) / er, .32, 1)
    S = np.c_[esc * rng.uniform(.9, 1.2, k), esc * rng.uniform(.9, 1.2, k), alto * np.sqrt(esc)]
    R = np.c_[rng.normal(0, .10, k), rng.normal(0, .10, k), rng.uniform(0, 2 * math.pi, k)]
    idx = rng.choice(7, k, p=[.17, .17, .16, .15, .13, .10, .12])
    return sembrar("hierba", P3, R, S, idx, familia_hierba(), viento)


def trigo(vistas, semilla=8, densidad=1.0, hasta=90.0, viento=.10, lados=(-1, 1)):
    rng = np.random.default_rng(semilla)
    cams = np.array([v[3] for v in vistas])
    P = []
    for lado in lados:
        for r0, r1, dens, esc in ((0, 16, 26, 1.0), (16, 34, 12, 1.25), (34, hasta, 3.6, 1.8)):
            q = _reparto(rng, VALLA + .55, VALLA + (16 if r0 < 34 else 9), cams[:, 1].min() - r1, cams[:, 1].max() + r1, dens * densidad)
            q[:, 0] = np.round(q[:, 0] / .24) * .24 + rng.normal(0, .045, len(q))   # surcos
            q[:, 0] *= lado
            dist = np.min(np.linalg.norm(q[:, None, :] - cams[None, :, :2], axis=2), axis=1)
            q = q[(dist >= r0) & (dist < r1)]
            P.append(np.c_[q, np.full(len(q), esc)])
    P = np.concatenate(P)
    P3 = np.c_[P[:, 0], P[:, 1], _alto(P[:, 0], P[:, 1])]
    ok, _ = _visible(P3, vistas)
    P3, esc = P3[ok], P[ok, 2]
    k = len(P3)
    S = np.c_[esc, esc, rng.uniform(.86, 1.12, k)]
    R = np.c_[rng.normal(0, .06, k), rng.normal(0, .06, k), rng.uniform(0, 2 * math.pi, k)]
    return sembrar("trigo", P3, R, S, rng.integers(0, 4, k), familia_trigo(), viento)


# ------------------------------------------------------------------ valla y horizonte
def valla(y0=-60.0, y1=260.0, paso=3.6, lados=(-1, 1), semilla=4, huecos=()):
    """Postes de madera gastada con tres alambres. `huecos`: [(lado, ya, yb)] tramos rotos."""
    rng = np.random.default_rng(semilla)
    madera = mat.pbr("poste_valla", "#7A6A58", rugosidad=.9, relieve=.8, escala_relieve=38, mancha=.45)
    alam = mat.pbr("alambre", "#8E9396", rugosidad=.35, metal=1.0)
    objs = []
    for lado in lados:
        V, F, pts = [], [], []
        for y in np.arange(y0, y1, paso):
            if any(h[0] == lado and h[1] < y < h[2] for h in huecos):
                pts.append(None); continue
            x = lado * (VALLA + rng.normal(0, .04)); yy = y + rng.normal(0, .12)
            z = alto_suelo(x, yy); h = 1.18 + rng.normal(0, .05); r = .062 + rng.uniform(0, .02)
            incl = Vector((rng.normal(0, .035), rng.normal(0, .045), 1)).normalized()
            i0 = len(V)
            for t, q in ((-.3, 1.05), (.35, 1.0), (.97, .96), (1.0, .82)):
                for a in range(9):
                    an = a / 9 * 2 * math.pi
                    ru = 1 + .10 * math.sin(an * 3 + y)
                    p = Vector((x, yy, z)) + incl * (h * t) + Vector((math.cos(an), math.sin(an), 0)) * r * q * ru
                    V.append(p)
            for j in range(3):
                for a in range(9):
                    b = (a + 1) % 9
                    F.append((i0 + j * 9 + a, i0 + j * 9 + b, i0 + (j + 1) * 9 + b, i0 + (j + 1) * 9 + a))
            F.append(tuple(i0 + 27 + a for a in range(9)))
            pts.append((Vector((x, yy, z)), incl, h))
        objs.append(bib.malla(f"postes_{lado}", V, F, madera, suave=True))
        cu = bpy.data.curves.new(f"alambres_{lado}", "CURVE"); cu.dimensions = "3D"; cu.bevel_depth = .0055; cu.bevel_resolution = 1
        cu.materials.append(alam)
        for t in (.42, .68, .93):
            tramo = []
            for p in pts + [None]:
                if p is None:
                    if len(tramo) > 1:
                        sp = cu.splines.new("POLY")
                        pp = []
                        for a, b in zip(tramo, tramo[1:]):
                            for k in range(5):
                                u = k / 5
                                c = a.lerp(b, u); c.z -= .045 * 4 * u * (1 - u); pp.append(c)
                        pp.append(tramo[-1])
                        sp.points.add(len(pp) - 1)
                        for q, c in zip(sp.points, pp):
                            q.co = (*c, 1)
                    tramo = []
                else:
                    tramo.append(p[0] + p[1] * (p[2] * t))
        o = bpy.data.objects.new(f"alambres_{lado}", cu); bpy.context.scene.collection.objects.link(o)
        objs.append(o)
    return objs


# tinte que lleva la franja pintada de su clima al otro cuando el cielo cambia dentro del plano; TINTE es la entrada del nodo
HORIZONTE_A = {"furia": (.42, .10, .07, 1), "anochecer": (.37, .20, .27, 1), "noche": (.10, .16, .27, 1), "tarde": (.92, .50, .34, 1), "dia": (1., 1., 1., 1), "manana": (1., 1., 1., 1)}
TINTE = 7


def horizonte(clima="dia", radio=880.0, alto=205.0, base=-114.0, tramo=150.0, giros=(0, 90, 180, 270)):
    """Franja pintada de árboles lejanos, granja y silos en cilindro alrededor. Usa `horizonte_a.png` (con alfa)."""
    m, n, l = mat.nuevo("horizonte_" + clima)
    if n is not None:
        n.remove(n["Principled BSDF"])
        uv = n.new("ShaderNodeUVMap")
        t = n.new("ShaderNodeTexImage"); t.image = mat.imagen(rutas.img("horizonte_a.png")); t.extension = "EXTEND"
        l.new(uv.outputs[0], t.inputs[0])
        tono = {"dia": (1.0, 1.0, 1.0, 1), "manana": (1.05, .98, .88, 1), "tarde": (.80, .42, .34, 1), "anochecer": (.16, .13, .26, 1), "noche": (.075, .115, .22, 1)}[clima]
        c = _mezcla(n, l, 1.0, t.outputs[0], tono, "MULTIPLY")
        neb = {"dia": (.72, .82, .90, 1), "manana": (.90, .82, .70, 1), "tarde": (.95, .52, .26, 1), "anochecer": (.42, .22, .24, 1), "noche": (.05, .09, .17, 1)}[clima]
        c = _mezcla(n, l, .30, c, neb)
        c = _mezcla(n, l, 0.0, c, HORIZONTE_A["furia"], "MULTIPLY"); c.node.name = "furia"      # lo sube Toma.pasa
        e = n.new("ShaderNodeEmission"); l.new(c, e.inputs[0]); e.inputs[1].default_value = 1.15
        tr = n.new("ShaderNodeBsdfTransparent")
        mx = n.new("ShaderNodeMixShader"); l.new(t.outputs[1], mx.inputs[0]); l.new(tr.outputs[0], mx.inputs[1]); l.new(e.outputs[0], mx.inputs[2])
        l.new(mx.outputs[0], n["Material Output"].inputs["Surface"])
    objs = []
    for k, giro in enumerate(giros):
        a = np.radians(np.linspace(giro - 45, giro + 45, 40))
        V = [(math.sin(t) * radio, math.cos(t) * radio, z) for t in a for z in (base, base + alto)]
        F = [(2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2) for i in range(len(a) - 1)]
        o = bib.malla(f"horizonte_{k}", V, F, m)
        uvl = o.data.uv_layers.new(name="UVMap")
        for lp in o.data.loops:
            i = lp.vertex_index
            u = (i // 2) / (len(a) - 1)
            u = .5 + (u - .5) * (90 / tramo) * (1 if k % 2 == 0 else -1)       # un tramo sí y otro no van en espejo: así casan en las esquinas
            uvl.data[lp.index].uv = (u, i % 2)
        o.visible_shadow = o.visible_diffuse = False
        objs.append(o)
    return objs
