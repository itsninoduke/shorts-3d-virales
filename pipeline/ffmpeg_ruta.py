"""Subtítulos con ffmpeg: qué ffmpeg sabe quemarlos y cómo se escribe una ruta dentro de un filtro (ass=, subtitles=)."""
import os
import subprocess
import sys

# El `ffmpeg` básico de Homebrew viene sin libass, o sea, sin los filtros ass y subtitles. El completo (ffmpeg-full) se
# instala al lado, pero Homebrew no lo pone en el PATH: se busca aquí.
COMPLETOS = ("/opt/homebrew/opt/ffmpeg-full/bin", "/usr/local/opt/ffmpeg-full/bin")
INSTALAR = {"darwin": "brew install ffmpeg-full (se instala al lado del que ya tienes y la skill lo encuentra sola)",
            "win32": "winget install -e --id Gyan.FFmpeg"}.get(sys.platform, "sudo apt install ffmpeg")
SIN_SUBTITULOS = "tu ffmpeg no sabe quemar subtítulos (viene sin libass): " + INSTALAR


def quema_subtitulos(ffmpeg="ffmpeg"):
    try:
        r = subprocess.run([ffmpeg, "-hide_banner", "-filters"], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return any(linea.split()[1:2] == ["ass"] for linea in r.stdout.splitlines())


def preparar():
    """Deja primero en el PATH un ffmpeg que sepa quemar subtítulos. False si no hay ninguno."""
    if quema_subtitulos():
        return True
    for carpeta in COMPLETOS:
        if quema_subtitulos(os.path.join(carpeta, "ffmpeg")):
            os.environ["PATH"] = carpeta + os.pathsep + os.environ.get("PATH", "")
            return True
    return False


def ruta_filtro(ruta) -> str:
    """Devuelve la ruta YA entre comillas. ffmpeg la lee dos veces: la opción del filtro (escapes con «\\») y,
    antes, el grafo de filtros (entre comillas simples, donde un apóstrofo se escribe «'\\''»)."""
    opcion = str(ruta).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")
    return "'" + opcion.replace("'", "'\\''") + "'"
