"""Voz + música fija a -12 dB (sin ducking) + timbre y clic. Máster -17 LUFS."""
from pathlib import Path

from .comun import RECURSOS, SKILL, correr, duracion, lufs, normalizar


def mezclar(base, total, t_tarjeta2, meta):
    base = Path(base)
    voz = base / "voz.wav"
    musica = meta.get("musica") or {}
    pista = Path(musica.get("archivo") or RECURSOS / "musica" / "alegre.mp3")
    inicio = float(musica.get("inicio_s", 0))
    bajo = float(musica.get("db_bajo_voz", 12))
    ganancia = lufs(voz) - bajo - lufs(pista)
    timbre = RECURSOS / "musica" / "timbre.wav"
    clic = SKILL / "recursos" / "sfx-cc0" / "ui" / "click_01.wav"
    ms = max(0, int(t_tarjeta2 * 1000))
    fc = (f"[0:a]aresample=48000,apad,atrim=0:{total}[v];"
          f"[1:a]aresample=48000,atrim={inicio}:{inicio + total},asetpts=PTS-STARTPTS,volume={ganancia:.2f}dB,"
          f"afade=t=in:d=0.01,afade=t=out:st={total - 0.18:.3f}:d=0.18[m];"
          f"[2:a]aresample=48000,volume=-9dB[t];[3:a]aresample=48000,volume=-6dB,adelay={ms}|{ms}[c];"
          f"[v][m][t][c]amix=inputs=4:duration=first:normalize=0,aformat=channel_layouts=stereo[a]")
    crudo = base / "render" / "mezcla_cruda.wav"
    crudo.parent.mkdir(exist_ok=True)
    correr(["ffmpeg", "-y", "-v", "error", "-i", voz, "-stream_loop", "-1", "-i", pista, "-i", timbre, "-i", clic,
            "-filter_complex", fc, "-map", "[a]", "-t", f"{total}", crudo])
    normalizar(crudo, base / "mix.wav", target=-17, tp=-2.0, lra=7, extra=("-ar", "48000", "-t", f"{total}"))
    crudo.unlink()
    return base / "mix.wav"
