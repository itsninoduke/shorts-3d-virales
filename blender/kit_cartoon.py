"""Personajes blancos originales sobre escenarios con materiales PBR.

Blender 4.2+ / 5.x, EEVEE. Coordenadas: frente de personaje y coche = -Y;
suelo XY, Z arriba. Los tiempos usan fracciones del plano, como kit_lowpoly.
No carga cast ni escena low-poly. Assets CC0 opcionales; todo tiene alternativa
procedural. La fidelidad visual debe revisarse con un render real.
"""
import math
import random
from pathlib import Path

import bpy
from mathutils import Vector
import kit_lowpoly as base
from cartoon_atlas import EXPRESIONES, REPARTO, generar_atlas

iniciar, f, clave = base.iniciar, base.f, base.clave
texto, vacio, tubo, barra = base.texto, base.vacio, base.tubo, base.barra
visible, fondo = base.visible, base.fondo
revisar_personajes = base.revisar_personajes
ASSETS = Path(__file__).resolve().parents[1] / "recursos" / "cartoon-cc0"


def limpiar():
    cam = bpy.context.scene.camera
    if cam:
        cam.parent = None
    return base.limpiar()


def ajustes_cartoon(res=(1080, 1920), samples=64):
    if tuple(res) not in ((1080, 1920), (1440, 2560)):
        raise ValueError("Cartoon admite 1080x1920 o 1440x2560")
    s = bpy.context.scene
    try:
        s.render.engine = "BLENDER_EEVEE"
    except (TypeError, ValueError):
        s.render.engine = "BLENDER_EEVEE_NEXT"
    s.render.resolution_x, s.render.resolution_y = res
    s.render.resolution_percentage = 100
    s.render.pixel_aspect_x = s.render.pixel_aspect_y = 1
    s.render.fps_base = 1
    s.render.image_settings.file_format = "PNG"
    s.render.image_settings.color_mode = "RGB"
    s.render.film_transparent = False
    s.render.use_border = False
    s.render.use_sequencer = False
    s.render.filter_size = 1.0
    s.view_settings.view_transform = "Standard"
    s.view_settings.look = "None"
    s.view_settings.exposure = 0
    s.view_settings.gamma = 1
    eevee = getattr(s, "eevee", None)
    if eevee and hasattr(eevee, "taa_render_samples"):
        eevee.taa_render_samples = samples


def pbr(nombre, color, escala=8, rugosidad=.65, metal=0):
    mat = bpy.data.materials.new(nombre)
    mat.use_nodes = True
    n, links = mat.node_tree.nodes, mat.node_tree.links
    shader = n.get("Principled BSDF")
    shader.inputs["Roughness"].default_value = rugosidad
    shader.inputs["Metallic"].default_value = metal
    noise = n.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = escala
    noise.inputs["Detail"].default_value = 4
    ramp = n.new("ShaderNodeValToRGB")
    rgba = base.hexa(color)
    ramp.color_ramp.elements[0].color = tuple(c*.45 for c in rgba[:3])+(1,)
    ramp.color_ramp.elements[1].color = rgba
    links.new(noise.outputs["Fac"], ramp.inputs[0])
    links.new(ramp.outputs[0], shader.inputs["Base Color"])
    bump = n.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = .25
    bump.inputs["Distance"].default_value = .035
    links.new(noise.outputs["Fac"], bump.inputs["Height"])
    links.new(bump.outputs[0], shader.inputs["Normal"])
    return mat


def _mat(obj, material):
    obj.data.materials.clear()
    obj.data.materials.append(material)
    return obj


def esfera(nombre, loc, escala, color="#FFFFFF", mat=None):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=40, ring_count=24, location=loc)
    obj = bpy.context.object
    obj.name, obj.scale = nombre, escala
    for poly in obj.data.polygons:
        poly.use_smooth = True
    return _mat(obj, mat or base.material(color, rugosidad=.7))


def caja(nombre, tam, loc, color="#CCCCCC", mat=None):
    obj = base.caja(nombre, tam, loc, color)
    # Bevel en unidades reales, incluso en coches y arquitectura.
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    bevel = obj.modifiers.new("Bordes suaves", "BEVEL")
    bevel.width, bevel.segments = min(tam)*.12, 3
    if mat:
        _mat(obj, mat)
    return obj


def _toon(nombre, imagen=None, fila=0):
    mat = bpy.data.materials.new(nombre)
    mat.use_nodes = True
    n, links = mat.node_tree.nodes, mat.node_tree.links
    n.clear()
    out = n.new("ShaderNodeOutputMaterial")
    diffuse = n.new("ShaderNodeBsdfDiffuse")
    rgb = n.new("ShaderNodeShaderToRGB")
    ramp = n.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = .12
    ramp.color_ramp.elements[0].color = (.62, .65, .68, 1)
    ramp.color_ramp.elements[1].position = .75
    links.new(diffuse.outputs[0], rgb.inputs[0])
    links.new(rgb.outputs[0], ramp.inputs[0])
    color = ramp.outputs[0]
    mapping = None
    if imagen:
        uv = n.new("ShaderNodeTexCoord")
        mapping = n.new("ShaderNodeMapping")
        mapping.inputs["Scale"].default_value = (.1, 1/6, 1)
        mapping.inputs["Location"].default_value = (0, (5-fila)/6, 0)
        tex = n.new("ShaderNodeTexImage")
        tex.image, tex.interpolation = imagen, "Linear"
        links.new(uv.outputs["UV"], mapping.inputs["Vector"])
        links.new(mapping.outputs[0], tex.inputs[0])
        mul = n.new("ShaderNodeMixRGB")
        mul.blend_type = "MULTIPLY"
        mul.inputs[0].default_value = 1
        links.new(color, mul.inputs[1])
        links.new(tex.outputs["Color"], mul.inputs[2])
        color = mul.outputs[0]
    emission = n.new("ShaderNodeEmission")
    links.new(color, emission.inputs[0])
    links.new(emission.outputs[0], out.inputs["Surface"])
    return mat, mapping


class Personaje:
    def __init__(self, raiz, cabeza, cara, mapping):
        self.raiz, self.cabeza, self.cara, self.mapping = raiz, cabeza, cara, mapping

    def expresion(self, nombre, u=None):
        index = EXPRESIONES.index(nombre)
        socket = self.mapping.inputs["Location"]
        socket.default_value[0] = index/10
        if u is not None:
            socket.keyframe_insert("default_value", frame=f(u))
            base._set_interp(self.mapping.id_data, "CONSTANT")
        return self

    def mover(self, desde, hasta):
        clave(self.raiz, "location", desde, 0, "LINEAR")
        clave(self.raiz, "location", hasta, 1, "LINEAR")
        return self


def personaje(nombre="Nico", loc=(0, 0, 0), expresion="neutral", accesorio="reparto", escala=1):
    spec = REPARTO[nombre]
    raiz = vacio(nombre)
    antes = set(bpy.data.objects)
    head_mat, _ = _toon(nombre+" blanco")
    cabeza = esfera("Cabeza blanca", (0, 0, 1.85), (.64, .52, .60), mat=head_mat)
    esfera("Camiseta", (0, 0, .88), (.28, .18, .38), spec["camiseta"])
    for x in (-.17, .17):
        barra("Pierna", (x, 0, .59), (x*1.2, 0, .12), .045, "#252B31", lados=16)
        esfera("Zapato", (x*1.2, -.05, .08), (.10, .17, .08), "#252B31")
        barra("Brazo", (x*1.5, 0, 1.0), (x*2.1, -.05, .66), .045, "#252B31", lados=16)
        esfera("Mano", (x*2.1, -.05, .64), (.075, .07, .09))
    atlas = ASSETS / "atlas_original.png"
    if not atlas.exists():
        generar_atlas(atlas)
    imagen = bpy.data.images.load(str(atlas), check_existing=True)
    material, mapping = _toon(nombre+" cara", imagen, list(REPARTO).index(nombre))
    vertices, caras, uv = [], [], []
    for j in range(17):
        for i in range(17):
            x, z = (i/16-.5)*.90, (j/16-.5)*.78
            y = -.526*math.sqrt(max(.01, 1-(x/.64)**2-(z/.60)**2))
            vertices.append((x, y, z+1.85))
            # Margen de medio píxel contra contaminación de la celda vecina.
            uv.append((.004+.992*i/16, .004+.992*j/16))
    for j in range(16):
        for i in range(16):
            a = j*17+i
            caras.append((a, a+1, a+18, a+17))
    mesh = bpy.data.meshes.new("Cara curva")
    mesh.from_pydata(vertices, [], caras)
    mesh.uv_layers.new()
    for poly in mesh.polygons:
        poly.use_smooth = True
        for li in poly.loop_indices:
            mesh.uv_layers.active.data[li].uv = uv[mesh.loops[li].vertex_index]
    cara = bpy.data.objects.new("Cara intercambiable", mesh)
    bpy.context.collection.objects.link(cara)
    _mat(cara, material)
    accesorio = spec["accesorio"] if accesorio == "reparto" else accesorio
    if accesorio == "gorra":
        esfera("Gorra blanca", (0, .01, 2.31), (.64, .52, .22))
        caja("Banda roja", (1.05, .055, .08), (0, -.44, 2.29), "#CB303D")
        esfera("Visera", (0, -.39, 2.27), (.59, .36, .045), "#CB303D")
    elif accesorio == "sheriff":
        esfera("Ala sheriff", (0, 0, 2.30), (.83, .65, .055), "#79512F")
        esfera("Copa sheriff", (0, .03, 2.44), (.46, .39, .30), "#79512F")
        estrella((0, -.38, 2.43), .15)
    elif accesorio == "sol":
        for x in (-.22, .22):
            esfera("Gafas de sol", (x, -.51, 1.96), (.20, .045, .13), "#17202A")
        barra("Puente gafas", (-.12, -.54, 1.96), (.12, -.54, 1.96), .025, "#171717")
    for obj in set(bpy.data.objects)-antes:
        obj.parent = raiz
    raiz.location, raiz.scale = loc, (escala,)*3
    return Personaje(raiz, cabeza, cara, mapping).expresion(expresion)


def estrella(loc, radio=.25):
    pts = [(loc[0]+(radio if i%2 == 0 else radio*.43)*math.sin(i*math.pi/5), loc[1],
            loc[2]+(radio if i%2 == 0 else radio*.43)*math.cos(i*math.pi/5)) for i in range(10)]
    mesh = bpy.data.meshes.new("Estrella")
    mesh.from_pydata(pts, [], [tuple(range(9, -1, -1))])
    obj = bpy.data.objects.new("Estrella sheriff", mesh)
    bpy.context.collection.objects.link(obj)
    return _mat(obj, base.material("#F9CF48", brillo=.2))


def carretera(largo=160, ancho=6, mojada=False):
    caja("Terreno", (90, largo, .12), (0, 0, -.12), mat=pbr("Tierra", "#638735", 90))
    road = caja("Carretera", (ancho, largo, .08), (0, 0, -.02),
                mat=pbr("Asfalto", "#65686A", 160, .22 if mojada else .86))
    for x in (-.12, .12):
        caja("Línea amarilla", (.075, largo, .008), (x, 0, .025), "#F6CF36")
    for x in (-ancho/2+.14, ancho/2-.14):
        caja("Arcén blanco", (.09, largo, .008), (x, 0, .025), "#E8E6DC")
    return road


def hierba(loc=(5, 0, 0), tam=(4, 24), cantidad=12000, semilla=17, trigo=False):
    """Partículas de geometría explícitas: briznas curvas, deterministas, sin hair legacy.

    Un solo mesh por campo, tres tramos por brizna; compatible con Blender 5.
    Trigo añade espigas cruzadas. Evita miles de objetos y simulación temporal.
    """
    rng = random.Random(semilla)
    verts, faces = [], []
    for _ in range(cantidad):
        x, y = rng.uniform(-tam[0]/2, tam[0]/2), rng.uniform(-tam[1]/2, tam[1]/2)
        h = rng.uniform(.28, .78) if not trigo else rng.uniform(.75, 1.1)
        angle = rng.random()*math.tau
        dx, dy = math.cos(angle)*.025, math.sin(angle)*.025
        bend = rng.uniform(.05, .23)
        start = len(verts)
        for j in range(4):
            t, width = j/3, 1-j/3*.96
            for side in (-1, 1):
                verts.append((x+dx*side*width+bend*t*t, y+dy*side*width, h*t))
        faces.extend([(start+j*2, start+j*2+1, start+j*2+3, start+j*2+2) for j in range(3)])
        if trigo:
            for j in range(5):
                z = h-.15+j*.045
                a = len(verts)
                verts.extend([(x+bend-.06, y, z), (x+bend, y-.025, z+.07),
                              (x+bend+.06, y, z), (x+bend, y+.025, z+.07)])
                faces.append((a, a+1, a+2, a+3))
    mesh = bpy.data.meshes.new("Partículas vegetales")
    mesh.from_pydata(verts, [], faces)
    obj = bpy.data.objects.new("Trigo" if trigo else "Hierba densa", mesh)
    obj.location = loc
    bpy.context.collection.objects.link(obj)
    _mat(obj, pbr("Vegetación", "#C6A44A" if trigo else "#71A13C", 22, .88))
    return obj


def importar_modelo(path, loc=(0, 0, 0), escala=1):
    """GLB/glTF/FBX/OBJ/BLEND descargados; conserva materiales y jerarquía."""
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(path)
    before = set(bpy.data.objects)
    ext = path.suffix.lower()
    if ext in (".glb", ".gltf"):
        bpy.ops.import_scene.gltf(filepath=str(path))
    elif ext == ".fbx":
        bpy.ops.import_scene.fbx(filepath=str(path))
    elif ext == ".obj":
        bpy.ops.wm.obj_import(filepath=str(path))
    elif ext == ".blend":
        images_before = set(bpy.data.images)
        with bpy.data.libraries.load(str(path), link=False) as (src, dst):
            dst.objects = src.objects
        for obj in dst.objects:
            if obj:
                bpy.context.collection.objects.link(obj)
        for image in set(bpy.data.images)-images_before:
            if image.filepath.startswith("//"):
                image.filepath = str(path.parent/image.filepath[2:])
    else:
        raise ValueError(f"Modelo no compatible: {ext}")
    added = set(bpy.data.objects)-before
    root = vacio(path.stem)
    for obj in added:
        if obj.parent not in added:
            obj.parent = root
    root.location, root.scale = loc, (escala,)*3
    return root


def arbol(loc=(4, 0, 0), semilla=12, modelo=None):
    if modelo:
        return importar_modelo(modelo, loc)
    rng = random.Random(semilla)
    root = vacio("Árbol")
    before = set(bpy.data.objects)
    bark = pbr("Corteza", "#64523B", 18, .95)
    tronco = tubo("Tronco", [(0, 0, 0), (.1, 0, 2), (-.1, .1, 4.5), (.3, .1, 6)], .34, lados=16)
    _mat(tronco, bark)
    vertices, faces = [], []
    for k in range(18):
        a, h = rng.random()*math.tau, rng.uniform(3.8, 6.4)
        center = Vector((math.cos(a)*rng.uniform(1, 2.8), math.sin(a)*rng.uniform(1, 2.5), h))
        _mat(tubo("Rama", [(0, 0, h-1.7), center*.65, center], .07, lados=10), bark)
        for _ in range(150):
            p = center+Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-.5, .8)))
            angle, size = rng.random()*math.tau, rng.uniform(.055, .13)
            dx, dy = math.cos(angle)*size, math.sin(angle)*size
            i = len(vertices)
            vertices.extend([p+Vector((-dx, -dy, 0)), p+Vector((-dy*.5, dx*.5, size*.3)),
                             p+Vector((dx, dy, 0)), p+Vector((dy*.5, -dx*.5, -size*.3))])
            faces.append((i, i+1, i+2, i+3))
    mesh = bpy.data.meshes.new("Hojas")
    mesh.from_pydata(vertices, [], faces)
    leaves = bpy.data.objects.new("Copa de hojas", mesh)
    bpy.context.collection.objects.link(leaves)
    _mat(leaves, pbr("Hojas", "#4F792A", 6, .78))
    for obj in set(bpy.data.objects)-before:
        obj.parent = root
    root.location = loc
    return root


def iluminar(noche=False):
    fondo("#28334D" if noche else "#BCD5E8", .16 if noche else .6)
    base.luces(sol=.15 if noche else 2.5, relleno=.4 if noche else 1.1,
               color_sol="#B1C9FA" if noche else "#FFF3D9")


def coche(loc=(0, 0, 0), tipo="coche", color="#298BA1", modelo=None):
    if modelo:
        return importar_modelo(modelo, loc)
    if tipo not in ("coche", "policia", "remolque"):
        raise ValueError("tipo debe ser coche, policia o remolque")
    root = vacio(tipo)
    before = set(bpy.data.objects)
    paint = pbr("Pintura", "#ECEDE7" if tipo == "policia" else color, 6, .24, .65)
    caja("Carrocería", (1.9, 3.9, .65), (0, 0, .77), mat=paint)
    caja("Capó", (1.8, 1.15, .28), (0, -1.26, 1.13), mat=paint)
    # Cabina abierta: permite ver al conductor sin una caja opaca delante.
    caja("Techo", (1.78, 1.9, .12), (0, .1, 2.05), mat=paint)
    for x in (-.84, .84):
        for y in (-.8, .98):
            barra("Pilar", (x, y, 1.1), (x*.94, y*.94, 2.0), .065, "#D5DAD9", lados=16)
        caja("Puerta", (.10, 1.8, .52), (x, .15, 1.14), mat=paint)
        if tipo == "policia":
            caja("Franja policía", (.11, 2.8, .24), (x*1.07, .0, .92), "#175F4C")
    for x in (-.96, .96):
        for y in (-1.23, 1.23):
            wheel = base.cilindro("Neumático", .42, .22, (x, y, .45), "#202224", rot=(0, 90, 0), lados=48)
            for poly in wheel.data.polygons:
                poly.use_smooth = True
            base.cilindro("Llanta", .24, .235, (x, y, .45), "#949C9E", rot=(0, 90, 0), lados=32)
    interior_coche()
    for x in (-.65, .65):
        caja("Faro", (.38, .06, .20), (x, -1.97, 1.0), "#FFFAD9")
        light = bpy.data.lights.new("Haz de faro", "SPOT")
        light.energy, light.spot_size, light.spot_blend = 350, math.radians(48), .55
        obj = bpy.data.objects.new("Faro activo", light)
        bpy.context.collection.objects.link(obj)
        obj.location, obj.rotation_euler = (x, -2, 1), (math.radians(-82), 0, 0)
    if tipo == "policia":
        caja("Sirena", (1.3, .28, .14), (0, .1, 2.2), "#233C9B")
        caja("Luz roja", (.55, .29, .15), (-.35, .1, 2.2), "#E22D32")
    if tipo == "remolque":
        caja("Plataforma grúa", (2.0, 2.0, .18), (0, 2, .9), "#4D565E")
        barra("Brazo grúa", (0, 1.5, 1), (0, 2.6, 2.5), .12, "#D5A638", lados=16)
        tubo("Gancho", [(0, 2.6, 2.5), (0, 2.6, 1.3), (0, 2.8, 1.2), (0, 2.9, 1.4)], .035)
    for obj in set(bpy.data.objects)-before:
        if obj.parent is None:
            obj.parent = root
    root.location = loc
    return root


def interior_coche():
    caja("Salpicadero", (1.65, .35, .27), (0, -.65, 1.26), "#272F38")
    volante = base.toro("Volante", .28, .035, (-.43, -.35, 1.50), "#202328", rot=(70, 0, 0))
    for x in (-.43, .43):
        caja("Asiento", (.63, .65, .18), (x, .35, .80), "#49505B")
        caja("Respaldo", (.63, .15, .80), (x, .70, 1.18), "#49505B")
    for x in (-.52, -.32):
        esfera("Instrumento", (x, -.455, 1.36), (.09, .015, .09), "#D9E8CC")
    barra("Radio volante", (-.67, -.35, 1.50), (-.19, -.35, 1.50), .018, "#9CA4AB")
    return volante


def pueblo():
    for i, color in enumerate(("#D9C8A7", "#B8C4C0", "#DDAA86", "#C9BBA4")):
        x, y = -7, i*6-8
        caja("Fachada", (5, 5, 4.5), (x, y, 2.25), mat=pbr("Estuco", color, 25))
        for yy in (y-1.4, y+1.4):
            caja("Ventana", (.08, .9, 1.2), (x+2.52, yy, 2.7), "#304C62")
        caja("Cornisa", (5.3, 5.3, .22), (x, y, 4.6), "#77624C")


def taller():
    caja("Suelo taller", (12, 14, .15), (0, 0, -.1), mat=pbr("Hormigón", "#909391", 35))
    for x in (-6, 6):
        caja("Pared taller", (.2, 14, 5), (x, 0, 2.5), mat=pbr("Pared", "#A5AAA7", 20))
    caja("Fondo taller", (12, .2, 5), (0, 7, 2.5), "#9C9C97")
    for x in (-2, 2):
        caja("Elevador", (.25, .4, 3.5), (x, 0, 1.75), "#C63737")
    for x in (-3, 3):
        data = bpy.data.lights.new("Tubo taller", "AREA")
        data.energy, data.shape, data.size = 650, "RECTANGLE", 3
        obj = bpy.data.objects.new("Luz taller", data)
        bpy.context.collection.objects.link(obj)
        obj.location = (x, 0, 4.8)
    caja("Banco herramientas", (2, .8, 1), (3, 5, .5), "#B93535")
    for i in range(4):
        caja("Cajón", (1.8, .04, .15), (3, 4.58, .2+i*.2), "#DC5B45")


def cartel(texto_cartel, loc=(4, 0, 2.5), color="#225A3A", tam=.27):
    root = base.rotulo(texto_cartel, loc, tam=tam, fondo=color, fuente="Montserrat-700.ttf", brillo=.15)
    if "\n" in texto_cartel:
        # rotulo() base asume una línea; crece la placa con el texto multilínea.
        for child in root.children:
            if child.type == "MESH":
                child.scale.y = tam*(texto_cartel.count("\n")+1.5)
    poste = barra("Poste", (loc[0], loc[1]+.08, 0), (loc[0], loc[1]+.08, loc[2]), .055, "#AEB1AB", lados=16)
    # Gira con el cartel (suelto, al darle la vuelta quedaba delante del texto), pero colgado de un eje propio: como hijo
    # directo contaría como parte del cartel y los subtítulos lo esquivarían.
    eje = vacio("Eje poste", loc)
    base.emparentar(eje, root); base.emparentar(poste, eje)
    return root


def contador(dias=0, loc=(4, 0, 2), texto_contador="DÍAS SEGUIDOS", total=7):
    if not 0 <= dias <= total:
        raise ValueError(f"El contador va de 0 a {total}")
    return cartel(f"{texto_contador}\n{dias}/{total}", loc, "#393D3E", .28)


def velocidad(kmh=25, loc=(3.7, 2, 2.5)):
    return cartel(f"MÁXIMA\n{kmh}", loc, "#333A3F", .32)


def flecha_bombillas(loc=(3.8, 0, 2.0), texto_flecha="MIRA\nAQUÍ"):
    root = vacio("Flecha curva")
    before = set(bpy.data.objects)
    pts = [(math.cos(a)*1.2, 0, math.sin(a)*1.2) for a in [i*math.pi*1.6/48 for i in range(49)]]
    tubo("Flecha roja", pts, .10, "#CB2833", brillo=.5, lados=12)
    end = Vector(pts[-1])
    tangent = (end-Vector(pts[-2])).normalized()
    normal = Vector((-tangent.z, 0, tangent.x))
    for side in (-1, 1):
        tubo("Punta flecha", [end-tangent*.45+normal*.38*side, end], .10, "#CB2833", brillo=.5)
    for p in pts[::2]:
        esfera("Bombilla", (p[0], -.10, p[2]), (.046,)*3, mat=base.material("#FFF3B5", brillo=4))
    cartel(texto_flecha, (0, -.03, .12), "#AD2932", .20)
    for obj in set(bpy.data.objects)-before:
        if obj.parent is None:
            obj.parent = root
    root.location = loc
    return root


def grietas(loc=(0, 0, .035), semilla=3):
    rng = random.Random(semilla)
    for k in range(8):
        a = k*math.tau/8
        pts = [(loc[0]+math.cos(a)*i*.35+rng.uniform(-.12, .12),
                loc[1]+math.sin(a)*i*.35+rng.uniform(-.12, .12), loc[2]) for i in range(7)]
        tubo("Grieta asfalto", pts, .018, "#17191C")


def efecto(tipo, loc=(0, 0, 1), cantidad=24, semilla=7):
    """Billetes, humo, impacto, lluvia y zoom radial; claves deterministas."""
    if tipo not in ("billetes", "humo", "impacto", "lluvia", "radial"):
        raise ValueError(f"Efecto desconocido: {tipo}")
    rng = random.Random(semilla)
    root = vacio(tipo, loc)
    for i in range(cantidad):
        a = rng.random()*math.tau
        if tipo == "humo":
            obj = esfera("Humo", (0, 0, 0), (.15,)*3, "#7C8288")
            start, end = (rng.uniform(-.2, .2), 0, i*.07), (rng.uniform(-.6, .6), .1, 1.5+i*.07)
            clave(obj, "scale", (.10,)*3, 0)
            clave(obj, "scale", (.35,)*3, 1)
        elif tipo == "billetes":
            obj = caja("Billete", (.28, .012, .13), (0, 0, 0), "#86B677")
            label = texto("$", (0, -.009, 0), tam=.09, color="#244D35")
            label.parent = obj
            start = (math.cos(a)*.3, math.sin(a)*.3, .4)
            end = (math.cos(a)*1.8, math.sin(a)*1.8, 1.8)
            clave(obj, "rotation_euler", (0, 0, a), 0)
            clave(obj, "rotation_euler", (2, 4, a+2), 1)
        elif tipo == "lluvia":
            start = (rng.uniform(-8, 8), rng.uniform(-10, 10), rng.uniform(2, 9))
            end = (start[0]-.5, start[1], start[2]-6)
            obj = barra("Gota", (0, 0, 0), (.03, 0, .20), .006, "#C8D9E4", lados=4)
        else:
            radius = 1.5 if tipo == "radial" else .35
            obj = barra("Rayo", (math.cos(a)*radius, 0, math.sin(a)*radius),
                        (math.cos(a)*radius*2, 0, math.sin(a)*radius*2), .014,
                        "#8BE2FF" if tipo == "radial" else "#FFE88E", lados=6, brillo=3)
            start = tuple(obj.location)
            end = (start[0]+math.cos(a)*.3, start[1], start[2]+math.sin(a)*.3)
            visible(obj, .1, .9)
        obj.parent = root
        clave(obj, "location", start, 0, "LINEAR")
        clave(obj, "location", end, 1, "LINEAR")
    return root


def camara(tipo="dolly", objetivo=(0, 0, 1.4), distancia=6, lente=45, sujeto=None):
    """Dolly, órbita, seguimiento, POV, cenital y primerísimo plano (cara)."""
    target = Vector(objetivo)
    if tipo == "pov":
        cam = base.camara((-.43, .2, 1.65), (-.43, -8, 1.6), 24)
        if sujeto:
            cam.parent = sujeto
        return cam
    if tipo == "cenital":
        return base.camara_libre(target+Vector((0, 0, distancia)),
                                 target+Vector((0, .3, distancia*.96)), lente=lente)
    if tipo == "cara":
        distancia, lente = 2.4, 65
    if tipo == "orbita":
        cam = bpy.context.scene.camera
        for i in range(9):
            a = -.18+i*.045
            base.camara(target+Vector((math.sin(a)*distancia, -math.cos(a)*distancia, .3)), target, lente, u=i/8)
        base._set_interp(cam, "LINEAR")
        return cam
    if tipo not in ("dolly", "cara", "seguimiento"):
        raise ValueError(f"Cámara desconocida: {tipo}")
    cam = base.mover_camara(target+Vector((.25, -distancia, .25)),
                           target+Vector((.15, -distancia*.94, .25)), mira=target, lente=lente, interp="LINEAR")
    if tipo == "seguimiento" and sujeto:
        cam.parent = sujeto
    return cam
