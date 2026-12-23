#!/bin/zsh
# descargar-recursos.sh — baja todas las fuentes OFL y prepara la estructura de recursos
# Correr una sola vez después de instalar la skill.
set -euo pipefail

SKILL_DIR="$(cd "$(dirname "$0")/.." && pwd)"
RECURSOS="$SKILL_DIR/recursos"

echo "=== Descargando recursos para canal-faceless ==="
echo "    Destino: $RECURSOS"
echo ""

# --- FUENTES ---
FONTS="$RECURSOS/fonts"
mkdir -p "$FONTS"
cd "$FONTS"

download_font() {
    local family="$1"
    local slug="$(echo "$family" | tr ' ' '+')"
    local zip="$(echo "$family" | tr ' ' '_').zip"
    if [[ -f "$zip" ]] || ls *.ttf 2>/dev/null | grep -qi "$(echo "$family" | cut -d' ' -f1)"; then
        echo "  [ya existe] $family"
        return
    fi
    echo "  Descargando $family..."
    curl -sL -o "$zip" "https://fonts.google.com/download?family=$slug"
    unzip -qo "$zip" -d "." 2>/dev/null || true
    rm -f "$zip"
    echo "  [OK] $family"
}

echo "--- Fuentes OFL (con acentos ES) ---"
download_font "Anton"
download_font "Archivo Black"
download_font "Montserrat"
download_font "DM Sans"
download_font "Figtree"
download_font "JetBrains Mono"
download_font "Rubik"
echo "  Fuentes listas en $FONTS"
echo ""

# --- ESTRUCTURA SFX ---
SFX="$RECURSOS/sfx-cc0"
echo "--- Estructura SFX ---"
mkdir -p "$SFX"/{transiciones,ui,ambiente,foley,voz,musical}
echo "  Carpetas creadas en $SFX"
echo "  MANUAL: más clips en freesound.org (filtra CC0) o kenney.nl; anota el origen en recursos/LICENCIAS.md"
echo ""

# --- ESTRUCTURA MÚSICA ---
MUSIC="$RECURSOS/musica-cc0"
echo "--- Estructura música ---"
mkdir -p "$MUSIC"/{curioso,tenso,epico,neutro}
echo "  Carpetas creadas en $MUSIC"
echo "  MANUAL: más música en freemusicarchive.org (filtra CC0); anota el origen en recursos/LICENCIAS.md"
echo ""

# --- ESTRUCTURA ASSETS 3D ---
ASSETS="$RECURSOS/assets-3d"
echo "--- Estructura assets 3D ---"
mkdir -p "$ASSETS"/{polyhaven,kenney,cast-lowpoly,mpfb-presets,nasa,motions}
echo "  Carpetas creadas en $ASSETS"
echo "  MANUAL: descarga de polyhaven.com, kenney.nl, mixamo.com"
echo ""

# --- VERIFICAR ---
echo "=== Resumen ==="
echo "  Fuentes:    $(ls "$FONTS"/*.ttf 2>/dev/null | wc -l | tr -d ' ') archivos .ttf"
echo "  SFX:        $(find "$SFX" -name '*.wav' 2>/dev/null | wc -l | tr -d ' ') wavs (manual)"
echo "  Música:     $(find "$MUSIC" -name '*.wav' -o -name '*.mp3' 2>/dev/null | wc -l | tr -d ' ') tracks (manual)"
echo "  Assets 3D:  estructura creada (manual)"
echo ""
echo "Siguiente: corre 'python3 setup/check.py' para verificar todo."
