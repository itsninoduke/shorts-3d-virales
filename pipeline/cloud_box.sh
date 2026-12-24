#!/usr/bin/env bash
# Corre DENTRO de la máquina con GPU (Linux + NVIDIA). Baja el paquete de cloud_pack.py, hace una de tres
# tareas con Blender (Cycles por OptiX si el formato es Cycles) y sube el resultado en un .tar.
# Uso: bash cloud_box.sh <url_del_tar> <slug> <url_PUT_resultado|-> [planos=all] [opciones]
#   (url_del_tar y url_PUT también valen como @archivo: el archivo trae la URL; evita errores al copiar 1.100 caracteres)
#   --modo stills|clay|frames   stills = fotos de cada plano (storyboard); clay = cuadros en arcilla;
#                               frames = cuadros finales (por defecto)
#   --motor cycles|eevee        fuerza el motor (por defecto el de render_plan.json)
#   --estimar                   mide un plano y no renderiza más
#   --md5 <hash>                caché: guarda el paquete en /workspace/cache/packs/<hash>.tar y lo reutiliza
#   --cuadros 1081,1212         frames: re-renderiza SOLO esos cuadros (los que `studio.py recibir` dijo que faltan; usa --shots con sus planos)
#   --prueba                    pasa --sin-aprobacion --force a frames (banco de pruebas; los calcos no lo usan)
# Varias máquinas a la vez (máx. 4): cada una con su lista de planos (1,2,3 / 4,5,6); /workspace es compartido,
# por eso cada trabajo usa su propia carpeta nube/<slug>-<modo>-<planos>.
# Deja todo en /workspace/nube/ (persiste entre máquinas), tiempos en tiempos.json y el log en render.log.
# FINALES (W53): el modo frames corre `studio.py render` (gates + aprobación + sello). En tu Mac, `studio.py recibir
# <slug> <slug>_frames.tar` comprueba el sello y sigue por audio → armar → qa → final (el mismo finish_gate que el render
# local). Nunca renderices un final con un script propio de caja: no deja sello y `final` no pasa.
# Salida: <slug>_<modo>.tar (frames: <slug>_frames.tar). Caché persistente en /workspace/cache (Blender, packs,
# assets-3d vía ASSETS_3D_CACHE).
set -euo pipefail
# Por ssh, el `python3` del PATH puede ser uno sin pip (la caja trae el bueno en /opt/venv). Se elige aquí, antes de instalar nada.
if ! python3 -m pip --version >/dev/null 2>&1 && /opt/venv/bin/python3 -m pip --version >/dev/null 2>&1; then
  export PATH="/opt/venv/bin:$PATH"
fi

# PUT del resultado a la URL prefirmada. La URL de media_upload va firmada con un Content-Type: unas cajas la recibieron
# firmada como application/x-tar y otras como application/octet-stream, y con el tipo equivocado el PUT da 403.
# Prueba primero CLOUD_PUT_CT (por defecto application/x-tar); si da 403, prueba una vez con el otro tipo. Un 403 por
# firma no gasta el hueco (If-None-Match solo cuenta cuando se escribe). Cualquier código que no sea 2xx al final
# termina con error (exit 3): nunca FIN_OK.
subir_resultado() {
  local archivo="$1" url="$2" codigo ct otro
  ct="${CLOUD_PUT_CT:-application/x-tar}"
  if [[ "$ct" == "application/x-tar" ]]; then otro="application/octet-stream"; else otro="application/x-tar"; fi
  codigo=$(curl -sS -o /dev/null -w "%{http_code}" -X PUT -H "Content-Type: $ct" -H "If-None-Match: *" --upload-file "$archivo" "$url") || codigo=000
  if [[ "$codigo" == "403" ]]; then
    echo "PUT 403 con $ct; pruebo $otro"
    codigo=$(curl -sS -o /dev/null -w "%{http_code}" -X PUT -H "Content-Type: $otro" -H "If-None-Match: *" --upload-file "$archivo" "$url") || codigo=000
  fi
  echo "PUT $codigo"
  if [[ ! "$codigo" =~ ^2[0-9][0-9]$ ]]; then
    echo "ERROR: la subida del resultado falló (PUT $codigo). Revisa que la URL de subida esté completa y sin caducar (pídela otra vez con media_upload); el archivo sigue en $PWD/$archivo" >&2
    exit 3
  fi
}
URL="$1"; SLUG="$2"; PUT="$3"; PLANOS="${4:-all}"
shift 3
# Las URLs prefirmadas miden ~1.100 caracteres: pega cada una en un archivo y pasa @archivo en vez de la URL.
[[ "$URL" != @* ]] || URL="$(tr -d '\r\n ' < "${URL#@}")"
PUTS=()   # W60: @archivo puede traer varias URLs (una por línea): una por parte de <= 400 MB
if [[ "$PUT" == @* ]]; then
  while IFS= read -r _l || [[ -n "$_l" ]]; do _l="$(printf '%s' "$_l" | tr -d '\r ')"; [[ -z "$_l" ]] || PUTS+=("$_l"); done < "${PUT#@}"
  PUT="${PUTS[0]:--}"
else
  PUTS=("$PUT")
fi
if [[ "${1:-}" != --* && $# -gt 0 ]]; then shift; else PLANOS=all; fi
CUADROS=""; MOTOR=""; ESTIMAR=0; MODO=frames; MD5=""; PRUEBA=0
while [[ $# -gt 0 ]]; do
  case "$1" in
    --cuadros) CUADROS="${2:?Faltan los cuadros}"; shift 2 ;;
    --motor) MOTOR="${2:?Falta el motor}"; shift 2 ;;
    --modo) MODO="${2:?Falta el modo}"; shift 2 ;;
    --md5) MD5="${2:?Falta el hash}"; shift 2 ;;
    --estimar) ESTIMAR=1; shift ;;
    --prueba) PRUEBA=1; shift ;;
    *) echo "Opción desconocida" >&2; exit 1 ;;
  esac
done
[[ "$SLUG" =~ ^[a-zA-Z0-9][a-zA-Z0-9_-]*$ ]] || { echo "Slug inválido" >&2; exit 1; }
[[ -z "$MOTOR" || "$MOTOR" == cycles || "$MOTOR" == eevee ]] || exit 1
[[ "$MODO" == stills || "$MODO" == clay || "$MODO" == frames ]] || { echo "Modo inválido (stills, clay o frames)" >&2; exit 1; }
[[ -z "$MD5" || "$MD5" =~ ^[a-f0-9]{32}$ ]] || { echo "md5 inválido" >&2; exit 1; }
W=/workspace; J=$W/nube/$SLUG-$MODO-${PLANOS//,/_}; BV=5.2.6; BD=$W/blender/blender-$BV-linux-x64
mkdir -p "$J" "$W/blender" "$W/cache/packs" "$W/cache/assets-3d"; export ASSETS_3D_CACHE="$W/cache/assets-3d"; cd "$J"
if ! command -v xz >/dev/null || ! command -v ffmpeg >/dev/null; then
  (apt-get install -y -qq xz-utils ffmpeg libxi6 libxxf86vm1 libxfixes3 libxrender1 libgl1 libegl1 libxkbcommon0 libsm6 libice6 \
   || (apt-get update -qq && apt-get install -y -qq xz-utils ffmpeg libxi6 libxxf86vm1 libxfixes3 libxrender1 libgl1 libegl1 libxkbcommon0 libsm6 libice6)) >/dev/null 2>&1
fi
if [ ! -x "$BD/blender" ]; then  # download.blender.org da 403 desde estas máquinas: mirror
  curl -sSfL -o "$W/blender/b.tar.xz" "https://mirrors.ocf.berkeley.edu/blender/release/Blender5.2/blender-$BV-linux-x64.tar.xz"
  tar xf "$W/blender/b.tar.xz" -C "$W/blender" && rm -f "$W/blender/b.tar.xz"
fi
if [[ -n "$MD5" && -f "$W/cache/packs/$MD5.tar" ]]; then
  echo "PACK_CACHE_HIT $MD5"; cp "$W/cache/packs/$MD5.tar" pack.tar
else
  curl -sSfL -o pack.tar "$URL"
  [[ -z "$MD5" ]] || { [[ "$(md5sum pack.tar | cut -d' ' -f1)" == "$MD5" ]] || { echo "md5 del paquete no coincide" >&2; exit 1; }; cp pack.tar "$W/cache/packs/$MD5.tar"; }
fi
# Cartoon pro: los cuadros de la corrida anterior de este short se quedan en el disco de la caja; solo se dibuja lo que cambió.
[[ ! -f "shorts/$SLUG/frames/planos.json" ]] || { rm -rf cuadros_previos; mv "shorts/$SLUG/frames" cuadros_previos; }
rm -rf skill shorts polyhaven && tar xf pack.tar && rm -f pack.tar
[[ -d skill/recursos/assets-3d/cache ]] && export ASSETS_3D_CACHE="$PWD/skill/recursos/assets-3d/cache"  # el paquete trae sus texturas

# Props de Poly Haven que viajan en el paquete (cloud_pack.py los baja de tu caché): sin esto la escena dibuja cajas
[[ ! -d polyhaven ]] || export POLYHAVEN_CACHE="$PWD/polyhaven"
# W21: assets con licencia que pide el short (lista de ids del catálogo), una vez; la caché persiste entre máquinas
if [[ -f "shorts/$SLUG/assets_ids.txt" ]]; then
  while read -r AID; do
    AID="${AID%$'\r'}"   # la lista escrita en Windows trae \r
    [[ -z "$AID" ]] || python3 skill/setup/descargar_assets.py --id "$AID" --cache "$ASSETS_3D_CACHE" --max-mb 400 || echo "ASSET_FALLA $AID"
  done < "shorts/$SLUG/assets_ids.txt"
fi
# W60: el 3d-animado dibuja humanos con la malla base MakeHuman (CC0); si el paquete no la trae, se baja aquí (idempotente)
if [[ -f render_plan.json ]] && grep -q '"formato": "3d-animado"' render_plan.json && [[ ! -f skill/recursos/assets-3d/cache/makehuman/base.obj ]]; then
  python3 skill/setup/descargar_miniatura.py humano || echo "AVISO: no se pudo bajar la malla humana base"
fi
# Cartoon pro: biblioteca propia (una vez, queda en /workspace/cache) y las librerías del acabado.
PRO=0
if [[ -f render_plan.json ]] && grep -q '"perfil": "pro"' render_plan.json; then
  PRO=1
  if ! python3 -c "import cv2, numpy, PIL" 2>/dev/null; then
    python3 -m pip --version >/dev/null 2>&1 || { echo "ERROR: faltan cv2, numpy o PIL y python3 no tiene pip en esta caja. Instálalo (apt-get install -y python3-pip) y vuelve a lanzar" >&2; exit 5; }
    python3 -m pip install -q --break-system-packages opencv-python-headless numpy pillow >/dev/null 2>&1 \
      || python3 -m pip install -q opencv-python-headless numpy pillow
  fi
  export CARTOON_PRO_LIB=/workspace/cache/cartoon-pro CARTOON_CC0=/workspace/cache/cartoon-cc0-pro CARTOON_FUENTES="$PWD/skill/recursos/fonts"
  python3 skill/setup/descargar_cartoon_pro.py --out "$CARTOON_PRO_LIB" --cc0 "$CARTOON_CC0" || { echo "ERROR: falta la biblioteca del cartoon pro" >&2; exit 6; }
fi
# W60: el cartoon dibuja autos (Kenney Car Kit), árboles y cielos CC0 que no viajan en el paquete (sin ellos: «Falta el auto police»).
# Se bajan una vez a /workspace/cache/cartoon-cc0 (persiste entre cajas) y W22_CC0 apunta ahí.
if [[ "$PRO" == 0 ]] && { [[ -f render_plan.json ]] && grep -q '"formato": "cartoon"' render_plan.json || grep -q '"formato": "cartoon"' "shorts/$SLUG/meta.json" 2>/dev/null; }; then
  if [[ ! -d /workspace/cache/cartoon-cc0/kenney-car-kit ]]; then
    ( cd skill && python3 setup/descargar_escena_cartoon.py --res 1k && mkdir -p /workspace/cache && rm -rf /workspace/cache/cartoon-cc0 \
      && mv recursos/cartoon-cc0 /workspace/cache/cartoon-cc0 ) || echo "AVISO: no se pudieron bajar los assets CC0 del cartoon"
  fi
  export W22_CC0="${W22_CC0:-/workspace/cache/cartoon-cc0}"
fi
# W60: en la caja L40S el denoiser OptiX no se crea ("Failed to create OptiX denoiser"); el 3d-animado usa OIDN (la imagen es la misma)
export W25_DENOISER="${W25_DENOISER:-OPENIMAGEDENOISE}"
# Premium de roblox: modelos, texturas y cielos CC0 reales (no viajan en el paquete; se bajan una vez a la caché).
if grep -q '"formato": "roblox-premium"' "shorts/$SLUG/meta.json" 2>/dev/null; then
  export ASSETS_3D_CACHE="$W/cache/assets-3d"
  python3 skill/setup/descargar_mundo.py || { echo "ERROR: no se pudieron bajar los assets del mundo" >&2; exit 6; }
fi
printf '{"blender_bin": "%s"}\n' "$BD/blender" > skill/pipeline/config.local.json
t0=$(date +%s)
if [[ -z "$MOTOR" && -f render_plan.json ]]; then
  MOTOR=$(python3 -c 'import json; print(json.load(open("render_plan.json")).get("motor") or "")')
fi
EXTRA=()
if [[ -n "$MOTOR" ]]; then EXTRA+=(--motor "$MOTOR"); fi
if [[ "$ESTIMAR" == 1 ]]; then
  [[ "$PLANOS" =~ ^[0-9]+$ ]] || { echo "Para estimar, elige un solo plano (1, por ejemplo)" >&2; exit 1; }
  python3 skill/pipeline/studio.py estimar "$SLUG" --shot "$PLANOS" "${EXTRA[@]}"
  echo "ESTIMACION_OK shorts/$SLUG/estimacion.json"
  exit 0
fi
SAL=(); NOMBRE="${SLUG}_${MODO}.tar"
case "$MODO" in
  stills) python3 skill/pipeline/studio.py stills "$SLUG" --shots "$PLANOS" "${EXTRA[@]}"; SAL=(stills)
          [[ ! -f shorts/$SLUG/camara.json ]] || SAL+=(camara.json) ;;
  clay)   python3 skill/pipeline/studio.py clay "$SLUG" --shots "$PLANOS"; SAL=(clay)
          [[ "$PRO" == 0 ]] || SAL=(clay/hojas)      # del borrador pro vuelven el video y las hojas, no los PNG
          [[ ! -f shorts/$SLUG/clay.mp4 ]] || SAL+=(clay.mp4) ;;
  frames) APR=(); [[ "$PRUEBA" == 0 ]] || APR=(--sin-aprobacion --force)
          # W60: el tar no conserva las marcas de tiempo al segundo: el sello .gates/plan_check.json puede quedar «más viejo» que
          # shots.json y el render lo rechaza («Gates sin pasar: plan_check»). El plan_check se repite aquí (es el mismo gate, sin saltarlo).
          python3 skill/pipeline/plan_check.py "shorts/$SLUG" >/dev/null || { echo "ERROR: plan_check no pasa en la caja" >&2; exit 5; }
          [[ -z "$CUADROS" ]] || EXTRA+=(--cuadros "$CUADROS")
          if [[ "$PRO" == 1 ]]; then
            [[ ! -d cuadros_previos ]] || { rm -rf "shorts/$SLUG/frames"; mv cuadros_previos "shorts/$SLUG/frames"; }
            [[ -n "$CUADROS" ]] || EXTRA+=(--cambiados)
          fi
          python3 skill/pipeline/studio.py render "$SLUG" --shots "$PLANOS" "${EXTRA[@]}" "${APR[@]}"
          SAL=(frames); NOMBRE="${SLUG}_frames.tar"
          if [[ "$PRO" == 1 ]]; then   # la película se monta aquí: vuelve el video, su sello y un cuadro por plano (no 10 GB de PNG)
            rm -f "shorts/$SLUG/${SLUG}_final.mp4"
            python3 skill/pipeline/studio.py armar "$SLUG" "${APR[@]:0:1}" || echo "AVISO: armar terminó con avisos; el control de calidad se repite en tu computadora"
            [[ -s "shorts/$SLUG/${SLUG}_final.mp4" ]] || { echo "ERROR: la película no se montó. Los cuadros siguen en $PWD/shorts/$SLUG/frames: vuelve a lanzar con --planos all y solo se dibuja lo que falta" >&2; exit 6; }
            mapfile -t FOTOS < <(cd "shorts/$SLUG" && find frames -maxdepth 1 -name 'frame_*.png' | sort)
            SAL=(frames/render.json frames/planos.json "${FOTOS[@]}" "${SLUG}_final.mp4" subs.srt)
          fi
          for _c in camara.json camara_poses.json carteles.json; do   # W60: poses de cámara (qa_camara); 3d-animado escribe camara_poses.json
            [[ ! -f shorts/$SLUG/$_c ]] || SAL+=("$_c")
          done
          # W53: el resultado solo vale si pasó por `studio.py render` (gates, aprobación y sello frames/render.json).
          # Sin sello, `studio.py recibir` y finish_gate lo rechazan: mejor fallar aquí que después de apagar la caja.
          python3 - "shorts/$SLUG/frames/render.json" "$PRUEBA" <<'PY' || { echo "ERROR: el render no dejó un sello válido (frames/render.json): no se sube. Usa studio.py render, no un script propio de caja" >&2; exit 4; }
import json, sys
try:
    shots = json.load(open(sys.argv[1], encoding="utf-8")).get("shots") or {}
except (OSError, ValueError):
    sys.exit(1)
if not shots or (sys.argv[2] == "0" and any(v.get("forzado") for v in shots.values())):
    sys.exit(1)
print("SELLO_OK", len(shots), "planos")
PY
          ;;
esac
SEG=$(( $(date +%s) - t0 ))
echo "RENDER_S $SEG"
N=$(find "shorts/$SLUG/${SAL[0]%%/*}" -name '*.png' | wc -l); echo "CUADROS $N"
printf '{"slug": "%s", "modo": "%s", "planos": "%s", "motor": "%s", "segundos": %s, "archivos": %s}\n' \
  "$SLUG" "$MODO" "$PLANOS" "${MOTOR:-plan}" "$SEG" "$N" > "shorts/$SLUG/tiempos_$MODO.json"
SAL+=("tiempos_$MODO.json")
tar cf "$NOMBRE" -C "shorts/$SLUG" "${SAL[@]}"
# W60: el hueco de media_upload da 413 con archivos grandes (443 MB sube, 576 MB no): los frames se parten en .tar de <= 400 MB
MAXMB="${CLOUD_PARTE_MB:-400}"
if [[ "$MODO" == frames && "$PRO" == 1 && "$PUT" != "-" && $(( $(stat -c %s "$NOMBRE") / 1048576 )) -gt 440 ]]; then
  echo "ERROR: $NOMBRE pesa más de 440 MB y la subida lo rechaza. Está en $PWD/$NOMBRE: bájalo por ssh o acorta la película" >&2
  exit 3
elif [[ "$MODO" == frames && "$PRO" == 0 && "$PUT" != "-" && $(( $(stat -c %s "$NOMBRE") / 1048576 )) -gt $MAXMB ]]; then
  mapfile -t PARTES < <(python3 skill/pipeline/partir_frames.py "shorts/$SLUG" "partes_$SLUG" --max-mb "$MAXMB")
  echo "PARTES ${#PARTES[@]} (<= $MAXMB MB c/u); URLs de subida dadas: ${#PUTS[@]}"
  if (( ${#PUTS[@]} < ${#PARTES[@]} )); then
    echo "ERROR: faltan URLs: el resultado son ${#PARTES[@]} partes y diste ${#PUTS[@]}. Pide ${#PARTES[@]} huecos con media_upload (una URL por línea en el @archivo); las partes siguen en $PWD/partes_$SLUG" >&2
    exit 3
  fi
  for i in "${!PARTES[@]}"; do subir_resultado "${PARTES[$i]}" "${PUTS[$i]}"; done
elif [ "$PUT" != "-" ]; then
  subir_resultado "$NOMBRE" "$PUT"
fi
echo FIN_OK
