# Ejemplo de prueba: `cartoon-tablero`

Un short corto (8 planos, unos 20 s) para ver el acabado completo de cartoon: un buzón en medio del trigo y un
granjero que lo vigila. **No es un final**: no llega a la duración ni al número de planos, así que `shot_plan`
(gate `plan_check`) y el gate de ritmo de `armar_short.py` salen en FALLA. Eso es lo esperado.

Sirve para probar el camino hasta los stills (`new` → `armar_short.py` → `stills` → `stills_check`). Para un short
que puedas publicar, escribe tu propio tablero con 20 planos o más y 30 s o más (ver `formatos/cartoon.md`).

```bash
python3 pipeline/studio.py new prueba-tablero --format cartoon
python3 pipeline/toon/armar_short.py ejemplos/cartoon-tablero shorts/prueba-tablero
python3 pipeline/studio.py stills prueba-tablero      # sin Blender local: formatos/render-nube.md
python3 pipeline/stills_check.py shorts/prueba-tablero
```
