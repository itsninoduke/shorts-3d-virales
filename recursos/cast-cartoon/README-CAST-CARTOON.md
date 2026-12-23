# Cast Cartoon — Sistema de visemas para lip sync

5 personajes × 13 visemas = 65 sprites PNG (256×256, fondo transparente).

## Personajes
| ID | Nombre | Accesorio | Color |
|---|---|---|---|
| hero | Narrador | Gorra azul | #4A90D9 |
| doctor | Doctora | Banda blanca | #FFFFFF |
| scientist | Científico | Goggles verdes | #90EE90 |
| worker | Obrero | Casco naranja | #FFA500 |
| kid | Niño | Gorra dorada | #FFD700 |

## Visemas (13 shapes)
sil, PP, FF, TH, DD, kk, CH, SS, nn, RR, aa, OO, EE

Mapping completo de fonemas españoles en `apply_visema.py`.

## Archivos
- `generate_visemas.py` — genera los 65 PNGs con Pillow (sin API externa)
- `apply_visema.py` — aplica lip sync en Blender desde words.json
- `visema_atlas.json` — atlas con metadata de cada personaje y visema
- `{character}_{visema}.png` — sprites individuales

## Uso

### Regenerar sprites
```bash
python3 generate_visemas.py --outdir .
```

### Generar keyframes desde audio
```bash
python3 apply_visema.py --character hero --words path/to/words.json --fps 30
```

### Aplicar en Blender
```bash
blender -b scene.blend -P apply_visema.py -- --character hero --words words.json
```

## Por qué tan pocos archivos
El sistema usa 65 PNG propios + un script de Blender que hace el lip sync directo: menos
archivos que un set de decals completo y el mismo resultado visual.
