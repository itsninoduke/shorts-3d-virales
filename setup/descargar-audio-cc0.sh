#!/bin/zsh
# descargar-audio-cc0.sh — Baja algunos clips de la biblioteca gratuita de efectos de Fish Audio + guía manual
# Ojo: no son CC0 y no vienen en el zip. Úsalos en tus videos; no los redistribuyas sueltos
# (ver recursos/LICENCIAS.md). Solo Mac (usa zsh).
# Uso: zsh setup/descargar-audio-cc0.sh
set -euo pipefail

SKILL_DIR="$(cd "$(dirname "$0")/.." && pwd)"
SFX="$SKILL_DIR/recursos/sfx-cc0"
MUSIC="$SKILL_DIR/recursos/musica-cc0"

mkdir -p "$SFX"/{transiciones,ui,ambiente,foley,voz,musical}
mkdir -p "$MUSIC"/{curioso,tenso,epico,neutro}

echo "=== Audio para Canal Faceless ==="

# Fish Audio free library — direct download links
echo "Descargando clips de Fish Audio library..."

# Transiciones
curl -sL "https://platform.r2.fish.audio/sound_effect_library/ac42c083ba7b4751a16dba97378c8702.mp3" \
  -o "$SFX/transiciones/whoosh_magic.mp3" && echo "  ✓ whoosh_magic"

# UI
declare -A UI_CLIPS=(
  ["pop_click"]="4a056351171e4f0d80167f4d6637e63b"
  ["alert_synth"]="b56fd68064414cfea5264ec7b5f12176"
  ["notification_ping"]="58c7df41f3124d9b919dbf2545980daa"
  ["notification_echo"]="2f00a4a8960448ba93b5b043a6a1f79e"
  ["notification_playful"]="a3f49433517b467c818f282352bec23c"
)
for name id in "${(@kv)UI_CLIPS}"; do
  curl -sL "https://platform.r2.fish.audio/sound_effect_library/${id}.mp3" \
    -o "$SFX/ui/${name}.mp3" && echo "  ✓ $name"
done

# Musical
curl -sL "https://platform.r2.fish.audio/sound_effect_library/4db436ca18004dc08d70447b38d639af.mp3" \
  -o "$SFX/musical/fanfare_brass.mp3" && echo "  ✓ fanfare_brass"

# Ambiente
curl -sL "https://platform.r2.fish.audio/sound_effect_library/7360d19ce1284fa5a4411c05d62b77e4.mp3" \
  -o "$SFX/ambiente/fire_crackling.mp3" && echo "  ✓ fire_crackling"

echo ""
SFX_COUNT=$(find "$SFX" -type f \( -name '*.mp3' -o -name '*.wav' \) 2>/dev/null | wc -l | tr -d ' ')
MUSIC_COUNT=$(find "$MUSIC" -type f \( -name '*.mp3' -o -name '*.wav' \) 2>/dev/null | wc -l | tr -d ' ')
echo "Clips: $SFX_COUNT SFX, $MUSIC_COUNT música"
echo ""
echo "=== DESCARGA MANUAL ==="
echo "Para más clips, genera efectos con tu cuenta de Fish Audio"
echo "o descargar manualmente de:"
echo "  - pixabay.com/sound-effects/ (Content License: no redistribuir suelto)"
echo "  - pixabay.com/music/ (Content License: no redistribuir suelto)"
echo "  - kenney.nl/assets?t=audio (CC0, packs .zip)"
echo "  - freesound.org (filtrar License: CC0)"
echo ""
echo "Guardar como: categoria_descripcion.mp3 en la carpeta correcta y anotar el origen en recursos/LICENCIAS.md."
