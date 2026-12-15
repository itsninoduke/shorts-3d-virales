# Fórmula viral — medida en 50 shorts con +200M de vistas

## El patrón

Medido frame a frame, palabra a palabra, en los 50 shorts más vistos del nicho de curiosidad/ciencia 3D
(canales tipo Zack D. Films, +255M en un solo short). Cada número es la mediana del dataset.

## Estructura del guion

### 1. Curiosity gap en la frase 1 (frame 0)
Una paradoja o dato imposible. El espectador NO puede scrollear sin saber la respuesta.

Ejemplos reales (traducidos):
- "Enterraron a un hombre vivo con una cuerda atada al dedo"
- "Apostó todo lo que tenía al caballo más lento de la carrera"
- "Hay un botón en medio del pueblo y nadie puede tocarlo"
- "74 soldados tiran un puente de hierro solo caminando"

Patrón: [sujeto] + [acción absurda] + [consecuencia imposible]

### 2. Escalada (3-4 datos)
Cada dato sube la tensión. Más específico, más raro. Números exactos > generalidades.

### 3. Pivot: "y resulta que..." / "lo que nadie sabe es..."
14 de 20 shorts analizados usan "You see" / "Y resulta que..." como transición exacta al momento
donde se revela la explicación real.

### 4. Twist final
Una línea. La respuesta que nadie esperaba. O un remate que recontextualiza todo.

## Métricas de producción

| Métrica | Mediana | P10 | P90 |
|---|---|---|---|
| Duración | 30s | 25.6s | 39.7s |
| Planos | 9 | 3 | 16 |
| Largo de plano | 2.7s | — | — |
| Hard cuts | 14% (casi sin cortes; la cámara viaja) | — | — |
| Caption share | 52% del tiempo con subtítulo visible | — | — |
| Movimiento de cámara | 29% moving, 17% zoom-in, 12% zoom-out | — | — |
| Luma | 0.52 (imagen clara) | — | — |
| Saturación | 0.44 (media-alta) | — | — |
| Contraste | 0.18 | — | — |
| LUFS | −10.4 (fuerte, muy comprimido) | — | — |
| LRA | 1.85 (rango dinámico mínimo) | — | — |
| Palabras/segundo | 2.5 | — | — |
| Dead air | ~0 (narración sin pausa) | — | — |

## Estilo visual

- **Personajes**: planos 2D con iluminación que los hace parecer que existen en el mundo 3D
- **Mundo**: geometría 3D real con outlines de tinta negra (estilo cómic)
- **Colores**: saturados, highlights cálidos, sombras azul frío
- **Iluminación**: sigue la historia — cálida en el setup, azul noche en la explicación
- **Cámara**: casi nunca corta — la cámara viaja físicamente de un momento al siguiente
- **12 de 20** shorts tienen 1 hard cut o ninguno
- **80%** de los frames la cámara está casi quieta (micro-drifts)
- **Outlines**: tinta negra en 3 de cada 4 bordes del mundo 3D

## Voz

- 2.5 palabras por segundo (rápido pero entendible)
- 0 segundos de silencio — narración sin pausa
- Tono: narrador documental, no YouTuber. Serio pero no aburrido.
- Master: −10.4 LUFS con LRA <2 (comprimido, fuerte, sin headroom)

## Título y miniatura

- Título: "Cómo funciona X 😯" / "Por qué X 🤔" + UN emoji de reacción
- Curiosity gap en el título — la respuesta NO está en el título
- Miniatura: frame clave del short con texto grande superpuesto

## Verificación de la fórmula

Estas métricas vienen de `reference/summary.json` (el dataset completo). Para analizar un canal
nuevo y actualizar los números:

```bash
python reference/analyze_style.py --channel <URL> --output reference/nuevo_analisis.json
```
