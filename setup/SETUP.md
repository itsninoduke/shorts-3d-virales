# Setup — Shorts 3D Virales

## Qué necesitas

### 1. Blender 5.2 LTS (gratis)

```bash
# macOS
brew install --cask blender

# O descarga de https://www.blender.org/download/lts/5-2/
```

Verifica: `blender --version` → debe decir 5.2.x

### 2. ffmpeg (gratis)

```bash
# macOS
brew install ffmpeg

# Linux
sudo apt install ffmpeg
```

Verifica: `ffmpeg -version`

### 3. Python 3.12+ con paquetes

```bash
pip install faster-whisper numpy Pillow
```

- `faster-whisper` — alinea palabras en español (timestamps)
- `numpy` — análisis de frames
- `Pillow` — procesamiento de imágenes

### 4. Fish Audio (tu voz clonada)

1. Crea cuenta en [fish.audio](https://fish.audio)
2. Sube una grabación de tu voz (~30 segundos, clara, sin ruido)
3. Copia el `voice_id` del modelo creado
4. Genera un API key en Settings → API
5. Configura:

```bash
# En el config de tu primer proyecto:
# ~/shorts-3d/<slug>/config.json
{
  "voice_id": "tu-voice-id-aqui",
  "fish_api_key": "tu-api-key-aqui"
}
```

El plan básico de Fish Audio cuesta ~$5/mes. Un short de 30s usa ~$0.30 de créditos.

### 5. yt-dlp (para analizar canales)

```bash
pip install yt-dlp
```

Solo se necesita si quieres analizar shorts de otros canales con `reference/analyze_style.py`.

## Verificar todo

```bash
python ~/.claude/skills/shorts-3d-virales/setup/check_setup.py
```

Debe decir `SETUP LISTO`. Si algo falta, te dice qué instalar.

## Notas por sistema operativo

### macOS (Apple Silicon)
- EEVEE funciona en Metal — low-poly, roblox y cartoon renderizan bien
- Cycles (foto-real) es lento sin GPU NVIDIA — usa low-poly para empezar
- Blender headless: `blender -b archivo.blend -P script.py`

### macOS (Intel)
- EEVEE funciona
- Cycles muy lento — recomendado GPU cloud para 3d-animado

### Linux con NVIDIA
- Todos los formatos funcionan
- Cycles usa CUDA/OptiX — render rápido
- 3d-animado foto-real: ~1 hora con RTX 3060+

### Windows
- Funciona con WSL2 + Blender nativo de Windows
- O todo nativo con Git Bash
