# Assets 3D CC0 para canal-faceless

Fuentes de modelos 3D libres. Lo que ya viene en la skill y su licencia: `LICENCIAS.md`.

## Fuentes por tipo

### Props y objetos (Poly Haven — CC0)
- **URL**: polyhaven.com/models
- Categorías útiles: furniture, food, electronics, tools, nature, vehicles
- Formato: glTF/blend
- **Descarga**: polyhaven.com/a/<nombre> → Download → Blend o glTF

### Kits low-poly (Kenney.nl — CC0)
- **URL**: kenney.nl/assets
- Kits recomendados:
  - `Furniture Kit` — muebles de casa
  - `Nature Kit` — árboles, rocas, plantas
  - `City Kit Suburban` — casas, calles, coches
  - `City Kit Commercial` — edificios, tiendas
  - `Food Kit` — comida low-poly
  - `Platformer Kit` — props genéricos
- Formato: glTF, FBX, OBJ
- Todos CC0 — redistribuir libre

### Humanos (MakeHuman/MPFB — CC0)
- **MakeHuman**: makehumancommunity.org (humanos parametrizados, CC0)
- **MPFB add-on**: mpfb.org (integración Blender, GPL)
- Para 3d-animado y 3d-documental

### Anatomía (BodyParts3D — CC BY 4.0)
- **URL**: https://dbarchive.biosciencedbc.jp/en/bodyparts3d/download.html
- Órganos, huesos, sistemas — para videos de anatomía
- **Crédito obligatorio** en la descripción del video: «BodyParts3D, © The Database Center for Life Science, CC BY 4.0»
  (licencia: https://dbarchive.biosciencedbc.jp/en/bodyparts3d/lic.html)

### Espacio (NASA — dominio público)
- **URL**: nasa3d.arc.nasa.gov
- Modelos 3D de planetas, satélites, estaciones
- Texturas de Tierra en alta res: visibleearth.nasa.gov

### HDRIs de iluminación (Poly Haven — CC0)
- **URL**: polyhaven.com/hdris
- Categorías: indoor, outdoor, studio, nature, urban
- Resolución: 4K mínimo para look profesional

## Estructura en disco

```
04-assets-propios/
├── polyhaven/          # props CC0 por categoría
│   ├── furniture/
│   ├── nature/
│   └── hdri/
├── kenney/             # kits low-poly CC0
│   ├── furniture_kit/
│   ├── nature_kit/
│   └── city_kit/
├── cast-lowpoly/       # nuestros personajes (a crear)
│   ├── hero/
│   ├── doctor/
│   ├── kid/
│   └── old_man/
├── mpfb-presets/       # presets de humanos MPFB
├── bodyparts3d/        # anatomía (con CREDIT.txt)
├── nasa/               # espacio, planetas
└── places-cartoon/     # sets pintados custom (a crear)
```

## Regla

Verificar licencia de CADA modelo antes de incluir en el pack.
CC0 = libre. CC-BY = poner crédito. CC-BY-SA = crédito + misma licencia.
Nunca incluir modelos "royalty-free" de sitios de terceros sin verificar que sean CC0 o CC-BY.
