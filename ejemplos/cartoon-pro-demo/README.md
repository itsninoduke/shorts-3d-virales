# «El radar»: ejemplo del cartoon pro

Un pueblo pone un radar que muestra la velocidad de cada coche. Los coches frenan… hasta que un chico ve el 99 y
vuelve a por más. Es la ley de Goodhart contada en 57 segundos y 40 planos.

| Archivo | Qué es |
|---|---|
| `say.txt` | el guion, tal como se lee |
| `words.json` | el tiempo de cada palabra de la voz de este ejemplo |
| `planos.py` | la versión corta, unas 1.000 líneas: una función por plano y los objetos propios de la historia (el radar, la pizarra, el letrero) |
| `sonido_pro.json` | efectos, ambientes y música de la versión corta; todo lo genera el kit, sin archivos de audio |
| `pelicula/` | el código de la película terminada: los mismos 40 planos con toda la actuación (6.000 líneas) y sus 53 efectos |
| `facts.md` | de dónde sale lo que se afirma |
| `hoja-contacto.jpg` | un cuadro de cada plano de la película terminada |

## Cómo usarlo

```bash
python3 pipeline/studio.py new mi-historia cartoon --perfil pro
```

Eso copia el guion y la versión corta a `shorts/mi-historia/`. **Es un punto de partida, no un short para publicar tal cual:**
cambia la historia, graba tu voz y reescribe los planos con tus tiempos. La guía está en `formatos/cartoon-pro.md`.

**Empieza con la versión corta y termina mirando la película.** Primero que se entienda cada plano; después, la actuación.
`pelicula/planos.py` no se lee entero: busca en la tabla el gesto que necesitas y abre solo ese plano.

```bash
sed -n '/^@plano("15"/,/^@plano("16"/p' ejemplos/cartoon-pro-demo/pelicula/planos.py
```

## Dónde está cada gesto en la película

| Quieres | Plano | Función |
|---|---|---|
| un frenazo que se cree: el coche se cruza, las dos huellas negras acaban en las gomas y el humo se tiende sobre ellas | p04 | `frena`, `echa` |
| un derrape que tumba el coche y deja goma en el asfalto | p11 | `vuelca`, `deja`, `cabeza` |
| un coche que pasa rozando y le vuela el sombrero a alguien | p02, p19 | `vuelo`, `sombrero` |
| un coche en primer plano: faros con óptica, parrilla y pilotos que siguen la chapa | p07, p40 | `morro`, `zaga` |
| la cámara que viaja con el coche | p03, p12, p17 | `sigue=c` en `t.camara` |
| alguien dormido, con su burbuja | p06 | `ronca`, `infla` |
| una anciana que anda con andador | p05 | `paso`, `anda` |
| escribir de verdad: la tiza descubre la letra y el cuerpo la sigue | p15 | `tapa_tiza`, `brazo` |
| guardarse la sorpresa bajo un papel, arrancarlo de un tirón y dejar la pizarra entera con la reacción | p16 | `forma`, `suelto` |
| un golpe con peso: el mazo baja y el letrero lo acusa | p18 | `puno` |
| una multitud que salta sin copiarse | p20, p21, p31 | `brinca`, `grada`, `vive` |
| escupirse las manos, frotarlas y enseñarlas a la cámara con sonrisa de malo | p24 | `mofletes`, `gota` |
| caminar enfadado hacia la cámara; retroceder de puntillas; correr feliz | p23, p27, p28 | `brazada`, `atras`, `alegre` |
| explicar una idea en una pizarra, a tiempo con la voz | p30 | `brota`, `baja`, `meta_crece` |
| una tela que cae con peso y rebota | p32 | `largo`, `rollo` |
| una máquina que enloquece, se hincha y se dobla | p33 | `hincha`, `dobla` |
| esconder la mano contraria y poner el dedo en los labios | p38 | `boca`, `dedo` |

## Qué mirar para aprender

- **p02 y p08:** un objeto que cuenta la historia (las cifras del radar) y un coche que pasa rozándolo.
- **p19:** remate físico a dos velocidades: el coche entra lanzado, va a cámara lenta mientras la abuela aprieta los dientes y sale
  disparado; entonces vuela el sombrero y el letrero da la vuelta.
- **p22 a p28:** noche con el asfalto mojado y la luz del propio radar en la cara.
- **p36 y p40:** el final cumple lo que explicó la voz: la cifra sube con el coche y las luces se mueren a su paso.
