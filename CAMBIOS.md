# Cambios del skill canal-faceless

Para saber qué versión tienes, pregúntale a Claude «¿Qué versión del skill canal-faceless tengo?» o mira la línea
"=== Skill canal-faceless X ===" que imprime el chequeo (las órdenes completas están en el paso 3 de abajo).

Si tienes un short renderizado y sin `final`, termínalo antes de actualizar. 1.2.1 cambia el kit de cartoon
(también pro), Roblox (también premium), documental 3D y 3D animado, y `final` te pediría renderizar esos planos otra
vez (horas de render o créditos de la nube). Low-poly (salvo el largo que sale de `calco`), informacional, «Resulta
que…» y micro no cambian. Si vienes de la 1.2.0, solo cambian cartoon (el pro no), Roblox (también premium) y ese
low-poly largo.

Para actualizar (tu `.env` y tu `pipeline/config.local.json` se quedan, porque no vienen en el zip):

1. Antes de bajar el zip nuevo, borra de Descargas los `canal-faceless-skill*.zip` y las carpetas canal-faceless
   (también «canal-faceless 2», «3»…). Si no, el nuevo se guarda como `canal-faceless-skill (1).zip` o como
   «canal-faceless 2» y puedes instalar el viejo sin ningún aviso.
2. Baja el zip nuevo y corre la orden de tu sistema:
   - Mac: `unzip -o "$(ls -t ~/Downloads/canal-faceless-skill*.zip | head -1)" -d ~/.claude/skills/`
     (si en Descargas ves la carpeta canal-faceless y no el zip, no corras esta orden: sigue el párrafo de Safari,
     después del paso 3)
   - Windows (CMD): `tar -xf "%USERPROFILE%\Downloads\canal-faceless-skill.zip" -C "%USERPROFILE%\.claude\skills"`
   - Windows (PowerShell): `tar -xf "$HOME\Downloads\canal-faceless-skill.zip" -C "$HOME\.claude\skills"`

   El `-o` reemplaza sin preguntar. No sirve el doble clic: descomprime en Descargas y no toca `~/.claude/skills`.
3. Comprueba la versión:
   - Mac: `python3 ~/.claude/skills/canal-faceless/setup/check.py`
   - Windows (CMD): `py -3.13 "%USERPROFILE%\.claude\skills\canal-faceless\setup\check.py"`
   - Windows (PowerShell): `py -3.13 "$HOME\.claude\skills\canal-faceless\setup\check.py"`

   Si nunca instalaste el 3.13 aparte, usa `py` en lugar de `py -3.13`. `py` a secas abre tu Python más nuevo: si
   tienes dos, puede salir FALTA en paquetes que sí tienes en el 3.13.

   La línea `=== Skill canal-faceless X ===` tiene que decir la versión nueva. Si sale "can't open file", la ruta
   está mal escrita: no es la versión. Si el chequeo corre y la línea no aparece, sigues con una versión anterior a la
   1.2.0.

En Mac (Safari): los zips se abren solos. Si en Descargas ves la carpeta canal-faceless y no el zip, mira primero que
no haya también una «canal-faceless 2» (o «3»). Si la hay, la vieja seguía ahí: borra todas las carpetas
canal-faceless de Descargas y vuelve a bajar el zip. Con una sola carpeta, cópiala encima con
`ditto ~/Downloads/canal-faceless ~/.claude/skills/canal-faceless` (tu `.env` y tu `config.local.json` se quedan).
Después comprueba la versión como en el paso 3.
Para la próxima, en Safari › Configuración (en España, Ajustes) › General desmarca «Abrir archivos “seguros”
después de descargarlos» (en España, «…al descargarlos»).

En Windows, si en Descargas ves una carpeta canal-faceless en vez del zip, borra esa carpeta y usa la orden tar del paso 2
(si ya no tienes el zip, vuelve a bajarlo).

## 1.2.1 (24-dic-2026)
- Ojo: cambia el kit de cartoon (el pro no), el de Roblox (también premium) y el low-poly largo que sale de `calco`. Si
  tienes un short de esos renderizado y sin `final`, termínalo antes de actualizar; si no, `final` te pedirá renderizar
  esos planos otra vez.
- Si ya creaste un short de Roblox normal (el premium no) y aún no tiene `final`, copia encima el `escenas.py` nuevo de
  `ejemplos/roblox-demo/`, aunque ya lo hayas renderizado: con el kit nuevo, el anterior coloca mal a quien se tumba. Tu
  `plan.json` sirve tal cual. Si le habías añadido escenas tuyas a `escenas.py`, guárdalas antes. Después repite
  `stills` y `revisar`: las fotos aprobadas con el anterior no caducan solas.
- Mac: el ffmpeg de `brew install ffmpeg` no sabe quemar subtítulos, y low-poly (también premium), 3D animado,
  informacional con corte, micro-historia y micro-drama se caían al montar. Ahora el chequeo lo detecta y te pide
  `brew install ffmpeg-full`, que se instala al lado; la skill lo encuentra sola.
- Roblox: el ejemplo que trae `new` es otro, «El router está enfermo» (116 palabras, 40 planos), y su `escenas.py`
  dibuja cada plano leyendo `plan.json`: para empezar basta con cambiar el plan. Los cortes van por palabras del guion y
  `shot_plan` los cuadra con tu voz. El video puede durar desde 35 s (antes, 45).
- Roblox: `tumbarse` deja al personaje boca arriba con la cabeza en la almohada, `brazos_arriba` sube los brazos y las
  caras `dormido` y `estornudo` se ven bien. Nuevos: `router` reconocible, `fuego` y la pose `abrazar`; `saltar` puede
  caer en otro punto, y `correr` va hacia donde mira el personaje y puede llevar algo en las manos.
- Roblox: al `armar`, los gritos vuelven a salir en rojo y sin comillas, y las siglas (TV, PC, USB) no cuentan como
  gritos. Si la voz escribe «99» en vez de «noventa y nueve», el acabado avisa en lugar de fallar; si la voz es de otro
  guion, falla.
- Cartoon: ejemplo nuevo, «Fue un oso». `flecha_bombillas` y `contador` admiten tu texto (sin él ponen «MIRA AQUÍ» y
  «DÍAS SEGUIDOS»), el poste de `cartel` queda detrás del texto y la gorra tiene la visera roja.
- Miniaturas: objetos nuevos, `celular` y `paquete`. El `maletin` lleva billetes; para otra cosa, dilo en la frase («un
  maletín vacío») o pon `contenido`: `pistolas` o `vacio`. El ejemplo es nuevo.
- Micro-historia 3D: plantilla y ejemplo nuevos. El banco de ideas estrena la primera de cada lista.
- Micro-historia y micro-drama: `qa` y `final` necesitan `mediapipe`, y ninguna guía lo decía. Ahora sale en el chequeo y
  te avisa antes de gastar créditos; el modelo de caras se baja solo. `lint_es.py --formato micro-historia` ya lee los
  planos del guion.
- 3D animado: `finish_3danim.py` aplica el mismo acabado a todos los planos; lo que quieras cambiar en uno se lo pasas
  con `--perfil`.
- Nube: la lista de enlaces de `cloud_box.sh` ya se puede escribir en Windows.
- Se retira `recursos/referencia-50-outliers.md`: ningún comando lo usaba y tenía rangos equivocados. Las bandas que
  aplican los controles no cambian.
- Windows: las órdenes que te da la skill (el chequeo, «no encuentro Blender», «EQUIPO LISTO», el LEEME del cartoon
  pro y `descargar_cartoon_pro.py --comprobar`) llevan la ruta completa y se copian enteras en CMD y en PowerShell; la
  nota de PowerShell va aparte.
- Mac: un Blender viejo ya no le gana al 5.2; si solo tienes uno viejo, el chequeo te dice cuál. Los avisos de
  `blender_bin` y del fondo de parkour dan rutas de Mac.
- Nube: el paquete de shorts lleva los `.sh` con LF y las guías quitan los CRLF de `cloud_box.sh` antes de lanzarlo (un
  clon de git en Windows los deja y la caja se cae). El aviso de props de Poly Haven solo sale en el calco PSX largo y
  trae la orden real para bajarlos.
- `estimar` con el perfil pro da lo medido (un short de 57,4 s: 153 créditos con la caja entera), y `estimar` y
  `consumo` escriben los decimales con coma.
- Actualizar: pasos para cuando Safari abre el zip solo (con el nombre del menú en los dos españoles) y para cuando en
  Windows queda una carpeta en vez del zip.
- Si actualizas encima de la carpeta que ya tenías, quedan algunos archivos que el zip ya no trae: no estorban.

## 1.2.0 (24-dic-2026)
- Ojo: cambia el kit de cartoon (también pro), documental 3D y 3D animado. Si tienes un short de esos renderizado
  y sin `final`, termínalo antes de actualizar; si no, `final` te pedirá renderizar esos planos otra vez. Lo mismo
  con el calco Roblox (el que lleva `roblox_pro`).
- Windows: ya se queman los subtítulos (rutas con `C:`), los pasos no se caen al imprimir acentos o símbolos, las
  tildes salen bien, «Resulta que…» encuentra Blender y el equipo no se duerme durante un render.
- Rutas con espacios y apóstrofos en Mac y Windows.
- Windows: los paquetes 3D con subcarpetas ya se instalan, y los pasos ven los paquetes de Python instalados en tu
  carpeta de usuario (Microsoft Store o `pip --user`).
- Chequeo más claro: versión arriba, Python 3.10-3.13, Blender ausente en AVISO, paquetes 3D opcionales con su peso
  y aviso si quedó la carpeta vieja del skill.
- El revisor encuentra Claude Code también desde la app de escritorio.
- «Resulta que…» trae el fondo de parkour en el zip.
- `publicar` añade los créditos CC BY, recuerda decidir la audiencia y avisa de Short solo si pasa de 3 minutos.
- Reglas nuevas: sin logos ni personajes de terceros en las tarjetas; aviso de marca en Roblox.

## Antes de 1.2.0
- Entre el 18 y el 23-dic salieron varios zips, todos como 1.1.0, con formatos distintos (informacional con corte el
  21-dic; cartoon pro, «Resulta que…» y premium el 23-dic). Si no sabes cuál tienes, actualiza a la última.
