"""El árbol protagonista: esqueleto propio, tronco soldado con corteza, y copa de ramitas con hojas de verdad.

`construir()` guarda dos bibliotecas: `mun_arbol` (tronco cortado en tocón y parte alta, copa) y se trae con
`biblioteca.traer`. Partes: `tocon`, `tronco`, `ramas`, `copa` (puntos con instancias), raíz en el suelo.
"""
import math
import bpy
import bmesh
import numpy as np
from mathutils import Matrix, Vector, noise
import biblioteca as bib
import materiales as mat
import mundo as mu

CORTE = .62          # altura del tocón


# ------------------------------------------------------------------ esqueleto
def _curva(p, d, largo, r0, r1, rng, pasos=10, sube=.25, tuerce=.22, gravedad=0.0):
    """Polilínea de rama con radio decreciente. `sube` la endereza hacia arriba; `gravedad` la vence en la punta."""
    pts, rad = [Vector(p)], [r0]
    d = Vector(d).normalized()
    paso = largo / pasos
    giro = Vector((rng.normal(), rng.normal(), rng.normal() * .5)).normalized()
    for i in range(1, pasos + 1):
        t = i / pasos
        giro = (giro + Vector((rng.normal(), rng.normal(), rng.normal() * .5)) * .55).normalized()
        d = (d + giro * tuerce * paso + Vector((0, 0, 1)) * (sube - gravedad * t) * paso).normalized()
        pts.append(pts[-1] + d * paso)
        rad.append(r0 + (r1 - r0) * t ** .8)
    return pts, rad, d


def esqueleto(semilla=21):
    """Devuelve (gruesas, finas, puntas): polilíneas con radio y extremos donde va follaje con su importancia."""
    rng = np.random.default_rng(semilla)
    gruesas, finas, puntas = [], [], []
    tronco = [Vector((0, 0, -.35)), Vector((.0, .0, .25)), Vector((.02, .01, .8)), Vector((.05, .0, 1.6)), Vector((.06, -.03, 2.4)), Vector((.02, -.05, 3.2)), Vector((-.02, -.02, 3.9))]
    gruesas.append((tronco, [.80, .66, .56, .50, .47, .47, .40]))
    for i in range(7):                                    # raíces
        a = i / 7 * 2 * math.pi + rng.normal(0, .18)
        d = Vector((math.cos(a), math.sin(a), 0))
        L = rng.uniform(1.0, 1.7)
        pts = [d * .28 + Vector((0, 0, .62)), d * .52 + Vector((0, 0, .30)), d * .86 + Vector((0, 0, .10)), d * (.86 + .55 * L) + Vector((rng.normal(0, .15), rng.normal(0, .15), -.04)), d * (.9 + L) + Vector((rng.normal(0, .25), rng.normal(0, .25), -.22))]
        gruesas.append((pts, [.26, .23, .17, .11, .05]))
    n = 7
    for i in range(n):                                    # ramas maestras
        a = i * 2.399 + .5
        z = 2.95 + 1.0 * (i / (n - 1))
        el = math.radians(24 + 40 * (i / (n - 1)) + rng.normal(0, 4))
        if i == n - 1:
            el = math.radians(80)
        d = Vector((math.cos(a) * math.cos(el), math.sin(a) * math.cos(el), math.sin(el)))
        L = rng.uniform(4.0, 4.6) * (1.0 if i < n - 1 else 1.05)
        p, r, dd = _curva((d.x * .12, d.y * .12, z), d, L, rng.uniform(.22, .28), .085, rng, 12, sube=.10, tuerce=.30)
        gruesas.append((p, r))
        puntas.append((p[-1], 1.0, dd))
        for k in range(5):                                # secundarias
            j = int(3 + k * 2 + rng.integers(0, 2)); j = min(j, len(p) - 2)
            tan = (p[j + 1] - p[j]).normalized()
            lado = tan.cross(Vector((0, 0, 1))).normalized() * (1 if k % 2 else -1)
            ds = (tan * .55 + lado * rng.uniform(.7, 1.0) + Vector((0, 0, rng.uniform(-.05, .6)))).normalized()
            Ls = rng.uniform(1.7, 2.7) * (1 - .06 * k)
            q, s, d2 = _curva(p[j], ds, Ls, r[j] * .55, .035, rng, 9, sube=.12, tuerce=.4)
            gruesas.append((q, s))
            puntas.append((q[-1], .85, d2))
            for _ in range(4):                            # terciarias, finas
                h = int(rng.integers(3, 9))
                tn = (q[min(h + 1, 9)] - q[h - 1]).normalized()
                dv = (tn * .5 + Vector((rng.normal(), rng.normal(), rng.normal() * .6 + .25))).normalized()
                w, u, d3 = _curva(q[h], dv, rng.uniform(.7, 1.35), max(s[h] * .55, .022), .010, rng, 6, sube=.1, tuerce=.6)
                finas.append((w, u))
                puntas.append((w[-1], .45, d3))
    return gruesas, finas, puntas


def _recortar(lineas, tope=1.07):
    """Mete en la copa las puntas de rama que se escapan: ninguna queda pelada fuera del follaje."""
    out = []
    for pts, rad in lineas:
        q = [Vector(p) for p in pts]
        for i, p in enumerate(q):
            d = (np.array(p) - CENTRO) / RADIOS
            m = np.linalg.norm(d)
            if p.z > 3.0 and m > tope:
                q[i] = Vector(CENTRO + d / m * tope * RADIOS)
        out.append((q, rad))
    return out


def _tubos(lineas, lados=12):
    V, F = [], []
    for pts, rad in lineas:
        ref = Vector((.3, .7, .2))
        i0 = len(V)
        for i, (p, r) in enumerate(zip(pts, rad)):
            t = ((pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)])).normalized()
            u = t.cross(ref).normalized(); v = t.cross(u)
            ref = -v                       # el marco viaja con la rama: así no se retuerce
            for k in range(lados):
                a = k / lados * 2 * math.pi
                V.append(p + (u * math.cos(a) + v * math.sin(a)) * r)
        for i in range(len(pts) - 1):
            for k in range(lados):
                b = (k + 1) % lados
                F.append((i0 + i * lados + k, i0 + i * lados + b, i0 + (i + 1) * lados + b, i0 + (i + 1) * lados + k))
        F.append(tuple(reversed(range(i0, i0 + lados))))
        F.append(tuple(range(i0 + (len(pts) - 1) * lados, i0 + len(pts) * lados)))
    return V, F


# ------------------------------------------------------------------ materiales
def material_corteza():
    m, n, l = mat.nuevo("corteza")
    if n is None:
        return m
    b = n["Principled BSDF"]
    tc = n.new("ShaderNodeTexCoord").outputs["Object"]
    dv = n.new("ShaderNodeTexNoise"); dv.inputs["Scale"].default_value = 1.6; dv.inputs["Detail"].default_value = 4; l.new(tc, dv.inputs["Vector"])
    ad = n.new("ShaderNodeVectorMath"); ad.operation = "MULTIPLY_ADD"; l.new(dv.outputs["Color"], ad.inputs[0]); ad.inputs[1].default_value = (.24, .24, .5); l.new(tc, ad.inputs[2])
    vo = n.new("ShaderNodeTexVoronoi"); vo.feature = "DISTANCE_TO_EDGE"; vo.inputs["Scale"].default_value = 1.0; vo.inputs["Randomness"].default_value = .95
    l.new(mu._mapa(n, l, ad.outputs[0], (7.5, 7.5, .72)), vo.inputs["Vector"])
    surco = mu._rampa(n, l, vo.outputs[0], .015, .26)
    v2 = n.new("ShaderNodeTexVoronoi"); v2.feature = "DISTANCE_TO_EDGE"
    l.new(mu._mapa(n, l, ad.outputs[0], (19, 19, 2.6)), v2.inputs["Vector"]); v2.inputs["Scale"].default_value = 1.0
    fino = mu._rampa(n, l, v2.outputs[0], .0, .22)
    grano = mu._ruido(n, l, mu._mapa(n, l, tc, (30, 30, 7)), 1.0, 6, .7)
    alt = mu._m(n, l, "ADD", mu._m(n, l, "MULTIPLY", surco, 1.0), mu._m(n, l, "MULTIPLY_ADD", fino, .30, mu._m(n, l, "MULTIPLY", grano, .22)))
    c = mu._mezcla(n, l, surco, (.085, .048, .031, 1), (.34, .205, .125, 1))
    c = mu._mezcla(n, l, mu._m(n, l, "MULTIPLY", mu._rampa(n, l, grano, .42, .75), surco), c, (.58, .39, .26, 1))
    musgo = mu._m(n, l, "MULTIPLY", mu._rampa(n, l, mu._ruido(n, l, tc, 1.3, 5), .56, .72), .38)
    c = mu._mezcla(n, l, musgo, c, (.115, .150, .045, 1))
    l.new(c, b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = .88
    b.inputs["Specular IOR Level"].default_value = .25
    bu = n.new("ShaderNodeBump"); bu.inputs["Strength"].default_value = 1.0; bu.inputs["Distance"].default_value = .055
    l.new(alt, bu.inputs["Height"]); l.new(bu.outputs[0], b.inputs["Normal"])
    return m


def material_corte():
    """Madera recién cortada con anillos."""
    m, n, l = mat.nuevo("madera_corte")
    if n is None:
        return m
    b = n["Principled BSDF"]
    tc = n.new("ShaderNodeTexCoord").outputs["Object"]
    s = n.new("ShaderNodeSeparateXYZ"); l.new(tc, s.inputs[0])
    r = mu._m(n, l, "SQRT", mu._m(n, l, "ADD", mu._m(n, l, "POWER", s.outputs[0], 2.0), mu._m(n, l, "POWER", s.outputs[1], 2.0)))
    r = mu._m(n, l, "ADD", r, mu._m(n, l, "MULTIPLY", mu._ruido(n, l, tc, 3.0, 3), .10))
    an = mu._m(n, l, "MULTIPLY_ADD", mu._m(n, l, "SINE", mu._m(n, l, "MULTIPLY", r, 120.0)), .5, .5)
    c = mu._mezcla(n, l, an, (.62, .36, .15, 1), (.86, .60, .32, 1))
    fibra = mu._ruido(n, l, mu._mapa(n, l, tc, (26, 26, 3)), 1.0, 5)
    c = mu._mezcla(n, l, mu._m(n, l, "MULTIPLY", fibra, .35), c, (.46, .23, .085, 1))
    l.new(c, b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = .7
    bu = n.new("ShaderNodeBump"); bu.inputs["Strength"].default_value = .6; bu.inputs["Distance"].default_value = .01
    l.new(fibra, bu.inputs["Height"]); l.new(bu.outputs[0], b.inputs["Normal"])
    return m


def material_hoja(nombre="hoja", tonos=("#3F7418", "#79B42B", "#C3E04E"), trans=.52):
    m, n, l = mat.nuevo(nombre)
    if n is None:
        return m
    b = n["Principled BSDF"]
    uv = n.new("ShaderNodeUVMap")
    s = n.new("ShaderNodeSeparateXYZ"); l.new(uv.outputs[0], s.inputs[0])
    oi = n.new("ShaderNodeObjectInfo")
    at = n.new("ShaderNodeAttribute"); at.attribute_name = "azar"
    az = mu._m(n, l, "ADD", mu._m(n, l, "MULTIPLY", oi.outputs["Random"], .55), mu._m(n, l, "MULTIPLY", at.outputs["Fac"], .45))
    cr = n.new("ShaderNodeValToRGB"); e = cr.color_ramp.elements
    e[0].color, e[1].color = mat._color(tonos[0]), mat._color(tonos[2])
    c = e.new(.5); c.color = mat._color(tonos[1])
    l.new(az, cr.inputs[0])
    nervio = mu._m(n, l, "ABSOLUTE", mu._m(n, l, "SUBTRACT", s.outputs[0], .5))
    nv = mu._m(n, l, "SUBTRACT", 1.0, mu._rampa(n, l, nervio, .015, .06))
    col = mu._mezcla(n, l, mu._m(n, l, "MULTIPLY", nv, .5), cr.outputs[0], (.62, .78, .26, 1))
    l.new(col, b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = .42
    b.inputs["Specular IOR Level"].default_value = .4
    t = n.new("ShaderNodeBsdfTranslucent")
    h = n.new("ShaderNodeHueSaturation"); h.inputs["Hue"].default_value = .487; h.inputs["Saturation"].default_value = 1.12; h.inputs["Value"].default_value = 2.0
    l.new(col, h.inputs["Color"]); l.new(h.outputs[0], t.inputs[0])
    mx = n.new("ShaderNodeMixShader"); mx.inputs[0].default_value = trans
    l.new(b.outputs[0], mx.inputs[1]); l.new(t.outputs[0], mx.inputs[2]); l.new(mx.outputs[0], n["Material Output"].inputs["Surface"])
    return m


# ------------------------------------------------------------------ ramitas
def _ramita(nombre, semilla, col, hojas=12, largo=.42, hoja=(.15, .21), material=None):
    """Ramita con hojas ovaladas dobladas por el nervio. Crece hacia +Z local."""
    r = np.random.default_rng(semilla)
    V, F, U, A = [], [], [], []
    perfil = [(0, .10), (.22, .82), (.48, 1.0), (.74, .70), (1.0, 0)]
    for h in range(hojas):
        t = (h + .6) / hojas
        a = h * 2.4 + r.normal(0, .3)
        p0 = np.array([.04 * math.sin(t * 3), .04 * math.cos(t * 2.3), t * largo])
        ab = r.uniform(.75, 1.25) if h < hojas - 1 else .15
        d = np.array([math.cos(a) * math.sin(ab), math.sin(a) * math.sin(ab), math.cos(ab)])
        L = r.uniform(*hoja) * (.8 + .4 * math.sin(math.pi * min(t + .15, 1)))
        w = L * r.uniform(.28, .34)
        lat = np.cross(d, [0, 0, 1.0]); lat /= np.linalg.norm(lat) + 1e-6
        nor = np.cross(lat, d)
        rl = r.normal(0, .5); lat, nor = lat * math.cos(rl) + nor * math.sin(rl), nor * math.cos(rl) - lat * math.sin(rl)
        i0 = len(V); az = r.uniform()
        for u, q in perfil:
            cae = -.30 * L * u ** 2
            c = p0 + d * (L * u) + np.array([0, 0, 1.0]) * cae
            if q == 0:
                V.append(c); U.append((.5, 1)); A.append(az)
            else:
                V += [c - lat * w * q + nor * w * .28 * q, c, c + lat * w * q + nor * w * .28 * q]
                U += [(0, u), (.5, u), (1, u)]; A += [az] * 3
        for j in range(len(perfil) - 1):
            a0 = i0 + 3 * j
            if j == len(perfil) - 2:
                F += [(a0, a0 + 1, a0 + 3), (a0 + 1, a0 + 2, a0 + 3)]
            else:
                F += [(a0, a0 + 1, a0 + 4, a0 + 3), (a0 + 1, a0 + 2, a0 + 5, a0 + 4)]
    o = bib.malla(nombre, V, F, material or material_hoja(), col=col, suave=True)
    uvl = o.data.uv_layers.new(name="UVMap")
    U = np.array(U, np.float32)
    idx = np.empty(len(o.data.loops), np.int32); o.data.loops.foreach_get("vertex_index", idx)
    uvl.data.foreach_set("uv", U[idx].ravel())
    at = o.data.attributes.new("azar", "FLOAT", "POINT"); at.data.foreach_set("value", np.array(A, np.float32))
    return o


def familia_hojas(nombre="fam_hojas", **k):
    if nombre in bpy.data.collections:
        return bpy.data.collections[nombre]
    c = bpy.data.collections.new(nombre)
    for i in range(6):
        _ramita(f"ramita_{nombre}_{i}", 71 + i, c, hojas=9 + i, largo=.34 + .035 * i, **k)
    return c


# ------------------------------------------------------------------ copa
CENTRO, RADIOS = np.array((0.0, 0.0, 6.75)), np.array((5.0, 4.8, 3.95))      # envolvente de la copa


def lobulos(puntas, semilla=5):
    """Centros y radios de las masas de hoja: puntas de rama metidas en una cúpula y masas que cierran la silueta."""
    rng = np.random.default_rng(semilla)
    out = []
    for p, peso, d in puntas:
        c = np.array(p) + np.array(d) * .12
        q = (c - CENTRO) / RADIOS
        m = np.linalg.norm(q)
        if m > 1.04:
            c = CENTRO + q / m * 1.04 * RADIOS
        R = rng.uniform(.42, .66) if peso < .5 else rng.uniform(.80, 1.12)
        out.append((c, R * (.75 if c[2] < 3.5 else 1.0)))
    n = 23
    for i in range(n):                                    # cúpula: masas grandes en espiral, con huecos
        z = 1 - 1.50 * (i + .5) / n
        a = i * 2.39996 + rng.normal(0, .22)
        r = math.sqrt(max(0, 1 - z * z))
        q = np.array((math.cos(a) * r, math.sin(a) * r, z)) * rng.uniform(.60, .84)
        c = CENTRO + q * RADIOS
        out.append((c, rng.uniform(.95, 1.42) * (.78 if z < -.2 else 1.0)))
    return out


def copa(puntas, semilla=5, densidad=1.0):
    """Ramitas en la cáscara de cada masa, ralas dentro y sueltas en el borde: luz arriba, huecos con sombra entre masas."""
    rng = np.random.default_rng(semilla)
    P, D = [], []
    for c, R in lobulos(puntas, semilla):
        k = int(4 * math.pi * R * R * 25 * densidad)
        u = rng.normal(size=(k, 3)); u /= np.linalg.norm(u, axis=1)[:, None]
        u = u[(u[:, 2] > -.45) | (rng.uniform(size=len(u)) < .30)]        # por debajo se ven las ramas
        f = np.array([noise.noise(Vector(c * .7 + v * 1.9)) for v in u])
        cap = rng.uniform(size=len(u))
        rad = R * np.where(cap < .74, rng.uniform(.84, 1.05, len(u)), rng.uniform(.35, .84, len(u))) * (1 + .42 * f)
        q = c + u * rad[:, None] * np.array([1.12, 1.12, .80])
        P.append(q); D.append(u * .75 + np.array([0, 0, .34]))
    P, D = np.concatenate(P), np.concatenate(D)
    ok = P[:, 2] > 3.05 + .30 * np.sin(P[:, 0] * 2) + .25 * np.cos(P[:, 1] * 1.7)
    P, D = P[ok], D[ok]
    D += rng.normal(0, .22, D.shape); D /= np.linalg.norm(D, axis=1)[:, None]
    R = np.empty_like(P)
    gir = rng.uniform(0, 2 * math.pi, len(P))
    for i, (d, g) in enumerate(zip(D, gir)):              # +Z local hacia D, con giro propio
        R[i] = (Vector(d).to_track_quat("Z", "Y").to_matrix() @ Matrix.Rotation(g, 3, "Z")).to_euler("XYZ")
    return P, R, rng.uniform(.85, 1.30, len(P)), rng.integers(0, 6, len(P))


# ------------------------------------------------------------------ construcción
def _soldar(o, voxel):
    m = o.modifiers.new("vox", "REMESH"); m.mode = "VOXEL"; m.voxel_size = voxel; m.adaptivity = 0
    s = o.modifiers.new("suave", "SMOOTH"); s.factor = .5; s.iterations = 6
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
    o.modifiers.clear()
    vieja = o.data; o.data = me; bpy.data.meshes.remove(vieja)
    return o


def _tallar(me):
    """Costillas verticales en tronco y raíces: el relieve grande que se ve en la silueta."""
    k = len(me.vertices)
    co = np.empty(k * 3, np.float32); me.vertices.foreach_get("co", co); co = co.reshape(-1, 3)
    no = np.empty(k * 3, np.float32); me.vertices.foreach_get("normal", no); no = no.reshape(-1, 3)
    a = np.arctan2(co[:, 1], co[:, 0]); r = np.hypot(co[:, 0], co[:, 1])
    fase = 1.3 * np.sin(co[:, 2] * .9) + .5 * np.sin(co[:, 2] * 2.1 + a)
    cost = np.abs(np.sin(a * 5.5 + fase)) ** .7 + .45 * np.abs(np.sin(a * 11 + fase * 1.7 + 1))
    mask = np.clip((4.2 - co[:, 2]) / 1.4, 0, 1) * np.clip(1.6 - r, 0, 1).clip(0, 1)
    co += no * ((cost - .85) * .042 * mask)[:, None]
    me.vertices.foreach_set("co", co.ravel()); me.update()


def construir(guardar=True):
    nombre = "mun_arbol"
    c, raiz = bib.raiz_nueva(nombre)
    gruesas, finas, puntas = esqueleto()
    gruesas, finas = _recortar(gruesas), _recortar(finas, .99)
    V, F = _tubos(gruesas, 14)
    o = bib.malla(f"{nombre}_tronco", V, F, None, col=c, padre=raiz)
    _soldar(o, .034)
    _tallar(o.data)
    o.data.materials.append(material_corteza()); o.data.materials.append(material_corte())
    # corte: tocón y parte alta, con tapa de madera
    toc = o.copy(); toc.data = o.data.copy(); toc.name = f"{nombre}_tocon"; c.objects.link(toc)
    for ob, arriba in ((o, True), (toc, False)):
        bm = bmesh.new(); bm.from_mesh(ob.data)
        g = bm.verts[:] + bm.edges[:] + bm.faces[:]
        n = Vector((.10, -.16, 1)).normalized()
        res = bmesh.ops.bisect_plane(bm, geom=g, plane_co=(0, 0, CORTE), plane_no=n, clear_inner=arriba, clear_outer=not arriba)
        bordes = [e for e in res["geom_cut"] if isinstance(e, bmesh.types.BMEdge)]
        caras = bmesh.ops.holes_fill(bm, edges=bordes, sides=0)["faces"]
        for f in caras:
            f.material_index = 1; f.smooth = False
        bm.to_mesh(ob.data); bm.free()
        for p in ob.data.polygons:
            if p.material_index == 0:
                p.use_smooth = True
    V, F = _tubos(finas, 6)
    ram = bib.malla(f"{nombre}_ramas", V, F, material_corteza(), col=c, padre=raiz, suave=True)
    P, R, S, I = copa(puntas)
    hojas = mu.sembrar(f"{nombre}_copa", P, R, S, I, familia_hojas(), viento=.07)
    for q in list(hojas.users_collection):
        q.objects.unlink(hojas)
    c.objects.link(hojas); hojas.parent = raiz
    print("ARBOL tronco", len(o.data.polygons), "ramitas", len(P), "hojas ~", len(P) * 11)
    if guardar:
        bib.guardar(nombre)
    return bib.Pieza(nombre, raiz, [o, toc, ram, hojas])


if __name__ == "__main__":
    import escena
    escena.limpiar()
    construir()
