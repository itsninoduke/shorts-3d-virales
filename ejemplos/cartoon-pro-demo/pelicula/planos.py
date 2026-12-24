"""«El radar»: historia propia de muestra del cartoon pro, atada a los tiempos de la voz (words.json)."""
import math, random
import bmesh, bpy
import numpy as np
from mathutils import Matrix, Vector
import biblioteca as bib
import efectos as fx
import figuras as fg
import materiales as mat
import mundo
import utileria as uti
import vehiculos as veh
from escena import luz_area
from rodaje import Coche, andador, aplaude, aqui, bebida, brillo, martilla, mazo, pala_mano, plano, rumbo, vaso

RX, RY, RE, RG = 4.55, 0.0, 1.25, -12                       # el radar: sitio, escala y giro (cara a los que vienen)
AMBAR = "#FFA31A"
PUNO = dict(dD=(1., 1., 0.))
fg.REPARTO.update(                                          # dos vecinos más: la afición no repite cara
    vecina={**fg.REPARTO["conductora"], "ropa": "ropa_hawaiana.png", "manga": "#18A79B", "mangaL": .42, "puno": "#FFE066", "pierna": "#6A44A0", "gorro": "rizos"},
    vecino={**fg.REPARTO["conductor"], "ropa": "ropa_rayas.png", "manga": "#FFF4E2", "mangaL": 1.0, "puno": "#2D4B8E", "pierna": "#38507A", "gorro": "calvo", "bigote": "#4A2A1A"})


# ───────────────────────────────────────────────────────────── ayudas
def tramo(s, a, b, curva="suave"):
    return fg.CURVAS[curva](min(max((s - a) / max(b - a, 1e-4), 0), 1))


def cuenta(arbol, operacion, *terminos):
    """Nodo de cálculo: cada término es un número fijo o la salida de otro nodo. Devuelve su resultado."""
    x = arbol.nodes.new("ShaderNodeMath"); x.operation = operacion
    for zocalo, termino in zip(x.inputs, terminos):
        if hasattr(termino, "is_output"): arbol.links.new(termino, zocalo)
        else: zocalo.default_value = termino
    return x.outputs[0]


def paso_suave(arbol, senal, desde, hasta):
    """Nodo que lleva `senal` de 0 a 1 entre `desde` y `hasta`, sin escalón."""
    paso = arbol.nodes.new("ShaderNodeMapRange"); paso.interpolation_type = "SMOOTHSTEP"
    for k, limite in ((1, desde), (2, hasta)): paso.inputs[k].default_value = limite
    arbol.links.new(senal, paso.inputs[0])
    return paso


def mira_hacia(arbol, rumbo_, desde, hasta):
    """Máscara de luz dibujada: vale 1 en las caras que miran hacia `rumbo_` y 0 en las que no."""
    normal, coseno = (arbol.nodes.new("ShaderNode" + k) for k in ("NewGeometry", "VectorMath"))
    coseno.operation = "DOT_PRODUCT"; coseno.inputs[1].default_value = Vector(rumbo_).normalized()
    arbol.links.new(normal.outputs["Normal"], coseno.inputs[0])
    return paso_suave(arbol, coseno.outputs["Value"], desde, hasta)


def de_canto(arbol, desde, hasta):
    """Máscara del contorno: vale 1 donde la superficie se ve de canto y 0 donde se ve de frente."""
    capa = arbol.nodes.new("ShaderNodeLayerWeight"); capa.inputs[0].default_value = .5
    return paso_suave(arbol, capa.outputs["Facing"], desde, hasta)


def pega_lamina(t, coche, chapa, nombre, material):
    """Convierte la lámina recién cortada (un bmesh) en una pieza más del coche."""
    bmesh.ops.recalc_face_normals(chapa, faces=list(chapa.faces)); chapa.verts.index_update()
    pieza = bib.malla(nombre, [v.co for v in chapa.verts], [[v.index for v in f.verts] for f in chapa.faces], material, t.s.collection, coche.r, suave=True)
    chapa.free(); coche.v.objetos.append(pieza)
    return pieza


def suelo(x, y):
    return mundo.alto_suelo(x, y)


def radar(t, y=RY, giro=RG, escala=RE, x=RX):
    r = t.pieza("uti_radar", x, y, giro=giro, escala=escala)
    for m in {m for o in uti._partes(r).partes.values() if o.type == "MESH" for m in o.data.materials if m}:      # fondo negro de verdad: con el cielo reflejado se lavaba y la cifra perdía fuerza
        for nom, col, rug, brillo in (("uti_led_apagado", "#171008", .85, .06), ("uti_visor_led", "#050607", .55, .12), ("uti_panel_negro", "#0C0D10", .55, .22)):
            if m.name.startswith(nom):
                b = m.node_tree.nodes["Principled BSDF"].inputs; b["Base Color"].default_value = mat._color(col); b["Roughness"].default_value = rug; b["Specular IOR Level"].default_value = brillo
    if t.clima in ("noche", "anochecer"):      # letras reflectantes, como en una señal de verdad: sin esto, de noche salían azul apagado
        o = uti._partes(r).partes["letras"]; o.data = o.data.copy(); m = o.data.materials[0].copy(); o.data.materials[0] = m
        b = m.node_tree.nodes["Principled BSDF"].inputs; b["Emission Color"].default_value = mat._color("#FFF6E4"); b["Emission Strength"].default_value = .42
    for pos, x0 in enumerate((-.21, .21)):      # cero sin barra: en un teléfono, el 30 se leía 38
        o = uti._partes(r).partes[f"cifra{pos}_0"]; o.data = o.data.copy(); b = bmesh.new(); b.from_mesh(o.data)
        zs = [v.co.z for v in b.verts]; zc = (min(zs) + max(zs)) / 2
        bmesh.ops.delete(b, geom=[v for v in b.verts if abs(v.co.x - x0) < .100 and abs(v.co.z - zc) < .125], context="VERTS"); b.to_mesh(o.data); b.free()
    return r


def marca(t, r, claves):
    """Cifras del radar: [(seg, n)]; n=None lo apaga."""
    for i, (s, n) in enumerate(claves):
        c = 0 if i == 0 else t.c(s)
        if n is None:
            for k, o in uti._partes(r).partes.items():
                if k.startswith("cifra"):
                    o.hide_render = o.hide_viewport = True
                    o.keyframe_insert("hide_render", frame=c); o.keyframe_insert("hide_viewport", frame=c)
        else:
            uti.poner_velocidad(r, n, c)


def sacude(t, r, golpes, grados=3.0):
    """El radar cimbrea sobre su poste con cada golpe de viento o de mazo."""
    b, g = tuple(r.raiz.location), r.raiz.rotation_euler.z
    def f(s):
        a = sum(grados * k * math.exp(-(s - q) * 5) * math.sin((s - q) * 34) for q, k in golpes if s > q)
        return dict(location=b, rotation_euler=(math.radians(a), math.radians(a * .6), g))
    t.anima(r.raiz, f)


def frena(c, seg, grados=5.0, dur=.5):
    """Clava el morro al frenar y devuelve la carrocería con un rebote."""
    f0 = c.f
    def f(s):
        x, y, z, g, cab, ala = f0(s); h = s - seg
        if h > 0:
            cab -= grados * min(h / .10, 1) * (1 if h < dur else math.exp(-(h - dur) * 7) * math.cos((h - dur) * 15))
        return x, y, z, g, cab, ala
    c.f = f; return c


def ralenti(c, fase=0.0, amp=1.0):
    """Motor acelerando en parado: el coche tiembla y se mece."""
    f0 = c.f
    def f(s):
        x, y, z, g, cab, ala = f0(s); k = amp * (.55 + .45 * math.sin(s * 9 + fase))
        return x, y, z + .010 * k * abs(math.sin(s * 41 + fase)), g, cab + .8 * k * math.sin(s * 23 + fase), ala + 1.1 * k * math.sin(s * 29 + fase)
    c.f = f; return c


def pinta(c, nombre, tono=.14, sat=.62, luz=1.05):
    """Repinta el coche girando el tono de su chapa: así el cupé de la abuela no es el del chico."""
    for o in c.v.objetos:
        for h in getattr(o, "material_slots", ()):
            m = h.material
            if not m or not m.name.startswith("veh_") or "_pintura" not in m.name: continue
            n = bpy.data.materials.get(f"{m.name}_{nombre}")
            if n is None:
                n = m.copy(); n.name = f"{m.name}_{nombre}"; l = n.node_tree.links; b = n.node_tree.nodes["Principled BSDF"].inputs["Base Color"]
                q = n.node_tree.nodes.new("ShaderNodeHueSaturation"); q.inputs["Hue"].default_value = tono; q.inputs["Saturation"].default_value = sat; q.inputs["Value"].default_value = luz
                if b.links: l.new(b.links[0].from_socket, q.inputs["Color"])
                else: q.inputs["Color"].default_value = b.default_value
                l.new(q.outputs[0], b)
            h.link = "OBJECT"; h.material = n
    return c


def tapado(t, p, cae=None):
    """Papel con un «?» que tapa el primer puesto de la pizarra; en `cae` se despega de una esquina y se va al suelo."""
    r, pon = _pieza("pro_papel"); r.parent = p.raiz; x0, z0 = .70, p.z[0] + .10
    pon("hoja", uti.prisma(uti.rect_redondo(1.42, .215, .012, -.70, -.10), -.004, .004), mat.pbr("pro_papel", "#FFF1C9", rugosidad=.9))
    pon("duda", uti.texto("¿ ? ? ?", .15, .004, "Rubik-700.ttf", centro=(-.70, -.006, -.10)), uti.esmalte("pro_letrero_rojo", "#C40A10", .3))
    def f(s):
        h = max(0., s - cae) if cae is not None else 0.; g = max(0., h - .16)
        return dict(location=(x0 - .9 * g, -.035 - .5 * g, z0 - 9. * g * g), rotation_euler=(1.2 * g, math.radians(-62 * tramo(h, 0., .16, "entra")) - 3. * g, 0.))
    t.anima(r, f)


def luz_radar(t, y=RY, fuerza=70, blink=None):
    """Resplandor ámbar que las cifras echan sobre quien se acerca."""
    l = luz_area("ambar", (RX - .15, y - .32, 1.95), (RX - .75, y - 3.4, 1.0), .8, fuerza, AMBAR)
    l.visible_camera = l.visible_glossy = False
    if blink:
        for k in t.claves():
            s = t.seg(k); l.data.energy = fuerza if s < blink or ((k - t.c(blink)) % 8) < 4 else fuerza * .22
            l.data.keyframe_insert("energy", frame=k)
    return l


# ───────────────────────────────────────────────────────────── utilería propia de esta historia
def _pieza(nombre):
    c, r = bib.raiz_nueva(nombre)
    def pon(n, g, m, s=False):
        return bib.malla(f"{nombre}_{n}", g[0], g[1], m, c, r, s)
    return r, pon


FILAS = (("1", "ABUELA", "99", "×12"), ("2", "CHICO", "99", "×3"), ("3", "OBRERA", "94", ""), ("4", "TALLER", "88", ""))


def pizarra(filas=FILAS, titulo="RÉCORDS", extra=None):
    """Pizarra de caballete con tiza. Cara a -Y, origen al pie. Cada letra es una malla: `letras[fila]` permite escribirla."""
    r, pon = _pieza("pro_pizarra")
    ma = uti.madera(); ne = mat.pbr("pro_pizarron", "#1F3A33", rugosidad=.85, relieve=.15, escala_relieve=9, mancha=.30)
    ti = mat.pbr("pro_tiza", "#FBF7EA", rugosidad=.95, emision="#FBF7EA", fuerza=.25); am = mat.pbr("pro_tiza_am", "#FFD23A", rugosidad=.95, emision="#FFD23A", fuerza=.3)
    ro = mat.pbr("pro_tiza_ro", "#FF6A55", rugosidad=.95, emision="#FF6A55", fuerza=.3)
    W, H, zc = 1.62, 1.50, 1.36
    pon("marco", uti.biselar(*uti.marco(uti.rect_redondo(W, H, .04, 0, zc), uti.rect_redondo(W - .13, H - .13, .02, 0, zc), -.035, .035), .008), ma)
    pon("tabla", uti.prisma(uti.rect_redondo(W - .12, H - .12, .02, 0, zc), -.005, .02), ne)
    for x in (-.62, .62):
        pon(f"pata{x > 0}", uti.cilindro((x, .02, 0), (x * .86, .05, 2.02), .030, 10), ma, True)
    pon("pata", uti.cilindro((0, .62, 0), (0, .06, 1.95), .026, 10), ma, True)
    pon("canto", uti.biselar(*uti.caja((W * .7, .10, .03), (0, -.05, zc - H / 2 - .01)), .006), ma)
    pon("titulo", uti.texto(titulo, .175, .006, "Rubik-700.ttf", ancho=W - .40, centro=(0, -.012, zc + .505)), am)
    P = [(-.55 + 1.1 * i / 9, zc + .385 + .010 * math.sin(i * 1.9)) for i in range(10)]
    pon("raya", uti.prisma([(x, z - .008) for x, z in P] + [(x, z + .008) for x, z in P[::-1]], -.012, -.006), am)
    letras = []
    todas = list(filas) + ([extra] if extra else [])
    paso = .205 if len(todas) > 4 else .235
    for i, fila in enumerate(todas):
        z = zc + .245 - i * paso; m = am if i == 0 else (ro if extra and i == len(todas) - 1 else ti); fl = []
        for txt, x, alto, tope in zip(fila, (-.66, -.51, .155, .415), (.150, .150, .165, .115), (.10, .60, .25, .21)):
            if not txt:
                continue
            V, F = uti.texto(txt, alto, .006, "Rubik-700.ttf", centro=(0, 0, 0)); V = np.asarray(V, float)
            w = np.ptp(V[:, 0]); k = min(1, tope / w); V[:, 0] = (V[:, 0] - V[:, 0].min()) * k + x; V[:, 1] -= .012; V[:, 2] += z
            fl.append(pon(f"f{i}_{len(fl)}", (V, F), m))
        letras.append(fl)
    p = bib.Pieza("pro_pizarra", r, [r, *r.children]); p.letras = letras; p.z = [zc + .245 - i * paso for i in range(len(todas))]
    return p


def tapa_tiza(t, p, fila, s0, s1, x0=-.70, x1=.76):
    """La fila aparece de izquierda a derecha: un recorte invisible la descubre al paso de la tiza."""
    V, F = uti.caja((3.0, .3, .30), (0, 0, 0)); ne = mat.pbr("pro_pizarron", "#1F3A33")
    c = bib.malla("pro_recorte", V, F, ne, t.s.collection); c.hide_render = True; c.display_type = "WIRE"; c.parent = p.raiz
    t.anima(c, lambda s: dict(location=(x0 + (x1 - x0) * tramo(s, s0, s1, "lineal") + 1.5, 0, p.z[fila])))
    for o in p.letras[fila]:
        m = o.modifiers.new("tiza", "BOOLEAN"); m.object = c; m.operation = "DIFFERENCE"; m.solver = "EXACT"
    return lambda s: x0 + (x1 - x0) * tramo(s, s0, s1, "lineal")


def letrero():
    """ESTO NO ES UN JUEGO sobre un poste. Cara a -Y, origen al pie."""
    r, pon = _pieza("pro_letrero")
    bl, ne, ro = uti.esmalte("pro_letrero_blanco", "#F6EFDC", .4), uti.esmalte("pro_letrero_negro", "#17130F", .5), uti.esmalte("pro_letrero_rojo", "#C40A10", .3)
    W, H, zc = 1.30, 1.16, 1.50
    pon("poste", uti.biselar(*uti.caja((.10, .08, 2.15), (0, .07, 1.0)), .01), uti.madera())
    pon("borde", uti.biselar(*uti.prisma(uti.rect_redondo(W, H, .07, 0, zc), -.005, .035), .008), ro)
    pon("tabla", uti.prisma(uti.rect_redondo(W - .10, H - .10, .045, 0, zc), -.018, 0), bl)
    pon("t1", uti.texto("ESTO NO ES", .24, .014, ancho=W - .24, centro=(0, -.018, zc + .30)), ne)
    pon("t2", uti.texto("UN", .15, .014, centro=(0, -.018, zc + .055)), ne)
    pon("t3", uti.texto("JUEGO", .40, .016, ancho=W - .24, centro=(0, -.018, zc - .26)), ro)
    return bib.Pieza("pro_letrero", r, [r, *r.children])


def puesto(cartel="JUGOS"):
    """Mostrador de madera con mantel a rayas, vasos y letrero. Frente a -Y, origen al pie."""
    r, pon = _pieza("pro_puesto")
    ma, bl, ro = uti.madera(), uti.esmalte("pro_puesto_crema", "#FFF1D2", .5), uti.esmalte("pro_puesto_rojo", "#D8261E", .4)
    pon("tapa", uti.biselar(*uti.caja((1.75, .62, .05), (0, 0, .80)), .010), ma)
    for x in (-.80, .80):
        for y in (-.24, .24):
            pon(f"pata{x}{y}", uti.caja((.07, .07, .80), (x, y, .40)), ma)
    for i in range(10):
        x = -.79 + i * .1755
        pon(f"tela{i}", uti.prisma([(x - .088, .16 + .035 * (i % 2)), (x + .088, .16 + .035 * (i % 2)), (x + .088, .80), (x - .088, .80)], -.335, -.322), ro if i % 2 else bl)
    pon("tabla", uti.biselar(*uti.prisma(uti.rect_redondo(1.12, .34, .04, 0, .50), -.372, -.338), .006), uti.esmalte("pro_puesto_azul", "#174C7E", .4))
    pon("letras", uti.texto(cartel, .23, .012, ancho=.94, centro=(0, -.372, .50)), bl)
    ps = [r, *r.children]
    for i, (x, y, c) in enumerate(((-.62, -.10, "#FF9A1F"), (-.40, .06, "#E5484D"), (.36, -.06, "#8BC34A"), (.60, .08, "#FF9A1F"))):
        v = vaso(c); v.raiz.parent = r; v.raiz.location = (x, y, .825); v.raiz.scale = (1.5,) * 3; ps += v.objetos if hasattr(v, "objetos") else list(v.raiz.children)
    return bib.Pieza("pro_puesto", r, ps)


def pancarta(texto, abajo=None, ancho=11.0, z=4.75, alto=1.35, cols=5):
    """Lona a cuadros de lado a lado de la carretera. Cara a -Y, origen en el eje del asfalto."""
    r, pon = _pieza("pro_pancarta")
    bl, ne, ro = uti.esmalte("pro_lona", "#FFFDF4", .55), uti.esmalte("pro_lona_negra", "#15120F", .55), uti.esmalte("pro_lona_roja", "#D3141B", .5)
    for x in (-ancho / 2, ancho / 2):
        pon(f"poste{x > 0}", uti.cilindro((x, .05, 0), (x, .05, z + alto * .62), .085, 16), ro, True)
        pon(f"bola{x > 0}", uti.bolita(.17, (x, .05, z + alto * .66), 16), uti.esmalte("pro_oro", "#FFC52E", .25), True)
    w = ancho - .3
    pon("lona", uti.prisma(uti.rect_redondo(w, alto, .03, 0, z), -.01, .01), bl)
    q = alto / 5
    for lado in (-1, 1):
        for i in range(cols):
            for j in range(5):
                if (i + j) % 2 == 0:
                    x = lado * (w / 2 - q * (i + .5)); zz = z - alto / 2 + q * (j + .5)
                    pon(f"c{lado}{i}{j}", uti.prisma([(x - q / 2, zz - q / 2), (x + q / 2, zz - q / 2), (x + q / 2, zz + q / 2), (x - q / 2, zz + q / 2)], -.018, -.012), ne)
    libre = w - 2 * (cols * q) - .5
    pon("t1", uti.texto(texto, alto * (.42 if abajo else .72), .02, ancho=libre, centro=(0, -.02, z + (alto * .20 if abajo else 0))), ro)
    if abajo:
        pon("t2", uti.texto(abajo, alto * .34, .02, ancho=libre, centro=(0, -.02, z - alto * .24)), ne)
    return bib.Pieza("pro_pancarta", r, [r, *r.children])


def al_viento(t, p, amp=.07, onda=2.3, cuelga=.10, hz=1.4):
    """La lona deja de ser una tabla: cuelga entre los postes y una onda la recorre. Dos formas, seno y coseno, con
    pesos que giran: la suma es una onda que viaja. Devuelve las piezas de tela (sin los postes)."""
    tela = [o for o in p.raiz.children if not any(k in o.name for k in ("poste", "bola"))]
    W = max(abs(v.co.x) for o in tela for v in o.data.vertices)
    for o in tela:
        o.data = o.data.copy(); b = bmesh.new(); b.from_mesh(o.data)
        x0, x1 = min(v.co.x for v in b.verts), max(v.co.x for v in b.verts)
        for x in np.arange(math.ceil(x0 / .12) * .12, x1 - 1e-4, .12):
            bmesh.ops.bisect_plane(b, geom=[*b.verts, *b.edges, *b.faces], plane_co=(x, 0, 0), plane_no=(1, 0, 0))
        for v in b.verts: v.co.z -= cuelga * (1 - (v.co.x / W) ** 2)
        b.to_mesh(o.data); b.free()
        for f in o.data.polygons: f.use_smooth = True
        o.data.set_sharp_from_angle(angle=.7)
        o.shape_key_add(name="base")
        for nombre, f, peso in (("seno", math.sin, lambda a: math.cos(a)), ("coseno", math.cos, lambda a: -math.sin(a))):
            k = o.shape_key_add(name=nombre); k.slider_min = -1.
            for i, v in enumerate(o.data.vertices):
                k.data[i].co = (v.co.x, v.co.y + amp * (.35 + .65 * (1 - (v.co.x / W) ** 2)) * f(2 * math.pi * v.co.x / onda), v.co.z)
            for c in t.claves():
                k.value = peso(2 * math.pi * hz * c / 30); k.keyframe_insert("value", frame=c)
    return tela


def bandera():
    """Bandera a cuadros. Origen en el puño, asta en Z, tela hacia +X con onda."""
    r, pon = _pieza("pro_bandera")
    pon("asta", uti.cilindro((0, 0, -.18), (0, 0, .95), .014, 10), uti.madera(), True)
    bl, ne = uti.esmalte("pro_lona", "#FFFDF4", .55), uti.esmalte("pro_lona_negra", "#15120F", .55)
    onda = lambda x: .055 * math.sin(x * 11) * min(x * 4, 1)
    for i in range(6):
        for j in range(4):
            V, F = [], []
            for a in range(5):
                x = (i + a / 4) * .115
                V += [(x, onda(x), .46 + j * .115), (x, onda(x), .46 + (j + 1) * .115)]
            F = [(2 * a, 2 * a + 2, 2 * a + 3, 2 * a + 1) for a in range(4)]
            pon(f"t{i}{j}", (V, F), ne if (i + j) % 2 else bl, True)
    return bib.Pieza("pro_bandera", r, [r, *r.children])


def tiza():
    r, pon = _pieza("pro_tizab")
    pon("barra", uti.cilindro((0, 0, -.05), (0, 0, .07), .012, 10), mat.pbr("pro_tiza_barra", "#FFC21A", rugosidad=.95), True)
    return bib.Pieza("pro_tizab", r, [r, *r.children])


def damero(cx, cy, giro=0., nx=12, ny=3, lado=.6, z=.045):
    """Línea de meta a cuadros pintada en el suelo, centrada en (cx, cy)."""
    r, pon = _pieza("pro_damero"); ne, bl = uti.esmalte("pro_salida_negra", "#15120F", .7), uti.esmalte("pro_salida_blanca", "#F4F0E4", .7)
    for i in range(nx):
        for j in range(ny):
            pon(f"q{i}_{j}", uti.caja((lado, lado, .01), (lado * (i - (nx - 1) / 2), lado * (j - (ny - 1) / 2), 0)), (ne, bl)[(i + j) % 2])
    r.location = (cx, cy, z); r.rotation_euler = (0, 0, math.radians(giro))
    return r


def grada(filas=3, ancho=3.5, fondo=.80, sube=.46):
    """Gradas de feria, rojas y blancas. Cara a -Y, origen al pie de la primera fila."""
    r, pon = _pieza("pro_grada")
    ro, bl = uti.esmalte("pro_grada_roja", "#C4161C", .4), uti.esmalte("pro_grada_blanca", "#EFE9DA", .4)
    for k in range(filas):
        h = .14 + sube * k
        pon(f"fila{k}", uti.biselar(*uti.caja((ancho, fondo, h + .3), (0, fondo * k, h / 2 - .15)), .015), (bl, ro)[k % 2])
        pon(f"canto{k}", uti.biselar(*uti.caja((ancho + .06, .07, .07), (0, fondo * (k - .5), h - .02)), .012), (ro, bl)[k % 2])
    return bib.Pieza("pro_grada", r, [r, *r.children])


# ─────────────────────────────────────────────── 1. Si pones un radar que le dice a cada conductor su velocidad, todos frenan.
@plano("01", 0.0, 1.25, lugar="radar", tipo="general", camara="mano",
       que="El sheriff, de pie encima del radar, lo clava en el arcén a pisotones y las cifras se encienden")
def p01(t):
    t.luz(az=215, al=42, giro=40, panorama=(110., 34., .014))
    # la cámara va baja y de frente: el sheriff contra el cielo, el poste entrando en la tierra abajo. Baja con cada pisotón
    def cam(z, mz, le, x=4.80, d=7.0):
        return (x, -d, z), (4.56, 0, mz), le
    t.camara([(0., *cam(2.60, 3.52, 41.)), (.10, *cam(2.55, 3.40, 41.2)), (.235, *cam(2.30, 2.62, 40.6), 0, "suave"), (.36, *cam(2.30, 2.71, 40.4)), (.47, *cam(2.30, 2.57, 40.6)),
              (.535, *cam(2.28, 2.11, 40.0), 0, "entra"), (.60, *cam(2.28, 2.06, 39.8)), (.80, *cam(2.22, 2.03, 39.0), 0, "suave"), (1.27, *cam(2.30, 2.27, 43.2), 0, "suave")], golpes=[(.20, .12), (.52, .20)], apertura=8.)
    t.s.render.motion_blur_shutter = .16             # con más obturador la cara se borra en los golpes
    t.mundo(arbol=False, evitar=[(RX, RY, .50), (RX + .1, -1.0, .55)], pisada=[(4.6, -.8, 1.3)])
    z0 = suelo(RX, RY); r = radar(t, escala=1.15)
    partes = uti._partes(r).partes               # el panel solar, más bajo (y el poste cortado a su altura): el sheriff pisa su canto de arriba sin salirse del cuadro
    partes["panel_solar"].location.z -= .24
    cu = partes["cuerpo"]; cu.data = cu.data.copy()
    for v_ in cu.data.vertices: v_.co.z = min(v_.co.z, 2.50)
    t.pieza("uti_monton", RX + .02, RY + .1, escala=1.0)
    hunde = lambda s: .55 - .45 * tramo(s, .155, .20, "entra") - .50 * tramo(s, .485, .535, "entra") + sum(.07 * math.exp(-(s - q) * 14) * math.sin((s - q) * 40) for q in (.20, .535) if s > q)
    def baja(s):
        a = sum(3.2 * k * math.exp(-(s - q) * 6) * math.sin((s - q) * 40) for q, k in ((.195, .7), (.53, 1.)) if s > q)
        return dict(location=(RX, RY, z0 + hunde(s)), rotation_euler=(math.radians(a), math.radians(a * .5), math.radians(RG)))
    t.anima(r.raiz, baja)
    marca(t, r, [(0, None), (.20, 8), (.535, 31), (.80, 45)])      # el primer pisotón la enciende y desde ahí solo sube; con «radar», 45
    cima, PY = z0 + 3.095, RY + .17                                 # el canto de arriba del panel solar y el sitio de las suelas
    # risa de loco: ojos como platos, cejas de malo y todos los dientes
    loco = dict(ojoE=1.30, pup=.62, cejaA=.40, cejaH=.14, cejaC=.2, bw=.37, ba=.72, bc=.30, bo=0., bd=1., bg=0., bl=1., feliz=0., lid=0., bt=0., tiembla=.25)
    # en el aire: rodillas arriba, las suelas por delante y los puños en alto
    aire = dict(cadera=.34, incl=(10., 0.), fI=(.17, -.12, .04), fD=(-.17, -.08, .08), rI=(.8, -.7, .1), rD=(-.8, -.7, .1), aI=14., aD=-14., puntaI=-22., puntaD=-14., mI=(.60, -.20, 1.20), mD=(-.60, -.20, 1.20), cI=(1., .2, -.3), cD=(-1., .2, -.3), hI=(.3, -.2, 1.), hD=(-.3, -.2, 1.), pI=(0., -1., 0.), pD=(0., -1., 0.), dI=(1., 1., 0.), dD=(1., 1., 0.))
    abajo = dict(cadera=.25, incl=(16., 0.), fI=(.165, 0., 0.), fD=(-.165, 0., 0.), rI=(1., -.45, .1), rD=(-1., -.45, .1), aI=14., aD=-14., puntaI=0., puntaD=0., mI=(.64, -.24, .50), mD=(-.64, -.24, .50), cI=(1., .2, 0.), cD=(-1., .2, 0.), hI=(.6, -.3, -.6), hD=(-.6, -.3, -.6), dI=(1., 1., 0.), dD=(1., 1., 0.))
    g = t.fig("sheriff", RX + .02, PY, z=cima, giro=4, escala=1.47, cab=(0., 24., 5.), gorro=(.0, 3., 0.), **aire, **loco); g.parpadea = False
    def monta(s):                                       # brincos cortos y siempre al mismo sitio: cae donde estaba
        if s < .155: z = hunde(s) + .02 + .07 * math.sin(math.pi * min(1., s / .16))
        elif s < .195: z = hunde(s) + .02 - .055 * tramo(s, .155, .19, "entra")
        elif s < .285: z = hunde(s) - .035                                      # plantado: cuadros 7, 8 y 9
        elif s < .485: u = (s - .285) / .20; z = hunde(s) - .035 * (1 - u) + .09 * 4 * u * (1 - u)
        else: z = hunde(s)
        g.base["pos"] = (RX + .02, PY, cima + z)
    t.cada.append(monta)
    pata, zapato = [1.], g._zapato                  # en la patada la bota se agranda hacia la cámara, como en los dibujos
    def bota(lado, F, Rf, tr):
        k = pata[0] if lado == "I" else min(pata[0], 1.32)
        C = F + Rf @ np.array((0., -.040, .046)); pz, ph = g.z.pon, g.h.pon
        g.z.pon = lambda c, Q: pz(c, C + (Q - C) * k); g.h.pon = lambda c, Q: ph(c, C + (Q - C) * k)
        zapato(lado, F, Rf, tr); g.z.pon, g.h.pon = pz, ph
    g._zapato = bota
    t.cada.append(lambda s: pata.__setitem__(0, 1.14 + .26 * (1 - tramo(s, .14, .20)) + .40 * tramo(s, .60, .66, "sale") * (1 - tramo(s, .72, .80))))
    g.en(.14, .05, "entra", **abajo)
    g.en(.19, .05, "sale", estira=.74).en(.285, .07, "sale", estira=1.12).en(.38, .10, "suave", estira=1.0)
    g.en(.285, .08, "sale", cab=(0., 24., -8.), **aire)
    g.en(.47, .05, "entra", **abajo)
    g.en(.525, .05, "sale", estira=.76).en(.58, .10, "muelle", estira=1.0)
    g.en(.36, .06, "suave", cadera=.34).en(.575, .06, "sale", cadera=.34)
    # el sombrero llega tarde a cada golpe
    g.en(.215, .06, "sale", gorro=(.11, -4., 4.)).en(.29, .14, "rebote", gorro=(.0, 3., 0.))
    g.en(.535, .06, "sale", gorro=(.10, -8., -7.)).en(.61, .18, "muelle", gorro=(-.02, 3., 0.))
    # tras el segundo golpe levanta una bota enorme hacia la cámara, puños en alto: sigue pisando
    g.en(.60, .07, "sale", cadera=.36, incl=(-2., -8.), fI=(.32, -.58, .34), rI=(.3, -1., .1), puntaI=-58., mI=(.62, -.14, 1.04), mD=(-.54, -.26, 1.28), cI=(1., .2, -.4), cD=(-1., .2, -.4), hI=(.5, -.3, .8), hD=(-.2, -.2, 1.), cab=(2., 20., 9.))
    g.en(.655, .045, "suave", fI=(.33, -.56, .41), incl=(-5., -10.), mI=(.58, -.14, 1.12), cab=(3., 12., 7.))       # la carga antes del último pisotón
    # baja la pierna en arco, los brazos se abren y bajan, y aplasta las rodillas al caer (cuadro 25: «radar»)
    g.en(.70, .095, "suave", fI=(.14, 0., 0.), fD=(-.14, 0., 0.), rI=(.35, -1., .05), rD=(-.35, -1., .05), puntaI=0.)
    g.en(.735, .065, "sale", cadera=.24, incl=(12., 0.), estira=.84)
    g.en(.70, .08, "lineal", mI=(.62, -.20, .82), mD=(-.62, -.20, .82), hI=(1., -.2, -.1), hD=(-1., -.2, -.1))
    g.en(.79, .05, "suave", mI=(.50, -.22, .52), mD=(-.50, -.22, .52))
    g.en(.74, .09, "suave", cara="orgullo", cab=(-4., 22., 4.), ojoE=1.12)
    g.en(.755, .033, "lineal", ojo=0.).en(.80, .04, "lineal", ojo=1.)                      # el cambio de cara grande, con parpadeo en medio
    g.en(.83, .08, "rebote", mI=(.215, -.10, .53), mD=(-.215, -.10, .53), cI=(1., .25, .15), cD=(-1., .25, .15), hI=(-.5, -.5, -.4), hD=(.5, -.5, -.4), pI=(-.6, .6, 0.), pD=(.6, .6, 0.), dI=(.8, .5, 0.), dD=(.8, .5, 0.))
    g.en(.81, .07, "sale", estira=1.09, cadera=.425, incl=(2., 0.)).en(.88, .08, "suave", estira=.99)
    g.en(.82, .08, "sale", cab=(-6., 6., 6.))
    # ya encendido: hincha el pecho y se toca el ala del sombrero
    g.en(.91, .12, "suave", incl=(-9., 0.), estira=1.09, cab=(-9., -2., 7.))
    saludo = dict(mD=(-.50, -.34, 1.17), hD=(.86, -.05, .42), pD=(.15, -.45, -.88), cD=(-1., .1, -.15), dD=(.04, 0., 0.))
    g.en(.89, .05, "suave", mD=(-.52, -.22, .62), dD=(.3, .2, 0.))                  # anticipa: la mano sale del cinturón
    g.en(.94, .07, "sale", **saludo)                                                # cuadro 31: mano abierta al ala
    g.en(.99, .06, "sale", gorro=(-.02, 4., -6.), cab=(-6., 8., 6.), cara="orgullo")
    g.en(1.08, .07, "suave", cab=(-7., 2., 8.), estira=1.12)
    g.en(1.17, .08, "sale", mD=(-.68, -.36, 1.12), hD=(.55, -.15, .80), cab=(-6., 9., 5.), estira=1.06, cara="feliz")     # y la suelta hacia fuera
    # terrones que saltan y un polvo bajo y corto: el poste se ve entrar
    rng = random.Random(11); tierra = uti._tierra(); mh = fx._mat_bocanada("#D9C39A", .85); nido = fx._vacio("pro_polvo01")
    px, py = RX + .03, RY + .12
    for n_, (q, k, cuantos) in enumerate(((.195, .8, 18), (.53, 1.15, 28))):
        for i in range(cuantos):
            R_ = (.028 + .050 * rng.random() ** 2) * (.8 + .3 * k)
            V = [np.array(v, float) * R_ * (.65 + .7 * rng.random()) for v in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))]
            o = bib.malla(f"pro_terron{n_}_{i}", [tuple(v) for v in V], [(0, 2, 4), (2, 1, 4), (1, 3, 4), (3, 0, 4), (2, 0, 5), (1, 2, 5), (3, 1, 5), (0, 3, 5)], tierra, t.s.collection)
            a = rng.uniform(0, math.tau); v = rng.uniform(.8, 2.6) * k; vz = rng.uniform(1.8, 4.6) * k; giro = (rng.uniform(-14, 14), rng.uniform(-14, 14))
            def vuela(s, q=q, a=a, v=v, vz=vz, giro=giro):
                h = max(0., s - q); z = z0 + .08 + vz * h - 6.5 * h * h; hv = h
                if z < z0 + .04: hv = min(h, (vz + math.sqrt(vz * vz + 26 * .04)) / 13.0); z = z0 + .04
                c = math.cos(a) * (.20 + v * hv); d_ = math.sin(a) * (.14 + v * hv * .6) - .10
                e = .001 if s < q else 1.
                return dict(location=(px + c, py + d_, z), rotation_euler=(giro[0] * hv, giro[1] * hv, a), scale=(e, e, e))
            t.anima(o, vuela)
        humo = [(fx._nueva_bocanada("fx_p01", mh, nido, rng), i / 12 * math.tau + rng.uniform(-.2, .2), [rng.random() for _ in range(5)]) for i in range(12)]
        def polvo(s, q=q, k=k, humo=humo):
            h = s - q
            for o, a, w in humo:
                if h < 0 or h > .34: fx._ocultar(o); continue
                e = 1 - math.exp(-(h + .02) * 14)
                d_ = .25 + (.55 + .35 * w[0]) * k * e
                p = Vector((px + math.cos(a) * d_, py + math.sin(a) * d_ * .55, z0 + .07 + .16 * w[1] * e))
                v = 1 - tramo(h, .12, .34)
                fx._poner_bocanada(o, p, (.09 + .09 * w[2]) * k * (.6 + .4 * e) * (.55 + .45 * v), .9 * v, 1 - v, .3 + .6 * w[3], (w[0] * 6, w[1] * 6, w[4] * 6 + 4 * h))
        t.cada.append(polvo)
    flash = luz_area("encendido", (RX, RY - 1.3, 1.5), (RX, RY, 1.3), .7, 0., AMBAR); flash.visible_camera = flash.visible_glossy = False
    for k in t.claves():
        h = t.seg(k) - .80; flash.data.energy = 0. if h < 0 else 24. + 110. * math.exp(-h * 9); flash.data.keyframe_insert("energy", frame=k)
    brillo(t, (RX - .62, -.30, 1.45), .80, .46, .27, "#FFF3C4")
    brillo(t, (RX + .56, -.30, 2.32), .93, .40, .26)


@plano("02", 1.25, 2.55, lugar="carretera", tipo="general", camara="mano",
       que="Un coche pasa volando junto al radar y las cifras suben hasta setenta y dos; el sheriff, delante, señala el número con el dedo")
def p02(t):
    t.luz(az=215, al=42, giro=48)
    # abre girada hacia la carretera, para ver venir el coche desde el fondo; cuando pasa, el latigazo la devuelve al radar
    t.camara([(1.25, (4.30, -7.90, 2.05), (3.72, 0, .86), 35.), (1.68, (4.30, -7.84, 2.02), (3.72, 0, .86), 36.), (1.87, (4.29, -7.76, 2.00), (3.90, 0, .86), 36.5), (2.03, (4.28, -7.74, 2.00), (4.46, 0, .84), 37.5), (2.55, (4.28, -7.66, 1.99), (4.40, 0, .86), 37.4)], golpes=[(1.86, .12)], apertura=7.)
    t.s.render.motion_blur_shutter = .22
    t.mundo(arbol=False, evitar=[(RX, RY, .4)], pisada=[(5.4, -.7, .8)])
    r = radar(t, escala=1.45); marca(t, r, [(0, 45), (1.40, 51), (1.52, 58), (1.64, 66), (1.76, 72)]); sacude(t, r, [(1.87, 1.)], 3.2)
    uti.parpadear_velocidad(r, t.c(2.20), t.n, 8)
    # el mismo familiar plateado del 3, el 4 y el 5, con ella al volante: viene de frente desde el fondo, con los faros dados,
    # a velocidad constante, y en el 19 cruza el cuadro como un tiro
    VX, V_ = 2.45, 39.
    c = Coche(t, "suv").ruta([(1.25, VX, -4.6 + (1.85 - 1.25) * V_, 180), (2.55, VX, -4.6 + (1.85 - 2.55) * V_, 180)])
    d = c.sube("conductora", "silba", pos=(0., 0., -.018)); d.parpadea = False
    for o in bpy.data.objects:
        if o.name.startswith("conductora"): o.visible_glossy = False
    c.hornear(); c.luces(faros=9.)
    rng = random.Random(21); mh = fx._mat_bocanada("#E9DCC0", .8); nido = fx._vacio("pro_estela02")      # la estela: una nube seguida por donde pasó, no bolitas sueltas
    estela = [(fx._nueva_bocanada("fx_p02", mh, nido, rng), -8.0 + i * .34, [rng.random() for _ in range(5)]) for i in range(46)]
    def polvareda(s):
        for o, y_, q in estela:
            h = s - (1.85 + (-4.6 - y_) / V_) - .035                    # nace justo detrás del coche
            if h < 0 or h > .55: fx._ocultar(o); continue
            e = 1 - math.exp(-h * 10); v = 1 - tramo(h, .14, .55)
            p = Vector((VX - .25 + (q[0] - .5) * 1.1 - .25 * e, y_ + (q[1] - .5) * .4, .12 + .34 * q[2] * e))
            fx._poner_bocanada(o, p, (.20 + .24 * e) * (.7 + .6 * q[3]) * (.4 + .6 * v), .55 * v, 1 - v, .3 + .6 * q[4], (q[0] * 6, q[1] * 6, q[2] * 6 + 2 * h))
    t.cada.append(polvareda)
    fx.hojas_cayendo((3.9, -4.3, .7), t.c(1.84), t.n, cantidad=26, radio=.8, color="#C9A24A", tam=.09, suelo=suelo(3.9, -4.3))
    E = 1.02
    g = t.fig("sheriff", 4.41, -4.40, giro=-12, escala=E, cara="orgullo", mI=(.215, -.10, .60), hI=(-.5, -.5, -.4), mD=(-.24, -.10, .56), hD=(-.3, -.3, -.9), cab=(6., 2., 0.)); g.parpadea = False
    tubo0 = g._tubo                                                                 # índice estirado más largo, para que se lea que señala
    def tubo_largo(clave, Q, r, gr, tapas=3):
        if clave == "dedoD0" and ((Q[-1] - Q[0]) ** 2).sum() ** .5 > .9 * (((Q[1:] - Q[:-1]) ** 2).sum(1) ** .5).sum():
            Q = Q[0] + (Q - Q[0]) * 1.85
        if clave == "dedoD3" and Q[0][2] > .85:                                    # pulgar cruzado sobre los dedos recogidos: puño que señala
            _, f_, p_, g_ = g.manos["D"]; v = .45 * f_ - .90 * g_
            base = Q[0] - p_ * .048 - g_ * .010 + f_ * .016
            Q = base + v * (((Q - Q[0]) ** 2).sum(1) ** .5)[:, None] * 1.15
        tubo0(clave, Q, r, gr, tapas)
    g._tubo = tubo_largo
    g.en(1.30, .10, "sale", cab=(-42., 3., 0.), mira=(-.85, 0.), cara="sonrie")      # oye venir el coche
    g.en(1.52, .10, "rebote", cara="ilusion", mira=(-.7, .1), cab=(-24., -2., -4.), estira=.95)
    g.en(1.72, .07, "sale", estira=1.04, cab=(-30., -4., -4.))
    # las cifras: brinco, puño de gusto, impulso abajo y el brazo sube por fuera (cuadros 13 a 19) hasta apuntar al 72
    g.en(1.60, .06, "sale", mD=(-.34, -.30, .86), hD=(.1, -.6, .8), pD=(1., 0., 0.), dD=(1., .9, 0.))
    g.en(1.66, .045, "suave", mD=(-.50, -.26, .72), hD=(-.5, -.3, -.3))
    g.en(1.705, .045, "lineal", mD=(-.68, -.20, .98), hD=(.1, -.1, 1.), pD=(0., 1., 0.), dD=(1., .15, 1.))
    g.en(1.75, .045, "lineal", mD=(-.69, -.18, 1.32), hD=(.45, 0., .89))
    g.en(1.795, .05, "sale", mD=(-.45, -.22, 1.73), hD=(.82, -.05, .57))
    g.en(1.74, .09, "sale", cara="asombro", cab=(-6., 17., -5.), mira=(.45, .9), estira=.98)             # el 72: levanta la cara y lo señala
    # cuadro 20: el rebufo del coche le arranca el sombrero hacia la carretera; suelta el gesto, se estira y lo caza por el ala
    g.en(1.865, .05, "sale", cara="susto", incl=(-3., -9.), estira=.86, cab=(-14., -4., 8.), mira=(-.8, .6))
    g.en(1.875, .06, "sale", mD=(-.78, -.24, 1.57), hD=(-.55, -.1, .83), pD=(0., 1., 0.), dD=(0., 0., 0.))
    g.en(1.95, .06, "entra", mD=(-.75, -.26, 1.38), hD=(-.2, -.2, .96), dD=(1., .8, 0.))
    g.en(1.93, .08, "suave", cara="asombro", cab=(-30., 6., 10.), mira=(-.9, .5), estira=1.05, incl=(-2., -11.))
    g.en(2.03, .07, "sale", cara="feliz", cab=(-10., 0., 3.), incl=(0., -3.), mira=(0., 0.))
    # cuadros 27-29: con las dos manos en las alas se lo encaja de un tirón
    g.en(2.055, .045, "lineal", mD=(-.56, -.27, 1.54), hD=(-.3, -.2, .93))
    g.en(2.10, .04, "sale", mD=(-.37, -.29, 1.40), hD=(.35, -.2, .91), pD=(.9, .3, -.2))
    g.en(2.03, .04, "lineal", mI=(.45, -.24, .90), hI=(.6, -.3, .2), dI=(.3, .2, 0.))
    g.en(2.07, .05, "sale", mI=(.40, -.29, 1.42), hI=(-.35, -.2, .91), pI=(-.9, .3, -.2), dI=(1., .8, 0.))
    g.en(2.10, .035, "sale", cara="orgullo", estira=1.08, cab=(0., 6., 0.), incl=(0., 0.))
    g.en(2.145, .04, "entra", mD=(-.34, -.29, 1.21), mI=(.34, -.29, 1.21), estira=.84, cab=(0., -13., 0.))
    g.en(2.145, .033, "lineal", ojo=0.).en(2.215, .04, "lineal", ojo=1.)
    g.en(2.19, .07, "rebote", estira=1.05, cab=(0., 8., -6.))
    # del 30 al 38: suelta, toma impulso y vuelve a señalar, pícaro; mira la cifra, se ríe y le da dos toques al aire
    g.en(2.19, .045, "suave", mI=(.46, -.24, 1.05), hI=(.4, -.3, -.5), pI=(-.6, .6, 0.), dI=(.35, .2, 0.), mD=(-.55, -.25, 1.10), hD=(.1, -.1, 1.), dD=(1., .15, 1.), pD=(0., 1., 0.))
    g.en(2.235, .08, "sale", mI=(.215, -.10, .60), hI=(-.5, -.5, -.4))
    g.en(2.230, .065, "sale", mD=(-.44, -.22, 1.74), hD=(.82, -.05, .57))
    g.en(2.23, .08, "sale", cara="picaro", cab=(-8., 6., -9.), mira=(0., 0.), incl=(0., 3.))
    # dos toques hacia la cifra (33 y 36): coge aire hacia atrás y pica hacia el 7 con todo el cuerpo
    g.en(2.262, .022, "suave", mD=(-.62, -.22, 1.62), estira=.93, incl=(0., -1.))
    g.en(2.286, .030, "entra", mD=(-.40, -.22, 1.80), estira=1.08, incl=(0., 10.), cara="ilusion", cab=(-20., 14., -6.), mira=(.5, .9))
    g.en(2.336, .048, "suave", mD=(-.62, -.22, 1.62), estira=.93, incl=(0., -1.), cab=(-2., 2., -8.), cara="picaro", mira=(0., 0.))
    g.en(2.386, .030, "entra", mD=(-.40, -.22, 1.80), estira=1.08, incl=(0., 10.), cara="feliz", cab=(-18., 13., -4.))
    g.en(2.43, .07, "suave", mD=(-.48, -.22, 1.73), estira=.99, incl=(0., 4.), cab=(2., 5., 6.))
    def vuelo(s):                                           # cuánto se ha ido el sombrero de su cabeza: (lado, alto, giro)
        K = (1.865, 1.915, 1.965, 2.01, 2.055, 2.10, 2.14)
        return (float(np.interp(s, K, (0., -.26, -.42, -.41, -.24, 0., 0.))), float(np.interp(s, K, (0., .09, .12, .02, .17, .06, 0.))),
                float(np.interp(s, K, (0., -20., -36., -22., -12., 0., 0.))))
    def sombrero(s):                                        # el tirón lo hunde hasta las cejas y rebota
        h = .03 * tramo(s, 1.85, 1.90) - .03 * tramo(s, 2.0, 2.1) - .085 * tramo(s, 2.145, 2.185, "entra") + .15 * tramo(s, 2.20, 2.27, "sale")
        g.base["gorro"] = (h, 3. + 7. * tramo(s, 1.85, 1.915) - 10. * tramo(s, 2.0, 2.10), 0.)
    t.cada.append(sombrero)
    def al_viento(s, fig):
        dx, dz, ang = vuelo(s)
        if abs(dx) + abs(dz) < 1e-4: return
        c0 = fig.sombrero[0].matrix_world.translation.copy()
        M = Matrix.Translation((c0.x + dx, c0.y - .06 * min(1., -dx * 3), c0.z + dz)) @ Matrix.Rotation(math.radians(ang), 4, "Y") @ Matrix.Translation((-c0.x, -c0.y, -c0.z))
        for o in fig.sombrero: o.matrix_world = M @ o.matrix_world
        w = tramo(s, 1.955, 1.992) * (1 - tramo(s, 2.095, 2.135))      # desde el 24 los dedos cierran en el ala y la mano lo trae
        if w <= 0: return
        ala = next(o for o in fig.sombrero if "ala" in o.name)
        V = [ala.matrix_world @ v.co for v in ala.data.vertices]
        borde = min(V, key=lambda v: v.x)
        mano = fig.mano_mundo("D").translation
        ojo = Vector((4.28, -7.70, 2.0)); k = (borde.y - ojo.y) / (mano.y - ojo.y)
        meta = ojo + (mano - ojo) * k                                  # la mano, vista desde la cámara, a la hondura del ala
        T = Matrix.Translation(((meta.x - .075 - borde.x) * w, 0., (meta.z - borde.z) * w))
        for o in fig.sombrero: o.matrix_world = T @ o.matrix_world
    g.extras.append(al_viento)
    for o in g.sombrero: g.agarra(o, "D", None, 1e9, 1e9)


@plano("03", 2.55, 3.45, lugar="cabina", tipo="primer_plano", camara="dolly",
       que="La conductora ve su velocidad y se le abren los ojos como platos; enseguida pondrá cara de santa")
def p03(t):
    t.luz(az=250, al=44, giro=180, panorama=(90., 20., .02))
    c = Coche(t, "suv").ruta([(2.4, 1.9, -30), (2.9, 1.9, -20), (3.5, 1.9, -11)])
    d = c.sube("conductora", "silba", pos=(0., 0., -.11))             # un poco más hundida: hace sitio a la aureola bajo el techo
    for o in bpy.data.objects:                                           # que no se repita en los cristales
        if o.name.startswith("conductora"): o.visible_glossy = False
    # primerísimo plano: la cara manda, el volante abajo y el capó casi fuera
    t.camara([(2.55, (.20, 2.42, 1.73), (-.37, .30, 1.34), 61), (2.79, (.18, 2.38, 1.72), (-.37, .30, 1.318), 63), (2.87, (.14, 2.26, 1.67), (-.37, .30, 1.282), 70, -3, "sale"),
              (3.45, (.04, 2.12, 1.66), (-.39, .30, 1.272), 69, -4)], sigue=c, apertura=4., golpes=[(2.81, .035)])
    t.mundo(arbol=False); c.hornear()
    v = c.v["volante"]; v.location.z -= .045
    for m, k in (("mI", 1), ("mD", -1)): d.base[m] = tuple(np.array(d.base[m]) + (.085 * k, -.03, -.045))      # manos separadas y aro bajo: la boca siempre limpia
    l = luz_area("cabina", (-.37, 1.0, 1.75), (-.37, .55, 1.0), .5, 60, "#FFF1D6"); l.parent = c.r; l.visible_camera = l.visible_glossy = False
    # 1) silba sin prisa, la cabeza al ritmo
    d.en(2.53, .001, "corte", cab=(8., 3., 9.)).en(2.54, .11, "suave", cab=(-7., 6., -9.), estira=.73).en(2.66, .11, "suave", cab=(5., 3., 7.), estira=.70, mira=(-.6, 0.))
    # 2) ve el número: ojos como platos, el pelo salta hacia delante, las manos se crispan
    d.en(2.78, .08, "sale", cara="susto", mira=(-.62, .12), ojoE=1.42, pup=.70, cab=(-13., -4., 3.), estira=.735, tiembla=.7)
    d.en(2.80, .07, "sale", gorro=(.018, -17., 0.)).en(2.88, .22, "muelle", gorro=(0., 0., 0.))
    d.en(2.80, .06, "sale", dI=(1., 1., 0.), dD=(1., 1., 0.), mI=tuple(np.array(d.base["mI"]) + (.035, 0., .05)), mD=tuple(np.array(d.base["mD"]) + (-.035, 0., .05)))
    # 3) cara de santa: tres cuadros de camino con un parpadeo en medio; sonrisa, gotita, y de reojo al radar
    d.en(2.98, .14, "suave", cara="sonrie", mira=(0., .55), ojoE=1.14, pup=1.5, bc=.46, bw=.25, cejaH=.30, cejaA=-.20, sudor=1.5, tiembla=0.)
    d.en(2.99, .13, "suave", cab=(5., 2., -11.), estira=.70)
    d.en(3.005, .03, "lineal", ojo=0.).en(3.072, .045, "lineal", ojo=1.)
    d.en(3.19, .06, "sale", mira=(-.95, .0)).en(3.30, .05, "sale", mira=(.0, .2))
    # y ya se viene hacia delante (el frenazo del plano siguiente), solo a medias: la boca entera y la sonrisa de santa hasta el corte
    d.en(3.28, .15, "suave", incl=(4., 0.), cab=(4., 4., 6.), estira=.72)                    # ladea la cabeza al otro lado
    d.en(3.31, .033, "lineal", ojo=0.).en(3.375, .05, "lineal", ojo=1.)                       # y un parpadeo de santa
    d.parpadea = False
    for n_t, xt in (("a", -.80), ("b", .80)):              # dos tapas oscuras por dentro de las ventanillas: por el montante asomaba una raya de hierba
        r_t, pon_t = _pieza(f"pro_fondo03{n_t}"); r_t.parent = c.r
        pon_t("tapa", uti.prisma(uti.rect_redondo(1.5, .56, .02, 0., 1.27), -.004, .004), mat.pbr("pro_fondo03", "#0A1018", rugosidad=1.0)); r_t.location = (xt, -.10, 0.); r_t.rotation_euler = (0, 0, math.pi / 2)
    # silbido: dos corcheas que salen de la boca
    blanca = fx._plano("#FFFFFF")
    for i, (nace, x0, z0_) in enumerate(((2.50, -.12, 1.19), (2.63, -.08, 1.11))):
        r_, pon = _pieza(f"pro_nota{i}"); r_.parent = c.r
        pon("cabeza", uti.bolita(.026, (0, 0, 0), 14), blanca); pon("palo", uti.cilindro((.022, 0, .0), (.022, 0, .105), .0065, 8), blanca); pon("cola", uti.cilindro((.022, 0, .105), (.062, 0, .068), .0085, 8), blanca)
        def vuela(s, nace=nace, x0=x0, z0_=z0_, i=i):
            h = s - nace; k = 0. if h < 0 or s > 2.80 else min(1., h / .06)
            return dict(location=(x0 + .34 * h + .02 * math.sin(h * 18), .62, z0_ + .55 * h), scale=(max(k, 1e-4),) * 3, rotation_euler=(0., .22 * math.sin(h * 14 + i * 2), 0.))
        t.anima(r_, vuela)
        def quita(s, r_=r_, nace=nace):
            for o in r_.children: o.hide_render = not (nace <= s < 2.80)
        t.cada.append(quita)
    # el resplandor ámbar del radar le cruza la cara
    amb = luz_area("ambar", (.9, 1.3, 1.6), (-.37, .35, 1.32), .45, 0., "#FF6A00"); amb.parent = c.r; amb.visible_camera = amb.visible_glossy = False
    x0_amb = amb.location.x
    for k in t.claves():
        s = t.seg(k); h = s - 2.79
        g_ = 0. if h < 0 else 1. - tramo(s, 2.84, 3.02)                  # un destello: entra en el 9 y en el 16 ya se fue
        amb.data.energy = 230. * g_
        l.data.energy = 60. - 38. * g_; l.data.keyframe_insert("energy", frame=k)
        amb.data.keyframe_insert("energy", frame=k)
        amb.location.x = x0_amb - .9 * tramo(s, 2.80, 3.05); amb.keyframe_insert("location", frame=k)
    # la aureola de santa: oro plano con su línea de tinta, como el resto de la figura
    e = t.cabeza(d)
    def aro(nombre, R1, R2, m, padre, N=48, M=8):
        V = [((R1 + R2 * math.cos(j / M * math.tau)) * math.cos(i / N * math.tau), (R1 + R2 * math.cos(j / M * math.tau)) * math.sin(i / N * math.tau) * .9, R2 * math.sin(j / M * math.tau)) for i in range(N) for j in range(M)]
        F = [(i * M + j, ((i + 1) % N) * M + j, ((i + 1) % N) * M + (j + 1) % M, i * M + (j + 1) % M) for i in range(N) for j in range(M)]
        return bib.malla(nombre, V, F, m, t.s.collection, padre, True)
    halo = aro("pro_aureola", .150, .021, fx._plano("#FFF000"), e)
    tinta = fx._plano("#2A1400")
    cantos = [aro("pro_aureola_t0", .150 + .020, .0055, tinta, halo), aro("pro_aureola_t1", .150 - .020, .0055, tinta, halo)]
    for o_ in (halo, *cantos): o_.visible_shadow = o_.visible_diffuse = o_.visible_glossy = False
    def aureola(s):                                             # dentro de la cabina, pegada a la coronilla, y con la sonrisa ya puesta
        h = s - 3.12; k = 1e-4 if h < 0 else fg.CURVAS["rebote"](min(1., h / .14))
        cae = .05 * (1 - min(1., max(h, 0.) / .10))
        return dict(location=(.0, -.12, .281 + cae + (.006 * math.sin(h * 20) if h > .14 else 0.)), scale=(k * .80,) * 3, rotation_euler=(math.radians(20), math.radians(-9 + 5 * math.sin(h * 11)), 0.))
    t.anima(halo, aureola)
    def quita_halo(s):
        for o_ in (halo, *cantos): o_.hide_render = s < 3.12
    t.cada.append(quita_halo)


@plano("04", 3.45, 4.54, lugar="radar", tipo="general", camara="dolly",
       que="El coche frena de golpe al pasar el radar: derrapa con las luces de freno encendidas, deja dos huellas negras detrás y las cifras bajan a veintiocho")
def p04(t):
    t.luz(az=215, al=42, giro=20)
    cx, cy = 3.68, -6.75
    t.camara([(3.45, (cx, cy, 2.05), (cx, cy + 6.0, .60), 23.0), (3.60, (cx - .04, cy, 2.05), (cx - .08, cy + 6.0, .60), 22.3), (3.78, (cx - .04, cy, 2.05), (cx - .10, cy + 6.0, .62), 21.6), (4.02, (cx, cy + .14, 2.04), (cx, cy + 6.0, .60), 22.6), (4.54, (cx, cy + .22, 2.03), (cx, cy + 6.0, .61), 22.9)],
             golpes=[(3.72, .11)], apertura=7., foco=(3.6, -1.6, 1.1))
    t.s.render.motion_blur_shutter = .2
    t.mundo(arbol=False, evitar=[(5.15, -1.2, .4)], pisada=[(4.4, -3.7, .7)])
    r = radar(t, x=5.03, y=-1.2, escala=1.42); marca(t, r, [(0, 72), (3.72, 64), (3.78, 51), (3.84, 39), (3.90, 28)])
    GF, FX, FY = 48., 2.35, 0.75                          # rumbo y sitio donde se clava: cola hacia la cámara, morro hacia la izquierda
    c = Coche(t, "suv").ruta([(3.3, 1.72, -9.0, 0), (3.45, 1.74, -5.2, 2), (3.54, 1.80, -3.3, 6), (3.64, 1.95, -1.7, 15), (3.76, FX - .18, FY - 1.05, GF * .55), (3.90, FX - .04, FY - .22, GF * .92), (4.04, FX, FY, GF + 6), (4.18, FX, FY + .03, GF), (4.70, FX, FY + .03, GF)])
    c.sin_ventana(); frena(c, 3.72, 4.0, .20).hornear()
    for k in t.claves(): veh.encender(c.v, "pilotos", 3.0 if t.seg(k) > 3.60 else .3, k)
    e, q = 1.42, np.array((.15, -.02, .14))
    d = c.sube("conductora", "susto", cab=(85., 2., -8.), torsion=45., escala=e, pos=tuple(q), incl=(8., 16.), estira=.80, ojoE=1.36, pup=1.35, sudor=1.)
    d.base["fI"], d.base["fD"] = (.02, -.20, -.20), (-.16, -.20, -.20); d.parpadea = False
    for o in bpy.data.objects:                                           # que la blusa de rayas no se repita en la chapa
        if o.name.startswith("conductora"): o.visible_glossy = False
    ne = mat.pbr("pro_goma04", "#242024", rugosidad=1.0, mancha=.5); bs = ne.node_tree.nodes["Principled BSDF"].inputs; bs["Alpha"].default_value = .80; bs["Specular IOR Level"].default_value = 0.
    huella = {}; rI, rD = (np.array(c.punto(4.3, (lado * .80, -1.45, 0.)))[:2] for lado in (-1, 1))      # donde quedan las dos gomas de atrás
    for j, pts in enumerate((((3.62, -6.1), (3.02, -3.3), (rD[0] - .95, rD[1] - 1.55), tuple(rD)), ((3.02, -6.1), (2.10, -3.5), (rI[0] - .95, rI[1] - 1.45), tuple(rI)))):   # dos frenadas: suben desde abajo del cuadro, se abren con el derrape y acaban en las gomas traseras
        p0, p1, p2, p3 = (np.array(p) for p in pts); huella[1 - 2 * j] = (p0, p1, p2, p3); u = np.linspace(0, 1, 60)[:, None]
        P = (1 - u) ** 3 * p0 + 3 * u * (1 - u) ** 2 * p1 + 3 * u ** 2 * (1 - u) * p2 + u ** 3 * p3
        D = np.gradient(P, axis=0); D /= np.linalg.norm(D, axis=1)[:, None]; N = np.stack((-D[:, 1], D[:, 0]), 1) * .078
        for k in range(len(P) - 1):
            v = [(*p_, .036 if abs(p_[0]) < 4.0 else suelo(*p_) + .008) for p_ in (P[k] + N[k], P[k] - N[k], P[k + 1] - N[k + 1], P[k + 1] + N[k + 1])]
            o = bib.malla(f"pro_goma04_{j}_{k}", v, [(0, 1, 2, 3)], ne, t.s.collection)
            ym = (P[k][1] + P[k + 1][1]) / 2; pasa_ = next((f_ for f_ in range(t.c(3.45) + 4, t.c(3.92)) if c.punto(t.seg(f_), (0., -1.45, 0.)).y > ym + .10), t.c(3.92))   # la huella nace detrás de la rueda trasera
            o.hide_render = True; o.keyframe_insert("hide_render", frame=0); o.hide_render = False; o.keyframe_insert("hide_render", frame=max(pasa_, t.c(float(np.interp((k + 1) / 59, (0, .72, 1), (3.50, 3.70, 3.92))))))
    import random                                         # humo que sigue saliendo de las cuatro gomas cuando ya está clavado
    rng = random.Random(7); mh = fx._mat_bocanada("#F4F1EA", .95); raiz_n = fx._vacio("pro_nube04")
    nube = [(fx._nueva_bocanada("fx_nube_b", mh, raiz_n, rng), lado, eje, k, [rng.random() for _ in range(5)]) for lado in (-1.0, 1.0) for eje in (-1.45, 1.40) for k in range(7)]
    def echa(s):                                       # cada bocanada nace en su goma y se queda atrás en una cola corta: nunca suelta
        w = tramo(s, 3.52, 3.66); cede = 1 - .38 * tramo(s, 4.10, 4.50)
        for o, lado, eje, k, q in nube:
            f = (k / 7 + (s - 3.6) * 1.9 + q[4] * .14) % 1.0
            p = c.punto(s - .11 * f, (lado * (.90 + (.50 if eje > 0 else .14) * f), eje - (1.05 if eje > 0 else .30) * f, 0.))
            if eje < 0:                                    # las de atrás tienden la cola sobre su propia huella, sin despegarse de la rueda
                v_ = 1 - .26 * f; a0, a1, a2, a3 = huella[lado]; b_ = (1 - v_) ** 3 * a0 + 3 * v_ * (1 - v_) ** 2 * a1 + 3 * v_ ** 2 * (1 - v_) * a2 + v_ ** 3 * a3
                p = Vector(p).lerp(Vector((b_[0], b_[1], 0.)), tramo(s, 3.82, 3.97))
            h = tramo(s, 4.03, 4.54, "lineal")             # nace pegado al asfalto; ya parado, sube, se abre y se deshace
            abre = .14 + .42 * h
            fx._poner_bocanada(o, Vector((p.x + (q[0] - .5) * abre, p.y + (q[1] - .5) * abre, .05 + .11 * f + h * (.14 + .44 * q[4]))), w * cede * (.15 + .16 * math.sin(math.pi * min(1., f * .75 + .12))) * (.85 + .4 * q[2]) * (1.12 if eje > 0 else 1.10 - .30 * f) * (1 + .35 * h),
                               w, min(1., max(0., f - .65) + .24 * h), q[3], (q[0] * 6, q[1] * 6, q[4] * 6 + 3 * f + 1.5 * h))
    t.cada.append(echa)
    SX, SY = 4.29, -4.18
    g = t.fig("sheriff", SX, SY, giro=-10, escala=.90, cara="ilusion", cab=(-38., 4., -4.), mira=(-.8, .1), gorro=(.02, 10., -4.),
              mI=(.14, -.34, .78), mD=(-.14, -.34, .78), hI=(-.4, -.4, .8), hD=(.4, -.4, .8), pI=(-.9, -.3, 0.), pD=(.9, -.3, 0.), dI=(.5, .3, 0.), dD=(.5, .3, 0.)); g.parpadea = False
    # anticipa: ve venir el coche, se asoma frotándose las ganas
    z0 = g.base["pos"][2]
    g.en(3.45, .20, "suave", cab=(-36., 7., -6.), estira=.95, incl=(7., -4.))
    # cuadro 9, frenazo: respingo atrás, brazos fuera, ojos como platos y el sombrero salta
    g.en(3.71, .07, "sale", cara="susto", cab=(-16., -9., 3.), estira=1.14, incl=(-15., 5.), fI=(.20, -.10, .04), fD=(-.15, .0, 0.))
    g.en(3.86, .08, "entra", estira=.82, incl=(5., 0.), fI=(.13, 0., 0.), fD=(-.13, 0., 0.), cab=(-6., 8., -4.))
    # «frenan» (cuadro 16): cae, se ríe y aplaude encantado
    g.en(3.92, .10, "sale", cara="feliz", estira=1.07, incl=(-3., 0.), cab=(-6., 2., -9.))
    g.en(4.05, .09, "rebote", estira=.93, cab=(0., 10., 8.)).en(4.15, .09, "sale", estira=1.05, cab=(-5., 0., -10.)).en(4.30, .10, "rebote", estira=.96).en(4.42, .10, "sale", estira=1.03)
    def salto(s):                                       # el respingo lo levanta del suelo; el brinquito de la risa, poco
        h = .12 * math.sin(math.pi * min(max((s - 3.72) / .18, 0.), 1.)) + .05 * math.sin(math.pi * min(max((s - 4.17) / .18, 0.), 1.))
        g.base["pos"] = (SX, SY, z0 + h)
        u = s - 3.76                                    # el sombrero va detrás: sube solo, flota y cae de golpe en su cabeza
        if u > 0:
            alto = .07 * math.sin(math.pi * min(u / .30, 1.)) ** .8 if u < .30 else 0.
            reb = .045 * math.exp(-(u - .30) * 9) * abs(math.sin((u - .30) * 22)) if u >= .30 else 0.
            g.base["gorro"] = (.02 + alto + reb, 10. + 5. * min(1., u / .1) * (1 - tramo(u, .2, .30)), -4. + 6. * math.sin(math.pi * min(u / .30, 1.)))
    t.cada.append(salto)
    quietas = {c_: np.array(g.base[c_], float) for c_ in ("mI", "mD", "hI", "hD", "pI", "pD", "dI", "dD")}
    fuera = dict(mI=(.40, -.26, 1.14), mD=(-.40, -.24, 1.08), hI=(.45, -.2, .87), hD=(-.45, -.2, .87), pI=(0., -1., 0.), pD=(0., -1., 0.), dI=(0., 0., 0.), dD=(0., 0., 0.))
    def palmas(s):                                     # listas en el pecho, saltan fuera con el frenazo y vuelven a chocar en la palabra y dos veces más
        k = tramo(s, 3.68, 3.80); q_ = tramo(s, 3.87, 3.98)
        a = abs(math.sin((min(s, 4.23) - 3.98) * math.pi * 8.0)); z = 1.015 + .035 * a       # tres palmadas, y a otra cosa
        junta = dict(mI=(.046 + .15 * a, -.37, z), mD=(-.046 - .15 * a, -.37, z), hI=(.34 * a - .16, -.30, .95), hD=(.16 - .34 * a, -.30, .95), pI=(-.85, -.53, 0.), pD=(.85, -.53, 0.), dI=(.05, 0., 0.), dD=(.05, 0., 0.))
        for c_, v0 in quietas.items():
            v = v0 + (np.array(fuera[c_]) - v0) * k
            g.base[c_] = tuple(v + (np.array(junta[c_]) - v) * q_)
    t.cada.append(palmas)
    def pulgar(s):                                     # deja de aplaudir y le levanta el pulgar a ella: anticipa hacia abajo, sube en arco, se pasa y asienta
        if s < 4.25: return
        baja = math.sin(math.pi * min(1., (s - 4.25) / .06)) if s < 4.31 else 0.
        k = fg.CURVAS["rebote"](min(1., max(0., s - 4.29) / .14)); c_ = min(1., k)
        jI, jD = np.array(g.base["mI"], float), np.array(g.base["mD"], float)
        fin = np.array((.15, -.52, 1.10)); cadera_ = np.array((-.215, -.12, .60))
        p = jI + (fin - jI) * k; p = p + np.array((.02, 0., -.07)) * baja; p[0] += .09 * math.sin(math.pi * c_)
        q_ = jD + (cadera_ - jD) * tramo(s, 4.27, 4.40)
        q_[0] -= .10 * math.sin(math.pi * tramo(s, 4.27, 4.40))
        def mezcla(a, b): return tuple(np.array(a, float) * (1 - c_) + np.array(b, float) * c_)
        g.base.update(mI=tuple(p), mD=tuple(q_), hI=mezcla(g.base["hI"], (.55, -.83, .05)), pI=mezcla(g.base["pI"], (-.83, -.55, 0.)), dI=mezcla(g.base["dI"], (1., 0., 0.)),
                      cI=mezcla(g.base["cI"], (.7, .2, -1.)), hD=mezcla(g.base["hD"], (.5, -.5, -.4)), pD=mezcla(g.base["pD"], (.6, .6, 0.)), dD=mezcla(g.base["dD"], (.8, .5, 0.)))
    t.cada.append(pulgar)
    tubo0, arriba_ = g._tubo, [0.]                    # el pulgar, largo y tieso hacia arriba: a este tamaño el de serie no se leía
    def pulgar_tieso(clave, Q, r, gr, tapas=3):
        k = arriba_[0]
        if clave == "dedoI3" and k > 0:
            largo = np.sqrt(((Q - Q[0]) ** 2).sum(1))[:, None]
            Q = Q * (1 - k) + (Q[0] + np.array((.012, -.004, .030)) + largo * np.array((.06, -.05, 1.)) * 1.55) * k
            r = np.asarray(r) * (1 + .32 * k)
        tubo0(clave, Q, r, gr, tapas)
    g._tubo = pulgar_tieso
    t.cada.append(lambda s: arriba_.__setitem__(0, tramo(s, 4.32, 4.39)))
    g.en(4.26, .12, "sale", cara="orgullo", cab=(-22., 9., -10.), mira=(-.6, .3)).en(4.40, .10, "rebote", cara="feliz", cab=(-10., -4., -7.))
    def susto(s):                                      # las manos apoyadas en el borde de la ventanilla; la cabeza se va adelante con el frenazo
        w = math.exp(-max(s - 3.90, 0) * 5) * math.sin((s - 3.90) * 34)
        def borde(y): p_ = np.array((-.88, y, 1.215)) - np.array(c._local("asiento")); return tuple((np.array((-p_[0], -p_[1], p_[2])) - q) / e)
        d.base.update(mI=borde(.30), mD=borde(-.02), hI=(.86, -.12, -.48), hD=(.86, .12, -.48), pI=(-.45, 0., -.9), pD=(-.45, 0., -.9), dI=(.22, .1, 0.), dD=(.22, .1, 0.), cab=(85. + 5 * w, 2. + 8 * w, -8. + 4 * w))
    t.cada.append(susto)
    # ya clavada, pone otra vez cara de santa y saluda con los ojos al sheriff
    d.en(4.08, .10, "sale", ojoE=1.0, pup=1.45, bo=0., ba=0., bc=.44, bw=.28, cejaH=.28, cejaA=-.18, tiembla=0., mira=(-.35, -.3))
    d.en(4.30, .07, "sale", feliz=1.).en(4.44, .07, "sale", feliz=0.)


# ─────────────────────────────────────────────── 2. La primera semana, el pueblo es un paraíso.
@plano("05", 4.54, 6.15, lugar="calle del pueblo", tipo="general", camara="dolly",
       que="En la calle del pueblo la abuela cruza despacio con su andador y los coches esperan sonrientes")
def p05(t):
    t.luz(az=150, al=46, giro=180)
    # el andador marca el compás: se levanta, se adelanta y clava las patas en cada golpe de sonido (4,74 · 5,26 · 5,78);
    # ella se le echa encima y lo alcanza arrastrando un pie y luego el otro
    golpes, S = (4.22, 4.74, 5.273, 5.773), .29            # el andador cae en los cuadros 7, 23 y 38
    MX = .50; AX = MX + .86                                    # el centro del encuadre y de dónde sale ella: cruza del tercio izquierdo al derecho
    def paso(s, a, d): return sum(tramo(s, q + a, q + a + d) for q in golpes)
    def cuerpo(s): return AX - S * paso(s, 0., .48)
    def carro(s): return AX - .37 - S * paso(s, -.22, .22)
    def alto(s):
        for q in golpes:
            if q - .22 <= s < q: return math.sin(math.pi * ((s - q + .22) / .22) ** .8)
        return 0.
    # la cámara, un poco por encima, la acompaña y se le acerca un 8 %: las caras de los conductores quedan sobre su cabeza
    t.camara([(4.54, (MX + .06, -24.6, 2.15), (MX + .06, -28.5, 1.34), 44.2), (6.15, (MX - .20, -24.7, 2.16), (MX - .20, -28.5, 1.385), 47.6, 0, "suave")],
             golpes=[(4.74, .012), (5.273, .012), (5.773, .012)])
    bib.traer("lug_calle").poner(0, 0, 0); mundo.horizonte("dia")
    bpy.context.view_layer.update()
    # el pueblo, detrás: la calle remata en una manzana de fachadas que miran a la cámara (las de las aceras quedan fuera de este encuadre)
    def clona(o, padre):
        q = o.copy(); t.s.collection.objects.link(q); q.parent = padre
        if padre is not None: q.matrix_parent_inverse = o.matrix_parent_inverse.copy()
        for h in o.children: clona(h, q)
        return q
    casas = {}
    for o in list(bpy.data.objects):
        if o.type == "EMPTY" and "edif_" in o.name and o.parent is not None and "edif_" not in o.parent.name:
            casas.setdefault(o.name.split("_")[-1].split(".")[0], o)
    for cual, x, y in (("barberia", 8.2, -60.0), ("cafe", 2.9, -62.0), ("farmacia", -2.8, -61.0), ("banco", -9.0, -63.0)):
        if cual in casas:
            q = clona(casas[cual], None); q.location = (x, y, casas[cual].matrix_world.translation.z); q.rotation_euler = (0, 0, math.pi)
            rot = [h for h in q.children_recursive if any(k in h.name for k in ("_marco", "_tabla", "_letras"))]
            if cual == "banco":                                   # la del borde, sin letrero: partido por el cuadro se leía a medias
                for h in rot: h.hide_render = True
            if cual == "barberia" and rot:                        # el de la barbería, más corto y hacia dentro: entero, no «ERÍA»
                bpy.context.view_layer.update()
                pts = [h.matrix_world @ Vector(c_) for h in rot for c_ in h.bound_box]
                c0 = sum(pts, Vector()) / len(pts)
                M = Matrix.Translation((6.45, c0.y + .03, c0.z)) @ Matrix.Diagonal((.50, 1., .80, 1.)) @ Matrix.Translation(-c0)
                for h in rot:
                    W = M @ h.matrix_world.copy(); h.parent = None; h.matrix_world = W
    l = luz_area("pueblo", (-1., -50., 7.), (0., -61., 3.), 9., 900, "#FFE7C4"); l.visible_camera = l.visible_glossy = False
    choferes = []
    for n, x, y, ti, z, esc in (("suv", MX + 1.42, -32.7, "conductora", -.01, 1.0), ("hatch", MX - .66, -34.1, "conductor", .048, .93), ("sedan", MX + .45, -40.5, "obrero", .14, .92)):
        c = Coche(t, n, x, y, 0).hornear(); c.luces(faros=.8); d = c.sube(ti, "feliz", escala=esc, pos=(0., -.13 if y > -36 else 0., z)); choferes.append(d)
        if "volante" in c.v: c.v["volante"].location.z -= .11                                       # aro y manos bajos: que no tapen la sonrisa
        for k in ("mI", "mD"): d.base[k] = tuple(np.array(d.base[k]) - (0., 0., .17 if n == "hatch" else .11))
        if y > -36:
            l_ = luz_area(f"chofer_{n}", (x - .4, y + 2.6, 2.1), (x - .37, y, 1.3), .9, 45, "#FFF1D6"); l_.visible_camera = l_.visible_glossy = False
    for o in bpy.data.objects:
        if o.name.startswith(("conductora", "conductor_", "obrero")): o.visible_glossy = False
    def mecen(s):                                      # esperan encantados: ladean la cabeza al ritmo, cada uno a su aire
        for i, d in enumerate(choferes): d.base["cab"] = (6. * math.sin(s * 3. + i), 3. + 4. * math.sin(s * 6. + 2 * i), 9. * math.sin(s * 4.6 + 1.7 * i))
    t.cada.append(mecen)
    saluda = choferes[0]                                # ella saca la mano del volante y saluda a la abuela
    saluda.en(4.72, .10, "suave", mI=(.36, -.30, .34), dI=(.3, 0., 0.)).en(4.82, .16, "rebote", mI=(.45, -.24, .70), hI=(.2, -.1, 1.), pI=(0., -1., 0.), dI=(0., 0., 0.), cI=(1., .2, -.8))
    def mano(s):
        if s > 4.98:
            a_ = math.sin((s - 4.98) * 15.); saluda.base["mI"] = (.45 + .06 * a_, -.24, .70); saluda.base["hI"] = (.2 + .45 * a_, -.1, 1.); saluda.base["pI"] = (0., -1., 0.); saluda.base["dI"] = (0., 0., 0.)
    t.cada.append(mano)
    v = t.fig("viejita", cuerpo(4.54), -28.5, z=-.025, giro=-90, cara="sonrie", dI=(1., .75, 0.), dD=(1., .75, 0.), incl=(2., 0.), curva=(13., 0.), cab=(-52., 0., 0.))
    v.parpadea = False
    for n_ in ("lente_fina",):                                # las gafas sin el cielo encima: se le ve la mirada en todo el plano
        nd = bpy.data.materials[n_].node_tree.nodes; nd["opacidad"].inputs[0].default_value = .05
        next(x for x in nd if x.type == "MIX_SHADER" and x.name != "opacidad").inputs[0].default_value = .012
    for q in golpes: v.golpe(q, .28)
    for g_ in v.lentes:
        if "brillo" in g_.name: g_.hide_render = True
    v.en(5.02, .12, "suave", cara="ilusion").en(5.36, .14, "rebote", cara="sonrie", mira=(.35, .15))
    tubo0 = v._tubo                                    # bajo la falda la pierna no sale del vuelo: antes asomaba la rodilla
    def pierna_dentro(clave, Q, r, gr, tapas=3):
        if clave.startswith("pierna"):
            Q = Q.copy(); m = Q[:, 2] > .20; Q[m, 1] = np.clip(Q[m, 1], -.055, .075); Q[m, 0] = np.clip(Q[m, 0], -.12, .12)
        tubo0(clave, Q, r, gr, tapas)
    v._tubo = pierna_dentro
    an = andador()
    def m_andador(s):                                  # al levantarlo cabecea un poco; al clavarlo, queda plano
        h = alto(s)
        return (carro(s), -28.5, -.012 + .065 * h), (math.radians(-7. * h), 0., -math.pi / 2)
    t.anima(an.raiz, lambda s: dict(location=m_andador(s)[0], rotation_euler=m_andador(s)[1], scale=(.86, .86, .86)))
    def anda(s):
        x = cuerpo(s)
        v.base["pos"] = (x, -28.5, -.025 + .014 * abs(math.sin(math.pi * paso(s, .02, .46) * 2)))
        for k, f, a in (("I", 1, .02), ("D", -1, .25)):
            foot = AX - S * paso(s, a, .21); u = [(s - q - a) / .21 for q in golpes]; arriba = sum(math.sin(math.pi * w) for w in u if 0 < w < 1)
            v.base["f" + k] = (f * .09, max(-.13, min(.13, (foot - x) / .86)), .028 * arriba)
        cerca = max(0., min(1., (x - carro(s) - .37) / S))          # cuanto más lejos queda el andador, más se vuelca sobre él
        v.base["incl"] = (2. + 7. * cerca, 0.)
        nod = sum(math.exp(-(s - q) * 9) * math.sin((s - q) * 22) for q in golpes if s > q)
        v.base["cab"] = (-52. - 7. * math.sin((s - 4.54) * 3.1), -7. * nod, 6. * math.sin((s - 4.54) * 5.4))
        pos, rot = m_andador(s)
        Ma = Matrix.Translation(pos) @ Matrix.Rotation(rot[2], 4, "Z") @ Matrix.Rotation(rot[0], 4, "X") @ Matrix.Scale(.86, 4)
        inv = v.raiz(s).inverted()
        hacia = Vector((0., -1., -.16)).normalized()
        for k, lado in (("I", 1), ("D", -1)):          # la palma se apoya encima del puño negro y los dedos lo abrazan por delante
            g = inv @ (Ma @ Vector((lado * .27, .012, .80)))
            W = g + Vector((0., 0., .050)) - hacia * .047
            v.base["m" + k] = tuple(W); v.base["h" + k] = tuple(hacia); v.base["p" + k] = (0., 0., -1.); v.base["c" + k] = (lado * .9, .5, -.3)
    t.cada.append(anda)
    # tercer paso (desde el cuadro 33): los mira, suelta una mano del andador y les devuelve el saludo
    v.en(5.56, .033, "lineal", ojo=0.).en(5.64, .05, "lineal", ojo=1.)
    v.en(5.59, .14, "suave", cara="ilusion", mira=(0., .25))
    def contesta(s):
        k = tramo(s, 5.60, 5.77)
        if k <= 0: return
        cab0 = np.array(v.base["cab"], float)
        v.base["cab"] = tuple(cab0 * (1 - k) + np.array((-80., 7., -9.)) * k)          # la cabeza sale antes que la mano
        m = tramo(s, 5.63, 5.83)
        a_ = math.sin(max(0., s - 5.80) * 17.)
        de = np.array(v.base["mD"], float)
        arriba = np.array((-.47 - .06 * a_, .20 + .08 * a_, 1.42 - .02 * abs(a_)))
        p = de + (arriba - de) * m; p[0] -= .36 * math.sin(math.pi * m)               # sube por fuera, en arco
        p[2] -= .06 * math.sin(math.pi * tramo(s, 5.60, 5.68))
        def mz(x0, x1): return tuple(np.array(x0, float) * (1 - m) + np.array(x1, float) * m)
        v.base.update(mD=tuple(p), hD=mz(v.base["hD"], (-.2 - .3 * a_, .2 + .4 * a_, 1.)), pD=mz(v.base["pD"], (0., -1., 0.)), dD=mz((1., .75, 0.), (0., 0., 0.)), cD=mz(v.base["cD"], (-1., .5, -.6)))
    t.cada.append(contesta)


@plano("06", 6.15, 7.60, lugar="radar", tipo="medio", camara="dolly",
       que="El sheriff ronca en una silla de playa bajo la sombrilla mientras el radar marca veintiocho")
def p06(t):
    t.luz(az=205, al=44, giro=10)
    cx, cy = 5.41, -5.04
    t.camara([(6.15, (cx, cy, .95), (cx, cy + 3.45, 1.30), 38), (7.60, (cx + .02, cy + .08, .95), (cx + .03, cy + 3.45, 1.29), 40)], golpes=[(6.30, .012)], apertura=6.3, foco=(5.4, -1.6, 1.0))
    t.mundo(arbol=False, evitar=[(4.80, RY, .4), (4.96, -1.90, .42)], pisada=[(5.5, -1.7, 1.3), (4.9, -2.2, .9)])
    r = radar(t, x=4.80, escala=1.02, giro=-4); marca(t, r, [(0, 27), (6.5, 28), (7.25, 29)])
    sx, sy, giro, k = 5.49, -1.48, -56, 1.02
    z = suelo(sx, sy) - .01
    t.pieza("uti_silla", sx, sy, z=z, giro=giro, escala=k)
    som = t.pieza("uti_sombrilla", 5.96, .95, giro=20, escala=1.0, z=suelo(5.96, .95) + .10); som.raiz.scale = (.98, .98, 1.36)      # detrás del radar y más alta: entera dentro del cuadro
    ux, uy = math.sin(math.radians(giro)), -math.cos(math.radians(giro))      # hacia dónde estira las piernas
    t.pieza("uti_nevera", sx + ux * .73, sy + uy * .73, giro=giro, escala=1.08)
    g = t.fig("sheriff", sx, sy, pose="silla", cara="sereno", giro=giro, z=z, lid=1.0, bw=.12, bo=.8, ba=.14, gorro=(.025, 4., 0.),
              incl=(-24., 0.), mI=(.43, -.06, .36), mD=(-.43, -.06, .36), hI=(.06, -.18, -1.), hD=(-.06, -.18, -1.), pI=(-1., 0., 0.), pD=(1., 0., 0.),
              cI=(.9, .5, .3), cD=(-.9, .5, .3), dI=(.42, .3, 0.), dD=(.42, .3, 0.), fI=(-.08, -.71, .56), fD=(.07, -.75, .43), aI=-32., aD=28., puntaI=-52., puntaD=-62.)
    g.parpadea = False
    pant = mat.pbr("pro_pantalon06", "#3E2413", rugosidad=.8)                 # el faldón de la camisa asomaba entre las piernas: la cintura, del color del pantalón
    g.z.o.data.materials.append(fg._mat_plano("fig_" + g.d["pierna"], g.d["pierna"]))
    for pol in g.z.o.data.polygons:
        if pol.index < 8 * 32: pol.material_index = len(g.z.o.data.materials) - 1
    tubo0 = g._tubo                                    # la pierna de goma no dobla por encima del travesaño: se dibuja con la rodilla arriba y la bota en la nevera
    def piernas(clave, Q, r_, gr, tapas=3):
        if clave.startswith(("pierna", "cana")):
            lado, sg = clave[-1], 1 if clave[-1] == "I" else -1
            a = math.radians(g.base["a" + lado]); pu = math.radians(g.base["punta" + lado])
            Rf = fg._rz(a) @ fg._rx(pu)
            A = np.array((sg * .105, -.02, .43)); C = np.array(g.base["f" + lado], float) + Rf @ np.array((0., .012, .085))
            B = np.array((sg * .125, -.33, .66 if lado == "I" else .60))
            M_ = 2 * B - (A + C) / 2
            u = np.linspace(0, .74, len(Q)) if clave.startswith("pierna") else np.linspace(.56, 1, len(Q))
            u = u[:, None]; Q = (1 - u) ** 2 * A + 2 * u * (1 - u) * M_ + u ** 2 * C
        tubo0(clave, Q, r_, gr, tapas)
    g._tubo = piernas
    # el ronquido: la pompa ya es grande en el cuadro 1 y va y viene con dos ronquidos; en el 26 revienta (aro de 3 cuadros y gotas),
    # respingo con el sombrero por los aires, medio ojo al radar, sonrisa y a dormir otra vez con una pompa nueva
    def F(s): return (s - 6.15) * 30. + 1.                     # cuadro local
    def lee(s, cu, v): return float(np.interp(F(s), cu, v))
    def onda(s, cu, v):                                        # como lee, pero con entrada y salida suaves en cada tramo
        q = F(s)
        if q <= cu[0]: return v[0]
        for a_, b_, x_, y_ in zip(cu, cu[1:], v, v[1:]):
            if q <= b_: return x_ + (y_ - x_) * (.5 - .5 * math.cos(math.pi * (q - a_) / (b_ - a_)))
        return v[-1]
    def aire(s): return onda(s, (1, 3, 9, 14, 19, 25, 27, 34, 44), (.05, .05, 1., .10, .95, .05, .0, .0, .55))
    def ronca(s):
        a = aire(s); tiembla = math.sin(s * 62) * onda(s, (3, 5, 9, 11, 14, 16, 19, 21), (0, 1, .6, 0, 0, .8, .5, 0))
        bote = lee(s, (25, 26, 27, 28, 29, 31, 33, 34), (0, -.35, 1., .85, .5, -.10, 0, 0))          # el respingo
        sombr = lee(s, (25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35), (0, -.012, .105, .150, .145, .105, .045, -.016, .012, 0, 0))
        gusto = onda(s, (32, 35, 40, 44), (0., 1., 1., .25))                  # sonríe y se recuesta
        mirar = onda(s, (28, 31, 36, 39), (0., 1., 1., 0.))
        g.base["estira"] = .985 + .15 * a + .11 * bote
        g.base["incl"] = (-24. - 6. * a + 4. * max(bote, 0.), 1.5 * tiembla)
        g.base["cab"] = (36. - 14. * max(bote, 0.) - 10. * mirar, -1. + 17. * a - 9. * max(bote, 0.) - 4. * mirar, 7. + 5. * a - 6. * max(bote, 0.) + 4. * gusto)
        g.base["gorro"] = (.040 + .058 * max(a, 0.) + sombr + .006 * tiembla, 4. - 9. * a - 120. * max(sombr, 0.), 9. * max(sombr, 0.) * 6.)
        g.base["bw"] = .12 + .08 * a + .03 * max(bote, 0.) + .17 * gusto; g.base["ba"] = (.14 + .38 * max(a, 0.)) * (1 - gusto) + .24 * gusto
        g.base["bo"] = .8 * (1 - gusto); g.base["bc"] = .24 + .28 * gusto; g.base["bd"] = 1.
        g.base["ojoE"] = 1. + .22 * mirar; g.base["pup"] = 1. + .25 * mirar
        g.base["cejaH"] = .08 + .06 * a + .22 * max(bote, 0.) + .10 * mirar
        g.base["mI"] = (.43 + .02 * a + .03 * max(bote, 0.), -.06, .36 + .055 * a + .07 * max(bote, 0.)); g.base["mD"] = (-.43 - .02 * a - .03 * max(bote, 0.), -.06, .36 + .055 * a + .07 * max(bote, 0.))
        pata = math.sin((s - 6.22) * 21) * math.exp(-max(s - 6.22, 0) * 3.5) * (s > 6.22)      # la bota de arriba da un respingo
        pata2 = lee(s, (25, 26, 27, 28, 30, 32, 34), (0, -.2, 1., .7, -.25, .1, 0))
        g.base["puntaI"] = -52. + 20. * pata + 22. * pata2; g.base["fI"] = (-.08, -.71, .56 + .035 * max(pata, 0.) + .06 * max(pata2, 0.))
        g.base["mira"] = (-.95 * onda(s, (27, 30, 44), (.3, 1., .8)), -.1)
    t.cada.append(ronca)
    cara0 = g._cara                                           # un solo ojo a medio abrir y el bigote que salta
    def cara_(V, seg, tr):
        lid = lee(seg, (27, 28, 29, 30, 36, 38, 40), (1., .60, .30, .22, .26, .66, 1.))
        if lid < .99:
            cara0(dict(V, lid=lid, lidA=0.), seg, tr)
            ojo_ = {}
            for k_ in ("ojoD", "ojoTD", "irisAD", "irisBD", "pupD", "luzD", "luz2D"):
                i0, n_, m_ = g.c.rango[k_]; ojo_[k_] = g.c.co[i0:i0 + n_ * m_].copy()
            cara0(V, seg, tr)
            for k_, v_ in ojo_.items():
                i0, n_, m_ = g.c.rango[k_]; g.c.co[i0:i0 + n_ * m_] = v_
        else:
            cara0(V, seg, tr)
        salto = lee(seg, (25, 26, 27, 28, 29, 30, 31, 32, 33), (0, -.012, .050, .058, .030, -.008, .012, 0, 0))
        if salto:
            up = np.array(g.cab_M[:, 2])
            for k_ in ("big", "bigT"):
                i0, n_, m_ = g.c.rango[k_]; g.c.co[i0:i0 + n_ * m_] += up * salto
    g._cara = cara_
    cab = t.cabeza(g)
    pompa = fx._obj("pro_pompa06", fx._malla("pro_pompa06", *uti.bolita(1.0, (0, 0, 0), 24), None, True), cab, sombra=False)
    m = mat.pbr("pro_pompa", "#7FD6F5", rugosidad=.05, barniz=1.0); pompa.data.materials.clear(); pompa.data.materials.append(m)
    m.node_tree.nodes.get("Principled BSDF").inputs["Alpha"].default_value = .60
    pompa.cycles.use_motion_blur = False
    def donde(k_): return (-.095 - k_ * 1.28, -.262 - k_ * .42, -.040 - k_ * .10)
    def infla(s):
        if F(s) >= 30:                                       # reventada (oculta del 26 al 37); luego asoma la siguiente
            k_ = onda(s, (37, 44), (.026, .085))
        else:                                                # crece al soltar el aire y encoge al cogerlo
            k_ = onda(s, (1, 3, 9, 14, 19, 25), (.150, .158, .105, .185, .140, .222))
            k_ *= 1 + .08 * math.sin((F(s) - 20) * 1.9) * tramo(F(s), 19, 22)     # tiembla: está a punto
        return dict(scale=(k_, k_ * .96, k_), location=donde(k_))       # colgada de la nariz, crece hacia un lado: la boca queda libre
    t.anima(pompa, infla)
    def solo(o, a_, b_):                                      # visible solo del cuadro a_ al b_
        o.cycles.use_motion_blur = False
        for k in t.claves():
            o.hide_render = o.hide_viewport = not (a_ <= k <= b_); o.keyframe_insert("hide_render", frame=k); o.keyframe_insert("hide_viewport", frame=k)
    for k in t.claves():
        pompa.hide_render = pompa.hide_viewport = 26 <= k <= 37; pompa.keyframe_insert("hide_render", frame=k); pompa.keyframe_insert("hide_viewport", frame=k)
    K0 = .222; C0 = Vector(donde(K0))
    blanco = fx._plano("#DDF6FF"); gota = mat.pbr("pro_gota06", "#35AEE6", rugosidad=.1, barniz=1.0, emision="#5FC8F5", fuerza=.35)
    for cu, rad_, gr in ((26, K0 * 1.00, .012), (27, K0 * 1.22, .0082), (28, K0 * 1.42, .0042)):          # el aro: tres cuadros
        N_, M_ = 40, 8; V_, F_ = [], []
        for i in range(N_):
            a_ = i / N_ * math.tau
            for j in range(M_):
                b_ = j / M_ * math.tau; r_ = rad_ + gr * math.cos(b_)
                V_.append((r_ * math.cos(a_), gr * math.sin(b_), r_ * math.sin(a_)))
        for i in range(N_):
            for j in range(M_):
                F_.append((i * M_ + j, i * M_ + (j + 1) % M_, ((i + 1) % N_) * M_ + (j + 1) % M_, ((i + 1) % N_) * M_ + j))
        o = fx._obj(f"pro_aro06_{cu}", fx._malla(f"pro_aro06_{cu}", V_, F_, blanco, True), cab, sombra=False); o.location = C0
        solo(o, cu, cu)
    for n_, (ang, vel, tam) in enumerate(((96, 1.05, .046), (140, 1.0, .038), (180, .95, .048), (222, 1.0, .036), (265, .85, .040), (312, .8, .032))):
        o = fx._obj(f"pro_gota06_{n_}", fx._malla(f"pro_gota06_{n_}", *uti.bolita(1.0, (0, 0, 0), 12), gota, True), cab, sombra=False)
        ux_, uz_ = math.cos(math.radians(ang)), math.sin(math.radians(ang))
        def vuela(s, ux_=ux_, uz_=uz_, vel=vel, tam=tam, ang=ang):
            h = max(0., (F(s) - 26) / 30.); d_ = K0 * .9 + vel * (1 - math.exp(-h * 7)) / 5.5
            e_ = tam * max(.25, 1 - max(0., h - .10) * 7)
            return dict(location=(C0.x + ux_ * d_, C0.y - .02, C0.z + uz_ * d_ - 2.2 * h * h), scale=(e_, e_, e_))
        t.anima(o, vuela); solo(o, 26, 31)
    # el azul pasa de largo, a su paso: el doble de carretera y sin humo
    c = Coche(t, "hatch").ruta([(6.0, 2.55, 6.0), (7.8, 2.55, 20.4)]); ralenti(c, amp=.5).hornear(); c.sube("obrera", "feliz", escala=.92)


# ─────────────────────────────────────────────── 3. Hasta que un chico pasa a noventa y nueve, y el número parpadea.
@plano("07", 7.60, 9.05, lugar="carretera", tipo="general", camara="fija", foto=8.234,
       que="El chico, al volante de un cupé amarillo, se come la carretera hacia la cámara levantando polvo")
def p07(t):
    t.luz(az=322, al=42, giro=188, panorama=(84., 21., .012))        # sol de frente: el cupé, amarillo como en el 12; el panorama baja para que entren el azul y las nubes
    for n_, sh_ in ((1, .18), (11, .24), (17, .26), (21, .22), (27, .19), (33, .17)):        # la cámara viaja con él: el asfalto corre barrido y la cara sigue nítida; al pasar, obturador corto
        t.s.render.motion_blur_shutter = sh_; t.s.render.keyframe_insert("motion_blur_shutter", frame=n_)
    c = Coche(t, "cupe").ruta([(7.3, 1.85, -41.4), (9.3, 1.85, 8.6)])
    def morro():
        """De cerca, los negros de la chapa cortaban recto y el faro era un parche blanco: aquí todo sigue el relieve modelado."""
        from mathutils.bvhtree import BVHTree
        cu, fa = c.v["carroceria"], c.v["faros"]; cu.data = cu.data.copy()
        esp = lambda pts: [(800 - u, w) for u, w in pts][::-1]            # el otro lado del coche; medidas de la vista frontal de `vehiculos`
        pol = lambda pts: [veh.fre(*p) for p in pts]
        ANTI = [(201, 628), (202, 618), (205.5, 611.5), (211, 608.7), (235, 608), (263, 610.5), (258, 621), (251, 636), (247, 650), (243, 655), (225, 653), (210, 650.5), (203.5, 646), (201, 638)]
        ALTA = [(316, 581), (320, 576), (330, 574), (400, 573.5), (470, 574), (480, 576), (484, 581), (481, 588), (472, 594), (455, 596), (400, 597), (345, 596), (328, 594), (319, 588)]
        BAJA = [(281, 655), (285, 645), (293, 629), (301, 616), (307, 608.5), (314, 604), (326, 602), (400, 601.5), (474, 602), (486, 604), (493, 608.5), (499, 616), (507, 629), (515, 645), (519, 655), (500, 657.5), (400, 659), (300, 657.5)]
        PLACA = [(362.8, 609), (365, 605.5), (370, 604.2), (430, 604.2), (434.4, 605.4), (436.2, 609), (436.2, 634), (434, 638.2), (430, 639.2), (370, 639.2), (365, 638.2), (362.8, 634)]
        FARO = [(193, 548), (197, 541), (206, 537), (230, 541), (262, 547.5), (288, 552.5), (300, 558), (310, 567), (310, 572), (304, 578), (297, 580), (270, 577), (240, 573), (212, 569.5), (200, 567), (194, 560)]
        zonas = [("negro", pol(ANTI)), ("negro", pol(esp(ANTI))), ("negro", pol(ALTA)), ("negro", pol(BAJA)), ("placa", pol(PLACA))]
        bm = bmesh.new(); bm.from_mesh(cu.data); cerca_ = {f for f in bm.faces if f.calc_center_median().y > 1.60}
        for _, P in zonas:                                                # corta la chapa por cada contorno
            for (x0, z0), (x1, z1) in zip(P, P[1:] + P[:1]):
                L2 = (x1 - x0) ** 2 + (z1 - z0) ** 2; caras = []
                for f in cerca_:
                    q = f.calc_center_median(); k = min(max(((q.x - x0) * (x1 - x0) + (q.z - z0) * (z1 - z0)) / L2, 0.), 1.)
                    if (q.x - x0 - k * (x1 - x0)) ** 2 + (q.z - z0 - k * (z1 - z0)) ** 2 < .0009: caras.append(f)
                if caras:
                    geo = list({v for f in caras for v in f.verts}) + list({e for f in caras for e in f.edges}) + caras
                    r_ = bmesh.ops.bisect_plane(bm, geom=geo, plane_co=(x0, 0., z0), plane_no=(z1 - z0, 0., x0 - x1), dist=1e-5)
                    cerca_ |= {g_ for g_ in r_["geom"] if isinstance(g_, bmesh.types.BMFace)}
        bm.to_mesh(cu.data); bm.free()
        cen, nor = veh._datos_caras(cu.data); idx = np.empty(len(cu.data.polygons), np.int32); cu.data.polygons.foreach_get("material_index", idx)
        mats = [m.name.split(".")[0] for m in cu.data.materials]; n_, p_ = mats.index("veh_cupe_negro"), mats.index("veh_cupe_placa")
        delante = cen[:, 1] > 1.60; idx[delante & ((idx == n_) | (idx == p_))] = 0
        for clase, P in zonas:
            idx[delante & (nor[:, 1] > -.25) & veh._en_poligono(cen[:, 0], cen[:, 2], P)] = n_ if clase == "negro" else p_
        cu.data.polygons.foreach_set("material_index", idx); cu.data.update()
        # el faro: carcasa oscura con barniz, cuatro ópticas y una tira de luz, pegadas a la curva de la chapa
        VS, FS = [], []
        for o in (cu, fa):
            b0 = len(VS); VS += [v.co.copy() for v in o.data.vertices]; FS += [[b0 + k for k in p.vertices] for p in o.data.polygons if p.center.y > 1.30]
        bvh = BVHTree.FromPolygons(VS, FS)
        class Chapa:
            def punto(self, vista, a, z, desde=None):
                h_, n2, *_ = bvh.ray_cast(Vector((a, 8., z)), Vector((0., -1., 0.))); return h_, n2
        def lamina(nombre, P, alto, m, paso=.005, alisa=14, lomo=None):
            A = np.array(P); x0, z0 = A.min(0); x1, z1 = A.max(0); nx, nz = max(4, int((x1 - x0) / paso)), max(4, int((z1 - z0) / paso))
            b = bmesh.new(); R_ = [[b.verts.new((x0 + (x1 - x0) * i_ / nx, 0., z0 + (z1 - z0) * k / nz)) for i_ in range(nx + 1)] for k in range(nz + 1)]
            for k in range(nz):
                for i_ in range(nx): b.faces.new((R_[k][i_], R_[k][i_ + 1], R_[k + 1][i_ + 1], R_[k + 1][i_]))
            gx, gz = A.mean(0)
            for (xa, za), (xb, zb) in zip(P, P[1:] + P[:1]):
                n3 = Vector((zb - za, 0., xa - xb)).normalized()
                if n3.dot(Vector((gx - xa, 0., gz - za))) > 0: n3 = -n3
                bmesh.ops.bisect_plane(b, geom=b.verts[:] + b.edges[:] + b.faces[:], plane_co=(xa, 0., za), plane_no=n3, dist=1e-6, clear_outer=True)
            suelo_ = {}
            for v in b.verts:
                h_, *_ = bvh.ray_cast(Vector((v.co.x, 8., v.co.z)), Vector((0., -1., 0.))); suelo_[v] = v.co.y = h_.y if h_ else 2.0
            for _ in range(alisa):
                bmesh.ops.smooth_vert(b, verts=[v for v in b.verts if not v.is_boundary], factor=.6, use_axis_x=False, use_axis_y=True, use_axis_z=False)
            for v in b.verts:
                v.co.y = max(v.co.y, suelo_[v] - .002) + alto
                if lomo: v.co.y += lomo[2] * math.sqrt(max(0., 1. - ((v.co.x - lomo[0]) ** 2 + (v.co.z - lomo[1]) ** 2) / lomo[3] ** 2))
            return pega_lamina(t, c, b, nombre, m)
        fa.data = fa.data.copy(); fa.data.polygons.foreach_set("material_index", np.zeros(len(fa.data.polygons), np.int32)); fa.data.materials.clear(); fa.data.materials.append(cu.data.materials[0])      # el parche viejo pasa a ser chapa
        carcasa = mat.pbr("pro_faro_fondo", "#1A2129", rugosidad=.16, metal=.35, barniz=1.0); aro = uti.acero("pro_faro_aro", "#DDE3E8", .14)
        optica, tira = uti.foco("pro_faro_optica", "#FFF7E2", 2.4), uti.foco("pro_faro_tira", "#FFFFFF", 3.0); espejo = lambda P: esp(P)
        for lado, L_ in ((0, lambda P: P), (1, esp)):
            P = pol(L_(FARO)); lamina(f"pro_faro_{lado}", P, .007, carcasa)
            veh._junta("cupe", f"pro_faro_goma_{lado}", "fre", P, Chapa(), t.s.collection, c.r, .0055)
            lamina(f"pro_faro_tira_{lado}", pol(L_([(199, 563), (212, 565.3), (240, 568.8), (270, 572.8), (297, 575.6), (303, 573.2), (304.5, 575.4), (297, 578.6), (270, 575.6), (240, 571.6), (212, 568.2), (200, 565.8)][:5] + [(297, 578.2), (270, 575.4), (240, 571.6), (212, 568.1), (200, 565.8)])), .012, tira, .003, 4)
            for k, (u, w, rr) in enumerate(((210.5, 552., 8.2), (235., 556., 7.6), (258.5, 560.4, 7.), (280.5, 564.4, 6.2))):
                x_, z_ = veh.fre(u if not lado else 800 - u, w); rr /= 250
                cir = lambda q_: [(x_ + q_ * math.cos(a_), z_ + q_ * math.sin(a_)) for a_ in np.linspace(0, math.tau, 28, endpoint=False)]
                lamina(f"pro_faro_aro_{lado}_{k}", cir(rr), .012, aro, .004, 3, (x_, z_, .006, rr * 1.02)); lamina(f"pro_faro_optica_{lado}_{k}", cir(rr * .74), .017, optica, .004, 3, (x_, z_, .010, rr * .76))
            x_, z_ = veh.fre(220 if not lado else 580, 638.5); cir = [(x_ + .021 * math.cos(a_), z_ + .021 * math.sin(a_)) for a_ in np.linspace(0, math.tau, 24, endpoint=False)]
            lamina(f"pro_antiniebla_{lado}", cir, .010, aro, .004, 3, (x_, z_, .008, .0215))
    morro()
    f0 = c.f
    def bache(s):                                          # el motor y el asfalto sacuden la carrocería
        x, y, z, g, cab, ala = f0(s)
        jx, jz, ja = volantazo(s)
        return x + jx, y, z + .020 * abs(math.sin(s * 19)) + jz, g, cab + .55 * math.sin(s * 27), ala + .8 * math.sin(s * 21 + 1) + ja
    def volantazo(s):                                      # «pasa»: bote y volantazo que se apagan
        h = s - 8.655
        if h <= 0: return 0., 0., 0.
        k = math.exp(-h * 7.5)
        return .085 * k * math.sin(h * 26), .075 * k * abs(math.sin(h * 24)), 4.6 * k * math.sin(h * 26)
    c.f = bache
    # la cámara viaja delante del cupé: él se le viene encima, se queda pegado al parabrisas y en 8,88 la pasa rozando
    D = ((7.60, 24.0), (7.90, 15.5), (8.07, 11.8), (8.30, 8.8), (8.50, 7.2), (8.66, 5.95), (8.78, 5.0), (8.88, 3.9), (9.10, 3.05))     # lente larga: morro y cara caben juntos; crece sin pausa hasta el final
    X = ((7.60, 1.05), (8.45, 1.40), (8.66, 1.16), (8.80, .82), (8.88, .66), (9.10, .46))     # al pasar, la cámara se va al arcén: queda carretera a la vista
    Z = ((7.60, 1.25), (8.07, 1.06), (8.30, .90), (8.66, .92), (8.88, .98), (9.10, 1.02))               # a la altura de los faros
    def lee(tb, s): return float(np.interp(s, [a for a, _ in tb], [b for _, b in tb]))
    def suave_(tb, s): return (lee(tb, s - .05) + 2 * lee(tb, s) + lee(tb, s + .05)) / 4
    ojo = lambda s: (suave_(X, s), c.f(s)[1] + suave_(D, s), suave_(Z, s))
    mira = lambda s: tuple(np.array(c.punto(s, (float(np.interp(s, [8.05, 8.30, 8.66, 8.88], [-.27, -.30, -.41, -.52])), .15, float(np.interp(s, [7.6, 8.07, 8.30, 8.50, 8.66, 8.88], [.88, .77, .700, .77, .88, .98]))))) - np.array((volantazo(s)[0], 0., volantazo(s)[1])))   # la cámara no sigue el bote: se ve
    t.camara([(7.60, ojo, mira, 62), (8.07, ojo, mira, 110, 1), (8.3, ojo, mira, 139, 2, "lineal"), (8.5, ojo, mira, 136, 2, "lineal"), (8.66, ojo, mira, 124, 3, "lineal"), (8.78, ojo, mira, 107, 0, "lineal"), (8.88, ojo, mira, 86, -5, "lineal"), (9.05, ojo, mira, 74, -9, "lineal")],
             golpes=[(8.89, .11)], pulso=.6, apertura=16., foco=lambda s: c.punto(s, (-.37, .10, 1.10)))
    t.mundo(arbol=False)
    alto_cielo = t.s.world.node_tree.nodes["v"].inputs[1]
    for k_ in t.claves():                                   # al cerrarse el encuadre el panorama baja con él: el azul no se sale del cuadro
        alto_cielo.default_value = 1 / math.radians(float(np.interp(t.seg(k_), [7.6, 8.25, 8.75, 9.0], [22., 11., 11., 20.]))); alto_cielo.keyframe_insert("default_value", frame=k_)
    c.sin_ventana(); c.hornear(); c.luces(faros=1.1)
    pinta(c, "sol7", tono=.497, sat=1.22, luz=.93)     # el amarillo del 12, sin lavarse con el sol de frente
    vol = c.v["volante"]; vol.location.z += .120; vol.location.y += .07      # el aro, justo bajo la barbilla: las manos en él y los dientes libres
    bpy.context.view_layer.update()
    for o_ in bib.hijos_de(c.r):                          # cabina de dibujo, un poco más alta: la cara entera cabe en el parabrisas
        if o_.type != "MESH" or o_ == vol: continue
        M_, p_ = Matrix.Identity(4), o_
        while p_ is not None and p_ != c.r: M_ = p_.matrix_local @ M_; p_ = p_.parent
        V_ = [M_ @ v.co for v in o_.data.vertices]
        if not V_ or max(v.z for v in V_) <= .98: continue
        o_.data = o_.data.copy(); Mi_ = M_.inverted()
        llaves_ = o_.data.shape_keys.key_blocks if o_.data.shape_keys else []      # la carrocería tiene formas (abolladuras): se estiran todas
        for datos in [o_.data.vertices] + [k_.data for k_ in llaves_]:
            for v in datos:
                w_ = M_ @ v.co
                if w_.z > .98: v.co = Mi_ @ Vector((w_.x, w_.y, .98 + (w_.z - .98) * 1.45))
    bpy.context.view_layer.update()
    e, q = .845, np.array((-.02, -.035, .270))
    g = c.sube("joven", "ilusion", escala=e, pos=tuple(q), ojoE=1.24, pup=.95, bg=1., bd=1., bw=.36, ba=.34, bc=.30, cejaA=.20, cejaH=.02, incl=(16., 0.), estira=.70, cab=(0., 15., -6.))
    g.parpadea = False
    for o_ in bpy.data.objects:
        if o_.name.startswith("joven"): o_.visible_glossy = False      # sin su cara duplicada en el capó
    # las dos manos, cerradas sobre el aro (se miden en el volante de verdad)
    M, o = Matrix.Identity(4), vol
    while o is not None and o != c.r:
        M = o.matrix_local @ M; o = o.parent
    vol.data = vol.data.copy(); Mi = M.inverted()
    V = np.array([tuple(M @ v.co) for v in vol.data.vertices]); c0 = (V.max(0) + V.min(0)) / 2
    for v, p in zip(vol.data.vertices, V):              # aro ancho y bajo, de dibujo: las manos quedan a los lados de la cara y la boca libre
        v.co = Mi @ Vector((c0[0] + (p[0] - c0[0]) * 1.42, p[1], c0[2] + (p[2] - c0[2]) * .57))
    V = np.array([tuple(M @ v.co) for v in vol.data.vertices]); cen = (V.max(0) + V.min(0)) / 2; rad = (V[:, 0].max() - V[:, 0].min()) / 2
    as_ = np.array(c._local("asiento"))
    def a_fig(p): d = p - as_; return (np.array((-d[0], -d[1], d[2])) - q) / e
    for lado, m, h, pm in ((1, "mI", "hI", "pI"), (-1, "mD", "hD", "pD")):          # +1 = izquierda del chico (−x del coche)
        xt = cen[0] - lado * rad * .93
        cerca = V[np.abs(V[:, 0] - xt) < .022]; p = cerca[np.argmax(cerca[:, 2])]
        g.base[m] = tuple(a_fig(p + np.array((0., -.040, .022))))      # el puño abraza el aro, no flota encima
        g.base[h] = (-.15 * lado, -.80, .55); g.base[pm] = (-.2 * lado, -.45, -.85)
    g.base.update(dI=(1., 1., 0.), dD=(1., 1., 0.), cI=(1., .3, -.5), cD=(-1., .3, -.5))
    g.en(8.36, .10, "sale", cejaH=.14, ojoE=1.34)                  # «un chico»: levanta la cara y se le abren los ojos
    g.en(8.50, .09, "suave", incl=(19.5, 0.), estira=.675, bw=.31, ba=.23)          # anticipa: se hunde sobre el volante
    g.en(8.60, .12, "rebote", incl=(12., 0.), estira=.66, feliz=1., bg=0., bo=.75, bw=.31, ba=.95, bc=.22, by=.02, bd=1., bl=1., cejaH=.34, cejaA=-.14)      # «pasa»: ¡uuuh!
    g.en(8.82, .12, "sale", estira=.68)
    def motor_(s):                                          # la cabeza tiembla con el motor y los rizos botan detrás
        k = 1.0 - .6 * tramo(s, 8.58, 8.66)
        g.base["cabO"] = (.006 * k * math.sin(s * 71), 0., .014 * k * math.sin(s * 47) + .006 * math.sin(s * 19))
        w2 = tramo(s, 8.74, 8.90)                            # la cara sigue a la cámara mientras el coche la pasa
        if w2 > 0:
            d = np.array(c.M(s).inverted() @ Vector(ojo(s))) - (as_ + np.array((-1, -1, 1)) * (q + e * np.array((0., 0., .66))))
            giro_ = max(-105., min(105., math.degrees(math.atan2(-d[0], d[1]))))
        else: giro_ = 0.
        cab_ = np.array((0., 15., -6.))                     # la cabeza, a mano: levanta la cara, se hunde, la echa atrás al gritar
        for t0, d0, cur, v in ((8.36, .10, "sale", (0., 21., 5.)), (8.50, .09, "suave", (0., 16.5, 1.)), (8.60, .12, "rebote", (0., 20., -10.)), (8.82, .12, "sale", (0., 12., 8.))):
            cab_ = cab_ + (np.array(v) - cab_) * tramo(s, t0, t0 + d0, cur)
        salta = tramo(s, 8.80, 8.90, "sale")                  # «¡uuuh!»: se echa contra el parabrisas, hacia la cámara
        g.base["cabO"] = (g.base["cabO"][0], -.045 * salta, g.base["cabO"][2] - .030 + .006 * salta)
        g.base["torsion"] = .40 * giro_ * w2; g.base["cab"] = (cab_[0] + .60 * giro_ * w2 + 3. * k * math.sin(s * 37), cab_[1] + 1.5 * k * math.sin(s * 53), cab_[2] + 3. * k * math.sin(s * 47))
        g.base["gorro"] = (.012 * abs(math.sin(s * 33)) * k - .012 - .028 * tramo(s, 8.58, 8.66), 3.5 * math.sin(s * 29), 4. * math.sin(s * 23))
        h = s - 8.67                                          # el volantazo le sacude la cabeza y el pelo, un pelín después que al coche
        if h > 0:
            k2 = math.exp(-h * 8.) * math.sin(h * 27)
            ca, gr, co = g.base["cab"], g.base["gorro"], g.base["cabO"]
            g.base["cab"] = (ca[0] + 8. * k2, ca[1], ca[2] + 16. * k2)
            g.base["cabO"] = (co[0] - .030 * k2, co[1], co[2])
            g.base["gorro"] = (gr[0], gr[1] + 9. * k2, gr[2] - 20. * k2)
    t.cada.append(motor_)
    ri, pon = _pieza("pro_fondo_cabina"); ri.parent = c.r              # interior en sombra: la luneta oscura y los respaldos detrás de él
    pon("luneta", uti.prisma(uti.rect_redondo(1.30, .50, .14, -.0, 1.08), -.82, -.81), mat.pbr("pro_cabina_fondo", "#4A6294", rugosidad=.85))
    for n_, x_ in (("resp_c", -.37), ("resp_p", .37)):
        pon(n_, uti.prisma(uti.rect_redondo(.46, .46, .14, x_, .88), -.60, -.50), mat.pbr("pro_respaldo", "#3A4A6B", rugosidad=.6))
        pon(n_ + "_cab", uti.prisma(uti.rect_redondo(.22, .14, .06, x_, 1.18), -.58, -.52), mat.pbr("pro_respaldo", "#3A4A6B", rugosidad=.6))
    for q_, hacia, w_, col in (((-.85, -.45, 1.40), (-.37, -.12, 1.25), 75, "#BFDBFF"), ((.20, -.48, 1.40), (-.37, -.12, 1.24), 65, "#FFE0A8"), ((-.10, .55, 1.22), (-.37, -.1, 1.05), 9, "#FFF3E0")):
        l = luz_area("cabina", q_, hacia, .35, w_, col); l.parent = c.r; l.visible_camera = l.visible_glossy = False
    l = luz_area("bajo_morro", (-.35, 3.05, .95), (-.35, 2.55, 0.), 1.7, 20., "#FFF1D8"); l.parent = c.r; l.visible_camera = l.visible_glossy = False      # el asfalto bajo el morro se lee
    rng = random.Random(7); mh = fx._mat_bocanada("#B4844E", 1.0, .30); mh2 = fx._mat_bocanada("#D9B27C", 1.0, .36)
    humo = []                                              # dos columnas de polvo pegadas al cupé: nacen en las ruedas traseras y suben tras el techo
    for lado, x0 in ((-1, -.92), (1, .34)):
        for i in range(64):
            o = fx._nueva_bocanada("fx_p07", mh if i % 3 else mh2, c.r, rng)
            humo.append((o, lado, x0, i / 64, [rng.random() for _ in range(5)]))
    def columnas(s):
        for o, lado, x0, f0_, w in humo:
            a = (f0_ + s * 1.55) % 1.0
            x = x0 + lado * .22 * a + (w[0] - .5) * .26 + .05 * math.sin(a * 9 + w[1] * 6)
            y = -1.45 - 1.9 * a - .35 * w[1]
            z = .22 + 1.85 * a ** .75 + (w[2] - .5) * .20
            v = tramo(a, 0., .06) * (1 - tramo(a, .78, 1.0))
            fx._poner_bocanada(o, (x, y, z), (.17 + .23 * a) * (.7 + .6 * w[3]), v, .05 + .55 * tramo(a, .5, 1.0), .2 + .7 * w[4], (w[0] * 6, w[1] * 6, w[2] * 6 + 3 * a))
    t.cada.append(columnas)


@plano("08", 9.05, 10.55, lugar="radar", tipo="inserto", camara="dolly",
       que="El cupé pasa como un rayo y se aleja con su estela de polvo; las cifras del radar trepan hasta noventa y nueve")
def p08(t):
    t.luz(az=215, al=42, giro=16)
    t.camara([(9.05, (2.92, -4.9, 1.30), (3.62, 0, 1.98), 28), (9.60, (2.95, -4.7, 1.32), (3.62, 0, 1.97), 28.5), (9.76, (2.96, -4.66, 1.32), (3.63, 0, 1.97), 28.6),
              (10.55, (3.10, -4.05, 1.40), (3.97, 0, 2.02), 31.8, -3, "suave")], golpes=[(9.36, .028), (9.66, .03)])
    t.mundo(arbol=False, evitar=[(RX, RY, .4)])
    r = radar(t); marca(t, r, [(0, 41), (9.14, 58), (9.22, 67), (9.30, 79), (9.38, 88), (9.46, 94), (9.56, 97), (9.66, 99)])
    # el latigazo: el poste se dobla como un muelle cuando el cupé pasa (hacia él, y tres vaivenes que se frenan)
    bpy.context.view_layer.update()
    TOPE, H = 18., 1.15
    def dobla(co, grados):
        A = math.radians(grados); h = max(co.z, 0.); a_ = A * min(h / H, 1.); k_ = H / A
        cx, cz = k_ * (1 - math.cos(a_)), k_ * math.sin(a_)
        if h > H: cx += (h - H) * math.sin(A); cz += (h - H) * math.cos(A)
        if co.z < 0: cz = co.z
        return Vector((cx + co.x * math.cos(a_), co.y, cz - co.x * math.sin(a_)))
    # todo lo que va en el panel se mueve rígido (está por encima de la curva); solo el cuerpo, con el poste, se deforma
    partes = uti._partes(r).partes; cuerpo = partes["cuerpo"]; rigidas = [o for k_, o in partes.items() if k_ != "cuerpo" and o.type == "MESH"]
    cuerpo.data = cuerpo.data.copy(); bm = bmesh.new(); bm.from_mesh(cuerpo.data)
    largas = [e for e in bm.edges if abs(e.verts[0].co.z - e.verts[1].co.z) > .25]
    bmesh.ops.subdivide_edges(bm, edges=largas, cuts=12, use_grid_fill=True); bm.to_mesh(cuerpo.data); bm.free()
    cuerpo.shape_key_add(name="recto", from_mix=False); llaves = []
    for signo in (1., -1.):
        sk = cuerpo.shape_key_add(name="dobla", from_mix=False)
        for v, d_ in zip(cuerpo.data.vertices, sk.data): d_.co = dobla(v.co.copy(), TOPE * signo)
        llaves.append((sk, signo))
    for k in t.claves():
        h = t.seg(k) - 9.302                              # primer vaivén más lento (el rótulo se lee) y luego sigue vibrando como un muelle hasta el corte
        A_ = -15. * tramo(h, -.03, .09, "lineal") * (math.exp(-h * 3.6) + .13 * tramo(h, .2, .5) * math.exp(-max(h - .5, 0) * .7)) * math.sin(14. * min(h, .22) + 21. * max(h - .22, 0.)) if h > 0 else 0.
        if A_ > 0: A_ *= .62                              # hacia la derecha menos: el panel no sale del cuadro
        for sk, signo in llaves:
            sk.value = max(A_ * signo, 0.) / TOPE; sk.keyframe_insert("value", frame=k)
        a_ = math.radians(A_); base_ = dobla(Vector((0., 0., H)), A_) if A_ else Vector((0., 0., H))
        for o in rigidas:
            o.location = (base_.x - H * math.sin(a_), 0., base_.z - H * math.cos(a_)); o.rotation_euler = (0., a_, 0.)
            o.keyframe_insert("location", frame=k); o.keyframe_insert("rotation_euler", frame=k)
    c = Coche(t, "cupe").ruta([(8.95, 1.85, -15.5), (9.30, 1.85, -1.5), (9.95, 1.82, 24.5), (10.60, 1.80, 50.5)]).hornear()      # no frena: se va haciendo un punto
    for m in c.v["pilotos"].data.materials:
        b_ = m.node_tree.nodes["Principled BSDF"]
        for n_ in ("Base Color", "Emission Color"):
            for li in list(b_.inputs[n_].links): m.node_tree.links.remove(li)
        b_.inputs["Base Color"].default_value = mat._color("#300000"); b_.inputs["Emission Color"].default_value = mat._color("#FF0600"); b_.inputs["Coat Weight"].default_value = 0.; b_.inputs["Specular IOR Level"].default_value = 0.
    for k in t.claves(): veh.encender(c.v, "pilotos", .5, k)
    fx.polvo_ruedas(c.r, t.c(9.22), t.c(10.45), tam=.22)          # la estela se queda estirada por toda la carretera
    fx.polvo_ruedas(c.r, t.c(9.36), t.c(10.45), color="#E0CBA4", tam=.15, semilla=11)
    # el rebufo arrastra unas hojas que cruzan rápido por debajo del panel y desaparecen antes del cuadro 26
    rng = random.Random(8); hojas = fx._mallas_hoja("#C9A24A")
    for i in range(16):
        o = fx._obj(f"pro_hoja08_{i}", hojas[i % 3], None, sombra=False)
        nace = 8 + rng.random() * 7; x0 = rng.uniform(2.5, 3.5); y0 = rng.uniform(-1.6, 1.6); z0 = rng.uniform(.08, .5)
        vx, vy, vz = rng.uniform(-.4, 1.4), rng.uniform(6., 11.), rng.uniform(1.0, 2.6); giro_ = [rng.uniform(-14, 14) for _ in range(3)]
        for k in t.claves():
            h = (k - nace) / 30.; e_ = .15 * min(max((k - nace) / 2., 0.), 1.) * min(max((24.5 - k) / 4., 0.), 1.)
            o.location = (x0 + vx * max(h, 0.), y0 + vy * max(h, 0.), z0 + vz * max(h, 0.) - 2.2 * max(h, 0.) ** 2); o.rotation_euler = tuple(a_ * h for a_ in giro_)
            o.scale = (max(e_, 1e-4),) * 3
            for canal in ("location", "rotation_euler", "scale"): o.keyframe_insert(canal, frame=k)
            o.hide_render = o.hide_viewport = e_ < .004; o.keyframe_insert("hide_render", frame=k); o.keyframe_insert("hide_viewport", frame=k)
    # el 99 da dos latidos de brillo: las cifras se encienden más y el ámbar le hace aureola
    led = uti._partes(r).partes["cifra0_9"].data.materials[0].node_tree.nodes["Principled BSDF"].inputs["Emission Strength"]; base_led = led.default_value
    halo = bpy.data.materials.new("halo_radar08"); halo.use_nodes = True; n, li = halo.node_tree.nodes, halo.node_tree.links; n.remove(n["Principled BSDF"])
    tc = n.new("ShaderNodeTexCoord"); lon = n.new("ShaderNodeVectorMath"); lon.operation = "LENGTH"; li.new(tc.outputs["UV"], lon.inputs[0])
    cae = n.new("ShaderNodeMapRange"); cae.interpolation_type = "SMOOTHERSTEP"; li.new(lon.outputs["Value"], cae.inputs[0]); cae.inputs[1].default_value, cae.inputs[2].default_value, cae.inputs[3].default_value, cae.inputs[4].default_value = .48, .99, 1.0, 0.
    k_ = n.new("ShaderNodeMath"); k_.operation = "MULTIPLY"; li.new(cae.outputs[0], k_.inputs[0])
    em = n.new("ShaderNodeEmission"); em.inputs["Color"].default_value = mat._color("#FFA800"); em.inputs["Strength"].default_value = 2.0
    tr = n.new("ShaderNodeBsdfTransparent"); mx = n.new("ShaderNodeMixShader"); li.new(k_.outputs[0], mx.inputs[0]); li.new(tr.outputs[0], mx.inputs[1]); li.new(em.outputs[0], mx.inputs[2]); li.new(mx.outputs[0], n["Material Output"].inputs["Surface"])
    N = 48; me = bpy.data.meshes.new("halo_radar08"); uvs = [(math.cos(i * math.tau / N), math.sin(i * math.tau / N)) for i in range(N)]
    me.from_pydata([(0, 0, 0)] + [(1.05 * a_, 0, 1.15 * b_) for a_, b_ in uvs], [], [(0, 1 + i, 1 + (i + 1) % N) for i in range(N)])
    capa = me.uv_layers.new()
    for pol in me.polygons:
        for j, v in zip(pol.loop_indices, pol.vertices): capa.data[j].uv = (0, 0) if v == 0 else uvs[v - 1]
    me.materials.append(halo); ha = bpy.data.objects.new("halo_radar08", me); t.s.collection.objects.link(ha); ha.parent = r.raiz; ha.location = (0, .30, 1.80)
    ha.visible_shadow = ha.visible_diffuse = ha.visible_glossy = False
    for k in t.claves():
        lat = sum(math.exp(-((k - q_) / (1.6 if k < q_ else 3.2)) ** 2) for q_ in (25, 36))
        led.default_value = base_led * (1. + 1.3 * lat); led.keyframe_insert("default_value", frame=k)
        k_.inputs[1].default_value = .80 * lat; k_.inputs[1].keyframe_insert("default_value", frame=k)
        ha.scale = (.86 + .16 * lat,) * 3; ha.keyframe_insert("scale", frame=k)
    # el polvo que levantó el cupé cae alrededor del panel, por los lados, sin taparlo
    rng = random.Random(21); grano = mat.pbr("pro_grano08", "#D9B77E", rugosidad=.9, emision="#B98F52", fuerza=.25)
    for i in range(70):
        o = fx._obj(f"pro_grano08_{i}", fx._malla(f"pro_grano08_{i}", *uti.bolita(1.0, (0, 0, 0), 8), grano, True), None, sombra=False)
        lado = -1 if i % 3 else 1
        x0 = RX + lado * (rng.uniform(.74, 1.45) if lado < 0 else rng.uniform(.70, 1.05)); y0 = rng.uniform(-.35, .5); z0 = rng.uniform(2.3, 3.7)
        nace = 13 + rng.random() * 22; vel = rng.uniform(.55, 1.2); tam = rng.uniform(.010, .024); fase = rng.random() * 6
        for k in t.claves():
            h = (k - nace) / 30.; e_ = tam * min(max((k - nace) / 3., 0.), 1.)
            o.location = (x0 + .05 * math.sin(h * 9 + fase), y0, z0 - vel * max(h, 0.) - .5 * max(h, 0.) ** 2); o.scale = (max(e_, 1e-4),) * 3
            o.keyframe_insert("location", frame=k); o.keyframe_insert("scale", frame=k)
            o.hide_render = o.hide_viewport = e_ < .002; o.keyframe_insert("hide_render", frame=k); o.keyframe_insert("hide_viewport", frame=k)
    for i in range(12):
        o = fx._obj(f"pro_hojab08_{i}", hojas[i % 3], None, sombra=False)
        lado = -1 if i % 3 else 1
        x0 = RX + lado * (rng.uniform(.78, 1.35) if lado < 0 else rng.uniform(.72, .90)); y0 = rng.uniform(-.35, .4); z0 = rng.uniform(2.4, 3.5)
        nace = 14 + rng.random() * 18; vel = rng.uniform(.35, .8); fase = rng.random() * 6
        for k in t.claves():
            h = (k - nace) / 30.; e_ = .12 * min(max((k - nace) / 3., 0.), 1.)
            o.location = (x0 + .12 * math.sin(h * 7 + fase), y0, z0 - vel * max(h, 0.)); o.rotation_euler = (1.2 * math.sin(h * 8 + fase), h * 4, fase + h * 3)
            o.scale = (max(e_, 1e-4),) * 3
            for canal in ("location", "rotation_euler", "scale"): o.keyframe_insert(canal, frame=k)
            o.hide_render = o.hide_viewport = e_ < .004; o.keyframe_insert("hide_render", frame=k); o.keyframe_insert("hide_viewport", frame=k)


@plano("09", 10.55, 11.90, lugar="radar", tipo="inserto", camara="mano", angulo="cuneta",
       que="Desde la cuneta, el noventa y nueve parpadea enorme y, detrás del poste, el cupé clava los frenos con las luces rojas encendidas")
def p09(t):
    t.luz(az=150, al=42, giro=28, sol=3.9, cielo=.88)
    t.camara([(10.55, (5.74, -2.90, .44), (3.86, .63, 1.27), 27, 8), (11.90, (5.70, -2.68, .42), (3.83, .88, 1.34), 27.6, 10)], apertura=2.8, golpes=[(10.72, .06), (10.98, .04)])
    t.mundo(arbol=False, evitar=[(RX, RY, .4), (5.72, -2.8, .4)])
    r = radar(t, giro=22); marca(t, r, [(0, 99)])
    enciende = lambda k: ((k + 2) % 10) < 6                  # el parpadeo: cifras, halo y resplandor al mismo ritmo
    b = uti._partes(r).partes["cifra0_9"].data.materials[0].node_tree.nodes["Principled BSDF"]; led = b.inputs["Emission Strength"]
    b.inputs["Emission Color"].default_value = mat._color("#FFB400"); b.inputs["Base Color"].default_value = mat._color("#3A2600"); b.inputs["Specular IOR Level"].default_value = 0.
    halo = bpy.data.materials.new("halo_radar"); halo.use_nodes = True; n, li = halo.node_tree.nodes, halo.node_tree.links; n.remove(n["Principled BSDF"])
    tc = n.new("ShaderNodeTexCoord"); lon = n.new("ShaderNodeVectorMath"); lon.operation = "LENGTH"; li.new(tc.outputs["UV"], lon.inputs[0])
    cae = n.new("ShaderNodeMapRange"); cae.interpolation_type = "SMOOTHERSTEP"; li.new(lon.outputs["Value"], cae.inputs[0]); cae.inputs[1].default_value, cae.inputs[2].default_value, cae.inputs[3].default_value, cae.inputs[4].default_value = .50, .98, 1.0, 0.
    k_ = n.new("ShaderNodeMath"); k_.operation = "MULTIPLY"; li.new(cae.outputs[0], k_.inputs[0])
    em = n.new("ShaderNodeEmission"); em.inputs["Color"].default_value = mat._color("#FFB000"); em.inputs["Strength"].default_value = 1.8
    tr = n.new("ShaderNodeBsdfTransparent"); mx = n.new("ShaderNodeMixShader"); li.new(k_.outputs[0], mx.inputs[0]); li.new(tr.outputs[0], mx.inputs[1]); li.new(em.outputs[0], mx.inputs[2]); li.new(mx.outputs[0], n["Material Output"].inputs["Surface"])
    N = 48; me = bpy.data.meshes.new("halo_radar"); uvs = [(math.cos(i * math.tau / N), math.sin(i * math.tau / N)) for i in range(N)]
    me.from_pydata([(0, 0, 0)] + [(1.05 * a, 0, 1.15 * b) for a, b in uvs], [], [(0, 1 + i, 1 + (i + 1) % N) for i in range(N)])
    capa = me.uv_layers.new()
    for pol in me.polygons:
        for j, v in zip(pol.loop_indices, pol.vertices): capa.data[j].uv = (0, 0) if v == 0 else uvs[v - 1]
    me.materials.append(halo); h = bpy.data.objects.new("halo_radar", me); t.s.collection.objects.link(h); h.parent = r.raiz; h.location = (0, .30, 1.80); h.scale = (.95, 1., .95)
    h.visible_shadow = h.visible_diffuse = h.visible_glossy = False
    for k in t.claves():
        led.default_value = 3.4 if enciende(k) else .03; led.keyframe_insert("default_value", frame=k)
        k_.inputs[1].default_value = .56 if enciende(k) else 0.; k_.inputs[1].keyframe_insert("default_value", frame=k)
    c = Coche(t, "cupe").ruta([(10.4, 1.80, 2.2, 3), (10.55, 1.46, 3.55, 6), (10.72, 1.02, 5.00, 9), (10.86, .66, 5.82, 13), (11.0, .44, 6.28, 15), (11.2, .32, 6.54, 16), (11.48, .27, 6.62, 17), (12.2, .27, 6.62, 17)])      # entra ya pasado el poste
    f0 = c.f                                                 # la frenada pesa: el morro se clava del 7 al 13, para hacia el 29, rebota atrás y se mece hasta el corte
    CLAVA = [(10.62, 0.), (10.72, 5.0), (10.82, 9.0), (10.90, 8.2), (10.99, 3.0), (11.08, 6.2), (11.20, 4.6), (11.34, 4.3), (11.45, 3.4), (11.565, -3.8), (11.695, 2.8), (11.795, -2.0), (11.883, 1.2), (11.95, 0.)]
    ATRAS = [(11.34, 0.), (11.57, .34), (11.72, .12), (11.83, .24), (11.95, .17)]
    def curva(claves, s):      # valor de una lista de (segundo, valor) en el instante s, con cada tramo suavizado
        sig = sum(seg < s for seg, _ in claves)
        if sig in (0, len(claves)): return claves[min(sig, len(claves) - 1)][1]
        antes, despues = claves[sig - 1], claves[sig]
        return antes[1] + tramo(s, antes[0], despues[0], "suave") * (despues[1] - antes[1])
    def pesa(s):
        x, y, z, g, cab, ala = f0(s); atras = curva(ATRAS, s); a = math.radians(g)
        return x + atras * math.sin(a), y - atras * math.cos(a), z, g, cab - curva(CLAVA, s), ala
    c.f = pesa; c.hornear()
    ruedas = [(o, o.location.z, o.location.y) for o in veh._ruedas(c.v)]      # la suspensión: la carrocería se va más que las ruedas
    for k in t.claves():
        giro_ = math.sin(math.radians(-curva(CLAVA, t.seg(k))))
        for o, z0, y0 in ruedas: o.location.z = z0 - .4 * (y0 - c.pivote) * giro_; o.keyframe_insert("location", index=2, frame=k)
    for m in c.v["pilotos"].data.materials:
        b = m.node_tree.nodes["Principled BSDF"]
        for n in ("Base Color", "Emission Color"):
            for li in list(b.inputs[n].links): m.node_tree.links.remove(li)
        b.inputs["Base Color"].default_value = mat._color("#200000"); b.inputs["Emission Color"].default_value = mat._color("#FF0000"); b.inputs["Coat Weight"].default_value = 0.; b.inputs["Specular IOR Level"].default_value = 0.
    for k in t.claves(): veh.encender(c.v, "pilotos", 1.25 if enciende(k) else .5, k)      # los frenos laten con el número
    for x in (-.62, .62):                                   # el rojo mancha el asfalto y el humo
        l = luz_area("freno", (x, -2.55, .75), (x, -3.6, .1), .22, 22, "#FF0A00"); l.parent = c.r; l.visible_camera = l.visible_glossy = False
        for k in t.claves(): l.data.energy = 34 if enciende(k) else 12; l.data.keyframe_insert("energy", frame=k)
    pv = np.array([tuple(v.co) for v in c.v["pilotos"].data.vertices]); mw = c.v["pilotos"].matrix_local
    pv = np.array([tuple(mw @ Vector(v)) for v in pv])
    rojo = halo.copy(); rojo.node_tree.animation_data_clear(); rn = rojo.node_tree.nodes; em2 = next(x for x in rn if x.type == "EMISSION"); em2.inputs["Color"].default_value = mat._color("#FF0800"); em2.inputs["Strength"].default_value = 2.4
    mr = next(x for x in rn if x.type == "MAP_RANGE"); mr.inputs[1].default_value = .05
    mu = next(x for x in rn if x.type == "MATH")
    for lado in (pv[pv[:, 0] < 0], pv[pv[:, 0] > 0]):
        cx, cz = (lado[:, 0].min() + lado[:, 0].max()) / 2 * .80, (lado[:, 2].min() + lado[:, 2].max()) / 2
        g = bpy.data.objects.new("halo_freno", h.data.copy()); g.data.materials[0] = rojo; t.s.collection.objects.link(g); g.parent = c.r
        g.location = (cx, lado[:, 1].min() - .06, cz); g.scale = (.37, 1., .22); g.visible_shadow = g.visible_diffuse = g.visible_glossy = False
    for k in t.claves():
        mu.inputs[1].default_value = .85; mu.inputs[1].keyframe_insert("default_value", frame=k)
    fx.polvo_ruedas(c.r, t.c(10.60), t.c(11.0), color="#F4F2EE", tam=.17)
    def viento(nube, s0, vx=-.85, vz=.03):                     # el humo se abre y se lo lleva el viento
        b_ = Vector(nube.location)
        for k in t.claves():
            h_ = max(0., t.seg(k) - s0); nube.location = b_ + Vector((vx * h_, 0., vz * h_)); nube.scale = (1 + .22 * h_, 1 + .22 * h_, .72 - .2 * min(h_, 1.))
            nube.keyframe_insert("location", frame=k); nube.keyframe_insert("scale", frame=k)
    def sin_terron(nube):
        for o in [o for o in nube.children if o.name.startswith("fx_polvo_t")]:
            for col in list(o.users_collection): col.objects.unlink(o)
        return nube
    for i, x in enumerate((-.90, .90)):                      # primer mordisco: humo desde el cuadro 3
        q = c.punto(10.66, (x * 1.08, -1.80, 0.)); viento(sin_terron(fx.polvo_impacto((q.x, q.y, .05), t.c(10.617) + i, radio=.30, color="#F2EFE8", semilla=11 + i)), 10.9)
        q = c.punto(11.45, (x * 1.15, -2.15, 0.)); viento(sin_terron(fx.polvo_impacto((q.x, q.y, .05), t.c(11.22) + i, radio=.34, color="#E6E2DA", semilla=21 + i)), 11.25, -1.1, .05)
    for i, x in enumerate((-.95, .95)):                      # el frenazo levanta una nube a ras de cada rueda trasera
        q = c.punto(11.02, (x * 1.32, -1.70, 0.)); nube = fx.polvo_impacto((q.x, q.y, .05), t.c(10.90) + i, radio=.32, color="#EDE9E2", semilla=3 + i)
        viento(sin_terron(nube), 11.1)                       # sin terrones: en el asfalto se leían como piezas caídas
    luces = [(luz_area("ambar_suelo", (4.85, -.85, 1.7), (5.05, -1.0, 0.), .8, 1, "#FFC200"), 180.), (luz_area("ambar_cara", (4.95, -.95, 2.05), (4.55, .1, 2.15), .7, 1, "#FFAA00"), 30.), (luz_area("ambar_poste", (5.25, -.25, .9), (4.55, .12, 1.0), .5, 1, "#FFB400"), 40.)]
    for l, w in luces:
        l.visible_camera = l.visible_glossy = False
        for k in t.claves(): l.data.energy = w if enciende(k) else 0.; l.data.keyframe_insert("energy", frame=k)


# ─────────────────────────────────────────────── 4. Se ve tan bien que da la vuelta y lo intenta otra vez.
@plano("10", 11.90, 13.25, lugar="cabina", tipo="primer_plano", camara="dolly",
       que="El chico mira hacia atrás y los ojos se le llenan de brillo con el parpadeo ámbar en la cara")
def p10(t):
    t.luz(az=120, al=40, giro=188, panorama=(90., 17., .012))           # azul y nubes como en el 8 y el 9: el cuadro solo ve el cielo bajo
    t.nivel = 1.75                                                      # el blanco menos quemado, para que el ámbar le cambie la cara
    c = Coche(t, "cupe", 1.7, 17.0, 0).hornear()
    vol = c.v["volante"]; vol.location.z += .016; vol.location.y += .03
    bpy.context.view_layer.update()
    e = .80
    d = c.sube("joven", "asombro", escala=e, pos=(0., 0., .050))
    t.camara([(11.9, (.42, 2.26, 1.43), (-.34, .05, 1.045), 47), (12.40, (.26, 2.08, 1.45), (-.355, .05, 1.07), 48.5, 2), (13.25, (.06, 1.84, 1.45), (-.35, .05, 1.07), 50.5, 4, "sale")], sigue=c, apertura=2.8, golpes=[(12.42, .025)])
    t.mundo(arbol=False)
    cr = c.v["cristales"]; cr.data = cr.data.copy()                      # parabrisas sin el reflejo que le cruzaba el pelo
    for i_, m in enumerate(cr.data.materials):
        m = m.copy(); cr.data.materials[i_] = m
        for nd in m.node_tree.nodes:
            if nd.bl_idname == "ShaderNodeFresnel": nd.inputs["IOR"].default_value = 1.10
    # las dos manos sobre el aro, con los dedos por delante
    M, o = Matrix.Identity(4), vol
    while o is not None and o != c.r:
        M = o.matrix_local @ M; o = o.parent
    vol.data = vol.data.copy(); Mi = M.inverted()
    V = np.array([tuple(M @ v.co) for v in vol.data.vertices]); c0 = (V.max(0) + V.min(0)) / 2
    for v, p in zip(vol.data.vertices, V):
        v.co = Mi @ Vector((c0[0] + (p[0] - c0[0]) * 1.20, p[1], c0[2] + (p[2] - c0[2]) * .72))
    V = np.array([tuple(M @ v.co) for v in vol.data.vertices]); cen = (V.max(0) + V.min(0)) / 2; rad = (V[:, 0].max() - V[:, 0].min()) / 2
    as_ = np.array(c._local("asiento"))
    def a_fig(p): d_ = p - as_; return (np.array((-d_[0], -d_[1], d_[2])) - (0., 0., .006)) / e
    manos = {}
    for lado, m, h, pm in ((1, "mI", "hI", "pI"), (-1, "mD", "hD", "pD")):
        xt = cen[0] - lado * rad * .70
        cerca = V[np.abs(V[:, 0] - xt) < .024]; p = cerca[np.argmax(cerca[:, 2])]
        manos[m] = a_fig(p + np.array((0., -.030, -.002)))
        d.base[m] = tuple(manos[m]); d.base[h] = (-.18 * lado, -.85, .12); d.base[pm] = (0., -.15, -1.)
    d.base.update(dI=(.92, .8, 0.), dD=(.92, .8, 0.), cI=(1., .3, -.6), cD=(-1., .3, -.6))
    for q, hacia, w_ in (((-.37, -1.05, 1.34), (-.37, -.20, 1.20), 200), ((-.95, -.45, 1.42), (-.37, -.1, 1.25), 90), ((-.05, .10, 1.44), (-.37, -.18, 1.34), 12)):      # contorno frío para los rizos
        l = luz_area("rizos", q, hacia, .5, w_, "#CFE3FF"); l.parent = c.r; l.visible_camera = l.visible_glossy = False
    d.pon(cab=(-52., 2., 0.), mira=(-.7, .1)); d.parpadea = False
    d.en(12.04, .12, "suave", estira=.66, cab=(-58., -2., -4.))                                 # anticipa: se hunde antes de girar
    d.en(12.18, .14, "rebote", cab=(-49., 5., 0.), mira=(-.9, .05), cara="asombro", estira=.76)
    d.en(12.42, .16, "muelle", cara="ilusion", ojoE=1.38, estira=.80, cab=(-48., 7., 7.), mira=(-.85, .05), ba=.56, bw=.34)
    d.en(12.62, .08, "sale", estira=.74, cab=(-45., 3., 5.))                                     # «bien»: coge aire y ladea la cabeza de gusto al otro lado
    d.en(12.70, .20, "rebote", incl=(9., 0.), estira=.83, cab=(-36., 9., -9.), mira=(-.65, .05), bw=.37, ba=.62)
    d.en(13.00, .16, "rebote", incl=(6., -1.), estira=.82, cab=(-30., 9., -5.), cejaA=.26, cejaH=-.03, by=-.02)   # «que»: cejas de «otra vez» y se echa sobre el volante
    d.en(12.335, .03, "sale", ojo=0., estira=.72, cejaH=-.02, cab=(-48., -3., 3.))
    d.en(12.421, .0005, "lineal", ojo=0.); d.en(12.422, .008, "lineal", ojo=1.)
    d.en(12.424, .09, "sale", cejaH=.36); d.en(12.53, .14, "suave", cejaH=.20)
    cuadro10 = lambda n_: 11.9 + (n_ - 1) / 30.
    for n_, tam_ in ((17, .42), (18, .70), (19, .98), (20, 1.32), (21, 1.20)):
        d.simbolo(cuadro10(n_) - 1 / 60., cuadro10(n_) + 1 / 60., "brillo", tam_)
    d.simbolo(cuadro10(22) - 1 / 60., 99, "brillo", 1.15)
    vol_y = vol.rotation_euler.z
    def rebota(s):                                             # rizos que botan con el giro y con el brillo; los dedos aprietan el aro
        a = sum(k_ * math.exp(-(s - q_) * 7) * math.sin((s - q_) * 30) for q_, k_ in ((12.20, .7), (12.44, 1.)) if s > q_)
        d.base["gorro"] = (.012 * a, 7. * a, 4. * a)
        g_ = tramo(s, 12.98, 13.14, "rebote")                    # las manos ya tuercen el aro antes del corte: va a dar la vuelta
        for m, lado_ in (("mI", 1), ("mD", -1)): d.base[m] = tuple(manos[m] + np.array((-.010 * g_, 0., .010 * a + .030 * lado_ * g_ - (.040 if lado_ < 0 else 0.) * tramo(s, 12.86, 13.04))))
        vol.rotation_euler.z = vol_y - math.radians(14) * g_; vol.keyframe_insert("rotation_euler", frame=t.c(s))
    t.cada.append(rebota)
    for q, hacia in (((-.80, -.60, 1.42), (-.37, -.80, 1.15)), ((.10, -.60, 1.42), (-.30, -.80, 1.15))):
        l = luz_area("fondo_rizos", q, hacia, .35, 22, "#9FC0FF"); l.parent = c.r; l.visible_camera = l.visible_glossy = False
    # por la luneta se ve el mundo: fuera el cristal trasero, y detrás el radar de verdad con su 99 parpadeando, a escala, sobre la carretera
    for o in [o for o in c.v.objetos if o.type == "MESH" and not any(q_ in o.name for q_ in ("volante", "rueda", "llanta"))]:
        o.data = o.data.copy(); mw_ = c.r.matrix_world.inverted() @ o.matrix_world      # fuera la luneta, su goma y la tapa de atrás (desde aquí solo se ven por el hueco): por él asoma el mundo de verdad
        bm = bmesh.new(); bm.from_mesh(o.data); luna_ = o.name.startswith("veh_cupe_cristales"); dentro_ = o.name.startswith("veh_cupe_interior")
        fuera = []
        for f_ in bm.faces:
            q_ = mw_ @ f_.calc_center_median()
            if q_.y < (-.80 if dentro_ else -1.0) and q_.z > .66 and (luna_ or (q_.z < 1.17 and abs(q_.x) < .66)): fuera.append(f_)
        if fuera: bmesh.ops.delete(bm, geom=fuera, context="FACES"); bm.to_mesh(o.data)
        bm.free()
    rd = radar(t, x=.53, y=10.9, giro=180, escala=.81); rd.raiz.location.z = .29; marca(t, rd, [(0, 99)]); uti.parpadear_velocidad(rd, t.c(11.9) - 3, t.n + 5, 10)
    hm = bpy.data.materials.new("halo_radar10"); hm.use_nodes = True; hn, hl = hm.node_tree.nodes, hm.node_tree.links; hn.remove(hn["Principled BSDF"])
    tc = hn.new("ShaderNodeTexCoord"); lon = hn.new("ShaderNodeVectorMath"); lon.operation = "LENGTH"; hl.new(tc.outputs["Object"], lon.inputs[0])
    cae = hn.new("ShaderNodeMapRange"); cae.interpolation_type = "SMOOTHERSTEP"; hl.new(lon.outputs["Value"], cae.inputs[0]); cae.inputs[1].default_value, cae.inputs[2].default_value, cae.inputs[3].default_value, cae.inputs[4].default_value = .45, 1.0, 1.0, 0.
    hk = hn.new("ShaderNodeMath"); hk.operation = "MULTIPLY"; hl.new(cae.outputs[0], hk.inputs[0])
    hem = hn.new("ShaderNodeEmission"); hem.inputs["Color"].default_value = mat._color("#FFB000"); hem.inputs["Strength"].default_value = 1.5
    htr = hn.new("ShaderNodeBsdfTransparent"); hmx = hn.new("ShaderNodeMixShader"); hl.new(hk.outputs[0], hmx.inputs[0]); hl.new(htr.outputs[0], hmx.inputs[1]); hl.new(hem.outputs[0], hmx.inputs[2]); hl.new(hmx.outputs[0], hn["Material Output"].inputs["Surface"])
    hme = bpy.data.meshes.new("halo_radar10"); hme.from_pydata([(0, 0, 0)] + [(math.cos(i * math.tau / 48), 0, math.sin(i * math.tau / 48)) for i in range(48)], [], [(0, 1 + i, 1 + (i + 1) % 48) for i in range(48)])
    hme.materials.append(hm); ho = bpy.data.objects.new("halo_radar10", hme); t.s.collection.objects.link(ho); ho.parent = rd.raiz; ho.location = (0, .30, 1.80); ho.scale = (1.0, 1., 1.05)
    ho.visible_shadow = ho.visible_diffuse = ho.visible_glossy = False
    for k in t.claves(): hk.inputs[1].default_value = .22 + .40 * (1. if ((k + 3) % 10) < 6 else 0.); hk.inputs[1].keyframe_insert("default_value", frame=k)
    # el parpadeo ámbar: tiñe cara, pelo, ropa y asiento desde el lado al que mira (+X del coche)
    enciende = lambda k: (.45, .8, 1., 1., 1., 1., .65, .3, 0., 0.)[(k + 3) % 10]      # sube y baja en tres cuadros: sin fogonazo
    dire = Vector((.88, .40, .22)).normalized()
    fuerzas = []
    for m in {m for ob in (d.z.o, d.h.o, d.c.o, *(d.sombrero or [])) for m in ob.data.materials if m and m.use_nodes and "propia" in m.node_tree.nodes and m.name != "tinta_casco"}:
        nt = m.node_tree; n_, li = nt.nodes, nt.links; em = n_["propia"]
        col = em.inputs[0].links[0].from_socket if em.inputs[0].is_linked else None
        geo = n_.new("ShaderNodeNewGeometry"); dot = n_.new("ShaderNodeVectorMath"); dot.operation = "DOT_PRODUCT"; li.new(geo.outputs["Normal"], dot.inputs[0]); dot.inputs[1].default_value = dire
        ramp = n_.new("ShaderNodeMapRange"); ramp.interpolation_type = "SMOOTHSTEP"; li.new(dot.outputs["Value"], ramp.inputs[0]); ramp.inputs[1].default_value, ramp.inputs[2].default_value, ramp.inputs[3].default_value, ramp.inputs[4].default_value = -.05, .75, .34, 1.
        kv = n_.new("ShaderNodeMath"); kv.operation = "MULTIPLY"; li.new(ramp.outputs[0], kv.inputs[0]); fuerzas.append(kv.inputs[1])
        tinte = n_.new("ShaderNodeMix"); tinte.data_type = "RGBA"; li.new(kv.outputs[0], tinte.inputs[0]); tinte.inputs[6].default_value = (1., 1., 1., 1.); tinte.inputs[7].default_value = (1.0, .47, .11, 1.)
        mul = n_.new("ShaderNodeVectorMath"); mul.operation = "MULTIPLY"; li.new(tinte.outputs[2], mul.inputs[0])
        if col is not None: li.new(col, mul.inputs[1])
        else: mul.inputs[1].default_value = tuple(em.inputs[0].default_value)[:3]
        li.new(mul.outputs[0], em.inputs[0])
        dif = next((x for x in n_ if x.type == "BSDF_DIFFUSE" and x.inputs[0].is_linked), None)
        if dif is not None: li.new(mul.outputs[0], dif.inputs[0])
    for k in t.claves():
        for f_ in fuerzas: f_.default_value = enciende(k); f_.keyframe_insert("default_value", frame=k)
    luces = [(luz_area("ambar_int", (.55, .30, 1.42), (-.37, -.10, 1.12), .35, 1, "#FFB050"), 30., 0.), (luz_area("ambar_asiento", (.40, -.30, 1.36), (-.55, -.55, .95), .35, 1, "#FFB050"), 26., 0.),
             (luz_area("ambar", (1.5, 2.2, 1.7), (-.35, 0., 1.05), .6, 1, AMBAR), 16., 1.)]
    for l, fuerte, flojo in luces:
        l.parent = c.r; l.visible_camera = l.visible_glossy = False
        for k in t.claves(): l.data.energy = flojo + (fuerte - flojo) * enciende(k); l.data.keyframe_insert("energy", frame=k)


@plano("11", 13.25, 14.15, lugar="carretera", tipo="general", camara="fija",
       que="Visto desde arriba, el cupé da media vuelta derrapando con las ruedas echando humo")
def p11(t):
    t.luz(az=230, al=40, giro=0)
    K = [(13.25, (2.8, 10.0, 8.6), (1.7, 19.4, 1.3), 46), (13.40, (2.4, 11.1, 8.9), (.40, 20.9, 1.6), 44, 3), (13.55, (2.0, 11.5, 9.0), (-.40, 21.2, 1.60), 48.5, 4),
         (13.67, (1.75, 11.7, 8.9), (-.82, 21.2, 1.55), 51.5, 4), (13.80, (1.0, 12.0, 7.2), (-1.50, 20.2, 1.65), 54, 4), (13.94, (-.3, 11.6, 4.8), (-1.86, 18.8, 1.20), 63, 4), (14.15, (-.95, 11.2, 3.75), (-1.76, 17.2, .92), 65, 2)]
    t.camara(K, apertura=None, golpes=[(13.36, .05), (13.98, .06)])      # alta y cerca: el coche llena el cuadro y las marcas cruzan el primer término
    t.mundo(arbol=False)
    c = Coche(t, "cupe").ruta([(12.80, 2.0, 5.5, 0), (13.05, 2.0, 13.4, 0), (13.22, 2.0, 17.7, 14), (13.38, 1.2, 20.8, 68), (13.52, -.1, 21.4, 122), (13.68, -1.05, 20.6, 154), (13.86, -1.6, 19.4, 170), (14.06, -1.85, 18.1, 177), (14.35, -1.9, 15.8, 180)])
    def morro():
        """De cerca, los negros de la chapa cortaban recto y el faro era un parche blanco: aquí todo sigue el relieve modelado."""
        from mathutils.bvhtree import BVHTree
        cu, fa = c.v["carroceria"], c.v["faros"]; cu.data = cu.data.copy()
        esp = lambda pts: [(800 - u, w) for u, w in pts][::-1]            # el otro lado del coche; medidas de la vista frontal de `vehiculos`
        pol = lambda pts: [veh.fre(*p) for p in pts]
        ANTI = [(201, 628), (202, 618), (205.5, 611.5), (211, 608.7), (235, 608), (263, 610.5), (258, 621), (251, 636), (247, 650), (243, 655), (225, 653), (210, 650.5), (203.5, 646), (201, 638)]
        ALTA = [(316, 581), (320, 576), (330, 574), (400, 573.5), (470, 574), (480, 576), (484, 581), (481, 588), (472, 594), (455, 596), (400, 597), (345, 596), (328, 594), (319, 588)]
        BAJA = [(281, 655), (285, 645), (293, 629), (301, 616), (307, 608.5), (314, 604), (326, 602), (400, 601.5), (474, 602), (486, 604), (493, 608.5), (499, 616), (507, 629), (515, 645), (519, 655), (500, 657.5), (400, 659), (300, 657.5)]
        PLACA = [(362.8, 609), (365, 605.5), (370, 604.2), (430, 604.2), (434.4, 605.4), (436.2, 609), (436.2, 634), (434, 638.2), (430, 639.2), (370, 639.2), (365, 638.2), (362.8, 634)]
        FARO = [(193, 548), (197, 541), (206, 537), (230, 541), (262, 547.5), (288, 552.5), (300, 558), (310, 567), (310, 572), (304, 578), (297, 580), (270, 577), (240, 573), (212, 569.5), (200, 567), (194, 560)]
        zonas = [("negro", pol(ANTI)), ("negro", pol(esp(ANTI))), ("negro", pol(ALTA)), ("negro", pol(BAJA)), ("placa", pol(PLACA))]
        bm = bmesh.new(); bm.from_mesh(cu.data); cerca_ = {f for f in bm.faces if f.calc_center_median().y > 1.60}
        for _, P in zonas:                                                # corta la chapa por cada contorno
            for (x0, z0), (x1, z1) in zip(P, P[1:] + P[:1]):
                L2 = (x1 - x0) ** 2 + (z1 - z0) ** 2; caras = []
                for f in cerca_:
                    q = f.calc_center_median(); k = min(max(((q.x - x0) * (x1 - x0) + (q.z - z0) * (z1 - z0)) / L2, 0.), 1.)
                    if (q.x - x0 - k * (x1 - x0)) ** 2 + (q.z - z0 - k * (z1 - z0)) ** 2 < .0009: caras.append(f)
                if caras:
                    geo = list({v for f in caras for v in f.verts}) + list({e for f in caras for e in f.edges}) + caras
                    r_ = bmesh.ops.bisect_plane(bm, geom=geo, plane_co=(x0, 0., z0), plane_no=(z1 - z0, 0., x0 - x1), dist=1e-5)
                    cerca_ |= {g_ for g_ in r_["geom"] if isinstance(g_, bmesh.types.BMFace)}
        bm.to_mesh(cu.data); bm.free()
        cen, nor = veh._datos_caras(cu.data); idx = np.empty(len(cu.data.polygons), np.int32); cu.data.polygons.foreach_get("material_index", idx)
        mats = [m.name.split(".")[0] for m in cu.data.materials]; n_, p_ = mats.index("veh_cupe_negro"), mats.index("veh_cupe_placa")
        delante = cen[:, 1] > 1.60; idx[delante & ((idx == n_) | (idx == p_))] = 0
        for clase, P in zonas:
            idx[delante & (nor[:, 1] > -.25) & veh._en_poligono(cen[:, 0], cen[:, 2], P)] = n_ if clase == "negro" else p_
        cu.data.polygons.foreach_set("material_index", idx); cu.data.update()
        # el faro: carcasa oscura con barniz, cuatro ópticas y una tira de luz, pegadas a la curva de la chapa
        VS, FS = [], []
        for o in (cu, fa):
            b0 = len(VS); VS += [v.co.copy() for v in o.data.vertices]; FS += [[b0 + k for k in p.vertices] for p in o.data.polygons if p.center.y > 1.30]
        bvh = BVHTree.FromPolygons(VS, FS)
        class Chapa:
            def punto(self, vista, a, z, desde=None):
                h_, n2, *_ = bvh.ray_cast(Vector((a, 8., z)), Vector((0., -1., 0.))); return h_, n2
        def lamina(nombre, P, alto, m, paso=.005, alisa=14, lomo=None):
            A = np.array(P); x0, z0 = A.min(0); x1, z1 = A.max(0); nx, nz = max(4, int((x1 - x0) / paso)), max(4, int((z1 - z0) / paso))
            b = bmesh.new(); R_ = [[b.verts.new((x0 + (x1 - x0) * i_ / nx, 0., z0 + (z1 - z0) * k / nz)) for i_ in range(nx + 1)] for k in range(nz + 1)]
            for k in range(nz):
                for i_ in range(nx): b.faces.new((R_[k][i_], R_[k][i_ + 1], R_[k + 1][i_ + 1], R_[k + 1][i_]))
            gx, gz = A.mean(0)
            for (xa, za), (xb, zb) in zip(P, P[1:] + P[:1]):
                n3 = Vector((zb - za, 0., xa - xb)).normalized()
                if n3.dot(Vector((gx - xa, 0., gz - za))) > 0: n3 = -n3
                bmesh.ops.bisect_plane(b, geom=b.verts[:] + b.edges[:] + b.faces[:], plane_co=(xa, 0., za), plane_no=n3, dist=1e-6, clear_outer=True)
            suelo_ = {}
            for v in b.verts:
                h_, *_ = bvh.ray_cast(Vector((v.co.x, 8., v.co.z)), Vector((0., -1., 0.))); suelo_[v] = v.co.y = h_.y if h_ else 2.0
            for _ in range(alisa):
                bmesh.ops.smooth_vert(b, verts=[v for v in b.verts if not v.is_boundary], factor=.6, use_axis_x=False, use_axis_y=True, use_axis_z=False)
            for v in b.verts:
                v.co.y = max(v.co.y, suelo_[v] - .002) + alto
                if lomo: v.co.y += lomo[2] * math.sqrt(max(0., 1. - ((v.co.x - lomo[0]) ** 2 + (v.co.z - lomo[1]) ** 2) / lomo[3] ** 2))
            return pega_lamina(t, c, b, nombre, m)
        fa.data = fa.data.copy(); fa.data.polygons.foreach_set("material_index", np.zeros(len(fa.data.polygons), np.int32)); fa.data.materials.clear(); fa.data.materials.append(cu.data.materials[0])      # el parche viejo pasa a ser chapa
        carcasa = mat.pbr("pro_faro_fondo", "#1A2129", rugosidad=.16, metal=.35, barniz=1.0); aro = uti.acero("pro_faro_aro", "#DDE3E8", .14)
        optica, tira = uti.foco("pro_faro_optica", "#FFF7E2", 2.4), uti.foco("pro_faro_tira", "#FFFFFF", 3.0); espejo = lambda P: esp(P)
        for lado, L_ in ((0, lambda P: P), (1, esp)):
            P = pol(L_(FARO)); lamina(f"pro_faro_{lado}", P, .007, carcasa)
            veh._junta("cupe", f"pro_faro_goma_{lado}", "fre", P, Chapa(), t.s.collection, c.r, .0055)
            lamina(f"pro_faro_tira_{lado}", pol(L_([(199, 563), (212, 565.3), (240, 568.8), (270, 572.8), (297, 575.6), (303, 573.2), (304.5, 575.4), (297, 578.6), (270, 575.6), (240, 571.6), (212, 568.2), (200, 565.8)][:5] + [(297, 578.2), (270, 575.4), (240, 571.6), (212, 568.1), (200, 565.8)])), .012, tira, .003, 4)
            for k, (u, w, rr) in enumerate(((210.5, 552., 8.2), (235., 556., 7.6), (258.5, 560.4, 7.), (280.5, 564.4, 6.2))):
                x_, z_ = veh.fre(u if not lado else 800 - u, w); rr /= 250
                cir = lambda q_: [(x_ + q_ * math.cos(a_), z_ + q_ * math.sin(a_)) for a_ in np.linspace(0, math.tau, 28, endpoint=False)]
                lamina(f"pro_faro_aro_{lado}_{k}", cir(rr), .012, aro, .004, 3, (x_, z_, .006, rr * 1.02)); lamina(f"pro_faro_optica_{lado}_{k}", cir(rr * .74), .017, optica, .004, 3, (x_, z_, .010, rr * .76))
            x_, z_ = veh.fre(220 if not lado else 580, 638.5); cir = [(x_ + .021 * math.cos(a_), z_ + .021 * math.sin(a_)) for a_ in np.linspace(0, math.tau, 24, endpoint=False)]
            lamina(f"pro_antiniebla_{lado}", cir, .010, aro, .004, 3, (x_, z_, .008, .0215))
    morro()
    f0 = c.f
    def vuelca(s):                                    # la carrocería se tumba hacia fuera de la curva y devuelve el golpe al enderezarse
        x, y, z, gg, cab, ala = f0(s); h = s - 13.98
        ala -= 7. * tramo(s, 13.30, 13.42) * (1 - tramo(s, 13.86, 13.98))
        if h > 0: ala += 5.5 * math.exp(-h * 9) * math.sin(h * 34)
        return x, y, z, gg, cab, ala
    c.f = vuelca; c.sin_ventana(); c.hornear(); c.luces(faros=3., pilotos=3.)
    lu = c.v["cristales"]; lu.data = lu.data.copy()      # luneta oscura y opaca: el humo de atrás no se ve a través de ella
    osc = bpy.data.materials.new("pro_luneta_oscura"); osc.use_nodes = True; ob_ = osc.node_tree.nodes["Principled BSDF"].inputs
    ob_["Base Color"].default_value = mat._color("#0B0D12"); ob_["Roughness"].default_value = .12
    lu.data.materials.append(osc); bpy.context.view_layer.update(); ml = c.r.matrix_world.inverted() @ lu.matrix_world
    for f_ in lu.data.polygons:
        if (ml @ f_.center).y < -.95: f_.material_index = len(lu.data.materials) - 1
    e = 1.20                                          # sentado dentro, con las dos manos en el aro: nada cruza el techo
    g = c.sube("joven", "susto", escala=e, pos=(.04, -.03, -.235), estira=.68, incl=(2., 0.), cab=(0., 4., 0.)); g.parpadea = False
    vz = c.v["volante"].location.z
    def manos(s):                                     # volantazo: las manos no sueltan el aro aunque el cuerpo salga despedido
        giro = -12 * tramo(s, 13.25, 13.32) + 34 * tramo(s, 13.33, 13.47, "rebote") - 40 * tramo(s, 13.90, 14.10, "rebote")
        pos = np.array((.10 - .32 * tramo(s, 13.465, 13.53) - .11 * tramo(s, 13.48, 13.53) * (1 - tramo(s, 13.58, 13.72)) + .10 * tramo(s, 13.80, 13.98), -.03 - .15 * tramo(s, 13.47, 13.52) * (1 - .6 * tramo(s, 13.70, 13.90)), -.255 + .02 * tramo(s, 13.54, 13.72) - .006 * tramo(s, 13.84, 13.96) + .022 * tramo(s, 13.86, 13.94) * (1 - tramo(s, 13.95, 14.00)) - .012 * tramo(s, 13.87, 13.98)))
        asoma = 1 - tramo(s, 13.38, 13.54)                # entra asomado a su ventanilla, con la cara fuera
        pos = pos + np.array((-.18, -.04, .022)) * tramo(s, 13.86, 13.98)     # al final se echa hacia el centro y se yergue: la boca sale de detrás del cuadro de mandos
        pos = pos + np.array((.02, 0., -.01)) * asoma        # la cabeza va dentro desde el primer cuadro: el pelo no asoma sobre el techo
        cen, r_ = c.aro, .175 / e
        for m, a in (("mI", -12), ("mD", 188)):             # manos a los lados del aro: la boca abierta queda libre
            q = math.radians(a - giro)
            g.base[m] = tuple(np.array((cen[0] + r_ * math.cos(q), cen[1] + .10 - .10 * math.sin(q), cen[2] + .016 - .088 * tramo(s, 13.84, 13.96) + r_ * math.sin(q) * .9)) - pos / e)
        g.base["pos"] = tuple(pos + np.array((0., 0., .008 * math.sin(s * 61))))
        veh.direccion(c.v, math.radians(giro) / 6, t.c(s))
        c.v["volante"].location.z = vz - .140 * tramo(s, 13.84, 13.96); c.v["volante"].keyframe_insert("location", index=2, frame=t.c(s))      # el aro baja: la sonrisa de pillo se ve entera
        contra = math.radians(-32) * tramo(s, 13.27, 13.40) * (1 - tramo(s, 13.84, 14.02))      # contravolante: las ruedas delanteras se cruzan contra el derrape
        for o in veh._ruedas(c.v, ("DI", "DD")): o.rotation_euler.z = contra; o.keyframe_insert("rotation_euler", index=2, frame=t.c(s))
    for k in t.claves(): manos(t.seg(k))
    t.cada.append(manos)
    g.en(13.25, .08, "suave", incl=(6., 13.))                                   # anticipa: se mete en la curva
    g.en(13.34, .16, "rebote", incl=(-5., -15.), cara="grito", ojoE=1.40, pup=.40, ba=.95, bo=.55, bw=.30, estira=.70, gorro=(0., -4., -28.))
    g.en(13.60, .14, "rebote", incl=(-6., -26.), gorro=(0., -4., -36.))
    g.en(13.80, .04, "suave", incl=(-8., -31.), estira=.74, ojo=.35, gorro=(0., -4., -40.))     # coge impulso hacia el otro lado y cierra los ojos
    g.en(13.842, .12, "suave", incl=(4., -6.), cara="enojo", ojo=.03, ojoE=1.24, pup=.85, bc=.40, bw=.33, ba=.46, bd=1., cejaA=.34, estira=.62, gorro=(-.035, 2., 14.))   # sale derecho y ya con cara de «otra vez»
    g.en(13.852, .031, "suave", ojo=1.0).en(13.99, .08, "rebote", estira=.71, ba=.56, ojoE=1.32).en(14.08, .07, "suave", estira=.69)
    t.s.render.motion_blur_shutter = .08              # la estela la cuentan las marcas y el humo; la cara tiene que leerse
    def ojo(s):
        for a_, b_ in zip(K, K[1:]):
            if s <= b_[0]: return Vector(a_[1]).lerp(Vector(b_[1]), tramo(s, a_[0], b_[0], "lineal"))
        return Vector(K[-1][1])
    def cabeza(s):                                    # la cabeza va un paso por detrás del cuerpo y busca la cámara sin salirse del asiento
        M = g.raiz(s); d = (M.to_3x3().normalized().inverted() @ (ojo(s) - M @ Vector((0, 0, .65)))).normalized()
        lim = 55. + 30. * (1 - tramo(s, 13.38, 13.52))              # al entrar mira por su ventanilla: desde atrás solo se veía pelo
        yaw = max(-lim, min(lim, math.degrees(math.atan2(d.x, -d.y))))
        ladeo = 10 * tramo(s, 13.25, 13.31) - 30 * tramo(s, 13.36, 13.50, "rebote") - 7 * tramo(s, 13.825, 13.87) * (1 - tramo(s, 13.87, 13.90)) + 30 * tramo(s, 13.87, 13.99, "rebote")
        g.base["cab"] = (yaw + 3 * math.sin(s * 37), 8. + 17. * (1 - tramo(s, 13.38, 13.54)) + 2.5 * math.sin(s * 29) + 12. * math.sin(math.pi * min(max((s - 13.85) / .12, 0), 1)) + 12. * tramo(s, 13.90, 14.02), ladeo)      # el arco: la cabeza baja al cruzar
        g.base["mira"] = (max(-.5, min(.5, yaw / 80)), 0.)
    t.cada.append(cabeza)
    for q, hacia, w in (((.20, .62, 1.22), (-.36, -.02, 1.0), 7), ((-1.25, .15, 1.30), (-.36, -.02, 1.0), 16)):      # relleno dentro y por la ventanilla: desde arriba el habitáculo se comía la cara
        l = luz_area("cara11", q, hacia, .35, w, "#FFF1DC"); l.parent = c.r; l.visible_camera = l.visible_glossy = False
    ne = bpy.data.materials.new("pro_goma_quemada"); ne.use_nodes = True; nn, li = ne.node_tree.nodes, ne.node_tree.links; nn.remove(nn["Principled BSDF"])      # goma quemada: el grano del asfalto se ve a través
    geo = nn.new("ShaderNodeNewGeometry"); rui = nn.new("ShaderNodeTexNoise"); rui.inputs["Scale"].default_value = 28.; rui.inputs["Detail"].default_value = 3.; li.new(geo.outputs["Position"], rui.inputs["Vector"])
    al = nn.new("ShaderNodeMapRange"); li.new(rui.outputs["Fac"], al.inputs[0]); al.inputs[1].default_value, al.inputs[2].default_value, al.inputs[3].default_value, al.inputs[4].default_value = .36, .64, .26, .72
    tr = nn.new("ShaderNodeBsdfTransparent"); df = nn.new("ShaderNodeBsdfDiffuse"); df.inputs["Color"].default_value = mat._color("#1A1A1E"); mz = nn.new("ShaderNodeMixShader")
    li.new(al.outputs[0], mz.inputs[0]); li.new(tr.outputs[0], mz.inputs[1]); li.new(df.outputs[0], mz.inputs[2]); li.new(mz.outputs[0], nn["Material Output"].inputs["Surface"])
    T = np.arange(13.06, 14.12, .012)
    for lado in (-.76, .76):
        P = np.array([c.punto(s, (lado, -1.32, 0.))[:2] for s in T]); D = np.gradient(P, axis=0); D /= np.maximum(np.linalg.norm(D, axis=1), 1e-6)[:, None]
        N = np.stack((-D[:, 1], D[:, 0]), 1) * .085
        for k in range(len(T) - 1):
            v = [(*(P[k] + N[k]), .040), (*(P[k] - N[k]), .040), (*(P[k + 1] - N[k + 1]), .040), (*(P[k + 1] + N[k + 1]), .040)]
            o = bib.malla(f"pro_goma_{lado}_{k}", v, [(0, 1, 2, 3)], ne, t.s.collection)
            o.hide_render = True; o.keyframe_insert("hide_render", frame=0); o.hide_render = False; o.keyframe_insert("hide_render", frame=max(1, t.c(T[k + 1])))
    import random
    rng = random.Random(7); mh = fx._mat_bocanada("#F7F5F0", .95); raiz_n = fx._vacio("pro_nube_rueda")      # nube pegada a las ruedas traseras: el derrape echa humo desde la goma
    nube = [(fx._nueva_bocanada("fx_nube_b", mh, raiz_n, rng), lado, k, [rng.random() for _ in range(5)]) for lado in (-.80, .80) for k in range(13)]
    def bajo_coche(p, s):                             # 0 dentro de la planta trasera del coche, 1 ya fuera: así no asoma humo por la luneta
        o_ = c.punto(s, (0., 0., 0.)); ax = c.punto(s, (1., 0., 0.)) - o_; ay = c.punto(s, (0., 1., 0.)) - o_; q = p - o_
        lx = q.x * ax.x + q.y * ax.y; ly = q.x * ay.x + q.y * ay.y
        fuera_ = max(abs(lx) - .80, -ly - 2.15, ly - 1.0)
        return min(1., max(0., (fuera_ + .02) / .32))
    estela = []
    for lado in (-.80, .80):
        for nace in np.arange(13.08, 14.12, .017):
            estela.append((fx._nueva_bocanada("fx_estela_b", mh, raiz_n, rng), c.punto(float(nace), (lado * (1.02 - .24 * (lado < 0) * tramo(float(nace), 13.36, 13.52)), -1.82, 0.)), float(nace), [rng.random() for _ in range(5)] + [1. - .3 * (lado < 0) * tramo(float(nace), 13.36, 13.52)]))
    def deja(s):                                      # la estela de goma quemada: se abre, sube y se deshace
        for o, p, nace, r in estela:
            h = s - nace
            if h < 0 or h > .30:
                fx._poner_bocanada(o, p, 0., 0., 1., 0., (0, 0, 0)); continue
            u = h / .30
            lib = bajo_coche(p, s)
            fx._poner_bocanada(o, Vector((p.x + .02 * min(1., h * 4) + (r[0] - .5) * .22, p.y + .06 * min(1., h * 4) + (r[1] - .5) * .25, .14 + .32 * u)),
                               (.19 + .17 * tramo(u, 0., .6)) * (.8 + .4 * r[2]) * r[5] * lib, 1. - tramo(u, .55, 1.), tramo(u, .45, 1.), r[3], (r[0] * 6, r[1] * 6, r[4] * 6 + 2 * u))
    t.cada.append(deja)
    def echa(s):
        w = .55 + .45 * tramo(s, 13.28, 13.42); jun = tramo(s, 13.30, 13.50)
        for o, lado, k, r in nube:
            f = (k / 13 + (s - 13.25) * 2.6) % 1.0          # cada bocanada nace en la rueda, se queda atrás, crece y vuelve a empezar
            der = tramo(s, 13.46, 13.60) * (1 - tramo(s, 13.80, 13.96)) * (lado < 0)      # a media vuelta la rueda de este lado recoge el humo: no se corta por el borde
            p = c.punto(s - .11 * f, (lado * (1.00 + (.03 + .36 * f) * jun - (.34 + .34 * f) * der), -1.82 - .42 * f, 0.))      # la nube se abre y sube: asoma por los lados del coche al cerrarse el encuadre
            fx._poner_bocanada(o, Vector((p.x + (r[0] - .5) * .24, p.y + (r[1] - .5) * .24, .16 + .40 * f)), (.25 + .75 * bajo_coche(p, s)) * w * (1. - .22 * der) * (.22 + .28 * math.sin(math.pi * min(1., f * .85 + .12))) * (.85 + .3 * r[2]),
                               w, max(0., f - .7), r[3], (r[0] * 6, r[1] * 6, r[4] * 6 + 3 * f))
    t.cada.append(echa)
    mf = fx._mat_bocanada("#F7F5F0", .42)
    delante = [(fx._nueva_bocanada("fx_delante_b", mf, raiz_n, rng), k, [rng.random() for _ in range(5)]) for k in range(14)]
    def frente(s):                                    # las delanteras también queman goma a media vuelta: el humo baja hacia la cámara y llena el pie del cuadro
        ido = tramo(s, 13.82, 14.03); w = tramo(s, 13.36, 13.54) * (1 - ido)
        for o, k, r in delante:
            f = (k / 14 + (s - 13.25) * 2.4) % 1.0
            p = c.punto(s - .09 * f, (-.92 - .22 * f + (r[0] - .5) * .14, 1.02 - .75 * f + (r[1] - .5) * .18, 0.))      # jirones pegados al neumático, por detrás: la rueda girada se ve
            fx._poner_bocanada(o, Vector((p.x, p.y, .09 + .16 * f)), (0. if w < .02 else .80 + .20 * w) * (.075 + .085 * f) * (.8 + .4 * r[2]),
                               w, max(.15, f - .35, ido), r[3], (r[0] * 6, r[1] * 6, r[4] * 6 + 3 * f))
    t.cada.append(frente)


@plano("12", 14.15, 15.35, lugar="carretera", tipo="medio", camara="travelling",
       que="El chico pasa otra vez a fondo, asomado por la ventanilla con el puño en alto, celebrando")
def p12(t):
    t.luz(az=286, al=36, giro=115)
    c = Coche(t, "cupe").ruta([(14.0, 1.85, -26), (14.7, 1.85, -7), (15.5, 1.85, 15)])
    f0 = c.f
    def bote(s):                                      # el coche acusa el puñetazo al aire
        x, y, z, gg, cab, ala = f0(s)
        for ini, fuerza in ((14.66, 1.), (15.00, .8), (15.22, .9)):
            h = s - ini
            if h > 0: k = math.exp(-h * 8) * math.sin(h * 30) * fuerza; ala += 3.2 * k; z += .030 * abs(k)
        return x, y, z, gg, cab, ala
    c.f = bote
    t.camara([(14.15, (-3.8, 2.5, .98), (-.72, .42, 1.10), 40), (14.62, (-3.66, 2.3, 1.0), (-.74, .38, 1.12), 41),                # más cerca: cara y puño mandan
              (14.80, (-3.18, 2.85, 1.04), (-.86, .37, 1.20), 46, 0, "sale"), (15.35, (-2.95, 2.55, 1.08), (-.86, .33, 1.22), 49)], sigue=c, apertura=4., golpes=[(14.66, .03), (15.00, .02), (15.22, .02)])
    t.s.render.motion_blur_shutter = .22
    t.mundo(arbol=False); c.sin_ventana(); c.hornear(); c.luces(faros=1.2)
    e, q = .84, np.array((.15, -.10, .50))
    g = c.sube("joven", "ilusion", cab=(14., 0., -24.), escala=e, pos=tuple(q), incl=(6., 38.), estira=.78, hI=(.1, -.45, .9), pI=(1., -.15, -.1), dI=(1., 1., 0.), cI=(.5, -.4, -.4))
    g.base["mD"] = tuple(np.array(g.base["mD"]) - q / e - (-.10, .08, .78))       # la otra mano, abajo del todo: asomaba suelta tras el parabrisas
    def sin_piernas(g=g, tubo=g._tubo, zapato=g._zapato):      # y los zapatos atravesaban el salpicadero: parecían otro guante
        def t2(nombre, P, rr, tr, *a, **kw):
            if nombre.startswith(("pierna", "cana")):
                P, rr, tr = P[0] + np.outer(np.linspace(0., .002, len(P)), (0., 0., 1.)), np.full(len(P), 1e-5), 0.
            return tubo(nombre, P, rr, tr, *a, **kw)
        g._tubo = t2
        g._zapato = lambda lado, F, Rf, tr: zapato(lado, np.array((F[0], F[1], -4.)), Rf, tr)
    sin_piernas()
    # tres tiempos: se agacha y carga el brazo, lo dispara en «otra» y rebota; el viento se lleva el pelo hacia atrás
    PUM = 14.66
    rd = radar(t, x=0., y=0., giro=-124., escala=1.75); marca(t, rd, [(0, 99)])
    PASA = [(14.40, -.75), (14.55, -.28), (14.65, .235), (14.75, .275), (14.87, .305), (14.93, .72), (14.975, 1.45), (15.35, 1.9)]
    rd.raiz.parent = t.s.camera; rd.raiz.rotation_euler = (math.radians(-90.), 0., 0.)      # colgado de la cámara: así cruza sin temblar
    def pasa(s):
        u = float(np.interp(s, [a for a, _ in PASA], [b for _, b in PASA]))
        lente = 41. + 5. * tramo(s, 14.62, 14.80) + max(s - 14.80, 0.) * 5.4
        D = 12.0
        rd.raiz.location = ((u - .5) * 20. * D / lente, .165 * 36. * D / lente - 1.8 * 1.75, -D)
        rd.raiz.keyframe_insert("location", frame=t.c(s))
    for k_ in t.claves(): pasa(14.15 + (k_ - 1) / 30)
    g.pon(cara="enojo", bc=.24, bw=.27, ba=.14, bd=1., cab=(30., -2., -16.), incl=(9., 31.), estira=.74, mI=(.64, -.74, .30), hI=(0., -.9, .2), cI=(.6, .8, -.3))
    g.en(14.19, .32, "suave", bc=.34, bw=.32, ba=.26, incl=(19., 27.), estira=.63, cab=(38., -9., -8.), mI=(.62, -.54, .14), hI=(0., -.95, -.1), cI=(.5, 1., .1))       # carga: se encoge y arma el puño abajo, por fuera de la puerta, con el codo atrás
    g.en(14.593, .035, "lineal", mI=(.74, -.66, .44), incl=(5., 31.), estira=.78, cab=(32., -1., -15.), cabO=(.0, .040, .01), cejaA=0., cejaH=.22, ojoE=1.22, bo=.45, ba=.45)   # cuadro 16: saca el cuerpo, el puño a media altura y los ojos abiertos
    g.en(14.638, .027, "lineal", mI=(.82, -.88, .64), incl=(-6., 34.), estira=.89, cab=(25., 6., -19.), cabO=(.0, .068, .015), ojoE=1.28, bo=.70, ba=.65)              # cuadro 17: casi arriba
    g.en(14.687, .012, "sale", cejaA=0., cejaH=0., ojoE=1., cabO=(.0, .093, .022), mI=(.664, -.54, .929), hI=(.11, -.402, .995), cI=(.5, -.315, -1.105), incl=(-18.25, 36.86), estira=.99, cab=(18.3, 14.0, -23.3), cara="feliz", ba=.983, by=-.088, bw=.364)   # cuadro 18: arriba, pasado de largo
    g.en(14.706, .05, "suave", cabO=(.0, .085, .02), mI=(.66, -.54, .86), hI=(.1, -.45, .9), cI=(.5, -.2, -1.), incl=(-15., 36.), estira=.96, cab=(20., 12., -22.), ba=.92, by=-.08, bw=.36)
    g.en(14.86, .09, "suave", mI=(.66, -.60, .76), estira=.82, incl=(-7., 34.), cab=(21., 3., -18.), cara="feliz", ba=.80, bw=.34)       # rebote: el puño baja un poco
    # un puñetazo más al aire y remate: se vuelve a mirar al radar que dejó atrás, abre la mano y le dice adiós muerto de risa
    g.en(14.89, .08, "suave", mI=(.70, -.66, .60), estira=.75, incl=(-6., 40.), cab=(22., 4., -24.), cara="feliz", ba=.58, bw=.33)
    g.en(14.975, .06, "suave", mI=(.80, -.94, .52), estira=.76, incl=(-4., 38.), cab=(28., -2., -19.), ba=.55)             # anticipa el segundo golpe: el puño baja
    g.en(15.038, .09, "suave", mI=(.73, -.58, 1.02), hI=(.1, -.35, 1.), cI=(.5, -.2, -1.), estira=.95, incl=(-16., 37.), cab=(22., 13., -20.), cara="feliz", bo=.78, ba=1.12, bw=.39, by=-.09)   # segundo golpe al cielo, a carcajadas
    g.en(15.132, .055, "suave", mI=(.72, -.64, .90), estira=.87, incl=(-12., 36.), cab=(24., 9., -18.), ba=1.0, bw=.37)
    g.en(15.19, .06, "sale", mI=(.73, -.58, 1.02), estira=.94, incl=(-15., 37.), cab=(22., 15., -21.), bo=.82, ba=1.14, bw=.39)   # y se queda arriba, gritando
    def viento(s):                                    # el pelo, tumbado hacia atrás y batiendo; más fuerte al asomarse
        w = tramo(s, 14.20, 14.75)
        g.base["gorro"] = (.004 * math.sin(s * 47), 12. + 17. * w + 6. * math.sin(s * 38) + 3 * math.sin(s * 61), 5. * math.sin(s * 29))
        if s < 15.04: g.base["mira"] = (.15, .05)
    t.cada.append(viento); g.parpadea = False
    manazas(g, 1.72)                                  # el puño se tiene que leer en un teléfono


# ─────────────────────────────────────────────── 5. El viernes ya hay fila.
@plano("13", 15.35, 17.05, lugar="carretera", tipo="general", camara="grua",
       que="La cámara sube y descubre una fila larguísima de coches acelerando en parado, esperando su turno")
def p13(t):
    t.luz(az=140, al=42, giro=180)
    # la cámara acaba mirando hacia abajo y solo ve la calima del panorama: se baja el azul y las nubes al horizonte
    nv = bpy.context.scene.world.node_tree.nodes["v"]; nv.inputs[2].default_value = .13
    esc = nv.inputs[1].default_value
    for seg, k_ in ((15.35, .62), (15.75, 1.05), (16.20, 1.9)):      # mirando hacia arriba con la compresión final, el primer cuadro salía casi azul marino
        nv.inputs[1].default_value = esc * k_; nv.inputs[1].keyframe_insert("default_value", frame=t.c(seg))
    V = "A"
    claves = {"A": [(15.35, (1.15, -.55, .62), (2.00, -8, 1.20), 36), (16.20, (.55, 1.9, 3.50), (2.45, -12, .55), 46, 0, "suave"), (16.80, (.40, 2.8, 4.20), (2.65, -15, .05), 50, 0, "suave"), (17.05, (.36, 3.12, 4.62), (2.66, -15.3, .0), 50.5, 0, "lineal")]}
    t.camara(claves[V], apertura=8)
    t.mundo(arbol=False)
    gente = [("cupe", "joven", "ilusion", .94), ("suv", "conductora", "ilusion", .92), ("hatch", "obrero", "enojo", .92), ("sedan", "ejecutivo", "codicia", .86), ("suv", "mecanico", "concentrado", .92), ("hatch", "conductor", "feliz", .92), ("sedan", "obrera", "furia", .86), ("cupe", "ejecutivo", "enojo", .80), ("suv", "conductor", "ilusion", .92), ("hatch", "conductora", "feliz", .92), ("sedan", "mecanico", "grito", .86)]
    def morro():
        """De cerca, los negros de la chapa cortaban recto y el faro era un parche blanco: aquí todo sigue el relieve modelado."""
        from mathutils.bvhtree import BVHTree
        cu, fa = c.v["carroceria"], c.v["faros"]; cu.data = cu.data.copy()
        esp = lambda pts: [(800 - u, w) for u, w in pts][::-1]            # el otro lado del coche; medidas de la vista frontal de `vehiculos`
        pol = lambda pts: [veh.fre(*p) for p in pts]
        ANTI = [(201, 628), (202, 618), (205.5, 611.5), (211, 608.7), (235, 608), (263, 610.5), (258, 621), (251, 636), (247, 650), (243, 655), (225, 653), (210, 650.5), (203.5, 646), (201, 638)]
        ALTA = [(316, 581), (320, 576), (330, 574), (400, 573.5), (470, 574), (480, 576), (484, 581), (481, 588), (472, 594), (455, 596), (400, 597), (345, 596), (328, 594), (319, 588)]
        BAJA = [(281, 655), (285, 645), (293, 629), (301, 616), (307, 608.5), (314, 604), (326, 602), (400, 601.5), (474, 602), (486, 604), (493, 608.5), (499, 616), (507, 629), (515, 645), (519, 655), (500, 657.5), (400, 659), (300, 657.5)]
        PLACA = [(362.8, 609), (365, 605.5), (370, 604.2), (430, 604.2), (434.4, 605.4), (436.2, 609), (436.2, 634), (434, 638.2), (430, 639.2), (370, 639.2), (365, 638.2), (362.8, 634)]
        FARO = [(193, 548), (197, 541), (206, 537), (230, 541), (262, 547.5), (288, 552.5), (300, 558), (310, 567), (310, 572), (304, 578), (297, 580), (270, 577), (240, 573), (212, 569.5), (200, 567), (194, 560)]
        zonas = [("negro", pol(ANTI)), ("negro", pol(esp(ANTI))), ("negro", pol(ALTA)), ("negro", pol(BAJA)), ("placa", pol(PLACA))]
        bm = bmesh.new(); bm.from_mesh(cu.data); cerca_ = {f for f in bm.faces if f.calc_center_median().y > 1.60}
        for _, P in zonas:                                                # corta la chapa por cada contorno
            for (x0, z0), (x1, z1) in zip(P, P[1:] + P[:1]):
                L2 = (x1 - x0) ** 2 + (z1 - z0) ** 2; caras = []
                for f in cerca_:
                    q = f.calc_center_median(); k = min(max(((q.x - x0) * (x1 - x0) + (q.z - z0) * (z1 - z0)) / L2, 0.), 1.)
                    if (q.x - x0 - k * (x1 - x0)) ** 2 + (q.z - z0 - k * (z1 - z0)) ** 2 < .0009: caras.append(f)
                if caras:
                    geo = list({v for f in caras for v in f.verts}) + list({e for f in caras for e in f.edges}) + caras
                    r_ = bmesh.ops.bisect_plane(bm, geom=geo, plane_co=(x0, 0., z0), plane_no=(z1 - z0, 0., x0 - x1), dist=1e-5)
                    cerca_ |= {g_ for g_ in r_["geom"] if isinstance(g_, bmesh.types.BMFace)}
        bm.to_mesh(cu.data); bm.free()
        cen, nor = veh._datos_caras(cu.data); idx = np.empty(len(cu.data.polygons), np.int32); cu.data.polygons.foreach_get("material_index", idx)
        mats = [m.name.split(".")[0] for m in cu.data.materials]; n_, p_ = mats.index("veh_cupe_negro"), mats.index("veh_cupe_placa")
        delante = cen[:, 1] > 1.60; idx[delante & ((idx == n_) | (idx == p_))] = 0
        for clase, P in zonas:
            idx[delante & (nor[:, 1] > -.25) & veh._en_poligono(cen[:, 0], cen[:, 2], P)] = n_ if clase == "negro" else p_
        cu.data.polygons.foreach_set("material_index", idx); cu.data.update()
        # el faro: carcasa oscura con barniz, cuatro ópticas y una tira de luz, pegadas a la curva de la chapa
        VS, FS = [], []
        for o in (cu, fa):
            b0 = len(VS); VS += [v.co.copy() for v in o.data.vertices]; FS += [[b0 + k for k in p.vertices] for p in o.data.polygons if p.center.y > 1.30]
        bvh = BVHTree.FromPolygons(VS, FS)
        class Chapa:
            def punto(self, vista, a, z, desde=None):
                h_, n2, *_ = bvh.ray_cast(Vector((a, 8., z)), Vector((0., -1., 0.))); return h_, n2
        def lamina(nombre, P, alto, m, paso=.005, alisa=14, lomo=None):
            A = np.array(P); x0, z0 = A.min(0); x1, z1 = A.max(0); nx, nz = max(4, int((x1 - x0) / paso)), max(4, int((z1 - z0) / paso))
            b = bmesh.new(); R_ = [[b.verts.new((x0 + (x1 - x0) * i_ / nx, 0., z0 + (z1 - z0) * k / nz)) for i_ in range(nx + 1)] for k in range(nz + 1)]
            for k in range(nz):
                for i_ in range(nx): b.faces.new((R_[k][i_], R_[k][i_ + 1], R_[k + 1][i_ + 1], R_[k + 1][i_]))
            gx, gz = A.mean(0)
            for (xa, za), (xb, zb) in zip(P, P[1:] + P[:1]):
                n3 = Vector((zb - za, 0., xa - xb)).normalized()
                if n3.dot(Vector((gx - xa, 0., gz - za))) > 0: n3 = -n3
                bmesh.ops.bisect_plane(b, geom=b.verts[:] + b.edges[:] + b.faces[:], plane_co=(xa, 0., za), plane_no=n3, dist=1e-6, clear_outer=True)
            suelo_ = {}
            for v in b.verts:
                h_, *_ = bvh.ray_cast(Vector((v.co.x, 8., v.co.z)), Vector((0., -1., 0.))); suelo_[v] = v.co.y = h_.y if h_ else 2.0
            for _ in range(alisa):
                bmesh.ops.smooth_vert(b, verts=[v for v in b.verts if not v.is_boundary], factor=.6, use_axis_x=False, use_axis_y=True, use_axis_z=False)
            for v in b.verts:
                v.co.y = max(v.co.y, suelo_[v] - .002) + alto
                if lomo: v.co.y += lomo[2] * math.sqrt(max(0., 1. - ((v.co.x - lomo[0]) ** 2 + (v.co.z - lomo[1]) ** 2) / lomo[3] ** 2))
            return pega_lamina(t, c, b, nombre, m)
        fa.data = fa.data.copy(); fa.data.polygons.foreach_set("material_index", np.zeros(len(fa.data.polygons), np.int32)); fa.data.materials.clear(); fa.data.materials.append(cu.data.materials[0])      # el parche viejo pasa a ser chapa
        carcasa = mat.pbr("pro_faro_fondo", "#1A2129", rugosidad=.16, metal=.35, barniz=1.0); aro = uti.acero("pro_faro_aro", "#DDE3E8", .14)
        optica, tira = uti.foco("pro_faro_optica", "#FFF7E2", 2.4), uti.foco("pro_faro_tira", "#FFFFFF", 3.0); espejo = lambda P: esp(P)
        for lado, L_ in ((0, lambda P: P), (1, esp)):
            P = pol(L_(FARO)); lamina(f"pro_faro_{lado}", P, .007, carcasa)
            veh._junta("cupe", f"pro_faro_goma_{lado}", "fre", P, Chapa(), t.s.collection, c.r, .0055)
            lamina(f"pro_faro_tira_{lado}", pol(L_([(199, 563), (212, 565.3), (240, 568.8), (270, 572.8), (297, 575.6), (303, 573.2), (304.5, 575.4), (297, 578.6), (270, 575.6), (240, 571.6), (212, 568.2), (200, 565.8)][:5] + [(297, 578.2), (270, 575.4), (240, 571.6), (212, 568.1), (200, 565.8)])), .012, tira, .003, 4)
            for k, (u, w, rr) in enumerate(((210.5, 552., 8.2), (235., 556., 7.6), (258.5, 560.4, 7.), (280.5, 564.4, 6.2))):
                x_, z_ = veh.fre(u if not lado else 800 - u, w); rr /= 250
                cir = lambda q_: [(x_ + q_ * math.cos(a_), z_ + q_ * math.sin(a_)) for a_ in np.linspace(0, math.tau, 28, endpoint=False)]
                lamina(f"pro_faro_aro_{lado}_{k}", cir(rr), .012, aro, .004, 3, (x_, z_, .006, rr * 1.02)); lamina(f"pro_faro_optica_{lado}_{k}", cir(rr * .74), .017, optica, .004, 3, (x_, z_, .010, rr * .76))
            x_, z_ = veh.fre(220 if not lado else 580, 638.5); cir = [(x_ + .021 * math.cos(a_), z_ + .021 * math.sin(a_)) for a_ in np.linspace(0, math.tau, 24, endpoint=False)]
            lamina(f"pro_antiniebla_{lado}", cir, .010, aro, .004, 3, (x_, z_, .008, .0215))
    def suspende(c, fase, amp, gases=(), salta=0., cabecea=4.4):
        """El motor mece solo la carrocería: las cuatro ruedas se quedan clavadas en el asfalto."""
        sus = bpy.data.objects.new("suspension", None); t.s.collection.objects.link(sus); sus.parent = c.r
        ruedas = set(veh._ruedas(c.v))
        for o in [o for o in c.r.children if o not in ruedas and o != sus]: o.parent = sus
        def partes(s):
            k = amp * (.55 + .45 * math.sin(s * 9 + fase))
            g_ = sum(f_ * math.exp(-(s - q) * 6) * min((s - q) / .07, 1.) for q, f_ in gases if s > q)      # acelerón: el morro se levanta y la cola se hunde
            return (0., 0., .011 * k * abs(math.sin(s * 41 + fase)) + (.022 + salta) * g_), (math.radians(.7 * k * math.sin(s * 23 + fase) + cabecea * g_), math.radians(1.2 * k * math.sin(s * 29 + fase) + .8 * g_ * math.sin(s * 47)), 0.)
        t.anima(sus, lambda s: dict(zip(("location", "rotation_euler"), partes(s))))
        def W(s):
            loc, rot = partes(s)
            return Matrix.Translation(loc) @ Matrix.Rotation(rot[0], 4, "X") @ Matrix.Rotation(rot[1], 4, "Y")
        return W
    GAS = ((15.40, .35), (16.20, 1.0), (16.78, .45))     # un toque al salir, el acelerón que levanta el morro y otro de remate
    OLAS = ((16.02, 1.1, .045), (16.43, 2.3, .040), (16.80, 1.4, .030))      # (segundo, fuerza, retraso por coche)
    rng = random.Random(13); mh = fx._mat_bocanada("#DCE0E7", .95); raiz_h = fx._vacio("pro_acelerones")
    escapes = []
    for i in range(24):
        n, ti, ca, e = gente[i] if i < len(gente) else (("sedan", "cupe", "suv", "hatch")[i % 4], None, "", 1)
        c = Coche(t, n, 1.9 + .12 * math.sin(i * 2.1), -5.9 - 5.3 * i, 0)
        if i == 0: morro(); c.sin_ventana()
        c.hornear(); c.luces(faros=2.2)
        W = suspende(c, i * 1.7, 1.0 if i < 6 else .6, GAS if i == 0 else tuple((q + d * (i - 1), f_) for q, f_, d in OLAS), .045 if i == 0 else .085 * (1 + .09 * min(i, 12)), 4.4 if i == 0 else 7.5)
        if 0 < i < 10:                                # con cada acelerón, el escape escupe una bocanada
            for q, f_, d in OLAS:
                for k_ in range(6):
                    escapes.append((fx._nueva_bocanada("fx_acel_b", mh, raiz_h, rng), (1.9 + .12 * math.sin(i * 2.1) + .95, -5.9 - 5.3 * i - 1.7), q + d * (i - 1) + .018 * k_, f_, [rng.random() for _ in range(5)]))
        if i == 0:
            for o in veh._ruedas(c.v, ("DD",)): o.location.z -= .04      # la rueda delantera derecha del modelo queda en el aire: a tierra
        X_ = Matrix.Translation(Vector(c._local("asiento"))) @ Matrix.Rotation(math.pi, 4, "Z")
        if i == 0:
            q = np.array((.325, -.10, .63))
            g = c.sube("joven", "ilusion", cab=(6., 0., -16.), escala=e, pos=tuple(q), incl=(6., 38.), estira=.78, hI=(.1, -.45, .9), pI=(-.6, -.7, -.3), dI=(1., 1., 0.), cI=(.5, -.4, -.4))
            g.base["mD"] = (.22, -.34, -.04); g.parpadea = False
            def sin_piernas(g=g, tubo=g._tubo, zapato=g._zapato):      # dentro del cupé las piernas y los zapatos se leían como manos de más
                def t2(nombre, P, rr, tr, *a, **kw):
                    if nombre.startswith(("pierna", "cana")):
                        P, rr, tr = P[0] + np.outer(np.linspace(0., .002, len(P)), (0., 0., 1.)), np.full(len(P), 1e-5), 0.
                    return tubo(nombre, P, rr, tr, *a, **kw)
                g._tubo = t2
                g._zapato = lambda lado, F, Rf, tr: zapato(lado, np.array((F[0], F[1], -4.)), Rf, tr)
            sin_piernas()
            g.padre = lambda s, c=c, W=W, X=X_: c.M(s) @ W(s) @ X
            # mira atrás la fila que le ha salido, vuelve con media sonrisa, pega el acelerón y sacude el puño
            ALFEIZAR, ARRIBA = (.80, -.22, .16), (.98, -.34, .72)
            g.pon(mI=ALFEIZAR, cab=(10., 0., -14.), cara="ilusion")
            g.en(15.37, .08, "suave", cab=(22., -4., -16.), estira=.73)                                   # anticipa
            g.en(15.45, .22, "rebote", cab=(-29., 11., 0.), incl=(2., 34.), estira=.90, cara="ilusion", mira=(-.9, .05), ojoE=1.34, cejaH=.42, ba=.85, bw=.36)   # ¡la fila!
            g.en(15.98, .09, "suave", cab=(-34., 10., 4.), estira=.80)
            g.en(16.07, .15, "rebote", cab=(-6., 3., -18.), mira=(0., 0.), cara="picaro", incl=(8., 34.), estira=.76, mI=(.90, -.26, .52))
            g.en(16.20, .14, "rebote", incl=(-12., 34.), estira=.92, cab=(-4., 14., -14.), cara="ilusion", ojoE=1.2, ba=.62, bw=.33, mI=(.82, -.02, .46))    # el acelerón lo echa atrás y arma el puño
            PIDE, DA = (.66, -.16, .34), (1.11, -.44, .96)             # dos golpes de puño (cuadros 38 y 46): recoge el codo y lo clava arriba y afuera, sin cruzar la cara
            g.en(16.42, .095, "suave", incl=(9., 34.), estira=.78, mI=PIDE, cab=(2., 9., -22.), cara="picaro", cejaH=.12, bc=.44, bw=.33, ba=.30, bd=1.)
            g.en(16.515, .10, "sale", incl=(-4., 36.), estira=.95, mI=DA)
            g.en(16.64, .06, "suave", estira=.86, mI=(1.07, -.34, .68))
            g.en(16.70, .085, "suave", cara="feliz", cab=(-4., 6., -16.), ba=.6, bw=.34, incl=(9., 34.), estira=.78, mI=PIDE)
            g.en(16.785, .10, "sale", cab=(-4., 15., -20.), ba=.95, bw=.38, incl=(-6., 37.), estira=.96, mI=DA)
            g.en(16.93, .10, "suave", estira=.88, mI=(1.07, -.34, .68))
            def chulea(s, g=g):                               # sacude el puño hacia la cámara, tres veces, con la cabeza al compás
                g.base["gorro"] = (.012 * sum(math.exp(-(s - q) * 8) * math.sin((s - q) * 34) for q in (15.52, 16.22, 16.44) if s > q), 0., 0.)
            t.cada.append(chulea)
            g.base["mira"] = (0., 0.)
            manazas(g, 1.6)
        elif ti:
            d = c.sube(ti, ca, escala=e)
            d.padre = lambda s, c=c, W=W, X=X_: c.M(s) @ W(s) @ X
            def mira_fuera(s, d=d, f=i * 1.3, b=d.base["cab"]):      # los de atrás estiran el cuello para ver la fila
                a = math.sin((s - 15.35) * 2 * math.pi * 1.7 + f); d.base["cab"] = (b[0] + 11 * a, b[1], b[2] + 7 * a)
            t.cada.append(mira_fuera)
        if i < 7: fx.humo_columna((2.85 + .12 * math.sin(i * 2.1), -8.0 - 5.3 * i, .34), -20, t.n + 6, altura=1.05, ancho=.62 if i < 3 else .48, color="#8E95A0", vida=22, opacidad=.86, viento=(.75, .05, 0), densidad=1.3, semilla=3 + i)
    def escupe(s):
        for o, (x, y), nace, f_, az in escapes:
            u = (s - nace) / .46
            if u < 0 or u > 1:
                fx._poner_bocanada(o, Vector((x, y, .4)), 0., 0., 1., 0., (0, 0, 0)); continue
            sale = 1 - (1 - u) ** 2.2
            fx._poner_bocanada(o, Vector((x + (.15 + 1.05 * az[0]) * sale, y + (az[1] - .5) * .9 * sale, .45 + (.35 + 1.35 * az[2]) * sale)),
                               (.22 + .40 * sale) * (.70 + .22 * f_) * (.8 + .4 * az[3]), 1. - tramo(u, .55, 1.), tramo(u, .45, 1.), az[4], (az[0] * 6, az[1] * 6, az[2] * 6 + 2 * u))
    t.cada.append(escupe)
    # curiosos en la raya, con el puño en alto
    for j, (ti, ca, x, y, f) in enumerate((("obrero", "feliz", -.78, -17.6, 0.0), ("conductora", "ilusion", -.48, -16.0, 1.7), ("mecanico", "grito", -.48, -21.0, .9), ("conductor", "feliz", -.60, -27.5, 2.6), ("obrero", "ilusion", -.52, -35.0, 1.2))):
        h = t.fig(ti, x, y, giro=158, cara=ca, mI=(.34, -.22, 1.45), mD=(-.34, -.25, 1.40) if j % 2 else (-.30, -.10, .62)); h.parpadea = False
        def salta(s, h=h, x=x, y=y, f=f, z=h.base["pos"], mI=h.base["mI"], mD=h.base["mD"], alto=j % 2):
            a = abs(math.sin((s - 15.35) * math.pi * 2.3 + f)); b = math.sin((s - 15.35) * 2 * math.pi * 2.3 + f)
            h.base["pos"] = (x, y, z[2] + .16 * a); h.base["mI"] = (mI[0], mI[1], mI[2] + .16 * b)
            if alto: h.base["mD"] = (mD[0], mD[1], mD[2] - .16 * b)
        t.cada.append(salta)
    for k in range(14):                              # conos en la raya: marcan el carril de la fila
        t.pieza("uti_cono", .04, -4.3 - 2.3 * k, .03, giro=13 * k, escala=1.15)


# ─────────────────────────────────────────────── 6. El de la grúa vende jugos y anota los récords en una pizarra.
@plano("14", 17.05, 18.75, lugar="puesto de jugos", tipo="medio", camara="dolly",
       que="El de la grúa sirve un jugo en su puesto, cobra y levanta el billete con los ojos en forma de dólar")
def p14(t):
    t.luz(az=152, al=42, giro=-4)
    A = ((-5.50, -6.78, 1.52), (-5.76, -3.9, 1.10))             # junto al mostrador: el vendedor grande, el chico en primer término
    B = ((-5.93, -6.05, 1.40), (-6.17, -3.86, 1.29))            # en «grúa» se mete en la cara del vendedor
    t.camara([(17.05, A[0], A[1], 39), (17.55, (-5.52, -6.70, 1.52), (-5.78, -3.9, 1.12), 39.5), (18.02, B[0], B[1], 42, 0, "suave"), (18.37, (-5.83, -5.93, 1.46), (-6.085, -3.86, 1.213), 37.9, 0, "suave"), (18.75, (-5.79, -5.82, 1.50), (-6.085, -3.86, 1.224), 38.3)], apertura=3.2)      # el cierre, recentrado: visera y letrero con aire, billete sobre el subtítulo
    t.s.render.motion_blur_shutter = .18
    t.mundo(arbol=False, pisada=[(-5.6, -4.2, 2.2), (-5.3, -5.6, 1.8), (-5.0, -7.6, 1.6)])
    z = suelo(-5.85, -4.35); zm = z + .826                       # alto del mostrador
    pu = puesto(); pu.poner(-5.85, -4.35, z)
    for o in list(pu.raiz.children_recursive):
        if o.name.startswith("pro_puesto_tabla") or o.name.startswith("pro_puesto_letras"):
            o.location.z -= .10                                # el rótulo, por debajo de la franja del subtítulo
    bpy.context.view_layer.update()
    for o in list(pu.raiz.children_recursive):                  # los dos vasos del lado del chico dejan sitio al billete y al jugo que se sirve
        if o.name.startswith("pro_vaso") and (pu.raiz.matrix_world.inverted() @ o.matrix_world.translation).x > .2:
            o.hide_render = o.hide_viewport = True
    ta, pta = _pieza("pro_letrero14")                           # el precio en lo alto del puesto: se lee desde el primer cuadro y el subtítulo no lo pisa
    def placa(nombre, w, h, y, color, cx=0., cz=0.):
        pta(nombre, uti.biselar(*uti.prisma(uti.rect_redondo(w, h, .03, cx, cz), y - .012, y + .012), .005), uti.esmalte("pro_letrero14_" + color[1:], color, .4))
    placa("marco", .80, .25, .012, "#D8261E"); placa("fondo", .74, .19, 0., "#FFC52E")
    pta("jugo", uti.texto("JUGOS", .125, .006, ancho=.46, centro=(-.11, -.017, 0.)), uti.esmalte("pro_puesto_azul", "#174C7E", .4))
    pta("precio", uti.texto("$5", .14, .006, ancho=.18, centro=(.24, -.017, 0.)), uti.esmalte("pro_puesto_rojo", "#D8261E", .4))
    for i_, x_ in enumerate((-.34, .34)):
        placa("poste%d" % i_, .045, 1.30, .035, "#8A5A34", x_, -.74)
    bib.Pieza("pro_letrero14", ta, [ta, *ta.children]).poner(-6.085, -3.55, z + 2.155, math.radians(-7))
    t.pieza("uti_sombrilla", -7.55, -3.0, giro=20, escala=1.1); t.pieza("uti_nevera", -7.0, -4.3, giro=14)
    k = Coche(t, "grua", -4.2, 4.6, 168).hornear(); k.luces(ambar=2.5)
    EV, EJ = 1.12, .97
    g = t.fig("gruero", -5.99, -3.77, giro=4, escala=EV, cara="feliz", cab=(8., 2., 0.))
    j = t.fig("joven", -5.17, -4.85, giro=258, escala=EJ, cara="ilusion", cab=(30., 0., -4.), incl=(6., 0.))
    g.parpadea = False
    V3 = lambda *p: Vector(p)
    def via(s, puntos):                                        # [(seg, punto)]: recorre los puntos frenando en cada uno
        if s <= puntos[0][0]: return puntos[0][1].copy()
        for (a_, p_), (b_, q_) in zip(puntos, puntos[1:]):
            if s < b_: return p_.lerp(q_, tramo(s, a_, b_))
        return puntos[-1][1].copy()

    # ── el jugo: el vendedor lo empuja por el mostrador y el chico lo levanta ──
    va = vaso(); ESC = 1.65
    VG = [(17.05, V3(-5.85, -4.20, zm)), (17.09, V3(-5.88, -4.18, zm)), (17.26, V3(-5.50, -4.50, zm))]      # el jugo llega antes de que el billete toque el mostrador
    def vaso_en(s):
        if s < 17.96: return via(s, VG), 0.
        q = via(s, [(17.96, VG[-1][1]), (18.22, V3(-5.35, -4.74, z + 1.02)), (18.55, V3(-5.37, -4.73, z + 1.05))])
        return q, tramo(s, 18.05, 18.28)
    def poner_vaso(s):
        q, inc = vaso_en(s)
        return dict(location=q, rotation_euler=(0., 0., 0.), scale=(ESC,) * 3)
    t.anima(va.raiz, poner_vaso)

    # ── el billete: el chico lo pone con los dedos, el vendedor lo levanta a la luz, lo besa y se lo queda ──
    bi = t.pieza("uti_billete", 0, 0, 0, escala=1.25)
    for q, o in bi.partes.items():
        if q.startswith("billete") and not q.endswith("1"): o.hide_render = True
    LB = .17 * 1.25                                              # medio largo del billete
    PONE, TOMA = 17.37, 17.52
    MESA = V3(-5.91, -4.50, zm + .011)
    ARRIBA = V3(-6.27, -4.12, z + 1.87); BARBILLA = V3(-6.035, -4.13, z + 1.19)      # en lo alto, y luego abrazado bajo la barbilla
    def bez(a_, k_, b_, u):                                      # arco: el billete rodea la cara, no la cruza
        return a_ * (1 - u) ** 2 + k_ * 2 * u * (1 - u) + b_ * u ** 2
    CRUJE = 18.40                                                # el remate: lo arruga, lo estira de golpe, cruje y destella
    def largo(s):                                                # cuánto lo estiran las dos manos
        if s < CRUJE: return 1.
        if s < CRUJE + .07: return 1. - .13 * tramo(s, CRUJE, CRUJE + .07, "sale")
        h = s - CRUJE - .12
        if h < 0: return .87 + .41 * tramo(s, CRUJE + .07, CRUJE + .12, "entra")
        return 1.14 + .14 * math.exp(-h * 11) * math.cos(h * 38)
    def billete_en(s):                                           # (centro, inclinación hacia la mesa 0-1, giro en el plano de la cara)
        if s < PONE:
            c = via(s, [(17.05, V3(-5.66, -4.80, z + .89)), (17.14, V3(-5.66, -4.82, z + .925)), (PONE, MESA)]); return c, tramo(s, 17.17, PONE), .05 * math.sin(s * 40) * (1 - tramo(s, 17.2, PONE))
        if s < TOMA:
            return MESA, 1., 0.
        BAJA = ARRIBA + V3(-.045, 0, -.12); MEDIO = V3(-6.02, -4.38, z + 1.08)
        if s < 17.61:
            c = MESA.lerp(MEDIO, tramo(s, TOMA, 17.61))
        elif s < 17.76:
            c = bez(MEDIO, V3(-6.42, -4.36, z + 1.12), ARRIBA, tramo(s, 17.61, 17.76, "sale"))
        elif s < 18.08:
            c = via(s, [(17.76, ARRIBA), (17.87, ARRIBA + V3(-.035, 0, -.15)), (18.08, BAJA)])
        else:
            c = bez(BAJA, V3(-6.42, -4.36, z + .90), BARBILLA, tramo(s, 18.08, 18.33))
        h = s - 17.76; vib = math.exp(-h * 9) * math.sin(h * 40) if h > 0 else 0.
        h2 = s - CRUJE - .12; cru = math.exp(-h2 * 14) * math.sin(h2 * 55) if h2 > 0 else 0.
        if h2 > 0: c = c + V3(0, -.012 * cru, .018 * math.exp(-h2 * 10))
        c = c + V3(0, 0, -.065 * tramo(s, CRUJE - .02, CRUJE + .06) * (1 - tramo(s, CRUJE + .07, CRUJE + .13)))
        return c, 1. - tramo(s, TOMA, 17.66), .20 * tramo(s, 17.60, 17.76) - .20 * tramo(s, 18.08, 18.33) + .14 * vib + .07 * cru
    def poner_billete(s):
        c, m, r = billete_en(s)
        e = (Matrix.Rotation(r, 4, "Y") @ Matrix.Rotation(math.radians(-90 * m), 4, "X")).to_euler()
        k = largo(s)
        onda = 1. - .80 * m                                      # tumbado en el mostrador va liso: la onda lo hundía y salía en dos trozos
        onda *= 1. + 1.6 * tramo(s, CRUJE, CRUJE + .06) * (1 - tramo(s, CRUJE + .07, CRUJE + .12)) - .75 * tramo(s, CRUJE + .07, CRUJE + .12) * (1 - tramo(s, CRUJE + .16, CRUJE + .30))
        return dict(location=c, rotation_euler=e, scale=(1.25 * k, 1.25 * onda, 1.25 * (1. + .10 * (k - 1.))))
    t.anima(bi.raiz, poner_billete)

    def mano(f, s, lado, agarre, dedos, palma, cierre, e):
        """Pone la muñeca de modo que el puño coincida con `agarre` (punto del mundo)."""
        d_ = Vector(dedos).normalized(); p_ = Vector(palma); p_ = (p_ - d_ * p_.dot(d_)).normalized()
        W = Vector(agarre) - (d_ * .061 + p_ * .031) * e
        Q = f.raiz(s).to_3x3().normalized().inverted()
        f.base.update({"m" + lado: aqui(f, s, W), "h" + lado: tuple(Q @ d_), "p" + lado: tuple(Q @ p_), "d" + lado: cierre})

    def vendedor(s):
        # izquierda (lado del chico): empuja el jugo, lo suelta y va a la cintura
        q, _ = vaso_en(min(s, 17.27)); aga = q + V3(.004, .045, .105)
        if s < 17.27:
            mano(g, s, "I", aga, (-.15, -1., -.1), (-1., .15, 0.), (.62, .35, 0.), EV)
        else:
            u = tramo(s, 17.27, 17.46); w = tramo(s, 18.08, 18.33)      # suelta el jugo, a la cintura, y al final las dos manos al billete
            c_, _, _ = billete_en(max(s, PONE))
            mano(g, s, "I", aga.lerp(V3(-5.73, -4.03, z + .98), u).lerp(c_ + V3(LB * largo(s) - .05, .02, .012), w), V3(-.15 - .3 * u, -1. + .7 * u, -.1 - .6 * u).lerp(V3(-.35, 0., 1.), w),
                 V3(-1., .15, 0.).lerp(V3(0., -1., 0.), w), (.62 - .1 * u + .38 * w, .35 + .4 * w, 0.), EV)
        # derecha: baja a por el billete y lo levanta
        c, m, _ = billete_en(max(s, PONE))
        ag = c + V3(-LB * largo(s) + .075, .012, -.075).lerp(V3(-LB * largo(s) + .05, .02, .040), m)
        if s < TOMA:
            u = tramo(s, 17.27, TOMA)
            ag = V3(-6.30, -4.12, z + 1.00).lerp(ag, u); ag.z += .10 * math.sin(math.pi * u)
        mano(g, s, "D", ag, V3(.35, 0., 1.).lerp(V3(.9, -.5, -.3), m if s >= PONE else tramo(s, 17.27, TOMA)), V3(0., -1., 0.).lerp(V3(0., 0., -1.), m if s >= PONE else 0.),
             (.9, .75, 0.) if s >= TOMA - .04 else (.35, .1, 0.), EV)
    t.cada.append(vendedor)

    def chico(s):
        if s < 17.46:                                            # paga: los dedos sujetan la punta derecha del billete
            c, m, _ = billete_en(min(s, PONE))
            ag = c + V3(LB - .035, 0., .004 + .026 * m)
            if s > PONE: ag = ag + V3(.04, -.07, .07) * tramo(s, PONE, 17.46)
            mano(j, s, "I", ag, (-1., .1, -.15), V3(0., 1., 0.).lerp(V3(0., 0., -1.), m), (.6, .55, 0.) if s < PONE else (.3, .1, 0.), EJ)      # la mano por delante del billete: se ve quién lo agarra
        else:                                                    # coge el jugo servido y bebe
            q, _ = vaso_en(max(s, 17.62)); ag = q + V3(.055, -.012, .10)
            u = tramo(s, 17.46, 17.66)
            de = MESA + V3(LB + .005, -.07, .074)
            mano(j, s, "I", de.lerp(ag, u), V3(-1., .25, -.15).lerp(V3(-.6, .8, 0.), u), V3(0., 0., -1.).lerp(V3(-1., 0., 0.), u), (.3 + .45 * u, .1 + .4 * u, 0.), EJ)
    t.cada.append(chico)

    # actuación del vendedor: sirve sonriendo, se relame al ver el billete, lo levanta, lo besa y se lo queda
    g.en(17.14, .14, "suave", incl=(9., -4.), cab=(16., 0., -6.), gorro=(.01, 6., 0.)).en(17.36, .14, "suave", cara="ilusion", cab=(2., -5., 4.), mira=(.25, -.6), incl=(9., 3.), gorro=(.02, 9., 0.))
    g.en(17.54, .10, "suave", estira=.93, cab=(-6., -2., 6.), incl=(7., 2.), cara="asombro", ojoE=1.30, mira=(-.4, -.2))
    g.en(17.67, .14, "rebote", estira=1.07, incl=(-5., 4.), cara="codicia", ojoE=1.42, ba=.55, bw=.36, cab=(-20., 9., 7.), mira=(-.6, .25), gorro=(.05, 8., -5.))
    g.en(17.84, .22, "muelle", estira=1.0, gorro=(.01, 7., 0.), cab=(-10., 5., 5.), mira=(-.2, .1))
    g.en(18.22, .16, "suave", cara="codicia", ojoE=1.40, ba=.46, bw=.34, cab=(-4., 7., -11.), incl=(4., -3.), estira=.94, mira=(0., 0.), gorro=(.02, 10., -6.))     # lo abraza: cabeza ladeada sobre el billete
    g.en(CRUJE - .03, .09, "suave", cab=(4., 6., 7.), estira=.90, incl=(6., 0.), ojoE=1.30, cejaH=-.04, cejaA=.30, ba=.20, bw=.30, gorro=(0., 12., 3.))     # lo arruga: coge aire
    g.en(CRUJE + .07, .09, "rebote", cab=(-3., -3., -4.), estira=1.05, incl=(-4., 0.), ojoE=1.56, cejaH=.34, cejaA=-.06, ba=.82, bw=.40, gorro=(.035, 7., -4.))     # ¡cruje!
    g.en(CRUJE + .19, .10, "suave", cab=(-7., 3., -9.), estira=.98, incl=(1., -2.), ojoE=1.46, cejaH=.26, ba=.56, bw=.37, gorro=(.012, 10., -3.))
    bl_ = fx._plano("#FFFFFF")
    for k_, (u_, ini_, tam_) in enumerate(((.47, CRUJE + .12, .070), (-.45, CRUJE + .19, .056))):     # un destello en cada dólar, uno detrás de otro
        V = [(0, 0, 0)] + [((1 if i % 2 == 0 else .14) * math.cos(i * math.pi / 4), 0, (1 if i % 2 == 0 else .14) * math.sin(i * math.pi / 4)) for i in range(8)]
        o = fx._obj("pro_dest14", fx._malla("pro_dest14%d" % k_, V, [(0, i + 1, (i + 1) % 8 + 1) for i in range(8)], bl_), None, sombra=False)
        def pone(s, fig, o=o, u_=u_, ini_=ini_, tam_=tam_):
            h = (s - ini_) / .20
            k = tam_ * math.sin(math.pi * h) ** .6 if 0 < h < 1 else 1e-4
            q = Vector((math.sin(u_), -math.cos(u_), .30)) * .345
            o.matrix_world = fig.cab_mundo @ Matrix.Translation(q) @ Matrix.Rotation(.8 * h, 4, "Y") @ Matrix.Scale(k, 4)
        g.extras.append(pone)
    g.simbolo(17.70, 99, "dolar", 1.3)
    g.en(17.70, .0001, "corte", pup=1.0)
    # y el chico: sigue el billete con la mirada y disfruta su jugo
    j.en(17.55, .16, "rebote", cara="feliz", cab=(36., 4., 6.)).en(18.05, .16, "suave", cab=(24., 12., -8.), incl=(0., 0.))
    for nombre, q, hacia, w in (("cara14", (-6.9, -5.6, 2.1), (-5.98, -3.85, 1.35), 14), ("borde14", (-4.6, -4.2, 1.9), (-5.4, -4.9, 1.1), 2)):
        l = luz_area(nombre, q, hacia, .7, w, "#FFE9CC"); l.visible_camera = l.visible_glossy = False


@plano("15", 18.75, 20.10, lugar="puesto de jugos", tipo="primer_plano", camara="travelling",
       que="El de la grúa, muy concentrado, anota con tiza el récord del chico en la pizarra")
def p15(t):
    t.luz(az=196, al=44, giro=45)
    X, Y = -5.4, -3.2; z = suelo(X, Y)
    TH, D, LE = 41., 2.84, 27.4                     # un poco más abierto y corrido: entra el marco izquierdo de la pizarra
    MX, MY, MZ = .305, -.15, 1.31
    E = 1.05                                        # pizarra alta: la cabeza cabe debajo de lo escrito
    SUBE = .34                                      # fila a la altura de su cabeza: el brazo sale del hombro y se ve entero
    d_ = Vector((-math.sin(math.radians(TH)), -math.cos(math.radians(TH)), 0.))
    der = Vector((-d_.y, d_.x, 0.))                  # la derecha del cuadro
    M = Vector((X + MX, Y + MY, z + MZ)) - der * .085
    P0 = M + d_ * (D + .20); P1 = M + d_ * D
    TOC, GIRA = 19.70, 19.74                        # golpecito del punto final y giro a cámara
    t.camara([(18.75, tuple(P0), tuple(M), LE), (19.38, tuple(M + d_ * (D + .11)), tuple(M), LE, 0, "lineal"), (19.62, tuple(M + d_ * (D + .08) + der * .055), tuple(M + der * .055), LE, 0, "suave"), (19.78, tuple(M + d_ * (D + .06) + der * .055), tuple(M + der * .055), LE, 0, "lineal"), (20.10, tuple(P1 + der * .02), tuple(M + der * .02), LE, 0, "suave")], apertura=1.8, golpes=[(TOC, .012)])
    t.mundo(arbol=False, pisada=[(X + .8, Y - .6, 1.2)])
    p = pizarra(); p.poner(X, Y, z + SUBE); p.raiz.scale = (E,) * 3; tapado(t, p)
    for o in p.raiz.children:                                 # la pizarra va más alta: las patas se alargan hasta el suelo
        if "_pata" in o.name:
            for v in o.data.vertices:
                if v.co.z < .06: v.co.z -= .37
    S0, S1 = 18.76, 19.64                        # en el cuadro del medio (19.38) la tiza va por el «×3»
    x = tapa_tiza(t, p, 1, S0, S1, .14, .63)
    for o in p.letras[1]:                             # el recorte exacto sacaba una caja blanca en un cuadro: el rápido no falla
        o.modifiers["tiza"].solver = "FLOAT"
    for i, (cx, cy, m) in enumerate(((-1.7, -.2, "cupe"), (-1.7, 5.4, "cupe"), (1.8, 3.0, "cupe"))):
        c = Coche(t, m, cx, cy, 0).hornear()
        if i == 1: pinta(c, "abuela")
        if i == 2: pinta(c, "fila3", tono=.83, sat=1.0, luz=1.0)
    FX, FY = X + 1.07, Y - .42                      # fuera de lo escrito, al canto de la pizarra: escribe hacia un lado, con el brazo entero a la vista
    GZ = suelo(FX, FY) - .015
    g = t.fig("gruero", FX, FY, z=GZ, escala=1.22, giro=-52, cara="concentrado", cab=(-10., 10., 10.), cadera=.24, incl=(5., -9.))
    g.parpadea = False; g.respira = 0.
    for o in g.lentes:                                 # cristal más claro en este primer plano: se ve hacia dónde mira
        if "_lente" in o.name:
            o.data.materials[0] = fg._mat_cristal("lente_naranja_clara", "#FF9A2E", .80)
    g.pon(mira=(-.45, .95))
    g.pon(gorro=(.02, -2., 4.), gafas=(-5., .004), ba=0., bw=.14, bx=-.05, bt=-.12, bc=.05, cejaA=.36, cejaH=.02, pup=1.10, ojoE=1.14, lid=.0, lidA=.10)
    g.pon(mI=(.195, -.14, .57), cI=(.62, .80, -.20), hI=(-.5, -.5, -.4), pI=(-.6, .6, 0.), dI=(.8, .5, 0.))
    lr, lpon = _pieza("pro_lengua")                  # la puntita de la lengua por la comisura: concentración de dibujo
    lpon("borde", uti.bolita(1.0, (0, 0, 0), 20), fg._mat_tinta(), True).scale = (.033, .012, .041)
    o_ = lpon("carne", uti.bolita(1.0, (0, -.006, .001), 20), fg._mat_plano("fig_lengua", "#FF5F7E"), True); o_.scale = (.026, .014, .034)
    g.agarra(lr, "D")
    def lengua(s, f):
        u, v = -.205, -.475; q = Vector((math.sin(u) * math.cos(v), -math.cos(u) * math.cos(v), math.sin(v))) * .256
        k = 1e-4 if s >= GIRA else 1. + .10 * math.sin(s * 23)
        lr.matrix_world = f.cab_mundo @ Matrix.Translation(q) @ Matrix.Rotation(u, 4, "Z") @ Matrix.Rotation(-.35, 4, "Y") @ Matrix.Scale(k, 4)
    g.extras.append(lengua)
    br, bpon = _pieza("pro_boca15")                   # la boca apretada, de cuya comisura sale la lengua
    def en_cara(u, v): return Vector((math.sin(u) * math.cos(v), -math.cos(u) * math.cos(v), math.sin(v))) * .262
    for k_ in range(34):
        a_ = k_ / 33; u_ = -.27 + .40 * a_
        bpon(f"b{k_}", uti.bolita(.0115 * (.55 + .45 * math.sin(math.pi * a_) ** .5), tuple(en_cara(u_, -.395 - .045 * math.sin(math.pi * a_) + .03 * a_)), 8), fg._mat_tinta(), True)
    g.agarra(br, "D")
    def boca(s, f):
        br.matrix_world = f.cab_mundo @ Matrix.Scale(1e-4 if s >= GIRA else 1., 4)
    g.extras.append(boca)

    ti = tiza(); f_, p_ = Vector((-.30, .46, .84)).normalized(), Vector((.62, .76, -.20)).normalized()
    p_ = (p_ - f_ * p_.dot(f_)).normalized()
    DT = Vector((.035, -.095, -.068)).normalized()     # la tiza apunta al tablero desde abajo y delante
    xf = max(v.co.x for o in p.letras[1] for v in o.data.vertices)          # donde acaba el «×3»
    PUNTO = Vector((X + E * (xf + .055), Y - .036, z + SUBE + E * (p.z[1] - .048)))
    def punta(s):
        fin = Vector((X + E * x(S1) + .01, Y - .03, z + SUBE + E * p.z[1] - .01))
        if s < S1:
            return Vector((X + E * x(s) + .01, Y - .03 - (0. if s > S0 else .025), z + SUBE + E * p.z[1] + .052 * math.sin(s * 40)))
        atras = PUNTO + Vector((-.09, -.10, -.02))           # anticipa: despega la tiza del tablero
        if s < TOC - .05: return fin.lerp(atras, tramo(s, S1, TOC - .05, "sale"))
        if s < TOC: return atras.lerp(PUNTO, tramo(s, TOC - .05, TOC, "entra"))
        return PUNTO + Vector((0, -.03, .01)) * math.sin(min((s - TOC) / .07, 1.) * math.pi)
    REPOSO = Vector((-.45, -.42, .75))                     # muñeca ya de vuelta, en coordenadas de la figura
    FR, PR = Vector((.78, -.16, .60)).normalized(), Vector((.20, .98, 0.)).normalized()      # pulgar arriba, nudillos a cámara
    T0, T1 = TOC + .06, TOC + .25                         # retira la mano y baja el brazo
    PUL = 19.91                                           # recoge el puño y planta el pulgar arriba
    def empuje(s):
        a_ = math.sin(math.pi * min(max((s - PUL + .07) / .09, 0), 1))
        b_ = fg.CURVAS["rebote"](min(max((s - PUL) / .16, 0), 1))
        return Vector((.07, .08, -.10)) * a_ + Vector((-.05, -.12, .12)) * b_
    def baja(s): return tramo(s, T0, T1)
    def pie(s):                                       # al presumir da un saltito hacia la pizarra
        h = min(max((s - GIRA) / .17, 0), 1)
        return Vector((FX + ((x(s) if s < S1 else .63) - .43) * .06, FY, GZ + .07 * 4 * h * (1 - h))) - der * (.035 + .20 * tramo(s, GIRA, GIRA + .17) + .045 * tramo(s, TOC - .32, TOC - .16) * (1 - tramo(s, GIRA + .08, GIRA + .22)))
    def escribe(s):
        u = baja(s)
        g.base["pos"] = tuple(pie(s))
        T = punta(min(s, T0)); c = T + DT * .19
        R_ = g.raiz(s); Q = R_.to_3x3().normalized().inverted()
        w0 = Vector(aqui(g, s, c - f_ * .061 - p_ * .031)); w = w0.lerp(REPOSO + empuje(s), u) + Vector((-.17, -.06, 0)) * math.sin(math.pi * u)
        g.base.update(mD=tuple(w), hD=tuple((Q @ f_).lerp(FR, u).normalized()), pD=tuple((Q @ p_).lerp(PR, u).normalized()), dD=(1., 1. - u, 0.))
    t.cada.append(escribe)
    def brazo(s, f):                                  # brazo con codo hacia fuera: hombro, manga y puño se leen junto a la cara
        inc = f.valor("incl", s); es = f.valor("estira", s); an = f.d["ancho"] / math.sqrt(es); tr = f.trazo; u_ = baja(s)
        lean = fg._rx(math.radians(inc[0])) @ fg._ry(math.radians(inc[1])); up = lean @ np.array((0., 0., 1.))
        N0 = np.array((0., 0., f.valor("cadera", s))) + up * .60 * es
        A = N0 - up * .115 * es + lean @ np.array((-.128 * an, 0., 0.)); B = np.array(f.valor("mD", s), float)
        R_ = f.raiz(s); Aw, Bw = R_ @ Vector(A), R_ @ Vector(B)
        codo = ((Aw + Bw) * .5 - der * .27 + d_ * .10 + Vector((0, 0, -.07))).lerp(Aw - der * .20 + Vector((0, 0, -.10)), u_)
        K = 2 * np.array(aqui(f, s, codo)) - (A + B) / 2
        u = np.linspace(0, 1, 14)[:, None]; Q = (1 - u) ** 2 * A + 2 * (1 - u) * u * K + u ** 2 * B
        f._tubo("brazoD", Q, np.full(14, .0345), .0095 * tr)
        ts = np.linspace(0, .46, 10) * 13; i = np.clip(ts.astype(int), 0, 12); fr = (ts - i)[:, None]
        Qm = Q[i] * (1 - fr) + Q[i + 1] * fr; rm = np.linspace(.056, .048, 10)
        f._tubo("mangaD", Qm, rm, .0095 * tr)
        e = Qm[-1] - Qm[-2]; e = e / np.linalg.norm(e); c0 = Qm[-1] - e * .004
        f._tubo("punoD", np.array((c0 - e * .016, c0, c0 + e * .016, c0 + e * .027)), (rm[-1] + .007) * np.array((1., 1.03, 1.03, .98)), .0085 * tr, tapas=1)
        f.z.subir(); f.h.subir()
    g.extras.append(brazo)
    g.agarra(ti.raiz, "D", None, 1e9, 1e9)
    def palo(s, f):                                   # la tiza va con la mano de verdad y se ve hasta el último cuadro
        u = baja(s); T = punta(min(s, T0))
        AS = (-der * .80 + d_ * .45 + Vector((0, 0, -.40))).normalized()      # ya de vuelta, asoma por el lado del puño
        en_mano = f.mano_mundo("D").translation + AS * .085 + d_ * .050
        k = min(1., u * 6.)                                   # en cuanto la mano se aparta, la tiza ya viaja dentro del puño
        centro = (T + DT * .12).lerp(en_mano, k)
        q = DT.to_track_quat("Z", "Y").slerp(AS.to_track_quat("Z", "Y"), u)
        ti.raiz.matrix_world = Matrix.LocRotScale(centro, q, Vector((1.8, 1.8, 2.2 - .8 * u)))
    g.extras.append(palo)
    GUI = 19.98                                       # guiño a cámara con el pulgar ya plantado
    def guino(s, f):
        if s >= GUI:
            f._esconde("ojoD", "pupD", "luzD", "luz2D", "irisAD", "irisBD")
            n = f.c.rango["ojoTD"][2]; q = np.linspace(-1, 1, n)
            f._linea("ojoTD", -.315 + .165 * q, .055 + .085 * (1 - q * q), .036 * 2.6 * (.45 + .55 * np.sqrt(np.clip(1 - q * q, 0, 1))), .0038)
            f.c.subir()
    g.extras.append(guino)
    mi, mipon = _pieza("pro_migas")                   # cuatro migas de tiza saltan del punto
    migas = [mipon(f"m{k}", uti.bolita(1.0, (0, 0, 0), 8), mat.pbr("pro_tiza", "#FBF7EA", rugosidad=.95, emision="#FBF7EA", fuerza=.25)) for k in range(7)]
    for k, o in enumerate(migas):
        a = math.radians((-60, -20, 25, 70, 115, 165, 215)[k]); vr = .55 + .13 * (k % 3)
        def vuela(s, a=a, vr=vr, k=k):
            if S0 < s < S1:                           # polvillo que cae mientras escribe
                ph = (s * 3.6 + k / 7.) % 1.; e = .012 * math.sin(math.pi * ph) + 1e-4
                return dict(location=punta(s) + der * (.022 * (k - 3) * ph) + Vector((0, -.05, -.03 - .30 * ph * ph)), scale=(e, e, e))
            h = max(0., s - TOC); vivo = 0 < h < .22; e = (.011 + .002 * (k % 3)) * max(0., 1 - h / .22) if vivo else 1e-4
            return dict(location=PUNTO + der * (math.cos(a) * vr * h) + Vector((0, -.05, math.sin(a) * vr * h - 2.2 * h * h)), scale=(e, e, e))
        t.anima(o, vuela)
    g.en(TOC - .11, .06, "suave", cab=(-14., 18., 12.), estira=1.02).en(TOC - .05, .05, "entra", cab=(-6., 8., 8.), estira=.95)          # el golpe de cabeza va con la tiza
    g.en(TOC - .14, .10, "suave", incl=(4., 3.), cadera=.18)                                        # se aparta para clavar el punto sin taparlo con la visera
    g.en(TOC, .05, "sale", gorro=(.075, 9., -7.)).en(TOC + .05, .22, "muelle", gorro=(.012, 4., 0.))
    g.en(GIRA, .15, "rebote", cara="orgullo", cadera=.27, lid=.22, lidA=0., pup=1.0, ojoE=1.08, gafas=(0., 0.), cab=(11., 2., -10.), mira=(.05, -.05), estira=1.05, incl=(-5., 3.), giro=-30., bx=0., bt=.10, bc=.42, bw=.29, cejaH=.16)
    g.en(GIRA + .16, .10, "sale", cara="feliz", cab=(10., 8., -12.), estira=.97).en(GIRA + .28, .10, "suave", cab=(12., 1., -8.), estira=1.03)
    g.en(PUL - .07, .08, "suave", cab=(6., 10., -6.), estira=.94).en(PUL, .10, "rebote", cab=(14., -2., -12.), estira=1.07, cara="feliz").en(GUI, .07, "sale", feliz=0., ojoE=1.25, lid=0., estira=.94, cab=(-10., -7., -14.)).en(GUI + .09, .09, "suave", estira=1.02, cab=(-12., -3., -11.))      # la cabeza se ladea con el guiño
    l = luz_area("cara15", (X - .7, Y - 2.3, z + 2.05), (X + .7, Y - .55, z + 1.55), .9, 14, "#FFE9CC")
    l.visible_camera = l.visible_glossy = False


@plano("16", 20.10, 22.20, lugar="puesto de jugos", tipo="medio", camara="grua",
       que="Colgado del papel que tapaba el primer puesto, lo arranca de un tirón: es la abuela, noventa y nueve por doce, y él no se lo cree")
def p16(t):
    t.luz(az=196, al=44, giro=4)
    X, Y = -6.40, -3.2; z = suelo(X, Y)
    S = lambda n: 20.10 + (n - 1) / 30                  # segundo del cuadro local n
    CUADRO = lambda s: (s - 20.10) * 30 + 1
    def tabla(s, *pares):                               # valores por cuadro local: (cuadro, valor), lineal entre ellos
        return float(np.interp(CUADRO(s), [a for a, _ in pares], [b for _, b in pares]))
    suave = lambda a: a * a * (3 - 2 * a)
    TIRON = S(19)                                       # el papel cede, en el sonido
    KX, KZ, SUBE_ = .97, 1.0, .68                       # pizarra en alto: debajo caben él, colgando, y sus botas
    HW = .135
    GX, GY = X + .43, Y - .34
    GZ = suelo(GX, GY) - .01
    ALTO = 3.13                                         # distancia: la pizarra llena el ancho (plano frontal, distinto del 15)
    t.camara([(20.10, (X + .24, Y - ALTO, z + 1.28), (X + .24, Y, z + 1.25), 31.2), (S(18), (X + .24, Y - ALTO + .12, z + 1.30), (X + .24, Y, z + 1.24), 31.2, 0, "lineal"),
              (S(24), (X + .24, Y - ALTO + .05, z + 1.30), (X + .24, Y, z + 1.23), 31.2, 0, "sale"), (22.2, (X + .24, Y - ALTO + .13, z + 1.30), (X + .24, Y, z + 1.25), 31.2, 0, "lineal")],
             apertura=4.5, golpes=[(TIRON + .02, .030)])
    t.mundo(arbol=False, evitar=[(X - .5, Y - .30, .22), (X + .5, Y - .36, .34), (GX, GY - .35, .30)])
    p = pizarra(); p.poner(X, Y, z + SUBE_); p.raiz.scale = (KX, 1., KZ)
    for o in p.raiz.children:                                 # las patas se alargan hasta el suelo
        if "pata" in o.name:
            o.data = o.data.copy()
            for v in o.data.vertices:
                if v.co.z < .06: v.co.z -= SUBE_ + .03
    t.pieza("uti_sombrilla", X + 4.6, Y + 3.2, giro=20, escala=1.1)

    zr = z + SUBE_ + p.z[0] * KZ                              # centro del papel
    AG = (.23, .67)                                           # dónde lo agarra (x desde el centro de la pizarra): él cuelga a la derecha de lo escrito
    CANTO = zr - HW
    # cuánto estira del canto de abajo en cada tirón
    jala = lambda s: tabla(s, (8, 0), (9, .03), (10, .05), (14, .20), (15, .17), (16, .23), (18, .25), (19, .25)) * .72
    # las muñecas en el mundo: (cuadro, x izquierda, x derecha, y, z); mientras cuelga, z sale del canto del papel
    suelta = [(18, AG[0], AG[1], -.09, CANTO - .20), (19, .21, .73, -.09, CANTO - .40), (20, .20, .85, -.09, CANTO - .72), (21, .20, .88, -.10, 1.32),
              (22, .21, .90, -.16, .98), (23, .24, .92, -.42, .72), (24, .30, .92, -.55, .58), (25, .30, .92, -.56, .56), (27, .30, .95, -.56, .70), (29, .30, .92, -.52, .90),
              (31, .31, .91, -.52, .86), (36, .31, .92, -.52, .88), (38, .33, .93, -.52, .80), (41, .32, .93, -.52, .88), (47, .32, .93, -.52, .87), (63, .32, .93, -.52, .88)]
    def manos(s):
        n = CUADRO(s)
        if n <= 18:
            zz = CANTO - jala(s) - .04
            return (Vector((X + AG[0], Y - .09, zz)), Vector((X + AG[1], Y - .09, zz)))
        ns = [c[0] for c in suelta]
        xi, xd, yy, zz = (float(np.interp(n, ns, [c[k] for c in suelta])) for k in (1, 2, 3, 4))
        return (Vector((X + xi, Y + yy, z + zz)), Vector((X + xd, Y + yy, z + zz)))

    # el papel del «?»: tapa la primera fila entera; agarrado, se estira hacia abajo; suelto, cae con él
    UI, UD = -.74, .745
    def banda(us, y, nw=8):
        V = [(u, y, -HW + 2 * HW * j / nw) for u in us for j in range(nw + 1)]
        F = [(i * (nw + 1) + j, (i + 1) * (nw + 1) + j, (i + 1) * (nw + 1) + j + 1, i * (nw + 1) + j + 1) for i in range(len(us) - 1) for j in range(nw)]
        return np.array(V, float), F
    papel = mat.pbr("pro_papel", "#FFF1C9", rugosidad=.9)
    hojas = [(*banda(np.linspace(UI, UD, 90).tolist(), -.003), papel)]
    Vt, Ft = uti.texto("¿ ? ? ?", .15, .004, "Rubik-700.ttf", centro=(-.16, -.008, 0.))
    hojas.append((np.array(Vt, float), Ft, uti.esmalte("pro_letrero_rojo", "#C40A10", .3)))
    def tenso(P, s):                                      # sobre la pizarra
        x = P[:, 0] * KX; w = 1 - (P[:, 2] + HW) / (2 * HW); w = np.clip(w, 0, 1.1)
        pico = np.maximum(np.exp(-((x - AG[0]) / .11) ** 2), np.exp(-((x - AG[1]) / .11) ** 2))
        pico = np.where((x > AG[0]) & (x < AG[1]), np.maximum(pico, .22), pico)
        j = jala(s)
        dz = -j * pico * (.15 + .85 * w)
        dy = -.05 * pico * min(j * 6, 1.) * w - .004 * np.sin(x * 23 + P[:, 2] * 30) * min(j * 5, 1.) * np.clip(x + .3, 0, 1)
        return np.stack([X + x, Y - .046 + P[:, 1] + dy, zr + P[:, 2] + dz], 1)
    def suelto(P, s):                                     # colgando de sus dos manos
        a, b = manos(s); a, b = np.array(a), np.array(b)
        x = P[:, 0] * KX; u = (x - AG[0]) / (AG[1] - AG[0]); uu = np.clip(u, 0, 1)
        fuera = (u - uu) * (AG[1] - AG[0])
        lim = tabla(s, (19, 0), (23, 1))
        largo = 1 - .55 * lim
        Q = a + np.outer(uu, b - a)
        Q[:, 0] += fuera * largo * (1 - .25 * lim * np.clip(np.abs(fuera) / .5, 0, 1))
        caida = np.abs(fuera) ** 1.25 * .75 * lim + np.sin(math.pi * uu) * .07 * lim
        Q[:, 2] += (P[:, 2] + HW) - caida + .03
        Q[:, 1] += P[:, 1] - .03 + .035 * np.sin(x * 9 + CUADRO(s) * .9) * np.clip(np.abs(fuera) * 4, 0, 1)
        k = suave(min(max((CUADRO(s) - 23.5) / 3.5, 0), 1))       # suelta la derecha: el papel cuelga de la izquierda y descansa en la hierba
        if k > 0:
            d_ = (UD - P[:, 0]) * .50
            vaiven = .10 * math.sin((CUADRO(s) - 24) * .55) * math.exp(-(CUADRO(s) - 24) / 9) + .035 * math.sin(max(CUADRO(s) - 38, 0) * .7) * math.exp(-max(CUADRO(s) - 38, 0) / 10)
            dire = np.array((-.50 - vaiven, 0., -.87)); dire /= np.linalg.norm(dire)
            nor = np.array((dire[2], 0., -dire[0]))
            C = a + np.outer(d_, dire) + np.outer(P[:, 2], nor) + np.array((0., -.04, 0.))
            C[:, 1] += P[:, 1] + .03 * np.sin(d_ * 7)
            piso = z + .27 + .35 * (P[:, 2] + HW)
            bajo = np.maximum(piso - C[:, 2], 0)
            C[:, 0] -= bajo * .35; C[:, 2] += bajo
            Q = Q * (1 - k) + C * k
        return Q
    def forma(P, s):
        n = CUADRO(s)
        if n <= 18.5: return tenso(P, s)
        k = suave(min(max((n - 18) / 2.5, 0), 1))
        return tenso(P, S(18)) * (1 - k) + suelto(P, s) * k
    def anima_forma(o, f):
        o.shape_key_add(name="base"); K = list(t.claves())
        for c in K:
            k = o.shape_key_add(name=f"c{c}"); k.data.foreach_set("co", f(t.seg(c)).astype(np.float32).ravel())
            for cc, v in ((c - 1, 0.), (c, 1.), (c + 1, 0.)):
                k.value = v; k.keyframe_insert("value", frame=cc)
    for i, (V, F, m) in enumerate(hojas):
        o = bib.malla(f"pro_papel16_{i}", forma(V, 20.10), F, m, t.s.collection)
        anima_forma(o, lambda s, V=V: forma(V, s))
    cinta = mat.pbr("pro_cinta", "#D9B45C", rugosidad=.55)
    for lado, u0 in ((-1, UI + .05), (1, UD - .05)):                    # dos tiras de cinta: saltan con el tirón bueno
        V, F = uti.caja((.13, .006, .048), (0, 0, 0)); o = bib.malla(f"pro_cinta16_{lado}", V, F, cinta, t.s.collection)
        base = np.array((X + u0 * KX, Y - .058, zr + HW - .004))
        def salta(s, base=base, lado=lado):
            h = max(0., s - TIRON)
            x = base[0] + lado * .5 * min(h, .6); zz = max(base[2] + 1.4 * h - 7.5 * h * h, z + .02); yy = base[1] - .35 * min(h, .5)
            return dict(location=(x, yy, zz), rotation_euler=(9 * min(h, .5), -lado * math.radians(-38) + 14 * min(h, .5), 4 * min(h, .5)))
        t.anima(o, salta)

    g = t.fig("gruero", GX + .23, GY, z=GZ, escala=1.10, giro=-8, cara="picaro", cadera=.40)
    g.parpadea = False
    # dónde está su cuerpo: (cuadro, x, altura de los pies sobre el suelo, ladeo en grados)
    CUERPO = [(1, .50, 0, 0), (3, .50, -.01, 0), (5, .51, -.02, 0), (7, .49, .10, -1), (9, .57, .27, 1), (10, .60, .32, 3), (14, .68, .09, -4), (16, .68, .07, -5), (18, .69, .05, -7),
              (19, .68, .07, -6), (21, .66, .06, -1), (22, .65, .02, 1), (24, .65, -.05, 0), (27, .66, -.12, 0), (35, .67, -.12, 0), (37, .69, -.12, 2), (39, .69, -.04, 1), (41, .68, -.12, 0), (63, .68, -.12, 0)]
    def cuerpo(s):
        n = CUADRO(s); ns = [c[0] for c in CUERPO]
        x, h, lad = (float(np.interp(n, ns, [c[k] for c in CUERPO])) for k in (1, 2, 3))
        tem = tabla(s, (10, 0), (13, .011), (18, .014), (19, 0))
        g.base.update(pos=(X + x + .6 * tem * math.sin(s * 75), GY, GZ + h - tabla(s, (9, 0), (12, .04), (19, .04), (22, 0))), vuelco=(0., lad))
    t.cada.append(cuerpo)
    def patas(s):                                           # colgado, patalea; en el suelo, los pies quietos
        col = tabla(s, (5, 0), (9, 1), (21, 1), (24, 0))
        a = tabla(s, (8, .4), (11, 1), (18, 1), (20, .2))
        w = CUADRO(s) * .72
        for nom, sg, fase in (("fI", 1, 0.), ("fD", -1, math.pi)):
            paso = math.sin(w + fase) * a
            g.base[nom] = (sg * (.095 + .05 * col), col * (-.07 - .11 * paso), col * (.09 + .10 * max(paso, -.4)))
        g.base["puntaI"] = 28 * col * math.sin(w) * a; g.base["puntaD"] = -28 * col * math.sin(w) * a
    t.cada.append(patas)
    def lleva(s):
        a, b = manos(s); n = CUADRO(s)
        coge = suave(min(max((n - 4) / 6, 0), 1))                # salta a agarrar el papel
        R = g.raiz(s)
        reposo = (Vector((.30, -.08, .60)), Vector((-.27, -.12, .66)))
        Q = R.to_3x3().normalized().inverted()
        arriba = Vector((0., .12, 1.)).lerp(Vector((0., -.35, .9)), tabla(s, (19, 0), (23, 1))).normalized()
        palma = Vector((0., 1., 0.)).lerp(Vector((0., -.2, -1.)), tabla(s, (20, 0), (24, 1))).normalized()
        for nom, mundo_, rep, lado in (("I", b, reposo[0], 1), ("D", a, reposo[1], -1)):
            m = rep.lerp(Vector(aqui(g, s, mundo_)), coge)
            m.x += lado * .12 * math.sin(math.pi * coge)
            f = Vector((lado * .3, -.5, -.6)).lerp(Q @ arriba, coge).normalized()
            pa = Vector((-lado, .4, 0.)).lerp(Q @ palma, coge); pa = (pa - f * pa.dot(f)).normalized()
            cierra = tabla(s, (1, .3), (8, .05), (10, .95), (62, .95))
            g.base.update({"m" + nom: tuple(m), "h" + nom: tuple(f), "p" + nom: tuple(pa), "d" + nom: (cierra, cierra, 0.), "c" + nom: (lado * 1., .35, -.15)})
    t.cada.append(lleva)

    def a_la_gorra(s):                                      # la mano libre: se abre del susto, y en «va primera» se va a la gorra
        n = CUADRO(s)
        if n < 24: return
        abre = suave(min(max((n - 27) / 3, 0), 1)) * (1 - suave(min(max((n - 44) / 3, 0), 1)))
        k = fg.CURVAS["rebote"](min(max((n - 45) / 5, 0), 1)); c_ = min(1., max(0., k))
        m0 = np.array(g.base["mI"], float)
        fuera_ = np.array((.155, -.36, .69)); m = m0 + (fuera_ - m0) * abre
        g.actualizar(s); C, M_, r_ = g.cab_C, g.cab_M, g.cab_R                                  # la mano va con la cabeza, sobre la visera
        sien = C + M_ @ (np.array((.93, -.30, .62)) * r_ * 1.10)
        codo = np.array((.14, -.10, .10)) * math.sin(math.pi * c_)
        m = m + (sien - m) * k + codo
        def mez(v, w, q): return tuple(np.array(v, float) * (1 - q) + np.array(w, float) * q)
        h_ = mez(g.base["hI"], (.45, -.30, .84), abre); p_ = mez(g.base["pI"], (-.1, -1., .0), abre); d_ = mez(g.base["dI"], (.0, .0, 0.), abre)
        g.base.update(mI=tuple(m), hI=mez(h_, (-.80, -.25, .55), c_), pI=mez(p_, (-.45, .75, -.45), c_), dI=mez(d_, (.12, .1, 0.), c_), cI=mez(g.base["cI"], (1., .1, .1), c_))
    t.cada.append(a_la_gorra)

    esfuerzo = dict(cara="concentrado", bg=1., bd=1., ba=.40, bw=.34, bc=-.08)
    g.pon(mira=(-.6, .5), cab=(-14., 6., 6.))
    g.en(S(1), .05, "suave", cara="picaro", cab=(6., 2., -10.), mira=(.0, .0))                               # «¿lo destapo?»
    g.en(S(2), .09, "suave", cara="concentrado", cab=(-18., 16., 4.), mira=(-.3, .6), estira=.80, cadera=.31, incl=(8., 0.))   # se agacha
    g.en(S(5), .12, "suave", cara="ilusion", estira=1.14, cadera=.47, incl=(-3., 0.), cab=(-12., 14., -4.))           # salta
    g.en(S(9), .06, "suave", **esfuerzo, estira=1.02, cadera=.42, cab=(-4., 8., 8.), mira=(-.3, .4), incl=(0., 0.))      # agarra
    g.en(S(11), .12, "suave", ojo=.55, estira=1.13, cadera=.47, cab=(4., 8., 12.), mira=(.0, .0), gorro=(.04, -8., 5.))    # y tira con todo
    g.en(S(15), .09, "suave", ojo=1., estira=1.10, cab=(8., -6., -10.), gorro=(.02, -4., -3.))
    g.en(S(18), .12, "suave", cara="asombro", ojo=1., estira=1.08, cab=(3., 8., -8.), mira=(.0, .5), gorro=(.10, -9., 8.))      # cede
    g.en(S(23), .07, "sale", estira=.76, cadera=.30, incl=(5., 0.), cab=(2., -8., 4.), gorro=(.0, 4., 0.), mira=(.0, -.3))        # aterriza
    g.en(S(25), .07, "sale", cara="sonrie", estira=.96, cadera=.33, incl=(0., 0.), cab=(-10., -6., 0.), mira=(-.4, -.6))       # mira el papel
    g.en(S(26), .0001, "corte", ojo=0.)
    g.en(S(27), .0001, "corte", cara="boquiabierto", ojo=1.)
    g.en(S(27), .10, "sale", estira=.98, cadera=.34, incl=(-6., 0.), cab=(-30., 15., -5.), mira=(-.6, .5))                        # arriba, a la pizarra: ¿la abuela?
    g.en(S(27), .08, "sale", gorro=(.12, -9., 8.)).en(S(30), .08, "entra", gorro=(0., 0., 0.))
    g.en(S(36), .0001, "corte", ojo=0.).en(S(37), .0001, "corte", ojo=1.)
    g.en(S(36), .11, "rebote", cab=(8., 0., 7.), mira=(.0, .0), estira=.93, incl=(-1., 0.), cadera=.32)                             # y a cámara, con la boca abierta
    g.en(S(38), .09, "sale", estira=1.06, cadera=.37, cab=(10., -4., 9.), cejaH=.38, ba=1.0, ojoE=1.24, pup=.55, gorro=(.13, -8., 8.)).en(S(41), .09, "entra", estira=.98, cadera=.33, gorro=(0., 0., 0.))
    g.en(S(45), .12, "suave", cab=(-27., 13., -4.), mira=(-.6, .5), ojoE=1.16, pup=.7, estira=1.0)                                 # vuelve a mirar: sí, la abuela
    g.en(S(51), .0001, "corte", ojo=0.).en(S(52), .0001, "corte", ojo=1.)
    g.en(S(51), .12, "rebote", cara="ilusion", bw=.33, ba=.52, bg=0., cab=(9., 2., -9.), mira=(.0, .0), estira=.96, cadera=.33)      # y se ríe con la mano en la gorra
    g.en(S(56), .10, "suave", cab=(6., 6., -4.), estira=1.03).en(S(59), .10, "suave", cab=(10., 1., -10.), estira=.98)
    l = luz_area("cara16", (X + .1, Y - 2.4, z + 2.0), (GX, Y - .3, z + 1.3), .9, 12, "#FFE9CC")
    l.visible_camera = l.visible_glossy = False


# ─────────────────────────────────────────────── 7. Y la que va primera es la abuela.
@plano("17", 22.20, 23.30, lugar="cabina", tipo="primer_plano", camara="mano",
       que="La abuela al volante, con los dientes apretados y mirada de campeona, pisa a fondo")
def p17(t):
    t.luz(az=250, al=42, giro=199, panorama=(62., 7.5, .012))      # cielo comprimido: entra el azul y las nubes, como en los vecinos
    c = Coche(t, "cupe").ruta([(22.0, 1.9, -60), (22.8, 1.9, -34), (23.5, 1.9, -8)]); pinta(c, "abuela")
    d = c.sube("viejita", "sereno", escala=.80, pos=(0., 0., .11))
    BAJA = .060                                       # el aro, más bajo: la boca se lee desde el primer cuadro
    c.v["volante"].location.z -= BAJA
    aro = c.v["volante"]; aro.data = aro.data.copy(); aro.data.materials[0] = uti.esmalte("pro_aro_madera", "#94561F", .3)      # aro de madera, el mismo tono en el 39: se ve que lo agarra
    for m in ("mI", "mD"): d.base[m] = (d.base[m][0], d.base[m][1], d.base[m][2] - (BAJA + .045) / .80)
    CAMBIO, ACEL = 22.66, 22.38                  # «abuela» (con el cuadro del medio ya cambiado) y el acelerón
    t.camara([(22.2, (.36, 2.18, 1.47), (-.34, .05, .99), 58), (CAMBIO - .02, (.30, 2.10, 1.47), (-.34, .05, .99), 60, 0, "lineal"),
              (CAMBIO + .14, (.16, 1.92, 1.42), (-.36, .05, .97), 70, -5, "suave"), (23.3, (.02, 1.80, 1.41), (-.36, .05, .97), 73, -8)], sigue=c, apertura=4., golpes=[(ACEL + .03, .010)], pulso=1.5)
    t.mundo(arbol=False); c.hornear(); d.parpadea = False
    # hitos de la carretera pegados al coche que pasan de derecha a izquierda por encima del techo: sin ellos parecía aparcado
    def recorrido(s):
        return 7.5 * (s - 22.2) + (0. if s < ACEL else 13. * (s - ACEL) - 1.6 * (1 - math.exp(-(s - ACEL) * 8)))
    cam0 = Vector((.20, 2.0, 1.45)); fr = (Vector((-.42, .05, .98)) - cam0); fr.z = 0; fr.normalize(); de = fr.cross(Vector((0, 0, 1))).normalized()
    bl = uti.esmalte("pro_hito_blanco", "#F7F4EA", .45); ne = uti.esmalte("pro_hito_negro", "#1B1A1A", .5); am = uti.esmalte("pro_hito_ambar", "#FFA31A", .25)
    N, PASO = 9, 1.15
    for k in range(N):
        r_, pon_ = _pieza(f"pro_hito{k}")
        pon_("p", uti.biselar(*uti.caja((.11, .09, 1.55), (0, 0, .775)), .02), bl)
        pon_("n", uti.biselar(*uti.caja((.116, .096, .22), (0, 0, 1.40)), .02), ne)
        pon_("r", uti.caja((.075, .102, .11), (0, 0, 1.40)), am)
        def pasa(s, k=k):
            x = ((k * PASO - recorrido(s) + 1.1 * math.sin(k * 2.7) * .2) % (N * PASO)) - N * PASO / 2
            q = cam0 + fr * 8.2 + de * x; q.z = 0.
            return dict(location=c.M(s) @ q)
        t.anima(r_, pasa)
    d.pon(mira=(0., 0.), feliz=1., lid=0., ojoE=1.05, gafas=(-11., .012), bc=.46, bw=.27, ba=0., cejaH=.14, cejaC=.6, cejaA=-.06, cab=(4., 5., 13.), estira=.74, incl=(-4., 0.))
    d.en(22.22, .15, "suave", cab=(5., 5., -5.), estira=.77)                                                      # tararea: ladea la cabeza a un lado y al otro
    d.en(ACEL, .15, "suave", incl=(-11., 0.), cab=(2., 10., 15.), gorro=(.02, -12., 4.), estira=.76).en(ACEL + .17, .18, "muelle", incl=(-6., 0.), cab=(5., 4., 12.), gorro=(0., 0., 0.))
    d.en(CAMBIO, .06, "sale", gafas=(0., 0.))
    d.en(CAMBIO - .11, .09, "suave", estira=.70, cab=(4., 11., 9.), bc=.30, cejaH=.22)                                   # coge aire
    d.en(CAMBIO, .045, "sale", cara="furia", rojo=0., lid=.14, lidA=.50, cejaA=.66, cejaH=-.09, bw=.36, ba=.40, bg=1., bd=1., bc=-.06, ojoE=1.12, pup=.8, tiembla=1.0,
         cab=(0., -1., 0.), estira=.80, incl=(3., 0.), gorro=(.006, 14., -5.))
    d.en(CAMBIO + .08, .20, "muelle", estira=.78, incl=(2., 0.), cab=(0., 0., -3.), gorro=(0., 0., 0.))
    d.en(23.02, .14, "rebote", ba=.50, bw=.40, cab=(0., 2., 6.), ojoE=1.18, lid=.10)
    mf = []                                           # chapetas de abuela mientras es dulce, y un destello en el cristal con la mirada de campeona
    for k, u_ in enumerate((-.60, .60)):
        r_, pon_ = _pieza(f"pro_chapeta{k}")
        pon_("c", uti.bolita(1.0, (0, 0, 0), 20), fg._mat_plano("fig_chapeta", "#FF9DA8"), True).scale = (.042, .010, .027)
        d.agarra(r_, "D"); mf.append((r_, u_))
    def chapetas(s, f):
        for r_, u_ in mf:
            v_ = -.25; q = Vector((math.sin(u_) * math.cos(v_), -math.cos(u_) * math.cos(v_), math.sin(v_))) * .2505 * .985
            r_.matrix_world = f.cab_mundo @ Matrix.Translation(q) @ Matrix.Rotation(u_, 4, "Z") @ Matrix.Rotation(-v_, 4, "X") @ Matrix.Scale(1.0 if s < CAMBIO else 1e-4, 4)
    d.extras.append(chapetas)
    es, pon_ = _pieza("pro_destello")
    for k, (a_, b_) in enumerate(((.115, .012), (.012, .115))):
        pon_(f"r{k}", ([(-a_, 0, 0), (0, 0, b_), (a_, 0, 0), (0, 0, -b_)], [(0, 1, 2, 3)]), fx._plano("#FFFFFF", 1.0))
    d.agarra(es, "D")
    def destello(s, f):
        h = (s - 22.94) / .30; k = math.sin(math.pi * h) if 0 < h < 1 else 1e-4
        u_, v_ = .20, -.40; q = Vector((math.sin(u_) * math.cos(v_), -math.cos(u_) * math.cos(v_), math.sin(v_))) * .25 * 1.20
        es.matrix_world = f.cab_mundo @ Matrix.Translation(q) @ Matrix.Rotation(.9 * h if 0 < h < 1 else 0., 4, "Y") @ Matrix.Scale(k, 4)
    d.extras.append(destello)
    fx.lineas_velocidad(t.cam, t.c(CAMBIO), t.n, cantidad=16)


# ─────────────────────────────────────────────── 8. El sheriff clava un letrero: esto no es un juego.
@plano("18", 23.30, 24.62, lugar="radar", tipo="medio", camara="dolly",
       que="Subido a dos neveras, el sheriff, furioso, clava a mazazos el letrero ESTO NO ES UN JUEGO mientras la fila de coches acelera detrás")
def p18(t):
    t.luz(az=215, al=42, giro=-18)
    DX = .31                                           # el letrero, a la derecha: deja leer la cifra y ver la fila
    X, Y, FX, FY = 4.95 + DX, -2.5, 6.41, -2.75; z = suelo(X, Y); zn = suelo(FX, FY) + .775; golpes = (23.66, 24.06, 24.42)
    S = lambda n: 23.30 + (n - 1) / 30
    t.camara([(23.3, (7.00, -7.1, 1.12), (5.72, -2.6, 1.36), 32.0), (24.62, (6.88, -6.78, 1.12), (5.72, -2.6, 1.34), 32.4)], golpes=[(q, .085) for q in golpes])
    t.mundo(arbol=False, evitar=[(3.8, -1.15, .4)], pisada=[(5.9, -3.1, 1.8)])
    r = radar(t, y=-1.15, x=4.09, escala=1.72);      # más alto y grande: las cifras asoman por encima del letrero
    marca(t, r, [(0, 58), (23.66, 63), (24.2, 71)])
    pp = uti._partes(r).partes; cu = pp["cuerpo"]; pie = cu.copy(); pie.data = cu.data.copy(); cu.users_collection[0].objects.link(pie); cu.data = cu.data.copy()
    for o, caja_ in ((cu, True), (pie, False)):          # la caja del radar sube por su poste: el letrero, ahora más alto, no le muerde la cifra
        bm = bmesh.new(); bm.from_mesh(o.data)
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if (abs(v.co.x) > .22) != caja_], context="VERTS"); bm.to_mesh(o.data); bm.free()
    for n_, o in pp.items():
        if n_ in ("cuerpo", "letras", "led_fondo") or n_.startswith("cifra"): o.location.z += .22
    le = letrero(); le.poner(X, Y, z + .05, math.radians(10)); b = tuple(le.raiz.location)
    t.anima(le.raiz, lambda s: dict(location=(b[0], b[1], b[2] - .09 * sum(tramo(s, q, q + .03, "sale") for q in golpes)), rotation_euler=(.03 * sum(math.exp(-(s - q) * 9) * math.sin((s - q) * 50) for q in golpes if s > q), .022 * sum(math.exp(-(s - q) * 8) * math.sin((s - q) * 44) for q in golpes if s > q), math.radians(10))))
    t.pieza("uti_nevera", FX, FY, giro=8, escala=1.0); t.pieza("uti_nevera", FX, FY, suelo(FX, FY) + .42, giro=-14, escala=1.0)
    g = t.fig("sheriff", FX, FY - .05, z=zn, giro=340, cara="furia", rojo=0., cab=(-6., 4., 0.), mira=(-.5, -.2), fI=(.17, .02, 0.), fD=(-.17, -.02, 0.), mI=(.30, -.14, .60)); g.parpadea = False
    ma = mazo(); g.agarra(ma.raiz, "D", Matrix.Diagonal((1.5, 1.5, 1.9, 1.)))                  # mango largo: pega en el centro sin arrimar la cara
    def puno(mango, golpea):                          # mango y sentido del golpe -> dedos y palma de la derecha
        a = Vector(mango).normalized(); b = Vector(golpea); b = (b - a * a.dot(b)).normalized(); return dict(hD=tuple(b), pD=tuple(a.cross(b)), dD=(1., 1., 0.))
    arriba = dict(mD=(-.68, -.18, 1.62), **puno((.22, .10, .97), (-1., 0., 0.)))
    pasado = dict(mD=(-.62, -.14, 1.68), **puno((.50, .14, .85), (-1., 0., 0.)))       # el mazo se va atrás antes de caer
    medio = dict(mD=(-.53, -.24, 1.52), **puno((-.10, .02, .99), (-1., 0., 0.)))
    bajo = dict(mD=(-.55, -.27, 1.46), **puno((-.18, .0, .98), (-1., 0., 0.)))
    # furia todo el plano: cejas en V y dientes apretados; en cada mazazo, grito (nunca ojos de susto)
    aprieta = dict(lid=.20, lidA=.55, bajo=.08, cejaA=.70, cejaH=-.09, cejaC=.05, ojoE=1.08, pup=.72, bw=.36, ba=.34, bg=1., bd=1., bc=-.14, bo=0., bl=0., tiembla=.8)
    grita = dict(lid=.14, lidA=.55, bajo=.06, cejaA=.74, cejaH=-.06, ojoE=1.10, pup=.66, bw=.33, ba=.86, bg=0., bd=1., bc=-.20, bo=.25, bl=.9, tiembla=1.)
    g.pon(**medio, **aprieta, cadera=.46, incl=(2., 0.), estira=1.0, gorro=(.04, 12., 3.))
    g.en(S(1), .12, "suave", **bajo, cadera=.39, incl=(8., -5.), estira=.93, cab=(-6., -6., -5.))                           # coge impulso: rodillas y cuerpo abajo
    g.en(S(5), .14, "sale", **arriba, cadera=.49, incl=(-2., 4.), estira=1.07, cab=(-4., 9., 6.), gorro=(.06, 18., 4.))
    g.en(S(9), .05, "suave", **pasado, incl=(-5., 7.), estira=1.09, cab=(-4., 12., 8.))
    for k, q in enumerate(golpes):
        borde = Vector((*aqui(g, q, (X, Y - .02, 0.))[:2], z + 2.13 - .09 * k - zn))                            # CENTRO del canto de arriba, antes de hundirse
        hundido = borde - Vector((0, 0, .09))
        tumbado = (Vector(aqui(g, q, (X, Y, zn))) - Vector(aqui(g, q, (X + .92, Y, zn - .39)))).normalized()   # mango casi tumbado sobre el canto: el golpe se lee en silueta
        abajo = dict(mD=tuple(borde + Vector((0, 0, .155)) - tumbado * .703), **puno(tumbado, (0., 0., -1.)))
        clavado = dict(mD=tuple(hundido + Vector((0, 0, .155)) - tumbado * .703), **puno(tumbado, (0., 0., -1.)))
        g.en(q - .06, .06, "entra", **abajo, incl=(6., 0.), cadera=.40, estira=.93)
        g.en(q - .04, .05, "sale", **grita, cab=(-8., -8., -6.), mira=(-.6, -.2))
        g.en(q, .034, "sale", **clavado)                                                                     # el mazo empuja el letrero hacia abajo
        g.en(q, .06, "sale", gorro=(.012, 5., -4.)).en(q + .06, .14, "muelle", gorro=(.04, 12., 3.))
        sube = {0: q + .09, 1: q + .08, 2: q + .08}[k]
        if k < 2:                                                                                             # rebota, sube y vuelve a armar el golpe
            g.en(q + .05, .08, "sale", mD=tuple(hundido + Vector((-.02, -.02, .34)) - tumbado * .703), estira=.99)
            g.en(sube + .03, .15, "suave", **arriba, incl=(-2., 4.), cadera=.48, estira=1.07, cab=(-4., 9., 6.))
            g.en(q + .17, .08, "suave", **aprieta)
            g.en(golpes[k + 1] - .14, .07, "suave", **pasado, incl=(-5., 7.), estira=1.09)
        else:
            g.en(q + .05, .08, "sale", mD=tuple(hundido + Vector((-.02, -.02, .25)) - tumbado * .703), estira=1.0); g.en(q + .125, .06, "entra", mD=tuple(hundido + Vector((0., 0., .157)) - tumbado * .703))
            g.en(q + .11, .09, "suave", **aprieta, incl=(2., -3.), cadera=.45, cab=(-14., 0., -4.), mira=(-.2, -.1), mI=(.34, -.20, .78), dI=(1., 1., 0.))     # y mira a cámara, resoplando
        g.en(q - .05, .08, "sale", mI=(.36, -.18, .72), dI=(1., 1., 0.)).en(q + .06, .14, "rebote", mI=(.30, -.14, .60))
        fx.polvo_impacto((X, Y - .12, z + .02), t.c(q), radio=.34, semilla=int(q * 10))
        brillo(t, (X - .07, Y - .20, z + 2.14 - .09 * k), q, tam=.26, dura=.14, color="#FFF3B0")
    # a cada mazazo saltan terrones y astillas del pie del poste hacia la cámara y se quedan en la hierba (nacen bajo tierra: no aparecen de golpe)
    tierra, astilla = uti.esmalte("pro_terron18", "#6B4326", .9), uti.madera()
    for k, q in enumerate(golpes):
        for j in range(7):
            r_, pon_ = _pieza(f"pro_salta18_{k}_{j}")
            largo = j == 0
            pon_("c", uti.biselar(*uti.caja((.13, .042, .034) if largo else (.085, .08, .065), (0, 0, 0)), .012), astilla if largo else tierra)
            h1 = math.sin(j * 12.9 + k * 4.1); h2 = math.sin(j * 7.3 + k * 9.7)
            x1, y1 = X + .80 * h1 + .06 * j - .15, Y - .55 - .75 * abs(h2) - .10 * k
            def vuela(s, q=q, x1=x1, y1=y1, h1=h1, h2=h2):
                u = min(max((s - q) / (.34 + .08 * abs(h1)), 0.), 1.)
                x, y = X + (x1 - X) * u, (Y - .08) + (y1 - Y + .08) * u
                alto = suelo(x, y) - .12 * (1 - min(u * 6, 1.)) + .07 * min(u * 6, 1.) + 4 * (.30 + .18 * abs(h2)) * u * (1 - u)
                return dict(location=(x, y, alto), rotation_euler=(u * 9 * h1, u * 7 * h2, 3 * h1))
            t.anima(r_, vuela)
    # la fila arranca detrás: el plateado y el azul delante, ruedas girando y polvo
    for i, n in enumerate(("suv", "hatch", "sedan", "suv", "hatch", "cupe")):
        c = Coche(t, n)
        def f(s, i=i):
            h = max(0., s - 23.3)
            y = -.4 + 5.6 * i + (2.6 - .18 * i) * h + (2.6 - .2 * i) * h * h
            return 1.9 + .012 * math.sin(s * 31 + i), y, .03 + .006 * abs(math.sin(s * 37 + i * 2)), 0., 1.6 * min(h / .2, 1) + .4 * math.sin(s * 23 + i), .5 * math.sin(s * 29 + i)
        c.f = f; c.hornear(); c.luces(pilotos=2.2)
        if i < 4: c.sube(("conductora", "obrero", "joven", "conductor")[i], ("grito", "ilusion", "feliz", "grito")[i], escala=.9)
        if i == 3: pinta(c, "fila_b", tono=.02, sat=1.1, luz=1.0)
        if i < 3: fx.polvo_ruedas(c.r, t.c(23.3) + 1, t.n, color="#D9D3C8", tam=.24, semilla=5 + i)


@plano("19", 24.62, 26.60, lugar="radar", tipo="general", camara="mano",
       que="La abuela pasa a noventa y nueve en primer término, con los dientes apretados, y detrás, al sheriff, subido a las neveras junto al letrero, le vuela el sombrero")
def p19(t):
    FUERA, INCL, CAB = (.10, .13, .55), (8., 40.), (90., 38., -8.)
    VOL, APOYO, GP, GR = (-.58, .36, 1.01), (-.83, .17, 1.0), -20., 30.
    t.luz(az=286, al=40, giro=67, panorama=(96., 30., .012))       # cielo comprimido: azul y nubes como en el plano anterior
    X, Y, q0 = 6.35, -2.85, 25.46; z = suelo(X, Y)
    S = lambda n: 24.62 + (n - 1) / 30
    t.camara([(24.62, (-1.20, -3.3, 2.15), (4.70, -1.66, 1.78), 30.5), (25.22, (-1.10, -3.3, 2.16), (4.70, -1.68, 1.70), 31.3), (25.46, (-1.68, -3.27, 2.34), (4.70, -1.65, -.72), 26, 0, "suave"),      # entre el 25 y el 36 acompaña a la abuela
              (S(30), (-1.66, -3.14, 2.34), (4.70, -1.52, -.70), 26.1, 0, "lineal"), (25.80, (-1.64, -3.0, 2.34), (4.70, -1.38, -.66), 26.3, 0, "lineal"), (26.16, (-.97, -3.2, 2.15), (4.70, -1.80, 1.72), 30.5), (26.24, (-.96, -3.2, 2.15), (4.70, -1.83, 1.70), 30.9), (26.39, (-.94, -3.2, 2.14), (4.70, -2.34, 1.46), 42.5, 0, "suave"), (26.6, (-.90, -3.2, 2.14), (4.70, -2.36, 1.45), 43.6)], golpes=[(q0 + .36, .07)], apertura=8.)
    t.mundo(arbol=False, evitar=[(RX, -.35, .4)], pisada=[(5.2, -2.5, 1.8)])
    # el último de la fila del plano anterior se va por la izquierda con su humo
    u = Coche(t, "sedan")
    u.f = lambda s: (2.05, -.55 + 5.5 * (s - 24.62) + 11. * (s - 24.62) ** 2, .03 + .006 * abs(math.sin(s * 37)), 0., 1.2 + .4 * math.sin(s * 23), .5 * math.sin(s * 29))
    u.hornear(); u.luces(pilotos=2.2); u.sube("conductor", "grito", escala=.9)
    antes_ = set(bpy.data.objects)
    fx.polvo_impacto((2.2, -1.30, .10), t.c(S(1)) + 1, radio=.24, color="#E4E0D8", semilla=19)
    for o_ in set(bpy.data.objects) - antes_:
        if o_.parent is None and o_.name.startswith("fx_polvo"):
            t.anima(o_, lambda s: dict(location=(2.2, -1.30 + u.f(s)[1] - u.f(24.62)[1], .10)))
    # la abuela se anuncia antes de verse: su sombra y sus dos faros crecen por la derecha sobre el asfalto
    FY = ((8, -4.45), (12, -3.95), (17, -3.45), (22, -2.95), (25, -2.60))
    frente = lambda s: float(np.interp((s - 24.62) * 30 + 1, [a for a, _ in FY], [y for _, y in FY]))
    ver = lambda s: (s - 24.62) * 30 + 1
    def velo(nombre, x_, y0, largo, ancho0, ancho1, zz, luz):      # manto suave sobre el asfalto: suma luz (faro) o la quita (sombra)
        NU, NV = 17, 25; V, A_ = [], []
        for j in range(NV):
            v_ = j / (NV - 1); an = ancho0 + (ancho1 - ancho0) * min(v_ * 1.6, 1.)
            for i in range(NU):
                u_ = 2 * i / (NU - 1) - 1
                V.append((x_ + u_ * an, y0 + v_ * largo, zz))
                A_.append(max(0., 1 - u_ * u_) ** 1.3 * (min(v_ / .08, 1.) * max(0., 1 - v_) ** .9 if luz else min((1 - v_) / .30, 1.)))
        F = [(j * NU + i, j * NU + i + 1, (j + 1) * NU + i + 1, (j + 1) * NU + i) for j in range(NV - 1) for i in range(NU - 1)]
        m = bpy.data.materials.new(f"pro_velo19_{nombre}"); m.use_nodes = True; nt = m.node_tree; nt.nodes.clear()
        at = nt.nodes.new("ShaderNodeAttribute"); at.attribute_name = "a"; k_ = nt.nodes.new("ShaderNodeMath"); k_.operation = "MULTIPLY"
        nt.links.new(at.outputs["Fac"], k_.inputs[0])
        tr = nt.nodes.new("ShaderNodeBsdfTransparent"); sal = nt.nodes.new("ShaderNodeOutputMaterial")
        if luz:
            em = nt.nodes.new("ShaderNodeEmission"); em.inputs["Color"].default_value = mat._color("#FFE79A"); nt.links.new(k_.outputs[0], em.inputs["Strength"])
            su_ = nt.nodes.new("ShaderNodeAddShader"); nt.links.new(tr.outputs[0], su_.inputs[0]); nt.links.new(em.outputs[0], su_.inputs[1]); nt.links.new(su_.outputs[0], sal.inputs["Surface"])
        else:
            q_ = nt.nodes.new("ShaderNodeMath"); q_.operation = "SUBTRACT"; q_.inputs[0].default_value = 1.; nt.links.new(k_.outputs[0], q_.inputs[1])
            nt.links.new(q_.outputs[0], tr.inputs["Color"]); nt.links.new(tr.outputs[0], sal.inputs["Surface"])
        for c_ in t.claves():
            k_.inputs[1].default_value = (1.20 if luz else .90) * tramo(t.seg(c_), S(7), S(14))
            k_.inputs[1].keyframe_insert("default_value", frame=c_)
        o = bib.malla(f"pro_{nombre}19", V, F, m, t.s.collection)
        at_ = o.data.attributes.new("a", "FLOAT", "POINT"); at_.data.foreach_set("value", np.array(A_, np.float32))
        o.visible_shadow = o.visible_diffuse = o.visible_glossy = False
        t.anima(o, lambda s: dict(location=(0., frente(s) if 7. <= ver(s) < 26.5 else -30., 0.)))
    velo("sombra", .92, -3.8, 4.95, 1.35, 1.35, .046, False)
    # temblor de aviso: crece desde el cuadro 7 hasta que llega, y se calma cuando ya pasó
    A = lambda s: tramo(s, S(8), S(20), "suave") * (1. - tramo(s, S(34), S(46), "suave"))
    r = radar(t, y=-.35, giro=-34); marca(t, r, [(0, 71), (S(3), 58), (S(5), 41), (S(7), 25), (S(10), 41), (S(14), 58), (S(18), 77), (S(21), 92), (S(24), 99)])      # se vacía con el último de la fila y vuelve a subir con ella
    uti.parpadear_velocidad(r, t.c(q0 + .60), t.n, 8); sacude(t, r, [(S(10), .25), (S(14), .32), (S(18), .4), (S(21), .5), (q0 - .03, .6), (q0 + .36, 1.3)], 7)
    le = letrero(); le.poner(X, Y, z, math.radians(-76)); g0 = le.raiz.rotation_euler.z; b = tuple(le.raiz.location)
    rv, pon = _pieza("pro_reverso")                                    # el letrero tiene espalda de tablero: al girar no es un fogonazo rojo
    pon("t", uti.biselar(*uti.caja((1.21, .012, 1.07), (0, .043, 1.50)), .006), uti.madera())
    for k_, h_ in enumerate((-.32, .32)):
        pon(f"l{k_}", uti.biselar(*uti.caja((1.14, .022, .10), (0, .056, 1.50 + h_)), .006), uti.esmalte("pro_madera_listón", "#5A3A1F", .8))
        for m_, u_ in enumerate((-.50, .50)):
            pon(f"c{k_}{m_}", uti.bolita(.018, (u_, .070, 1.50 + h_), 10), uti.acero())
    rv.parent = le.raiz
    def gira(s):
        viento_ = .10 * math.exp(-(s - q0) * 6) * math.sin((s - q0) * 40) if s > q0 else 0.
        return dict(location=b, rotation_euler=(.040 * A(s) * math.sin(s * 89) + viento_, .052 * A(s) * math.sin(s * 71 + 1), g0 + (2 * math.pi) * tramo(s, S(29.5), S(43), "suave")))
    t.anima(le.raiz, gira)
    for k_, (zz, gn, amp) in enumerate(((suelo(4.74, -1.95), -66, .35), (suelo(4.74, -1.95) + .42, -88, 1.0))):      # las mismas neveras del plano anterior, temblando
        nv = t.pieza("uti_nevera", 4.74, -1.95, zz, giro=gn, escala=1.0); p0_, e0_ = tuple(nv.raiz.location), tuple(nv.raiz.rotation_euler)
        t.anima(nv.raiz, lambda s, p0_=p0_, e0_=e0_, amp=amp, k_=k_: dict(location=(p0_[0] + .008 * amp * A(s) * math.sin(s * 93 + k_), p0_[1] + .016 * amp * A(s) * math.sin(s * 79 + 2 * k_), p0_[2]), rotation_euler=(e0_[0] + .022 * amp * A(s) * math.sin(s * 67), e0_[1], e0_[2] + .05 * amp * A(s) * math.sin(s * 57 + k_))))
    zg = suelo(4.74, -1.95) + .84
    g = t.fig("sheriff", 4.74, -1.95, z=zg, giro=-72, pose="jarras", cara="enojo", mI=(.40, -.14, .94), hI=(1., -.1, .25), pI=(0., -1., .2), dI=(.5, .3, 0.), cab=(8., 6., 0.)); g.parpadea = False
    def tiembla(s):
        g.base["pos"] = (4.74 + .006 * A(s) * math.sin(s * 93 + 1), -1.95 + .015 * A(s) * math.sin(s * 79 + 2), zg)
    t.cada.append(tiembla)
    g.en(S(15), .12, "sale", gorro=(.07, -17., 7.)).en(S(19), .11, "suave", gorro=(.012, -3., 0.)).en(S(22), .09, "sale", gorro=(.09, -20., 9.))      # la ráfaga le levanta el ala
    g.en(S(4), .07, "suave", mira=(.85, .05), cejaC=0.)                                                                # primero los ojos
    g.en(S(8), .10, "suave", cab=(-3., 4., 3.), incl=(0., 3.))                                                         # anticipa hacia el otro lado
    g.en(S(11), .17, "suave", cab=(43., 2., -5.), incl=(6., -2.), estira=.95)                                          # y gira hacia de donde viene
    g.en(S(11), .0001, "corte", ojo=0.).en(S(13), .0001, "corte", cara="asombro", mira=(.8, 0.), ojo=1.)
    g.en(S(18), .20, "entra", cab=(38., 5., -2.), incl=(1., 7.), estira=1.05, ojoE=1.28, pup=.5, mI=(.36, -.20, 1.05), dI=(.1, 0., 0.), mD=(-.30, -.20, .80), bo=.5, ba=.45)
    # el susto y el sombrero
    g.en(q0 - .01, .10, "sale", cara="grito", incl=(-14., 11.), cab=(16., -8., 14.), mira=(0., 0.), pose="abiertos", mI=(.34, -.22, .76), mD=(-.27, -.22, .72), estira=1.08)
    g.en(q0 - .02, .12, "sale", gorro=(.42, -26., 10.))
    g.en(S(36), .18, "suave", cara="boquiabierto", incl=(-5., 4.), cab=(6., 17., 6.), mira=(.2, .8), estira=1.04)      # lo sigue con la mirada por arriba
    g.en(S(44), .28, "suave", cab=(30., 12., -4.), mira=(.7, .5), incl=(0., -5.), mI=(.40, -.20, .84), mD=(-.30, -.22, .82))
    g.en(S(52), .10, "sale", mI=(.24, -.16, 1.32), mD=(-.24, -.16, 1.32), dI=(0., 0., 0.), dD=(0., 0., 0.), hI=(-.2, 0., 1.), hD=(.2, 0., 1.), pI=(-1., 0., 0.), pD=(1., 0., 0.), estira=.93, incl=(5., -3.))       # manos a la calva
    g.en(S(53), .0001, "corte", ojo=0.).en(S(55), .0001, "corte", cara="boquiabierto", mira=(.75, .25), ojoE=1.25, ojo=1.)
    g.en(S(55), .14, "rebote", cab=(17., 4., -6.), estira=1.02, incl=(1., -2.))
    # el sombrero cruza el cielo y se queda colgado de la esquina del letrero justo en «juego»
    H = {}; tA, tB = S(29), S(53)
    remate = Vector((X, Y, z + 2.09)) + .40 * Vector((math.cos(math.radians(-76)), math.sin(math.radians(-76)), 0.))      # la esquina: no tapa el texto
    def sombrero(s, f):
        if s < tA - 1e-4 or not f.sombrero:
            return
        objs = f.sombrero
        if "m0" not in H:
            H["m0"] = objs[0].matrix_world.copy()
            esquinas = np.array([tuple(q) for o in objs for q in o.bound_box]); lo, hi = Vector(esquinas.min(axis=0)), Vector(esquinas.max(axis=0))
            H["c"], H["alto"] = (lo + hi) / 2, hi.z - lo.z
        M0, c_ = H["m0"], H["c"]
        esc = M0.to_scale(); Q0 = M0.to_quaternion(); P0 = M0 @ c_
        Qf = (Matrix.Rotation(math.radians(-72), 4, "Z") @ Matrix.Rotation(math.radians(17), 4, "Y") @ Matrix.Rotation(math.radians(-6), 4, "X")).to_quaternion()
        P1 = remate + Vector((0, 0, H["alto"] * esc.z * .5 - .02))
        h = min(max((s - tA) / (tB - tA), 0.), 1.)
        P = P0.lerp(P1, h); P.z += 4 * .62 * h * (1 - h)
        e = h * h * (3 - 2 * h)
        Q = Matrix.Rotation(4 * math.pi * e, 4, "X").to_quaternion() if h < 1 else Matrix.Identity(4).to_quaternion()
        Q = Q @ Q0.slerp(Qf, e)
        if s > tB:
            d_ = s - tB; bam = math.exp(-d_ * 9) * math.sin(d_ * 34)
            Q = Matrix.Rotation(math.radians(20) * bam, 4, "X").to_quaternion() @ Q; P.z += .08 * abs(bam)
        M = Matrix.Translation(P) @ Q.to_matrix().to_4x4() @ Matrix.Diagonal((*esc, 1.)) @ Matrix.Translation(-c_)
        for o in objs:
            o.matrix_world = M
    g.extras.append(sombrero)
    # entra, frena a cámara lenta sin pararse nunca (un 5 % del ancho por cuadro) y sale disparada
    CY = ((1, -46.), (12, -46.), (22, -7.6), (23, -5.5), (24, -4.15), (25, -3.40), (26, -2.99), (28, -2.86), (30, -2.74), (32, -2.62), (33, -2.54), (34, -2.40), (35, -2.12), (36, -1.68), (37, -.95), (38, -.10), (40, 2.2), (42, 5.6), (45, 11.), (59, 48.))
    c = Coche(t, "cupe")
    c.f = lambda s: (.92, float(np.interp((s - 24.62) * 30 + 1, [a for a, _ in CY], [y for _, y in CY])), .03 + .004 * math.sin(s * 77), 0., .35 * math.sin(s * 41), .3 * math.sin(s * 33))
    c.sin_ventana(); c.hornear(); pinta(c, "abuela"); c.luces(pilotos=1.)      # a cámara lenta justo delante
    # la abuela va ASOMADA: medio cuerpo por la ventanilla, el brazo izquierdo apoyado por fuera en la puerta y la derecha en el volante
    e, fuera = 1.0, np.array(FUERA)
    v = c.sube("viejita", "furia", escala=e, pos=tuple(fuera), incl=INCL, rojo=0., cab=CAB, mira=(.05, .05), estira=.98); v.parpadea = False
    def sin_piernas(g=v, tubo=v._tubo, zapato=v._zapato):      # piernas y zapatos se leían como piezas sueltas
        def t2(nombre, P, rr, tr, *a, **kw):
            if nombre.startswith(("pierna", "cana")):
                P, rr, tr = P[0] + np.outer(np.linspace(0., .002, len(P)), (0., 0., 1.)), np.full(len(P), 1e-5), 0.
            return tubo(nombre, P, rr, tr, *a, **kw)
        g._tubo = t2
        g._zapato = lambda lado, F, Rf, tr: zapato(lado, np.array((F[0], F[1], -4.)), Rf, tr)
    sin_piernas()
    inte = c.v["interior"]; inte.data = inte.data.copy(); n_m = len(inte.data.materials)      # habitáculo liso: sin piezas beige que confundan
    for k_ in range(n_m): inte.data.materials[k_] = uti.esmalte("pro_dentro19", "#B6B0C4", .9)
    vo = c.v["volante"]; C_ = Vector(VOL); Q_ = Matrix.Rotation(math.radians(-62), 3, "Z") @ Matrix.Rotation(math.radians(82), 3, "X")
    vo.location = C_; vo.rotation_mode = "QUATERNION"; vo.rotation_quaternion = Q_.to_quaternion(); vo.scale = (1.15, 1.15, 1.35)
    aro_ = [(((.14 + .029 * math.cos(k * math.tau / 10)) * math.cos(i * math.tau / 36)), ((.14 + .029 * math.cos(k * math.tau / 10)) * math.sin(i * math.tau / 36)), .029 * math.sin(k * math.tau / 10)) for i in range(36) for k in range(10)]      # aro gordo de madera, como en el 17 y el 39
    car_ = [(i * 10 + k, ((i + 1) % 36) * 10 + k, ((i + 1) % 36) * 10 + (k + 1) % 10, i * 10 + (k + 1) % 10) for i in range(36) for k in range(10)]
    ar_ = bib.malla("pro_aro19", aro_, car_, uti.esmalte("pro_aro_madera19", "#94561F", .3), t.s.collection); ar_.parent = vo.parent; ar_.matrix_parent_inverse = vo.matrix_parent_inverse.copy()
    ar_.location = C_; ar_.rotation_mode = "QUATERNION"; ar_.rotation_quaternion = Q_.to_quaternion(); vo.hide_render = True
    negro_ = uti.esmalte("pro_radios19", "#17171C", .3)
    for j_, g_ in enumerate((0., 180., 270.)):                                   # tres radios y el cubo: que sea un volante y no una junta
        ca_, sa_ = math.cos(math.radians(g_)), math.sin(math.radians(g_))
        ra_ = bib.malla(f"pro_radio19_{j_}", *uti.caja((.13, .038, .022), (.065, 0., 0.)), negro_, t.s.collection)
        ra_.parent = ar_; ra_.rotation_euler = (0., 0., math.radians(g_))
    cu_ = bib.malla("pro_cubo19", *uti.bolita(.045, (0., 0., 0.), 12), negro_, t.s.collection); cu_.parent = ar_
    as_ = Vector(c._local("asiento"))
    a_ = math.radians(-20.); P_ = C_ + Q_ @ Vector((.15 * math.cos(a_), .15 * math.sin(a_), .03))
    for m_, P_ in (("mD", P_), ("mI", Vector(APOYO))):                    # derecha al aro, izquierda agarrada a la chapa
        P_ = P_ - as_
        v.base[m_] = tuple((np.array((-P_.x, -P_.y, P_.z)) - fuera) / e)
    v.base.update(hI=(.25, -.1, -1.), pI=(-1., 0., -.2), dI=(.75, .6, 0.), cI=(1., .5, -.1), pD=(.6, .3, -1.), cD=(-.3, .6, -.6))
    v.base.update(cejaA=.66, cejaH=-.08, bg=1., bd=1., ba=.42, bw=.36, lid=.14, lidA=.5, ojoE=1.12, pup=.8, tiembla=.8)
    def viento(s):                                             # el moño y las gafas, al viento
        k = 1. - .85 * tramo(s, S(25), S(27)) * (1. - tramo(s, S(33), S(35)))      # del 27 al 33 la cara se aquieta: se lee nítida
        v.base["gorro"] = (.012 + .012 * math.sin(s * 47), GP + 7. * math.sin(s * 31), GR + 5. * math.sin(s * 38 + 1.))
        v.base["gafas"] = (2.5 * k * math.sin(s * 43), 0.)
        v.base["cab"] = (CAB[0] + 4. * k * math.sin(s * 19), CAB[1] + 3. * k * math.sin(s * 27), CAB[2] + 3. * k * math.sin(s * 23))
    t.cada.append(viento)
    # velocidad mientras resbala delante: el asfalto corrido, rayas de aire y polvo que sale de atrás (la cara, fuera de todo ello)
    cy_ = lambda s: float(np.interp((s - 24.62) * 30 + 1, [a for a, _ in CY], [y for _, y in CY]))
    az = np.random.RandomState(19)
    def huso(nombre, largo, ancho, color, alfa, plano_z=True):
        N = 12; V, F = [], []
        for i in range(N + 1):
            u_ = i / N; w_ = ancho * math.sin(math.pi * u_) ** .7 + 1e-4
            y_ = largo * (u_ - .5)
            V += [(-w_, y_, 0.), (w_, y_, 0.)] if plano_z else [(0., y_, -w_), (0., y_, w_)]
        F = [(2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2) for i in range(N)]
        m_ = bpy.data.materials.new(f"pro_{nombre}"); m_.use_nodes = True; nt = m_.node_tree; nt.nodes.clear()
        tr = nt.nodes.new("ShaderNodeBsdfTransparent"); em = nt.nodes.new("ShaderNodeEmission"); em.inputs["Color"].default_value = mat._color(color)
        mz = nt.nodes.new("ShaderNodeMixShader"); mz.inputs["Fac"].default_value = alfa; sal = nt.nodes.new("ShaderNodeOutputMaterial")
        nt.links.new(tr.outputs[0], mz.inputs[1]); nt.links.new(em.outputs[0], mz.inputs[2]); nt.links.new(mz.outputs[0], sal.inputs["Surface"])
        o = bib.malla(f"pro_{nombre}", V, F, m_, t.s.collection)
        o.visible_shadow = o.visible_diffuse = o.visible_glossy = False
        return o
    VIVO = lambda s: tramo(ver(s), 19., 24.) * (1. - tramo(ver(s), 34., 41.))      # entran y salen poco a poco
    GR_ = lambda s: (max(VIVO(s), .001), 1., max(VIVO(s), .001))
    for i in range(130):                                          # el asfalto y la doble línea, barridos
        col, alfa = (("#C9CDD3", .34), ("#15171B", .42), ("#E9A90C", .55))[0 if i % 2 else 1]
        x_ = az.uniform(-2.6, .15)
        if i < 26: col, alfa, x_ = ("#E9A90C", .6, az.uniform(-.22, .22)) if i % 3 else ("#2A2B30", .6, az.uniform(-.09, .09))
        o = huso(f"barrido19_{i}", az.uniform(.5, 1.5), az.uniform(.008, .022), col, alfa)
        y0_, x_ = az.uniform(0, 4.), x_
        t.anima(o, lambda s, x_=x_, y0_=y0_, i=i: dict(location=(x_, -4.8 + (y0_ - (s - 24.62) * 14.) % 4., .048 + .00005 * i), scale=GR_(s)))
    for i, (dx, dy, z_, lg, an_) in enumerate(((-.04, -.80, .72, .80, .012), (-.05, -.60, .55, .70, .010), (-.03, -.90, .96, .80, .011), (-.06, -.35, .34, .9, .012),
                                              (-.03, -.85, 1.22, .65, .009), (.45, -1.05, 1.52, .9, .011), (-.05, .85, .62, .55, .008), (-.02, -1.1, .42, .8, .011))):
        o = huso(f"aire19_{i}", lg, an_ * 2.0, "#FFFFFF", .9, False)
        t.anima(o, lambda s, dx=dx, dy=dy, z_=z_, i=i: dict(location=(.92 - .90 + dx, cy_(s) + dy - ((s * 9. + i * .37) % .5) + .25, z_), scale=GR_(s)))
    for i, (dy, z_, lg, an_) in enumerate(((1.35, 1.40, .85, .024), (1.10, 1.08, .65, .018), (-.78, .62, .95, .026), (1.75, 1.24, .70, .018))):      # las que se ven: a la altura del techo y de la puerta
        o = huso(f"raya19_{i}", lg, an_, "#FFFFFF", .85, False)
        t.anima(o, lambda s, dy=dy, z_=z_, i=i: dict(location=(.02, cy_(s) + dy - ((s * 6. + i * .29) % .3) + .15, z_), scale=GR_(s)))
    bm_ = fx._mat_bocanada("#DCC9A6", .9); raiz_ = fx._vacio("fx_humareda19"); rr_ = __import__("random").Random(19); nubes = []
    for i in range(46):
        o = fx._nueva_bocanada("fx_humareda19_b", bm_, raiz_, rr_)
        nubes.append((o, i % 23 / 23., [rr_.random() for _ in range(6)]))
    def humo_(f):
        s = t.seg(f)
        for o, fase_, q_ in nubes:
            u_ = (fase_ + (s - 24.62) * 2.3 + q_[0] * .04) % 1.
            k_ = tramo(ver(s), 20., 25.) * (1. - tramo(ver(s), 33., 40.))
            if k_ < .02:
                fx._ocultar(o); continue
            p_ = Vector((-.22 + .55 * q_[1] + .1 * u_, cy_(s) - .62 - 1.0 * u_ + .2 * (q_[2] - .5), .12 + (.45 + 1.0 * q_[3]) * u_))
            fx._poner_bocanada(o, p_, (.10 + .20 * u_ + .06 * q_[4]) * k_, 1. - .5 * u_, .4 * u_, q_[5], (q_[0] * 6, q_[1] * 6, q_[2] * 6))
    fx._registrar(humo_)
    estela = []; re_ = __import__("random").Random(191)                 # tras el paso: una nube baja y densa que se abre y se va
    rz_ = fx._vacio("fx_estela19"); me_ = fx._mat_bocanada("#D6C29A", 1.0, .36); me2_ = fx._mat_bocanada("#BFA67C", 1.0, .30)
    nac_ = lambda y_: next((n / 4. for n in range(140, 260) if cy_(S(n / 4.)) - .9 >= y_), 99.)
    for i in range(80):
        y_ = -5.6 + 9.0 * (i + re_.random()) / 80.
        estela.append((fx._nueva_bocanada("fx_estela19_b", me_ if i % 3 else me2_, rz_, re_), y_, max(nac_(y_), 35.5), [re_.random() for _ in range(7)]))
    def estela_(f_):
        n = ver(t.seg(f_))
        for o, y_, n0, q_ in estela:
            e_ = (n - n0) / 25.0
            if e_ < 0. or e_ >= 1.:
                fx._ocultar(o); continue
            ab_ = 1. - (1. - e_) ** 2
            rad = (0.18 + 0.34 * ab_) * (.75 + .5 * q_[0]) * min(.35 + e_ * 7., 1.)
            p_ = Vector((.75 + (q_[1] - .5) * (.7 + 2.0 * ab_), y_ + (q_[2] - .5) * .25 - .25 * ab_, .06 + (.10 + .16 * ab_) * q_[3]))
            fx._poner_bocanada(o, p_, rad, 0.8 * (1. - tramo(e_, .30, 1.)), .02 + .50 * tramo(e_, .45, 1.), .2 + .7 * q_[4], (0., 0., q_[5] * 6.28))
            o.scale = (rad * 1.15, rad * 1.15, rad * 0.75)
    fx._registrar(estela_)
    for n_, sh_ in ((1, .30), (25, .30), (27, .08), (33, .08), (35, .30)):       # mientras resbala delante, obturador corto: la cara, nítida
        t.s.render.motion_blur_shutter = sh_; t.s.render.keyframe_insert("motion_blur_shutter", frame=n_)


# ─────────────────────────────────────────────── 9. Al día siguiente llega gente de otros tres pueblos.
@plano("20", 26.60, 28.20, clima="manana", lugar="gran premio", tipo="general", camara="grua",
       que="Bajo una pancarta enorme de Gran Premio del Radar llegan coches en caravana entre dos filas de público que salta; el de la grúa agita la bandera")
def p20(t):
    t.luz(az=120, al=36, giro=0)
    GO = 26.86                                                          # el banderazo (y su sonido): aquí arranca la caravana
    GO2 = 26.6 + 40 / 30                                                # «llega» (cuadro 41): segundo banderazo
    t.camara([(26.6, (0., -13.25, 2.42), (0., 0., 1.34), 30.6), (28.2, (0., -13.15, 2.36), (0., 0., 1.32), 30.8)], golpes=[(GO, .055), (GO2, .045)], apertura=8.)
    t.mundo(arbol=False, evitar=[(3.74, 1.6, .5)])
    pa = pancarta("GRAN PREMIO", "DEL RADAR", ancho=9.1, z=5.95, alto=2.55, cols=3); pa.poner(0, 1.0, 0); al_viento(t, pa, amp=.09, onda=3.0, cuelga=.14, hz=1.3)
    r = radar(t, y=1.6, x=3.68, escala=1.78); marca(t, r, [(0, 34), (GO + .30, 41), (GO + .55, 52), (GO + .80, 68), (GO + 1.05, 77)]); sacude(t, r, [(GO + .05, .8)], 5)
    for k_ in t.claves():                                              # el radar, sobre un poste más alto: la grada de la derecha no le tapa las cifras
        r.raiz.location.z = suelo(3.68, 1.6) + .34; r.raiz.keyframe_insert("location", frame=k_)

    def tapa_radar(x, y, z):                                           # ¿este papelito cae, visto desde la cámara, encima del panel?
        k = (1.6 + 13.2) / max(y + 13.2, .5)
        return 2.5 < x * k < 4.95 and 2.2 < 2.39 + (z - 2.39) * k < 5.1

    ln, pon = _pieza("pro_salida")                                     # salida a cuadros mate: brillante, repetía el letrero al revés en el suelo
    ne = mat.pbr("pro_salida_mate_n", "#1A1714", rugosidad=1.0); bm = mat.pbr("pro_salida_mate_b", "#EDE8DA", rugosidad=1.0)
    for m in (ne, bm): m.node_tree.nodes["Principled BSDF"].inputs["Specular IOR Level"].default_value = 0.
    for i in range(16):
        for j in range(4):
            pon(f"q{i}_{j}", uti.caja((.42, .42, .01), (.42 * (i - 7.5), -9.05 + .42 * j, .045)), (ne, bm)[(i + j) % 2])
    tonos = [uti.esmalte(f"pro_pueblo{i}", k_, .4) for i, k_ in enumerate(("#C4161C", "#1F8A45", "#1D62A8"))] + [uti.esmalte("pro_oro", "#FFC52E", .25)]
    su = np.random.RandomState(8)
    cf, pon = _pieza("pro_caido")                                      # papelitos ya caídos: el asfalto de abajo tiene fiesta
    for i in range(170):
        x_, y_, a_ = su.uniform(-1.8, 1.8), su.uniform(-10.0, -7.0), su.uniform(0, 3.14); ca, sa = .045 * math.cos(a_), .045 * math.sin(a_)
        pon(f"c{i}", ([(x_ - ca, y_ - sa, .062), (x_ + sa * .55, y_ - ca * .55, .062), (x_ + ca, y_ + sa, .062), (x_ - sa * .55, y_ + ca * .55, .062)], [(0, 1, 2, 3)]), tonos[i % 4])
    for i in range(150):                                               # y los que revientan con cada banderazo, detrás de los dos
        g_, pon = _pieza(f"pro_salta{i}")
        pz = pon("p", uti.prisma(uti.rect_redondo(.085, .05, .01, 0, 0), -.002, .002), tonos[i % 4])
        lado = -1 if i % 2 else 1; q0 = GO if i < 90 else GO2
        x0, y0 = lado * su.uniform(2.0, 2.9), su.uniform(-6.5, -2.0)
        vx, vz, w_, p_, d_ = -lado * su.uniform(.3, 1.9), su.uniform(3.6, 6.4), su.uniform(4, 9), su.uniform(0, 6), su.uniform(0, .10)
        for k_ in t.claves():
            h = t.seg(k_) - q0 - d_
            if h < 0: P_ = (x0, y0, -2.); R_ = (0, 0, 0)
            else:
                q = (1 - math.exp(-2.2 * h)) / 2.2
                P_ = (x0 + vx * q * 1.4, y0, .5 + vz * q * 1.5 - .9 * h * h); R_ = (h * w_ + p_, h * w_ * .7 + p_, p_ + h * 2)
            g_.location = P_; g_.rotation_euler = R_; g_.keyframe_insert("location", frame=k_); g_.keyframe_insert("rotation_euler", frame=k_)
            pz.hide_render = h < 0 or tapa_radar(*P_); pz.keyframe_insert("hide_render", frame=k_)

    # la caravana LLEGA: rueda desde el primer cuadro y no para de crecer; al acercarse se abre hacia los bordes
    for i, (n, x, yS, yE, tarde) in enumerate((("hatch", 1.74, 2.2, -4.90, .0), ("suv", -1.78, 2.8, -4.55, .03), ("sedan", 1.72, 8.4, .2, .08), ("cupe", -1.72, 9.2, .8, .11), ("suv", 1.72, 15.0, 5.4, .15), ("hatch", -1.72, 15.8, 6.0, .18))):
        c = Coche(t, n)
        def f(s, x=x, yS=yS, yE=yE, tarde=tarde, i=i):
            u = min(max((s - 26.6 - tarde * .5) / (28.14 - 26.6 - tarde * .5), 0.), 1.)
            p = .34 * u + .66 * u * u * (3 - 2 * u)                          # ya venían andando; aceleran con el banderazo y siguen
            y = yS * (1 - p) + yE * p
            lado_ = 1. if x > 0 else -1.; abre = tramo(-y, 1.8, 5.0, "suave")
            cab = 3.5 * math.sin(math.pi * min(max((s - GO - tarde) / .34, 0.), 1.))
            tem = math.sin(s * 47 + i)
            return x + (-.34) * abre + .010 * math.sin(s * 31 + i), y, .03 + .008 * abs(tem) + 1.2 * math.sin(math.radians(abs(cab))), 180 + lado_ * 6. * abre + .4 * tem, cab, 1.2 * math.sin(s * 37 + i)
        c.f = f; c.hornear(); c.luces(faros=2.8)
        if i == 1: pinta(c, "caravana_b", tono=.02, sat=1.15, luz=1.0)
        if i < 4: c.sube(("obrero", "conductor", "conductora", "joven")[i], ("ilusion", "grito", "feliz", "grito")[i], escala=.9)
        fx.polvo_impacto((x, yS + 2.0, .15), t.c(GO + tarde), radio=1.15 if i < 2 else .95, color="#E4E0D8", semilla=11 + i)
        if i < 4: fx.polvo_ruedas(c.r, t.c(GO + tarde + .04), t.n, color="#D9D3C8", tam=.36, semilla=4 + i)

    # el público: una tribuna escalonada a cada lado (por encima de los coches, nadie cortado) y más gente al fondo
    ro, bl = uti.esmalte("pro_grada_roja", "#C4161C", .4), uti.esmalte("pro_grada_blanca", "#EFE9DA", .4)
    gr, pon = _pieza("pro_tribunas")
    for lado, pasos_ in ((-1, ((-2.45, .22), (-1.65, .82), (-.85, 1.42))), (1, ((-2.45, .12), (-1.65, .58)))):
        for k, (yy, h) in enumerate(pasos_):
            pon(f"t{lado}{k}", uti.biselar(*uti.caja((1.40, .80, h), (lado * 3.42, yy, h / 2)), .02), (bl, ro)[k % 2])
            pon(f"c{lado}{k}", uti.biselar(*uti.caja((1.45, .07, .09), (lado * 3.42, yy - .41, h - .04)), .012), (ro, bl)[k % 2])
    gente = [("vecina", -3.02, -2.50, 30, .22), ("obrero", -3.44, -1.62, 24, .82), ("conductora", -2.95, -.80, 22, 1.42),
             ("joven", 3.10, -2.45, -28, 0.),
             ("mecanico", -3.75, 2.4, 22, 0.), ("conductor", -3.3, 6.6, 16, 0.)]
    for k, (tipo, x, y, giro, piso) in enumerate((("joven", -2.98, -2.05, 28, 1.20), ("conductor", -3.10, -.90, 22, 2.05), ("mecanico", -2.35, .30, 16, 2.10),
                                                   ("conductora", 2.52, -2.10, -26, .72), ("obrero", 3.30, -1.55, -30, .92), ("mecanico", 2.16, -.55, -18, .74))):
        if k == 2: continue
        pon(f"tarima{k}", uti.biselar(*uti.caja((.66, .60, piso), (x, y, piso / 2)), .02), (ro, bl)[k % 2])      # su tarima, hasta el suelo
        pon(f"tarimac{k}", uti.biselar(*uti.caja((.72, .07, .09), (x, y - .31, piso - .04)), .012), (bl, ro)[k % 2])
        gente.append((tipo, x, y, giro, piso))
    al = random.Random(20)
    for i, (tipo, x, y, giro, piso) in enumerate(gente):
        if i >= 8: i += 1                                              # sin el quitado, los demás saltan igual que antes
        f = t.fig(tipo, x, y, giro=giro, pose="arriba", cara=("feliz", "ilusion", "grito")[i % 3], escala=1.08, z=None if not piso else piso)
        z, hz, fa, alt = f.base["pos"][2], (9.0, 13.5, 7.0, 11.0, 15.0, 8.0, 12.5)[i % 7], (0.0, 2.1, 4.2, 1.0, 4.1, 5.3, .5)[i % 7] + al.uniform(-.3, .3), al.uniform(.12, .22) * 2.1
        def brinca(s, f=f, x=x, y=y, z=z, hz=hz, fa=fa, alt=alt, i=i):
            a = max(0., math.sin(s * hz + fa)); w = math.sin(s * hz * .8 + fa + i)
            a2 = math.sin(math.pi * min(max((s - GO2 - (0., .10, .04, .14, .07)[i % 5]) / .26, 0), 1))        # con «llega» saltan todos a la vez
            f.base["pos"] = (x, y, z + alt * a * (1 - a2) + .24 * a2); f.base["estira"] = .96 + .11 * max(a, a2)
            f.base["cab"] = (8 * math.sin(s * 4 + fa), 4., 7 * w)
            if i % 3 == 0: f.base["mI"] = (.36 + .08 * w, -.08, 1.46 + .08 * w); f.base["mD"] = (-.36 + .08 * w, -.08, 1.46 - .08 * w)      # olas de lado
            if i % 3 == 1: f.base["mI"] = (.23, -.12, .62); f.base["hI"] = (-.5, -.5, -.4); f.base["dI"] = (1., 1., 0.); f.base["mD"] = (-.32, -.14, 1.22 + .22 * a); f.base["hD"] = (-.2, -.2, 1.); f.base["dD"] = (1., 1., 0.)
            if i % 3 == 2: f.base["mI"] = (.34, -.10, 1.16 + .32 * max(0., w)); f.base["mD"] = (-.34, -.10, 1.16 + .32 * max(0., -w))     # palmas alternas
            if x > 0 and abs(x) < 3.4 and y < 0:                        # los de la tribuna del radar, manos bajas: las cifras quedan libres
                f.base["mI"] = (.36 + .05 * w, -.14, .92 + .22 * a); f.base["mD"] = (-.36 + .05 * w, -.14, .92 + .22 * a2 + .16 * a); f.base["pos"] = (x, y, z + .5 * alt * a + .10 * a2); f.base["hI"] = (.3, -.3, 1.); f.base["hD"] = (-.3, -.3, 1.); f.base["dI"] = (1., 1., 0.); f.base["dD"] = (1., 1., 0.)
        t.cada.append(brinca)

    # el de la grúa: se estira hacia atrás con la bandera en alto y la baja con todo el cuerpo
    g = t.fig("gruero", -.73, -8.25, giro=10, cara="concentrado", escala=1.2); ba = bandera(); g.agarra(ba.raiz, "D", Matrix.Rotation(math.pi, 4, "Z") @ Matrix.Scale(.86, 4))
    g.en(26.78, .08, "sale", cara="grito").en(27.22, .14, "suave", cara="feliz").en(27.82, .08, "sale", cara="grito")
    claves = [  # seg, ángulo de la bandera (+ hacia fuera), mano D, incl, estira, cadera, cab. La tela va hacia dentro, sobre la gorra
        (26.60, -8., (-.30, -.10, 1.55), (-2., 0.), 1.02, .46, (4., 4., 0.)),
        (26.78, 24., (-.31, .02, 1.68), (-10., -7.), 1.13, .50, (10., 12., 6.)),
        (26.88, -36., (-.33, -.14, 1.72), (9., 7.), .91, .37, (-4., 10., -9.)),
        (26.98, -24., (-.33, -.14, 1.70), (6., 5.), .97, .41, (-2., 10., -7.)),
        (27.14, -10., (-.33, -.14, 1.70), (4., 3.), .98, .42, (-1., 9., -4.)),
        (26.6 + 23 / 30, 22., (-.32, -.02, 1.78), (-10., -8.), 1.11, .49, (9., 11., 7.)),        # otro banderazo amplio: fuera y arriba
        (26.6 + 29 / 30, -42., (-.33, -.13, 1.68), (9., 7.), .93, .39, (-4., 9., -8.)),           # y baja hacia dentro
        (26.6 + 34 / 30, -4., (-.33, -.10, 1.69), (-2., -1.), 1.02, .45, (2., 8., 1.)),           # cuadro 35: empieza a armar
        (26.6 + 36 / 30, 27., (-.32, .02, 1.80), (-12., -9.), 1.15, .50, (12., 12., 8.)),         # cuadro 37: arriba del todo
        (GO2, -54., (-.31, -.14, 1.66), (11., 8.), .89, .36, (-4., 10., -9.)),             # «llega»: el bandazo
        (26.6 + 45 / 30, 10., (-.33, -.10, 1.76), (-5., -3.), 1.07, .48, (6., 9., 4.)),            # rebota hacia arriba
        (28.20, -10., (-.34, -.09, 1.72), (-1., -1.), 1.02, .45, (3., 8., 1.)),
        (28.30, -12., (-.34, -.09, 1.72), (-1., -1.), 1.02, .45, (3., 8., 1.))]
    def en_curva(s):
        i = max(k for k in range(len(claves)) if k == 0 or claves[k][0] <= s); a = claves[i]; b = claves[min(i + 1, len(claves) - 1)]
        x = 0. if a is b else min(max((s - a[0]) / (b[0] - a[0]), 0), 1); x = fg.CURVAS["entra" if i in (1, 8) else "suave"](x)
        return [np.array(a[k], float) * (1 - x) + np.array(b[k], float) * x for k in range(1, 7)]
    def ondea(s):
        th, m, inc, es, cad, cab = en_curva(s); r_ = math.radians(float(th))
        g.base["mD"] = tuple(m); g.base["hD"] = (0., -1., 0.); g.base["pD"] = (math.cos(r_), 0., math.sin(r_)); g.base["dD"] = (1., 1., 0.)
        g.base["incl"] = tuple(inc); g.base["estira"] = float(es); g.base["cadera"] = float(cad); g.base["cab"] = tuple(cab)
        g.base["mI"] = (.36, -.14, .72 + .55 * tramo(s, 26.60, 26.78) - .50 * tramo(s, 26.78, 26.90, "entra") + .50 * tramo(s, 27.16, 27.40, "rebote") + .12 * tramo(s, 27.60, 27.80) - .60 * tramo(s, 27.82, 27.94, "entra") + .45 * tramo(s, 28.00, 28.18, "rebote")); g.base["hI"] = (.4, -.2, .3); g.base["dI"] = (1., 1., 0.)
        q_ = 26.9 if s < GO2 else GO2 + .02
        g.base["gorro"] = (.14 * math.exp(-max(0., s - q_) * 9) * (s > q_ - .02), 0., 7. * math.exp(-max(0., s - q_) * 6) * math.sin((s - q_) * 30) * (s > q_))
    t.cada.append(ondea)
    tela = [o for o in ba.raiz.children if o.type == "MESH" and "asta" not in o.name]      # la tela ondea y restalla con el golpe
    for o in tela:
        o.data = o.data.copy(); o.shape_key_add(name="base")
        for nombre, fase_ in (("seno", 0.), ("coseno", math.pi / 2)):
            k = o.shape_key_add(name=nombre); k.slider_min = -2.; k.slider_max = 2.
            for i, v in enumerate(o.data.vertices):
                w = v.co.x / .69
                k.data[i].co = (v.co.x, v.co.y + .085 * w * math.sin(v.co.x * 9.5 + fase_), v.co.z + .045 * w * w * math.cos(v.co.x * 7 + fase_))
            for c_ in t.claves():
                s = t.seg(c_); fuerza = .75 + 1.1 * math.exp(-((s - 26.88) / .13) ** 2) + 1.1 * math.exp(-((s - GO2) / .13) ** 2)
                k.value = fuerza * (math.cos if nombre == "seno" else math.sin)(s * 21); k.keyframe_insert("value", frame=c_)

    # el bigotudo: se encoge, y con el banderazo pega el salto
    v = t.fig("vecino", 1.06, -8.15, giro=-12, pose="arriba", cara="ilusion", escala=1.19); zv = v.base["pos"][2]
    v.en(GO, .08, "sale", cara="grito").en(27.30, .10, "suave", cara="feliz")
    def salta(s):
        ag = tramo(s, 26.62, 26.82) * (1 - tramo(s, 26.86, 26.93, "sale")); h = s - 26.90
        vuelo = max(0., math.sin(min(h / .36, 1) * math.pi)) if h > 0 else 0.
        bote = max(0., math.sin((s - 27.34) * 11)) if s > 27.34 else 0.
        ag2 = tramo(s, GO2 - .20, GO2 - .06) * (1 - tramo(s, GO2 - .04, GO2 + .03, "sale")); v2 = math.sin(math.pi * min(max((s - GO2) / .28, 0), 1))
        sube = .34 * vuelo + .17 * bote * (1 - ag2) * (1 - v2) + .36 * v2; ag = max(ag, .8 * ag2)
        v.base["pos"] = (1.06, -8.15, zv + sube); v.base["cadera"] = .46 - .17 * ag; v.base["estira"] = 1.0 - .13 * ag + .12 * min(1, vuelo + bote)
        v.base["incl"] = (15. * ag - 7. * vuelo, 3. * math.sin(s * 7) * (s > 27.3))
        arriba = tramo(s, 26.85, 26.95, "rebote"); w = math.sin(s * 11 + 1)
        v.base["mI"] = tuple(np.array((.22, -.30, .72)) * (1 - arriba) + np.array((.34 + .05 * w, -.08, 1.49 + .07 * w)) * arriba)
        v.base["mD"] = tuple(np.array((-.22, -.30, .72)) * (1 - arriba) + np.array((-.34 + .05 * w, -.08, 1.49 - .07 * w)) * arriba)
        dd = (1., 1., 0.) if s < GO else (0., 0., 0.); v.base["dI"] = dd; v.base["dD"] = dd
        v.base["cab"] = (-10. + 8 * math.sin(s * 5) * (s > 27.3), -6. * ag + 9. * vuelo, -8. * ag + 6 * math.sin(s * 9))
        k_ = tramo(s, 27.38, 27.52, "rebote")                                                                              # aterrizado, se gira a la caravana y bombea los puños
        if k_ > 0:
            b_ = math.sin((s - 27.38) * 12.5)
            v.base["mI"] = tuple(np.array(v.base["mI"]) * (1 - k_) + np.array((.42, -.22, 1.20 + .32 * b_)) * k_); v.base["mD"] = tuple(np.array(v.base["mD"]) * (1 - k_) + np.array((-.42, -.22, 1.20 - .32 * b_)) * k_)
            v.base["dI"] = v.base["dD"] = (1., 1., 0.); v.base["hI"] = (.2, -.3, 1.); v.base["hD"] = (-.2, -.3, 1.)
            v.base["torsion"] = 16. * k_ * math.sin((s - 27.38) * 7); v.base["incl"] = (6. * k_ * abs(b_), 8. * k_ * b_)
    t.cada.append(salta)


@plano("21", 28.20, 30.05, clima="manana", lugar="gran premio", tipo="medio", camara="travelling",
       que="La afición de tres pueblos, apretada en unas gradas, salta y grita con los brazos en alto al borde de la carretera")
def p21(t):
    t.luz(az=215, al=36, giro=60)
    X, Y, G = 5.15, -2.35, 302; cg, sg = math.cos(math.radians(G)), math.sin(math.radians(G)); z = suelo(X, Y)
    def aqui_(u, d, h=0.):                                             # u: a lo ancho de la grada; d: hacia el fondo
        return (X + u * cg - d * sg, Y + u * sg + d * cg, z + h)
    t.camara([(28.2, aqui_(.02, -6.5, 1.58), aqui_(0, -.05, 1.53), 100.), (28.46, aqui_(.02, -6.45, 1.58), aqui_(0, -.05, 1.54), 106., 0, "sale"), (28.76, aqui_(0, -6.9, 1.86), aqui_(0, 0, 1.70), 85., 0, "entra"),
              (29.42, aqui_(0, -8.20, 1.33), aqui_(0, 0, 1.80), 57.5, 0, "sale"), (30.05, aqui_(0, -8.02, 1.34), aqui_(0, 0, 1.80), 57.8)], apertura=4.5, golpes=[(28.84, .045)])
    for c_ in t.claves():                                              # abre con el fondo suave (manda el bigotudo) y cierra al descubrir la grada
        t.cam.data.dof.aperture_fstop = .7 + 4.3 * tramo(t.seg(c_), 28.50, 29.25); t.cam.data.dof.keyframe_insert("aperture_fstop", frame=c_)
    t.mundo(arbol=False, evitar=[(X + .7, Y + .4, 2.2)])
    base, sube, fondo = .34, .82, .72
    grada(filas=3, ancho=3.5, fondo=fondo, sube=sube).poner(X, Y, z + base - .14, math.radians(G))
    ne = uti.esmalte("pro_lona_negra", "#15120F", .55); bl = uti.esmalte("pro_lona", "#FFFDF4", .55)
    tonos = [uti.esmalte(f"pro_pueblo{i}", k_, .4) for i, k_ in enumerate(("#C4161C", "#1F8A45", "#1D62A8"))] + [uti.esmalte("pro_oro", "#FFC52E", .25)]

    fl, pon = _pieza("pro_faldon")                                     # faldón de fiesta en los dos escalones: nada de paredes lisas
    medio = lambda rad: [(rad * math.cos(a), rad * math.sin(a)) for a in np.linspace(math.pi, 2 * math.pi, 14)]
    for k in (1, 2):
        y_, z_ = fondo * (k - .5) - .045, base - .14 + .14 + sube * k - .03
        for i in range(10):
            x_ = (i - 4.5) * .35
            for j, (rad, m_) in enumerate(((.172, bl), (.118, tonos[(i % 3)]), (.052, tonos[3]))):
                pon(f"m{k}_{i}_{j}", uti.prisma([(x_ + a, z_ + b) for a, b in medio(rad)], y_ - .006 * (j + 1), y_ - .006 * j), m_)
    fl.location = aqui_(0, 0); fl.rotation_euler = (0, 0, math.radians(G))

    es_, pon = _pieza("pro_huellas")                                  # que se lean los escalones: canto que vuela, filo claro arriba y sombra debajo
    filo = mat.pbr("pro_filo", "#FFF6D8", rugosidad=.8, emision="#FFF6D8", fuerza=.25)
    for k in range(3):
        y_, z_ = fondo * (k - .5), base + sube * k
        pon(f"h{k}", uti.biselar(*uti.caja((3.60, .15, .10), (0, y_ - .075, z_ - .05)), .012), uti.madera())
        pon(f"l{k}", uti.caja((3.60, .012, .028), (0, y_ - .155, z_ - .012)), filo)
        pon(f"s{k}", uti.caja((3.50, .008, .17), (0, y_ - .006, z_ - .185)), mat.pbr(f"pro_sombra_h{k % 2}", ("#8A7F72", "#5E0D0B")[k % 2], rugosidad=1.0))
    es_.location = aqui_(0, 0); es_.rotation_euler = (0, 0, math.radians(G))

    r_, pon = _pieza("pro_pueblos")                                    # la valla dice de dónde vienen: tres pueblos, tres colores
    for i, n_ in enumerate(("VILLA SOL", "EL PINAR", "LAGUNA")):
        x_ = .70 * (i - 1)
        pon(f"v{i}", uti.biselar(*uti.prisma(uti.rect_redondo(.68, .41, .045, x_, .322), -.03, .03), .008), tonos[i])
        pon(f"n{i}", uti.texto(n_, .185, .012, ancho=.60, centro=(x_, -.03, .322)), bl)
        for j in (-1, 1):                                              # dos estacas por rótulo: van clavados, no flotan
            pon(f"e{i}_{j > 0}", uti.cilindro((x_ + .22 * j, .02, -.02), (x_ + .22 * j, .02, .16), .022, 8), uti.madera(), True)
    r_.location = aqui_(-.12, -.58); r_.rotation_euler = (0, 0, math.radians(G))

    da, pon = _pieza("pro_meta")                                      # la meta a cuadros, mate: sin reflejos que repitan los rótulos al revés
    nm = mat.pbr("pro_meta_negra", "#1A1714", rugosidad=1.0); bm = mat.pbr("pro_meta_blanca", "#EDE8DA", rugosidad=1.0)
    for i in range(16):
        for j in range(2):
            pon(f"q{i}_{j}", uti.caja((.24, .24, .01), ((i - 7.5) * .24, (j - .5) * .24, 0)), (nm, bm)[(i + j) % 2])
    da.location = aqui_(0, -1.45, .075); da.rotation_euler = (0, 0, math.radians(G))
    su = np.random.RandomState(5)                                      # confeti ya caído entre los rótulos y la carretera
    cf, pon = _pieza("pro_caido")
    for i in range(130):
        u_, d_, a_ = su.uniform(-1.6, 1.6), su.uniform(-2.6, -.75), su.uniform(0, 3.14)
        x_, y_, _ = aqui_(u_, d_)
        if abs(d_ + 1.45) < .27: continue
        ca, sa = .045 * math.cos(a_), .045 * math.sin(a_)
        pon(f"c{i}", ([(x_ - ca, y_ - sa, z + .085), (x_ + sa * .55, y_ - ca * .55, z + .085), (x_ + ca, y_ + sa, z + .085), (x_ - sa * .55, y_ + ca * .55, z + .085)], [(0, 1, 2, 3)]), tonos[i % 4])

    def banderin(nombre, d, hz, comba, semi=1.63, n=14):              # guirnalda de banderines entre dos palos, detrás de la grada
        g_, pon = _pieza(nombre)
        cur = lambda x: hz - comba * (1 - (x / semi) ** 2)
        xs = np.linspace(-semi, semi, n + 1)
        for i in range(n):
            a, b = xs[i], xs[i + 1]
            pon(f"c{i}", uti.cilindro((a, 0, cur(a)), (b, 0, cur(b)), .012, 6), ne)
            m = (a + b) / 2
            pon(f"f{i}", uti.prisma([(a + .02, cur(a) - .005), (b - .02, cur(b) - .005), (m, cur(m) - .27)], -.006, .006), tonos[(i + len(nombre)) % 4])
        for x in (-semi, semi):
            pon(f"p{x > 0}", uti.cilindro((x, 0, 0), (x, 0, hz + .06), .035, 10), uti.madera(), True)
            pon(f"o{x > 0}", uti.bolita(.07, (x, 0, hz + .10), 14), tonos[3], True)
        g_.location = aqui_(0, d); g_.rotation_euler = (0, 0, math.radians(G))
    banderin("pro_guirnalda_a", 2.05, 4.42, .30)

    def banderola(i):                                                  # banderín de mano del color de su pueblo
        g_, pon = _pieza(f"pro_banderola{i}")
        pon("asta", uti.cilindro((0, 0, -.14), (0, 0, .62), .014, 8), uti.madera(), True)
        q = 1 if i == 0 else -1                                        # la tela siempre hacia fuera: no tapa la cara del de atrás
        pon("tela", uti.prisma([(.01 * q, .60), (.01 * q, .36), (.20 * q, .48)][::q], -.008, .008), tonos[i])
        return bib.Pieza(f"pro_banderola{i}", g_, [g_, *g_.children])

    # un vecino más en el sitio de la señora del moño: se confundía con la abuela que va corriendo
    fg.REPARTO["hincha"] = {**fg.REPARTO["joven"], "manga": "#EDB11F", "puno": "#C48A12", "pierna": "#3E5C86", "gorro": "tupe"}      # sudadera amarilla: su color no lo lleva nadie
    fg.SOMBREROS["p21_tupe_n"] = lambda f: fg._casquete(f, "pelo", "#231C1A", .58, -.30, 1.05) + fg._pelo_bola(f, "tupe", "#231C1A", [(-.22, -.66, .80, .34, .32, .24), (.12, -.72, .86, .38, .34, .27), (.42, -.58, .82, .28, .28, .22)])
    fg.SOMBREROS["p21_melena_r"] = lambda f: fg._melena(f, "#E9B93C")
    fg.REPARTO["p21_rojo"] = {**fg.REPARTO["vecino"], "manga": "#F6D9CF", "puno": "#C4161C"}                                     # Villa Sol: rayas rojas
    fg.REPARTO["p21_azul"] = {**fg.REPARTO["conductor"], "manga": "#1D62A8", "puno": "#FFF4E2", "gorro": "p21_tupe_n"}            # Laguna: flores sobre azul, pelo negro
    fg.REPARTO["p21_verde"] = {**fg.REPARTO["joven"], "manga": "#2E9E57", "puno": "#1F8A45", "gorro": "p21_melena_r", "pestanas": True, "ancho": .92}   # El Pinar: sudadera verde, rubia
    fg.SOMBREROS["p21_melena_n"] = lambda f: fg._melena(f, "#2A1E1B")
    fg.REPARTO["p21_ella"] = {**fg.REPARTO["joven"], "manga": "#8A45B8", "puno": "#6C3294", "pierna": "#2F4266", "gorro": "p21_melena_n", "pestanas": True, "ancho": .92}
    TINTE = {"p21_ella": (.30, 1.05), "p21_rojo": (.89, 1.0), "p21_azul": (.62, .95), "p21_verde": (.83, 1.0)}
    # (tipo, u, fila, cara, papel)
    gente = [("vecina", -.73, 0, "feliz", "bandera"), ("mecanico", .0, 0, "ilusion", "boca"), ("p21_ella", .80, 0, "sonrie", "tapa"),
             ("p21_rojo", -.97, 1, "feliz", "palmas"), ("obrera", -.38, 1, "feliz", "punitos"), ("p21_azul", .34, 1, "ilusion", "abraza"), ("hincha", .99, 1, "sonrie", "abrazada"),
             ("joven", -.66, 2, "duda", "tarde"), ("p21_verde", .02, 2, "asombro", "salta"), ("obrero", .76, 2, "feliz", "puno")]
    PASA = 28.84                                                       # el coche cruza por delante

    def rampa(s, a, b, curva="suave"):
        return tramo(s, a, b, curva)

    def mirada(s):                                                     # lo oyen venir por la izquierda y lo siguen hasta la derecha
        return -rampa(s, 28.56, 28.70, "sale") + 2 * rampa(s, 28.76, 28.96) - rampa(s, 29.10, 29.30)

    ARRIBA = dict(mI=(.39, -.08, 1.52), mD=(-.39, -.08, 1.52), hI=(.25, 0., 1.), hD=(-.25, 0., 1.), pI=(0., -1., 0.), pD=(0., -1., 0.), dI=(0., 0., 0.), dD=(0., 0., 0.))
    BOCA = dict(mI=(.178, -.36, 1.015), mD=(-.178, -.36, 1.015), hI=(-.3, -.3, .9), hD=(.3, -.3, .9), pI=(-.8, .5, 0.), pD=(.8, .5, 0.), dI=(.15, 0., 0.), dD=(.15, 0., 0.))

    def mezcla(p, q, k):
        return {c_: tuple(np.array(p[c_], float) * (1 - k) + np.array(q[c_], float) * k) if c_ in q else p[c_] for c_ in p}

    for i, (tipo, u, k, cara, papel) in enumerate(gente):
        alza = .10 if (k == 1 and u < -.9) else .08 if (k == 2 and abs(u) < .1) else .36 if (k == 2 and u < 0) else 0.
        x, y, zz = aqui_(u, k * fondo, base + sube * k + alza)
        f = t.fig(tipo, x, y, giro=G + 2 - 5 * u, cara=cara, z=zz)
        if tipo == "hincha":                                          # la tela de la sudadera, girada a amarillo en una copia del material
            for h_ in [h_ for o_ in (f.z.o, f.c.o) for h_ in o_.material_slots if h_.material and h_.material.name.startswith("fig_ropa_sudadera")]:
                q_ = h_.material.copy(); q_.name = "pro_ropa_amarilla"; n_, l_ = q_.node_tree.nodes, q_.node_tree.links
                for tx in [o_ for o_ in n_ if o_.type == "TEX_IMAGE"]:
                    hs = n_.new("ShaderNodeHueSaturation"); hs.inputs["Hue"].default_value = .62; hs.inputs["Value"].default_value = 1.25
                    for enlace in list(tx.outputs["Color"].links):
                        l_.new(hs.outputs["Color"], enlace.to_socket)
                    l_.new(tx.outputs["Color"], hs.inputs["Color"])
                h_.material = q_
        if tipo in TINTE:                                             # misma tela, otro color: la textura girada de tono en una copia
            for h_ in [h_ for o_ in (f.z.o, f.c.o) for h_ in o_.material_slots if h_.material and h_.material.name.startswith("fig_ropa_")]:
                q_ = h_.material.copy(); q_.name = "pro_ropa_" + tipo; n_, l_ = q_.node_tree.nodes, q_.node_tree.links
                for tx in [o_ for o_ in n_ if o_.type == "TEX_IMAGE"]:
                    hs = n_.new("ShaderNodeHueSaturation"); hs.inputs["Hue"].default_value = TINTE[tipo][0]; hs.inputs["Value"].default_value = TINTE[tipo][1]
                    for enlace in list(tx.outputs["Color"].links):
                        l_.new(hs.outputs["Color"], enlace.to_socket)
                    l_.new(tx.outputs["Color"], hs.inputs["Color"])
                h_.material = q_
        piso_ = base + sube * k                                       # sombra de contacto en la huella y en su canto; encoge con el salto
        if alza:
            g_, pon = _pieza(f"pro_cajon{i}"); pon("c", uti.biselar(*uti.caja((.46, .42, alza), (0, 0, alza / 2)), .012), uti.madera()); g_.location = aqui_(u, k * fondo, piso_); g_.rotation_euler = (0, 0, math.radians(G))
        so, pon = _pieza(f"pro_contacto{i}")
        ov = lambda rx, rz: [(rx * math.cos(a_), rz * math.sin(a_)) for a_ in np.linspace(0, 2 * math.pi, 20)[:-1]]
        osc = mat.pbr("pro_contacto", "#2A140C", rugosidad=1.0)
        pon("canto", uti.prisma(ov(.23, .040), -.004, .004), osc)
        pon("huella", ([(.23 * math.cos(a_), .523 + .13 * math.sin(a_), .04 + alza) for a_ in np.linspace(0, 2 * math.pi, 20)[:-1]], [tuple(range(19))]), osc)
        so.location = aqui_(u, fondo * (k - .5) - .163, piso_ - .038); so.rotation_euler = (0, 0, math.radians(G))
        ola = 28.72 + (u + 1.0) * .25 + .03 * k                       # la primera sacudida al pasar el coche
        T2 = 29.66 + (u + 1.0) * .13 + .004 * k                        # la ola final, después del salto: de izquierda a derecha
        if papel == "bandera":
            f.en(28.62, .08, cara="ilusion")
        elif papel == "boca":
            f.en(28.40, .09, "sale", cara="grito").en(28.66, .08, cara="ilusion")
        elif papel == "tapa":
            f.en(28.78, .07, "sale", cara="susto")
        elif papel != "tarde":
            f.en(28.72, .08, cara="grito" if papel == "abraza" else "boquiabierto" if papel == "abrazada" else ("asombro", "ilusion")[i % 2 == 1])
        pueblo = 0 if u < -.35 else 2 if u > .35 else 1
        FIN = ("feliz", "grito", "feliz", "grito", "feliz", "feliz", "asombro", "grito", "grito", "feliz")     # ninguna igual que la de al lado
        f.en(28.90 + .04 * pueblo + .015 * (i % 3), .06, "sale", cara=FIN[i])
        if papel in ("boca", "tarde"):
            f.parpadea = False
        if i == 3:                                                    # la gorra del calvo, en la mano desde el principio
            go, pon = _pieza("pro_gorra_mano")
            V_c, F_c = uti.bolita(.155, (0, 0, 0), 20); V_c = np.array(V_c); V_c[:, 1] = np.maximum(V_c[:, 1], 0.) * .92 + .055
            pon("copa", (V_c, F_c), tonos[0], True)
            pon("visera", uti.bolita(.115, (0, .062, .15), 16, (1., .17, 1.05)), tonos[0], True)
            pon("banda", uti.bolita(.158, (0, .062, 0), 20, (1., .13, 1.)), bl, True)
            pon("boton", uti.bolita(.028, (0, .20, 0), 10), bl, True)
            f.agarra(go, "D", None)
        f.parpadea = False                                           # un parpadeo en pleno grito parece aburrimiento
        base0 = {c_: (tuple(v_) if isinstance(v_, (tuple, list)) else v_) for c_, v_ in f.base.items()}

        def vive(s, pueblo=pueblo, so=so, f=f, x=x, y=y, zz=zz, u=u, k=k, i=i, papel=papel, ola=ola, base0=base0, T2=T2):
            P = {c_: base0[c_] for c_ in ("mI", "mD", "hI", "hD", "pI", "pD", "dI", "dD", "cI", "cD")}
            w = math.sin(s * 10.5 + i * 1.7); w2 = math.sin(s * 13.0 + i * 2.3)
            dy = .018 * abs(w); es = 1.0 + .02 * w; inc = [0., 0.]; cab = [0., 3., 4. * math.sin(s * 5 + i)]; ojos = [0., 0.]; dx = 0.; cabO = [0., 0., 0.]
            h = s - ola
            prep = math.sin(math.pi * min(max((h + .12) / .12, 0), 1))
            sube_ = rampa(h, 0., .09, "sale") * (1 - rampa(h, .25, .40))
            d_ = .035 * (u + 1.0) + .011 * (i % 3)                     # cada cabeza llega con su retraso
            gz = mirada(s - d_)
            ALTO = ARRIBA if k else dict(ARRIBA, mI=(.47, -.08, 1.36), mD=(-.47, -.08, 1.36), hI=(.55, 0., .83), hD=(-.55, 0., .83))

            if papel == "bandera":
                P.update(mI=(.27, -.20, .78 + .10 * w), mD=(-.26 + .03 * w, -.14, 1.00 + .10 * w2), hI=(-.3, -.3, .9), hD=(-.2, -1., .1), pD=(.9, 0., .35 * w), dI=(1., 1., 0.), dD=(1., 1., 0.))
            elif papel == "boca":
                aire = rampa(s, 28.2, 28.36) * (1 - rampa(s, 28.38, 28.46, "entra")); grito = rampa(s, 28.40, 28.48, "rebote") * (1 - rampa(s, 28.62, 28.74))
                P.update(BOCA)
                P["mI"] = (.178 + .07 * aire, -.36 + .05 * aire, 1.015 - .15 * aire); P["mD"] = (-.178 - .07 * aire, -.36 + .05 * aire, 1.015 - .15 * aire)
                es += .09 * aire - .05 * grito; inc[0] += -11 * aire + 8 * grito; cab[1] += 8 * aire + 11 * grito; dy += .02 * grito * abs(math.sin(s * 30))
                P["mI"] = (P["mI"][0] + .022 * grito, P["mI"][1] - .02 * grito, P["mI"][2] - .03 * grito); P["mD"] = (P["mD"][0] - .022 * grito, P["mD"][1] - .02 * grito, P["mD"][2] - .03 * grito)
                baja = min(1., abs(mirada(s - d_)) * 1.6)                    # mientras sigue el coche baja la bocina: la boca se ve
                P = mezcla(P, dict(mI=(.24, -.24, .83), mD=(-.24, -.24, .83)), baja)
                otra = rampa(s, 29.66, 29.80, "rebote")                      # y vuelve a gritar, asomado hacia el coche que se fue
                inc[0] += 3 * otra; inc[1] += 7 * otra; cab[0] += 6 * otra; cab[1] += 12 * otra
            elif papel == "tapa":
                P.update(mI=(.17, -.24, .80 + .06 * max(0., w2)), mD=(-.17, -.24, .80 + .06 * max(0., w2)), hI=(-.5, -.3, .8), hD=(.5, -.3, .8), pI=(-1., 0., 0.), pD=(1., 0., 0.), dI=(.05, 0., 0.), dD=(.05, 0., 0.))
                if s < 28.76:
                    sep = .075 * abs(math.sin(s * 16)); P["mI"] = (.05 + sep, -.30, .86); P["mD"] = (-.05 - sep, -.30, .86)
                tapa = rampa(s, 28.76, 28.88, "rebote") * (1 - rampa(s, 28.99, 29.08))
                TAPA = dict(mI=(.46, -.20, 1.10), mD=(-.46, -.20, 1.10), hI=(.3, 0., 1.), hD=(-.3, 0., 1.), pI=(0., -1., 0.), pD=(0., -1., 0.), dI=(0., 0., 0.), dD=(0., 0., 0.))
                P = mezcla(P, TAPA, tapa)
                baja_ = rampa(s, 29.00, 29.10) * (1 - rampa(s, 29.12, 29.18))
                P = mezcla(P, dict(mI=(.43, -.22, .93), mD=(-.43, -.22, .93), hI=(.8, -.3, .35), hD=(-.8, -.3, .35)), baja_)
                sube2 = rampa(s, 29.14, 29.27, "rebote"); P = mezcla(P, ALTO, sube2)
                agacha = math.sin(math.pi * min(max((s - 29.02) / .15, 0), 1)); salto = math.sin(math.pi * min(max((s - 29.16) / .30, 0), 1))
                es += -.10 * tapa - .12 * agacha + .10 * salto; inc[0] += -5 * tapa + 8 * agacha - 6 * salto; cab[2] += 9 * tapa; cab[1] += 6 * tapa - 7 * agacha + 11 * sube2
                dy += .24 * salto - .07 * agacha
                gz *= .25; prep = sube_ = 0.
            elif papel == "tarde":
                llega = rampa(s, 28.62, 28.94)
                dy += -.85 * (1 - llega); es += .08 * math.sin(math.pi * rampa(s, 28.66, 29.00, "lineal"))
                P.update(mI=(.26, -.10, .55), mD=(-.24, -.10, .55), hI=(0., 0., -1.), hD=(0., 0., -1.), dI=(.35, .2, 0.), dD=(.35, .2, 0.))
                gz = 0.; prep = sube_ = 0.
            elif papel == "punitos":
                P.update(mI=(.24, -.24, .82 + .08 * w), mD=(-.24, -.24, .82 - .08 * w), hI=(-.3, -.3, .9), hD=(.3, -.3, .9), dI=(1., 1., 0.), dD=(1., 1., 0.))
            elif papel in ("abraza", "abrazada"):
                P.update(mI=(.25, -.24, .80 + .08 * w), mD=(-.25, -.24, .80 + .08 * w2), hI=(-.5, -.3, .8), hD=(.5, -.3, .8), dI=(.3, 0., 0.), dD=(.3, 0., 0.))
            elif papel == "palmas":
                palm = .11 * abs(math.sin(s * 15 + i))
                P.update(mI=(.035 + palm, -.36, .90), mD=(-.035 - palm, -.36, .90), hI=(-.3, -.5, .8), hD=(.3, -.5, .8), pI=(-1., 0., 0.), pD=(1., 0., 0.), dI=(0., 0., 0.), dD=(0., 0., 0.))
            elif papel == "salta":
                P.update(mI=(.30, -.20, .86 + .09 * w), mD=(-.30, -.20, .86 - .09 * w), hI=(0., -.3, 1.), hD=(0., -.3, 1.), dI=(1., 1., 0.), dD=(1., 1., 0.))
            elif papel == "puno":
                P.update(mI=(.23, -.12, .62), hI=(-.5, -.5, -.4), dI=(1., 1., 0.), mD=(-.34, -.20, 1.02 + .12 * w), hD=(-.2, -.3, 1.), dD=(1., 1., 0.))

            if sube_ > 0 or prep > 0:                                      # el paso de la ola: se encoge, salta con todo y cae
                arriba = dict(ALTO)
                if papel == "bandera": arriba.update(hD=(-.2, -1., .1), pD=(.9, 0., 0.), dD=(1., 1., 0.), mD=(-.28, -.10, 1.42))
                P = mezcla(P, arriba, sube_)
                dy += .25 * sube_ - .07 * prep * (1 - sube_); es += .11 * sube_ - .12 * prep * (1 - sube_); cab[1] += 8 * sube_ - 6 * prep

            G_ = rampa(s, 28.90, 29.03)
            if G_ > 0:                                                  # cada uno su gesto, y la ola de saltos pueblo por pueblo
                def bulto(a_, d_t):
                    h_ = (s - a_) / d_t
                    return math.sin(math.pi * h_) if 0 < h_ < 1 else 0.
                p_ = pueblo
                bom = math.sin(2 * math.pi * 3.2 * (s - 29.0) + i * 1.9)
                hop = .15 * bulto(28.95 + .11 * p_, .24) + .30 * bulto(29.27 + .11 * p_, .30) + .17 * bulto(29.66 + .08 * p_, .24)
                ag = min(1., bulto(28.89 + .11 * p_, .09) * .7 + bulto(29.19 + .11 * p_, .11) + bulto(29.55 + .11 * p_, .11) * .8)
                V_ = dict(ALTO, mI=(ALTO["mI"][0] + .03 * bom, ALTO["mI"][1], ALTO["mI"][2] + .05 * bom), mD=(ALTO["mD"][0] + .03 * bom, ALTO["mD"][1], ALTO["mD"][2] - .05 * bom))
                puno1 = dict(mI=(.33 + .03 * bom, -.12, 1.50 + .10 * bom), hI=(.2, 0., 1.), pI=(-1., 0., 0.), dI=(1., 1., 0.),
                             mD=(-.23, -.20, .70), hD=(.5, -.5, -.4), pD=(.6, .6, 0.), dD=(1., 1., 0.))
                if i == 1:     cima = dict(mI=(.37, -.20, 1.14 + .09 * bom), mD=(-.37, -.20, 1.14 - .09 * bom), hI=(-.1, 0., 1.), hD=(.1, 0., 1.), pI=(-1., 0., 0.), pD=(1., 0., 0.), dI=(1., 1., 0.), dD=(1., 1., 0.))     # dos punos
                elif i == 2:   cima = dict(V_, dI=(0., 0., 0.), dD=(0., 0., 0.))     # los dos brazos arriba, riendo
                elif i == 4:   cima = puno1
                elif i == 3:   cima = dict(mD=(-.27 + .10 * bom, -.14, 1.54), hD=(-.1 + .5 * bom, 0., 1.), pD=(0., -1., 0.), dD=(.75, .5, 0.),
                                           mI=(.24, -.28, .86 + .05 * bom), hI=(-.3, -.3, .9), pI=(-1., 0., 0.), dI=(1., 1., 0.))     # el calvo agita su gorra
                elif i == 5:   cima = dict(mI=(.27, -.26, .80 + .05 * bom), hI=(-.3, -.3, .9), pI=(-1., 0., 0.), dI=(1., 1., 0.),
                                           mD=(-.37, -.10, 1.44 + .07 * bom), hD=(-.3, 0., 1.), pD=(0., -1., 0.), dD=(1., 1., 0.))     # un puño al cielo y el otro doblado junto a su pecho: no cruza a nadie
                elif i == 6:   cima = dict(mI=(.34 + .11 * bom, -.10, 1.46), hI=(.2 + .4 * bom, 0., 1.), pI=(0., -1., 0.), dI=(0., 0., 0.),
                                           mD=(-.20, -.26, .74), hD=(.4, -.4, .6), pD=(1., 0., 0.), dD=(.3, 0., 0.))     # saluda con una mano
                elif i == 8:   cima = dict(BOCA, mI=(.19 + .015 * bom, -.37, 1.02), mD=(-.19 - .015 * bom, -.37, 1.02))     # bocina
                elif i == 9:   cima = dict(V_, dI=(1., 1., 0.), dD=(1., 1., 0.))
                else:          cima = V_
                carga = .45 * bulto(29.19 + .11 * p_, .13)              # recogen los brazos antes del salto grande
                RECOGE = dict(mI=(.27, -.24, .86), mD=(-.27, -.24, .86))
                P = mezcla(mezcla(P, cima, G_), RECOGE, carga)
                j_ = .022 * (i % 3)                                     # al agacharse bajan los brazos, al saltar suben: cada vecino a destiempo
                baja_b = min(1., bulto(29.13 + .11 * p_ + j_, .20) + bulto(29.50 + .11 * p_ + j_, .20) + bulto(29.84 + .06 * p_ + j_, .20)) * G_
                for c_, lad_ in (("mI", 1), ("mD", -1)):
                    m_ = P[c_]
                    if m_[2] > 1.05:
                        P[c_] = (m_[0] + lad_ * .03 * baja_b, m_[1] - .12 * baja_b, m_[2] - .75 * (m_[2] - .78) * baja_b)
                dy = dy * (1 - G_) + G_ * (hop - .06 * ag)
                es = es * (1 - G_) + G_ * (.99 + .30 * hop - .09 * ag + .012 * bom)
                inc[0] = inc[0] * (1 - G_) + G_ * (6. * ag - 14. * hop); inc[1] = inc[1] * (1 - G_) + G_ * (3. if i == 5 else -5. if i == 6 else 3. * bom)
                cab[0] *= 1 - G_; cab[1] = cab[1] * (1 - G_) + G_ * (5. + 22. * hop - 5. * ag)
                cab[2] = cab[2] * (1 - G_) + G_ * ((-9., 6., 8., -7., 5., 10., -9., -5., 6., -8.)[i] + 3. * bom)
                ojos[0] *= 1 - G_; gz *= 1 - .75 * G_; prep = sube_ = 0.

            cab[0] += 44 * gz; ojos[0] += .85 * gz; cab[2] += 7 * gz
            if papel == "tarde": f.visible = s > 28.62                             # antes de asomar no existe: no se cuela un ojo entre las filas
            for c_, v_ in P.items(): f.base[c_] = v_
            k_so = 1 - .45 * min(max(dy / .30, 0.), 1.)
            so.scale = (k_so, 1., k_so); so.keyframe_insert("scale", frame=t.c(s))
            f.base["pos"] = (x + dx * cg, y + dx * sg, zz + dy); f.base["estira"] = es; f.base["incl"] = tuple(inc); f.base["cab"] = tuple(cab); f.base["mira"] = tuple(np.clip(ojos, -1, 1)); f.base["cabO"] = tuple(cabO)
            if f.sombrero:                                                      # la ráfaga del coche les levanta el gorro
                q = s - (PASA + d_); aire = math.exp(-q * 9) * math.sin(q * 21) if 0 < q < .4 else 0.
                f.base["gorro"] = (.13 * max(aire, 0.) + .05 * max(0., sube_ - .5), 0., 16. * aire)
        t.cada.append(vive)

    az = np.random.RandomState(21)                                     # confeti: detrás de la gente, y por delante solo sobre las cabezas
    for i in range(150):
        g_, pon = _pieza(f"pro_confeti{i}")
        pon("p", uti.prisma(uti.rect_redondo(.075, .042, .008, 0, 0), -.002, .002), tonos[i % 4])
        alto = i % 3 == 0
        u0, d0, h0 = az.uniform(-1.6, 1.6), (az.uniform(-.4, .9) if alto else az.uniform(1.75, 2.7)), az.uniform(.4, 5.0)
        v_, w_, p_ = az.uniform(.45, .8), az.uniform(3, 8), az.uniform(0, 6)
        def cae(s, u0=u0, d0=d0, h0=h0, v_=v_, w_=w_, p_=p_, alto=alto):
            h = s - 28.2
            zc = 3.75 + (h0 - v_ * h) % 1.5 if alto else (h0 - v_ * h) % 4.9
            rafaga = max(0., s - PASA) ; emp = (1 - math.exp(-5 * rafaga)) * math.exp(-2.2 * rafaga)
            return dict(location=aqui_(u0 + .08 * math.sin(h * 3 + p_) + .7 * emp, d0, zc + .25 * emp), rotation_euler=(h * w_ + p_, h * w_ * .7 + p_, p_ + h * 2))
        t.anima(g_, cae)

    c = Coche(t, "sedan")                                              # el coche cruza rozando la grada de izquierda a derecha
    def pasa(s): return (2.0, -4.32 - 33. * (s - PASA), -.27, 180., .4 * math.sin(s * 41), .3 * math.sin(s * 33))
    c.f = pasa; c.hornear(); pinta(c, "rafaga", tono=.10, sat=1.8, luz=1.45); c.sube("joven", "grito", escala=.86)


# ─────────────────────────────────────────────── 10. Entonces, una noche, el sheriff va a arrancar el radar con sus propias manos.
def noche(fig, calida, canto):
    """Luz de noche dibujada en el material (la misma en 23, 24, 26 y 27): cálida del radar por delante, relleno azul y canto frío."""
    def pintado(m):
        q = m.copy(); q.name = m.name + "_noche"; n, l = q.node_tree.nodes, q.node_tree.links; e = n["propia"]
        def nodo(tipo, **kw):
            o = n.new(tipo)
            for k, v in kw.items(): setattr(o, k, v)
            return o
        def escalon(x, a, b):
            o = nodo("ShaderNodeMapRange", interpolation_type="SMOOTHSTEP"); l.new(x, o.inputs[0]); o.inputs[1].default_value = a; o.inputs[2].default_value = b; return o.outputs[0]
        def por(a, b): return cuenta(q.node_tree, "MULTIPLY", a, b)
        def punto(v):
            o = nodo("ShaderNodeVectorMath", operation="DOT_PRODUCT"); l.new(geo.outputs["Normal"], o.inputs[0]); o.inputs[1].default_value = Vector(v).normalized(); return o.outputs["Value"]
        piel = m.name.startswith(("fig_piel", "fig_diente"))
        geo = nodo("ShaderNodeNewGeometry")
        mz = nodo("ShaderNodeMix", data_type="RGBA"); l.new(escalon(punto(calida), -.45 if piel else -.25, .72), mz.inputs[0])
        mz.inputs[6].default_value = (.40, .50, .86, 1.) if piel else (.46, .50, .82, 1.)
        mz.inputs[7].default_value = (1.30, .84, .44, 1.) if piel else (1.16, .90, .62, 1.)
        col = e.inputs[0].links[0].from_socket
        mu = nodo("ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY"); mu.inputs[0].default_value = 1.; mu.clamp_result = False
        l.new(col, mu.inputs[6]); l.new(mz.outputs[2], mu.inputs[7]); l.new(mu.outputs[2], e.inputs[0])
        e["luz"] = .90 if piel else 1.08; e.inputs[1].default_value = e["luz"] * fg.NIVEL[0]
        for o in list(n):
            if o.type == "MIX_SHADER" and o.inputs[1].links and o.inputs[1].links[0].from_node.type == "BSDF_DIFFUSE": o.inputs[0].default_value = .05 if piel else .14
        lw = nodo("ShaderNodeLayerWeight"); lw.inputs[0].default_value = .5
        luna = nodo("ShaderNodeEmission"); luna.inputs[0].default_value = (.12, .45, 1., 1.)
        l.new(por(por(escalon(lw.outputs["Facing"], .56, .80), escalon(punto(canto), .10, .60)), 1.3), luna.inputs[1])
        sal = n["Material Output"].inputs["Surface"]; suma = nodo("ShaderNodeAddShader"); l.new(sal.links[0].from_socket, suma.inputs[0]); l.new(luna.outputs[0], suma.inputs[1]); l.new(suma.outputs[0], sal)
        return q
    propios = {}
    for o in [fig.z.o, fig.c.o, *fig.sombrero]:
        for h in o.material_slots:
            m = h.material
            if not m or not m.use_nodes or "propia" not in m.node_tree.nodes or m.name.startswith(("tinta", "fig_ojo", "fig_pupila", "fig_iris")) or not m.node_tree.nodes["propia"].inputs[0].links: continue
            if m.name not in propios: propios[m.name] = pintado(m)
            h.material = propios[m.name]


def manazas(fig, k=1.42):
    """Manos grandes como las del plano 25: tres dedos separados y pulgar."""
    def mano(s, W_, f, p, gg, dd, tr):
        rizo = max(0., min(1., dd[0]))
        C = W_ + f * .040 * k
        pv = p if s == "I" else -p
        fi = np.linspace(-math.pi / 2 + .001, math.pi / 2 - .001, 11)
        for m_, e in ((fig.z, 0.), (fig.h, .0095 * tr)):
            m_.pon_anillos("palma" + s, C + np.outer(np.sin(fi) * (.052 * k + e), f), np.outer(np.cos(fi) * (.050 * k + e), gg), np.outer(np.cos(fi) * (.030 * k + e), pv))
        fig.manos[s] = (C + p * .026 * k, f, p, gg)
        for j, (lado, ang, Ld) in enumerate(((.031, .50, .080), (.0, .0, .090), (-.031, -.50, .078))):
            b = C + f * .030 * k + gg * lado * k
            dirv = fg._u(f * math.cos(ang * (1 - rizo)) + gg * math.sin(ang * (1 - rizo))); q, pts, a = b, [b], .08 + rizo * .55
            for _ in range(4):
                q = q + (dirv * math.cos(a) + p * math.sin(a)) * Ld * k / 4; pts.append(q); a += rizo * .72
            fig._tubo(f"dedo{s}{j}", np.array(pts), np.array((.0185, .018, .0172, .0165, .0150)) * k, .0090 * tr)
        b = C - f * .010 * k + gg * .040 * k
        v = fg._u(gg * (.85 - .45 * rizo) + f * (.40 + .3 * rizo) + p * (.20 + .7 * rizo)); v2 = fg._u(f * .8 + p * (.3 + .6 * rizo) - gg * .6 * rizo)
        pts = np.array((b, b + v * .024 * k, b + v * .044 * k, b + v * .044 * k + v2 * .020 * k, b + v * .044 * k + v2 * .036 * k))
        fig._tubo(f"dedo{s}3", pts, np.array((.022, .021, .0195, .018, .0165)) * k, .0090 * tr)
    fig._mano = mano


@plano("22", 30.05, 31.65, clima="noche", lugar="radar de noche", tipo="general", camara="fija",
       que="Carretera vacía de noche con el radar encendido al fondo; el sheriff entra de espaldas en primer término, camino del aparato")
def p22(t):
    t.luz(az=30, al=34, giro=6)
    T0, T1 = 29.99, 31.22                                    # tres pisotones: 30,40 · 30,81 · 31,22
    A, B = (4.80, -6.95), (4.75, -5.05)
    ys = lambda s: A[1] + (B[1] - A[1]) * min(max((s - T0) / (T1 - T0), 0.), 1.)
    cy = lambda s: -9.30 + 1.42 * tramo(s, 30.05, 31.35)                # travelling suave: empieza en la carretera sola y lo acaba alcanzando
    dx = lambda s: .30 * tramo(s, 30.66, 30.96) * (1 - tramo(s, 31.36, 31.60))     # del 29 al 41 la mirada va un poco más a la derecha: ni el sombrero ni la mano tocan el borde
    t.camara([(30.05, lambda s: (3.62, cy(s), .80), lambda s: (5.55 + dx(s), cy(s) + 8.0, 1.36), 35),
              (31.05, lambda s: (3.62, cy(s), .82), lambda s: (5.56 + dx(s), cy(s) + 8.0, 1.36), 35.5),
              (31.65, lambda s: (3.62, cy(s), .84), lambda s: (6.02 + dx(s), cy(s) + 8.0, 1.33), 35)],
             apertura=4., foco=lambda s: (4.80, ys(s), 1.2), golpes=[(30.40, .022), (30.81, .028), (31.22, .045)])
    t.mundo(arbol=False, evitar=[(RX, RY, .4)], pisada=[(4.5, -6.6, 1.5), (4.5, -5.0, 1.3)])
    for nm in ("brizna_verde", "brizna_lima"):      # hierba de atardecer-noche, igual del 22 al 27 (corte continuo)
        m = bpy.data.materials.get(nm)
        if m:
            for nodo in m.node_tree.nodes:
                if nodo.type == "VALTORGB":
                    for e in nodo.color_ramp.elements:
                        c_ = e.color; e.color = (c_[0] * .72, c_[1] * .63, c_[2] * 1.25 + .006, 1.)
    r = radar(t); marca(t, r, [(0, 0)]); luz_radar(t, fuerza=110)
    g = t.fig("sheriff", A[0], A[1], giro=180, z=suelo(4.80, -6.0), cara="furia", cI=(1., .2, .5), cD=(-1., .2, .5), dI=(1., 1., 0.), dD=(1., 1., 0.))
    g.parpadea = False
    manazas(g)
    z0 = suelo(4.80, -6.0)
    g.camina(T0, T1, (A[0], A[1], z0), (B[0], B[1], z0), 3, .24, False)
    # hombros subidos, codos fuera y puños que bombean a contratiempo de los pies
    def brazos(k):
        return dict(mI=(.37, -.16 if k > 0 else .14, .70 if k > 0 else .62), mD=(-.37, -.16 if k < 0 else .14, .70 if k < 0 else .62),
                    hI=(-.2, -.5, -.85), hD=(.2, -.5, -.85))
    g.pon(**brazos(1), incl=(9., 4.), cab=(0., -9., 0.), estira=.97)
    for i, p in enumerate((30.40, 30.81)):
        k = -1 if i == 0 else 1
        g.en(p - .02, .26, "suave", **brazos(k), incl=(9., 5. * k), torsion=9. * k)
    for p, inc in ((30.40, 5.), (30.81, -5.)):
        g.en(p - .10, .06, "suave", estira=1.05, incl=(5., inc * .4))
        g.en(p - .035, .05, "sale", estira=.83, cadera=.40, incl=(17., inc)).en(p + .03, .16, "muelle", estira=.97, cadera=.46, incl=(9., inc))
        g.en(p - .07, .075, "sale", gorro=(.09, 8. if inc > 0 else -8., 0.)).en(p + .08, .14, "suave", gorro=(0., 0., 0.))
    g.golpe(31.22, .8)
    # a media marcha ladea la cabeza y enseña el perfil con los dientes apretados, y vuelve a clavar los ojos en el aparato
    g.en(30.45, .07, "suave", cab=(-10., -12., 2.), torsion=-2.)
    g.en(30.52, .06, "entra", cab=(40., -17., -7.), torsion=8., mira=(-.25, .0)).en(30.58, .08, "sale", cab=(109., -5., -3.), torsion=12., mira=(-.35, .05))
    g.en(30.66, .14, "suave", cab=(103., -2., -2.)).en(30.81, .06, "sale", cab=(106., -10., -5.)).en(30.87, .08, "suave", cab=(103., -3., -2.))
    g.en(30.96, .07, "suave", cab=(94., -12., -4.), torsion=8., mira=(-.3, 0.)).en(31.03, .08, "suave", cab=(98., -8., 0.), torsion=4.)
    # se planta: pies abiertos donde los dejó el último paso
    paso = math.hypot(B[0] - A[0], B[1] - A[1]) / 3
    # gira de perfil repartido en siete cuadros: primero la cabeza, luego el pecho, después la cadera, y el pie de fuera se planta
    g.en(31.11, .13, "suave", cab=(82., 0., 0.), gorro=(.02, 0., 0.)).en(31.24, .19, "suave", cab=(36., 2., -3.), mira=(0., 0.))
    g.en(31.15, .10, "suave", torsion=16.).en(31.27, .16, "suave", torsion=0.)
    g.en(31.17, .20, "suave", giro=255.).en(31.37, .09, "suave", giro=250.)
    g.en(31.16, .08, "suave", incl=(9., -4.), estira=.93, cadera=.42).en(31.25, .14, "rebote", incl=(-7., 0.), estira=1.07, cadera=.49)
    g.en(31.19, .13, "suave", mI=(.36, -.04, .60), mD=(-.34, .10, .68), cI=(1., .5, -.2), cD=(-1., .5, -.2), hI=(-.2, -.6, -.7), hD=(.1, .1, -1.))
    # amenaza al radar con el puño: anticipa abajo, lo sube en dos cuadros y lo sostiene a la altura del mentón, lejos de la pantalla; la cara, a tres cuartos
    g.en(31.31, .11, "suave", mI=(.43, .02, .66), hI=(-.2, -.6, -.5), mD=(-.38, .04, .66))
    g.en(31.37, .09, "suave", incl=(9., 0.), estira=.96, cab=(44., 2., 0.), gorro=(.02, 0., 0.))
    g.en(31.43, .07, "sale", mI=(.50, -.31, .85), cI=(1., .1, -.8), hI=(0., -.6, .8), pI=(-1., 0., 0.))
    g.en(31.46, .07, "sale", incl=(3., 0.), estira=1.03, cab=(56., -5., 5.), gorro=(.035, 0., 0.))
    g.en(31.38, .08, "sale", ba=.50, bw=.36, ojoE=1.10)
    g.en(31.493, .035, "suave", mI=(.52, -.36, .92), cab=(56., -2., 6.)).en(31.528, .033, "suave", mI=(.45, -.22, .76), cab=(56., -9., 3.), estira=.99).en(31.562, .033, "suave", mI=(.53, -.37, .91), cab=(56., -3., 6.), estira=1.035).en(31.598, .033, "suave", mI=(.46, -.25, .79), cab=(56., -7., 4.), estira=1.0)
    # entra por la derecha (los primeros ocho cuadros son la carretera sola) y al girar se apoya en el pie que acaba de plantar
    entra = lambda s: 1.25 * (1 - tramo(s, 30.08, 30.64, "sale")) - .13 * tramo(s, 30.34, 30.62) + .11 * tramo(s, 30.74, 30.98) + .11 * tramo(s, 30.38, 30.52) * (1 - tramo(s, 30.70, 30.92))      # asoma en el cuadro 4 y desde el 17 entra entero
    pivote = lambda s: tramo(s, 31.19, 31.40)
    g.padre = lambda s: Matrix.Translation((entra(s) + .13 * pivote(s), .285 * pivote(s), 0.))
    g.en(30.0, .0001, "corte", giro=214.).en(30.38, .40, "suave", giro=183.)
    pie_mundo = lambda s, lado: g.raiz(s) @ Vector((lado * .095, -paso * .5, 0.))
    fija_D = pie_mundo(T1, -1); ida_I = g.raiz(T1) @ Vector((.15, paso * .5, 0.))
    def pies(s):
        if s < T1: return
        k = tramo(s, T1 - .02, 31.38)
        inv = Matrix.Rotation(-math.radians(g.valor("giro", s)), 4, "Z"); o = g.raiz(s).translation
        llega_I = Vector((4.57, -4.80, fija_D.z))
        wI = ida_I.lerp(llega_I, k); alto = .16 * math.sin(math.pi * k)
        lI = inv @ (wI - o); lD = inv @ (fija_D - o)
        g.base["fI"] = (lI.x, lI.y, alto); g.base["fD"] = (lD.x, lD.y, 0.)
        g.base["puntaI"] = 18. * math.sin(math.pi * k)
        g.base["aI"] = 8. + 6 * k; g.base["aD"] = -8. - 22 * k * (1 - k)
    t.cada.append(pies)
    noche(g, (-.55, .80, .25), (1., -.25, .35))
    # canto ámbar del aparato dibujado en el contorno izquierdo: se ve de espaldas que la luz le da de frente
    def canto_ambar(fig):
        hechos = set()
        for o in [fig.z.o, fig.c.o, *fig.sombrero]:
            for h in o.material_slots:
                m = h.material
                if not m or not m.name.endswith("_noche") or m.name in hechos: continue
                hechos.add(m.name); n, l = m.node_tree.nodes, m.node_tree.links
                a = de_canto(m.node_tree, .42, .66)
                b = mira_hacia(m.node_tree, (-.75, .55, .30), .0, .55)
                k = n.new("ShaderNodeMath"); k.operation = "MULTIPLY"; l.new(a.outputs[0], k.inputs[0]); l.new(b.outputs[0], k.inputs[1])
                k2 = n.new("ShaderNodeMath"); k2.operation = "MULTIPLY"; l.new(k.outputs[0], k2.inputs[0]); k2.inputs[1].default_value = 1.5
                e = n.new("ShaderNodeEmission"); e.inputs[0].default_value = mat._color("#FF9A10"); l.new(k2.outputs[0], e.inputs[1])
                sal = n["Material Output"].inputs["Surface"]; suma = n.new("ShaderNodeAddShader"); l.new(sal.links[0].from_socket, suma.inputs[0]); l.new(e.outputs[0], suma.inputs[1]); l.new(suma.outputs[0], sal)
    canto_ambar(g)
    # sin charcos (parecían un error de imagen): grava suelta en el arcén y, en cada pisada, piedrecitas con canto ámbar y polvo bajo
    ch, pon = _pieza("pro_grava22")
    def canto(nombre, base, borde, fuerza, alfa=1.):
        m = mat.pbr(nombre, base, rugosidad=.45)
        n, l = m.node_tree.nodes, m.node_tree.links
        bs = next(q for q in n if q.type == "BSDF_PRINCIPLED")
        lw = n.new("ShaderNodeLayerWeight"); lw.inputs[0].default_value = .5
        mr = n.new("ShaderNodeMapRange"); mr.interpolation_type = "SMOOTHSTEP"; l.new(lw.outputs["Facing"], mr.inputs[0])
        mr.inputs[1].default_value = .50; mr.inputs[2].default_value = .92; mr.inputs[4].default_value = fuerza
        bs.inputs["Emission Color"].default_value = mat._color(borde); l.new(mr.outputs[0], bs.inputs["Emission Strength"])
        bs.inputs["Alpha"].default_value = alfa
        return m
    suelta = [canto("pro_grava22_a", "#4A3A3A", "#FF9A10", .55), canto("pro_grava22_b", "#7A6664", "#FFB040", .2), canto("pro_grava22_c", "#2E2B38", "#7FB4FF", .3)]
    vuela = [canto("pro_piedra22_a", "#4A2C18", "#FFA018", 2.4), canto("pro_piedra22_b", "#8A5424", "#FFC050", 1.8, .9)]
    rng = random.Random(22)
    for j in range(120):
        x = rng.uniform(3.55, 5.35); y = rng.uniform(-7.4, -2.2); rr = rng.uniform(.008, .022) * (1.6 if j % 17 == 0 else 1.)
        o = pon(f"s{j}", uti.bolita(rr, (0, 0, 0), 7, (1.4, 1., .65)), suelta[j % 3], False)
        o.location = (x, y, suelo(x, y) + rr * .35); o.rotation_euler = (rng.uniform(-.3, .3), rng.uniform(-.3, .3), rng.uniform(0, 6.28))
    pisadas = ((30.40, -1), (30.81, 1), (31.22, -1))
    for i, (p, lado) in enumerate(pisadas):
        q = pie_mundo(p, lado); x, y = q.x, q.y
        z = suelo(x, y) + .004
        t0 = p - .05
        for j in range(18):
            a = math.tau * j / 18 + rng.uniform(-.2, .2); v = rng.uniform(.35, .85); vz = rng.uniform(.8, 1.7); rr = rng.uniform(.012, .018) if j % 3 == 0 else rng.uniform(.006, .011)
            o = pon(f"g{i}_{j}", uti.bolita(rr, (0, 0, 0), 5, (1.4, 1., .75)), vuela[j % 2], False); o.visible_shadow = False
            def salta(s, t0=t0, x=x, y=y, z=z, a=a, v=v, vz=vz):
                h = s - t0
                if h < 0 or h > .40: return dict(location=(x, y, z - .3), scale=(1e-4,) * 3)
                P = Vector((x + math.cos(a) * (.13 + v * h), y + math.sin(a) * (.10 + v * h), max(z, z + .05 + vz * h - 4.2 * h * h)))
                k = 1 - .9 * tramo(h, .26, .40)
                return dict(location=P, rotation_euler=(a * 2 + 9 * h, a + 7 * h, a), scale=(k, k, k))
            t.anima(o, salta)
        # nube baja y clara de polvo: copos blandos que se abren a ras de suelo y se deshacen
        hm, hn, hl = mat.nuevo(f"pro_polvo22_{i}")
        if hn is not None:
            hn.remove(hn["Principled BSDF"])
            lw = hn.new("ShaderNodeLayerWeight"); lw.inputs[0].default_value = .5
            mr = hn.new("ShaderNodeMapRange"); mr.interpolation_type = "SMOOTHSTEP"; hl.new(lw.outputs["Facing"], mr.inputs[0])
            mr.inputs[1].default_value = .05; mr.inputs[2].default_value = .80; mr.inputs[3].default_value = 1.; mr.inputs[4].default_value = 0.
            op_ = hn.new("ShaderNodeMath"); op_.operation = "MULTIPLY"; op_.name = "op"; hl.new(mr.outputs[0], op_.inputs[0]); op_.inputs[1].default_value = .5
            em = hn.new("ShaderNodeEmission"); em.inputs[0].default_value = mat._color("#B49694"); em.inputs[1].default_value = .62
            tp = hn.new("ShaderNodeBsdfTransparent"); mx = hn.new("ShaderNodeMixShader"); hl.new(op_.outputs[0], mx.inputs[0])
            hl.new(tp.outputs[0], mx.inputs[1]); hl.new(em.outputs[0], mx.inputs[2]); hl.new(mx.outputs[0], hn["Material Output"].inputs["Surface"])
        for j in range(14):
            a = math.tau * j / 14 + rng.uniform(-.25, .25); rr = rng.uniform(.030, .072); v = rng.uniform(.14, .34); alt = rng.uniform(0., .06)
            o = pon(f"n{i}_{j}", uti.bolita(rr, (0, 0, 0), 14, (1.1, 1., .95)), hm, True); o.visible_shadow = False
            def nube(s, p=p, x=x, y=y, z=z, a=a, v=v, rr=rr, alt=alt):
                h = s - p
                if h < -.015 or h > .46: return dict(location=(x, y, z - .4), scale=(1e-4,) * 3)
                av = 1 - math.exp(-max(h, 0.) * 9.)
                k = .45 + .85 * av
                return dict(location=(x + math.cos(a) * (.07 + v * av), y + math.sin(a) * (.05 + v * .7 * av), z + rr * .45 + alt * av + .16 * max(h, 0.)), scale=(k, k, k))
            t.anima(o, nube)
        nd = hm.node_tree.nodes.get("op")
        if nd:
            t.cada.append(lambda s, nd=nd, p=p: setattr(nd.inputs[1], "default_value", .46 * (1 - tramo(s, p + .10, p + .45))))
    # el ámbar del panel se estira en el asfalto mojado
    for i, (x_, y_, vat, ancho) in enumerate(((3.05, -1.6, 4.5, .30), (2.35, -2.6, 1.6, .16), (3.95, -3.4, .8, .12))):
        l = luz_area(f"charco{i}", (x_, y_, .55), (3.6, -8.5, .60), ancho, vat, AMBAR); l.data.shape = "RECTANGLE"; l.data.size_y = .9; l.visible_camera = l.visible_diffuse = False
    luz_area("luna", (-3, 4, 7), (4.4, -6, 1.0), 2.5, 260, "#9FC4FF").visible_camera = False
    b = luz_area("luna_suelo", (1.8, -9.6, 3.4), (4.6, -5.4, .2), 2.0, 120, "#9FC4FF"); b.visible_camera = b.visible_glossy = False


@plano("23", 31.65, 33.10, clima="noche", lugar="radar de noche", tipo="medio", camara="dolly",
       que="El sheriff camina derecho hacia la cámara con cara de furia, iluminado por el ámbar del radar")
def p23(t):
    t.luz(az=20, al=30, giro=180)
    T0, T1 = 31.29, 33.45                                  # seis zancadas de .36 s: pisa en 31,65 · 32,01 · 32,37 · 32,73 · 33,09
    y = lambda s: -5.2 + (s - T0) / (T1 - T0) * 2.9
    d = lambda s: 2.40 - .30 * tramo(s, 31.65, 32.50) - .44 * tramo(s, 32.50, 33.05)      # arranca ya cerca (el 22 es el trayecto) y acaba en su CARA
    pisa = (31.65, 32.01, 32.37, 32.73, 33.09)
    t.camara([(31.65, lambda s: (3.90, y(s) + d(s), .64), lambda s: (4.25, y(s), 1.02), 39), (32.45, lambda s: (3.96, y(s) + d(s), .74), lambda s: (4.25, y(s), 1.07), 40.5),
              (32.74, lambda s: (4.01, y(s) + d(s), .84), lambda s: (4.25, y(s), 1.15), 40, -2.5, "sale"), (33.10, lambda s: (4.03, y(s) + d(s), .92), lambda s: (4.25, y(s), 1.20), 40.5, -3)],
             golpes=[(p, .036 if p == 32.73 else .024) for p in pisa], apertura=2.8)
    t.mundo(arbol=False, evitar=[(RX, RY, .4)], pisada=[(4.3, -4, 2)])
    for nm in ("brizna_verde", "brizna_lima"):      # hierba de atardecer-noche, igual del 22 al 27 (corte continuo)
        m = bpy.data.materials.get(nm)
        if m:
            for nodo in m.node_tree.nodes:
                if nodo.type == "VALTORGB":
                    for e in nodo.color_ramp.elements:
                        c_ = e.color; e.color = (c_[0] * .72, c_[1] * .63, c_[2] * 1.25 + .006, 1.)
    r = radar(t); marca(t, r, [(0, 0)]); luz_radar(t, fuerza=60)
    g = t.fig("sheriff", 4.25, -5.2, giro=180, cara="furia", cI=(1., .35, -.2), cD=(-1., .35, -.2), dI=(1., 1., 0.), dD=(1., 1., 0.))
    g.camina(T0, T1, (4.25, -5.2), (4.25, -2.3), 6, .21, False); g.parpadea = False
    manazas(g)
    # zancadas de ofendido: codos fuera, puños que bombean a contratiempo, hombros que se vuelcan de un lado a otro
    def brazada(k):      # k = +1 puño izquierdo delante, -1 el derecho
        return dict(mI=(.33, -.27 if k > 0 else .10, .74 if k > 0 else .60), mD=(-.33, -.27 if k < 0 else .10, .74 if k < 0 else .60),
                    hI=(-.25, -.8 if k > 0 else 0., -.55 if k > 0 else -1.), hD=(.25, -.8 if k < 0 else 0., -.55 if k < 0 else -1.))
    g.pon(**brazada(1), incl=(10., 6.), cab=(0., -5., -5.), mira=(0., .15))
    for i, p in enumerate((31.65, 32.01)):
        k = -1 if i % 2 == 0 else 1
        g.en(p + .08, .24, "suave", **brazada(k), incl=(10., 6. * k), cab=(5. * k, -5., -5. * k), torsion=10. * k)
    g.pon(gorro=(.045, 0., 0.))
    for i, p in enumerate((31.65, 32.01, 32.37)):     # cada pisada lo aplasta y le hace botar el sombrero, que vuelve a quedar levantado: ojos y estrella limpios
        g.en(p, .07, "sale", estira=.915).en(p + .07, .45, "muelle", estira=1.0)
        g.en(p + .02, .10, "sale", gorro=(.095, 3., 3. if i % 2 else -3.)).en(p + .14, .22, "muelle", gorro=(.045, 0., 0.))
    # «arrancar»: echa los puños atrás junto a las caderas, sacando pecho… y da el tirón hacia arriba con la cuarta pisada
    g.en(32.37, .15, "anticipa", mI=(.34, -.10, .56), mD=(-.34, -.10, .56), cI=(1., .3, .1), cD=(-1., .3, .1), hI=(-.2, -.8, -.5), hD=(.2, -.8, -.5),
         pI=(-1., 0., 0.), pD=(1., 0., 0.), dI=(1., 1., 0.), dD=(1., 1., 0.), incl=(13., 0.), torsion=0., cab=(0., 6., 0.), cadera=.40, gorro=(.12, -5., 0.), mira=(0., .35))
    g.en(32.555, .07, "entra", estira=.90)
    g.en(32.56, .10, "lineal", mI=(.41, -.33, .65), mD=(-.41, -.33, .65), hI=(-.3, -1., 0.), hD=(.3, -1., 0.), pI=(-.6, .2, -.6), pD=(.6, .2, -.6),
         incl=(5., 0.), cab=(0., 4., 0.), cadera=.43, estira=.97, ba=.45, bw=.31, mira=(0., .15))
    g.en(32.66, .125, "lineal", mI=(.38, -.32, .94), mD=(-.38, -.32, .94), cI=(1., .15, -.6), cD=(-1., .15, -.6), hI=(-.35, -.55, .75), hD=(.35, -.55, .75),
         pI=(0., .3, -1.), pD=(0., .3, -1.), incl=(-6., 0.), cab=(0., 1., 0.), cadera=.47, estira=1.10, ba=.62, bw=.34, mira=(0., 0.), ojoE=1.08)
    g.en(32.785, .045, "suave", mI=(.36, -.30, .90), mD=(-.36, -.30, .90))
    g.en(32.665, .08, "sale", gorro=(.11, -4., 0.))
    g.en(32.75, .06, "entra", estira=.90, gorro=(.045, -2., 0.)).en(32.81, .26, "muelle", estira=1.0, gorro=(.05, 0., 0.))
    g.en(32.83, .11, "suave", incl=(8., 0.), cab=(-7., -3., -7.), mI=(.34, -.30, .78), mD=(-.24, -.24, 1.03), cD=(-1., .1, -.5), hD=(.3, -.3, .9), tiembla=1.6)
    # y le planta el puño al aparato (a la cámara): se le echa encima
    g.en(32.95, .09, "rebote", mD=(-.22, -.46, .84), hD=(.15, -.8, .65), pD=(1., 0., 0.), mI=(.36, -.06, .66), incl=(15., 0.), torsion=-7., cab=(3., -4., 6.), ojoE=1.20, ba=.74, bw=.38, gorro=(.10, 4., -5.))
    g.en(33.04, .07, "suave", mD=(-.24, -.43, .81), incl=(12., 0.))
    noche(g, (.62, .72, .12), (-1., -.3, .3))
    # el ámbar del aparato le entra de lado y crece con cada zancada: cara, pecho y puños se encienden al acercarse
    def ambar_lado(fig):
        hechos = []
        for o in [fig.z.o, fig.c.o, *fig.sombrero]:
            for h in o.material_slots:
                m = h.material
                if not m or not m.name.endswith("_noche") or m in hechos: continue
                hechos.append(m)
        mandos = []
        for m in hechos:
            n, l = m.node_tree.nodes, m.node_tree.links
            geo = n.new("ShaderNodeNewGeometry"); d_ = n.new("ShaderNodeVectorMath"); d_.operation = "DOT_PRODUCT"; l.new(geo.outputs["Normal"], d_.inputs[0]); d_.inputs[1].default_value = Vector((.92, .28, .18)).normalized()
            b = n.new("ShaderNodeMapRange"); b.interpolation_type = "SMOOTHSTEP"; l.new(d_.outputs["Value"], b.inputs[0]); b.inputs[1].default_value = -.25; b.inputs[2].default_value = .92
            k = n.new("ShaderNodeMath"); k.operation = "MULTIPLY"; l.new(b.outputs[0], k.inputs[0])
            e = n.new("ShaderNodeEmission")
            sal = n["Material Output"].inputs["Surface"]
            if m.name.startswith(("fig_piel", "fig_diente")):      # la piel es blanca: sumando no se tiñe, hay que mezclar hacia el ámbar
                e.inputs[0].default_value = mat._color("#FF9A30"); e.inputs[1].default_value = 1.05
                suma = n.new("ShaderNodeMixShader"); l.new(k.outputs[0], suma.inputs[0]); l.new(sal.links[0].from_socket, suma.inputs[1]); l.new(e.outputs[0], suma.inputs[2]); tope = .66
            else:      # ámbar por el color de la prenda: lo negro se queda negro
                col = n["propia"].inputs[0].links[0].from_socket
                q = n.new("ShaderNodeMix"); q.data_type = "RGBA"; q.blend_type = "MULTIPLY"; q.inputs[0].default_value = 1.; q.clamp_result = False
                l.new(col, q.inputs[6]); q.inputs[7].default_value = (1.9, .62, .04, 1.); l.new(q.outputs[2], e.inputs[0]); l.new(k.outputs[0], e.inputs[1])
                suma = n.new("ShaderNodeAddShader"); l.new(sal.links[0].from_socket, suma.inputs[0]); l.new(e.outputs[0], suma.inputs[1]); tope = .85
            l.new(suma.outputs[0], sal)
            mandos.append((k.inputs[1], tope))
        for f in t.claves():
            s_ = t.seg(f); u = .12 + .88 * tramo(s_, 31.65, 33.0) + .25 * (math.exp(-(s_ - 32.66) * 7) if s_ >= 32.66 else 0.)
            for ent, tope in mandos:
                ent.default_value = tope * u; ent.keyframe_insert("default_value", frame=f)
    ambar_lado(g)
    la = luz_area("ambar_lado", (6.3, -1.4, 1.3), (4.3, -3.6, .7), 1.2, 60, AMBAR); la.visible_camera = la.visible_glossy = False
    for f in t.claves():
        la.data.energy = 25 + 150 * tramo(t.seg(f), 31.65, 33.0); la.data.keyframe_insert("energy", frame=f)
    # vapor a presión pegado a las orejas: un chorro continuo que nace fino en la oreja y se abre hacia arriba, más fuerte en cada pisada
    raiz = fx._anclar("fx_vapor23", t.cabeza(g), t.cam); rng = fx.random.Random(23)
    mv = fx._mat_bocanada("#D8E2FF", .97, relleno=.50)
    N, VIDA = 14, 11.0
    chorro = [(lado, k, fx._nueva_bocanada("fx_vapor23_b", mv, raiz, rng), [rng.random() for _ in range(4)]) for lado in (-1, 1) for k in range(N)]
    ini = t.c(31.78)
    def humea(f):
        for lado, k, o, q in chorro:
            edad = (f - ini - k * VIDA / N) % VIDA; nacio = f - ini - edad
            if nacio < 0: fx._ocultar(o); continue
            u = edad / VIDA; av = 1 - (1 - u) ** 1.7
            fuerza = .80 + .34 * max(0., math.cos((t.seg(nacio + ini) - 32.01) / .36 * math.tau)) + (.35 if 32.70 <= t.seg(nacio + ini) < 32.95 else 0.)
            fz = min(fuerza, 1.18); tope_ = tramo(f and t.seg(f), 32.45, 32.95)      # en el primer plano el humo sale a tope
            pos = (lado * (.262 + .145 * av * fz), -.045 + .18 * av * av * fz + (q[0] - .5) * .04 * u, .02 + .09 * av * tope_)
            fx._poner_bocanada(o, pos, (.016 + .047 * av) * (.8 + .4 * q[1]) * fz * (1 + .32 * tope_), 1 - fx._suave(.55, 1, u), fx._suave(.45, 1, u), .65 + .35 * q[2], (q[1] * 6, q[2] * 6, q[3] * 6))
            o.visible_shadow = False
    fx._registrar(humea)
    for nm, fin, k_ in (("fig_ojo", "#FFE600", 1.20), ("fig_iris_rojo", "#E00000", .92), ("fig_iris_amarillo", "#FF5A00", .92)):      # ojos encendidos: el blanco se vuelve brasa
        m = bpy.data.materials.get(nm)
        if m:
            ent = m.node_tree.nodes["propia"].inputs[1]; base_ = ent.default_value
            col = next(n_ for n_ in m.node_tree.nodes if n_.type == "RGB").outputs[0]; c0 = Vector(col.default_value[:3]); c1 = Vector(mat._color(fin)[:3])
            for f in t.claves():
                u_ = tramo(t.seg(f), 32.45, 32.95)
                col.default_value = (*c0.lerp(c1, u_), 1.); col.keyframe_insert("default_value", frame=f)
                ent.default_value = base_ * (1 + (k_ - 1) * u_ * (1 + .25 * math.sin(t.seg(f) * 21))); ent.keyframe_insert("default_value", frame=f)
    # charcos bajo cada pisada (los mismos del 22) y agua que salta
    ch, pon = _pieza("pro_charco")
    agua = mat.pbr("pro_charco_agua", "#0B2238", rugosidad=.015, emision="#1B4D78", fuerza=.22)
    orilla = mat.pbr("pro_charco_orilla", "#3A5C7A", rugosidad=.08)
    onda_m = mat.pbr("pro_charco_onda", "#9FD0F5", rugosidad=.3, emision="#6FB4F0", fuerza=.32)
    gota_m = mat.pbr("pro_charco_gota", "#CDEBFF", rugosidad=.2, emision="#9FD4FF", fuerza=.75)
    gota_a = mat.pbr("pro_charco_gota_a", "#FFD9A0", rugosidad=.2, emision="#FFB23A", fuerza=1.0)
    rng2 = random.Random(23)
    paso = 2.9 / 6
    for i, p_ in enumerate(pisa[:4]):
        lado = -1 if i % 2 == 0 else 1
        x, y_ = 4.25 - lado * .10, y(p_) + paso * .5 - .03
        z = suelo(x, y_) + .012
        n = 48; bordes = [(math.cos(a) * (.20 + .045 * math.sin(3 * a + i) + .025 * math.sin(7 * a + 2 * i)), math.sin(a) * (.17 + .04 * math.cos(2 * a + i) + .022 * math.sin(5 * a))) for a in (math.tau * k / n for k in range(n))]
        pon(f"c{i}", ([(x + bx_, y_ + by_, z) for bx_, by_ in bordes], [tuple(range(n))]), agua)
        pon(f"co{i}", ([(x + bx_ * 1.09, y_ + by_ * 1.09, z - .003) for bx_, by_ in bordes], [tuple(range(n))]), orilla)
        V, F = uti.tubo([(math.cos(math.tau * k / 24), math.sin(math.tau * k / 24), 0.) for k in range(24)], .028, 6, True, False)
        o = pon(f"o{i}", (V, F), onda_m, True); o.visible_shadow = False
        def onda(s, p_=p_, x=x, y_=y_, z=z):
            h = s - p_
            if h < 0 or h > .28: return dict(location=(x, y_, z - .3), scale=(1e-4,) * 3)
            k = .10 + .30 * tramo(h, 0., .28, "sale")
            return dict(location=(x, y_, z + .006), scale=(k, k * .8, k * .28 * (1 - tramo(h, .13, .28))))
        t.anima(o, onda)
        for j in range(20):
            a = math.tau * j / 20 + rng2.uniform(-.2, .2); v = rng2.uniform(.5, 1.15); vz = rng2.uniform(1.4, 3.0); rr = rng2.uniform(.012, .024) * (.62 if i == 3 else 1.)
            o = pon(f"g{i}_{j}", uti.bolita(rr, (0, 0, 0), 8, (1, 1, 1.9)), gota_a if j % 4 == 0 else gota_m, True); o.visible_shadow = False
            def salta(s, p_=p_, x=x, y_=y_, z=z, a=a, v=v, vz=vz):
                h = s - p_
                if h < 0 or h > .33: return dict(location=(x, y_, z - .3), scale=(1e-4,) * 3)
                vel = Vector((math.cos(a) * v, math.sin(a) * v, vz - 9. * h))
                P = Vector((x + math.cos(a) * (.09 + v * h), y_ + math.sin(a) * (.07 + v * h), max(z, z + .02 + vz * h - 4.5 * h * h)))
                k = 1 - .8 * tramo(h, .16, .33)
                return dict(location=P, rotation_euler=vel.to_track_quat("Z", "Y").to_euler(), scale=(k, k, k))
            t.anima(o, salta)


@plano("24", 33.10, 34.75, clima="noche", lugar="radar de noche", tipo="primer_plano", camara="mano",
       que="Con el radar encendido detrás, el sheriff se escupe en las manos, las frota y enseña sus dos manazas a la cámara con sonrisa de malo: lo va a arrancar")
def p24(t):
    t.luz(az=20, al=30, giro=180)
    t.camara([(33.10, (3.94, -.70, 1.03), (4.44, -2.5, 1.05), 34), (33.27, (3.94, -.78, 1.03), (4.45, -2.5, 1.04), 35), (33.50, (3.955, -.80, 1.03), (4.31, -2.5, 1.05), 34.6), (33.68, (3.965, -.74, 1.03), (4.275, -2.5, 1.07), 33.4),
              (33.82, (3.985, -.53, 1.03), (4.262, -2.5, 1.220), 28.3, 0, "suave"), (34.12, (3.99, -.57, 1.03), (4.265, -2.5, 1.210), 28.7, -1), (34.24, (4.01, -.55, 1.04), (4.29, -2.4, 1.09), 29.9, -3, "suave"), (34.75, (4.01, -.62, 1.03), (4.28, -2.4, 1.10), 30.3, -3.5)],
             apertura=3.5, foco=lambda s: (4.28, -2.45, 1.2), golpes=[(33.27, .010), (33.80, .022), (34.22, .05)])
    t.mundo(arbol=False, pisada=[(4.3, -2.6, 2)])
    for nm in ("brizna_verde", "brizna_lima"):      # hierba de atardecer-noche, igual del 22 al 27 (corte continuo)
        m = bpy.data.materials.get(nm)
        if m:
            for nodo in m.node_tree.nodes:
                if nodo.type == "VALTORGB":
                    for e in nodo.color_ramp.elements:
                        c_ = e.color; e.color = (c_[0] * .72, c_[1] * .63, c_[2] * 1.25 + .006, 1.)
    rd = radar(t, x=7.85, y=-11.86, giro=205.0, escala=3.1); rd.raiz.scale = (3.1, 3.1, 3.844); marca(t, rd, [(0, 0)])      # el aparato encendido detrás de él, clavado en la hierba: se ve qué va a arrancar
    z0 = suelo(4.28, -2.62)
    g = t.fig("sheriff", 4.28, -2.62, giro=146, z=z0, cara="enojo"); g.parpadea = False
    manazas(g)
    cuenco = dict(mI=(.135, -.36, .85), mD=(-.135, -.36, .85), cI=(1., .2, -.7), cD=(-1., .2, -.7), hI=(.05, -1., .12), hD=(-.05, -1., .12), pI=(0., -.15, 1.), pD=(0., -.15, 1.), dI=(.12, 0., 0.), dD=(.12, 0., 0.))
    g.pon(**cuenco, bo=1., bw=.07, ba=0., bc=0., cab=(8., 2., 0.), mira=(0., -.3))
    # 1) toma aire: mofletes llenos y cabeza atrás
    g.en(33.10, .13, "suave", incl=(-11., 0.), cab=(34., 7., -5.), estira=1.07, cadera=.50, lid=.30, lidA=.45, ojoE=1.02, pup=.75, bw=.055, bo=1., ba=.075, cejaA=.45, cejaH=-.04, mira=(-.3, .1))
    # 2) latigazo: la cabeza va adelante y sale el escupitajo
    g.en(33.235, .06, "entra", incl=(10., 0.), cab=(14., -5., 0.), estira=.95, cadera=.44, bw=.15, ba=.62, ojoE=1.0, pup=.8, lid=.42, lidA=.45, cejaH=-.08, cejaA=.45, mira=(0., -.5))
    g.en(33.36, .07, "suave", bw=.10, ba=.10, lid=.18, lidA=.30, cab=(10., -12., 0.), incl=(10., 0.))
    # 3) frota con todo el cuerpo: se abre a cámara para que se vean las dos palmas apretadas, una contra otra
    frota = lambda a: dict(mI=(.052, -.47, .755 + a), mD=(-.052, -.47, .755 - a), hI=(.03, -.45, .89), hD=(-.03, -.45, .89), pI=(-1., 0., 0.), pD=(1., 0., 0.), dI=(.34, 0., 0.), dD=(.34, 0., 0.))
    g.en(33.435, .08, "suave", **frota(.042), cara="codicia", giro=183., cab=(10., 0., 3.), incl=(11., 3.), torsion=4., estira=.96, mira=(0., 0.))
    for i, s in enumerate((33.52, 33.595)):
        d = -1 if i % 2 == 0 else 1
        g.en(s, .075, "suave", **frota(.042 * d), incl=(11., 3.5 * d), torsion=4. * d, estira=1.025 if d > 0 else .975, cab=(10., 0., 3. * d), gorro=(.03, 0., 0.))
    # 4) en «propias» las abre por primera vez: anticipa encogiéndose y enseña las dos palmas, con los dedos bien separados
    g.en(33.67, .075, "suave", mI=(.13, -.30, .76), mD=(-.13, -.30, .76), hI=(-.3, -.5, .8), hD=(.3, -.5, .8), dI=(.95, .8, 0.), dD=(.95, .8, 0.), giro=184., incl=(13., 0.), torsion=0., cadera=.39, estira=.90, cab=(4., -8., 0.), gorro=(.07, -4., 0.))
    g.en(33.745, .10, "rebote", mI=(.235, -.40, .900), mD=(-.235, -.40, .900), cI=(1., .2, -.6), cD=(-1., .2, -.6), hI=(.26, -.12, .95), hD=(-.26, -.12, .95), pI=(-.05, -1., 0.), pD=(.05, -1., 0.), dI=(0., 0., 0.), dD=(0., 0., 0.),
         cara="codicia", lid=.20, lidA=.46, cejaA=.56, cejaH=-.08, pup=.78, ojoE=1.12, giro=186., incl=(4., 0.), cadera=.45, estira=1.06, cab=(2., 3., 0.), mira=(0., 0.))
    g.en(33.75, .07, "sale", gorro=(.11, 5., 0.)).en(33.83, .08, "entra", gorro=(.03, 0., 0.)).en(33.85, .09, "suave", estira=1.0)
    #    y se las mira, primero una y luego la otra, moviendo los dedos
    g.en(33.95, .07, "suave", mira=(-.85, -.35), cab=(-11., 0., -5.), dD=(.45, 0., 0.)).en(34.01, .05, "suave", dD=(0., 0., 0.))
    g.en(34.02, .06, "suave", mira=(.85, -.35), cab=(11., 0., 5.), dI=(.45, 0., 0.))
    # 5) recoge (anticipación) y en «manos» las lanza hacia la cámara, con un paso adelante
    g.en(34.085, .085, "suave", mira=(0., 0.), mI=(.14, -.28, .80), mD=(-.14, -.28, .80), hI=(-.3, -.5, .8), hD=(.3, -.5, .8), dI=(.95, .8, 0.), dD=(.95, .8, 0.), cara="enojo",
         giro=186., incl=(15., 0.), torsion=0., cadera=.38, estira=.90, cab=(6., 6., 0.), gorro=(.09, -5., 0.))
    g.en(34.17, .10, "rebote", giro=188., pos=(4.25, -2.30, suelo(4.25, -2.30)), mI=(.208, -.46, .862), mD=(-.208, -.46, .862), cI=(1., .2, -.6), cD=(-1., .2, -.6),
         hI=(.30, -.25, .92), hD=(-.30, -.25, .92), pI=(-.05, -1., 0.), pD=(.05, -1., 0.), dI=(0., 0., 0.), dD=(0., 0., 0.), cara="furia", ojoE=1.20, incl=(11., 0.), cadera=.44, cab=(0., 3., 0.), gorro=(.06, 4., 0.))
    g.en(34.19, .07, "sale", estira=1.10, fD=(-.13, -.16, .15), puntaD=-18.).en(34.26, .06, "entra", fD=(-.13, -.13, 0.), puntaD=0.).en(34.27, .30, "muelle", estira=1.0, gorro=(0., 0., 0.))
    g.en(34.25, .1, "sale", fI=(.13, .06, 0.))
    # 6) con las garras fuera se le echa encima… y en el 42 los ojos se le van al aparato, gira la cabeza y se relame: enlaza con el acecho del 25
    g.en(34.27, .15, "suave", incl=(12., 0.), mI=(.214, -.45, .845), mD=(-.214, -.45, .845), cab=(0., 9., -4.), gorro=(.06, 6., 0.))
    g.en(34.30, .07, "suave", dI=(.55, 0., 0.), dD=(.55, 0., 0.)).en(34.38, .07, "rebote", dI=(0., 0., 0.), dD=(0., 0., 0.))
    g.en(34.45, .05, "suave", mira=(-.95, .05))
    g.en(34.48, .12, "suave", cab=(-20., 8., -7.), torsion=-6., incl=(9., -3.), mD=(-.232, -.42, .86), mI=(.196, -.43, .82))
    g.en(34.48, .08, "suave", bg=0., bd=1., bl=1.5, bc=.46, bw=.30, ba=.42, bx=.07, lid=.30, cejaH=.04)
    g.en(34.57, .07, "suave", bx=-.08, dD=(.5, 0., 0.), dI=(.5, 0., 0.)).en(34.65, .07, "suave", bx=.06, dD=(.05, 0., 0.), dI=(.05, 0., 0.))
    g.en(34.62, .12, "suave", cab=(-27., 4., -9.), incl=(11., -3.))
    g.en(34.30, .1, "suave", tiembla=.9)
    # las manazas crecen al venirse al objetivo
    t.cada.append(lambda s: manazas(g, 1.42 + .14 * tramo(s, 33.70, 33.84) + .12 * tramo(s, 34.10, 34.22) - .10 * tramo(s, 34.32, 34.52)))
    # mofletes: la cara se infla por los lados mientras carga y se vacía al escupir
    infla = lambda s: tramo(s, 33.09, 33.20, "sale") * (1 - tramo(s, 33.255, 33.31))
    def mofletes(s, f):
        a = infla(s)
        if a < .01: return
        trozos = [(f.z, f.z.rango["cabeza"]), (f.h, f.h.rango["cabeza"]), (f.c, (0, len(f.c.co), 1))]      # la cara dibujada se infla con la cabeza
        for m_, (i0, n, m) in trozos:
            L = (m_.co[i0:i0 + n * m] - f.cab_C) @ f.cab_M
            D = L / (np.linalg.norm(L, axis=1)[:, None] + 1e-9)
            hinch = sum(np.exp(-(np.linalg.norm(D - fg._u(np.array((sg * .84, -.48, -.28))), axis=1) / .50) ** 2) for sg in (-1, 1))
            m_.co[i0:i0 + n * m] = (L * (1 + .34 * a * hinch)[:, None]) @ f.cab_M.T + f.cab_C
            m_.subir()
    g.extras.append(mofletes)
    rub, pon_r = _pieza("pro_rubor"); m_rub = mat.pbr("pro_rubor", "#FF8A80", rugosidad=1., emision="#FF6F66", fuerza=.30)
    for sg in (-1, 1):
        o = pon_r(f"r{sg}", uti.bolita(1., (0, 0, 0), 20), m_rub, True); o.visible_shadow = False
        def pon_rubor(s, sg=sg):
            a = infla(s); g.actualizar(s)
            D = fg._u(np.array((sg * .66, -.70, -.27))); P = g.cab_C + g.cab_M @ (D * g.cab_R * (1 + .34 * a * .62))
            q = g.raiz(s).to_quaternion() @ Vector(tuple(g.cab_M @ D)).to_track_quat("Z", "Y")
            k = max(a, 1e-3)
            return dict(location=g.raiz(s) @ Vector(tuple(P)), rotation_euler=q.to_euler(), scale=(.048 * k, .034 * k, .006 * k))
        t.anima(o, pon_rubor)
    noche(g, (.62, .72, .12), (-1., -.3, .3))
    # el mismo ámbar de lado con el que acaba el 23: cara, pecho y manos encendidos, ya al pie del aparato
    def ambar_lado(fig):
        hechos = []
        for o in [fig.z.o, fig.c.o, *fig.sombrero]:
            for h in o.material_slots:
                m = h.material
                if m and m.name.endswith("_noche") and m not in hechos: hechos.append(m)
        for m in hechos:
            n, l = m.node_tree.nodes, m.node_tree.links
            b = mira_hacia(m.node_tree, (.92, .28, .18), .22, .50)
            k = n.new("ShaderNodeMath"); k.operation = "MULTIPLY"; l.new(b.outputs[0], k.inputs[0])
            e = n.new("ShaderNodeEmission"); l.new(k.outputs[0], e.inputs[1])
            sal = n["Material Output"].inputs["Surface"]
            if m.name.startswith(("fig_piel", "fig_diente")):
                e.inputs[0].default_value = mat._color("#FF9A30"); e.inputs[1].default_value = 1.05
                suma = n.new("ShaderNodeMixShader"); l.new(k.outputs[0], suma.inputs[0]); l.new(sal.links[0].from_socket, suma.inputs[1]); l.new(e.outputs[0], suma.inputs[2]); k.inputs[1].default_value = .62
            else:      # ámbar por el color de la prenda: la corbata se queda verde oscuro
                col = n["propia"].inputs[0].links[0].from_socket
                q = n.new("ShaderNodeMix"); q.data_type = "RGBA"; q.blend_type = "MULTIPLY"; q.inputs[0].default_value = 1.; q.clamp_result = False
                l.new(col, q.inputs[6]); q.inputs[7].default_value = (1.9, .50, .03, 1.); l.new(q.outputs[2], e.inputs[0])
                suma = n.new("ShaderNodeAddShader"); l.new(sal.links[0].from_socket, suma.inputs[0]); l.new(e.outputs[0], suma.inputs[1]); k.inputs[1].default_value = .42
            l.new(suma.outputs[0], sal)
    ambar_lado(g)
    # ── la saliva: tres gotas azuladas que salen de la boca en arco y caen en las palmas
    def agua(nombre, color, op, fuerza):
        m, n, l = mat.nuevo(nombre)
        if n is not None:
            n.remove(n["Principled BSDF"])
            e = n.new("ShaderNodeEmission"); e.inputs[0].default_value = mat._color(color); e.inputs[1].default_value = fuerza
            tp = n.new("ShaderNodeBsdfTransparent"); mx = n.new("ShaderNodeMixShader"); mx.inputs[0].default_value = op
            l.new(tp.outputs[0], mx.inputs[1]); l.new(e.outputs[0], mx.inputs[2]); l.new(mx.outputs[0], n["Material Output"].inputs["Surface"])
        return m
    azul, borde, luz_ = agua("pro_saliva", "#8FD8FF", .82, .95), agua("pro_saliva_borde", "#1A5C9E", 1., .75), agua("pro_saliva_brillo", "#FFFFFF", 1., 1.0)
    sal, pon = _pieza("pro_saliva")
    def gota(nombre, r):
        V, F = uti.bolita(r, (0, 0, 0), 16)
        V = [(x * (1 - .55 * max(0., -z / r) ** 1.5), y * (1 - .55 * max(0., -z / r) ** 1.5), z * (1.6 if z < 0 else 1.)) for x, y, z in V]      # cola hacia atrás
        o = pon(nombre, (V, F), azul, True)
        b = pon(nombre + "_b", ([tuple(np.array(v) * 1.17) for v in V], F), borde, True)
        for x in (b,):      # borde de tinta azul: solo caras de atrás
            m, n, l = mat.nuevo("pro_saliva_casco")
            if n is not None:
                n.remove(n["Principled BSDF"])
                ge = n.new("ShaderNodeNewGeometry"); e = n.new("ShaderNodeEmission"); e.inputs[0].default_value = mat._color("#15467E")
                tp = n.new("ShaderNodeBsdfTransparent"); mx = n.new("ShaderNodeMixShader")
                l.new(ge.outputs["Backfacing"], mx.inputs[0]); l.new(tp.outputs[0], mx.inputs[1]); l.new(e.outputs[0], mx.inputs[2]); l.new(mx.outputs[0], n["Material Output"].inputs["Surface"])
            x.data.materials[0] = m
        h = pon(nombre + "_h", uti.bolita(r * .30, (-r * .38, -r * .72, r * .34), 8), luz_, True)
        o.visible_shadow = b.visible_shadow = h.visible_shadow = False
        return o, b, h
    def en_mundo(s, P):
        return g.raiz(s) @ Vector(tuple(float(v) for v in P))
    def en_boca(s):
        g.actualizar(s); return en_mundo(s, g._proy(np.array(0.), np.array(-.47), .045))
    def en_palma(s, k):
        g.actualizar(s); C, f, p, gg = g.manos[k]; return en_mundo(s, C + p * .028 + f * .035)
    def mueve3(trio, f):
        for o in trio: t.anima(o, f)
    for i, (t0, dur, mano, r, des) in enumerate(((33.255, .175, "I", .040, (0., 0., 0.)), (33.29, .165, "D", .032, (0., 0., 0.)), (33.32, .15, "I", .022, (-.02, .03, 0.)))):
        a, b = en_boca(t0 + .03), en_palma(33.42, mano) + Vector(des)
        c = a.lerp(b, .55) + Vector((0., .03, .09))
        def vuela(s, t0=t0, dur=dur, a=a, b=b, c=c):
            u = (s - t0) / dur
            if u < 0 or s > 33.50: return dict(location=a, scale=(1e-4,) * 3)
            if u >= 1:      # charquito en la palma
                k = 1 - .5 * tramo(s, t0 + dur, 33.50)
                return dict(location=b, rotation_euler=(0., 0., 0.), scale=(1.45 * k, 1.45 * k, .42 * k))
            P = a.lerp(c, u).lerp(c.lerp(b, u), u); v = (c - a) * (1 - u) + (b - c) * u
            crece = min(1., .55 + u * 3.)
            return dict(location=P, rotation_euler=v.to_track_quat("Z", "Y").to_euler(), scale=(crece * .92, crece * .92, crece * 1.45))
        mueve3(gota(f"g{i}", r), vuela)
    for i, (t0, lado) in enumerate(((33.51, 1), (33.57, -1), (33.63, 1))):      # salpican al frotar
        g.actualizar(t0); C = (g.manos["I"][0] + g.manos["D"][0]) / 2
        a = en_mundo(t0, C + np.array((0., -.02, .03))); v = en_mundo(t0, C + np.array((lado * .75, -.45, .75))) - a
        def salta(s, t0=t0, a=a, v=v):
            h = s - t0
            if h < 0 or h > .17: return dict(location=a, scale=(1e-4,) * 3)
            P = a + v * h + Vector((0, 0, -3.5 * h * h)); w = v + Vector((0, 0, -7. * h)); k = 1 - .5 * h / .17
            return dict(location=P, rotation_euler=w.to_track_quat("Z", "Y").to_euler(), scale=(k, k, k * 1.4))
        mueve3(gota(f"s{i}", .017), salta)
    raya_, pon_m = _pieza("pro_frote"); blanco = agua("pro_frote_b", "#FFFFFF", .9, 1.0)
    g.actualizar(33.60); C = (g.manos["I"][0] + g.manos["D"][0]) / 2
    centro = en_mundo(33.60, C + np.array((0., -.03, .02))); mirar = Vector((-.2, 1., 0.)).normalized()
    der = Vector((0, 0, 1)).cross(mirar).normalized()
    for i, (lado, alto) in enumerate(((1, .12), (1, -.02), (-1, .10), (-1, -.05))):
        pts = [der * (lado * (.155 + .035 * math.cos(a))) + Vector((0, 0, alto + .065 * math.sin(a))) for a in np.linspace(-1.0, 1.0, 9)]
        V, F = uti.tubo([tuple(q) for q in pts], .008, 8)
        o = pon_m(f"m{i}", (V, F), blanco, True); o.visible_shadow = False
        def marca_(s, i=i):
            on = 33.50 <= s < 33.68 and (int((s - 33.50) / .07) + i) % 2 == 0
            return dict(location=centro, scale=(1., 1., 1.) if on else (1e-4,) * 3)
        t.anima(o, marca_)
    g.actualizar(33.10)
    l = luz_area("ambar", (4.7, -.9, 1.5), (4.28, -2.6, 1.0), .8, 85, AMBAR); l.visible_camera = l.visible_glossy = False
    b = luz_area("luna", (6.4, -5.2, 3.8), (4.28, -2.6, 1.2), 1.2, 170, "#9FC4FF"); b.visible_camera = False


# ─────────────────────────────────────────────── 11. Se acerca, y el radar le marca un seis.
@plano("25", 34.75, 36.20, clima="noche", lugar="radar de noche", tipo="medio", camara="dolly",
       que="Agachado y de perfil, el sheriff acecha al radar por el arcén con las manos en garra y las cifras le cuentan los pasos: tres, cuatro, cinco")
def p25(t):
    t.luz(az=30, al=34, giro=8)
    TH = 52.; D, LEN, CZ = 3.78, 38.2, .62; bx, by = 4.30, -1.45
    st, ct = math.sin(math.radians(TH)), math.cos(math.radians(TH))
    def cam(off, d, z): return (bx - d * ct, by - d * st, z)
    def mira(off, z): return (bx + off * st, by - off * ct, z)
    t.camara([(34.75, cam(0, D + .12, CZ), mira(-.445, .98), LEN * 1.09 - .5), (36.20, cam(0, D - .08, CZ), mira(-.485, .99), LEN * 1.135 - .5)], apertura=4.)
    t.mundo(arbol=False, evitar=[(3.9, -.20, .4)], pisada=[(4.3, -1.6, 1.1)])
    for nm in ("brizna_verde", "brizna_lima"):      # a esta hora la hierba no es verde de mediodía: más oscura y azulada
        m = bpy.data.materials.get(nm)
        if m:
            for nodo in m.node_tree.nodes:
                if nodo.type == "VALTORGB":
                    for e in nodo.color_ramp.elements:
                        c_ = e.color; e.color = (c_[0] * .72, c_[1] * .63, c_[2] * 1.25 + .006, 1.)
    r = radar(t, x=3.72, y=-.12, giro=-55, escala=.92); r.raiz.scale = (.90, .90, 1.20); marca(t, r, [(0, 0), (34.95, 3), (35.35, 4), (35.75, 5)])
    la = luz_area("ambar", (3.0, -.85, 1.75), (4.3, -1.9, .9), .8, 70, AMBAR); la.visible_camera = la.visible_glossy = False
    G = 191.
    g = t.fig("sheriff", bx, by - .5, giro=G, cara="codicia", mira=(-.75, .30), incl=(30., 0.), cadera=.40, z=suelo(bx, by) - .01,
              gorro=(.02, 12., 0.), cI=(.7, .5, -.6), cD=(-.7, .5, -.6))
    g.parpadea = False
    # ── tres pasos de puntillas: el pie cae justo cuando cambia la cifra
    pasos = ((34.66, 34.95), (35.09, 35.35), (35.37, 35.75), (35.92, 36.60))      # entre paso y paso, una pausa: ahí ondean los dedos
    L = .19; b0 = by + .30 - 4 * L        # sale de más lejos y llega al poste justo en el cinco
    def vuelo(s, a, b): return tramo(s, a, a + .13, "sale") * (1 - tramo(s, b - .13, b, "suave"))
    reloj = dict(s=34.75)
    def anda(s):
        reloj["s"] = s
        av = sum(tramo(s, a, b) for a, b in pasos)
        yb = b0 + L * av
        pie = {"I": -L / 2, "D": L / 2}          # avance de cada pie en el mundo, desde b0
        alto = {"I": 0., "D": 0.}
        for i, (a, b) in enumerate(pasos):
            k = "IDII"[i]; pie[k] += 2 * L * tramo(s, a, b); alto[k] = max(alto[k], vuelo(s, a, b))
        u = max(alto.values())
        fin = tramo(s, 35.88, 36.20, "lineal")
        alto["I"] *= 1. + .26 * math.sin((s - 36.03) * 26.) * tramo(s, 35.99, 36.05)
        z = suelo(bx, yb) - .02 + .07 * u
        q3 = .30 * vuelo(s, *pasos[2])      # tras el «4», la rodilla de delante sube alta y clara: el apoyo queda solo y limpio
        bal = math.sin((s - 36.0) * 27.) * tramo(s, 35.99, 36.06)      # a la pata coja al final: tiembla buscando el equilibrio
        g.base["pos"] = (bx - .19 * (yb - by) / 1.2, yb, z)
        for k, sg in (("I", 1), ("D", -1)):
            dy = b0 + pie[k] - yb; h = alto[k]
            q_ = q3 if k == "I" else 0.
            w = tramo(s, *pasos[1]) - (tramo(s, *pasos[2]) if k == "I" else 0.)      # el pie del «4» cae junto al otro: adelantado, desde la cámara los dos se tapaban en un bulto
            g.base["f" + k] = (sg * .11, -(dy * (1 - h) + .45 * h + .36 * q_ + (-.29 if k == "D" else 0.) * w * (1 - h)), .045 + .20 * h + .34 * q_ - .07 * u * (h == 0))
            g.base["punta" + k] = 24. + 30 * h + (26. * math.sin((s - 36.0) * 27.) * fin if k == "I" else 0.)
            g.base["r" + k] = (sg * (1.35 + .2 * h), -1. + .3 * h, -.30 + .35 * h)      # la rodilla sube: paso de ladrón
        g.base["cadera"] = .285 + .04 * u - .035 * fin
        g.base["incl"] = (45. - 6 * u + 4. * fin + 2.5 * bal, 6. * bal)
        cae = sum(min((s - b) / .07, 1.) * math.exp(-max(0., s - b - .07) * 14) for _, b in pasos if s >= b)      # el aplastón entra en dos cuadros, sin salto
        g.base["estira"] = 1 - .07 * cae + .03 * u
        # garras: se abren y cierran a contratiempo de los pies
        a_ = u
        g.base["mI"] = (.34, -.74 - .04 * a_ - .05 * fin, .61 + .12 * a_ + .025 * math.sin(s * 15.) + .075 * bal); g.base["mD"] = (-.10, -.98 - .04 * a_ - .06 * fin, .87 + .02 * a_ + .025 * math.sin(s * 15. - 1.9) - .075 * bal)
        g.base["dI"] = g.base["dD"] = (.30 + .16 * a_, 0., 0.)
    t.cada.append(anda)
    g.pon(hI=(0., -.62, .78), hD=(0., -.62, .78), pI=(-.75, -.66, 0.), pD=(-.75, -.66, 0.))
    # ── la cara: mirando a cámara de reojo al radar, sea cual sea la inclinación del cuerpo
    def cara_a(rumbo_, sube, ladeo):
        def f(s):
            lean = fg._rx(math.radians(g.base["incl"][0]))
            h = rumbo_(s) if callable(rumbo_) else rumbo_
            M = lean.T @ fg._rz(math.radians(h - G)) @ fg._rx(math.radians(-sube)) @ fg._ry(math.radians(ladeo))
            g.base["cab"] = (math.degrees(math.atan2(-M[0, 1], M[1, 1])), -math.degrees(math.asin(max(-1, min(1, M[2, 1])))), math.degrees(math.atan2(-M[2, 0], M[2, 2])))
        return f
    ojo_cam = math.degrees(math.atan2(-ct, st))         # rumbo desde el sheriff hacia la cámara
    t.cada.append(cara_a(lambda s: ojo_cam - 24 + 14 * tramo(s, 35.84, 35.96, "rebote"), 4., 0.))
    g.pon(ojoE=1.26, lid=.20, lidA=.26, bajo=.10, cejaA=.36, cejaH=.04, bw=.36, bc=.46, ba=.30, bg=1., bd=1., pup=1.0, mira=(-.70, .42))
    # el reflejo del panel en el asfalto mojado: un solo manchón ámbar, alargado hacia la cámara y de borde blando
    est, pon_e = _pieza("pro_estela")
    desde, hasta = Vector((3.72, -.12, 0.)), Vector((cam(0, D, CZ)[0], cam(0, D, CZ)[1], 0.))
    a_lo = (hasta - desde).normalized(); a_an = Vector((-a_lo.y, a_lo.x, 0.)); largo = (hasta - desde).length
    m, n, l = mat.nuevo("pro_estela_reflejo")
    fase = None
    if n is not None:
        n.remove(n["Principled BSDF"])
        def op(tipo, *terminos): return cuenta(m.node_tree, tipo, *terminos)
        def eje(vec):
            q = n.new("ShaderNodeVectorMath"); q.operation = "DOT_PRODUCT"; l.new(rel.outputs[0], q.inputs[0]); q.inputs[1].default_value = vec; return q.outputs["Value"]
        geo = n.new("ShaderNodeNewGeometry")
        rel = n.new("ShaderNodeVectorMath"); rel.operation = "SUBTRACT"; l.new(geo.outputs["Position"], rel.inputs[0]); rel.inputs[1].default_value = desde
        lo = op("DIVIDE", eje(a_lo), largo); an = eje(a_an)
        fv = n.new("ShaderNodeValue"); fv.name = "fase"
        an = op("ADD", an, op("MULTIPLY", op("SINE", op("ADD", op("MULTIPLY", lo, 46.), fv.outputs[0])), .016))      # el agua tiembla un poco
        ancho = op("ADD", .075, op("MULTIPLY", lo, .10))
        q = op("DIVIDE", an, ancho)
        lado = op("POWER", 2.7183, op("MULTIPLY", op("MULTIPLY", q, q), -1.))
        u_ = op("DIVIDE", op("SUBTRACT", lo, .34), .22)
        alto_ = op("POWER", 2.7183, op("MULTIPLY", op("MULTIPLY", u_, u_), -1.))
        alfa = op("MULTIPLY", op("MULTIPLY", lado, alto_), .62)
        e = n.new("ShaderNodeEmission"); e.inputs[0].default_value = mat._color("#FF9C1E"); e.inputs[1].default_value = 1.0
        tp = n.new("ShaderNodeBsdfTransparent"); mx = n.new("ShaderNodeMixShader"); l.new(alfa, mx.inputs[0])
        l.new(tp.outputs[0], mx.inputs[1]); l.new(e.outputs[0], mx.inputs[2]); l.new(mx.outputs[0], n["Material Output"].inputs["Surface"])
    NU, NA = 30, 12
    fila = NA + 1      # puntos a lo ancho
    sitios = [desde.lerp(hasta, .03 + .77 * (q // fila) / NU) + a_an * (-.36 + .72 * (q % fila) / NA) for q in range((NU + 1) * fila)]
    vs = [(p_.x, p_.y, suelo(p_.x, p_.y) + .028) for p_ in sitios]
    caras = [(q, q + fila, q + fila + 1, q + 1) for q in range(NU * fila) if q % fila < NA]
    o = pon_e("manchon", (vs, caras), m); o.visible_shadow = False
    nodo_fase = m.node_tree.nodes.get("fase")
    if nodo_fase:
        t.cada.append(lambda s: setattr(nodo_fase.outputs[0], "default_value", s * 7.))
    g.en(36.01, .05, "suave", mira=(-.95, .45)).en(36.13, .05, "suave", mira=(0., .05))      # los ojos se le van al radar y vuelven
    g.en(35.86, .09, "rebote", mira=(0., .05), ojoE=1.30, cejaH=.20, bw=.40, ba=.36).en(36.02, .08, "rebote", cejaH=-.02).en(36.10, .08, "rebote", cejaH=.20)      # pillo: mira a cámara y sube las cejas
    for n_, p_, h_, w in (("luna", (.6, -5.2, 2.4), (4.25, -1.7, .45), 190), ("contra", (7.8, 1.2, 3.0), (4.25, -1.7, .7), 150), ("botas", (3.3, -3.6, .7), (4.25, -1.7, .25), 90)):
        l = luz_area(n_, p_, h_, 2., w, "#9FC4FF"); l.visible_camera = l.visible_glossy = False
    # ── manos grandes: tres dedos bien abiertos y ganchudos, garra de dibujo
    def onda(mano_, j):
        s_ = reloj["s"] - (.075 if mano_ == "D" else 0.)
        v = 0.
        for t0 in (34.73, 34.94, 35.34, 35.74, 36.00):
            x = (s_ - t0 - .050 * j) / .17
            if 0. < x < 1.:
                v = max(v, math.sin(math.pi * x) ** 2)
        return 1.30 * v - .22
    def mano(s, W_, f, p, gg, dd, tr):
        rizo, pul, _ = dd; k = 1.55
        C = W_ + f * .040 * k
        pv = p if s == "I" else -p
        fi = np.linspace(-math.pi / 2 + .001, math.pi / 2 - .001, 11)
        for m_, e in ((g.z, 0.), (g.h, .0095 * tr)):
            m_.pon_anillos("palma" + s, C + np.outer(np.sin(fi) * (.052 * k + e), f), np.outer(np.cos(fi) * (.048 * k + e), gg), np.outer(np.cos(fi) * (.030 * k + e), pv))
        g.manos[s] = (C + p * .026 * k, f, p, gg)
        for j, (lado, ang, Ld) in enumerate(((.030, .52, .088), (.0, .0, .098), (-.030, -.52, .086))):
            b = C + f * .030 * k + gg * lado * k
            dirv = f * math.cos(ang) + gg * math.sin(ang); q, pts, a = b, [b], 0.
            for da in (.05, .25, .75, .95):
                a += da * (.55 + rizo + onda(s, j))
                q = q + (dirv * math.cos(a) + p * math.sin(a)) * Ld * k / 4; pts.append(q)
            g._tubo(f"dedo{s}{j}", np.array(pts), np.array((.0185, .018, .017, .015, .011)) * k, .0092 * tr)
        b = C - f * .012 * k + gg * .040 * k
        v = fg._u(gg * .85 + f * .35 + p * .35); v2 = fg._u(f * .8 + p * .6)
        pts = np.array((b, b + v * .026 * k, b + v * .048 * k, b + v * .048 * k + v2 * .022 * k, b + v * .048 * k + v2 * .042 * k))
        g._tubo(f"dedo{s}3", pts, np.array((.022, .021, .019, .016, .012)) * k, .0092 * tr)
    g._mano = mano
    # el arranque del muslo de delante se afina: si no, sale por la panza como un bulto
    def muslo(s_, f):
        for m_ in (f.z, f.h):
            i0, n_, m2 = m_.rango["piernaI"]
            V_ = m_.co[i0:i0 + n_ * m2].reshape(n_, m2, 3); c_ = V_.mean(1, keepdims=True)
            u_ = np.clip(np.linspace(0., 1., n_) / .60, 0., 1.)
            m_.co[i0:i0 + n_ * m2] = (c_ + (V_ - c_) * (.25 + .75 * u_ * u_ * (3 - 2 * u_))[:, None, None]).reshape(-1, 3)
            m_.subir()
    g.extras.append(muslo)
    noche(g, (-.52, .82, .24), (1., -.15, .25))      # ámbar del panel desde arriba a la izquierda; canto frío detrás
    for m in {h.material for o in [g.z.o, g.c.o, *g.sombrero] for h in o.material_slots if h.material and h.material.name.endswith("_noche")}:
        n, l = m.node_tree.nodes, m.node_tree.links      # y el ámbar del panel en el contorno que lo mira: cara, manos y pecho
        b = mira_hacia(m.node_tree, (-.80, .42, .42), .20, .55)
        sal = n["Material Output"].inputs["Surface"]; e = n.new("ShaderNodeEmission")
        if m.name.startswith(("fig_piel", "fig_diente")):
            k = n.new("ShaderNodeMath"); k.operation = "MULTIPLY"; l.new(b.outputs[0], k.inputs[0]); k.inputs[1].default_value = .66
            e.inputs[0].default_value = mat._color("#FF9A30"); e.inputs[1].default_value = 1.05
            suma = n.new("ShaderNodeMixShader"); l.new(k.outputs[0], suma.inputs[0]); l.new(sal.links[0].from_socket, suma.inputs[1]); l.new(e.outputs[0], suma.inputs[2])
        else:
            k = n.new("ShaderNodeMath"); k.operation = "MULTIPLY"; l.new(b.outputs[0], k.inputs[0]); k.inputs[1].default_value = .36
            e.inputs[0].default_value = mat._color("#FF6200"); l.new(k.outputs[0], e.inputs[1])
            suma = n.new("ShaderNodeAddShader"); l.new(sal.links[0].from_socket, suma.inputs[0]); l.new(e.outputs[0], suma.inputs[1])
        l.new(suma.outputs[0], sal)


@plano("26", 36.20, 37.45, clima="noche", lugar="radar de noche", tipo="inserto", camara="dolly",
       que="El radar marca un seis enorme y, a su lado, la cara del sheriff asoma con los ojos como platos, bañada en ámbar")
def p26(t):
    t.luz(az=30, al=34, giro=8)
    t.camara([(36.2, (4.13, -3.35, .74), (4.06, 0, 1.92), 28), (37.02, (4.12, -3.22, .74), (4.06, 0, 1.91), 29), (37.14, (4.12, -3.14, .74), (4.08, 0, 1.87), 28, 2, "sale"), (37.45, (4.11, -3.09, .74), (4.08, 0, 1.87), 28.4, 2.5)],
             apertura=8., golpes=[(36.735, .02), (37.09, .06)])
    RXn = 3.47                                                                  # como en el 25 y en el 27: el radar a la izquierda, él a la derecha
    t.mundo(arbol=False, evitar=[(RXn, RY, .4)], pisada=[(4.3, -1.6, 1.3)])
    for nm in ("brizna_verde", "brizna_lima"):      # la misma hierba de noche del 25 (corte continuo)
        m = bpy.data.materials.get(nm)
        if m:
            for nodo in m.node_tree.nodes:
                if nodo.type == "VALTORGB":
                    for e in nodo.color_ramp.elements:
                        c_ = e.color; e.color = (c_[0] * .72, c_[1] * .63, c_[2] * 1.25 + .006, 1.)
    r = radar(t, x=RXn, giro=2); r.raiz.scale = (1.25, 1.25, 1.25 * 1.16); marca(t, r, [(0, 5), (36.733, 6)]); uti.parpadear_velocidad(r, t.c(37.00), t.n, 10)
    for o in uti._partes(r).partes.values():      # poste un poco más alto: el sombrero nunca tapa la cifra
        if o.type == "MESH":
            o.data = o.data.copy()
            for v in o.data.vertices:
                if v.co.z > .6: v.co.z += .46
    lr = luz_area("ambar", (RXn + .15, RY - .32, 1.95), (RXn + .75, RY - 3.4, 1.0), .8, 70, AMBAR); lr.visible_camera = lr.visible_glossy = False
    cara = luz_area("ambar_cara", (3.55, -1.75, 1.72), (4.37, -1.12, 1.34), .4, 60, AMBAR); cara.visible_camera = cara.visible_glossy = False
    X, Y = 4.135, -1.50
    z = suelo(X, Y)
    g = t.fig("sheriff", X + .06, Y - .02, giro=-10, z=z - .34, cara="codicia", cab=(-22., 2., 7.), mira=(-.7, .35), incl=(6., 7.),
              mI=(.26, -.16, .62), mD=(-.26, -.16, .62), cI=(1., .2, -.4), cD=(-1., .2, -.4)); g.parpadea = False
    manazas(g)
    # desde el primer cuadro asoman sombrero y ojos; sube relamiéndose
    g.en(36.20, .28, "suave", pos=(X + .06, Y - .02, z - .09), cab=(-28., 4., 6.))
    # un pasito hacia el radar: toma impulso hacia atrás, se alza y PLANTA justo cuando salta el seis
    g.en(36.46, .08, "suave", pos=(X + .085, Y - .02, z - .125), estira=.95, incl=(4., -3.), cab=(-20., 8., -2.))
    g.en(36.54, .09, "suave", pos=(X - .02, Y + .01, z - .02), estira=1.07, incl=(10., 11.), cab=(-33., 0., 10.), gorro=(.04, -4., -3.))
    g.en(36.63, .07, "entra", pos=(X - .055, Y + .02, z - .12), estira=.93, incl=(12., 8.), cab=(-30., 7., 8.), gorro=(0., 0., 0.))
    # «marca»: salta la cifra, parpadea y se queda clavado con los ojos como platos
    g.en(36.672, .025, "sale", ojo=.08).en(36.7112, .002, "corte", ojo=.08).en(36.755, .012, "sale", ojo=1.0)
    g.en(36.71, .09, "rebote", cara="asombro", incl=(-4., -2.), cab=(-14., 7., 5.), mira=(-.7, .4), ojoE=1.48, pup=.66, bw=.17, ba=.54, gorro=(.10, -13., -3.), estira=1.06, pos=(X - .05, Y + .02, z - .07))
    g.en(36.80, .09, "suave", cab=(-19., 4., 7.), estira=1.0)
    g.en(36.718, .075, "sale", mI=(.262, -.25, .76), mD=(-.262, -.25, .76), cI=(1., .35, .30), cD=(-1., .35, .30), hI=(.34, -.45, -.82), hD=(-.34, -.45, -.82),
         pI=(0., -1., 0.), pD=(0., -1., 0.), dI=(0., 0., 0.), dD=(0., 0., 0.), tiembla=.7)
    g.en(36.81, .08, "suave", mI=(.268, -.28, .80), mD=(-.268, -.28, .80), dI=(.5, .2, 0.), dD=(.5, .2, 0.))
    # se agacha (cuatro cuadros de camino) antes del respingo
    g.en(36.895, .135, "suave", estira=.88, incl=(10., 0.), cab=(-15., -5., 0.), pos=(X - .02, Y, z - .17), mI=(.23, -.27, .72), mD=(-.23, -.27, .72), dI=(.85, .7, 0.), dD=(.85, .7, 0.), ojoE=1.05, bw=.09, gorro=(0., 0., 0.))
    g.en(36.978, .02, "sale", ojo=.08)
    # «¡SEIS!»: respingo, ojos como platos, boca en O; la cabeza sale primero y las manos llegan después
    g.en(37.03, .11, "rebote", pos=(X, Y, z - .055), estira=1.12, incl=(-9., 0.), cab=(-4., 6., 0.), cara="susto", ojoE=1.46, pup=.60, cejaH=.44, cejaA=-.30,
         bo=1., bw=.215, ba=1.02, by=-.07, bc=0., sudor=1., mira=(-.25, .15), tiembla=1.5)
    g.en(37.005, .06, "suave", mI=(.268, -.30, .76), mD=(-.268, -.30, .76), cI=(1., .2, -.3), cD=(-1., .2, -.3), hI=(.6, -.6, .1), hD=(-.6, -.6, .1), dI=(.3, 0., 0.), dD=(.3, 0., 0.))
    g.en(37.068, .11, "suave", mI=(.232, -.31, .86), mD=(-.232, -.32, .90), cI=(1., .2, -.8), cD=(-1., .2, -.8), hI=(.22, -.15, .97), hD=(-.22, -.15, .97), pI=(-.15, -1., 0.), pD=(.15, -1., 0.), dI=(0., 0., 0.), dD=(0., 0., 0.))
    g.en(37.045, .09, "sale", gorro=(.11, -13., 14.))
    g.en(37.175, .07, "rebote", mI=(.262, -.33, .885), mD=(-.262, -.34, .925))
    g.en(37.15, .07, "suave", pos=(X, Y, z - .09), estira=.95).en(37.22, .22, "muelle", estira=1.02)
    g.en(37.15, .14, "suave", gorro=(.05, -11., 5.)).en(37.30, .14, "suave", gorro=(.09, -12., 15.))
    g.en(37.20, .12, "suave", ojoE=1.50, ba=1.08, cab=(-10., 5., -3.), mira=(-.55, .25))
    noche(g, (-.66, -.62, .30), (1., .15, .35))
    # hasta que salta el seis, luz de luna en la cara; con el seis, el ámbar le cae encima de golpe (y parpadea con la cifra)
    mandos, mezclas = [], []
    for m in {h.material for o in [g.z.o, g.c.o, *g.sombrero] for h in o.material_slots if h.material and h.material.name.endswith("_noche")}:
        n, l = m.node_tree.nodes, m.node_tree.links
        piel = m.name.startswith(("fig_piel", "fig_diente"))
        for q in n:
            if q.type == "MIX" and q.data_type == "RGBA" and q.blend_type == "MIX": mezclas.append((q.inputs[7], piel))
        b = mira_hacia(m.node_tree, (-.90, -.12, .28), .02, .62)
        k = n.new("ShaderNodeMath"); k.operation = "MULTIPLY"; l.new(b.outputs[0], k.inputs[0])
        e = n.new("ShaderNodeEmission"); sal = n["Material Output"].inputs["Surface"]
        if "4A2A1A" in m.name.upper():      # bigote y cejas: negros en todo el plano, sin ámbar
            for q in n:
                if q.type == "MIX" and q.data_type == "RGBA" and q.blend_type == "MIX": q.inputs[6].default_value = q.inputs[7].default_value = (.22, .28, .34, 1.)
            mezclas[:] = [(ent, p_) for ent, p_ in mezclas if ent.node.id_data != m.node_tree]
            continue
        if piel:
            e.inputs[0].default_value = mat._color("#FF9A30"); e.inputs[1].default_value = 1.1
            suma = n.new("ShaderNodeMixShader"); l.new(k.outputs[0], suma.inputs[0]); l.new(sal.links[0].from_socket, suma.inputs[1]); l.new(e.outputs[0], suma.inputs[2])
        else:
            col = n["propia"].inputs[0].links[0].from_socket
            q = n.new("ShaderNodeMix"); q.data_type = "RGBA"; q.blend_type = "MULTIPLY"; q.inputs[0].default_value = 1.; q.clamp_result = False
            l.new(col, q.inputs[6]); q.inputs[7].default_value = (1.9, .50, .03, 1.); l.new(q.outputs[2], e.inputs[0]); l.new(k.outputs[0], e.inputs[1])
            suma = n.new("ShaderNodeAddShader"); l.new(sal.links[0].from_socket, suma.inputs[0]); l.new(e.outputs[0], suma.inputs[1])
        l.new(suma.outputs[0], sal)
        mandos.append((k.inputs[1], .34 if piel else .16))
    for f in t.claves():
        s_ = t.seg(f); u = tramo(s_, 36.70, 36.79)
        if s_ >= 37.00 and ((f - t.c(37.00)) % 10) >= 5: u *= .55
        for ent, tope in mandos:
            ent.default_value = tope * u * (1. + .25 * math.exp(-max(0., s_ - 36.72) * 9)); ent.keyframe_insert("default_value", frame=f)
        for ent, piel in mezclas:
            a_ = (.84, .86, .98) if piel else (.86, .86, .96); b_ = (1.14, .97, .78) if piel else (1.08, .95, .80)
            ent.default_value = (*[a_[i] + (b_[i] - a_[i]) * tramo(s_, 36.70, 36.79) for i in range(3)], 1.); ent.keyframe_insert("default_value", frame=f)
        cara.data.energy = 6. + 60. * u; cara.data.keyframe_insert("energy", frame=f)


# ─────────────────────────────────────────────── 12. Da tres pasos atrás. Y corre.
@plano("27", 37.45, 38.72, clima="noche", lugar="radar de noche", tipo="general", camara="travelling", angulo="perfil",
       que="De perfil, el sheriff retrocede tres pasos de puntillas: se queda congelado con la rodilla en alto y mira a cámara por si alguien lo ve")
def p27(t):
    t.luz(az=250, al=30, giro=270)
    Y0, L, G = -1.45, .30, 204.
    pasos = ((37.48, 37.60, 37.76), (37.80, 37.89, 38.01), (37.99, 38.05, 38.23))      # sube la rodilla · echa el pie atrás · planta (37,76 · 38,01 · 38,23)
    donde = lambda s: Y0 - L * sum(tramo(s, b - .03, c) for _, b, c in pasos)
    fin = donde(39.) + .06
    suave = lambda s: sum(donde(s - .10 + .05 * k) for k in range(5)) / 5 + .12
    sigue = lambda s: fin + .04 + .80 * (suave(s) - (fin + .04)) * (1 - tramo(s, 38.20, 38.34))      # la cámara lo acompaña al 80 %: recula un poco hacia la derecha sin salirse de cuadro
    t.camara([(37.45, lambda s: (1.85, sigue(s), .80), lambda s: (4.75, sigue(s), 1.09), 35.2), (38.18, lambda s: (1.95, sigue(s), .80), lambda s: (4.75, sigue(s), 1.09), 36.8),
              (38.34, (1.97, fin + .07, .80), (4.75, fin + .06, 1.10), 36.2), (38.45, (2.10, fin + .04, .81), (4.75, fin + .04, 1.115), 36.9, 0, "sale"), (38.72, (2.15, fin + .04, .81), (4.75, fin + .04, 1.115), 37.3)],
             golpes=[(37.76, .012), (38.01, .012), (38.23, .012)], pulso=.5)
    t.mundo(arbol=False, evitar=[(7.7, fin + .98, .5)], pisada=[(4.7, -1.8, 1.4), (4.7, -2.8, 1.4)])
    for nm in ("brizna_verde", "brizna_lima"):      # la misma hierba de noche del 25 (corte continuo)
        m = bpy.data.materials.get(nm)
        if m:
            for nodo in m.node_tree.nodes:
                if nodo.type == "VALTORGB":
                    for e in nodo.color_ramp.elements:
                        c_ = e.color; e.color = (c_[0] * .72, c_[1] * .63, c_[2] * 1.25 + .006, 1.)
    r = radar(t, x=8.45, y=fin + 1.10, giro=-60, escala=.94); marca(t, r, [(0, 6)]); luz_radar(t, y=fin + 1.05, fuerza=60)
    for o in uti._partes(r).partes.values():      # el panel sube en un poste más alto: desde el primer cuadro el 6 queda POR ENCIMA del sombrero
        if o.type == "MESH":
            o.data = o.data.copy()
            for v in o.data.vertices:
                if v.co.z > .6: v.co.z += 2.11
    z0 = suelo(4.75, -2.0)
    g = t.fig("sheriff", 4.75, Y0, giro=G, z=z0, cara="susto", cI=(.7, .5, -.6), cD=(-.7, .5, -.6)); g.parpadea = False
    manazas(g)
    zarpas = dict(mI=(.155, -.30, .82), mD=(-.135, -.33, .86), hI=(.1, -.55, -.83), hD=(-.1, -.55, -.83), pI=(0., .83, -.55), pD=(0., .83, -.55), dI=(.34, 0., 0.), dD=(.34, 0., 0.))
    g.pon(**zarpas, tiembla=.25, mira=(0., 0.), bw=.15, ba=.34)
    # por si alguien lo ve (17-26): encogido, ojos abiertos a cámara y la boca apretada de culpa
    g.en(37.90, .09, "rebote", mI=(.225, -.24, .84), mD=(-.215, -.27, .90), dI=(.62, 0., 0.), dD=(.62, 0., 0.), tiembla=0.)
    g.en(37.90, .07, "rebote", ojoE=1.30, pup=.95, bo=0., ba=0., bw=.13, bc=0., cejaH=.36, cejaA=-.2, sudor=1.)
    # los ojos van al aparato, vuelven a cámara y ENTONCES estira la sonrisa culpable
    g.en(38.36, .06, "sale", mira=(-.95, .40)).en(38.49, .05, "sale", mira=(0., 0.))
    g.en(38.555, .075, "rebote", ojoE=1.17, pup=1.3, bc=.62, bw=.39, ba=.50, bg=1., bd=1., by=-.02, cejaH=.26, cejaA=-.42)
    g.en(38.645, .05, "rebote", cejaH=.40)
    def atras(s):
        yb = donde(s)
        pie = {"I": Y0 + L / 2, "D": Y0 - L / 2}; alto = {"I": 0., "D": 0.}
        for i, (a, b, c) in enumerate(pasos):
            k = "IDI"[i]; pie[k] -= 2 * L * tramo(s, b - .03, c)
            alto[k] = max(alto[k], tramo(s, a, b, "sale") * (1 - tramo(s, c - .07, c, "entra")))
        alto["D"] = max(alto["D"], tramo(s, 38.235, 38.34, "rebote"))                  # solo cuando el otro pie ya pisa: y se queda con la rodilla en alto
        u = max(alto.values()); queda = tramo(s, 38.20, 38.29)
        cae = sum(min((s - c) / .05, 1.) * math.exp(-max(0., s - c - .05) * 16) for *_, c in pasos if s >= c)
        g.base["pos"] = (4.75, yb, z0 + .05 * u * (1 - queda)); g.base["giro"] = G + 30. * tramo(s, 38.21, 38.32)      # el cuerpo se abre a cámara: se ven las dos manos
        for k, sg in (("I", 1), ("D", -1)):
            h = alto[k]; dy = -(pie[k] - yb)
            tt = math.sin(s * 40.) * h * tramo(s, 38.06, 38.16)          # la pierna en alto tiembla
            g.base["f" + k] = (sg * .10, dy * (1 - h) - .24 * h + .014 * tt, .065 + .35 * h - .05 * u * (h == 0) + .022 * tt)
            g.base["punta" + k] = 30. + 18 * h
            g.base["r" + k] = (sg * .25, -1., .15 + .9 * h)
        g.base["cadera"] = .43 + .05 * u - .035 * cae - .03 * queda
        g.base["incl"] = (17. - 9 * u + 7 * cae, 0.)
        g.base["estira"] = 1 - .08 * cae + .04 * u * (1 - queda) - .05 * tramo(s, 38.33, 38.40, "rebote")
        # la cabeza: de perfil mirando el aparato… y en el remate, ENTERA a la cámara
        v = tramo(s, 37.82, 37.99, "lineal")                          # la cabeza llega en cuatro cuadros y se queda en el espectador
        lean = fg._rx(math.radians(g.base["incl"][0]))
        cam = t.cam.location
        h_cam = math.degrees(math.atan2(2.12 - 4.75, -(fin + .10 - yb)))
        yaw = (h_cam - g.base["giro"] + 180) % 360 - 180
        yaw = (38. + 11. * math.sin(math.pi * tramo(s, 37.79, 37.91, "lineal"))) * (1 - v) + yaw * v      # antes de volverse, un golpecito al otro lado
        cab_pit = 3. + 4. * math.sin(s * 17) * (1 - v) - 2. * v
        lad = 9. * tramo(s, 38.34, 38.42, "rebote")
        M = lean.T @ fg._rz(math.radians(yaw)) @ fg._rx(math.radians(-cab_pit)) @ fg._ry(math.radians(lad))
        g.base["cab"] = (math.degrees(math.atan2(-M[0, 1], M[1, 1])), -math.degrees(math.asin(max(-1, min(1, M[2, 1])))), math.degrees(math.atan2(-M[2, 0], M[2, 2])))
        salto = sum(math.exp(-max(0., s - c) * 12) * math.sin(min(max(s - c, 0.) / .12, 1.) * math.pi) for *_, c in pasos)
        g.base["gorro"] = (.09 * salto + .02 * v, 5. * salto - 4. * v, 5. * lad / 9.)
    t.cada.append(atras)
    # la cadera de la pierna levantada asomaba como un bulto bajo el cinturón: sus primeros anillos se meten dentro del tronco
    def mete_cadera(s, fig):
        for lado in "ID":
            h = min(max((fig.base["f" + lado][2] - .08) / .25, 0.), 1.)
            if h <= 0.: continue
            for m_ in (fig.z, fig.h):
                i0, n_, m = m_.rango["pierna" + lado]
                R_ = m_.co[i0:i0 + n_ * m].reshape(n_, m, 3)
                for k in range(5):
                    w = h * (1 - k / 5.)
                    c = R_[k].mean(0)
                    R_[k] = c + (R_[k] - c) * (1 - .55 * w) + np.array((0., 0., .05 * w))
                m_.subir()
    g.extras.append(mete_cadera)
    noche(g, (-.72, .66, .25), (.15, -1., .35))
    luz_area("luna", (1.4, -5.6, 4.2), (4.7, -3, .8), 2., 430, "#9FC4FF").visible_camera = False


@plano("28", 38.72, 39.80, clima="noche", lugar="radar de noche", tipo="general", camara="travelling", angulo="contrapicado de frente",
       que="El sheriff esprinta feliz como un niño, con los brazos de avión y el sombrero volando")
def p28(t):
    t.luz(az=20, al=32, giro=190)
    y = lambda s: -8.2 + 7.6 * (s - 38.72)
    t.camara([(38.72, lambda s: (3.00, y(s) + 3.10, .60), lambda s: (4.38, y(s), 1.02), 37), (38.86, lambda s: (3.04, y(s) + 3.00, .60), lambda s: (4.38, y(s), 1.10), 36, -2),
              (39.80, lambda s: (3.32, y(s) + 2.72, .60), lambda s: (4.40, y(s), 1.12), 36, -7, "suave")], pulso=3., golpes=[(38.82, .03), (39.0, .022), (39.2, .022), (39.4, .022), (39.6, .022)])
    t.mundo(arbol=False, pisada=[(4.4, -7, 1.6), (4.4, -4, 1.6), (4.4, -1, 1.6)])
    for nm in ("brizna_verde", "brizna_lima"):      # la misma hierba de noche de los planos 22 a 27
        m = bpy.data.materials.get(nm)
        if m:
            for nodo in m.node_tree.nodes:
                if nodo.type == "VALTORGB":
                    for e in nodo.color_ramp.elements:
                        c_ = e.color; e.color = (c_[0] * .72, c_[1] * .63, c_[2] * 1.25 + .006, 1.)
    # el motivo de la carrera: el radar, detrás, sumándole velocidad. Viaja con la toma para que la cifra se lea de principio a fin
    rd = radar(t, x=4.66, y=y(38.72) - 3.28, giro=197, escala=1.30)
    for o in uti._partes(rd).partes.values():
        if o.type == "MESH":
            o.data = o.data.copy()
            for v in o.data.vertices:
                if v.co.z > .6: v.co.z += 1.22
    marca(t, rd, [(0, 6), (38.985, 11), (39.19, 15), (39.45, 19)])
    def radar_va(s):
        salta = sum(math.exp(-(s - q) * 16) * math.cos((s - q) * 34) for q in (38.985, 39.19, 39.45) if s >= q)      # un respingo con cada cifra
        return dict(location=(4.66 - .06 * (s - 38.72), y(s) - 3.28, -.34), scale=(1.30 * (1 + .075 * salta),) * 3)
    t.anima(rd.raiz, radar_va)
    ms = bpy.data.materials.get("suelo")                                      # el arcén, azul de noche
    if ms:
        n_, l_ = ms.node_tree.nodes, ms.node_tree.links; base = n_["Principled BSDF"].inputs["Base Color"]
        mu = n_.new("ShaderNodeMix"); mu.data_type = "RGBA"; mu.blend_type = "MULTIPLY"; mu.inputs[0].default_value = 1.
        l_.new(base.links[0].from_socket, mu.inputs[6]); mu.inputs[7].default_value = (.36, .50, .92, 1.); l_.new(mu.outputs[2], base)
    g = t.fig("sheriff", 4.4, -8.2, giro=180, cara="ilusion", incl=(20., 0.), gorro=(.02, 17., 0.), hI=(1., -.1, .25), hD=(-1., -.1, .25), pI=(0., -1., .2), pD=(0., -1., .2), dI=(.05, 0., 0.), dD=(.05, 0., 0.))
    g.camina(38.4, 40.2, (4.4, y(38.4)), (4.4, y(40.2)), 9, .36, False); g.parpadea = False
    g.en(38.82, .08, "rebote", cara="ilusion", ba=.62, bw=.34)                                                            # arranca con la boca de par en par
    g.en(39.02, .08, "rebote", cara="feliz", ba=.56, bw=.36).en(39.18, .08, "rebote", cara="ilusion", pup=1.5, ojoE=1.2, ba=.68, bw=.35)
    g.en(39.48, .08, "rebote", cara="feliz", ba=.62, bw=.37)
    def alegre(s):
        a = math.sin(s * 26); b = math.sin((s - 38.82) * 8.6)                 # b: el avión alabea de un lado a otro
        f = 5. * (s - 38.4); d = f - round(f); pisa = math.exp(-(d / .16) ** 2)      # pisa: 1 en cada apoyo
        arr = tramo(s, 38.80, 38.90, "sale")                                        # tres cuadros de anticipación: agazapado, brazos atrás
        g.base["estira"] = (.82 + .22 * arr) - .10 * pisa * arr
        g.base["cadera"] = .46 - .045 * pisa - .09 * (1 - arr)
        g.base["cab"] = (5 * a, 8. + 6. * pisa, 9 * b); g.base["incl"] = (18. + 14. * (1 - arr), 13. * b * arr)
        g.base["mI"] = (.60 - .14 * (1 - arr), -.06 + .26 * (1 - arr), 1.00 + .27 * b * arr + .06 * a - .30 * (1 - arr))
        g.base["mD"] = (-.60 + .14 * (1 - arr), -.06 + .26 * (1 - arr), 1.00 - .27 * b * arr + .06 * a - .30 * (1 - arr))      # brazos de avión: suben y bajan como alas
        g.base["cI"] = (0., .5, -1.); g.base["cD"] = (0., .5, -1.)
    t.cada.append(alegre)
    def vuela(s, f):                                                          # sale volando hacia atrás con un arco limpio: él ni se entera
        h = max(0., s - 39.02)                                             # despega justo antes de «corre»
        if not h or not f.sombrero: return
        u = min(h / 1.12, 1.3); k = fg.CURVAS["sale"](min(h / .20, 1.))
        C = f.cab_mundo.translation + Vector((0, 0, .26))
        Mc = t.cam.matrix_world.copy(); q = Mc.inverted() @ C; d = -q.z            # el arco se traza en pantalla: arriba, a la izquierda y cada vez más lejos
        sx, sy = q.x / d - .116 * fg.CURVAS["sale"](min(h / .10, 1.)) - .06 * u - 2.4 * max(0., u - .24), q.y / d + .030 * k + .40 * u - .20 * u * u
        d2 = d * (1 + .85 * u)
        D = Mc @ Vector((sx * d2, sy * d2, -d2))
        eje = (Mc.to_3x3() @ Vector((0, 0, 1))).normalized()
        giro = Matrix.Rotation(math.radians(80 * u + 14 * k + 600 * max(0., u - .24)), 4, eje) @ Matrix.Rotation(math.radians(-28 * k), 4, "X")
        M = Matrix.Translation(D) @ giro @ Matrix.Translation(-C)
        for o in f.sombrero: o.matrix_world = M @ o.matrix_world
    g.extras.append(vuela)
    for i, n in enumerate((2, 3, 4, 5, 6, 7)):                                  # una bocanada de polvo en cada apoyo: los pies pesan
        sq = 38.4 + n / 5.
        fx.polvo_impacto((4.4 + (.10 if n % 2 else -.10), y(sq) + .62, .03), t.c(sq), radio=.30, color="#54678F", semilla=3 + i)
    viaja = lambda nombre, d, hacia, tam, vatios, color: (lambda l: (t.anima(l, lambda s: dict(location=(4.4 + d[0], y(s) + d[1], d[2]))), setattr(l, "visible_camera", False), setattr(l, "visible_glossy", False), l)[-1])(
        luz_area(nombre, (4.4 + d[0], y(38.72) + d[1], d[2]), (4.4, y(38.72), hacia), tam, vatios, color))
    viaja("llave", (-1.9, 2.3, 2.3), 1.0, 1.6, 80, "#C4D4FF")                  # las luces corren con él: la noche no cambia de principio a fin
    viaja("luna", (2.6, -1.6, 3.0), 1.1, 1.4, 250, "#7FA8FF")
    viaja("ambar", (-.1, -2.2, 2.6), 1.0, 1.0, 95, AMBAR)                      # el ámbar del panel le cae por la espalda
    noche(g, (-.40, .80, .42), (.95, -.10, .30))
    for m in {h.material for o in [g.z.o, g.c.o, *g.sombrero] for h in o.material_slots if h.material and h.material.name.endswith("_noche")}:
        n, l = m.node_tree.nodes, m.node_tree.links      # canto ámbar en el lado del radar
        b_ = mira_hacia(m.node_tree, (-.72, -.55, .42), .30, .70)
        fa = de_canto(m.node_tree, .30, .72)
        k = n.new("ShaderNodeMath"); k.operation = "MULTIPLY"; l.new(b_.outputs[0], k.inputs[0]); l.new(fa.outputs[0], k.inputs[1])
        e = n.new("ShaderNodeEmission"); e.inputs[0].default_value = mat._color("#FF8A0C"); l.new(k.outputs[0], e.inputs[1])
        sal = n["Material Output"].inputs["Surface"]; suma = n.new("ShaderNodeAddShader"); l.new(sal.links[0].from_socket, suma.inputs[0]); l.new(e.outputs[0], suma.inputs[1]); l.new(suma.outputs[0], sal)
    # líneas de velocidad propias: pocas y pegadas a las esquinas, lejos de la cara, de las manos y de la cifra
    ANG = (132., 207., 222., 238., 303., 318., 334.)
    esq = t.cam.data.view_frame(scene=bpy.context.scene); kk = 1.0 / -esq[0].z; mx, my = abs(esq[0].x * kk), abs(esq[0].y * kk)
    raiz_v = fx._vacio("fx_veloz28", t.cam, (0, 0, -1.0))
    me = fx._malla("fx_veloz28", [(0, 0, 0)] * (len(ANG) * 3), [(3 * i, 3 * i + 1, 3 * i + 2) for i in range(len(ANG))], fx._plano("#C9DCFF", .62))
    fx._obj("fx_veloz28", me, raiz_v, sombra=False)
    def rayas(f):
        rng = random.Random(2800 + int(f) // 2); v = []
        for a_ in ANG:
            a_ = math.radians(a_ + rng.uniform(-5, 5))
            cx, cy = math.cos(a_), math.sin(a_); r_ = 1 / max(abs(cx), abs(cy))              # hasta el borde del cuadro
            ex, ey = cx * r_ * mx, cy * r_ * my; dentro = rng.uniform(.80, .92); w = rng.uniform(.005, .012) * mx * 2
            largo = math.hypot(ex, ey); px, py = -ey / largo * w, ex / largo * w
            v += [(ex * dentro, ey * dentro, 0), (ex * 1.15 + px, ey * 1.15 + py, 0), (ex * 1.15 - px, ey * 1.15 - py, 0)]
        fx._mover(me, v)
    fx._registrar(rayas)


# ─────────────────────────────────────────────── 13. ¿Cómo terminó así? Se llama ley de Goodhart.
@plano("29", 39.80, 40.95, clima="manana", lugar="puesto de jugos", tipo="general", camara="dolly",
       que="De mañana, el sheriff aparece rendido y feliz al pie de la pizarra, donde alguien apuntó: sheriff, diecinueve")
def p29(t):
    t.luz(az=262, al=17, giro=4)
    t.sol.data.color = (1.0, .56, .24); t.sol.data.energy = 8.0          # mañana: sol bajo y dorado, sombras largas (el 30 va con sol alto)
    X, Y = -5.4, -3.2; z = suelo(X, Y)
    H = .76                                                              # caballete más alto: la fila roja queda por encima del sombrero
    t.camara([(39.8, (X - .86, Y - 3.50, z + .98), (X + .045, Y, z + 1.268), 34.8, -5), (40.30, (X - .82, Y - 3.26, z + .96), (X + .025, Y, z + 1.180), 34.8, -4, "suave"),
              (40.95, (X - .78, Y - 3.27, z + .96), (X + .012, Y, z + 1.176), 34.8, -3, "suave")], apertura=4.0, foco=(X - .15, Y - .6, z + 1.0), pulso=.6)
    t.mundo(arbol=False, pisada=[(X - .2, Y - .9, 1.1), (X, Y - 1.8, 1.0), (X + .7, Y + .5, .8)])
    p = pizarra(extra=("5", "SHERIFF", "19", "")); p.poner(X, Y, z + H, math.radians(12), 1.07)
    for o in p.raiz.children:                                            # las patas bajan hasta el suelo
        if o.name.startswith("pro_pizarra_pata"):
            for v in o.data.vertices:
                if v.co.z < .5: v.co.z -= H / 1.07
        if o.name.startswith("pro_pizarra_pataTrue"):                    # la pata derecha, recogida tras el sheriff: no parte la cara del de la grúa
            for v in o.data.vertices: v.co.x -= .36
    xs = [v.co.x for o in p.letras[4] for v in o.data.vertices]; a, b = min(xs), max(xs); k = 1.38 / (b - a)
    for o in p.letras[4]:                                                # «5 SHERIFF 19», apuntado en grande
        for v in o.data.vertices:
            v.co.x = (v.co.x - a) * k - .69; v.co.z = (v.co.z - p.z[4]) * k + p.z[4] + .040; v.co.y -= .004
    for o in p.raiz.children:                                            # filas más juntas: «RÉCORDS» entra entero sin achicar la roja
        q = o.name.replace("pro_pizarra_", "").split(".")[0]
        if q[:1] == "f" and q[1] in "0123":
            i = int(q[1]); dz = p.z[4] + .252 + (3 - i) * .172 - p.z[i]
            for v in o.data.vertices: v.co.z += dz
        elif q in ("titulo", "raya"):
            for v in o.data.vertices: v.co.z -= .050 if q == "titulo" else .062
        elif q in ("marco", "tabla"):
            for v in o.data.vertices:
                if v.co.z > 1.6: v.co.z -= .064
    for o in p.letras[4]:                                                # tiza roja recién puesta: la que más brilla
        o.data.materials[0] = mat.pbr("pro_tiza_ro_viva", "#FF4A2E", rugosidad=.95, emision="#FF4A2E", fuerza=.95)
    g = t.fig("sheriff", X - .20, Y - .66, pose="sentado", cara="ko", giro=-6, cab=(0., 10., 15.), gorro=(.05, 14., 17.), sudor=1., incl=(-6., -5.)); g.parpadea = False
    g.simbolo(0, 40.06, "espiral"); g.en(40.22, .08, "suave", sudor=.9)                                   # aún suda: rendido
    va = vaso("#FF7000"); g.agarra(va.raiz, "I", Matrix.Translation((.042, .000, -.095)) @ Matrix.Scale(1.45, 4))   # X local = palma: el vaso queda fuera del guante
    for o in va.raiz.children:
        if o.name.startswith("pro_vaso_vidrio"): o.data.materials[0].node_tree.nodes["Principled BSDF"].inputs["Alpha"].default_value = .10
        if o.name.startswith("pro_vaso_vidrio"):                            # sin brillo de barniz: el jugo se veía rosa, como un batido
            for k_ in ("Coat Weight", "Specular IOR Level"): o.data.materials[0].node_tree.nodes["Principled BSDF"].inputs[k_].default_value = 0.
        if o.name.startswith("pro_vaso_jugo"):
            o.data.materials[0] = mat.pbr("pro_jugo_naranja", "#C25400", rugosidad=.7, emision="#FF6A00", fuerza=.22)
            for v in o.data.vertices: v.co.x *= 1.11; v.co.y *= 1.11          # el jugo asoma a ras del vidrio: color limpio, sin velo
        if o.name.startswith("pro_vaso_rodaja"):                           # la rodaja, del lado que se ve (detrás del guante parecía una pulsera)
            for v in o.data.vertices: v.co.x += .080
    g.pon(mI=(.40, -.34, .34), hI=(-.12, -1., 0.), pI=(-1., .12, 0.), dI=(.52, .25, 0.))
    g.en(40.04, .16, "rebote", cara="ilusion", pup=1.55, cab=(-4., -2., -7.), gorro=(.02, 4., -10.), incl=(-5., 3.), ojoE=1.2, ba=.55, bw=.33)
    g.en(40.045, .015, "sale", ojo=.08).en(40.105, .025, "sale", ojo=1.0)                                    # parpadeo: de las espirales a la ilusión
    # el dedo va al renglón rojo: dos toques de verdad contra la tabla
    Zr = z + H
    def dedo(atras=0.):
        """Muñeca para que la yema quede bajo el «5» de la fila roja; `atras` la separa de la tabla."""
        d = Vector((-.16, .30, .94)).normalized(); punta = Vector((X - .648, Y - .165 - atras, Zr + .726 * 1.07 + .060 - .55 * atras))
        return dict(mD=aqui(g, 40.3, tuple(punta - d * .165)), hD=(-.16, .30, .94), pD=(.25, .96, -.25), dD=(1., 1., 1.), cD=(-1., .1, -.5))
    g.en(40.015, .175, "suave", **dedo(.30), estira=1.06)
    g.en(40.20, .06, "entra", **dedo(0.), cab=(-10., 2., -12.), incl=(-7., 7.), estira=.96)                  # toc
    g.en(40.27, .05, "sale", **dedo(.22), cab=(-5., -2., -8.), estira=1.03)
    g.en(40.34, .06, "entra", **dedo(0.), cab=(-11., 2., -12.), incl=(-7., 7.), estira=.96)                  # toc
    g.en(40.415, .08, "suave", mD=(-.36, -.34, .56), hD=(.35, -.55, .75), pD=(.9, .3, -.1), dD=(.4, .2, 0.), cD=(-1., .2, -.5))     # la otra mano baja al vaso
    g.en(40.495, .09, "suave", mD=(.035, -.37, .50), hD=(.93, -.20, .30), pD=(0., .15, 1.), dD=(.35, .15, 0.), cD=(-.9, -.1, -.6))   # y lo acuna mientras traga
    g.en(40.44, .11, "suave", cab=(2., 6., -4.), estira=1.0)
    g.en(40.34, .11, "suave", mI=(.14, -.34, .575), cI=(1., -.35, -.75), incl=(-3., 2.))       # sube el jugo a la pajita
    g.en(40.40, .05, "suave", cara="silba", bw=.075, ba=.11, sudor=.8)                          # el morrito, antes de que llegue la pajita
    g.en(40.58, .08, "suave", cab=(3., 12., -4.), estira=1.025).en(40.68, .08, "suave", cab=(3., 9., -5.), estira=.99).en(40.76, .06, "suave", cab=(3., 12., -4.), estira=1.02)   # dos tragos: la cabeza cabecea
    g.en(40.83, .08, "rebote", cara="feliz", mI=(.34, -.34, .40), mD=(-.40, -.20, .14), hD=(-.35, -.35, -.87), pD=(.25, -.95, .15), dD=(.12, 0., 0.), cD=(-.9, .5, -.1), cab=(6., -3., -9.), incl=(-9., 4.), estira=1.0, gorro=(.0, 6., -15.))   # «aaah», rendido contra la pata
    br_ = tuple(p.raiz.location)
    def toc(s):
        k = sum(math.exp(-(s - q) * 13) * math.sin((s - q) * 46) for q in (40.262, 40.402) if s > q)
        return dict(location=(br_[0], br_[1] + .030 * k, br_[2] + .012 * k), rotation_euler=(math.radians(1.6 * k), math.radians(1.1 * k), math.radians(12)))
    t.anima(p.raiz, toc)
    for q in (40.262, 40.402):
        brillo(t, (X - .735, Y - .23, Zr + .724 * 1.07 + .075), q - .015, tam=.11, dura=.13, color="#FFF2A0")
    paja = next(o for o in va.raiz.children if o.name.startswith("pro_vaso_pajita"))
    jugo = next(o for o in va.raiz.children if o.name.startswith("pro_vaso_jugo"))
    lleno = [v.co.copy() for v in jugo.data.vertices]
    def tubito(punta, k):                                                    # pajita de fuelle: sale recta del vaso y dobla hacia la boca
        p0, p1 = Vector((.0, .0, .03)), Vector((.010, .0, .140))
        c = p1.lerp(punta, .45) + Vector((0, 0, .030 * k))
        pts = [p0, p1] + [p1 * (1 - u) ** 2 + c * 2 * u * (1 - u) + punta * u ** 2 for u in (.25, .5, .75, 1.)]
        return uti.tubo(pts, .0055, 8)
    V_, F_ = tubito(Vector((.030, .0, .190)), 0.)
    tmp = bib.malla("pro_pajita_fuelle", V_, F_, paja.data.materials[0], t.s.collection, None, True); paja.data = tmp.data; bpy.data.objects.remove(tmp)
    def sorbe(s, f):
        k = tramo(s, 40.45, 40.52) * (1 - tramo(s, 40.83, 40.89))
        boca = f.z.o.matrix_world @ Vector(f._proy(np.array(0.), np.array(-.462), -.012))      # un pelo dentro de la boca
        dentro = va.raiz.matrix_world.inverted() @ boca
        V_, _ = tubito(Vector((.030, .0, .190)).lerp(dentro, k), k)
        paja.data.vertices.foreach_set("co", np.asarray(V_, np.float32).ravel()); paja.data.update()
        baja = 1 - .50 * tramo(s, 40.52, 40.82, "lineal")                    # el jugo baja mientras sorbe
        for v, c0 in zip(jugo.data.vertices, lleno): v.co.z = .012 + (c0.z - .012) * baja if c0.z > .013 else c0.z
        jugo.data.update()
    g.extras.append(sorbe)
    sol_bajo = luz_area("manana", (X - 3.2, Y - 1.2, z + .9), (X, Y - .4, z + 1.0), 1.4, 90, "#FF9A3C"); sol_bajo.visible_camera = sol_bajo.visible_glossy = False
    r = t.fig("gruero", X + 1.57, Y + 1.36, giro=-24, cara="duda", escala=.96, cab=(8., -2., 12.), incl=(4., -5.), fI=(.13, .0, 0.), fD=(-.13, .0, 0.), mI=(.24, -.12, .62), cI=(1., .3, 0.), hI=(-.6, -.4, -.5), mD=(-.07, -.33, .98), hD=(0., -.4, 1.), pD=(1., 0., 0.), dD=(.8, .4, 0.))
    r.en(40.30, .10, "rebote", cara="feliz", ba=.72, bw=.36, cab=(-8., -8., -13.), incl=(-7., -4.), estira=1.05,
         mD=(-.41, -.35, .90), hD=(-.6, -.8, -.1), pD=(0., 0., -1.), dD=(1., .0, 1.), cD=(-.6, .4, -.7), mI=(.12, -.27, .60), hI=(-1., -.1, -.2), dI=(.3, .2, 0.))      # carcajada: señala al sheriff y se agarra la barriga
    zr = float(r.base["pos"][2])
    def rie(s):
        if s < 40.34: return
        k = math.sin((s - 40.34) * 34)
        r.base["estira"] = 1.0 + .07 * k; r.base["cab"] = (-6. + 4 * k, -2. + 10. * k, -13.); r.base["incl"] = (-1. + 8. * k, -4.)
        r.base["pos"] = (X + 1.57, Y + 1.36, zr + .045 * max(0., k))
    t.cada.append(rie)


@plano("30", 40.95, 43.05, clima="manana", lugar="puesto de jugos", tipo="medio", camara="dolly",
       que="El ejecutivo, de profesor, golpea con el puntero una pizarra donde la medida se convierte en meta")
def p30(t):
    t.luz(az=196, al=38, giro=4)
    X, Y = -5.4, -3.2; z = suelo(X, Y); H = .24                     # caballete más alto: llena el cuadro y el profesor llega a MEDIDA desde abajo
    t.camara([(40.95, (X + .50, Y - 3.00, z + .58), (X + .30, Y, z + 1.16), 27.8), (42.25, (X + .50, Y - 2.95, z + .58), (X + .30, Y, z + 1.16), 27.8),
              (42.81, (X + 1.04, Y - 2.80, z + .90), (X + .29, Y, z + 1.10), 30.2, 0, "suave"), (43.05, (X + 1.05, Y - 2.77, z + .90), (X + .29, Y, z + 1.10), 30.6)],   # desde «Goodhart» empuja hacia META y la medalla
             golpes=[(41.105, .09), (41.917, .045), (42.775, .06)])
    t.mundo(arbol=False, pisada=[(-5.2, -4.4, 2.0)])
    p = pizarra((), "LEY DE GOODHART"); p.poner(X, Y, z + H)
    for o in p.raiz.children:                                            # las patas bajan hasta el suelo
        if o.name.startswith("pro_pizarra_pata"):
            for v in o.data.vertices:
                if v.co.z < .5: v.co.z -= H
        elif o.name.startswith(("pro_pizarra_marco", "pro_pizarra_tabla", "pro_pizarra_canto")):      # tabla algo más estrecha: todo lo demás se ve más grande
            for v in o.data.vertices: v.co.x -= math.copysign(.10, v.co.x) if abs(v.co.x) > .3 else 0.
    ti, am = mat.pbr("pro_tiza", "#FBF7EA"), mat.pbr("pro_tiza_am", "#FFD23A")
    meta_m = mat.pbr("pro_tiza_meta", "#FFD23A", emision="#FFC21A", fuerza=.001)
    b_ = tuple(p.raiz.location)
    def tiembla_tabla(s):
        k = sum(a_ * math.exp(-(s - q) * 9) * math.sin((s - q) * 40) for q, a_ in ((41.105, 1.0), (41.917, 1.25), (42.775, .80)) if s > q)
        return dict(location=(b_[0] - .035 * k, b_[1] + .03 * k, b_[2] + .012 * k), rotation_euler=(math.radians(3.5 * k), math.radians(-3.0 * k), 0))
    t.anima(p.raiz, tiembla_tabla)
    def pega(n, g_, m):
        o = bib.malla("pro_ley_" + n, g_[0], g_[1], m, t.s.collection); o.parent = p.raiz; return o
    # dibujos a la izquierda, palabras a la derecha: la vara llega a MEDIDA sin cruzar nada
    a = pega("a", uti.texto("MEDIDA", .215, .006, "Rubik-700.ttf", ancho=.635, centro=(.05, -.012, 1.54)), ti)
    f = pega("f", uti.prisma([(.01, 1.40), (.09, 1.40), (.09, 1.22), (.17, 1.22), (.05, 1.09), (-.07, 1.22), (.01, 1.22)], -.012, -.006), am)
    b = pega("b", uti.texto("META", .29, .006, "Rubik-700.ttf", ancho=.635, centro=(.05, -.012, .90)), meta_m)
    dib = lambda *gs: (sum((list(g_[0]) for g_ in gs), []), [tuple(k + sum(len(h_[0]) for h_ in gs[:i]) for k in ca) for i, g_ in enumerate(gs) for ca in g_[1]])
    marco = lambda x0, x1, z0, z1, w: [uti.prisma([(u0, v0), (u1, v0), (u1, v1), (u0, v1)], -.012, -.006) for u0, u1, v0, v1 in ((x0, x1, z0, z0 + w), (x0, x1, z1 - w, z1), (x0, x0 + w, z0, z1), (x1 - w, x1, z0, z1))]
    ra = pega("ra", dib(*marco(-.608, -.352, 1.47, 1.71, .018), uti.prisma([(-.491, 1.33), (-.469, 1.33), (-.469, 1.47), (-.491, 1.47)], -.012, -.006), uti.texto("30", .115, .006, "Rubik-700.ttf", centro=(-.48, -.012, 1.59))), ti)      # el radar, dibujado con tiza
    q_ = lambda x0, z0, l: uti.prisma([(x0, z0), (x0 + l, z0), (x0 + l, z0 + l), (x0, z0 + l)], -.012, -.006)
    ba = pega("ba", dib(uti.prisma([(-.612, .72), (-.590, .72), (-.590, 1.09), (-.612, 1.09)], -.012, -.006), *marco(-.590, -.354, .905, 1.09, .011), *[q_(-.590 + .059 * i, .905 + .0617 * j, .059) for i in range(4) for j in range(3) if (i + j) % 2 == 0]), am)
    recoge = lambda s: 1. - .14 * tramo(s, 42.25, 42.75)                  # al empujar la cámara, lo de arriba se recoge hacia el centro y no lo corta el borde
    def brota(o, s0, cx, cz):                                            # la tiza salta a la pizarra desde su propio centro, con rebote
        def q(s):
            k = 1.0001 if s >= s0 + .2 else max(.0001, .45 + .55 * tramo(s, s0, s0 + .2, "rebote")) if s >= s0 else .0001
            return dict(location=(cx * (1 - k) * recoge(s), -.012 * (1 - k), cz * (1 - k)), scale=(k * recoge(s), k, k))
        t.anima(o, q)
    for o in p.raiz.children:
        if o.name.startswith(("pro_pizarra_titulo", "pro_pizarra_raya")):
            t.anima(o, lambda s: dict(location=(0., 0., 0.), scale=(recoge(s), 1., 1.)))
    brota(a, 41.10, .05, 1.54); brota(ra, 41.17, -.48, 1.55)
    def meta_crece(s):                                                   # sale de la tiza y, con el ultimo golpe, se sale de la pizarra
        k = 1.0001 if s >= 41.965 else max(.0001, .40 + .60 * tramo(s, 41.905, 41.965, "rebote")) if s >= 41.905 else .0001
        u = tramo(s, 42.775, 42.90, "rebote") if s > 42.775 else 0.
        hz = s - 41.917                                                  # salta de tamaño con el puntero encima
        salta = .24 * min(1., (hz + .012) / .045) * math.exp(-max(0., hz - .08) * 9) * math.cos(max(0., hz - .08) * 24) if hz > -.012 else 0.
        k *= (1 + salta * (1 - u)) * (1 + .21 * u)
        return dict(location=(.05 * (1 - k) - .075 * u, -.012 * (1 - k) - .075 * u - .012 * salta, .90 * (1 - k)), scale=(k, k, k))
    t.anima(b, meta_crece)
    def bandera(s):                                                      # la bandera se hace a un lado para dejarle sitio
        k = 1.0001 if s >= 42.10 else max(.0001, .45 + .55 * tramo(s, 41.938, 42.10, "rebote")) if s >= 41.938 else .0001
        u = tramo(s, 42.775, 42.905, "suave") if s > 42.775 else 0.     # en el ultimo golpe salta y se clava encima de la M: conquistada
        if u > 0:
            k = 1. - .33 * u
            return dict(location=(-.601 + .304 * u + .601 * k, -.012 - .07 * u + .012 * k, .72 + .335 * u + .17 * math.sin(math.pi * u) - .72 * k), scale=(k, k, k))
        return dict(location=(-.475 * (1 - k), -.012 * (1 - k), .92 * (1 - k)), scale=(k, k, k))
    t.anima(ba, bandera)
    def enciende(s):
        h = s - 42.775
        meta_m.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value = (.55 + 1.9 * math.exp(-h * 14)) * min(1., h / .02) if h > 0 else .001
    t.cada.append(enciende)
    def baja(s):                                                         # la flecha se dibuja sola, de arriba abajo
        k = max(.0001, tramo(s, 41.34, 41.90, "suave"))
        return dict(location=(0, 0, 1.40 * (1 - k)), scale=(1 if s > 41.34 else .0001, 1, k))
    t.anima(f, baja)
    # el profesor: la punta de la vara sigue un recorrido exacto sobre la pizarra y la mano va detrás
    E, GX, GY, giro = 1.14, X + .825, Y - .50, -6
    corre = Vector((GX - (X + .99), GY - (Y - .42), 0.))                  # las marcas de la mano van con el profesor
    g = t.fig("ejecutivo", GX, GY, giro=giro, cara="concentrado", sudor=0., escala=E, mI=(.20, -.16, .62)); g.parpadea = False
    W_ = lambda q: Vector((X + q[0], Y + q[1], z + H + q[2]))            # coordenadas de la pizarra -> mundo
    gz = float(g.base["pos"][2])                                          # saltito hacia META mientras la cámara empuja: la cara entra entera en el cuadro final
    g.en(42.47, .07, "sale", pos=(GX - .03, GY, gz + .07)).en(42.54, .08, "entra", pos=(GX - .06, GY, gz))
    def mano(seg, pos, punta):
        """Mano derecha en `pos` empuñando la vara hacia `punta` (las dos en coordenadas de la pizarra)."""
        d = (W_(punta) - (W_(pos) + corre)).normalized(); arriba = Vector((0, 0, 1)); fd = (arriba - d * arriba.dot(d)).normalized()
        return dict(mD=aqui(g, seg, tuple(W_(pos) + corre)), hD=tuple(fd), pD=tuple(d.cross(fd)), dD=(1., 1., 0.), cD=(-.8, .1, -.6))
    M1, M2 = (.375, -.035, 1.520), (.405, -.085, .800)                  # el final de MEDIDA y el de META
    atras1, atras2 = (.70, -.62, 1.86), (.55, -.62, 1.32)
    PUNTA = [(40.95, (.74, -.55, 1.78), "suave"), (40.99, atras1, "sale"), (41.06, M1, "entra"), (41.20, (.43, -.44, 1.08), "suave"),
             (41.59, atras2, "suave"), (41.79, (.62, -.62, 1.30), "suave"), (41.872, M2, "entra"), (42.06, (.22, -.52, .56), "suave"), (42.42, (.34, -.50, 1.00), "suave"), (42.60, (.57, -.62, 1.60), "suave"), (42.73, M2, "entra"), (42.86, (.30, -.30, .66), "suave")]
    def punta_en(s):
        v = Vector((.74, -.55, 1.78))
        for i, (q, obj, cur) in enumerate(PUNTA):
            if s < q: break
            dur = .045 if cur == "entra" else (.13 if q > 42. else .075)
            hasta = min(s, PUNTA[i + 1][0]) if i + 1 < len(PUNTA) else s
            v = v.lerp(Vector(obj), fg.CURVAS[cur](min(max((hasta - q) / dur, 0), 1)))
        return v
    r_, pon = _pieza("pro_puntero")
    puntos = [(0., 0., -.030 + .93 * i / 20) for i in range(21)]        # sin culata: no atraviesa el codo
    vv, vf = uti.tubo(puntos, 0.0145, 12); vara_o = pon("vara", (vv, vf), mat.pbr("pro_vara_clara", "#F6D9A0", rugosidad=.5, emision="#F6D9A0", fuerza=.22), True)
    vt, ft = uti.tubo([(0., 0., .855), (0., 0., .895), (0., 0., .935)], .0205, 12); tiza_o = pon("punta", (vt, ft), mat.pbr("pro_tiza_punta", "#FFFFFF", rugosidad=.9, emision="#FFFFFF", fuerza=.45), True)
    tinta_m = mat.pbr("pro_vara_tinta", "#0B0808", rugosidad=1.0)          # contorno: un tubo negro más gordo, justo detrás
    ct, cf = uti.tubo([(0., .036, .060 + .894 * i / 20) for i in range(21)], 0.0305, 12); canto_o = pon("canto", (ct, cf), tinta_m); canto_o.visible_shadow = False
    base0 = {o: np.asarray([v.co[:] for v in o.data.vertices], np.float32) for o in (vara_o, tiza_o, canto_o)}
    g.agarra(r_, "D", None, 1e9, 1e9)
    def empuna(s, f_):
        h_ = f_.mano_mundo("D").translation
        w_ = tramo(s, 41.84, 41.90, "suave") * (1 - tramo(s, 42.04, 42.12, "suave"))      # en el golpe el antebrazo la tapaba: sale por el costado del puño, por delante de la manga
        if w_: h_ = h_ + (t.cam.matrix_world.to_3x3() @ Vector((-.062, .012, .075))) * w_
        d = W_(punta_en(s)) - h_; L = d.length; d.normalize()
        ojo = (t.cam.matrix_world.translation - h_).normalized()
        ex = d.cross(ojo).normalized(); ey = d.cross(ex)
        M = Matrix(((ex.x, ey.x, d.x, h_.x), (ex.y, ey.y, d.y, h_.y), (ex.z, ey.z, d.z, h_.z), (0, 0, 0, 1)))
        r_.matrix_world = M @ Matrix.Diagonal((E, E, L / .93, 1))
        comba = sum(a_ * math.exp(-(s - q) * 9) * math.sin((s - q) * 36) for q, a_ in ((41.105, .09), (42.775, .09)) if s > q)      # la vara cimbrea tras el golpe
        for o, c0 in base0.items():
            c = c0.copy(); u = np.clip(c[:, 2] / .93, 0, 1); c[:, 0] += comba * np.sin(u * math.pi) * 1.0
            o.data.vertices.foreach_set("co", c.ravel()); o.data.update()
    g.extras.append(empuna)
    g.pon(**mano(40.95, (.68, -.46, .92), atras1), cab=(-12., -2., -4.), mira=(-.8, .2))
    g.en(40.95, .05, "sale", **mano(40.95, (.72, -.52, 1.00), atras1), incl=(-11., 5.), estira=1.07, cab=(-4., -8., -9.))     # echa la vara atrás
    g.en(41.06, .05, "entra", **mano(41.11, (.65, -.50, .90), M1), incl=(10., 6.), estira=.91, cab=(-22., 7., 9.))             # ¡zas!
    g.en(41.14, .14, "rebote", estira=1.03, incl=(4., 4.))
    g.en(41.22, .14, "suave", **mano(41.4, (.70, -.48, .80), (.43, -.44, 1.08)), cara="orgullo", cab=(-4., 0., 4.), mira=(0., 0.), incl=(0., 0.), estira=1.0)      # se vuelve a la clase, muy serio
    g.en(41.42, .14, "suave", cab=(-30., 10., 0.), mira=(-.7, -.6))                                                             # sigue la flecha con la vista
    g.en(41.58, .09, "suave", **mano(41.65, (.72, -.54, .92), atras2), incl=(-10., 5.), estira=1.08, cab=(-20., -6., -8.), cara="concentrado", sudor=0.)
    # el golpe de verdad: se perfila hacia la pizarra, adelanta el paso, echa la otra pierna atrás y mete la cabeza
    fI0, fD0 = tuple(g.base["fI"]), tuple(g.base["fD"])
    g.en(41.70, .16, "suave", giro=-28)
    g.en(41.845, .07, "suave", pos=(X + .96, Y - .36, gz))
    g.en(41.72, .09, "suave", fI=(.19, .10, .08), fD=(-.13, -.06, 0.))
    g.en(41.81, .08, "sale", fI=(.10, .26, .03))
    enpos = lambda h_: (h_[0] - corre.x, h_[1] - corre.y, h_[2])          # posición absoluta de la mano en la pizarra
    g.en(41.76, .10, "suave", **mano(41.875, enpos((.70, -.55, .86)), (.62, -.62, 1.30)), incl=(-10., -1.), estira=1.07, cab=(-6., -6., -4.), cara="concentrado", sudor=0., mira=(-.8, .1))
    g.en(41.872, .044, "entra", **mano(41.917, enpos((.66, -.66, .27)), M2), incl=(13., -13.), estira=.95, cab=(13., 4., -12.), cara="furia", sudor=0., mira=(-1., -.35))      # ¡zas! en META, con los ojos en la palabra
    g.en(41.872, .044, "entra", mI=(.09, .17, .64), hI=(.1, .5, -.85), pI=(0., -1., 0.), dI=(.3, .2, 0.))
    g.en(42.035, .07, "suave", cab=(8., -4., -6.), mira=(-1., -.45), estira=1.04, incl=(5., -8.))             # se yergue y mira lo que acaba de clavar
    g.en(42.105, .07, "rebote", cara="codicia", cab=(0., 2., 0.), mira=(-.9, 0.), estira=.98, incl=(5., 0.)).simbolo(42.12, 42.62, "brillo", 1.05)
    g.en(42.112, .002, "corte", ojo=.08).en(42.16, .012, "sale", ojo=1.0)
    g.en(42.06, .14, "suave", pos=(GX, GY, gz), giro=giro, fI=fI0, fD=fD0)
    g.en(42.07, .12, "suave", **mano(42.19, (.70, -.46, .66), (.22, -.52, .56)))
    g.en(42.17, .07, "suave", mira=(.9, -.3), cab=(14., 8., 6.), cara="picaro", incl=(5., 2.))                                  # mira de reojo: ¿alguien lo ve?
    g.en(42.24, .09, "rebote", mira=(.8, -.1), cab=(2., -4., 9.), cara="ilusion", incl=(-7., -5.), estira=1.06)      # la medalla!
    g.en(42.34, .08, "suave", cab=(0., -8., 2.), mira=(.4, -.6), estira=.95)
    # la medalla, de un solo recorrido y siempre en la mano: detrás de la espalda, sale por el costado, sube en arco y le cae al pecho
    g.en(42.035, .08, "suave", mI=(.20, .17, .66), hI=(-.3, .4, -.85), pI=(0., -1., 0.), dI=(1., 1., 0.), cI=(1., .4, -.2))
    g.en(42.12, .10, "suave", mI=(.17, -.10, .64), hI=(.45, -.3, -.6), pI=(0., -1., .1))
    g.en(42.22, .08, "lineal", mI=(.16, -.28, .92), hI=(0., -.5, .8), pI=(-1., 0., 0.))
    g.en(42.30, .08, "sale", mI=(.22, -.32, 1.09), hI=(-.9, -.3, .25), pI=(0., 1., 0.))
    g.en(42.40, .07, "suave", mI=(.33, -.25, .86), hI=(-.6, -.3, -.3), dI=(.4, .2, 0.))
    g.en(42.42, .11, "suave", mI=(.22, -.24, .66), hI=(.1, -.2, -1.), pI=(-1., 0., 0.), dI=(1., .6, 0.), cab=(8., 12., -8.), cara="feliz", incl=(-9., 3.), estira=1.07)    # saca pecho
    g.en(42.56, .14, "suave", mI=(.165, -.22, .68))
    g.en(42.47, .12, "suave", **mano(42.55, (.71, -.50, .70), (.34, -.50, 1.00)))
    g.en(42.58, .12, "suave", **mano(42.68, (.72, -.56, .84), (.57, -.62, 1.60)), incl=(-13., 5.), estira=1.09, cab=(-14., 4., -10.), cara="concentrado", sudor=0., mira=(-.9, 0.))   # toma impulso
    g.en(42.68, .09, "suave", pos=(GX + .02, GY, gz))                       # un paso a la derecha: META queda libre
    g.en(42.73, .045, "entra", **mano(42.77, (.85, -.56, .56), M2), incl=(9., 3.), estira=.90, cab=(-22., 8., 9.))             # zas final en META
    g.en(42.82, .09, "rebote", cara="codicia", mira=(-.9, -.1), cab=(-10., 4., -5.), estira=1.05, incl=(-4., 1.))
    g.en(42.822, .002, "corte", ojo=.08).en(42.89, .012, "sale", ojo=1.0)
    g.en(42.90, .14, "suave", **mano(43.0, (.77, -.50, .70), (.30, -.30, .66)), cara="feliz", cab=(8., 14., -6.), incl=(-11., 3.), estira=1.06).simbolo(42.80, 43.05, "brillo", 1.05)
    for q, m_ in ((41.105, M1),):                             # el golpe se ve: destello en la punta
        brillo(t, tuple(W_((m_[0] - .02, m_[1] - .05, m_[2] + .03))), q - .045, tam=(.20 if q < 41.5 else .14), dura=.22, color="#FFE14A")
    brillo(t, tuple(W_((M2[0] + .085, M2[1] - .05, M2[2] + .005))), 41.895, tam=.18, dura=.18, color="#FF8000")
    brillo(t, tuple(W_((M2[0] + .082, M2[1] - .09, M2[2] + .005))), 41.90, tam=.08, dura=.14, color="#FFFFFF")
    brillo(t, tuple(W_((M2[0] + .06, M2[1] - .16, M2[2] + .02))), 42.755, tam=.22, dura=.20, color="#FFF3B0")
    brillo(t, tuple(W_((-.20, -.20, 1.10))), 42.82, tam=.13, dura=.20, color="#FFF3B0")
    # la medalla: sale en la mano, se la cuelga y queda meciéndose
    md, pon = _pieza("pro_medalla")
    oro, oro2, cinta = uti.esmalte("pro_oro", "#FFC52E", .25), uti.esmalte("pro_oro_claro", "#FFE27A", .3), uti.esmalte("pro_cinta", "#1E6FD0", .45)
    pon("disco", uti.cilindro((0, -.012, 0), (0, .012, 0), .098, 28), oro)
    pon("aro", uti.cilindro((0, -.017, 0), (0, -.012, 0), .072, 28), oro2)
    pon("estrella", uti.prisma(uti.estrella(.056, 0, 0), -.024, -.017), oro)
    cintas = [pon(f"cinta{sg}", ([(sg * (.03 + .01 * i) + d_, 0., .075 + .035 * i) for i in range(9) for d_ in (-.022, .022)], [(2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2) for i in range(8)]), cinta) for sg in (-1, 1)]
    def cuelga(s, f_):
        ver = s >= 42.13
        for o in md.children: o.hide_render = o.hide_viewport = not ver
        if not ver: return
        M = f_.z.o.matrix_world
        en_mano = f_.mano_mundo("I").translation + Vector((-.015, -.05, -.235 * E))      # cuelga de la cinta, cogida por arriba
        inc_ = f_.valor("incl", s); cad_ = f_.valor("cadera", s); H0 = Vector((0, 0, cad_))
        lean = Matrix.Rotation(math.radians(inc_[0]), 3, "X") @ Matrix.Rotation(math.radians(inc_[1]), 3, "Y")
        torso_ = lambda p_: M @ (H0 + lean @ (Vector(p_) - H0))               # punto pegado al torso: gira y se inclina con él
        pecho = torso_((.0, -.215, .735))
        k = tramo(s, 42.375, 42.45, "suave"); h = max(0., s - 42.45); h2 = max(0., s - 42.775)
        donde = en_mano.lerp(pecho, k) + Vector((0, -.05 * math.sin(k * math.pi), .03 * math.sin(k * math.pi)))
        abre = .30 + .70 * tramo(s, 42.36, 42.45)                        # la cinta va recogida en el puño y se abre al pasarla por la cabeza
        vaiven = (.42 * math.exp(-h * 3.2) * math.sin(h * 19) if h else .20 * math.sin((s - 42.13) * 21) * (1 - k)) + (.40 * math.exp(-h2 * 5) * math.sin(h2 * 24) if h2 else 0.)
        md.matrix_world = Matrix.Translation(donde) @ Matrix.Rotation(math.radians(giro), 4, "Z") @ Matrix.Translation((0, 0, .26)) @ Matrix.Rotation(vaiven, 4, "Y") @ Matrix.Translation((0, 0, -.26)) @ Matrix.Diagonal((E * abre, E, E, 1))
        inv = md.matrix_world.inverted(); puesta = tramo(s, 42.385, 42.46, "suave")
        for sg, o in zip((-1, 1), cintas):                                    # en la mano cuelga recta; puesta, sube hasta esconderse bajo la cabeza
            libre = [Vector((sg * (.030 + .065 * u_), -.002, .075 + .21 * u_)) for u_ in np.linspace(0, 1, 9)]
            arriba = md.matrix_world @ Vector((sg * .034, -.002, .075))
            medio, nuca = torso_((sg * .108, -.212, .905)), torso_((sg * .060, -.085, 1.110)); tira = medio * 2 - (arriba + nuca) * .5
            cuello = [arriba * (1 - u_) ** 2 + tira * (2 * u_ * (1 - u_)) + nuca * u_ ** 2 for u_ in map(float, np.linspace(0, 1, 9))]
            pts = [a_.lerp(inv @ c_, puesta) for a_, c_ in zip(libre, cuello)]
            o.data.vertices.foreach_set("co", np.asarray([(p_.x + d_, p_.y, p_.z) for p_ in pts for d_ in (-.022, .022)], np.float32).ravel()); o.data.update()
    g.extras.append(cuelga)
    # polvo de tiza: tres trazos planos y translúcidos que salen de la punta, lejos de las letras, seis cuadros
    humo = mat.pbr("pro_polvillo", "#FFFBEA", rugosidad=1.0, emision="#FFFBEA", fuerza=.5); humo.node_tree.nodes["Principled BSDF"].inputs["Alpha"].default_value = .55
    for j, (q, m_) in enumerate(((41.105, M1), (41.917, M2), (42.775, M2))):
        for i, ang in enumerate((28, -8, -46, 70)):
            o = pega(f"polvo{j}{i}", uti.prisma([(0, -.004), (.062, -.017), (.084, 0), (.062, .017), (0, .004)], -.050, -.048), humo); o.visible_shadow = False
            ca, sa = math.cos(math.radians(ang)), math.sin(math.radians(ang))
            def suelta_(s, ang=ang, ca=ca, sa=sa, q=q, m_=m_):
                h = (s - q) / .20; vivo = 0 <= h < 1
                rr = .05 + .12 * math.sqrt(max(h, 0.)) if vivo else 0.
                k = (1 - .75 * h) if vivo else .0001
                return dict(location=(m_[0] + ca * rr, 0., m_[2] + sa * rr), rotation_euler=(0., math.radians(-ang), 0.), scale=(k, 1, k))
            t.anima(o, suelta_)

    # el golpe en META: nube de tiza que se abre y trozos que saltan y caen
    nube = mat.pbr("pro_nube_tiza", "#FFFDF2", rugosidad=1.0, emision="#FFFDF2", fuerza=.6); nube.node_tree.nodes["Principled BSDF"].inputs["Alpha"].default_value = .68
    disco = lambda rd, y_: uti.prisma([(rd * math.cos(a_) * (1 + .18 * (n % 2)), rd * math.sin(a_) * (1 + .18 * (n % 2))) for n, a_ in enumerate(np.linspace(0, 2 * math.pi, 15)[:-1])], y_, y_ + .002)
    QZ = 41.912
    for i, (ang, lejos, rd) in enumerate(((68, .19, .034), (38, .19, .048), (5, .20, .046), (-28, .21, .056), (-58, .20, .050), (-80, .20, .044), (52, .27, .036), (20, .12, .034))):
        o = pega(f"nube{i}", disco(rd * 1.15, -.012), nube); o.visible_shadow = False
        def abre_(s, ang=ang, lejos=lejos):
            h_ = (s - QZ) / .30
            if not 0 <= h_ < 1: return dict(location=(M2[0], -.10, M2[2]), scale=(.0001, 1, .0001))
            rr = lejos * (.35 + .65 * math.sqrt(h_)); k = (.6 + .9 * math.sqrt(h_)) * (1 - h_ ** 2)
            return dict(location=(M2[0] + .075 + math.cos(math.radians(ang)) * rr, -.10 - .002 * (ang % 7), M2[2] + math.sin(math.radians(ang)) * rr), scale=(k, 1, k))
        t.anima(o, abre_)
    for i, (vx, vz, tam_) in enumerate(((.95, .75, .030), (.60, 1.25, .022), (1.15, .15, .024), (.45, -.55, .034), (.95, -.35, .020), (.25, -.85, .026), (.45, 1.45, .018), (1.30, .55, .018), (.70, -.80, .022))):
        o = pega(f"trozo{i}", uti.prisma([(-1.3 * tam_, -tam_ * .8), (tam_, -tam_), (1.3 * tam_, tam_ * .9), (-tam_ * .65, 1.3 * tam_)], -.008, .008), mat.pbr("pro_tiza_trozo", "#FFFFFF", rugosidad=.9, emision="#FFFFFF", fuerza=.55)); o.visible_shadow = False
        def salta_(s, vx=vx, vz=vz, i=i):
            h_ = s - QZ
            if not 0 <= h_ < .34: return dict(location=(M2[0], -.13, M2[2]), scale=(.0001, .0001, .0001))
            k = 1 - (h_ / .34) ** 3
            return dict(location=(M2[0] + vx * (.085 + h_ * 1.6), -.16 - .25 * h_, M2[2] + vz * (.085 + h_ * 1.6) - 2.6 * h_ * h_), rotation_euler=(0., (9 + i) * h_, 0.), scale=(k, k, k))
        t.anima(o, salta_)


# ─────────────────────────────────────────────── 14. Cuando una medida se vuelve la meta, deja de servir para medir.
@plano("31", 43.05, 44.50, clima="manana", lugar="gran premio", tipo="medio", camara="mano", angulo="por encima del hombro",
       que="Desde detrás de dos aficionados que saltan y señalan, un coche cruza y las cifras del radar trepan hasta noventa y seis")
def p31(t):
    t.luz(az=205, al=38, giro=6)
    RX_, RY_, ES = 3.64, .30, 1.50
    t.camara([(43.05, (6.20, -5.25, 1.30), (4.90, -1.5, 1.70), 32.5), (43.80, (6.16, -5.10, 1.30), (4.90, -1.5, 1.70), 33.2), (44.50, (6.10, -4.95, 1.28), (4.90, -1.5, 1.76), 33.4)],
             golpes=[(43.52, .025), (44.18, .015)], apertura=8.)
    t.mundo(arbol=False, evitar=[(RX_, RY_, .4)], pisada=[(5.3, -1.9, 1.5)])
    NUM = [(0, 45), (43.33, 58), (43.52, 71), (43.70, 84), (43.98, 91), (44.17, 96)]
    r = radar(t, y=RY_, giro=10, escala=ES, x=RX_); marca(t, r, NUM)
    for o in uti._partes(r).partes.values():                            # poste más largo: el panel queda por encima de los cascos, hasta en el salto
        if o.type != "MESH": continue
        o.data = o.data.copy()
        for v in o.data.vertices:
            if v.co.z > .6: v.co.z += .41
    base_ = tuple(r.raiz.location); g_ = r.raiz.rotation_euler.z
    def late(s):                                                        # la señal da un respingo con cada cifra, cada vez más fuerte
        k = sum((.012 + .006 * i) * math.exp(-(s - q) * 11) * math.cos((s - q) * 30) for i, (q, _) in enumerate(NUM[1:]) if s >= q)
        a = sum(1.1 * math.exp(-(s - q) * 6) * math.sin((s - q) * 32) for q in (43.58,) if s > q)
        return dict(location=base_, rotation_euler=(0, math.radians(a), g_), scale=(ES * (1 + k), ES, ES * (1 + k)))
    t.anima(r.raiz, late)
    c = Coche(t, "hatch").ruta([(43.0, 2.0, -34), (43.22, 2.0, -5.0), (43.317, 2.0, -1.2), (43.42, 2.0, 1.0), (43.52, 2.0, 3.4), (43.65, 2.0, 8.0), (43.86, 2.0, 20.0), (44.5, 2.0, 60)]).hornear(); c.sube("joven", "grito", escala=.9); c.sin_ventana()
    c2 = Coche(t, "sedan").ruta([(43.0, 1.8, -60), (43.88, 1.8, -11), (43.98, 1.8, -4.6), (44.10, 1.8, 1.0), (44.22, 1.8, 7.5), (44.5, 1.8, 24)]).hornear()      # el segundo, a toda: por él suben el 84 y el 91
    pinta(c2, "rojo31", tono=.50, sat=1.5, luz=1.1); c2.sube("conductor", "grito", escala=.9); c2.sin_ventana()

    E = 1.10
    A = t.fig("obrero", 4.50, -1.55, giro=6, cara="duda", escala=E)
    B = t.fig("conductora", 5.47, -1.72, giro=-12, cara="duda", escala=E)
    za, zb = float(A.base["pos"][2]), float(B.base["pos"][2])
    A.parpadea = B.parpadea = False

    def loc(f, giro, z, P):                                             # punto del mundo -> canales de mano de la figura
        g = math.radians(giro); d = np.array(P, float) - np.array((f.base["pos"][0], f.base["pos"][1], z))
        return np.array((d[0] * math.cos(g) + d[1] * math.sin(g), -d[0] * math.sin(g) + d[1] * math.cos(g), d[2])) / E
    def dirl(giro, v):
        g = math.radians(giro); v = np.array(v, float); v /= np.linalg.norm(v)
        return np.array((v[0] * math.cos(g) + v[1] * math.sin(g), -v[0] * math.sin(g) + v[1] * math.cos(g), v[2]))
    V = lambda *v: np.array(v, float)
    REPOSO = {s_: dict(m=V(sg * .28, -.06, .54), h=V(0, 0, -1), p=V(-sg, 0, 0), d=V(.4, .2, 0)) for s_, sg in (("I", 1), ("D", -1))}
    JARRA = {s_: dict(m=V(sg * .215, -.10, .60), h=V(-.5 * sg, -.5, -.4), p=V(-.6 * sg, .6, 0), d=V(.8, .5, 0)) for s_, sg in (("I", 1), ("D", -1))}
    BARBA = dict(m=V(-.06, -.31, .97), h=V(.5, -.1, .85), p=V(0, 1, 0), d=V(.8, .7, 0))
    def apunta(giro, x_, z_):                                          # brazo derecho tendido hacia la cifra
        d = dirl(giro, (-.62, .42, .66))
        return dict(m=V(x_, -.02, z_), h=d, p=V(0, 0, -1), d=V(1, 1, 1))
    PUNTA = apunta(6, -.50, 1.16)
    PUNTB = dict(m=V(.34, -.08, 1.50), h=dirl(-12, (-.72, .2, .62)), p=V(-1, 0, 0), d=V(1, 1, 1))      # ella señala por encima de su cabeza: no tapa la cara de él
    PECHO = {s_: dict(m=V(sg * .17, -.32, .86), h=V(-sg * .3, -.3, 1), p=V(-sg, 0, 0), d=V(.9, .8, 0)) for s_, sg in (("I", 1), ("D", -1))}
    PUNO_ = {s_: dict(m=V(sg * .36, -.14, 1.38), h=V(sg * .15, -.2, 1), p=V(-sg, 0, 0), d=V(1, 1, 0)) for s_, sg in (("I", 1), ("D", -1))}
    CHOCA = (5.04, -1.74, 1.56)                                        # las dos palmas se encuentran arriba, en el hueco entre las cabezas
    CHA = dict(m=loc(A, 10, za, (CHOCA[0] - .055, CHOCA[1], CHOCA[2])), h=dirl(10, (.25, 0, 1.)), p=dirl(10, (1., -.35, 0.)), d=V(0, 0, 0))
    CHB = dict(m=loc(B, -16, zb, (CHOCA[0] + .055, CHOCA[1], CHOCA[2])), h=dirl(-16, (-.25, 0, 1.)), p=dirl(-16, (-1., -.35, 0.)), d=V(0, 0, 0))
    ARMA = dict(m=V(.50, .04, 1.16), h=V(.3, 0, 1), p=V(0, -1, 0), d=V(0, 0, 0))      # echa la palma atrás antes de chocar
    ARMB = dict(m=V(-.50, .04, 1.16), h=V(-.3, 0, 1), p=V(0, -1, 0), d=V(0, 0, 0))
    SUELA = dict(m=V(.36, -.22, 1.20), h=V(.2, -.3, 1), p=V(0, -1, 0), d=V(0, 0, 0))
    SUELB = dict(m=V(-.36, -.22, 1.20), h=V(-.2, -.3, 1), p=V(0, -1, 0), d=V(0, 0, 0))
    CARA = {s_: dict(m=V(sg * .30, -.27, 1.04), h=V(-sg * .15, 0, 1), p=V(-sg, 0, 0), d=V(.1, 0, 0)) for s_, sg in (("I", 1), ("D", -1))}
    d_ = dirl(46, (-.42, .66, .62)); LEJOS = dict(m=V(.14, 0, 1.02) + .44 * d_, h=d_, p=V(0, 0, -1), d=V(1, 1, 1))      # el brazo se va detrás del coche

    dl_ = dirl(-36, (-.42, -.10, .90)); SENALA = dict(m=V(-.20, -.02, .94) + .50 * dl_, h=dl_, p=V(0, 0, -1), d=V(1, 1, 1))      # índice tendido hacia las cifras
    ALTO = dict(m=V(-.47, -.08, 1.38), h=V(-.36, .05, 1), p=V(1, 0, 0), d=V(1, 1, 1))                  # índice tendido hacia la cifra, arriba y HACIA FUERA: no toca la cara
    BAJO = dict(m=V(.32, -.22, .80), h=V(.4, -.5, .5), p=V(-1, 0, 0), d=V(1, 1, 0))

    def pasa(claves, s):                                                # [(seg, dur, curva, valor)] -> mezcla en el instante s
        v = claves[0][3]
        for q, dur, cur, obj in claves[1:]:
            if s < q: break
            k = fg.CURVAS[cur](min((s - q) / dur, 1.))
            v = {c_: v[c_] * (1 - k) + obj[c_] * k for c_ in obj}
        return v
    TA = {"I": [(0, 0, "", REPOSO["I"]), (43.34, .10, "suave", PECHO["I"]), (43.47, .16, "suave", BAJO),
                (43.79, .07, "suave", ARMA), (43.875, .07, "entra", CHA), (43.95, .09, "sale", SUELA), (44.04, .10, "rebote", PECHO["I"]), (44.22, .10, "rebote", PUNO_["I"])],
          "D": [(0, 0, "", BARBA), (43.34, .10, "suave", PECHO["D"]), (43.46, .17, "suave", ALTO), (43.82, .12, "suave", JARRA["D"]), (44.00, .10, "rebote", PECHO["D"]), (44.22, .13, "suave", PUNO_["D"])]}
    TB = {"I": [(0, 0, "", JARRA["I"]), (43.283, .12, "suave", PECHO["I"]), (43.46, .16, "suave", PUNO_["I"]), (43.76, .12, "suave", JARRA["I"]), (44.02, .10, "rebote", PECHO["I"]), (44.24, .13, "suave", PUNO_["I"])],
          "D": [(0, 0, "", JARRA["D"]), (43.283, .12, "suave", PECHO["D"]), (43.45, .17, "anticipa", SENALA), (43.78, .09, "suave", ARMB), (43.875, .07, "entra", CHB), (43.95, .09, "sale", SUELB),
                (44.06, .10, "rebote", PECHO["D"]), (44.25, .13, "suave", PUNO_["D"])]}

    # cabeza: giro respecto del cuerpo, cabeceo y ladeo; los ojos van aparte. Siguen a cada coche de izquierda a derecha
    CA = [(43.05, .1, "suave", (-30., 12., 9.)), (43.14, .14, "suave", (-36., 16., -6.)), (43.33, .14, "suave", (-22., 6., 4.)),
          (43.52, .20, "suave", (8., 17., -7.)), (43.80, .16, "suave", (34., -2., 8.)), (43.97, .09, "suave", (-30., 6., -6.)),
          (44.07, .08, "suave", (0., 4., 0.)), (44.13, .09, "suave", (40., 6., 6.)), (44.22, .10, "suave", (-8., 17., -9.)), (44.33, .09, "rebote", (10., 18., 9.))]
    CB = [(43.05, .1, "suave", (-22., 10., -8.)), (43.18, .14, "suave", (-30., 15., 7.)), (43.30, .14, "suave", (6., 4., -6.)),
          (43.52, .20, "suave", (12., 16., 6.)), (43.80, .16, "suave", (-26., -2., -8.)), (43.98, .09, "suave", (-26., 6., 6.)),
          (44.09, .08, "suave", (0., 4., 0.)), (44.14, .16, "suave", (6., 6., -3.)), (44.26, .12, "suave", (6., 15., 6.)), (44.38, .08, "suave", (-10., 18., -9.))]
    GA = [(0, 0, "", 6.), (43.33, .20, "suave", -20.), (43.55, .20, "suave", 12.), (43.99, .12, "suave", 0.), (44.12, .12, "suave", 18.), (44.23, .12, "suave", 6.)]      # tres cuartos: nunca de nuca
    GB = [(0, 0, "", -12.), (43.34, .20, "suave", -36.), (43.55, .18, "suave", -30.), (43.79, .18, "suave", -16.), (44.00, .12, "suave", -8.), (44.13, .14, "suave", -2.), (44.27, .14, "suave", -12.)]
    def gira_(cl, s):
        v = cl[0][3]
        for q, dur, cur, obj in cl[1:]:
            if s < q: break
            v = v + (obj - v) * fg.CURVAS[cur](min((s - q) / dur, 1.))
        return v
    def cab_(cl, s):
        v = np.array(cl[0][3])
        for q, dur, cur, obj in cl[1:]:
            if s < q: break
            v = v + (np.array(obj) - v) * fg.CURVAS[cur](min((s - q) / dur, 1.))
        return tuple(v)
    for f, car in ((A, (("ilusion", 43.46), ("grito", 44.08), ("feliz", 44.27))), (B, (("ilusion", 43.47), ("grito", 44.10), ("feliz", 44.29)))):
        f.en(43.35 if f is A else 43.283, .07, "sale", cara="asombro")
        for nom, q in car: f.en(q, .07, "sale", cara=nom)
    for f, ojos in ((A, ((43.05, -.8, .5), (43.35, -.9, 0.), (43.52, .4, .6), (43.83, .9, .4), (43.95, -1., 0.), (44.10, 1., 0.), (44.21, 0., .1))),
                    (B, ((43.05, -.8, .5), (43.283, -.9, 0.), (43.52, -.5, .6), (43.83, -.9, .4), (43.96, -1., 0.), (44.12, 1., 0.), (44.23, 0., .1)))):
        for q, mx, my in ojos: f.en(q, .05, mira=(mx, my))
    brillo(t, (CHOCA[0], CHOCA[1] - .10, CHOCA[2] + .12), 43.935, tam=.20, dura=.17, color="#FFE14A")
    def salto(s, q, dur, alto):
        h = (s - q) / dur
        return alto * math.sin(math.pi * h) if 0 < h < 1 else 0.
    for f, T, C_, G_, z, fase, x, y, fin in ((A, TA, CA, GA, za, 0., 4.50, -1.55, .12), (B, TB, CB, GB, zb, .025, 5.47, -1.72, .28)):
        def vive(s, f=f, T=T, C_=C_, G_=G_, z=z, fase=fase, x=x, y=y, fin=fin, lado=1 if f is A else -1):
            f.base["giro"] = gira_(G_, s)
            for m_ in ("I", "D"):
                P = pasa(T[m_], s)
                for c_ in ("m", "h", "p", "d"): f.base[c_ + m_] = tuple(P[c_])
            q = s - fase
            agacha = sum(math.sin(math.pi * min(max((q - a_) / d_, 0), 1)) * k for a_, d_, k in ((43.24, .09, .5), (43.44, .09, .8), (43.72, .09, .6), (43.94, .14, 1.), (44.13, .14, .65)))
            sube = salto(q, 43.115, .17, .085 if lado > 0 else .07) + salto(q, 43.58, .30, .16 if lado > 0 else .13) + salto(q, 43.875, .14, .07) + salto(q, 44.23, .34, fin)
            vuelo = min(sube / .15, 1.)
            q0 = 43.35 if lado > 0 else 43.283
            duda = 1 - tramo(s, q0 - .03, q0 + .06)
            abre = tramo(s, 43.54, 43.66) * (1 - tramo(s, 43.76, 43.86))        # se abren un momento: el coche se ve entre los dos
            f.base["pos"] = (x + (.03 if lado > 0 else .20) * abre, y, z + sube)
            f.base["cadera"] = .46 - .085 * agacha
            f.base["estira"] = 1. - .07 * agacha + .09 * vuelo + .012 * math.sin(s * 13 + fase * 90) * duda
            f.base["incl"] = (7. * agacha - 5. * vuelo + 5. * duda * math.sin(s * 9 + lado), lado * (-4. * tramo(s, q0, q0 + .12) * (1 - tramo(s, 43.50, 43.58)) - 3. * tramo(s, 43.80, 43.92)))
            f.base["cab"] = cab_(C_, q)
            f.base["fI"] = (.095 + .03 * vuelo, -.02 * vuelo, .12 * vuelo * (lado > 0) + .05 * vuelo); f.base["fD"] = (-.095 - .03 * vuelo, .02 * vuelo, .12 * vuelo * (lado < 0) + .05 * vuelo)
            if q > 44.29:                                              # en el aire bombean el puño libre y patalean, cada uno a su ritmo
                b_ = math.sin((q - 44.29) * 34 + (0 if lado > 0 else 1.9)); k_ = tramo(q, 44.29, 44.35)
                o_ = "D" if lado > 0 else "I"; m_ = np.array(f.base["m" + o_]); f.base["m" + o_] = (m_[0], m_[1], m_[2] + .10 * b_ * k_)
                f.base["fI"] = (f.base["fI"][0], f.base["fI"][1], max(0., f.base["fI"][2] + .06 * b_ * k_)); f.base["fD"] = (f.base["fD"][0], f.base["fD"][1], max(0., f.base["fD"][2] - .06 * b_ * k_))
            if f.sombrero:
                h = sum(math.exp(-(q - a_) * 9) * math.sin((q - a_) * 22) * k for a_, k in ((43.55, 1.), (44.22, 1.), (44.60, 1.)) if q > a_)
                f.base["gorro"] = (max(.0, .09 * h) * (1. if lado > 0 else .35), 0., 9. * h * (1. if lado > 0 else .35))
        t.cada.append(vive)

    def indice(s, f_):                                                  # el índice de ella se alarga mientras señala: tiene que leerse el gesto
        k = tramo(s, 43.50, 43.60) * (1 - tramo(s, 43.76, 43.84))
        if k <= 0: return
        C_, d_i = np.asarray(f_.manos["I"][0]), np.asarray(f_.manos["I"][1]); d_i = d_i / np.linalg.norm(d_i)
        for m_ in (f_.z, f_.h):
            a_, n_, mm = m_.rango["dedoI0"]; q = m_.co[a_:a_ + n_ * mm] - C_
            m_.co[a_:a_ + n_ * mm] = C_ + q + np.outer(np.maximum(q @ d_i - .03, 0.) * .7 * k, d_i)
            m_.subir()
    B.extras.append(indice)

    def indice_el(s, f_):                                               # y el de él, hacia la cifra: que el gesto sea señalar y no un puño
        k = tramo(s, 43.50, 43.60) * (1 - tramo(s, 43.78, 43.86))
        if k <= 0: return
        C_, d_i = np.asarray(f_.manos["D"][0]), np.asarray(f_.manos["D"][1]); d_i = d_i / np.linalg.norm(d_i)
        for m_ in (f_.z, f_.h):
            if "dedoD0" not in m_.rango: continue
            a_, n_, mm = m_.rango["dedoD0"]; q = m_.co[a_:a_ + n_ * mm] - C_
            m_.co[a_:a_ + n_ * mm] = C_ + q + np.outer(np.maximum(q @ d_i - .03, 0.) * 1.5 * k, d_i)
            m_.subir()
    A.extras.append(indice_el)


@plano("32", 44.50, 45.45, clima="manana", lugar="gran premio", tipo="medio", camara="grua",
       que="Una pancarta de META cae desplegada sobre el radar y los dos aficionados saltan de alegría")
def p32(t):
    t.luz(az=205, al=38, giro=6, panorama=(150., 92., .012))                # el mismo cielo claro del 31
    GOLPE = 44.80; SUELTA = 44.60
    t.camara([(44.50, (4.55, -5.75, 1.00), (4.55, -.5, 2.12), 29.6), (GOLPE, (4.55, -5.56, 1.00), (4.55, -.5, 2.0), 30., 0, "suave"),
              (45.45, (4.55, -5.28, .98), (4.55, -.5, 2.0), 29.8)], golpes=[(GOLPE, .10)], apertura=8.)
    t.mundo(arbol=False, evitar=[(4.55, 0., .4), (5.6, -2.3, 1.25), (4.6, -2.4, 1.2), (3.6, -2.4, 1.1), (6.2, -3.3, 1.2)], pisada=[(4.55, -2.2, 1.8)])
    r = radar(t, giro=0); marca(t, r, [(0, 96), (GOLPE, 99)]); uti.parpadear_velocidad(r, t.c(44.86), t.n + 2, 6); sacude(t, r, [(GOLPE, 1.0), (44.90, .4)], 4.)
    for o in uti._partes(r).partes.values():                            # poste más largo: las cifras quedan por encima de las cabezas
        if o.type != "MESH": continue
        o.data = o.data.copy()
        for v in o.data.vertices:
            if v.co.z > .6: v.co.z += .20

    ZC, ALTO, ANCHO = 3.27, 1.38, 3.40
    ZT = ZC + ALTO / 2
    p = pancarta("META", ancho=ANCHO, z=ZC, alto=ALTO, cols=2); p.poner(4.55, -.50, 0)
    tela = al_viento(t, p, amp=.035, onda=1.9, cuelga=.07, hz=2.2)
    def brota(s):                                                       # los postes salen del suelo, se pasan y asientan antes de que caiga la lona
        n = (s - 44.50) * 30                                            # 0 = primer cuadro
        if n < 4: return .05 + 1.07 * fg.CURVAS["sale"](max(n, 0.) / 4)
        return 1. + .12 * math.exp(-(n - 4) * .55) * math.cos((n - 4) * 1.5)
    t.anima(p.raiz, lambda s: dict(location=(4.55, -.50, 0), scale=(1, 1, brota(s))))
    piv, pon = _pieza("pro_colgado"); piv.parent = p.raiz; piv.location = (0, 0, ZT)
    pon("cable", uti.cilindro((-ANCHO / 2, .02, 0), (ANCHO / 2, .02, 0), .018, 8), uti.esmalte("pro_lona_negra", "#15120F", .55), True)
    paño, _ = _pieza("pro_pano"); paño.parent = piv
    for o in tela: o.parent = paño; o.location = (0, 0, -ZT)
    def largo(s):                                                       # cuánto lleva desenrollado: cae con peso, se pasa, rebota y asienta
        if s < SUELTA: return .045
        if s < GOLPE: return .045 + 1.075 * ((s - SUELTA) / (GOLPE - SUELTA)) ** 2
        h = s - GOLPE
        return 1. + .12 * math.exp(-h * 9) * math.cos(h * 34)
    t.anima(paño, lambda s: dict(scale=(1, 1, largo(s))))
    for o in tela:                                                      # el latigazo: la onda se dispara al golpe y se calma
        for k in t.claves():
            s = t.seg(k); h = s - GOLPE; f_ = 1. + (4.5 * math.exp(-h * 7) if h >= 0 else 1.5 * tramo(s, SUELTA, GOLPE))
            for nom, fun, sg in (("seno", math.cos, 1), ("coseno", math.sin, -1)):
                kb = o.data.shape_keys.key_blocks[nom]; kb.value = max(-1., min(1., sg * fun(2 * math.pi * 2.2 * k / 30))) * 1.
                kb.slider_max = 8.; kb.slider_min = -8.; kb.value = sg * fun(2 * math.pi * 2.2 * k / 30) * f_; kb.keyframe_insert("value", frame=k)
    rl, pon = _pieza("pro_rollo"); rl.parent = p.raiz                    # el rollo de abajo: gordo mientras cuelga enrollado, al final queda el listón
    pon("barra", uti.cilindro((-ANCHO / 2 + .17, 0, 0), (ANCHO / 2 - .17, 0, 0), 1.0, 16), uti.esmalte("pro_lona", "#FFFDF4", .55), True)
    for x in (-ANCHO / 2 + .15, ANCHO / 2 - .15):
        pon(f"tapa{x > 0}", uti.bolita(1.45, (x, 0, 0), 14), uti.esmalte("pro_oro", "#FFC52E", .25), True)
    barra = [o for o in rl.children if "barra" in o.name][0]
    for o in list(rl.children):
        if "tapa" in o.name:
            x_ = sum(v.co.x for v in o.data.vertices) / len(o.data.vertices)
            for v in o.data.vertices: v.co.x -= x_
            o.location.x = x_
    def rollo(s):
        k = min(largo(s), 1.2); rad = .040 + .085 * (1 - min(k, 1.))
        return rad, ZT - ALTO * k - rad * .6 - .05 * min(k, 1.)
    t.anima(barra, lambda s: dict(location=(0, -.03, rollo(s)[1]), scale=(1, rollo(s)[0], rollo(s)[0])))
    for o in list(rl.children):
        if "tapa" in o.name:
            x_ = o.location.x
            t.anima(o, lambda s, x_=x_: dict(location=(x_, -.03, rollo(s)[1]), scale=(rollo(s)[0],) * 3))

    for o in damero(4.55, -2.45, 0, nx=12, ny=4, lado=.42, z=suelo(4.55, -2.4) + .045).children:      # pintura mate: el reflejo le robaba la atención a los saltos
        o.data.materials[0].node_tree.nodes["Principled BSDF"].inputs["Coat Weight"].default_value = 0.
    dam = o.parent
    LF = .42 * 4; frente = lambda s: LF / 2 - LF * tramo(s, 44.50 - 1. / 30, 44.50 + 5. / 30, "lineal")   # borde que avanza, de atrás hacia la cámara
    for q_ in dam.children:
        ys = [v.co.y for v in q_.data.vertices]; lejos = max(ys)
        def rueda(s, lejos=lejos):
            k = min(1., max(.01, (lejos - frente(s)) / .42))
            return dict(location=(0, lejos * (1 - k), 0), scale=(1, k, 1))
        t.anima(q_, rueda)
        for k in t.claves():                                            # la fila que aún no ha salido no deja raya en el asfalto
            q_.hide_render = frente(t.seg(k)) > lejos - .02; q_.keyframe_insert("hide_render", frame=k)
    for o in [*paño.children, *rl.children, *piv.children]:              # el larguero sale cuando los postes ya están arriba: a ras de suelo eran dos barras sueltas
        for k in t.claves():
            o.hide_render = t.seg(k) < 44.545; o.keyframe_insert("hide_render", frame=k)

    E = 1.10
    A = t.fig("obrero", 3.93, -2.10, giro=6, cara="ilusion", escala=E)
    B = t.fig("conductora", 5.20, -2.05, giro=-6, cara="ilusion", escala=E)
    A.parpadea = B.parpadea = False
    # miran caer la lona, se agachan con la boca abierta, despegan a destiempo y rematan chocando las manos por debajo del 99
    A.en(44.63, .07, "sale", cara="asombro").en(44.76, .06, "sale", cara="boquiabierto").en(44.87, .07, "sale", cara="feliz").en(45.19, .07, cara="ilusion").en(45.33, .07, cara="feliz")
    B.en(44.65, .07, "sale", cara="asombro").en(44.79, .06, "sale", cara="boquiabierto").en(44.865, .06, "sale", cara="ilusion").en(45.28, .07, cara="feliz")
    V = lambda *v: np.array(v, float)
    def D(mI, mD, hI=(-.3, -.3, 1), hD=(.3, -.3, 1), pI=(-1, 0, 0), pD=(1, 0, 0), dI=(.9, .8, 0), dD=None):
        return dict(mI=V(*mI), mD=V(*mD), hI=V(*hI), hD=V(*hD), pI=V(*pI), pD=V(*pD), dI=V(*dI), dD=V(*(dI if dD is None else dD)))
    PECHO = D((.15, -.32, .88), (-.15, -.32, .88))
    ASOMA = D((.30, -.28, .86), (-.30, -.28, .86), dI=(.15, 0, 0))                                                   # las manos se abren: algo cae
    ABAJO = D((.38, -.08, .60), (-.38, -.08, .60), hI=(.3, .2, -1), hD=(-.3, .2, -1), dI=(1, 1, 0))                  # carga el salto
    ARRIBA_A = D((.27, -.30, .90), (-.37, -.10, 1.38), hI=(-.2, -.3, 1), hD=(-.4, 0, 1), pD=(0, -1, 0), dI=(1, 1, 0))   # él: un puño al cielo, hacia fuera, y el otro al pecho
    ARRIBA_B = D((.36, -.24, 1.02), (-.30, -.26, .84), hI=(.35, 0, 1), hD=(-.35, 0, 1), pI=(0, -1, 0), pD=(0, -1, 0), dI=(0, 0, 0))   # ella: las dos palmas abiertas junto a la cara
    MEET = (4.55, -2.22)
    def palma(x, giro, z_, lado):                                       # la mano de dentro llega al punto de encuentro
        g = math.radians(giro); dx = MEET[0] - lado * .05 - x; dy = MEET[1] - (-2.10 if lado > 0 else -2.05)
        return ((dx * math.cos(g) + dy * math.sin(g)) / E, (-dx * math.sin(g) + dy * math.cos(g)) / E, z_)
    ARMA_A = D((.50, -.02, 1.02), (-.30, -.20, .80), hI=(.5, 0, 1), pI=(0, -1, 0), dI=(0, 0, 0), dD=(1, 1, 0))
    ARMA_B = D((.30, -.20, .80), (-.50, -.02, 1.02), hD=(-.5, 0, 1), pD=(0, -1, 0), dI=(1, 1, 0), dD=(0, 0, 0))
    CHOC_A = D(palma(3.93 + .08, 6, .94, 1), (-.33, -.16, .82), hI=(.35, 0, 1), pI=(1, -.3, 0), dI=(0, 0, 0), dD=(1, 1, 0))
    CHOC_B = D((.33, -.16, .82), palma(5.20 - .09, -6, .94, -1), hD=(-.35, 0, 1), pD=(-1, -.3, 0), dI=(1, 1, 0), dD=(0, 0, 0))
    FIN_A = D((.30, -.26, .88), (-.37, -.10, 1.36), hD=(-.4, 0, 1), pD=(0, -1, 0), dI=(1, 1, 0))
    FIN_B = D((.34, -.10, 1.38), (-.27, -.28, .90), hI=(.4, 0, 1), pI=(0, -1, 0), dI=(1, 1, 0))
    def pasa(cl, s):
        v = cl[0][3]
        for q, dur, cur, obj in cl[1:]:
            if s < q: break
            k = fg.CURVAS[cur](min((s - q) / dur, 1.))
            v = {c_: v[c_] * (1 - k) + obj[c_] * k for c_ in obj}
        return v
    MA = [(0, 0, "", PECHO), (44.64, .12, "suave", ASOMA), (44.76, .10, "suave", ABAJO), (44.86, .12, "sale", ARRIBA_A),
          (45.08, .11, "suave", ARMA_A), (45.20, .09, "entra", CHOC_A), (45.33, .11, "sale", FIN_A)]
    MB = [(0, 0, "", PECHO), (44.66, .12, "suave", ASOMA), (44.80, .10, "suave", ABAJO), (44.845, .09, "suave", ARRIBA_B),
          (45.11, .09, "suave", ARMA_B), (45.20, .09, "entra", CHOC_B), (45.33, .11, "sale", FIN_B)]

    def bulto(s, a, d):
        h = (s - a) / d
        return math.sin(math.pi * h) if 0 < h < 1 else 0.
    for f, M_, x, y, lado, q0, alto, dentro in ((A, MA, 3.93, -2.10, 1, 44.855, .32, .08), (B, MB, 5.20, -2.05, -1, 44.868, .40, .09)):
        z = float(f.base["pos"][2])
        def vive(s, f=f, M_=M_, x=x, y=y, z=z, lado=lado, q0=q0, alto=alto, dentro=dentro):
            P = pasa(M_, s)
            for c_, v_ in P.items(): f.base[c_] = tuple(v_)
            agacha = tramo(s, q0 - .11, q0 - .03) * (1 - tramo(s, q0, q0 + .06, "sale")) + .7 * bulto(s, q0 + .27, .10)
            vuelo = bulto(s, q0, .29) ** .55 + .42 * bulto(s, 45.21 + (.0 if lado > 0 else .025), .22)
            junta = tramo(s, 45.08, 45.26)
            mirar = tramo(s, 44.61, 44.69) * (1 - tramo(s, q0 - .01, q0 + .09))
            choca = tramo(s, 45.11, 45.22) * (1 - tramo(s, 45.33, 45.44))
            f.base["pos"] = (x + lado * dentro * junta, y, z + alto * vuelo)
            f.base["cadera"] = .46 - .11 * agacha
            f.base["estira"] = 1. - .11 * agacha + .06 * min(1., vuelo * 1.6) + .012 * math.sin(s * 15 + lado)
            f.base["incl"] = (9. * agacha - 6. * vuelo, lado * (-6. * vuelo + 3. * choca))
            f.base["cab"] = (lado * (10. * mirar + 24. * choca), 4. + 19. * mirar - 4. * min(1., vuelo) * (1 - choca), lado * (-10. * vuelo if lado > 0 else 12. * vuelo))
            f.base["mira"] = (lado * (.35 * mirar + .8 * choca), .85 * mirar)
            tuck = vuelo if lado < 0 else .35 * vuelo
            f.base["fI"] = (.095 + .06 * vuelo, -.03 * tuck, .16 * tuck); f.base["fD"] = (-.095 - .06 * vuelo, .06 * (lado < 0) * vuelo, .10 * vuelo + .14 * tuck * (lado < 0))
            if f.sombrero:
                h = s - GOLPE
                a_ = .35 * math.exp(-h * 8) * math.sin(h * 24) if h > 0 else 0.
                f.base["gorro"] = (max(0., .11 * a_) + .05 * bulto(s, q0 + .08, .22), 0., 11. * a_)
        t.cada.append(vive)
    v0_ = t.s.render.motion_blur_shutter
    for s_, v_ in ((44.50, v0_), (44.867, .10), (44.933, .10), (44.967, v0_)):     # el despegue, con obturador corto: ella salía borrosa
        t.s.render.motion_blur_shutter = v_; t.s.render.keyframe_insert("motion_blur_shutter", frame=t.c(s_))
    brillo(t, (MEET[0], MEET[1] - .12, 1.16), 45.285, tam=.17, dura=.15, color="#FFE14A")

    tonos = [uti.esmalte(f"pro_pueblo{i}", k_, .4) for i, k_ in enumerate(("#C4161C", "#1F8A45", "#1D62A8"))] + [uti.esmalte("pro_oro", "#FFC52E", .25)]
    su = np.random.RandomState(32)
    for i in range(230):                                                 # confeti que sacude la lona al soltarse y les llueve encima
        g_, pon = _pieza(f"pro_confeti{i}")
        pz = pon("p", uti.prisma(uti.rect_redondo(.098, .056, .009, 0, 0), -.002, .002), tonos[i % 4])
        if i % 4:                                                        # detrás: llena el cielo por encima de la lona
            x0, y0, z0 = 4.55 + su.uniform(-2.2, 2.2), su.uniform(.2, 1.3), su.uniform(4.2, 6.2)
        else:                                                            # por los lados, delante
            x0, y0, z0 = 4.55 + su.choice((-1, 1)) * su.uniform(1.15, 1.55), su.uniform(-1.6, -.65), su.uniform(2.6, 4.0)
        vx, vz, w_, p_, q = su.uniform(-.5, .5), su.uniform(.7, 3.6), su.uniform(5, 11), su.uniform(0, 6), GOLPE + su.uniform(-.02, .12)
        for k in t.claves():
            h = t.seg(k) - q; hh = max(h, 0.)
            g_.location = (x0 + vx * hh + .06 * math.sin(hh * 11 + p_), y0, max(.06, z0 + .45 * min(hh * 6, 1.) - vz * hh - .7 * hh * hh))
            g_.rotation_euler = (hh * w_ + p_, hh * w_ * .7 + p_, p_ + hh * 2)
            g_.keyframe_insert("location", frame=k); g_.keyframe_insert("rotation_euler", frame=k)
            pz.hide_render = h < 0; pz.keyframe_insert("hide_render", frame=k)


@plano("33", 45.45, 46.95, clima="manana", lugar="radar", tipo="medio", camara="mano",
       que="El radar se vuelve loco: las cifras saltan sin sentido, suelta humo, se dobla y se apaga")
def p33(t):
    t.luz(az=215, al=40, giro=12)
    BUM = 46.40
    CX, CY, CZ = RX, RY, 1.80                                           # pie del radar y centro del panel (medidas del modelo sin escalar)
    t.camara([(45.45, (3.72, -4.95, .62), (4.54, 0, 1.85), 39), (BUM - .03, (3.86, -4.25, .58), (4.56, 0, 1.90), 40.5, 0, "entra"),
              (BUM + .12, (3.62, -5.10, .60), (4.80, 0, 2.08), 37, 3.5, "sale"), (46.95, (3.72, -4.80, .58), (4.98, 0, 1.99), 38.5, 4.5)],
             golpes=[(45.78, .025), (46.14, .035), (46.22, .045), (BUM, .15)], apertura=8.)
    t.mundo(arbol=False, evitar=[(RX, RY, .4), (3.2, -1.1, 1.0), (4.0, -1.1, 1.0), (5.0, -1.1, 1.0), (6.0, -1.1, 1.0), (6.8, -1.1, 1.0)])
    t.s.render.motion_blur_shutter = .12                                 # con la sacudida, el obturador largo borraba las letras
    lona = pancarta("META", ancho=2.45, z=0., alto=1.0, cols=2)          # la de META se suelta de golpe: cae por delante del radar y sale por abajo
    for o in list(lona.raiz.children):
        if "poste" in o.name or "bola" in o.name: o.hide_render = o.hide_viewport = True
    def cae(s):
        n = (s - 45.45) * 30                                              # 0 = primer cuadro
        k = max(n, 0.) / 5.
        return dict(location=(4.40 + .10 * k, -.90, 2.42 - 3.0 * k ** 1.8), rotation_euler=(math.radians(-22 * k), math.radians(4 + 17 * k), 0.))
    t.anima(lona.raiz, cae)
    for o in lona.raiz.children:
        if "poste" in o.name or "bola" in o.name: continue
        for k in t.claves():
            o.hide_render = (t.seg(k) - 45.45) * 30 > 6.5; o.keyframe_insert("hide_render", frame=k)
    r = radar(t)
    partes = uti._partes(r).partes; mallas = [o for o in partes.values() if o.type == "MESH"]
    base_, g0, E = tuple(r.raiz.location), r.raiz.rotation_euler.z, RE
    azar = random.Random(331)
    def pedazo(c, n, queda, dz=0., dx=0.):                               # copia de una cifra con solo algunos de sus puntos
        o0 = partes[f"cifra{c}_{n}"]; o = o0.copy(); o.data = o0.data.copy(); o0.users_collection[0].objects.link(o); o.animation_data_clear()
        b = bmesh.new(); b.from_mesh(o.data); vistos, fuera = set(), []
        todos = [v.co for v in b.verts]; zm = (min(v.z for v in todos) + max(v.z for v in todos)) / 2
        for v0 in b.verts:
            if v0 in vistos: continue
            isla, pila = [v0], [v0]; vistos.add(v0)
            while pila:
                for e in pila.pop().link_edges:
                    for w in e.verts:
                        if w not in vistos: vistos.add(w); isla.append(w); pila.append(w)
            z = sum(v.co.z for v in isla) / len(isla)
            if not queda(z - zm): fuera += isla
        bmesh.ops.delete(b, geom=fuera, context="VERTS")
        for v in b.verts: v.co.z += dz; v.co.x += dx
        b.to_mesh(o.data); b.free()
        return o
    suelto_ = lambda p: (lambda z: azar.random() < p)
    rotas = [[pedazo(0, 8, lambda z: z > -.01, .05), pedazo(1, 5, lambda z: z < .01, -.06)],          # medias cifras, cada una a su altura
             [pedazo(0, 8, suelto_(.38)), pedazo(1, 8, suelto_(.38))],                                # puntos sueltos
             [pedazo(0, 7, lambda z: True, -.11, .03), pedazo(1, 4, lambda z: z > -.05, .10)],        # saltadas de sitio
             [pedazo(0, 9, lambda z: z < .03, -.04), pedazo(1, 8, suelto_(.30), .03), pedazo(1, 2, lambda z: z > .03, .09)]]
    trozos = [o for v in rotas for o in v]; mallas += trozos

    # ── deformaciones del propio modelo: se hincha, se dobla por el poste y queda torcido
    DOB, TOR = math.radians(18), math.radians(9)
    def gira(x, z, px, pz, a):                                           # a > 0: la punta se va hacia +x
        c, s_ = math.cos(a), math.sin(a); dx, dz = x - px, z - pz
        return px + dx * c + dz * s_, pz - dx * s_ + dz * c
    Z0, Z1 = .55, 1.12                                                   # el poste se curva en arco entre estas alturas; de ahí arriba va rígido
    def arco(x, z, a):
        if z <= Z0 or abs(a) < 1e-4: return x, z
        R = (Z1 - Z0) / a; th = a * min(1., (z - Z0) / (Z1 - Z0)); d = max(0., z - Z1)
        return R * (1 - math.cos(th)) + d * math.sin(th) + x * math.cos(th), Z0 + R * math.sin(th) + d * math.cos(th) - x * math.sin(th)
    for o in mallas:
        o.data = o.data.copy()
        b = bmesh.new(); b.from_mesh(o.data)
        if any(v.co.z < .5 for v in b.verts):
            for z_ in (.55, .62, .69, .76, .83, .90, .97, 1.04, 1.12):
                bmesh.ops.bisect_plane(b, geom=[*b.verts, *b.edges, *b.faces], plane_co=(0, 0, z_), plane_no=(0, 0, 1))
        for eje, cortes in ((0, (-.33, -.17, 0., .17, .33)), (2, (1.34, 1.56, 1.80, 2.04, 2.26))):      # más vértices en la chapa: si no, solo se inflaban las letras
            for c_ in cortes:
                bmesh.ops.bisect_plane(b, geom=[*b.verts, *b.edges, *b.faces], plane_co=(c_ if eje == 0 else 0, 0, c_ if eje == 2 else 0), plane_no=(1 if eje == 0 else 0, 0, 1 if eje == 2 else 0))
        b.to_mesh(o.data); b.free()
        o.shape_key_add(name="base")
        K = {n: o.shape_key_add(name=n) for n in ("hincha", "dobla", "tuerce")}
        for k_ in K.values(): k_.slider_min, k_.slider_max = -3., 3.
        for i, v in enumerate(o.data.vertices):
            x, y, z = v.co
            panel = 1.05 < z < 2.56 and y < .052 and abs(x) < .56
            if panel:
                campana = max(0., 1 - (x / .5) ** 2) * max(0., 1 - ((z - CZ) / .65) ** 2)
                K["hincha"].data[i].co = (x * (1.07 + .20 * max(0., 1 - ((z - CZ) / .66) ** 2)), y - (.20 * campana if y < -.02 else -.04 * campana), CZ + (z - CZ) * (1.04 + .12 * max(0., 1 - (x / .52) ** 2)))
                nx, nz = gira(x, z, 0., CZ, TOR); K["tuerce"].data[i].co = (nx, y, nz)
            if z > Z0:
                nx, nz = arco(x, z, DOB); K["dobla"].data[i].co = (nx, y, nz)

    def hincha(s):                                                       # late cada vez más fuerte y más rápido; al reventar se desinfla
        if s < BUM:
            u = tramo(s, 45.50, BUM, "lineal")
            return (.15 * u + .85 * u ** 2.2) * (.78 + .34 * math.sin(2 * math.pi * (3.0 * (s - 45.5) + 3.4 * (s - 45.5) ** 2)))
        return -.45 * math.exp(-(s - BUM) * 12) * math.cos((s - BUM) * 30)
    def dobla(s):
        pre = .40 * tramo(s, 45.84, 46.20)                              # ya se va venciendo antes de reventar
        if s < BUM: return pre
        h = s - BUM - .03
        return pre if h < 0 else 1. - (1 - pre) * math.exp(-h * 9) * math.cos(h * 25) + .22 * tramo(s, 46.72, 46.86, "rebote")
    for o in mallas:
        kb = o.data.shape_keys.key_blocks
        for k in t.claves():
            s = t.seg(k)
            for n, v in (("hincha", hincha(s)), ("dobla", dobla(s)), ("tuerce", dobla(s + .015))):
                kb[n].value = v; kb[n].keyframe_insert("value", frame=k)
    def sitio(s, x, y, z, panel=True):                                   # dónde queda en el mundo un punto del modelo, ya deformado
        d = dobla(s)
        if panel: a, b_ = gira(x, z, 0., CZ, TOR * d); x, z = x + (a - x), z + (b_ - z)
        a, b_ = arco(x, z, DOB * d)
        return np.array((a, y, b_))
    Rz = Matrix.Rotation(g0, 3, "Z")
    def mundo_(p): return Vector(base_) + Rz @ Vector(p) * E

    def vibra(s):
        k = tramo(s, 45.45, BUM, "lineal") ** 1.6 * (1 - tramo(s, BUM, BUM + .03))
        n = random.Random(int(round(s * 30)) * 7 + 1)
        return dict(location=(base_[0] + .016 * k * n.uniform(-1, 1), base_[1], base_[2]),
                    rotation_euler=(math.radians(.5 * k) * n.uniform(-1, 1), math.radians(1.2 * k) * n.uniform(-1, 1) + math.radians(8.5 * k) * math.sin(2 * math.pi * (2.6 * (s - 45.5) + 2.4 * (s - 45.5) ** 2) - .6), g0))
    t.anima(r.raiz, vibra)

    # ── las cifras: cada vez más deprisa; en el último momento se encienden todos los puntos
    seq, s_, i = [(0, 99)], 45.52, 0
    for n in (12, 87, 33, 60, 41, 75, 18, 96, 22, 69, 55, 93, 37, 88):
        if s_ >= BUM - .13: break
        seq.append((s_, n)); s_ += max(.067, .133 - .009 * i); i += 1
    marca(t, r, seq)
    cif = [o for k_, o in partes.items() if k_.startswith("cifra")] + trozos
    CUAL = {14: 0, 15: 0, 18: 1, 19: 1, 20: 2, 21: 2, 22: 3, 23: 3, 24: 0, 25: 1}       # cuadro local -> cifra rota
    for k in t.claves():
        s = t.seg(k); n = int(round((s - 45.45) * 30)) + 1
        j = CUAL.get(n) if s < BUM - .13 else None
        for i_, v_ in enumerate(rotas):
            for o in v_:
                o.hide_render = o.hide_viewport = j != i_
                o.keyframe_insert("hide_render", frame=k); o.keyframe_insert("hide_viewport", frame=k)
        if j is not None:
            for k_, o in partes.items():
                if k_.startswith("cifra"):
                    o.hide_render = o.hide_viewport = True
                    o.keyframe_insert("hide_render", frame=k); o.keyframe_insert("hide_viewport", frame=k)
        elif n in (16, 17):                                              # entre rotura y rotura vuelve el último número
            vale = [m for q_, m in seq if q_ <= s + .005][-1]
            vis_ = {f"cifra1_{vale % 10}", f"cifra0_{vale // 10}"}
            for k_, o in partes.items():
                if k_.startswith("cifra"):
                    o.hide_render = o.hide_viewport = k_ not in vis_
                    o.keyframe_insert("hide_render", frame=k); o.keyframe_insert("hide_viewport", frame=k)
    for k in t.claves():
        s = t.seg(k)
        if BUM - .13 <= s < BUM:                                         # sobrecarga: las dos cifras, todos los segmentos a la vez
            vis = {"cifra0_8", "cifra1_8", "cifra0_1", "cifra1_4", "cifra0_2", "cifra1_7", "cifra0_5", "cifra1_2"}
        elif s >= BUM:
            u = s - BUM
            vis = {"cifra1_7"} if (.17 <= u < .235 or .27 <= u < .305) else set()   # un último parpadeo (enciende, corta, enciende) y muerto
        else:
            continue
        for k_, o in partes.items():
            if k_.startswith("cifra"):
                o.hide_render = o.hide_viewport = k_ not in vis
                o.keyframe_insert("hide_render", frame=k); o.keyframe_insert("hide_viewport", frame=k)
    led = cif[0].data.materials[0].copy()
    for o in cif: o.data.materials.clear(); o.data.materials.append(led)
    fuerza = uti._socket(led)
    for k in t.claves():
        s = t.seg(k)
        fuerza.default_value = uti.LED * (1 + 1.4 * tramo(s, 45.9, BUM, "entra")) if s < BUM else uti.LED * max(.18, .9 - 1.6 * (s - BUM))
        fuerza.keyframe_insert("default_value", frame=k)

    # ── remaches que saltan, uno y luego otro
    pl, oro = uti.esmalte("pro_remache", "#D9DEE5", .25), uti.esmalte("pro_oro", "#FFC52E", .25)
    for i, (x, z, sp, vel) in enumerate(((.41, 2.34, 45.78, (2.5, -.7, 3.4)), (-.41, 1.25, 46.14, (-2.6, -.8, 3.0)), (-.41, 2.34, 46.27, (-2.4, -.5, 3.6)), (.41, 1.25, BUM, (2.8, -1.0, 2.8)))):
        o, pon = _pieza(f"pro_remache{i}")
        pon("c", uti.cilindro((0, -.025, 0), (0, .025, 0), .056, 14), oro); pon("k", uti.bolita(.037, (0, -.028, 0), 10), pl, True)
        for k in t.claves():
            s = t.seg(k); h = s - sp
            p0 = mundo_(sitio(min(s, sp), x * (1 + .12 * hincha(min(s, sp))), -.075, z))
            if h <= 0: o.location = p0; o.rotation_euler = (0, 0, g0)
            else:
                o.location = p0 + Vector((vel[0] * h, vel[1] * h, vel[2] * h - 8.5 * h * h)); o.rotation_euler = (h * 23, h * 17, g0 + h * 9)
            o.keyframe_insert("location", frame=k); o.keyframe_insert("rotation_euler", frame=k)
        if sp < BUM:
            fx.destello(tuple(mundo_(sitio(sp, x * 1.06, -.12, z))), t.c(sp), .34, t.cam, semilla=40 + i, dura=3)

    # ── el panel solar sale disparado
    sol = partes["panel_solar"]; c_sol = Vector((0, .08, 2.77))
    suelto = bpy.data.objects.new("pro_solar_suelto", sol.data.copy()); t.s.collection.objects.link(suelto)
    suelto.shape_key_clear()
    for k in t.claves():
        s = t.seg(k); h = s - BUM
        sol.hide_render = sol.hide_viewport = h >= 0; sol.keyframe_insert("hide_render", frame=k); sol.keyframe_insert("hide_viewport", frame=k)
        suelto.hide_render = suelto.hide_viewport = h < 0; suelto.keyframe_insert("hide_render", frame=k); suelto.keyframe_insert("hide_viewport", frame=k)
        h = max(h, 0.)
        P = mundo_(sitio(BUM - .001, *c_sol, panel=False)) + Vector((-1.45 * h, -1.0 * h, 3.0 * h - 4.6 * h * h))
        M = Matrix.Translation(P) @ Matrix.Rotation(g0, 4, "Z") @ Matrix.Rotation(-h * 8.5, 4, "Y") @ Matrix.Rotation(h * 5, 4, "X") @ Matrix.Scale(E, 4) @ Matrix.Translation(-c_sol)
        suelto.location, suelto.rotation_euler, suelto.scale = M.to_translation(), M.to_euler("XYZ"), (E, E, E)
        for canal in ("location", "rotation_euler", "scale"): suelto.keyframe_insert(canal, frame=k)

    # ── un muelle con su bombilla sale por delante, rebota y queda colgando
    mu, pon = _pieza("pro_muelle")
    P_ = [(.055 * math.cos(a), .055 * math.sin(a), -a / (2 * math.pi * 7)) for a in np.linspace(0, 2 * math.pi * 7, 150)]
    pon("espiral", uti.tubo(P_, .024, 8), pl, True)
    bo, pon = _pieza("pro_bombilla")
    pon("casq", uti.cilindro((0, 0, .02), (0, 0, -.05), .060, 14), uti.esmalte("pro_lona_negra", "#15120F", .55), True)
    pon("luz", uti.bolita(.095, (0, 0, -.11), 16), uti.esmalte("pro_oro", "#FFC52E", .25), True)
    for k in t.claves():
        s = t.seg(k); h = s - BUM - .02
        ver = h >= 0
        for o in [*mu.children, *bo.children]:
            o.hide_render = o.hide_viewport = not ver; o.keyframe_insert("hide_render", frame=k); o.keyframe_insert("hide_viewport", frame=k)
        h = max(h, 0.)
        p0 = mundo_(sitio(max(s, BUM), .38, -.07, 1.22))
        L = .66 * (1 - math.exp(-h * 11) * math.cos(h * 27))             # boing
        cae = tramo(h, .02, .30, "rebote")
        d = Vector((.18 + .28 * math.exp(-h * 3) * math.sin(h * 17), -1.0 + .80 * cae, .25 - 1.20 * cae)).normalized()
        q = Vector((0, 0, -1)).rotation_difference(d)
        mu.location = p0; mu.rotation_euler = q.to_euler("XYZ"); mu.scale = (1, 1, max(.05, L))
        bo.location = p0 + d * max(.05, L); bo.rotation_euler = mu.rotation_euler
        for o in (mu, bo):
            for canal in ("location", "rotation_euler", "scale"): o.keyframe_insert(canal, frame=k)

    # ── las bolitas de luz saltan por el aire y rebotan en el suelo
    ambar = mat.pbr("pro_bolita_luz", "#FFB000", rugosidad=.3, emision="#FFA000", fuerza=2.2)
    su = np.random.RandomState(33)
    for i in range(44):
        o, pon = _pieza(f"pro_bolita{i}")
        pz = pon("b", uti.bolita(1.0, (0, 0, 0), 10), ambar, True)
        x, z = su.uniform(-.36, .36), su.uniform(1.34, 1.80); tam = su.uniform(.022, .042)
        v = (x * su.uniform(8., 14.) + su.uniform(-1.4, 1.4), su.uniform(-3.4, -.6), su.uniform(.2, 5.6))
        p0 = mundo_((x, -.09, z)); o.scale = (tam, tam, tam)
        for k in t.claves():
            h = t.seg(k) - BUM; hh = max(h, 0.)
            px, py, pz_ = p0.x + v[0] * hh, p0.y + v[1] * hh, p0.z + v[2] * hh - 4.9 * hh * hh
            sue = suelo(px, py) + tam
            if pz_ < sue: pz_ = sue + .12 * abs(math.sin(hh * 14)) * math.exp(-hh * 3)
            o.location = (px, py, pz_); o.keyframe_insert("location", frame=k)
            q_ = tam * max(.02, 1 - tramo(hh, .16, .42)) if pz_ > sue + .15 else tam; o.scale = (q_, q_, q_); o.keyframe_insert("scale", frame=k)      # en el aire se apagan; las del suelo quedan
            pz.hide_render = h < 0; pz.keyframe_insert("hide_render", frame=k)

    # ── hollín en la chapa
    ne = mat.pbr("pro_hollin", "#2E2621", rugosidad=1.0)
    ho, pon = _pieza("pro_hollin_m")
    rh = random.Random(9)
    manchas = []
    for i, (x, z, rad) in enumerate(((-.40, 2.37, .15), (.34, 1.29, .13), (-.45, 1.86, .09), (-.40, 1.34, .08))):
        rr = [rad * rh.uniform(.55, 1.15) for _ in range(30)]; P_ = [(x + rr[j] * math.cos(j / 30 * 2 * math.pi), z + rr[j] * math.sin(j / 30 * 2 * math.pi)) for j in range(30)]
        manchas.append(pon(f"m{i}", uti.prisma(P_, -.070 - .001 * i, -.064), ne))
    for o in manchas:
        o.data.transform(Matrix.Translation((-0., 0, 0)))
    ho.parent = r.raiz
    for k in t.claves():
        s = t.seg(k); d = dobla(s)
        ex, ez = arco(0., Z1, DOB * d)
        M = Matrix.Translation((ex, 0, ez)) @ Matrix.Rotation(DOB * d, 4, "Y") @ Matrix.Translation((0, 0, CZ - Z1)) @ Matrix.Rotation(TOR * d, 4, "Y") @ Matrix.Translation((0, 0, -CZ))
        ho.location, ho.rotation_euler = M.to_translation(), M.to_euler("XYZ"); ho.keyframe_insert("location", frame=k); ho.keyframe_insert("rotation_euler", frame=k)
        for o in manchas: o.hide_render = s < BUM; o.keyframe_insert("hide_render", frame=k)

    # ── humo: blanco, luego gris, negro en el estallido y al final un hilo
    def humo(nombre_col, ini, fin, ancho, altura, op, dens, semilla, x=0., vida=30):
        hu = fx.humo_columna((0, 0, 0), ini, fin, altura=altura, ancho=ancho, color=nombre_col, densidad=dens, viento=(.18, .05, 0), vida=vida, opacidad=op, semilla=semilla)
        for k in t.claves():
            p_ = sitio(t.seg(k), x, .03, 2.47, panel=False); hu.location = mundo_(p_); hu.keyframe_insert("location", frame=k)
    humo("#5D636C", t.c(45.62), t.c(46.00), .20, .95, .96, 5.0, 3, -.36, vida=24)      # denso y pegado a la chapa: un penacho, no bolas sueltas
    humo("#454A52", t.c(45.86), t.c(BUM), .29, 1.15, .97, 6.0, 4, .28, vida=24)
    humo("#22252A", t.c(BUM), t.c(BUM + .09), .58, 1.8, .97, 4.0, 5, .0, vida=13)
    humo("#32373E", t.c(BUM + .06), t.n + 20, .12, 1.05, .90, 5.0, 6, .02, vida=22)

    # ── el fogonazo
    fx.destello(tuple(mundo_((0, -.14, 1.62))), t.c(BUM), 2.0, t.cam, semilla=21, dura=3)
    for i, (x, z, ds) in enumerate(((-.55, 2.40, .03), (.52, 1.30, .07))):
        fx.destello(tuple(mundo_((x, -.12, z))), t.c(BUM + ds), .7, t.cam, semilla=25 + i, dura=3)
    l = luz_area("bum", (CX - .1, -1.1, 2.3), (CX, 0, 2.2), .9, 0, "#FFC56A"); l.visible_camera = False
    for k in t.claves():
        h = t.seg(k) - BUM
        l.data.energy = 260 * math.exp(-h * 16) if h >= 0 else 0.
        l.data.keyframe_insert("energy", frame=k)
    for i, sp in enumerate((46.55, 46.78)):                              # y dos chispazos moribundos
        fx.destello(tuple(mundo_(sitio(sp, (.30, -.24)[i], -.12, (1.30, 2.30)[i]))), t.c(sp), .28, t.cam, semilla=50 + i, dura=3)

    # ── lo que queda de la meta: los dos postes, los cuadros del suelo y el confeti que aún está cayendo
    ro, oro_ = uti.esmalte("pro_lona_roja", "#D3141B", .5), uti.esmalte("pro_oro", "#FFC52E", .25)
    po, pon = _pieza("pro_postes_meta")
    for i, x in enumerate((3.50, 6.12)):
        y_ = .75
        pon(f"p{i}", uti.cilindro((x, y_, 0.), (x, y_, 3.25), .075, 16), ro, True)
        pon(f"b{i}", uti.bolita(.15, (x, y_, 3.36), 16), oro_, True)
    dam = damero(4.55, -1.05, 0, nx=14, ny=4, lado=.42, z=suelo(4.55, -1.0) + .045)
    for o in dam.children:
        for m in o.data.materials:
            bsdf = m.node_tree.nodes.get("Principled BSDF") if m.use_nodes else None
            if bsdf and "Coat Weight" in bsdf.inputs: bsdf.inputs["Coat Weight"].default_value = 0.
    tonos = [uti.esmalte(f"pro_pueblo{i}", c_, .45) for i, c_ in enumerate(("#D3141B", "#1E8A43", "#1F63C4", "#FFC52E"))]
    cf = np.random.RandomState(3233)
    for i in range(90):
        g_, pon = _pieza(f"pro_confeti33_{i}")
        pz = pon("p", uti.prisma(uti.rect_redondo(.075, .042, .007, 0, 0), -.002, .002), tonos[i % 4])
        y0 = cf.uniform(-1.7, .5); x0 = 4.55 + cf.uniform(-1.25, 1.55); z0 = cf.uniform(.7, 4.0)
        if y0 < .1 and abs(x0 - 4.58) < .68: x0 = 4.58 + math.copysign(.68 + .7 * abs(x0 - 4.58), x0 - 4.58)      # por delante del panel, solo a los lados
        vz, w_, p_ = cf.uniform(1.5, 2.6), cf.uniform(5, 11), cf.uniform(0, 6)
        piso = suelo(x0, y0) + .056
        for k in t.claves():
            h = t.seg(k) - 45.45
            z_ = max(piso, z0 - vz * h)
            g_.location = (x0 + .07 * math.sin(h * 7 + p_) * (z_ > piso), y0, z_)
            g_.rotation_euler = (h * w_ + p_, h * w_ * .7 + p_, p_) if z_ > piso else (0., 0., p_)
            g_.keyframe_insert("location", frame=k); g_.keyframe_insert("rotation_euler", frame=k)

    # ── los dos aficionados del 32, en primer término: se les cae la sonrisa, respingo y a cubrirse
    E_ = .95; CAB_Z = 1.22 * E_ + .10
    V = lambda *v: tuple(v)
    for tipo, lado, giro_, sitios, q0 in (("obrero", 1, 24, ((3.91, -1.62, .52), (4.01, -1.77, .50), (4.24, -1.49, .53)), 0.),
                                          ("conductora", -1, -24, ((4.71, -1.75, .52), (4.77, -1.96, .50), (4.95, -1.70, .53)), .035)):
        f = t.fig(tipo, sitios[0][0], sitios[0][1], giro=giro_, cara="ilusion", escala=E_, cab=(lado * 20., 14., 0.), mira=(lado * .7, .7),
                  mI=(.30, -.22, .84), mD=(-.30, -.22, .84), dI=(.6, .5, 0.), dD=(.6, .5, 0.))
        f.parpadea = False
        f.en(45.78 + q0, .09, "sale", cara="duda", cab=(lado * 24., 17., lado * 5.), estira=1.05, incl=(-4., 0.))                     # primer chispazo: se les cae la sonrisa
        f.en(45.93 + q0, .08, "suave", cara="asombro", estira=.93, incl=(5., 0.), mI=(.30, -.24, .74), mD=(-.30, -.24, .74))         # anticipa
        f.en(46.03 + q0, .10, "sale", cara="susto", estira=1.09, incl=(-8., lado * -5.), cab=(lado * 16., 10., lado * -8.), sudor=.8,
             mI=(.33, -.14, 1.34), mD=(-.33, -.14, 1.34), hI=V(-.35, 0., 1.), hD=V(.35, 0., 1.), pI=V(-1., 0., 0.), pD=V(1., 0., 0.), dI=(0., 0., 0.), dD=(0., 0., 0.))   # respingo: las manos a la cabeza
        f.en(46.37, .07, "sale", cara="grito", estira=.86, incl=(12., lado * -9.), cab=(lado * -10., 6. if lado > 0 else -8., lado * -14.),
             mI=(.24, -.33, 1.38), mD=(-.24, -.33, 1.38), pI=V(0., -1., 0.), pD=V(0., -1., 0.))                                      # revienta: se cubren
        f.en(46.66 + q0, .12, "suave", cara="boquiabierto", estira=1.0, incl=(1., lado * -3.), cab=(lado * 24., 15., lado * 6.), sudor=.4,
             mI=(.34, -.16, 1.30), mD=(-.34, -.16, 1.30), pI=V(-1., 0., 0.), pD=V(1., 0., 0.))                                       # asoman, boquiabiertos
        def vive(s, f=f, sitios=sitios, lado=lado, q0=q0):
            a, b_, c_ = (np.array(v, float) for v in sitios)
            P = a + (b_ - a) * tramo(s, BUM - .03, BUM + .12, "sale")
            P = P + (c_ - b_) * tramo(s, BUM + .12, 46.95)
            salta = lambda t0, d, h: h * math.sin(math.pi * min(max((s - t0) / d, 0.), 1.))
            z = salta(46.02 + q0, .17, .09) - .07 * tramo(s, 46.37, 46.44) * (1 - tramo(s, 46.58, 46.72))
            x = -lado * .05 * tramo(s, 46.37, 46.46, "sale") * (1 - tramo(s, 46.64, 46.80))
            tiembla = .006 * math.sin(s * 47 + lado) * tramo(s, 46.10, 46.20)
            sube = .15 * tramo(s, BUM - .03, BUM + .12, "sale")                # la cámara mira más arriba y ellos suben con ella: el borde les corta el cuerpo y no se ve suelo debajo
            f.base["pos"] = (P[0] + x + tiembla, P[1], P[2] - CAB_Z + z + sube + .008 * math.sin(s * 9 + lado))
        t.cada.append(vive)


# ─────────────────────────────────────────────── 15. El pueblo quería que vieran su velocidad. Ellos vieron un marcador.
def nervios(t, c, cromo):
    """Junta y nervios del capó, pegados a la chapa con rayos: sin ellos el capó es una losa lisa."""
    ne = uti.esmalte("pro_junta", "#0E2A26", .5); t.s.frame_set(1); dg = bpy.context.evaluated_depsgraph_get(); M = c.r.matrix_world.copy(); I = M.inverted()
    def chapa(x, y):
        ok, q, *_ = t.s.ray_cast(dg, M @ Vector((x, y, 1.6)), M.to_3x3() @ Vector((0, 0, -1)), distance=1.2)
        return tuple(I @ q) if ok else None
    r, pon = _pieza("pro_nervios"); r.parent = c.r
    def raya(n, P, radio, m):
        Q = [q for q in (chapa(*p_) for p_ in P) if q]
        if len(Q) > 2: pon(n, uti.tubo(Q, radio, 8), m, True)
    Y_ = np.linspace(1.15, 2.30, 24)
    raya("filo", [(.20, y) for y in Y_ if y < 1.66 or y > 1.76], .007, cromo)
    for k, (x0, x1) in enumerate(((-.16, -.08), (.56, .48))): raya(f"n{k}", [(x0 + (x1 - x0) * i / 23, y) for i, y in enumerate(Y_)], .009, ne)


@plano("34", 46.95, 49.40, lugar="cabina", tipo="medio", camara="travelling", foto=48.90,
       que="Desde el capó de un coche tranquilo, el radar se acerca y marca un sensato treinta; el ejecutivo lo presenta")
def p34(t):
    t.luz(az=215, al=44, giro=4, panorama=(105., 36., .016))
    F = lambda n: 46.95 + (n - 1) / 30                                   # cuadro local -> segundo
    FREN, PARA, V0 = F(22), F(52), 1.85                                   # llega lanzado, pisa el freno con el 38 y clava el 30
    V1 = .95                                                              # a 30 sigue rodando, y se ve
    def ycar(s):
        y_f = -7.83 + V0 * (FREN - F(1))
        if s < FREN: return -7.83 + V0 * (s - F(1))
        T = PARA - FREN; h = min(s - FREN, T)
        return y_f + V0 * h - (V0 - V1) * h * h / (2 * T) + V1 * max(0., s - PARA)
    def morro(s):                                                         # grados: se clava al pisar, aguanta y al parar rebota
        if s < FREN: return 0.
        if s < PARA: return -1.5 * tramo(s, FREN, FREN + .12, "sale") - 1.3 * tramo(s, PARA - .22, PARA, "entra")
        h = s - PARA
        return -2.8 * math.exp(-h * 6.5) * math.cos(h * 19)
    c = Coche(t, "sedan").ruta([(46.8, 1.9, -7.8), (48.2, 1.9, -6.0), (49.6, 1.9, -5.4)])
    f0 = c.f
    vaiven = lambda s: .22 * math.sin((s - 46.95) * 13.) * tramo(s, PARA - .2, PARA + .1)      # el capó se mece sobre el asfalto
    def anda(s):
        x, _, z, g_, cab, ala = f0(s); return x, ycar(s), z, g_, cab + morro(s) + vaiven(s), ala
    c.f = anda; c.hornear(); c.luces()
    class Ojo:                                                            # el conductor cabecea menos que el capó: por eso se ve moverse
        def M(self, s):
            x, y, z, g_, cab, ala = c.f(s); cab -= .45 * morro(s) + vaiven(s)
            return (Matrix.Translation((x, y, z)) @ Matrix.Rotation(math.radians(g_), 4, "Z") @ Matrix.Translation((0, c.pivote, 0))
                    @ Matrix.Rotation(math.radians(cab), 4, "X") @ Matrix.Rotation(math.radians(ala), 4, "Y") @ Matrix.Translation((0, -c.pivote, 0)))
    mira = lambda x_, z_: (lambda s: (x_, .35 - ycar(s), z_))
    t.camara([(46.95, (-.10, .82, 1.29), mira(2.89, 1.02), 49.5), (F(22), (-.09, .82, 1.29), mira(2.93, 1.02), 49), (PARA, (-.08, .82, 1.29), mira(2.99, 1.03), 43.0),
              (49.40, (-.07, .82, 1.29), mira(3.01, 1.00), 40.0)], sigue=Ojo(), apertura=22.)
    t.mundo(arbol=False, evitar=[(5.32, RY, .4), (3.95, -.35, .3)], pisada=[(3.95, -.35, .7), (6.0, -.6, 1.2)])
    t.s.frame_set(1); dg = bpy.context.evaluated_depsgraph_get(); M_ = c.r.matrix_world.copy()                # altura de la chapa, medida antes de poner el adorno
    def chapa(x):
        ok, q, *_ = t.s.ray_cast(dg, M_ @ Vector((x, 1.72, 1.6)), M_.to_3x3() @ Vector((0, 0, -1)), distance=1.2)
        return (M_.inverted() @ q).z if ok else .88
    XS = np.linspace(-.6, .9, 61); ZS = [chapa(float(x)) for x in XS]
    ad, pon = _pieza("pro_adorno"); satin = mat.pbr("pro_estrella_mate", "#6F8E9F", rugosidad=.85); cromo = uti.acero("pro_cromo", "#E9EDF0", .12)                        # estrella del capó: así se lee que vamos en coche
    pon("pie", uti.cilindro((0, 0, -.05), (0, 0, .050), .010, 12), satin, True); pon("base", uti.cilindro((0, 0, -.05), (0, 0, -.004), .026, 16, .018), satin, True); pon("estrella", uti.prisma(uti.estrella(.034, 0, .050), -.006, .006), satin)
    ad.parent = c.r
    def c_x(s):
        yaw = math.atan2(2.81 + .10, .35 - ycar(s) - .82)
        return -.09 + .90 * math.tan(yaw + math.radians(5.7 - 2.0 * tramo(s, PARA - .5, 49.4)))
    def mece(s):                                                          # quieta: solo compensa el giro de la mirada, y va siempre apoyada en la chapa
        k = c_x(s)
        return dict(location=(k, 1.72, float(np.interp(k, XS, ZS)) + .030), rotation_euler=(0., 0., 0.))
    t.anima(ad, mece)
    nervios(t, c, cromo)
    r = radar(t, giro=-24, x=5.32, escala=1.16); marca(t, r, [(0, 41), (F(14), 39), (F(21), 37), (F(28), 35), (F(34), 33), (F(40), 31), (F(47), 30)])      # la cuenta atrás, de dos en dos
    for o in uti._partes(r).partes.values():                             # la cifra da un respingo cada vez que baja
        o.hide_render = o.hide_render
    pp = uti._partes(r).partes; cu = pp["cuerpo"]; fijo = cu.copy(); fijo.data = cu.data.copy(); cu.users_collection[0].objects.link(fijo); cu.data = cu.data.copy()
    for o, es_cartel in ((cu, True), (fijo, False)):                     # el cuerpo se parte en dos: la caja late; poste y pie, quietos
        bm = bmesh.new(); bm.from_mesh(o.data)
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if (abs(v.co.x) > .22) != es_cartel], context="VERTS"); bm.to_mesh(o.data); bm.free()
    def late(s):                                                          # sube en dos cuadros, baja en cuatro
        k = sum(a_ * (tramo(s, q, q + 2 / 30) - tramo(s, q + 2 / 30, q + 6 / 30)) for q, a_ in ((F(14), .012), (F(21), .014), (F(28), .016), (F(34), .018), (F(40), .02), (F(47), .028)))
        return dict(location=(0., 0., -1.80 * k), scale=(1 + k, 1., 1 + k))
    for n_, o in pp.items():
        if n_ == "cuerpo" or n_ == "letras" or n_ == "led_fondo" or n_.startswith("cifra"): t.anima(o, late)
    for m in {m for n_, o in pp.items() if n_.startswith("cifra") for m in o.data.materials if m}:      # al clavar el 30 las bombillas dan un fogonazo
        e_ = m.node_tree.nodes.get("Principled BSDF")
        if not e_: continue
        e_ = e_.inputs["Emission Strength"]; v0_ = e_.default_value
        for n, k_ in ((46, 1.), (47, 1.9), (48, 2.8), (49, 2.6), (50, 1.6), (52, 1.)):
            e_.default_value = v0_ * k_; e_.keyframe_insert("default_value", frame=t.c(F(n)))
    co_ = np.array([tuple(v.co) for v in cu.data.vertices]); x0_, x1_, z0_, z1_ = co_[:, 0].min(), co_[:, 0].max(), co_[:, 2].min(), co_[:, 2].max()
    zc_ = [v.co.z for n_, o in pp.items() if n_ == "letras" or n_.startswith("cifra") for v in o.data.vertices]; z0_, z1_ = min(zc_) - .10, max(zc_) + .10      # el marco, sin contar el panel solar
    cx_, cz_, ax_, az_ = (x0_ + x1_) / 2, (z0_ + z1_) / 2, (x1_ - x0_) / 2, (z1_ - z0_) / 2
    chisp = uti.esmalte("pro_chispa34", "#FFB000", .5); cb = chisp.node_tree.nodes["Principled BSDF"]; cb.inputs["Emission Color"].default_value = mat._color("#FFC800"); cb.inputs["Emission Strength"].default_value = 2.2
    RAYOS = [(-1, .85), (1, .85), (-1, .45), (1, .45), (-1, .05), (1, .05), (-1, -.40), (1, -.40), (-.45, 1), (.45, 1)]
    for i, (u, w) in enumerate(RAYOS):                                    # rayitas cortas fuera del marco: la cifra queda limpia
        p_ = Vector((cx_ + u * (ax_ + .05), -.14, cz_ + w * (az_ + .05))); d_ = Vector((u, 0., w if abs(w) == 1 else w * .35)).normalized()
        rz, pon_ = _pieza(f"pro_rayo34_{i}"); pon_("r", uti.tubo([(0., 0., 0.), tuple(d_ * .16)], .021, 8), chisp, True); rz.parent = r.raiz
        def vuela(s, p_=p_, d_=d_):
            h_ = tramo(s, F(48), F(55), "sale"); k_ = tramo(s, F(48) - .01, F(49)) * (1 - tramo(s, F(52), F(56)))
            return dict(location=tuple(p_ + d_ * .10 * h_), scale=(max(k_, .001),) * 3)
        t.anima(rz, vuela)
        for o in [rz] + list(rz.children_recursive):
            for n, oculto in ((1, True), (48, False), (56, True)):
                o.hide_render = oculto; o.keyframe_insert("hide_render", frame=t.c(F(n)))
    for n, sh in ((1, None), (53, None), (54, .16), (57, .16), (58, None), (61, .16), (65, .16), (66, None)):      # cabeza nítida en el salto
        if n == 1: sh0 = t.s.render.motion_blur_shutter
        t.s.render.motion_blur_shutter = sh if sh else sh0; t.s.render.keyframe_insert("motion_blur_shutter", frame=t.c(F(n)))

    FX, FY = 3.95, -.35                                                    # en el arcén, junto al poste, y con suelo entre él y el capó
    palma = dict(mI=(.52, -.24, .95), hI=(.9, -.3, .32), pI=(0., -.35, 1.), dI=(.06, 0., 0.))          # la palma abierta hacia el radar
    pecho = dict(mD=(-.06, -.31, .81), hD=(.95, -.15, .2), pD=(0., 1., 0.), dD=(.3, .15, 0.))
    g = t.fig("ejecutivo", FX, FY, giro=-19, cara="orgullo", escala=1.34, cab=(4., 6., 2.), **palma, **pecho); g.parpadea = False
    zg = float(g.base["pos"][2])
    parpadeo = lambda n: g.en(F(n), .03, "corte", ojo=.08).en(F(n + 2), .03, "corte", ojo=1.)
    # gesto 1: ya señala el radar; lo mira, toma un impulso corto y lo ofrece en «pueblo»
    g.en(F(2), .12, "suave", cab=(19., 3., 9.), mira=(.8, .1), estira=1.02)
    g.en(F(3), .08, "sale", cara="ilusion")
    g.en(F(7), .11, "suave", mI=(.37, -.29, .90), mD=(-.08, -.31, .82), estira=.93, incl=(6., 2.))
    g.en(F(11), .13, "sale", **palma, **pecho, estira=1.09, incl=(-6., 9.))
    parpadeo(12)
    g.en(F(14), .15, "suave", cab=(1., 2., 7.), mira=(0., 0.), estira=1.01, incl=(-3., 6.))           # y sonríe a cámara: sonrisa de vendedor
    # gesto de presentador: el brazo sube y barre la cifra de arriba abajo, y le da dos palmaditas al cartel
    g.en(F(14.6), .13, "suave", cab=(-4., 6., -7.), mI=(.33, -.38, 1.00), hI=(.55, -.4, .72), estira=1.08, incl=(-7., 2.))
    g.en(F(19), .11, "entra", mI=(.53, -.24, .80), hI=(.9, -.3, -.05), estira=.91, incl=(5., 10.))
    g.en(F(23), .12, "sale", cab=(20., 8., 0.), mira=(1., .4)); g.en(F(23), .12, cara="sonrie", cejaH=.14)
    g.en(F(24), .09, "sale", mI=(.44, -.30, .95), hI=(.85, -.3, .4), estira=1.04, incl=(-1., 5.))
    g.en(F(27), .06, "entra", mI=(.54, -.23, .87), hI=(.9, -.3, .1), estira=.93, incl=(4., 10.))              # palmadita con el 35
    g.en(F(30), .11, "sale", cab=(-5., 0., -8.), mira=(-.15, 0.), incl=(-4., 4.), estira=1.06, mI=(.42, -.31, .96), hI=(.85, -.3, .45)); g.en(F(30), .13, cara="ilusion")
    g.en(F(33.6), .06, "entra", mI=(.54, -.23, .88), hI=(.9, -.3, .12), estira=.92, incl=(4., 9.))              # y otra con el 33
    g.en(F(34), .06, "suave", mira=(1., .25))                                           # reojo solo con los ojos
    g.en(F(36), .08, "sale", mI=(.52, -.24, .95), hI=(.9, -.3, .32))
    puno_ = dict(hD=(.45, -.3, .85), pD=(.85, .5, -.3), dD=(1., 1., 0.))
    g.en(F(36), .12, "suave", cab=(18., 6., 7.), mira=(1., .3), incl=(2., 7.), estira=.97, mD=(-.15, -.37, .93), **puno_); g.en(F(36), .13, cara="sonrie", cejaH=.26, bw=.30, bc=.42)
    g.en(F(39), .09, "entra", mD=(-.13, -.37, .74), estira=.91, incl=(6., 5.), mI=(.50, -.26, .90))
    g.en(F(42), .11, "sale", cab=(1., 3., -7.), mira=(.1, 0.), mD=(-.17, -.37, .96), estira=1.02, incl=(0., 5.)); g.en(F(42), .12, cara="ilusion", cejaH=.26)
    g.en(F(45), .08, "entra", mD=(-.13, -.37, .75), estira=.91, incl=(6., 5.))
    g.en(F(45), .10, "suave", cab=(15., 6., 5.), mira=(.9, .25))                        # el 30: lo mira y ya no cabe en sí
    # gesto 2: los brazos bajan en arco, se agacha corto y salta con el pulgar arriba
    g.en(F(46), .10, "suave", cab=(4., 9., -3.), estira=.92, incl=(8., 4.), mI=(.45, -.30, .73), mD=(-.20, -.33, .73), hI=(.4, -.6, -.3), hD=(.3, -.7, -.2),
         pI=(-.6, -.3, .6), pD=(.6, .4, 0.), dI=(.6, .5, 0.), dD=(1., 1., 0.))
    g.en(F(49), .10, "suave", estira=.81, incl=(11., 1.), cab=(5., 13., 3.), mI=(.27, -.29, .68), mD=(-.27, -.29, .68), hI=(-.2, -.8, -.4), hD=(.2, -.8, -.4),
         pI=(-1., 0., 0.), pD=(1., 0., 0.), dI=(1., 1., 0.), dD=(1., 1., 0.))
    g.en(F(48), .12, cara="ilusion", cejaH=.3, ba=.52, bw=.33)
    g.en(F(52), .10, cara="feliz")
    g.en(F(53), .12, "sale", cab=(-6., -4., -12.), mira=(0., 0.), incl=(-7., -4.), estira=1.15)
    g.en(F(53), .15, "sale", mD=(-.34, -.42, 1.04), hD=(.62, -.78, 0.), pD=(.78, .62, 0.), dD=(1., -.25, 0.))
    g.en(F(54), .15, "rebote", mI=(.48, -.25, .56), hI=(.9, -.3, .2), pI=(0., -.35, 1.), dI=(.03, 0., 0.))
    g.en(F(63), .07, "sale", estira=.86, incl=(4., 0.)).en(F(65), .25, "muelle", estira=1.04, incl=(-6., -3.))
    g.en(F(65), .14, "rebote", mD=(-.32, -.58, .98), cab=(9., 6., 11.))                                        # y remata empujando el pulgar a cámara
    g.en(F(65), .15, "rebote", mI=(.50, -.24, .82), hI=(.85, -.3, .45))
    g.en(F(70), .10, "rebote", cab=(-7., 0., -8.), mI=(.52, -.25, .87), mD=(-.33, -.55, 1.03), estira=1.07)
    def vive(s):
        h = tramo(s, F(54) - .02, F(63), "lineal")
        salto = .34 * math.sin(math.pi * h)
        calma = 1 - tramo(s, F(8), F(10))                                  # espera meciéndose sobre los talones
        recula = .20 * tramo(s, F(25), F(35)) * (1 - tramo(s, F(46), F(52)))                  # se echa atrás: la cabeza no pisa el radar
        g.base["pos"] = (FX - recula, FY, zg + salto + .025 * abs(math.sin((s - F(1)) * 10.5)) * calma)
        g.base["fI"] = (.095 + .06 * math.sin(math.pi * h), .02, .13 * math.sin(math.pi * h)); g.base["fD"] = (-.095 - .06 * math.sin(math.pi * h), .02, .08 * math.sin(math.pi * h))
    t.cada.append(vive)


@plano("35", 49.40, 51.10, clima="anochecer", lugar="radar de noche", tipo="general", camara="mano",
       que="El mismo radar, visto como lo ven ellos: una atracción de feria con arco de luces, una flecha de neón que lo señala, un noventa y nueve y lluvia de billetes")
def p35(t):
    t.luz(az=300, al=14, giro=4)
    t.camara([(49.4, (3.20, -6.45, .62), (5.54, 0, 1.50), 40), (49.86, (3.20, -6.20, .62), (5.54, 0, 1.50), 41), (50.10, (3.0, -6.95, .52), (5.99, 0, 2.55), 30, 0, "sale"),
              (51.1, (3.18, -6.15, .52), (5.90, 0, 2.50), 30.8)], golpes=[(49.92, .16), (50.42, .08)])
    t.mundo(arbol=False, mojado=.8, evitar=[(RX, RY, .4)], pisada=[(5.8, -1.6, 2.4)])
    r = radar(t); marca(t, r, [(0, 30), (49.90, 99)]); uti.parpadear_velocidad(r, t.c(50.30), t.n, 6); luz_radar(t, fuerza=120)
    brota = lambda s: max(.01, tramo(s, 49.86, 50.04, "rebote"))
    f = t.pieza("uti_flecha", RX + 1.05, RY - .35, 3.16, giro=0, escala=1.0); b = tuple(f.raiz.location); ro = uti.rojo()
    for k in ("abrazaderas", "soportes"): f.partes[k].hide_render = f.partes[k].hide_viewport = True
    f.raiz.scale = (-1., 1., 1.); hondo = suelo(b[0] + .97, b[1])
    pies, pon = _pieza("pro_pies_flecha"); oscuro = uti.esmalte("pro_pies_noche", "#160F14", .75)
    for x in (-.11, .11): pon(f"pie{x}", uti.tubo([(x, .10, 0.), (x, .10, b[2] - hondo + .10)], .040, 12), oscuro)     # torre estrecha: pasa por el hueco entre los dos
    pon("cruz", uti.tubo([(-.11, .10, 2.3), (.11, .10, 2.62)], .022, 10), oscuro); pon("cruz2", uti.tubo([(.11, .10, 2.3), (-.11, .10, 2.62)], .022, 10), oscuro)
    t.anima(f.raiz, lambda s: dict(location=(b[0], b[1], b[2] - 7.0 * (1 - brota(s)))))
    t.anima(pies, lambda s: dict(location=(b[0] + .97, b[1], hondo - 7.0 * (1 - brota(s)))))
    uti.animar_bombillas(f, t.c(49.9), t.n, 6, 9.0, .5); uti.neon(f, 3.2)
    am = uti.foco("pro_feria", "#FFD36A", 7.0); r0, pon = _pieza("pro_marco_feria")
    XI, XD = -.55, .77                                                      # arco ceñido al radar: el poste derecho ya no nace detrás de ella y el izquierdo cabe entero
    P = [(XI, z) for z in np.linspace(.10, 3.95, 15)] + [(x, 3.95) for x in np.linspace(XI + .22, XD - .22, 5)] + [(XD, z) for z in np.linspace(3.95, .10, 15)]
    for i, (x, z) in enumerate(P): pon(f"b{i}", uti.bolita(.062, (x, -.02, z), 12), am, True)
    pon("arco", uti.tubo([(x, .05, z) for x, z in P], .045, 10), ro)
    r0.location = (RX, RY + .02, suelo(RX, RY)); r0.rotation_euler = (0, 0, math.radians(RG))
    t.anima(r0, lambda s: dict(scale=(brota(s),) * 3))
    premio = []
    for tipo, x, y, giro_, q, alto, paso in (("joven", 5.46, -2.45, -46, 0., .11, .34), ("conductora", 4.90, -1.95, -30, .04, .30, .42)):
        f = t.fig(tipo, x, y, giro=giro_, cara="duda", cab=(14., 2., 0.), mI=(.22, -.08, .56), mD=(-.22, -.08, .56))
        z0 = float(f.base["pos"][2])
        f.en(49.50 + q, .10, "suave", cab=(-12., 4., 8.), incl=(5., 0.), estira=.97, mira=(-.8, -.1))                       # se miran, aburridos
        f.en(49.70 + q, .10, "suave", cab=(10., -3., -4.), incl=(0., 0.), estira=1.0, mira=(0., 0.))
        f.en(49.93 + q, .07, "rebote", cara="asombro", ba=.62, bw=.17, ojoE=1.32, pup=.6, cab=(8., -10., 0.), incl=(-9., 0.), estira=1.07,
             mI=(.30, -.14, .66), mD=(-.30, -.14, .66), dI=(0., 0., 0.), dD=(0., 0., 0.))                                      # ¿¡99!? boca abierta
        f.en(50.03 + q, .08, "suave", estira=.84, incl=(8., 0.), mI=(.30, -.16, .52), mD=(-.30, -.16, .52), dI=(1., 1., 0.), dD=(1., 1., 0.))   # se agacha
        f.en(50.11 + q, .09, "sale", cara="grito" if tipo == "joven" else "feliz", ba=.80, bw=.34, estira=1.10, incl=(-7., 0.), cab=(0., -4., 0.),
             mI=(.54, -.10, 1.44) if tipo == "joven" else (.28, -.12, 1.53), mD=(-.28, -.14, 1.52) if tipo == "joven" else (-.29, -.12, 1.53), hI=(.3, 0., 1.), hD=(-.3, 0., 1.), pI=(0., -1., 0.), pD=(0., -1., 0.), dI=(0., 0., 0.), dD=(0., 0., 0.))
        if tipo == "joven":
            # caza billetes: una mano sube abierta mientras la otra cierra el puño y se lo trae al pecho
            def mano(seg, lado, caza):
                sg = 1. if lado == "I" else -1.
                if caza:
                    f.en(seg, .12, "sale", **{"m" + lado: (sg * .22, -.32, .58), "h" + lado: (-sg * .9, -.4, .2), "p" + lado: (-sg * .6, .6, 0.), "d" + lado: (1., 1., 0.)})
                else:
                    f.en(seg, .13, "rebote", **{"m" + lado: ((.58, -.14, 1.42) if lado == "I" else (-.27, -.18, 1.55)), "h" + lado: (sg * (.55 if lado == "I" else .05), -.1, 1.), "p" + lado: (0., -1., 0.), "d" + lado: (0., 0., 0.)})
            for seg, lado, caza in ((50.24, "I", True), (50.42, "I", False), (50.42, "D", True), (50.60, "D", False), (50.60, "I", True), (50.78, "I", False), (50.78, "D", True), (50.96, "D", False), (50.96, "I", True)):
                mano(seg, lado, caza)
            for seg, cab_, inc, es, cara in ((50.24, (20., -2., 10.), (4., 6.), .94, "feliz"), (50.42, (-22., 8., -10.), (-6., -7.), 1.11, "grito"), (50.60, (22., 6., 10.), (-4., 7.), .95, "codicia"),
                                             (50.78, (-20., 10., -8.), (-6., -7.), 1.11, "grito"), (50.96, (16., 4., 8.), (0., 5.), .97, "feliz")):
                f.en(seg, .12, "rebote", cab=cab_, incl=inc, estira=es); f.en(seg, .06, cara=cara)
            premio.append(f)
        else:
            # ella salta: brazos arriba en el aire, puños recogidos al caer
            for i, seg in enumerate((50.39, 50.81)):
                f.en(seg, .11, "suave", mI=(.36, -.22, .98), mD=(-.36, -.22, .98), dI=(1., 1., 0.), dD=(1., 1., 0.), estira=.90, cab=(0., 8., 10. - 20 * i), incl=(5., 0.))
                f.en(seg + .12, .15, "rebote", mI=(.28, -.12, 1.53), mD=(-.29, -.12, 1.53), dI=(0., 0., 0.), dD=(0., 0., 0.), estira=1.11, cab=(0., -6., -10. + 20 * i), incl=(-7., 0.))
        def brinca(s, f=f, x=x, y=y, z0=z0, q=q, alto=alto, paso=paso, hueco=.09 if tipo == "joven" else .15):
            h = s - (50.11 + q)
            x = x + hueco * tramo(s, 49.86, 49.98)      # durante el tirón de cámara se corren: aire entre ella y el poste del arco, sin cortar al chico antes
            if h < 0: f.base["pos"] = (x, y, z0); return
            a = math.sin(math.pi * ((h / paso) % 1.))
            aparta = (.25 if paso < .4 else .265) * tramo(h, 0., .16)                 # al brincar se abren: aire entre los dos y el radar
            f.base["pos"] = (x + aparta + .03 * math.sin(h * 9) * (paso < .4), y, z0 + alto * a)
        t.cada.append(brinca)
    # los billetes que ya cazó, apretados en los puños
    cz = premio[0]
    for lado, desde, giro_b in (("I", 50.33, .5), ("D", 50.51, -.6)):
        o = fx.billete_simple(); t.s.collection.objects.link(o)
        cz.agarra(o, lado, Matrix.Translation((0, .015, .055)) @ Matrix.Rotation(math.pi / 2, 4, "X") @ Matrix.Rotation(giro_b, 4, "Z") @ Matrix.Scale(.72, 4))
        for k in t.claves():
            o.hide_render = o.hide_viewport = t.seg(k) < desde
            o.keyframe_insert("hide_render", frame=k); o.keyframe_insert("hide_viewport", frame=k)
    # lluvia de premio: estos caen desde arriba del cuadro, revolotean y se posan planos
    rng = random.Random(35); molde = fx.billete_simple()
    cam, mir, lente = (3.08, -6.55, .52), (5.97, 0., 2.52), 30.
    ff = Vector(mir) - Vector(cam); ff.normalize(); rr = Vector((ff.y, -ff.x, 0.)).normalized(); uu = rr.cross(ff)
    def sitio(sx, sy):                                                                   # punto del suelo que cae en (sx, sy) del cuadro
        d = ff + rr * ((sx - .5) * 20. / lente) + uu * ((.5 - sy) * 36. / lente)
        k = (.06 - cam[2]) / d.z
        return cam[0] + d.x * k, cam[1] + d.y * k
    # (sx, sy, llega): entran a ras de suelo con el viento, cada uno por su costado, así no tapan el radar ni las caras
    dest = [(.07, .955, 50.02), (.93, .945, 50.05), (.72, .885, 50.10), (.30, .935, 50.14), (.60, .975, 50.20), (.04, .875, 50.24), (.85, .865, 50.28), (.47, .895, 50.32),
            (.17, .900, 50.38), (.66, .930, 50.42), (.97, .895, 50.46), (.80, .985, 50.52), (.38, .985, 50.56), (.12, .840, 50.60), (.55, .850, 50.64), (.90, .915, 50.68),
            (.24, .860, 50.74), (.75, .840, 50.78), (.52, .935, 50.84), (.10, .990, 50.88), (.42, .845, 50.92), (.63, .870, 50.98), (.89, .975, 50.70), (.22, .965, 50.80)]
    for i, (sx, sy, llega) in enumerate(dest):
        x, y = sitio(sx, sy)
        o = molde.copy(); o.data = molde.data; t.s.collection.objects.link(o)
        zl = max(suelo(x, y), 0.) + (.085 if x > 5.4 else .035) + .002 * (i % 5)
        yaw, f1, f2 = rng.uniform(0, 6.28), rng.uniform(0, 6.28), rng.uniform(-1, 1)
        lado = 1. if sx > .56 else -1.
        def cae(s, x=x, y=y, zl=zl, llega=llega, yaw=yaw, f1=f1, f2=f2, lado=lado):
            falta = max(0., llega - s)
            z = zl + min(falta, .30) * .85 + .05 * abs(math.sin(falta * 17 + f1)) * min(falta * 5, 1.)      # a saltitos, y se posa plano
            dx, dy = lado * falta * 3.8, -falta * .9
            libre = tramo(z - zl, 0., .3, "suave")
            return dict(location=(x + dx + .14 * math.sin(s * 6.5 + f1) * libre, y + dy + .08 * math.cos(s * 5 + f1) * libre, z),
                        rotation_euler=(libre * (1.05 * math.sin(s * 9 + f1) + .35), libre * .8 * math.cos(s * 7.5 + f1), yaw + libre * (s - llega) * 4. * f2))
        t.anima(o, cae)
    fx.billetes((RX + .8, -.15, 4.9), t.c(49.62), t.n + 20, cantidad=150, radio=2.4)


# ─────────────────────────────────────────────── 16. Por eso muchos radares se apagan si vas demasiado rápido.
@plano("36", 51.10, 52.90, lugar="radar", tipo="inserto", camara="dolly", foto=52.80,
       que="La cifra del radar sube con el coche que se acerca y, justo a su paso, la pantalla se apaga")
def p36(t):
    q0, qa = 52.46, 52.455                     # el coche pasa y, en ese mismo cuadro, el radar muere
    t.luz(az=325, al=36, giro=166)
    X, Y, E, ZS = 3.83, -2.2, 2.55, .956
    X_IN = -.76                                    # hasta dónde sale la cadera (x del coche)
    CX, CY, CZ = .55, 7.5, .92
    G = math.degrees(math.atan2(CX - X, -(CY - Y))) + 8
    # se acerca a velocidad "de ojo" constante: la distancia a la cámara cae en proporción, así que crece cada vez más deprisa en pantalla
    c = Coche(t, "cupe").ruta([(50.9, 1.9, -13.0, 0), (51.1, 1.9, -9.0, 0), (51.35, 1.9, -5.7, 0), (51.6, 1.9, -3.1, 0), (51.85, 1.9, -1.0, 0),
                               (52.1, 1.9, .9, 0), (52.3, 1.9, 2.3, 0), (q0, 1.9, 2.95, 0), (52.62, 1.9, 3.34, 0), (52.9, 1.9, 3.62, 0)])
    def morro():
        """De cerca, los negros de la chapa cortaban recto y el faro era un parche blanco: aquí todo sigue el relieve modelado."""
        from mathutils.bvhtree import BVHTree
        cu, fa = c.v["carroceria"], c.v["faros"]; cu.data = cu.data.copy()
        esp = lambda pts: [(800 - u, w) for u, w in pts][::-1]            # el otro lado del coche; medidas de la vista frontal de `vehiculos`
        pol = lambda pts: [veh.fre(*p) for p in pts]
        ANTI = [(201, 628), (202, 618), (205.5, 611.5), (211, 608.7), (235, 608), (263, 610.5), (258, 621), (251, 636), (247, 650), (243, 655), (225, 653), (210, 650.5), (203.5, 646), (201, 638)]
        ALTA = [(316, 581), (320, 576), (330, 574), (400, 573.5), (470, 574), (480, 576), (484, 581), (481, 588), (472, 594), (455, 596), (400, 597), (345, 596), (328, 594), (319, 588)]
        BAJA = [(281, 655), (285, 645), (293, 629), (301, 616), (307, 608.5), (314, 604), (326, 602), (400, 601.5), (474, 602), (486, 604), (493, 608.5), (499, 616), (507, 629), (515, 645), (519, 655), (500, 657.5), (400, 659), (300, 657.5)]
        PLACA = [(362.8, 609), (365, 605.5), (370, 604.2), (430, 604.2), (434.4, 605.4), (436.2, 609), (436.2, 634), (434, 638.2), (430, 639.2), (370, 639.2), (365, 638.2), (362.8, 634)]
        FARO = [(193, 548), (197, 541), (206, 537), (230, 541), (262, 547.5), (288, 552.5), (300, 558), (310, 567), (310, 572), (304, 578), (297, 580), (270, 577), (240, 573), (212, 569.5), (200, 567), (194, 560)]
        zonas = [("negro", pol(ANTI)), ("negro", pol(esp(ANTI))), ("negro", pol(ALTA)), ("negro", pol(BAJA)), ("placa", pol(PLACA))]
        bm = bmesh.new(); bm.from_mesh(cu.data); cerca_ = {f for f in bm.faces if f.calc_center_median().y > 1.60}
        for _, P in zonas:                                                # corta la chapa por cada contorno
            for (x0, z0), (x1, z1) in zip(P, P[1:] + P[:1]):
                L2 = (x1 - x0) ** 2 + (z1 - z0) ** 2; caras = []
                for f in cerca_:
                    q = f.calc_center_median(); k = min(max(((q.x - x0) * (x1 - x0) + (q.z - z0) * (z1 - z0)) / L2, 0.), 1.)
                    if (q.x - x0 - k * (x1 - x0)) ** 2 + (q.z - z0 - k * (z1 - z0)) ** 2 < .0009: caras.append(f)
                if caras:
                    geo = list({v for f in caras for v in f.verts}) + list({e for f in caras for e in f.edges}) + caras
                    r_ = bmesh.ops.bisect_plane(bm, geom=geo, plane_co=(x0, 0., z0), plane_no=(z1 - z0, 0., x0 - x1), dist=1e-5)
                    cerca_ |= {g_ for g_ in r_["geom"] if isinstance(g_, bmesh.types.BMFace)}
        bm.to_mesh(cu.data); bm.free()
        cen, nor = veh._datos_caras(cu.data); idx = np.empty(len(cu.data.polygons), np.int32); cu.data.polygons.foreach_get("material_index", idx)
        mats = [m.name.split(".")[0] for m in cu.data.materials]; n_, p_ = mats.index("veh_cupe_negro"), mats.index("veh_cupe_placa")
        delante = cen[:, 1] > 1.60; idx[delante & ((idx == n_) | (idx == p_))] = 0
        for clase, P in zonas:
            idx[delante & (nor[:, 1] > -.25) & veh._en_poligono(cen[:, 0], cen[:, 2], P)] = n_ if clase == "negro" else p_
        cu.data.polygons.foreach_set("material_index", idx); cu.data.update()
        # el faro: carcasa oscura con barniz, cuatro ópticas y una tira de luz, pegadas a la curva de la chapa
        VS, FS = [], []
        for o in (cu, fa):
            b0 = len(VS); VS += [v.co.copy() for v in o.data.vertices]; FS += [[b0 + k for k in p.vertices] for p in o.data.polygons if p.center.y > 1.30]
        bvh = BVHTree.FromPolygons(VS, FS)
        class Chapa:
            def punto(self, vista, a, z, desde=None):
                h_, n2, *_ = bvh.ray_cast(Vector((a, 8., z)), Vector((0., -1., 0.))); return h_, n2
        def lamina(nombre, P, alto, m, paso=.005, alisa=14, lomo=None):
            A = np.array(P); x0, z0 = A.min(0); x1, z1 = A.max(0); nx, nz = max(4, int((x1 - x0) / paso)), max(4, int((z1 - z0) / paso))
            b = bmesh.new(); R_ = [[b.verts.new((x0 + (x1 - x0) * i_ / nx, 0., z0 + (z1 - z0) * k / nz)) for i_ in range(nx + 1)] for k in range(nz + 1)]
            for k in range(nz):
                for i_ in range(nx): b.faces.new((R_[k][i_], R_[k][i_ + 1], R_[k + 1][i_ + 1], R_[k + 1][i_]))
            gx, gz = A.mean(0)
            for (xa, za), (xb, zb) in zip(P, P[1:] + P[:1]):
                n3 = Vector((zb - za, 0., xa - xb)).normalized()
                if n3.dot(Vector((gx - xa, 0., gz - za))) > 0: n3 = -n3
                bmesh.ops.bisect_plane(b, geom=b.verts[:] + b.edges[:] + b.faces[:], plane_co=(xa, 0., za), plane_no=n3, dist=1e-6, clear_outer=True)
            suelo_ = {}
            for v in b.verts:
                h_, *_ = bvh.ray_cast(Vector((v.co.x, 8., v.co.z)), Vector((0., -1., 0.))); suelo_[v] = v.co.y = h_.y if h_ else 2.0
            for _ in range(alisa):
                bmesh.ops.smooth_vert(b, verts=[v for v in b.verts if not v.is_boundary], factor=.6, use_axis_x=False, use_axis_y=True, use_axis_z=False)
            for v in b.verts:
                v.co.y = max(v.co.y, suelo_[v] - .002) + alto
                if lomo: v.co.y += lomo[2] * math.sqrt(max(0., 1. - ((v.co.x - lomo[0]) ** 2 + (v.co.z - lomo[1]) ** 2) / lomo[3] ** 2))
            return pega_lamina(t, c, b, nombre, m)
        fa.data = fa.data.copy(); fa.data.polygons.foreach_set("material_index", np.zeros(len(fa.data.polygons), np.int32)); fa.data.materials.clear(); fa.data.materials.append(cu.data.materials[0])      # el parche viejo pasa a ser chapa
        carcasa = mat.pbr("pro_faro_fondo", "#1A2129", rugosidad=.16, metal=.35, barniz=1.0); aro = uti.acero("pro_faro_aro", "#DDE3E8", .14)
        optica, tira = uti.foco("pro_faro_optica", "#FFF7E2", 2.4), uti.foco("pro_faro_tira", "#FFFFFF", 3.0); espejo = lambda P: esp(P)
        for lado, L_ in ((0, lambda P: P), (1, esp)):
            P = pol(L_(FARO)); lamina(f"pro_faro_{lado}", P, .007, carcasa)
            veh._junta("cupe", f"pro_faro_goma_{lado}", "fre", P, Chapa(), t.s.collection, c.r, .0055)
            lamina(f"pro_faro_tira_{lado}", pol(L_([(199, 563), (212, 565.3), (240, 568.8), (270, 572.8), (297, 575.6), (303, 573.2), (304.5, 575.4), (297, 578.6), (270, 575.6), (240, 571.6), (212, 568.2), (200, 565.8)][:5] + [(297, 578.2), (270, 575.4), (240, 571.6), (212, 568.1), (200, 565.8)])), .012, tira, .003, 4)
            for k, (u, w, rr) in enumerate(((210.5, 552., 8.2), (235., 556., 7.6), (258.5, 560.4, 7.), (280.5, 564.4, 6.2))):
                x_, z_ = veh.fre(u if not lado else 800 - u, w); rr /= 250
                cir = lambda q_: [(x_ + q_ * math.cos(a_), z_ + q_ * math.sin(a_)) for a_ in np.linspace(0, math.tau, 28, endpoint=False)]
                lamina(f"pro_faro_aro_{lado}_{k}", cir(rr), .012, aro, .004, 3, (x_, z_, .006, rr * 1.02)); lamina(f"pro_faro_optica_{lado}_{k}", cir(rr * .74), .017, optica, .004, 3, (x_, z_, .010, rr * .76))
            x_, z_ = veh.fre(220 if not lado else 580, 638.5); cir = [(x_ + .021 * math.cos(a_), z_ + .021 * math.sin(a_)) for a_ in np.linspace(0, math.tau, 24, endpoint=False)]
            lamina(f"pro_antiniebla_{lado}", cir, .010, aro, .004, 3, (x_, z_, .008, .0215))
    morro()
    cam = (CX, CY, CZ)
    t.camara([(51.1, cam, (1.93, 0., 3.00), 34, -3), (52.1, cam, (1.89, 0., 2.96), 34.8, -3), (q0, cam, (1.82, 0., 2.68), 35, -3),
              (52.72, (CX + .19, CY - .25, CZ + .04), (1.815, 1.0, 2.42), 33.8, -5, "sale"), (52.9, (CX + .20, CY - .28, CZ + .04), (1.805, 1.0, 2.41), 33.8, -5)],
             apertura=10., foco=(1.2, 1.5, 1.8), golpes=[(52.3, .03), (q0, .12)], pulso=1.3)
    t.mundo(arbol=False, evitar=[(X, Y, .4)])
    r = radar(t, y=Y, giro=G, escala=E, x=X)
    sacude(t, r, [(51.35, .25), (51.6, .3), (51.82, .4), (52.04, .5), (52.25, .7), (q0, 2.2)], 3)
    marca(t, r, [(0, 52), (51.34, 61), (51.58, 70), (51.80, 79), (52.02, 88), (52.24, 97), (qa, None)])
    led = uti._socket(next(o for k, o in uti._partes(r).partes.items() if k.startswith("cifra")).data.materials[0]); lleno = led.default_value
    for f in range(t.c(51.2), t.c(qa) + 1):                  # cada salto de cifra fogonea; justo antes de morir, chisporrotea
        s = t.seg(f); v = lleno
        for q in (51.34, 51.58, 51.80, 52.02, 52.24):
            if 0 <= s - q < .08: v = lleno * 1.7
        if t.c(qa) - 3 <= f: v = lleno * (.3, 1.9, .5, 0.)[f - t.c(qa) + 3]
        led.default_value = v; led.keyframe_insert("default_value", frame=f)
    f0 = c.f
    def bota(s):
        x, y, z, gg, cab, ala = f0(s); k = 1 - tramo(s, q0 - .05, q0 + .2)
        return x, y, z + .030 * k * abs(math.sin(s * 23)), gg, cab + k * 1.1 * math.sin(s * 19), ala + k * 1.4 * math.sin(s * 13)
    c.f = bota
    c.sin_ventana(); c.hornear(); c.luces(faros=2.0)
    e, q = 1.42, np.array((.33, -.10, .39))
    g = c.sube("joven", "grito", cab=(8., 4., -12.), escala=e, pos=tuple(q), incl=(8., 23.), estira=.84, hI=(.15, -.2, 1.), pI=(0., -1., 0.), dI=(1., 1., 0.), cI=(1., .2, -.3), mira=(0., 0.))
    g.parpadea = False
    fr = lambda n: 51.1 + (n - 1) / 30.              # cuadro local → segundo
    # tres gestos antes del susto: puño que bombea (lejos), señala la cifra que sube y se ríe, los dos puños arriba
    A = dict(mI=(.66, -.16, 1.22), mD=(-.20, .06, -.14), hI=(.15, -.2, 1.), hD=(.35, -.5, .75), pI=(0., -1., 0.), pD=(.4, -.8, -.2), cI=(1., .2, -.3), cD=(-.9, 0., -.8),
             dI=(1., 1., 0.), dD=(.9, .7, 0.), cab=(8., 4., -12.), mira=(0., 0.), incl=(8., 23.))
    B = dict(A, mI=(.56, -.14, .70), hI=(.55, -.3, -.55), pI=(-.4, -.9, 0.), cI=(1., .4, .1), dI=(.7, .5, 0.),
             mD=(-.70, -.46, .93), hD=(-1., -.22, .28), pD=(0., -.3, -1.), cD=(-.5, .2, -1.), dD=(1., .8, 1.), cab=(-27., 7., 5.), mira=(-.85, .30), incl=(8., 20.))
    C = dict(A, mI=(.64, -.18, 1.24), hI=(.25, 0., 1.), mD=(-.09, -.48, .64), hD=(.2, -.2, 1.), pD=(1., 0., 0.), cD=(-1., .1, -.5), dD=(1., 1., 0.), cab=(3., 11., -3.), mira=(0., .05), incl=(7., 20.))
    def grita(s):
        u = min(s, qa - .001); a = math.sin((u - 51.1) * 2 * math.pi * 3.6)
        cabeza = ("cab", "mira")
        def tr(k, n0, dur):                                 # la cabeza sale un cuadro antes que las manos; llegan, se pasan un pelo y asientan
            n0 -= 1 if k in cabeza else 0
            return tramo(u, fr(n0), fr(n0 + dur)) + .10 * math.sin(math.pi * tramo(u, fr(n0 + dur - 1), fr(n0 + dur + 3), "lineal"))
        v = {}
        for k in A:
            q = np.array(A[k], float)
            q = q + (np.array(B[k], float) - q) * tr(k, 18, 5)
            q = q + (np.array(C[k], float) - q) * tr(k, 32, 5)
            v[k] = q
        en_a = 1 - tramo(u, fr(15), fr(18)); en_b = tramo(u, fr(21), fr(23)) * (1 - tramo(u, fr(31), fr(33))); en_c = tramo(u, fr(36), fr(37))
        anti = math.sin(math.pi * tramo(u, fr(15), fr(19), "lineal")) if u < fr(19) else 0.
        anti2 = math.sin(math.pi * tramo(u, fr(30), fr(34), "lineal")) if u < fr(34) else 0.
        golpe = sum(math.sin(math.pi * tramo(u, fr(n), fr(n + 4), "lineal")) for n in (22, 29))       # cada salto de cifra, un golpe de dedo
        v["mI"] = v["mI"] + np.array((.05 * a * en_a + .04 * a * en_c, 0., .14 * a * en_a + .12 * anti + .06 * a * en_b + .09 * a * en_c - .14 * anti2))
        v["mD"] = v["mD"] + np.array((-.07 * golpe * en_b, 0., .05 * golpe * en_b + .09 * a * en_c - .08 * anti2 * (1 if u > fr(31) else 0)))
        v["cab"] = v["cab"] + np.array((5 * a * en_a - 3 * golpe * en_b, 6 * a * (en_a + .6 * en_c) + 5 * math.sin(u * 25) * en_b - 9 * anti2, 4 * a * (en_a + en_c) + 3 * math.sin(u * 25) * en_b))
        for k, q in v.items():
            g.base[k] = tuple(float(z) for z in q)
        g.base["ba"] = .80 + (.14 * math.sin(u * 25) - .06) * en_b
        g.base["gorro"] = (0., 8. * math.sin(u * 31), 0.)
    t.cada.append(grita)
    g.base.update(ojoE=1.18, pup=1.0, bw=.34, bo=.6, ba=.80, bc=.30, bd=1., bl=.9, cejaH=.30, cejaA=.10, feliz=0., tiembla=0.)
    # tres tiempos: se le congela la sonrisa con el puño arriba, se estira de golpe y se lleva las manos a los mofletes (sin abrir los codos: no pisan el panel)
    g.en(qa + .001, .06, "sale", cara="susto", cab=(6., 2., 0.), mira=(-.55, .12), estira=.91)
    g.en(qa + .004, .001, "corte", ojo=.08).en(qa + .07, .001, "corte", ojo=1.)                  # parpadeo en el cambio de cara
    g.en(qa - .01, .05, "suave", mI=(.68, -.18, 1.33), mD=(-.20, -.48, .74))                     # anticipa: los puños suben antes de caer a la cara
    g.en(qa + .045, .14, "suave", mI=(.56, -.21, .50), mD=(.03, -.26, .50), hI=(-.15, 0., 1.), hD=(.15, 0., 1.), pI=(-1., 0., 0.), pD=(1., 0., 0.), cI=(.7, -.2, -.8), cD=(-.7, -.2, -.8),
         dI=(.1, .1, 0.), dD=(.1, .1, 0.), incl=(6., 21.), estira=.74)
    g.en(qa + .185, .10, "suave", mI=(.55, -.21, .58), mD=(.02, -.25, .58))
    g.en(52.518, .05, "sale", cab=(-38., 6., 9.), mira=(-1., .5))                                 # 45-47: se gira a mirar la pantalla muerta
    g.en(52.645, .09, "suave", cab=(7., 9., -7.), mira=(0., .02))                                  # y se vuelve a gritarle a cámara
    g.en(52.69, .14, "suave", bw=.22, ba=.95, bo=1., ojoE=1.32, pup=.62, tiembla=1.0, estira=.78)
    def recorta(s, f):                              # el cuerpo sale de DENTRO: la cadera entra por la ventanilla y no asoma por fuera de la puerta
        T = np.array(c.M(s).inverted() @ f.z.o.matrix_world); R, d = T[:3, :3], T[:3, 3]; Ri = np.linalg.inv(R)
        for m, piso in ((f.z, ZS), (f.h, ZS - .012)):
            P = m.co @ R.T + d
            a0, n0, m0 = m.rango["torso"]; Q = P[a0:a0 + n0 * m0].copy()
            Q[:, 0] = np.maximum(Q[:, 0], X_IN - (ZS - piso) - np.maximum(Q[:, 2] - ZS, 0.) * 1.15)      # ancho de la ventanilla: se abre hacia arriba
            Q[:, 2] = np.maximum(Q[:, 2], piso - .16)                                                    # la sudadera sigue por dentro de la puerta
            P[:, 2] = np.maximum(P[:, 2], piso); P[a0:a0 + n0 * m0] = Q; m.co[:] = (P - d) @ Ri.T
            for k, (a, n, mm) in m.rango.items():
                if k.startswith(("pierna", "cana", "zapato")) or (s < fr(20) - .016 and k.startswith(("brazoD", "mangaD", "punoD", "palmaD", "dedoD"))):
                    m.co[a:a + n * mm] = 0.          # piernas y brazo del volante, recogidos dentro del coche
            m.subir()
    g.extras.append(recorta)
    fx.polvo_ruedas(c.r, t.c(51.2), t.c(q0), color="#E6D8BC", tam=.62)
    for i, (sq, yy, rr) in enumerate(((51.45, -8., 1.9), (51.75, -5., 1.6), (52.05, -3.4, 1.4), (52.28, -1.5, 1.25), (52.44, -.5, 1.2))):
        fx.polvo_impacto((2.5, yy, .12), t.c(sq), radio=rr, color="#E9DCC0", direccion=(.2, -.5, 1.), semilla=3 + i)
    fx.hojas_cayendo((2.0, 1.0, 2.0), t.c(52.2), t.n, cantidad=16, radio=1.8, color="#C9A24A", tam=.09)
    # el chispazo: el panel revienta en chispas, que en el ralentí caen muy despacio
    panel = Vector((X, Y, suelo(X, Y) + 1.56 * E)); frente = Vector((math.sin(math.radians(G)), -math.cos(math.radians(G)), 0.)); lado = Vector((-frente.y, frente.x, 0.))
    ch, pon = _pieza("pro_chispas"); am = uti.foco("pro_chispa", "#FFD84A", 6.0); bla = uti.foco("pro_chispa_blanca", "#FFF8D8", 8.0)
    az = random.Random(36); chispas = []
    for i in range(40):
        a = az.uniform(0, math.tau); v = az.uniform(1.6, 4.6)
        p0 = panel + lado * az.uniform(-.8, .8) + Vector((0, 0, az.uniform(-.5, .4))) + frente * .2
        vel = lado * math.cos(a) * v + Vector((0, 0, math.sin(a) * v)) + frente * az.uniform(.4, 1.8)
        gr = az.uniform(.018, .034)
        o = pon(f"c{i}", uti.cilindro((0, 0, 0), (0, 0, az.uniform(.09, .24)), gr, 6, .001), am if i % 3 else bla)
        chispas.append((o, p0, vel))
    lento = lambda h: h if h < .08 else .08 + (h - .08) * .45          # el tiempo se frena, pero las chispas duran un suspiro
    for o, p0, vel in chispas:
        o.rotation_mode = "QUATERNION"
        for k in t.claves():
            h = t.seg(k) - qa; u = lento(max(h, 0.))
            o.location = p0 + vel * u + Vector((0, 0, -4.5 * u * u))
            o.rotation_quaternion = Vector((0, 0, 1)).rotation_difference((vel + Vector((0, 0, -9. * u))).normalized())
            m_ = max(.001, 1. - tramo(h, .09, .23)); o.scale = (m_, m_, m_); o.hide_render = o.hide_viewport = h < -.001 or h > .23
            for canal in ("location", "rotation_quaternion", "scale", "hide_render", "hide_viewport"): o.keyframe_insert(canal, frame=k)
    for i, (dx, dz, tm) in enumerate(((-.55, -.15, .95), (.45, .25, .6), (.1, -.45, .5))):
        brillo(t, tuple(panel + lado * dx + Vector((0, 0, dz)) + frente * .25), qa + .03 * i, tam=tm, dura=.13 + .02 * i, color="#FFF3B0")
    l = luz_area("ambar", (X - .9, Y + 1.2, 3.6), (1.3, 2.5, 1.2), 1.2, 90, AMBAR); l.visible_camera = l.visible_glossy = False
    for k in t.claves():
        s = t.seg(k); l.data.energy = (60 + 80 * tramo(s, 51.1, 52.3)) if s < qa else 420 * math.exp(-(s - qa) * 22); l.data.keyframe_insert("energy", frame=k)


@plano("37", 52.90, 54.35, lugar="radar", tipo="medio", camara="dolly",
       que="Subido a una nevera, el chico le da golpecitos al radar apagado y se le cae la cara; detrás, el de la grúa se lleva la pizarra")
def p37(t):
    t.luz(az=210, al=42, giro=14)
    t.camara([(52.9, (4.80, -5.25, .86), (4.86, -.3, 1.37), 42), (53.66, (4.85, -5.16, .86), (4.86, -.3, 1.37), 42.8), (54.00, (4.90, -5.07, .88), (4.87, -.3, 1.41), 43.6, 0, "sale"), (54.35, (4.91, -5.04, .88), (4.86, -.3, 1.41), 43.6)],
             golpes=[(53.20, .012), (53.44, .012), (53.68, .022)])
    NX, NY = 5.42, -1.00
    t.mundo(arbol=False, evitar=[(RX, RY, .4), (NX, NY, .45)], pisada=[(5.6, 2.4, 1.3), (6.6, 3.4, 1.3)])
    r = radar(t); marca(t, r, [(0, None)]); sacude(t, r, [(53.20, .5), (53.44, .5), (53.68, .8)], 2.6)
    ne = t.pieza("uti_nevera", NX, NY, giro=8, escala=1.25); z = suelo(NX, NY) + .387 * 1.25
    g = t.fig("joven", NX, NY, z=z, giro=-50, cara="duda", cab=(-12., 2., 0.)); g.parpadea = False
    toca = lambda q, lejos: aqui(g, q, (RX + .36 + .10 * lejos, RY - .22 - .22 * lejos, 2.12 + .04 * lejos))
    alto = dict(hD=(-.7, -.2, .5), pD=(-.5, .2, -.8), dD=(1., 1., 0.)); g.pon(mD=toca(53.0, 1.), **alto)
    for q in (53.20, 53.44, 53.68): g.en(q - .11, .07, "suave", mD=toca(q, 1.)).en(q - .03, .04, "entra", mD=toca(q, 0.))
    for q in (53.20, 53.44, 53.68):
        g.en(q - .10, .07, "suave", estira=1.05, incl=(-3., -2.)).en(q - .03, .05, "entra", estira=.95, incl=(2., -7.)).en(q + .03, .09, "rebote", estira=1.0, incl=(0., -3.))
    g.en(53.06, .10, "rebote", cara="sonrie", cab=(-6., 4., 0.))
    g.en(53.30, .10, "suave", cara="duda", cab=(4., -2., 9.))
    g.en(53.50, .14, "suave", cara="triste", cab=(30., 6., -6.))
    g.en(53.80, .22, "suave", pose="de_pie", cab=(26., 14., -9.), estira=.90, incl=(9., 0.)).en(53.99, .12, "suave", cara="llanto", cab=(8., -6., 7.), estira=1.07, incl=(-2., 0.)).en(54.13, .17, "suave", cab=(31., 10., -7.), estira=.84, incl=(11., 0.))
    g.en(54.02, .12, "rebote", mira=(-.75, -.35))      # y sigue con los ojos cómo se le van los récords
    GY = -.34      # el de la grúa se lleva la pizarra BAJO EL BRAZO: dos zancadas de puntillas, mira si lo ven y en «rápido» sale disparado por la izquierda
    X0, XM, XA, X1, T0, TM, TA, T1 = 4.80, 4.34, 4.44, 2.15, 52.90, 53.56, 53.69, 53.98      # un paso atrás de impulso y la salida en siete cuadros
    k = t.fig("gruero", X0, GY, z=suelo(X0, GY) - .022, escala=1.0, cara="picaro", giro=-70, cab=(40., 8., -4.), incl=(8., 0.))
    for ta, tb, xa, xb, n_ in ((T0, TM, X0, XM, 3), (TM, TA, XM, XA, 1), (TA, T1, XA, X1, 4)):
        k.camina(ta, tb, (xa, GY, suelo(xa, GY) - .022), (xb, GY, suelo(xb, GY) - .022), n_, alza=.10, brazos=False); k.en(ta + .001, .0001, "corte", giro=-70)
    p = pizarra(extra=("5", "SHERIFF", "19", "")); E = .34; p.raiz.scale = (E,) * 3
    for o in p.raiz.children:      # sin caballete: es una tabla bajo el brazo
        if "_pata" in o.name:
            o.hide_render = o.hide_viewport = True
    ma = uti.madera(); ancho, alto, zc = 1.62, 1.50, 1.36      # un marco gordo de madera: hay donde agarrar sin pisar una letra
    rm, pon = _pieza("pro_marco_gordo"); rm.parent = p.raiz
    pon("m", uti.biselar(*uti.marco(uti.rect_redondo(ancho + .17, alto + .17, .06, 0, zc), uti.rect_redondo(ancho - .03, alto - .03, .03, 0, zc), -.046, .046), .014), ma)
    def bote(q):
        ta, tb, n_ = (T0, TM, 3) if q < TM else (TM, TA, 1) if q < TA else (TA, T1, 4)
        return math.sin(min(max((q - ta) / (tb - ta), 0.), 1.) * n_ * math.pi)
    def sitio(q):                                        # centro de la tabla y su giro, en coordenadas de él: pegada al costado que da a cámara
        inc = math.radians(float(k.valor("incl", q)[0]))
        c = Vector((.235, .47 - .30 * math.sin(inc), 1.17 + .022 * abs(bote(q))))
        return c, Matrix.Rotation(math.radians(90), 3, "Z") @ Matrix.Rotation(math.radians(-9 - 3.0 * bote(q)), 3, "Y")
    def carga(q):
        c, R = sitio(q); M = k.raiz(q)
        o = M @ (c - R @ Vector((0., 0., zc * E)))
        return dict(location=tuple(o), rotation_euler=tuple((M.to_3x3().normalized() @ R).to_euler("XYZ")))
    t.anima(p.raiz, carga)
    k.en(53.36, .12, "suave", cab=(70., 4., -8.), mira=(.8, .2), cara="duda").en(53.60, .09, "suave", cab=(30., -4., 4.), mira=(-.6, 0.), cara="picaro", incl=(14., 0.))   # mira de reojo al chico, decide y se escurre
    k.en(53.57, .09, "suave", incl=(-9., 0.), estira=.92).en(53.69, .07, "sale", incl=(19., 0.), estira=1.06)      # se encoge hacia atrás y arranca
    k.pon(cI=(1., .7, .15), cD=(-1., .5, -.6), dI=(1., 1., 0.), dD=(.1, 0., 0.))
    def agarra_marco(s):                                 # el brazo pasa por encima y la mano cierra en el canto de delante
        c, R = sitio(s); M = k.raiz(s); Ri = M.to_3x3().normalized().inverted()
        canto = c + R @ Vector((-.54 * ancho * E, -.035, -(alto / 2 + .34) * E))
        k.base["mI"] = tuple(canto + Vector((.005, -.005, -.012)))
        k.base["hI"] = tuple(Vector((0., .35, .94)).normalized())
        k.base["pI"] = (-1., .1, -.1)
        k.base["mD"] = (-.24, -.27 - .04 * bote(s), .70 + .05 * abs(bote(s)))          # la otra, por delante, de puntillas
        k.base["hD"] = (0., -.6, -.8); k.base["pD"] = (1., 0., 0.)
    t.cada.append(agarra_marco)
    for q in (53.20, 53.44, 53.68):      # cada golpecito suelta su chispa en el panel
        brillo(t, (RX + .29, RY - .34, 2.15), q, tam=.17, dura=.11, color="#FFF3B0")


# ─────────────────────────────────────────────── 17. Que nadie se lo cuente a la abuela.
@plano("38", 54.35, 55.70, lugar="puesto de jugos", tipo="primer_plano", camara="dolly",
       que="El de la grúa mira a los lados y pide silencio con el dedo en los labios")
def p38(t):
    t.luz(az=196, al=42, giro=6)
    X, Y = -5.4, -3.6; z = suelo(X, Y)
    t.camara([(54.35, (X + .38, Y - 2.25, z + 1.12), (X + .02, Y, z + 1.17), 40),
              (54.76, (X + .26, Y - 1.80, z + 1.14), (X, Y, z + 1.19), 38.8, -3, "sale"),
              (55.70, (X + .22, Y - 1.70, z + 1.15), (X, Y, z + 1.195), 37.2, -4)], apertura=3.5, golpes=[(54.95, .006)])
    t.mundo(arbol=False)
    Coche(t, "grua", -7.4, 3.0, 160).hornear().luces(ambar=2.)
    pz = pizarra(extra=("5", "SHERIFF", "19", "")); pz.raiz.scale = (.58,) * 3                  # los récords que se llevó, apoyados en la camioneta
    pz.raiz.location = (-6.80, .45, suelo(-6.80, .45)); pz.raiz.rotation_euler = (math.radians(-11), math.radians(-3), math.radians(12))
    g = t.fig("gruero", X, Y, giro=8, cara="picaro", cab=(-40., 2., 0.)); g.pon(mira=(-.8, 0.)); g.parpadea = False
    for o in g.lentes:                                   # el cristal, un punto más claro: aquí el chiste son los reojos
        for m in o.data.materials:
            if m and m.node_tree and "opacidad" in m.node_tree.nodes: m.node_tree.nodes["opacidad"].inputs[0].default_value = .30
    # mira a la izquierda (1-6), gira en tres cuadros, sostiene la derecha (9-14) y del 15 al 19 sube el dedo: toca en «nadie»
    g.en(54.45, .08, "suave", cab=(-45., 1., 0.))
    g.en(54.53, .07, "suave", mira=(.85, 0.))                                     # los ojos salen antes que la cabeza
    g.en(54.55, .10, "suave", cab=(37., 2., 0.)).en(54.67, .09, "suave", cab=(33., 2., 0.))
    g.en(54.785, .13, "suave", cab=(0., 3., 6.), mira=(0., 0.))
    # «chis»: boca fruncida, mentón recogido
    g.en(54.81, .07, "suave", cara="silba", lid=.16, feliz=0., ojo=1., bw=.215, bo=.60, ba=.075, pup=1.3, cejaH=.24, incl=(10., 0.), estira=.95)
    g.en(54.815, .001, "corte", ojo=.08).en(54.885, .001, "corte", ojo=1.)           # parpadeo en el cambio de cara
    g.en(54.79, .07, "suave", hD=(0., -.06, 1.), pD=(.12, 1., 0.), dD=(1., 1., 1.))
    g.en(54.91, .07, "sale", estira=1.05, incl=(13., 0.)).en(54.98, .14, "rebote", estira=1.0, incl=(11., 0.))
    # con el dedo en los labios (21-30): se viene a la cámara, encoge los hombros y mira de reojo la pizarra del fondo; acaba en el guiño
    g.en(55.00, .26, "suave", cabO=(0., -.075, -.012), incl=(14., 0.))
    g.en(55.03, .14, "suave", estira=.89, cejaH=.34, mI=tuple(np.array(g.valor("mI", 54.35), float) + np.array((.08, -.06, .11))))
    g.en(55.05, .08, "sale", mira=(-.95, .10)).en(55.08, .18, "suave", cab=(-24., 13., -7.))
    g.en(55.33, .08, "suave", mira=(0., 0.))
    g.en(55.34, .18, "suave", cab=(3., 11., -4.), cejaH=.30)
    g.en(55.50, .14, "suave", cab=(2., 7., 10.), lid=.18, incl=(15., 0.), estira=.95, gorro=(0., 6., 0.))
    reposo = np.array(g.valor("mD", 54.35), float)
    def boca(s):                                      # punto de la boca en ejes de la figura: el dedo la sigue gire como gire la cabeza
        inc = g.valor("incl", s); tor = math.radians(g.valor("torsion", s)); cy, cp, cr = np.radians(g.valor("cab", s))
        resp = math.sin(s * 2 * math.pi * .42 + g.fase) * .008 * g.respira
        lean = fg._rx(math.radians(inc[0])) @ fg._ry(math.radians(inc[1])); up = lean @ np.array((0., 0., 1.))
        Cz = np.array((0., 0., g.valor("cadera", s))) + up * (.60 * g.valor("estira", s) * (1 + resp) + fg.R * .80) + np.array((0., 0., resp * .3)) + np.array(g.valor("cabO", s))
        Rc = lean @ fg._rz(tor) @ fg._rz(cy) @ fg._rx(-cp) @ fg._ry(cr)
        u, v = g.valor("bx", s), -.40 + g.valor("by", s)
        d = np.array((math.sin(u) * math.cos(v), -math.cos(u) * math.cos(v), math.sin(v)))
        return Cz + Rc @ (d * np.array((1., .97, .985)) * (fg.R + .004))
    def dedo(s):
        u = tramo(s, 54.80, 54.93)
        k = u + .07 * math.sin(math.pi * tramo(s, 54.91, 55.03, "lineal"))
        if s < 54.79: return
        w = boca(s) + np.array((.036, -.050, -.178))
        g.base["mD"] = tuple(reposo * (1 - k) + w * k + np.array((0., -.16, 0.)) * math.sin(math.pi * u))      # en arco, por delante del peto
    t.cada.append(dedo)
    def remata(s, f):
        if s >= 54.84 and "D" in f.manos:                      # índice largo de dibujo: sube desde el puño y CRUZA los labios fruncidos
            C, fz, p, gg = f.manos["D"]; k = 1.18
            base = C - p * .026 * k - fz * .012 * k + fz * .030 * k + gg * .030 * k
            crece = tramo(s, 54.83, 54.93)
            punta = boca(s) + np.array((0., -.030, .050))
            punta = base + fz * .09 + (punta - base - fz * .09) * crece
            pts = np.array([base + (punta - base) * u + np.array((0., -.012 * math.sin(math.pi * u), 0.)) for u in (0., .25, .5, .75, 1.)])
            f._tubo("dedoD0", pts, np.array((.0195, .019, .018, .0172, .0165)) * k, .0082 * f.trazo)
            f.z.subir(); f.h.subir()
        if s >= 55.59:                                          # guiño, con el toque en «cuente»: un ojo cerrado en arco, el otro abierto
            f._esconde("ojoD", "pupD", "luzD", "luz2D")
            n = f.c.rango["ojoTD"][2]; q = np.linspace(-1, 1, n)
            f._linea("ojoTD", -.315 + .165 * q, .055 + .085 * (1 - q * q), .036 * 2.6 * (.45 + .55 * np.sqrt(np.clip(1 - q * q, 0, 1))), .0038)
            f.c.subir()
    g.extras.append(remata)
    for o in [g.z.o, g.h.o, g.c.o, *(g.sombrero or []), *(g.lentes or [])]:      # el giro de cabeza, nítido: sin gafas barridas
        o.cycles.use_motion_blur = False


@plano("39", 55.70, 56.50, lugar="cabina", tipo="primer_plano", camara="mano",
       que="La abuela, agarrada al volante del cupé, sonríe con todos los dientes, a punto de arrancar")
def p39(t):
    t.luz(az=150, al=42, giro=28, panorama=(92., 19., .012))      # el mismo cielo azul del plano siguiente
    c = Coche(t, "cupe").ruta([(55.5, 1.9, -30.0, 0), (56.28, 1.9, -29.6, 0), (56.42, 1.9, -27.4, 0), (56.6, 1.9, -20.0, 0)]); ralenti(c, 0., 1.6)
    pinta(c, "abuela", tono=.14, sat=.74, luz=.66)                      # el mismo lila, sin quemar: el capó deja ver su brillo
    t.camara([(55.7, (-.54, 2.20, 1.32), (-.36, .05, 1.035), 52), (56.2333, (-.50, 2.09, 1.31), (-.36, .05, 1.03), 61.5), (56.3, (-.52, 2.17, 1.315), (-.36, .05, 1.035), 56, 1, "sale"),      # el impulso atrás, solo 18-20
              (56.4667, (-.47, 1.95, 1.365), (-.36, .05, 1.035), 65, 4, "suave"), (56.5, (-.47, 1.93, 1.37), (-.36, .05, 1.035), 66, 4, "lineal")],      # y en 21-24 se le echa encima
             sigue=c, apertura=4.5, golpes=[(56.36, .025)], pulso=1.2)
    t.mundo(arbol=False); c.hornear(); c.luces(faros=2.2)
    fr = lambda n: 55.7 + (n - 1) / 30.
    BAJA = .056
    c.v["volante"].location.z -= BAJA                                   # el aro, unos centímetros abajo: no le muerde la boca
    cuero = mat.pbr("pro_aro_madera", "#94561F", rugosidad=.4)        # el mismo aro de madera del 17
    for h in c.v["volante"].material_slots:
        h.link = "OBJECT"; h.material = cuero
    d = c.sube("viejita", "codicia", escala=1.0, pos=(0., .02, .005), estira=.72); d.parpadea = False
    aro, asiento = c._local("volante_ancla"), c._local("asiento")          # las manos POR DELANTE del aro, con los dedos doblados hacia ella: ahora se ve que lo agarra
    for mano, lado in (("I", 1), ("D", -1)):
        w = Vector((aro.x - lado * .175, aro.y + .110, aro.z + .140 - BAJA)) - asiento
        d.pon(**{"m" + mano: (-w.x, -w.y - .02, w.z - .005), "h" + mano: (-lado * .30, .10, 1.), "p" + mano: (-lado * .15, 1., -.1), "d" + mano: (1., .85, 0.)})
    d.pon(bw=.43, ba=.50, bc=.50, bd=1., bg=1., bt=0., lid=.05, cejaH=.26, cejaA=.30, cab=(0., -6., 0.), by=.098)      # toda la dentadura, apretada hasta el corte
    d.en(fr(8), .09, "suave", cab=(9., 10., 7.))                          # la cabeza sale un cuadro antes que el cuerpo
    d.en(fr(9) + .004, .001, "corte", ojo=.1).en(fr(10) + .004, .001, "corte", ojo=1.)
    d.en(fr(13), .10, "rebote", cab=(-4., 5., -8.), cejaH=.34, cejaA=.36, mira=(.45, 0.))      # ceja de pilla y reojo, con el destello
    d.en(fr(17), .10, "suave", cab=(2., 6., 4.), feliz=1., cejaH=.32, mira=(0., 0.), bw=.45, ba=.56, incl=(-6., 0.))
    d.en(fr(19), .17, "suave", incl=(-3., 0.), cab=(0., 7., -3.), bw=.47, estira=.70)               # y se echa hacia delante con el coche
    def carcajada(s):                                   # agachada tras el volante, asoma de golpe y la risa la sacude hasta el corte
        sube = .24 * tramo(s, fr(5.5), fr(8)) + .76 * tramo(s, fr(8), fr(11)); pasa = math.sin(math.pi * tramo(s, fr(10), fr(14), "lineal"))
        antes = math.sin(math.pi * tramo(s, fr(7), fr(9), "lineal"))
        k = tramo(s, fr(17), fr(19)); a = math.sin((s - fr(17)) * 2 * math.pi * 7.5)
        d.base["cadera"] = -.030 - .330 * (1 - sube) - .020 * antes + .018 * pasa + .018 * k * abs(a) + .012 * math.sin(s * 38) * (1 - sube)
        d.base["gorro"] = (0., 7. * k * a + 6. * math.sin(s * 30) * (1 - sube), 0.)
    t.cada.append(carcajada)
    t.s.render.motion_blur_shutter = .10                                  # el salto y el arranque, nítidos: sin cara barrida
    brillo(t, tuple(c.punto(fr(13), (-.378, .42, .978))), fr(13), tam=.09, dura=.10, color="#FFFFFF")      # el destello, en un diente
    dg = bpy.context.evaluated_depsgraph_get(); chapa = c.v["carroceria"].evaluated_get(dg)
    def en_capo(x, y):
        ok, p, n, _ = chapa.ray_cast((x, y, 3.), (0., 0., -1.))
        return (p + n * .006) if ok else None
    rf, pon = _pieza("pro_reflejos"); rf.parent = c.r; luz_ = bpy.data.materials.new("pro_reflejo_suave"); luz_.use_nodes = True      # velo de luz casi transparente
    nt = luz_.node_tree; nt.nodes.clear(); em, tr, mz, sal = (nt.nodes.new(n) for n in ("ShaderNodeEmission", "ShaderNodeBsdfTransparent", "ShaderNodeMixShader", "ShaderNodeOutputMaterial"))
    em.inputs["Color"].default_value = mat._color("#F1EAFF"); em.inputs["Strength"].default_value = 1.0; mz.inputs[0].default_value = .22
    nt.links.new(tr.outputs[0], mz.inputs[1]); nt.links.new(em.outputs[0], mz.inputs[2]); nt.links.new(mz.outputs[0], sal.inputs["Surface"])
    for k, (x0, y0, x1, y1, an) in enumerate(((-.66, 1.00, -.36, 1.75, .060), (-.50, 1.00, -.22, 1.68, .014), (.14, 1.05, .34, 1.66, .022))):
        V = []
        for i in range(15):
            u = i / 14; g_ = an * math.sin(math.pi * u) ** .8 + .001
            a_, b_ = (en_capo(x0 + (x1 - x0) * u + dx, y0 + (y1 - y0) * u) for dx in (-g_, g_))
            if a_ is None or b_ is None: continue
            V += [a_, b_]
        if len(V) >= 4:
            pon(f"r{k}", (V, [(2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2) for i in range(len(V) // 2 - 1)]), luz_)
    fx.polvo_ruedas(c.r, t.c(55.74), t.c(56.5), color="#ECEAE4", tam=.22)


@plano("40", 56.50, 57.40, lugar="radar", tipo="general", camara="fija", foto=56.934,
       que="El cupé de la abuela se aleja como un rayo y el radar gira como una peonza, con la pantalla apagada")
def p40(t):
    t.luz(az=215, al=42, giro=28)
    X, Y, E = 4.20, -.20, 1.90                                     # el radar, más cerca del arcén y un punto más grande: es el chiste
    OJO = (1.20, -4.85, 1.30)
    cam = [(56.5, OJO, (3.20, -.9, 2.08), 27), (56.64, OJO, (3.18, -.9, 2.07), 29, 0, "entra"), (56.78, OJO, (2.70, -.7, 2.00), 23.2, 0, "sale"), (56.97, OJO, (2.74, -.7, 2.02), 23.0),
           (57.10, (1.90, -5.20, 1.18), (3.16, -.45, 2.34), 22.4, 0, "suave"), (57.34, (3.05, -5.40, 1.02), (3.18, -.2, 2.74), 29, 0, "sale")]
    t.camara(cam, golpes=[(56.70, .20), (57.11, .06)], apertura=8.)
    t.mundo(arbol=False, evitar=[(X, Y, .4)])
    r = radar(t, y=Y, x=X, escala=E); marca(t, r, [(0, 81), (56.5667, 99), (56.6667, None)])      # se apaga justo cuando ella llega
    b = tuple(r.raiz.location); q0 = 56.70
    fin = math.degrees(math.atan2(cam[-1][1][0] - X, -(cam[-1][1][1] - Y)))        # de cara a la cámara al final
    g0 = math.radians(RG); medio = math.degrees(math.atan2(OJO[0] - X, -(OJO[1] - Y))) + 32            # en el cuadro del medio: tres cuartos, se lee y se ve que gira
    a1 = (medio - RG) % 360 + 360; a2 = a1 + (fin - medio) % 360
    h = lambda s: max(s - q0, 0.)
    # gira como una peonza: frena un instante de cara (se lee y se ve apagada) y sale disparado otra vuelta
    p1 = lambda s: 1. - (1. - min(max((s - q0) / (56.945 - q0), 0.), 1.)) ** 1.5      # una vuelta mas, y sigue girando en el 11 y el 13
    vuelta = lambda s: math.radians((a1 + 360.) * p1(s) + 14. * tramo(s, 56.90, 56.98, "suave") if s <= 56.96 else
                                    (a1 + 360. + 14. * tramo(s, 56.90, 56.98, "suave")) + (a2 - a1 - 14.) * tramo(s, 56.96, 57.155, "sale"))
    from mathutils import Euler
    def gira_(s):
        am = math.exp(-h(s) * 3.2) * tramo(s, q0, q0 + .06)
        aire = math.radians(1.6) * math.sin(s * 95) * tramo(s, 56.55, 56.70) * (1. - tramo(s, q0, q0 + .02))      # tiembla: viene algo muy rápido
        return dict(location=b, rotation_euler=(aire + .10 * math.sin(h(s) * 19) * am, aire * .6 + .17 * am * math.sin(h(s) * 19 + 1.3), g0 + vuelta(s)))
    t.anima(r.raiz, gira_)
    # el poste se parte en dos tramos para que al final quede DOBLADO (bucle: el plano 1 lo vuelve a clavar a pisotones)
    Z0, LARGO = .22, .95; RODILLA = Vector((0., .10, Z0 + LARGO))      # el tramo que se curva va de Z0 a RODILLA
    cuello, _ = _pieza("pro_cuello"); cuello.parent = r.raiz; cuello.location = RODILLA
    cuerpo = uti._partes(r).partes["cuerpo"]; cuerpo.data = cuerpo.data.copy(); bm_ = bmesh.new(); bm_.from_mesh(cuerpo.data)
    bmesh.ops.delete(bm_, geom=[v for v in bm_.verts if (math.hypot(v.co.x, v.co.y - .10) <= .21 and v.co.z < .2) or (math.hypot(v.co.x, v.co.y - .10) <= .07 and v.co.z > 2.6)], context="VERTS")
    bm_.to_mesh(cuerpo.data); bm_.free()
    for o in list(uti._partes(r).partes.values()):
        if o.parent == r.raiz:
            o.parent = cuello; o.location = o.location - RODILLA
    horm = mat.pbr("uti_hormigon", "#A9A69E", rugosidad=.9, relieve=.5, mancha=.2)
    arriba_ = uti.Acum()
    zapata_ = uti.Acum(); zapata_.add(uti.torno([(0, 0), (.19, 0), (.17, .07), (.08, .1), (0, .1)], 20, (0, .1, 0)), horm, .008); zapata_.objeto("pro_zapata", t.s.collection, r.raiz)
    arriba_.add(uti.cilindro((0, 0, -.004), (0, 0, 2.72 - RODILLA.z), .055), uti.acero())
    arriba_.objeto("pro_tramo_alto", t.s.collection, cuello)
    NZ, NL = 34, 16; zs_ = [Z0 * i / 3 for i in range(3)] + [Z0 + LARGO * i / NZ for i in range(NZ + 1)]      # poste de abajo en una sola pieza: se dobla en CURVA, sin codo
    def anillos(a):
        V = []
        for z_ in zs_:
            u = max(z_ - Z0, 0.); th = a * u / LARGO
            if abs(a) > 1e-4: cx, cz = LARGO / a * (1 - math.cos(th)), min(z_, Z0) + LARGO / a * math.sin(th)
            else: cx, cz = 0., z_
            for j in range(NL):
                q = math.tau * j / NL; ca = math.cos(q) * .055
                V.append((cx + ca * math.cos(th), .10 + math.sin(q) * .055, cz - ca * math.sin(th)))
        return V
    F = [(i * NL + j, i * NL + (j + 1) % NL, (i + 1) * NL + (j + 1) % NL, (i + 1) * NL + j) for i in range(len(zs_) - 1) for j in range(NL)]
    poste = bib.malla("pro_poste_curvo", anillos(0.), F, uti.acero(), t.s.collection, r.raiz, True)
    def angulo(s):                                     # se dobla de mas, rebota una vez y se queda doblado
        return -math.radians(47. * tramo(s, 57.108, 57.195, "entra") - 25. * tramo(s, 57.195, 57.255, "suave") + 19. * tramo(s, 57.255, 57.315, "suave") - 9. * tramo(s, 57.315, 57.365, "suave"))
    def dobla(s):
        a = angulo(s)
        x_ = LARGO / a * (1 - math.cos(a)) if abs(a) > 1e-4 else 0.; z_ = Z0 + (LARGO / a * math.sin(a) if abs(a) > 1e-4 else LARGO)
        return dict(location=(x_, .10, z_), rotation_euler=(0., a, 0.))
    t.anima(cuello, dobla)
    def curva(s):
        poste.data.vertices.foreach_set("co", np.array(anillos(angulo(s)), np.float32).ravel()); poste.data.update()
    t.cada.append(curva)
    placa = next(o for k, o in uti._partes(r).partes.items() if "solar" in k)              # y la placa solar se descuelga de un lado
    pivote = Vector((0., .09, 2.74)) - RODILLA; base_p = Matrix.Translation(-RODILLA); placa.rotation_mode = "XYZ"
    def descuelga(s):
        u = max(s - 57.11, 0.); a = -math.radians(48) * tramo(s, 57.11, 57.27, "suave") + (math.radians(13) * math.exp(-(u - .15) * 9) * math.sin((u - .15) * 38) if u > .15 else 0.)
        m = Matrix.Translation(pivote) @ Matrix.Rotation(a, 4, "Y") @ Matrix.Translation(-pivote) @ base_p
        return dict(location=m.translation, rotation_euler=m.to_euler("XYZ"))
    t.anima(placa, descuelga)
    Vb = np.array([v.co for v in cuerpo.data.vertices if v.co.z > .1 and abs(v.co.y - .10) < .4]); xa, z0b, z1b = float(Vb[:, 0].max()), float(np.percentile(Vb[:, 2], 4)), float(Vb[:, 2].max())
    zp = z1b - 1.05                                    # bordes del panel: de ellos salen las estelas
    NE = 18; F_e = [(2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2) for i in range(NE)]; estelas = []; blanco = uti.foco("pro_barrido_blanco", "#FFFFFF", 2.6)
    for lx, lz, an in ((xa, z1b - .10, .050), (-xa, z1b - .34, .034), (xa, zp + .42, .030), (-xa, zp + .10, .044), (xa, zp + .08, .040)):
        o = bib.malla(f"pro_barrido_{len(estelas)}", [(0., 0., 0.)] * (2 * NE + 2), F_e, blanco, t.s.collection); o.cycles.use_motion_blur = False
        estelas.append((o, Vector((lx, .10, lz)), an))
    def barre(s):
        s0 = max(s - .045, q0); giro_ = abs(math.degrees(vuelta(s) - vuelta(s0))); ver = giro_ > 16. and s < 57.09
        if giro_ > 150.:
            s0 = s - (s - s0) * 150. / giro_
        for o, p_, an in estelas:
            o.hide_render = o.hide_viewport = not ver
            V = []
            for i in range(NE + 1):
                s_ = s0 + (s - s0) * i / NE
                M = Matrix.Translation(Vector(b)) @ Euler(gira_(s_)["rotation_euler"], "XYZ").to_matrix().to_4x4() @ Matrix.Scale(E, 4)
                P = M @ (cuerpo.location + RODILLA + p_ * 1.0); w = an * (i / NE) ** 1.3 + .002
                V += [(P.x, P.y, P.z + w), (P.x, P.y, P.z - w)]
            o.data.vertices.foreach_set("co", np.array(V, np.float32).ravel()); o.data.update()
    t.cada.append(barre)
    giros, pon = _pieza("pro_giros"); bl = uti.foco("pro_giros_blanco", "#FFFFFF", 3.2)
    for k, (z, rad, a0, lar) in enumerate(((2.03, 1.36, -3.35, 2.3), (3.42, 1.40, 1.90, .95), (4.88, 1.20, -2.70, 2.4))):      # rayas de cómic que giran con él
        A = [a0 + lar * i / 22 for i in range(23)]
        for i in range(22):
            g_ = .036 * ((i + 1) / 22) ** 1.2 + .003
            pon(f"r{k}_{i}", uti.cilindro((rad * math.cos(A[i]), rad * math.sin(A[i]), z), (rad * math.cos(A[i + 1]), rad * math.sin(A[i + 1]), z), g_, 8), bl, True)
    t.anima(giros, lambda s: dict(location=b, rotation_euler=(0, 0, (vuelta(s) - vuelta(56.933)) * .55), scale=(1., 1., 1.)))
    for o in giros.children:
        for k_, oculto in ((0, True), (t.c(56.76), False), (t.c(57.14), True)):
            o.hide_render = oculto; o.keyframe_insert("hide_render", frame=k_)
    c = Coche(t, "cupe").ruta([(56.34, 3.05, -30.0, 0), (56.60, 3.05, -11.0, 0), (56.68, 3.05, -4.3, 2), (56.78, 2.60, -1.9, 11), (56.93, 2.44, -.2, 12), (57.04, 2.42, 1.6, 8),
                               (57.14, 2.42, 5.4, 3), (57.24, 2.3, 11.0, 0), (57.40, 2.1, 24.0, 0)])
    t.s.render.motion_blur_shutter = .09
    def zaga():
        """De cerca, el negro del paragolpes cortaba recto junto al escape y el piloto era un parche: aquí siguen el relieve modelado."""
        from mathutils.bvhtree import BVHTree
        cu, pi = c.v["carroceria"], c.v["pilotos"]; cu.data = cu.data.copy()
        esp = lambda pts: [(800 - u, w) for u, w in pts][::-1]            # el otro lado; medidas de la vista de cola de `vehiculos`
        pol = lambda pts: [veh.tra(*p) for p in pts]
        BAJO = [(232, 650), (232.5, 640), (236, 632), (243, 626), (253, 623.8), (263, 625), (273, 628), (282, 629.5), (400, 630), (518, 629.5), (527, 628), (537, 625), (547, 623.8), (557, 626), (564, 632), (567.5, 640), (568, 650), (566, 668), (560, 684), (240, 684), (234, 668)]
        PLACA = [(360, 523), (363, 519.8), (368, 519.2), (432, 519.2), (437, 519.8), (440, 523), (440, 550), (437.5, 553.8), (433, 554.8), (368, 554.8), (362.5, 553.8), (360, 550)]
        PILOTO = [(211.5, 503), (214.5, 497.8), (226, 495.8), (250, 498), (277, 502), (305, 505.5), (327, 508.6), (318, 513.5), (300, 523.5), (286, 532), (276, 536), (250, 537), (226, 537), (218, 533.5), (213.5, 523)]
        zonas = [("negro", pol(BAJO)), ("placa", pol(PLACA))]
        bm = bmesh.new(); bm.from_mesh(cu.data); cerca_ = {f for f in bm.faces if f.calc_center_median().y < -1.55}
        for _, P in zonas:
            for (x0, z0), (x1, z1) in zip(P, P[1:] + P[:1]):
                L2 = (x1 - x0) ** 2 + (z1 - z0) ** 2; caras = []
                for f in cerca_:
                    q_ = f.calc_center_median(); k = min(max(((q_.x - x0) * (x1 - x0) + (q_.z - z0) * (z1 - z0)) / L2, 0.), 1.)
                    if (q_.x - x0 - k * (x1 - x0)) ** 2 + (q_.z - z0 - k * (z1 - z0)) ** 2 < .0009: caras.append(f)
                if caras:
                    geo = list({v for f in caras for v in f.verts}) + list({e_ for f in caras for e_ in f.edges}) + caras
                    r_ = bmesh.ops.bisect_plane(bm, geom=geo, plane_co=(x0, 0., z0), plane_no=(z1 - z0, 0., x0 - x1), dist=1e-5)
                    cerca_ |= {g_ for g_ in r_["geom"] if isinstance(g_, bmesh.types.BMFace)}
        bm.to_mesh(cu.data); bm.free()
        cen, nor = veh._datos_caras(cu.data); idx = np.empty(len(cu.data.polygons), np.int32); cu.data.polygons.foreach_get("material_index", idx)
        mats = [m.name.split(".")[0] for m in cu.data.materials]; n_, p_ = mats.index("veh_cupe_negro"), mats.index("veh_cupe_placa")
        detras = cen[:, 1] < -1.55; idx[detras & ((idx == n_) | (idx == p_))] = 0
        for clase, P in zonas:
            idx[detras & (nor[:, 1] < (.6 if clase == "negro" else -.1)) & veh._en_poligono(cen[:, 0], cen[:, 2], P)] = n_ if clase == "negro" else p_
        cu.data.polygons.foreach_set("material_index", idx); cu.data.update()
        VS, FS = [], []
        for o in (cu, pi):
            b0 = len(VS); VS += [v.co.copy() for v in o.data.vertices]; FS += [[b0 + k for k in p.vertices] for p in o.data.polygons if p.center.y < -1.30]
        bvh = BVHTree.FromPolygons(VS, FS)
        class Chapa:
            def punto(self, vista, a, z, desde=None):
                h_, n2, *_ = bvh.ray_cast(Vector((a, -8., z)), Vector((0., 1., 0.))); return h_, n2
        def lamina(nombre, P, alto, m, paso=.005, alisa=12):
            A = np.array(P); x0, z0 = A.min(0); x1, z1 = A.max(0); nx, nz = max(4, int((x1 - x0) / paso)), max(4, int((z1 - z0) / paso))
            b = bmesh.new(); R_ = [[b.verts.new((x0 + (x1 - x0) * i_ / nx, 0., z0 + (z1 - z0) * k / nz)) for i_ in range(nx + 1)] for k in range(nz + 1)]
            for k in range(nz):
                for i_ in range(nx): b.faces.new((R_[k][i_], R_[k + 1][i_], R_[k + 1][i_ + 1], R_[k][i_ + 1]))
            gx, gz = A.mean(0)
            for (xa, za), (xb, zb) in zip(P, P[1:] + P[:1]):
                n3 = Vector((zb - za, 0., xa - xb)).normalized()
                if n3.dot(Vector((gx - xa, 0., gz - za))) > 0: n3 = -n3
                bmesh.ops.bisect_plane(b, geom=b.verts[:] + b.edges[:] + b.faces[:], plane_co=(xa, 0., za), plane_no=n3, dist=1e-6, clear_outer=True)
            suelo_ = {}
            for v in b.verts:
                h_, *_ = bvh.ray_cast(Vector((v.co.x, -8., v.co.z)), Vector((0., 1., 0.))); suelo_[v] = v.co.y = h_.y if h_ else -2.0
            for _ in range(alisa):
                bmesh.ops.smooth_vert(b, verts=[v for v in b.verts if not v.is_boundary], factor=.6, use_axis_x=False, use_axis_y=True, use_axis_z=False)
            for v in b.verts: v.co.y = min(v.co.y, suelo_[v] + .002) - alto
            return pega_lamina(t, c, b, nombre, m)
        pi.data = pi.data.copy(); pi.data.polygons.foreach_set("material_index", np.zeros(len(pi.data.polygons), np.int32)); pi.data.materials.clear(); pi.data.materials.append(cu.data.materials[0])      # el parche viejo pasa a ser chapa
        vidrio = uti.foco("pro_piloto_vidrio", "#FF1208", .55, base="#8E0B0B"); led = uti.foco("pro_piloto_led", "#FF3A22", 4.2, base="#C41408")
        LED = [(217, 506.5), (221, 502), (250, 503.8), (277, 507.4), (303, 510.6), (300, 513.4), (277, 511.6), (250, 508.2), (224, 507), (221.5, 510)]
        for lado, L_ in ((0, lambda P: P), (1, esp)):
            P = pol(L_(PILOTO)); lamina(f"pro_piloto_{lado}", P, .008, vidrio)
            veh._junta("cupe", f"pro_piloto_goma_{lado}", "tra", P, Chapa(), t.s.collection, c.r, .005)
            lamina(f"pro_piloto_led_{lado}", pol(L_([(218, 506.5), (221, 502.2), (250, 504), (277, 507.6), (304, 511), (300, 514), (277, 511.9), (250, 508.4), (222, 507.2)])), .013, led, .003, 3)
            lamina(f"pro_piloto_led2_{lado}", pol(L_([(219, 524), (250, 526.5), (285, 525.5), (281, 529.5), (250, 530.4), (221, 528)])), .013, led, .003, 3)
    zaga()
    pinta(c, "abuela"); c.sin_ventana(); c.hornear(); c.luces(pilotos=3.)
    e, q = 1.62, np.array((-.11, -.16, .28))
    d = c.sube("viejita", "feliz", escala=e, pos=tuple(q), incl=(4., 38.), estira=1.0, hI=(.3, -.1, 1.), pI=(0., 1., 0.), dI=(1., .7, 0.), cI=(.7, -.2, -.6)); d.parpadea = False
    d.base["hD"], d.base["pD"], d.base["dD"], d.base["cD"] = (-.35, -.1, 1.), (0., 1., 0.), (1., .7, 0.), (-.7, -.2, -.6); d.base["mI"] = (.30, -.34, .42)
    d.base["fI"], d.base["fD"] = (.02, -.20, -.30), (-.16, -.20, -.30)
    for o in [d.z.o, d.h.o, d.c.o, *(d.sombrero or []), *(d.lentes or [])]:      # la última vez que se la ve: nítida
        o.cycles.use_motion_blur = False
    def saluda(s):                                     # la cara sigue a la cámara y el puño bombea
        a = math.sin((s - 56.5) * 2 * math.pi * 4.0)
        d.base["mD"] = (-.52 - .05 * a, -.24, 1.02 + .09 * a)
        M = d.raiz(s); inc = d.base["incl"]; L = Matrix.Rotation(math.radians(inc[0]), 3, "X") @ Matrix.Rotation(math.radians(inc[1]), 3, "Y")
        v = (L.inverted() @ (M.to_3x3().normalized().inverted() @ (Vector(OJO) - M @ (L @ Vector((0, 0, .75)))))).normalized()
        gi = max(-165., min(165., math.degrees(math.atan2(v.x, -v.y)))); al = max(-10., min(30., math.degrees(math.asin(v.z))))
        tor = max(-38., min(38., gi * .4)); d.base["torsion"] = tor
        d.base["cab"] = (gi - tor, al, -10. + 4 * a)
    t.cada.append(saluda)
    d.en(56.76, .08, "rebote", cara="ilusion").en(56.88, .10, "rebote", cara="feliz")
    ne = mat.pbr("pro_goma_mate", "#121010", rugosidad=1.0); T = np.arange(56.66, 57.40, .012)      # dos marcas de goma que nacen bajo las ruedas
    for lado in (-.74, .74):
        P = np.array([c.punto(s, (lado, -1.32, 0.))[:2] for s in T]); D = np.gradient(P, axis=0); D /= np.maximum(np.linalg.norm(D, axis=1), 1e-6)[:, None]
        N = np.stack((-D[:, 1], D[:, 0]), 1) * .11
        for k in range(len(T) - 1):
            v_ = [(*(P[k] + N[k]), .040), (*(P[k] - N[k]), .040), (*(P[k + 1] - N[k + 1]), .040), (*(P[k + 1] + N[k + 1]), .040)]
            o = bib.malla(f"pro_goma_{lado}_{k}", v_, [(0, 1, 2, 3)], ne, t.s.collection)
            o.hide_render = True; o.keyframe_insert("hide_render", frame=0); o.hide_render = False; o.keyframe_insert("hide_render", frame=max(1, t.c(T[k + 1])))
    # la estela: humo bajo y seguido, pegado a las ruedas; cada bocanada nace donde pisa la rueda y se deshace detrás
    rng = random.Random(7); humo = fx._mat_bocanada("#EFE9DC", .95); estela = fx._vacio("fx_estela40"); nubes = []
    S = np.arange(56.58, 57.40, .0015)
    for lado in (-.76, .76):
        P = np.array([c.punto(s, (lado, -1.62, 0.)) for s in S]); largo_ = 0.
        for k in range(1, len(S)):
            largo_ += float(np.linalg.norm(P[k, :2] - P[k - 1, :2]))
            if largo_ < .14 or not -5.5 < P[k, 1] < 20.: continue
            largo_ = 0.
            o = fx._nueva_bocanada("fx_estela40_b", humo, estela, rng)
            q_ = Vector((P[k, 0] + rng.uniform(-.07, .07), P[k, 1] + rng.uniform(-.07, .07), 0.))
            nubes.append((o, q_, (S[k] - t.ini) * 30. + 1., [rng.random() for _ in range(4)]))
    def humea(f):
        for o, q_, nace, z in nubes:
            e_ = f - nace
            if e_ < 0 or e_ > 11:
                fx._ocultar(o); continue
            radio = (.075 + .085 * fx._suave(0, 4, e_)) * (.8 + .45 * z[0]) * (1. - .8 * fx._suave(5, 11, e_))
            fx._poner_bocanada(o, q_ + Vector((0, 0, radio * .70 + .012 * e_ * z[1])), radio, .92 * (1. - fx._suave(6, 11, e_)), fx._suave(4, 11, e_), z[2], (z[0] * 6, z[1] * 6, z[3] * 6))
    fx._registrar(humea)
    fx.hojas_cayendo((3.6, -1.6, 2.4), t.c(56.72), t.n, cantidad=20, radio=1.4, color="#C9A24A", tam=.12)
    sh = t.fig("sheriff", -8., 9., escala=1.0); sh.parpadea = False
    V_ = np.array([v.co for v in cuerpo.data.vertices if v.co.z > .1]); esq = Vector(V_[int(np.argmax(V_[:, 0] * .8 + V_[:, 2]))])      # la esquina de arriba, en ejes del panel
    T0_, TG = 56.945, 57.10                                                  # cae desde el cuadro 15, aterriza en el 19
    esq.x *= .72
    def cuelga(s, f):
        for o in (f.z.o, f.h.o, f.c.o, *(f.lentes or [])):
            o.hide_render = o.hide_viewport = True
        L = Matrix.Translation(Vector(dobla(s)["location"])) @ Matrix.Rotation(dobla(s)["rotation_euler"][1], 4, "Y")
        M = Matrix.Translation(Vector(b)) @ Euler(gira_(s)["rotation_euler"], "XYZ").to_matrix().to_4x4() @ Matrix.Scale(E, 4)
        k = min(max((s - T0_) / (TG - T0_), 0.), 1.); u = max(s - TG, 0.)
        if s < TG:                                     # apunta a donde va a estar la esquina, no la persigue mientras gira
            M = Matrix.Translation(Vector(b)) @ Euler(gira_(TG)["rotation_euler"], "XYZ").to_matrix().to_4x4() @ Matrix.Scale(E, 4); L = Matrix.Translation(Vector(dobla(TG)["location"]))
        P = M @ L @ (cuerpo.location + esq)
        brinco = .26 * math.sin(math.pi * min(max((s - 57.205) / .115, 0.), 1.))      # el rebote del poste lo lanza y vuelve a caer
        P = P + Vector((-3.3 * (1. - k), .7 * (1. - k), 1.30 * (1. - k ** 2.2) + .06 + brinco + (.09 * math.exp(-u * 14) * abs(math.sin(u * 30)) if u else 0.)))
        ladeo = math.radians(24) + math.radians(-75) * (1. - k) + (math.radians(30) * math.exp(-u * 6.5) * math.sin(u * 2 * math.pi * 6.0) * (1. - tramo(s, 57.32, 57.365)) if u else 0.)
        frente = (Vector(cam[-1][1]) - P).normalized()
        R_ = Matrix.Rotation(math.atan2(frente.x, -frente.y), 4, "Z") @ Matrix.Rotation(math.radians(14), 4, "X") @ Matrix.Rotation(ladeo, 4, "Y")
        H = Matrix.Translation(P) @ R_ @ Matrix.Scale(1.75, 4) @ Matrix.Translation((0., 0., -.085))
        for o in f.sombrero:
            o.matrix_world = H; o.hide_render = o.hide_viewport = s < T0_ - .001
    sh.extras.append(cuelga)
