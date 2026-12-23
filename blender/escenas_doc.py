"""Escenas 3D del documental (W23a). Perspectiva + DOF, luz de ventana, muebles CC0 de Poly Haven.
Cada escena es una función sin argumentos obligatorios; `construir(nombre)` la llama.
DOC_CLAY=1 deja muebles y paredes en gris y las figuras con su color semántico."""
import math
import bpy
from mathutils import Vector
import kit_doc as K
from kit_doc import base, prop, figura, CORAL, AZUL, WHITE, CLAY, luz_area, camara_persp

GRIS = '#BDBFC1'
NARANJA = '#E0793B'


def c(col):  # color de mueble/estructura: gris en clay
    return GRIS if CLAY else col


def madera(obj, c1, c2, escala=14.0, rug=.5):
    """Veta de madera procedural (ondas) en un objeto."""
    if CLAY:
        return
    m = bpy.data.materials.new('Madera'); m.use_nodes = True
    n, l = m.node_tree.nodes, m.node_tree.links
    b = n.get('Principled BSDF'); b.inputs['Roughness'].default_value = rug
    tc, wv, rp = n.new('ShaderNodeTexCoord'), n.new('ShaderNodeTexWave'), n.new('ShaderNodeValToRGB')
    wv.wave_type = 'BANDS'; wv.inputs['Scale'].default_value = escala
    wv.inputs['Distortion'].default_value = 6.0; wv.inputs['Detail'].default_value = 3
    rp.color_ramp.elements[0].color = base.hexa(c1); rp.color_ramp.elements[1].color = base.hexa(c2)
    l.new(tc.outputs['Object'], wv.inputs['Vector']); l.new(wv.outputs['Color'], rp.inputs['Fac'])
    l.new(rp.outputs['Color'], b.inputs['Base Color'])
    obj.data.materials.clear(); obj.data.materials.append(m)


def mantel(loc, tam, c1='#6A4B2C', c2='#D8C79F', n=22):
    n = 9.0; c1 = '#8A6644'   # v4: cuadros de ~18 cm en coordenadas de mundo (no se estiran con la escala del objeto)
    o = base.caja('Mantel', (tam[0], tam[1], tam[2] if len(tam) > 2 else .02), loc, GRIS if CLAY else c2)
    if CLAY:
        return o
    m = bpy.data.materials.new('Mantel'); m.use_nodes = True
    nd, l = m.node_tree.nodes, m.node_tree.links
    ch, tc = nd.new('ShaderNodeTexChecker'), nd.new('ShaderNodeTexCoord')
    ch.inputs['Scale'].default_value = n; ch.inputs['Color1'].default_value = base.hexa(c1); ch.inputs['Color2'].default_value = base.hexa(c2)
    gp = nd.new('ShaderNodeNewGeometry'); l.new(gp.outputs['Position'], ch.inputs['Vector']); l.new(ch.outputs['Color'], nd.get('Principled BSDF').inputs['Base Color'])
    nd.get('Principled BSDF').inputs['Roughness'].default_value = .9
    tc.name = 'TC_mantel'
    o.data.materials.clear(); o.data.materials.append(m)
    return o


def cuarto(pared, suelo, suelo2, ancho=11.0, fondo_y=3.2, alto=3.0, ventana=(-3.4, -1.2, .85, 2.35),
           luz='#FFC27A', energia=2600, cielo='#FFE2B8', rodapie=None):
    """Cuarto abierto por delante y por arriba. Ventana en la pared del fondo."""
    x0, x1, z0, z1 = ventana
    w = ancho / 2
    base.piso(c(suelo), tam=40, z=0)
    madera(bpy.context.object, suelo, suelo2, escala=9.0, rug=.6)
    y = fondo_y
    p = c(pared)
    base.caja('Pared_a', (x0 + w, .2, alto), ((x0 - w) / 2, y, alto / 2), p)
    base.caja('Pared_b', (w - x1, .2, alto), ((x1 + w) / 2, y, alto / 2), p)
    base.caja('Pared_c', (x1 - x0, .2, z0), ((x0 + x1) / 2, y, z0 / 2), p)
    base.caja('Pared_d', (x1 - x0, .2, alto - z1), ((x0 + x1) / 2, y, (z1 + alto) / 2), p)
    base.caja('Pared_izq', (.2, y + 4, alto), (-w, y / 2 - 2, alto / 2), p)
    base.caja('Pared_der', (.2, y + 4, alto), (w, y / 2 - 2, alto / 2), p)
    # marco y cristal luminoso (el cielo que se ve por la ventana)
    mc = c('#F2EEE6')
    for a, b, d, e in [(x0, x1, z0, .06), (x0, x1, z1, .06)]:
        base.caja('Marco_h', (b - a, .12, .06), ((a + b) / 2, y - .1, d), mc)
    for xx in (x0, x1, (x0 + x1) / 2):
        base.caja('Marco_v', (.06, .12, z1 - z0), (xx, y - .1, (z0 + z1) / 2), mc)
    base.caja('Alfeizar', (x1 - x0 + .3, .3, .05), ((x0 + x1) / 2, y - .12, z0 - .02), mc)
    cielo_o = base.caja('Cielo_ventana', (x1 - x0, .02, z1 - z0), ((x0 + x1) / 2, y + .08, (z0 + z1) / 2), cielo, brillo=1.5)
    # luz de ventana: área grande entrando en diagonal + rebote cálido
    luz_area('Ventana', ((x0 + x1) / 2, y - .5, (z0 + z1) / 2), (1.2, -.5, .5), energia, 2.4, luz, tam_y=1.6)
    luz_area('Relleno', (3.5, -3.5, 2.6), (0, .5, .8), energia * .34, 6, '#FFFFFF' if CLAY else '#F4EADB')
    luz_area('Relleno2', (-4.0, -3.0, 2.2), (0, .8, .9), energia * .18, 6, '#FFFFFF' if CLAY else '#EDEEF0')
    K._mundo('#B9B2A8' if not CLAY else '#C8C8C8', .85)
    if rodapie:
        base.caja('Rodapie', (ancho, .05, .12), (0, y - .12, .06), c(rodapie))


def caja_mundo(raiz):
    from mathutils import Vector
    bpy.context.view_layer.update()
    pts = []
    def rec(o):
        if o.type == 'MESH':
            pts.extend(o.matrix_world @ Vector(cc) for cc in o.bound_box)
        for ch in o.children:
            rec(ch)
    rec(raiz)
    return (min(p.x for p in pts), max(p.x for p in pts), min(p.y for p in pts), max(p.y for p in pts), max(p.z for p in pts))


def mesa_con_sillas(cx=0.0, cy=0.0, largo=3.4, muebles=True):
    t = prop('WoodenTable_01', (cx, cy, 0), 0, alto=.78, color=GRIS if CLAY else None, nombre='Mesa')
    t.scale = (t.scale[0] * 1.3, t.scale[1], t.scale[2])
    return t


def silla(x, y, rot, color=None):
    return prop('painted_wooden_chair_01', (x, y, 0), rot, alto=.95, color=GRIS if CLAY else color, nombre='Silla')


def comensales(n_atras, n_frente, caja, era='60'):
    """Figuras sentadas alrededor de la mesa (caja = bbox de la mesa). Mismo encuadre en ambos comedores."""
    x0, x1, y0, y1, _ = caja
    figs = []
    if K.GLB_ACTIVO:
        return comensales_glb(n_atras, n_frente, caja, era)
    xs_back = {4: [-1.2, -.4, .4, 1.2], 3: [-1.0, 0.0, 1.0]}[n_atras]
    for i, x in enumerate(xs_back):
        silla(x, y1 + .22, 0)
        figs.append(figura('come', (x, y1 + .40, 0), 0, WHITE, nombre=f'Comensal_atras{i}'))
    for i, x in enumerate([-.8, .8][:n_frente] if n_frente == 2 else [.4]):
        silla(x, y0 - .22, 180)
        figs.append(figura('come', (x, y0 - .40, 0), 180, WHITE, nombre=f'Comensal_frente{i}'))
    for i, sg in enumerate((-1, 1)):
        silla(sg * (x1 + .22), 0, 90 * sg + 0)
        figs.append(figura('gesto' if i == 0 else 'come', (sg * (x1 + .40), 0, 0), -90 * sg, WHITE, nombre=f'Comensal_ext{i}'))
    return figs


def comensales_glb(n_atras, n_frente, caja, era):
    """Figuras GLB sentadas (traen su silla). Ajustes de hueco medidos en stills de prueba."""
    x0, x1, y0, y1, _ = caja
    F = []
    if era == '60':
        back = ['sen_nina', 'sen_nino', 'sen_nina', 'sen_nino']; front = ['sen_nino', 'sen_nina']; ends = ['sen_mujer', 'sen_hombre']
    else:
        back = ['sen_hombre', 'sen_mujer', 'sen_nina']; front = ['sen_nino']; ends = ['sen_abuela', 'sen_abuelo']
    xs_back = {4: [-1.2, -.4, .4, 1.2], 3: [-1.0, 0.0, 1.0]}[n_atras]
    for i, x in enumerate(xs_back):
        F.append(K.humano(back[i], (x, y1 + HG, 0), 0, WHITE, 1.0, f'Comensal_atras{i}'))
    for i, x in enumerate(([-.8, .8][:n_frente] if n_frente == 2 else [.4]) if n_frente else []):
        F.append(K.humano(front[i], (x, y0 - HG, 0), 180, WHITE, 1.0, f'Comensal_frente{i}'))
    F.append(K.humano(ends[0], (-(x1 + HG), 0, 0), 90, WHITE, 1.0, 'Comensal_ext0'))
    F.append(K.humano(ends[1], ((x1 + HG), 0, 0), -90, WHITE, 1.0, 'Comensal_ext1'))
    return F


HG = .45   # distancia del centro de la figura (con silla) al borde de la mesa


def comedor(era='60', rojos_abuelos=False):
    pas = era == '60'
    cuarto(pared='#8C7A5C' if pas else '#9AA0A6', suelo='#5B4030' if pas else '#74777A', suelo2='#6A4A36' if pas else '#7D8083',
           luz='#FFE6C8' if pas else '#E4EBF3', energia=900 if pas else 900,
           cielo='#FFF0D6' if pas else '#EEF3F8', rodapie='#5A4128' if pas else '#6E7174')
    mesa = mesa_con_sillas(0, 0, 3.5)
    x0, x1, y0, y1, ztop = caja_mundo(mesa)
    print('MESA', x0, x1, y0, y1, ztop)
    if pas:
        mantel(((x0 + x1) / 2, (y0 + y1) / 2, ztop + .012), (x1 - x0 + .05, y1 - y0 + .05))
        # el mantel cae por los cuatro lados (v1)
        cx_, cy_ = (x0 + x1) / 2, (y0 + y1) / 2
        for nm, tam, loc in (('Mantel_f', (x1 - x0 + .05, .015, .34), (cx_, y0 - .025, ztop - .16)), ('Mantel_t', (x1 - x0 + .05, .015, .34), (cx_, y1 + .025, ztop - .16)),
                             ('Mantel_i', (.015, y1 - y0 + .05, .34), (x0 - .025, cy_, ztop - .16)), ('Mantel_d', (.015, y1 - y0 + .05, .34), (x1 + .025, cy_, ztop - .16))):
            mantel(loc, tam, n=26)
        prop('pot_enamel_01', (-.3, 0, ztop), 0, alto=.22, color=GRIS if CLAY else '#C5412F', nombre='Olla')
        prop('wooden_bowl_01', (.55, .05, ztop), 0, alto=.12, color=GRIS if CLAY else None, nombre='Frutero')
        prop('food_apple_01', (.55, .05, ztop + .1), 0, alto=.08, color=GRIS if CLAY else '#C93B2B', nombre='Manzana')
        prop('jug_01', (1.1, -.12, ztop), 0, alto=.30, color=GRIS if CLAY else None, nombre='Jarra')
        prop('GothicCabinet_01', (2.55, 2.75, 0), 180, alto=2.1, largo=1.5, color=GRIS if CLAY else '#3A2415', nombre='Aparador')
        prop('fancy_picture_frame_01', (.4, 3.05, 1.65), 180, alto=.8, color=GRIS if CLAY else None, nombre='Cuadro')
        if not CLAY:   # lienzo pintado (paisaje) dentro del marco
            base.caja('Lienzo_cielo', (.78, .012, .62), (.4, 3.0, 2.05), '#B7C9D3')
            base.caja('Lienzo_monte', (.78, .014, .26), (.4, 2.99, 1.88), '#7F8E6C')
            base.caja('Lienzo_sol', (.12, .016, .12), (.62, 2.98, 2.22), '#F2D9A0')
        prop('modern_ceiling_lamp_01', (0, 0, 2.35), 0, alto=.5, color=GRIS if CLAY else '#E9E2CF', nombre='Lampara')
    else:
        prop('wooden_bowl_01', (.0, 0, ztop), 0, alto=.10, color=GRIS if CLAY else None, nombre='Frutero')
        prop('ceramic_vase_04', (.8, .05, ztop), 0, alto=.32, color=GRIS if CLAY else '#EDEDED', nombre='Jarron')
        for x in (-1.0, 1.4):
            prop('carved_wooden_plate', (x, 0.25, ztop), 0, alto=.03, largo=.26, color=GRIS if CLAY else '#F0F0F0', nombre='Plato')
        prop('modern_wooden_cabinet', (2.55, 2.85, 0), 180, alto=.85, largo=1.7, color=GRIS if CLAY else None, nombre='Aparador_bajo')
        prop('hanging_picture_frame_01', (.4, 3.05, 1.65), 180, alto=.7, color=GRIS if CLAY else None, nombre='Foto')
        if not CLAY:
            base.caja('Foto_img', (.34, .012, .55), (.4, 3.0, 2.0), '#C8CDD2')
            base.caja('Foto_img2', (.34, .014, .22), (.4, 2.99, 1.85), '#8C9BA6')
        prop('modern_ceiling_lamp_01', (0, 0, 2.35), 0, alto=.5, color=GRIS if CLAY else '#D8D8D8', nombre='Lampara')
    # v4: atrezo sobre la mesa (platos, vasos, pan) como en la referencia
    for i, x in enumerate((-1.2, -.4, .4, 1.2)):
        prop('carved_wooden_plate', (x, y1 - .28, ztop), 0, alto=.03, largo=.30, color=GRIS if CLAY else ('#F2EEE4' if pas else '#F4F4F4'), nombre=f'Plato_t{i}')
    for i, x in enumerate((-2.0, 2.0)):
        prop('carved_wooden_plate', (x, 0, ztop), 0, alto=.03, largo=.30, color=GRIS if CLAY else ('#F2EEE4' if pas else '#F4F4F4'), nombre=f'Plato_e{i}')
    for i, x in enumerate((-.9, 0.0, .9)):
        base.cilindro(f'Vaso{i}', .035, .10, (x, y1 - .5, ztop + .05), '#DCE8EC' if not CLAY else GRIS, lados=14)
    base.caja('Pan', (.30, .13, .08), (.0 if pas else -.5, -.18, ztop + .04), '#C99B5B' if not CLAY else GRIS)
    n_atras, n_frente = (4, 0) if pas else (3, 0)
    figs = comensales(n_atras, n_frente, (x0, x1, y0, y1, ztop), era)
    if not pas:   # los 2 abuelos en rojo (extremos)
        figs[-1].color = base.hexa(CORAL); figs[-2].color = base.hexa(CORAL)
    if era == '60':
        camara_persp((-.7, -3.8, 1.42), (.1, .8, .98), 25, hasta=(-.2, -3.65, 1.4), mira_final=(.2, .8, .98), foco=(0, .8, .98), fstop=5.0)
    else:
        camara_persp((-.7, -3.8, 1.44), (.1, .8, .98), 25, hasta=(-.2, -3.65, 1.42), mira_final=(.2, .8, .98), foco=(0, .8, .98), fstop=5.0)
    K.vida(figs, 'comer')


def maternidad():
    """Sala blanca y luminosa: dos filas de moisés sobre carros, ventana grande a la izquierda, mecedora, planta y reloj."""
    cuarto('#F1EEE8', '#E9E4DA', '#EFEBE2', luz='#FFF1DA', energia=150, cielo='#FFFFFF', ventana=(-4.4, -1.4, .8, 2.45), alto=3.2)
    for fila, y in enumerate((.3, 1.6, 2.5)):
        for i in range(3):
            cuna(-1.6 + i * 1.7, y)
    prop('Rockingchair_01', (-3.3, -.3, 0), 35, alto=1.0, color=GRIS if CLAY else '#F2F2F0', nombre='Mecedora')
    prop('potted_plant_01', (-3.7, 1.2, 0), 0, alto=1.2, color=None, nombre='Planta')
    prop('wall_clock', (1.6, 3.06, 2.5), 180, alto=.45, color=GRIS if CLAY else '#F0F0F0', nombre='Reloj')
    prop('Shelf_01', (4.0, 2.7, 0), 180, alto=.95, largo=1.6, color=GRIS if CLAY else '#F0EEE8', nombre='Estante')
    luz_area('Cenital', (0, 0, 3.4), (0, 1.5, 0), 40, 7, '#FFFFFF')
    camara_persp((-2.4, -1.9, 2.5), (-.4, 1.3, .4), 29, hasta=(.4, -1.7, 2.5), mira_final=(.8, 1.3, .4), foco=(0, 1.3, .4), fstop=4.0)


def cuna(x, y):
    """Moisés acrílico transparente sobre carro blanco con ruedas + bebé envuelto."""
    blanco = c('#F4F4F2')
    base.caja('Carro_base', (1.0, .55, .05), (x, y, .22), blanco)
    for dx in (-.42, .42):
        for dy in (-.2, .2):
            base.barra('Carro_pata', (x + dx, y + dy, .06), (x + dx, y + dy, .22), .02, '#9AA0A4' if not CLAY else GRIS, lados=10)
            base.cilindro('Rueda', .05, .03, (x + dx, y + dy, .05), '#555B60' if not CLAY else GRIS, rot=(0, 90, 0), lados=12)
    base.caja('Colchon', (.9, .46, .05), (x, y, .28), blanco)
    for sx in (-1, 1):
        base.caja('Moises_lado', (.02, .5, .22), (x + sx * .47, y, .40), '#DCE6EA', alfa=.30)
    for sy in (-1, 1):
        base.caja('Moises_lado', (.96, .02, .22), (x, y + sy * .25, .40), '#DCE6EA', alfa=.30)
    K.bebe_envuelto((x, y, .30), 90 if False else 0, '#F2E8DC')


NINOS = []


def dividida():
    """Plano 11: a la izquierda el salón de Japón nítido (dos abuelos con camiseta roja); a la derecha, lejos y fuera de foco,
    niños de Níger saltando en un espacio claro. El desenfoque es profundidad de campo real; el cartel y la tarjeta van en overlay."""
    base.piso(c('#E4E3E0'), tam=120)
    K._mundo('#E9ECEF', 1.1)
    base.caja('Fondo_J', (6.2, .2, 4), (-3.2, 2.7, 2.0), c('#F0EDE6'))
    base.caja('Lat_J', (.2, 5.4, 4), (-6.3, .0, 2.0), c('#EAE6DD'))
    base.caja('Zocalo_J', (6.2, .06, .22), (-3.2, 2.58, .11), c('#FFFFFF'))
    base.caja('Suelo_J', (6.2, 5.4, .02), (-3.2, 0, .01), c('#DDD3C2'))
    prop('Sofa_01', (-3.0, 2.0, 0), 180, alto=.95, largo=2.6, color=GRIS if CLAY else None, nombre='Sofa_J')
    if K.GLB_ACTIVO:
        K.humano('sen_abuela', (-3.6, 1.25, 0), 0, CORAL, 1.12, 'Abuela'); K.humano('sen_abuelo', (-2.4, 1.25, 0), 0, CORAL, 1.12, 'Abuelo')
    else:
        figura('sentado', (-3.6, 1.3, 0), 0, CORAL, escala=1.1, nombre='Abuela'); figura('sentado', (-2.4, 1.3, 0), 0, CORAL, escala=1.1, nombre='Abuelo')
    prop('fancy_picture_frame_01', (-3.0, 2.55, 1.95), 180, alto=.8, color=GRIS if CLAY else None, nombre='Cuadro_J')
    prop('potted_plant_02', (-5.5, 1.9, 0), 0, alto=1.3, nombre='Planta')
    prop('mid_century_lounge_chair', (-.9, 1.6, 0), 200, alto=.95, color=GRIS if CLAY else None, nombre='Sillon_J')
    prop('side_table_01', (-4.9, 1.6, 0), 0, alto=.5, color=GRIS if CLAY else None, nombre='Mesita_J')
    prop('ornate_mirror_01', (-5.9, 1.0, 1.5), 90, alto=1.0, color=GRIS if CLAY else None, nombre='Espejo_J')
    base.caja('Alfombra_J', (3.6, 2.2, .015), (-3.0, 1.3, .02), '#D9CDB6' if not CLAY else '#D0D0D0')
    NINOS.clear()
    pos = [(.9, 2.4, 'salta', 20), (2.0, 3.0, 'salta', -25), (2.9, 2.2, 'celebra', 160), (1.4, 3.8, 'saluda', 10), (2.6, 4.2, 'salta', 200),
           (3.6, 3.3, 'salta', 90), (.3, 3.4, 'salta', 120)]
    for i, (x, y, p, r) in enumerate(pos):
        NINOS.append(figura(p, (x, y, 0), r, AZUL, escala=.85 if i % 2 == 0 else 1.0, nombre=f'Nino_{i}', variante='pie_nino' if K.GLB_ACTIVO else None))
    luz_area('Sol_J', (-3.5, -4, 4.8), (-3.0, 1, .8), 220, 6, '#FFF1DE')
    luz_area('Sol_N', (3.5, -2, 5.5), (3.5, 4, .8), 300, 6, '#EEF3FA')
    luz_area('Amb', (0, -6, 4), (0, 2, 1), 100, 10, '#FFFFFF')
    camara_persp((-1.6, -5.2, 1.5), (-1.2, 1.5, 1.05), 27, hasta=(-1.2, -4.8, 1.5), mira_final=(-0.8, 1.5, 1.05), foco=(-3.0, 1.3, 1.0), fstop=.10)
    K.vida(NINOS, 'saltar')


def vida():
    """Línea de vida (plano 12): escritorio con lámpara naranja, plantas, pizarra, alfombra redonda gris azulada y una línea
    azul de tiempo en el suelo, sobre suelo blanco brillante. Cámara cercana y alta que se desplaza lateralmente."""
    base.piso(c('#ECEEF0'), tam=80); K._mundo('#EEF0F2', 1.0)
    z = .0
    base.cilindro('Alfombra', 2.6, .03, (0, .7, .015), c('#B8C3CF'), lados=96)
    base.cilindro('Disco_madera', 2.2, .05, (-6.0, .6, .025), c('#C9A06A'), lados=96)
    base.cilindro('Disco_crema', 2.0, .05, (6.0, .6, .025), c('#E0D6C3'), lados=96)
    base.caja('Linea_tiempo', (30, .09, .01), (0, -2.1, .012), '#3F6FA6')
    prop('metal_office_desk', (0, .6, z), 180, alto=.78, largo=1.9, color=GRIS if CLAY else '#7D858C', nombre='Escritorio')
    prop('classic_laptop', (0, .6, z + .78), 180, alto=.25, color=GRIS if CLAY else None, nombre='Laptop')
    prop('desk_lamp_arm_01', (.65, .75, z + .78), 200, alto=.55, color=GRIS if CLAY else '#E8742A', nombre='Lampara')
    figura('tipea', (0, -.3, z), 0, WHITE, nombre='Adulto')
    # Línea de vida: del niño al anciano a lo largo de la línea de tiempo (de 46 a 73 años de esperanza de vida).
    base.texto('46 años', (-6.0, -1.3, .02), tam=.8, color='#2A2E32', rot=(0, 0, 0), fuente='DM-Sans-700.ttf')
    base.texto('73 años', (6.0, -1.3, .02), tam=.8, color='#2A2E32', rot=(0, 0, 0), fuente='DM-Sans-700.ttf')
    figura('pie', (-2.2, -2.1, z), 180, AZUL, escala=.5, nombre='Vida_nino')
    figura('saluda', (-1.0, -2.1, z), 180, AZUL, escala=.8, nombre='Vida_joven')
    figura('pie', (1.2, -2.1, z), 180, WHITE, escala=1.0, nombre='Vida_adulto')
    figura('sentado', (6.0, .6, z + .05), 200, CORAL, escala=1.0, nombre='Vida_abuelo')
    prop('potted_plant_01', (-1.9, 1.3, z), 0, alto=1.15, nombre='Planta_a')
    prop('potted_plant_02', (2.6, 1.0, z), 0, alto=1.1, nombre='Planta_b')
    prop('standing_chalkboard_01', (-3.6, .9, z), 160, alto=1.6, color=GRIS if CLAY else None, nombre='Pizarra')
    prop('Rockingchair_01', (6.0, .6, z + .05), 200, alto=1.0, color=GRIS if CLAY else '#EDEBE6', nombre='Mecedora')
    prop('planter_pot_clay', (-6.0, .9, z + .05), 0, alto=.5, nombre='Maceta')
    luz_area('Sol', (-4, -7, 6), (0, .6, .5), 380, 8, '#FFF3E2')
    luz_area('Amb', (3, -6, 4), (0, .6, .8), 200, 9, '#EAF0FF')
    camara_persp((-3.4, -4.6, 2.2), (-.7, .8, .65), 33, hasta=(-.2, -4.9, 2.1), mira_final=(-.2, .8, .65), foco=(0, .6, .7), fstop=3.2)


def multitud(n=100, rojo=0, azul=0, filas=10, esp=.95):
    base.piso(c('#D8DADC'), tam=300); K._mundo('#E4E6E8', .9)
    root = base.vacio('Multitud'); root.rotation_euler[2] = math.radians(35); root.location = (-2.0, 2.0, 0)
    cols = int(math.ceil(n / filas))
    for i in range(n):
        col = CORAL if i < rojo else AZUL if i < rojo + azul else '#E4E4E2'
        figura('pie', ((i % cols - (cols - 1) / 2) * esp, (i // cols - (filas - 1) / 2) * esp, 0), 180, col, padre=root,
               nombre=f'P{i:03d}')
    luz_area('Sol', (-10, -14, 22), (0, 0, 0), 9000, 14, '#FFFFFF')
    cam = bpy.context.scene.camera
    cam.location = (14, -14, 14.5)
    cam.rotation_euler = (math.radians(58), 0, math.radians(45))
    cam.data.type = 'ORTHO'; cam.data.ortho_scale = 21; cam.data.dof.use_dof = False; cam.data.clip_end = 400
    K.ortho_mover(cam, (14, -14, 14.5), (12.5, -13, 13.4), 21, 17.5)
    K.vida(list(root.children), 'multitud')


NOMBRES = ('Ana Luis Carmen Pedro Sofía Diego Marta Jorge Lucía Mateo Elena Pablo Laura Andrés Julia Hugo Irene Óscar Paula Iván Rosa Raúl Nuria Sergio Clara '
           'Tomás Alba Marcos Inés Daniel Eva Adrián Silvia Rubén Beatriz Víctor Pilar Álvaro Noa Bruno Lola Emilio Mónica Joaquín Aitana Gael '
           'Camila Nicolás Valeria Santiago Daniela Emma Lucas Mía Leo Zoe Liam Ava Noah Olivia Ethan Mason Isabel James Grace Carlos Fátima').split()


def encuesta():
    """Encuesta (v2): bloques en diagonal, vista alta de 3/4, un nombre flotando sobre cada figura y la pregunta en el suelo.
    1 figura ≈ 8 encuestados (2.012 adultos): 56 % rojo, 38 % azul, 6 % gris. Los nombres son ficticios."""
    import random
    rnd = random.Random(7)
    base.piso(c('#E1E3E5'), tam=300); K._mundo('#E6E8EA', 1.0)
    root = base.vacio('Encuesta'); root.rotation_euler[2] = math.radians(-35)
    caras = []
    sp = .62
    bloques = [(376, CORAL, 28, -13.0, -6.0), (255, AZUL, 20, 6.0, 2.6), (40, '#D6D6D4', 8, 14.5, 11.5)]
    for n, col, cols, x0, y0 in bloques:
        for i in range(n):
            px, py = x0 + (i % cols) * sp, y0 + (i // cols) * sp
            o = figura('pie', (px, py, 0), 180, col, escala=.60, padre=root, nombre=f'E{len(caras):03d}')
            caras.append(o)
            t = base.texto(rnd.choice(NOMBRES), (px, py - .02, 1.30), tam=.26, color='#2E3338', rot=(58, 0, 35), fuente='DM-Sans-700.ttf')
            t.parent = root
    for txt, loc, col, tam, rz in (('56 %', (1.5, -9.6, .02), CORAL, 2.2, 0), ('No', (-13.8, -7.3, .02), CORAL, .7, 0),
                                   ('Sí', (5.2, 1.6, .02), AZUL, .7, 0), ('Sin respuesta', (13.5, 10.3, .02), '#8A9096', .6, 0)):
        t = base.texto(txt, loc, tam=tam, color=col, rot=(0, 0, rz), fuente='DM-Sans-700.ttf'); t.parent = root
    q = base.texto('¿Te gustaría recibir tratamientos médicos', (-12.0, -10.6, .02), tam=.85, color='#3B4045', rot=(0, 0, 0), fuente='DM-Sans-400.ttf'); q.parent = root
    q2 = base.texto('que te permitan vivir al menos 120 años?', (-12.0, -11.9, .02), tam=.85, color='#3B4045', rot=(0, 0, 0), fuente='DM-Sans-400.ttf'); q2.parent = root
    luz_area('Sol', (-8, -16, 24), (0, 4, 0), 5200, 16)
    luz_area('Relleno', (12, -6, 14), (0, 4, 0), 1500, 14)
    cam = bpy.context.scene.camera
    cam.data.type = 'PERSP'; cam.data.lens = 40; cam.data.dof.use_dof = False; cam.data.clip_end = 400
    K.persp_mover(cam, (5, -23, 26), (2.5, 0, 0), (2, -19, 22), (2, -.5, 0))
    K.vida(caras, 'multitud')


def escala():
    """Plano 14 (v3): isométrico, un figurín por país sobre un eje de esperanza de vida dibujado en el suelo, el nombre de cada
    país tendido sobre el suelo y el título gigante en diagonal. Datos reales: recursos/datos_reales_ejemplo.json."""
    import json, random
    from pathlib import Path
    base.piso(c('#E3E5E7'), tam=400); K._mundo('#E8EAEC', 1.0)
    import os
    D = json.loads(Path(os.environ.get('DOC_DATOS_REALES') or Path(__file__).resolve().parent.parent / 'recursos/datos_reales_ejemplo.json').read_text(encoding='utf-8'))
    items = sorted([p for p in D['paises'] if p.get('vida')], key=lambda p: p['vida'])
    root = base.vacio('Escala'); root.rotation_euler[2] = math.radians(14)
    L = 46.0; lo, hi = 50, 90
    X = lambda v: (v - lo) / (hi - lo) * L - L / 2
    base.caja('Eje', (L + 1.2, .12, .012), (0, 0, .008), '#3A3F44').parent = root
    for t in range(lo, hi + 1, 2):
        base.caja('Marca', (.06, .5, .012), (X(t), -.2, .01), '#3A3F44').parent = root
        base.texto(str(t), (X(t), -.95, .012), tam=.42, color='#6B7177', rot=(0, 0, 0), fuente='DM-Sans-400.ttf').parent = root
    base.texto('Esperanza de vida al nacer, 2023', (0.0, -7.5, .02), tam=1.9, color='#2A2E32', rot=(0, 0, 0), fuente='DM-Sans-700.ttf', grosor=.05).parent = root
    placed = []; figs = []
    rnd = random.Random(5)
    for p in items:
        x = X(p['vida'])
        for k in range(60):
            y = 1.0 + (k // 2) * .78 * (1 if k % 2 == 0 else 1) + (k % 2) * .35
            if all(abs(x - qx) > 1.7 or abs(y - qy) > .7 for qx, qy in placed):
                break
        placed.append((x, y))
        col = CORAL if p['vida'] < 64 else WHITE
        o = figura('pie', (x, y, 0), 180, col, escala=.5, padre=root, nombre='F_' + p['pais']); figs.append(o)
        base.texto(p['pais'], (x + .22, y, .012), tam=.72, color='#40464B', rot=(0, 0, 90), fuente='DM-Sans-400.ttf', centrar=False).parent = root
    luz_area('Sol', (-14, -20, 30), (0, 6, 0), 9000, 16)
    cam = bpy.context.scene.camera
    ctr = Vector((0, 3.0, 0))
    cam.location = ctr + Vector((26, -26, 24)); cam.rotation_euler = (ctr - cam.location).to_track_quat('-Z', 'Y').to_euler()
    cam.data.type = 'ORTHO'; cam.data.ortho_scale = 34; cam.data.dof.use_dof = False; cam.data.clip_end = 500
    d0 = cam.location.copy(); d1 = d0 + Vector((-3, 3, -2))
    K.ortho_mover(cam, tuple(d0), tuple(d1), 40, 34, mira=tuple(ctr))
    K.vida(figs, 'multitud')


def banco(x, y, ancho=1.7, rz=0, z=0):
    madera_c = c('#7A5A3A')
    r = base.vacio('Banco', (x, y, z)); r.rotation_euler[2] = math.radians(rz)
    for o in (base.caja('Banco_asiento', (ancho, .45, .06), (0, 0, .46), madera_c), base.caja('Banco_respaldo', (ancho, .05, .42), (0, .24, .74), madera_c),
              *[base.caja('Banco_pata', (.06, .42, .46), (dx, 0, .23), c('#3C4146')) for dx in (-ancho / 2 + .1, ancho / 2 - .1)]):
        o.parent = r


def pasto(obj, c1='#6E9440', c2='#9BBE5C'):
    m = bpy.data.materials.new('Pasto'); m.use_nodes = True
    n, l = m.node_tree.nodes, m.node_tree.links
    b = n.get('Principled BSDF'); b.inputs['Roughness'].default_value = .95
    tc, nz, rp = n.new('ShaderNodeTexCoord'), n.new('ShaderNodeTexNoise'), n.new('ShaderNodeValToRGB')
    nz.inputs['Scale'].default_value = 5.0; nz.inputs['Detail'].default_value = 6.0
    rp.color_ramp.elements[0].color = base.hexa(c1); rp.color_ramp.elements[1].color = base.hexa(c2)
    l.new(tc.outputs['Object'], nz.inputs['Vector']); l.new(nz.outputs['Fac'], rp.inputs['Fac']); l.new(rp.outputs['Color'], b.inputs['Base Color'])
    obj.data.materials.clear(); obj.data.materials.append(m)


def parque():
    """Plano 19 (v3): isla de césped redonda sobre el suelo claro, columpio y tobogán a la izquierda, camino con bancos
    y mayores a la derecha, árboles, y títulos 3D tendidos sobre el suelo («Mayores de 65» y «Menores de 18»)."""
    base.piso(c('#E7E8E6'), tam=200); K._mundo('#E6EBF0', 1.0)
    isla = base.cilindro('Isla', 11.5, .34, (0, 1.5, .17), c('#6E9440'), lados=128)
    pasto(isla)
    base.cilindro('Isla_borde', 11.62, .30, (0, 1.5, .15), c('#CFC6B4'), lados=128)
    base.cilindro('Claro', 5.6, .02, (-3.6, 1.2, .35), c('#C9C3A6'), lados=96)
    base.caja('Camino', (14, 1.9, .02), (3.4, -2.2, .35), c('#E9E2D0'), rot=(0, 0, -8))
    Z = .35
    for x in (-5.4, -3.2):
        for s_ in (-.6, .6):
            base.barra('Soporte', (x, 1.2 + s_, Z), (x, 1.2, Z + 2.6), .06, '#8E9AA3' if not CLAY else GRIS, lados=12)
    base.barra('Travesano', (-5.6, 1.2, Z + 2.6), (-3.0, 1.2, Z + 2.6), .07, '#8E9AA3' if not CLAY else GRIS, lados=12)
    for x in (-4.6, -3.8):
        base.barra('Cadena', (x, 1.2, Z + 2.55), (x, 1.2, Z + .62), .015, '#555B60' if not CLAY else GRIS, lados=6)
    base.caja('Asiento', (.95, .35, .06), (-4.2, 1.2, Z + .6), c(AZUL))
    figura('columpio', (-4.2, 1.2, Z + .12), 0, AZUL, escala=.7, nombre='Nino_columpio')
    base.caja('Plataforma', (1.0, 1.0, .08), (-0.6, 3.6, Z + 1.5), c('#C9A06A'))
    for x in (-1.05, -.15):
        base.barra('Pilar', (x, 3.4, Z), (x, 3.4, Z + 1.5), .05, '#8E9AA3' if not CLAY else GRIS, lados=10)
    base.caja('Tobogan', (.8, 2.4, .07), (-.65, 2.0, Z + .85), c('#E0B341'), rot=(-38, 0, 0))
    figura('pie', (-.6, 3.8, Z + 1.54), 180, AZUL, escala=.55, nombre='Nino_tobogan')
    figura('saluda', (-2.4, 3.6, Z), 180, AZUL, escala=.6, nombre='Nino_juego')
    figura('pie', (-5.6, 3.9, Z), 160, AZUL, escala=.6, nombre='Nino_juego2')
    figura('agachado', (-2.0, 0.2, Z), 30, AZUL, escala=.6, nombre='Nino_juego3')
    for i, x in enumerate((1.4, 3.3, 5.2, 7.1)):
        yy = -.75 - (x - 1.6) * .1
        banco(x, yy + .9, rz=-8, z=Z)
        figura('sentado', (x - .3, yy + .78, Z), -8, CORAL, nombre=f'Mayor{i}a'); figura('sentado', (x + .3, yy + .78, Z), -8, CORAL, nombre=f'Mayor{i}b')
    for x, y, p in [(-9, 5.5, 'island_tree_02'), (8.8, 5.5, 'island_tree_02'), (1, 8.4, 'island_tree_02'), (5.5, 6.8, 'shrub_01'), (-7.5, 7.0, 'shrub_01')]:
        prop(p, (x, y, Z), 0, alto=4.5 if 'tree' in p else 1.0, nombre='Arbol')
    base.texto('Mayores de 65', (5.0, -4.2, Z + .02), tam=1.0, color=CORAL, rot=(0, 0, -8), fuente='DM-Sans-700.ttf', grosor=.06)
    base.texto('Menores de 18', (-4.6, -.9, Z + .02), tam=1.0, color=AZUL, rot=(0, 0, 6), fuente='DM-Sans-700.ttf', grosor=.06)
    luz_area('Sol', (6, -10, 14), (0, 1, 0), 5200, 10, '#FFF4DE')
    luz_area('Amb', (-8, -6, 8), (0, 1, 0), 1500, 12, '#EAF0FF')
    camara_persp((-1.0, -17.0, 10.0), (0.8, 1.2, .5), 30, hasta=(2.0, -16.4, 10.2), mira_final=(1.2, 1.2, .5), foco=(0, 0, .5), fstop=8.0)


def sala():
    """Sala base: ventana + luz cálida, un sillón, una mesa auxiliar y una figura."""
    cuarto('#C8A778', '#6B3F22', '#A5693A')
    prop('mid_century_lounge_chair', (1.2, 1.3, 0), 10, alto=.9, color=GRIS if CLAY else None, nombre='Sillon')
    prop('side_table_01', (2.4, 1.6, 0), 0, alto=.55, color=GRIS if CLAY else None, nombre='Mesita')
    figura('sentado', (1.2, 1.25, 0), 0, WHITE, nombre='Persona')
    camara_persp((.8, -4.2, 1.5), (.2, 1.3, 1.0), 30, foco=(1.2, 1.3, 1.0))


ESCENAS = {'sala': sala, 'comedor60': lambda: comedor('60'), 'comedorhoy': lambda: comedor('hoy'), 'maternidad': maternidad,
           'dividida': dividida, 'vida': vida, 'multitud': lambda: multitud(100, 59, 19), 'escala': escala, 'encuesta': encuesta,
           'parque': parque}


GRADO = {
    'multitud': ('Standard', -.4), 'comedor60': ('AgX', -.7), 'comedorhoy': ('AgX', -.5), 'maternidad': ('Standard', -.3),
    'dividida': ('Standard', -.3), 'vida': ('Standard', -.3), 'escala': ('Standard', -.3), 'encuesta': ('Standard', -.5), 'parque': ('Standard', -.3),
}


def construir(nombre):
    K.cargar_humanos()
    ESCENAS[nombre]()
