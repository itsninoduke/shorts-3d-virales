"""Escenas del ejemplo R6: una sola función dibuja cualquier plano a partir de su ficha en plan.json.

El builder entrega kit_roblox; sin importar bpy aquí. Qué entiende cada ficha:
  set         sala, dormitorio, cocina o patio
  personaje   noob, pro, hacker, mama o agente, con cara, accion, posicion, rot, ropa y pelo
  mueble      dónde se tumba: un nombre que devuelve el set («cama», «mesa»…) o [x, y, alto]; si falta, en su posicion,
              y si tampoco la hay, en el primer mueble del set
  hacia       cuánto se desplaza al correr o al saltar: [x, y, z]; si falta, corre hacia donde mira y salta en el sitio
  objeto      "router" lo pone en sus manos (los brazos ya no hacen otra cosa); si está tumbado, contra el pecho
  otros       más personajes en el mismo plano: una lista con esas mismas claves, cada uno con su posicion
  router_en   el router suelto: un mueble del set o [x, y, alto]
  estado      cómo está el router: sano, enfermo, aplastado o curado
  fuego       un mueble del set o [x, y, alto] con llamas debajo
  desde, mira, lente, push   la cámara; push 0 la deja quieta. Sin desde ni mira, encuadra al personaje
  lugar, tipo, camara        los lee qa_variedad; no cambian el dibujo
"""
import math

ROJO, VERDE = '#FF4A3D', '#38EA67'
ROUTER = {'sano': dict(luz=VERDE, senal=3), 'enfermo': dict(luz=ROJO),
          'aplastado': dict(luz=ROJO, aplastado=True), 'curado': dict(luz=VERDE, senal=3, aplastado=True)}
DE_PIE = {'cocina': (0, -3.2, 0)}     # delante de la mesa, que ocupa el centro; en los demás sets, el centro


def punto(muebles, donde):
    if isinstance(donde, str):
        if donde not in muebles:
            raise ValueError(f'Este set no tiene «{donde}»: usa {", ".join(muebles)} o [x, y, alto]')
        donde = muebles[donde]
    if len(donde) != 3:
        raise ValueError(f'Un punto son tres números, [x, y, alto], y aquí hay {len(donde)}: {list(donde)}')
    return tuple(donde)


def sitio(muebles, ficha):
    """Dónde está el personaje: de pie, sus pies; tumbado, el centro del cuerpo sobre su mueble."""
    if ficha.get('accion') == 'tumbarse':
        return punto(muebles, ficha.get('mueble') or ficha.get('posicion') or next(iter(muebles)))
    return punto(muebles, ficha.get('posicion') or DE_PIE.get(ficha.get('set'), (0, 0, 0)))


def actor(kit, muebles, ficha, router):
    """Coloca a un personaje con su cara y su acción; devuelve la persona por si quieres moverla más."""
    accion, (x, y, z) = ficha.get('accion', 'neutra'), sitio(muebles, ficha)
    mueble = accion == 'tumbarse' and (ficha.get('mueble') or ficha.get('posicion') or next(iter(muebles)))
    rot = ficha.get('rot', 90 if mueble in ('libreria', 'sofa', 'mesa') else 0)      # esos tres son largos de lado a lado
    giro = math.radians(rot)
    con_router = ficha.get('objeto') == 'router'
    brazos = 'sostener' if con_router else None      # con el router, las manos no lo sueltan
    pies = (x+.6*math.sin(giro), y-.6*math.cos(giro), 0) if accion == 'tumbarse' else (x, y, z)   # tumbado, centrado
    persona = kit.personaje(ficha.get('personaje', 'noob'), loc=pies, ropa=ficha.get('ropa'), pelo=ficha.get('pelo'),
                            expresion=ficha.get('cara', 'neutra'), rot=rot)
    if accion == 'tumbarse':
        kit.pose(persona, accion, cuadros=0, altura_mueble=z, brazos='abrazar' if con_router else None)
    elif accion == 'correr':
        hacia = ficha.get('hacia') or (2*math.sin(giro), -2*math.cos(giro), 0)
        kit.correr(persona, desplazamiento=tuple(hacia), brazos=brazos)
    elif accion == 'saltar':
        kit.pose(persona, brazos or 'brazos_arriba', cuadros=0)
        kit.saltar(persona, desplazamiento=tuple(ficha.get('hacia') or (0, 0, 0)))
    elif con_router:
        kit.pose(persona, accion, cuadros=0, brazos=brazos)     # entra en el plano con el router ya en las manos
    else:
        kit.pose(persona, 'neutra', cuadros=0)
        if accion != 'neutra':
            kit.pose(persona, accion, u=.15, cuadros=4)
    if con_router:
        kit.router(persona, pecho=accion == 'tumbarse', **router)
    return persona


def encuadre(muebles, ficha):
    """La cámara si la ficha no la dice: de frente y desde el lado del centro; a quien está tumbado, desde arriba."""
    x, y, z = sitio(muebles, ficha)
    lado = -1 if x > (-4 if ficha.get('accion') == 'senalar' else 0) else 1      # al señalar, el brazo no le tapa la cara
    if ficha.get('accion') == 'tumbarse':
        return (x+1.5*lado, y-3.6, z+5.6), (x, y+.3, z+.4)
    return (x+3*lado, y-5, z+2.7), (x, y, z+2.8)


def al_dia(ficha):
    """Los planes de antes de la 1.2.1 ponían la posición de la cámara en `camara` y el otro personaje en `segundo`,
    al correr siempre iban hacia la derecha y en la sala se tumbaban en la librería."""
    ficha = dict(ficha)
    camara_vieja, segundo = isinstance(ficha.get('camara'), (list, tuple)), ficha.get('segundo')
    if camara_vieja:
        ficha.setdefault('desde', ficha.pop('camara'))
    if segundo:
        ficha['otros'] = [*(ficha.get('otros') or []), dict(personaje=segundo, cara='sorpresa', posicion=(-4, 2, 0))]
    if (camara_vieja or segundo) and ficha.get('accion') == 'correr':
        ficha.setdefault('hacia', (2, 0, 0))
    if (camara_vieja or segundo) and ficha.get('accion') == 'tumbarse' and ficha.get('set', 'sala') == 'sala':
        ficha.setdefault('mueble', 'libreria')
    return ficha


def plano(kit, ficha):
    ficha = al_dia(ficha)
    muebles = getattr(kit, ficha.get('set', 'sala'))()
    router = ROUTER[ficha.get('estado', 'sano')]
    persona = actor(kit, muebles, ficha, router)
    for extra in ficha.get('otros') or []:
        actor(kit, muebles, {'set': ficha.get('set'), **extra}, router)
    if ficha.get('fuego'):
        kit.fuego(punto(muebles, ficha['fuego']))
    if ficha.get('router_en'):
        kit.router(loc=punto(muebles, ficha['router_en']), **router)
    push = ficha.get('push', .15)
    if ficha.get('cam_type') == 'close':
        kit.reaccion(persona, push=push)
    else:
        desde, mira = encuadre(muebles, ficha)
        kit.camara(desde=tuple(ficha.get('desde') or desde), mira=tuple(ficha.get('mira') or mira),
                   lente=ficha.get('lente', 21), push=push)


PLANOS = {i: plano for i in range(1, 61)}
