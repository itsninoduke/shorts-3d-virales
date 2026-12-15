# Cartoon Shorts — guía de build (versión ES)

## Qué es
Short vertical 2K (1440×2560), ~45-65 s, historia cartoon desde un tema de una línea. Look **2.5D**.

## ⚠️ Seguridad antes de empezar
`stop_gate.py` / `lite.py hook install` escribe un **Stop-hook en `~/.claude/settings.json`** para
forzar a Claude a seguir renderizando. **NO instalar.** Usar el loop normal + waiter propio.

## Pipeline (CLI único: `lite.py`)
`lite.py` ES el motor completo (no es una variante "lite"); `engine/` = módulos Blender+tools.
Modo `quality` (render cada plano, revisa frames reales, corrige) vs `fast` (stills → un render → finish).
```
new <short> (lang=es) → voice → words → [humano escribe board.json] → direct → check
→ cards → build place → stills + critic/look → render → review → sound + music → finish
```
Etapa → script:
- **voice**: `voice.py` ElevenLabs → `voice.wav`. **NOSOTROS: Fish ES**.
- **words**: `words.py` faster-whisper OFFLINE → `words.json`.
- **direct**: `director.py` → `short.json` cinemático completo desde `board.json`.
- **cards**: `cards_py.py` — **puppet PURE PYTHON + lip-sync por visemas** → decals PNG + `track.json`.
- **build place**: `places/<name>/build.py` llama `placekit.py` en Blender.
- **render**: `engine/blender/*`. **review**: `qa.py` (frames reales + QA luma).
- **finish**: `assemble.py` (`subs.py` + `mix.py`) → `out/<name>_2k.mp4` + `_phone.mp4`.

## El look cartoon = 2.5D
- Personajes: formas 3D simples (cabeza esfera, cuerpo lofted, extremidades tubo), colores planos
  auto-iluminados, contorno de tinta por inverted-hull; cara/ropa/boca = **decals 2D proyectados**
  sobre las formas, resbalan al girar; la figura siempre mira a la lente.
- Sets: 3D pintado, node group `pk_house` (sombreado pintado + manchas), **sin tinta en el mundo**
  ("el mundo no tiene tinta, los personajes sí"), luces reales, haze, props Poly Haven.
- `menus.json` = vocabulario de diseño (sets lab/town/road/garage, cámaras, props, fx, motions).
- Ejemplos: `price99` (48 s fórmula completa), `traffic_light` (10 s mínimo), `diner` (place.json + build.py custom, demo placekit).
- 847 PNGs = partes de decal del cast (bocas de visema, caras, torsos, expresiones de 8 personajes) + ~72 texturas → **IP de Mr Omi, NO redistribuir**.

## Dependencias / swap
- Local/gratis: Blender 5.2+, ffmpeg, faster-whisper (CPU), Poly Haven CC0.
- **Pago: solo ElevenLabs** (narración + pack 73 SFX + música) → **swap Fish Audio**.
- Sin LLM API — Claude mismo planifica. GPU NVIDIA muy preferida (~8 GB frames/short, 15 GB disco).

## Reusar vs reconstruir
- **Reusar (código/método)**: `lite.py`, `director.py`, `cards_py.py`, `placekit.py`, `toon.py`,
  gates/checks, `assemble/subs/mix`, `words/voice/sound/music`, `menus.json`. `gravel_floor` Poly Haven CC0 ok.
- **NO redistribuir (IP de Mr Omi)**: `assets/cast/` (8 personajes, 847 decals, `cast.json`/`poses.json`)
  y `assets/tex/` = su arte propio (LICENSES.md: "our own drawings and code", members-only).
- **ES**: construir NUESTRO arte de cast (decals) + tex + places placekit; reusar el patrón, no su arte/código gated.

## Cambios ES
- `words.py`: default `small.en` → `lang=es` usa whisper multilingual `small` (riesgo tildes/ñ en subs).
- `voices.json`: narradores ingleses → voces ES (Fish). `voice.py` tag default `[calm]`.
- `cash_symbol` default "$" (configurable). Ejemplos todos US (dinamita, sheriff, lab 1860s) → historias ES.

## Gotchas / Mac
- Sin connector no hay docs del método (reconstruidos desde código/ejemplos).
- Windows-only probado; macOS sin probar (EEVEE corre en Metal, pesado).
- Regla "mundos únicos": cada place debe ser placekit custom; los sets stock FALLAN `lite.py gate`.
- Render pesado. No copiar su arte/historias (propietario).
