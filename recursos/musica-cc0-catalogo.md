# Catálogo de música para canal-faceless

4 pistas de fondo propias, una por ánimo, hechas con ffmpeg (tonos puros). Se pueden usar y
compartir. Son camas sencillas que van muy bajas bajo la voz; si quieres más variedad, suma pistas
con licencia que permita tu uso (ver «Sumar más»).

`studio.py audio` elige la pista por el `mood_musica` del `meta.json` del short (por defecto,
`curioso`): toma la primera pista de `musica-cc0/<mood>/`. Si esa carpeta no existe, toma la
primera de `musica-cc0/`. Con `"musica": "<mood>/<archivo>"` en `meta.json` eliges una pista exacta.

## Pistas incluidas

| Ánimo (carpeta) | Archivo | Para qué |
|---|---|---|
| `curioso/` | `pad_cmajor_30s.wav` (acorde de Do mayor, 30 s) | ciencia, cuerpo, preguntas: el ánimo principal |
| `tenso/` | `drone_low_30s.wav` (dron grave de dos tonos, 30 s) | ganchos de miedo o peligro |
| `epico/` | `fifths_30s.wav` (quintas en capas, 30 s) | revelaciones, datos de escala |
| `neutro/` | `ambient_soft_30s.wav` (tono suave, 30 s) | datos, documental |

## Formato de archivo

- WAV o MP3 de 320 kbps.
- Unos 30 s: `mix_audio.py` la repite en bucle si el short es más largo.
- La música va a -18/-20 LUFS bajo la voz; el master final, a -10.4 LUFS.

## Sumar más

1. **Free Music Archive** o **Freesound**, filtrando por CC0.
2. **Pixabay Music**: úsala en tus videos, pero no la redistribuyas suelta.
3. Música generada con tu propia cuenta de un servicio de IA: revisa sus términos de uso.

Crea la carpeta del ánimo (por ejemplo `musica-cc0/misterioso/`), guarda la pista y anota su
origen y licencia en `LICENCIAS.md`.

## Regla

Nada de música con copyright ni «royalty-free» que pida licencia por video. Solo música que
puedas usar en videos monetizados.
