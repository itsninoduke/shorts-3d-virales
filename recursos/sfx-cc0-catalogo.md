# Catálogo de SFX para canal-faceless

Los 35 efectos que vienen en el zip, por categoría. 32 son propios (WAV en `sfx-cc0/`, generados con
ffmpeg) y 3 son de Freesound con licencia CC BY 4.0 (MP3 en `sfx-ccby/`, crédito en
`sfx-ccby/CREDITOS.txt`). El nombre de la carpeta `sfx-cc0/` es histórico: el origen real de cada
familia está en `LICENCIAS.md`.

En `sfx_hits.json` cada efecto se escribe con su ruta dentro de `sfx-cc0/`, por ejemplo
`{"file": "transiciones/whoosh_01.wav", "time": 3.4, "gain": -6}`. Los tres MP3 se escriben con
`../sfx-ccby/`, por ejemplo `../sfx-ccby/ui/success_01.mp3`.

## Incluidos

| Categoría | Archivo | Uso | Licencia |
|---|---|---|---|
| transiciones | `whoosh_01.wav`, `whoosh_02.wav` | cambio de plano | propia |
| transiciones | `slide_01.wav` | entrada de un rótulo, paneo | propia |
| transiciones | `whoosh_03.wav`, `swipe_01.wav` | cambio de plano rápido | propia |
| transiciones | `riser_01.wav`, `drop_01.wav` | sube la tensión, caída | propia |
| transiciones | `../sfx-ccby/transiciones/swoosh_01.mp3` | golpe con barrido | CC BY 4.0 |
| ui | `click_01.wav`, `pop_01.wav` | aparece un dato, un objeto | propia |
| ui | `notification_01.wav` | aviso corto | propia |
| ui | `boing_01.wav`, `error_01.wav`, `coin_01.wav` | rebote, fallo, moneda | propia |
| ui | `typing_01.wav`, `shutter_01.wav` | teclado, foto | propia |
| ui | `../sfx-ccby/ui/notification_01.mp3` | subir de nivel | CC BY 4.0 |
| ui | `../sfx-ccby/ui/success_01.mp3` | logro, respuesta correcta | CC BY 4.0 |
| musical | `stinger_01.wav` | remate | propia |
| musical | `impact_01.wav` | golpe grave, cae un peso | propia |
| musical | `zap_01.wav` | descarga eléctrica, señal nerviosa | propia |
| musical | `sparkle_01.wav` | revelación, algo que se enciende | propia |
| musical | `laser_01.wav`, `glitch_01.wav`, `static_01.wav` | disparo, fallo de señal, estática | propia |
| musical | `alarm_01.wav`, `bell_01.wav` | alarma, campana | propia |
| medico | `heartbeat_01.wav` | latido lento (8 s) | propia |
| medico | `synapse_01.wav` | chispa de una neurona | propia |
| foley | `tick_01.wav` | reloj, tiempo que pasa (5 s) | propia |
| foley | `bonk_01.wav`, `click_wood_01.wav` | golpe cómico, toque en madera | propia |
| foley | `footstep_01.wav`, `door_creak_01.wav`, `sneeze_01.wav` | paso, puerta que chirría, estornudo | propia |

Recetas por tipo de escena: `sfx-cc0/sfx_recipes.json`. Lista con duraciones: `sfx-cc0/sfx_list.json`.

## Sumar más (revisa la licencia de cada clip)

1. **Kenney.nl**: packs de audio CC0 (Impact Sounds, Interface Sounds, Sci-Fi Sounds, Digital
   Audio, RPG Audio). Se pueden usar y compartir.
2. **Freesound.org**: filtra por CC0; los CC BY piden crédito (anótalo en `sfx-ccby/CREDITOS.txt`).
3. **Biblioteca gratuita de efectos de Fish Audio**: `setup/descargar-audio-cc0.sh` (Mac) baja
   algunos. Úsalos en tus videos; no los compartas sueltos.
4. **Pixabay**: úsalos en tus videos, no los redistribuyas sueltos.

Los CC0 van en `sfx-cc0/<categoria>/<nombre>.wav`; anota su origen y licencia en `LICENCIAS.md`. Los CC BY van en
`sfx-ccby/<categoria>/`, con su bloque en `sfx-ccby/CREDITOS.txt`, y en `sfx_hits.json` se nombran
`../sfx-ccby/<categoria>/<nombre>`.

## Formato

- WAV 44.1 o 48 kHz, 16 bits (o MP3).
- 0.08-8 s por clip; un ambiente puede durar 10-30 s.
- Pico por debajo de -1 dBFS: el volumen final lo ajusta `gain` en `sfx_hits.json` y `mix_audio`.
