# Catálogo de SFX CC0 para canal-faceless

Banco de efectos de sonido (~60 clips) organizado por categoría.
Equivalente a la sfx-library de Mr Omi, construido desde cero con fuentes CC0.

## Fuentes verificadas

1. **Freesound.org** — filtrar por "Creative Commons 0" (CC0)
2. **Pixabay SFX** — pixabay.com/sound-effects (Content License)
3. **Sonniss GDC Bundle** — sonniss.com (royalty-free, yearly free pack)
4. **ZapSplat** — zapsplat.com (free tier, Standard License)

## Categorías y cantidad mínima

### transiciones (12 clips)
| ID | Nombre | Buscar en Freesound/Pixabay |
|---|---|---|
| whoosh_01-04 | Whoosh suave/medio/fuerte/reversa | "whoosh", "swish" |
| hit_01-04 | Impacto suave/medio/fuerte/subgrave | "impact", "hit", "boom" |
| riser_01-02 | Riser corto (1s) / largo (3s) | "riser", "tension riser" |
| drop_01-02 | Drop/caída post-riser | "drop", "bass drop" |

### UI / interfaz (8 clips)
| ID | Nombre | Buscar |
|---|---|---|
| click_01-02 | Click suave / click digital | "ui click", "button click" |
| pop_01-02 | Pop burbuja / pop notificación | "pop", "bubble pop" |
| slide_01-02 | Slide entrada / slide salida | "slide", "swipe" |
| ding_01-02 | Ding correcto / ding error | "ding", "notification" |

### ambiente (10 clips)
| ID | Nombre | Buscar |
|---|---|---|
| room_01-02 | Cuarto silencioso / oficina | "room tone", "office ambience" |
| city_01-02 | Ciudad día / ciudad noche | "city ambience", "traffic" |
| nature_01-02 | Bosque / lluvia suave | "forest ambience", "rain" |
| space_01-02 | Espacio / dron sci-fi | "space ambience", "sci-fi drone" |
| crowd_01-02 | Multitud murmurando / estadio | "crowd murmur", "crowd cheer" |

### foley (10 clips)
| ID | Nombre | Buscar |
|---|---|---|
| steps_01-02 | Pasos concreto / pasos madera | "footsteps concrete", "footsteps wood" |
| door_01-02 | Puerta abrir / puerta cerrar | "door open", "door close" |
| paper_01-02 | Papel arrugando / página pasando | "paper crumple", "page turn" |
| keyboard_01-02 | Tecleo rápido / tecla enter | "keyboard typing", "key press" |
| glass_01-02 | Vidrio tintineo / vidrio romperse | "glass clink", "glass break" |

### voz/reacción (8 clips)
| ID | Nombre | Buscar |
|---|---|---|
| gasp_01-02 | Gasp sorpresa / gasp miedo | "gasp", "surprised gasp" |
| laugh_01-02 | Risa corta / risa de fondo | "short laugh", "chuckle" |
| hmm_01-02 | Hmm pensando / ajá | "thinking hmm", "aha" |
| wow_01-02 | Wow asombro / oh no | "wow", "oh no" |

### musical (8 clips)
| ID | Nombre | Buscar |
|---|---|---|
| stinger_01-04 | Stinger curioso/tenso/épico/cómico | "stinger", "musical sting" |
| drum_01-02 | Redoble / golpe de timbal | "drum roll", "timpani hit" |
| bass_01-02 | Nota grave corta / subgrave | "bass note", "sub bass" |

## Formato

- WAV 48kHz 16-bit (o 44.1kHz mínimo)
- Nombrar exacto: `<categoria>/<id>.wav` (ej: `transiciones/whoosh_01.wav`)
- Duración: 0.3-5s por clip (ambiente puede ser 10-30s)
- Normalizar pico a -3dBFS

## Descarga rápida

```bash
mkdir -p sfx-cc0/{transiciones,ui,ambiente,foley,voz,musical}
# Después descargar cada clip de Freesound/Pixabay y poner en su carpeta
```

## sfx_list.json (lo genera el script de setup)

```json
{
  "whoosh_01": {"path": "transiciones/whoosh_01.wav", "category": "transiciones", "tags_es": ["whoosh", "transicion"]},
  "hit_01": {"path": "transiciones/hit_01.wav", "category": "transiciones", "tags_es": ["impacto", "golpe"]}
}
```
