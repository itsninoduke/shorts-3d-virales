"""Voz del cartoon (cierra el hueco que dejó W06): UNA toma, tono fijo, pausas a 0,15 s con fundidos de 12 ms,
0,3 s de aire alrededor de las frases citadas y -16 LUFS. Motor de voz: Fish (tu voz clonada), una sola llamada.
Las bocas solo se mueven en frases citadas (gate de la regla: pipeline/ia_video/qa_lipsync.py, PAUSA_S = 0,22 s).
"""
import json
import re
import shutil
import subprocess
from pathlib import Path

from .sonido import VOZ_LUFS as LUFS_VOZ  # -16: lo declara formatos/cartoon.json (audio.voz_lufs)
PAUSA_MAX_S = 0.15
FUNDIDO_S = 0.012
AIRE_CITA_S = 0.3
PAUSA_BOCA_S = 0.22
RX_ROL = re.compile(r"\[([^\]]+)\]\s*(.+)")


def una_toma(say_txt):
    """Todo el narrador va en UNA llamada: devuelve el texto único (roles entre corchetes se conservan para citas)."""
    lineas = [l.strip() for l in Path(say_txt).read_text(encoding="utf-8").splitlines() if l.strip()]
    return "\n".join(lineas)


def citas(say_txt):
    """Frases citadas de un personaje: líneas `[rol] texto` -> [{rol, texto}]. El narrador no lleva boca."""
    out = []
    for l in Path(say_txt).read_text(encoding="utf-8").splitlines():
        m = RX_ROL.match(l.strip())
        if m:
            out.append({"rol": m.group(1).strip(), "texto": m.group(2).strip()})
    return out


def validar_toma(meta):
    """meta = {llamadas, tono, ...} de la generación: error si la voz salió de más de una llamada o cambió de tono."""
    e = []
    if meta.get("llamadas", 1) != 1:
        e.append(f"la voz salió de {meta['llamadas']} llamadas (regla: una sola toma)")
    if len(set(meta.get("tonos", [meta.get("tono", "calm")]))) > 1:
        e.append("el tono cambia a mitad del guion")
    return e


def medir_lufs(wav):
    r = subprocess.run(["ffmpeg", "-nostats", "-i", str(wav), "-af", "loudnorm=I=-16:TP=-1.5:LRA=11:print_format=json",
                        "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    m = re.search(r"\{[^{}]*input_i[^{}]*\}", r.stderr, re.S)
    return float(json.loads(m.group(0))["input_i"]) if m else None


def procesar(entrada, salida, lufs=LUFS_VOZ):
    """Aprieta pausas > 0,15 s (fundidos de 12 ms), recorta silencio de inicio/cola y normaliza a -16 LUFS (2 pasadas)."""
    if not shutil.which("ffmpeg"):
        raise RuntimeError("falta ffmpeg")
    filtro = (f"silenceremove=start_periods=1:start_threshold=-45dB:stop_periods=-1:stop_duration={PAUSA_MAX_S}:"
              f"stop_threshold=-45dB:stop_silence={PAUSA_MAX_S},afade=t=in:d={FUNDIDO_S},areverse,"
              f"silenceremove=start_periods=1:start_threshold=-45dB,areverse")
    tmp = Path(str(salida) + ".tmp.wav")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(entrada), "-af", filtro, str(tmp)], check=True)
    r = subprocess.run(["ffmpeg", "-nostats", "-i", str(tmp), "-af", f"loudnorm=I={lufs}:TP=-1.5:LRA=11:print_format=json",
                        "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    d = json.loads(re.search(r"\{[^{}]*input_i[^{}]*\}", r.stderr, re.S).group(0))
    ln = (f"loudnorm=I={lufs}:TP=-1.5:LRA=11:measured_I={d['input_i']}:measured_TP={d['input_tp']}:"
          f"measured_LRA={d['input_lra']}:measured_thresh={d['input_thresh']}:offset={d['target_offset']}:linear=true")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(tmp), "-af", ln, "-ar", "48000", str(salida)], check=True)
    tmp.unlink()
    return medir_lufs(salida)
