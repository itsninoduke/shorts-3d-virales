# Roblox: historias con personajes de bloques

Construye una historia de ficción con noob, pro, hacker y mamá: un reto, una escalada y un remate visible. El kit genera cuerpos R6, caras, ropa y escenarios propios. No necesitas descargar modelos ni instalar Pillow dentro de Blender.

Formato probado de punta a punta con render real. Orden de puertas: el de `SKILL.md` («Orden exacto de las puertas»).

## Antes de publicar: audiencia
YouTube pregunta si el video es contenido para niños, y la respuesta depende de cada short. Si va dirigido a niños
(tema, personajes, lenguaje, miniatura), márcalo como contenido para niños; si va a adolescentes o adultos, que se note
en el tema y el tono. Los personajes animados cuentan como señal. Criterio de YouTube:
https://support.google.com/youtube/answer/9528076

## Marca de terceros
Roblox es una marca de Roblox Corporation. No uses su logo en el video ni en la miniatura, y no presentes tu canal ni tu
short como oficiales, patrocinados o aprobados por Roblox.

## Crear un short

```bash
python3 pipeline/studio.py new router-enfermo --format roblox
python3 pipeline/studio.py guion router-enfermo
python3 pipeline/studio.py lint router-enfermo
```

También funciona `new router-enfermo roblox`. Crea `meta.json` con `formato: roblox`, `estilo: roblox` y `ficcion: true`, un guion original de 116 palabras, un guion gráfico editable de 40 planos / 48 s y `escenas.py`, que dibuja cada plano a partir de su ficha. Revisa y adapta ese guion gráfico a la acción antes de renderizar.

Cada plano dice en qué palabra del guion empieza y acaba (`start_word` y `end_word`), y `shot_plan` pone los segundos con tu voz: el ejemplo cuadra solo con voces de 2 a 3,2 palabras por segundo, de 36 a 60 s. Si cambias el guion, cambia esos números, o quítalos y escribe `start_s` y `end_s`.

Graba la voz y alinea sus palabras en `words.json`, igual que en el pipeline existente. El formato admite varias voces ya mezcladas en un único audio. No uses los tiempos sintéticos de la demo como alineación de una grabación real.

```bash
python3 pipeline/studio.py shot_plan router-enfermo
python3 pipeline/studio.py stills router-enfermo
# Revisa los stills con el flujo habitual de tu instalación.
python3 pipeline/studio.py revisar router-enfermo
python3 pipeline/studio.py auditar router-enfermo --etapa stills --revisor   # luego --parchear N y --gate
python3 pipeline/studio.py storyboard router-enfermo
python3 pipeline/studio.py aprobar router-enfermo --sin-clay --nota "stills revisados"   # o `clay` y luego `aprobar`
python3 pipeline/studio.py shot_plan router-enfermo     # plan_check en verde
python3 pipeline/studio.py audio router-enfermo
python3 pipeline/studio.py render router-enfermo        # en la nube: cloud_pack + cloud_box.sh + `recibir router-enfermo <tar> --final`
python3 pipeline/studio.py armar router-enfermo
python3 pipeline/studio.py qa router-enfermo
python3 pipeline/studio.py final router-enfermo
```

`revisar` conserva el revisor independiente del pipeline existente; puede utilizar un servicio externo según tu instalación. `render` prepara las 17 texturas locales automáticamente; `armar`, `qa` y `final` ejecutan el gate Roblox. Los formatos anteriores conservan su ruta.

## Contrato visual

| Elemento | Especificación |
|---|---|
| Imagen | EEVEE, 1080×1920 nativo, 30 fps, sin PSX ni escalado |
| Cuerpo | Cabeza cilíndrica redondeada Ø1,2 × alto 1,2; torso 2 ancho × 2 alto × 1 fondo; miembros 1 × 2 × 1 |
| Articulación | Pivotes en hombros y caderas, miembros rígidos; transiciones ease-out de 3–6 cuadros |
| Cámara | 18–24 mm, cerca y frecuentemente baja; push-in de 3–6 cuadros; reacción en primerísimo plano |
| Ritmo | 30–60 planos en 35–60 s; mediana 0,8–1,6 s; objetivo individual 0,8–1,5 s |
| Color | Saturación HSV media ≥0,35; luma BT.601 media 0,40–0,70 |
| Subtítulos | 1–4 palabras, blanco bold, contorno negro de 4 px o más y sombra, centro al 74,7 % |
| Gritos | Entre «» o en MAYÚSCULAS en `say.txt`: texto rojo y mayúsculas. Las siglas (TV, PC, VIP) no cuentan: si quieres que una grite, ponla entre «» |

Los ejes del kit son X = ancho, Y = fondo, Z = alto. Por eso `DIMENSIONES['torso']` vale `(2, 1, 2)`. El personaje mira hacia −Y. `loc` indica el suelo bajo sus pies; su raíz está dos unidades más arriba, en las caderas. El preset configura un sensor vertical para conservar el encuadre 9:16 con gran angular.

La iluminación usa luces de área cálidas. El suelo tiene veta procedural y baja rugosidad; el kit activa SSR donde exista y trazado en pantalla en EEVEE nuevo. El soporte real y la intensidad de los reflejos deben comprobarse en la versión de Blender utilizada.

## Escribir escenas

`build_shots.py` selecciona `kit_roblox` cuando recibe `--format roblox`. El contrato sigue siendo `plano_N(kit, shot)` o `PLANOS = {1: función, ...}`. El builder limpia la escena, inicializa el tiempo y aplica los ajustes de render después de construir cada plano.

```python
def plano_1(kit, shot):
    kit.sala()
    noob = kit.personaje('noob', expresion='sorpresa')
    kit.pose(noob, 'neutra', cuadros=0)
    kit.pose(noob, 'brazos_arriba', u=.2, cuadros=4)
    kit.saltar(noob, altura=1.4)
    kit.camara(desde=(3, -5, 2.5), mira=(0, 0, 3), lente=20, push=.2)
```

| API | Opciones |
|---|---|
| `personaje(nombre, loc, ropa, pelo, expresion, rot)` | Presets `noob`, `pro`, `mama`, `hacker`, `agente`; `rot` en grados alrededor de Z |
| `ropa` | `blanca` (emblema original), `cuadros` (verde), `mom` (morado), `traje` (corbata roja), `hacker` (lluvia binaria verde) |
| `pelo` | `marron` con flequillo, `trenzas` rojas, `capucha` negra, `gorra`, `ninguno` |
| `cara(persona, expresion)` | Cambia el decal al construir un plano |
| Expresiones | `neutra`, `sonrisa`, `sorpresa`, `grito`, `malvada`, `llanto`, `ojos_blancos`, `estornudo`, `enfado`, `presumido`, `asustado`, `dormido` |
| `pose(persona, nombre, u=0, cuadros=4)` | `neutra`, `brazos_arriba`, `agacharse`, `correr_a`, `correr_b`, `tumbarse`, `sostener`, `abrazar`, `senalar` (apunta hacia donde mira); `cuadros=0` fija la pose inicial |
| `pose(..., 'tumbarse', altura_mueble=...)` | Tumba todo el cuerpo boca arriba sobre la superficie indicada, con la cabeza hacia el fondo (+Y); con `rot=90`, hacia la izquierda (−X). `brazos='abrazar'` cruza los brazos sobre lo que tenga en el pecho |
| `saltar(persona, u0=.1, u1=.85, altura=1.4, desplazamiento=(0,0,0))` | Arco parabólico horneado por cuadro; con `desplazamiento` cae en otro punto |
| `correr(persona, desplazamiento=(0,-2,0), paso=6, brazos=None)` | Alterna piernas y brazos con desplazamiento de raíz. `brazos='sostener'` deja quietos los brazos para llevar algo en las manos |
| `reaccion(persona)` | Primerísimo plano siguiendo la orientación de la cara, incluso tumbada |
| Sets | `sala()`, `dormitorio()`, `cocina()`, `patio()`; devuelven dónde está cada mueble y a qué altura (tabla de abajo) |
| `router(persona, loc, luz, senal, aplastado, pecho)` | En las manos con la pose `sostener` (también al correr y al saltar), contra el pecho con `pecho=True` o suelto en `loc`. `luz` es el color de los LED, `senal` dibuja de 0 a 3 ondas y `aplastado` le dobla las antenas |
| `fuego(loc, radio=.8)` | Anillo de llamas apoyado en `loc`, por ejemplo en `hornillo` |

| Set | Muebles: `[x, y, alto]` | Ocupado en el suelo |
|---|---|---|
| `sala` | `sofa` [-5, 2.6, 1.4], `libreria` [6, 5, 4.68], `barbero` [5, -2, 1.7] | sofá: x de −8 a −2, y de 2 a 4; estantería: x de 3 a 9, y de 4,4 a 5,6 |
| `dormitorio` | `cama` [0, 4, 1.82], `almohada` [-1.2, 6, 1.93] | cama: x de −2,5 a 2,5, y de 1 a 7 |
| `cocina` | `mesa` [0, 0, 2.53], `hornillo` [-2, 5.95, 2.64] | mesa: x de −2,5 a 2,5, y de −1,5 a 1,5; encimera: y desde 4,8 |
| `patio` | `sofa` [8.2, 0.6, 1.4] | sofá: x de 5 a 11, y de 0 a 2; árboles en [−6, 4], [6, 5] y [−7, −4] |

El suelo está a altura 0 y el centro es [0, 0]. Un personaje ocupa 4 de ancho con los brazos y 5,2 de alto. Tumbado cabe en `cama`, `mesa`, `libreria`, `sofa` o en el suelo; `almohada`, `hornillo` y `barbero` son para el router.

La sala incluye parquet, alfombra roja de anillos blancos, libros de colores, sofá rojo, sillón de barbero, ventanas con cielo y árboles, lámpara y alfombra blanca con mechones. Los accesorios, las caras y la ropa se generan por código. No se usan las referencias como texturas ni se distribuyen sus cuadros con los assets.

### Las fichas de `plan.json`

El `escenas.py` que trae `new` ya sabe dibujar cualquier plano leyendo su ficha, así que para empezar basta con cambiar el plan. Solo hay que tocar Python para una acción que no esté aquí.

| Clave | Qué hace |
|---|---|
| `set` | `sala`, `dormitorio`, `cocina` o `patio` |
| `personaje`, `cara`, `accion`, `posicion`, `rot`, `ropa`, `pelo` | Quién sale, cómo y hacia dónde mira. `accion` es una pose de la tabla, `saltar` o `correr`. Para estas dos, `hacia` es cuánto se mueve: `[x, y, z]`; sin él, corre 2 unidades hacia donde mira y salta en el sitio. Sin `posicion` está en el centro (en la cocina, delante de la mesa) |
| `mueble` | Dónde se tumba: un mueble del set o `[x, y, alto]`. Sin él, en su `posicion`; sin ninguna de las dos, en el primer mueble del set (`sofa`, `cama`, `mesa`) |
| `otros` | Más personajes en el mismo plano: una lista con esas mismas claves, cada uno con su `posicion` |
| `objeto`, `router_en`, `estado`, `fuego` | El router en las manos (`objeto: "router"`) o sobre un mueble (`router_en`); `estado` es `sano`, `enfermo`, `aplastado` o `curado`; `fuego` enciende llamas en un mueble. Con el router en las manos los brazos no hacen otra cosa: `senalar`, `abrazar` o `brazos_arriba` se dibujan como `sostener` |
| `cam_type` | `close` usa el primerísimo plano de la cara, y no sigue a quien corre o salta. Con cualquier otro mandan `desde`, `mira` y `lente` (18–24); sin `desde` ni `mira`, la cámara encuadra al personaje |
| `push` | Cuánto se acerca la cámara, también en `close`: 0,15 si no lo pones, 0 = cámara quieta |
| `lugar`, `tipo`, `camara`, `angulo` | No cambian el dibujo: los lee `qa_variedad` (límites abajo). `tipo`: `general`, `medio`, `primer_plano`, `inserto`, `contraplano` o `pov`. `camara`: `fija`, `travelling`, `paneo`, `dolly`, `orbita` o `mano`; sin ella cuenta como fija |

`qa_variedad` pide al menos 5 lugares, ninguno con más del 40 % del tiempo; como mucho un 70 % de planos con cámara fija; al menos 3 tipos de plano y ninguno en más de la mitad; y que dos planos seguidos no repitan lugar, tipo, cámara y ángulo a la vez (si es a propósito, ponle `"continuidad": true` al segundo). Con las fotos fijas hechas, también mide cuántas se parecen demasiado.

Antes de renderizar, mira las fotos fijas: un mueble en primer término puede tapar al personaje. Si pasa, mueve la cámara (`desde`) al otro lado del mueble o súbela.

## Guion y palabras

Plantilla: gancho (0–3 s), reto del noob (3–12 s), escalada del pro/hacker (12–30 s), entrada de mamá (30–42 s), remate (42–50 s). Escribe 100–140 palabras con diálogo y onomatopeyas: una voz normal dice unas 2,8 por segundo, así que 100 son 36 s y 140 son 50 s. No pongas nombres de hablantes ni indicaciones escénicas en `say.txt` salvo que se pronuncien; esas notas van en `plan.json`.

```bash
python3 pipeline/lint_es.py shorts/router-enfermo/say.txt --formato roblox --duration 48 --strict
```

`plan_check` acepta diálogos y cortes de reacción entre palabras. Para ficción explícita no exige fuentes inventadas: conserva `facts.md` como nota de ficción. Si introduces afirmaciones reales, escribe sus fuentes y cambia `ficcion` a `false`. El gate de planificación exige 30–60 planos, mediana 0,8–1,6 s, duración total 35–60 s y ningún plano menor de 0,35 s o mayor de 3 s.

Ejemplo 1: el router está enfermo (116 palabras). Es el que trae `new`, con su plan de 40 planos.

```text
El noob saltó al sofá y aplastó el router de mamá. Si ella se enteraba, lo mandaba a dormir al patio. Así que acostó al router en la cama y lo declaró enfermo. El pro presumió de ser médico de routers. Pero no tenía ni idea, y se lo pasó al hacker. El hacker prometió bajarle la fiebre poniéndolo al fuego. «NO RESPIRA», gritó el noob. Entonces entró mamá, y los tres se señalaron entre sí. Como nadie confesaba, el hacker juró que era contagioso. Para demostrarlo, el noob se desmayó sobre la mesa. Así que mamá los puso en cuarentena. Ahora los tres duermen en el patio, y ella, en la cama, abrazada al router.
```

Ejemplo 2: el desayuno.

```text
El noob quiere preparar el mejor desayuno de la casa. Pone una tostada sobre la mesa y anuncia: listo, soy un chef. El pro aparece con una torre enorme de pan. El hacker pulsa su teclado y presume de haber multiplicado las tostadas. Pero la torre empieza a inclinarse. Mamá entra justo cuando todos levantan los brazos para sostenerla. «NO LA SUELTES». El noob estornuda y el desayuno termina encima de la silla. Mamá mira el desastre y pregunta quién pidió una silla con mantequilla. El hacker cierra la computadora. El pro señala al noob. Él sonríe: por lo menos está calentita.
```

Ejemplo 3: la carrera.

```text
El pro reta al noob a cruzar el patio sin tocar el césped. El noob coloca dos cojines y avanza dando saltos pequeños. El hacker se burla y promete llegar primero sin levantarse de la silla. Pulsa una tecla, pero la silla gira sobre sí misma. Mamá abre la ventana y pregunta qué está pasando. «ESTAMOS ENTRENANDO». El pro corre, tropieza con un cojín y aterriza sentado junto al hacker. El noob llega despacio hasta la puerta y celebra su victoria. Mamá levanta una escoba: perfecto, el premio es limpiar el patio. Los otros dos empiezan a celebrar haber perdido.
```

`words.json` contiene una palabra por entrada: `{"word": "hola", "start": 0.0, "end": 0.4}`. El acabado compara la voz con `say.txt` sin mirar puntuación ni acentos: el subtítulo toma la ortografía del guion, y los gritos salen en rojo y sin comillas aunque el alineador haya quitado las mayúsculas. Si alguna palabra no coincide (whisper escribe «99» donde el guion dice «noventa y nueve»), se queda la de la voz y sale un `AVISO:` con las diferencias; si no te sirve, corrige `words.json`. Si coincide menos del 90 %, la voz es de otro guion: falla y pide realinear. También admite `shout: true` cuando ejecutas el acabado sin `say.txt`.

Cada subtítulo entra 0,07 s antes de su primera palabra y se queda hasta el siguiente. Una pausa de 0,35 s o más cierra la frase: nunca junta en un mismo subtítulo palabras de los dos lados. Los intervalos son semiabiertos (`start ≤ tiempo < end`). Si el audio excede los frames, el acabado falla: amplía y vuelve a renderizar el último plano. No congela una imagen para ocultar el desfase.

## Gate medible

```bash
python3 pipeline/qa_roblox.py shorts/router-enfermo/router-enfermo_final.mp4 \
  --shots shorts/router-enfermo/shots.json --json
```

Devuelve `PASA`/`FALLA` y código 0/1. Decodifica **todos** los cuadros, calcula medias de color sobre el cuadro completo y busca grupos de glifos blancos/rojos junto a bordes oscuros en la franja 60–80%. La proporción de cuadros con texto debe ser ≥80%. Es un detector visual heurístico: no lee el texto ni demuestra que coincida con la voz. Puede fallar ante tipografía inusual o confundir detalles de una escena; los tests incluyen bloques sólidos y texto fuera de franja como negativos.

Con `--shots`, el ritmo se mide sobre un plan contiguo que cubra todo el vídeo; esto no verifica por sí mismo que el montaje respete cada corte declarado. Sin plan, estima cortes por diferencias visuales (MAD RGB >0,10, separación mínima 0,35 s), excluyendo la banda de subtítulos. Un movimiento brusco puede contarse como corte y dos planos parecidos pueden confundirse. Las referencias a 1 fps solo permiten una precisión de 1 segundo: no revelan los cortes originales subsegundo.

## Premium (mundo 3D)

Modo opcional para cuando el short merece más render. El roblox normal no cambia.

```bash
python3 pipeline/studio.py new mi-short roblox --premium
```

Crea un short `roblox-premium` con un ejemplo completo que funciona tal cual («En este mundo, los árboles caminan»): guion, plan de 6 planos y `escenas.py`.

| | Roblox normal | Premium |
|---|---|---|
| Imagen | 9:16, 1080×1920, EEVEE | 3:4, 1080×1440, Cycles + reducción de ruido |
| Mundo | kit de bloques | cielo HDRI, texturas fotográficas, 12 modelos reales, bosque y aldea hasta el horizonte |
| Cámara | 30–60 planos cortos | 4–12 planos largos que nunca se detienen |
| Personajes | R6 | R6 con ropa 3D, multitudes y 312 movimientos |
| Subtítulos | hasta 4 palabras | una palabra |
| Música | la del skill | tema propio `musica-cc0/premium/aldea_curiosa.wav` |

**Requisitos.** Una GPU NVIDIA (en la nube o propia) y unos 450 MB de descargas CC0 de Poly Haven la primera vez. `setup/descargar_mundo.py` los baja (`--dry-run` para ver la lista); `cloud_box.sh` lo hace solo. En una Mac se puede renderizar, pero tarda mucho.

**Guion.** «En este mundo, <regla rara>» → ejemplos → «solo hay una regla» → «pero lo raro es…» → héroe (el más débil) → suceso → giro → el final vuelve al principio. Solo narrador, 70–140 palabras, 26–45 s. La historia es ficción y se declara en `facts.md`.

**Escenas.** `escenas.py` define `plano_N(k, shot)`. Cada plano empieza con `k.mundo('dia'|'atardecer'|'noche')` y termina con `k.camara(claves)`.

| Función | Para qué |
|---|---|
| `k.casa`, `k.modelo`, `k.letrero`, `k.cuerda`, `k.estaca` | construir el sitio |
| `k.arbol`, `k.caminar_arbol`, `k.levantar_arbol` | árboles que caminan |
| `k.persona`, `k.heroe`, `k.al_azar` | personajes |
| `k.actua`, `k.recorrer`, `k.cara`, `k.mirar` | actuación |
| `k.multitud` | público instanciado |
| `k.hojas`, `k.luciernagas`, `k.polvo` | aire y efectos |
| `k.camara`, `cm.empuje`, `cm.grua`, `cm.orbita` | cámara (claves `u, pos, mira, lente`; `u` es el tiempo del plano; con solo 2 claves hay freno suave) |

Los movimientos están en `blender/movimientos_premium.py` (`NOMBRES`): 52 básicos, cada uno con `_espejo`, `_rapido`, `_lento`, `_amplio` y `_suave`.

**Flujo.** Es el de siempre: `voz` → `cortar` → `shot_plan` → stills → `revisar` → `storyboard` → `aprobar` → `audio` → render → `armar` → `qa` → `final`. El render en la nube está en [render-nube.md](render-nube.md): los stills y los cuadros salen con `cloud_box.sh` y vuelven con `studio.py recibir`.

**Gate `qa_premium_roblox`.** Reemplaza a `qa_roblox`:

- la cámara se mueve en al menos el 97 % de los cuadros, sin tirones;
- el héroe mide al menos 12 % del alto del cuadro en el still y está dentro;
- el video es 1080×1440 y el color tiene negros, blancos, contraste y saturación dentro de rango.
