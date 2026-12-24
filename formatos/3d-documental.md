# Documental 3D horizontal

Crea videos de 3–8 minutos con capítulos, multitudes de arcilla, dioramas y gráficos editoriales.
El formato es **optativo**: `formato: "3d-documental"`. Los formatos anteriores conservan su ruta.

```bash
python3 pipeline/studio.py new mi-documental --format 3d-documental
# Alternativa de mayor resolución:
python3 pipeline/studio.py new mi-documental-1440 --format 3d-documental --resolution 1440
```

La carpeta `shorts/mi-documental/` contiene un guion de demostración con seis capítulos, un plan de
36 planos (216 segundos antes de alinear la voz), datos CSV y JSON equivalentes, `escenas.py` y un
hueco de archivo. **Los 198 países, sus coordenadas y sus cifras son ficticios.** La plantilla
marca `datos_sinteticos: true`; el gate de producción pide sustituirlos y verificar las fuentes.
El nombre «País 001» no representa un país real. No publiques esa muestra como información.

## Datos y plan

Elige `meta.json → datos` (`datos.csv` por defecto). También puedes usar `datos.json` con una lista
de filas o un objeto `{"filas": [...], "nota": "..."}`. No se mezclan los dos archivos.

| Campo | Contrato |
|---|---|
| `pais` | Identificador/nombre único por año |
| `anio` | Año entero |
| `poblacion` | Cantidad no negativa; superficie de las burbujas y área apilada |
| `valor` | Métrica comparada; escribe su unidad en el título |
| `region` | Necesaria para el área apilada; hasta seis regiones |
| `ingreso` | Mayor que cero para el eje logarítmico |
| `lat`, `lon` | Coordenadas en grados; necesarias para el mapa |
| `grupo` | `rojo` o `azul`; sin grupo se utiliza azul |

No se aceptan datos vacíos, números no finitos ni parejas país/año duplicadas. Las burbujas entre
años requieren los mismos países en ambos extremos; interpolan valores y población con ejes fijos.
El mapa es una retícula de longitud/latitud de proyección equirectangular, sin fronteras ni siluetas
externas. La población se representa por superficie, no por radio.

Cada plano usa tiempos en segundos, un capítulo y uno de los tres tipos:

```json
{
  "id": 1, "start_s": 0, "end_s": 6, "capitulo": "Las proporciones",
  "tipo": "grafico", "grafico": "puntos_100",
  "titulo": "De cada cien personas", "nota": "Fuente y año verificados",
  "parametros": {"percentage": 58.9}
}
```

`tipo: "escena"` añade `escena: "multitud" | "familia" | "parque" | "ciclo_vida"`.
`tipo: "archivo"` añade `archivo: "archivo/clip-propio.mp4"` y `archivo_inicio: 0`.
El clip debe cubrir todo el tramo: un archivo ausente o demasiado corto falla antes del montaje.
Se conserva su proporción con bandas claras y se descarta su audio original; la voz y música salen
de `mix.wav`. No se descarga ni se incluye material de archivo ajeno.

## Diez gráficos

Cada función de `pipeline/charts_doc.py` recibe `rows`, `progress` entre 0 y 1, `size`, `title`,
`note` y, si corresponde, `year`. El render usa un segundo de entrada; burbujas y ranking recorren
el plano completo. El mismo tiempo produce el mismo cuadro.

| Función / `grafico` | Datos y animación |
|---|---|
| `area_apilada` | Población por región y año; revelado horizontal; mínimo dos años |
| `burbujas_log` | Ingreso logarítmico, `valor` vertical y población por área; crece y cambia de año |
| `barras_paises` | Una franja por país, hasta 250; orden ascendente, rojo debajo de `cutoff`, azul desde el corte; revelado |
| `ranking` | Los siete mayores valores; texto grande gris, activo oscuro y flecha que avanza |
| `puntos_100` | Rejilla 10×10; se enciende una fracción; `percentage` o primer `valor` del año |
| `mapa_burbujas` | Burbujas geográficas que crecen; requiere coordenadas |
| `comparacion` | Dos tarjetas que entran desde los lados; `countries` elige dos países |
| `lineas` | Revela la evolución de los primeros cuatro países, o los elegidos en `countries` |
| `barras` | Los ocho mayores valores, base cero; barras que crecen |
| `anillo` | Arco que se revela; `percentage` o primer `valor` del año |

Las proporciones requieren 0–100. El conteo de puntos se redondea a personas; la etiqueta conserva
el decimal. Los títulos son sans gris oscuro y centrados; si no caben, el render pide abreviarlos.

```bash
python3 pipeline/charts_doc.py ejemplos/3d-documental-demo/datos.csv \
  --tipo area_apilada --titulo "Población por región" -o .doc-validation/area.png
```

## Estudio y escenas

`blender/kit_doc.py` crea todo con geometría propia. No necesita `crowd_lib.blend`, modelos descargados
ni texturas externas. El constructor parte de la escena base existente y la limpia en memoria.

- `estudio()` configura 1920×1080 a 30 fps, plano de suelo enorme, degradado, dos luces de área,
  materiales mates y sombras suaves. `resolution=(2560,1440)` activa la segunda resolución.
- `multitud(total=1000, rojo=58.9, azul=20)` utiliza una sola malla compartida por los objetos.
  Anima el color por persona; el ejemplo contiene exactamente 589 rojas, 200 azules y 211 grises.
  Acompañan la rejilla diagonal etiquetas de porcentaje y texto curvo en el suelo.
- `familia()`: cuatro figuras sentadas, mesa, sillas y platos.
- `parque()`: disco, columpio con cadenas, tobogán y figuras resaltadas.
- `ciclo_vida()`: cuna, escritorio y mecedora sobre tres discos y una flecha temporal.
  Sus etiquetas predeterminadas «1950: 46 años / Hoy: 73 años» son un ejemplo visual;
  **no constituyen un dato verificado**. Cambia `etiquetas.before` y `etiquetas.after` en el plano.

La cámara es ortográfica. El tamaño se adapta a la multitud. Revisa iluminación, encuadre y contacto en los stills antes del render.

## Producción

1. Sustituye los datos, redacta `say.txt` y documenta dos fuentes comprobables por afirmación en
   `facts.md`. Marca `datos_sinteticos: false`. Coloca tu clip y registra su licencia en `archivo/`.
2. Ejecuta `studio.py lint mi-documental`. Aplica bandas de documental, no las 70–96 palabras del short.
3. Cuando decidas generar voz con tu cuenta, ejecuta `studio.py voz mi-documental` (Fish) y
   `studio.py cortar mi-documental`. Esos pasos usan servicios/configuración propios del alumno.
4. Ejecuta `studio.py shot_plan mi-documental`. Un plan con segundos se ajusta proporcionalmente a
   la duración real de las palabras o audio. Revisa sus cortes y capítulos; no detecta pausas editoriales.
5. Ejecuta `studio.py stills mi-documental`, revisa cada imagen y utiliza `studio.py revisar mi-documental`
   para los gates habituales. El revisor automático conserva su servicio externo y recibe una rúbrica horizontal.
6. Ejecuta `studio.py render mi-documental` y `studio.py audio mi-documental`. El documental configura
   la música a −22 dB respecto de la voz; puedes cambiar `meta.json → musica_gain_db`.
7. Ejecuta `studio.py armar mi-documental`. Produce H.264/AAC, capítulos en el MP4 y `subs.srt` como
   archivo acompañante. El subtítulo no se quema sobre los datos. Los insertos entran y salen con
   un fundido de 0,25 s, sin desplazar el resto de la voz. El fundido usa el último cuadro saliente.
8. Ejecuta `studio.py qa mi-documental` y `studio.py final mi-documental`. `final` conserva los
   controles de audio, fuentes, revisión y render vigente; usa la duración 180–480 s y el QA horizontal.

En los pasos anteriores, el comando completo es `python3 pipeline/studio.py ...`. Los sellos del
plan documental caducan al cambiar los datos, las escenas o los metadatos. Para repetir el gate
sin rehacer la alineación: `python3 pipeline/plan_doc.py shorts/mi-documental`.

## Gate medible

```bash
python3 pipeline/qa_doc.py shorts/mi-documental/mi-documental_final.mp4 \
  --plan shorts/mi-documental/shots.json --json
```

Devuelve **PASA / código 0** o **FALLA / código 1** y comprueba:

- Relación 16:9. La resolución de entrega (1080p/1440p) se comprueba en stills y `final`.
- Mediana de luma media BT.601 entre 0,70 y 0,92, muestreada cada dos segundos y en el centro de cada
  plano, fuera de los insertos declarados. Una mediana permite interiores puntualmente más oscuros.
- Plan contiguo que cubre el video; mediana de duración entre 3 y 8 segundos.
- Al menos seis tipos de gráfico distintos del catálogo, y ningún tipo desconocido.
- Alto de tinta del título ≥2,5 % en cada muestra central de gráfico o escena con `titulo`.
- Diferencia visual suficiente en al menos la mitad de las transiciones entre muestras centrales:
  un video congelado no pasa solo por declarar muchos planos.

El alto de texto se estima por renglones de contraste en la banda superior; no es OCR y puede
confundir otras formas oscuras con letras. El gate no verifica la verdad de los datos, la cantidad
real de tipos mediante visión ni la posición exacta de los cortes: esas partes dependen del plan
revisado. `--reference` habilita la exclusión por oscuridad (<0,25), con cada exclusión registrada;
no debe usarse para aprobar una entrega del alumno. Un video enteramente oscuro falla igualmente.

La demo de ocho planos lleva `demo: true` y palabras sintéticas para pruebas de 48 s. El gate final
de entrega mantiene los 3–8 minutos y no convierte esa demo en un documental terminado.

## Camino sellado con el perfil `muestra`
Para un documental corto (120–180 s) pon en `meta.json`: `"perfil": "muestra"`. El perfil cambia solo la banda de duración
(lint, plan y qa); LUFS, resolución y gates siguen igual. Con datos ya consultados y citados, usa
`"datos_reales": "datos_reales.json"` en vez de `datos.csv`; los gráficos reales (`area_nacimientos`, `burbujas_hijos`,
`franjas_ingreso`, `matriz_paises`, `ranking_nombres`, `enjambre_extremos`, `circulo_escala`, `rejillas_100`) entran en el
catálogo de `qa_doc` y exigen `titulo` y `nota` (fuente) en el plano. Campos de plano nuevos:
- `motor: "escenas_doc"` — usa Cycles con `blender/escenas_doc.py` (sala, comedor60, comedorhoy, maternidad, dividida, vida,
  encuesta, escala van solas; `multitud` y `parque` piden el campo). **`vida`, `encuesta`, `escala` y `parque` traen rótulos fijos
  sobre envejecimiento** («46 años», «Esperanza de vida al nacer, 2023», «Mayores de 65»…): úsalas solo si tu documental va de eso.
- `animacion_s` y `desfase_s` — un plano partido en dos mitades comparte la animación; la 2.ª lleva `desfase_s` y `continuidad: true`.
- `archivo_vf` (cadena ffmpeg: recorte, grado, grano) y `archivo_bucle` (repite un clip corto); `titulo` sobre archivo usa banda blanca.
- Escenas y gráficos: título ≥ 4 % del alto de tinta; mediana de plano entre 3 y 8 s.
Comandos exactos, en orden: `render-nube.md` → «Documental 3D horizontal».
Si tras las rondas de stills un plano sigue bajo 7, FALLA y bloquea el render. Rehazlo desde cero y registra
`auditar ... --rehacer N` con cuadros distintos para obtener una ronda más, o quítalo del guion. Solo la persona
dueña del canal puede usar `--aceptar-bajo-barra N --motivo "..."` (mínimo 15 caracteres); un agente nunca lo usa
por su cuenta. El gate y el sello declaran los planos aceptados con nota y motivo. La aceptación caduca con cuadros
distintos o un nuevo veredicto; una película bajo su umbral siempre falla. No se usa `--force`.
