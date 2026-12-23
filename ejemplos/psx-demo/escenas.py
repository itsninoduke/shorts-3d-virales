"""Prueba visual PSX: dieciocho composiciones distintas (8 en la prueba corta); no hace llamadas de red."""
import cast_psx as cast
import sets_psx as sets
import special_psx as special


def humano(face,expr="neutra",mov="idle",loc=(0,0,0)):
    return cast.personaje(character=face,loc=loc).expression(expr).motion(mov)


# Una composición por plano: cada par (set, cámara) es único y no hay dos planos con el mismo contenido.
# La lista (set, cámara) de preparar_demo.py debe seguir este mismo orden.
def construir(kit,shot):
    scene=shot.get("demo_scene",(int(shot["id"])-1)%18)
    face=shot.get("character","protagonista")
    if scene==0:
        sets.sala(); humano(face); sets.camera("medium")
        special.icono("precio",(.78,.24,2),overlay=True)
    elif scene==1:
        sets.escalera()
        cast.personaje(character=face,loc=(-.5,-.5,0)).motion("caminar")
        sets.camera("feet",target=(-.5,-.5,0))
    elif scene==2:
        kit.fondo_agua("azul")
        special.rayos_x(columna_verde=True,character=face).motion("idle")
        kit.camara_psx((0,-3.3,1.1),mira=(0,0,1),lente=45)
    elif scene==3:
        sets.jardin(); humano(face,"susto","manos_cabeza"); sets.camera("extreme_close")
        special.icono("estrella",(.74,.30,2),overlay=True)
    elif scene==4:
        special.micro_mundo("nervio","rojo")
        kit.camara_psx((0,-4,1.5),(.12,-4,1.5),mira=(0,0,1.5),lente=45)
        special.icono("flecha",(.73,.45,2),overlay=True)
    elif scene==5:
        special.objeto_dato("reloj",vueltas=1.2)
        kit.camara_psx((0,-4.4,1.5),mira=(0,0,1.5),lente=50)
    elif scene==6:
        sets.comedor()
        cast.personaje(character=face,loc=(0,-1.4,0)).motion("saltar")
        sets.camera("top")
    elif scene==7:
        sets.aeropuerto(); humano(face,"sonrisa","celebrar"); sets.camera("wide")
        special.impacto((0,0,0))
    elif scene==8:
        sets.consultorio(); humano(face,"dolor","dolor"); sets.camera("medium")
    elif scene==9:
        sets.calle()
        cast.personaje(character=face,loc=(0,-.8,0)).expression("neutra").motion("caminar")
        sets.camera("wide",target=(0,-.8,0))
    elif scene==10:
        sets.cielo(suelo=True); humano(face,"susto","caer"); sets.camera("extreme_close")
    elif scene==11:
        sets.sala(); humano(face,"susto","manos_cabeza"); sets.camera("wide")
        special.icono("flecha",(.30,.30,2),overlay=True)
    elif scene==12:
        sets.escalera(); humano(face,"llanto","sentarse"); sets.camera("medium")
    elif scene==13:
        special.micro_mundo("pesa","rojo")
        kit.camara_psx((3,-5,2.4),mira=(0,0,1.2),lente=40)
    elif scene==14:
        special.objeto_dato("cronometro",vueltas=2)
        kit.camara_psx((0,-4.4,1.5),(.25,-4.4,1.5),mira=(0,0,1.5),lente=50)
    elif scene==15:
        sets.jardin(); humano(face,"sonrisa","celebrar"); sets.camera("medium")
        special.icono("estrella",(.26,.28,2),overlay=True)
    elif scene==16:
        sets.comedor()
        cast.personaje(character=face,loc=(0,-1.2,0)).expression("neutra").motion("caminar")
        sets.camera("feet",target=(0,-1.2,0))
    elif scene==17:
        sets.aeropuerto(); humano(face,"ojos_x","tropezar"); sets.camera("extreme_close")
        special.impacto((0,0,0),seed=5)


PLANOS={i:construir for i in range(1,20)}
