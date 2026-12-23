# Informacional con corte (3D «qué hay debajo de…»)

Short vertical de 30-45 s: el suelo se abre en corte, como una maqueta seccionada, y una cámara 3D baja por las capas
(asfalto, relleno, humus, arcilla, grava, roca) enseñando lo que hay dentro: tuberías, agua subterránea, túneles y máquinas.
Cada frase del guion es un plano. Todo se genera en Blender con materiales procedurales (sin texturas descargadas).

Piezas: `blender/kit_corte.py` (kit), `ejemplos/informacional-corte-demo/` (ejemplo completo: túnel bajo una ciudad),
`pipeline/formatos/informacional-corte.json` (registro), gates `qa_variedad`, `qa_camara`, `qa_look --perfil corte`.

## 1. Guion
- 60-110 palabras (diana 85), 2,6-3,3 palabras/s, 8-14 frases de 11 palabras o menos, máximo 1 pregunta.
- El primer plano dura 2 s o menos: abre con una acción que nombre lo que se ve por dentro («Debajo de esta avenida…», «Mira por dentro»).
- Recorrido de arriba abajo, una capa o pieza por frase, un dato que sorprende y un remate de escala («Y arriba, nadie se entera»).
- Cada dato lleva dos fuentes en `facts.md`. Español neutro, tuteo.

## 2. Tabla guion → plano → qué se ve → cámara → persona
| Guion | Plano | Qué se ve | Cámara | Persona |
|---|---|---|---|---|
| Debajo de esta avenida… | 1 | avenida y edificios; el corte se revela | descenso | ninguna |
| …una máquina del tamaño de un edificio | 2 | corte completo con la máquina en la roca | dolly | 3 operarios |
| Mira por dentro | 3 | máquina aislada sobre fondo liso | dolly | 1 operario |
| El humus | 4 | capa oscura con raíces y etiqueta | descenso | ninguna |
| La arcilla y la tubería | 5 | arcilla, tubería de agua | paneo | ninguna |
| El agua del subsuelo | 6 | bolsa de agua con vetas animadas | dolly | ninguna |
| Roca dura | 7 | transición a roca hasta el techo del túnel | descenso | ninguna |
| La cabeza gira | 8-9 | disco de corte y roca que cae | dolly | ninguna |
| La cinta saca escombros | 10 | cinta transportadora | paneo | 1 operario |
| Anillos de hormigón | 11-12 | dovelas y equipo | dolly | 2-3 operarios |
| Diez metros al día | 13 | corte general, la máquina avanza | paneo | ninguna |
| Nadie se entera | 14 | avenida con coches | paneo | ninguna |

Plantilla para tu tema: copia `ejemplos/informacional-corte-demo/escenas.py`, cambia `mundo()` (perfil de suelo, tuberías, ciudad)
y reescribe cada `plano_N`. Ejemplos de temas: «qué hay debajo de un cementerio», «cómo llega el agua a tu casa», «por dentro de un volcán».

## 3. Kit (`kit_corte`)
Terreno en corte con capas (`terreno_corte`, perfiles `urbano`, `colina`, `desierto`, `roca`), cuevas con Boolean (`excavar`),
tuberías (`tuberia_corte`, `tuberia_larga`), `agua_subterranea`, `tunel`, `tuneladora`, `cinta_transportadora`, ciudad
(`edificio`, `coche`, `arbol`, `farola`), operarios procedurales (`personas_trabajando`) y etiquetas 3D con línea guía (`etiqueta`).
La cámara baja por el corte con `camara_explainer` (descenso, dolly, paneo, travelling); las poses se guardan en `camara.json` para `qa_camara`.
Para humanos realistas usa la receta imagen → 3D (imagen seedream 1 cr + Rodin v2.5 fast `ta_pose:false` 3 cr, ≈ 4 cr por persona) y carga el GLB con `humano_glb(idx, loc, altura, rot_z, nombre, espejo, u0, u1)` desde `shorts/<slug>/humanos/hN.glb`
(`personas_trabajando` los usa solo si existen; si no, cae a operarios de bloques). v1 añade: texturas de suelo por tipo (arcilla, roca con vetas, humus, asfalto, grava),
hormigón con poros, humedad y encofrado, TBM con pintura gastada, acero cepillado, pernos, rieles, tubos y lámparas, `dovela` con volumen (junta de goma, bolsillos de pernos),
cielo Nishita con presets de luz `sol`/`tarde`, `suelo_ciudad` para que ninguna vista aérea enseñe el vacío, DOF suave por defecto (f/2,8 enfocado en el punto de mira, salvo `grua`) y contorno de corte fino (0,5 %).

## 4. Etapas y costes
1. `studio.py new <slug> informacional-corte`, `guion`, `lint`, `voz`, `cortar`, `shot_plan` y escribe `escenas.py`.
2. Stills 1080x1920 con Cycles + OptiX en la caja L40S (`cloud_pack.py --etapa stills`; en Mac no hay stills finales). 14 planos ≈ 90 s.
3. `revisar`, `auditar --etapa stills` y después `clay` (540x960, 16 muestras).
4. El render final no entra en la prueba: 38 s por cuadro estimados en L40S, mide con `studio.py estimar`.
Si el denoise por OptiX falla en la caja, exporta `CORTE_DENOISER=OPENIMAGEDENOISE`. Detalle de la caja en `formatos/render-nube.md`.

## 5. Voz, subtítulos y SFX
Voz Fish con tu voz clonada, -14 LUFS. Subtítulos de perfil `corte`: dos líneas, palabra clave resaltada en amarillo (#FFD21F).
SFX: golpe suave al aparecer cada etiqueta (`etiquetas.json` lo escribe `build_shots.py`; `sfx_plan.py` lo lee con `sfx_etiqueta`), rumble grave bajo la máquina (`ambiente_db` en `mix_audio.py`), `whoosh` en cada paneo. Fuente de subs: DM Sans 700.

## 6. Qué comprueban los gates
- `qa_variedad`: mínimo 3 lugares y ninguno por encima del 70 % del tiempo.
- `qa_camara`: sin saltos de cámara (jerk ≤ 0,12) y ninguna cámara congelada más de 30 cuadros; un plano «quieto» lleva un empuje mínimo.
- `qa_look --perfil corte`: luma diurna 0,30-0,62 y saturación suficiente; sin bloques PSX.
