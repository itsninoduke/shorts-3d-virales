"""Materiales comunes. Cada función devuelve un material nuevo o el ya creado con ese nombre."""
import bpy
import rutas


def nuevo(nombre):
    m = bpy.data.materials.get(nombre)
    if m:
        return m, None, None
    m = bpy.data.materials.new(nombre)
    m.use_nodes = True
    n = m.node_tree.nodes
    return m, n, m.node_tree.links


def enchufa(enlaces, entrada, valor):
    """Escribe un número o un color en la entrada, o le conecta la salida de otro nodo. None la deja como está."""
    if hasattr(valor, "is_linked"):
        enlaces.new(valor, entrada)
    elif valor is not None:
        entrada.default_value = valor


def nodo(n, l, tipo, *entradas, sale=0, **ajustes):
    """Nodo de sombreado con sus ajustes y sus entradas en orden, en una línea. Devuelve su salida número `sale`."""
    q = n.new("ShaderNode" + tipo)
    for clave, valor in ajustes.items():
        setattr(q, clave, valor)
    for entrada, valor in zip(q.inputs, entradas):
        enchufa(l, entrada, valor)
    return q.outputs[sale]


def opera(n, l, cuenta, *valores):
    return nodo(n, l, "Math", *valores, operation=cuenta)


def _a_lineal(byte):
    """Un canal sRGB de 0 a 255 en luz lineal (IEC 61966-2-1)."""
    x = byte / 255
    return x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4


_LINEAL = tuple(map(_a_lineal, range(256)))


def _color(c):
    """Acepta '#RRGGBB' (sRGB) o una terna lineal."""
    terna = [_LINEAL[b] for b in bytes.fromhex(c.lstrip("#")[:6])] if isinstance(c, str) else c[:3]
    return (*terna, 1.0)


def pbr(nombre, color="#808080", rugosidad=.5, metal=0.0, barniz=0.0, emision=None, fuerza=0.0, sss=0.0,
        relieve=0.0, escala_relieve=60.0, mancha=0.0):
    """Principled con relieve de ruido y variación de color opcionales."""
    m, n, l = nuevo(nombre)
    if n is None:
        return m
    b = n["Principled BSDF"]
    col = _color(color)
    b.inputs["Base Color"].default_value = col
    b.inputs["Roughness"].default_value = rugosidad
    b.inputs["Metallic"].default_value = metal
    b.inputs["Coat Weight"].default_value = barniz
    b.inputs["Coat Roughness"].default_value = .06
    b.inputs["Subsurface Weight"].default_value = sss
    if emision:
        b.inputs["Emission Color"].default_value = _color(emision)
        b.inputs["Emission Strength"].default_value = fuerza
    if relieve or mancha:
        tc = n.new("ShaderNodeTexCoord")
        ru = n.new("ShaderNodeTexNoise")
        ru.inputs["Scale"].default_value = escala_relieve
        ru.inputs["Detail"].default_value = 6
        l.new(tc.outputs["Object"], ru.inputs["Vector"])
        if relieve:
            bu = n.new("ShaderNodeBump")
            bu.inputs["Strength"].default_value = relieve
            bu.inputs["Distance"].default_value = .01
            l.new(ru.outputs["Fac"], bu.inputs["Height"])
            l.new(bu.outputs["Normal"], b.inputs["Normal"])
        if mancha:
            r2 = n.new("ShaderNodeTexNoise")
            r2.inputs["Scale"].default_value = 2.2
            r2.inputs["Detail"].default_value = 8
            l.new(tc.outputs["Object"], r2.inputs["Vector"])
            hs = n.new("ShaderNodeHueSaturation")
            hs.inputs["Color"].default_value = col
            mr = n.new("ShaderNodeMapRange")
            mr.inputs["To Min"].default_value = 1 - mancha
            mr.inputs["To Max"].default_value = 1 + mancha * .6
            l.new(r2.outputs["Fac"], mr.inputs["Value"])
            l.new(mr.outputs["Result"], hs.inputs["Value"])
            l.new(hs.outputs["Color"], b.inputs["Base Color"])
    return m


def pintura(nombre, color):
    return pbr(nombre, color, rugosidad=.32, barniz=1.0)


def cromo(nombre="cromo"):
    return pbr(nombre, "#D8DADC", rugosidad=.12, metal=1.0)


def goma(nombre="goma"):
    return pbr(nombre, "#17181A", rugosidad=.78, relieve=.25)


def luz(nombre, color, fuerza):
    """Emisor puro. La fuerza se anima en `Emission.Strength`."""
    m, n, l = nuevo(nombre)
    if n is None:
        return m
    n.remove(n["Principled BSDF"])
    e = n.new("ShaderNodeEmission")
    e.inputs["Color"].default_value = _color(color)
    e.inputs["Strength"].default_value = fuerza
    l.new(e.outputs[0], n["Material Output"].inputs["Surface"])
    return m


def cristal(nombre="cristal", tinte="#9FB4BC", paso=.82):
    """Vidrio fino sin refracción: transparente teñido y reflejo por Fresnel. Barato y sin ruido."""
    m, n, l = nuevo(nombre)
    if n is None:
        return m
    n.remove(n["Principled BSDF"])
    t = n.new("ShaderNodeBsdfTransparent")
    c = _color(tinte)
    t.inputs["Color"].default_value = (*[1 - (1 - x) * (1 - paso) * 2 if x < 1 else 1 for x in c[:3]], 1)
    g = n.new("ShaderNodeBsdfGlossy")
    g.inputs["Roughness"].default_value = .03
    f = n.new("ShaderNodeFresnel")
    f.inputs["IOR"].default_value = 1.5
    mx = n.new("ShaderNodeMixShader")
    l.new(f.outputs[0], mx.inputs[0])
    l.new(t.outputs[0], mx.inputs[1])
    l.new(g.outputs[0], mx.inputs[2])
    l.new(mx.outputs[0], n["Material Output"].inputs["Surface"])
    return m


def imagen(ruta, datos=False):
    im = bpy.data.images.load(ruta, check_existing=True)
    if datos:
        im.colorspace_settings.name = "Non-Color"
    return im
