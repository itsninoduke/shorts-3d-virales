"""«El radar»: historia propia de muestra del cartoon pro, atada a los tiempos de la voz (words.json)."""
import math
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


def suelo(x, y):
    return mundo.alto_suelo(x, y)


def radar(t, y=RY, giro=RG, escala=RE, x=RX):
    r = t.pieza("uti_radar", x, y, giro=giro, escala=escala)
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
        for k in range(0, t.n + 2):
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
        for txt, x, alto, tope in zip(fila, (-.66, -.51, .20, .50), (.150, .150, .165, .115), (.10, .60, .25, .21)):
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


def pancarta(texto, abajo=None, ancho=11.0, z=4.75, alto=1.35):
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
        for i in range(5):
            for j in range(5):
                if (i + j) % 2 == 0:
                    x = lado * (w / 2 - q * (i + .5)); zz = z - alto / 2 + q * (j + .5)
                    pon(f"c{lado}{i}{j}", uti.prisma([(x - q / 2, zz - q / 2), (x + q / 2, zz - q / 2), (x + q / 2, zz + q / 2), (x - q / 2, zz + q / 2)], -.018, -.012), ne)
    libre = w - 2 * (5 * q) - .5
    pon("t1", uti.texto(texto, alto * (.42 if abajo else .72), .02, ancho=libre, centro=(0, -.02, z + (alto * .20 if abajo else 0))), ro)
    if abajo:
        pon("t2", uti.texto(abajo, alto * .34, .02, ancho=libre, centro=(0, -.02, z - alto * .24)), ne)
    return bib.Pieza("pro_pancarta", r, [r, *r.children])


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


def burbuja(t, padre, desde=(-.10, -.26, -.05), periodo=1.3, grande=.13):
    """Pompa de sueño que crece y encoge en la nariz."""
    o = fx._obj("pro_pompa", fx._malla("pro_pompa", *uti.bolita(1.0, (0, 0, 0), 24), None, True), padre, sombra=False)
    m = mat.pbr("pro_pompa", "#7FD6F5", rugosidad=.05, barniz=1.0); o.data.materials.clear(); o.data.materials.append(m)
    b = m.node_tree.nodes.get("Principled BSDF")
    if b:
        b.inputs["Alpha"].default_value = .62
    o.location = desde
    def f(s):
        k = .05 + grande * (.5 - .5 * math.cos((s - t.ini) * 2 * math.pi / periodo))
        return dict(scale=(k, k, k), location=(desde[0] - k * .75, desde[1] - k * .55, desde[2] - k * .2))
    t.anima(o, f); return o


def publico(t, lista, salta=True):
    """Gente que salta y grita, cada una a su manera: [(tipo, x, y, giro, fase[, altura])]."""
    fs = []
    for i, (tipo, x, y, giro, fase, *alto) in enumerate(lista):
        f = t.fig(tipo, x, y, giro=giro, pose="arriba", cara=("feliz", "ilusion", "grito")[i % 3])
        z = f.base["pos"][2] + (alto[0] if alto else 0.)
        if i % 3 == 1: f.pon(mI=(.23, -.12, .62), hI=(-.5, -.5, -.4), dI=(1., 1., 0.))                      # un puño arriba y la otra mano en la cadera
        if i % 3 == 2: f.pon(mI=(.16, -.36, 1.02), mD=(-.16, -.36, 1.02), hI=(-.3, -.3, .9), hD=(.3, -.3, .9), pI=(-.8, .5, 0.), pD=(.8, .5, 0.))      # manos de bocina
        def brinca(s, f=f, x=x, y=y, z=z, fase=fase, i=i):
            a = max(0., math.sin(s * 10.4 + fase * 2.1)); f.base["pos"] = (x, y, z + .20 * a * salta); f.base["estira"] = .96 + .11 * a
            f.base["cab"] = (8 * math.sin(s * 4 + fase), 4., 7 * math.sin(s * 8.2 + fase))
            if i % 3 == 1: f.base["mD"] = (-.30, -.14, 1.26 + .16 * a); f.base["hD"] = (-.2, -.2, 1.); f.base["dD"] = (1., 1., 0.)
        t.cada.append(brinca); fs.append(f)
    return fs


def grada(filas=3, ancho=3.5, fondo=.80, sube=.46):
    """Gradas de feria, rojas y blancas. Cara a -Y, origen al pie de la primera fila."""
    r, pon = _pieza("pro_grada")
    ro, bl = uti.esmalte("pro_grada_roja", "#C4161C", .4), uti.esmalte("pro_grada_blanca", "#EFE9DA", .4)
    for k in range(filas):
        h = .14 + sube * k
        pon(f"fila{k}", uti.biselar(*uti.caja((ancho, fondo, h + .3), (0, fondo * k, h / 2 - .15)), .015), (bl, ro)[k % 2])
        pon(f"canto{k}", uti.biselar(*uti.caja((ancho + .06, .07, .07), (0, fondo * (k - .5), h - .02)), .012), (ro, bl)[k % 2])
    return bib.Pieza("pro_grada", r, [r, *r.children])


def sheriff_corre(t, g, t0, t1, desde, hacia, pasos):
    g.camina(t0, t1, desde, hacia, pasos, .16, True)
    return g


# ─────────────────────────────────────────────── 1. Si pones un radar que le dice a cada conductor su velocidad, todos frenan.
@plano("01", 0.0, 1.25, lugar="radar", tipo="general", camara="mano",
       que="El sheriff, de pie encima del radar, lo clava en el arcén a pisotones y las cifras se encienden")
def p01(t):
    t.luz(az=215, al=42, giro=12)
    t.camara([(0., (2.62, -5.7, .75), (4.46, 0, 3.05), 32), (.50, (2.70, -5.5, .75), (4.48, 0, 2.66), 33.5, 0, "sale"), (1.25, (2.92, -4.9, .85), (4.50, 0, 2.52), 33.5, 0, "suave")], golpes=[(.20, .14), (.52, .26)])
    t.mundo(arbol=False, evitar=[(RX, RY, .45)], pisada=[(4.6, -.6, 1.5)])
    z0 = suelo(RX, RY); r = radar(t); t.pieza("uti_monton", RX, RY + .1, escala=.8)
    hunde = lambda s: .95 - .45 * tramo(s, .16, .20, "entra") - .50 * tramo(s, .48, .52, "entra")
    def baja(s):
        a = sum(2.6 * k * math.exp(-(s - q) * 6) * math.sin((s - q) * 40) for q, k in ((.20, .7), (.52, 1.)) if s > q)
        return dict(location=(RX, RY, z0 + hunde(s)), rotation_euler=(math.radians(a), math.radians(a * .5), math.radians(RG)))
    t.anima(r.raiz, baja)
    marca(t, r, [(0, None), (.21, 8), (.54, 31), (.74, 45)])
    cima = z0 + 3.50
    g = t.fig("sheriff", RX, RY + .08, z=cima, giro=RG - 8, pose="arriba", cara="grito", fI=(.15, -.06, .22), fD=(-.15, -.02, .32))
    def monta(s):
        if s < .18: z = .95 + .22 * (1 - s / .18)
        elif s < .20: z = hunde(s)
        elif s < .50: u = (s - .20) / .30; z = .50 + .62 * 4 * u * (1 - u)
        else: z = hunde(s)
        g.base["pos"] = (RX, RY + .08, cima + z)
    t.cada.append(monta)
    abajo = dict(cadera=.29, fI=(.13, 0., 0.), fD=(-.13, 0., 0.), mI=(.44, -.10, .52), mD=(-.44, -.10, .52), hI=(.6, -.2, -.7), hD=(-.6, -.2, -.7))
    g.en(.14, .05, "entra", **abajo); g.golpe(.20, .7)
    g.en(.25, .10, "sale", pose="arriba", fI=(.15, -.06, .24), fD=(-.15, -.02, .34)).en(.46, .05, "entra", **abajo); g.golpe(.52, 1.0)
    g.en(.60, .14, "rebote", pose="jarras", cara="orgullo", cab=(-16., 10., 6.))
    fx.polvo_impacto((RX, RY - .2, .06), t.c(.20), radio=.55); fx.polvo_impacto((RX, RY - .2, .06), t.c(.52), radio=.85, semilla=8)
    brillo(t, (RX + .52, -.25, 3.05), .90, .34, .30)


@plano("02", 1.25, 2.55, lugar="carretera", tipo="general", camara="mano",
       que="Un coche pasa volando junto al radar y las cifras suben hasta setenta y dos; el sheriff, delante, señala el número con el dedo")
def p02(t):
    t.luz(az=215, al=42, giro=14)
    t.camara([(1.25, (.55, -6.6, .56), (3.86, 0, 1.80), 28), (2.55, (.62, -6.2, .58), (4.12, 0, 1.80), 28)], golpes=[(1.62, .07)])
    t.mundo(arbol=False, evitar=[(RX, RY, .4)], pisada=[(5.4, -.7, .8)])
    r = radar(t); marca(t, r, [(0, None), (1.34, 38), (1.44, 55), (1.54, 64), (1.64, 72)]); sacude(t, r, [(1.68, 1.)], 2.4)
    uti.parpadear_velocidad(r, t.c(2.05), t.n, 8)
    c = Coche(t, "sedan").ruta([(1.2, 1.9, -19), (1.62, 1.9, -7.4), (1.95, 1.9, 1.5), (2.7, 1.9, 22)]).hornear(); c.luces(pilotos=1.6)
    g = t.fig("sheriff", 4.22, -2.75, giro=-32, cara="orgullo", mI=(.215, -.10, .60), hI=(-.5, -.5, -.4), mD=(-.24, -.10, .56), hD=(-.3, -.3, -.9), cab=(10., 2., 0.)); g.parpadea = False
    g.en(1.58, .08, "sale", incl=(-8., -7.), gorro=(.10, 14., 0.), cara="asombro", cab=(-20., 0., 0.)).en(1.70, .12, "muelle", incl=(0., 0.), gorro=(0., 0., 0.))
    g.en(1.70, .13, "rebote", cara="ilusion", cab=(-26., 4., 5.), mD=(-.55, .04, 1.24), hD=(-.70, .20, .72), pD=(-.3, -.6, -.6), dD=(1., 1., 1.), estira=1.04)
    g.en(2.06, .08, "suave", mD=(-.51, .04, 1.18)).en(2.16, .10, "rebote", mD=(-.57, .04, 1.28))


@plano("03", 2.55, 3.45, lugar="cabina", tipo="primer_plano", camara="dolly",
       que="La conductora ve su velocidad y se le abren los ojos como platos; enseguida pondrá cara de santa")
def p03(t):
    t.luz(az=250, al=44, giro=180)
    c = Coche(t, "suv").ruta([(2.4, 1.9, -30), (2.9, 1.9, -20), (3.5, 1.9, -11)])
    d = c.sube("conductora", "silba", pos=(0., 0., -.05))
    for o in bpy.data.objects:                                           # que no se repita en los cristales
        if o.name.startswith("conductora"): o.visible_glossy = False
    t.camara([(2.55, (.26, 2.42, 1.62), (-.37, .30, 1.31), 45), (3.45, (.04, 2.10, 1.58), (-.40, .30, 1.31), 49, -4)], sigue=c, apertura=4., golpes=[(2.80, .03)])
    t.mundo(arbol=False); c.hornear()
    for m, k in (("mI", 1), ("mD", -1)): d.base[m] = tuple(np.array(d.base[m]) + (.07 * k, 0., -.06))      # manos separadas: que el aro se lea
    l = luz_area("cabina", (-.37, 1.0, 1.75), (-.37, .55, 1.0), .5, 60, "#FFF1D6"); l.parent = c.r; l.visible_camera = l.visible_glossy = False
    d.en(2.66, .10, "rebote", mira=(-.95, .1), cab=(-14., 0., 0.)).en(2.80, .09, "sale", cara="susto", mira=(-.8, .1), estira=.76).en(3.04, .14, "rebote", cara="feliz", cab=(0., 6., -5.), sudor=1., estira=.68); d.parpadea = False


@plano("04", 3.45, 4.54, lugar="radar", tipo="general", camara="dolly",
       que="El coche frena de golpe frente al radar, clava el morro con humo en las ruedas y las cifras bajan a veintiocho")
def p04(t):
    t.luz(az=215, al=42, giro=20)
    t.camara([(3.45, (6.6, -7.2, .95), (3.02, .3, 1.55), 24), (4.54, (6.2, -6.5, .95), (3.04, .3, 1.50), 24.5)], golpes=[(3.72, .05)])
    t.mundo(arbol=False, evitar=[(RX, RY, .4)], pisada=[(5.6, -.6, .8)])
    r = radar(t); marca(t, r, [(0, 72), (3.72, 64), (3.78, 51), (3.84, 39), (3.90, 33), (3.96, 28)])
    c = Coche(t, "suv").ruta([(3.3, 1.9, -13), (3.7, 1.9, -3.6), (4.0, 1.9, .2), (4.3, 1.9, 1.3), (4.7, 1.9, 2.0)]); frena(c, 3.70, 4.0, .42).hornear()
    for k in range(0, t.n + 2): veh.encender(c.v, "pilotos", 1.7 if t.seg(k) > 3.68 else .3, k)
    fx.polvo_ruedas(c.r, t.c(3.62), t.c(4.06), color="#ECEAE4", tam=.30)
    g = t.fig("sheriff", 5.60, -.55, giro=2, cara="feliz", cab=(16., 2., 0.)); aplaude(t, g, 3.9, 9, 4.6)


# ─────────────────────────────────────────────── 2. La primera semana, el pueblo es un paraíso.
@plano("05", 4.54, 6.15, lugar="calle del pueblo", tipo="general", camara="dolly",
       que="En la calle del pueblo la abuela cruza despacio con su andador y los coches esperan sonrientes")
def p05(t):
    t.luz(az=150, al=46, giro=180)
    t.camara([(4.54, (.10, -24.9, .60), (.42, -30, 1.72), 31), (6.15, (-.05, -25.2, .62), (.25, -30, 1.72), 32)])
    bib.traer("lug_calle").poner(0, 0, 0); mundo.horizonte("dia")
    for n, x, y, ti, ca in (("suv", 1.95, -32.6, "conductora", "feliz"), ("hatch", 1.40, -38.4, "conductor", "sonrie"), ("sedan", 1.10, -44.4, "obrero", "sonrie")):
        c = Coche(t, n, x, y, 0).hornear(); c.luces(faros=.8); c.sube(ti, ca, escala=.92, pos=(0., 0., .06))
    v = t.fig("viejita", 0, -28.5, z=-.025, cara="sonrie", mI=(.27, -.36, .76), mD=(-.27, -.36, .76), hI=(0., -.7, -.6), hD=(0., -.7, -.6), dI=(.9, .6, 0.), dD=(.9, .6, 0.), incl=(12., 0.))
    v.camina(4.2, 6.6, (1.95, -28.5, -.025), (-1.25, -28.5, -.025), 22, .035, False)
    an = andador()
    t.anima(an.raiz, lambda s: dict(location=(v.raiz(s).translation.x - .46, v.raiz(s).translation.y, -.012 + .020 * abs(math.sin((s - 4.2) * 11 / 2.4 * math.pi))), rotation_euler=(0, 0, -math.pi / 2), scale=(.86, .86, .86)))
    v.pon(cab=(44., -4., 0.)); v.en(4.92, .2, "rebote", cab=(-46., 0., 0.), cara="feliz").en(5.74, .2, "suave", cab=(-10., 0., 0.), cara="sereno"); v.parpadea = False


@plano("06", 6.15, 7.60, lugar="radar", tipo="medio", camara="dolly",
       que="El sheriff ronca en una silla de playa bajo la sombrilla mientras el radar marca veintiocho")
def p06(t):
    t.luz(az=205, al=44, giro=10)
    t.camara([(6.15, (3.75, -6.1, .98), (5.12, -1.2, 1.34), 29), (7.60, (3.95, -5.4, .98), (5.18, -1.2, 1.28), 31)])
    t.mundo(arbol=False, evitar=[(RX, RY, .4)], pisada=[(5.6, -1.9, 1.3)])
    r = radar(t); marca(t, r, [(0, 27), (6.5, 28), (7.25, 29)])
    si = t.pieza("uti_silla", 5.55, -1.75, giro=-16); t.pieza("uti_sombrilla", 6.45, -1.0, giro=20); t.pieza("uti_nevera", 6.35, -2.25, giro=-24)
    z = suelo(5.55, -1.77) - .02
    g = t.fig("sheriff", 5.55, -1.77, pose="silla", cara="sereno", giro=-16, z=z, lid=1.0, bo=.8, ba=.10, bw=.10, gorro=(-.01, -14., 6.)); g.parpadea = False
    def ronca(s):
        a = math.sin((s - 6.15) * 2 * math.pi / 1.3); g.base["cab"] = (10., 12. + 6 * a, 12.); g.base["estira"] = 1.0 + .035 * a; g.base["ba"] = .10 + .08 * a
    t.cada.append(ronca); burbuja(t, t.cabeza(g), grande=.085)
    c = Coche(t, "hatch").ruta([(6.0, 1.9, -5.5), (7.8, 1.9, 7.5)]).hornear(); c.sube("obrera", "feliz", escala=.92)


# ─────────────────────────────────────────────── 3. Hasta que un chico pasa a noventa y nueve, y el número parpadea.
@plano("07", 7.60, 9.05, lugar="carretera", tipo="general", camara="fija", foto=8.234,
       que="El chico, al volante de un cupé amarillo, se come la carretera hacia la cámara levantando polvo")
def p07(t):
    t.luz(az=150, al=40, giro=180)
    t.camara([(7.6, (.25, 3.2, .90), (1.95, -24, 1.4), 94), (8.20, (.25, 3.2, 1.22), (2.52, -12, 1.02), 90), (8.62, (.18, 3.35, 1.08), (2.25, -8, 1.06), 44), (9.05, (.10, 3.5, .62), (1.55, -4, 1.08), 22)], golpes=[(8.88, .24)], pulso=.5)
    t.mundo(arbol=False)
    c = Coche(t, "cupe").ruta([(7.3, 1.85, -58), (7.8, 1.85, -26), (8.30, 1.85, -6.6), (8.66, 1.85, -1.9), (8.92, 1.85, 3.5), (9.25, 1.85, 24)]).hornear(); c.luces(faros=3.)
    g = c.sube("joven", "ilusion", escala=.80, pos=(0., 0., .13), ojoE=1.30, cab=(0., 8., 0.)); g.parpadea = False      # el contraluz separa los rizos de la cabina
    for m in ("mI", "mD"): g.base[m] = tuple(np.array(g.base[m]) - (0., 0., .13 / .80))          # el cuerpo sube; las manos siguen en el aro
    for q, hacia, w in (((-.37, .80, 1.22), (-.37, -.30, 1.10), 26), ((0., .10, 1.26), (-.2, -1.2, .95), 60), ((-.37, -1.05, 1.34), (-.37, -.20, 1.20), 150)):       # sin esto el pelo negro se pierde en la cabina
        l = luz_area("cabina", q, hacia, .5, w, "#FFF1D6"); l.parent = c.r; l.visible_camera = l.visible_glossy = False
    fx.polvo_ruedas(c.r, 1, t.n, tam=.42)


@plano("08", 9.05, 10.55, lugar="radar", tipo="inserto", camara="dolly",
       que="El cupé pasa como un rayo y se aleja con su estela de polvo; las cifras del radar trepan hasta noventa y nueve")
def p08(t):
    t.luz(az=215, al=42, giro=16)
    t.camara([(9.05, (2.92, -4.9, 1.30), (3.62, 0, 1.98), 28), (9.60, (2.95, -4.7, 1.32), (3.62, 0, 1.97), 28.5), (10.55, (3.05, -4.2, 1.38), (3.74, 0, 1.96), 29.5, -3, "sale")], golpes=[(9.32, .12), (9.66, .05)])
    t.mundo(arbol=False, evitar=[(RX, RY, .4)])
    r = radar(t); marca(t, r, [(0, 41), (9.14, 58), (9.22, 67), (9.30, 79), (9.38, 88), (9.46, 94), (9.56, 97), (9.66, 99)]); sacude(t, r, [(9.32, 1.4)], 4.0)
    uti.parpadear_velocidad(r, t.c(10.0), t.n, 8)
    c = Coche(t, "cupe").ruta([(8.95, 1.85, -13), (9.30, 1.85, -1.5), (9.80, 1.80, 9.5), (10.6, 1.80, 27)]).hornear(); c.luces(pilotos=2.4)
    fx.polvo_ruedas(c.r, t.c(9.22), t.n, tam=.20)
    fx.hojas_cayendo((3.6, -1.2, 2.4), t.c(9.34), t.n, cantidad=16, radio=1.2, color="#C9A24A", tam=.13)


@plano("09", 10.55, 11.90, lugar="radar", tipo="inserto", camara="mano", angulo="cuneta",
       que="Desde la cuneta, el noventa y nueve parpadea enorme y, detrás del poste, el cupé clava los frenos con las luces rojas encendidas")
def p09(t):
    t.luz(az=150, al=42, giro=20)
    t.camara([(10.55, (6.15, -2.75, 1.42), (4.36, .60, 1.96), 27, 3), (11.90, (5.95, -2.35, 1.46), (4.38, .60, 2.02), 28, 5)], golpes=[(10.72, .06)])
    t.mundo(arbol=False, evitar=[(RX, RY, .4)], pisada=[(5.8, -1.9, .9)])
    r = radar(t, giro=22); marca(t, r, [(0, 99)]); uti.parpadear_velocidad(r, 1, t.n, 8)
    c = Coche(t, "cupe").ruta([(10.4, 1.85, 1.0, 0), (10.7, 1.85, 6.4, 0), (10.95, 1.75, 8.8, 6), (11.2, 1.55, 9.6, 14), (12.2, 1.55, 9.7, 14)]); frena(c, 10.70, 7, .45).hornear()
    for k in range(0, t.n + 2): veh.encender(c.v, "pilotos", 1.7 if t.seg(k) > 10.68 else .3, k)
    fx.polvo_ruedas(c.r, t.c(10.62), t.c(10.86), color="#ECEAE4", tam=.12)


# ─────────────────────────────────────────────── 4. Se ve tan bien que da la vuelta y lo intenta otra vez.
@plano("10", 11.90, 13.25, lugar="cabina", tipo="primer_plano", camara="dolly",
       que="El chico mira hacia atrás y los ojos se le llenan de brillo con el parpadeo ámbar en la cara")
def p10(t):
    t.luz(az=120, al=40, giro=180)
    c = Coche(t, "cupe", 1.7, 17.0, 0).hornear()
    d = c.sube("joven", "asombro", escala=.80)
    t.camara([(11.9, (.42, 2.26, 1.58), (-.33, .05, 1.07), 44), (13.25, (.10, 1.92, 1.52), (-.36, .05, 1.09), 50, 5)], sigue=c, apertura=4.)
    t.mundo(arbol=False)
    for m in ("mI", "mD"): d.base[m] = tuple(np.array(d.base[m]) + (.0, .0, -.09))
    for q, hacia, w in (((-.37, -1.05, 1.34), (-.37, -.20, 1.20), 240), ((.35, .10, 1.42), (-.33, -.1, 1.2), 90)):      # contorno para los rizos
        l = luz_area("rizos", q, hacia, .5, w, "#CFE3FF"); l.parent = c.r; l.visible_camera = l.visible_glossy = False
    d.pon(cab=(-52., 2., 0.), mira=(-.7, .1)); d.parpadea = False
    d.en(12.18, .14, "rebote", cab=(-6., 4., 0.), mira=(0., 0.), cara="asombro").en(12.42, .16, "muelle", cara="ilusion", ojoE=1.36, estira=.76); d.simbolo(12.42, 99, "brillo", 1.15)
    l = luz_area("ambar", (1.7 + 1.5, 17 + 2.2, 1.7), (1.7 - .35, 17.0, 1.05), .6, 34, AMBAR); l.visible_camera = l.visible_glossy = False
    for k in range(0, t.n + 2): l.data.energy = 60 if (k % 8) < 4 else 6; l.data.keyframe_insert("energy", frame=k)


@plano("11", 13.25, 14.15, lugar="carretera", tipo="general", camara="fija",
       que="Visto desde arriba, el cupé da media vuelta derrapando con las ruedas echando humo")
def p11(t):
    t.luz(az=230, al=40, giro=0)
    t.camara([(13.25, (3.9, 11.2, 5.6), (.7, 19.4, .3), 32), (14.15, (3.5, 10.4, 5.2), (-.3, 18.4, .3), 32, 3)], apertura=None, golpes=[(13.80, .05)])
    t.mundo(arbol=False)
    c = Coche(t, "cupe").ruta([(13.1, 1.9, 14.0, 0), (13.35, 1.9, 19.0, 12), (13.55, 1.1, 21.6, 62), (13.75, -.5, 21.6, 122), (13.95, -1.7, 18.8, 168), (14.25, -1.9, 11.0, 180)]).hornear(); c.luces(faros=3., pilotos=3.)
    g = c.sube("joven", "grito", escala=.78, pos=(0., 0., .17), ojoE=1.30, cab=(-40., 0., 0.)); g.parpadea = False
    for m in ("mI", "mD"): g.base[m] = tuple(np.array(g.base[m]) - (0., 0., .17 / .78))
    fx.polvo_ruedas(c.r, t.c(13.32), t.n, color="#ECEAE4", tam=.40)


@plano("12", 14.15, 15.35, lugar="carretera", tipo="medio", camara="travelling",
       que="El chico pasa otra vez a fondo, asomado por la ventanilla con el puño en alto, celebrando")
def p12(t):
    t.luz(az=286, al=36, giro=115)
    c = Coche(t, "cupe").ruta([(14.0, 1.85, -26), (14.7, 1.85, -7), (15.5, 1.85, 15)])
    t.camara([(14.15, (-3.8, 2.5, .98), (-.70, .50, 1.12), 26), (15.35, (-3.3, 1.8, 1.04), (-.74, .40, 1.16), 28)], sigue=c, apertura=4.)
    t.mundo(arbol=False); c.sin_ventana(); c.hornear(); c.luces(faros=1.2)
    r = radar(t); marca(t, r, [(0, 91), (14.75, 99)]); uti.parpadear_velocidad(r, t.c(14.85), t.n, 6)
    e, q = .84, np.array((.15, -.10, .50))
    g = c.sube("joven", "ilusion", cab=(14., 0., -24.), escala=e, pos=tuple(q), incl=(6., 38.), estira=.78, hI=(.1, -.45, .9), pI=(-.6, -.7, -.3), dI=(1., 1., 0.), cI=(.5, -.4, -.4))
    g.base["mD"] = tuple(np.array(g.base["mD"]) - q / e)
    def grita(s):
        a = math.sin((s - 14.15) * 2 * math.pi * 3.2); g.base["mI"] = (.50, -.80 - .02 * a, .56 + .09 * a); g.base["cab"] = (22. + 4 * a, -2., -28. + 6 * a); g.base["gorro"] = (.0, 8 * math.sin(s * 31), 0.)
    t.cada.append(grita); g.parpadea = False; g.en(14.50, .12, "rebote", cara="feliz").en(15.06, .14, "rebote", cara="ilusion")


# ─────────────────────────────────────────────── 5. El viernes ya hay fila.
@plano("13", 15.35, 17.05, lugar="carretera", tipo="general", camara="grua",
       que="La cámara sube y descubre una fila larguísima de coches acelerando en parado, esperando su turno")
def p13(t):
    t.luz(az=140, al=42, giro=180)
    t.camara([(15.35, (.05, -.6, .62), (1.62, -8, 1.50), 27), (15.80, (-.05, -.5, .72), (1.70, -9, 1.55), 27), (16.75, (-.70, .6, 3.5), (2.10, -12, .85), 25, 0, "suave"), (17.05, (-.75, .7, 3.6), (2.10, -12.5, .85), 25)])
    t.mundo(arbol=False)
    gente = (("cupe", "joven", "picaro", .80), ("suv", "conductora", "ilusion", .92), ("hatch", "obrero", "enojo", .92), ("sedan", "ejecutivo", "codicia", .86), ("suv", "mecanico", "concentrado", .92), ("hatch", "conductor", "feliz", .92), ("sedan", None, "", 1), ("cupe", None, "", 1), ("suv", None, "", 1))
    for i, (n, ti, ca, e) in enumerate(gente):
        c = Coche(t, n, 1.9 + .10 * math.sin(i * 2.1), -5.9 - 5.5 * i, 0); ralenti(c, i * 1.7, 1.0 if i < 5 else .6).hornear(); c.luces(faros=2.2)
        if ti: c.sube(ti, ca, escala=e)
        if i in (0, 2, 4): fx.humo_columna((2.4, -8.3 - 5.5 * i, .35), -20, t.n + 6, altura=1.7, ancho=.44, color="#D5D8DA", vida=26, opacidad=.8, semilla=3 + i)


# ─────────────────────────────────────────────── 6. El de la grúa vende jugos y anota los récords en una pizarra.
@plano("14", 17.05, 18.75, lugar="puesto de jugos", tipo="medio", camara="dolly",
       que="El de la grúa sirve un jugo en su puesto, cobra y levanta el billete con los ojos en forma de dólar")
def p14(t):
    t.luz(az=152, al=42, giro=-4)
    t.camara([(17.05, (-4.80, -9.2, 1.42), (-5.40, -3.6, .62), 31), (18.75, (-4.95, -8.5, 1.45), (-5.44, -3.6, .66), 32)])
    t.mundo(arbol=False, pisada=[(-5.6, -4.2, 2.2), (-5.0, -7.6, 1.6)])
    z = suelo(-5.8, -4.2); puesto().poner(-5.85, -4.35, z)
    t.pieza("uti_sombrilla", -7.05, -3.0, giro=20, escala=1.1); t.pieza("uti_nevera", -7.0, -4.3, giro=14)
    k = Coche(t, "grua", -4.2, 4.6, 168).hornear(); k.luces(ambar=2.5)
    g = t.fig("gruero", -5.95, -3.55, giro=6, cara="feliz", mI=(.30, -.42, .92), hI=(0., -1., -.2))
    j = t.fig("joven", -4.62, -4.75, giro=-58, cara="ilusion", mD=(-.30, -.30, .70))
    va = vaso(); b = Matrix.Translation((0, 0, -.11)) @ Matrix.Scale(1.65, 4); dado, cobra = 17.54, 17.78
    g.agarra(va.raiz, "D", b, -1e9, dado); j.agarra(va.raiz, "D", b, dado, 1e9)
    toma = (-5.28, -4.25, z + 1.12)
    g.pon(mD=(-.30, -.30, 1.10), hD=(.3, -.8, 0.), pD=(.8, .3, 0.), dD=(.75, .4, 0.))
    g.en(17.10, .07, "suave", mD=(-.34, -.30, 1.22)).en(17.19, .07, "suave", mD=(-.26, -.30, 1.02)).en(17.28, .07, "suave", mD=(-.34, -.30, 1.22)).en(17.38, .14, "suave", mD=aqui(g, 0, toma), cab=(30., 4., 0.))
    j.en(17.38, .15, "suave", mD=aqui(j, 0, toma), hD=(-.3, -.8, 0.), pD=(.8, -.3, 0.), dD=(.75, .4, 0.)).en(17.64, .16, "rebote", mD=(-.12, -.33, 1.02), cara="feliz")
    bi = t.pieza("uti_billete", 0, 0, 0, escala=1.25)
    for q, o in bi.partes.items():
        if q.startswith("billete") and not q.endswith("1"): o.hide_render = True
    j.pon(mI=(.32, -.50, .92), hI=(0., -1., 0.), pI=(-1., 0., 0.), dI=(.9, .7, 0.))
    def paga(s):                                      # del chico a la mano del de la grúa, que lo levanta
        u = tramo(s, 17.60, cobra); p = (j.raiz(s) @ Vector(j.valor("mI", s))).lerp(g.raiz(s) @ Vector(g.valor("mD", s)), u); p.z += .30 * 4 * u * (1 - u)
        bi.raiz.location = p + Vector((-.02, -.13 + .08 * u, .05 + .09 * u)); bi.raiz.rotation_euler = (.12 * math.sin(s * 9), .10 + 6.2832 * u, .25 * math.sin(s * 7) * u)
    t.cada.append(paga)
    g.en(17.56, .18, "suave", mD=(-.40, -.26, 1.24), hD=(0., -.2, 1.), pD=(0., -1., -.2), dD=(1., .8, 0.), cab=(-6., 8., 0.)).en(cobra, .16, "muelle", cara="codicia", ojoE=1.38, cab=(-8., 2., 6.), mD=(-.44, -.26, 1.40)); g.simbolo(cobra, 99, "dolar", 1.25)


@plano("15", 18.75, 20.10, lugar="puesto de jugos", tipo="primer_plano", camara="travelling",
       que="El de la grúa, muy concentrado, anota con tiza el récord del chico en la pizarra")
def p15(t):
    t.luz(az=196, al=44, giro=4)
    X, Y = -5.4, -3.2; z = suelo(X, Y)
    t.camara([(18.75, (X - .05, Y - 2.5, z + 1.42), (X + .0, Y, z + 1.40), 27), (19.40, (X + .46, Y - 3.55, z + 1.38), (X + .46, Y, z + 1.30), 27, 0, "lineal"), (20.10, (X + .48, Y - 3.65, z + 1.38), (X + .48, Y, z + 1.30), 27)], apertura=4.)
    t.mundo(arbol=False, pisada=[(X + .6, Y - .6, 1.2)])
    p = pizarra(); p.poner(X, Y, z); tapado(t, p)
    x = tapa_tiza(t, p, 1, 18.78, 19.52)
    g = t.fig("gruero", X + 1., Y - .56, giro=240, cara="concentrado", cab=(62., 0., 0.), mira=(-.8, .1)); g.parpadea = False
    ti = tiza(); f_, p_ = Vector((-.62, .30, .72)).normalized(), Vector((.10, .90, -.35)).normalized()
    def punta(s):
        on = 18.78 < s < 19.52
        return Vector((X + x(s) + .01, Y - .02 - (0. if on else .05), z + p.z[1] + (.05 * math.sin(s * 47) if on else .05)))
    def escribe(s):
        T = punta(s); c = T + Vector((.105, -.15, -.075)); g.base["pos"] = (T.x + .54, Y - .56, z)
        Q = g.raiz(s).to_3x3().normalized().inverted()
        g.base.update(mI=aqui(g, s, c - f_ * .061 - p_ * .031), hI=tuple(Q @ f_), pI=tuple(Q @ p_), dI=(1., 1., 0.))
    t.cada.append(escribe)
    def palo(s):
        T = punta(s); d = Vector((.07, -.10, -.05)).normalized()
        return dict(location=T + d * .12, rotation_euler=d.to_track_quat("Z", "Y").to_euler(), scale=(1.8, 1.8, 2.2))
    t.anima(ti.raiz, palo)
    g.en(19.56, .14, "rebote", cara="orgullo", cab=(74., 6., 0.), mira=(0., 0.))


@plano("16", 20.10, 22.20, lugar="puesto de jugos", tipo="medio", camara="grua", foto=22.16,
       que="Se cae el papel que tapaba el primer puesto de la pizarra de récords: la abuela, noventa y nueve por doce")
def p16(t):
    t.luz(az=196, al=44, giro=4)
    X, Y = -5.4, -3.2; z = suelo(X, Y)
    t.camara([(20.10, (X + .55, Y - 4.4, z + 1.20), (X + .38, Y, z + 1.28), 31), (20.95, (X + .50, Y - 4.1, z + 1.22), (X + .34, Y, z + 1.30), 31), (21.80, (X + .08, Y - 2.75, z + 1.50), (X + .05, Y, z + 1.27), 32, 0, "suave"), (22.2, (X + .08, Y - 2.65, z + 1.50), (X + .05, Y, z + 1.28), 32)], apertura=4.5)
    t.mundo(arbol=False, pisada=[(-5.2, -4.4, 2.0)])
    p = pizarra(); p.poner(X, Y, z); tapado(t, p, 21.60)
    t.pieza("uti_sombrilla", X + 2.2, Y + 1.3, giro=20, escala=1.1)
    g = t.fig("gruero", X + 1.12, Y - .25, giro=-4, cara="orgullo", mI=(.215, -.10, .60), mD=(-.30, -.12, 1.0))
    g.en(20.30, .16, "rebote", mD=(-.24, -.02, 1.60), hD=(-1., .1, .05), pD=(0., -1., 0.), dD=(.05, 1., 1.), cab=(-26., -6., 5.), cara="feliz", estira=1.03).en(21.15, .18, "rebote", mD=(-.21, -.04, 1.62), cab=(-30., -10., 0.), cara="picaro").en(21.66, .16, "suave", pos=(X + 2.1, Y - .25, suelo(X + 2.1, Y - .25)))


# ─────────────────────────────────────────────── 7. Y la que va primera es la abuela.
@plano("17", 22.20, 23.30, lugar="cabina", tipo="primer_plano", camara="mano",
       que="La abuela al volante, con los dientes apretados y mirada de campeona, pisa a fondo")
def p17(t):
    t.luz(az=250, al=42, giro=180)
    c = Coche(t, "cupe").ruta([(22.0, 1.9, -60), (22.8, 1.9, -34), (23.5, 1.9, -8)]); pinta(c, "abuela")
    d = c.sube("viejita", "sereno", escala=.84)
    t.camara([(22.2, (.40, 2.20, 1.66), (-.33, .05, 1.12), 44), (23.3, (.02, 1.78, 1.58), (-.36, .05, 1.14), 50, -8)], sigue=c, apertura=4., golpes=[(22.46, .10)], pulso=3.)
    t.mundo(arbol=False); c.hornear(); d.parpadea = False
    d.pon(mira=(0., 0.)); d.en(22.34, .08, "sale", cara="furia", rojo=0., estira=.76, incl=(8., 0.), cab=(0., 10., 0.)).en(22.46, .16, "rebote", estira=.88, incl=(-12., 0.), cab=(0., -2., 0.), tiembla=1.0).en(22.98, .12, "rebote", cara="codicia", cab=(0., 4., 8.))
    fx.lineas_velocidad(t.cam, t.c(22.52), t.n, cantidad=14)


# ─────────────────────────────────────────────── 8. El sheriff clava un letrero: esto no es un juego.
@plano("18", 23.30, 24.62, lugar="radar", tipo="medio", camara="dolly",
       que="Subido a dos neveras, el sheriff, furioso, clava a mazazos el letrero ESTO NO ES UN JUEGO mientras la fila de coches acelera detrás")
def p18(t):
    t.luz(az=215, al=42, giro=-18)
    X, Y, FX, FY = 4.95, -2.5, 6.42, -2.75; z = suelo(X, Y); zn = suelo(FX, FY) + .84; golpes = (23.66, 24.06, 24.42)
    t.camara([(23.3, (6.95, -7.1, 1.10), (5.64, -2.6, 1.60), 27), (24.62, (6.75, -6.6, 1.10), (5.66, -2.6, 1.58), 27.5)], golpes=[(q, .10) for q in golpes])
    t.mundo(arbol=False, evitar=[(RX, RY, .4)], pisada=[(5.9, -3.1, 1.8)])
    r = radar(t); marca(t, r, [(0, 58), (23.66, 63), (24.2, 71)])
    le = letrero(); le.poner(X, Y, z + .10, math.radians(10)); b = tuple(le.raiz.location)
    t.anima(le.raiz, lambda s: dict(location=(b[0], b[1], b[2] - .115 * sum(tramo(s, q, q + .03, "sale") for q in golpes)), rotation_euler=(.03 * sum(math.exp(-(s - q) * 9) * math.sin((s - q) * 50) for q in golpes if s > q), 0, math.radians(10))))
    t.pieza("uti_nevera", FX, FY, giro=8, escala=1.0); t.pieza("uti_nevera", FX, FY, suelo(FX, FY) + .42, giro=-14, escala=1.0)
    g = t.fig("sheriff", FX, FY, z=zn, giro=340, cara="furia", rojo=0., cab=(-6., 4., 0.), mira=(-.5, -.2), fI=(.17, .02, 0.), fD=(-.17, -.02, 0.), mI=(.30, -.14, .60)); g.parpadea = False
    ma = mazo(); g.agarra(ma.raiz, "D", Matrix.Scale(1.5, 4))
    def puno(mango, golpea):                          # mango y sentido del golpe -> dedos y palma de la derecha
        a = Vector(mango).normalized(); b = Vector(golpea); b = (b - a * a.dot(b)).normalized(); return dict(hD=tuple(b), pD=tuple(a.cross(b)), dD=(1., 1., 0.))
    arriba = dict(mD=(-.68, -.18, 1.62), **puno((.22, .10, .97), (-1., 0., 0.)))
    g.pon(**arriba); tumbado = Vector((-.93, .258, .258))
    for k, q in enumerate(golpes):
        borde = Vector((*aqui(g, q, (5.50, -2.42, 0.))[:2], z + 2.18 - .115 * (k + 1) - zn))                  # canto de arriba del letrero, ya hundido
        abajo = dict(mD=tuple(borde + Vector((0, 0, .165)) - tumbado * .555), **puno(tumbado, (0., 0., -1.)))
        g.en(q - .22, .13, "suave", **arriba, incl=(0., 7.), cara="furia", rojo=0.).en(q - .055, .055, "entra", **abajo, incl=(3., -9.), estira=.96).en(q, .05, "corte", cara="grito").en(q + .02, .10, "sale", estira=1.0)
        fx.polvo_impacto((X, Y - .12, z + .02), t.c(q), radio=.34, semilla=int(q * 10))
    for i, (n, ti) in enumerate((("cupe", "joven"), ("suv", "conductora"), ("hatch", "obrero"), ("sedan", None))):
        c = Coche(t, n, 1.9, 2.4 + 5.7 * i, 0); ralenti(c, i * 1.7).hornear(); c.luces(pilotos=2.2)
        fx.humo_capo((1.45, 2.4 + 5.7 * i - 2.4, .32), -20, t.n + 10, ancho=.30, altura=.9, viento=(-.1, -.25, 0), semilla=5 + i)


@plano("19", 24.62, 26.60, lugar="radar", tipo="general", camara="mano",
       que="La abuela pasa a noventa y nueve en primer término, con los dientes apretados, y detrás, al sheriff, subido a las neveras junto al letrero, le vuela el sombrero")
def p19(t):
    t.luz(az=286, al=40, giro=67)
    X, Y, q0 = 6.35, -2.85, 25.46; z = suelo(X, Y)
    t.camara([(24.62, (-1.20, -3.3, 2.15), (4.70, -1.80, .95), 30), (25.30, (-1.10, -3.3, 2.20), (4.70, -1.78, .90), 30.5), (25.52, (-1.12, -3.3, 2.36), (4.70, -1.66, -.32), 28, 0, "sale"), (25.84, (-1.08, -3.3, 2.36), (4.70, -1.66, -.28), 28.3), (26.6, (-.95, -3.2, 2.20), (4.70, -1.82, .92), 30)], golpes=[(q0 - .06, .10), (q0 + .36, .14)], apertura=8.)
    t.mundo(arbol=False, evitar=[(RX, -.35, .4)], pisada=[(5.2, -2.5, 1.8)])
    r = radar(t, y=-.35, giro=-34); marca(t, r, [(0, None), (q0 - .21, 77), (q0 - .13, 92), (q0 - .05, 99)]); uti.parpadear_velocidad(r, t.c(q0 + .60), t.n, 8); sacude(t, r, [(q0 - .06, .6), (q0 + .36, 1.4)], 7)
    le = letrero(); le.poner(X, Y, z, math.radians(-76)); g0 = le.raiz.rotation_euler.z; b = tuple(le.raiz.location)
    t.anima(le.raiz, lambda s: dict(location=b, rotation_euler=(0, 0, g0 + (2 * math.pi) * tramo(s, q0 + .28, q0 + .82, "sale"))))
    t.pieza("uti_nevera", 4.74, -1.95, giro=-66, escala=1.0); t.pieza("uti_nevera", 4.74, -1.95, suelo(4.74, -1.95) + .42, giro=-88, escala=1.0)      # las mismas del plano anterior
    g = t.fig("sheriff", 4.74, -1.95, z=suelo(4.74, -1.95) + .84, giro=-72, pose="jarras", cara="enojo", mI=(.40, -.14, .94), hI=(1., -.1, .25), pI=(0., -1., .2), dI=(.5, .3, 0.), cab=(8., 6., 0.)); g.parpadea = False
    g.en(24.86, .12, "rebote", mI=(.42, -.14, 1.04), estira=1.03).en(25.06, .12, "rebote", mI=(.40, -.14, .94), estira=1.0)
    g.en(q0 - .01, .07, "sale", cara="grito", incl=(-16., 12.), cab=(16., -8., 14.), pose="abiertos", mI=(.30, -.22, .74)).en(q0 - .02, .12, "sale", gorro=(.50, -30., 10.)).en(q0 + .10, .26, "lineal", gorro=(.72, -44., 34.)).en(q0 + .36, .74, "suave", gorro=(.95, -400., 130.)).en(q0 + .70, .16, "rebote", cara="boquiabierto", incl=(-4., 0.), cab=(24., 0., 0.))
    c = Coche(t, "cupe").ruta([(q0 + a, 1.45, y, 0) for a, y in ((-.46, -46), (-.12, -11), (-.06, -5.2), (-.02, -3.5), (.02, -2.84), (.06, -2.63), (.12, -2.55), (.20, -2.48), (.27, -2.38), (.31, -2.1), (.35, -1.3), (.40, .2), (.50, 8.5), (.94, 48))]); c.sin_ventana(); c.hornear(); pinta(c, "abuela"); c.luces(pilotos=1.)      # a cámara lenta justo delante
    e, fuera = .72, np.array((.08, 0., .17))
    v = c.sube("viejita", "furia", escala=e, pos=tuple(fuera), incl=(2., 5.), rojo=0., cab=(94., 8., 0.), mira=(.10, .05)); v.parpadea = False
    for m in ("mI", "mD"): v.base[m] = tuple((.84 * np.array(v.base[m]) - fuera) / e)          # la cabeza, dentro del hueco; las manos, en el volante
    fx.polvo_ruedas(c.r, t.c(q0 + .36), t.c(q0 + .8), tam=.20)


# ─────────────────────────────────────────────── 9. Al día siguiente llega gente de otros tres pueblos.
@plano("20", 26.60, 28.20, clima="manana", lugar="gran premio", tipo="general", camara="grua",
       que="Bajo una pancarta enorme de Gran Premio del Radar llegan coches en caravana entre dos filas de público que salta; el de la grúa agita la bandera")
def p20(t):
    t.luz(az=120, al=36, giro=0)
    t.camara([(26.6, (.25, -11.9, .50), (.15, 0, 3.55), 23), (28.2, (.15, -11.3, 1.10), (.15, 5, 4.25), 23)])
    t.mundo(arbol=False, evitar=[(RX, RY, .4)])
    pancarta("GRAN PREMIO", "DEL RADAR", z=4.75, alto=2.1).poner(0, 1.2, 0); r = radar(t, y=.3, x=4.85); marca(t, r, [(0, 34), (27.2, 41), (27.35, 37)])
    ln, pon = _pieza("pro_salida"); ne, bl = uti.esmalte("pro_salida_negra", "#15120F", .7), uti.esmalte("pro_salida_blanca", "#F4F0E4", .7)      # línea de salida a cuadros
    for i in range(12):
        for j in range(3):
            x, y = -3.3 + .6 * i, -8.7 + .6 * j
            pon(f"q{i}_{j}", uti.caja((.6, .6, .01), (x, y, .045)), (ne, bl)[(i + j) % 2])
    for i, (n, x) in enumerate((("hatch", 1.9), ("suv", -1.9), ("sedan", 1.9), ("cupe", -1.9), ("suv", 1.9), ("hatch", -1.9))):
        y0 = 9 + 7.5 * i; c = Coche(t, n).ruta([(26.4, x, y0, 180), (28.4, x, y0 - 13, 180)]).hornear(); c.luces(faros=2.6)
        if i < 3: c.sube(("obrero", "conductor", "conductora")[i], "ilusion", escala=.9)
    publico(t, [("vecino", 1.22, -8.3, -20, 2.0), ("vecina", -3.05, -5.6, 40, 0.), ("mecanico", -4.10, -3.4, 34, 1.3), ("obrera", -3.95, -1.9, 28, 2.2), ("conductor", -4.55, -.9, 26, .7), ("obrero", -4.0, .4, 20, 1.9), ("conductora", -4.7, 1.6, 18, .4), ("vecino", -4.05, 3.0, 16, 2.6),
                ("ejecutivo", 3.05, -5.8, -38, 1.1), ("conductora", 4.15, -3.6, -32, 2.7), ("obrero", 3.90, -2.0, -28, .3), ("vecino", 4.10, 1.6, -22, 1.6), ("vecina", 4.75, 2.8, -20, 2.4), ("obrera", 4.05, 4.0, -18, .8), ("mecanico", 4.7, 5.4, -16, 1.4)])
    g = t.fig("gruero", -.78, -8.2, giro=8, cara="feliz"); ba = bandera(); pala_mano(g, ba.raiz, "D")
    def ondea(s):
        a = math.sin((s - 26.6) * 9); g.base["mD"] = (-.28 + .13 * a, -.14, 1.50); g.base["hD"] = (-.2, -1., .1); g.base["pD"] = (.9, 0., .3 * a); g.base["dD"] = (1., 1., 0.)
    t.cada.append(ondea)


@plano("21", 28.20, 30.05, clima="manana", lugar="gran premio", tipo="medio", camara="travelling",
       que="La afición de tres pueblos, apretada en unas gradas, salta y grita con los brazos en alto al borde de la carretera")
def p21(t):
    t.luz(az=215, al=36, giro=60)
    t.camara([(28.2, (-1.1, -7.2, .95), (5.75, -2.05, .98), 44), (30.05, (-.5, -6.1, .95), (5.75, -1.95, 1.02), 40)], golpes=[(29.56, .12)])
    X, Y, G = 5.15, -2.35, 302; cg, sg = math.cos(math.radians(G)), math.sin(math.radians(G)); z = suelo(X, Y)
    t.mundo(arbol=False, evitar=[(X + .7, Y + .4, 2.2)])
    grada().poner(X, Y, z, math.radians(G))
    r_, pon = _pieza("pro_pueblos")                                    # la valla dice de dónde vienen: tres pueblos, tres colores
    for i, (n_, k_) in enumerate((("VILLA SOL", "#C4161C"), ("EL PINAR", "#1F6B3A"), ("LAGUNA", "#174C7E"))):
        x_ = -.86 + .96 * i
        pon(f"v{i}", uti.biselar(*uti.prisma(uti.rect_redondo(.91, .46, .05, x_, .25), -.03, .03), .008), uti.esmalte(f"pro_pueblo{i}", k_, .4))
        pon(f"n{i}", uti.texto(n_, .21, .012, ancho=.78, centro=(x_, -.03, .25)), uti.esmalte("pro_lona", "#FFFDF4", .55))
    r_.location = (X + 1.05 * sg, Y - 1.05 * cg, suelo(X + 1.05 * sg, Y - 1.05 * cg)); r_.rotation_euler = (0, 0, math.radians(G))
    sitio = lambda u, k: (X + u * cg - (.80 * k - .06) * sg, Y + u * sg + (.80 * k - .06) * cg)
    gente = [("vecina", -1.24, 0, 0.), ("obrera", -.42, 0, 1.5), ("mecanico", .44, 0, 2.9), ("conductora", 1.26, 0, .7), ("ejecutivo", -.84, 1, 2.2), ("conductor", .02, 1, .4), ("obrero", .86, 1, 1.8),
             ("vecino", -1.26, 2, 1.1), ("conductora", -.42, 2, 2.6), ("mecanico", .44, 2, .2), ("vecina", 1.26, 2, 1.9)]
    publico(t, [(ti, *sitio(u, k), G + 2 - 5 * u, fa, z + .14 + .46 * k - suelo(*sitio(u, k))) for ti, u, k, fa in gente])
    c = Coche(t, "sedan").ruta([(28.94, 2.0, -34), (29.29, 2.0, -16), (29.565, 2.0, -3.2), (29.84, 2.0, 10), (30.24, 2.0, 30)]).hornear(); c.sube("conductor", "ilusion", escala=.86)


# ─────────────────────────────────────────────── 10. Entonces, una noche, el sheriff va a arrancar el radar con sus propias manos.
@plano("22", 30.05, 31.65, clima="noche", lugar="radar de noche", tipo="general", camara="fija",
       que="Carretera vacía de noche con el radar encendido al fondo; el sheriff entra de espaldas en primer término, camino del aparato")
def p22(t):
    t.luz(az=30, al=34, giro=6)
    t.camara([(30.05, (2.9, -12.2, .46), (4.35, 0, 2.05), 27), (31.65, (3.0, -11.4, .46), (4.40, 0, 1.95), 27)], foco=lambda s: (4.5, -5.5, 1.2), golpes=[(30.40, .02), (30.82, .03), (31.22, .03)])
    t.mundo(arbol=False, evitar=[(RX, RY, .4)], pisada=[(4.3, -8.8, 1.6), (4.3, -6.4, 1.4)])
    r = radar(t); marca(t, r, [(0, 0)]); luz_radar(t, fuerza=110)
    g = t.fig("sheriff", 4.3, -11, giro=180, cara="furia", dI=(1., 1., 0.), dD=(1., 1., 0.)); g.camina(30.0, 32.0, (4.12, -10.1), (4.18, -4.9), 5, .12, True)
    luz_area("luna", (-3, 4, 7), (4.4, -6, 1.0), 2.5, 260, "#9FC4FF").visible_camera = False


@plano("23", 31.65, 33.10, clima="noche", lugar="radar de noche", tipo="medio", camara="dolly",
       que="El sheriff camina derecho hacia la cámara con cara de furia, iluminado por el ámbar del radar")
def p23(t):
    t.luz(az=20, al=30, giro=180)
    y = lambda s: -5.6 + 1.9 * (s - 31.65)
    t.camara([(31.65, lambda s: (3.55, y(s) + 3.05, .78), lambda s: (4.25, y(s), 1.28), 29), (33.10, lambda s: (3.65, y(s) + 2.55, .74), lambda s: (4.25, y(s), 1.34), 31, 3)])
    t.mundo(arbol=False, pisada=[(4.3, -4, 2)])
    g = t.fig("sheriff", 4.25, -5.6, giro=176, cara="furia", dI=(1., 1., 0.), dD=(1., 1., 0.)); g.camina(31.4, 33.5, (4.25, -6.07), (4.25, -2.08), 9, .12, True); g.parpadea = False
    l = luz_area("ambar", (4.3, -.6, 1.9), (4.25, -5, 1.2), .9, 170, AMBAR); l.visible_camera = l.visible_glossy = False
    b = luz_area("luna", (6.8, -8.5, 4.2), (4.25, -4.5, 1.2), 1.4, 260, "#9FC4FF"); b.visible_camera = False
    fx.vapor_orejas(t.cabeza(g), t.c(32.3), t.n + 9, camara=t.cam)


@plano("24", 33.10, 34.75, clima="noche", lugar="radar de noche", tipo="primer_plano", camara="mano",
       que="El sheriff se escupe en las manos, las frota y abre los dedos hacia la cámara, listo para arrancarlo")
def p24(t):
    t.luz(az=20, al=30, giro=180)
    t.camara([(33.1, (3.95, -.62, 1.02), (4.28, -2.5, 1.16), 30), (34.75, (4.02, -.80, 1.05), (4.28, -2.5, 1.18), 31, -3)], apertura=4., foco=(4.28, -2.7, 1.2), golpes=[(34.24, .05)])
    t.mundo(arbol=False, pisada=[(4.3, -2.6, 2)])
    g = t.fig("sheriff", 4.28, -2.62, giro=170, cara="enojo"); g.parpadea = False
    frota = lambda a: dict(mI=(.055, -.40, .92 + a), mD=(-.055, -.40, .92 - a), hI=(-.1, -.5, .85), hD=(.1, -.5, .85), pI=(-1., 0., 0.), pD=(1., 0., 0.), dI=(.1, .3, 0.), dD=(.1, .3, 0.))
    g.pon(**frota(0.), bo=1., bw=.07, ba=.08); g.en(33.34, .08, "corte", cara="enojo")
    for i in range(6): g.en(33.36 + i * .11, .10, "suave", **frota(.07 if i % 2 else -.07))
    g.en(34.10, .16, "rebote", mI=(.36, -.52, 1.10), mD=(-.36, -.52, 1.10), hI=(.1, -.5, .9), hD=(-.1, -.5, .9), pI=(0., -1., .1), pD=(0., -1., .1), dI=(.02, 0., 0.), dD=(.02, 0., 0.), cara="furia", incl=(6., 0.), tiembla=1.)
    g.en(34.42, .12, "suave", dI=(.55, .3, 0.), dD=(.55, .3, 0.))
    l = luz_area("ambar", (4.2, .1, 1.7), (4.28, -2.6, 1.2), .8, 95, AMBAR); l.visible_camera = l.visible_glossy = False
    b = luz_area("luna", (6.4, -5.2, 3.8), (4.28, -2.6, 1.2), 1.2, 170, "#9FC4FF"); b.visible_camera = False


# ─────────────────────────────────────────────── 11. Se acerca, y el radar le marca un seis.
@plano("25", 34.75, 36.20, clima="noche", lugar="radar de noche", tipo="medio", camara="dolly",
       que="Agachado y de perfil, el sheriff acecha al radar por el arcén con las manos en garra y las cifras le cuentan los pasos: tres, cuatro, cinco")
def p25(t):
    t.luz(az=30, al=34, giro=8)
    t.camara([(34.75, (1.20, -3.60, .70), (4.85, -.95, 1.25), 32), (36.20, (1.35, -3.35, .72), (4.80, -.80, 1.27), 33)])
    t.mundo(arbol=False, evitar=[(RX, RY, .4)], pisada=[(5.0, -1.8, .9)])
    r = radar(t, giro=-43); marca(t, r, [(0, 0), (34.95, 3), (35.35, 4), (35.75, 5)]); luz_radar(t, fuerza=150)
    g = t.fig("sheriff", 5.0, -2.2, giro=191, cara="picaro", mira=(-.55, .25), cab=(76., 16., 0.), incl=(32., 0.), cadera=.40, hI=(0., -.72, -.36), hD=(0., -.72, -.36), pI=(0., -.36, -.92), pD=(0., -.36, -.92), dI=(.42, .30, 0.), dD=(.42, .30, 0.), cI=(.5, .2, .6), cD=(-.5, .2, .6))
    g.camina(34.8, 36.4, (5.00, -2.20, suelo(5.00, -2.20) - .02), (4.80, -1.15, suelo(4.80, -1.15) - .02), 4, .09, False)
    def garra(s):
        a = math.sin((s - 34.8) * 6 / 1.6 * math.pi); g.base["mI"] = (.26, -.78, .56 + .13 * a); g.base["mD"] = (-.26, -.86, .66 - .13 * a)
    t.cada.append(garra)
    for n_, p_, h_, w in (("luna", (.6, -5.2, 2.4), (4.9, -1.7, .45), 330), ("contra", (7.8, 1.2, 3.0), (4.9, -1.7, .7), 460), ("botas", (3.3, -3.6, .7), (4.9, -1.7, .25), 260)):      # frente azul y contorno por detrás
        l = luz_area(n_, p_, h_, 2., w, "#9FC4FF"); l.visible_camera = l.visible_glossy = False


@plano("26", 36.20, 37.45, clima="noche", lugar="radar de noche", tipo="inserto", camara="dolly",
       que="El radar marca un seis enorme y, a su lado, la cara del sheriff asoma con los ojos como platos, bañada en ámbar")
def p26(t):
    t.luz(az=30, al=34, giro=8)
    t.camara([(36.2, (4.06, -3.35, .74), (4.12, 0, 1.96), 27), (37.45, (4.08, -3.05, .74), (4.12, 0, 1.92), 28)], apertura=8., golpes=[(36.86, .04)])
    t.mundo(arbol=False, evitar=[(RX, RY, .4)], pisada=[(3.9, -1.6, 1.3)])
    r = radar(t); marca(t, r, [(0, 5), (36.70, 6)]); uti.parpadear_velocidad(r, t.c(37.00), t.n, 10); luz_radar(t, fuerza=70, blink=37.00)
    cara = luz_area("ambar_cara", (4.58, -1.75, 1.72), (3.76, -1.12, 1.34), .4, 330, AMBAR); cara.visible_camera = cara.visible_glossy = False
    z = suelo(3.74, -1.1)
    g = t.fig("sheriff", 3.70, -1.10, giro=14, z=z - 1.2, cara="enojo", cab=(8., 6., 0.)); g.parpadea = False
    g.en(36.34, .24, "rebote", pos=(3.70, -1.10, z + .02)).en(36.72, .10, "rebote", cara="asombro", cab=(26., 12., -5.), mira=(.7, .55), gorro=(.05, 12., 0.)).en(37.14, .16, "rebote", cara="duda", cab=(20., 8., 5.), mira=(.6, .5), gorro=(.02, 8., 0.))


# ─────────────────────────────────────────────── 12. Da tres pasos atrás. Y corre.
@plano("27", 37.45, 38.72, clima="noche", lugar="radar de noche", tipo="general", camara="travelling", angulo="perfil",
       que="De perfil, el sheriff retrocede tres pasos de puntillas: se queda congelado con la rodilla en alto y mira a cámara por si alguien lo ve")
def p27(t):
    t.luz(az=250, al=30, giro=270)
    pasos = ((37.48, 37.56, 37.66, 37.78), (37.86, 37.96, 38.17, 38.29), (38.32, 38.40, 38.46, 38.58))      # sube la rodilla, se congela, planta
    donde = lambda s: -1.5 - .86 * sum(tramo(s, c0, c1) for _, _, c0, c1 in pasos)
    sigue = lambda s: -1.5 + .9 * (sum(donde(s - .04 * k) for k in range(3)) / 3 + 1.5)                                      # la cámara lo acompaña
    t.camara([(37.45, lambda s: (.55, sigue(s) - .55, .84), lambda s: (4.75, sigue(s) + .62, 1.10), 29), (37.80, lambda s: (.70, sigue(s) - .35, .84), lambda s: (4.75, sigue(s) - .05, .98), 38), (38.72, lambda s: (.80, sigue(s) - .30, .84), lambda s: (4.75, sigue(s) - .08, .96), 39)])
    t.mundo(arbol=False, evitar=[(RX, RY, .4)], pisada=[(4.7, -2.5, 1.4), (4.7, -4.5, 1.4)])
    r = radar(t, giro=-56); marca(t, r, [(0, 6), (37.6, 0)]); luz_radar(t, fuerza=190)
    g = t.fig("sheriff", 4.75, -1.5, giro=208, cara="susto", incl=(-24., 0.), mI=(.14, -.19, .82), mD=(-.12, -.22, .88), hI=(0., -.55, -.84), hD=(0., -.55, -.84), pI=(0., .84, -.55), pD=(0., .84, -.55), dI=(.12, .12, 0.), dD=(.12, .12, 0.), cI=(.6, .4, -.6), cD=(-.6, .4, -.6), rI=(.15, -1., .5), rD=(-.15, -1., .5)); g.parpadea = False
    def atras(s):
        y, z, pie = donde(s), -.01, {"I": (.10, .10, 0., -24.), "D": (-.10, .10, 0., -24.)}
        for i, (a, b, c0, c1) in enumerate(pasos):
            sube, baja = tramo(s, a, b, "sale"), tramo(s, c0, c1)
            if 0 < sube and baja < 1:
                k, sg = ("D", -1) if i % 2 == 0 else ("I", 1); u = sube * (1 - baja)
                pie[k] = (sg * .10, .10 - .46 * u, .29 * u, -24. - 10 * u); z += .06 * math.sin(math.pi * baja)
        g.base["pos"] = (4.75, y, suelo(4.75, y) + z)
        for k, (px, py, pz, pu) in pie.items(): g.base["f" + k] = (px, py, pz); g.base["punta" + k] = pu
    t.cada.append(atras)
    g.en(37.50, .10, "rebote", cab=(34., 2., 0.), mira=(.4, 0.)).en(37.72, .10, "suave", cab=(12., 2., 0.), mira=(-.5, 0.)).en(37.88, .10, "rebote", cab=(48., 3., 4.), mira=(.1, 0.), cejaH=.25).en(38.20, .10, "suave", cab=(16., 2., 0.)).en(38.46, .12, "anticipa", cab=(10., 6., 0.), cara="codicia", incl=(16., 0.), mira=(0., 0.))
    luz_area("luna", (1.4, -5.6, 4.2), (4.7, -3, .8), 2., 430, "#9FC4FF").visible_camera = False


@plano("28", 38.72, 39.80, clima="noche", lugar="radar de noche", tipo="general", camara="travelling", angulo="contrapicado de frente",
       que="El sheriff esprinta feliz como un niño, con los brazos de avión y el sombrero volando")
def p28(t):
    t.luz(az=20, al=32, giro=190)
    y = lambda s: -8.2 + 7.6 * (s - 38.72)
    t.camara([(38.72, lambda s: (2.7, y(s) + 3.5, .62), lambda s: (4.35, y(s), 1.12), 27), (39.80, lambda s: (3.0, y(s) + 2.9, .60), lambda s: (4.35, y(s), 1.16), 28, -4)], pulso=3.)
    t.mundo(arbol=False, pisada=[(4.4, -7, 1.6), (4.4, -4, 1.6), (4.4, -1, 1.6)])
    g = t.fig("sheriff", 4.4, -8.2, giro=180, cara="ilusion", incl=(20., 0.), hI=(.5, -.2, .8), hD=(-.5, -.2, .8), dI=(.05, 0., 0.), dD=(.05, 0., 0.)); g.camina(38.4, 40.2, (4.4, y(38.4)), (4.4, y(40.2)), 9, .34, False); g.parpadea = False
    def alegre(s):
        a = math.sin(s * 26); g.base["cab"] = (6 * a, 10., 7 * a); g.base["gorro"] = (.10 + .05 * abs(a), 24 + 8 * a, 0.)
        g.base["mI"] = (.56, -.10, 1.16 + .14 * a); g.base["mD"] = (-.56, -.10, 1.16 - .14 * a)      # brazos de avión
    t.cada.append(alegre)
    l = luz_area("ambar", (4.4, 1.6, 2.0), (4.4, -5, 1.0), 1.0, 420, AMBAR); l.visible_camera = l.visible_glossy = False
    b = luz_area("luna", (7.5, -9, 5.0), (4.4, -4, 1.0), 2., 420, "#9FC4FF"); b.visible_camera = False
    fx.lineas_velocidad(t.cam, 1, t.n, cantidad=14)


# ─────────────────────────────────────────────── 13. ¿Cómo terminó así? Se llama ley de Goodhart.
@plano("29", 39.80, 40.95, clima="manana", lugar="puesto de jugos", tipo="general", camara="dolly",
       que="De mañana, el sheriff aparece rendido y feliz al pie de la pizarra, donde alguien apuntó: sheriff, diecinueve")
def p29(t):
    t.luz(az=196, al=36, giro=4)
    X, Y = -5.4, -3.2; z = suelo(X, Y)
    t.camara([(39.8, (X + .22, Y - 5.3, z + .92), (X + .10, Y, z + 1.02), 29.5), (40.95, (X + .18, Y - 4.8, z + .92), (X + .08, Y, z + 1.00), 29.5)])
    t.mundo(arbol=False, pisada=[(-5.3, -4.4, 2.2), (X - 1.05, Y - .8, 1.1), (X - .9, Y - 1.7, 1.0)])
    p = pizarra(extra=("5", "SHERIFF", "19", "")); p.poner(X, Y, z)
    g = t.fig("sheriff", X - 1.06, Y - .50, pose="sentado", cara="ko", giro=10, cab=(0., 6., 12.), gorro=(.04, 12., 12.)); g.simbolo(0, 40.28, "espiral")
    g.en(40.30, .16, "rebote", cara="feliz", cab=(-8., -4., -6.), sudor=1.).en(40.52, .16, "rebote", mI=(.42, -.12, 1.10), hI=(.1, -.2, 1.), pI=(-1., 0., 0.), dI=(1., 0., 0.))
    r = t.fig("gruero", X + 1.35, Y - .30, giro=-22, cara="duda", mD=(-.12, -.30, .98), hD=(0., -.5, .8), pD=(.8, 0., 0.), dD=(.8, .4, 0.), cab=(-26., 14., 8.))


@plano("30", 40.95, 43.05, clima="manana", lugar="puesto de jugos", tipo="medio", camara="dolly", foto=42.40,
       que="El ejecutivo, de profesor, golpea con el puntero una pizarra donde la medida se convierte en meta")
def p30(t):
    t.luz(az=196, al=38, giro=4)
    X, Y = -5.4, -3.2; z = suelo(X, Y)
    t.camara([(40.95, (X + .95, Y - 4.3, z + .62), (X + .40, Y, z + 1.38), 31), (43.05, (X + .85, Y - 3.6, z + .62), (X + .46, Y, z + 1.42), 31)], golpes=[(41.40, .04), (41.88, .11)])
    t.mundo(arbol=False, pisada=[(-5.2, -4.4, 2.0)])
    p = pizarra((), "LEY DE GOODHART"); p.poner(X, Y, z)
    ti, am = mat.pbr("pro_tiza", "#FBF7EA"), mat.pbr("pro_tiza_am", "#FFD23A")
    b_ = tuple(p.raiz.location)
    t.anima(p.raiz, lambda s: dict(location=b_, rotation_euler=(math.radians(sum(k * math.exp(-(s - q) * 6) * math.sin((s - q) * 32) for q, k in ((41.42, 1.2), (41.88, 4.2)) if s > q)), 0, 0)))
    def pega(n, g_, m):
        o = bib.malla("pro_ley_" + n, g_[0], g_[1], m, t.s.collection); o.parent = p.raiz; return o
    a = pega("a", uti.texto("MEDIDA", .19, .006, "Rubik-700.ttf", centro=(-.16, -.012, 1.52)), ti)
    f = pega("f", uti.prisma([(-.03, 1.36), (.03, 1.36), (.03, 1.22), (.10, 1.22), (0, 1.10), (-.10, 1.22), (-.03, 1.22)], -.012, -.006), am); f.location.x = -.16
    b = pega("b", uti.texto("META", .27, .006, "Rubik-700.ttf", centro=(-.16, -.012, .90)), am)
    for o, s0 in ((a, 41.08), (f, 41.42), (b, 41.86)):
        t.anima(o, lambda s, s0=s0: dict(scale=(1, 1, 1) if s >= s0 else (0.0001,) * 3))
    g = t.fig("ejecutivo", X + 1.24, Y - .34, giro=-6, cara="concentrado", sudor=0., mI=(.215, -.10, .60)); g.parpadea = False; g.en(41.76, .10, "entra", incl=(8., -12.)).en(42.40, .20, "rebote", incl=(0., 0.))
    r_, pon = _pieza("pro_puntero"); pon("vara", uti.cilindro((0, 0, -.10), (0, 0, .66), .012, 10, .007), uti.madera(), True); pala_mano(g, r_, "D")
    toca = lambda x, zz: dict(mD=(x, -.08, zz), hD=(0., 0., 1.), pD=(.42, .90, 0.), dD=(1., 1., 0.), cD=(-.8, .1, -.6))      # la vara va hacia la pizarra
    g.pon(**toca(-.40, 1.38)); g.en(41.34, .08, "entra", **toca(-.50, 1.42), cab=(-26., 0., 0.)).en(41.52, .14, "suave", **toca(-.40, 1.16), cab=(-6., 2., 0.), cara="orgullo")
    g.en(41.80, .08, "entra", **toca(-.50, .92), cab=(-24., 8., 0.), cara="picaro").en(42.40, .20, "rebote", cab=(-4., -2., 6.))


# ─────────────────────────────────────────────── 14. Cuando una medida se vuelve la meta, deja de servir para medir.
@plano("31", 43.05, 44.50, clima="manana", lugar="gran premio", tipo="medio", camara="mano", angulo="por encima del hombro",
       que="Desde detrás de dos aficionados que saltan y señalan, un coche cruza y las cifras del radar trepan hasta noventa y seis")
def p31(t):
    t.luz(az=205, al=38, giro=30)
    t.camara([(43.05, (5.95, -5.05, 2.02), (4.44, 0, .92), 28), (44.50, (5.85, -4.70, 2.02), (4.46, 0, .98), 28.5)], golpes=[(43.58, .09)], apertura=8.)
    t.mundo(arbol=False, evitar=[(RX, RY, .4)], pisada=[(5.3, -2.4, 1.8)])
    r = radar(t, giro=14); marca(t, r, [(0, 45), (43.45, 58), (43.62, 71), (43.76, 84), (44.1, 91), (44.3, 96)]); sacude(t, r, [(43.82, .8)], 3.)
    c = Coche(t, "hatch").ruta([(43.0, 1.9, -19), (43.40, 1.9, -7.5), (43.72, 1.9, 3.2), (44.5, 1.9, 27)]).hornear(); c.sube("obrera", "ilusion", escala=.9)
    for i, (ti, x, y, gi, ma, l_) in enumerate((("obrero", 5.68, -2.30, 212, "I", 1), ("conductora", 4.60, -2.45, 162, "D", -1))):      # de espaldas; la cara, de perfil hacia el número
        f = t.fig(ti, x, y, giro=gi, cara="sonrie", cab=(20. * l_, 6., 0.)); f.parpadea = False; z = f.base["pos"][2]
        f.en(43.34 + .08 * i, .12, "rebote", cara="boquiabierto", cab=(50. * l_, 14., 0.), **{"m" + ma: (l_ * .40, -.24, 1.30), "h" + ma: (l_ * .1, -.55, .80), "p" + ma: (-l_ * .9, 0., 0.), "d" + ma: (1., 1., 1.)})
        def brinca(q, f=f, x=x, y=y, z=z, i=i):
            a = tramo(q, 43.52, 43.62) * abs(math.sin((q - 43.55) * 9.4 + i * 1.2)); f.base["pos"] = (x, y, z + .17 * a); f.base["estira"] = .98 + .08 * a
        t.cada.append(brinca)


@plano("32", 44.50, 45.45, clima="manana", lugar="gran premio", tipo="medio", camara="grua",
       que="Una pancarta de META cae desplegada sobre el radar y los dos aficionados saltan de alegría")
def p32(t):
    t.luz(az=205, al=38, giro=6)
    t.camara([(44.50, (3.55, -7.3, .55), (4.20, 0, 2.62), 23), (45.45, (3.50, -6.9, .55), (4.20, 0, 2.62), 23)], golpes=[(44.80, .14)])
    t.mundo(arbol=False, evitar=[(RX, RY, .4)], pisada=[(5.5, -3.4, 1.6), (3.8, -2.6, 1.0)])
    r = radar(t); marca(t, r, [(0, 96), (44.80, 99)]); uti.parpadear_velocidad(r, t.c(44.84), t.n, 6)
    p = pancarta("META", ancho=6.6, z=3.22, alto=1.25); p.poner(4.45, -.55, 0)
    lona = [o for o in p.raiz.children if not any(k in o.name for k in ("poste", "bola"))]
    for o in lona:
        t.anima(o, lambda s: dict(scale=(1, 1, max(.02, tramo(s, 44.56, 44.80, "rebote"))), location=(0, 0, 3.92 * (1 - max(.02, tramo(s, 44.56, 44.80, "rebote"))))))
    for i, (ti, x, y, gi, fa) in enumerate((("obrero", 5.32, -3.0, -26, 0.), ("conductora", 3.05, -3.5, 4, 1.6))):
        f = t.fig(ti, x, y, giro=gi, cara="asombro", cab=(-10., 14., 0.)); z = f.base["pos"][2]
        f.en(44.78, .10, "rebote", pose="arriba", cara=("grito", "ilusion")[i], estira=1.1)
        def brinca(q, f=f, x=x, y=y, z=z, fa=fa):
            f.base["pos"] = (x, y, z + (.34 * abs(math.sin((q - 44.80) * 7.5 + fa)) if q > 44.80 else 0))
        t.cada.append(brinca)


@plano("33", 45.45, 46.95, clima="manana", lugar="radar", tipo="medio", camara="mano",
       que="El radar se vuelve loco: las cifras saltan sin sentido, suelta humo, se dobla y se apaga")
def p33(t):
    t.luz(az=215, al=40, giro=12)
    t.camara([(45.45, (3.0, -5.6, 1.20), (4.50, 0, 2.12), 36), (46.95, (3.15, -5.0, 1.20), (4.72, 0, 1.98), 35, 4)], golpes=[(45.80, .06), (46.40, .20)])
    t.mundo(arbol=False, evitar=[(RX, RY, .4)])
    r = radar(t); nums = (12, 87, 3, 60, 99, 41, 8, 75, 22, 96)
    marca(t, r, [(0, 99)] + [(45.50 + i * .085, n) for i, n in enumerate(nums)] + [(46.36, None), (46.44, 88), (46.50, None)])
    b, g0, e = tuple(r.raiz.location), r.raiz.rotation_euler.z, RE
    def loco(s):
        k = tramo(s, 45.40, 45.75) * (1 - tramo(s, 46.38, 46.46)); u = tramo(s, 46.38, 46.62, "rebote")
        return dict(location=b, rotation_euler=(.05 * k * math.sin(s * 71) - .10 * u, .07 * k * math.sin(s * 57) + .15 * tramo(s, 45.75, 46.15, "rebote") + .16 * u, g0), scale=(e * (1 + .04 * k * math.sin(s * 83)), e, e * (1 + .05 * k * math.sin(s * 83 + 2))))
    t.anima(r.raiz, loco)
    hu = fx.humo_capo((0, -.08, 2.48), -14, t.n + 20, ancho=.28, altura=1.36); hu.parent = r.raiz
    for i, s0 in enumerate((45.62, 45.90, 46.16, 46.40)): fx.destello((RX - .35 + .25 * i, -.28, 2.0 + .3 * (i % 2)), t.c(s0), .45 + .2 * (i == 3), t.cam, semilla=20 + i, dura=3)


# ─────────────────────────────────────────────── 15. El pueblo quería que vieran su velocidad. Ellos vieron un marcador.
@plano("34", 46.95, 49.40, lugar="cabina", tipo="medio", camara="travelling", foto=48.90,
       que="Desde el capó de un coche tranquilo, el radar se acerca y marca un sensato treinta; el ejecutivo lo presenta")
def p34(t):
    t.luz(az=215, al=44, giro=4)
    c = Coche(t, "sedan").ruta([(46.8, 1.9, -13.4), (48.2, 1.9, -7.9), (49.6, 1.9, -4.2)]).hornear(); c.luces()
    t.camara([(46.95, (-.10, .82, 1.27), (1.20, 9.0, 1.42), 40), (49.40, (-.05, .82, 1.27), (3.15, 6.3, 1.40), 33)], sigue=c, apertura=22.)
    t.mundo(arbol=False, evitar=[(4.98, RY, .4)], pisada=[(6.0, -.6, 1.2)])
    ad, pon = _pieza("pro_adorno"); cromo = uti.esmalte("pro_cromo", "#EDF1F4", .22)                        # estrella del capó: así se lee que vamos en coche
    pon("pie", uti.cilindro((0, 0, -.05), (0, 0, .050), .010, 12), cromo, True); pon("base", uti.cilindro((0, 0, -.05), (0, 0, -.004), .026, 16, .018), cromo, True); pon("estrella", uti.prisma(uti.estrella(.034, 0, .050), -.006, .006), cromo)
    ad.parent = c.r; ad.location = (.20, 1.70, .90)
    r = radar(t, giro=-24, x=4.98); marca(t, r, [(0, 32), (47.4, 31), (47.9, 30)])
    g = t.fig("ejecutivo", 3.60, -1.15, giro=-6, cara="orgullo", mI=(.46, -.16, 1.16), hI=(1., -.1, .2), pI=(0., -1., .2), dI=(.4, .3, 0.), mD=(-.215, -.10, .60)); g.en(48.66, .16, "rebote", mI=(.44, -.16, 1.04), estira=1.05, cara="feliz", incl=(-6., 8.)).en(48.92, .14, "suave", mI=(.44, -.16, .94)).en(49.08, .14, "rebote", mI=(.44, -.16, 1.06))


@plano("35", 49.40, 51.10, clima="anochecer", lugar="radar de noche", tipo="general", camara="mano",
       que="El mismo radar, visto como lo ven ellos: una atracción de feria con arco de luces, una flecha de neón que lo señala, un noventa y nueve y lluvia de billetes")
def p35(t):
    t.luz(az=300, al=14, giro=4)
    t.camara([(49.4, (3.1, -6.6, .55), (5.40, 0, 2.62), 26), (49.88, (3.1, -6.5, .55), (5.40, 0, 2.62), 26), (50.10, (3.0, -6.9, .52), (5.62, 0, 2.72), 26, 0, "sale"), (51.1, (3.1, -6.4, .52), (5.66, 0, 2.70), 26)], golpes=[(49.92, .16), (50.42, .08)])
    t.mundo(arbol=False, evitar=[(RX, RY, .4)], pisada=[(5.8, -1.6, 2.4)])
    r = radar(t); marca(t, r, [(0, 30), (49.90, 99)]); uti.parpadear_velocidad(r, t.c(50.30), t.n, 6); luz_radar(t, fuerza=120)
    brota = lambda s: max(.01, tramo(s, 49.86, 50.04, "rebote"))
    f = t.pieza("uti_flecha", RX + 1.30, RY - .35, 2.32, giro=0, escala=1.0); b = tuple(f.raiz.location); ro = uti.rojo()
    for k in ("abrazaderas", "soportes"): f.partes[k].hide_render = f.partes[k].hide_viewport = True
    f.raiz.scale = (-1., 1., 1.); hondo = suelo(b[0] + .97, b[1])
    pies, pon = _pieza("pro_pies_flecha")
    for x in (-.42, .42): pon(f"pie{x}", uti.tubo([(x, .10, 0.), (x, .10, b[2] - hondo + .10)], .055, 12), ro)
    pon("cruz", uti.tubo([(-.42, .10, .9), (.42, .10, 1.7)], .035, 10), ro); pon("cruz2", uti.tubo([(.42, .10, .9), (-.42, .10, 1.7)], .035, 10), ro)
    t.anima(f.raiz, lambda s: dict(location=(b[0], b[1], b[2] - 5.2 * (1 - brota(s)))))
    t.anima(pies, lambda s: dict(location=(b[0] + .97, b[1], hondo - 5.2 * (1 - brota(s)))))
    uti.animar_bombillas(f, t.c(49.9), t.n, 6, 9.0, .5); uti.neon(f, 3.2)
    am = uti.foco("pro_feria", "#FFD36A", 7.0); r0, pon = _pieza("pro_marco_feria")
    P = [(-.92, z) for z in np.linspace(.10, 3.95, 15)] + [(x, 3.95) for x in np.linspace(-.69, .69, 6)] + [(.92, z) for z in np.linspace(3.95, .10, 15)]
    for i, (x, z) in enumerate(P): pon(f"b{i}", uti.bolita(.062, (x, -.02, z), 12), am, True)
    pon("arco", uti.tubo([(x, .05, z) for x, z in P], .045, 10), ro)
    r0.location = (RX, RY + .02, suelo(RX, RY)); r0.rotation_euler = (0, 0, math.radians(RG))
    t.anima(r0, lambda s: dict(scale=(brota(s),) * 3))
    publico(t, [("joven", 6.15, -2.5, -112, 0.), ("conductora", 6.80, -1.0, -128, 1.4)])
    for i in range(16):                                                # billetes ya caídos: el suelo también cuenta la feria
        o = fx.billete_simple(); t.s.collection.objects.link(o); x, y = 3.5 + 3.2 * ((i * .618) % 1), -4.6 + 3.4 * ((i * .382 + .13) % 1)
        o.location = (x, y, suelo(x, y) + .07); o.rotation_euler = (.12 * math.sin(i * 2.3), .10 * math.cos(i * 1.7), i * 2.4)
        o.hide_render = True; o.keyframe_insert("hide_render", frame=0); o.hide_render = False; o.keyframe_insert("hide_render", frame=t.c(49.98 + .045 * i))
    fx.billetes((RX + .6, -1.5, 4.6), t.c(49.62), t.n + 20, cantidad=120, radio=2.6)


# ─────────────────────────────────────────────── 16. Por eso muchos radares se apagan si vas demasiado rápido.
@plano("36", 51.10, 52.90, lugar="radar", tipo="inserto", camara="dolly", foto=52.64,
       que="La cifra del radar sube con el coche que se acerca y, justo a su paso, la pantalla se apaga")
def p36(t):
    t.luz(az=215, al=42, giro=-14)
    q0 = 52.46
    t.camara([(51.1, (2.75, -8.6, 1.00), (3.62, 0, 1.86), 46), (52.9, (2.85, -8.0, 1.00), (3.66, 0, 1.86), 46)], golpes=[(q0, .16)])
    t.mundo(arbol=False, evitar=[(RX, RY, .4)])
    r = radar(t, giro=-10); sacude(t, r, [(q0 + .02, 1.6)], 4)
    marca(t, r, [(0, 52), (51.30, 61), (51.55, 70), (51.80, 79), (52.05, 88), (52.28, 97), (q0 + .14, None)])      # sube con el coche, pasa el límite y se apaga: una sola vez
    led = uti._socket(next(o for k, o in uti._partes(r).partes.items() if k.startswith("cifra")).data.materials[0]); lleno = led.default_value
    for f in range(t.c(q0) - 1, t.c(q0 + .14) + 1):      # las cifras no saltan a negro: se mueren
        h = (f - t.c(q0)) / 30; led.default_value = lleno if h < 0 else lleno * .22 * (1 - tramo(h, 0., .14)); led.keyframe_insert("default_value", frame=f)
    c = Coche(t, "cupe").ruta([(50.7, 1.9, -12.), (51.1, 1.9, -5.6), (51.7, 1.9, -3.4), (52.15, 1.9, -1.6), (52.30, 1.9, -.4), (q0, 1.9, 3.4), (52.62, 1.9, 10.), (53.0, 1.9, 34.)]).hornear(); c.luces(pilotos=2.); c.sube("joven", "ilusion", escala=.80)


@plano("37", 52.90, 54.35, lugar="radar", tipo="medio", camara="dolly",
       que="Subido a una nevera, el chico le da golpecitos al radar apagado y se le cae la cara; detrás, el de la grúa se lleva la pizarra")
def p37(t):
    t.luz(az=210, al=42, giro=14)
    t.camara([(52.9, (3.30, -5.6, 1.35), (5.02, -.3, 1.78), 28), (54.35, (3.50, -4.9, 1.35), (5.06, -.3, 1.72), 30)])
    t.mundo(arbol=False, evitar=[(RX, RY, .4)], pisada=[(5.4, -1.0, 1.6), (7.4, 3.0, 1.6)])
    r = radar(t); marca(t, r, [(0, None)]); sacude(t, r, [(53.20, .5), (53.44, .5), (53.68, .8)], 2.6)
    ne = t.pieza("uti_nevera", 5.60, -.52, giro=12, escala=1.0); z = suelo(5.60, -.52) + .42
    g = t.fig("joven", 5.60, -.50, z=z, giro=-62, cara="duda", cab=(-14., 4., 0.)); g.parpadea = False
    toca = lambda q, lejos: aqui(g, q, (RX + .44 + .10 * lejos, RY - .30 - .22 * lejos, 2.30 + .04 * lejos))
    alto = dict(hD=(-.7, -.2, .5), pD=(-.5, .2, -.8), dD=(1., 1., 0.)); g.pon(mD=toca(53.0, 1.), **alto)
    for q in (53.20, 53.44, 53.68): g.en(q - .11, .07, "suave", mD=toca(q, 1.)).en(q - .03, .04, "entra", mD=toca(q, 0.))
    g.en(53.86, .20, "suave", pose="de_pie", cara="triste", cab=(20., 10., 0.), estira=.93, incl=(8., 0.)).en(54.04, .18, "suave", cara="llanto")
    k = t.fig("gruero", 7.4, 2.0, cara="triste", giro=70, mD=(-.46, -.10, 1.02), hD=(-.4, -.8, -.3), pD=(.2, .2, -.9), dD=(.8, .6, 0.)); k.camina(52.6, 54.8, (7.25, 1.9), (8.85, 2.5), 7)
    p = pizarra(extra=("5", "SHERIFF", "19", "")); p.raiz.scale = (.62,) * 3
    def carga(q):
        m = k.raiz(q).translation; p.raiz.location = (m.x - .30, m.y - .52, m.z + .20); p.raiz.rotation_euler = (0, math.radians(6), math.radians(-24))
    t.anima(p.raiz, lambda q: (carga(q), dict(location=tuple(p.raiz.location), rotation_euler=tuple(p.raiz.rotation_euler)))[1])


# ─────────────────────────────────────────────── 17. Que nadie se lo cuente a la abuela.
@plano("38", 54.35, 55.70, lugar="puesto de jugos", tipo="primer_plano", camara="dolly",
       que="El de la grúa mira a los lados y pide silencio con el dedo en los labios")
def p38(t):
    t.luz(az=196, al=42, giro=6)
    X, Y = -5.4, -3.6; z = suelo(X, Y)
    t.camara([(54.35, (X + .50, Y - 2.5, z + 1.10), (X + .02, Y, z + 1.14), 36), (55.70, (X + .30, Y - 1.95, z + 1.14), (X, Y, z + 1.18), 40, -4)], apertura=3.5)
    t.mundo(arbol=False)
    Coche(t, "grua", -7.4, 3.0, 160).hornear().luces(ambar=2.)
    g = t.fig("gruero", X, Y, giro=8, cara="picaro", cab=(-40., 2., 0.)); g.pon(mira=(-.8, 0.)); g.parpadea = False
    g.en(54.52, .12, "rebote", cab=(38., 2., 0.), mira=(.8, 0.)).en(54.74, .14, "rebote", cab=(0., 4., 6.), mira=(0., 0.), cara="silba", lid=.3, feliz=0., ojo=1., bw=.135, bo=.5, ba=.05, mD=(.035, -.42, .93), hD=(0., -.10, 1.), pD=(.15, 1., 0.), dD=(1., 1., 1.), incl=(14., 0.), cejaH=.2)


@plano("39", 55.70, 56.50, lugar="cabina", tipo="primer_plano", camara="mano",
       que="La abuela, agarrada al volante del cupé, sonríe con todos los dientes, a punto de arrancar")
def p39(t):
    t.luz(az=150, al=42, giro=186)
    c = Coche(t, "cupe").ruta([(55.5, 1.9, -30.0, 0), (56.28, 1.9, -29.6, 0), (56.42, 1.9, -27.4, 0), (56.6, 1.9, -20.0, 0)]); ralenti(c, 0., 1.6); pinta(c, "abuela")
    t.camara([(55.7, (-.60, 2.15, 1.36), (-.33, .05, 1.13), 35), (56.28, (-.56, 1.92, 1.34), (-.33, .05, 1.13), 38), (56.5, (-.62, 2.25, 1.38), (-.32, .05, 1.10), 30, 5, "sale")], sigue=c, apertura=4.5, golpes=[(56.30, .10)], pulso=2.)
    t.mundo(arbol=False); c.hornear(); c.luces(faros=2.2)
    d = c.sube("viejita", "sereno", escala=.84, pos=(0., 0., .06)); d.parpadea = False
    d.en(55.88, .12, "rebote", cara="codicia", cab=(12., 10., 6.), estira=.88).en(56.30, .10, "sale", incl=(-14., 0.), cab=(6., 4., 0.), cara="grito")
    fx.polvo_ruedas(c.r, t.c(55.74), t.c(56.5), color="#ECEAE4", tam=.22)


@plano("40", 56.50, 57.40, lugar="radar", tipo="general", camara="fija", foto=56.934,
       que="El cupé de la abuela se aleja como un rayo y el radar gira como una peonza, con la pantalla apagada")
def p40(t):
    t.luz(az=215, al=42, giro=10)
    t.camara([(56.5, (3.05, -5.6, .48), (3.72, 0, 2.18), 27), (57.4, (3.10, -5.0, .48), (3.82, 0, 2.22), 27)], golpes=[(56.62, .26)])
    t.mundo(arbol=False, evitar=[(RX, RY, .4)])
    r = radar(t); marca(t, r, [(0, None), (56.60, 81), (56.67, 99), (56.76, None)]); b, g0 = tuple(r.raiz.location), r.raiz.rotation_euler.z; q0 = 56.74
    h = lambda s: max(s - q0, 0.)
    vuelta = lambda s: 6.22 * math.pi * tramo(s, q0, 57.38, "sale")
    t.anima(r.raiz, lambda s: dict(location=b, rotation_euler=(.12 * math.sin(h(s) * 17) * math.exp(-h(s) * 1.5), .12 * math.sin(h(s) * 17 + 1.2) * math.exp(-h(s) * 1.5) * (h(s) > 0), g0 + vuelta(s))))
    giros, pon = _pieza("pro_giros"); bl = uti.foco("pro_giros_blanco", "#FFFFFF", 3.2)
    for k, (z, rad, a0) in enumerate(((1.52, 1.02, 0.), (2.30, 1.20, 2.2), (3.08, 1.02, 4.3))):          # rayas de cómic que giran con él
        A = [a0 + 2.0 * i / 22 for i in range(23)]
        for i in range(22):
            g_ = .034 * math.sin(math.pi * (i + .5) / 22) + .004
            pon(f"r{k}_{i}", uti.cilindro((rad * math.cos(A[i]), rad * math.sin(A[i]), z), (rad * math.cos(A[i + 1]), rad * math.sin(A[i + 1]), z), g_, 8), bl, True)
    t.anima(giros, lambda s: dict(location=b, rotation_euler=(0, 0, g0 + vuelta(s) * .45), scale=(max(.001, tramo(s, 56.76, 56.84, "sale") * (1 - tramo(s, 57.24, 57.38))),) * 3))
    c = Coche(t, "cupe").ruta([(56.3, 1.9, -26.0), (56.62, 1.9, -7.2), (56.76, 1.9, 1.0), (57.1, 1.9, 19.0), (57.4, 1.9, 36)]).hornear(); c.luces(pilotos=3.); pinta(c, "abuela"); c.sube("viejita", "codicia", escala=.84)
    fx.hojas_cayendo((4.2, -.6, 2.2), t.c(56.72), t.n, cantidad=26, radio=1.5, color="#C9A24A", tam=.14)
    fx.polvo_ruedas(c.r, t.c(56.6), t.n, tam=.26)
