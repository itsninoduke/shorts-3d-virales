# 3D animado fotorrealista · cómo funciona por dentro

Kit: `blender/kit_3danim.py`. Cada `plano_N(kit, shot)` recibe este kit cuando
`meta.json` contiene `"formato": "3d-animado"`. El archivo base existente se usa
como contenedor: el constructor limpia sus objetos y aplica Cycles después de
montar el plano. Los formatos anteriores conservan su kit y sus valores.

**Estado:** probado de punta a punta con render en GPU. Revisa siempre ojos, pelo y expresiones en los stills.

## Perfil de imagen

| Ajuste | Final | `--preview` |
|---|---|---|
| Motor | Cycles, NVIDIA/OptiX obligatorio | Cycles; Metal si está disponible, si no CPU |
| Resolución | 1080×1920; opción 1440×2560 | 540×960 |
| Muestras | 96 por defecto; 64–128 | 16 |
| Denoise | OptiX | OptiX u OIDN según dispositivo |
| Cámara | Perspectiva, foco en el sujeto, f/5,6–11 | Igual |
| Movimiento | Shutter 0,15; keyframes deterministas | Igual |
| Color | AgX, exposición 0 | Igual |
| Luz | Área cálida + relleno + HDRI Poly Haven | Igual |

En Mac el render final se rechaza. El preview se guarda en `preview/frames`
o `preview/stills`, sin sellar el render final ni aprobar sus gates.

El kit usa [Cycles y sus dispositivos GPU](https://docs.blender.org/manual/en/5.0/render/cycles/gpu_rendering.html)
y [denoise de Cycles](https://docs.blender.org/manual/en/5.0/render/cycles/render_settings/sampling.html).
No activa una GPU solo por llamarla «GPU»: comprueba dispositivos OptiX y cancela
el final si no encuentra ninguno.

## Crear y producir

Desde la raíz del proyecto:

```bash
python3 setup/descargar_3d-animado.py --list
python3 setup/descargar_3d-animado.py
python3 pipeline/studio.py new mi-short --format 3d-animado
python3 pipeline/studio.py guion mi-short
python3 pipeline/studio.py lint mi-short
```

`new` crea metadatos con el perfil Cycles, un guion comentado y copia las ocho
funciones técnicas de `escenas.py`. Es un punto de partida: escribe tu guion,
`facts.md`, `words.json` y `plan.json`, y extiende `PLANOS` a todos tus planos.
No se genera voz ni se llama a servicios de pago con estos comandos.

```bash
python3 pipeline/studio.py shot_plan mi-short
python3 pipeline/studio.py stills mi-short --preview
python3 pipeline/studio.py render mi-short --preview
```

El flujo final conserva los gates de plan, stills y revisión independiente.
`revisar` usa el critic existente, que puede requerir un servicio externo; no
forma parte de la prueba offline. La revisión visual de un preview no equivale
a aprobar los stills finales. En la GPU genera los stills finales y sigue los
gates antes del render completo.

Configura `meta.json` para mantener el mismo perfil en todas las etapas:

```json
"render": {"motor": "cycles", "resolucion": 1440, "muestras": 128, "dispositivo": "optix"}
```

También puedes pasar `--resolucion 1440 --muestras 128` a `stills`, `render` y
`estimar`; si usas opciones explícitas, repítelas en las tres etapas.

## Piezas disponibles

| Función | Construcción |
|---|---|
| `piel_macro(corte=True)` | Dos bordes con abertura real, dermis, poros Noise + bump/displacement, SSS |
| `sutura(n=5)` | Curvas que entran y salen de la superficie; punta revelada y tensión por puntos |
| `gota()` | Gota brillante que se desplaza y aplana |
| `miembro("pierna")` / `miembro("brazo")` | Cubierta translúcida y dos árboles ramificados dentro de un elipsoide |
| `flujo(curvas, reverso=False)` | Partículas representadas por objetos que siguen las curvas por cuadro |
| `humano()` | Malla corporal MakeHuman CC0, camiseta, pelo de partículas, ojos por capas y córnea |
| `sincronizar(persona, words)` | Cuatro visemas A/E/O/M por núcleos vocálicos; silencios cerrados |
| `tierra()` | Esfera UV con Blue Marble NASA y luz solar |
| `estadio()` / `ciudad()` | Geometría procedural de campo, gradas, porterías, edificios y ventanas |
| `zoom_continuo(cam, [(0,.1),(1,100)])` | Dolly logarítmico por cuadro |
| `zoom_escalas()` | Un plano macro → estadio → ciudad → Tierra, con escalas comprimidas |

Las venas azules son una convención didáctica. El volumen del miembro y la red son
esquemáticos; no reproducen anatomía clínica. La sutura representa movimiento,
no instrucciones médicas. El hilo usa animación por puntos, sin simulación física.

El humano utiliza el grupo `body` de la base MakeHuman y excluye sus helpers.
Las shape keys propias incluyen `hablar`, `sorpresa`, `dolor`, `A`, `E`, `O`, `M`.
Son deformaciones regionales básicas: revisa mandíbula, párpados y posición de los
ojos sobre la base descargada. La sincronía aproxima sílabas por grupos de vocales,
no detecta fonemas del audio. `words.json` debe estar ordenado y usar tiempos
absolutos del short; el kit respeta los frames globales de cada plano.

## Guion y tres ejemplos

Duración de narración: 30–60 s; 70–192 palabras, 2,3–3,2 palabras/s.
Una frase por línea y por plano, 1,5–3 s por plano, de 10 a 40 planos.
El gate visual tolera mediana de 1,2–3,5 s; esta tolerancia no sustituye la diana
más estrecha del guion. Deja espacio para la cola de audio dentro de los 60 s finales.

Plantilla de 36 s, 14 planos: gancho (1), descubrimiento (2–4), mecanismo (5–10),
consecuencia (11–12), alejamiento y remate (13–14). Empieza con «¿Qué pasa si…?»
o «Así funciona…». Escribe 7–9 palabras por frase como punto de partida y comprueba
la duración real tras alinear la voz. Verifica afirmaciones en `facts.md` antes de producir.

Ejemplos completos, cada uno pasa el lint a 36 s:

- `ejemplos/3d-animado-demo/guiones/sutura.txt`: acercamiento a una maqueta de piel y recorrido del hilo.
- `ejemplos/3d-animado-demo/guiones/flujo.txt`: exploración visual de una red vascular esquemática.
- `ejemplos/3d-animado-demo/guiones/escalas.txt`: cámara desde un detalle hasta el planeta.

```bash
python3 pipeline/lint_es.py ejemplos/3d-animado-demo/guiones/sutura.txt --formato 3d-animado --duration 36 --strict
```

La demo técnica de ocho planos dura 20 s: sirve para revisar funciones y tiempos,
y deliberadamente no pasa los gates de duración/guion de un short de producción.
Los tiempos de su `words.json` son sintéticos; no contienen audio ni alineación real.

## Nube y estimación

```bash
python3 pipeline/cloud_pack.py mi-short --motor cycles
```

El paquete incluye `render_plan.json`, el short y los assets descargados. Excluye
referencias, secretos, resultados de QA, cuadros, previews y benchmarks. No crea
máquinas ni sube archivos. Para ejecutar en una GPU Linux que tú hayas preparado:

```bash
sed -i 's/\r$//' pipeline/cloud_box.sh   # quita los CRLF que deja un clon de git en Windows (si no hay, no cambia nada)
bash pipeline/cloud_box.sh URL_DEL_PAQUETE mi-short - 1 --motor cycles --estimar
```

Este modo renderiza **un cuadro** y termina. En esa misma GPU también puedes usar:

```bash
python3 pipeline/studio.py estimar mi-short --shot 1 --motor cycles
```

Fórmula: `cuadros × segundos medidos del cuadro / 3600 = horas GPU`.
Se cronometra la llamada de render (incluye preparación interna/denoise/escritura,
excluye inicio del proceso y construcción Python). Se guardan GPU, backend, versión
de Blender, resolución, muestras, plano, cuadro e identidad de los insumos conocidos.
No es una tarifa ni una promesa: escenas distintas pueden tardar más. Repite la
medición en el plano más costoso y en el hardware de destino.

Tras copiar `benchmark/medicion.json` a tu Mac, puedes calcular sin Blender:

```bash
python3 pipeline/studio.py estimar mi-short --medicion shorts/mi-short/benchmark/medicion.json
```

La estimación rechaza CPU, preview, mediciones antiguas o ajustes diferentes.
La identidad incluye escenas, shots, words, meta, kit y manifiesto de assets;
si agregas dependencias propias fuera de esos archivos, vuelve a medir al cambiarlas.
Mide siempre con tu escena: no hay una cifra fija.

Para el render completo, con gates aprobados (después trae el resultado con `studio.py recibir <slug> <slug>_frames.tar --final`):

```bash
sed -i 's/\r$//' pipeline/cloud_box.sh   # quita los CRLF que deja un clon de git en Windows (si no hay, no cambia nada)
bash pipeline/cloud_box.sh URL_DEL_PAQUETE mi-short - all --motor cycles
```

## Gate medible

```bash
python3 pipeline/qa_3danim.py shorts/mi-short/mi-short_final.mp4 --shots shorts/mi-short/shots.json --json
```

| Comprobación | Banda |
|---|---|
| Relación de aspecto | 9:16 exacta |
| Nitidez central | Varianza del laplaciano ≥6, escala de gris 0–255 |
| Ruido residual | RMS normalizado ≤0,035 |
| Saturación HSV | Media por cuadro; mediana entre planos 0,25–0,65 |
| Ritmo | Mediana de duración por plano 1,2–3,5 s |

Se normaliza a 540×960. Nitidez y ruido usan el 60% central de la imagen.
El ruido es la diferencia con Gaussian blur de radio 0,8 en el 60% de píxeles
con menor gradiente, para limitar el peso de bordes. No separa perfectamente ruido
y textura. Se informa cada plano y se decide por medianas: revisa también los
valores individuales. Un gate numérico no certifica fotorealismo.

Se toma el centro temporal de cada plano. Los intervalos deben ser contiguos y
cubrir el vídeo; sin plan se detectan cortes con ffmpeg (umbral scene 0,20).
Los zooms y fundidos pueden requerir `--shots` para medir bien el ritmo.
El gate se ejecuta en `armar`, `qa` y vuelve a ejecutarse en `final`.

`tests/test_3danim.py` documenta los nueve recortes de referencia y las cuatro
capturas excluidas por no mostrar un plano utilizable. El test monta cada recorte
durante 2 s en H.264; prueba el look de los recortes y tiempos asignados, **no** el
ritmo original ni la nitidez nativa de un short que solo aparece parcialmente.

## Assets y licencias

El descargador obtiene únicamente HDRI Poly Haven, base MakeHuman y textura NASA.
Consulta `recursos/LICENCIAS.md`. Guarda origen, licencia, tamaño y SHA-256 local en
`manifest.json`; no ejecuta código remoto ni instala MPFB. Los binarios quedan
fuera de Git. La base pública sigue `master`: conserva el manifiesto y tu copia
para reproducir un render. 
