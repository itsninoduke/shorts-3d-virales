"""Escenas del 3d-animado (W25a). Funciones de escena para kit_3danim: fondo de foto con suelo que solo recibe sombra,
vasos de cuerpo entero, línea que se desenrolla y mide, campo cenital, vacío azul, ciudad→océano con nubes baratas y
Tierra con luces nocturnas. Unidades: metros. Todo se evalúa por cuadro (claves), sin simulación.

Las partes puras (sin bpy) se prueban en tests/test_3danim_escenas.py: `ramificar`, `longitud`, `puntos_en_longitud`,
`ruta_helice`, `textura_campo`.
"""
import json
import math
import os
import random
import tempfile
from pathlib import Path

try:
    import bpy
    from mathutils import Vector
except ImportError:                      # tests sin Blender
    bpy = None
    Vector = None

ROOT = Path(__file__).resolve().parents[1]
CACHE = Path(os.environ.get("W25_ASSETS") or ROOT / "recursos/assets-3d/cache")


def activo(nombre, *parts):
    """Ruta de un asset del cache W03 (ph-orlando_stadium, nasa-black-marble...). Falla con un mensaje claro."""
    p = CACHE.joinpath(nombre, *parts)
    if not p.exists():
        raise FileNotFoundError(f"Falta {p}: python3 setup/descargar_assets.py --id {nombre}")
    return p


# ============================================================ geometría pura
def longitud(pts):
    return sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))


def puntos_en_longitud(pts, s):
    """Punto de la polilínea a la longitud acumulada s (clamp a [0, total])."""
    s = max(0.0, min(s, longitud(pts)))
    acc = 0.0
    for a, b in zip(pts, pts[1:]):
        d = math.dist(a, b)
        if acc + d >= s and d > 0:
            t = (s - acc) / d
            return tuple(x + (y - x) * t for x, y in zip(a, b))
        acc += d
    return tuple(pts[-1])


def ruta_recta(a, b, n=2):
    return [tuple(x + (y - x) * i / (n - 1) for x, y in zip(a, b)) for i in range(n)]


def ruta_helice(radio, vueltas, lat0=-25.0, lat1=45.0, n=600):
    """Hélice inclinada sobre una esfera de `radio` (lat en grados): `vueltas` vueltas en longitud, de lat0 a lat1."""
    out = []
    for i in range(n + 1):
        u = i / n
        lon = u * vueltas * 2 * math.pi
        lat = math.radians(lat0 + (lat1 - lat0) * u)
        out.append((radio * math.cos(lat) * math.cos(lon), radio * math.cos(lat) * math.sin(lon), radio * math.sin(lat)))
    return out


def ruta_con_longitud(base, total):
    """Escala `base` (polilínea) a una longitud acumulada exacta `total` (para «longitud = valor pedido»)."""
    k = total / longitud(base)
    return [tuple(c * k for c in p) for p in base]


def ramificar(origen, direccion, largo, radio, nivel, rng, dentro=None, hijos=(2, 3), radio_min=0.0006, tramos=7):
    """Árbol vascular procedural. Devuelve [(puntos, radios)] listas de splines. Murray (exponente 3): r³ = r1³ + r2³.
    `dentro(p)->bool` mantiene las ramas en el cuerpo. Determinista con rng."""
    out = []
    p = tuple(origen)
    d = _norm(direccion)
    pts, rad = [p], [radio]
    paso = largo / tramos
    for i in range(tramos):
        d = _norm(tuple(c + rng.uniform(-.18, .18) for c in d))
        q = tuple(p[k] + d[k] * paso for k in range(3))
        if dentro is not None and not dentro(q):
            # se curva hacia el eje: no sale de la silueta
            d = _norm(tuple(.5 * d[k] + .5 * (-(q[k] - origen[k])) / (abs(q[k] - origen[k]) + 1e-6) * .2 for k in range(3)))
            q = tuple(p[k] + d[k] * paso * .6 for k in range(3))
        p = q
        pts.append(p)
        rad.append(radio * (1 - .35 * (i + 1) / tramos))
    out.append((pts, rad))
    if nivel > 0 and radio > radio_min:
        for _ in range(rng.randint(*hijos)):
            k = rng.randint(2, len(pts) - 1)
            r1 = rad[k] * rng.uniform(.5, .72)
            # dirección lateral aleatoria con sesgo hacia delante
            lat = _norm((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1)))
            nd = _norm(tuple(.55 * d[j] + .8 * lat[j] for j in range(3)))
            out.extend(ramificar(pts[k], nd, largo * rng.uniform(.42, .62), r1, nivel - 1, rng, dentro, hijos,
                                 radio_min, max(4, tramos - 1)))
    return out


def _norm(v):
    n = math.sqrt(sum(c * c for c in v)) or 1.0
    return tuple(c / n for c in v)


def textura_campo(path, ancho=3072, alto=1366):
    """Campo de fútbol americano (120 yd x 53,3 yd): franjas de corte, líneas cada 5 yd, marcas de yarda en bandas laterales
    y centrales, números 10-50 (ambos sentidos) con su flecha, zonas de anotación y bordes. Eje largo = x de la imagen."""
    from PIL import Image, ImageDraw, ImageFont
    im = Image.new("RGB", (ancho, alto), (78, 140, 76))
    d = ImageDraw.Draw(im)
    yd = ancho / 120.0
    ancho_lin = max(3, int(ancho / 600))
    for i in range(24):                       # franjas de corte cada 5 yd
        x0 = i * 5 * yd
        c = (92, 158, 88) if i % 2 == 0 else (78, 140, 76)
        d.rectangle([x0, 0, x0 + 5 * yd, alto], fill=c)
    zonas = ((0, (28, 62, 118)), (110, (110, 30, 36)))
    for x0y, col in zonas:                     # zonas de anotación (10 yd)
        d.rectangle([x0y * yd, 0, (x0y + 10) * yd, alto], fill=col)
    blanco = (238, 240, 234)
    for k in range(21):                        # líneas cada 5 yd entre 10 y 110
        x = (10 + k * 5) * yd
        d.line([x, 0, x, alto], fill=blanco, width=ancho_lin)
    d.line([0, 3, ancho, 3], fill=blanco, width=ancho_lin * 2)
    d.line([0, alto - 4, ancho, alto - 4], fill=blanco, width=ancho_lin * 2)
    d.line([2, 0, 2, alto], fill=blanco, width=ancho_lin * 2)
    d.line([ancho - 3, 0, ancho - 3, alto], fill=blanco, width=ancho_lin * 2)
    marca = max(2, ancho_lin - 1)
    for k in range(10 * 1, 111):               # una marca por yarda: bordes y dos hileras centrales
        x = k * yd
        for y0, y1 in ((0, alto * .035), (alto - alto * .035, alto)):
            d.line([x, y0, x, y1], fill=blanco, width=marca)
        for y in (alto * .405, alto * .595):
            d.line([x, y - alto * .012, x, y + alto * .012], fill=blanco, width=marca)
    try:
        ttfs = sorted((ROOT / "recursos/fonts").rglob("Anton*.ttf")) or sorted((ROOT / "recursos/fonts").rglob("*.ttf"))
        fuente = ImageFont.truetype(str(ttfs[0]), int(alto * .1))
    except (IndexError, OSError):
        fuente = ImageFont.load_default()
    nums = [10, 20, 30, 40, 50, 40, 30, 20, 10]
    for i, n_ in enumerate(nums):
        x = (20 + i * 10) * yd
        for y, rot in ((alto * .165, 0), (alto * .835, 180)):
            txt = Image.new("RGBA", (int(alto * .26), int(alto * .12)), (0, 0, 0, 0))
            dd = ImageDraw.Draw(txt)
            bb = dd.textbbox((0, 0), str(n_), font=fuente)
            dd.text(((txt.width - (bb[2] - bb[0])) / 2 - bb[0], (txt.height - (bb[3] - bb[1])) / 2 - bb[1]), str(n_),
                    font=fuente, fill=blanco)
            txt = txt.rotate(rot, expand=True)
            im.paste(txt, (int(x - txt.width / 2), int(y - txt.height / 2)), txt)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    im.save(path)
    return Path(path)


# ============================================================ materiales y utilidades Blender
def _mat(nombre, color, rough=.5, emis=0.0, emis_color=None, metal=0.0, coat=0.0, coat_rough=.2):
    m = bpy.data.materials.new(nombre)
    m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if coat and "Coat Weight" in b.inputs:
        b.inputs["Coat Weight"].default_value = coat
        b.inputs["Coat Roughness"].default_value = coat_rough
    if emis:
        b.inputs["Emission Color"].default_value = (*(emis_color or color), 1)
        b.inputs["Emission Strength"].default_value = emis
    return m


def mat_arteria():
    return _mat("Arteria", (.20, .004, .008), .42, coat=.18, coat_rough=.25)


def mat_vena():
    return _mat("Vena", (.10, .004, .018), .45, coat=.15, coat_rough=.25)


def mat_linea():
    return _mat("Linea_roja", (.55, .012, .02), .3, emis=.10, emis_color=(.9, .03, .04), coat=.15, coat_rough=.35)


def _curva_multi(nombre, splines, mat, bevel=1.0, res=3):
    """Un solo objeto curva con muchos splines POLY; `radio` por punto (bevel_depth=1 → radio en metros)."""
    data = bpy.data.curves.new(nombre, "CURVE")
    data.dimensions = "3D"
    data.resolution_u = 2
    data.bevel_depth, data.bevel_resolution = bevel, res
    data.use_fill_caps = True
    for atr in ("bevel_factor_mapping_start", "bevel_factor_mapping_end"):
        if hasattr(data, atr):
            setattr(data, atr, "SPLINE")      # el dibujo avanza por longitud, no por número de puntos
    for pts, rad in splines:
        sp = data.splines.new("POLY")
        sp.points.add(len(pts) - 1)
        for p, co, r in zip(sp.points, pts, rad):
            p.co = (co[0], co[1], co[2], 1)
            p.radius = r
    obj = bpy.data.objects.new(nombre, data)
    bpy.context.scene.collection.objects.link(obj)
    data.materials.append(mat)
    return obj


def clave_valor(owner, prop, valor, frame):
    setattr(owner, prop, valor)
    owner.keyframe_insert(prop, frame=frame)


def lineal_todo(owner):
    act = owner.animation_data.action if getattr(owner, "animation_data", None) else None
    if not act:
        return
    curves = list(getattr(act, "fcurves", []))
    for layer in getattr(act, "layers", []):
        for strip in layer.strips:
            for bag in getattr(strip, "channelbags", []):
                curves.extend(bag.fcurves)
    for c in curves:
        for k in c.keyframe_points:
            k.interpolation = "LINEAR"


def _suave(owner):
    act = owner.animation_data.action if getattr(owner, "animation_data", None) else None
    if not act:
        return
    curves = list(getattr(act, "fcurves", []))
    for layer in getattr(act, "layers", []):
        for strip in layer.strips:
            for bag in getattr(strip, "channelbags", []):
                curves.extend(bag.fcurves)
    for c in curves:
        for k in c.keyframe_points:
            k.interpolation = "BEZIER"
            k.handle_left_type = k.handle_right_type = "AUTO_CLAMPED"


# ============================================================ mundo: foto, vacío azul, estrellas
def mundo_foto(hdri, rot_z=0.0, fuerza=1.0):
    """Foto/HDRI de fondo visible a cámara y como iluminación. Combínalo con suelo_sombra()."""
    w = bpy.data.worlds.new("Foto")
    w.use_nodes = True
    n, l = w.node_tree.nodes, w.node_tree.links
    env = n.new("ShaderNodeTexEnvironment")
    env.image = bpy.data.images.load(str(hdri), check_existing=True)
    maprot = n.new("ShaderNodeMapping")
    maprot.inputs["Rotation"].default_value = (0, 0, rot_z)
    co = n.new("ShaderNodeTexCoord")
    l.new(co.outputs["Generated"], maprot.inputs["Vector"])
    l.new(maprot.outputs["Vector"], env.inputs["Vector"])
    bg = n.get("Background")
    bg.inputs["Strength"].default_value = fuerza
    l.new(env.outputs["Color"], bg.inputs["Color"])
    bpy.context.scene.world = w
    return w


def suelo_sombra(tam=400, z=0.0):
    """Plano que solo recibe sombra (shadow catcher): deja ver la foto del campo y pone la sombra del personaje encima."""
    bpy.ops.mesh.primitive_plane_add(size=tam, location=(0, 0, z))
    o = bpy.context.object
    o.name = "Suelo_sombra"
    o.is_shadow_catcher = True
    return o


def vacio_azul(arriba=(107, 174, 218), abajo=(141, 199, 230), fuerza=1.0, rayos_luz=0.25):
    """Degradado azul de calco (107,174,218)→(141,199,230), sin suelo. Visible a cámara; ilumina poco y neutro."""
    w = bpy.data.worlds.new("Vacio_azul")
    w.use_nodes = True
    n, l = w.node_tree.nodes, w.node_tree.links
    co = n.new("ShaderNodeTexCoord")
    sep = n.new("ShaderNodeSeparateXYZ")
    rampa = n.new("ShaderNodeValToRGB")
    # rampa por altura de la dirección de vista (Window-like en mundo = dirección): abajo claro, arriba más saturado
    l.new(co.outputs["Generated"], sep.inputs["Vector"])
    maprange = n.new("ShaderNodeMapRange")
    maprange.inputs["From Min"].default_value = -.5
    maprange.inputs["From Max"].default_value = .5
    l.new(sep.outputs["Z"], maprange.inputs["Value"])
    l.new(maprange.outputs["Result"], rampa.inputs["Fac"])
    lin = lambda c: tuple((x / 255) ** 2.2 for x in c)
    rampa.color_ramp.elements[0].color = (*lin(abajo), 1)
    rampa.color_ramp.elements[1].color = (*lin(arriba), 1)
    cam = n.new("ShaderNodeLightPath")
    bgcam = n.new("ShaderNodeBackground")
    bgcam.inputs["Strength"].default_value = fuerza
    bgluz = n.new("ShaderNodeBackground")
    bgluz.inputs["Strength"].default_value = rayos_luz
    bgluz.inputs["Color"].default_value = (.72, .88, 1, 1)
    mix = n.new("ShaderNodeMixShader")
    l.new(rampa.outputs["Color"], bgcam.inputs["Color"])
    l.new(cam.outputs["Is Camera Ray"], mix.inputs["Fac"])
    l.new(bgluz.outputs["Background"], mix.inputs[1])
    l.new(bgcam.outputs["Background"], mix.inputs[2])
    sal = n.get("World Output")
    l.new(mix.outputs["Shader"], sal.inputs["Surface"])
    bpy.context.scene.world = w
    return w


def luces_estudio(centro=(0, 0, 1.0), dist=4.0, escala=1.0):
    """Clave, relleno y contra relativos al punto (relación 3:1); luces de área creadas una vez."""
    cfg = [("Clave", (-1.0, .85, -.45), 7, .16, (1, .95, .9)),      # (der, arriba, adelante)
           ("Relleno", (1.4, .2, -.8), 12 * .55, 1.6, (.78, .88, 1)),
           ("Contra", (.6, .8, 1.3), 30, .5, (1, .9, .8))]
    out = []
    for nombre, (dx, dz, dy), energia, tam, color in cfg:
        d = Vector((dx, dy, dz)).normalized() * dist
        li = bpy.data.lights.new(nombre, "AREA")
        li.energy, li.size, li.color = energia * dist ** 2 * 18 * escala, tam * dist, color
        li.use_shadow = True
        o = bpy.data.objects.new(nombre, li)
        bpy.context.scene.collection.objects.link(o)
        o.location = Vector(centro) + d
        o.rotation_euler = (Vector(centro) - o.location).to_track_quat("-Z", "Y").to_euler()
        o.visible_camera = False
        out.append(o)
    return out


# ============================================================ línea que se desenrolla y mide
def linea_medida(pts, radio=.04, valor=None, nombre="Linea"):
    """Tubo rojo a lo largo de `pts`. Si `valor` (m): la longitud acumulada tiene que ser ese valor (±0,5 %) o se escala.
    Devuelve (obj, longitud_total). Anima con dibujar_linea()."""
    total = longitud(pts)
    if valor is not None and abs(total - valor) / valor > .005:
        pts = ruta_con_longitud(pts, valor)
        total = longitud(pts)
    obj = _curva_multi(nombre, [(pts, [radio] * len(pts))], mat_linea(), res=3)
    obj["longitud_m"] = total
    return obj, total


def dibujar_linea(obj, f0, f1, desde=0.0, hasta=1.0, f_ini_extremo=None, f_fin_extremo=None):
    """La línea se dibuja (bevel_factor_end desde→hasta entre f0 y f1); opcionalmente se retira por el inicio."""
    d = obj.data
    clave_valor(d, "bevel_factor_end", desde, f0)
    clave_valor(d, "bevel_factor_end", hasta, f1)
    if f_ini_extremo is not None:
        clave_valor(d, "bevel_factor_start", 0.0, f_ini_extremo)
        clave_valor(d, "bevel_factor_start", 1.0, f_fin_extremo)
    lineal_todo(d)


# ============================================================ vasos de cuerpo entero
def _juntas_por_defecto(h):
    """Esqueleto mínimo (m) para un cuerpo de pie, pies en z=0; x = derecha del personaje, frente = -Y."""
    z = lambda k: h * k
    return {"head": (0, 0, z(.94)), "neck": (0, 0, z(.85)), "chest": (0, 0, z(.72)), "pelvis": (0, 0, z(.52)),
            "l-shoulder": (.19, 0, z(.82)), "l-elbow": (.30, 0, z(.62)), "l-wrist": (.34, 0, z(.47)), "l-hand": (.35, 0, z(.42)),
            "r-shoulder": (-.19, 0, z(.82)), "r-elbow": (-.30, 0, z(.62)), "r-wrist": (-.34, 0, z(.47)), "r-hand": (-.35, 0, z(.42)),
            "l-hip": (.09, 0, z(.52)), "l-knee": (.10, 0, z(.28)), "l-ankle": (.10, 0, z(.04)), "l-foot": (.10, -.12, z(.01)),
            "r-hip": (-.09, 0, z(.52)), "r-knee": (-.10, 0, z(.28)), "r-ankle": (-.10, 0, z(.04)), "r-foot": (-.10, -.12, z(.01))}


def _alias_juntas(j, h):
    base = _juntas_por_defecto(h)
    mapa = {"l-hip": ("l-upperleg01",), "l-knee": ("l-lowerleg01",), "l-ankle": ("l-foot",), "r-hip": ("r-upperleg01",),
            "r-knee": ("r-lowerleg01",), "r-ankle": ("r-foot",), "l-shoulder": ("l-upperarm01",), "l-elbow": ("l-lowerarm01",),
            "l-wrist": ("l-wrist",), "r-shoulder": ("r-upperarm01",), "r-elbow": ("r-lowerarm01",), "r-wrist": ("r-wrist",),
            "neck": ("neck01",), "head": ("head",), "pelvis": ("pelvis",), "chest": ("spine-3",)}
    for k, alts in mapa.items():
        for a in (k,) + alts:
            if a in (j or {}):
                base[k] = tuple(float(c) for c in j[a])
                break
    return base


def red_vascular(h=1.76, juntas=None, semilla=31, nivel=3, densidad=1.0):
    """Árbol arterial + venoso de cuerpo entero siguiendo las juntas. Devuelve (arterias, venas): listas de (pts, radios)."""
    rng = random.Random(semilla)
    J = _alias_juntas(juntas, h)
    arterias, venas = [], []

    def troncal(ruta, r0, r1, lateral):
        # dos tubos paralelos (arteria y vena) a lo largo de la ruta
        n = 8
        pts = []
        for i in range(n + 1):
            pts.append(puntos_en_longitud(ruta, longitud(ruta) * i / n))
        for off, destino, k in ((.0, arterias, 1.0), (lateral, venas, .8)):
            p2 = [(p[0] + off, p[1] + off * .3, p[2]) for p in pts]
            destino.append((p2, [(r0 + (r1 - r0) * i / n) * k for i in range(n + 1)]))
        return pts

    def dentro_cuerpo(c):
        def f(p):
            return math.dist((p[0], p[1] * 1.6, 0), (c[0], c[1] * 1.6, 0)) < c[3] and 0 <= p[2] <= h * .97
        return f

    rutas = [
        ([J["chest"], J["neck"], J["head"]], .010, .004, .012, (0, 0, 0, .11)),
        ([J["pelvis"], J["l-hip"], J["l-knee"], J["l-ankle"], J["l-foot"]], .008, .0025, .012, (.10, 0, 0, .10)),
        ([J["pelvis"], J["r-hip"], J["r-knee"], J["r-ankle"], J["r-foot"]], .008, .0025, -.012, (-.10, 0, 0, .10)),
        ([J["chest"], J["l-shoulder"], J["l-elbow"], J["l-wrist"], J["l-hand"]], .007, .002, .010, (.30, 0, 0, .09)),
        ([J["chest"], J["r-shoulder"], J["r-elbow"], J["r-wrist"], J["r-hand"]], .007, .002, -.010, (-.30, 0, 0, .09)),
        ([J["pelvis"], J["chest"]], .012, .008, .014, (0, 0, 0, .20)),
    ]
    for ruta, r0, r1, lat, cuerpo in rutas:
        pts = troncal(ruta, r0, r1, lat)
        dentro = dentro_cuerpo(cuerpo)
        ncol = int(len(pts) * 2 * densidad)
        for _ in range(ncol):
            i = rng.randint(1, len(pts) - 2)
            lado = rng.choice((-1, 1))
            nd = (lado * rng.uniform(.4, 1), rng.uniform(-.6, .6), rng.uniform(-.3, .3))
            largo = rng.uniform(.05, .16)
            r = (r0 + (r1 - r0) * i / len(pts)) * rng.uniform(.35, .55)
            for destino, k in ((arterias, 1.0), (venas, .8)):
                destino.extend(ramificar(pts[i], nd, largo, r * k, nivel, rng, dentro, radio_min=.0004))
    return arterias, venas


def vasos_cuerpo(h=1.76, juntas=None, semilla=31, nivel=3, posicion=(0, 0, 0), densidad=3.5):
    """Los vasos de cuerpo entero como dos objetos (arterias rojas, venas granate) bajo un vacío raíz.
    El raíz se mueve/gira para «extraer» (animar_extraccion). Devuelve (raiz, [obj_art, obj_ven], n_splines, long_total_m)."""
    art, ven = red_vascular(h, juntas, semilla, nivel, densidad)
    raiz = bpy.data.objects.new("Vasos_raiz", None)
    bpy.context.scene.collection.objects.link(raiz)
    raiz.location = posicion
    objs = []
    for nombre, sp, mat in (("Arterias", art, mat_arteria()), ("Venas", ven, mat_vena())):
        o = _curva_multi(nombre, sp, mat, res=2)
        o.parent = raiz
        objs.append(o)
    total = sum(longitud(p) for p, _ in art + ven)
    raiz["longitud_total_m"] = total
    return raiz, objs, len(art) + len(ven), total


def crecer_vasos(objs, f0, f1, desde=0.0, hasta=1.0):
    for o in objs:
        clave_valor(o.data, "bevel_factor_end", desde, f0)
        clave_valor(o.data, "bevel_factor_end", hasta, f1)
        lineal_todo(o.data)


def retirar_vasos(objs, f0, f1):
    """Los vasos se deshacen por el inicio de cada rama (bevel_factor_start 0→1)."""
    for o in objs:
        clave_valor(o.data, "bevel_factor_start", 0.0, f0)
        clave_valor(o.data, "bevel_factor_start", .999, f1)
        lineal_todo(o.data)


def animar_extraccion(raiz, f0, f1, destino, giro_z=0.0):
    """La figura de vasos sale del cuerpo y queda flotando en `destino` (x,y,z) con un giro suave."""
    inicio = tuple(raiz.location)
    clave_valor(raiz, "location", inicio, f0)
    clave_valor(raiz, "location", destino, f1)
    clave_valor(raiz, "rotation_euler", (0, 0, 0), f0)
    clave_valor(raiz, "rotation_euler", (0, 0, giro_z), f1)
    _suave(raiz)


# ============================================================ campo cenital y tarjeta
def campo_cenital(dir_tex, z=0.0, borde=.3, escala=1.0):
    """Campo de fútbol americano visto como tarjeta (caja delgada con textura de líneas y números de yardas)."""
    tex = Path(dir_tex) / "campo_fa.png"
    if not tex.is_file():
        tex = textura_campo(tex)      # necesita Pillow (fuera de Blender): genera el PNG antes con textura_campo()
    w, h = 109.7 * escala, 48.8 * escala
    m = bpy.data.materials.new("Campo_FA")
    m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    t = m.node_tree.nodes.new("ShaderNodeTexImage")
    t.image = bpy.data.images.load(str(tex), check_existing=True)
    m.node_tree.links.new(t.outputs["Color"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = .92
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, z - borde / 2))
    o = bpy.context.object
    o.name = "Campo_tarjeta"
    o.scale = (w, h, borde)
    bpy.ops.object.transform_apply(scale=True)
    o.data.materials.append(m)
    uv = o.data.uv_layers.active
    # UV: la cara superior (normal +Z) cubre la textura completa
    for poly in o.data.polygons:
        if poly.normal.z > .9:
            xs = [o.data.vertices[i].co.x for i in poly.vertices]
            ys = [o.data.vertices[i].co.y for i in poly.vertices]
            for li, vi in zip(poly.loop_indices, poly.vertices):
                co = o.data.vertices[vi].co
                uv.data[li].uv = ((co.x + w / 2) / w, (co.y + h / 2) / h)
    return o


# ============================================================ vuelo: ciudad → llanura → costa → océano con nubes
def _caja_mesh(bm, c, s):
    import bmesh
    g = bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=s, verts=g["verts"])
    bmesh.ops.translate(bm, vec=c, verts=g["verts"])


def terreno_vuelo(semilla=31, largo_ciudad=520.0, largo_llanura=700.0, ancho=700.0, ejes_y=True):
    """Terreno a lo largo de +Y: ciudad de bloques beige/gris (0..largo_ciudad), llanura seca con casitas, costa y mar.
    Una sola malla por categoría (barato). Devuelve dict de objetos y la polilínea de la «calle» (ruta de la línea)."""
    import bmesh
    rng = random.Random(semilla)
    y_ciudad, y_llanura = largo_ciudad, largo_ciudad + largo_llanura
    y_costa = y_llanura + 90.0
    objs = {}
    # suelo seco (ciudad + llanura) y arena
    bpy.ops.mesh.primitive_plane_add(size=1, location=(0, (y_costa) / 2 - 150, -.5))
    s = bpy.context.object
    s.scale = (ancho * 3, y_costa + 300, 1)
    s.name = "Suelo_seco"
    s.data.materials.append(_mat("Tierra_seca", (.42, .36, .26), .95))
    objs["suelo"] = s
    # ciudad
    bm = bmesh.new()
    cal = 16.0
    paso = 34.0
    nx = int(ancho / paso)
    for ix in range(-nx // 2, nx // 2 + 1):
        for iy in range(int(largo_ciudad / paso) + 2):
            if abs(ix) < 1 and iy >= 0:          # avenida central libre para la línea
                continue
            cx, cy = ix * paso, iy * paso
            # altura: más altas hacia el centro
            cerca = max(0, 1 - abs(ix) / (nx / 2))
            for sub in range(rng.randint(2, 4)):
                w_, d_ = rng.uniform(12, 24), rng.uniform(12, 24)
                hgt = rng.uniform(8, 20) * (1 + 2.2 * cerca * rng.random()) * (1.7 if rng.random() < .12 else 1)
                px, py = cx + rng.uniform(-8, 8), cy + rng.uniform(-8, 8)
                _caja_mesh(bm, (px, py, hgt / 2), (w_, d_, hgt))
    me = bpy.data.meshes.new("Ciudad")
    bm.to_mesh(me)
    bm.free()
    ciudad = bpy.data.objects.new("Ciudad", me)
    bpy.context.scene.collection.objects.link(ciudad)
    cm = _mat("Fachada", (.58, .52, .42), .72)
    n = cm.node_tree.nodes
    ruido = n.new("ShaderNodeTexBrick")
    ruido.inputs["Scale"].default_value = 1.2
    ruido.inputs["Color1"].default_value = (.62, .56, .46, 1)
    ruido.inputs["Color2"].default_value = (.48, .46, .44, 1)
    ruido.inputs["Mortar"].default_value = (.35, .34, .33, 1)
    co = n.new("ShaderNodeTexCoord")
    cm.node_tree.links.new(co.outputs["Object"], ruido.inputs["Vector"])
    cm.node_tree.links.new(ruido.outputs["Color"], n.get("Principled BSDF").inputs["Base Color"])
    me.materials.append(cm)
    objs["ciudad"] = ciudad
    # casitas de la llanura
    bm = bmesh.new()
    for _ in range(260):
        px, py = rng.uniform(-ancho, ancho), rng.uniform(y_ciudad + 40, y_llanura)
        if abs(px) < 14:
            continue
        w_, d_, h_ = rng.uniform(5, 9), rng.uniform(5, 9), rng.uniform(3, 4.5)
        _caja_mesh(bm, (px, py, h_ / 2), (w_, d_, h_))
    me2 = bpy.data.meshes.new("Casitas")
    bm.to_mesh(me2)
    bm.free()
    casitas = bpy.data.objects.new("Casitas", me2)
    bpy.context.scene.collection.objects.link(casitas)
    me2.materials.append(_mat("Casa", (.78, .74, .66), .8))
    objs["casitas"] = casitas
    # arena y océano
    bpy.ops.mesh.primitive_plane_add(size=1, location=(0, y_costa + 20, -.45))
    a = bpy.context.object
    a.scale = (ancho * 3, 60, 1)
    a.name = "Arena"
    a.data.materials.append(_mat("Arena", (.72, .64, .48), .9))
    bpy.ops.mesh.primitive_plane_add(size=1, location=(0, y_costa + 3000, -.8))
    mar = bpy.context.object
    mar.name = "Oceano"
    mar.scale = (ancho * 40, 6000, 1)
    mm = _mat("Oceano", (.006, .045, .085), .22)
    b = mm.node_tree.nodes.get("Principled BSDF")
    b.inputs["IOR"].default_value = 1.333
    nz = mm.node_tree.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = .8
    bump = mm.node_tree.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = .6
    mm.node_tree.links.new(nz.outputs["Fac"], bump.inputs["Height"])
    mm.node_tree.links.new(bump.outputs["Normal"], b.inputs["Normal"])
    mar.data.materials.append(mm)
    objs["oceano"] = mar
    ruta = [(0, -80.0, 4.0), (0, y_ciudad * .35, 4.0), (0, y_ciudad, 4.0), (0, y_llanura, 3.0),
            (0, y_costa + 120, 6.0), (0, y_costa + 800, 30.0), (0, y_costa + 2200, 95.0)]
    return objs, ruta


def nubes_baratas(centros, escala=40.0, semilla=7):
    """Cúmulos baratos: cubos con volumen (elipsoide + ruido), pocos y grandes. Devuelve la lista de objetos."""
    rng = random.Random(semilla)
    m = bpy.data.materials.new("Nube")
    m.use_nodes = True
    n, l = m.node_tree.nodes, m.node_tree.links
    for x in list(n):
        if x.type not in ("OUTPUT_MATERIAL",):
            n.remove(x)
    vol = n.new("ShaderNodeVolumePrincipled")
    vol.inputs["Color"].default_value = (.9, .94, 1, 1)
    vol.inputs["Anisotropy"].default_value = .45
    co = n.new("ShaderNodeTexCoord")
    ruido = n.new("ShaderNodeTexNoise")
    ruido.inputs["Scale"].default_value = 1.7
    ruido.inputs["Detail"].default_value = 9
    l.new(co.outputs["Object"], ruido.inputs["Vector"])
    # esfera suave: 1 − distancia al centro
    sep = n.new("ShaderNodeVectorMath")
    sep.operation = "LENGTH"
    l.new(co.outputs["Object"], sep.inputs[0])
    inv = n.new("ShaderNodeMath")
    inv.operation = "SUBTRACT"
    inv.inputs[0].default_value = 1.0
    l.new(sep.outputs["Value"], inv.inputs[1])
    mult = n.new("ShaderNodeMath")
    mult.operation = "MULTIPLY"
    l.new(inv.outputs["Value"], mult.inputs[0])
    l.new(ruido.outputs["Fac"], mult.inputs[1])
    dens = n.new("ShaderNodeMath")
    dens.operation = "MULTIPLY"
    dens.inputs[1].default_value = .2
    dens.use_clamp = True
    l.new(mult.outputs["Value"], dens.inputs[0])
    l.new(dens.outputs["Value"], vol.inputs["Density"])
    l.new(vol.outputs["Volume"], n.get("Material Output").inputs["Volume"])
    out = []
    for c in centros:
        bpy.ops.mesh.primitive_cube_add(size=2, location=c)
        o = bpy.context.object
        o.name = "Nube"
        k = escala * rng.uniform(.7, 1.4)
        o.scale = (k * 1.4, k, k * .8)
        o.data.materials.append(m)
        o.visible_shadow = False
        out.append(o)
    return out


# ============================================================ Tierra con luces nocturnas
def tierra_noche(radio=1.0, sol_dir=(.5, .85, .2), rot_cuadros=(1, 900), grados=22.0, estrellas=True):
    """Esfera con mapa diurno NASA, luces de ciudades en el lado oscuro, atmósfera de volumen y fondo estelar.
    Gira `grados` en rot_cuadros. Devuelve (planeta, sol)."""
    dia, noche = activo("nasa-blue-marble", "tierra_dia.jpg"), activo("nasa-black-marble", "tierra_noche.jpg")
    bpy.ops.mesh.primitive_uv_sphere_add(segments=128, ring_count=64, radius=radio)
    p = bpy.context.object
    p.name = "Tierra"
    for poly in p.data.polygons:
        poly.use_smooth = True
    m = bpy.data.materials.new("Tierra")
    m.use_nodes = True
    n, l = m.node_tree.nodes, m.node_tree.links
    b = n.get("Principled BSDF")
    td, tn = n.new("ShaderNodeTexImage"), n.new("ShaderNodeTexImage")
    td.image = bpy.data.images.load(str(dia), check_existing=True)
    tn.image = bpy.data.images.load(str(noche), check_existing=True)
    l.new(td.outputs["Color"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = .55
    # máscara del lado oscuro: normal del mundo · dirección al sol → luces solo donde < 0
    geo = n.new("ShaderNodeNewGeometry")
    dot = n.new("ShaderNodeVectorMath")
    dot.operation = "DOT_PRODUCT"
    dot.inputs[1].default_value = tuple(c / (math.sqrt(sum(x * x for x in sol_dir))) for c in sol_dir)
    l.new(geo.outputs["Normal"], dot.inputs[0])
    mr = n.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value = .12
    mr.inputs["From Max"].default_value = -.18
    l.new(dot.outputs["Value"], mr.inputs["Value"])
    mr.clamp = True
    mulm = n.new("ShaderNodeMath")
    mulm.operation = "MULTIPLY"
    l.new(mr.outputs["Result"], mulm.inputs[0])
    l.new(tn.outputs["Color"], n.new("ShaderNodeRGBToBW").inputs["Color"])
    bw = [x for x in n if x.type == "RGBTOBW"][-1]
    l.new(bw.outputs["Val"], mulm.inputs[1])
    emc = n.new("ShaderNodeMix")
    emc.data_type = "RGBA"
    emc.inputs[7].default_value = (1.0, .78, .42, 1)
    emc.inputs[6].default_value = (0, 0, 0, 1)
    l.new(mulm.outputs["Value"], emc.inputs["Factor"])
    l.new(emc.outputs["Result"], b.inputs["Emission Color"])
    b.inputs["Emission Strength"].default_value = 6.0
    p.data.materials.append(m)
    f0, f1 = rot_cuadros
    clave_valor(p, "rotation_euler", (0, 0, 0), f0)
    clave_valor(p, "rotation_euler", (0, 0, math.radians(grados)), f1)
    lineal_todo(p)
    sol = bpy.data.lights.new("Sol", "SUN")
    sol.energy, sol.angle = 5.0, .01
    so = bpy.data.objects.new("Sol", sol)
    bpy.context.scene.collection.objects.link(so)
    d = Vector(sol_dir).normalized()
    so.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
    # atmósfera de volumen (no un anillo): esfera 1,035 con densidad azul
    bpy.ops.mesh.primitive_uv_sphere_add(segments=64, ring_count=32, radius=radio * 1.035)
    a = bpy.context.object
    a.name = "Atmosfera"
    a.visible_shadow = False
    am = bpy.data.materials.new("Atmosfera")
    am.use_nodes = True
    an = am.node_tree.nodes
    for x in list(an):
        if x.type != "OUTPUT_MATERIAL":
            an.remove(x)
    v = an.new("ShaderNodeVolumeScatter")
    v.inputs["Color"].default_value = (.35, .6, 1, 1)
    v.inputs["Density"].default_value = 1.6 / max(radio, 1e-3) * .09
    am.node_tree.links.new(v.outputs["Volume"], an.get("Material Output").inputs["Volume"])
    a.data.materials.append(am)
    if estrellas:
        fondo_estelar(.6)
    return p, so


def fondo_estelar(fuerza=.6):
    """Mapa estelar NASA × fuerza, solo para rayos de cámara; iluminación negra."""
    w = bpy.data.worlds.new("Espacio")
    w.use_nodes = True
    n, l = w.node_tree.nodes, w.node_tree.links
    env = n.new("ShaderNodeTexEnvironment")
    env.image = bpy.data.images.load(str(activo("nasa-deep-star-map", "estrellas_4k.exr")), check_existing=True)
    bgc = n.new("ShaderNodeBackground")
    bgc.inputs["Strength"].default_value = fuerza
    l.new(env.outputs["Color"], bgc.inputs["Color"])
    negro = n.new("ShaderNodeBackground")
    negro.inputs["Color"].default_value = (0, 0, 0, 1)
    lp = n.new("ShaderNodeLightPath")
    mix = n.new("ShaderNodeMixShader")
    l.new(lp.outputs["Is Camera Ray"], mix.inputs["Fac"])
    l.new(negro.outputs["Background"], mix.inputs[1])
    l.new(bgc.outputs["Background"], mix.inputs[2])
    l.new(mix.outputs["Shader"], n.get("World Output").inputs["Surface"])
    bpy.context.scene.world = w
    return w


# ============================================================ hombre, rayos X y huesos
def hombre(altura=1.78, marca="TU MARCA", camiseta="#1E4A8C", jean="#2B3140"):
    """El hombre de pie, cuerpo entero (kit_humano, malla CC0 MakeHuman), camiseta azul con la marca del alumno."""
    import kit_humano as H
    spec = {"sexo": "m", "altura": altura, "pose": "relajado", "modo": "real", "prendas": True, "mangas": "larga",
            "torso": camiseta, "piernas": jean, "zapatos": "#8A8D92", "pelo": "corto"}
    # DEUDA: la marca del alumno en el pecho (kit_humano la deja flotando a este tamaño): va como textura en W25c
    h = H.humano(spec, "Hombre")
    try:
        _, _, juntas = H.cargar_base()
    except Exception:
        juntas = None
    return h, juntas


def _sup_shader(mat):
    """(nodo_salida, enlace) del shader que va a la superficie del material."""
    out = next(x for x in mat.node_tree.nodes if x.type == "OUTPUT_MATERIAL")
    for lk in mat.node_tree.links:
        if lk.to_node == out and lk.to_socket.name == "Surface":
            return out, lk
    return out, None


def traslucir(raiz, f0, f1, color=(.55, .85, 1.0)):
    """La ropa y la piel se vuelven translúcidas (cáscara de rayos X: transparente + emisión por facing).
    Mezcla animada 0→1 entre f0 y f1 en cada material del humano."""
    materiales = {}
    for o in [raiz, *raiz.children_recursive]:
        if o.type == "MESH":
            for slot in o.material_slots:
                if slot.material is not None and slot.material.use_nodes:
                    materiales.setdefault(slot.material.name, slot.material)
    for m in materiales.values():
        if m is not None:
            n, l = m.node_tree.nodes, m.node_tree.links
            out, lk = _sup_shader(m)
            if lk is None:
                continue
            orig = lk.from_socket

            def nodo(tipo, **vals):
                nd = n.new(tipo)
                for k, v in vals.items():
                    setattr(nd, k, v)
                return nd

            def enlazar(origen, destino):
                l.new(origen, destino)

            tr = nodo("ShaderNodeBsdfTransparent")
            em = nodo("ShaderNodeEmission")
            em.inputs["Color"].default_value = (*color, 1)
            borde = nodo("ShaderNodeLayerWeight")
            borde.inputs["Blend"].default_value = .35
            curva = nodo("ShaderNodeMath", operation="POWER")
            curva.inputs[1].default_value = 2.2
            enlazar(borde.outputs["Facing"], curva.inputs[0])
            resta = nodo("ShaderNodeMath", operation="SUBTRACT")
            resta.inputs[0].default_value = 1.0
            enlazar(curva.outputs["Value"], resta.inputs[1])
            fuerza = nodo("ShaderNodeMath", operation="MULTIPLY")
            fuerza.inputs[1].default_value = 2.2
            enlazar(resta.outputs["Value"], fuerza.inputs[0])
            enlazar(fuerza.outputs["Value"], em.inputs["Strength"])
            mx = nodo("ShaderNodeMixShader")
            mx.inputs["Fac"].default_value = .35
            enlazar(tr.outputs["BSDF"], mx.inputs[1])
            enlazar(em.outputs["Emission"], mx.inputs[2])
            fade = nodo("ShaderNodeMixShader")
            val = nodo("ShaderNodeValue", name="Traslucir")
            val.outputs[0].default_value = 0.0
            enlazar(val.outputs[0], fade.inputs["Fac"])
            enlazar(orig, fade.inputs[1])
            enlazar(mx.outputs["Shader"], fade.inputs[2])
            l.new(fade.outputs["Shader"], out.inputs["Surface"])
            for fr, v in ((f0, 0.0), (f1, 1.0)):
                val.outputs[0].default_value = v
                m.node_tree.keyframe_insert(f'nodes["{val.name}"].outputs[0].default_value', frame=fr)
            lineal_todo(m.node_tree)


def _hueso_mat():
    m = _mat("Hueso", (.78, .72, .60), .45, coat=.25, coat_rough=.25)
    b = m.node_tree.nodes.get("Principled BSDF")
    if "Subsurface Weight" in b.inputs:
        b.inputs["Subsurface Weight"].default_value = .15
    return m


def _capsula(nombre, a, b, r0, r1, mat, seg=24):
    import bmesh
    va, vb = Vector(a), Vector(b)
    d = vb - va
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=seg, radius1=r0, radius2=r1, depth=d.length)
    me = bpy.data.meshes.new(nombre)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(nombre, me)
    bpy.context.scene.collection.objects.link(o)
    o.location = (va + vb) / 2
    o.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
    for p in me.polygons:
        p.use_smooth = True
    me.materials.append(mat)
    return o


def _bola(nombre, c, r, mat, esc=(1, 1, 1)):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, radius=r, location=c)
    o = bpy.context.object
    o.name = nombre
    o.scale = esc
    o.data.materials.append(mat)
    for p in o.data.polygons:
        p.use_smooth = True
    return o


def huesos_pierna(h=1.78, juntas=None, f_aparece=1, lado=1):
    """Fémur, rótula y tibia (modelo escolar: diáfisis con epífisis) a lo largo de cadera-rodilla-tobillo.
    DEUDA: hueso procedural; el cambio a BodyParts3D real va en el calco siguiente."""
    J = _alias_juntas(juntas, h)
    s = "l" if lado > 0 else "r"
    cad, rod, tob = Vector(J[f"{s}-hip"]), Vector(J[f"{s}-knee"]), Vector(J[f"{s}-ankle"])
    mat = _hueso_mat()
    piezas = [_capsula("Femur", cad + Vector((0, 0, -.02)), rod + Vector((0, 0, .03)), .016, .013, mat),
              _bola("Cabeza_femur", cad + Vector((-.02 * lado, 0, 0)), .027, mat),
              _bola("Condilo_a", rod + Vector((.012, -.005, .015)), .026, mat, (1, 1, .9)),
              _bola("Condilo_b", rod + Vector((-.012, -.005, .015)), .026, mat, (1, 1, .9)),
              _bola("Rotula", rod + Vector((0, -.04, .005)), .02, mat, (1, .45, 1.2)),
              _capsula("Tibia", rod + Vector((0, 0, -.02)), tob + Vector((0, 0, .06)), .019, .014, mat)]
    for o in piezas:
        o.hide_render = True
        o.keyframe_insert("hide_render", frame=1)
        o.hide_render = False
        o.keyframe_insert("hide_render", frame=f_aparece)
        for fc in (o.animation_data.action.fcurves if hasattr(o.animation_data.action, "fcurves") else []):
            for k in fc.keyframe_points:
                k.interpolation = "CONSTANT"
    return piezas


# ============================================================ W25 v1: cuerpo base, red densa, cristal, humano realista
def malla_base(altura=1.78, brazo=(30, 0, 0), muslo=(0, 5, 0)):
    """(vértices m posados, caras, juntas): cuerpo masculino neutro MakeHuman (CC0) de pie, brazos algo separados,
    pies en z=0, frente -Y, sin ropa ni pelo. `juntas` con las claves de la red vascular (ya posadas)."""
    import numpy as np
    import kit_humano as H
    v0, caras, j0 = H.cargar_base()
    s = altura / float(v0[:, 2].max())
    v = v0 * s
    J = {k: np.asarray(p) * s for k, p in j0.items()}
    w = H._pesos(v, J, {})
    mats = H._ruta_mundo(None, J, {"brazo": brazo, "antebrazo": (-48, 0), "muslo": muslo})
    vp = H._posar(v, w, mats)
    hueso = {}
    for nombre, a, b, _padre, _r in H.HUESOS:
        hueso.setdefault(b, nombre)
    for nombre, a, b, _padre, _r in H.HUESOS:
        hueso[a] = nombre                       # la cabeza del hueso hijo manda sobre la cola del padre

    def junta(k, alt=None):
        kk = k if k in J else alt
        p = J[kk]
        m = mats.get(hueso.get(kk))
        if m is not None:
            p = (m @ np.append(p, 1.0))[:3]
        return tuple(float(c) for c in p)
    out = {"pelvis": junta("pelvis"), "chest": junta("spine-3", "spine-2"), "neck": junta("neck"),
           "head": junta("head-2", "head")}
    for lado in ("l", "r"):
        out[f"{lado}-hip"] = junta(f"{lado}-upper-leg")
        out[f"{lado}-knee"] = junta(f"{lado}-knee")
        out[f"{lado}-ankle"] = junta(f"{lado}-ankle")
        out[f"{lado}-foot"] = junta(f"{lado}-foot-1", f"{lado}-ankle")
        out[f"{lado}-shoulder"] = junta(f"{lado}-shoulder")
        out[f"{lado}-elbow"] = junta(f"{lado}-elbow")
        out[f"{lado}-wrist"] = junta(f"{lado}-wrist", f"{lado}-hand")
        out[f"{lado}-hand"] = junta(f"{lado}-finger-3-3", f"{lado}-hand")
    return vp, caras, out


def _inside_fn(verts, caras):
    """Dentro/fuera por votación de 5 rayos (la malla MakeHuman no es del todo cerrada: un solo rayo falla)."""
    from mathutils.bvhtree import BVHTree
    arbol = BVHTree.FromPolygons([tuple(map(float, p)) for p in verts], [tuple(c) for c in caras])
    dirs = [Vector(d).normalized() for d in ((1, .00037, .00021), (-1, .0004, .0003), (.0003, 1, .0005), (.0002, -1, .0004),
                                              (.0004, .0003, 1))]

    def cuenta(o, d):
        n = 0
        for _ in range(14):
            hit = arbol.ray_cast(o, d)
            if hit[0] is None:
                break
            n += 1
            o = hit[0] + d * 1e-4
        return n % 2 == 1

    def dentro(p):
        o = Vector(p)
        return sum(cuenta(o, d) for d in dirs) >= 4
    return dentro


def generar_red(destino, altura=1.78, n_art=0, n_ven=0, semilla=31, version=4):
    """Red de arterias y venas por ramificación recursiva dentro de la malla base (W25 final, v4). Haces de troncos gruesos
    por cada miembro y un abanico desde el pecho; cada rama se divide en ramas largas que siguen la dirección del flujo
    (ángulo 25-50°, ley de Murray ~0,62), no en espina de pescado. Se guarda en JSON (sale en el repo)."""
    import numpy as np
    verts, caras, J = malla_base(altura)
    dentro = _inside_fn(verts, caras)
    rng = np.random.default_rng(semilla)
    P = lambda k: np.asarray(J[k], float)
    cabeza = P("head")
    pecho = P("chest") + np.array([0, -.02, -.06])

    def perp(d):
        a = np.array([0, 0, 1.0]) if abs(d[2]) < .9 else np.array([1.0, 0, 0])
        u = np.cross(d, a)
        u /= np.linalg.norm(u)
        return u, np.cross(d, u)

    salida = []

    def rama(p0, d, largo, r0, nivel, prof, paso=.03, curv=.10, rmin=.0016, dx=0.0):
        d = np.asarray(d, float)
        d /= np.linalg.norm(d)
        pts, rad = [np.asarray(p0, float)], [r0]
        n = max(2, int(largo / paso))
        u, v = perp(d)
        for i in range(1, n + 1):
            d = d + (rng.normal(size=3)) * curv * .5
            d /= np.linalg.norm(d)
            q = pts[-1] + d * paso
            if not dentro(q):
                # rebote suave hacia el interior: intenta girar; si no, la rama termina
                ok = False
                for _ in range(6):
                    d2 = d + rng.normal(size=3) * .6
                    d2 /= np.linalg.norm(d2)
                    q = pts[-1] + d2 * paso
                    if dentro(q):
                        d, ok = d2, True
                        break
                if not ok:
                    break
            pts.append(q)
            rad.append(r0 * (1 - .55 * i / n))
        if len(pts) < 3:
            return
        salida.append(([[round(float(c), 4) for c in p] for p in pts], [round(float(r), 5) for r in rad], prof))
        if nivel <= 0 or rad[-1] < rmin:
            return
        k = len(pts)
        # bifurcaciones: tres a lo largo de la rama, ramas largas que siguen el flujo
        for frac in (.35, .6, .85):
            i = int(frac * (k - 1))
            if i < 1 or i >= k - 1:
                continue
            tang = pts[min(i + 1, k - 1)] - pts[i - 1]
            tang /= np.linalg.norm(tang)
            uu, vv = perp(tang)
            for lado in (1, -1) if frac < .8 else (1,):
                ang = math.radians(rng.uniform(25, 50))
                giro = rng.uniform(0, 2 * math.pi) if rng.random() < .4 else (0 if lado > 0 else math.pi)
                lat = math.cos(giro) * uu + math.sin(giro) * vv
                nd = math.cos(ang) * tang + math.sin(ang) * lat
                rama(pts[i], nd, largo * rng.uniform(.5, .72), rad[i] * .64, nivel - 1, prof + 1, paso, curv, rmin)
        # la punta se parte en dos
        rama(pts[-1], d + rng.normal(size=3) * .3, largo * .5, rad[-1] * .8, nivel - 1, prof + 1, paso, curv, rmin)

    def haz(ruta, r0, nrama, off, nivel=3, largo_f=1.0):
        """nrama troncos casi paralelos a lo largo de `ruta` (lista de puntos), cada uno con ramas."""
        for j in range(nrama):
            o = np.array([rng.uniform(-off, off), rng.uniform(-off * .6, off * .6), 0.0])
            for a_, b_ in zip(ruta, ruta[1:]):
                a_, b_ = np.asarray(a_, float) + o, np.asarray(b_, float) + o
                dd = b_ - a_
                L = float(np.linalg.norm(dd))
                rama(a_, dd, L * largo_f * 1.05, r0 * (.9 if j else 1.0), nivel, 0 if j == 0 else 1, curv=.05)
                r0 *= .9

    t0 = len(salida)
    for lado in ("l", "r"):
        haz([P("pelvis"), P(f"{lado}-hip"), P(f"{lado}-knee"), P(f"{lado}-ankle"), P(f"{lado}-foot")], .014, 5, .035, nivel=3)
        haz([pecho, P(f"{lado}-shoulder"), P(f"{lado}-elbow"), P(f"{lado}-wrist"), P(f"{lado}-hand")], .012, 3, .02, nivel=3)
    haz([P("pelvis"), P("chest"), P("neck"), cabeza], .02, 2, .02, nivel=3)
    # abanico del corazón: arcos gruesos a puntos repartidos por el torso, hombros, cabeza y caderas
    for _ in range(16):
        tgt = np.array([rng.uniform(-.2, .2), rng.uniform(-.06, .05), rng.uniform(P("pelvis")[2] - .1, P("neck")[2] + .05)])
        if not dentro(tgt):
            continue
        d = tgt - pecho
        rama(pecho, d, float(np.linalg.norm(d)) * 1.1, .011, 3, 1, curv=.2)
    arterias = salida[t0:]
    salida.clear()
    # venas: mismo diseño, semilla distinta, más finas y desplazadas
    rng2 = np.random.default_rng(semilla + 7)
    rng = rng2
    for lado in ("l", "r"):
        haz([P("pelvis"), P(f"{lado}-hip"), P(f"{lado}-knee"), P(f"{lado}-ankle"), P(f"{lado}-foot")], .011, 2, .035, nivel=3)
        haz([pecho, P(f"{lado}-shoulder"), P(f"{lado}-elbow"), P(f"{lado}-wrist"), P(f"{lado}-hand")], .009, 2, .025, nivel=3)
    haz([P("pelvis"), P("chest"), P("neck"), cabeza], .014, 1, .03, nivel=3)
    venas = list(salida)
    res = {"arterias": arterias, "venas": venas,
           "meta": {"altura": altura, "semilla": semilla, "version": version}}
    print("RED_DIAG ramas", len(arterias), len(venas), "puntos", sum(len(x[0]) for x in arterias + venas))
    Path(destino).write_text(json.dumps(res, separators=(",", ":")), encoding="utf-8")
    return res


def _cargar_red(cache, altura):
    if cache and Path(cache).is_file():
        d = json.loads(Path(cache).read_text(encoding="utf-8"))
        if abs(d.get("meta", {}).get("altura", 0) - altura) < 1e-6 and d.get("meta", {}).get("version", 1) >= 4:
            return d
    return generar_red(cache or os.path.join(tempfile.gettempdir(), "red_vasos.json"), altura)


def vasos_cuerpo_v1(h=1.78, cache=None, posicion=(0, 0, 0), grupos=4):
    """Red de cuerpo entero (arterias rojas + venas granate) en `grupos` objetos por profundidad: troncos primero, ramas
    después (crecer_vasos_v1 los escalona). Devuelve (raiz, objetos_por_grupo, n_ramas, longitud_total_m)."""
    red = _cargar_red(cache, h)
    raiz = bpy.data.objects.new("Vasos_raiz", None)
    bpy.context.scene.collection.objects.link(raiz)
    raiz.location = posicion
    grupos_obj = [[] for _ in range(grupos)]
    n = 0
    total = 0.0
    for nombre, mat in (("arterias", mat_arteria()), ("venas", mat_vena())):
        buckets = [[] for _ in range(grupos)]
        for pts, rad, d in red[nombre]:
            buckets[min(d, grupos - 1)].append((pts, rad))
            total += longitud(pts)
            n += 1
        for gi, sp in enumerate(buckets):
            if not sp:
                continue
            o = _curva_multi(f"{nombre}_{gi}", sp, mat, res=2)
            o.parent = raiz
            grupos_obj[gi].append(o)
    raiz["longitud_total_m"] = total
    return raiz, grupos_obj, n, total


def crecer_vasos_v1(grupos_obj, f0, f1, escalon=.14):
    """Los troncos crecen primero; cada grupo de ramas empieza una fracción después y todos terminan en f1."""
    for gi, objs in enumerate(grupos_obj):
        ini = f0 + int((f1 - f0) * escalon * gi)
        for o in objs:
            clave_valor(o.data, "bevel_factor_end", 0.0, f0)
            clave_valor(o.data, "bevel_factor_end", 0.0, ini)
            clave_valor(o.data, "bevel_factor_end", 1.0, f1)
            lineal_todo(o.data)


def retirar_vasos_v1(grupos_obj, f0, f1):
    retirar_vasos([o for g in grupos_obj for o in g], f0, f1)


def mat_cristal(color=(.50, .78, .96), relleno=.14, borde=.55, nombre="Cristal"):
    """Cuerpo de vidrio azul claro: casi transparente de frente, más luminoso en el borde (ángulo de visión).
    `Visible` (0-1) es un valor animable en material.node_tree.nodes['Visible']."""
    m = bpy.data.materials.new(nombre)
    m.use_nodes = True
    nt = m.node_tree
    for x in [x for x in nt.nodes if x.type != "OUTPUT_MATERIAL"]:
        nt.nodes.remove(x)
    salida = next(x for x in nt.nodes if x.type == "OUTPUT_MATERIAL")

    def nodo(tipo, **kw):
        nd = nt.nodes.new(tipo)
        for k, v in kw.items():
            setattr(nd, k, v)
        return nd

    def une(a, sa, b, sb):
        nt.links.new(a.outputs[sa], b.inputs[sb])
        return b

    # borde = 1 - |N·I|, endurecido con un mapa de rango en vez de una potencia
    geo = nodo("ShaderNodeNewGeometry")
    punto = nodo("ShaderNodeVectorMath", operation="DOT_PRODUCT")
    une(geo, "Normal", punto, 0)
    une(geo, "Incoming", punto, 1)
    cara = nodo("ShaderNodeMath", operation="ABSOLUTE")
    une(punto, "Value", cara, 0)
    rim = nodo("ShaderNodeMapRange", clamp=True)
    une(cara, "Value", rim, "Value")
    rim.inputs["From Min"].default_value = 1.0
    rim.inputs["From Max"].default_value = 0.0
    rim.inputs["To Min"].default_value = 0.0
    rim.inputs["To Max"].default_value = 1.0
    cur = nodo("ShaderNodeMath", operation="POWER")
    une(rim, "Result", cur, 0)
    cur.inputs[1].default_value = 1.8
    brillo = nodo("ShaderNodeMath", operation="MULTIPLY_ADD")
    une(cur, "Value", brillo, 0)
    brillo.inputs[1].default_value = 3.0 * borde
    brillo.inputs[2].default_value = relleno * 2.0
    luz = nodo("ShaderNodeEmission")
    luz.inputs["Color"].default_value = (*color, 1)
    une(brillo, "Value", luz, "Strength")
    opaco = nodo("ShaderNodeMath", operation="ADD", use_clamp=True)
    une(cur, "Value", opaco, 0)
    opaco.inputs[1].default_value = relleno
    aire = nodo("ShaderNodeBsdfTransparent")
    cristal = nodo("ShaderNodeMixShader")
    une(opaco, "Value", cristal, 0)
    une(aire, "BSDF", cristal, 1)
    une(luz, "Emission", cristal, 2)
    visible = nodo("ShaderNodeValue", name="Visible")
    visible.outputs[0].default_value = 1.0
    final = nodo("ShaderNodeMixShader")
    une(visible, 0, final, 0)
    une(nodo("ShaderNodeBsdfTransparent"), "BSDF", final, 1)
    une(cristal, "Shader", final, 2)
    une(final, "Shader", salida, "Surface")
    return m


def cuerpo_cristal(altura=1.78, posicion=(0, 0, 0), f_aparece=None, f_lleno=None, color=(.50, .78, .96)):
    """Silueta humana de cristal azul claro (malla base MakeHuman, sin ropa). Aparece (Visible 0→1) entre f_aparece y f_lleno."""
    verts, caras, _ = malla_base(altura)
    me = bpy.data.meshes.new("Cuerpo_cristal")
    me.from_pydata([tuple(map(float, p)) for p in verts], [], [tuple(c) for c in caras])
    me.update()
    for p in me.polygons:
        p.use_smooth = True
    o = bpy.data.objects.new("Cuerpo_cristal", me)
    bpy.context.scene.collection.objects.link(o)
    o.location = posicion
    m = mat_cristal(color)
    me.materials.append(m)
    o.visible_shadow = False
    if f_aparece is not None:
        nodo = m.node_tree.nodes["Visible"]
        for fr, v in ((f_aparece, 0.0), (f_lleno, 1.0)):
            nodo.outputs[0].default_value = v
            m.node_tree.keyframe_insert('nodes["Visible"].outputs[0].default_value', frame=fr)
        lineal_todo(m.node_tree)
    else:
        pass
    return o


def hombre_glb(path, altura=1.78, posicion=(0, 0, 0), giro_z=0.0):
    """Humano realista (imagen→3D de Higgsfield, Rodin) escalado a `altura`, pies en z=0, centrado y de frente a -Y.
    Devuelve el vacío raíz; sus mallas son hijas."""
    antes = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(path))
    nuevos = [o for o in bpy.data.objects if o not in antes]
    mallas = [o for o in nuevos if o.type == "MESH"]
    bpy.context.view_layer.update()
    pts = [o.matrix_world @ Vector(c) for o in mallas for c in o.bound_box]
    zmin, zmax = min(p.z for p in pts), max(p.z for p in pts)
    cx = (min(p.x for p in pts) + max(p.x for p in pts)) / 2
    cy = (min(p.y for p in pts) + max(p.y for p in pts)) / 2
    raiz = bpy.data.objects.new("Hombre", None)
    bpy.context.scene.collection.objects.link(raiz)
    for o in nuevos:
        if o.parent is None:
            o.parent = raiz
    s = altura / (zmax - zmin)
    raiz.scale = (s, s, s)
    raiz.rotation_euler = (0, 0, giro_z)
    raiz.location = (posicion[0] - cx * s, posicion[1] - cy * s, posicion[2] - zmin * s)
    bpy.context.view_layer.update()
    for o in mallas:
        for sl in o.material_slots:
            b = sl.material.node_tree.nodes.get("Principled BSDF") if sl.material and sl.material.use_nodes else None
            if b is not None:
                if not b.inputs["Metallic"].is_linked:
                    b.inputs["Metallic"].default_value = 0.0
                if not b.inputs["Roughness"].is_linked:
                    b.inputs["Roughness"].default_value = .72
    return raiz


def desvanecer(raiz, f0, f1):
    """La ropa y la piel del humano se vuelven transparentes (mezcla animada con Transparent entre f0 y f1)."""
    mats = {}
    for o in [raiz, *raiz.children_recursive]:
        if o.type == "MESH":
            for sl in o.material_slots:
                if sl.material is not None and sl.material.use_nodes:
                    mats.setdefault(sl.material.name, sl.material)
    for m in mats.values():
        n, l = m.node_tree.nodes, m.node_tree.links
        out, lk = _sup_shader(m)
        if lk is None:
            continue
        orig = lk.from_socket
        tr = n.new("ShaderNodeBsdfTransparent")
        mx = n.new("ShaderNodeMixShader")
        val = n.new("ShaderNodeValue")
        val.name = "Desvanecer"
        l.new(val.outputs[0], mx.inputs["Fac"])
        l.new(orig, mx.inputs[1])
        l.new(tr.outputs["BSDF"], mx.inputs[2])
        l.new(mx.outputs["Shader"], out.inputs["Surface"])
        for fr, v in ((f0, 0.0), (f1, 1.0)):
            val.outputs[0].default_value = v
            m.node_tree.keyframe_insert(f'nodes["{val.name}"].outputs[0].default_value', frame=fr)
        lineal_todo(m.node_tree)


def juntas_cuerpo(altura=1.78):
    """Juntas de la malla base a la altura de la escena (para huesos y troncos)."""
    return malla_base(altura)[2]


# ============================================================ W25 v1: vuelo con ciudad, casas, árboles y nubes con sombra
def fachada_png(path, n=512):
    """Textura de fachada: pared crema, 4 pisos x 4 ventanas azul grisáceo con marco. Una baldosa = 16 m x 16 m."""
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (n, n), (232, 222, 204))
    d = ImageDraw.Draw(im)
    for fila in range(4):
        for col in range(4):
            x0, y0 = int(n * (col + .18) / 4), int(n * (fila + .22) / 4)
            x1, y1 = int(n * (col + .82) / 4), int(n * (fila + .78) / 4)
            d.rectangle([x0 - 3, y0 - 3, x1 + 3, y1 + 3], fill=(200, 190, 172))
            d.rectangle([x0, y0, x1, y1], fill=(58, 74, 96))
            d.line([x0, (y0 + y1) // 2, x1, (y0 + y1) // 2], fill=(110, 124, 142), width=2)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    im.save(path)
    return Path(path)


def _mat_ciudad(png):
    m = bpy.data.materials.new("Fachada_v1")
    m.use_nodes = True
    n, l = m.node_tree.nodes, m.node_tree.links
    b = n.get("Principled BSDF")
    b.inputs["Roughness"].default_value = .75
    tc = n.new("ShaderNodeTexCoord")
    mp = n.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1 / 16.0, 1 / 16.0, 1 / 16.0)
    l.new(tc.outputs["Object"], mp.inputs["Vector"])
    t = n.new("ShaderNodeTexImage")
    t.image = bpy.data.images.load(str(png), check_existing=True)
    t.projection = "BOX"
    t.projection_blend = .0
    l.new(mp.outputs["Vector"], t.inputs["Vector"])
    col = n.new("ShaderNodeAttribute")
    col.attribute_name = "Col"
    mix = n.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "MULTIPLY"
    mix.inputs["Factor"].default_value = 1.0
    l.new(t.outputs["Color"], mix.inputs[6])
    l.new(col.outputs["Color"], mix.inputs[7])
    # tejado plano gris: normal hacia arriba ⇒ color de azotea
    geo = n.new("ShaderNodeNewGeometry")
    sep = n.new("ShaderNodeSeparateXYZ")
    l.new(geo.outputs["Normal"], sep.inputs["Vector"])
    rr = n.new("ShaderNodeMapRange")
    rr.inputs["From Min"].default_value = .55
    rr.inputs["From Max"].default_value = .85
    l.new(sep.outputs["Z"], rr.inputs["Value"])
    azot = n.new("ShaderNodeMix")
    azot.data_type = "RGBA"
    azot.inputs[7].default_value = (.30, .29, .28, 1)
    l.new(rr.outputs["Result"], azot.inputs["Factor"])
    l.new(mix.outputs[2], azot.inputs[6])
    l.new(azot.outputs[2], b.inputs["Base Color"])
    return m


def _suelo_llanura_mat():
    m = bpy.data.materials.new("Llanura_v1")
    m.use_nodes = True
    n, l = m.node_tree.nodes, m.node_tree.links
    b = n.get("Principled BSDF")
    b.inputs["Roughness"].default_value = .96
    tc = n.new("ShaderNodeTexCoord")
    r1 = n.new("ShaderNodeTexNoise")
    r1.inputs["Scale"].default_value = .012
    r1.inputs["Detail"].default_value = 6
    r2 = n.new("ShaderNodeTexNoise")
    r2.inputs["Scale"].default_value = .22
    r2.inputs["Detail"].default_value = 8
    l.new(tc.outputs["Object"], r1.inputs["Vector"])
    l.new(tc.outputs["Object"], r2.inputs["Vector"])
    rampa = n.new("ShaderNodeValToRGB")
    lin = lambda c: tuple((x / 255) ** 2.2 for x in c)
    rampa.color_ramp.elements[0].color = (*lin((92, 78, 46)), 1)
    rampa.color_ramp.elements[1].color = (*lin((142, 122, 76)), 1)
    mix = n.new("ShaderNodeMath")
    mix.operation = "ADD"
    mix.inputs[1].default_value = 0.0
    mm = n.new("ShaderNodeMath")
    mm.operation = "MULTIPLY_ADD"
    mm.inputs[1].default_value = .35
    l.new(r2.outputs["Fac"], mm.inputs[0])
    l.new(r1.outputs["Fac"], mm.inputs[2])
    l.new(mm.outputs["Value"], rampa.inputs["Fac"])
    l.new(rampa.outputs["Color"], b.inputs["Base Color"])
    return m


def _casa(bm, cx, cy, w, d, h, ang, mi_pared=0, mi_techo=1):
    c, s = math.cos(ang), math.sin(ang)
    P = lambda x, y, z: bm.verts.new((cx + x * c - y * s, cy + x * s + y * c, z))
    a = [P(-w / 2, -d / 2, 0), P(w / 2, -d / 2, 0), P(w / 2, d / 2, 0), P(-w / 2, d / 2, 0)]
    b = [P(-w / 2, -d / 2, h), P(w / 2, -d / 2, h), P(w / 2, d / 2, h), P(-w / 2, d / 2, h)]
    r1, r2 = P(-w / 2, 0, h + w * .22), P(w / 2, 0, h + w * .22)
    caras = [([a[0], a[1], b[1], b[0]], mi_pared), ([a[1], a[2], b[2], b[1]], mi_pared), ([a[2], a[3], b[3], b[2]], mi_pared),
             ([a[3], a[0], b[0], b[3]], mi_pared), ([b[0], b[1], r2, r1], mi_techo), ([b[2], b[3], r1, r2], mi_techo),
             ([b[3], b[0], r1], mi_pared), ([b[1], b[2], r2], mi_pared)]
    for vs, mi in caras:
        f = bm.faces.new(vs)
        f.material_index = mi


def _arbol(bm, cx, cy, r, rng):
    import bmesh
    g = bmesh.ops.create_icosphere(bm, subdivisions=1, radius=r)
    for v in g["verts"]:
        v.co.z = v.co.z * .8
    bmesh.ops.translate(bm, vec=(cx, cy, r * .75), verts=g["verts"])
    for v in g["verts"]:
        v.co.x += rng.uniform(-.12, .12) * r
        v.co.y += rng.uniform(-.12, .12) * r


def cumulo(centro, escala, rng, nombre="Cumulo"):
    """Nube de cúmulo de malla (no volumen): esferas fundidas con base plana; difusa blanca con algo de transmisión de luz."""
    import bmesh
    bm = bmesh.new()
    for _ in range(rng.randint(9, 15)):
        r = escala * rng.uniform(.28, .55)
        g = bmesh.ops.create_icosphere(bm, subdivisions=3, radius=r)
        bmesh.ops.translate(bm, vec=(rng.uniform(-1, 1) * escala * .9, rng.uniform(-1, 1) * escala * .5,
                                     rng.uniform(0, 1) * escala * .35), verts=g["verts"])
    suelo = -escala * .12
    for v in bm.verts:
        v.co.z = max(v.co.z, suelo)
        v.co.z *= .8
        n = (math.sin(v.co.x * 3.1 / escala * 3) + math.sin(v.co.y * 4.3 / escala * 3 + 1.3) + math.sin(v.co.z * 5.1 / escala * 3)) * escala * .018
        v.co.x += n
        v.co.y += n * .6
    bm.verts.ensure_lookup_table()
    pts = [tuple(v.co) for v in bm.verts]
    tris = [tuple(v.index for v in f.verts) for f in bm.faces]
    bm.free()
    me = bpy.data.meshes.new(nombre)
    me.from_pydata(pts, [], tris)
    me.shade_smooth()
    o = bpy.data.objects.new(nombre, me)
    o.location = centro
    bpy.context.collection.objects.link(o)
    return o


def _mat_nube():
    m = bpy.data.materials.new("Nube_v1")
    m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (.93, .93, .95, 1)
    b.inputs["Roughness"].default_value = 1.0
    if "Subsurface Weight" in b.inputs:
        b.inputs["Subsurface Weight"].default_value = .35
        b.inputs["Subsurface Radius"].default_value = (1.0, .9, .8)
    b.inputs["Emission Color"].default_value = (.9, .93, 1, 1)
    b.inputs["Emission Strength"].default_value = .12
    return m


def terreno_vuelo_v1(dir_tex, semilla=31, largo_ciudad=640.0, largo_llanura=360.0, ancho=900.0):
    """Ciudad de bloques con ventanas → llanura seca con casas en manzanas y árboles → costa → océano. A lo largo de +Y.
    Devuelve (objs, ruta de la línea)."""
    import bmesh
    rng = random.Random(semilla)
    y_ciudad, y_llanura = largo_ciudad, largo_ciudad + largo_llanura
    y_costa = y_llanura + 60.0
    objs = {}
    # suelo seco
    bpy.ops.mesh.primitive_plane_add(size=1, location=(0, y_costa / 2 - 600, -.4))
    s = bpy.context.object
    s.scale = (ancho * 4, y_costa + 1500, 1)
    s.name = "Llanura"
    s.data.materials.append(_suelo_llanura_mat())
    objs["suelo"] = s
    # asfalto de la ciudad
    bpy.ops.mesh.primitive_plane_add(size=1, location=(0, y_ciudad / 2 - 50, -.2))
    a = bpy.context.object
    a.scale = (ancho * 1.3, y_ciudad + 120, 1)
    a.name = "Asfalto"
    a.data.materials.append(_mat("Asfalto", (.12, .12, .125), .85))
    # ciudad: bloques con color por edificio (atributo Col)
    bm = bmesh.new()
    col = bm.loops.layers.color.new("Col")
    paso = 46.0
    nx = int(ancho / paso)
    tintes = [(1.0, .96, .9), (1.0, .85, .78), (.88, .84, .8), (.95, .9, .78), (.8, .78, .8), (1.0, .8, .7)]
    for ix in range(-nx // 2, nx // 2 + 1):
        for iy in range(int((largo_ciudad + 120) / paso) + 1):
            cx, cy = ix * paso, iy * paso - 60
            if abs(cx) < 22:
                continue
            cerca = max(0.0, 1 - abs(ix) / (nx / 2))
            for _sub in range(rng.randint(1, 3)):
                w_, d_ = rng.uniform(15, 30), rng.uniform(15, 30)
                hgt = rng.uniform(14, 34) * (1 + 1.6 * cerca * rng.random()) * (1.6 if rng.random() < .1 else 1)
                px, py = cx + rng.uniform(-6, 6), cy + rng.uniform(-6, 6)
                g = bmesh.ops.create_cube(bm, size=1.0)
                bmesh.ops.scale(bm, vec=(w_, d_, hgt), verts=g["verts"])
                bmesh.ops.translate(bm, vec=(px, py, hgt / 2), verts=g["verts"])
                t = rng.choice(tintes)
                for v in g["verts"]:
                    for f in v.link_faces:
                        for lp in f.loops:
                            lp[col] = (*t, 1.0)
    me = bpy.data.meshes.new("Ciudad")
    bm.to_mesh(me)
    bm.free()
    ciudad = bpy.data.objects.new("Ciudad", me)
    bpy.context.scene.collection.objects.link(ciudad)
    png = Path(dir_tex) / "fachada.png"
    if not png.is_file():
        fachada_png(png)          # necesita Pillow: genera el PNG antes, fuera de Blender
    me.materials.append(_mat_ciudad(png))
    objs["ciudad"] = ciudad
    # casas en manzanas de la llanura
    bm = bmesh.new()
    manzanas = []
    for _ in range(22):
        px, py = rng.choice((-1, 1)) * rng.uniform(24, 240), rng.uniform(y_ciudad + 10, y_llanura - 40)
        manzanas.append((px, py, rng.choice((0, 0, math.pi / 2))))
    for px, py, ang in manzanas:
        c, s = math.cos(ang), math.sin(ang)
        for i in range(rng.randint(3, 6)):
            for j in range(rng.randint(2, 5)):
                x, y = i * 20.0, j * 22.0
                _casa(bm, px + x * c - y * s, py + x * s + y * c, rng.uniform(9, 13), rng.uniform(10, 14), rng.uniform(3.6, 5.0),
                      ang + rng.choice((0, 0, math.pi / 2)) * 0)
    me2 = bpy.data.meshes.new("Casas")
    bm.to_mesh(me2)
    bm.free()
    casas = bpy.data.objects.new("Casas", me2)
    bpy.context.scene.collection.objects.link(casas)
    me2.materials.append(_mat("Pared", (.86, .82, .74), .85))
    me2.materials.append(_mat("Techo", (.30, .24, .20), .8))
    objs["casas"] = casas
    # árboles: grupos
    bm = bmesh.new()
    for _ in range(70):
        cx, cy = rng.uniform(-ancho * .8, ancho * .8), rng.uniform(y_ciudad + 10, y_llanura + 40)
        if abs(cx) < 8:
            continue
        for _t in range(rng.randint(5, 22)):
            _arbol(bm, cx + rng.gauss(0, 14), cy + rng.gauss(0, 14), rng.uniform(2.2, 4.4), rng)
    me3 = bpy.data.meshes.new("Arboles")
    bm.to_mesh(me3)
    bm.free()
    for p in me3.polygons:
        p.use_smooth = True
    arb = bpy.data.objects.new("Arboles", me3)
    bpy.context.scene.collection.objects.link(arb)
    me3.materials.append(_mat("Follaje", (.045, .08, .025), .95))
    objs["arboles"] = arb
    # arena y océano
    bpy.ops.mesh.primitive_plane_add(size=1, location=(0, y_costa + 20, -.35))
    ar = bpy.context.object
    ar.scale = (ancho * 4, 70, 1)
    ar.name = "Arena"
    ar.data.materials.append(_mat("Arena", (.16, .13, .085), 1.0))
    bpy.ops.mesh.primitive_plane_add(size=1, location=(0, y_costa + 2500, -.6))
    mar = bpy.context.object
    mar.name = "Oceano"
    mar.scale = (ancho * 40, 5000, 1)
    mm = _mat("Oceano", (.035, .07, .10), .18)
    b = mm.node_tree.nodes.get("Principled BSDF")
    b.inputs["IOR"].default_value = 1.333
    nz = mm.node_tree.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = .5
    bump = mm.node_tree.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = .35
    mm.node_tree.links.new(nz.outputs["Fac"], bump.inputs["Height"])
    mm.node_tree.links.new(bump.outputs["Normal"], b.inputs["Normal"])
    mar.data.materials.append(mm)
    objs["oceano"] = mar
    ruta = [(0, -60.0, 3.0), (0, y_ciudad, 3.0), (0, y_llanura, 3.0), (0, y_costa + 80, 5.0),
            (0, y_costa + 700, 22.0), (0, y_costa + 1300, 48.0)]
    return objs, ruta


def nubes_v1(especs, semilla=7):
    """especs: [(centro, escala)]. Cúmulos de malla con sombra real."""
    rng = random.Random(semilla)
    m = _mat_nube()
    out = []
    for c, e in especs:
        o = cumulo(c, e, rng)
        o.data.materials.append(m)
        out.append(o)
    return out


# ============================================================ W25 v2: campo a pantalla completa y terreno aéreo con nubes de volumen
def cesped_borde(w=109.7, h=48.8, margen=14.0, z=-.05):
    """Césped oscuro alrededor del campo (así el campo a pantalla completa no tiene bordes azules); es parte de la tarjeta."""
    m = _mat("Cesped_borde", (.06, .2, .06), .95)
    bpy.ops.mesh.primitive_plane_add(size=1, location=(0, 0, z))
    o = bpy.context.object
    o.name = "Cesped_borde"
    o.scale = (w + 2 * margen, h + 2 * margen, 1)
    o.data.materials.append(m)
    return o


def _tex_suelo(n, l, carpeta, nombre, escala_m, tc_out):
    """Nodo de imagen de un asset ambientCG (Color 1K) repetido cada `escala_m` metros, con dos escalas mezcladas (sin patrón)."""
    out = []
    for k, esc in enumerate((escala_m, escala_m * 3.7)):
        mp = n.new("ShaderNodeMapping")
        mp.inputs["Scale"].default_value = (1 / esc, 1 / esc, 1 / esc)
        mp.inputs["Rotation"].default_value = (0, 0, .6 * k)
        l.new(tc_out, mp.inputs["Vector"])
        t = n.new("ShaderNodeTexImage")
        t.image = bpy.data.images.load(str(activo(carpeta, f"{nombre}_1K-JPG_Color.jpg")), check_existing=True)
        l.new(mp.outputs["Vector"], t.inputs["Vector"])
        out.append(t)
    mx = n.new("ShaderNodeMix")
    mx.data_type = "RGBA"
    mx.blend_type = "MULTIPLY"
    mx.inputs["Factor"].default_value = 1.0
    l.new(out[0].outputs["Color"], mx.inputs[6])
    l.new(out[1].outputs["Color"], mx.inputs[7])
    gain = n.new("ShaderNodeMix")
    gain.data_type = "RGBA"
    gain.blend_type = "MULTIPLY"
    gain.inputs["Factor"].default_value = 1.0
    gain.inputs[7].default_value = (1.9, 1.9, 1.9, 1)       # compensa el producto de dos tonos medios
    l.new(mx.outputs[2], gain.inputs[6])
    return gain.outputs[2]


def mat_tierra_v2(tinte=(1.0, .96, .86)):
    """Terreno aéreo: polvo seco (ambientCG Ground054, CC0) con parches de hierba seca (Ground037) y tierra rojiza (Ground111),
    todo repetido a escalas distintas y mezclado por ruido de gran escala; algo de mota oscura (arbustos) a escala media."""
    m = bpy.data.materials.new("Tierra_v2")
    m.use_nodes = True
    n, l = m.node_tree.nodes, m.node_tree.links
    b = n.get("Principled BSDF")
    b.inputs["Roughness"].default_value = .97
    tc = n.new("ShaderNodeNewGeometry")   # posición en el mundo: el plano es enorme y su coordenada de objeto sale plana
    seco = _tex_suelo(n, l, "acg-Ground054", "Ground054", 38.0, tc.outputs["Position"])
    verde = _tex_suelo(n, l, "acg-Ground037", "Ground037", 30.0, tc.outputs["Position"])
    rojo = _tex_suelo(n, l, "acg-Ground111", "Ground111", 34.0, tc.outputs["Position"])
    ruido = []
    for esc, det in ((1 / 260.0, 5), (1 / 70.0, 6)):
        r = n.new("ShaderNodeTexNoise")
        r.inputs["Scale"].default_value = esc
        r.inputs["Detail"].default_value = det
        l.new(tc.outputs["Position"], r.inputs["Vector"])
        ruido.append(r)
    r_ver = n.new("ShaderNodeMapRange")
    r_ver.inputs["From Min"].default_value = .52
    r_ver.inputs["From Max"].default_value = .68
    l.new(ruido[0].outputs["Fac"], r_ver.inputs["Value"])
    r_roj = n.new("ShaderNodeMapRange")
    r_roj.inputs["From Min"].default_value = .55
    r_roj.inputs["From Max"].default_value = .70
    l.new(ruido[1].outputs["Fac"], r_roj.inputs["Value"])
    m1 = n.new("ShaderNodeMix")
    m1.data_type = "RGBA"
    l.new(r_ver.outputs["Result"], m1.inputs["Factor"])
    l.new(seco, m1.inputs[6])
    l.new(verde, m1.inputs[7])
    m2 = n.new("ShaderNodeMix")
    m2.data_type = "RGBA"
    l.new(r_roj.outputs["Result"], m2.inputs["Factor"])
    l.new(m1.outputs[2], m2.inputs[6])
    l.new(rojo, m2.inputs[7])
    tin = n.new("ShaderNodeMix")
    tin.data_type = "RGBA"
    tin.blend_type = "MULTIPLY"
    tin.inputs["Factor"].default_value = 1.0
    tin.inputs[7].default_value = (*tinte, 1)
    l.new(m2.outputs[2], tin.inputs[6])
    l.new(tin.outputs[2], b.inputs["Base Color"])
    return m


def terreno_aereo_v2(dir_tex, semilla=31, largo_ciudad=640.0, largo_llanura=900.0, ancho=900.0, n_manzanas=300):
    """Como terreno_vuelo_v1 pero con terreno texturizado (ambientCG CC0), miles de casas pequeñas en tiras, arbustos oscuros
    y el resto igual (ciudad, costa y océano). Devuelve (objs, ruta)."""
    import bmesh
    objs, ruta = terreno_vuelo_v1(dir_tex, semilla, largo_ciudad, largo_llanura, ancho)
    # tierra texturizada en vez del degradado de ruido
    suelo = objs["suelo"]
    suelo.data.materials.clear()
    suelo.data.materials.append(mat_tierra_v2())
    # fuera las casas y los árboles de v1: se rehacen con densidad y tamaño de la referencia
    for k in ("casas", "arboles"):
        bpy.data.objects.remove(objs.pop(k), do_unlink=True)
    rng = random.Random(semilla + 5)
    y_ciudad, y_llanura = largo_ciudad, largo_ciudad + largo_llanura
    bm = bmesh.new()
    col = bm.loops.layers.color.new("Col")
    tintes = [(.95, .93, .88), (.9, .84, .75), (.8, .78, .75), (.96, .96, .96), (.72, .5, .4), (.85, .8, .62)]
    paredes = 0
    for _ in range(n_manzanas):
        px = rng.choice((-1, 1)) * rng.uniform(70, 560)
        py = rng.uniform(y_ciudad - 30, y_llanura + 40)
        ang = rng.choice((0, 0, math.pi / 2))
        c, s = math.cos(ang), math.sin(ang)
        ni, nj = rng.randint(4, 14), rng.randint(2, 4)
        t = rng.choice(tintes)
        for i in range(ni):
            for j in range(nj):
                if rng.random() < .1:
                    continue
                x, y = i * 9.5 + rng.uniform(-.6, .6), j * 10.5 + rng.uniform(-.6, .6)
                _casa_v2(bm, col, px + x * c - y * s, py + x * s + y * c, rng.uniform(4.6, 6.8), rng.uniform(4.6, 6.8),
                         rng.uniform(2.5, 3.4), ang, t if rng.random() < .75 else rng.choice(tintes))
                paredes += 1
    me = bpy.data.meshes.new("Casas_v2")
    bm.to_mesh(me)
    bm.free()
    casas = bpy.data.objects.new("Casas_v2", me)
    bpy.context.scene.collection.objects.link(casas)
    me.materials.append(_mat_casas_v2())
    objs["casas"] = casas
    # arbustos oscuros dispersos (dan las motas de sombra del suelo)
    bm = bmesh.new()
    for _ in range(1800):
        cx, cy = rng.uniform(-ancho * .9, ancho * .9), rng.uniform(y_ciudad - 20, y_llanura + 40)
        if abs(cx) < 9:
            continue
        for _t in range(rng.randint(1, 6)):
            _arbol(bm, cx + rng.gauss(0, 9), cy + rng.gauss(0, 9), rng.uniform(1.0, 2.3), rng)
    me3 = bpy.data.meshes.new("Arbustos_v2")
    bm.to_mesh(me3)
    bm.free()
    for p in me3.polygons:
        p.use_smooth = True
    arb = bpy.data.objects.new("Arbustos_v2", me3)
    bpy.context.scene.collection.objects.link(arb)
    me3.materials.append(_mat("Arbusto", (.05, .06, .025), .95))
    objs["arbustos"] = arb
    objs["n_casas"] = paredes
    return objs, ruta


def _casa_v2(bm, col, cx, cy, w, d, h, ang, tinte):
    """Casa con tejado a dos aguas, color de pared en el atributo Col (el tejado va en gris-teja por la normal)."""
    c, s = math.cos(ang), math.sin(ang)
    P = lambda x, y, z: bm.verts.new((cx + x * c - y * s, cy + x * s + y * c, z))
    a = [P(-w / 2, -d / 2, 0), P(w / 2, -d / 2, 0), P(w / 2, d / 2, 0), P(-w / 2, d / 2, 0)]
    b = [P(-w / 2, -d / 2, h), P(w / 2, -d / 2, h), P(w / 2, d / 2, h), P(-w / 2, d / 2, h)]
    r1, r2 = P(-w / 2, 0, h + w * .2), P(w / 2, 0, h + w * .2)
    for vs in ([a[0], a[1], b[1], b[0]], [a[1], a[2], b[2], b[1]], [a[2], a[3], b[3], b[2]], [a[3], a[0], b[0], b[3]],
               [b[0], b[1], r2, r1], [b[2], b[3], r1, r2], [b[3], b[0], r1], [b[1], b[2], r2]):
        f = bm.faces.new(vs)
        for lp in f.loops:
            lp[col] = (*tinte, 1.0)


def _mat_casas_v2():
    m = bpy.data.materials.new("Casas_v2")
    m.use_nodes = True
    n, l = m.node_tree.nodes, m.node_tree.links
    b = n.get("Principled BSDF")
    b.inputs["Roughness"].default_value = .85
    col = n.new("ShaderNodeAttribute")
    col.attribute_name = "Col"
    geo = n.new("ShaderNodeNewGeometry")
    sep = n.new("ShaderNodeSeparateXYZ")
    l.new(geo.outputs["Normal"], sep.inputs["Vector"])
    rr = n.new("ShaderNodeMapRange")
    rr.inputs["From Min"].default_value = .25
    rr.inputs["From Max"].default_value = .45
    l.new(sep.outputs["Z"], rr.inputs["Value"])
    teja = n.new("ShaderNodeMix")
    teja.data_type = "RGBA"
    teja.blend_type = "MULTIPLY"
    teja.inputs["Factor"].default_value = 1.0
    teja.inputs[7].default_value = (.55, .5, .46, 1)
    l.new(col.outputs["Color"], teja.inputs[6])
    mx = n.new("ShaderNodeMix")
    mx.data_type = "RGBA"
    l.new(rr.outputs["Result"], mx.inputs["Factor"])
    l.new(col.outputs["Color"], mx.inputs[6])
    l.new(teja.outputs[2], mx.inputs[7])
    l.new(mx.outputs[2], b.inputs["Base Color"])
    return m


def mat_nube_volumen(densidad=.05, gris=(.62, .64, .68), nombre="Nube_vol"):
    """Volumen de nube: ruido fractal recortado por una caída radial dentro de la caja (bordes suaves) y color gris azulado.
    El objeto no lleva superficie, solo volumen. Se llama «Nube…» para que la etapa clay lo apague."""
    m = bpy.data.materials.new(name=nombre)
    m.use_nodes = True
    arbol = m.node_tree
    arbol.nodes.clear()                                    # sin superficie: solo volumen
    n, l = arbol.nodes, arbol.links
    vol, sal = (n.new(t) for t in ("ShaderNodeVolumePrincipled", "ShaderNodeOutputMaterial"))
    for clave, valor in (("Anisotropy", .35), ("Color", (*gris, 1.0))):
        vol.inputs[clave].default_value = valor
    tc = n.new("ShaderNodeTexCoord")
    sep = n.new("ShaderNodeSeparateXYZ")
    mp = n.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1, 1, 1)
    mp.inputs["Location"].default_value = (-.5, -.5, -.5)
    l.new(tc.outputs["Generated"], mp.inputs["Vector"])
    ln = n.new("ShaderNodeVectorMath")
    ln.operation = "LENGTH"
    l.new(mp.outputs["Vector"], ln.inputs[0])
    caida = n.new("ShaderNodeMapRange")
    caida.inputs["From Min"].default_value = .18
    caida.inputs["From Max"].default_value = .5
    caida.inputs["To Min"].default_value = 1.0
    caida.inputs["To Max"].default_value = 0.0
    caida.clamp = True
    l.new(ln.outputs["Value"], caida.inputs["Value"])
    ruido = n.new("ShaderNodeTexNoise")
    ruido.noise_dimensions = "4D"
    ruido.inputs["Scale"].default_value = 3.2
    ruido.inputs["Detail"].default_value = 9
    ruido.inputs["Roughness"].default_value = .62
    l.new(tc.outputs["Generated"], ruido.inputs["Vector"])
    rr = n.new("ShaderNodeMapRange")
    rr.inputs["From Min"].default_value = .38
    rr.inputs["From Max"].default_value = .72
    l.new(ruido.outputs["Fac"], rr.inputs["Value"])
    prod = n.new("ShaderNodeMath")
    prod.operation = "MULTIPLY"
    l.new(rr.outputs["Result"], prod.inputs[0])
    l.new(caida.outputs["Result"], prod.inputs[1])
    esc = n.new("ShaderNodeMath")
    esc.operation = "MULTIPLY"
    esc.inputs[1].default_value = densidad
    l.new(prod.outputs["Value"], esc.inputs[0])
    l.new(esc.outputs["Value"], vol.inputs["Density"])
    l.new(vol.outputs["Volume"], sal.inputs["Volume"])
    return m


def nubes_volumen(especs, semilla=7, densidad=.05, gris=(.62, .64, .68)):
    """especs: [(centro, (sx, sy, sz))] en metros (semiejes ×2). Cada nube es un cubo con material de volumen."""
    rng = random.Random(semilla)
    out = []
    for i, (c, s) in enumerate(especs):
        bpy.ops.mesh.primitive_cube_add(size=1, location=c)
        o = bpy.context.object
        o.name = f"Nube_vol_{i}"
        o.scale = s
        o.rotation_euler = (0, 0, rng.uniform(0, math.pi))
        o.data.materials.append(mat_nube_volumen(densidad, gris, f"Nube_vol_{i}"))
        # semilla del ruido distinta por nube: desplaza el mapeo de la textura
        nd = [x for x in o.data.materials[0].node_tree.nodes if x.type == "TEX_NOISE"][0]
        nd.inputs["W"].default_value = rng.uniform(0, 50)
        out.append(o)
    return out
