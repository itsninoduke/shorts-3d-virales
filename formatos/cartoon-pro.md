# Cartoon pro: la película completa

Mundo 3D con acabado realista (asfalto, hierba, coches con reflejos, nubes, lluvia) y personajes blancos con
contorno negro. Es el acabado del cartoon que recomendamos cuando hay GPU: `"formato": "cartoon"` con
`"perfil": "pro"` en `meta.json`.

| | Cartoon simple | Cartoon pro |
|---|---|---|
| Se escribe en | `escenas.py` o `tablero.json` | `planos.py`, una función por plano |
| Resolución | 1080 × 1920 | 1440 × 2560 a 30 fps |
| Montaje | 35-45 planos | 20-60 planos de 0,4 a 4 s |
| Sonido | `sonido.json` | `sonido_pro.json`: recetas sintetizadas por el propio kit |
| Dónde se dibuja | tu computadora | una GPU: la tuya o la nube |

Ejemplo completo: `ejemplos/cartoon-pro-demo/` («El radar», 40 planos, 57 s). Mira su `hoja-contacto.jpg` antes de empezar. Su
`planos.py` es la versión corta, la que copia `studio.py new`; en `pelicula/` está el código de la película terminada, y el
README dice en qué plano está cada gesto. Ese archivo tiene 5.500 líneas: abre solo el plano que necesites.

## Una sola vez: la biblioteca

```bash
python3 setup/descargar_cartoon_pro.py              # 141 MB del kit + 6 texturas CC0 de Poly Haven
python3 setup/descargar_cartoon_pro.py --comprobar  # PASA / FALTA
python3 -m pip install opencv-python-headless numpy pillow
```

Trae seis vehículos, el árbol, una calle de pueblo, un taller, la utilería, los cielos y la ropa. Queda en
`recursos/cartoon-pro/` y `recursos/cartoon-cc0/`. Las licencias están en `recursos/LICENCIAS.md`.

**La GPU se elige sola** (OptiX, CUDA, HIP, Metal u oneAPI). Para fijarla: `CARTOON_GPU=METAL`. Sin GPU dibuja con
la CPU y avisa: sirve para un cuadro de prueba, no para la película.

## Tiempo y costo, medidos el 23 y el 24-dic-2026

Short de 57,4 s: 1.722 cuadros a 1440 × 2560 con 64 muestras.

| Paso | Dónde | Tiempo |
|---|---|---|
| 40 stills | 1 GPU RTX PRO 6000 | 1 min 40 s |
| Película entera | 8 GPU L40S | 7 min (unos 66 créditos de Higgsfield) |
| Película entera | 4 GPU L40S | de 14 min 30 s a 16 min 30 s (de 70 a 80 créditos) |
| Rehacer 21 planos (946 cuadros) | 4 GPU L40S | 9 min 30 s |
| Rehacer 3 planos (144 cuadros) y volver a montar la película | 4 GPU L40S | 4 min 30 s (unos 22 créditos) |
| Montaje con subtítulos | la misma caja | 2 min 30 s |

El arranque de la caja, el montaje y las esperas también se cobran: la caja que dibujó la película entera costó 153
créditos en total. Con una sola L40S el render cuesta lo mismo y tarda una hora. Una computadora portátil sirve para
stills y pruebas; para la película usa la nube.

**Lo caro no es el render, es corregir con la caja encendida.** Prueba los cambios con el borrador
(`studio.py clay mi-historia --shots 14,15`: en pequeño y con poca muestra, unos segundos por plano), junta todas las
correcciones y dibuja la versión buena una sola vez. Apaga la caja en cuanto bajes el resultado.

## El orden

```bash
S=pipeline/studio.py
python3 $S new mi-historia cartoon --perfil pro   # copia el ejemplo como punto de partida
# 1. Escribe say.txt y facts.md
python3 $S lint mi-historia
python3 $S voz mi-historia ; python3 $S cortar mi-historia     # deja words.json con el tiempo de cada palabra
# 2. Reescribe planos.py con los tiempos de words.json
python3 $S shot_plan mi-historia
python3 $S stills mi-historia                      # una foto por plano, ya revelada
python3 $S revisar mi-historia                     # crítico: cada foto contra su `que`
# 3. Reescribe sonido_pro.json
python3 $S audio mi-historia
# 4. Borrador completo y sus hojas: aquí se ven los saltos que una foto no enseña
python3 $S clay mi-historia                        # clay.mp4 + clay/hojas/ (sección «Mira el movimiento»)
# 5. La persona dueña mira el storyboard y el borrador, y aprueba
python3 $S storyboard mi-historia ; python3 $S aprobar mi-historia
# 6. Película
python3 $S render mi-historia ; python3 $S armar mi-historia
python3 $S qa mi-historia
python3 $S auditar mi-historia --etapa review --revisor   # revisor fresco sobre los cuadros reales: 8 o más en todo
python3 $S final mi-historia
```

**La voz va primero.** Los planos del ejemplo están atados a su voz: con la tuya los tiempos cambian y hay que
reescribirlos todos.

**El revisor del final abre el cuadro del medio de cada plano y pide 8.** Si un plano lleva `foto`, el storyboard enseña otro
momento; por eso `stills` deja también su cuadro del medio en `stills/medio/`. Antes de pagar la película, da las dos carpetas a un
revisor fresco con el encargo que imprime `python3 $S auditar mi-historia --etapa stills --brief` y arregla lo que baje de 8. En «El
radar», sacar los 40 cuadros a tamaño final tardó 80 segundos con cuatro L40S; corregirlos después del render cuesta mucho más.

**Si corriges un plano después del render**, no redibujes la película entera:

```bash
python3 $S stills mi-historia --shots 12 ; python3 $S revisar mi-historia   # la foto nueva pasa otra vez por el crítico
python3 $S render mi-historia --cambiados                                  # dibuja solo los planos que ya no coinciden con su sello
python3 $S armar mi-historia
python3 $S auditar mi-historia --etapa review --revisor                    # la revisión caduca cuando cambian los cuadros
```

Cada plano se sella al terminar. Si la máquina se apaga a mitad del render, `--cambiados` sigue desde ahí.

## Mira el movimiento antes de pagar la película

Una foto aprueba planos que en movimiento están rotos. En «El radar», jueces que vieron una foto y diez momentos de cada plano
dieron por buenos los 40; el borrador completo enseñó después unos noventa fallos: un billete que se hundía en el mostrador, un
papel que cruzaba el cuerpo del personaje, veinte cuadros en que nadie hacía nada. El borrador entero (1.722 cuadros en
pequeño) tarda 3 min 15 s con cuatro L40S y cuesta unos 15 créditos; dibujar la película, más de cuatro veces eso.

`studio.py clay` deja `clay.mp4` y, en `clay/hojas/`:

| Archivo | Qué trae |
|---|---|
| `mov_07.jpg` | el plano entero en miniaturas, un cuadro de cada dos, con su número |
| `corte_07_08.jpg` | el final de un plano y el principio del siguiente |
| `fogonazos.json` | zonas que cambian un solo cuadro y vuelven; un golpe de cámara también sale: míralas, no las des por buenas ni por malas |

Con `--shots 14,15` salen las hojas de esos planos; `clay.mp4` necesita que estén dibujados los demás.
Para confirmar un salto, los cuadros uno a uno: `python3 pipeline/hojas_pro.py shorts/mi-historia/clay/pro shorts/mi-historia/clay/hojas --seguidos 07:14-25`

**Quién lo mira.** Tres revisores frescos (subagentes que no escribieron el corto): uno para el movimiento, otro para los cortes
y otro para la historia de punta a punta. A cada uno, las hojas, `shots.json`, `words.json` y este encargo: «No hiciste este corto y alguien lo va
a publicar. Es un borrador: ignora el grano. Apunta cada fallo con plano, cuadros exactos, gravedad (rompe, distrae o pulir)
y un arreglo concreto. No apuntes nada que no hayas confirmado con los cuadros seguidos».

**Qué buscan**, por orden de lo que más apareció:

1. **Saltos de pose.** Un personaje que cambia de postura en un cuadro parece un pase de diapositivas. Todo cambio lleva de 3 a 6
   cuadros de camino: uno o dos hacia el lado contrario, el paso en arco y uno de pasarse. La cabeza sale antes que las manos;
   un cambio grande de cara pasa por un parpadeo de dos cuadros.
2. **Tiempos muertos.** Más de doce cuadros sin nada nuevo. Una pose sostenida con sonrisa no cuenta como acción.
3. **Cosas que atraviesan cuerpos o mesas**, manos que no tocan lo que agarran, pies que patinan, ruedas quietas con el coche en marcha.
4. **Cortes que no casan.** El coche que ya había pasado vuelve a entrar, cambia el color del cielo en el mismo sitio, dos planos
   seguidos con el mismo encuadre, un objeto que estaba en la mano y desaparece.
5. **La acción a destiempo.** El golpe cae en la palabra que lo nombra, no antes: si el nombre se destapa medio segundo pronto, el chiste se pierde.
6. **La cara tapada, cortada o diminuta** justo en el momento que cuenta el plano.

Arregla lo que rompe y lo que distrae; lo de pulir, si no pone en riesgo lo que ya funciona. Cuando rehagas un plano, guarda la
versión anterior y haz que un revisor elija **sin saber cuál es la nueva**. En «El radar» la versión nueva ganó en 35 de 40
planos la primera vez, en 31 la segunda y en 25 la tercera: cada pasada mejora menos, y lo que no gana a ciegas se queda como estaba.

**Compara en movimiento, no solo la foto.** De 25 planos retocados para que el cuadro del medio saliera mejor, 12 perdieron contra
la versión anterior: la foto había ganado, pero el gesto se quedó congelado. Lo que funcionó después fue pedir las dos cosas a la
vez: partir de la versión que se mueve bien y corregirle, con lo mínimo, el fallo que tenía el cuadro.

## Lo que se decide en el guion, no en el dibujo

Cinco jueces vieron «El radar» terminado sin saber quién lo había hecho. Casi todo lo que marcaron estaba decidido antes de
dibujar el primer plano. Revísalo en tu guion, que ahí corregir es gratis:

| Lo que marcaron | Qué hacer en el tuyo |
|---|---|
| La explicación frena la comedia: aparece alguien nuevo delante de una pizarra (plano 30) | que lo explique un personaje que ya conocemos, con un objeto de la historia y en menos de dos segundos |
| Dos segundos con la misma pose y la misma sonrisa (plano 34) | dentro del plano tiene que cambiar lo que piensa: duda, contiene el aire, alivio |
| La pizarra enseña el nombre antes de que la voz lo diga (plano 16) | si el dato es el chiste, tápalo hasta la palabra exacta. Aquí lo adelantamos para que el plano se entendiera solo y costó parte de la sorpresa; lo limpio es partirlo en dos planos |
| Diez personajes con los brazos arriba a la vez (planos 20 y 21) | uno o dos con acción propia; los demás, más pequeños y a destiempo |
| Marco de luces, flecha, billetes y dos personajes de golpe (plano 35) | entra una cosa cada vez y la cifra manda |

## Cómo se escribe un plano

```python
@plano("07", 7.60, 9.05, lugar="carretera", tipo="general", camara="fija", foto=8.4,
       que="Un cupé amarillo viene de frente a toda velocidad levantando polvo")
def p07(t):
    t.luz(az=215, al=38)
    c = Coche(t, "cupe", -1.8, 60).ruta([(7.60, -1.8, 60, 180), (9.05, -1.8, -4)])
    t.camara([(7.60, (-2.9, -6, .7), (-1.8, 20, 1.0), 40), (9.05, (-2.9, -6, .7), (-1.8, 6, 1.0), 40)], apertura=4)
    t.mundo(arbol=False)
    c.sube("joven", "sonrie"); c.hornear()
    fx.polvo_ruedas(c.r, 1, t.n)
```

- `ini` y `fin` son segundos de la voz. Cada plano empieza donde acaba el anterior.
- Dentro de `@plano(...)` solo valores escritos a mano: el plan se lee sin ejecutar el archivo.
- `que` es lo que tiene que entenderse en la foto, sin contexto. El crítico juzga el still contra esa frase.
- `foto` es el segundo del still. Elige el momento en que la acción se ve.
- `clima`: `dia`, `manana`, `tarde`, `anochecer`, `furia` (cielo rojo) o `noche` (con lluvia y suelo mojado).
- **Orden fijo:** `t.luz` → `t.camara` → `t.mundo` → coches, figuras y piezas. La hierba se siembra según la cámara.
- `t.c(seg)` da el cuadro; `t.n`, los cuadros del plano.

### El espacio
Metros, Z arriba. La carretera corre en Y y su eje es x = 0. Los que van hacia +Y circulan por x > 0; los que vienen,
por x < 0. Borde en 3,6; arcén hasta 5,5; valla en 13,5. El árbol está en (−8, 0). Una persona mide 1,60 m. Una figura
con giro 0 mira a −Y; el giro positivo es antihorario. Medidas y nombres de los objetos: `blender/pro/CONTRATO.md`.

### Cámara
`t.camara([(seg, posición, mira, lente, ladeo, curva), …], apertura=5.6, foco=None, golpes=[(seg, fuerza)], sigue=coche)`.
Posición y mira pueden ser funciones de `seg`. En vertical el cuadro es estrecho: ancho visible ≈ 20 × distancia / lente.

### Personajes
`f = t.fig(tipo, x, y, mira=(x, y), pose=…, cara=…)`; después `f.en(seg, duración, curva, pose=…, cara=…)`.
Ese `mira` orienta el cuerpo hacia un punto del suelo; las pupilas se mueven aparte, con `f.pon(mira=(x, y))` o `f.en(…, mira=(x, y))`,
de −1 a 1.

| | Valores |
|---|---|
| Tipos | gruero, sheriff, obrero, obrera, viejita, conductor, conductora, ejecutivo, joven, mecanico |
| Poses | de_pie, jarras, abiertos, arriba, agachado, sentado, silla, volante |
| Caras | neutral, sonrie, feliz, orgullo, ilusion, susto, grito, asombro, furia, enojo, codicia, picaro, aburrido, sereno, triste, llanto, boquiabierto, concentrado, hipnosis, dolor, ko, silba, duda |
| Curvas | suave, sale, entra, rebote, muelle, anticipa, corte, lineal |

- `f.camina(t0, t1, desde, hacia)`, `f.golpe(seg, fuerza)`, `f.simbolo(t0, t1, "dolar", tamaño)` (también `arbol`,
  `espiral`, `flecha`, `brillo`), `f.agarra(objeto, mano, offset, t0, t1)`.
- La sombra de las figuras sale sola: cae del lado contrario al sol de `t.luz`, según hacia dónde mira la cámara, y toma el
  color del clima (lavanda de día, azul de noche).
- Manos: `mI`/`mD` son la posición de cada muñeca y `dI`/`dD` el cierre de los dedos: `(1, 1, 0)` es un puño y
  `(.05, 0, 0)`, la mano abierta.
- `aplaude`, `martilla`, `hachazos`, `bebida` y `pala_mano` (en `rodaje.py`) ya traen el gesto resuelto.

### Coches
`Coche(t, "suv" | "sedan" | "hatch" | "cupe" | "grua" | "sheriff", x, y, giro)`. Con `Cabina(t, noche)` la cámara va dentro.

| Método | Para qué |
|---|---|
| `.ruta([(seg, x, y, giro), …])` | recorrido; el giro solo hace falta si arranca parado |
| `.choca(seg, giro, vel, …)` | choque contra el árbol, con rebote y salto |
| `.sube(tipo, cara)` | conductor visible |
| `.pierde(partes, seg)`, `.esconde(partes)` | piezas que salen volando o faltan |
| `.humea(ini, fin)`, `.luces(…)`, `.focos(…)`, `.sirena()` | humo y luces |
| `.hornear()` | siempre al final: fija el movimiento cuadro por cuadro |

### Piezas y efectos
- `t.pieza("uti_radar", x, y, giro=…, escala=…)`. La lista está en `uti.nombres()` (`utileria.py`): radar, flecha,
  silla, sombrilla, nevera, hacha, pala, regadera, billete, fajo, escalera, panel_control, cono, cartel_sheriff y más.
  Lugares: `lug_calle`, `lug_taller`, `lug_cabina`. Los carteles de esa lista llevan un texto fijo: para el tuyo, pon
  `uti.texto` sobre una placa hecha con `uti.caja`.
- Lo que tu historia necesite y no exista, constrúyelo en `planos.py` con `uti.caja`, `uti.cilindro`, `uti.torno`,
  `uti.prisma`, `uti.texto` y `bib.malla`. La pizarra, el puesto de jugos y la pancarta del ejemplo están hechos así.
- Efectos (`efectos.py`): polvo, humo, escombros, hojas, billetes, destello, rayas de rabia, vapor de las orejas,
  líneas de velocidad, grietas, lluvia, salpicaduras, haz de faro y rayos de sol.

## Lo que hace que se vea caro

1. **Una acción visible por plano.** Si la voz dice «frena», se ve el morro que se clava, el humo y el número que baja.
2. **El encuadre cambia de tamaño en cada corte**: general, medio, primer plano, detalle. Nunca dos generales seguidos.
3. **La cámara se mueve en la mayoría de los planos** (acercarse, acompañar, girar). Como mucho, tres de cada diez fijos.
4. **Primer plano de un objeto cada 10-15 s**: el radar, la tiza, el pedal, el billete.
5. **Cambia la luz con la historia.** Cuatro lugares o climas distintos como mínimo; ninguno pasa del 40 % del short.
6. **Cada plano tiene principio, golpe y reacción**, aunque dure un segundo: anticipación, acción, rebote.
7. **La tinta es solo de los personajes.** El mundo no lleva contorno.
8. **Los colores claros se lavan al sol.** Pinta amarillos y rojos más oscuros de lo que quieres verlos.
9. **Los rótulos se leen en un teléfono**: tres palabras como máximo, letras grandes.
10. **La última imagen remata el chiste** y deja al menos 0,25 s después de la última palabra.

## Sonido

`sonido_pro.json` lleva `efectos` (un golpe por acción visible) y `ambientes` (motores, neón). Cada capa nombra una
receta de `pipeline/toon/foley.py`; no hay archivos de audio de terceros.

```json
{"t": 3.72, "nombre": "frenazo", "cat": "vehiculo", "x": 0.45, "db": -6,
 "capas": [{"s": "derrape", "k": {"seg": 0.34, "f": 880}}, {"s": "tic", "g": -9, "d": 0.06}]}
```

- `t` es el segundo del golpe; `d`, el retraso de una capa; `g`, su volumen frente a la primera; `k`, los parámetros
  de la receta; `x`, dónde está en pantalla (0 izquierda, 1 derecha).
- Un golpe por acción que se ve: de 15 a 55 por minuto. Si la voz se queda sin aire, baja `db` antes de quitar golpes.
  De uno a tres llevan `"heroe": true`: son los únicos que pueden tapar la voz.
- Recetas: choque, golpe, golpe_tierra, brota, hachazo, clavo, letrero, arbol_cae, fiu, pop, ting, caja, billetes,
  aplauso, palmada, rele, chispa, tic, tela, vidrios, derrape, pasada, trueno, crujido, salto, bip, paso, ronquido, tiza,
  coctelera, vapor, apagado, andador, bandera, resorte, motor, rodadura, lluvia, neon, silbido, metal, madera.
- La música la compone `pipeline/toon/bajo.py` siguiendo el tono de la historia. Para usar un tema tuyo: `"musica": {"archivo": "tema.wav", "db": -18}`.
- El control exige −15 LUFS y que la voz quede 10 dB por encima en el 85 % de sus ventanas.

## En la nube

Pasos y precios: [render-nube.md](render-nube.md). Con el perfil pro cambian estas cosas:

- La caja baja la biblioteca sola la primera vez; queda en `/workspace/cache/`.
- `--modo clay` devuelve `clay.mp4` y `clay/hojas/`, con todos los cuadros. Sin GPU NVIDIA el borrador dibuja uno de cada tres
  y un salto de un solo cuadro no se ve.
- `--modo frames` también monta la película en la caja. Vuelven el video, su sello y un cuadro por plano, no 10 GB de PNG.
- `studio.py render` usa **todas** las GPU de la caja: «El radar» tarda unos 7 minutos con ocho L40S y unos 15 con cuatro.
- Si vuelves a lanzar el mismo trabajo en la misma caja, conserva los cuadros anteriores y dibuja solo los planos que cambiaron.

## Errores que ya pagamos

| Lo que se ve | Causa | Arreglo |
|---|---|---|
| Un cuadro negro al pasar un coche | la cámara está dentro de su carril | sepárala más de 1,2 m del eje del coche; el control de cuadros negros lo bloquea |
| El still no enseña la acción | cae en el momento de calma | mueve `foto` al golpe y revisa también el cuadro del medio (`stills/medio/`): es el que puntúa el revisor del final. Si después cambias el tiempo del golpe, mueve `foto` con él: dos cuadros antes sale el brazo borroso y sin el resultado |
| El plano está bien dibujado y aun así saca un 7 | falta a la vista aquello de lo que habla la voz | enseña lo que el personaje mira o va a tocar. En el plano 24 de «El radar» las manos abiertas no bastaban: subió cuando detrás se vio el radar encendido, entero y con su cifra |
| Lo importante queda tapado justo en el cuadro del medio | el objeto que se mueve cruza por delante a mitad del plano | adelanta la acción para que a la mitad ya esté resuelta y quede la reacción: en el plano 16 el papel se arranca al principio y el medio enseña la pizarra completa |
| Las huellas de una frenada parecen pintadas | salen por delante del coche o no llegan a las gomas | haz que acaben en las ruedas traseras y que nazcan después de que la rueda pase (`p04`) |
| Un grito parece una nariz | la franja de dientes es alta y blanca sobre piel blanca | el kit la afina solo en las bocas redondas; si das una boca propia (`bo`, `bd`), mírala ampliada y en movimiento, no solo en la foto |
| Un coche da media vuelta al arrancar | empieza parado y sin giro | escribe el giro en la primera clave de `.ruta` |
| Hay que redibujar todo | cambiaste un archivo de `blender/pro/` | el sello cubre el motor: termina de tocarlo antes de los stills |
| Hay que redibujar todo | cambiaste una constante de `planos.py` | lo que está a nivel de módulo cuenta para todos los planos; lo que es de uno solo va dentro de su función |
| De cerca, el faro es un parche blanco y los negros de la parrilla cortan recto | los recortes de la chapa están pensados para verse de lejos | copia `morro()` del plano 07 (o `zaga()` del 40) de `ejemplos/cartoon-pro-demo/pelicula/planos.py` y llámala justo después de crear el cupé, antes de `hornear()` y de `luces()`. Úsala en todos los planos donde se vea ese frente: si no, cambia de coche entre un corte y el siguiente |
| La lluvia o el humo tapan la cara | están entre la cámara y el personaje | `fx.lluvia(…, cerca=2)` o mueve el origen del humo |
| El revisor marca `suelo_vacio` | la cámara está lejos y el asfalto llena el quinto inferior | acércate o sube la lente hasta que botas, ruedas o parachoques queden cerca del borde de abajo; otra salida es hierba o un objeto desenfocado en primer término |
| El subtítulo pisa un rótulo | el rótulo cae entre el 66 % y el 74 % de la altura | colócalo por debajo del 77 % o por encima del 64 %, y míralo también en el último cuadro si la cámara avanza |
| El pelo negro desaparece dentro del coche | la cabina es oscura | una tarjeta clara en la luneta trasera o una `luz_area` detrás de la cabeza, emparentada a `c.r`; o `c.sin_ventana()` y el personaje asomado |
| Un objeto deja un fogonazo en el cuadro en que aparece o desaparece | lo escondiste con escala 0 y el desenfoque recorre el cambio | sácalo del encuadre en vez de encogerlo; las líneas de velocidad y las gotas ya lo hacen |
| El primer o el último cuadro del plano sale borroso | la cámara y el coche tienen claves en cuadros distintos | si pones claves a mano, recorre `t.claves()`: cubre también los cuadros de antes y de después |
| El sonido se corta de golpe al final | un motor o la lluvia llegan vivos al último cuadro | la mezcla los apaga en los últimos 0,45 s; se cambia con `"cierre"` en `sonido_pro.json` |
| El cielo sale gris con lente larga | el cuadro solo ve la franja de bruma del panorama | `t.luz(…, panorama=(90, 20, .02))` lo comprime y entran el azul y las nubes |
| Un barrido de cámara de un solo cuadro | el giro saltó a la terna de ángulos equivalente y el desenfoque la recorre | ya está resuelto en `t.camara` y en `Coche.hornear`; si animas un giro a mano, usa `matriz.to_euler("XYZ", anterior)` |
