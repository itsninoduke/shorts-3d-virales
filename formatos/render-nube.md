# Render en la nube con la GPU de Higgsfield

Es el camino para quien **no tiene Blender local** (o no tiene una máquina capaz) y para los formatos
pesados (3D animado fotorreal en Cycles): el render va a una GPU NVIDIA alquilada con el conector de
Higgsfield. **Gasta créditos de Higgsfield** (L40S ≈ 71 créditos por hora, cobra por segundo), además
de lo de Fish Audio. Low-poly, roblox y cartoon renderizan bien en tu computadora si tienes Blender; si no, usa esto.
`setup/check.py` marca «Blender» en AVISO si no lo tienes: puedes seguir con la nube.

Presupuesto de un short low-poly medido por un alumno nuevo: stills ≈ 3-4 cr, clay ≈ 3-4 cr, render final ≈ 5-6 cr
(cada caja suma ~1 min de arranque). Una caja que falla por un paquete mal armado cuesta ~2-3 cr: revisa el
paquete antes de lanzarla.

Orden del short con nube: `stills` → `revisar` → `auditar --etapa stills` hasta `stills_review.ok` → `storyboard` →
`clay` → `aprobar` → `render` → (local) `audio`, `armar`, `qa`, `final`. Los tres pasos pesados (`stills`, `clay`, `render`)
corren en la caja con el modo del mismo nombre.

Medido el 19-dic-2026 con una L40S (71 créditos/hora, cobra por segundo):
- Cuadro de prueba Cycles 1080x1920, 128 muestras: **5,1 s en la L40S** contra 54,7 s en una MacBook Air M2.
- Short low-poly completo (676 cuadros a 24 fps en la medida original; a 30 fps son ≈ 850-900, unos 85-120 s de caja): idéntico al render local. Ida y vuelta: 4-6 créditos.
- Short 3D animado: unas 4-5 h de GPU, unos 300-350 créditos (cálculo de esta guía; `estimar` puede darte menos:
  198 para uno de 45 s).

## Pasos (los hace Claude con el conector de Higgsfield)
1. `python3 pipeline/cloud_pack.py <slug> --etapa stills|clay|frames` desde tu carpeta de trabajo → `<slug>_nube.tar`
   (sin `.env` ni `config.local.json`). **Con `--etapa clay` el paquete lleva `stills/` y `stills_review.ok`**: el
   clay se niega a correr sin ellos (sin `--etapa clay` los stills no viajan, para no inflar el `.tar`). Si el `.tar`
   ya existe, `--forzar` lo sobrescribe (o usa `-o` para conservar el anterior).
2. `media_upload` con dos archivos: el `.tar` del paquete y `<slug>_frames.tar` (el hueco del resultado).
   Sube el paquete con `curl -X PUT -H "Content-Type: application/octet-stream" -H "If-None-Match: *"
   --upload-file <slug>_nube.tar '<upload_url>'` y `media_confirm` tipo `file`. La URL de `media_upload` va firmada
   con un `Content-Type` y con otro el `PUT` da 403. Hoy las URLs vienen firmadas como `application/octet-stream`; antes
   venían como `application/x-tar`: si te da 403, repite el mismo `PUT` con el otro tipo (un 403 no gasta el hueco).
   `cloud_box.sh` ya lo hace solo con el resultado: prueba `CLOUD_PUT_CT` (por defecto x-tar) y, si da 403, el otro.
3. `gpu_rent` L40S tipo `compute` (pide tu aprobación del precio por hora).
4. Con `gpu_rental_exec`, deja `pipeline/cloud_box.sh` en `/workspace/nube/`, quítale los finales de línea de
   Windows con `sed -i 's/\r$//' cloud_box.sh` y lánzalo con nohup:
   `bash cloud_box.sh '<url del paquete>' <slug> '<upload_url del resultado>'`. `cloud_box.sh` instala Blender la
   primera vez (queda guardado en `/workspace`, que persiste entre máquinas). Cada llamada dura 90 s como
   máximo: consulta el log en llamadas cortas.
   El `sed` hace falta si el skill viene de un clon de git en Windows: deja los `.sh` con CRLF y bash se cae nada más
   empezar, en el `set` de la línea 21, con `set: pipefail: invalid option name` (por el `\r`); si no los tiene, no
   cambia nada. Haz lo mismo con cualquier otro `.sh` que copies a la caja.
5. Cuando el log dice `PUT 200` y `FIN_OK`: `gpu_rental_stop` y `media_confirm` del resultado.
6. Baja `<slug>_frames.tar` con su URL y **recíbelo con el comando del skill, no lo descomprimas a mano**:
   `python3 pipeline/studio.py recibir <slug> <slug>_frames.tar --final`
   Comprueba el sello `frames/render.json` que dejó `studio.py render` en la caja (todos los planos, ninguno con
   `--force` ni en modo rápido), anota de dónde vino y encadena `armar` → `qa` → `final` (el mismo **finish_gate**
   que el render local; necesita `mix.wav`, así que corre antes `studio.py audio <slug>`). Sin `--final` solo recibe
   y dice qué sigue. Con varias cajas, recibe cada `.tar` (se fusionan los sellos) y usa `--limpiar` solo en el primero
   si traes la corrida completa. Un `.tar` sin sello se rechaza.

**Partes de 400 MB.** El hueco de `media_upload` da `PUT 413` con resultados grandes (medido: 443 MB sube, 576 MB no;
otra corrida vio fallos desde ~0,8 GB). Por eso `cloud_box.sh` parte los frames en `.tar` de ≤ 400 MB (`CLOUD_PARTE_MB`
para cambiarlo) con `pipeline/partir_frames.py`: cada parte lleva planos completos y la entrada de su sello. Pide un
hueco de `media_upload` por parte (a ojo: 2 MB por cuadro 1080x1920, o 1 hueco por cada ~190 cuadros) y pon las URLs en el
`@archivo` del PUT, una por línea; si faltan, la caja termina con error 3 antes de subir y deja las partes en `partes_<slug>/`.
Recibe cada parte con `studio.py recibir` (los sellos y las poses de cámara se funden) y `--final` en la última.

Si el `PUT` del resultado no devuelve 2xx, `cloud_box.sh` termina con error (código 3) y **no** imprime `FIN_OK`: el
archivo sigue en la caja; pide otra URL de subida con `media_upload` y súbelo a mano. Las URLs prefirmadas miden unos
1.100 caracteres: en vez de pegarlas como argumento, guárdalas en un archivo y pasa `@archivo` (ej.
`bash cloud_box.sh @url_pack.txt <slug> @url_put.txt all --modo stills`).

El `clay.mp4` que sale de la caja no lleva voz ni subtítulos (el paquete no incluye audio y esa ffmpeg no trae libass).
Para un preview con tu voz baja `clay/frames` y corre en local `studio.py clay <slug> --solo-ensamblar`. Con los cuadros
bajados, `studio.py clay <slug> --medir` mide el movimiento por plano (el aviso «movimiento 0,0 % < 3 %» de un plano
también sale en el log de la caja).

Notas: download.blender.org responde 403 desde estas máquinas (el script usa un mirror). La máquina se apaga
sola tras 10-15 min sin uso; apágala tú al terminar para no gastar.

## Cartoon pro en la nube
`cloud_pack.py <slug> --etapa frames` y `cloud_box.sh … --modo frames`, igual que los demás. Diferencias:
- La caja instala OpenCV y baja la biblioteca (141 MB + texturas) la primera vez; queda en `/workspace/cache/`.
- `studio.py render` reparte los planos entre **todas** las GPU de la caja. Los tiempos y créditos medidos, con varias L40S y con
  una sola, están en [cartoon-pro.md](cartoon-pro.md), «Tiempo y costo».
- La película se monta en la caja: el `.tar` trae `<slug>_final.mp4`, `subs.srt`, el sello y un cuadro por plano. Por eso
  `audio` tiene que estar hecho **antes** de empaquetar.
- Si extraes el paquete a mano, hazlo dentro de la carpeta del trabajo: trae `skill/` y `shorts/` en la raíz.
- **Para corregir unos planos**, empaqueta de nuevo y repite la misma orden en la misma caja (la carpeta del trabajo sigue en
  `/workspace/nube/`). La caja reutiliza los cuadros sellados, dibuja solo lo que cambió (`render --cambiados`) y vuelve a montar.
- Si el montaje falla, la caja termina con código 6 y no borra los cuadros: repite la orden y sigue desde ahí.
- El `.tar` con la película no puede pasar de 440 MB (límite de la subida). Si pasa, la caja lo dice y te da la ruta para bajarlo por ssh.

## Finales: el mismo camino que en local
Un final renderizado en la nube **no** se hace con un script propio de caja (esos finales se saltaban `revisar`, el
critic y el sello «Render vigente», y `final` no podía darlos por buenos). El camino es siempre el mismo:

1. Antes de empaquetar: `revisar` (critic `--auto`), `auditar`, `aprobar` y `audio` en verde, igual que en local.
2. `cloud_pack.py <slug> --etapa frames` → caja → `cloud_box.sh ... --modo frames`. La caja ejecuta `studio.py render`, que
   exige los gates y la aprobación y deja `frames/render.json`; si no hay sello válido, `cloud_box.sh` termina con código 4
   y no sube nada.
3. `python3 pipeline/studio.py recibir <slug> <slug>_frames.tar --final` → `armar` → `qa` → `final` (finish_gate).
4. Si cambias algo y vuelves a pasar `revisar`, hay que renderizar todos los planos otra vez, también en la nube.

`--prueba` y `--force` sirven para pruebas, pero dejan los planos marcados como forzados: `recibir` y `final` los rechazan.

## Stills, clay y frames con un solo comando

`pipeline/cloud_box.sh` corre en la caja con tres modos y deja un `.tar` por modo:

| Modo | Qué hace | Salida | Medido (L40S, demo low-poly de 18 planos) |
|---|---|---|---|
| `--modo stills` | una foto por plano (storyboard) | `<slug>_stills.tar` | 30 s |
| `--modo clay` | cuadros en arcilla + `clay.mp4` | `<slug>_clay.tar` | 56 s, 648 cuadros |
| `--modo frames` (por defecto) | cuadros finales | `<slug>_frames.tar` | 8 s para 3 planos |

Antes de lanzarlo, quítale los CRLF en la caja como en el paso 4 (`sed -i 's/\r$//' cloud_box.sh`).

Ejemplo: `bash cloud_box.sh '<url paquete>' <slug> '<url PUT resultado|->' all --modo clay --md5 <md5 del paquete>`.
- `--md5` guarda el paquete en `/workspace/cache/packs/` y la segunda corrida no lo baja otra vez. Blender y las
  descargas de assets-3d (`ASSETS_3D_CACHE`) también quedan en `/workspace/cache` y `/workspace/blender`.
- Hasta 4 cajas a la vez: cada una con su lista de planos (`1,2,3` / `4,5,6`). Cada trabajo usa su carpeta
  `nube/<slug>-<modo>-<planos>`. Junta los `.tar` en `shorts/<slug>/` y sigue (`clay --solo-ensamblar`, `armar`).
- `--prueba` (solo pruebas) pasa `--sin-aprobacion --force`: esos cuadros no sirven para un final.
- Cada corrida escribe `tiempos_<modo>.json` dentro del `.tar`.
- Lanza el script desde el propio paquete: `tar xf paquete.tar skill/pipeline/cloud_box.sh` en la caja; no hace falta
  pegarlo en base64. Quítale los CRLF como en el paso 4: `sed -i 's/\r$//' skill/pipeline/cloud_box.sh`.
- Subir el resultado: `media_upload` da una URL de un solo uso por archivo; copia la URL EXACTA en el `curl -X PUT`
  (un carácter mal da 403).

Vuelta completa y costo de la prueba del 19-dic: empaquetar (30 s), subir (1 min), caja, `stop`. La demo entera
(clay + stills + 3 planos finales, 5 min de caja) costó 5,6 créditos. Apaga siempre la caja: `gpu_rental_stop`.

## Ejemplo real: low-poly PSX largo (43 planos, perfil `largo`)
Comandos en orden:

```
S=pipeline/studio.py ; cd <tu carpeta de trabajo>
# 0. Una vez por máquina: los personajes con cara de foto (carpeta con 6 expresiones + mascara.png) y la base MakeHuman
python3 $S character registrar <carpeta_personaje>        # repetir por personaje: protagonista, amigo, medico, mujer, anciano
python3 $S character asignar mi-psx-largo prota=protagonista amigo=amigo medico=medico piloto1=anciano piloto2=anciano familia=mujer
python3 setup/descargar_psx.py --makehuman                # base.obj (CC0) para los cuerpos
# 1. Guion y audio (con "calco" en meta.json si sigues un video de referencia: lint no pide la apertura «¿Qué pasa si…?»)
python3 $S lint mi-psx-largo ; python3 $S audio mi-psx-largo
# 2. Stills en la nube (Cycles/OptiX; los props de Poly Haven que usa la escena viajan en el paquete, ≤ 256 px)
python3 pipeline/cloud_pack.py mi-psx-largo --etapa stills        # ≈ 199 MB
#    media_upload (paquete + hueco resultado), curl PUT (octet-stream), media_confirm, gpu_rent L40S, gpu_rental_exec:
sed -i 's/\r$//' cloud_box.sh   # en la caja: quita los CRLF (paso 4); si no hay, no cambia nada
bash cloud_box.sh @url_pack.txt mi-psx-largo @url_put.txt all --modo stills      # 43 planos en 420 s
python3 $S recibir mi-psx-largo mi-psx-largo_stills.tar --modo stills
# 3. Gates
python3 $S revisar mi-psx-largo                       # stills_check + critic --auto (cada plano ≥ 7)
python3 $S aprobar mi-psx-largo
# 4. Render final sellado y entrega ×6 (1620x2880)
python3 pipeline/cloud_pack.py mi-psx-largo --etapa frames
bash cloud_box.sh @url_pack.txt mi-psx-largo @url_put.txt all --modo frames       # sale con código 4 si no hay sello
python3 $S recibir mi-psx-largo mi-psx-largo_frames.tar --final               # armar → qa → final (finish_gate)
```

Coste medido de la parte de stills: 14,2 cr (4 planos de prueba 3,34 cr + 43 planos 10,86 cr; 71 cr/h por segundo).
Problemas conocidos, ya resueltos en el skill: Cycles en vez de EEVEE para PSX en la caja, props sin texturas en la caja
(cajas de colores), base MakeHuman y personajes que no viajaban, `PUT` con `octet-stream` (403), y los gates que medían ×4 en
un perfil ×6.

## Traer el resultado de la caja: límite de 413
La URL presignada de `media_upload` rechaza cuerpos de unos 0,8 GB o más con HTTP 413. Un tar de 3,9 GB no sube de una vez. Receta que funcionó: en la caja `split -b 500000000 resultado.tar part`, un slot de `media_upload` por parte, PUT en paralelo con `-H 'Content-Type: application/octet-stream' -H 'If-None-Match: *'`, `media_confirm`, bajar cada parte de cloudfront y unirlas con `cat part* > full.tar`; comprobar el sha256 contra el de la caja antes de `recibir`.
Si faltan cuadros, `recibir` falla con la lista exacta; re-renderiza solo esos con `cloud_box.sh ... --modo frames --cuadros N,M`.

## Documental 3D horizontal (25 planos, perfil `muestra`)
Mismo camino oficial que cualquier short, con estas diferencias del `3d-documental`: duración 120–180 s (`"perfil": "muestra"` en
`meta.json`), escenas con Cycles/OptiX desde `blender/escenas_doc.py` (`render_motor` en `render_doc.py`), gráficos con datos
reales (`"datos_reales": "datos_reales.json"`), 1920×1080, y sin clay (`aprobar --sin-clay`). Los planos de gráfico y de archivo
se pueden renderizar en local (Pillow/ffmpeg); solo las escenas 3D necesitan la caja.
```
S=pipeline/studio.py ; P=mi-documental
python3 $S new $P --formato 3d-documental          # y en meta.json: "perfil":"muestra", "datos_reales":"datos_reales.json", "datos_sinteticos":false
python3 $S lint $P ; python3 $S voz $P ; python3 $S cortar $P ; python3 $S shot_plan $P     # plan_check
# Stills: en la caja (escenas) y en local (gráficos y archivo)
python3 pipeline/cloud_pack.py $P --etapa stills                                           # incluye GLB de humanos, props de Poly Haven (≤ 1024 px) y clips de archivo/
sed -i 's/\r$//' cloud_box.sh   # en la caja: quita los CRLF (paso 4); si no hay, no cambia nada
bash cloud_box.sh @url_pack.txt $P - all --modo stills                                     # PUT=- : subir el .tar con curl PUT + octet-stream
python3 $S recibir $P ${P}_stills.tar --modo stills
python3 $S revisar $P                                                                      # stills_check + critic --auto
python3 $S auditar $P --etapa stills --revisor ; python3 $S auditar $P --etapa stills --gate   # bajo la barra siempre FALLA; rehacer o decisión humana con motivo (nunca --force)
python3 $S storyboard $P ; python3 $S aprobar $P --sin-clay
python3 $S audio $P                                                                        # mix a −15 LUFS
# Frames: gráficos y archivo en local, escenas 3D en caja (≤ 2 cajas)
nice -n 10 python3 $S render $P --shots <ids de gráfico y archivo>
python3 pipeline/cloud_pack.py $P --etapa frames
bash cloud_box.sh @url_pack.txt $P - <ids 3D> --modo frames                                # el sello frames/render.json lo escribe studio.py render en la caja
python3 $S recibir $P ${P}_frames.tar --final                                              # fusiona sellos → armar → qa → final (finish_gate)
```
Nota: si un plano 3D tarda más de lo previsto, mide un cuadro antes (`CYCLES_DEVICE OPTIX GPU` en el log; sin él, EEVEE en CPU).

## Informacional con corte
| Etapa | Medido en L40S | Notas |
|---|---|---|
| stills 1080x1920 (14 planos) | ≈ 90 s, ≈ 6 s/plano | Cycles; exporta `CORTE_DENOISER=OPENIMAGEDENOISE` (OptiX no crea el denoiser en la caja) |
| GLB de humanos | viajan en el paquete desde `shorts/<slug>/humanos/` (gitignored a propósito) | |
| PUT del resultado | usa `application/octet-stream` + `If-None-Match: *`; reintenta si da 5xx | |
Si varias sesiones comparten `/workspace/nube`: usa tus propios nombres de archivo y nunca `pkill -f` con el nombre del script en tu propia línea de comandos (usa `[b]uild_shots.py`).
