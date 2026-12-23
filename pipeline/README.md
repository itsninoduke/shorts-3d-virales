# Pipeline canal-faceless (v1.1.0)

Scripts que llevan un short faceless de un guion a `shorts/<slug>/<slug>_final.mp4`.
Lo normal es no llamarlos a mano: `studio.py` los encadena con los gates (ver `../SKILL.md`).
Todo se corre desde la carpeta que contiene `shorts/`.

## Scripts

| Script | Qué hace | Entrada | Salida |
|---|---|---|---|
| `studio.py` | Orquestador: un comando por paso, candados de gates y tiempos | slug | todo lo de abajo |
| `config.json` | Valores por defecto (dianas, rutas, formatos, CTA de marcador) | — | — |
| `config.local.json` | Tus datos privados; pisa a config.json. No viene en el zip, lo creas tú | — | — |
| `lint_es.py` | Bandas del guion: palabras, palabras/s, frases, muletillas | say.txt | PASA/FALLA |
| `fish_tts.py` | Voz con Fish Audio | say.txt | voz.wav |
| `cut_voice_es.py` | Alinea palabras (faster-whisper ES) y quita silencios > 0.4 s | voz.wav | words.json + voz_cut.wav |
| `shot_plan.py` | Planos con frames, cortados en inicio de palabra (+ cola de audio en el último) | words.json + plan.json | shots.json |
| `plan_check.py` | Gate: guion, fuentes de facts.md y planos | carpeta del short | .gates/plan_check.json |
| `render.py` | Blender en segundo plano (Mac y Windows), plano a plano con `blender/build_shots.py` | escena base + escenas.py + shots.json | stills/shot_NN.png o frames/frame_NNNN.png |
| `stills_check.py` | Gate técnico de los stills | stills/ | .gates/stills_check.json |
| `critic.py` | Gate: revisor independiente (`--auto` = `claude -p`), ≥ 7/10 por plano | stills/ + shots.json | .gates/critic.json |
| `mix_audio.py` | Voz + música (relativa a la voz) + SFX, cola y fundido, limitador x4, LUFS iterativo | voz_cut.wav + música + sfx_hits.json | mix.wav |
| `subs_es.py` | Subtítulos (Anton 88 px, 1-4 palabras, máx. 24 caracteres) | words.json | subs.srt + subs.ass |
| `assemble.py` | Frames + audio + subtítulos quemados, upscale NEAREST, H.264 | frames/ + mix.wav + subs.ass | <slug>_final.mp4 |
| `qa_short.py` | QA del video: duración, resolución, LUFS, true peak, cola, subtítulos | <slug>_final.mp4 | PASA/FALLA |
| `finish_gate.py` | Gate final: todos los gates vigentes + qa en línea + render vigente | carpeta del short | .gates/finish.json |
| `publicar.py` | Manifest de subida con tu CTA y link (no sube nada) | meta.json + <slug>_final.mp4 | upload_manifest.json |
| `upscale_psx.py` | Upscale NEAREST aparte (no hace falta: `armar` ya escala x4) | frames PNG | frames PNG escalados |
| `render_mac.sh` | Legacy. Usa `render.py` o `studio.py render` | — | — |

## Flujo típico (con studio.py)

```bash
S=<ruta de la skill>/pipeline/studio.py
python3 $S new <slug> low-poly
python3 $S lint <slug>
python3 $S voz <slug>                # --en-seco: sin Fish, deja una voz de PRUEBA local (final la rechaza)
python3 $S cortar <slug>
python3 $S planos <slug>             # explica plan.json: start_word, end_word, cam_type, description, lugar (+ tipo, camara)
python3 $S shot_plan <slug>          # necesita plan.json
python3 $S stills <slug>             # necesita escenas.py
python3 $S revisar <slug>
python3 $S auditar <slug> --etapa stills --revisor   # 1-2 rondas, luego --gate -> stills_review.ok
python3 $S storyboard <slug>
python3 $S clay <slug>               # exige stills_review.ok
python3 $S aprobar <slug>            # exige storyboard y clay; render y armar piden aprobado.json
python3 $S render <slug>
python3 $S audio <slug>              # usa sfx_hits.json si existe
python3 $S armar <slug>
python3 $S qa <slug>
python3 $S final <slug>
python3 $S entregar <slug>
python3 $S publicar <slug>
```

## Los mismos pasos a mano (sin candados)

```bash
python3 pipeline/lint_es.py shorts/<slug>/say.txt
python3 pipeline/fish_tts.py shorts/<slug>/say.txt -o shorts/<slug>/voz.wav
python3 pipeline/cut_voice_es.py shorts/<slug>/voz.wav --out-dir shorts/<slug>
python3 pipeline/shot_plan.py shorts/<slug>/words.json shorts/<slug>/plan.json -o shorts/<slug>/shots.json --format low-poly --audio shorts/<slug>/voz_cut.wav
python3 pipeline/plan_check.py shorts/<slug>
python3 pipeline/render.py blender/scene_lowpoly_base.blend shorts/<slug>/stills --format low-poly --short shorts/<slug> --mode stills --shots all
python3 pipeline/stills_check.py shorts/<slug>
python3 pipeline/critic.py shorts/<slug> --auto
python3 pipeline/render.py blender/scene_lowpoly_base.blend shorts/<slug>/frames --format low-poly --short shorts/<slug> --mode frames --shots all
python3 pipeline/mix_audio.py shorts/<slug>/voz_cut.wav -o shorts/<slug>/mix.wav --music recursos/musica-cc0/curioso/pad_cmajor_30s.wav --sfx shorts/<slug>/sfx_hits.json
python3 pipeline/subs_es.py shorts/<slug>/words.json --out-dir shorts/<slug>
python3 pipeline/assemble.py shorts/<slug>/frames shorts/<slug>/mix.wav --format low-poly --upscale 4 --subs shorts/<slug>/subs.ass -o shorts/<slug>/<slug>_final.mp4
python3 pipeline/qa_short.py shorts/<slug>/<slug>_final.mp4 --subs shorts/<slug>/subs.srt --words shorts/<slug>/words.json
python3 pipeline/finish_gate.py shorts/<slug>
python3 pipeline/publicar.py shorts/<slug>
```

Ojo: a mano, `render.py` no escribe el sello `frames/render.json`, así que `finish_gate`
falla en «Render vigente». Para un short que vas a publicar, renderiza con `studio.py render`.

## Dependencias

- Python 3.10+ con numpy, pillow y faster-whisper (modelo `small`, se baja solo la primera vez).
- ffmpeg y ffprobe en el PATH.
- Blender 5.2 o más nuevo (probado con 5.2.3) en el PATH, en `/Applications/Blender.app` o en
  `Program Files\Blender Foundation`; o pon la ruta en `blender_bin` de `config.local.json`.
- Claude Code (`claude` en el PATH) para `critic.py --auto`.
- Fish Audio, sin datos privados en `config.json`:
  - API key: variable de entorno `FISH_API_KEY`, o el archivo `.env` en la raíz de la skill
    con `FISH_API_KEY=...`.
  - Voice id: variable de entorno `FISH_VOICE_ID`, o `config.local.json` con
    `{"fish_voice_id": "..."}`. También acepta `FISH_MODEL` / `fish_model` y `FISH_SPEED` / `fish_speed`.

Ejemplo de `config.local.json`:

```json
{
  "fish_voice_id": "TU_VOICE_ID",
  "fish_model": "s3-pro",
  "cta_default": "El sistema completo está en el link de mi canal",
  "link_default": "https://tu-negocio.com",
  "keyword_default": "GUIA",
  "hashtags_default": "#shorts #curiosidades #cuerpohumano"
}
```

En YouTube no se dice «comenta»: en los shorts, los links de la descripción y de los comentarios no
se pueden tocar, así que el CTA manda al link de tu canal. `keyword_default` es la palabra de
ManyChat para cuando subes el mismo video como reel en Instagram. `publicar` pone `cta_default`
en la primera línea de la descripción y `hashtags_default` al final (o `hashtags` del `meta.json`
del short, si lo pones).

## Bandas (de 50 outliers reales) y dónde se miden

| Métrica | Mínimo | Diana | Máximo | Gate |
|---|---|---|---|---|
| Duración del video | 20 s | 30 s | 45 s | qa, final |
| Palabras | 70 | 83 | 96 | lint, plan_check |
| Palabras/s | 2.3 (aviso) | 2.77 | 3.2 | lint |
| Frases | 4 | 6 | 8 | plan_check (en lint, aviso) |
| Planos | 6 | 9 | 14 | plan_check |
| Duración de plano | 1.5 s | 2.74 s | 5 s | plan_check |
| Loudness | diana -0,5 | `audio.target_lufs` del formato (low-poly/cartoon -15, roblox -14) | diana +0,5 | audio, qa, final (`registro.loudness`: un solo número por formato; `qa.lufs.tol` es la tolerancia) |
| True peak | — | — | -1.0 dBTP | qa |
| Cola tras la última palabra | 0.25 s | 0.5 s | 1.5 s | qa |
| Subtítulos sobre la voz | 90 % | — | — | qa |
