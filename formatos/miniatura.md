# Miniatura 3D — guía del formato

Una miniatura es una imagen horizontal. El formato nuevo construye una escena de arcilla
desde `thumb_plan.json`, renderiza en Blender y añade las etiquetas con Pillow.
Usa **Cycles a 2560×1440**; `--preview` usa **EEVEE a 1280×720** y guarda otro archivo.

## Uso

Desde la raíz de la skill, con un proyecto ya creado:

```bash
python3 pipeline/studio.py miniatura mi-video --solo-plan
# Edita shorts/mi-video/thumb_plan.json.
python3 pipeline/studio.py miniatura mi-video --preview
python3 pipeline/studio.py miniatura mi-video
python3 pipeline/studio.py qa-miniatura mi-video
```

`--solo-plan` permite preparar todo sin Blender. Para un proyecto de formato `miniatura`,
el comando sin opciones usa directamente el kit nuevo. Para otros formatos, crea el plan
con `--solo-plan`, `--ref` o `--paneles`; cuando existe, se reutiliza. Sin estas opciones ni
plan, el comportamiento anterior con `scene_thumbnail_base.blend` sigue disponible.
No cambia el estilo PSX ni los otros renders.

El master es `thumbnail.png`; la previsualización, `thumbnail_preview.png`. Cada uno tiene
su `*.qa.json`. Un render que no supera el gate queda guardado para corregirlo y devuelve 1.
Puedes indicar el ejecutable con `--blender /ruta/a/blender`; también se busca en PATH y
las ubicaciones habituales de Blender. No se instalan programas automáticamente.

## Partir de una referencia

```bash
python3 pipeline/studio.py miniatura mi-video --ref portada.png --solo-plan
# Si la imagen contiene escritorio, delimita solo el lienzo:
python3 pipeline/studio.py miniatura mi-video --ref captura.png --crop 156 108 1124 652 --regenerar-plan --solo-plan
```

El análisis mide colores dominantes, fondo, cajas y colores de las etiquetas, y estima
cuántas figuras hay y dónde están. Usa Pillow localmente: no envía la imagen a ningún
servicio. Las coordenadas del recorte quedan en `reference.crop`, en píxeles originales.
El recorte automático es conservador; verifica sus bordes si hay escritorio.

El resultado es una **aproximación editable**, no una reconstrucción semántica automática:

- Sustituye `TEXTO 1`, `TEXTO 2` por tus textos. No hay OCR.
- Revisa las figuras: un objeto vertical puede parecer una persona y varias personas
  que se tocan pueden contarse como una sola. Las poses quedan inicialmente en `mirando`.
- Añade los props que reconozcas. El análisis no inventa si una forma es un cajero o un maletín.
- Las zonas tapadas no se recuperan. `reference.needs_review` es una anotación para ti;
  no cambia las medidas ni abre el gate.

Repetir el comando **conserva** el plan existente, aunque pases otra referencia.
Solo `--regenerar-plan` lo reemplaza. `--plan ruta/thumb_plan.json` usa un plan externo sin
modificarlo y resuelve sus assets relativos a la carpeta de ese plan.

## Editar la escena

Consulta el ejemplo completo en `ejemplos/miniatura-demo/thumb_plan.json`.
Todas las cajas `bbox` son `[izquierda, arriba, ancho, alto]`, entre 0 y 1.
La cámara es ortográfica y mira desde arriba en tres cuartos; el kit ajusta los objetos a
sus cajas mediante la proyección de la cámara y mantiene sus bases sobre el suelo.

| Campo | Valores y uso |
|---|---|
| `variant` | `escena` o `paneles` |
| `background` | `{"type":"radial","center":"#B8BCC6","edge":"#2F3644"}` o `{"type":"flat","color":"#626772"}` |
| `camera` | `location`, `target` y `ortho_scale`; la altura de cámara debe superar la del objetivo |
| `figures` | `id` único, `model:"lowpoly"`, `color`, `pose`, `rotation` en grados y `bbox` |
| `pose` | `mirando`, `cruzados`, `senalando` |
| `props` | `id`, `kind` (`celular`, `paquete`, `cajero`, `maletin`, `billetes`, `carrito`, `monedas`, `carton` o `asset`), `bbox`, `rotation` opcional |
| `labels` | `text`, `bbox`, `background`, `color` y `target:[x,y]` para la cola |
| `font` | Por defecto `recursos/fonts/Anton-400.ttf`: sans condensada gruesa, con tildes y ñ, OFL |

El cast es el **low-poly propio**, sin ojos ni boca, con material sólido y bordes suavizados.
El celular lleva pantalla encendida y aviso rojo; el cajero, pantalla, teclado y ranuras; el maletín abierto
lleva fajos de billetes (con `"contenido"` puede ir `"vacio"` o con `"pistolas"`; también si lo pides en la instrucción: «un maletín
vacío»); los billetes sueltos se reparten de forma reproducible. Son geometría procedural propia, no descargas presentadas como modelos externos.

El suelo llena el cuadro, sin horizonte; combina un fondo radial o plano con iluminación
suave y sombras de contacto. Una luz de contorno separa los sujetos. Las etiquetas se
añaden después del render para que sus colores y letras sean nítidos. El kit Blender
directo produce la escena sin etiquetas; usa `thumbnail.py` para obtener la imagen final.

## Dos o tres paneles

```bash
python3 pipeline/studio.py miniatura mi-video --paneles 3 --regenerar-plan --solo-plan
python3 pipeline/studio.py miniatura mi-video --preview
```

Cada entrada de `panels` contiene `title`, `color`, `figures` y `props`. Las cajas de los
objetos son **locales a su columna**. Cada columna se renderiza por separado y se une
sin deformarla. Los títulos blancos grandes cuentan como bloques de texto: tres paneles
ya consumen el máximo de tres, por lo que no puedes añadir otra etiqueta.

## Buscar y descargar props reales CC0

```bash
python3 pipeline/studio.py props buscar mesa
python3 pipeline/studio.py props buscar maletín
python3 pipeline/studio.py props descargar ID_DEVUELTO_POR_BUSCAR --res 1k
python3 pipeline/studio.py props buscar mesa --offline
```

El proveedor implementado es **Poly Haven**. Usa su catálogo público, sin cuenta, claves ni
servicios de pago; muestra autoría/procedencia y excluye el acceso anticipado. No hay
garantía de encontrar un cajero o un maletín: si no hay coincidencias, prueba sinónimos o
usa el prop procedural. No se consulta Sketchfab ni se necesita una cuenta.

La descarga va a `recursos/assets-3d/thumb/<id>/` (fuera de Git) e incluye las dependencias
de textura, `asset.json` y `LICENSE.txt`. Se verifica tamaño y checksum; no se sobrescriben
descargas existentes. Para otra carpeta o límite:

```bash
python3 setup/descargar_miniatura.py descargar ID --res 1k --dest recursos/assets-3d/thumb --max-mb 512
```

En el plan, usa `kind:"asset"` y `path` con la ruta al `.gltf`, `.glb` o `.blend`, absoluta
o relativa al plan. La ruta descargada aparece en `asset.json.model`. Los modelos externos
conservan sus materiales. Revisa `recursos/LICENCIAS.md`.

## Gate medible

```bash
python3 pipeline/qa_thumb.py shorts/mi-video/thumbnail.png --json
python3 pipeline/qa_thumb.py comprobacion.mp4 --shots shots.json --json
```

PASA devuelve 0 y FALLA devuelve 1. El gate exige todas estas condiciones:

| Medida | Umbral |
|---|---|
| Resolución | 16:9, al menos 1280×720 |
| Desviación de luma | ≥ 0,18; BT.601 en RGB de 8 bits, normalizada a 0–1, sin retocar niveles |
| Área de texto | 3–25 % de la imagen: unión de las cajas de texto detectadas, incluido su fondo |
| Bloques de texto | 1–3, contando los títulos de paneles |
| Sujeto principal | Alto ≥ 15 % del cuadro |

Las cajas y el sujeto se estiman desde los píxeles, sin confiar en coordenadas declaradas
en el plan. El gate distingue cajas vacías de cajas con glifos y también busca títulos
blancos en la franja superior. No reemplaza revisar la legibilidad o el significado:
tipografías, fondos y objetos distintos del formato pueden provocar falsos positivos o
negativos. En vídeo revisa un cuadro por segundo o uno por plano; todos deben pasar.
`--crop X0 Y0 X1 Y1` mide solo el encuadre indicado, sin ampliarlo ni cambiarle el contraste.


## Humanos realistas (figuras generadas, opcional)

Las figuras procedurales sobre MakeHuman sirven para el borrador. Para una miniatura que se lea como persona real,
cada figura se genera en dos pasos y entra al plan con `"model": "glb"`:

1. **Imagen** de cuerpo entero con fondo gris neutro, la pose y la ropa que pide la miniatura (3:4, ~1 crédito en Higgsfield con `auto`).
   Pide vista 3/4, no perfil, y manos visibles si deben ir en los bolsillos.
2. **3D** con `hyper3d_rodin_v2_5_fast_image_to_3d`, `ta_pose=false`, esa imagen como `image_references` (~3 créditos, ~40 s).
   Descarga el `.glb` a tu carpeta de proyecto (`shorts/<slug>/glb/<nombre>.glb`).
   El rig (Meshy, +5 créditos) solo hace falta si la pose no sale de la imagen: borra antes el clip «baselayer» del GLB.

Coste medido: **4 créditos por figura** (12 figuras = 48). **Los GLB no vienen con la skill**: la licencia de lo generado
no es CC0, así que están en `.gitignore` y cada alumno genera los suyos con este paso.

En el plan:

```json
{"id": "cocinera", "model": "glb", "glb": "glb/cocinera.glb", "color": "#C90A10",
 "rotation": 232, "bbox": [0.349, 0.25, 0.082, 0.599], "spec": {"material": "mate"}}
```

- `spec.material`: `mate` pinta la figura de un solo color (rojo/azul de las miniaturas con figuras de color:
  rugosidad .72, algo de sheen, sin transmisión; `rugosidad` y `sheen` se pueden ajustar) y `real` conserva las texturas del GLB.
- `rotation`: grados sobre el eje vertical. 0 mira a la cámara de la escena; el frente es `(sin r, -cos r)`.
  Se mide con una prueba rápida de 4 giros (0/90/180/270) antes de fijarlo.
- El kit hornea la malla en reposo, quita el esqueleto y el clip, y pone el origen en los pies, de modo que `bbox` y `rotation` funcionan como en cualquier figura.
- Plan de ejemplo: `ejemplos/miniatura-demo/thumb_plan.json`.

En la caja L40S usa Cycles con OptiX (ver `render-nube.md`); una miniatura a 1280×720 con 32 muestras tarda segundos tras el arranque en frío,
que cuesta ~1 minuto. Mide el crédito de la caja antes de lanzar: una caja nueva no trae las librerías de Blender y hay que instalarlas.
