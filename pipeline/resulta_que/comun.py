"""Constantes (cifras a 2K) y utilidades compartidas del formato resulta-que."""
import json
import re
import subprocess
import unicodedata
from pathlib import Path

SKILL = Path(__file__).resolve().parents[2]
RECURSOS = SKILL / "recursos" / "resulta-que"
FPS = 30
W, H = 1440, 2560
CAJA_W, CAJA_H, BASE_Y, RADIO = 1132, 826, 1280, 40
PALABRA_Y, PALABRA_PX, PALABRA_BORDE, PALABRA_ESTIRA = 1500, 160, 13, 1.16
TARJETA_MAX, TARJETA_MIN, COLA = 2.4, 0.6, 0.25
TOLERANCIA_TARJETA = 0.02
DIANA_S = 33.0
ETIQUETA = re.compile(r"\[[^\]]*\]")
LICENCIAS = ("cc0", "pd", "cc-by", "cc-by-sa", "propio", "cita")


def leer(path, defecto=None):
    path = Path(path)
    if not path.is_file():
        if defecto is not None:
            return defecto
        raise ValueError(f"Falta {path}")
    return json.loads(path.read_text(encoding="utf-8-sig"))


def escribir(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def sin_etiquetas(texto):
    return " ".join(ETIQUETA.sub(" ", texto).split())


def norm(token):
    t = unicodedata.normalize("NFKD", token.lower())
    return "".join(c for c in t if c.isalnum() and not unicodedata.combining(c))


def correr(cmd, **kw):
    r = subprocess.run([str(c) for c in cmd], capture_output=True, **kw)
    if r.returncode:
        err = r.stderr.decode(errors="replace") if isinstance(r.stderr, bytes) else r.stderr
        raise ValueError(f"{Path(str(cmd[0])).name} falló: {err[-600:]}")
    return r


def duracion(path):
    r = correr(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path], text=True, encoding="utf-8", errors="replace")
    return float(r.stdout.strip())


def lufs(path, segundos=60):
    """LUFS integrados del primer minuto."""
    r = correr(["ffmpeg", "-hide_banner", "-t", segundos, "-i", path, "-af", "loudnorm=print_format=json",
                "-f", "null", "-"], text=True, encoding="utf-8", errors="replace")
    return float(json.loads(r.stderr[r.stderr.rindex("{"):r.stderr.rindex("}") + 1])["input_i"])


def normalizar(entrada, salida, target=-17.0, tp=-1.5, lra=3.0, antes="", extra=()):
    """loudnorm en dos pasadas (lineal). `antes` es una cadena de filtros previa."""
    pre = antes + "," if antes else ""
    base = f"loudnorm=I={target}:TP={tp}:LRA={lra}"
    r = correr(["ffmpeg", "-hide_banner", "-i", entrada, "-af", pre + base + ":print_format=json", "-f", "null", "-"],
               text=True, encoding="utf-8", errors="replace")
    m = json.loads(r.stderr[r.stderr.rindex("{"):r.stderr.rindex("}") + 1])
    segunda = (f"{base}:measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}:"
               f"measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true")
    correr(["ffmpeg", "-y", "-hide_banner", "-i", entrada, "-af", pre + segunda, *extra, salida])


def cronologia(base, fase, nota):
    """Una línea por fase con el mismo reloj."""
    import time
    with (Path(base) / "cronologia.txt").open("a", encoding="utf-8") as f:
        f.write(f"{time.strftime('%H:%M:%S')} {fase}: {nota}\n")
