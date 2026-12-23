#!/usr/bin/env bash
# Corre en la caja L40S (Linux + NVIDIA): stills (Cycles tier stills, 432x768) o clay (EEVEE 540x960) del cartoon W22,
# llamando directo a build_shots.py (sin gates de studio.py). Uso: bash cloud_toon.sh <url_tar> <slug> <stills|clay> [planos|all] [PUT|-]
set -euo pipefail
URL="$1"; SLUG="$2"; MODO="$3"; PLANOS="${4:-all}"; PUT="${5:--}"
W=/workspace; BV=5.2.6; BD=$W/blender/blender-$BV-linux-x64; J=$W/nube/$SLUG-$MODO; mkdir -p "$J" "$W/blender"; cd "$J"
if ! command -v xz >/dev/null || ! command -v ffmpeg >/dev/null; then
  (apt-get install -y -qq xz-utils ffmpeg libxi6 libxxf86vm1 libxfixes3 libxrender1 libgl1 libegl1 libxkbcommon0 libsm6 libice6 \
   || (apt-get update -qq && apt-get install -y -qq xz-utils ffmpeg libxi6 libxxf86vm1 libxfixes3 libxrender1 libgl1 libegl1 libxkbcommon0 libsm6 libice6)) >/dev/null 2>&1
fi
if [ ! -x "$BD/blender" ]; then
  curl -sSfL -o "$W/blender/b.tar.xz" "https://mirrors.ocf.berkeley.edu/blender/release/Blender5.2/blender-$BV-linux-x64.tar.xz"
  tar xf "$W/blender/b.tar.xz" -C "$W/blender" && rm -f "$W/blender/b.tar.xz"
fi
rm -rf skill shorts && curl -sSfL -o pack.tar "$URL" && tar xf pack.tar && rm -f pack.tar
# W22 v1: assets CC0 reales (Poly Haven + Kenney) cacheados en /workspace/cache/cartoon-cc0 (persisten entre cajas)
export W22_CC0="$W/cache/cartoon-cc0"; mkdir -p "$W22_CC0"
python3 skill/setup/descargar_escena_cartoon.py --out "$W22_CC0" 2>&1 | grep -E "FALLA" | head -5 || true
pip install -q pillow numpy >/dev/null 2>&1 || true
SHORT="$PWD/shorts/$SLUG"; B="$PWD/skill/blender"; export PYTHONPATH="$PWD/skill/pipeline:$PWD/skill"
python3 - <<PY > ids.txt
import json; s=json.load(open("$SHORT/shots.json")); sel="$PLANOS"
w=None if sel=="all" else {int(x) for x in sel.split(",")}
print(" ".join(str(x["id"]) for x in s if w is None or x["id"] in w))
PY
mkdir -p skill/recursos/cartoon-cc0 && python3 -c "import sys; sys.path.insert(0,'skill'); from pipeline.toon import decales; decales.atlas(512).save('skill/recursos/cartoon-cc0/atlas_toon.png')"
t0=$(date +%s)
if [ "$MODO" = stills ]; then
  OUT="$SHORT/stills"; mkdir -p "$OUT"
  for id in $(cat ids.txt); do
    "$BD/blender" -b --factory-startup --python-exit-code 1 -P "$B/build_shots.py" -- --short "$SHORT" --shot $id --mode still --out "$OUT" \
      --res 432 768 --fps 30 --samples 16 --engine CYCLES --format cartoon 2>&1 | grep -E "PLANO_OK|Error|Traceback|rror:" | head -5 || true
  done
  SAL=stills
else
  OUT="$SHORT/clay/frames"; mkdir -p "$OUT"
  for id in $(cat ids.txt); do
    "$BD/blender" -b --factory-startup --python-exit-code 1 -P "$B/etapa_clay.py" -P "$B/build_shots.py" -- --short "$SHORT" --shot $id --mode frames --out "$OUT" \
      --res 540 960 --fps 30 --samples 2 --engine EEVEE --format cartoon 2>&1 | grep -E "PLANO_OK|Error|Traceback|rror:" | head -5 || true
  done
  SAL=clay
fi
echo "RENDER_S $(( $(date +%s) - t0 ))"; echo "ARCHIVOS $(find "$SHORT/$SAL" -name '*.png' | wc -l)"
NOMBRE="${SLUG}_${MODO}.tar"; tar cf "$NOMBRE" -C "$SHORT" "$SAL"
[ "$PUT" = "-" ] || curl -sS -o /dev/null -w "PUT %{http_code}\n" -X PUT -H "Content-Type: application/octet-stream" -H "If-None-Match: *" --upload-file "$NOMBRE" "$PUT"
echo FIN_OK
