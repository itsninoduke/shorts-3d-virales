---
name: canal-faceless
version: 1.2.1
description: >
  Produce shorts de YouTube faceless en español con IA, de punta a punta: guion de curiosidad
  mono-tema → voz clonada (Fish Audio) → planos 3D en Blender → render → música y SFX → mezcla →
  subtítulos → video listo para subir, con gates de calidad que bloquean. Seis formatos 3D probados de punta
  a punta: low-poly, documental, 3D animado, informacional con corte, cartoon y roblox; además miniatura 3D y dos
  formatos de video generado con IA. Activar con: "haz un short faceless", "corre el canal faceless",
  "nuevo video de curiosidad", "produce <tema> en low-poly", o cuando se pida el pipeline de
  canal faceless.
---

# canal-faceless

Sistema para producir shorts faceless de curiosidad en español. La voz (Fish Audio) es el único pago fijo, aparte de
tu plan de Claude: necesita saldo de API, que se compra aparte del plan de la app de Fish. Low-poly, Roblox, cartoon simple, resulta-que y miniaturas corren con Blender local. Cartoon pro,
premium, documental, 3D animado e informacional con corte piden una GPU potente (NVIDIA en algunos) o render en la nube con créditos de
Higgsfield. Antes de alquilar, corre `estimar` y espera el sí del alumno. En tu equipo trabajan además ffmpeg,
faster-whisper y Claude Code (que hace de revisor independiente de los planos; `revisar` y `auditar` gastan uso de
tu plan de Claude).

**Render en la nube.** Sin Blender (o sin una máquina capaz) los pasos `stills`, `clay` y `render` corren en una GPU
alquilada con el conector de **Higgsfield** y **gastan créditos de Higgsfield**: una L40S cuesta unos **71 créditos por
hora** y cobra por segundo. Un short low-poly medido: unos 12 créditos entre stills y clay, y 5-6 más por el render
final. Lee [formatos/render-nube.md](formatos/render-nube.md) antes de tu primer `stills`. Con Blender local, los
formatos que no piden nube no gastan nada de Higgsfield.

**Cuánto tarda.** En modo calidad (el de por defecto), el trabajo de Claude en un short 3D de 30-60 s es de
**2 a 6 horas** (mínimo 120 min a 30 s y 180 min desde 45 s; un Roblox de 40 planos ronda las 6 h) y gasta uso de tu
plan de Claude; el render se suma aparte. La cifra de tu short y los créditos los da `studio.py estimar <slug>`:
díselos al alumno antes de empezar y no prometas menos.

## Formatos (cada uno con su guía: léela antes de `new`)
| Formato (`new <slug> <id>`) | Qué produce | Guía |
|---|---|---|
| `low-poly` | short 9:16 de curiosidad, estilo PSX opcional. El más barato: empieza aquí | [formatos/low-poly.md](formatos/low-poly.md) |
| `3d-documental` | documental horizontal 16:9 de 3-8 min (perfil `muestra`: 2-3 min) | [formatos/3d-documental.md](formatos/3d-documental.md) |
| `3d-animado` | short 3D realista en Cycles (final solo con GPU NVIDIA) | [formatos/3d-animado.md](formatos/3d-animado.md) |
| `informacional-corte` | «qué hay debajo de…» con el suelo en corte | [formatos/informacional-corte.md](formatos/informacional-corte.md) |
| `resulta-que` | dato raro de videojuegos o tecnología sobre parkour propio, con tarjetas y una palabra. 0 créditos de imagen. Necesita Blender o el fondo que trae el zip; sin logos ni personajes de terceros en las tarjetas | [formatos/resulta-que.md](formatos/resulta-que.md) |
| `cartoon` | historia animada con giro. Con `--perfil pro`, la película completa: mundo 3D con acabado realista, coches, clima y efectos (**recomendado si hay GPU o nube**) | [pro](formatos/cartoon-pro.md), [simple](formatos/cartoon.md) |
| `roblox` | historia de ficción con personajes de bloques | [formatos/roblox.md](formatos/roblox.md) |
| `roblox --premium` | la misma historia en un mundo 3D grande (3:4, Cycles, pide GPU) | [formatos/roblox.md](formatos/roblox.md#premium-mundo-3d) |
| `miniatura` | miniatura 3D 16:9 | [formatos/miniatura.md](formatos/miniatura.md) |
| `micro-historia-3d`, `micro-drama-cine` | video generado con IA (sin Blender, gasta créditos) | [historia](formatos/micro-historia-3d.md), [drama](formatos/micro-drama-cine.md) |

Las bandas de «Resultado» y el flujo de abajo describen `low-poly`; cada guía trae las suyas. El camino de puertas
es el mismo en todos los formatos con Blender.

## Resultado
Short vertical 1080x1920 a 30 fps, listo para subir, dentro de estas bandas:
20-45 s (diana 30), 70-96 palabras (diana 83), 2.3-3.2 palabras/s, ~9 planos, master a
-10.4 LUFS ± 0.5 y true peak ≤ -1.0 dBTP.

Ejemplo real (hecho con la 1.1.0, antes de la puerta de aprobación): `ejemplos/brazo-dormido/` (28.2 s, 9 planos). Mira su
`PLAN.md` y `hoja-contacto.jpg` antes de tu primer short; para el tuyo sigue el flujo de abajo, con storyboard, clay y
aprobar antes de render.

## Requisitos (una vez)
- **Blender 5.2 o más nuevo** (probado con 5.2.3), **o render en la nube** (ver arriba y
  [formatos/render-nube.md](formatos/render-nube.md)): sin Blender, `setup/check.py` lo marca
  en AVISO y sigue. EEVEE corre en Mac (Metal) y en Windows.
  `render.py` y `setup/check.py` lo buscan en `blender_bin` de `config.local.json` (en Windows con `/`, no
  con `\` sola: `"C:/Program Files/Blender Foundation/Blender 5.2/blender.exe"`), en el PATH, en
  `/Applications/Blender*.app` (Mac) o en `Blender Foundation` dentro de Program Files o de
  `%LOCALAPPDATA%\Programs` (Windows).
- **ffmpeg y ffprobe** en el PATH.
- **Python 3.10 a 3.13** con `numpy`, `pillow` y `faster-whisper` (la primera vez que corres `cortar` baja el
  modelo `small`). En Mac, el `python3` del sistema (3.9) no sirve: instala 3.13 desde python.org y después haz doble clic
  en «Install Certificates.command» (Aplicaciones › Python 3.13): es recomendado, y si la fila «Red (Fish API)» de
  `setup/check.py` marca un error de certificado, es eso. En Windows:
  `winget install -e --id Python.Python.3.13` y usa `py -3.13` (`py` a secas abre el Python más nuevo que tengas). Si tu Python no deja usar `pip` (PEP 668, típico de Homebrew),
  crea un entorno con el 3.13: `python3.13 -m venv ~/.venv-canal`, instala dentro y usa `~/.venv-canal/bin/python` en lugar de `python3` en los
  comandos de abajo. En Windows: `py -3.13 -m venv "%USERPROFILE%\.venv-canal"` y usa
  `"%USERPROFILE%\.venv-canal\Scripts\python.exe"` (en PowerShell: `py -3.13 -m venv "$HOME\.venv-canal"` y
  `& "$HOME\.venv-canal\Scripts\python.exe"`).
- **Claude Code** (`claude` en el PATH, o la app de escritorio, que lo anuncia en `CLAUDE_CODE_EXECPATH`): `studio.py revisar` abre una sesión nueva con
  `claude -p` que puntúa cada still sin haber visto cómo se hizo.
- **Fish Audio** con tu voz clonada. Dos datos privados, que nunca van en `config.json`:
  - API key: variable de entorno `FISH_API_KEY`, o un archivo `.env` en la raíz de la skill
    con la línea `FISH_API_KEY=...`. «Raíz de la skill» = la carpeta que contiene este `SKILL.md`
    (por ejemplo `~/.claude/skills/canal-faceless/`); `python3 setup/check.py` te imprime la ruta exacta.
  - Voice id: variable de entorno `FISH_VOICE_ID`, o `pipeline/config.local.json` con
    `{"fish_voice_id": "..."}`. Opcional: `fish_model` (el piloto usó `s3-pro`) y `fish_speed`
    (0.82 por defecto: voz más pausada desde Fish, sin acelerar después).
  - `.env` y `config.local.json` están en el `.gitignore`: no los compartas.
- **Tu CTA**: `studio.py new` copia a `meta.json` de cada short `cta_default`, `link_default`,
  `keyword_default`, `tags_default` y `hashtags_default`. El CTA por defecto es «El sistema
  completo está en el link de mi canal»: en YouTube no se dice «comenta», porque en los shorts los
  links de la descripción y de los comentarios no se pueden tocar. La keyword es para ManyChat
  cuando subes el mismo video como reel en Instagram. El link y la keyword vienen de marcador
  (`https://tu-sitio.com`, «PALABRA»): pon los tuyos en `pipeline/config.local.json`.
- `python3 setup/check.py` revisa todo lo anterior (Mac y Windows) y dice qué falta.
- `python3 setup/descargar_recursos.py` baja las fuentes y crea las carpetas de recursos.
- `python3 setup/descargar_assets.py --pack <formato>` baja los modelos 3D de ese formato (de ~20 a ~600 MB). Es
  opcional: `check.py` los marca en AVISO y «EQUIPO LISTO» no depende de ellos; bájalos solo cuando tu formato los pida.
- **Para saber qué versión tienes:** `python3 setup/check.py` imprime la línea
  «=== Skill canal-faceless X ===» (y está arriba, en `version`). Los
  cambios de cada versión están en `CAMBIOS.md`.

## Flujo (end-to-end) con studio.py
Todo se corre desde la carpeta donde guardas tus shorts: cada short vive en
`shorts/<slug>/`. `S` = ruta a `pipeline/studio.py`. En Windows, donde dice
`python3` usa el Python que imprime `setup/check.py` en sus órdenes (si instalaste el 3.13, `py -3.13`), y pon la
ruta entre comillas si tiene espacios. Cada paso dice lo que crea; el
siguiente paso se niega a correr si falta eso.

```bash
python3 $S new <slug> low-poly          # shorts/<slug>/ con meta.json (mood_musica, titulo...), say.txt y facts.md de plantilla
python3 $S guion <slug>                 # imprime las reglas; Claude escribe say.txt y facts.md
python3 $S lint <slug>                  # 70-96 palabras, ritmo, muletillas -> .lint_pass (con «calco» en meta.json: sin la apertura «¿Qué pasa si…?»)
python3 $S voz <slug>                   # Fish Audio -> voz.wav (gasta Fish). Sin Fish todavía: voz <slug> --en-seco (voz de PRUEBA)
python3 $S cortar <slug>                # faster-whisper -> words.json + voz_cut.wav (silencios > 0.4 s)
python3 $S planos <slug>                # explica plan.json (con lugar, tipo y camara); Claude lo escribe
python3 $S shot_plan <slug>             # plan.json + words.json -> shots.json + gate plan_check
python3 $S character new <nombre> --foto retrato.jpg [--expresiones carpeta]   # cara de foto de un personaje (calco low-poly/psx)
python3 $S character registrar <carpeta>       # ya tienes el personaje preparado (otra máquina o equipo): lo registra y lo valida
python3 $S character asignar <slug> prota=nino piloto1=anciano pulga=-   # qué personaje registrado es cada nombre del plan (`-` = animal u objeto)
#   Claude escribe shorts/<slug>/escenas.py: una función plano_N(kit, shot) por plano
python3 $S stills <slug>                # un still por plano -> stills/shot_NN.png (repetir uno: --shots 3)
python3 $S revisar <slug>               # stills_check + critic --auto -> gates en .gates/ (puerta del render)
python3 $S auditar <slug> --etapa stills --revisor   # ronda de revisor fresco: nota por plano y lista de defectos
#   arregla SOLO los planos marcados, registra el arreglo y repite el still:
python3 $S auditar <slug> --etapa stills --parchear 3,5   # anota el arreglo (solo planos bajo la barra)
python3 $S stills <slug> --shots 3,5
python3 $S auditar <slug> --etapa stills --revisor   # ronda 2 (el tope son 2 rondas)
python3 $S auditar <slug> --etapa stills --gate      # veredicto -> crea stills_review.ok (puerta del clay)
python3 $S storyboard <slug>            # storyboard.pdf + storyboard.jpg + gate qa_variedad (necesita lugar/tipo/camara)
python3 $S clay <slug>                  # prueba de movimiento -> clay.mp4 (se niega sin stills_review.ok)
python3 $S aprobar <slug>               # visto bueno de storyboard + clay -> aprobado.json (render y armar lo exigen)
python3 $S audio <slug>                 # voz + música por mood + sfx_hits.json -> mix.wav (ANTES del render o de recibir --final)
python3 $S shot_plan <slug>             # repite el gate plan_check: debe seguir en verde antes de renderizar
python3 $S render <slug>                # render completo -> frames/ + sello frames/render.json (en la nube: `recibir`, ver abajo)
#   CON NUBE, en lugar de `render`:  python3 pipeline/cloud_pack.py <slug> --etapa frames  ->  cloud_box.sh en la caja
python3 $S recibir <slug> <slug>_frames.tar --final   # solo con nube: comprueba el sello y encadena armar -> qa -> final (ya no sigas abajo hasta `entregar`)
python3 $S armar <slug>                 # subs.srt/.ass + x4 NEAREST + H.264 -> <slug>_final.mp4
python3 $S qa <slug>                    # duración, 1080x1920, LUFS, true peak, cola, subtítulos
python3 $S final <slug>                 # finish_gate: todo en verde -> listo para publicar
python3 $S entregar <slug>              # copia storyboard, clay y estimado a la carpeta de entrega (--destino)
python3 $S publicar <slug>              # upload_manifest.json (título, descripción con tu CTA y hashtags, tags)
python3 $S status <slug>                # qué pasos están hechos
python3 $S times <slug>                 # tiempo por fase (.times.json)
python3 $S list                         # todos tus shorts
```

**Todavía sin Fish.** `voz <slug> --en-seco` deja un `voz.wav` de prueba hecho con la voz de tu sistema (`say` en
Mac, System.Speech en Windows, `espeak-ng` en Linux; se escribe a archivo, no suena) y la marca `voz_prueba.json`.
Con ella puedes correr `cortar`, los planos y los `stills`. `final` la rechaza: cuando tengas Fish (o tu grabación,
`voz --voz-propia`), la marca y lo que salió de la prueba se borran solos y repites desde `cortar`.

**Cartoon de acabado completo (tablero).** Aquí no hay `plan.json`: `pipeline/toon/armar_short.py` ya escribe
`shots.json`. `shot_plan <slug>` lo reconoce y solo corre el gate `plan_check`. El orden de puertas es el mismo.

`entregar` sirve también justo después de `clay`, si otra persona tiene que dar el visto bueno antes de
que corras `aprobar`. Si cambias el plan después de `aprobar`, la aprobación caduca y hay que repetir
`storyboard`, `clay` y `aprobar`.

**Render en la nube (sin Blender local).** El flujo es el mismo; solo cambia dónde corren `stills`,
`clay` y `render`: en vez de ejecutarlos en tu máquina, Claude empaqueta el short con
`python3 pipeline/cloud_pack.py <slug> --etapa stills|clay|frames` (para `clay` el paquete lleva `stills/`;
`--forzar` sobrescribe el `.tar` anterior; los props de Poly Haven que usan tus escenas (premium, documental y calco PSX largo) y los personajes registrados viajan
dentro; el estilo PSX se renderiza en la caja con Cycles/OptiX), alquila una L40S con el conector de Higgsfield, corre
`pipeline/cloud_box.sh` y trae los resultados de vuelta. `audio`, `armar`, `qa` y `final` siguen siendo
locales. **El final de la nube termina en el mismo finish_gate que el render local**: recibe la caja con
`python3 pipeline/studio.py recibir <slug> <slug>_frames.tar --final` (comprueba el sello `frames/render.json` de `studio.py render`
y encadena `armar` → `qa` → `final`; antes corre `audio`). Nunca renderices un final con un script propio de caja:
no deja sello, `recibir` lo rechaza y `final` no pasa. Cuesta créditos de Higgsfield (ver arriba); los pasos exactos, con cada comando, están en
[formatos/render-nube.md](formatos/render-nube.md). Apaga la caja al terminar.

Si algún plano o la película siguen bajo la barra, `auditar --gate` da **FALLA**, incluso al agotar las rondas.
Rehaz el plano desde cero (otra puesta en escena), renderízalo y registra `auditar ... --rehacer 7,12`:
solo si sus cuadros cambiaron desde el último veredicto tienes una ronda más. También puedes quitarlo del guion.
Se conserva `--una-ronda-mas` si tú la pides. Solo **`VEREDICTO stills: PASA`** significa que todo cumple.
Solo la persona dueña del canal puede decidir `--aceptar-bajo-barra 7,12 --motivo "..."` (mínimo 15 caracteres):
el gate dirá **PASA CON N PLANO(S) BAJO LA BARRA, aceptados por ti**, con nota y motivo por plano.
Un agente nunca usa esa aceptación por su cuenta. Caduca si cambia el contenido o hay otro veredicto;
la película bajo su umbral siempre bloquea. Si arreglaste un plano y el revisor «no lo vio», registra
`--parchear N` antes de pedir la ronda.

Archivos que escribes tú (o Claude) en `shorts/<slug>/`: `say.txt` (el ejemplo `brazo-dormido` lo llama
`guion.txt`: cópialo como `say.txt`), `facts.md`, `meta.json` (título, descripción, tags y `mood_musica`,
que acepta `curioso` (por defecto), `epico`, `neutro` o `tenso`: las carpetas de `recursos/musica-cc0/`),
`plan.json` (cada plano con `start_word`, `end_word`, `cam_type`, `description` y, **obligatorio para el
gate `qa_variedad`**, `lugar`; `tipo` se deduce de `cam_type` y `camara` cuenta como fija si la omites, y el gate permite como
mucho 75 % de planos con cámara fija: pon `travelling`, `paneo`, `dolly` u `orbita` en al menos 1 de cada 4;
`studio.py planos` lo explica y `shot_plan` avisa si falta `lugar`), `escenas.py` y `sfx_hits.json`
(lista de `{"file": "<categoria>/<clip>", "time": s, "gain": dB}` sobre `recursos/sfx-cc0/`).
El resto lo generan los scripts. El video final es siempre `shorts/<slug>/<slug>_final.mp4`.

Estilo PSX opcional: `meta.json` → `"estilo": "psx"` activa render, niveles, texto pixelado y gate `qa_look`; consulta [Estilo PSX](formatos/low-poly.md#estilo-psx).

Formatos IA opcionales: [micro-historia 3D](formatos/micro-historia-3d.md) y
[micro-drama cinematográfico](formatos/micro-drama-cine.md). Se crean con
`studio.py new <slug> --format <formato>` y usan guion/biblia/planos → prompts →
estimación → generación por Claude con el MCP de Higgsfield → montaje local → QA.
No requieren Blender. La generación en Higgsfield puede gastar créditos: pide el
«sí» con el estimado antes del piloto de un plano y antes del lote. El código nuevo
no llama a APIs; importa voces locales opcionales. Su salida es 30 fps y −14 LUFS;
las bandas y comandos del flujo clásico descrito arriba se conservan para los demás formatos.

`publicar` no sube nada: deja el manifest para que subas a mano en YouTube Studio. Junta en la descripción los créditos
del material CC BY del short y recuerda decidir la audiencia (contenido para niños o no) según el tema y el tono.
Miniatura: `studio.py miniatura <slug>` arma una escena 3D desde `thumb_plan.json` (guía:
[formatos/miniatura.md](formatos/miniatura.md)). Sin `thumbnail.png`, `final` lo marca como aviso, no como error.

## Orden exacto de las puertas
Cada puerta caduca si cambia lo que revisa. En este orden no se repite nada:
1. Plan estable: `shot_plan` → `plan_check` (en la ruta tablero de cartoon, `shot_plan` valida el `shots.json` de `armar_short.py`). Cada plano dura **0,6 s o más**; en un calco los planos de la referencia más cortos se alargan quitando tiempo a los vecinos (y sus palabras en `words.json`).
2. `plan_check` en verde → `stills` → `revisar` (repite hasta PASA; agotar rondas nunca permite una nota baja. Rehaz el plano o quítalo; solo tú puedes aceptarlo bajo la barra con motivo, y el sello lo declara).
3. `auditar --etapa stills --revisor/--gate` → crea `stills_review.ok`; sin él `clay` se niega. Si el clay de una versión anterior sigue sirviendo, `aprobar --sin-clay --nota "motivo"`.
4. `storyboard` (cada cambio de `shots.json` obliga a repetirlo) → `aprobar`. Aprobar anota la fecha en `meta.json`, pero ya no caduca un `plan_check` que pasaba.
5. `shot_plan` (confirma `plan_check`) → `audio` → `cloud_pack --etapa frames` → caja (`cloud_box.sh`) → `recibir <slug> <slug>_frames.tar --final` → sello de `final` (finish_gate). Con Blender local: `audio` → `render` → `armar` → `qa` → `final`. Nunca `--force`.
Después del render NO cambies tiempos ni planos. `plan_check` corrido después del render ya no invalida el render: el sello guarda la huella de cada plano y solo caduca un plano cuyo contenido cambió. El sello guarda también la huella del kit (los `.py` de `blender/` y `pipeline/` que dibujan tu formato, y su `.blend` base): si editas el kit o actualizas el skill después del render, `final` pide renderizar otra vez. No mira texturas ni fuentes de `recursos/`. Un sello de una versión anterior, sin huella de kit, se trata como antes. `start_frame`/`end_frame` deben ser contiguos (inicio = fin anterior + 1, fin = `round(end_s*fps)`).
Dos ajustes del armado: el grade lleva un tope de blancos (0,955) para que `luma_p99` no pase de 0,97 sin re-render, y `qa_lowpoly_psx` cuenta los cortes contra el plan cuando hay planos vecinos casi iguales que la detección de escena no ve (hasta 4 o el 10 %; los cortes detectados deben coincidir todos con el plan).

## Quality gates (bloquean)
| Gate | Cuándo corre | Qué exige |
|---|---|---|
| lint | `lint` | 70-96 palabras y ritmo ≤ 3.2 palabras/s (frases y muletillas como aviso); caduca si cambias `say.txt`. El voseo no lo detecta: revísalo tú |
| plan_check | `shot_plan` | guion (70-96 palabras, 4-8 frases, máx. 2 preguntas), `facts.md` con 2 o más fuentes por dato, 6-14 planos de 1.5-5 s sin huecos y cortados en inicio de palabra; caduca si cambian `say.txt`, `facts.md`, `words.json` o `shots.json` |
| auditar stills | `auditar --etapa stills` | cada plano ≥ 7/10 según un revisor fresco, máx. 2 rondas; bajo la barra siempre FALLA salvo aceptación humana vigente por plano. `--rehacer` exige cuadros distintos y concede una ronda. Al pasar crea `stills_review.ok`, que el clay exige; caduca si un still cambia |
| qa_variedad | `storyboard`, `aprobar` | cada plano con `lugar`; mínimo 5 lugares distintos, ninguno > 40 % del tiempo, ≤ 75 % de cámara fija |
| stills_check | `revisar` | un still por plano, resolución del formato, no negro, sujeto en ≥ 15 % del cuadro, sin rosa de textura perdida, sin piezas del personaje sueltas |
| critic --auto | `revisar` | cada plano ≥ 7/10 según una sesión independiente de Claude; caduca si un still es más nuevo |
| qa | `qa` | duración y resolución del formato/perfil (low-poly 20-45 s, `--perfil largo` 45-65 s), loudness del formato (`audio.target_lufs`: low-poly y cartoon -15, roblox -14, la misma diana que mezcla `audio`) ± tolerancia, true peak ≤ -1.0 dBTP, cola 0.25-1.5 s, últimos 100 ms ≤ -35 dB, subtítulos ≥ 90 % de la voz |
| finish_gate | `final` | todos los anteriores vigentes, qa corrido otra vez sobre el mp4 y «Render vigente» |

- **Calco**: si `meta.json` trae `"calco"`, `lint` (`--calco`) no exige la apertura «¿Qué pasa si…?»/«Así funciona…» del guion
  (palabras, ritmo, voseo y frases siguen igual) y `critic --auto` recibe además el cuadro del original (`ref` de cada plano en
  `shots.json`): juzga si tu still cuenta lo mismo que el original, sin restar por el estilo low-poly, una utilería más simple
  o los rótulos y subtítulos que se añaden al armar. Un personaje con cara de foto se registra con `character new` o
  `character registrar` y se asigna a los nombres del plan con `character asignar` (tabla `caras` de `meta.json`); `final`
  comprueba esa tabla.
- **Salida que mide el gate**: `qa_look` y `qa_lowpoly_psx` miden la salida que manda el perfil de `meta.json`: corto ×4
  1080x1920 sin pérdida (bloques idénticos), `largo` ×6 1620x2880 en H.264 CRF 15 (bloques casi idénticos, tolerancia 12 por
  canal: una ampliación suavizada sigue fallando). `qa_look.py <video> --salida largo` lo fuerza a mano.
- **Perfil de duración (`largo`)**: el calco low-poly largo dura 45-65 s y se entrega a 1620x2880 o 1080x1920. Ponlo
  en `meta.json` (`"perfil": "largo"`) o pásalo a mano: `python3 pipeline/qa_short.py <video> --formato low-poly --perfil largo`.
  `qa`, `final` y `audio` leen el perfil de ahí; un perfil que el formato no conoce falla con la lista de los válidos.
- **Una sola diana de loudness por formato**: vive en `audio.target_lufs` del JSON del formato (`pipeline/formatos/<id>.json`)
  y la leen `audio` (mezcla), `qa` y `final` con `registro.loudness`. `qa.lufs` solo lleva la tolerancia. Si cambias la diana,
  cambia ese único número. La voz del cartoon (-16, `audio.voz_lufs`) es de la pista de voz, no del máster (-15).
- `clay` se niega sin `stills_review.ok`; `render` y `armar` se niegan sin `aprobado.json` vigente
  (`aprobar`).
- `render` se niega si plan_check, stills_check o critic no están en verde. `--force` se los
  salta, pero queda anotado y `final` no pasa con frames forzados.
- **Render vigente**: `render` sella cada plano en `frames/render.json`. `final` falla si falta
  un plano, si alguno se hizo con `--force`, si alguno es anterior al último `revisar`, o si el
  mp4 es más viejo que los frames. Consecuencia práctica: **cualquier `revisar` (aunque sea de un
  solo plano) obliga a volver a correr `render` de todos los planos** y después `audio`, `armar`,
  `qa` y `final`.
- El critic tiene ruido: la misma imagen puede sacar ±0.7. Un 7.0 pasa pero es justo; si un plano
  queda en 7.0, conviene mejorarlo o volver a revisarlo antes de renderizar.
- El critic manual (`critic.py --result notas.json`) no abre el render ni cuenta para `final`,
  salvo con `finish_gate.py --aceptar-critic-manual` (queda como aviso).

## Cómo trabajar los planos (lo que enseñó el piloto)
- Bucle por plano: `stills --shots N` → abrir el PNG → `revisar --shots N` → corregir
  `escenas.py` → repetir. Cuando todos pasan, un solo `render` completo.
- El gancho (plano 1) se tiene que entender en el cuadro 0 y es el que más vueltas lleva.
- La franja de subtítulos va del 66 al 82 % de la altura: el sujeto vive en el 62 % de arriba.
  Llena el tercio inferior con decorado, no con el sujeto.
- Rótulos legibles: `kit.rotulo()` (texto plano de cara a cámara sobre placa) en vez de texto 3D
  visto de canto.
- Kit (`blender/kit_lowpoly.py`), lo nuevo de la 1.1: `luces(..., sombras=False)` y
  `foco(..., sombra=False)` quitan las sombras tramadas; `barra(nombre, a, b, radio)` es un
  cilindro entre dos puntos (brazos a medida); `camara_libre(desde, hasta, rot=...)` mueve la
  cámara sin objetivo; `Personaje.sentar()` sienta al personaje; los ojos tienen menos
  profundidad para que no parezcan gafas de perfil.

## Ejemplos
`brazo-dormido` es un short terminado de referencia. `ejemplos/<formato>-demo/` trae el punto de partida de cada formato
(y `ejemplos/cartoon-tablero/` el del cartoon por tablero; `ejemplos/cartoon-pro-demo/`, el del perfil pro). La tabla de formatos está arriba, y
`studio.py guion <slug>` imprime las reglas del formato de tu short.

## Recursos y licencias
Antes de usar o compartir cualquier recurso, lee `recursos/LICENCIAS.md`: dice el origen real de
cada familia (fuentes, SFX, música, modelos, HDRIs, texturas, personajes, animaciones) y cuáles se
pueden redistribuir. Que una carpeta se llame `sfx-cc0` o `musica-cc0` no significa que todo lo
de dentro sea CC0.

## Reglas duras
- Español neutro, tuteo. Cero voseo.
- La voz no se acelera con time-stretch: solo se recortan silencios (y `fish_speed` desde Fish).
- Cada dato con 2 o más fuentes en `facts.md`. Sin clickbait falso: la respuesta del título está en el video.
- Un solo tema por short.
- Nunca pegues la API key ni el voice id en archivos que compartas.
- Sin `--force` en un short que vas a publicar.

## Embudo
El canal es el imán; el dinero está en el backend (tu negocio o un producto como afiliado).
El CTA, el link y la keyword de ManyChat de cada short salen de tu `config.local.json`.

## Pipeline (`pipeline/`)
- `studio.py`: el orquestador (un comando por paso).
- Gates: `lint_es.py`, `plan_check.py`, `stills_check.py`, `critic.py`, `qa_short.py`, `finish_gate.py`.
- Producción: `fish_tts.py`, `cut_voice_es.py`, `shot_plan.py`, `render.py` (Mac y Windows),
  `mix_audio.py`, `subs_es.py`, `assemble.py`, `publicar.py`.
- Sueltos: `upscale_psx.py` (upscale NEAREST aparte; `armar` ya lo hace con ffmpeg) y
  `render_mac.sh` (legacy, usa `render.py`).
- `config.json`: valores por defecto. Tus datos van en `config.local.json` (pisa a config.json).
- Detalle de cada script: `pipeline/README.md`.
