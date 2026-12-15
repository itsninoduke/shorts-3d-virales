# Roblox Shorts — guía de build (versión ES)

## Qué es
Short vertical 1080×1920, 30 fps, ~50 s, estilo historia "noob vs pro vs hacker" de Roblox,
100 % generado por código (Blender EEVEE).

## Pipeline (CLI único: `tools/studio.py`)
```
new <slug> [--example] → voice <slug> → words <slug> → [editar kit/shots.py] → stills <slug>
→ render <slug> → music <slug> → sfx <slug> → mix <slug> → finish <slug> → capcut <slug>
```
Blender se invoca: `blender -b --factory-startup -P kit/render_video.py -- stills|render [pct] [--shots 1-5]`.

Etapa → script:
- **new**: copia `template/project/` a `~/roblox-shorts/shorts/<slug>/` (cada short lleva su copia de kit); corre `kit/screens.py` (PNGs de pantalla de laptop).
- **voice**: `tools/voice.py` → ElevenLabs TTS + forced-alignment → `audio/voice.wav` + `words.json`; `kit/captions.py` trocea. **NOSOTROS: Fish Audio ES**.
- **autoría**: escribir `kit/shots.py` — lista SHOTS de `(t0,t1,sNN)` cortada en inicios de palabra; cada `sNN()` posa cast + cámara.
- **stills**: `render_video.py stills` → `stills/sNN.png` + `kit/contact.py` (hoja de contacto) = loop de revisión manual ANTES de render. Gate obligatorio.
- **render**: `render_video.py render` → `frames/f####.png` (EEVEE, salta existentes = resumible).
- **music/sfx/mix**: `tools/music.py`, `tools/gen_sfx.py` (ElevenLabs por `sound/cues.py`), `tools/mix.py` → `audio/mix.wav` + `capcut_manifest.json`.
- **finish**: `kit/post.py` grade → ffmpeg mux → `kit/captions.py` quema subs → `exports/<slug>_final.mp4` + QA ffprobe (tamaño/LUFS≈−14/peak).

## El look "Roblox" (kit/rbx.py, room.py, outside.py, faces.py, outfits.py, post.py)
- Cuerpo = **R6 rig FBX** (6 partes rígidas, STUD=0.3 m). Camisa/pantalón 585×559 re-UV; cabeza con FaceUV proyectada frontal.
- Outfits = decals PNG dibujados con PIL (noob a cuadros, pro traje, hacker hoodie code-rain). Caras = decals cartoon en un atlas; cambio de expresión = mover nodo Mapping FaceUV, key CONSTANT. Pelo = packs glb de Sketchfab.
- Set: muebles Poly Haven ×1.35 ("escala casa Roblox"), suburbio low-poly Kenney CC0 visto por aberturas boolean reales. Motion = mocap "Kimodo" retargeteado a 6 partes (`kmotion.py`), tilt de cintura capado (R6 no dobla). Caras flipean cada ~0.3-0.5 s + parpadeo. FX: whip pans, fire-wipe, glitch-block teleport. Grade: sat 1.45 + bloom + Standard view.

## Dependencias / swap
- ElevenLabs (voz + forced-alignment + SFX) → **swap Fish Audio** (la alineación la hacemos con whisper como en los otros formatos).
- Blender 5.x EEVEE, ffmpeg/ffprobe, PIL+numpy. Poly Haven CC0 (bajado en setup). Kenney CC0 + Exo2 (OFL) shipped.

## Reusar vs reconstruir
- **Reusar**: Kenney + Poly Haven (CC0), Exo2 (OFL), y la TÉCNICA/arquitectura del kit.
- **Reconstruir (no redistribuir de Mr Omi)**: el R6 rig FBX (CC BY-SA → redistribuir obliga CC BY-SA), pelo Sketchfab (CC BY), sus `faces.py`/`outfits.py` generadores de decals + la librería de motion Kimodo (IP del curso), scripts/docs del connector. Para ES: nuestro rig + motions + historias + outfits/caras.

## Cambios ES
- `captions.py`: `SHORT_WORDS` = stopwords inglés; split por puntuación inglesa; tamaño calibrado a "The game starts,"; grito→MAYÚS+rojo. → stopwords ES + verificar ñ/tildes (Exo2-Bold ok).
- `voice.py`: `eleven_v4` + voice ids inglés; `LOUD_TAGS`=[shouting]/[yelling]/… → Fish ES.
- Ejemplo `hide-and-seek` todo inglés; `outfits.py` imprime literal "MOM"; `outside.py` suburbio US (cerca blanca) → rehacer a estética ES.

## Gotchas / Mac
- Blender 5.2 ignora el pref de interpolación → caras/teleports resbalan por celdas del atlas; el código fuerza keys CONSTANT manual (`rbx.constant_keys`). Replicar.
- R6 sin codos/cintura → poses compensan (`hands_hips`, `TILT_MAX`).
- `frames/` ~3.5 GB, salta-si-existe (resumible); borrar tras finish.
- `stills` del frame medio = gate obligatorio antes de render.
- Windows-first; macOS sin probar (EEVEE corre en Metal). Rutas CapCut por-OS.
