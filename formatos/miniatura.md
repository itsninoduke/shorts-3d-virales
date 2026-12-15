# Miniatura (Blender Thumbnail) — guía de build (versión ES)

## Qué es
Recrea una miniatura de YouTube como **escena Blender editable** a partir de una imagen de
referencia + una receta JSON declarativa. Orquestador Python que llama a Blender (Cycles).
Default 2560×1440 ("2K").

## Pipeline (CLI: `scripts/thumbnail.py`)
```
pip install -r requirements.txt  (Pillow>=10, numpy>=1.24)
thumbnail.py doctor              (encuentra Blender 5.2, ffmpeg)
thumbnail.py build <job.json> --out ~/thumbnails/<name>
```
Subcomandos: `cast | preview | build | verify | doctor`. Demo: `build examples/avocado/shot.json`.

`pipeline()`:
`recipe.load` (valida JSON + ref, aspecto ≤3.5%) → `casting.preflight` (**GATE DURO**) →
`sources/providers.resolve` (baja + verifica sha256 cada `.glb`) → `casting.bind` (pose de `.npz`) →
Blender `scene.py` (Cycles: estudio, cámara orto/persp, luces de área; `import_scene.gltf`; normaliza
modelo a `height`, aplica pos/rot/scale + overrides de material + bones; `title_objects()`; renderiza
beauty/clay/alternate/background/no_titles + un pass de IDs) → guarda `thumbnail.blend` → `review.py`
(IoU/fill de bbox vs `target_box`, hasta 3 intentos, `repair()` auto-ajusta pos/height) → preview
(≤960 px) → final (2560×1440) → `credits.txt`, `receipt.json` (sha256 de todo; `verify` reconstruye
y compara byte a byte, seed=23).

## Texto/título + sujeto
- Títulos = **objetos FONT-curve 3D reales** parenteados a la cámara, en coords normalizadas x/y (0..1),
  tamaño = fracción de alto de frame, material EMISSION plano "ink". NO es composite 2D. Backplate
  opcional = curva POLY con pestaña puntero.
- El modelo sujeto NO lo elige el agente libre: `casting.json` (keyed por SHA-256 de la referencia)
  nombra cada slot; `published` PIN-ea el sha256 exacto del `.glb`. `recipe asset {id}` resuelve vía
  `catalog.json` (avocado.glb bundled, Khronos CC0).

## Dependencias / swap
- **Blender 5.2 LTS (Cycles) REQUERIDO**; GPU OPTIX/METAL/CUDA/HIP auto, CPU fallback. Python 3.10+.
- ffmpeg solo para montage. Modelos: Khronos / Objaverse (HuggingFace) / Sketchfab / Poly Haven — todos libres/CC.
- **Sin LLM para títulos** (texto humano en JSON). **Sin API keys en el render.** Único pago = doc del connector.
- Fuentes: solo Bfont default de Blender — **no hay .ttf shipped**.

## Cambios ES (el #1 es la fuente)
- Título es Unicode libre: ñ/á/é/í/ó/ú/¿/¡ pasan validación (solo bloquea ctrl <32, cap 120 chars).
  PERO `scene.py` NO carga `.ttf` → tildes salen con Bfont (feo/plano). **HAY que agregar fuente**:
  en `scene.py title_objects` poner `font.font = bpy.data.fonts.load(path)` + shippear un `.ttf` con
  acentos completos. **Cambio #1.**
- "bold" = `font.offset=.024` (engrosado geométrico), NO una tipografía bold → cargar una `.ttf`
  pesada real (Impact/Anton) para el look de miniatura ES.
- Palabras ES largas disparan "backplate excede el frame" → acortar o bajar tamaño.
- Catalog/casting demo todo inglés (avocado, Coca-Cola, YOU/MACHINE) → autoría propia.

## Reusar vs reconstruir
- **Reusar tal cual** (sin lock de inglés): motor de render (`scene.py`, `recipe.py`, `sources.py`,
  `review.py`), CLI, descarga/catálogo de modelos, verify/receipt.
- **Agregar/reconstruir**: (a) carga de fuente + `.ttf` ES en `scene.py`; (b) nuestro `catalog.json`
  + `casting.json` por referencia; (c) doc del connector si queremos su workflow exacto (gated).

## Gotchas
- **Casting gate pesado**: cada referencia necesita entrada `casting.json` keyed por su SHA-256 o
  bloquea ("CASTING MISSING") antes de Blender. Sistema anti-trampa/provenance — lento de iterar.
- `published` pin-ea sha256 exacto; no se cambian modelos libremente.
- Todo sujeto necesita `target_box`; render falla si el modelo no llena el box (min_fill/min_iou).
  Auto-repair ajusta pos/height ONLY, orto, 3 intentos.
- `scene.py`/`motion.py`/`camera_points.py` corren dentro del Python de Blender (bpy), no el del sistema.
- `native_kit.py` (37 KB) = ruta SEPARADA "modelos propios / cuarto en blanco", no la usa el CLI principal.
- `verify` exige reproducibilidad byte a byte; montage necesita ffmpeg + cues + `montage:true`.
