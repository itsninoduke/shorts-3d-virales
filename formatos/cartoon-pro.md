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

Ejemplo completo: `ejemplos/cartoon-pro-demo/` («El radar», 40 planos, 57 s). Mira su `hoja-contacto.jpg` antes de empezar.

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

## Tiempo y costo, medidos el 23-dic-2026

Short de 57,8 s: 1.955 cuadros a 1440 × 2560 con 64 muestras.

| Paso | Dónde | Tiempo |
|---|---|---|
| 40 stills | 1 GPU RTX PRO 6000 | 1 min 40 s |
| Película entera | 8 GPU L40S | 11 min (unos 104 créditos de Higgsfield) |
| Rehacer 9 planos (393 cuadros) | 8 GPU L40S | 3 min |
| Montaje con subtítulos | la misma caja | 3 min 30 s |

El arranque de la caja, el montaje y las esperas también se cobran: aquella caja completa costó 252 créditos. Con una
sola L40S el render cuesta lo mismo y tarda hora y media. Una computadora portátil sirve para stills y pruebas; para
la película usa la nube.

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
# 4. La persona dueña mira el storyboard y aprueba
python3 $S storyboard mi-historia ; python3 $S aprobar mi-historia
# 5. Película
python3 $S render mi-historia ; python3 $S armar mi-historia
python3 $S qa mi-historia
python3 $S auditar mi-historia --etapa review --revisor   # revisor fresco sobre los cuadros reales: 8 o más en todo
python3 $S final mi-historia
```

**La voz va primero.** Los planos del ejemplo están atados a su voz: con la tuya los tiempos cambian y hay que
reescribirlos todos.

**Si corriges un plano después del render**, no redibujes la película entera:

```bash
python3 $S stills mi-historia --shots 12 ; python3 $S revisar mi-historia   # la foto nueva pasa otra vez por el crítico
python3 $S render mi-historia --cambiados                                  # dibuja solo los planos que ya no coinciden con su sello
python3 $S armar mi-historia
python3 $S auditar mi-historia --etapa review --revisor                    # la revisión caduca cuando cambian los cuadros
```

Cada plano se sella al terminar. Si la máquina se apaga a mitad del render, `--cambiados` sigue desde ahí.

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

| | Valores |
|---|---|
| Tipos | gruero, sheriff, obrero, obrera, viejita, conductor, conductora, ejecutivo, joven, mecanico |
| Poses | de_pie, jarras, abiertos, arriba, agachado, sentado, silla, volante |
| Caras | neutral, sonrie, feliz, orgullo, ilusion, susto, grito, asombro, furia, enojo, codicia, picaro, aburrido, sereno, triste, llanto, boquiabierto, concentrado, hipnosis, dolor, ko, silba, duda |
| Curvas | suave, sale, entra, rebote, muelle, anticipa, corte, lineal |

- `f.camina(t0, t1, desde, hacia)`, `f.golpe(seg, fuerza)`, `f.simbolo(t0, t1, "dolar", tamaño)` (también `arbol`,
  `espiral`, `flecha`, `brillo`), `f.agarra(objeto, mano, offset, t0, t1)`.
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
  no_choques, dias, silla, sombrilla, nevera, hacha, pala, regadera, billete, fajo, escalera, panel_control, cono,
  autopista, cartel_sheriff y más. Lugares: `lug_calle`, `lug_taller`, `lug_cabina`.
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
- Entre 15 y 36 efectos por minuto y de uno a tres con `"heroe": true`: son los únicos que pueden tapar la voz.
- Recetas: choque, golpe, golpe_tierra, brota, hachazo, clavo, letrero, arbol_cae, fiu, pop, ting, caja, billetes,
  aplauso, rele, chispa, tic, tela, vidrios, derrape, pasada, trueno, crujido, salto, bip, paso, ronquido, tiza,
  coctelera, vapor, apagado, andador, bandera, motor, rodadura, lluvia, neon, silbido, metal, madera.
- La música la compone `pipeline/toon/bajo.py` siguiendo el tono de la historia. Para usar un tema tuyo: `"musica": {"archivo": "tema.wav", "db": -18}`.
- El control exige −15 LUFS y que la voz quede 10 dB por encima en el 85 % de sus ventanas.

## En la nube

Pasos y precios: [render-nube.md](render-nube.md). Con el perfil pro cambian tres cosas:

- La caja baja la biblioteca sola la primera vez; queda en `/workspace/cache/`.
- `--modo frames` también monta la película en la caja. Vuelven el video, su sello y un cuadro por plano, no 10 GB de PNG.
- `studio.py render` usa **todas** las GPU de la caja. Con ocho L40S termina en unos 11 minutos.
- Si vuelves a lanzar el mismo trabajo en la misma caja, conserva los cuadros anteriores y dibuja solo los planos que cambiaron.

## Errores que ya pagamos

| Lo que se ve | Causa | Arreglo |
|---|---|---|
| Un cuadro negro al pasar un coche | la cámara está dentro de su carril | sepárala más de 1,2 m del eje del coche; el control de cuadros negros lo bloquea |
| El still no enseña la acción | cae en el momento de calma | mueve `foto` al golpe y revisa también el cuadro del medio |
| Un coche da media vuelta al arrancar | empieza parado y sin giro | escribe el giro en la primera clave de `.ruta` |
| Hay que redibujar todo | cambiaste un archivo de `blender/pro/` | el sello cubre el motor: termina de tocarlo antes de los stills |
| Hay que redibujar todo | cambiaste una constante de `planos.py` | lo que está a nivel de módulo cuenta para todos los planos; lo que es de uno solo va dentro de su función |
| La lluvia o el humo tapan la cara | están entre la cámara y el personaje | `fx.lluvia(…, cerca=2)` o mueve el origen del humo |
