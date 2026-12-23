"""Biblioteca propia de movimientos para personajes de bloques (modo premium). Python puro.

mover(nombre, t, fase=0) -> dict con ángulos en grados (x, y, z) de brazo_i, brazo_d, pierna_i, pierna_d, cabeza y
cuerpo, más 'salto' (altura en unidades) y 'baja' (cuánto se agacha). El personaje mira hacia -Y; x negativa = miembro
hacia delante; para abrir los brazos hacia fuera, brazo_i usa y positiva y brazo_d y negativa.
Todo está escrito por fórmula en este archivo (licencia del skill): no hay capturas de movimiento ni archivos ajenos.
Cada base tiene 6 variantes (normal, _espejo, _rapido, _lento, _amplio, _suave)."""
import math

_S = math.sin
_T = 2 * math.pi


def _o(ciclo, t, des=0.0):
    return _S(_T * (t / ciclo + des))


def _p(bi=(0, 0, 0), bd=(0, 0, 0), pi=(0, 0, 0), pd=(0, 0, 0), cab=(0, 0, 0), cuerpo=(0, 0, 0), salto=0.0, baja=0.0):
    return dict(brazo_i=bi, brazo_d=bd, pierna_i=pi, pierna_d=pd, cabeza=cab, cuerpo=cuerpo, salto=salto, baja=baja)


def _paso(t, ciclo, pierna, brazo, inclina=0, rebote=.12, abre=4):
    s = _o(ciclo, t)
    return _p((-brazo * s, abre, 0), (brazo * s, -abre, 0), (pierna * s, 0, 0), (-pierna * s, 0, 0),
              cuerpo=(inclina, 0, 0), salto=rebote * abs(_o(ciclo, t, .25)))


BASE = {
    'quieto_respira': lambda t: _p((2 * _o(3, t), 6 + 2 * _o(3, t), 0), (2 * _o(3, t), -6 - 2 * _o(3, t), 0), cab=(2 * _o(4, t), 0, 6 * _o(5, t))),
    'caminar': lambda t: _paso(t, 1.0, 30, 28),
    'caminar_triste': lambda t: _paso(t, 1.5, 18, 8, inclina=12, rebote=.05),
    'caminar_feliz': lambda t: _paso(t, .8, 34, 55, rebote=.35),
    'correr': lambda t: _paso(t, .55, 52, 65, inclina=14, rebote=.3),
    'huir_brazos_arriba': lambda t: _p((-165 + 20 * _o(.4, t), 18, 0), (-165 - 20 * _o(.4, t), -18, 0), (50 * _o(.5, t), 0, 0), (-50 * _o(.5, t), 0, 0), cuerpo=(12, 0, 0), salto=.3 * abs(_o(.5, t))),
    'correr_mirando_atras': lambda t: _p((-60 * _o(.55, t), 8, 0), (60 * _o(.55, t), -8, 0), (50 * _o(.55, t), 0, 0), (-50 * _o(.55, t), 0, 0), cab=(0, 0, 70 * max(0, _o(1.6, t))), cuerpo=(12, 0, 0), salto=.28 * abs(_o(.55, t, .25))),
    'sigilo': lambda t: _p((-30, 25, 0), (-30, -25, 0), (24 * _o(1.8, t), 0, 0), (-24 * _o(1.8, t), 0, 0), cuerpo=(22, 0, 0), baja=.45),
    'marchar': lambda t: _paso(t, .9, 45, 60, rebote=.1),
    'trotar': lambda t: _paso(t, .7, 36, 42, inclina=6, rebote=.22),
    'saltar': lambda t: _p((-150, 20, 0), (-150, -20, 0), (10 * _o(1, t), 6, 0), (-10 * _o(1, t), -6, 0), salto=1.6 * max(0, _o(1.0, t))),
    'saltitos_alegres': lambda t: _p((-20, 80 + 20 * _o(.5, t), 0), (-20, -80 - 20 * _o(.5, t), 0), salto=.7 * abs(_o(1.0, t))),
    'celebrar': lambda t: _p((-175, 25 + 22 * _o(.6, t), 0), (-175, -25 - 22 * _o(.6, t), 0), salto=.5 * abs(_o(.6, t)), cab=(-12, 0, 0)),
    'aplaudir': lambda t: _p((-78, -20 - 18 * abs(_o(.5, t)), 0), (-78, 20 + 18 * abs(_o(.5, t)), 0), cab=(-4, 0, 0), salto=.08 * abs(_o(.5, t))),
    'saludar': lambda t: _p((0, 6, 0), (-10, -150 - 25 * _o(.7, t), 0), cab=(0, 8, 0)),
    'saludar_dos_manos': lambda t: _p((-10, 150 + 25 * _o(.7, t), 0), (-10, -150 - 25 * _o(.7, t), 0), salto=.15 * abs(_o(.7, t))),
    'senalar': lambda t: _p((4, 6, 0), (-92 + 5 * _o(1.2, t), -6, 0), cab=(-4, 0, -8)),
    'senalar_cielo': lambda t: _p((0, 8, 0), (-170, -12 + 4 * _o(1, t), 0), cab=(-28, 0, 0), cuerpo=(-6, 0, 0)),
    'mirar_alrededor': lambda t: _p((0, 8, 0), (0, -8, 0), cab=(0, 0, 65 * _o(2.4, t)), cuerpo=(0, 0, 14 * _o(2.4, t))),
    'mirar_arriba_asombro': lambda t: _p((-15, 30, 0), (-15, -30, 0), cab=(-32 + 4 * _o(2, t), 0, 0), cuerpo=(-9, 0, 0)),
    'temblar_miedo': lambda t: _p((-70 + 6 * _o(.13, t), -14, 0), (-70 + 6 * _o(.17, t), 14, 0), cab=(6, 3 * _o(.11, t), 3 * _o(.15, t)), cuerpo=(-7, 2 * _o(.12, t), 0), baja=.2),
    'taparse_cara': lambda t: _p((-130, -30, 0), (-130, 30, 0), cab=(20, 0, 5 * _o(1.5, t)), cuerpo=(14, 0, 0), baja=.2 + .05 * _o(1, t)),
    'llorar': lambda t: _p((-120 + 8 * _o(.6, t), -26, 0), (-10, -8, 0), cab=(25 + 4 * _o(.6, t), 0, 0), cuerpo=(12, 0, 0)),
    'triste': lambda t: _p((6, 3, 0), (6, -3, 0), cab=(28 + 3 * _o(2.5, t), 0, 8 * _o(4, t)), cuerpo=(10, 0, 0), baja=.12),
    'pensar': lambda t: _p((-60, -25, 0), (-135, 28, 0), cab=(6, 10 + 5 * _o(2, t), 0)),
    'encoger_hombros': lambda t: _p((-35, 55 + 8 * _o(1.4, t), 0), (-35, -55 - 8 * _o(1.4, t), 0), cab=(0, 14, 0)),
    'negar': lambda t: _p((0, 8, 0), (0, -8, 0), cab=(4, 0, 34 * _o(.7, t))),
    'asentir': lambda t: _p((0, 8, 0), (0, -8, 0), cab=(14 * _o(.7, t), 0, 0)),
    'brazos_cruzados': lambda t: _p((-55, -48, 0), (-55, 48, 0), cab=(-6, 0, 10 * _o(3, t))),
    'sorpresa': lambda t: _p((-40, 62 + 6 * _o(.8, t), 0), (-40, -62 - 6 * _o(.8, t), 0), cab=(-14, 0, 0), cuerpo=(-10, 0, 0), salto=.25 * max(0, _o(1.4, t))),
    'gritar': lambda t: _p((35, 38, 0), (35, -38, 0), cab=(-20 + 4 * _o(.3, t), 0, 0), cuerpo=(14, 0, 0)),
    'llamar_de_lejos': lambda t: _p((-132, -28, 0), (-132, 28, 0), cab=(-8, 0, 16 * _o(1.6, t)), cuerpo=(8, 0, 0)),
    'bailar_lado': lambda t: _p((-30, 60 + 40 * _o(1, t), 0), (-30, -60 + 40 * _o(1, t), 0), (0, 9 * _o(1, t), 0), (0, 9 * _o(1, t), 0), cuerpo=(0, 10 * _o(1, t), 0), salto=.18 * abs(_o(.5, t))),
    'bailar_giro': lambda t: _p((-90, 70, 0), (-90, -70, 0), cuerpo=(0, 0, (t * 200) % 360), salto=.2 * abs(_o(.5, t))),
    'bailar_disco': lambda t: _p((-160 if _o(.9, t) > 0 else 20, 30, 0), (20 if _o(.9, t) > 0 else -160, -30, 0), (16 * _o(.9, t), 0, 0), (-16 * _o(.9, t), 0, 0), salto=.2 * abs(_o(.45, t))),
    'empujar': lambda t: _p((-92, 4, 0), (-92, -4, 0), (-18 + 16 * _o(.9, t), 0, 0), (30 - 16 * _o(.9, t), 0, 0), cuerpo=(20, 0, 0)),
    'tirar_de_cuerda': lambda t: _p((-70 - 22 * _o(1.1, t), -16, 0), (-70 - 22 * _o(1.1, t), 16, 0), (-24, 0, 0), (26, 0, 0), cuerpo=(-16 + 8 * _o(1.1, t), 0, 0), baja=.25),
    'amarrar_nudo': lambda t: _p((-68 + 16 * _o(.5, t), -22, 0), (-68 - 16 * _o(.5, t), 22, 0), cab=(22, 0, 0), cuerpo=(24, 0, 0), baja=.55),
    'martillar': lambda t: _p((-40, -10, 0), (-70 - 55 * max(0, _o(.55, t)), 0, 0), cab=(14, 0, 0), cuerpo=(10, 0, 0)),
    'cargar_caja': lambda t: _p((-84, 3, 0), (-84, -3, 0), (26 * _o(1.1, t), 0, 0), (-26 * _o(1.1, t), 0, 0), cuerpo=(-7, 0, 0), salto=.08 * abs(_o(1.1, t, .25))),
    'barrer': lambda t: _p((-52, -34 + 26 * _o(1.2, t), 0), (-52, -10 + 26 * _o(1.2, t), 0), cuerpo=(18, 0, 14 * _o(1.2, t))),
    'abrazar': lambda t: _p((-92, -36 - 3 * _o(2.2, t), 0), (-92, 36 + 3 * _o(2.2, t), 0), cab=(8, 7 + 3 * _o(2.6, t), 0), cuerpo=(9 + 1.5 * _o(2.2, t), 0, 0)),
    'abrazo_tronco': lambda t: _p((-96, -56 - 2 * _o(2.4, t), 0), (-96, 56 + 2 * _o(2.4, t), 0), cab=(4, 6, -82), cuerpo=(8, 0, 0)),
    'abrazo_izq': lambda t: _p((-90, 14 + 2 * _o(2.2, t), 0), (-90, -14 - 2 * _o(2.2, t), 0), cab=(6, 8, 55), cuerpo=(10, 0, 0)),
    'abrazo_der': lambda t: _p((-90, 14 + 2 * _o(2.2, t), 0), (-90, -14 - 2 * _o(2.2, t), 0), cab=(6, -8, -55), cuerpo=(10, 0, 0)),
    'ofrecer': lambda t: _p((-62, 8, 0), (-62 + 4 * _o(1.6, t), -8, 0), cab=(-10, 0, 0)),
    'sentarse_suelo': lambda t: _p((22, 14, 0), (22, -14, 0), (-90, 8, 0), (-90, -8, 0), cab=(3 * _o(3, t), 0, 8 * _o(4, t)), baja=1.75),
    'sentado_saluda': lambda t: _p((22, 14, 0), (-10, -150 - 22 * _o(.8, t), 0), (-90, 8, 0), (-90, -8, 0), baja=1.75),
    'arrodillarse': lambda t: _p((-25, 10, 0), (-25, -10, 0), (-80, 0, 0), (72, 0, 0), cab=(16, 0, 0), baja=1.0 + .03 * _o(2, t)),
    'tropezar': lambda t: _p((-110 * abs(_o(2, t)), 30, 0), (-110 * abs(_o(2, t)), -30, 0), (30, 0, 0), (-20, 0, 0), cuerpo=(34 * abs(_o(2, t)), 0, 0), baja=.4 * abs(_o(2, t))),
    'desperezarse': lambda t: _p((-165 + 10 * _o(2, t), 42, 0), (-165 + 10 * _o(2, t), -42, 0), cab=(-18, 0, 0), cuerpo=(-10, 0, 0)),
    'patear': lambda t: _p((35, 30, 0), (-35, -30, 0), (8, 0, 0), (-75 * max(0, _o(1.1, t)), 0, 0), cuerpo=(-8, 0, 0)),
    'lanzar': lambda t: _p((-30, 20, 0), (-190 + 150 * ((t / 1.2) % 1), -10, 0), cuerpo=(-8 + 20 * ((t / 1.2) % 1), 0, 0)),
    'frio': lambda t: _p((-48 + 3 * _o(.2, t), -52, 0), (-48 + 3 * _o(.2, t, .3), 52, 0), cab=(14, 0, 4 * _o(.2, t)), cuerpo=(8, 0, 0)),
    'escuchar_suelo': lambda t: _p((-55, 18, 0), (-110, -20, 0), (-70, 0, 0), (66, 0, 0), cab=(18, 26, 0), cuerpo=(36, 0, 0), baja=1.0),
}

VARIANTES = {'': (1.0, 1.0, False), '_espejo': (1.0, 1.0, True), '_rapido': (1.45, 1.0, False), '_lento': (.65, 1.0, False),
             '_amplio': (1.0, 1.28, False), '_suave': (.85, .7, False)}
NOMBRES = tuple(base + var for base in BASE for var in VARIANTES)
_PARES = (('brazo_i', 'brazo_d'), ('pierna_i', 'pierna_d'))


def _separar(nombre):
    for sufijo in VARIANTES:
        if sufijo and nombre.endswith(sufijo) and nombre[:-len(sufijo)] in BASE:
            return nombre[:-len(sufijo)], VARIANTES[sufijo]
    if nombre in BASE:
        return nombre, VARIANTES['']
    raise ValueError(f'Movimiento desconocido: {nombre}')


def mover(nombre, t, fase=0.0):
    base, (vel, amp, espejo) = _separar(nombre)
    pose = BASE[base](t * vel + fase)
    if amp != 1.0:
        for k in ('brazo_i', 'brazo_d', 'pierna_i', 'pierna_d', 'cabeza'):
            pose[k] = tuple(v * amp for v in pose[k])
        pose['salto'] *= amp
    if espejo:
        refl = lambda v: (v[0], -v[1], -v[2])
        for a, b in _PARES:
            pose[a], pose[b] = refl(pose[b]), refl(pose[a])
        pose['cabeza'], pose['cuerpo'] = refl(pose['cabeza']), refl(pose['cuerpo'])
    return pose
