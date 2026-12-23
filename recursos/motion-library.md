# Librería de motion (animación de personajes)

Generar movimiento nuevo con IA pide GPU NVIDIA. En Mac usamos clips prebuilt de Mixamo.

## Fuente principal: Mixamo (Adobe)

- **URL**: mixamo.com
- Gratis con cuenta Adobe
- Miles de clips de mocap (caminar, correr, sentarse, gestos, bailes, pelear...)
- Formato: FBX con rig estándar

### TOS de Mixamo
- Se pueden usar en proyectos (videos, juegos, películas)
- NO redistribuir el pack crudo de FBX
- SÍ se pueden incluir aplicados a TU personaje en TU proyecto
- Para la skill: los FBX de Mixamo NO se comparten; cada alumno los baja con su cuenta Adobe
  a mano desde mixamo.com (ver «Descarga manual» abajo y `LICENCIAS.md`)

## Descarga manual (la única vía)
No hay script de descarga: Mixamo no ofrece API pública y automatizarla obligaba a copiar el token de tu sesión de
Adobe desde las herramientas del navegador, algo que no se debe hacer. Haz esto:
1. Entra a mixamo.com con tu cuenta de Adobe (gratis).
2. Busca cada clip de la tabla de abajo por su nombre en inglés y pulsa «Download».
3. Formato «FBX Binary (.fbx)», «Without Skin» (sin malla), 30 fps, sin comprimir.
4. Guárdalo en `recursos/assets-3d/motions/fbx/` con el nombre que dice `recursos/assets-3d/motions/INDEX.md`.
`mixamo_catalog.json` y `index.json` listan los 30 clips mínimos; no se redistribuyen los FBX.

## Clips mínimos para arrancar (30 clips)

### Básicos (10)
| Clip | Buscar en Mixamo | Uso |
|---|---|---|
| idle_01 | "Idle" | personaje esperando |
| idle_breathe | "Breathing Idle" | personaje hablando |
| walk_01 | "Walking" | caminar normal |
| walk_slow | "Slow Walk" | caminar pensando |
| run_01 | "Running" | correr |
| sit_01 | "Sitting Idle" | sentado en silla |
| stand_up | "Standing Up" | levantarse |
| turn_left | "Turn Left" | giro |
| look_around | "Looking Around" | mirar alrededor |
| head_shake | "Head Shake" | negar |

### Gestos (10)
| Clip | Buscar en Mixamo | Uso |
|---|---|---|
| pointing | "Pointing" | señalar algo |
| shrug | "Shrug" | no sé |
| thumbs_up | "Thumbs Up" | aprobación |
| clapping | "Clapping" | aplaudir |
| wave | "Waving" | saludar |
| thinking | "Thinking" | pensar |
| surprised | "Surprised" | sorpresa |
| facepalm | "Face Palm" | frustración |
| arms_crossed | "Arms Crossed" | cruzar brazos |
| hand_raise | "Hand Raise" | levantar mano |

### Acciones (10)
| Clip | Buscar en Mixamo | Uso |
|---|---|---|
| pick_up | "Picking Up" | recoger objeto |
| push | "Pushing" | empujar |
| fall | "Falling" | caer |
| jump | "Jumping" | saltar |
| dance_01 | "Hip Hop Dancing" | bailar (celebración) |
| phone_talk | "Phone Talk" | hablar por teléfono |
| typing | "Typing" | teclear |
| drink | "Drinking" | beber |
| eat | "Eating" | comer |
| sleep | "Sleeping" | dormir |

## Formato de salida

Después de descargar de Mixamo:
1. Importar FBX en Blender
2. Retargetear al rig de nuestro personaje (MPFB/Rigify)
3. Exportar como `.json.gz` (formato del pipeline) o `.blend` action
4. Guardar en `04-assets-propios/motions/<nombre>.json.gz`

## Script de retargeteo (a construir)

`pipeline/retarget_mixamo.py` — toma un FBX de Mixamo y lo retargetea
al rig del personaje low-poly. Usa la librería de Blender (bpy).

## Alternativas futuras

- **CMU Mocap** (Carnegie Mellon): 2500 clips, dominio público
  URL: mocap.cs.cmu.edu — formato ASF/AMC, convertir con script
- **AMASS** (MPI): compilación de varios datasets. Requiere licencia académica.
- Texto a movimiento con IA: necesita GPU NVIDIA (o en la nube).
