# 3D Animado — guía de build (versión ES)

## Qué es
Short vertical foto-real estilo **Zack D. Films** (explicadores 3D de cuerpo/ciencia). El formato
estrella (el de 255 M vistas) y el **más caro de renderizar**. Cycles foto-real, final 2K 128 spp.

## Pipeline (setup + flujo SHOTS)
1. Setup: `setup/check_setup.py --quiet`; si no "SETUP READY", seguir `setup/SETUP.md` (Blender 5.2 LTS, MPFB, pkgs, ffmpeg, voz).
2. Connector `start_here` → instrucciones + comando que re-baja scripts a `template/` (ya hecho).
3. Pedir: "haz un 3D short sobre …".

Por short (bajo el capó):
- **voz + timings**: `tools/gen-voice.py` (ElevenLabs `eleven_v4`, o `--file` audio propio) → **swap Fish ES**; `chop-voice.py` quita pausas a room tone; `tr_one.py` (faster-whisper) → `voice.wav` + `words.json`.
- **plan de planos**: `template/SHOTS.md` a mano (frames @30fps).
- **fetch assets**: `fetch_assets.sh` (~1.3 GB: Poly Haven CC0, NASA PD, Wikimedia, BodyParts3D) + `model_files.py`, `extract_bones.py`, `field_mask.py`, `clean_tee.py`/`add_name.py` (nombre en la camiseta = nombre del canal).
- **personaje**: `mpfb_char.py` — humano MakeHuman MPFB, piel SSS, ropa, rig "default", face units ARKit.
- **rig/motion**: `motion/` → Kimodo text-to-motion (`install_kimodo.py` ~21 GB, **solo NVIDIA**) O librería prebuilt ~500 clips `lib/**/*.json.gz` (Mac/sin-NVIDIA); `mpfb_motion.py` hornea motion+dedos+cara en el rig.
- **escena**: `vessels_anim.py` (5 planos). Helpers: `vessels.py` (crecimiento por space-colonization), `city.py` (ciudad con geometry-nodes), `bones.py` (huesos BodyParts3D). Close-up: `closeup/scene.py`+`anim2.py` (scan Renderpeople).
- **look**: `vessels_tex.py` (Cycles foto-real) / `vessels_clay.py` (Workbench clay).
- **render**: `RENDER_CLAY_FAST5.sh` (~10 min, 3 Blender paralelos), `RENDER_PREVIEW.sh` (1fps 2K ~20 min), `RENDER_FINAL_2K.sh` (888 f, 128 spp, EXR lineal, **~7.5-8 h**, resumible `SKIP_EXISTING`), `RENDER_LOWQ/FAST`.
- **grade**: `grade.py` compositor EXR→PNG, color por plano + lens (bloom, barrel+CA, blur/sharpen, vignette, grain por frame). Re-gradeable sin re-render.
- **audio/sfx**: `tools/gen-sfx-el.py` (ElevenLabs SFX) → **swap**, `sfx/mix_vessels.py` (4 capas, música ducked, master −15 LUFS), `gen_music.py`. Sin-ElevenLabs: 44 `.wav` en `sfx-library/` + música propia.
- **assemble**: ffmpeg PNG+wav → H.264 (crf16, faststart) + stems CapCut.
- **Gate**: `tools/shot_gate.py` bloquea render salvo que cada plano cite un **frame de referencia REAL** + char/motion reales (rechaza refs IA).

## Dependencias / swap
- Blender 5.2 LTS; MPFB 2.0.18 + 3 packs MakeHuman CC0; Python 3.14 + numpy/pillow/faster-whisper; ffmpeg 8.1; Git Bash.
- **Kimodo** (`nv-tlabs/kimodo`), torch cu128, Llama-3-8B + LLM2Vec, ~21-25 GB, **solo NVIDIA RTX** (Win/Linux). `motion/_motion_correction.cp311-win_amd64.pyd` = módulo Windows-only.
- **Pago: ElevenLabs** (Creator) → **swap Fish ES**. + membresía Skool (key connector, caduca).
- GPU: OPTIX/METAL/HIP vía `CYCLES_DEVICE`. ~100 GB disco, 16 GB+ RAM.
- Libres: Poly Haven CC0, NASA PD, Wikimedia CC BY-SA, BodyParts3D CC BY-SA 2.1 JP, Renderpeople free.

## Reusar vs reconstruir
- **Reusar (código del creador sobre assets libres)**: `gen-voice.py`, `chop-voice.py`, `tr_one.py`, `skill_env.py`, `gen-sfx-el.py`, `gen_music.py`, `grade.py`, todos los `RENDER_*.sh`, patrón `fetch_assets.sh`, `vessels.py`, `city.py`, `bones.py`, `mpfb_char.py`, lógica de escena `vessels_anim.py`, el sistema de motion (Kimodo=de NVIDIA; librería=auto-generada), `shot_gate.py`.
- **NO redistribuir / reconstruir**: método+docs del connector + los 2 scripts de short terminados (producto pagado de Mr Omi; redistribuir = piratería); `reference/analysis/*` (top-50 Zack, solo estudio); los shorts vessels/stitches son "recreación estilo Zack D. Films, test privado".
- **ES**: nuestros temas, guiones, planes de plano, voz, prompts de SFX; nuestras líneas de crédito para los assets CC0/CC-BY.

## Cambios ES
- `tr_one.py` usa `small.en` → multilingual (`small`/`medium`) para timings ES.
- `gen-voice.py` guía inglesa ("spell phonetically"), tags v4 `[calm]` → voz ES (Fish/clon).
- Contenido US-coded: estilo Zack, "football field" como metáfora de escala, "−15 LUFS como Zack D. Films". `SHOTS.md` en inglés → reescribir.
- Sin captions quemados en el pipeline (voz sola; subs los pone el usuario). Si agregamos subs ES: riesgo tildes/ñ de whisper.

## Gotchas / Mac
- **Render final 2K ~7.5-8 h (NVIDIA RTX)**; previews 10-20 min. Resumible. → candidato #1 a **GPU cloud**.
- Hecho para Windows 11 + NVIDIA OPTIX. `.sh` usan `cygpath -w` → reemplazar por rutas abs en Mac. `.ps1` Windows-only → `caffeinate -i`. **Kimodo solo NVIDIA** → en Mac, cap a la librería de motion (sin motion nuevo). Mac=METAL, más lento, un Blender a la vez, `RENDER_FINAL_FAST.sh`.
- Flicker: NO activar persistent data de Cycles cuando la geo se reconstruye por frame (`anim2.py`); `grade.py` re-siembra grain por frame.
- `shot_gate.py` bloquea render sin frames de referencia reales + char/motion reales.
