"""Análisis de un video de referencia (W12): cortes, un cuadro por plano, paleta, luz, tempo, LUFS, cámara y jerk.

Solo ffmpeg/ffprobe + numpy + Pillow. Sala limpia: mide el video, no copia nada de nadie.
"""
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

ANCHO = 64          # ancho del análisis (los cuadros se reducen a 64 px de ancho)
HEX = "{:02x}{:02x}{:02x}"


def _bin(nombre):
    ruta = shutil.which(nombre)
    if not ruta:
        raise ValueError(f"Falta {nombre} en el PATH")
    return ruta


def info(path):
    """Duración, fps, ancho, alto y si tiene audio."""
    r = subprocess.run([_bin("ffprobe"), "-v", "error", "-show_entries", "stream=codec_type,width,height,r_frame_rate:format=duration",
                        "-of", "json", str(path)], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        raise ValueError(f"ffprobe no pudo leer {path}: {r.stderr[-200:]}")
    d = json.loads(r.stdout)
    v = next((s for s in d.get("streams", []) if s.get("codec_type") == "video"), None)
    if not v:
        raise ValueError(f"{path} no tiene video")
    n, _, den = v["r_frame_rate"].partition("/")
    fps = float(n) / float(den or 1)
    return {"duracion": float(d["format"]["duration"]), "fps": fps, "ancho": int(v["width"]), "alto": int(v["height"]),
            "audio": any(s.get("codec_type") == "audio" for s in d["streams"])}


def _vf_base(ini, fin, crop):
    filtros = []
    if crop:
        filtros.append(f"crop={crop}")
    return filtros


def leer_cuadros(path, ini=None, fin=None, crop=None, fps=30.0):
    """Cuadros RGB reducidos: array (N, alto, ANCHO, 3) uint8 y el fps real usado."""
    import numpy as np
    meta = info(path)
    w, h = meta["ancho"], meta["alto"]
    if crop:
        cw, ch = (int(x) for x in crop.split(":")[:2])
        w, h = cw, ch
    alto = max(2, round(ANCHO * h / w / 2) * 2)
    filtros = _vf_base(ini, fin, crop) + [f"fps={fps}", f"scale={ANCHO}:{alto}:flags=area"]
    cmd = [_bin("ffmpeg"), "-v", "error"]
    if ini is not None:
        cmd += ["-ss", str(ini)]
    cmd += ["-i", str(path)]
    if fin is not None:
        cmd += ["-t", str(fin - (ini or 0))]
    cmd += ["-vf", ",".join(filtros), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    r = subprocess.run(cmd, capture_output=True)
    if r.returncode:
        raise ValueError("ffmpeg falló: " + r.stderr.decode(errors="replace")[-300:])
    datos = np.frombuffer(r.stdout, dtype=np.uint8)
    n = datos.size // (alto * ANCHO * 3)
    if n < 2:
        raise ValueError("El video no tiene cuadros suficientes")
    return datos[: n * alto * ANCHO * 3].reshape(n, alto, ANCHO, 3), fps


def detectar_cortes(cuadros, umbral=0.10, vecinos=2.5, minimo=4):
    """Índices de cuadro donde empieza un plano nuevo (sin el 0). Diferencia media normalizada 0-1.

    Un corte es un salto mayor que `umbral` Y `vecinos` veces mayor que el movimiento de los cuadros de alrededor,
    para no confundir un barrido rápido de cámara con un corte.
    """
    import numpy as np
    f = cuadros.astype(np.float32) / 255.0
    d = np.abs(f[1:] - f[:-1]).mean(axis=(1, 2, 3))  # d[i] = salto entre i y i+1
    cand = []
    for i, v in enumerate(d):
        if v < umbral:
            continue
        lado = np.concatenate([d[max(0, i - 3):i], d[i + 1:i + 4]])
        if lado.size and v < vecinos * (lado.max() if lado.size else 0):
            continue
        cand.append((i + 1, float(v)))
    cortes = []
    for idx, v in cand:
        if cortes and idx - cortes[-1][0] < minimo:
            if v > cortes[-1][1]:
                cortes[-1] = (idx, v)
            continue
        if idx < minimo or len(d) + 1 - idx < minimo:
            continue
        cortes.append((idx, v))
    return [c for c, _ in cortes]


def paleta(trozo, k=5):
    """Colores dominantes: bins de 4 bits por canal -> [{hex, pct}]."""
    import numpy as np
    px = trozo.reshape(-1, 3)
    q = (px >> 5).astype(np.int32)  # 3 bits por canal = 512 bins
    clave = q[:, 0] * 64 + q[:, 1] * 8 + q[:, 2]
    cuentas = np.bincount(clave, minlength=512)
    out = []
    for b in np.argsort(cuentas)[::-1][:k]:
        if not cuentas[b]:
            break
        m = px[clave == b].mean(axis=0).round().astype(int)
        out.append({"hex": "#" + HEX.format(*m), "pct": round(float(cuentas[b] / len(px) * 100), 1)})
    return out


def luz(trozo):
    import numpy as np
    y = (0.299 * trozo[..., 0] + 0.587 * trozo[..., 1] + 0.114 * trozo[..., 2]) / 255.0
    return {"luma_media": round(float(y.mean()), 3), "luma_std": round(float(y.std()), 3)}


def _gris(c):
    import numpy as np
    return (0.299 * c[..., 0] + 0.587 * c[..., 1] + 0.114 * c[..., 2]).astype(np.float32)


def _desplazamiento(a, b):
    """Corrimiento (dx, dy) en fracción del ancho/alto entre dos grises por correlación de fase."""
    import numpy as np
    h, w = a.shape
    win = np.outer(np.hanning(h), np.hanning(w))
    fa, fb = np.fft.fft2((a - a.mean()) * win), np.fft.fft2((b - b.mean()) * win)
    r = fa * np.conj(fb)
    r /= np.abs(r) + 1e-9
    c = np.fft.ifft2(r).real
    y, x = np.unravel_index(np.argmax(c), c.shape)
    dy = y - h if y > h // 2 else y
    dx = x - w if x > w // 2 else x
    return dx / w, dy / h


def _escala(a, b):
    """Zoom entre dos grises: factor s tal que b ≈ a ampliado s veces desde el centro (1 = sin zoom)."""
    import numpy as np
    from PIL import Image
    h, w = a.shape
    mejor, mejor_s = None, 1.0
    base = float(np.abs(a - b).mean())
    for s in (0.9, 0.94, 0.97, 1.03, 1.06, 1.1):
        # b ampliado s veces se parece a a si recorto el centro de b / s... se prueba ampliar a
        ch, cw = round(h / s), round(w / s)
        y0, x0 = (h - ch) // 2, (w - cw) // 2
        if s > 1:
            rec = a[y0:y0 + ch, x0:x0 + cw]
            amp = np.asarray(Image.fromarray(rec).resize((w, h)), np.float32)
        else:
            amp = None
        if amp is None:
            ch2, cw2 = round(h * s), round(w * s)
            yy, xx = (h - ch2) // 2, (w - cw2) // 2
            rec = b[yy:yy + ch2, xx:xx + cw2]
            amp_b = np.asarray(Image.fromarray(rec).resize((w, h)), np.float32)
            err = float(np.abs(a - amp_b).mean())
        else:
            err = float(np.abs(amp - b).mean())
        if mejor is None or err < mejor:
            mejor, mejor_s = err, s
    return (mejor_s if base > 0 and mejor < base * 0.85 else 1.0), base, mejor


def camara(trozo, fps, umbral_fija=0.015):
    """Movimiento de cámara de un plano: tipo, velocidad (anchos de cuadro por segundo) y jerk."""
    import numpy as np
    g = [_gris(c) for c in trozo]
    if len(g) < 3:
        return {"tipo": "fija", "velocidad": 0.0, "jerk": 0.0}
    paso = max(1, round(fps / 10))  # ~10 mediciones por segundo
    xs, ys = [0.0], [0.0]
    for i in range(0, len(g) - paso, paso):
        dx, dy = _desplazamiento(g[i], g[i + paso])
        xs.append(xs[-1] + dx)
        ys.append(ys[-1] + dy)
    dt = paso / fps
    vx, vy = np.diff(xs) / dt, np.diff(ys) / dt
    vel = float(np.mean(np.hypot(vx, vy)))
    acc = np.hypot(np.diff(vx), np.diff(vy)) / dt if len(vx) > 1 else np.array([0.0])
    jerk = float(np.mean(acc))
    s, base, _ = _escala(g[0], g[-1])
    if vel < umbral_fija and s == 1.0:
        tipo = "fija"
    elif s != 1.0 and vel < 0.08:
        tipo = "zoom_in" if s > 1 else "zoom_out"
    elif vel >= umbral_fija:
        ax, ay = abs(xs[-1]), abs(ys[-1])
        tipo = "paneo" if ax >= ay else "tilt"
    else:
        tipo = "fija"
    return {"tipo": tipo, "velocidad": round(vel, 3), "jerk": round(jerk, 3)}


def lufs(path, ini=None, fin=None):
    """Sonoridad integrada (EBU R128) del tramo, o None si no hay audio."""
    if not info(path)["audio"]:
        return None
    cmd = [_bin("ffmpeg"), "-hide_banner", "-nostats"]
    if ini is not None:
        cmd += ["-ss", str(ini)]
    cmd += ["-i", str(path)]
    if fin is not None:
        cmd += ["-t", str(fin - (ini or 0))]
    cmd += ["-vn", "-af", "ebur128=peak=true", "-f", "null", "-"]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    m = re.findall(r"I:\s+(-?[\d.]+)\s+LUFS", r.stderr)
    return float(m[-1]) if m else None


def extraer_cuadro(path, t, destino, crop=None, alto_max=960):
    """Un cuadro a tamaño casi completo en `destino` (jpg)."""
    destino = Path(destino)
    destino.parent.mkdir(parents=True, exist_ok=True)
    filtros = ([f"crop={crop}"] if crop else []) + [f"scale=-2:'min({alto_max},ih)'"]
    r = subprocess.run([_bin("ffmpeg"), "-v", "error", "-y", "-ss", f"{t:.3f}", "-i", str(path), "-frames:v", "1",
                        "-vf", ",".join(filtros), "-q:v", "3", str(destino)], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode or not destino.is_file():
        raise ValueError(f"No pude sacar el cuadro en t={t:.2f}: {r.stderr[-200:]}")
    return destino


def analizar(path, ini=None, fin=None, crop=None, fps=30.0, umbral=0.10, salida=None):
    """Analiza el video (o el tramo ini-fin). Si hay `salida`, deja salida/ref/pNN.jpg."""
    path = Path(path)
    meta = info(path)
    cuadros, fps = leer_cuadros(path, ini, fin, crop, fps)
    n = len(cuadros)
    cortes = [0] + detectar_cortes(cuadros, umbral) + [n]
    base_t = ini or 0.0
    planos = []
    for i in range(len(cortes) - 1):
        a, b = cortes[i], cortes[i + 1]
        trozo = cuadros[a:b]
        mid_t = base_t + (a + b) / 2 / fps
        p = {"n": i + 1, "ini": round(a / fps, 3), "fin": round(b / fps, 3), "dur": round((b - a) / fps, 3),
             "cuadros": b - a, "paleta": paleta(trozo), **luz(trozo), "camara": camara(trozo, fps)}
        if salida:
            extraer_cuadro(path, mid_t, Path(salida) / "ref" / f"p{i + 1:02d}.jpg", crop)
            p["ref"] = f"ref/p{i + 1:02d}.jpg"
        planos.append(p)
    durs = sorted(p["dur"] for p in planos)
    total = n / fps
    mov = [p["camara"] for p in planos]
    res = {"fuente": {"archivo": str(path), "ini": ini, "fin": fin, "crop": crop, "fps": fps,
                      "original": {k: meta[k] for k in ("ancho", "alto", "duracion", "fps")}},
           "duracion": round(total, 2), "planos_n": len(planos),
           "tempo": {"cortes_por_s": round(len(planos) / total, 2), "mediana_s": durs[len(durs) // 2],
                     "min_s": durs[0], "max_s": durs[-1]},
           "lufs": lufs(path, ini, fin), "paleta_global": paleta(cuadros[:: max(1, n // 200)]),
           "luz_global": luz(cuadros[:: max(1, n // 200)]),
           "camara_global": {"fija_pct": round(100 * sum(c["tipo"] == "fija" for c in mov) / len(mov), 1),
                             "jerk_medio": round(sum(c["jerk"] for c in mov) / len(mov), 3)},
           "planos": planos}
    return res


def bajar(url, destino_dir):
    """Descarga una URL con yt-dlp (H.264/mp4). Devuelve la ruta del mp4."""
    yt = shutil.which("yt-dlp")
    if not yt:
        raise ValueError("Para usar una URL instala yt-dlp (brew install yt-dlp) o pasa un archivo ya descargado")
    destino_dir = Path(destino_dir)
    destino_dir.mkdir(parents=True, exist_ok=True)
    r = subprocess.run([yt, "-f", "bv*[vcodec^=avc1][ext=mp4]+ba[ext=m4a]/b[ext=mp4]/b", "--merge-output-format", "mp4",
                        "-o", str(destino_dir / "ref.%(ext)s"), url], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        raise ValueError("yt-dlp falló: " + r.stderr[-300:])
    return next(iter(sorted(destino_dir.glob("ref.*"))))


def referencia_md(res, titulo="Referencia"):
    t, f = res["tempo"], res["fuente"]
    L = [f"# {titulo}", "",
         f"- Fuente: `{Path(f['archivo']).name}`" + (f" [{f['ini']}-{f['fin']} s]" if f["ini"] is not None else "")
         + (f", recorte `{f['crop']}`" if f["crop"] else ""),
         f"- Duración medida: {res['duracion']} s a {f['fps']:g} fps análisis; {res['planos_n']} planos.",
         f"- Tempo: {t['cortes_por_s']} planos/s, mediana {t['mediana_s']} s (mín {t['min_s']}, máx {t['max_s']}).",
         f"- Sonoridad: {res['lufs'] if res['lufs'] is not None else 'sin audio'} LUFS.",
         f"- Luz global: luma {res['luz_global']['luma_media']} ± {res['luz_global']['luma_std']}.",
         "- Paleta global: " + ", ".join(f"{c['hex']} ({c['pct']} %)" for c in res["paleta_global"]),
         f"- Cámara: {res['camara_global']['fija_pct']} % de planos con cámara fija; jerk medio {res['camara_global']['jerk_medio']}.",
         "", "## Planos", "", "| n | ini | dur | cámara | vel | jerk | luma | paleta |", "|---|---|---|---|---|---|---|---|"]
    for p in res["planos"]:
        c = p["camara"]
        L.append(f"| {p['n']} | {p['ini']} | {p['dur']} | {c['tipo']} | {c['velocidad']} | {c['jerk']} | {p['luma_media']} | "
                 + " ".join(x["hex"] for x in p["paleta"][:3]) + " |")
    L += ["", "Las columnas lugar, tipo, ángulo, personajes y voz del esqueleto `plan_calco.json` se rellenan mirando "
          "`ref/pNN.jpg`; la cámara, la duración y la paleta ya vienen medidas."]
    return "\n".join(L) + "\n"


def esqueleto(res, formato="", estilo=""):
    """plan_calco.json con lo medido; lo creativo queda vacío para que lo escriba quien mira los cuadros."""
    planos = []
    for p in res["planos"]:
        planos.append({"n": p["n"], "ini": p["ini"], "fin": p["fin"], "dur": p["dur"], "voz": "", "ve": "", "lugar": "",
                       "tipo": "", "camara": {"fija": "fija", "paneo": "paneo", "tilt": "tilt", "zoom_in": "zoom",
                                              "zoom_out": "zoom"}[p["camara"]["tipo"]],
                       "angulo": "normal", "personajes": [], "accion": "", "texto": "", "sfx": [], "continuidad": False,
                       "ref": p.get("ref", ""), "medido": {"paleta": p["paleta"], "luma_media": p["luma_media"],
                                                         "camara": p["camara"]}})
    f = res["fuente"]
    return {"formato": formato, "fuente": {"mp4": f["archivo"], "ini": f["ini"], "fin": f["fin"], "fps": f["fps"],
                                           "crop": f["crop"]},
            "duracion": res["duracion"], "estilo": estilo, "lugares": [], "personajes": [], "planos": planos}
