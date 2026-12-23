#!/usr/bin/env python3
"""W06: QA de audio pensado para el teléfono (comprobaciones propias).

Necesita `audio --stems` (mix_stems/voice.wav, music.wav, sfx/*.wav) y mix.wav. Mide:
  - pérdida al pasar a mono (mono fold-down), tope 1,5 dB;
  - margen de la voz en 1-4 kHz sobre todo lo demás: >= 10 dB en >= 85 % de las ventanas de 0,5 s con voz,
    en rango completo y con simulación de altavoz pequeño; los momentos hero se cuentan aparte
    (`under6_share` = ventanas por debajo de 6 dB);
  - lista de SFX que un teléfono no deja oír bajo la música y los demás (banda 400 Hz-6 kHz, 50 ms más fuertes
    más de 6 dB por debajo del resto).
Salida: qa_audio.json y código 1 si FALLA.
"""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sfx_plan

SR = 48000
VENTANA = 0.4


def leer(path):
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ar", str(SR), "-ac", "2", "-f", "f32le", "-"],
                       capture_output=True)
    if r.returncode:
        raise RuntimeError(f"no pude leer {path}")
    return np.frombuffer(r.stdout, dtype=np.float32).reshape(-1, 2).T.astype(np.float64)


def banda(x, f0, f1):
    """Filtro en banda por FFT (suficiente para medir)."""
    n = x.shape[-1]
    X = np.fft.rfft(x, axis=-1)
    f = np.fft.rfftfreq(n, 1 / SR)
    X[..., (f < f0) | (f > f1)] = 0
    return np.fft.irfft(X, n, axis=-1)


def db(v):
    return 20 * np.log10(max(float(v), 1e-9))


def rms_ventanas(x, ventana=VENTANA):
    m = x.mean(axis=0) if x.ndim == 2 else x
    n = int(ventana * SR)
    k = len(m) // n
    return np.sqrt((m[:k * n].reshape(k, n) ** 2).mean(axis=1))


def altavoz_pequeno(x):
    """Altavoz de teléfono: sin graves, tope en agudos y saturación suave."""
    return np.tanh(2.0 * banda(x, 800, 8000)) / 2.0


def margen(voz, resto, heroes_t, f0=1000, f1=4000, pequeno=False):
    v, o = voz, resto
    if pequeno:
        v, o = altavoz_pequeno(v), altavoz_pequeno(o)
    rv = rms_ventanas(banda(v, f0, f1))
    ro = rms_ventanas(banda(o, f0, f1))
    umbral = rv.max() * 10 ** (-30 / 20)
    activas = [i for i in range(len(rv)) if rv[i] > umbral]
    hero_w = {int(t / VENTANA) for t in heroes_t}
    normales = [i for i in activas if i not in hero_w]
    m = {i: db(rv[i]) - db(ro[i]) for i in activas}
    ok10 = [i for i in normales if m[i] >= 10]
    return {"ventanas": len(normales), "share_10db": round(len(ok10) / max(1, len(normales)), 3),
            "under6_share": round(sum(1 for i in normales if m[i] < 6) / max(1, len(normales)), 3),
            "heroes_aparte": len([i for i in activas if i in hero_w]),
            "peor_db": round(min(m.values()), 1) if m else None}


def qa(short):
    d = Path(short)
    mix = leer(d / "mix.wav")
    st = d / "mix_stems"
    voz = leer(st / "voice.wav")
    otros = [leer(p) for p in [st / "music.wav", *sorted((st / "sfx").glob("*.wav"))] if p.exists()]
    n = min(voz.shape[1], *(o.shape[1] for o in otros)) if otros else voz.shape[1]
    resto = sum(o[:, :n] for o in otros) if otros else np.zeros((2, n))
    hits = json.loads((d / "sfx_hits.json").read_text(encoding="utf-8")) if (d / "sfx_hits.json").exists() else []
    heroes_t = [h["time"] for h in hits if h.get("hero")]
    # mono fold-down
    p_lr = 0.5 * ((mix[0] ** 2).mean() + (mix[1] ** 2).mean())
    p_mono = (((mix[0] + mix[1]) / 2) ** 2).mean()
    perdida = round(10 * np.log10(max(p_lr, 1e-12) / max(p_mono, 1e-12)), 2)
    m_full = margen(voz[:, :n], resto, heroes_t)
    m_peq = margen(voz[:, :n], resto, heroes_t, pequeno=True)
    # SFX inaudibles en teléfono
    inaud = []
    sfx_files = sorted((st / "sfx").glob("*.wav"))
    w50 = int(0.05 * SR)
    for i, p in enumerate(sfx_files):
        if i >= len(hits):
            break
        x = banda(leer(p)[:, :n], 400, 6000).mean(axis=0)
        pos = int(np.argmax(np.abs(np.convolve(np.abs(x), np.ones(w50) / w50, "same"))))
        a, b = max(0, pos - w50 // 2), pos + w50 // 2
        rs = banda((resto[:, :n] - leer(p)[:, :n]), 400, 6000).mean(axis=0)
        if db(np.sqrt((x[a:b] ** 2).mean())) < db(np.sqrt((rs[a:b] ** 2).mean())) - 6 and not hits[i].get("hero"):
            inaud.append({"hit": i + 1, "file": hits[i]["file"], "t": hits[i]["time"]})
    import mix_audio
    meta = json.loads((d / "meta.json").read_text(encoding="utf-8")) if (d / "meta.json").exists() else {}
    prof = sfx_plan.perfil(meta.get("formato", "low-poly"))
    lufs = mix_audio.measure_lufs(d / "mix.wav")
    tp = mix_audio.measure_true_peak(d / "mix.wav")
    master_ok = abs(lufs - prof["target_lufs"]) <= 1.0 and (tp is None or tp <= prof["tp_max_db"] + 0.1)
    res = {"master": {"lufs": round(lufs, 1), "objetivo": prof["target_lufs"], "tp": tp, "tp_max": prof["tp_max_db"], "ok": master_ok},
           "mono_perdida_db": float(perdida), "voz_1_4k": m_full, "voz_1_4k_altavoz": m_peq,
           "sfx_inaudibles_en_telefono": inaud,
           "pasa": bool(master_ok and perdida <= 1.5 and m_full["share_10db"] >= 0.85 and m_peq["share_10db"] >= 0.85)}
    (d / "qa_audio.json").write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return res


def main():
    if len(sys.argv) != 2:
        sys.exit("uso: qa_audio.py <carpeta-del-short>   (necesita audio --stems)")
    r = qa(sys.argv[1])
    print(f"qa_audio: {'PASA' if r['pasa'] else 'FALLA'} · master {r['master']['lufs']} LUFS (obj {r['master']['objetivo']}) · mono -{r['mono_perdida_db']} dB · "
          f"voz>=10 dB {r['voz_1_4k']['share_10db']:.0%} (altavoz {r['voz_1_4k_altavoz']['share_10db']:.0%}) · "
          f"{len(r['sfx_inaudibles_en_telefono'])} SFX inaudibles en teléfono")
    sys.exit(0 if r["pasa"] else 1)


if __name__ == "__main__":
    main()
