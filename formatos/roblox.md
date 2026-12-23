# Roblox: historias con personajes de bloques

Construye una historia de ficción con noob, pro, hacker y mamá: un reto, una escalada y un remate visible. El kit genera cuerpos R6, caras, ropa y escenarios propios. No necesitas descargar modelos ni instalar Pillow dentro de Blender.

Formato probado de punta a punta con render real. Orden de puertas: el de `SKILL.md` («Orden exacto de las puertas»).

## Crear un short

```bash
python3 pipeline/studio.py new escondite --format roblox
python3 pipeline/studio.py guion escondite
python3 pipeline/studio.py lint escondite
```

También funciona `new escondite roblox`. Crea `meta.json` con `formato: roblox`, `estilo: roblox` y `ficcion: true`, un guion original de 101 palabras, un guion gráfico editable de 40 planos / 48 s y `escenas.py`. Revisa y adapta ese guion gráfico a la acción antes de renderizar. Los tiempos iniciales son una plantilla: ajústalos a tu grabación.

Graba la voz y alinea sus palabras en `words.json`, igual que en el pipeline existente. El formato admite varias voces ya mezcladas en un único audio. No uses los tiempos sintéticos de la demo como alineación de una grabación real.

```bash
python3 pipeline/studio.py shot_plan escondite
python3 pipeline/studio.py stills escondite
# Revisa los stills con el flujo habitual de tu instalación.
python3 pipeline/studio.py revisar escondite
python3 pipeline/studio.py auditar escondite --etapa stills --revisor   # luego --parchear N y --gate
python3 pipeline/studio.py storyboard escondite
python3 pipeline/studio.py aprobar escondite --sin-clay --nota "stills revisados"   # o `clay` y luego `aprobar`
python3 pipeline/studio.py shot_plan escondite     # plan_check en verde
python3 pipeline/studio.py audio escondite
python3 pipeline/studio.py render escondite        # en la nube: cloud_pack + cloud_box.sh + `recibir escondite <tar> --final`
python3 pipeline/studio.py armar escondite
python3 pipeline/studio.py qa escondite
python3 pipeline/studio.py final escondite
```

`revisar` conserva el revisor independiente del pipeline existente; puede utilizar un servicio externo según tu instalación. `render` prepara las 17 texturas locales automáticamente; `armar`, `qa` y `final` ejecutan el gate Roblox. Los formatos anteriores conservan su ruta.

## Contrato visual

| Elemento | Especificación |
|---|---|
| Imagen | EEVEE, 1080×1920 nativo, 30 fps, sin PSX ni escalado |
| Cuerpo | Cabeza cilíndrica redondeada Ø1,2 × alto 1,2; torso 2 ancho × 2 alto × 1 fondo; miembros 1 × 2 × 1 |
| Articulación | Pivotes en hombros y caderas, miembros rígidos; transiciones ease-out de 3–6 cuadros |
| Cámara | 18–24 mm, cerca y frecuentemente baja; push-in de 3–6 cuadros; reacción en primerísimo plano |
| Ritmo | 30–60 planos en 45–60 s; mediana 0,8–1,6 s; objetivo individual 0,8–1,5 s |
| Color | Saturación HSV media ≥0,35; luma BT.601 media 0,40–0,70 |
| Subtítulos | 1–3 palabras, blanco bold, contorno negro de 2 px y sombra, centro al 70% |
| Gritos | Entre «» o en MAYÚSCULAS en `say.txt`: texto rojo y mayúsculas |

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
| `pose(persona, nombre, u=0, cuadros=4)` | `neutra`, `brazos_arriba`, `agacharse`, `correr_a`, `correr_b`, `tumbarse`, `sostener`, `senalar`; `cuadros=0` fija la pose inicial |
| `pose(..., 'tumbarse', altura_mueble=...)` | Tumba todo el cuerpo sobre la superficie indicada; gira la raíz para orientar el cuerpo a lo largo del mueble |
| `saltar(persona, u0=.1, u1=.85, altura=1.4)` | Arco parabólico horneado por cuadro |
| `correr(persona, desplazamiento=(0,-2,0), paso=6)` | Alterna piernas y brazos con desplazamiento de raíz |
| `reaccion(persona)` | Primerísimo plano siguiendo la orientación de la cara, incluso tumbada |
| Sets | `sala()`, `dormitorio()`, `cocina()`, `patio()`; devuelven posiciones y alturas de muebles |
| Utilería | `router(persona)` junto a pose `sostener` |

La sala incluye parquet, alfombra roja de anillos blancos, libros de colores, sofá rojo, sillón de barbero, ventanas con cielo y árboles, lámpara y alfombra blanca con mechones. Los accesorios, las caras y la ropa se generan por código. No se usan las referencias como texturas ni se distribuyen sus cuadros con los assets.

## Guion y palabras

Plantilla: gancho (0–3 s), reto del noob (3–12 s), escalada del pro/hacker (12–30 s), entrada de mamá (30–42 s), remate (42–50 s). Escribe 70–140 palabras con diálogo y onomatopeyas. No pongas nombres de hablantes ni indicaciones escénicas en `say.txt` salvo que se pronuncien; esas notas van en `plan.json`.

```bash
python3 pipeline/lint_es.py shorts/escondite/say.txt --formato roblox --duration 48 --strict
```

`plan_check` acepta diálogos y cortes de reacción entre palabras. Para ficción explícita no exige fuentes inventadas: conserva `facts.md` como nota de ficción. Si introduces afirmaciones reales, escribe sus fuentes y cambia `ficcion` a `false`. El gate de planificación exige 30–60 planos, mediana 0,8–1,6 s, duración total 45–60 s y ningún plano menor de 0,35 s o mayor de 3 s.

Ejemplo 1: el escondite (101 palabras).

```text
El noob presume de su nuevo escondite. Dice que nadie podrá encontrarlo detrás del sofá. El pro se ríe y salta encima de la librería. Allí se queda tan quieto que parece otro libro. El hacker promete superar a los dos y apaga todas las pantallas. Mamá entra en la sala con una sola pregunta: ¿quién dejó la cocina así? Nadie responde. Entonces se oye un estornudo desde el estante. «TE ENCONTRÉ». El pro cae sobre la alfombra y señala al hacker. Mamá sonríe, levanta el router y dice: ahora voy a esconder yo internet. Los tres salen corriendo a limpiar.
```

Ejemplo 2: el desayuno.

```text
El noob quiere preparar el mejor desayuno de la casa. Pone una tostada sobre la mesa y anuncia: listo, soy un chef. El pro aparece con una torre enorme de pan. El hacker pulsa su teclado y presume de haber multiplicado las tostadas. Pero la torre empieza a inclinarse. Mamá entra justo cuando todos levantan los brazos para sostenerla. «NO LA SUELTES». El noob estornuda y el desayuno termina encima del sillón. Mamá mira el desastre y pregunta quién pidió una silla con mantequilla. El hacker cierra el ordenador. El pro señala al noob. Él sonríe: por lo menos está calentita.
```

Ejemplo 3: la carrera.

```text
El pro reta al noob a cruzar el patio sin tocar el césped. El noob coloca dos cojines y avanza dando saltos pequeños. El hacker se burla y promete llegar primero sin levantarse de la silla. Pulsa una tecla, pero la silla gira sobre sí misma. Mamá abre la ventana y pregunta qué está pasando. «ESTAMOS ENTRENANDO». El pro corre, tropieza con un cojín y aterriza sentado junto al hacker. El noob llega despacio hasta la puerta y celebra su victoria. Mamá levanta una escoba: perfecto, el premio es limpiar el patio. Los otros dos empiezan a celebrar haber perdido.
```

`words.json` contiene una palabra por entrada: `{"word": "hola", "start": 0.0, "end": 0.4}`. El acabado compara la secuencia con `say.txt` ignorando puntuación y acentos para recuperar los gritos aunque el alineador haya eliminado mayúsculas/comillas. Si cambia una palabra o la cantidad, falla y pide realinear. También admite `shout: true` cuando ejecutas el acabado sin `say.txt`.

No extiende texto sobre silencios mayores de 0,25 s. Los subtítulos conservan intervalos semiabiertos (`start ≤ tiempo < end`). Si el audio excede los frames, el acabado falla: amplía y vuelve a renderizar el último plano. No congela una imagen para ocultar el desfase.

## Gate medible

```bash
python3 pipeline/qa_roblox.py shorts/escondite/escondite_final.mp4 \
  --shots shorts/escondite/shots.json --json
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
| Subtítulos | hasta 3 palabras | una palabra |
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
