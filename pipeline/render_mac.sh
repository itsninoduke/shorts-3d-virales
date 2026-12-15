#!/bin/zsh
# render_mac.sh — wrapper de render Blender para Mac (canal-faceless)
# Uso: render_mac.sh <blend_file> <output_dir> [formato]
#
# - Rutas absolutas (sin cygpath)
# - caffeinate -i para que no duerma
# - 1 Blender a la vez en Cycles (semaforo)
# - Lee config.json para resolucion/engine/fps

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
CONFIG="$SCRIPT_DIR/config.json"
LOCKFILE="/tmp/canal-faceless-render.lock"

if [[ ! -f "$CONFIG" ]]; then
    echo "ERROR: falta $CONFIG"
    exit 1
fi

BLEND="${1:?Uso: render_mac.sh <blend_file> <output_dir> [formato]}"
OUTDIR="${2:?Falta output_dir}"
FORMAT="${3:-low-poly}"

BLEND="$(cd "$(dirname "$BLEND")" && pwd)/$(basename "$BLEND")"
OUTDIR="$(mkdir -p "$OUTDIR" && cd "$OUTDIR" && pwd)"

if [[ ! -f "$BLEND" ]]; then
    echo "ERROR: no existe $BLEND"
    exit 1
fi

# Parse config
ENGINE=$(python3 -I -c "import json; c=json.load(open('$CONFIG')); print(c['formats']['$FORMAT']['engine'])")
RES_X=$(python3 -I -c "import json; c=json.load(open('$CONFIG')); print(c['formats']['$FORMAT']['resolution'][0])")
RES_Y=$(python3 -I -c "import json; c=json.load(open('$CONFIG')); print(c['formats']['$FORMAT']['resolution'][1])")
FPS=$(python3 -I -c "import json; c=json.load(open('$CONFIG')); print(c['formats']['$FORMAT']['fps'])")
SAMPLES=$(python3 -I -c "import json; c=json.load(open('$CONFIG')); print(c['formats']['$FORMAT'].get('samples', 64))")
BLENDER_BIN=$(python3 -I -c "import json; c=json.load(open('$CONFIG')); print(c['blender_bin'])")

# Find blender
if ! command -v "$BLENDER_BIN" &>/dev/null; then
    if [[ -d "/Applications/Blender.app" ]]; then
        BLENDER_BIN="/Applications/Blender.app/Contents/MacOS/Blender"
    else
        echo "ERROR: Blender no encontrado. Instalar desde blender.org/download"
        exit 1
    fi
fi

echo "=== canal-faceless render ==="
echo "  Blend:  $BLEND"
echo "  Output: $OUTDIR"
echo "  Format: $FORMAT ($ENGINE ${RES_X}x${RES_Y} @${FPS}fps)"

# Semaphore for Cycles (heavy renders one at a time)
if [[ "$ENGINE" == "CYCLES" ]]; then
    echo "  Cycles: esperando semaforo..."
    exec 9>"$LOCKFILE"
    flock 9
    echo "  Cycles: semaforo adquirido"
fi

# Blender python to set engine and resolution
RENDER_PY=$(mktemp /tmp/render_XXXXXX.py)
cat > "$RENDER_PY" << PYEOF
import bpy
scene = bpy.context.scene
scene.render.engine = "BLENDER_${ENGINE}"
scene.render.resolution_x = ${RES_X}
scene.render.resolution_y = ${RES_Y}
scene.render.fps = ${FPS}
scene.render.filepath = "${OUTDIR}/frame_"
scene.render.image_settings.file_format = "PNG"
if "${ENGINE}" == "CYCLES":
    scene.cycles.samples = ${SAMPLES}
    if hasattr(scene.cycles, "use_denoising"):
        scene.cycles.use_denoising = True
PYEOF

echo "  Renderizando..."
START=$SECONDS

caffeinate -i "$BLENDER_BIN" -b "$BLEND" -P "$RENDER_PY" -a 2>&1 | \
    grep -E "(Fra:|Saved:|Error)" || true

ELAPSED=$(( SECONDS - START ))
FRAME_COUNT=$(ls "$OUTDIR"/frame_*.png 2>/dev/null | wc -l | tr -d ' ')

rm -f "$RENDER_PY"

echo "  Listo: $FRAME_COUNT frames en ${ELAPSED}s"
echo "  Output: $OUTDIR"

# Release lock
if [[ "$ENGINE" == "CYCLES" ]]; then
    exec 9>&-
fi
