# Licencias de los recursos

Origen real de cada familia de recursos de la skill y si se puede **redistribuir dentro de un
zip** (compartir los archivos tal cual con otra persona). Usarlos dentro de tus videos es otra
cosa: lo indica la columna «Uso en tus videos».

El zip de esta versión solo lleva recursos que se pueden redistribuir. Lo que no se puede
compartir tal cual no viene en el zip: abajo, en «Lo que no viene en el zip», está cómo
conseguirlo con tu propia cuenta.

Ojo: los nombres de carpeta `sfx-cc0/` y `musica-cc0/` son históricos. No todo lo que hay dentro
es CC0: mira la tabla.

La tabla sale de los scripts de descarga y generación de la propia skill. Las licencias de
terceros pueden cambiar: verifica en la web de cada fuente antes de publicar.

## Lo que viene en el zip

| Familia | Archivos | Origen | Licencia | Uso en tus videos | Redistribuir en zip |
|---|---|---|---|---|---|
| Fuentes | `fonts/` 32 TTF, 14 familias: Anton, Archivo Black, DM Mono, DM Sans, Exo 2, Figtree, Inter, JetBrains Mono, Lato, Montserrat, Rubik, Source Sans 3, Source Serif 4, STIX Two Text | Google Fonts (`setup/descargar_recursos.py`), sin modificar | SIL Open Font License 1.1; el texto de la licencia y el copyright de cada familia van en `fonts/OFL.txt` | sí | **OK**, siempre junto con `fonts/OFL.txt` |
| SFX propios | `sfx-cc0/` 32 WAV: 7 en transiciones/, 8 en ui/, 9 en musical/, 2 en medico/ y 6 en foley/ (lista en `sfx-cc0/sfx_list.json`) | Generados con ffmpeg (tonos y ruido sintetizados) para esta skill | Propios (sin terceros) | sí | **OK** |
| SFX de Freesound | `sfx-ccby/transiciones/swoosh_01.mp3`, `ui/notification_01.mp3`, `ui/success_01.mp3` | Vistas previas de Freesound: 319590 «Shield Bash Impact» (Hybrid_V), 320655 «Level Up 01» (rhodesmas), 270404 «Jingle_Achievement_00» (LittleRobotSoundFactory) | CC BY 4.0 (pide crédito) | sí, con crédito | **OK**, siempre junto con `sfx-ccby/CREDITOS.txt` |
| Música propia | `musica-cc0/` 4 WAV: curioso/pad_cmajor_30s, tenso/drone_low_30s, epico/fifths_30s, neutro/ambient_soft_30s | Generadas con ffmpeg (acordes de tonos puros) | Propias | sí | **OK** |
| Música premium propia | `musica-cc0/premium/aldea_curiosa.wav` | Sintetizada por `pipeline/musica_premium.py` (notas, ritmo e instrumentos escritos en ese archivo) | Propia | sí | **OK** |
| Movimientos premium | `blender/movimientos_premium.py` (52 movimientos base, 312 con variantes) | Escritos por fórmula en el skill; sin capturas ni archivos ajenos | Propios | sí | **OK** |
| Mundo premium | 12 modelos, 8 texturas PBR y 3 cielos HDRI de Poly Haven (lista en `setup/descargar_mundo.py`); no van en el zip, se bajan al usarlos | polyhaven.com | CC0 1.0 | sí | **OK** |
| Órganos 3D | BodyParts3D; no van en el zip, se bajan con `setup/descargar_premium.py --organos shorts/<slug>` o con el pack 3d-animado | BodyParts3D, © The Database Center for Life Science, CC BY 4.0: https://dbarchive.biosciencedbc.jp/en/bodyparts3d/lic.html | CC BY 4.0 (pide crédito) | sí, con crédito | **OK**, citando la atribución |
| Modelos Kenney | `assets-3d/kenney/` Furniture Kit, Nature Kit, City Kit Suburban (con su `License.txt`) | kenney.nl | CC0 1.0 | sí | **OK** |
| HDRIs | `assets-3d/polyhaven/hdri/` photo_studio_loft_hall, studio_small_03, studio_small_09 (.hdr) | Poly Haven | CC0 1.0 | sí | **OK** |
| Catálogo de animaciones | `assets-3d/motions/mixamo_catalog.json`, `index.json`, `INDEX.md` | Propios (solo la lista, sin las animaciones) | Propios | — | **OK** |
| Texturas y cielos | `textures/` 15 texturas; `skies/` cielo_despejado, cielo_atardecer, cielo_noche | Generadas por código: `generate_textures.py`, `generate_textures_extra.py` y un script de Pillow para el cielo nocturno | Propias | sí | **OK** |
| Kit Roblox R6 | `blender/kit_roblox.py`, `pipeline/roblox_textures.py`; PNG generados en cada short | Geometría, caras, ropa, muebles y utilería originales creados por código; sin imágenes externas | Propios (sin modelos ni texturas de terceros); el texto usa fuentes ya incluidas con SIL OFL | sí | **OK**, conserva las licencias de las fuentes |
| Cast low-poly | `blender/cast_lowpoly.blend` (Hero, Doctor, Scientist, Worker, Kid), `blender/crowd_lib.blend` | Modelados por script en Blender para esta skill | Propios | sí | **OK** |
| Cast cartoon (visemas) | `cast-cartoon/` PNG + scripts | Generados con Pillow (`generate_visemas.py`, `generate_eyes*.py`, `generate_extra_mouths.py`) | Propios | sí | **OK** |
| Expresiones | `cast-expressions/` 5 personajes + `expression_atlas.json` | Generadas con Pillow (`generate_expressions.py`) | Propias | sí | **OK** |
| Escenas base de Blender | `blender/scene_*_base.blend` | Creadas por script (`blender/create_lowpoly_scene.py` y similares) | Propias | sí | **OK** |
| Imágenes de referencia | `docs-img/`, `docs/img/`, `ejemplos/brazo-dormido/hoja-contacto.jpg` | Renders propios de la skill (con modelos CC0 de Kenney) | Propias | sí | **OK** |

## Lo que no viene en el zip

| Familia | Por qué no viene | Cómo conseguirlo |
|---|---|---|
| Animaciones de Mixamo (30 FBX) | Los términos de Mixamo dejan usarlas en tus proyectos, pero no redistribuir los archivos de animación sueltos | A mano con tu cuenta de Adobe en mixamo.com (pasos en `recursos/motion-library.md`, «Descarga manual»); quedan en `assets-3d/motions/fbx/`. No hay script: nunca pegues tu token de Adobe en ningún sitio |
| Efectos de la biblioteca gratuita de Fish Audio | Sus términos no publican una licencia que permita redistribuir los archivos sueltos | `zsh setup/descargar-audio-cc0.sh` (Mac) baja algunos; el resto, desde la biblioteca de efectos de tu cuenta de Fish. Úsalos en tus videos, no los compartas |
| Efectos y música generados con Fish Audio | Se generan con la cuenta de cada uno; ceder esos archivos a terceros no está confirmado por escrito | Genera los tuyos con la función de efectos de sonido de tu cuenta de Fish Audio |
| Efectos y música de Pixabay | La Pixabay Content License prohíbe distribuir el contenido sin modificar | Bájalos de pixabay.com y úsalos en tus videos |

## PSX · fase 2 (descargas opcionales, fuera del repositorio)

`setup/descargar_psx.py` descarga únicamente cuando tú lo ejecutas. Conserva el origen,
la licencia y la lista de archivos en `recursos/psx/descargas.json`. No descarga código
de complementos, no instala MPFB y no requiere una cuenta.

| Recurso | Fuente pública y licencia | Destino / uso |
|---|---|---|
| Malla base humana | [MakeHuman Community, assets CC0](https://static.makehumancommunity.org/about/license.html); [base.obj oficial](https://github.com/makehumancommunity/makehuman/blob/master/makehuman/data/3dobjs/base.obj) | `psx/makehuman/base.obj`; reducción a ~2.800 triángulos y rig propio. La licencia CC0 corresponde a los assets; no al código GPL/AGPL del proyecto. |
| Textura diffuse | [Poly Haven](https://polyhaven.com/license), CC0; [API oficial](https://polyhaven.com/our-api) | `psx/texturas/<tile>.png`, reducida a ≤512 px. El descargador muestra el crédito de Poly Haven y usa un User-Agent propio. |
| Textura Color | [ambientCG / Lennart Demes](https://docs.ambientcg.com/license/), CC0 | ZIP público 1K-JPG, del que solo se guarda Color a ≤512 px en `psx/texturas/`. |
| Furniture Kit | [Kenney](https://kenney.nl/assets/furniture-kit), CC0 | `psx/kenney/`, con el archivo de licencia del paquete. Uso opcional como props; los sets también funcionan con geometría propia. |
| Geometría, rig, poses, ciclos, texturas periódicas, anatomía esquemática e iconos | Código propio de esta fase, sin assets de terceros incorporados | `blender/cast_psx.py`, `motion_psx.py`, `sets_psx.py`, `special_psx.py`. No se utiliza BodyParts3D. |
| Cara personalizada | Foto local proporcionada por el alumno | `psx/personajes/<nombre>/`. No se sube a ningún servicio ni se incluye en el repositorio. Las seis variantes gráficas conservan los derechos de la foto original. |
| FBX de Mixamo | Archivo local del alumno; mismas restricciones de redistribución descritas arriba | `recursos/motions/<ciclo>.fbx`; no se descarga ni se redistribuye. Se hornea la animación al rig propio. |

Los cuadros de comparación PSX y low-poly usados durante el desarrollo son solo referencias;
no se usan como texturas, caras, fondos ni elementos del short generado. Las pruebas
pueden montar copias temporales en `_psx_f2_validation/`, excluido de Git.

## Créditos originales

### Formato 3D animado: descargas opcionales

`setup/descargar_3d-animado.py` descarga estos assets en la máquina del alumno;
no se incluyen los binarios nuevos en Git. `--list` muestra el catálogo sin red.
El manifiesto local registra URL, autor, licencia, tamaño y SHA-256 de lo recibido.
No se descarga ni copia código de MakeHuman/MPFB; solo su malla pública CC0.

| Archivo | Fuente pública | Licencia y uso |
|---|---|---|
| `studio_small_09_1k.hdr` | [Studio Small 09, Poly Haven](https://polyhaven.com/a/studio_small_09) | [CC0](https://polyhaven.com/license); uso y redistribución permitidos |
| `makehuman_base.obj` | [Base hm08, MakeHuman Community](https://github.com/makehumancommunity/makehuman/blob/master/makehuman/data/3dobjs/base.obj) | [CC0 para assets centrales](https://www.makehumancommunity.org/about/license.html); la cabecera del OBJ declara CC0. El código del programa tiene otra licencia y no se incorpora |
| `tierra_nasa.jpg` | [Blue Marble Next Generation, enero de 2004, NASA Earth Observatory](https://science.nasa.gov/earth/earth-observatory/blue-marble-next-generation/base-map/) | Imagen NASA de dominio público; crédito de procedencia: NASA Earth Observatory / Reto Stöckli. Respeta las [condiciones de imágenes y medios](https://www.nasa.gov/nasa-brand-center/images-and-media/); no implica aval de NASA ni permiso sobre sus logotipos |

Piel, herida, hilo, gotas, redes, gradas, edificios, ropa, materiales y animación:
código propio. El humano resultante incorpora la base CC0 indicada arriba.
Las referencias de comparación del desarrollo no entran en
el paquete de nube ni se redistribuyen como assets del alumno.

Música F8: `musica-cc0/ia-video/{humor,ternura,tension,nostalgia,alegria,calma}.wav`
se genera localmente con `pipeline/ia_video/musica.py` (síntesis propia de tonos,
sin muestras externas). Autor: Máquina IA / La Fábrica. Los WAV nuevos de ese
generador se dedican a CC0 1.0: https://creativecommons.org/publicdomain/zero/1.0/.
Esta declaración no cambia las licencias del resto de `musica-cc0/`.
Las imágenes de referencia de los micro-formatos son solo para pruebas locales;
no se incorporan a los shorts ni a los assets redistribuibles.

- Modelos 3D: Kenney (www.kenney.nl), CC0.
- HDRIs: Poly Haven (polyhaven.com), CC0.
- Fuentes: Google Fonts, SIL Open Font License 1.1 (`fonts/OFL.txt`).
- SFX con CC BY 4.0 (crédito obligatorio si los usas): «Shield Bash Impact» de Hybrid_V
  (freesound.org/s/319590), «Level Up 01» de rhodesmas (freesound.org/s/320655),
  «Jingle_Achievement_00» de LittleRobotSoundFactory (freesound.org/s/270404). Detalle en
  `sfx-ccby/CREDITOS.txt`.

## Regla para añadir recursos

- Guarda el origen (URL), el autor y la licencia de cada archivo nuevo en esta tabla.
- CC0 o dominio público: libre. CC BY: con crédito. CC BY-SA: crédito y misma licencia.
  CC BY-NC: no sirve para un canal monetizado.
- «Gratis para usar» no es lo mismo que «se puede redistribuir»: Pixabay, Mixamo y las
  bibliotecas de plataformas de pago solo dejan usar los archivos en tus obras.

## Cartoon: recursos nuevos de esta fase

| Familia | Generador o descargador | Origen y licencia | Distribución |
|---|---|---|---|
| Seis personajes, atlas de 60 caras, escenarios y efectos procedurales | `blender/cartoon_atlas.py`, `blender/kit_cartoon.py` | Código y diseños originales de este proyecto; sin assets de terceros | Se distribuye el código; el PNG se genera localmente |
| Car Kit, City Kit Suburban y Nature Kit (opcionales) | `setup/descargar_cartoon.py --kenney ...` | [Kenney](https://kenney.nl/assets/car-kit), CC0 1.0; conserva `License.txt` del ZIP | Descarga en la máquina del alumno; no se añaden los modelos a Git |
| Modelos con texturas de Poly Haven (opcionales) | `setup/descargar_cartoon.py --polyhaven ID --res 1k` | [Poly Haven: licencia de assets](https://polyhaven.com/license), CC0; autor e identificador del modelo en `manifest.json` | Descarga `.blend` y dependencias; binarios fuera de Git |
| Cartoon pro: vehículos, árbol, calle, taller, utilería, ropa y símbolos | `setup/descargar_cartoon_pro.py` → `recursos/cartoon-pro/` | Hechos para este proyecto: mallas por código propio y modelos generados con IA (Higgsfield). Algunas superficies llevan texturas de [Poly Haven](https://polyhaven.com/license), CC0. Términos en `LICENCIA.txt` de la biblioteca | Se bajan aparte, con huella SHA-256 (`recursos/cartoon-pro.json`); no van en Git |
| Cartoon pro: cielos y horizonte | `recursos/cartoon-pro/img/` | Imágenes generadas con IA para este proyecto | Igual que arriba |
| Cartoon pro: texturas de asfalto, hierba, grava y tierra | `recursos/cartoon-cc0/texturas/` | [Poly Haven](https://polyhaven.com/license), CC0: `asphalt_02`, `leafy_grass`, `grass_ground`, `grass_path_2`, `gravel_road`, `dry_mud_field_001` | Las baja el mismo script |
| Cartoon pro: efectos de sonido y música | `pipeline/toon/foley.py`, `pipeline/toon/bajo.py` | Síntesis por código propio; ningún archivo de audio | Se distribuye el código |
| Tipografía de subtítulos cartoon | `pipeline/finish_cartoon.py` | Montserrat Bold o Inter Bold ya incluidos, SIL OFL (ver `fonts/OFL.txt`); admite DejaVu Sans Bold si el alumno lo instala | No se añade ninguna fuente en esta fase |

El descargador identifica el proyecto en User-Agent y usa la
[API pública de Poly Haven](https://polyhaven.com/llms.txt). Registra fuente,
autor, licencia, URL de descarga y ruta en `recursos/cartoon-cc0/manifest.json`.
No se descargaron modelos durante esta implementación; la red del entorno de
ejecución no permite validar los binarios. No se usa material de las carpetas
excluidas por la regla de sala limpia. Las imágenes de referencia de cartoon
solo se usan como referencia visual local y fixture de QA; no son assets propios
ni se incorporan al producto o a sus escenas.

## Documental 3D (Fase 5)

- `blender/kit_doc.py`: maniquíes, estudio, muebles, columpio, tobogán y discos modelados por código
  original del proyecto. Sin modelos, texturas ni animaciones externas nuevas.
- `pipeline/charts_doc.py`: gráficos y retícula geográfica originales, generados con Pillow.
  Usa las fuentes DM Sans ya incluidas y cubiertas por `fonts/OFL.txt`.
- `ejemplos/3d-documental-demo/datos.csv` y `datos-ejemplo.json`: datos sintéticos propios; los nombres,
  cifras y coordenadas no describen países reales. No son una fuente estadística.
- No se incluye un clip de archivo ni audio generado con cuentas externas. El alumno aporta sus clips
  con derechos de uso y registra autor, procedencia, licencia y fecha junto a cada archivo.
- No hace falta un descargador adicional: las nuevas piezas son procedurales y reutilizan únicamente
  las fuentes incluidas. Las referencias visuales del documental no son assets de la plantilla.

## Miniaturas 3D (Fase 6)

| Recurso | Origen y licencia | Distribución |
|---|---|---|
| Figuras de arcilla | Cast low-poly propio, simplificado y recoloreado por `blender/kit_thumb.py` | Código propio y cast ya incluido |
| Cajero, maletín abierto y billetes | Geometría procedural propia en `blender/kit_thumb.py` | Código propio; no se copian modelos de las referencias |
| Modelos descargados | [Poly Haven](https://polyhaven.com/license), CC0 1.0; `setup/descargar_miniatura.py` | No se incluyen assets pesados en Git. Cada descarga conserva URL, autores, licencia, dependencias y checksums en `asset.json` y `LICENSE.txt` |
| Etiquetas | Anton, Google Fonts, SIL OFL 1.1 | Fuente ya incluida; conserva `fonts/OFL.txt` |

El buscador usa la [API pública de Poly Haven](https://polyhaven.com/our-api), con User-Agent
propio y crédito visible «Powered by Poly Haven». No usa cuentas, claves, acceso anticipado
ni rutas de pago. CC0 corresponde a los assets; los términos del servicio API se consultan
por separado. Verificados documentalmente el 19 de diciembre de 2026; la conexión real del
descargador queda pendiente de la prueba en una máquina con acceso a la red.

### Cartoon v1 (W22): escena con assets CC0 reales

Se bajan con `python3 setup/descargar_escena_cartoon.py` (reproducible; a `recursos/cartoon-cc0/`, fuera de Git y del zip).

| Asset | Fuente | Licencia | Uso |
|---|---|---|---|
| Árboles `tree_small_02`, `jacaranda_tree`, `island_tree_01/02/03`, `pine_tree_01`, `tree_stump_01`; pasto `grass_medium_01/02`, `grass_bermuda_01`; arbustos `shrub_01/02` | [Poly Haven](https://polyhaven.com/models), API https://api.polyhaven.com | CC0 1.0 | `blender/assets_cc0.py` (árboles, matas de pasto) |
| Texturas `asphalt_02`, `leafy_grass`, `grass_ground`, `grass_path_2`, `gravel_road`, `dry_mud_field_001` | Poly Haven | CC0 1.0 | asfalto, suelo y campos (teñidos a verde/dorado por código) |
| HDRI `kloofendal_38d_partly_cloudy_puresky` (día), `qwantani_dusk_2_puresky` (atardecer), `qwantani_night_puresky` (noche) | Poly Haven | CC0 1.0 | cielo y luz ambiente |
| Car Kit (patrulla, SUV, sedán, taxi, camión, cono, ruedas) | [Kenney](https://kenney.nl/assets/car-kit) | CC0 1.0 (`License.txt` del ZIP) | autos del short |

Poly Haven y Kenney no exigen crédito. Los hashes y rutas quedan en `recursos/cartoon-cc0/manifest.json` tras la descarga.
