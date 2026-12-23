#!/usr/bin/env bash
# Corre DENTRO de la caja GPU (Linux + NVIDIA). Baja el paquete de cloud_pack_miniatura.py, instala Blender
# (mirror) y renderiza las etapas de cada miniatura con Cycles (OptiX/CUDA). Sube un .tar con las escenas.
# Uso: bash cloud_miniatura.sh <url_del_tar> <url_PUT_resultado|-> <trabajo> [<trabajo>...]
#   trabajo = <carpeta>:<etapa>[:<escala>]  p. ej. m01:arcilla m01:color m03:color
set -euo pipefail
URL="$1"; PUT="$2"; shift 2
W=/workspace; BV=5.2.6; BD=$W/blender/blender-$BV-linux-x64; J=$W/nube/miniatura-$(date +%s)
mkdir -p "$J" "$W/blender"; cd "$J"
if ! command -v xz >/dev/null; then
  (apt-get install -y -qq xz-utils libxi6 libxxf86vm1 libxfixes3 libxrender1 libgl1 libegl1 libxkbcommon0 libsm6 libice6 \
   || (apt-get update -qq && apt-get install -y -qq xz-utils libxi6 libxxf86vm1 libxfixes3 libxrender1 libgl1 libegl1 libxkbcommon0 libsm6 libice6)) >/dev/null 2>&1
fi
if [ ! -x "$BD/blender" ]; then
  curl -sSfL -o "$W/blender/b.tar.xz" "https://mirrors.ocf.berkeley.edu/blender/release/Blender5.2/blender-$BV-linux-x64.tar.xz"
  tar xf "$W/blender/b.tar.xz" -C "$W/blender" && rm -f "$W/blender/b.tar.xz"
fi
curl -sSfL -o pack.tar "$URL"; tar xf pack.tar && rm -f pack.tar
export W24_BASE="$J/base.obj"
cat > gpu.py <<'PY'
import bpy
p = bpy.context.preferences.addons["cycles"].preferences
for t in ("OPTIX", "CUDA"):
    try:
        p.compute_device_type = t
        p.get_devices()
        if any(d.type == t for d in p.devices):
            for d in p.devices:
                d.use = d.type == t
            break
    except Exception:
        pass
bpy.context.scene.cycles.device = "GPU"
print("GPU", p.compute_device_type, [d.name for d in p.devices if d.use])
PY
t0=$(date +%s); echo '{}' > tiempos.json
for JOB in "$@"; do
  IFS=: read -r DIR ETAPA ESC <<< "$JOB"; ESC="${ESC:-1.0}"
  OUT="out/$DIR-$ETAPA"; mkdir -p "$OUT"; s=$(date +%s)
  "$BD/blender" -b --factory-startup --python-exit-code 1 -P gpu.py -P skill/blender/kit_thumb.py -- \
    --plan "skill/ejemplos/miniatura-calco/$DIR/thumb_plan.json" --out "$OUT" --etapa "$ETAPA" --escala "$ESC" 2>&1 \
    | grep -E "GPU|THUMB_OK|Error|Traceback|rror" || true
  echo "JOB $JOB $(( $(date +%s)-s )) s"
done
echo "TOTAL $(( $(date +%s)-t0 )) s"
tar cf resultado.tar out
if [ "$PUT" != "-" ]; then curl -sSf -X PUT -H "Content-Type: application/x-tar" -H "If-None-Match: *" --data-binary @resultado.tar "$PUT" && echo "PUT 200"; fi
echo "FIN_OK $J"
