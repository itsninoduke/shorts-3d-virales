# Motor cartoon pro: contrato entre módulos

Mundo 3D realista-estilizado SIN tinta (hojas, briznas, coches con pintura y reflejos, sol y sombras) con figuras
toon CON tinta. Todo el código es propio. Prohibido abrir, copiar o citar código, docs o assets de terceros de pago.
Assets: CC0 (Poly Haven, ambientCG, Kenney) o generados por nosotros.

## Espacio y escala
- Metros. Z arriba. El suelo de la calzada está en z = 0.
- La carretera corre a lo largo de Y. Eje central en x = 0. Dos carriles de 3,6 m: x de -3,6 a 0 y de 0 a 3,6.
  Línea blanca de borde en x = ±3,45; doble línea amarilla en x = 0. Arcén de grava de |x| 3,6 a 5,4. Hierba desde 5,4.
- Se circula por la derecha: los coches que vienen hacia -Y ocupan x < 0; los que van hacia +Y, x > 0.
- El árbol protagonista está en (-8.0, 0, 0). Tronco de ~1,1 m de diámetro, copa de ~11 m de ancho, altura ~11 m.
- Persona: 1,60 m de alto; cabeza de 0,48 m de ancho.

## Vehículos (canónico)
- Origen en el suelo, centro entre ejes. Morro hacia +Y. Izquierda del conductor = -X. Tamaño real (SUV ~4,6 m).
- Un vehículo es una colección `VEH_<nombre>` en `recursos/cartoon-pro/veh_<nombre>.blend`.
  Objetos: `<nombre>_carroceria`, `<nombre>_rueda_DI`, `_DD`, `_TI`, `_TD` (D delantera, T trasera, I izquierda, D derecha;
  origen en el centro del eje de cada rueda; giran sobre su X local), `<nombre>_cristales`, `<nombre>_interior`,
  y vacíos `<nombre>_asiento` (cadera del conductor), `<nombre>_volante` (centro del aro), `<nombre>_humo` (capó).

## Utilería y lugares
- Cada pieza es una función en `utileria.py` o `lugares.py` que devuelve la raíz (un Empty) con todo emparentado:
  `raiz = utileria.flecha_gigante()`; se coloca moviendo la raíz. Origen en el punto de apoyo (suelo o pared).
- Lo que se anima se expone como atributo del diccionario que devuelve la función o con nombre fijo, y se documenta.
- Nombres de objeto con prefijo de la pieza y sufijo único, para poder crear varias.

## Código
- Módulos planos en `blender/pro/`, español sin abreviar de más, funciones cortas, sin dependencias fuera de `bpy`,
  `mathutils`, `numpy` y la biblioteca estándar. Compatible con Blender 5.2.6 y Cycles; la GPU la elige `escena.elegir_gpu`.
- Materiales: `materiales.py` (los comunes). Nada de texturas sin ruta absoluta resuelta con `rutas.py`.
- Nada de `bpy.ops` en bucles grandes: mallas con `from_pydata` / `foreach_set`.
- Rótulos en español con tildes, legibles a 400 px de ancho de cuadro. Fuentes de `recursos/fonts`.
- Semillas fijas: dos corridas dan la misma escena.

## Estilo de la utilería
- Proporción un punto rechoncha y cantos redondeados (bisel siempre), materiales PBR creíbles con desgaste leve.
- Colores saturados y limpios. Sin tinta negra en el mundo: la tinta es solo de las figuras.
- Todo debe leerse en un teléfono: siluetas claras, pocos detalles y grandes.

## Opciones que conviene conocer
- `@plano(..., foto=seg)`: segundo global del still. Por defecto, el cuadro del medio.
- `t.pasa(clima, seg, dur, sol=(az, alt), vuelve=False)`: el cielo y la luz cambian de clima dentro del plano.
- `t.mundo(lejos=170)`: hasta dónde llega la hierba. En vistas aéreas, 460.
- `Coche.choca(sobre=, tarda=)`: cuánto queda el coche sobre el tronco y cuánto tarda en caer.
- `Coche.pierde(partes, seg, velocidad, abanico)`: piezas que salen volando. `Coche.esconde(*partes)`: piezas que ya no están.
- `Coche.sin_ventana()`: quita el cristal lateral para ver al conductor.
- `piedras(t, centro, seg, tam=, libre=)`: `libre` deja un hueco en el centro.
- `fx.lluvia(cerca=1.2)`: distancia mínima de las gotas a la cámara; súbela si tapan una cara.
