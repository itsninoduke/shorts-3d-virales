# Micro-drama cinematográfico con giro

Uno a tres personajes (máximo tres con diálogo), luz de película, grano de 35 mm y profundidad de campo corta. Diálogo breve en español entre comillas dobles. El giro cambia el significado de un objeto o gesto que ya vimos.

Short de 25–60 s: 8–16 planos de 1,3–5 s, 4 o más lugares, plano y contraplano en los diálogos. Gancho → tensión → `[GIRO]` → remate.
El título-pie ocupa una línea en el guion. No hay Blender en este flujo.

Estilo global literal de `biblia.json`:

> 35mm film, 1990s romantic drama, Kodak Portra grain, shallow depth of field

## Por qué este formato es más estricto

Un micro-drama hecho con IA en diciembre salió con los mismos fondos en casi todos los planos (355 planos
sacados de 56 fotos, una foto en 48 planos, 6 de 12 escenas en el mismo taller, prompts de unas 100 palabras)
y no se podía publicar. Por eso `lint` y `montar` ahora **fallan** si:

- Dos planos usan la misma imagen como fotograma inicial (salvo `continuidad: true` en el segundo).
- La biblia tiene menos de **4 lugares**, o algún lugar no tiene **2-3 ángulos** de referencia.
- Falta `lugar`, `tipo`, `camara` o `angulo` en algún plano.
- Un lugar ocupa más del 40 % del tiempo, un `tipo` de plano más del 50 % de los planos o la cámara es `fija` en más del 70 %.
- Dos planos seguidos tienen el mismo lugar, tipo y cámara sin `continuidad: true`.
- Hablan dos personajes en un lugar y no hay ningún plano `contraplano` en él.
- Los fotogramas ya generados tienen gemelos (dHash 16×16 ≤ 10 en más del 15 %, o el mismo fondo en 3 planos).

Los umbrales están en `pipeline/ia_video/variedad_ia.json`. No los aflojes.
Comprobación suelta: `python3 pipeline/ia_video/variedad_ia.py shorts/mi-historia` (con los fotogramas ya
generados) o `... plan_calco.json` (sobre el plan de un calco).

## Prepara el short localmente

**Antes de gastar créditos** corre `setup/check.py`. Si sale la fila «mediapipe», instálalo como dice: `qa` y `final` lo usan para
medir la boca de los personajes, y sin él el video no llega al final. La primera vez se baja solo el modelo de caras (3,8 MB).

Ejecuta desde la raíz del proyecto:

```bash
python3 pipeline/studio.py new mi-historia --format micro-drama-cine
python3 pipeline/studio.py guion mi-historia
# Edita shorts/mi-historia/guion.md, biblia.json y planos.json.
python3 pipeline/studio.py lint mi-historia
python3 pipeline/lint_es.py shorts/mi-historia/guion.md --formato micro-historia
python3 pipeline/studio.py prompts mi-historia
python3 pipeline/studio.py estimar mi-historia
```

`new` no sobrescribe carpetas. Crea también `meta.json`, `referencias/`, `imagenes/`,
`clips/` y `voces/`. La plantilla es una historia completa de 10 planos y 29 s con 4 lugares: adáptala
antes de generar. El lint valida los JSON, la variedad y su correspondencia con el guion; el lint directo
comprueba la estructura Markdown. La detección de acción en presente es una lista explícita de verbos
(`common.ACTION`), no una revisión literaria. Revisa que el gancho se entienda sin conocer al personaje.

### Biblia

Cada personaje tiene edad, rasgos, ropa, paleta, `descripcion_fija` y `referencia`. **`descripcion_fija` es el
texto canónico** que se pega tal cual en todos los prompts: no lo reformules entre planos.

Cada **lugar** (mínimo 4) tiene rasgos, paleta, `descripcion_fija`, `referencia`, `luz` (opcional) y `angulos`:
2-3 entradas `{"id": "cocina_a1", "desc": "desde la puerta hacia la ventana", "referencia": "referencias/cocina_a1.png"}`.
Cada ángulo es una imagen de referencia que se genera una vez y se reutiliza en varios planos.

Campos opcionales que `prompts.py` lee:

- `estilo_prompt`: tono y mundo del estilo, en inglés (si falta, usa `estilo_global`). `estilo_global` sigue siendo la frase fija del formato.
- `operador` (`nombre`, `lentes`, `soporte`), `luz_60_30_10` (dominante / secundario / acento) y `negativos`.
- `props`: objetos con `desc` y `referencia` (un lazo, una caja, un anillo). `extras`: personajes secundarios o grupos (`desc`, `referencia`).
- En cada personaje, `element` (nombre del Element de Higgsfield) y `voz` (ficha de voz en inglés para el prompt).

### Plan de planos

`planos.json` contiene `formato`, `titulo_pie`, `modelo_imagen`, `modelo_video`, `musica_emocion`,
`resolucion_video` (`480p`, `720p` o `1080p`; por defecto `720p`), `escena_prueba` y la lista `planos`.
Cada plano tiene:

- `plano`: entero consecutivo desde 1; `personajes`: IDs de la biblia; `lugar`: ID.
- **`tipo`**: `general`, `medio`, `primer_plano`, `inserto`, `contraplano` o `pov`.
- **`camara`**: el movimiento, uno de `fija`, `travelling`, `paneo`, `dolly`, `orbita`, `mano`.
- **`angulo`**: `normal`, `picado`, `contrapicado`, `cenital` o `holandes`.
- `angulo_lugar`: ID de uno de los ángulos del lugar (si falta, usa el primero). `encuadre`: texto libre del movimiento o la composición.
- `accion`: acción visible en presente; `emocion`; `duracion`: **1,3–5 s**, múltiplo de 1/30 s.
- `arco`: `gancho`, `tension`, `giro` o `remate`. En el Markdown, el giro se marca `[GIRO]`.
- `transicion`: `corte` por defecto o `fundido` **al entrar** desde el plano anterior (solapa 6 cuadros, 0,2 s).
- Opcionales: `continuidad` (true si sigue la misma toma que el plano anterior), `props` y `extras` (IDs de la biblia),
  `lente`, `actuacion`, `fisica`, `sonido` (afinan el prompt), `fotograma_inicial` (por defecto `imagenes/NN.png`),
  `modelo_video` por plano, `voz` (WAV local), `dialogos` y `narracion` (voz en off que ninguna boca dice:
  `{"texto":"Nadie contestó.","inicio":0.5,"fin":2.5}`).
- Generación multi-plano: `generacion` (`G1`, `G2`…), `recorte_inicio` y `duracion_generacion`. Ver más abajo.

Total de **25–60 s**, 8–16 planos y como máximo **3 personajes con diálogo**. Cada diálogo es
`{"personaje":"ana","texto":"\"Hola.\"","inicio":0.5,"fin":3.5}`; los tiempos son relativos al plano y cada intervención
lleva hasta 20 palabras. El WAV opcional debe estar alineado desde el segundo 0 del plano.

### Generaciones: varios planos en un solo clip

Seedance admite varios cortes dentro de una generación. Marca con el mismo `generacion` los planos consecutivos
que salen de un clip: el `recorte_inicio` de cada uno es la suma de los anteriores (0, 3,5, 6…) y todos
comparten `duracion_generacion` (4–30 s; puede sobrar una cola). El clip se guarda en `clips/G1.mp4` y el
montaje recorta cada plano de ese clip. Un plano sin `generacion` usa `clips/NN.mp4`. Cada plano sigue teniendo su
propio fotograma inicial nuevo (es el storyboard), aunque la generación solo use el del primer plano.

## Prompts largos con `director-cinematico`

`studio.py prompts` escribe **un prompt por generación** en `prompts/G1.txt` (y todo junto en `prompts.json`) con las
secciones de la skill `director-cinematico`: SCENE CONTEXT, SHOT JOB, ACTIVE REFERENCES (con CHARACTER ACTING),
LOCATION MAP, FIRST FRAME AND SPATIAL BLOCKING, FORMAT MODE, OPTICS, CAMERA, ACTION TIMING (un tramo por plano,
con `HARD CUT.` entre ellos), PHYSICS, LIGHTING, AUDIO, STYLE, QUALITY y POSITIVE CONSTRAINTS. Un prompt de 1.400
palabras o más es lo normal: **ya no hay tope de 120 palabras** (ese tope formó parte del fallo de diciembre).
El prompt va en inglés; las descripciones de la biblia y los diálogos entran literalmente.

Si tienes la skill instalada (`~/.claude/skills/director-cinematico/scripts/qa_prompt.py`), cada prompt pasa por
su gate y el resultado queda en `prompts.json` (`qa_prompt`). Si no la tienes, `prompts` avisa
(`NO_DISPONIBLE`) y sigue: revisa a mano las secciones y que ACTION TIMING cubra todos los segundos.
Un prompt corto puede fallar el mínimo de palabras: añade `actuacion`, `fisica` y `sonido` al plano, o pasa
`--min-palabras` con un valor menor solo si lo decides tú.

## Estima antes de gastar

`pipeline/ia_video/precios.json` trae las tarifas leídas en Higgsfield el **19-dic-2026**: Seedance 2.5 a
480p 3 cr/s, **720p 7 cr/s** y 1080p 16 cr/s (clips de 4 a 30 s); Nano Banana 3 0,5 cr por imagen (0,75 en 2K);
hoja de personaje con Seedream 5.5 1,5 cr. `verificado_en` y `fuente` van dentro. Las tarifas cambian: comprueba tu cuenta y
edita el archivo (o pasa `--precios ruta/tabla.json`) antes de aprobar. `null` no significa cero: el estimador
devuelve `INCOMPLETO` y total `null`.

`estimado.json` da el **total** (hojas de personaje + referencias + un fotograma inicial por plano + video por
generación), con la escena de prueba (`piloto_con_referencias`) y el `lote_restante`. No incluye reintentos
(cuenta un 30 % más) ni voz Fish. Cada repetición requiere recalcular y pedir aprobación.

## Flujo: escena de prueba → aprobación → lote

1. `prompts` y `estimar`. Muestra el total y **pide el «sí» explícito antes de cualquier generación de pago**.
2. Referencias: tras ese sí, crea las pendientes (`referencias_por_generar`) con `generate_image`, espera con
   `jobs_wait`, descárgalas y revisa edad, rasgos, ropa y paleta.
3. **Fotogramas iniciales** de los 10-14 planos (`generate_image`, uno nuevo por plano, con las referencias del plano).
4. `studio.py storyboard mi-historia` arma `storyboard.pdf` (A4 apaisado, 6 viñetas por página, con portada: variedad,
   lugares y estimado) y `storyboard.jpg` (mosaico 9:16 para el móvil) **con esos fotogramas**. Mira que ningún fondo se repita.
5. **Escena de prueba**: la generación `escena_prueba` (un lugar, 3 planos). Lanza solo esa con `generate_video`,
   descárgala en `clips/G2.mp4` y muéstrala junto al storyboard y al estimado.
6. Solo con el «sí» del usuario: `studio.py aprobar mi-historia` escribe `aprobado.json` (exige storyboard, estimado
   completo, todos los fotogramas y la escena de prueba). **Sin `aprobado.json` el lote y `montar` no corren.**
   Si cambias `planos.json`, `biblia.json` o `guion.md` después, la aprobación caduca.
7. `studio.py lote mi-historia` lista lo que falta (`lote.json`). Lanza las demás generaciones con
   `generate_video` → `jobs_wait`, conservando las referencias, y guarda `clips/G1.mp4`, `clips/G3.mp4`…
   Un clip más corto que el recorte pedido se rechaza al montar.

`nano-banana`, `seedance` y `seedream` son alias locales de la tabla de precios: consulta el esquema del conector MCP y los identificadores vigentes. No pegues `prompts.json` como
argumentos sin adaptarlo. El audio original de los clips se descarta en montaje.
`--sin-aprobacion` existe solo para corridas automáticas explícitas y queda registrado en `.gates/sin_aprobacion.json`.

## Monta y comprueba

```bash
python3 pipeline/studio.py montar mi-historia
# armar y finish son alias compatibles para estos formatos; exigen aprobado.json.
python3 pipeline/studio.py qa mi-historia
python3 pipeline/studio.py final mi-historia
python3 pipeline/studio.py status mi-historia
```

Salida: `shorts/mi-historia/mi-historia_final.mp4`, H.264/AAC, 1080×1920, 30 fps.
Se escala para cubrir 9:16 y se recorta el centro: comprueba que el sujeto no quede
fuera. Se generan `montaje.json`, `mix.wav`, `subs.ass` y `subs.srt`.
Subtítulos del diálogo en **serif blanca pequeña, sin caja** (Source Serif 4, 40 px, sin fondo ni borde grueso, solo una sombra
mínima), alrededor del 68 % de altura, durante sus intervalos y con el mismo reloj que las transiciones.

La música se selecciona por `musica_emocion` (o emoción del primer plano): `humor`,
`ternura`, `tension`, `nostalgia`, `alegria` o `calma`. Se sintetiza localmente si
falta en `recursos/musica-cc0/ia-video/`; es música original CC0, sin descargas.
Las voces se igualan a −18 LUFS antes de mezclar. Con WAV de voz hay ducking por sidechain; sin WAV se baja la cama en los intervalos
de diálogo escrito. Fish es opcional: importa sus WAV ya generados con autorización,
o usa grabaciones propias. `studio.py voz` no llama a Fish para estos formatos.
La mezcla se normaliza en dos pasadas y el AAC final se vuelve a medir a −14 ±1 LUFS.

Primero corre `qa_lipsync.py`, que mide la boca plano por plano. Un plano falla si:

- La boca se mueve cuando nadie habla en el plano, también durante la voz en off.
- Hay un diálogo con `voz` y no se ve la cara, la boca no se mueve con la voz, va más de 0,12 s adelantada o atrasada, o sigue
  abierta en una pausa de más de 0,22 s.
- La cámara se mueve mientras alguien habla.

Vuelve a generar ese plano o pasa la frase a `narracion`. Si el WAV es una risa sin palabras, pon `voz_tipo: "risa"` en el plano.
Después, el gate `qa_historia.py` devuelve **PASA/FALLA, código 0/1**:

- Duración 25–65 s, 8–18 planos detectados en imagen, ninguno mayor de 6 s.
- Duración y transiciones concordantes con `planos.json`; 1080×1920 y 30 fps.
- Similitud del histograma HSV central ≥0,55 entre apariciones del mismo personaje;
  señala personaje y número de los planos raros. No equivale a reconocimiento facial.
- OCR con Tesseract en tres muestras por plano. Solo admite palabras del subtítulo
  activo dentro de su posición; no oculta una franja entera. Sin Tesseract, se omite
  con aviso; si está instalado pero falla, el gate falla.
- Audio −14 ±1 LUFS; el silencio y la ausencia de audio fallan.

`qa` y `final` vuelven a comprobar la variedad de los fotogramas y a medir el archivo; rechazan un montaje anterior a cambios en
el guion, biblia, planos, clips o voces. No publican nada. Inspecciona los resultados
antes de entregar: cortes parecidos, movimientos rápidos, rostros, texto pequeño y
texto que aparece entre las muestras pueden escapar a estas heurísticas.

```bash
python3 pipeline/ia_video/qa_historia.py shorts/mi-historia/mi-historia_final.mp4 --json
# Umbrales explícitos para diagnóstico, documenta cualquier cambio:
python3 pipeline/ia_video/qa_historia.py shorts/mi-historia/mi-historia_final.mp4 --umbral-corte 0.16 --umbral-similitud 0.55
```

## Ejemplos y prueba local

Los ejemplos de abajo son anteriores al endurecimiento de variedad (un solo lugar, sin `tipo` ni `angulo`): sirven para
ver la estructura del guion y pasan solo con `load_project(estricto=False)`. La plantilla de `new` cumple el contrato nuevo.

- [micro-drama-cine-demo](../ejemplos/micro-drama-cine-demo/guion.md): guion, biblia y planos completos.
- [micro-drama-cine-cafe](../ejemplos/micro-drama-cine-cafe/guion.md): guion, biblia y planos completos.
- [micro-drama-cine-maleta](../ejemplos/micro-drama-cine-maleta/guion.md): guion, biblia y planos completos.

Implementación local basada en la documentación de
[FFmpeg: filtros](https://ffmpeg.org/ffmpeg-filters.html#xfade) y
[Tesseract: línea de comandos](https://tesseract-ocr.github.io/tessdoc/Command-Line-Usage.html).
