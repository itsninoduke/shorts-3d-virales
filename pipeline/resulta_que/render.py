"""Composición 2D: fondo, sombra, tarjeta y palabra, cuadro a cuadro (PIL) hacia ffmpeg."""
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

from . import audio, subida
from .caza import candidatos
from .comun import (BASE_Y, CAJA_H, CAJA_W, FPS, H, PALABRA_BORDE, PALABRA_ESTIRA, PALABRA_PX, PALABRA_Y, RADIO,
                    RECURSOS, SKILL, W, correr, duracion, escribir, leer, norm)
from .elegir import chequear, cuadro_de, fuente, hoja, leer_elecciones, medida, recorte_foco

FONDO = RECURSOS / "fondo" / "parkour.mp4"
SOMBRA_A, SOMBRA_DX, SOMBRA_DY, SOMBRA_BLUR, MARGEN = 150, 8, 13, 19, 53
ZOOM = 0.06
MAXRATE = "22M"


def unidades(palabras, guion):
    """Palabras en pantalla: la cifra hablada completa es una sola (mapa_cifras)."""
    n = [norm(p["w"]) for p in palabras]
    juntas = {}
    for hablada, pantalla in guion.get("mapa_cifras", []):
        h = [norm(w) for w in hablada.split()]
        for i in range(len(n) - len(h) + 1):
            if n[i:i + len(h)] == h:
                juntas[i] = (len(h), pantalla)
    out, i = [], 0
    while i < len(palabras):
        largo, texto = juntas.get(i, (1, palabras[i]["w"]))
        out.append({"texto": en_pantalla(texto), "s": palabras[i]["s"]})
        i += largo
    if out:
        out[0]["s"] = 0.0
    return out


def en_pantalla(texto):
    t = "".join(c for c in texto.upper() if c.isalnum() or c in " '’$%°.,-")
    return t.strip(" .,-") or texto.upper()


def capa_palabra(texto):
    """(RGBA, x, y) ya estirada y centrada en PALABRA_Y."""
    px = PALABRA_PX
    while True:
        f = fuente(px)
        x0, y0, x1, y1 = f.getbbox(texto, stroke_width=PALABRA_BORDE, anchor="mm")
        if (x1 - x0) * PALABRA_ESTIRA <= W - 40 or px <= 60:
            break
        px -= 6
    pad = 4
    alto = max(-y0, y1) + pad
    im = Image.new("RGBA", (x1 - x0 + 2 * pad, 2 * alto))
    ImageDraw.Draw(im).text((pad - x0, alto), texto, font=f, fill="white", stroke_width=PALABRA_BORDE,
                            stroke_fill="black", anchor="mm")
    im = im.resize((round(im.width * PALABRA_ESTIRA), im.height), Image.LANCZOS)
    return im, (W - im.width) // 2, PALABRA_Y - alto


def mascara(w, h):
    m = Image.new("L", (w * 4, h * 4), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, w * 4 - 1, h * 4 - 1), RADIO * 4, fill=255)
    return m.resize((w, h), Image.LANCZOS)


def sombra(w, h):
    s = Image.new("L", (w + 2 * MARGEN, h + 2 * MARGEN), 0)
    ImageDraw.Draw(s).rounded_rectangle((MARGEN, MARGEN, MARGEN + w, MARGEN + h), RADIO, fill=SOMBRA_A)
    s = s.filter(ImageFilter.GaussianBlur(SOMBRA_BLUR))
    out = Image.new("RGBA", s.size, (0, 0, 0, 0))
    out.putalpha(s)
    return out


class Tarjeta:
    def __init__(self, path, e, ficha, dur, tmp):
        self.video = ficha["tipo"] == "video"
        self.dur = dur
        if self.video:
            self.w, self.h = CAJA_W, CAJA_H
            tmp.mkdir(parents=True, exist_ok=True)
            vf = f"fps={FPS},scale={CAJA_W}:{CAJA_H}:force_original_aspect_ratio=increase,crop={CAJA_W}:{CAJA_H}"
            correr(["ffmpeg", "-y", "-v", "error", "-ss", e["ss"], "-i", path, "-t", dur + 0.1, "-vf", vf,
                    "-q:v", "2", tmp / "%04d.jpg"])
            self.cuadros = sorted(tmp.glob("*.jpg"))
            if not self.cuadros:
                raise ValueError(f"{path.name}: el clip no da cuadros desde {e['ss']} s")
        else:
            im = recorte_foco(cuadro_de(path), e["foco"])
            self.w, self.h = medida(*im.size)
            self.doble = im.resize((self.w * 2, self.h * 2), Image.LANCZOS)
        self.mascara = mascara(self.w, self.h)
        self.sombra = sombra(self.w, self.h)
        self.x, self.y = (W - self.w) // 2, BASE_Y - self.h

    def cuadro(self, k):
        if self.video:
            return Image.open(self.cuadros[min(k, len(self.cuadros) - 1)]).convert("RGB")
        z = 1 + ZOOM * min(1.0, k / max(1, round(self.dur * FPS) - 1))
        bw, bh = self.doble.width / z, self.doble.height / z
        x, y = (self.doble.width - bw) / 2, (self.doble.height - bh) / 2
        return self.doble.resize((self.w, self.h), Image.BICUBIC, box=(x, y, x + bw, y + bh))

    def pegar(self, lienzo, k):
        lienzo.paste(self.sombra, (self.x - MARGEN + SOMBRA_DX, self.y - MARGEN + SOMBRA_DY), self.sombra)
        lienzo.paste(self.cuadro(k), (self.x, self.y), self.mascara)


def buscar_blender():
    """El mismo orden que render.find_blender (blender_bin, PATH y carpetas de instalación); None si no está."""
    from render import find_blender          # pipeline/render.py
    cfg = leer(SKILL / "pipeline" / "config.local.json", {})
    try:
        return find_blender(cfg.get("blender_bin", "blender"))
    except SystemExit:
        return None


def orden_fondo():
    """Cómo crear el fondo a mano con el Blender de cada sistema."""
    args = f"-b -P \"{SKILL / 'blender' / 'parkour_voxel.py'}\" -- \"{FONDO}\""
    if os.name == "nt":
        return f"correr (en PowerShell, con & delante): \"ruta/a/Blender\" {args}"
    blender = "/Applications/Blender.app/Contents/MacOS/Blender" if sys.platform == "darwin" else "ruta/a/Blender"
    return f"correr: \"{blender}\" {args}"


def fondo_de(base, meta):
    """Fondo propio (ficha «propio»); cada short arranca en otro punto."""
    path = Path(meta.get("fondo") or FONDO)
    if not path.is_file():
        blender = buscar_blender()
        if meta.get("fondo"):
            raise ValueError(f'Falta tu fondo {path}: revisa "fondo" en meta.json (o quítalo para usar el que trae el zip).')
        if not blender:
            sys.path.insert(0, str(SKILL / "setup"))
            from check import actualizar             # setup/check.py: las mismas órdenes que el chequeo
            raise ValueError(f"Falta el fondo {path}. Viene en el zip del skill; vuelve a descomprimirlo encima. "
                             f"{actualizar(SKILL)}. Para crearlo necesitas Blender 5.2 o más nuevo "
                             f"(blender.org/download) y {orden_fondo()}")
        path.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run([blender, "-b", "-P", str(SKILL / "blender" / "parkour_voxel.py"), "--", str(path)], check=True)
    usado = base / "render" / "fondo_usado.json"
    if usado.is_file() and leer(usado)["archivo"] == str(path):
        return path, leer(usado)["inicio_s"]
    puntero = path.with_suffix(".puntero")
    inicio = float(puntero.read_text(encoding="utf-8")) % duracion(path) if puntero.is_file() else 0.0
    puntero.write_text(str(round(inicio + duracion(base / "voz.wav") + 5, 2)), encoding="utf-8")
    escribir(usado, {"archivo": str(path), "inicio_s": inicio})
    return path, inicio


def codificar(salida, mbits=MAXRATE, crf=19):
    return subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                             "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf),
                             "-maxrate", mbits, "-bufsize", "44M", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                             str(salida)], stdin=subprocess.PIPE)


def renderizar(base):
    base = Path(base)
    meta = leer(base / "meta.json")
    guion = leer(base / "guion.json")
    palabras = leer(base / "palabras.json")
    ts = leer(base / "tarjetas.json")
    fallos, avisos = chequear(base)
    if fallos:
        raise ValueError("No renderizo:\n  " + "\n  ".join(fallos))
    (base / "render").mkdir(exist_ok=True)
    elec, fichas = leer_elecciones(base), candidatos(base)
    total = ts[-1]["t1"]
    n_total = round(total * FPS)
    fondo, inicio = fondo_de(base, meta)
    tmp = base / "render" / "tmp"
    cortes = [round(t["t0"] * FPS) for t in ts] + [n_total]
    uni = unidades(palabras, guion)
    cambios = [round(u["s"] * FPS) for u in uni] + [n_total]
    capas = [capa_palabra(u["texto"]) for u in uni]
    lector = subprocess.Popen(["ffmpeg", "-v", "error", "-stream_loop", "-1", "-ss", str(inicio), "-i", str(fondo),
                               "-vf", f"fps={FPS},scale={W}:{H}:force_original_aspect_ratio=increase:flags=neighbor,"
                                      f"crop={W}:{H},eq=saturation=1.15", "-frames:v", str(n_total),
                               "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    mudo = base / "render" / "mudo.mp4"
    escritor = codificar(mudo)
    frames = base / "frames"
    shutil.rmtree(frames, ignore_errors=True)
    frames.mkdir()
    t = u = 0
    actual, avisados = None, time.time()
    for k in range(n_total):
        crudo = lector.stdout.read(W * H * 3)
        if len(crudo) < W * H * 3:
            raise ValueError("el fondo se quedó sin cuadros")
        lienzo = Image.frombuffer("RGB", (W, H), crudo, "raw", "RGB", 0, 1).copy()
        while k >= cortes[t + 1]:
            t += 1
            actual = None
        while k >= cambios[u + 1]:
            u += 1
        if actual is None:
            e = elec[ts[t]["n"]]
            actual = Tarjeta(base / "medios" / e["ref"], e, fichas[e["ref"]], (cortes[t + 1] - cortes[t]) / FPS,
                             tmp / str(t))
        actual.pegar(lienzo, k - cortes[t])
        capa, x, y = capas[u]
        lienzo.paste(capa, (x, y), capa)
        escritor.stdin.write(lienzo.tobytes())
        if k == (cortes[t] + cortes[t + 1]) // 2:
            lienzo.resize((720, 1280)).save(frames / f"{t + 1:02d}.jpg", quality=88)
        if time.time() - avisados > 30:
            print(f"  cuadro {k}/{n_total}", flush=True)
            avisados = time.time()
    escritor.stdin.close()
    lector.stdout.close()
    if escritor.wait() or lector.wait() not in (0, -13, 224, 1):
        raise ValueError("ffmpeg falló al componer")
    shutil.rmtree(tmp, ignore_errors=True)
    segunda = ts[1]["t0"] if len(ts) > 1 else 0
    mix = audio.mezclar(base, total, round(segunda * FPS) / FPS, meta)
    final = base / f"{base.name}_final.mp4"
    correr(["ffmpeg", "-y", "-v", "error", "-i", mudo, "-i", mix, "-map", "0:v", "-map", "1:a", "-c:v", "copy",
            "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", final])
    mudo.unlink()
    escribir(base / "shots.json", [{"id": t["n"], "texto": t["texto"]} for t in ts])
    ahora = time.time()
    escribir(frames / "render.json", {"shots": {str(t["n"]): {"epoch": ahora, "forzado": False} for t in ts}})
    srt(base, uni, total)
    subida.escribir_subida(base)
    telefono(base, final)
    revision(base, final, ts)
    return final, avisos


def srt(base, uni, total):
    def hms(t):
        return f"{int(t // 3600):02d}:{int(t % 3600 // 60):02d}:{int(t % 60):02d},{int(round(t * 1000)) % 1000:03d}"
    fin = [u["s"] for u in uni[1:]] + [total]
    (base / "subs.srt").write_text("".join(f"{i}\n{hms(u['s'])} --> {hms(f)}\n{u['texto']}\n\n"
                                           for i, (u, f) in enumerate(zip(uni, fin), 1)), encoding="utf-8")


def telefono(base, final):
    out = base / "render" / "short_telefono.mp4"
    for crf, rate in ((25, "4500k"), (28, "3600k")):
        correr(["ffmpeg", "-y", "-v", "error", "-i", final, "-vf", "scale=1080:1920:flags=lanczos", "-c:v", "libx264",
                "-preset", "veryfast", "-crf", crf, "-maxrate", rate, "-bufsize", "8M", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", out])
        if out.stat().st_size < 24_000_000:
            break
    return out


def revision(base, final, ts):
    n = int(duracion(final)) + 1
    correr(["ffmpeg", "-y", "-v", "error", "-i", final, "-vf", f"fps=1,scale=270:480,tile=8x{-(-n // 8)}",
            "-frames:v", "1", "-q:v", "3", base / "revision.jpg"])
    celdas = [(Image.open(base / "frames" / f"{t['n']:02d}.jpg").crop((0, 190, 720, 850)), f"{t['n']}. {t['texto']}")
              for t in ts]
    hoja(celdas, base / "hoja_final.jpg", cols=4)
