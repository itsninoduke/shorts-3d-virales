# Proyecto ejemplo: ¿Por qué se te duerme el brazo?

Formato: low-poly | Duración final: 28.2 s | 9 planos | 84 palabras | 3.04 palabras/s
Título elegido: «¿Qué aplastas cuando duermes sobre tu brazo? 😲»

Este ejemplo es el piloto real del pipeline (v1.1.0): se produjo de punta a punta con
`studio.py`, pasó todos los gates sin `--force` y `studio.py final` dio PASA. Lo que ves en
`hoja-contacto.jpg` es el video final (un cuadro por segundo).

## Archivos

| Archivo | Qué es | Paso que lo usa |
|---|---|---|
| `guion.txt` | Lo que dice la voz, exacto (en tu short se llama `say.txt`) | `lint`, `voz` |
| `facts.md` | Cada dato con 2 o más fuentes (no sale en el video) | `shot_plan` (plan_check) |
| `plan.json` | 9 planos: palabras de inicio y fin, cámara y descripción | `shot_plan` |
| `shots.json` | Salida de `shot_plan`: tiempos y frames de cada plano | `stills`, `render`, gates |
| `escenas.py` | Los sets: una función `plano_N(kit, shot)` por plano con `blender/kit_lowpoly.py` | `stills`, `render` |
| `text.json` | Los rótulos que salen en pantalla y el estilo de los subtítulos (referencia) | — |
| `sfx_hits.json` | Los 13 efectos: archivo de `recursos/sfx-cc0/`, segundo y ganancia | `audio` |
| `meta.json` | Título, descripción, tags y mood de música (CTA y link de marcador) | `publicar` |
| `hoja-contacto.jpg` | 28 cuadros del video final, 1 por segundo | — |

No incluye `words.json`, la voz ni los frames: salen de tu propia voz al correr el pipeline.

## Planos

| # | Tiempo | Cámara | Voz | Imagen |
|---|---|---|---|---|
| 1 | 0.0-3.5 s | dolly | «¿Por qué se te duerme el brazo cuando duermes encima de él?» | Dormido sentado en un sofá verde, codo en el reposabrazos y la cabeza caída sobre su propio brazo, que late en rojo; zzz; push-in |
| 2 | 3.5-5.9 s | medium | «No es que todo el brazo se quede sin sangre.» | Brazo en rayos X: huesos y la arteria con glóbulos que siguen corriendo, palomita verde, rótulo SANGRE |
| 3 | 5.9-8.2 s | close | «Con tu peso aplastas un nervio,» | El bloque TU PESO cae sobre el brazo y pinza el nervio amarillo (rótulo NERVIO con flecha) |
| 4 | 8.2-12.1 s | medium | «le cortas el oxígeno y deja de mandarle señales a tu cerebro.» | Las señales chocan con el peso, X roja en el camino, O2 tachado, el cerebro pasa de rosa a gris |
| 5 | 12.1-15.2 s | medium | «Por eso lo sientes muerto, como si no fuera tuyo.» | De pie junto a la cama, sostiene con la mano sana el brazo muerto (piel apagada); al soltarlo cae |
| 6 | 15.2-18.2 s | close | «Cuando te mueves, el nervio se despierta de golpe» | El peso sale volando y el nervio se enciende con un destello |
| 7 | 18.2-21.5 s | close | «y dispara señales solo, sin que nada lo toque.» | El nervio dispara rayos quebrados hacia el vacío |
| 8 | 21.5-23.5 s | medium | «Ese disparo es el hormigueo.» | Cara de susto, brazo extendido en rojo con hormigas y chispas |
| 9 | 23.5-28.2 s | wide | «Y si lo aplastas muchas horas, puede tardar semanas en recuperarse.» | Dormido en la silla con el brazo sobre el respaldo; el calendario pasa de 1 a 4 SEMANAS |

El último plano dura más porque `shot_plan` le suma la cola de audio (`tail_s` 0.5 s) y el
fundido final.

## Cómo reproducirlo

Desde la carpeta donde guardas tus shorts (la que tiene `shorts/`), con `S` = la ruta a
`pipeline/studio.py` de esta skill:

```bash
python3 $S new brazo-dormido low-poly
# copia guion.txt como shorts/brazo-dormido/say.txt, y facts.md, plan.json,
# escenas.py y sfx_hits.json a shorts/brazo-dormido/
python3 $S lint brazo-dormido
python3 $S voz brazo-dormido          # tu voz de Fish Audio
python3 $S cortar brazo-dormido       # words.json con tu voz
python3 $S shot_plan brazo-dormido    # shots.json + plan_check
python3 $S stills brazo-dormido
python3 $S revisar brazo-dormido      # stills_check + critic --auto
python3 $S render brazo-dormido
python3 $S audio brazo-dormido
python3 $S armar brazo-dormido
python3 $S qa brazo-dormido
python3 $S final brazo-dormido
```

Con tu voz los tiempos cambian un poco: `shot_plan` recalcula los frames de cada plano a
partir de tu `words.json`, así que no copies `shots.json`, deja que se genere.

## Resultado del piloto

- Video: 1080x1920 (render a 270x480 en EEVEE, escalado x4 NEAREST), 30 fps hoy (el piloto se midió a 24 fps: 676 cuadros; a 30 fps son ≈ 846),
  H.264 + AAC 48 kHz, 28.17 s, 5.6 MB.
- Audio: -10.5 LUFS, true peak -1.9 dBTP, cola de 0.63 s tras la última palabra.
- Critic independiente: 1 7.25 · 2 7.5 · 3 7.25 · 4 7.0 · 5 7.0 · 6 7.75 · 7 7.0 · 8 7.75 · 9 7.75.
- Gates: lint, plan_check, stills_check, critic, qa y final en PASA. El único aviso de
  `final` es que falta la miniatura.

## Tiempos de referencia

- Still de un plano: 1-4 s en una MacBook Air (Apple Silicon).
- Render completo (piloto: 676 frames a 24 fps, 270x480, EEVEE): 218-241 s en la misma máquina, unos 0.32 s por frame; a 30 fps (≈ 846 frames) cuenta unos 4-5 minutos.
- `revisar --shots N`: 25-35 s por plano. `audio` 9 s, `armar` 9 s, `qa` 1 s, `final` 3 s.
- Lo que más tiempo lleva es el diseño: el plano 1 (el gancho) necesitó 19 vueltas de
  stills y critic hasta llegar a 7.

## Notas de producción

- Música: mood `curioso` (pista `musica-cc0/curioso/pad_cmajor_30s.wav`), con fundido final de 1.2 s.
- SFX: whoosh en cada cambio de plano, golpe cuando cae el peso (plano 3), latido de fondo
  en el gancho, chispazo en el destello (plano 6), disparo de sinapsis (plano 7), pop y
  brillo en «hormigueo» (plano 8), tic de reloj en el calendario (plano 9). Mira el origen y
  la licencia de cada familia en `recursos/LICENCIAS.md`.
- El gancho tiene que leerse en el cuadro 0: el brazo aplastado en rojo y la cabeza encima.
  Los diseños de cama vista desde arriba o de lado no pasaron el critic (el brazo rojo
  parecía una almohada).
- Nada importante en la franja de subtítulos (66-82 % de la altura): el sujeto vive en el
  62 % de arriba del cuadro.
