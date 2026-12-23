# Low-poly — guía del formato

**El formato para empezar**: el más barato de renderizar (ejemplo: `ejemplos/brazo-dormido/`).

## Qué es
Short vertical 9:16 estilo PSX. El truco: se renderiza a **270x480 en EEVEE** con pocas muestras
(16) y `armar` lo escala **x4 con NEAREST a 1080x1920**. Ese escalado sin suavizar es el look
pixelado y hace que cada frame tarde menos de medio segundo.

| Parámetro | Valor (en `pipeline/config.json` → `formats.low-poly`) |
|---|---|
| Render | EEVEE, 270x480, 16 muestras |
| Escalado | x4 NEAREST → 1080x1920 |
| fps | 30 (el mismo que usa el pipeline: `studio.py planos` lo imprime) |
| Escena base | `blender/scene_lowpoly_base.blend` |
| Piezas | `blender/kit_lowpoly.py` (personajes, cajas, rótulos, cámaras, luces) |
| Personajes | `blender/cast_lowpoly.blend`: Hero, Doctor, Scientist, Worker, Kid |

## Pipeline
Los pasos son los de `SKILL.md`. Lo propio del low-poly está en `escenas.py`:

```python
# shorts/<slug>/escenas.py — una función por plano
def plano_1(kit, shot):
    kit.fondo("#2B3A6B")
    kit.piso("#7A4E32")
    kit.luces(sol=3.2, relleno=1.3, sombras=False)
    heroe = kit.personaje("Hero", loc=(0, 0, 0))
    kit.rotulo("NERVIO", (0.3, -0.4, 1.2), tam=0.2, color="#FFD23F")
    kit.camara((0, -4, 1.4), mira=(0, 0, 1.1), lente=40)
```

- El tiempo se escribe en fracciones del plano (`u` de 0 a 1): si cambia la voz, la animación
  se reacomoda sola.
- `build_shots.py` arma cada plano por separado; `stills` saca un PNG por plano en
  `shot["still_u"]` y `render` saca todos los frames con numeración global.
- Mira `ejemplos/brazo-dormido/escenas.py` para ver 9 planos reales: personaje sentado, brazos a
  medida con `barra()`, rótulos, latidos de emisión, partículas y cámaras en movimiento.

## Lo que pide el critic (aprendido en el piloto)
- El gancho se entiende en el cuadro 0 y con el teléfono en la mano.
- Nada importante en la franja de subtítulos (66-82 % de la altura) ni cortado en los bordes.
- El tercio inferior no se queda vacío: llénalo con decorado (manta, piso, muebles).
- Rótulos con `kit.rotulo()` (de cara a cámara, sobre placa), nunca texto 3D de canto.
- Colores que separen: el sujeto no puede tener el mismo tono que el fondo.
- Sin sombras tramadas: `luces(..., sombras=False)` y `foco(..., sombra=False)`.

## Tiempos de referencia (MacBook Air con Apple Silicon)
- Still de un plano: 1-4 s.
- Render completo de un short de 28 s a 30 fps (≈ 846 frames): unos 4-5 minutos. (El piloto original midió 676 frames en 218-241 s con la tasa de cuadros de entonces; el pipeline hoy usa 30 fps.)

## Recursos
Música por mood (`meta.json` → `mood_musica`), efectos en `sfx_hits.json` y fuentes de
`recursos/`. Antes de usar o compartir un recurso, mira `recursos/LICENCIAS.md`.

## Estilo PSX

Actívalo con `"estilo": "psx"` en el `meta.json` del short. Sin esa clave (o con
`"estilo": "actual"`) se conserva el acabado anterior. `stills` y `render` propagan
el estilo a Blender; `armar` (también llamado `finish`) usa `finish_psx.py` y después
ejecuta `qa_look.py`. `qa` y el gate `final` también vuelven a comprobar el aspecto PSX.

```bash
python3 pipeline/studio.py stills mi-short
python3 pipeline/studio.py render mi-short
python3 pipeline/studio.py finish mi-short
# Equivalentes directos, una vez preparados escenas.py, shots.json y mix.wav:
python3 pipeline/render.py blender/scene_lowpoly_base.blend shorts/mi-short/frames \
  --short shorts/mi-short --mode frames --estilo psx
python3 pipeline/finish_psx.py shorts/mi-short/frames shorts/mi-short/mix.wav \
  --estilo psx --fps 30 -o shorts/mi-short/mi-short_final.mp4
python3 pipeline/qa_look.py shorts/mi-short/mi-short_final.mp4 --json
```

El render interno es **270×480, EEVEE, una muestra y filtro 0 (o el mínimo de la API)**.
Se desactivan dithering/grano, compositor, secuenciador, motion blur y profundidad de campo;
no se añaden viñeta ni nitidez. Usa Standard/sRGB, exposición 0 y gamma 1. Las texturas de
imagen usan `Closest` y se reducen proporcionalmente a un lado mayor de 512 px, en memoria;
los archivos originales permanecen intactos. Los ajustes se aplican **después** de construir
el plano, para que sus luces/materiales no anulen el preset.

Cada entrada de `plan.json` puede llevar estas claves, que `shot_plan.py` conserva en
`shots.json`:

| Clave | Valores y comportamiento |
|---|---|
| `luz` | `"sala"` por defecto: mundo blanco, fuerza 1; sol 1,2, ángulo 20°, rotación (55°, 0°, −25°). `"micro"`: mundo gris RGB lineal 0,6, fuerza 0,8; sol 1,0 a (50°, 0°, 30°). |
| `grade` | `true` por defecto. `false` omite los niveles en **todo ese plano**, recomendado para fondos de agua. |

El preset sustituye las luces del plano por ese sol. Sus sombras se desactivan para evitar
ruido estocástico con una sola muestra. La gradación es `clip((RGB / 255 − 0,13) / 0,84, 0, 1)`:
transformación lineal de niveles de los valores RGB del PNG, sin conversión gamma adicional.
El orden es **niveles → texto a 270×480 → NEAREST ×4 → MP4 1080×1920**. No hay escalas fraccionarias.

Para micro-mundos, crea el agua después de colocar la cámara:

```python
def plano_2(kit, shot):  # plan.json: "luz": "micro", "grade": false
    kit.esfera("Particula", .4, (0, 0, 1), "#B7DFFF")
    kit.camara_psx((0, -5, 1.4), (0, -4, 1.4), mira=(0, 0, 1))
    kit.fondo_agua("azul")  # rojo, azul, morado o verde
```

`fondo_agua()` crea un plano emisivo ligado a la cámara a 100 unidades por defecto. Debe
estar detrás de los sujetos y dentro del rango de recorte de cámara. Su encuadre sigue lente,
shift y ortho_scale con drivers. Un ruido 4D de baja frecuencia, deformado y estirado en diagonal,
deja valles casi negros y crestas de color; W avanza 0,012 por fotograma. Puedes ajustar
`distancia` y `velocidad`. El resultado visual del shader necesita revisión en Blender.

`camara_psx(desde, hasta, mira=..., mira_final=..., lente=35, lente_final=...)` borra la animación
anterior de cámara y lente y crea exactamente dos claves LINEAR, al inicio y al final del plano.
La posición, la rotación Euler y la lente avanzan sin aceleración ni frenado. Para un plano fijo,
omite `hasta`: se repite la misma pose. El helper requiere al menos dos cuadros.

`finish_psx.py` encuentra `words.json`, `text.json` y `shots.json` junto a `frames/`, o acepta
`--words`, `--text` y `--shots` explícitos. Los tiempos son segundos desde el inicio del vídeo;
los frames de `shots.json` son globales, desde 1, con final inclusivo. La secuencia PNG debe
ser contigua. Los ficheros de texto son opcionales para planos sin texto.

```json
[
  {"t0": 0, "t1": 2, "text": "dentro del cuerpo", "style": "cap"},
  {"t0": 2, "t1": 4, "text": "sin oxígeno", "style": "top"},
  {"t0": 4, "t1": 6, "text": "nervio", "style": "label", "x": 0.1, "y": 0.4}
]
```

Los subtítulos proceden de una lista de `{word, start, end}` en `words.json`. Usa Verdana Bold
(fallback DejaVu Sans Bold), minúsculas, 10 px, `#E6F000`, contorno oscuro de 1 px y línea base
al 70% de altura. Agrupa 1–5 palabras sin superar 135 px incluyendo contorno; un término que
no cabe a 10 px produce un error. Los silencios de más de 0,3 s y el fin de frase separan grupos.
Los rótulos son mayúsculas: `cap` verde (134,226,44), 13,5 px, esquina superior izquierda del
texto en (7,8%, 13,9%); `top` blanco, 12 px, centrado con borde superior a 8,5%; `label` verde,
19 px, esquina superior izquierda en `(x, y)` normalizados. Intervalos `t0 ≤ t < t1`.
Si no hay ninguna de las dos fuentes, coloca `Verdana-Bold.ttf` o `DejaVuSans-Bold.ttf` en
`recursos/fonts/`. Usa una versión de Pillow que admita tamaños fraccionarios.

El master MP4 usa **libx264rgb sin pérdida (CRF 0, RGB/4:4:4)** para conservar los 16 píxeles
idénticos de cada bloque. Es más grande y algunos reproductores tienen menos compatibilidad
que con H.264 4:2:0. Una recodificación con pérdida puede romper esa igualdad y fallar el gate;
valida el master original. El audio mantiene AAC a 192 kbit/s. Si supera al vídeo, se mantiene
el último cuadro de escena y se siguen evaluando los tiempos del texto, para que desaparezca
al terminar. Se escribe `subs.srt` con los mismos grupos para los gates de cobertura.

`qa_look.py <video.mp4> [--json] [--shots shots.json]` devuelve PASA/FALLA y código 0/1.
Busca `shots.json` o `plan.json` junto al vídeo; toma el centro de cada plano, o un cuadro por
segundo si no hay plan. Los planes con índices de palabras requieren `words.json` al lado.
Reduce a 270×480 con NEAREST y excluye y=55–80% de las estadísticas. Calcula luma BT.601
(Pillow L) y saturación HSV en 0–1, y compara la **mediana entre cuadros** con estos intervalos:

| Medida | Intervalo inclusivo |
|---|---|
| Luma media | 0,30–0,60 |
| Percentil 1 de luma | 0,00–0,18 |
| Percentil 99 de luma | 0,74–0,97 |
| Desviación de luma | 0,12–0,26 |
| Saturación media | 0,20–0,75 |

Además exige 1080×1920 y comprueba 2.048 bloques 4×4 por cuadro con muestreo reproducible,
incluida la zona de texto: ≥95% deben ser exactamente iguales en RGB **en cada cuadro muestreado**.
El gate mide estos criterios; no evalúa anatomía, modelado, composición ni semejanza semántica.

Pruebas sin Blender ni servicios: `python3 -m unittest discover -s tests -v`. Producen cuadros
sintéticos PIL, audio de prueba, `words.json`, `text.json`, MP4 y reportes en `_psx_validation/`.
Los imports de Blender usan dobles de `bpy`/`mathutils`;
la ejecución de shaders, drivers y el render real se valida en una máquina con Blender.

API contrastada: [RenderSettings](https://docs.blender.org/api/current/bpy.types.RenderSettings.html)
y [SceneEEVEE](https://docs.blender.org/api/current/bpy.types.SceneEEVEE.html).

## Premium (extra opcional) · beta

**beta:** las personas (cara proyectada) todavía no llegan a la barra; usar sobre todo para planos de órganos, objetos y lugares.

Mismo formato, mismo guion y mismas puertas, con otro acabado: luz de juego moderno, lugares vivos y órganos
reales en rayos X. Sale a 1620x2880 sin píxel. Se activa **por short**, no para todo el skill.

```bash
python3 pipeline/studio.py new <slug> low-poly --premium     # meta.json: estilo psx + "premium": true
```

Para pasar un short existente, pon `"premium": true` en su `meta.json` (y repite stills: el render anterior no vale).

**Antes de empezar.** El premium se renderiza con Cycles en una GPU (`cloud_pack.py` + `cloud_box.sh`). En un
equipo sin GPU NVIDIA o Apple es muy lento. Un plan de planos pensado para el look PSX puede no lucir en premium:
revísalo (más fondo, más cosas que se mueven, insertos).

| | Low-poly normal | Premium |
|---|---|---|
| Render | 270x480, 1 muestra | 810x1440, Cycles 32 muestras + reductor de ruido |
| Entrega | x4/x6 sin filtro | 1620x2880 lanczos |
| Luz | plana | 5 luces + lámparas prácticas + AgX |
| Lente | todo enfocado | foco automático en la cara |
| Subtítulos | amarillos PSX | blancos, gruesos (Archivo Black) con contorno negro, 79 % de altura |
| Puerta de acabado | `qa_lowpoly_psx` | `qa_premium` |

### Cómo se escribe una escena

`escenas.py` hace `import kit_premium as P` y usa `plano_N(kit, shot)` como siempre.

- **Lugares:** `P.sala(...)`, `P.exterior(...)`, `P.ventana(...)`. Guarda cada lugar como función y reúsalo.
  Cada lugar lleva 3 capas de profundidad, 10–20 objetos y 1–3 luces visibles (`lampara` en el nombre del objeto
  lo enciende solo).
- **Modelos reales:** `P.prop("Sofa_01", loc, alto=.85)` (Poly Haven, CC0) y `P.modelo("cerdo", loc, rot)`
  (lo que baja `setup/buscar_modelo.py`). No armes animales, aparatos ni muebles con primitivas.
- **Personas:** `P.personaje("amigo", expr, mov, loc, rot)` con las caras de `recursos/psx/personajes/`.
- **Vida:** al menos 2 cosas que se muevan además del protagonista: `P.polvo` (en todo interior), `P.mover`,
  `P.girar`, `P.mecer`, `P.burbujas`. `P.golpe(u)` hace el zoom y la sacudida del gag.
- **Rayos X:** cuerpo opaco rojo oscuro y delante los órganos de `P.organos([...], centro)`, con `P.latir`,
  `P.senal` y `P.foco`. Plano con `"luz": "rayos_x"`: estudio azul marino con motas.
- **Ajustes por plano:** `shot["premium"] = {"luz": "noche", "dof": false, "principal": 1.4, "neblina": 0.01}`.

### Modelos y licencias

```bash
python3 setup/descargar_premium.py --polyhaven Sofa_01 potted_plant_01
python3 setup/descargar_premium.py --organos shorts/<slug>          # BodyParts3D, CC BY 4.0
python3 setup/buscar_modelo.py buscar hog
python3 setup/buscar_modelo.py bajar hog <uid> --nombre cerdo --medida 1.25 --eje largo
cp -R ~/.cache/canal-faceless/modelos/cerdo shorts/<slug>/assets/modelos/
python3 setup/buscar_modelo.py creditos shorts/<slug>               # líneas para la descripción
```

Solo CC0 y CC BY. Los CC BY (y BodyParts3D) se citan en la descripción. Nada de marcas, logos ni personajes
famosos. BodyParts3D no trae todo: si falta un órgano, no se inventa; se enseña otra cosa.

### Orden

El de siempre: `plan_check → stills → revisar → storyboard → aprobar → audio → cloud_pack.py --etapa frames →
cloud_box.sh --modo frames → recibir --final`. Los stills también se renderizan en la GPU
(`cloud_pack.py --etapa stills`, `cloud_box.sh --modo stills`, `studio.py recibir <slug> <tar> --modo stills`).
En la descripción de cada plano de `plan.json` di que el acabado es premium, para que el revisor no pida píxel.

### Rondas y sonido

Separa quien arma la escena de quien la revisa. Ronda 1: corrige todo plano con nota menor de 8. Desde la ronda 2,
solo menor de 7. Máximo 4. Sonido como el clásico, con unos 33 golpes por minuto en tono calmado y 50–70 si es de
gags; las transiciones van 4 dB más fuertes y recortadas a 0,22 s.
