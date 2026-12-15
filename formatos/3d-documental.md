# 3D Documental — guía de build (versión ES)

## Qué es
Video **16:9 YouTube** estilo data-doc (Our World in Data / Hans Rosling): gráficos 3D/2D animados
con voz en off. Final 2K (2560×1440 Lanczos). Es el formato de **videos largos**, no shorts.

## Pipeline (CLI único: `dd.py`)
```
setup → doctor [--deep] → (mpfb, assets, sounds, music) → new <name> → voice <p> → cut <p> → plan <p>
→ por plano: shot <p> <no> [--template <slug>|kind] → check → render [--final] → mix → assemble [--2k]
→ sheet/polish → capcut
```
Config en `setup/config.json` (work dir default `~/data-videos`).

Etapa → script:
- **voice**: `tools/voice.py` ElevenLabs → `voice-raw.mp3`. **NOSOTROS: Fish ES**.
- **cut**: `tools/cut_voice.py` faster-whisper timestamps + pacing documental → `voice_cut.wav` + `words.json`. **Soporta `--lang es`** (`dd.py cut <p> --lang es`).
- **plan**: `plan_times.py` → `plan.json` (lista de planos a mano) + `words.json` → `shots.json` (ventanas de frame exactas a 30 fps). Fuerza split por tipo {3d 22%, mixed 33%, 2d 30%, real 15%}.
- **shot build**: copia starter de `template/shots/<kind>/` o un template ready a `shots/<no>/`; cada plano = `build.py` (+`scene.py` si 3D) → `shots/<no>/<no>.mp4` (1920×1080, h264 CRF16, sin audio, frames exactos).
- **render tiers**: check=stills, fast=1440×810/16spp, `--final`=1920×1080/32spp. Nunca renderiza 2K; `assemble` hace upscale.
- **mix**: `mix.py` → voz + 1 cama de música + sfx por plano, master −15 LUFS.
- **assemble**: `assemble.py` → concat + mix → `out/<name>_review.mp4`, `_share.mp4`, (`--2k`) `_2k.mp4` 2560×1440 Lanczos = entregable.
- **review**: `sheet.py` (3 frames/plano), `polish.py` (cada plano vs still del ejemplo + FAIL de densidad 2D).
- **export**: `make_capcut.py` → proyecto CapCut por capas.

## La librería "ready" (35 templates de chart)
Enumerados en `template/ready/index.json` (1-35). 24 son 2D (chart planos vía `twod/`), 11 son 3D
(25-35: `earth_tiers`, `inside_3d`, `cards_3d`, `survey_field`, `crowd_grid`, `avatar_histogram`,
`figure_scatter`, `slider_3d`, `split_screen`, `water_cube`, `card_calc`).
Uso: `dd.py templates` → `dd.py shot <p> <no> --template <slug>` copia `template/ready/<slug>/*` al plano.
**Flujo de datos**: los números viven en `spec.json` (`states[].values`, `rows[]`, `title`, `footer`,
`note`); `build.py` tiene `CUES=[(frame-ref, palabra)]` que re-timean el spec sobre tu narración vía
`S.at(word)`. Cambias SOLO datos + palabras + colores de significado + timing; mantienes layout/fuentes/footer.

## Dependencias / swap
- Blender 5.2 + MPFB + 3 packs MakeHuman CC0 (~282 MB) para todo lo 3D — corre con `.blender.lock`, uno a la vez.
- **Pago: ElevenLabs** (voz "Brian" default `nPczCjzI2devNBz1zQrb`, `eleven_v4`→`multilingual_v2`) → **swap Fish ES**.
- ffmpeg, numpy, pillow, faster-whisper. Poly Haven CC0, NASA/DVIDS dominio público. Sin LLM API (Claude dirige).

## Reusar vs reconstruir
- **Reusar (método/arquitectura)**: diseño del CLI `dd.py`, pipeline plan→shots→render→mix→assemble, patrón "re-timear spec sobre palabras", convenciones `BUILD_RULES`, niveles de mix, tiers.
- **NO redistribuir (IP)**: motores `twod/` + `realistic/`, los 35 specs/layouts ready, `crowd_lib.blend`, librería de motion (~540 `.json.gz`), texturas de Tierra, recetas sfx.
- **ES**: construir nuestros propios motores/templates de chart. `examples/older-world/` (18 planos) = estudiar, no shippear.

## Cambios ES
- `cut_voice.py` ya soporta `--lang es` (whisper multilingual; auto-off EN_NUMBERS/EN_SPELL).
- Matching de números en palabras (`ddcommon` _ONES/_TENS) es solo inglés → en `plan.json` escribir `first`/`data_from` con las palabras EXACTAS habladas, no dígitos.
- Voz ES: `dd.py setup voice_id=<id> model=eleven_multilingual_v2` (o Fish). "Brian" es inglés.
- `BUILD_RULES.md` línea 36 dice "English only" → cambiar. Títulos/footers de los 35 templates en inglés = datos per-tema que reemplazas igual.
- Fuentes (Montserrat/DM Sans/Figtree/JetBrains Mono) cubren tildes/ñ.

## Gotchas / Mac
- Construido/probado en Windows; macOS sin probar.
- Render = cuello de botella: fast ~1.5-2 s/frame NVIDIA; CPU 5-10× más lento. Plano de 5 s (150 f) ≈ 4-5 min; ~10-20 GB scratch por film de 2 min. "~2h GPU/min" = estimación full-quality.
- `.blender.lock` serializa renders (uno a la vez).
- ElevenLabs/GPU = costos recurrentes (GPU resuelto con cloud si hace falta).
