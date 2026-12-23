# Proyecto ejemplo: Miniatura viral — «¿Y si dejas de dormir?»

Formato: blender-thumbnail (Cycles, 1280×720) | Tipo: miniatura estática para YouTube

## Composición

| Capa  | Elemento              | Posición     | Escala | Notas                                      |
|-------|-----------------------|-------------|--------|--------------------------------------------|
| fondo | gradiente_oscuro      | full        | 1.0    | Negro → azul oscuro, radial desde centro   |
| mid   | personaje_lowpoly     | centro-der  | 0.6    | Hero con cara `scared`, ojos enormes       |
| mid   | reloj_gigante         | centro-izq  | 0.5    | Reloj analógico mostrando 3:00 AM          |
| mid   | cama_destruida        | fondo       | 0.3    | Cama deshecha flotando                     |
| fg    | texto_titulo          | top-left    | —      | "¿Y SI DEJAS DE DORMIR?" en Montserrat-Bold|
| fg    | contador_horas        | bottom-right| —      | "72 H" en JetBrainsMono, rojo, grande      |
| fx    | particulas_z          | scattered   | tiny   | Letras Z flotando por toda la imagen       |
| fx    | glow_ojos             | personaje   | —      | Resplandor rojo en los ojos del personaje  |

## Especificaciones técnicas

- Resolución: 1280×720 (16:9, estándar YouTube).
- Render: Cycles, 256 samples, denoising on.
- Color space: sRGB, 8-bit PNG output.
- Profundidad de campo: f/2.8, foco en el personaje.
- El texto NO se renderiza en Blender — se superpone en post con Pillow para control tipográfico exacto.

## Principios de diseño (del análisis de 50 outliers)

1. **Contraste extremo**: fondo oscuro + elemento brillante (ojos rojos, texto blanco).
2. **Emoción exagerada**: la cara transmite la emoción del video antes de hacer click.
3. **Texto mínimo**: máximo 5 palabras en la miniatura, tipografía gruesa.
4. **Regla de tercios**: personaje en un tercio, texto en otro.
5. **Un solo punto focal**: los ojos del personaje o el dato impactante.

## Fuentes

- Falta de sueño: Walker, 2017, "Why We Sleep" — 24h sin dormir = rendimiento cognitivo equivalente a 0.10% de alcohol en sangre.
- 72h: Killgore, 2010, Progress in Brain Research — privación total de sueño 72h produce alucinaciones, paranoia y deterioro ejecutivo severo.
