"""Planos propios R6. El builder entrega kit_roblox; sin importar bpy aquí."""


def plano(kit, shot):
    anchors = getattr(kit, shot.get('set', 'sala'))()
    cast = shot.get('personaje', 'noob')
    position = tuple(shot.get('posicion', (0, 0, 0)))
    action = shot.get('accion', 'neutra')
    furniture = shot.get('mueble', 'libreria')
    rotation = shot.get('rot', 0)
    if action == 'tumbarse':
        x, y, surface = anchors[furniture]
        # La cadera y el centro del torso quedan encima del mueble.
        position = (x-.4, y, 0) if furniture == 'libreria' else (x, y+1, 0)
        rotation = 90 if furniture == 'libreria' else rotation
    person = kit.personaje(cast, loc=position, expresion=shot.get('cara', 'neutra'),
                           ropa=shot.get('ropa'), pelo=shot.get('pelo'), rot=rotation)
    if action == 'saltar':
        kit.pose(person, 'brazos_arriba', cuadros=0)
        kit.saltar(person)
    elif action == 'correr':
        kit.correr(person, desplazamiento=(2, 0, 0))
    elif action == 'tumbarse':
        kit.pose(person, action, cuadros=0, altura_mueble=surface)
    else:
        kit.pose(person, 'neutra', cuadros=0)
        if action != 'neutra':
            kit.pose(person, action, u=.25, cuadros=4)
    if shot.get('objeto') == 'router':
        kit.router(person)
    if shot.get('segundo'):
        kit.personaje(shot['segundo'],loc=(-4,2,0),expresion='sorpresa')
    if shot.get('cam_type') == 'close':
        kit.reaccion(person)
    else:
        kit.camara(desde=tuple(shot.get('camara', (3,-5,2.7))),
                   mira=tuple(shot.get('mira',(0,0,2.8))),lente=shot.get('lente',21),
                   push=shot.get('push',.15))


PLANOS = {i: plano for i in range(1,61)}
