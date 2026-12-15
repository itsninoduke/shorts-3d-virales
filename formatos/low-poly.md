# Low-Poly Shorts — guía de build (versión ES)

**Formato prioritario para arrancar**: es el más barato de renderizar en Mac sin NVIDIA.

## Qué es
Short vertical 9:16 (30-60 s) estilo PSX/low-poly. El truco de costo: **renderiza a 270×480 en
EEVEE con pocas muestras y hace upscale NEAREST ×6 → 1620×2880**. Ese upscale entero ES el look
pixelado, y hace los frames diminutos y rápidos. Sin Cycles, sin ray tracing.

## Pipeline (un solo motor: `studio.py`)
Orden por short:
```
new <slug> → (voz) → cut <slug> → escribir shots.py → validate → preview → render → sfx → escribir mix.py → mix → finish → qa
```
Etapa → script:
1. **Lint de guion** — `script/lint_script.py --format whatif|story|body`. Chequea contra bandas
   p10-p90 de 40 shorts virales. **Reconstruir la tabla en español** (ver §Cambios ES).
2. **Voz** — original: `voice/gen_voice.py` (ElevenLabs). **NOSOTROS: Fish Audio** (voz clonada de
   Nino, ES; memoria `feedback_fish_audio_voz_principal_14dic`). `voice/transcribe.py` (faster-whisper) como fallback.
3. **Cut** — `voice/cut_voice.py`: alinea palabras con whisper, quita silencios (**nunca** estira el
   tiempo), escribe `words.json` + `PLAN.md` (borrador de planos) + `voice_fx.wav` (−19 LUFS). Pasar `--lang es`.
4. **Personajes** — `kit/cast.py` (cast fijo "Characters PSX" de Mr Omi = **NO redistribuir**).
   Personaje propio: `character/own.py`+`fit.py`+`views.py` (hace un guía 2×2 + prompt; se pega a un
   generador de imagen externo; `fit.py` ajusta local con PIL/numpy/scipy, sin Blender ni API).
5. **Planos** — escribir `<slug>/shots.py` (dicts de escena Blender). Render por `kit/build_shot.py`
   (EEVEE). Sets = `kit/sets.py` + `sets_outdoor.py` (props Poly Haven CC0, rayos-X/órganos, agua micro).
6. **Movimiento** — `kit/` usa **200 clips ready** en `assets/motions/*.json.gz` (buscar con
   `motion/find_motion.py`). Motion NUEVO necesita Kimodo (text-to-motion NVIDIA + Llama3-8B, GPU) →
   **en Mac solo los 200 presets**. Esto es el "200-preset fallback".
7. **Sonido/música** — original ElevenLabs (`sound/eleven.py`, `gen_sfx.py` 290+ prompts, `gen_music.py`).
   **NOSOTROS: Fish Audio SFX/música, o música CC0** de `assets/music_cc0`. `mixer.py` = receta fija
   (−15 LUFS, crush 12-bit retro).
8. **Finish/render** — `kit/finish.py`: quema subtítulos a 270×480 nativo, upscale NEAREST ×6 →
   1620×2880, mux H.264 crf15. `qa` mide luma/contraste/loudness vs targets.

## Dependencias
- **Local/gratis**: Blender (EEVEE) + ffmpeg + faster-whisper.
- **Pago original**: solo ElevenLabs → **swap a Fish Audio** (ya pagado por Nino).
- **LLM**: Llama3-8B dentro de Kimodo (local, offline) solo como encoder de motion. El guion lo
  escribe Claude. No hay LLM cloud en el pipeline.
- Assets que se bajan en setup: Characters PSX, Poly Haven CC0, pesos Kimodo.

## Qué reusar vs reconstruir
- **Reusar (licencia propia)**: todo el motor `template/*.py`, texturas, cielos CC0, música CC0,
  `organs.blend` (BodyParts3D CC-BY-SA, **mantener crédito**), prompts de sfx, los 200 motions.
- **NUNCA redistribuir**: Characters PSX (Elbolilloduro), salida de ElevenLabs, docs/método del connector.
- **Reconstruir para ES**: tabla de lint en español, troceador de subtítulos ES, nuestra voz (Fish),
  nuestro pack de personajes.

## Cambios ES (concretos)
- `lint_script.py`: toda la tabla de formato (palabras/frases/WPS 3.58), listas de frases
  prohibidas/raras, set de pronombres YOU, números en palabras → **reconstruir medido en español**.
- `transcribe.py`/`cut_voice.py`: default `lang=en` → pasar `--lang es` (usa whisper multilingual).
- `finish.py` subtítulos: listas STOP+NUMS en inglés → reescribir el troceo para español.
  Fuente Verdana Bold ya maneja ñ/tildes.
- Voz: Fish Audio voz ES de Nino.
- Música/sfx: música force_instrumental y sfx no-verbal → casi agnósticos de idioma.

## Gotchas / Mac
- Renders 270×480 EEVEE (pocas muestras TAA) → ×6 NEAREST. ~20+2 min/plano en paralelo
  (`LOWPOLY_JOBS>1`) o 30+3.5 single.
- **Mac sin probar por Mr Omi**, pero es EEVEE (corre en Metal). Kimodo = Windows+NVIDIA; en Mac,
  solo los 200 presets de motion.
- La voz solo se acelera por recorte de silencios, nunca por time-stretch.
- Target: vertical 9:16, 30-60 s, 30 fps, −15 LUFS.
- Trampa general del pipeline faceless (memoria `feedback_faceless_pipeline_gotchas`): nohup se muere,
  whisper pide python3.12, y los modelos AÑADEN logos de marcas reales — vigilar.
