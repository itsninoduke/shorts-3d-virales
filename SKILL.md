---
name: shorts-3d-virales
version: 1.0.0
description: >
  Produce shorts 3D virales en español de punta a punta: investigación → guion viral → voz clonada
  (Fish Audio) → escenas 3D en Blender → render → música/SFX → subtítulos → entregable 9:16 listo
  para subir. Seis formatos: low-poly, roblox, cartoon, 3d-animado foto-real, 3d-documental, miniatura.
  Activar con: "haz un short 3D", "haz un short low-poly sobre <tema>", "corre shorts-3d-virales",
  "nuevo video faceless", "produce <tema> en 3D".
---

# shorts-3d-virales

`SKILL` = esta carpeta, normalmente `~/.claude/skills/shorts-3d-virales`.

## Paso 0 — Gate de setup (SIEMPRE, antes de cualquier video)

```bash
python ~/.claude/skills/shorts-3d-virales/setup/check_setup.py --quiet
```

- `SETUP LISTO` → Paso 1.
- Cualquier otra cosa → pausar y seguir `setup/SETUP.md` con el usuario. Nunca saltar el gate.

## Paso 1 — Elegir formato

Si el usuario no dijo formato, recomendar **low-poly** (corre en cualquier Mac/PC).

Leer `SKILL/formatos/<formato>.md` para las reglas de ese formato.

## Paso 2 — Crear proyecto

```bash
mkdir -p ~/shorts-3d/<slug>
```

Copiar la plantilla de config:
```bash
cp SKILL/pipeline/config.json ~/shorts-3d/<slug>/config.json
```

Editar `config.json` con: slug, formato, tema.

## Paso 3 — Investigación

Buscar datos reales sobre el tema. **Mínimo 2 fuentes verificables por dato.** Guardar en
`~/shorts-3d/<slug>/facts.md` con links.

Nunca inventar datos. Nunca clickbait falso: la respuesta del título ESTÁ en el video.

## Paso 4 — Guion

Escribir `~/shorts-3d/<slug>/script.txt` y `say.txt` siguiendo la fórmula viral de
`SKILL/reference/viral-formula.md`:

1. **Frase 1**: paradoja o dato imposible (curiosity gap)
2. **Escalada**: 3-4 hechos que suben la tensión
3. **Pivot**: "y resulta que..." / "lo que nadie sabe es..."
4. **Twist**: la respuesta que nadie esperaba

Reglas:
- Español neutro, tuteo. Cero voseo.
- ~75 palabras (30 segundos a 2.5 pal/s).
- Mono-tema. Sin intro ni despedida.
- Cada dato con fuente en facts.md.

**Gate**: leer `say.txt` en voz alta. ¿Se entiende sin ver el video? ¿Tiene curiosity gap en la frase 1?

## Paso 5 — Voz

```bash
python SKILL/pipeline/fish_tts.py ~/shorts-3d/<slug>/say.txt ~/shorts-3d/<slug>/voz.wav
```

Usa la voz configurada en `config.json` (Fish Audio). Si no hay voz configurada, pedir al usuario
que clone su voz en Fish Audio y ponga el `voice_id` en config.

Luego cortar silencios y alinear palabras:

```bash
python SKILL/pipeline/cut_voice_es.py ~/shorts-3d/<slug>/voz.wav ~/shorts-3d/<slug>/words.json
```

Resultado: `voz_cut.wav` (sin silencios) + `words.json` (timestamp de cada palabra).

## Paso 6 — Shot plan

Escribir `~/shorts-3d/<slug>/shots.py` — un shot plan sincronizado a las palabras de `words.json`.

Cada plano empieza en el timestamp de una palabra clave. Los planos siguen las reglas del formato
(`formatos/<formato>.md`): ~9 planos, ~2.7s cada uno, cámara dolly lenta, casi sin cortes duros.

## Paso 7 — Construir escenas en Blender

Según el formato:
- **low-poly**: usar `SKILL/blender/create_lowpoly_scene.py` como base
- **otros**: Claude escribe los scripts de Blender según la guía del formato

Pasos:
1. Claude escribe scripts de Python para Blender que construyen cada escena
2. Personajes, props, mundo, iluminación, cámara
3. Assets de `SKILL/recursos/assets-3d-cc0.md` (Poly Haven, Kenney, NASA — todos gratis)

## Paso 8 — Preview (stills)

Renderizar UN frame por plano. Revisar en hoja de contacto ANTES del render completo.

¿Personajes visibles? ¿Iluminación correcta? ¿Cámara no atraviesa nada? ¿Colores saturados?

Corregir hasta que los stills se vean bien.

## Paso 9 — Render

```bash
bash SKILL/pipeline/render_mac.sh ~/shorts-3d/<slug>
```

EEVEE para low-poly/roblox/cartoon (rápido, Mac). Cycles para 3d-animado (GPU, lento).

## Paso 10 — Audio

Mezclar voz + música CC0 + SFX CC0 de `SKILL/recursos/`:
- Música: de fondo, baja, sin letra
- SFX: whoosh en transición, impacto en el twist, ambiente
- Master: **−10.4 LUFS** (fuerte, comprimido, sin headroom)

## Paso 11 — Armar video final

```bash
# ffmpeg: frames + audio → video final
ffmpeg -framerate 30 -i ~/shorts-3d/<slug>/frames/%04d.png \
  -i ~/shorts-3d/<slug>/mix.wav \
  -c:v libx264 -pix_fmt yuv420p -c:a aac \
  ~/shorts-3d/<slug>/<slug>_final.mp4
```

Luego subtítulos:
```bash
python SKILL/pipeline/subs_es.py ~/shorts-3d/<slug>/words.json ~/shorts-3d/<slug>/<slug>_final.mp4
```

## Paso 12 — QA

```bash
python SKILL/pipeline/qa_short.py ~/shorts-3d/<slug>/<slug>_final.mp4
```

Verifica: duración (25-40s), loudness (−12 a −8 LUFS), caption coverage (>40%), formato 9:16.

**FAIL = no publicar.** Arreglar y volver a correr QA.

## Paso 13 — Entregar

Resultado en `~/shorts-3d/<slug>/`:
- `<slug>_final.mp4` — video listo para subir
- `<slug>_thumb.png` — miniatura (si se pidió)
- `words.json` — timestamps para CapCut
- `facts.md` — fuentes

## Reglas duras

1. **Gate de setup** siempre antes de producir.
2. **2 fuentes por dato** o no entra al guion.
3. **Preview antes de render** — nunca renderizar todo sin revisar stills.
4. **QA pasa o no se entrega.**
5. **Español neutro, tuteo, cero voseo.**
6. **Nunca acelerar la voz** — solo recorte de silencios.
7. **Un tema por short** (mono-tema).
