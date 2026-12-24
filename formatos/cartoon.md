# Cartoon: personajes blancos en un mundo con detalle

**¿Tienes GPU NVIDIA, una Mac con chip M potente o créditos de Higgsfield? Usa el perfil pro:** `new mi-historia cartoon --perfil pro`.
Es otro motor, con el mundo en 3D realista, y tiene su propia guía: [cartoon-pro.md](cartoon-pro.md). Lo que sigue es el
cartoon que se dibuja en cualquier computadora.

El formato tiene dos kits y el short decide cuál usa:

- **Acabado completo (el probado de punta a punta)**: `blender/kit_toon.py`, con `short.json`. Lo genera
  `pipeline/toon/armar_short.py` desde tu `tablero.json` (sección «Acabado completo»). Cycles.
- **Kit simple**: `blender/kit_cartoon.py`, con un `escenas.py` de funciones `plano_N(kit, shot)` (lo que copia
  `new`). EEVEE; sirve para practicar.

La cabeza es una esfera blanca grande, ligeramente achatada, con sombreado toon
suave. El cuerpo es pequeño, con extremidades simples, manos redondas y ropa de
color. El escenario usa asfalto rugoso, vegetación densa, fachadas y coches con
materiales PBR. Los modelos procedurales permiten trabajar sin descargas; revisa
su aspecto en Blender antes de decidir si necesitas sustituirlos por modelos CC0.

## Antes de publicar: audiencia
YouTube pregunta si el video es contenido para niños, y la respuesta depende de cada short. Si va dirigido a niños
(tema, personajes, lenguaje, miniatura), márcalo como contenido para niños; si va a adolescentes o adultos, que se note
en el tema y el tono. Los personajes animados cuentan como señal. Criterio de YouTube:
https://support.google.com/youtube/answer/9528076

## Parámetros

| Parámetro | Valor |
|---|---|
| Motor | Cycles en el acabado completo; EEVEE en el kit simple |
| Resolución | 1080 × 1920; `--resolution 2k`: 1440 × 2560 |
| Frecuencia | 30 fps, sin ampliación de píxeles |
| Duración final | 45–70 s (`qa_cartoon`) |
| Narración | 95–190 palabras, narrador, giro irónico |
| Montaje | 35–45 planos, mediana 1,2–1,8 s (cumple a la vez `plan_check` y `qa_cartoon`) |
| Subtítulos | 1–2 palabras, blanco bold, sombra suave, centro al 68 % de altura |
| Mayúsculas | Inicio de frase; el acabado normaliza el resto a minúsculas |

## Empieza un short

```bash
python3 pipeline/studio.py new mi-historia --format cartoon
# Opción 2K, en un proyecto nuevo:
python3 pipeline/studio.py new mi-historia-2k --format cartoon --resolution 2k
```

Se crean `meta.json` con `formato: cartoon`, `estilo: cartoon`, `resolution` y
`ficcion: true`; la plantilla de guion; y `escenas.py` con ocho escenas de muestra.
Adapta esas escenas y amplía `PLANOS` para cubrir la historia completa. No basta
con duplicar entradas del plan: cada plano debe mostrar lo que dice la voz.

```bash
python3 pipeline/lint_es.py shorts/mi-historia/say.txt --formato cartoon
# Cuando tengas el audio, comprueba su duración real:
python3 pipeline/lint_es.py shorts/mi-historia/say.txt --formato cartoon --duration 58
python3 pipeline/studio.py lint mi-historia
python3 pipeline/studio.py shot_plan mi-historia
python3 pipeline/studio.py stills mi-historia
```

Sin audio, el lint estima a 2,4 palabras/s y lo declara. Con `words.json`,
`studio lint` usa el final de la última palabra. El control de plan verifica los
límites cartoon y permite narración continua sobre los cortes visuales.
La ficción se declara también con el encabezado `# Ficción` en `facts.md`.
Si incluyes datos reales, enuméralos con `- ` y añade dos fuentes por dato.

El resto del flujo conserva los gates de revisión, render y audio existentes.
`studio armar` llama a `finish_cartoon.py` y luego al gate visual;
`studio qa` y `studio final` vuelven a comprobar el vídeo, además del QA de audio.
Los pasos de voz y revisión automática usan la configuración del alumno: esta
implementación y sus pruebas locales no los ejecutan ni consumen créditos.

## Acabado completo: tablero → short
Orden (con `S=pipeline/studio.py`):

1. `new mi-historia cartoon`, escribe `say.txt`, `lint`, `voz`, `cortar`. Sin Fish todavía: `voz mi-historia --en-seco`
   (voz de prueba; `final` la rechaza).
2. Crea `shorts/mi-historia/fuente/` con:
   - `palabras.json`: `python3 -m pipeline.toon.palabras shorts/mi-historia/words.json shorts/mi-historia/say.txt shorts/mi-historia/fuente/palabras.json`
     (córrelo desde la carpeta de la skill, con las rutas de tu short).
   - `tablero.json`: reparto y un «beat» por plano (`en` = primeras palabras del beat, `receta`, `quien`, `pos`,
     `pose`, `cara`, `cartel`, `vehiculo`, `muestra`). Las recetas están en `pipeline/toon/director.py` (`RECETAS`).
   - `lugares/<nombre>/construir.py`: el escenario, con las piezas de `kit_toon`.
3. `python3 pipeline/toon/armar_short.py shorts/mi-historia/fuente shorts/mi-historia` genera `short.json`,
   `shots.json`, `escenas.py` y `sonido.json`. Imprime el gate de ritmo y lo deja en `gate_plan.json`: corrige
   el tablero hasta que PASE. No uses la carpeta del short como fuente: la fuente va aparte.
4. Sigue el orden de puertas de `SKILL.md`: `shot_plan` (en esta ruta no lleva `plan.json`: solo corre `plan_check`
   sobre el `shots.json` que acaba de escribir `armar_short.py`) → `stills` → `revisar` → `auditar` → `storyboard` → `aprobar` → `audio` →
   `cloud_pack --etapa frames` → caja → `recibir ... --final`.

Ejemplo propio y corto (8 planos, para ver el formato; no llega a la duración ni pasa `plan_check` ni el gate de
ritmo): `ejemplos/cartoon-tablero/`; su [README](../ejemplos/cartoon-tablero/README.md) trae los comandos.

Si un personaje lleva la pose `senta` fuera de un vehículo, el kit le pone un cajón debajo. Si tu lugar ya trae la
silla o el banco, devuelve `"sin_asiento": True` en los puntos de `construir`.

## Reparto y caras (kit simple)

| Personaje | Camiseta | Accesorio inicial |
|---|---|---|
| Nico | Verde azulado | Gorra blanca y banda roja |
| Lola | Naranja | Ninguno |
| Bruno | Caqui | Sombrero marrón de sheriff con estrella |
| Vera | Azul | Gafas de sol |
| Teo | Amarillo | Ninguno |
| Inés | Violeta | Ninguno |

Cada personaje tiene diez expresiones: `neutral`, `sonrisa`, `abierta`, `dientes`,
`enfado`, `furia` (espirales rojas), `gafas` (montura amarilla), `bigote`, `sorpresa`
y `triste`. `blender/cartoon_atlas.py` genera las 60 celdas originales sin
librerías externas. El kit crea el PNG al primer uso en
`recursos/cartoon-cc0/atlas_original.png`; no usa los antiguos assets de visemas.
La cara es una malla curva con UV sobre la cabeza. Cambia de celda con claves
constantes, sin interpolar entre expresiones.

```python
def plano_1(kit, shot):
    kit.iluminar()
    kit.carretera()
    nico = kit.personaje("Nico", expresion="sonrisa")
    nico.expresion("sonrisa", 0).expresion("furia", .65)
    kit.camara("cara", objetivo=(0, 0, 1.85))
```

Usa `accesorio=None`, `"gorra"`, `"sheriff"` o `"sol"` para cambiar accesorios.
`raiz` permite animar el personaje entero. Personajes y vehículos miran hacia
−Y, el suelo ocupa XY y Z apunta hacia arriba.

## Escenarios, cámaras y efectos

| Función | Uso |
|---|---|
| `carretera(mojada=False)` | Recta, doble línea amarilla, arcenes y relieve |
| `hierba(loc, tam, cantidad, semilla, trigo=False)` | Miles de briznas curvas; espigas con `trigo=True` |
| `arbol(loc, modelo=None)` | Tronco, ramas y hojas; acepta modelo CC0 |
| `coche(loc, tipo="coche", modelo=None)` | Coche, `policia` o `remolque`; faros y cabina abierta |
| `interior_coche()` | Volante, salpicadero, instrumentos y asientos; incluido en `coche` |
| `pueblo()` / `taller()` | Fachadas e interior con elevador, banco y luces |
| `iluminar(noche=True)` | Luz nocturna; combina con asfalto mojado y lluvia |
| `contador(3)` / `contador(12, texto_contador="VENTAS DE HOY", total=20)` | «DÍAS SEGUIDOS 3/7» y «VENTAS DE HOY 12/20» |
| `flecha_bombillas(loc, texto_flecha)` | Flecha curva con bombillas y su rótulo; «MIRA AQUÍ» si no pones texto |
| `velocidad(25)` / `cartel("TALLER →")` | Velocidad y rótulos verdes |
| `grietas()` | Fisuras sobre el asfalto |
| `efecto(tipo)` | `billetes`, `humo`, `impacto`, `radial` azul o `lluvia` |
| `camara(tipo, objetivo, distancia, lente, sujeto)` | `dolly`, `orbita`, `seguimiento`, `pov`, `cenital`, `cara` |

La hierba usa partículas de geometría explícita en una sola malla, compatible
con Blender 5; no depende de Hair antiguo. Los efectos tienen claves y semilla
fija, sin simulaciones que requieran precalcular la escena. El humo es estilizado,
no volumétrico. Para seguimiento y POV pasa la raíz del coche como `sujeto`;
las coordenadas de cámara serán locales al coche.

## Modelos externos opcionales

El descargador usa fuentes públicas, sin cuentas: Kenney para coches y pueblo,
y Poly Haven para modelos con materiales y texturas. Los archivos grandes quedan
ignorados por Git. Consulta también `recursos/LICENCIAS.md`.

```bash
python3 setup/descargar_cartoon.py --kenney car-kit city-kit-suburban
python3 setup/descargar_cartoon.py --listar-arboles
# Usa un identificador obtenido del catálogo público:
python3 setup/descargar_cartoon.py --polyhaven ID_DEL_CATALOGO --res 1k
```

Conserva las rutas de texturas del `.blend`, licencia, autor y procedencia en
`recursos/cartoon-cc0/manifest.json`. La disponibilidad del catálogo puede cambiar:
un error de red o archivo ausente produce FALLA. La descarga real queda pendiente
de verificar en una máquina con red. `kit.importar_modelo(ruta, loc, escala)`
admite `.blend`, `.glb`, `.gltf`, `.fbx` y `.obj`. Revisa orientación y escala
antes de usar el modelo en todos los planos.

## Narración y ejemplos

Parte de un deseo concreto. Haz que tres intentos empeoren el problema y deja
una pista visual del giro. Cierra con una imagen irónica, sin explicar la moraleja.

- [Plantilla](../ejemplos/cartoon-demo/plantilla.txt): estructura por tiempos.
- [Fue un oso](../ejemplos/cartoon-demo/guiones/fue-un-oso.txt): 145 palabras; una excusa que crece hasta tener estatua.
- [La multa](../ejemplos/cartoon-demo/guiones/la-multa.txt): 137 palabras; las normas tapan el parabrisas.
- [El seguro](../ejemplos/cartoon-demo/guiones/el-seguro.txt): 139 palabras; el anuncio queda fuera de cobertura.

## Gate visual

```bash
python3 pipeline/qa_cartoon.py shorts/mi-historia/mi-historia_final.mp4 --json
```

Exige 45–70 s, 35–70 planos, mediana 0,8–1,8 s, luma media BT.601 entre
0,35 y 0,70, región blanca redondeada en al menos el 50 % de planos y glifos
blancos en la banda de subtítulos en al menos el 80 % de cuadros. PASA/FALLA,
código 0/1. Admite referencias 9:16 de menor resolución; el QA de entrega exige HD o 2K.

Lee `shots.json` o `plan.json` junto al vídeo, o `--plan`. Sin plan estima cortes
por diferencia visual. Un plan suministrado describe la edición y no prueba que
las imágenes cambien. Analiza luma y subtítulos en todos los cuadros reducidos
a 270×480; busca cabeza hasta cuatro veces por segundo y considera positivo
el plano si alguna muestra contiene una candidata.

Son heurísticas: coches blancos o nubes pueden parecer cabezas y un rótulo puede
parecer un subtítulo. No verifica texto con OCR, identidad facial ni calidad
del giro. Las referencias a 1 cuadro/s permiten validar apariencia y ritmo
aproximado; no recuperar el montaje original. Revisa siempre el render.

Los ocho planos de muestra duran doce segundos: deben fallar la duración y el conteo del gate completo.


## Ritmo en modo calco
El gate `qa_cartoon` pide 35-70 planos y mediana 0,8-1,8 s para un short libre. Con `calco: true` en meta.json acepta 18-70 planos y mediana 0,8-3,0 s.
Medición de un short de referencia (solo el video, ffmpeg `select='gt(scene,0.12)'`): 18 cortes duros, 19 tramos,
mediana 2,76 s y media 3,13 s. Contando también las transiciones que esconden un corte (24 planos) la mediana es 2,63 s.
Como la mediana real es mayor que 2,6 s, el tope de 3,0 s se queda; el mínimo de planos baja a 18 (19 tramos medidos).
