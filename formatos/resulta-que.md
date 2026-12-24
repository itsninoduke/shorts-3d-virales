# Formato «resulta-que»: el dato raro en 30-45 segundos

Short vertical 1440×2560 a 30 fps. Un narrador entusiasta cuenta un dato raro y verdadero de una marca de videojuegos
o tecnología. Detrás corre un parkour de bloques propio. En la mitad de arriba cambia una tarjeta en cada cláusula y
debajo sale una sola palabra gigante. Nada más en pantalla. No usa créditos de imagen ni de video.

Meta: del tema al video en unos 30 minutos. El tema es la única aprobación que hace falta.

## Pasos

| paso | comando | qué haces |
|---|---|---|
| carpeta | `studio.py new <slug> resulta-que` | crea `guion.json`, `fuentes.txt`, `cifras.json` |
| guion | `studio.py guion <slug>` | lees 2-3 fuentes y escribes (reglas abajo) |
| lint | `studio.py lint <slug>` | corrige hasta PASA |
| voz | `studio.py voz <slug>` | Fish, 2 tomas, sin acelerar; o `--voz-propia archivo` |
| caza | `studio.py cazar <slug>` | 4 encargos en `caza/`; lanza 4 cazadores a la vez |
| elegir | `studio.py cazar <slug> hojas`, `elecciones.txt`, `studio.py elegir <slug>` | una tarjeta por línea |
| jurado | `studio.py jurado <slug>` | 2 jueces frescos con `jurado/encargo.txt` |
| render | `studio.py render <slug>` | video, copia para teléfono, `subida.txt`, `subs.srt` |
| gates | `studio.py qa <slug>` y `studio.py final <slug>` | los dos en PASA antes de entregar |
| subida | `studio.py publicar <slug>` | manifest privado; no sube nada |

## Guion
- **Puerta de material:** antes de escribir, anota en `momentos` lo que vas a contar y el material real de cada uno.
  Con menos de 8 visuales, cambia de tema.
- Empieza con «Resulta que…». El gancho es una afirmación seca de 9-18 palabras, con la marca entre las primeras 8.
- 4-6 hechos en orden, cada uno algo que alguien hizo y que una tarjeta puede mostrar.
- El final es el dato más filmable y se corta ahí: sin moraleja, sin pregunta, sin CTA.
- 20-23 cláusulas de 2-8 palabras; unidas son exactamente el texto hablado. 2-4 marcadas con `meme`.
- Máximo 4 cifras. Las escribes como se dicen y en `mapa_cifras` pones cómo salen en pantalla.
- Cada cifra va en `cifras.json` con 2 fuentes, y su id en la cláusula (`"cifras": ["D01"]`).
- Etiquetas de tono de Fish: `[excited]` al inicio, `[playful]` a mitad, `[laughing]` solo antes de algo gracioso.
- 3 títulos en `titulos` (5-7 palabras, máximo 40 caracteres) y el elegido en `titulo`.

## Voz
Las pausas se aprietan a 0,30 s (pregunta), 0,22 (punto), 0,12 (coma) y 0,05 (resto). La voz queda a −17 LUFS.
Nunca se acelera: si sobra, quita palabras. Los archivos de `tomas/` no se vuelven a pagar; bórralos si cambias el texto.

## Tarjetas y derechos (regla dura)
- Cada tarjeta lleva ficha: `licencia` (cc0, pd, cc-by, cc-by-sa, propio, cita), autor, fuente y URL de licencia.
- Cero clips, memes o gameplay de terceros con derechos. Las reacciones salen de `recursos/resulta-que/reacciones`
  (mascota propia: sorpresa, decepcion, tristeza, confusion, festejo, sarcasmo, miedo, espera) y las tarjetas de tiempo
  se generan con `--tiempo`.
- **Sin logos, marcas gráficas ni personajes de terceros en las tarjetas**, aunque la foto tenga licencia libre: la
  licencia de la foto no cubre la marca ni el personaje que salen en ella. Nombrar la marca en el texto sí se puede.
- Al elegir imágenes, descarta las que los tengan o recórtalos con `foco=`. Antes de publicar, mira `hoja_final.jpg`
  tarjeta por tarjeta y comprueba que no queda ninguno.
- Los créditos salen solos en `subida.txt`.
- `elecciones.txt`: `<tarjeta> <grupo>/<archivo> [segundo] [foco=x0,y0,x1,y1]`.
- Una MARCA de cualquier juez (nota 1 y MARCA en el motivo, como pide el encargo; también cuenta si el motivo
  empieza por MARCA) obliga a cambiar la tarjeta (otra imagen o `foco=`), aunque la otra nota sea alta y
  aunque la nueva no gane el duelo; `qa` falla si sigue igual. No cuenta para el máximo de 5.
- Si una tarjeta queda por debajo de 6,5 en los dos jueces: nueva caza de 4 minutos y `jurado <slug> duelo <n> ref…`.
  Solo cambia si la nueva gana. Máximo 5 tarjetas. Entre render 1 y 2: `jurado <slug> versus hoja1.jpg hoja2.jpg`.

## Fondo
Parkour propio en bloques, en bucle de 36 s. El zip ya trae el fondo. Si falta, se renderiza una sola vez con tu Blender (1-3 min) al primer render:
`blender -b -P "<carpeta del skill>/blender/parkour_voxel.py" -- "<carpeta del skill>/recursos/resulta-que/fondo/parkour.mp4"`.
Para usar otro fondo tuyo, pon su
ruta en `meta.json` → `fondo` y asegúrate de tener derecho a usarlo.

## Límites conocidos
- El chequeo de texto diminuto en capturas no es automático: abre `hoja_final.jpg` y míralo tú.
- Commons a veces responde «saturado»: el comando reintenta; si insiste, usa `--fuente openverse`.
