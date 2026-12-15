# Shorts 3D Virales con Claude

Skill de Claude Code para producir shorts 3D virales de punta a punta — investigación, guion, voz, escenas en Blender, render, audio, subtítulos y entregable listo para subir.

Español. Gratis. Sin suscripciones.

## Qué hace

Le dices a Claude "haz un short sobre por qué duele pisar un Lego" y sale un video vertical 9:16 de ~30 segundos con:
- Escenas 3D reales en Blender (no IA generativa de video)
- Tu voz clonada en español (Fish Audio, $0.01/segundo)
- Subtítulos sincronizados palabra por palabra
- Música y efectos de sonido (CC0, gratis)
- Los números virales medidos en 50 shorts que suman +200M de vistas

## Resultado

| Métrica | Valor |
|---|---|
| Duración | ~30s (rango 25-40) |
| Planos | ~9 (3-16) |
| Largo de plano | 2.7s |
| Subtítulos | 52% del tiempo |
| Palabras/segundo | 2.5-2.8 |
| Loudness | −10.4 LUFS |
| Formato | 9:16 1080x1920 30fps |

## Instalar

```bash
# 1. Clona el repo en la carpeta de skills de Claude Code
git clone https://github.com/itsninoduke/shorts-3d-virales.git ~/.claude/skills/shorts-3d-virales

# 2. Abre Claude Code y pide que verifique
#    "revisa el setup del skill de shorts 3D"

# 3. Haz tu primer short
#    "haz un short low-poly sobre por qué duele pisar un Lego"
```

## Requisitos

- **Claude Code** (Claude Pro/Max/Team)
- **Blender 5.2 LTS** (gratis, se instala solo)
- **ffmpeg** (gratis)
- **Python 3.12+** con `faster-whisper` (alineación de palabras)
- **Fish Audio** cuenta con tu voz clonada (~$5/mes el plan básico)

El skill verifica todo antes de empezar y te dice qué falta.

## Formatos

| Formato | Look | Máquina | Tiempo |
|---|---|---|---|
| **low-poly** | PSX pixelado, datos/historia | Mac/PC cualquiera | ~15 min |
| roblox | bloques estilo Roblox | Mac/PC | ~20 min |
| cartoon | 2.5D dibujado con personajes | GPU recomendada | ~30 min |
| 3d-animado | foto-real tipo Zack D. Films | GPU NVIDIA | ~1 hora |
| 3d-documental | data-doc 16:9 con gráficos | GPU recomendada | ~2 horas |

**Empieza con low-poly.** Corre en cualquier Mac o PC sin GPU dedicada.

## Flujo

```
"haz un short low-poly sobre <tema>"
```

Claude hace todo automáticamente:

1. **Investiga** — busca datos reales, mínimo 2 fuentes por dato
2. **Guion** — curiosity gap + escalada + "y resulta que..." + twist
3. **Voz** — Fish Audio con tu clon → corta silencios → alinea palabras
4. **Planos** — shot plan sincronizado al audio, timed por palabra
5. **Escenas** — construye en Blender: personajes, mundo, cámara, luz
6. **Preview** — stills para revisar ANTES del render completo
7. **Render** — Blender EEVEE o Cycles según formato
8. **Audio** — música + SFX CC0 + mezcla a −10.4 LUFS
9. **Armar** — video final 9:16 + subtítulos + stems
10. **QA** — mide duración, loudness, caption vs los números virales

## La fórmula viral (de los 50 outliers)

Cada short que sale de este skill sigue la fórmula medida en 50 shorts con +200M de vistas combinadas:

- **Frame 0**: la pregunta + reacción (curiosity gap)
- **Frase 1**: paradoja o dato imposible
- **Escalada**: 3-4 hechos que suben la tensión
- **Pivot**: "y resulta que..." / "lo que nadie sabe es..."
- **Twist**: la respuesta que nadie esperaba
- **Cámara**: casi sin cortes, dolly lento hacia el sujeto
- **Color**: saturado, contraste alto, sombras frías
- **Audio**: 0 segundos de silencio, narración sin pausa

## Estructura del repo

```
shorts-3d-virales/
├── SKILL.md              # Skill principal de Claude Code
├── setup/
│   ├── check_setup.py    # Verifica Blender, Python, ffmpeg, Fish
│   └── SETUP.md          # Guía manual si algo falta
├── reference/
│   ├── viral-formula.md  # La fórmula completa de los 50 outliers
│   ├── analyze_style.py  # Analiza un canal frame a frame
│   └── summary.json      # Datos medidos de los 50 outliers
├── formatos/
│   ├── low-poly.md       # Guía low-poly (empezar aquí)
│   ├── roblox.md         # Guía Roblox
│   ├── cartoon.md        # Guía cartoon
│   ├── 3d-animado.md     # Guía foto-real
│   ├── 3d-documental.md  # Guía data-doc 16:9
│   └── miniatura.md      # Miniaturas 3D
├── pipeline/
│   ├── config.json       # Configuración (voz, formato, idioma)
│   ├── fish_tts.py       # Text-to-speech Fish Audio
│   ├── cut_voice_es.py   # Corta silencios + alinea palabras
│   ├── lint_es.py        # Linter de español (tildes, ñ, números)
│   ├── subs_es.py        # Genera subtítulos sincronizados
│   ├── qa_short.py       # Gate de calidad vs números virales
│   └── render_mac.sh     # Render optimizado para Mac
├── blender/
│   ├── scene_lowpoly_base.blend  # Escena base low-poly
│   ├── create_lowpoly_scene.py   # Script de escena low-poly
│   └── setup_shot.py             # Setup de planos en Blender
├── recursos/
│   ├── sfx-cc0-catalogo.md       # 60 efectos de sonido CC0
│   ├── musica-cc0-catalogo.md    # 15 tracks CC0
│   ├── motion-library.md         # 30 animaciones Mixamo
│   ├── assets-3d-cc0.md          # Assets 3D (Poly Haven, Kenney, NASA)
│   └── fonts/                    # 10 fuentes OFL con acentos ES
└── ejemplo/
    └── lego/                     # Ejemplo: "Por qué duele pisar un Lego"
        └── README.md
```

## Quiero el sistema completo

Este skill te da el pipeline de producción de shorts 3D. Si quieres el **sistema completo de contenido diario** — reels, carruseles, YouTube, PDFs, medición, todo con tu voz y tu marca, con una sola orden — eso es **La Fábrica**.

21 skills. Tu clon de voz y avatar. Publica todos los días sin editar, escribir ni publicar a mano.

→ [**La Fábrica — maquina-ia.com**](https://www.skool.com/maquinadeleads)

## Licencia

MIT — úsalo como quieras.
