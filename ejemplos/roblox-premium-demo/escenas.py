"""Ejemplo premium: «En este mundo, los árboles caminan». 6 planos, cada uno construye el mundo y su cámara."""
import math
import random

import camara_mundo as cm

GIGANTE = (0, 60, 0)


def paseantes(k, n, zona, movs, semilla, mira=None, evitar=()):
    k.multitud(n, zona, movs, mira=mira, semilla=semilla, evitar=evitar)


def lejanos(k, u1=1.0):
    """Árboles que pasean por detrás de las casas: se ven desde casi cualquier sitio."""
    for i, (desde, hasta) in enumerate((((-36, 40), (-34, 25)), ((35, 70), (33, 56)), ((-6, 118), (8, 116)))):
        a = k.arbol((desde[0], desde[1], 0), alto=21, semilla=20 + i, levantado=1)
        k.caminar_arbol(a, desde, hasta, ciclo=1.7)


def plano_1(k, shot):
    k.mundo('dia')
    a = k.arbol((0, 30, 0), alto=24, semilla=1, levantado=1, hueco=True, ojos=True)
    k.caminar_arbol(a, (1.0, 31), (-1.0, 19), ciclo=1.35, zancada=2.0)
    b = k.arbol((-4, 72, 0), alto=20, semilla=2, levantado=1, hueco=True, ojos=True)
    k.caminar_arbol(b, (-6, 76), (3, 66), zancada=1.7)
    lejanos(k)
    paseantes(k, 16, (-13, -8, 16, 70), ['mirar_arriba_asombro', 'senalar', 'saludar', 'sorpresa'], 31, mira=(0, 30))
    paseantes(k, 16, (8.5, 13, 20, 70), ['senalar_cielo', 'mirar_arriba_asombro', 'saludar_dos_manos', 'encoger_hombros'], 32, mira=(0, 30))
    nina = k.persona('vecina', (-6.6, 9, 0), torso='#2E9E57', prendas=('gorro', 'bufanda'), prenda_color='#2563C9', cara='sorpresa')
    k.actua(nina, [(0, 'senalar'), (.55, 'saludar')], rumbo=k.mirar(nina, (0, 24)))
    k.polvo((1, 24, 0), u0=.02, radio=4, n=18)
    k.hojas((0, 14, 0), radio=16, n=170)
    k.camara([dict(u=0, pos=(3.2, 11.0, 2.2), mira=(0.3, 30, 9.0), lente=27),
              dict(u=.3, pos=(6.0, 1.0, 4.0), mira=(0.0, 26, 9.5), lente=26),
              dict(u=.68, pos=(1.0, -15, 16), mira=(-1.0, 32, 10), lente=22),
              dict(u=1, pos=(-6.0, -27, 27), mira=(0.0, 45, 8), lente=22)])


def plano_2(k, shot):
    k.mundo('dia')
    a = k.arbol((0, 34, 0), alto=25, semilla=5, levantado=1, alcance=1.45)
    k.casa((0, 0, 1.2), rot=0, estilo=1, ancho=11, fondo=9, alto=7, padre=a['tronco'])
    k.caminar_arbol(a, (1.5, 36), (-1.0, 45), ciclo=1.0, zancada=1.8)
    dueno = k.persona('dueno', (-3.5, 17, 0), torso='#F2A91F', pelo='#15130F', prendas=('chaqueta',), prenda_color='#7E3FB8', cara='grito')
    k.actua(dueno, [(0, 'huir_brazos_arriba')], hasta=(-1.8, 27))
    duena = k.persona('duena', (6.2, 15, 0), torso='#E2607C', piel='#C98E55', prendas=('delantal', 'gorro'), prenda_color='#14897F', cara='llanto')
    k.actua(duena, [(0, 'correr_mirando_atras'), (.7, 'gritar')], hasta=(5.6, 25))
    lejanos(k)
    paseantes(k, 12, (-14, -8, 10, 60), ['sorpresa', 'senalar', 'taparse_cara', 'negar'], 33, mira=(0, 40))
    paseantes(k, 12, (8, 14, 10, 60), ['senalar', 'sorpresa', 'gritar', 'llamar_de_lejos'], 34, mira=(0, 40))
    k.polvo((1, 38, 0), u0=0, radio=5, n=26)
    k.hojas((0, 26, 0), radio=14, n=110, semilla=6)
    k.camara([dict(u=0, pos=(8.6, 2, 3.2), mira=(0.0, 30, 9.5), lente=28),
              dict(u=1, pos=(3.0, 9.5, 5.0), mira=(-0.5, 41, 10.0), lente=28)])


def plano_3(k, shot):
    k.mundo('dia')
    k.letrero('NUNCA ABRACES\nUN ÁRBOL', (-4.6, 32, 5.6), ancho=7.8, tam=1.95)
    k.casa((4.8, 41, 0), rot=0, estilo=0, ancho=9, fondo=8, alto=13)
    for desde, estaca in (((8.8, 36.6, 12.4), (10.4, 27)), ((8.9, 37, 9.0), (11.8, 36))):
        k.cuerda(desde, (estaca[0], estaca[1], 1.6), radio=.28, comba=1.5)
        k.estaca(estaca)
    for i, (px, py, ax, ay, az, rumbo) in enumerate(((-0.6, 25.0, 1.4, 36.6, 12.0, 105), (5.6, 25.5, 4.2, 36.6, 12.0, -125))):
        r = random.Random(40 + i)
        o = k.al_azar(r)
        o['cara'] = 'enfado' if i else 'asustado'
        p = k.persona(f'atador{i}', (px, py, 0), **o)
        k.actua(p, [(0, 'tirar_de_cuerda')], rumbo=rumbo, fase=r.random())
        mano = (px + math.sin(math.radians(rumbo)) * 1.3, py - math.cos(math.radians(rumbo)) * 1.3, 2.8)
        k.cuerda((ax, ay, az), mano, radio=.24, comba=1.0)
        k.cuerda(mano, (px - math.sin(math.radians(rumbo)) * 2.2, py - 1.4, .2), radio=.24, comba=.3)
    senor = k.persona('senor', (10.0, 28.4, 0), torso='#14897F', prendas=('gorro', 'chaqueta'), prenda_color='#B5651D', cara='neutra')
    k.actua(senor, [(0, 'martillar')], rumbo=k.mirar(senor, (10.0, 27)))
    lejanos(k)
    paseantes(k, 14, (-14, -9, 52, 80), ['cargar_caja', 'amarrar_nudo', 'caminar', 'negar'], 35)
    paseantes(k, 14, (8, 14, 42, 75), ['barrer', 'cargar_caja', 'asentir', 'brazos_cruzados'], 36)
    k.camara([dict(u=0, pos=(-9.0, -1, 6.0), mira=(-0.5, 29, 5.6), lente=28),
              dict(u=.55, pos=(-2.0, 7.0, 3.6), mira=(0.0, 32, 6.6), lente=32),
              dict(u=1, pos=(0.4, 10.0, 2.8), mira=(0.0, 32, 7.0), lente=33)])


def plano_4(k, shot):
    k.mundo('atardecer')
    tito = k.heroe((0, 30, 0), rot=0, cara='llanto')
    k.actua(tito, [(0, 'triste'), (.72, 'mirar_alrededor')])
    rng = random.Random(44)
    for i, (x, y) in enumerate(((-9, 40), (-7.2, 41), (8, 43), (9.8, 41.5), (-11, 30))):
        p = k.persona(f'pareja{i}', (x, y, 0), **k.al_azar(rng))
        k.actua(p, [(0, ('aplaudir', 'asentir', 'bailar_lado', 'saludar', 'celebrar')[i])], rumbo=k.mirar(p, (x + 2, y - 1)), fase=rng.random())
    for x, y, ex, ey in ((-13.5, 40, -9.5, 45), (14, 40, 10, 47)):
        k.cuerda((x, y, 7.5), (ex, ey, .8))
        k.estaca((ex, ey))
    paseantes(k, 18, (-14, -6, 46, 80), ['caminar_feliz', 'amarrar_nudo', 'saludar'], 37)
    paseantes(k, 18, (6, 14, 46, 80), ['cargar_caja', 'caminar', 'celebrar'], 38)
    lejanos(k)
    k.hojas((0, 42, 0), radio=10, n=110, tono=('#8E6AD8', '#B493F0', '#E8A23A'), caida=1.4, semilla=8)
    k.camara(cm.orbita((0, 30, 4.2), 15, 3.4, 38, -18, lente=42, radio1=7.2), f_stop=1.8, foco=(0, 29.4, 3.4))


def plano_5(k, shot):
    k.mundo('noche')
    shot['still_u'] = .95
    g = k.arbol(GIGANTE, alto=38, semilla=9, ojos=True, hueco=True, levantado=0)
    k.levantar_arbol(g, u0=.04, u1=.4, desde=0.0, hasta=.35)
    k.polvo(GIGANTE, u0=.06, radio=9, n=60, semilla=3)
    tito = k.heroe((0, 33, 0), rot=180, cara='asustado')
    k.cara(tito, 'sonrisa', u=.55)
    k.actua(tito, [(0, 'temblar_miedo'), (.3, 'mirar_arriba_asombro'), (.5, 'correr'), (.8, 'abrazar')], rumbo=180)
    # Camina solo entre u=.5 y u=.8: la posición se rehornea por tramos.
    k.recorrer(tito, ((0, (0, 33)), (.5, (0, 33)), (.8, (-2.4, 58.6)), (1, (-2.3, 58.8))))
    for cuadro in range(k.f(0), k.f(1) + 1):   # al llegar gira hacia el tronco: se le ve de perfil, abrazado
        giro = min(1.0, max(0.0, ((cuadro - k.f(0)) / max(1, k.f(1) - k.f(0)) - .74) / .08))
        tito['raiz'].rotation_euler.z = math.radians(180 - 68 * giro)
        tito['raiz'].keyframe_insert('rotation_euler', frame=cuadro)
    rng = random.Random(55)
    for i, (x, y) in enumerate(((-7.5, 52), (6.5, 50), (-9.5, 46), (8.5, 55), (-6.0, 44), (10.0, 47))):
        o = k.al_azar(rng)
        o['cara'] = rng.choice(('grito', 'asustado'))
        p = k.persona(f'huye{i}', (x, y, 0), **o)
        k.actua(p, [(0, rng.choice(('huir_brazos_arriba', 'correr_mirando_atras', 'correr')))], hasta=(x * 1.3, y - 3), fase=rng.random())
    for i, (x, y) in enumerate(((-6.6, 56), (6.8, 58), (-5.4, 52))):
        o = k.al_azar(rng)
        o['cara'] = 'grito'
        p = k.persona(f'corre{i}', (x, y, 0), **o)
        k.actua(p, [(0, 'huir_brazos_arriba' if i != 1 else 'correr_mirando_atras')], hasta=(x * 1.08, y - 1.5), fase=rng.random())
    k.luciernagas((0, 30, 0), radio=14, n=60)
    k.relleno((8, 42, 12), (0, 57, 6), fuerza=2600, tono=(.66, .76, 1.0))
    k.relleno((-10, 46, 8), (0, 59, 8), fuerza=1500, tono=(1.0, .7, .45))
    k.camara([dict(u=0, pos=(5.0, 15, 3.0), mira=(0.0, 50, 8.0), lente=26),
              dict(u=.4, pos=(4.0, 20, 2.8), mira=(0.0, 56, 10.0), lente=26),
              dict(u=.6, pos=(5.0, 28, 3.2), mira=(-1.0, 52, 7.0), lente=28),
              dict(u=.8, pos=(4.5, 39, 3.0), mira=(-0.8, 58, 6.6), lente=30),
              dict(u=1, pos=(3.5, 39.5, 3.0), mira=(-0.8, 58.5, 6.6), lente=31)])


def plano_6(k, shot):
    k.mundo('atardecer')
    shot['still_u'] = .34
    g = k.arbol(GIGANTE, alto=38, semilla=9, ojos=True, hueco=True, levantado=1, boca='sonrisa')
    k.levantar_arbol(g, u0=.02, u1=.18, desde=.5, hasta=0.0, temblor=False)
    k.dormir_ojos(g, u=.62)
    tito = k.heroe((-1.4, 57.8, 0), rot=150, cara='sonrisa')
    k.actua(tito, [(0, 'abrazo_tronco')], rumbo=150)
    k.relleno((9, 40, 11), (0, 58, 5), fuerza=3500)
    k.relleno((-9, 38, 9), (-1, 58, 5), fuerza=2200)
    rng = random.Random(66)
    # Vecinos delante del árbol grande: en el hueco sin raíces, cada uno con su propio tronco a la vista.
    for i, (x, y) in enumerate(((-4.5, 53), (4.5, 52.5), (-8.0, 46), (8.0, 45), (-10.5, 38), (10.5, 37))):
        k.arbol((x, y, 0), alto=15, semilla=70 + i, copa=6.0, patas=4, hueco=True)
        o = k.al_azar(rng)
        o['cara'] = 'sonrisa'
        lado = -1 if x > 0 else 1
        p = k.persona(f'abrazo{i}', (x + lado * 1.35, y - .35, 0), **o)
        k.actua(p, [(0, 'abrazo_izq' if x < 0 else 'abrazo_der')], rumbo=-90 * lado, fase=rng.random())
    paseantes(k, 14, (-14, 14, 72, 92), ['celebrar', 'saltitos_alegres', 'bailar_lado', 'saludar_dos_manos'], 39, mira=(0, 30))
    paseantes(k, 18, (-10, 10, 0, 26), ['celebrar', 'saltitos_alegres', 'bailar_lado', 'saludar_dos_manos'], 40, mira=(0, 56))
    k.hojas((0, 30, 0), radio=18, n=200, tono=('#8E6AD8', '#B493F0', '#F2B84B'), caida=1.6, semilla=12)
    k.camara([dict(u=0, pos=(2.0, 43, 3.2), mira=(-0.3, 58, 6.0), lente=33),
              dict(u=.34, pos=(0.0, 40.5, 3.0), mira=(-0.3, 58, 6.2), lente=33),
              dict(u=.6, pos=(-2.0, 26, 7.0), mira=(0.0, 56, 6.0), lente=29),
              dict(u=.8, pos=(-4.0, 13, 17), mira=(0.0, 52, 8), lente=26),
              dict(u=1, pos=(-9.0, -14, 32), mira=(0.0, 48, 9), lente=24)])
