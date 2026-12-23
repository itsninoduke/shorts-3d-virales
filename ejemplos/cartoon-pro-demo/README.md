# «El radar»: ejemplo del cartoon pro

Un pueblo pone un radar que muestra la velocidad de cada coche. Los coches frenan… hasta que un chico ve el 99 y
vuelve a por más. Es la ley de Goodhart contada en 57 segundos y 40 planos.

| Archivo | Qué es |
|---|---|
| `say.txt` | el guion, tal como se lee |
| `words.json` | el tiempo de cada palabra de la voz de este ejemplo |
| `planos.py` | la película: una función por plano, más los objetos propios de la historia (el radar, la pizarra, el letrero) |
| `sonido_pro.json` | efectos, ambientes y música; todo lo genera el kit, sin archivos de audio |
| `facts.md` | de dónde sale lo que se afirma |
| `hoja-contacto.jpg` | un cuadro de cada plano |

## Cómo usarlo

```bash
python3 pipeline/studio.py new mi-historia cartoon --perfil pro
```

Eso copia estos archivos a `shorts/mi-historia/`. **Es un punto de partida, no un short para publicar tal cual:**
cambia la historia, graba tu voz y reescribe los planos con tus tiempos. La guía está en `formatos/cartoon-pro.md`.

## Qué mirar para aprender

- **p02 y p08:** un objeto que cuenta la historia (las cifras del radar) y un coche que pasa rozándolo.
- **p12 y p17:** la cámara viaja con el coche (`sigue=c`).
- **p15:** la mano escribe de verdad: la tiza marca el borde de una máscara y el cuerpo la sigue.
- **p18:** un golpe que se cree: el mazo cae sobre el canto del letrero, el letrero baja y salta la tierra.
- **p19:** remate físico a dos velocidades: el coche entra lanzado, va a cámara lenta mientras la abuela mira a cámara y sale
  disparado; entonces vuela el sombrero y el letrero da la vuelta.
- **p22 a p28:** noche con el asfalto mojado y la luz del propio radar en la cara.
- **p30:** una pizarra explica la idea con tres piezas que aparecen a tiempo con la voz.
