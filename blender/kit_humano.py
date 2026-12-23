"""Personas con volumen para miniaturas (malla humana base MakeHuman hm08, CC0).

Dentro de Blender. La malla se baja con setup/descargar_miniatura.py --humano (cache fuera de Git);
aqui se viste (zonas de color con grosor de tela), se le pone pelo, capucha, gorra o mochila y se posa
con skinning lineal propio (sin armadura): pose por nombre o por angulos.

    h = humano({"sexo": "m", "altura": 1.82, "pose": "bolsillos", "modo": "arcilla", "color": "#D22726",
                "capucha": True})
    h.name -> objeto raiz (vacio) con la malla como hijo; el frente mira a -Y.

Modos: arcilla (todo un solo color mate), holograma (translucido con borde fresnel blanco),
real (piel, pelo, ropa y zapatos con material propio).
"""
import math
import os
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[1]
_BASE = {}

# (hueso, cabeza, cola, padre, radio en m)
HUESOS = [
    ("pelvis", "pelvis", "spine-2", None, .17),
    ("pecho", "spine-2", "neck", "pelvis", .19),
    ("cuello", "neck", "head", "pecho", .055),
    ("cabeza", "head", "head-2", "cuello", .105),
    ("brazo_L", "l-shoulder", "l-elbow", "pecho", .055), ("antebrazo_L", "l-elbow", "l-hand", "brazo_L", .042),
    ("mano_L", "l-hand", "l-finger-3-3", "antebrazo_L", .045),
    ("brazo_R", "r-shoulder", "r-elbow", "pecho", .055), ("antebrazo_R", "r-elbow", "r-hand", "brazo_R", .042),
    ("mano_R", "r-hand", "r-finger-3-3", "antebrazo_R", .045),
    ("muslo_L", "l-upper-leg", "l-knee", "pelvis", .09), ("pierna_L", "l-knee", "l-ankle", "muslo_L", .06),
    ("pie_L", "l-ankle", "l-foot-1", "pierna_L", .05),
    ("muslo_R", "r-upper-leg", "r-knee", "pelvis", .09), ("pierna_R", "r-knee", "r-ankle", "muslo_R", .06),
    ("pie_R", "r-ankle", "r-foot-1", "pierna_R", .05),
]
NOMBRES = [h[0] for h in HUESOS]

# Poses: giro por hueso (grados, ejes del mundo en reposo, pivote en la cabeza del hueso).
# brazo_*: (aducir, adelante, giro). aducir>0 pega el brazo al cuerpo. adelante>0 lo sube hacia delante.
POSES = {
    "relajado": {"brazo": (44, 4, 0), "antebrazo": (8, 0), "cabeza": (0, 0, 0)},
    "bolsillos": {"brazo": (46, 6, 0), "antebrazo": (52, 0), "cabeza": (6, 0, 12), "pecho": (3, 0, 0),
                  "mano_adentro": 1},
    "espalda": {"brazo": (30, -22, 0), "antebrazo": (-70, 0), "cabeza": (4, 0, 0)},
    "senalar_R": {"brazo_L": (34, 4, 0), "brazo_R": (-8, 78, 0), "antebrazo_R": (-6, 0), "antebrazo_L": (6, 0),
                  "cabeza": (4, 0, -18)},
    "empujar": {"brazo": (14, 38, 0), "antebrazo": (-18, 0), "cabeza": (10, 0, 0), "pecho": (6, 0, 0)},
    "de_la_mano": {"brazo_L": (34, 4, 0), "brazo_R": (12, 40, 0), "antebrazo_R": (-6, 0), "antebrazo_L": (6, 0)},
    "sentado_cruzado": {"brazo": (20, 30, 0), "antebrazo": (-50, 0), "cabeza": (38, 0, 0), "pecho": (24, 0, 0),
                        "muslo": (-78, 0, 38), "pierna": (80, 0, 0), "sentado": 1},
    "sentado_bebe": {"brazo": (26, 14, 0), "antebrazo": (-10, 0), "cabeza": (4, 0, 0),
                     "muslo": (-86, 0, 8), "pierna": (70, 0, 0), "sentado": 1},
    "mirar_abajo": {"brazo": (34, 4, 0), "antebrazo": (14, 0), "cabeza": (24, 0, 0), "pecho": (5, 0, 0)},
}

# Zonas: 0 piel, 1 pelo, 2 torso (ropa), 3 piernas, 4 zapatos, 5 capucha/gorra, 6 mochila, 7 mangas, 8 pecho decorado
ZONAS = ["piel", "pelo", "torso", "piernas", "zapatos", "extra", "mochila", "mangas"]


def _rot(axis, deg):
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    if axis == "x":
        return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])
    if axis == "y":
        return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


def cargar_base(path=None):
    """Devuelve (vertices[m], caras, uv) del cuerpo con los pies en z=0, frente -Y, centrado en x/y."""
    if _BASE:
        return _BASE["v"].copy(), _BASE["f"], dict(_BASE["j"])
    path = path or os.environ.get("W24_BASE")
    if not path:
        for cand in (ROOT/"recursos/assets-3d/cache/makehuman/base.obj", ROOT/"_w24_cache/base.obj"):
            if cand.is_file():
                path = cand
                break
    if not path or not Path(path).is_file():
        raise ValueError("Falta la malla humana base: python3 setup/descargar_miniatura.py humano")
    before = set(bpy.data.objects)
    bpy.ops.wm.obj_import(filepath=str(path), use_split_groups=True)
    new = [o for o in bpy.data.objects if o not in before]
    joints, body = {}, None
    for o in new:
        if o.name.startswith("joint-"):
            c = sum((o.matrix_world @ Vector(v.co) for v in o.data.vertices), Vector())/len(o.data.vertices)
            joints[o.name[6:]] = np.array(c)
        elif o.name == "body":
            body = o
    if body is None:
        raise ValueError("base.obj sin grupo body")
    me = body.data
    mw = body.matrix_world
    v = np.array([tuple(mw @ Vector(p.co)) for p in me.vertices], dtype=np.float64)
    faces = [tuple(p.vertices) for p in me.polygons]
    for o in new:
        bpy.data.objects.remove(o, do_unlink=True)
    ground = joints["ground"][2]
    cx = 0.0
    scale = .1  # decimetros -> metros
    v = (v-np.array([cx, 0, ground]))*scale
    joints = {k: (p-np.array([cx, 0, ground]))*scale for k, p in joints.items()}
    _BASE.update(v=v, f=faces, j=joints)
    return v.copy(), faces, dict(joints)


def _pesos(v, joints, escala_hueso):
    nb = len(HUESOS)
    d = np.full((len(v), nb), 1e3)
    for i, (name, a, b, _p, r) in enumerate(HUESOS):
        A, B = joints[a], joints[b]
        ab = B-A
        t = np.clip(((v-A)@ab)/max(ab@ab, 1e-9), 0, 1)
        P = A+t[:, None]*ab
        dist = np.linalg.norm(v-P, axis=1)
        # El hueso de pelvis/pecho cubre tambien el lado del tronco: usa distancia al segmento ampliado.
        d[:, i] = np.maximum(dist, 1e-4)/(r*escala_hueso.get(name, 1.0))
        lado = name[-1]
        if lado in "LR" and name not in ("pelvis",):
            sgn = np.sign(v[:, 0])
            lim = .035 if name.startswith(("brazo", "antebrazo", "mano")) else .0
            if name.startswith(("muslo", "pierna", "pie")):
                bad = (sgn*(1 if lado == "L" else -1) < 0) & (np.abs(v[:, 0]) > .012)
                d[bad, i] = 1e3
            else:
                # El brazo solo puede mover vertices por fuera del eje del cuerpo (|x| > ancho del torso en su altura).
                bad = (sgn*(1 if lado == "L" else -1) < 0)
                d[bad, i] = 1e3
    w = 1.0/np.power(d, 5.0)
    # top-3
    idx = np.argsort(-w, axis=1)[:, 3:]
    np.put_along_axis(w, idx, 0, axis=1)
    w /= w.sum(axis=1, keepdims=True)
    return w


def _normales(v, faces):
    n = np.zeros_like(v)
    for f in faces:
        p = v[list(f)]
        c = np.cross(p[1]-p[0], p[2]-p[0])
        for i in f:
            n[i] += c
    l = np.linalg.norm(n, axis=1, keepdims=True)
    return n/np.maximum(l, 1e-9)


def _suavizar(valores, faces, nv, iteraciones=3):
    """Suavizado laplaciano vectorizado (promedio con los vecinos)."""
    ii, jj = [], []
    for f in faces:
        for k in range(len(f)):
            ii.append(f[k])
            jj.append(f[(k+1) % len(f)])
    i = np.array(ii+jj)
    j = np.array(jj+ii)
    deg = np.bincount(i, minlength=nv).astype(float)
    out = np.array(valores, dtype=float)
    for _ in range(iteraciones):
        acc = np.zeros_like(out)
        np.add.at(acc, i, out[j])
        out = (acc/np.maximum(deg, 1)[:, None]+out)/2
    return out


def _caja(centro, tam, hueso_w, nb, bevel=0):
    cx, cy, cz = centro
    sx, sy, sz = (t/2 for t in tam)
    pts = np.array([[cx+dx*sx, cy+dy*sy, cz+dz*sz] for dz in (-1, 1) for dy in (-1, 1) for dx in (-1, 1)])
    caras = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    w = np.tile(hueso_w, (8, 1))
    return pts, caras, w


def _taubin(valores, faces, nv, pares=40, lam=.55, mu=-.58):
    """Suavizado Taubin (lambda|mu): quita relieve (pecho, abdomen, gluteos) sin encoger los miembros."""
    ii, jj = [], []
    for f in faces:
        for k in range(len(f)):
            ii.append(f[k])
            jj.append(f[(k+1) % len(f)])
    i = np.array(ii+jj)
    j = np.array(jj+ii)
    deg = np.maximum(np.bincount(i, minlength=nv).astype(float), 1)
    out = np.array(valores, dtype=float)
    for _ in range(pares):
        for f in (lam, mu):
            acc = np.zeros_like(out)
            np.add.at(acc, i, out[j])
            out = out+f*(acc/deg[:, None]-out)
    return out


def _capucha(centro, radios, hueso_w, nu=28, nv=18):
    """Elipsoide con abertura frontal (cara) y cola hacia la espalda: la capucha de una sudadera."""
    cx, cy, cz = centro
    rx, ry, rz = radios
    pts = []
    for j in range(nv+1):
        phi = math.pi*j/nv   # 0 arriba, pi abajo
        for i in range(nu):
            th = 2*math.pi*i/nu
            x, y, z = math.sin(phi)*math.cos(th), math.sin(phi)*math.sin(th), math.cos(phi)
            # cola: la parte baja trasera se estira hacia abajo (cae sobre los hombros)
            if z < 0:
                z *= 1.55 if y > 0 else .8
            if z > .55 and y > 0:
                y *= 1.08
            pts.append((cx+rx*x*(1-.12*max(0, -z)), cy+ry*y, cz+rz*z))
    pts = np.array(pts)
    caras = []
    for j in range(nv):
        for i in range(nu):
            a = j*nu+i
            b = j*nu+(i+1) % nu
            c = (j+1)*nu+(i+1) % nu
            d = (j+1)*nu+i
            ctr = (pts[a]+pts[b]+pts[c]+pts[d])/4
            nx, ny, nz = (ctr[0]-cx)/rx, (ctr[1]-cy)/ry, (ctr[2]-cz)/rz
            abertura = ny < -.40 and (nx/.62)**2+((nz+.05)/.68)**2 < 1
            if not abertura:
                caras.append((a, d, c, b))
    return pts, caras, np.tile(hueso_w, (len(pts), 1))


def _toro(centro, radios, menor, hueso_w, nu=40, nv=10):
    """Aro (toro eliptico) en el plano XZ mirando a -Y: borde de la capucha."""
    pts, caras = [], []
    for i in range(nu):
        a = 2*math.pi*i/nu
        for j in range(nv):
            b = 2*math.pi*j/nv
            rx = radios[0]+menor*math.cos(b)
            rz = radios[1]+menor*math.cos(b)
            pts.append((centro[0]+rx*math.cos(a), centro[1]-menor*math.sin(b), centro[2]+rz*math.sin(a)))
    for i in range(nu):
        for j in range(nv):
            a = i*nv+j
            b = i*nv+(j+1) % nv
            c = ((i+1) % nu)*nv+(j+1) % nv
            d = ((i+1) % nu)*nv+j
            caras.append((a, b, c, d))
    pts = np.array(pts)
    return pts, caras, np.tile(hueso_w, (len(pts), 1))


def _ruta_mundo(poses_h, joints, pose, sexo_lado="LR"):
    """Matrices 4x4 por hueso en el mundo para una pose."""
    mats = {}
    def get(nombre, clave_lado=None):
        return nombre
    angulos = {}
    p = dict(POSES[pose] if isinstance(pose, str) else pose)
    if "muslo" not in p:
        p["muslo"] = (0, 14, 0)
    def ang(hueso):
        base = hueso.split("_")[0]
        lado = hueso.split("_")[1] if "_" in hueso else ""
        v = p.get(hueso) or p.get(base)
        return v, lado
    for name, a, b, padre, r in HUESOS:
        v, lado = ang(name)
        R = np.eye(3)
        if v is not None:
            base = name.split("_")[0]
            sg = 1 if lado != "R" else -1
            if base == "brazo":
                aduc, adel, giro = v
                R = _rot("y", sg*aduc) @ _rot("x", -adel) @ _rot("z", sg*giro)
            elif base == "antebrazo":
                R = _rot("x", -v[0])
            elif base == "cabeza":
                R = _rot("x", v[0]) @ _rot("y", v[1]) @ _rot("z", v[2])
            elif base == "pecho":
                R = _rot("x", v[0]) @ _rot("y", v[1]) @ _rot("z", v[2])
            elif base == "muslo":
                R = _rot("x", v[0]) @ _rot("y", sg*v[1]) @ _rot("z", sg*v[2])
            elif base == "pierna":
                R = _rot("x", v[0])
        piv = joints[a]
        T = np.eye(4)
        T[:3, :3] = R
        T[:3, 3] = piv-R@piv
        M = T if padre is None else mats[padre] @ T
        mats[name] = M
    return mats


def _posar(v, w, mats):
    out = np.zeros_like(v)
    h = np.hstack([v, np.ones((len(v), 1))])
    for i, name in enumerate(NOMBRES):
        wi = w[:, i]
        if not wi.any():
            continue
        out += (h@mats[name].T)[:, :3]*wi[:, None]
    return out


def _zonas(v, w, joints, spec, cabeza_z):
    """Zona de color por vertice (en reposo)."""
    z = v[:, 2]
    zona = np.zeros(len(v), dtype=int)
    hueso = np.argmax(w, axis=1)
    bn = np.array(NOMBRES)[hueso]
    es = lambda *pref: np.array([b.startswith(pref) for b in bn])
    cadera = joints["pelvis"][2]+.06
    cuello = joints["neck"][2]-.02
    tron = es("pelvis", "pecho")
    zona[tron & (z > cadera)] = 2
    zona[tron & (z <= cadera)] = 3
    zona[es("muslo", "pierna")] = 3
    zona[es("pie_")] = 4
    zona[es("pierna") & (z < joints["l-ankle"][2]+.035)] = 4
    zona[es("cabeza", "cuello")] = 0
    zona[tron & (z > cuello) & (np.abs(v[:, 0]) < .09)] = 0
    zona[tron & (z > cuello) & (np.abs(v[:, 0]) >= .09)] = 2
    zona[es("cuello") & (np.abs(v[:, 0]) >= .08)] = 2
    # cuello: piel; cuello de ropa
    zona[es("cuello") & (z < cuello+.02)] = 2
    largas = spec.get("mangas", "larga") == "larga"
    for lado in "LR":
        ba = es(f"brazo_{lado}")
        an = es(f"antebrazo_{lado}")
        ma = es(f"mano_{lado}")
        zona[ba] = 7 if spec.get("mangas", "larga") != "sin" else 0
        zona[an] = 7 if largas else 0
        zona[ma] = 0
    # rodillas arriba: pantalon corto
    if spec.get("pantalon") == "corto":
        zona[es("pierna") & (z < joints["l-knee"][2])] = 0
    return zona


def _geom_texto(texto, alto):
    """Malla plana de un texto (frente -Y), centrada; devuelve (vertices, caras)."""
    curva = bpy.data.curves.new("txt_w24", "FONT")
    curva.body = str(texto)
    curva.align_x = curva.align_y = "CENTER"
    curva.extrude = .002
    ob = bpy.data.objects.new("txt_w24", curva)
    bpy.context.scene.collection.objects.link(ob)
    deps = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(deps)
    me = bpy.data.meshes.new_from_object(ev)
    pts = np.array([tuple(p.co) for p in me.vertices])
    caras = [tuple(p.vertices) for p in me.polygons]
    bpy.data.objects.remove(ob, do_unlink=True)
    bpy.data.curves.remove(curva)
    bpy.data.meshes.remove(me)
    h = max(pts[:, 1].max()-pts[:, 1].min(), 1e-6)
    pts = pts*(alto/h)
    # plano XY (cara +Z) -> XZ mirando a -Y
    out = np.stack([pts[:, 0], -pts[:, 2], pts[:, 1]], axis=1)
    return out, caras


def humano(spec, nombre="Humano"):
    """Construye la persona. Devuelve el objeto raiz; la malla es su hijo. Pie en z=0, frente -Y."""
    v0, faces, joints = cargar_base()
    spec = dict(spec)
    sexo = spec.get("sexo", "m")
    altura = float(spec.get("altura", 1.76))
    edad = spec.get("edad", "adulto")
    base_h = v0[:, 2].max()
    # proporciones por sexo / edad (sobre la malla neutra)
    v = v0.copy()
    zc = joints["spine-2"][2]
    if sexo == "f":
        sh = (v[:, 2] > joints["spine-3"][2]) & (v[:, 2] < joints["neck"][2]+.02)
        v[sh, 0] *= .90
        cd = (v[:, 2] > joints["pelvis"][2]-.12) & (v[:, 2] < joints["pelvis"][2]+.10)
        v[cd, 0] *= 1.06
        v[:, 1] *= .96
    else:
        sh = (v[:, 2] > joints["spine-3"][2]) & (v[:, 2] < joints["neck"][2]+.02)
        v[sh, 0] *= 1.10
        # cuerpo masculino: menos cadera y gluteo, torso mas recto
        zb = np.clip(1-np.abs(v[:, 2]-(joints["pelvis"][2]+.02))/.26, 0, 1)
        zb = zb*zb*(3-2*zb)
        tronco = (np.abs(v[:, 0]) < .24)
        y0 = -.05
        v[:, 1] = np.where(tronco, y0+(v[:, 1]-y0)*(1-.2*zb), v[:, 1])
        v[:, 0] = np.where(tronco, v[:, 0]*(1-.12*zb), v[:, 0])
    ancho = float(spec.get("complexion", 1.0))
    v[:, 0] *= ancho
    v[:, 1] *= ancho
    jt = {k: p.copy() for k, p in joints.items()}
    for k in jt:
        jt[k][0] *= ancho
        jt[k][1] *= ancho
    # pesos en reposo
    w = _pesos(v, jt, {})
    # ropa: grosor por zona
    zonas = _zonas(v, w, jt, spec, jt["head"][2])
    prendas_on = bool(spec.get("prendas"))
    if prendas_on and spec.get("mangas", "larga") == "corta":
        for lado in "LR":
            S, E = jt[f"{lado.lower()}-shoulder"], jt[f"{lado.lower()}-elbow"]
            tpar = ((v-S)@(E-S))/float((E-S)@(E-S))
            zonas[(w[:, NOMBRES.index(f"brazo_{lado}")] > .5) & (tpar > .56)] = 0
    grosor = np.zeros(len(v))
    t_ropa = {2: spec.get("grosor_torso", .016), 7: spec.get("grosor_torso", .016)*.85, 3: spec.get("grosor_piernas", .011), 4: .014}
    for zid, g in t_ropa.items():
        grosor[zonas == zid] = g
    # la ropa tapa el relieve del cuerpo (pecho, abdomen, gluteos): se suaviza la malla en esas zonas
    vs = _taubin(v, faces, len(v), spec.get("suavizado_iter", 70))
    k_t = spec.get("suavizado_torso", .9)
    v = np.where(np.isin(zonas, (2, 7))[:, None], v+(vs-v)*k_t, v)
    v = np.where((zonas == 3)[:, None], v+(vs-v)*.8, v)
    if sexo != "f":
        banda = np.clip(1-np.abs(v[:, 2]-(jt["spine-2"][2]+.04))/.16, 0, 1)
        banda = banda*banda*(3-2*banda)
        ypl = float(jt["spine-2"][1])-.05
        pull = np.isin(zonas, (2, 7)) & (v[:, 1] < ypl) & (np.abs(v[:, 0]) < .17)
        v[:, 1] = np.where(pull, v[:, 1]+(ypl+(v[:, 1]-ypl)*.2-v[:, 1])*banda, v[:, 1])
    n = _normales(v, faces)
    if spec.get("capucha"):
        zc0 = jt["neck"][2]
        t = np.clip((v[:, 2]-(zc0-.10))/.10, 0, 1)
        t = t*t*(3-2*t)
        cowl = .0*t*np.clip((v[:, 1]-(jt["head"][1]-.02))/.06, 0, 1)*(np.abs(v[:, 0]) < .15)
        grosor = grosor+np.where(np.isin(zonas, (2, 7)), cowl, 0)
    taper = np.clip((jt["neck"][2]+.01-v[:, 2])/.07, 0, 1)
    taper = np.where(np.isin(zonas, (2, 7)), taper, 1.0)
    taper = taper*taper*(3-2*taper)
    off = _suavizar((grosor*taper)[:, None]*n, faces, len(v), 4)
    # pliegues: ondas suaves a lo largo del cuerpo, solo en ropa (amplitud ~ grosor)
    pl = (np.sin(v[:, 2]*38+v[:, 0]*21+1.3)+.7*np.sin(v[:, 2]*17-v[:, 1]*29+.4)+.5*np.sin(v[:, 0]*46+v[:, 1]*33))
    amp = np.where(np.isin(zonas, (2, 7)), spec.get("pliegues", .0075), np.where(zonas == 3, .0045, 0.0))
    if not prendas_on:
        v = v+off+n*(pl*amp*taper)[:, None]
    # manos en los bolsillos: la mano se encoge dentro de la manga
    if isinstance(spec.get("pose"), str) and POSES.get(spec["pose"], {}).get("mano_adentro"):
        for lado in "LR":
            hm = w[:, NOMBRES.index(f"mano_{lado}")][:, None]
            piv = jt[f"{'l' if lado == 'L' else 'r'}-hand"]
            v = v+(piv-v)*hm*.78
    # el cuello de la capucha empuja los hombros
    shells_v, shells_f, shells_w, shells_z = [], [], [], []
    nv0 = len(v)
    def concha(sel_faces, grosor_m, zona_id, suavizar=2, extra=None, taper_z=None):
        idx = sorted({i for f in sel_faces for i in f})
        remap = {o: k for k, o in enumerate(idx)}
        base = len(v)+sum(len(a) for a in shells_v)
        nn = _normales(v, faces)
        g = np.full(len(idx), float(grosor_m))
        if taper_z is not None:
            t = np.clip((v[idx, 2]-taper_z[0])/(taper_z[1]-taper_z[0]), 0, 1)
            g = g*(t*t*(3-2*t))
        pts = v[idx]+nn[idx]*g[:, None]
        if extra is not None:
            pts = pts+extra(pts)
        shells_v.append(pts)
        shells_w.append(w[idx])
        shells_f.append([tuple(base+remap[i] for i in f) for f in sel_faces])
        shells_z.append(zona_id)
    cajas = []
    cen = np.array([v[list(f)].mean(axis=0) for f in faces])
    cabeza_c = jt["head"]
    ojo = jt["l-eye"] if "l-eye" in jt else jt["head"]+np.array([0, -.08, .1])
    hueso_cara = np.array(NOMBRES)[np.argmax(w, axis=1)]
    en_cabeza = np.array([all(hueso_cara[i] in ("cabeza",) for i in f) for f in faces])
    if spec.get("capucha"):
        # capucha: elipsoide hueco con abertura para la cara; cae sobre la nuca y los hombros
        cx, cy, cz = 0.0, float(jt["head"][1])+.028, float(jt["head"][2])+.07
        cajas.append((_capucha((cx, cy, cz), (.112, .132, .138), np.eye(len(HUESOS))[3]), 5))
    pelo = spec.get("pelo")
    if pelo and not spec.get("capucha"):
        linea = ojo[2]+.045 if pelo != "calvo" else 9
        sel = [f for f, c, ok in zip(faces, cen, en_cabeza) if ok and (c[2] > linea or (c[1] > ojo[1]+.075 and c[2] > ojo[2]-.07))]
        concha(sel, .008 if pelo in ("corto", "canoso", "calvo") else .012, 1)
        if pelo in ("largo", "rubio"):
            sel = [f for f, c in zip(faces, cen) if (hueso_cara[f[0]] in ("cabeza", "cuello", "pecho") and c[1] > ojo[1]+.07
                                                      and jt["neck"][2]-.20 < c[2] < ojo[2]+.02 and abs(c[0]) < .12)]
            concha(sel, .02, 1)
        if pelo == "moño":
            pass
    if spec.get("gorra"):
        sel = [f for f, c, ok in zip(faces, cen, en_cabeza) if ok and c[2] > ojo[2]+.05]
        concha(sel, .014, 5)
    info_p = {}
    if prendas_on:
        from prendas_humano import construir
        bn = np.array(NOMBRES)[np.argmax(w, axis=1)]
        piezas, quitar, info_p = construir(v, bn, jt, spec)
        for pts_p, caras_p, zid_p in piezas:
            cajas.append(((pts_p, caras_p, _pesos(pts_p, jt, {})), zid_p))
    textos = []
    if spec.get("texto"):
        zt = jt["spine-2"][2]+.05
        rv = info_p.get("torso", v)
        cerca = (np.abs(rv[:, 0]) < .07) & (np.abs(rv[:, 2]-zt) < .04) & (rv[:, 1] < jt["spine-2"][1])
        yf = float(rv[cerca, 1].min())-.004 if cerca.any() else -.12
        pts, tf = _geom_texto(spec["texto"], spec.get("texto_alto", .17))
        pts = pts+np.array([0, yf, zt])
        textos.append((pts, tf, np.tile(np.eye(len(HUESOS))[1], (len(pts), 1))))
    # figuras extra por caja (visera, mochila, moño) en piezas separadas
    if spec.get("gorra"):
        cajas.append((_caja((0, ojo[1]-.045, ojo[2]+.05), (.17, .12, .012), np.eye(len(HUESOS))[3], len(HUESOS)), 5))
    if spec.get("mochila"):
        zt = (jt["spine-1"][2]+jt["spine-3"][2])/2
        cajas.append((_caja((0, jt["spine-1"][1]+.19, zt), (.30, .13, .44), np.eye(len(HUESOS))[1], len(HUESOS)), 6))
    if spec.get("moño"):
        cajas.append((_caja((0, ojo[1]+.125, ojo[2]+.065), (.08, .08, .08), np.eye(len(HUESOS))[3], len(HUESOS)), 1))
    for pts_t, caras_t, w_t in textos:
        shells_v.append(pts_t)
        shells_w.append(w_t)
        base_t = len(v)+sum(len(a) for a in shells_v[:-1])
        shells_f.append([tuple(base_t+i for i in f) for f in caras_t])
        shells_z.append(8)
    # ensamblado
    allv = [v]+shells_v
    allw = [w]+shells_w
    allf = [list(faces)]+shells_f
    allz = [zonas]+[np.full(len(s), z) for s, z in zip(shells_v, shells_z)]
    if prendas_on:
        quitar_b = [int(np.bincount(zonas[list(f)]).argmax()) in quitar for f in faces]
        allf[0] = [f for f, q in zip(faces, quitar_b) if not q]
        cara_body = [int(np.bincount(zonas[list(f)]).argmax()) for f, q in zip(faces, quitar_b) if not q]
    else:
        cara_body = [int(np.bincount(zonas[list(f)]).argmax()) for f in faces]
    cara_zona = [cara_body]+[[z]*len(sf) for sf, z in zip(shells_f, shells_z)]
    for (pts, cf, cw), zid in cajas:
        base = sum(len(a) for a in allv)
        allv.append(pts)
        allw.append(cw)
        allf.append([tuple(base+i for i in f) for f in cf])
        cara_zona.append([zid]*len(cf))
        allz.append(np.full(len(pts), zid))
    V = np.vstack(allv)
    W = np.vstack(allw)
    F = [f for g in allf for f in g]
    FZ = [z for g in cara_zona for z in g]
    # escala final por altura (cabeza proporcionalmente mayor en ninos)
    esc = altura/ base_h
    if edad in ("nino", "bebe"):
        k = 1.0+(1.0-altura/1.76)*.22
        pv = jt["neck"]*1.0
        hb = W[:, NOMBRES.index("cabeza")]
        V = V+(V-pv)*(k-1)*hb[:, None]
    # posar
    pose = spec.get("pose", "relajado")
    mats = _ruta_mundo(None, jt, pose)
    Vp = _posar(V, W, mats)
    Vp = Vp*esc
    # pies a z=0 y centrado
    Vp[:, 2] -= Vp[:, 2].min()
    cx = (Vp[:, 0].min()+Vp[:, 0].max())/2
    cy = (Vp[:, 1].min()+Vp[:, 1].max())/2
    Vp[:, 0] -= cx
    Vp[:, 1] -= cy
    me = bpy.data.meshes.new(nombre+"_malla")
    me.from_pydata([tuple(p) for p in Vp], [], F)
    me.update()
    for p, z in zip(me.polygons, FZ):
        p.material_index = z
        p.use_smooth = True
    ob = bpy.data.objects.new(nombre, me)
    bpy.context.scene.collection.objects.link(ob)
    # materiales por zona
    from kit_thumb_mat import materiales_humano
    for m in materiales_humano(spec, nombre):
        me.materials.append(m)
    mod = ob.modifiers.new("Suave", "SUBSURF")
    mod.levels, mod.render_levels = 0, 1
    ob["spec"] = str(spec)
    return ob
