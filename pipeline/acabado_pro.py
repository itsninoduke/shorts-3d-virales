#!/usr/bin/env python3
"""Acabado del cartoon pro: junta los planos, monta franjas, revela, pone subtítulos y codifica.

  python3 pipeline/acabado_pro.py <carpeta de cuadros> <words.json> <mezcla.wav> -o final.mp4 [--ancho 1440] [--resalta "frase"]

La carpeta trae <plano>/<cuadro global>.png y `planos.json` (lo escribe blender/pro/render_pro.py). Los planos que
llevan `franja` comparten tramo: cada uno es una tira horizontal que entra por un lado con borde de tinta inclinado.
"""
import argparse, json, math, os, subprocess, sys
from multiprocessing import Pool
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
from toon import subs as estilo
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

FPS = 30
TINTA = (20, 14, 26)                                # RGB
# clima: saturación, contraste, resplandor, umbral del resplandor, viñeta
REVELADO = {"dia": (1.10, .10, .22, .80, .20), "manana": (1.09, .10, .24, .80, .20), "tarde": (1.08, .08, .42, .66, .26),
            "anochecer": (1.10, .07, .60, .52, .28), "furia": (1.10, .10, .45, .62, .30),
            "noche": (1.10, .06, .55, .55, .28)}


# ------------------------------------------------------------------ imagen
def revelar(a, clima, cuadro):
    """Resplandor en dos radios, curva suave, saturación, viñeta y grano fino. `a`: float RGB 0-1."""
    sat, con, luz, um, vin = REVELADO.get(clima, REVELADO["dia"])
    h, w = a.shape[:2]
    p = cv2.resize(a, (w // 4, h // 4), interpolation=cv2.INTER_AREA)
    y = p.max(-1, keepdims=True)
    b = p * np.clip((y - um) / (1 - um), 0, 1) ** 1.5
    r = cv2.GaussianBlur(b, (0, 0), w / 4 / 95) * .55 + cv2.GaussianBlur(b, (0, 0), w / 4 / 26) * .45
    r = cv2.resize(r, (w, h), interpolation=cv2.INTER_LINEAR) * luz
    a = 1 - (1 - a) * (1 - np.clip(r, 0, 1))        # suma en pantalla: nunca quema de golpe
    a = a + con * (a - .5) * (1 - np.abs(2 * a - 1)) * 1.6
    g = (a @ np.array([.2126, .7152, .0722], np.float32))[..., None]
    a = g + (a - g) * sat
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    d = ((xx / w - .5) / .72) ** 2 + ((yy / h - .5) / .70) ** 2
    a = a * (1 - vin * np.clip(d - .18, 0, 1) ** 1.25)[..., None]
    n = np.random.default_rng(cuadro).standard_normal((h // 2, w // 2)).astype(np.float32)
    n = cv2.resize(n, (w, h), interpolation=cv2.INTER_LINEAR)
    return np.clip(a + (n * .0075 * (.35 + .65 * (1 - np.abs(2 * g[..., 0] - 1))))[..., None], 0, 1)


def afilar(a, fuerza=.38, radio=1.15):
    return np.clip(a + (a - cv2.GaussianBlur(a, (0, 0), radio)) * fuerza, 0, 1)


def leer(ruta, w, h):
    a = np.asarray(Image.open(ruta).convert("RGB"))
    if (a.shape[1], a.shape[0]) != (w, h):
        a = cv2.resize(a, (w, h), interpolation=cv2.INTER_LANCZOS4 if a.shape[1] < w else cv2.INTER_AREA)
    return a.astype(np.float32) / 255


def frenada(u):
    """0 -> 1 con un rebote corto al llegar."""
    if u <= 0: return 0.
    if u >= 1: return 1.
    return 1 + 1.9 * (u - 1) ** 3 + .9 * (u - 1) ** 2


def franjas(base, cuadro, seg, fr, tam):
    """Apila las tiras sobre el último cuadro del plano anterior, apagado y borroso."""
    w, h = tam
    e = w / 1080
    f = cv2.GaussianBlur(base, (0, 0), 14 * e) * np.array([.30, .32, .48], np.float32)
    k = len(fr); alto = h / k; sesgo = 24 * e; borde = 9 * e
    lam = np.zeros((h, w), np.float32)
    for i, (id_, ruta, entra, lado) in enumerate(fr):
        u = frenada((seg - entra) / .20)
        if u <= 0: continue
        dx = (1 - u) * w * 1.15 * lado
        t = Image.open(ruta).convert("RGB")
        hh = round(w * t.height / t.width)
        img = np.asarray(t.resize((w, hh), Image.LANCZOS)).astype(np.float32) / 255
        y0 = (i + .5) * alto - hh / 2
        lienzo = cv2.warpAffine(img, np.float32([[1, 0, dx], [0, 1, y0]]), (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        s = sesgo if i % 2 else -sesgo                                            # bordes inclinados que alternan
        arr = -9e3 if i == 0 else i * alto; aba = 9e3 if i == k - 1 else (i + 1) * alto
        s0, s1 = (0 if i == 0 else (sesgo if (i - 1) % 2 else -sesgo)), (0 if i == k - 1 else s)
        pol = np.array([(dx, arr - s0), (w + dx, arr + s0), (w + dx, aba + s1), (dx, aba - s1)], np.float32)
        m = np.zeros((h, w), np.uint8); cv2.fillPoly(m, [np.round(pol * 16).astype(np.int32)], 255, cv2.LINE_AA, 4)
        m = m.astype(np.float32)[..., None] / 255
        f = f * (1 - m) + lienzo * m
        q = np.zeros((h, w), np.uint8); cv2.polylines(q, [np.round(pol * 16).astype(np.int32)], True, 255, max(1, round(borde * 1.6)), cv2.LINE_AA, 4)
        q = q.astype(np.float32)[..., None] / 255
        f = f * (1 - q) + np.array(TINTA, np.float32) / 255 * q
    return f


def parpadeo(a, seg, corte, cierra=.13, abre=.20):
    """Párpados de tinta que se cierran justo en `corte` y se abren sobre el plano siguiente. Un solo cuadro queda cerrado: con dos, el gate lo lee como un hueco negro."""
    if not corte - cierra < seg < corte + abre: return a
    u = (corte - seg) / cierra if seg < corte else (seg - corte) / abre            # 0 cerrado, 1 abierto
    u = u ** .8 if seg < corte else u ** .85
    h, w = a.shape[:2]
    x = np.linspace(-1, 1, w, dtype=np.float32); y = np.arange(h, dtype=np.float32)[:, None]
    arco = 1 - .62 * x ** 2
    arr, aba = h * (.50 - u * 1.02 * arco - .02 * (1 - x ** 2)), h * (.50 + u * .94 * arco - .02 * (1 - x ** 2))
    m = np.clip((y - arr) / (w * .006), 0, 1) * np.clip((aba - y) / (w * .006), 0, 1)
    som = np.clip((y - arr) / (h * .13), 0, 1) * np.clip((aba - y) / (h * .13), 0, 1)  # sombra de pestañas
    m = (m * (.45 + .55 * som))[..., None]
    return a * m + np.array(TINTA, np.float32) / 255 * (1 - m)


# ------------------------------------------------------------------ subtítulos
def grupos(palabras, resalta=()):
    """1-2 palabras sin cruzar puntuación; cada grupo dura hasta el siguiente si la pausa es corta."""
    ws = [{"w": str(p.get("word", p.get("w"))).strip(), "s": float(p.get("start", p.get("s"))), "e": float(p.get("end", p.get("e")))} for p in palabras]
    tr = estilo.trozos(ws)
    for a, b in zip(tr, tr[1:]):
        if b["t0"] - a["t1"] <= .34: a["t1"] = b["t0"]
    limpia = lambda t: "".join(c for c in t.lower() if c.isalnum() or c == " ").split()
    frases = [limpia(x) for x in resalta]
    todas = [(i, p) for i, t in enumerate(tr) for p in limpia(t["texto"])]
    for f in frases:
        for j in range(len(todas) - len(f) + 1):
            if [p for _, p in todas[j:j + len(f)]] == f:
                for i, _ in todas[j:j + len(f)]: tr[i]["color"] = (255, 214, 64)
    return tr


def capa_texto(w, h, texto, color=(255, 255, 255)):
    """Texto recortado RGBA y su centro. Blanco (o el color dado) con contorno y sombra de tinta."""
    p = estilo.perfil(w); cara = ImageFont.truetype(p["fuente"], p["tamano"])
    ancho = lambda c: sum(c.getlength(x) + p["espaciado"] for x in texto) - p["espaciado"]
    while ancho(cara) > w * .88: cara = ImageFont.truetype(p["fuente"], cara.size - 2)
    m = p["contorno"] * 3
    W, H = int(ancho(cara)) + 2 * m, int(cara.size * 1.45) + 2 * m
    im = Image.new("RGBA", (W, H), (*TINTA, 0)); d = ImageDraw.Draw(im); y = m + cara.size
    for dx, dy in (p["sombra"], (0, 0)):
        x = m + dx
        for c in texto:
            d.text((x, y + dy), c, font=cara, fill=TINTA, anchor="ls", stroke_width=p["contorno"], stroke_fill=TINTA); x += cara.getlength(c) + p["espaciado"]
    x = m
    for c in texto:
        d.text((x, y), c, font=cara, fill=color, anchor="ls"); x += cara.getlength(c) + p["espaciado"]
    return im, (W / 2, y - cara.size * .36), h * p["base_y"] - cara.size * .36


GOLPE = (.80, 1.07, 1.02)                                                        # escala de los tres primeros cuadros


def poner_texto(a, tr, seg, cache={}):
    h, w = a.shape[:2]
    t = next((x for x in tr if x["t0"] <= seg < x["t1"]), None)
    if t is None: return a
    k = int((seg - t["t0"]) * FPS + 1e-6); e = GOLPE[k] if k < len(GOLPE) else 1.
    cl = (t["texto"], w, t.get("color"))
    if cl not in cache: cache.clear(); cache[cl] = capa_texto(w, h, t["texto"], t.get("color", (255, 255, 255)))
    im, (cx, cy), yc = cache[cl]
    if e != 1.: im, cx, cy = im.resize((round(im.width * e), round(im.height * e)), Image.LANCZOS), cx * e, cy * e
    x0, y0 = round(w / 2 - cx), round(yc - cy)
    X0, Y0, X1, Y1 = max(x0, 0), max(y0, 0), min(x0 + im.width, w), min(y0 + im.height, h)
    q = np.asarray(im).astype(np.float32)[Y0 - y0:Y1 - y0, X0 - x0:X1 - x0] / 255
    al = q[..., 3:]
    a[Y0:Y1, X0:X1] = a[Y0:Y1, X0:X1] * (1 - al) + q[..., :3] * al
    return a


# ------------------------------------------------------------------ montaje
def guion(carpeta):
    """Lista de cuadros: [(cuadro, id, ruta | [franjas], clima, base)]"""
    pl = json.loads((carpeta / "planos.json").read_text(encoding="utf-8"))
    sueltos = {i: p for i, p in pl.items() if not p.get("franja")}
    tiras = {i: p for i, p in pl.items() if p.get("franja")}
    out, falta = {}, []
    for i, p in sorted(sueltos.items(), key=lambda x: x[1]["g0"]):
        for g in range(p["g0"], p["g0"] + p["n"]):
            r = carpeta / i / f"{g:05d}.png"
            if not r.exists(): falta.append(str(r))
            out[g] = (g, i, str(r), p["clima"], None)
    bloques = {}                                     # una película puede tener varias pantallas partidas
    for i, p in tiras.items(): bloques.setdefault((p["g0"], p["n"]), []).append((i, p))
    for (g0, n), bloque in sorted(bloques.items()):
        o = sorted(bloque, key=lambda x: x[1]["franja"][0])
        base = out[g0 - 1][2]
        for g in range(g0, g0 + n):
            fr = [(i, str(carpeta / i / f"{g:05d}.png"), p["franja"][1], p["franja"][2]) for i, p in o]
            falta += [x[1] for x in fr if not Path(x[1]).exists()]
            out[g] = (g, "+".join(i for i, _ in o), fr, o[0][1]["clima"], base)
    gs = sorted(out)
    if gs != list(range(len(gs))): raise SystemExit(f"Huecos en la línea de tiempo: {sorted(set(range(gs[-1] + 1)) - set(gs))[:20]}")
    return [out[g] for g in gs], falta


def rellenar(lista):
    """Borrador con un cuadro de cada tres: los que faltan repiten el anterior de su mismo plano o de su misma tira."""
    ult, out = {}, []
    def hay(clave, ruta):
        if Path(ruta).exists(): ult[clave] = ruta
        elif clave not in ult:
            ult[clave] = next(iter(sorted(str(q) for q in Path(ruta).parent.glob("*.png"))), None) or ult.get("") or ruta
        ult[""] = ult[clave]
        return ult[clave]
    for g, i, ruta, clima, base in lista:
        if isinstance(ruta, list): ruta = [(k, hay(k, r), a, b) for k, r, a, b in ruta]
        else: ruta = hay(i, ruta)
        if base is not None: base = hay(Path(base).parent.name, base)
        out.append((g, i, ruta, clima, base))
    return out


def cuadro(x):
    (g, id_, ruta, clima, base), (w, h), tr, limpio, cortes = x
    seg = g / FPS
    a = franjas(leer(base, w, h), g, seg, ruta, (w, h)) if isinstance(ruta, list) else leer(ruta, w, h)
    a = afilar(revelar(a, clima, g))
    for c in cortes: a = parpadeo(a, seg, c)
    if not limpio: a = poner_texto(a, tr, seg)
    return (a * 255 + .5).astype(np.uint8).tobytes()


def escribir_png(ruta, img):
    """cv2.imwrite no escribe (y no avisa) si la ruta lleva acentos o ñ en Windows."""
    ok, buf = cv2.imencode(".png", img)
    if not ok:
        raise OSError(f"No pude codificar {ruta}")
    buf.tofile(str(ruta))


def foto(x):
    """El mismo cuadro del montaje, sin subtítulos, para la hoja de revisión."""
    fila, tam, cortes, carpeta = x
    b = np.frombuffer(cuadro((fila, tam, [], True, cortes)), np.uint8).reshape(tam[1], tam[0], 3)
    if tam[0] > 900: b = cv2.resize(b, (900, 1600), interpolation=cv2.INTER_AREA)       # de la caja vuelve uno por plano: que quepa en la subida
    escribir_png(Path(carpeta) / f"frame_{fila[0] + 1:05d}.png", b[..., ::-1])


def srt(palabras, ruta):
    """Subtítulos por frase para YouTube: hasta 42 letras por línea, corta en la puntuación."""
    ws = [(str(p.get("word", p.get("w"))).strip(), float(p.get("start", p.get("s"))), float(p.get("end", p.get("e")))) for p in palabras]
    fr, cur = [], []
    for w in ws:
        if cur and (len(" ".join(x[0] for x in cur)) + 1 + len(w[0]) > 42): fr.append(cur); cur = []
        cur.append(w)
        if w[0][-1] in ".?!" or (w[0][-1] in ",;:" and len(" ".join(x[0] for x in cur)) > 22): fr.append(cur); cur = []
    if cur: fr.append(cur)
    f = lambda s: f"{int(s // 3600):02d}:{int(s % 3600 // 60):02d}:{int(s % 60):02d},{round(s % 1 * 1000) % 1000:03d}"
    fin = [min(b[0][1], a[-1][2] + .35) for a, b in zip(fr, fr[1:])] + [fr[-1][-1][2] + .3]
    Path(ruta).write_text("\n".join(f"{i + 1}\n{f(x[0][1])} --> {f(t)}\n{' '.join(q[0] for q in x)}\n" for i, (x, t) in enumerate(zip(fr, fin))), encoding="utf-8")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("carpeta", type=Path); p.add_argument("palabras", type=Path); p.add_argument("mezcla", type=Path)
    p.add_argument("-o", "--salida", type=Path, required=True); p.add_argument("--ancho", type=int, default=1440); p.add_argument("--crf", type=int, default=16)
    p.add_argument("--resalta", action="append", default=[], help="frase que va en amarillo"); p.add_argument("--limpio", action="store_true", help="sin subtítulos quemados")
    p.add_argument("--parpadeo", type=float, action="append", default=[], help="segundo de un corte que se cubre con un parpadeo")
    p.add_argument("--desde", type=float, default=0); p.add_argument("--hasta", type=float, default=1e9); p.add_argument("--procesos", type=int, default=os.cpu_count()); p.add_argument("--tolera", action="store_true", help="repite el cuadro anterior si falta uno")
    p.add_argument("--fotos", default="", help="cuadros (desde 1) que además se guardan sin subtítulos como <carpeta>/frame_NNNNN.png, para la revisión")
    a = p.parse_args()
    lista, falta = guion(a.carpeta)
    if falta and not a.tolera: raise SystemExit(f"Faltan {len(falta)} cuadros: {falta[:5]}")
    if falta: lista = rellenar(lista)
    ws = json.loads(a.palabras.read_text(encoding="utf-8")); ws = ws.get("words", ws) if isinstance(ws, dict) else ws
    tr = grupos(ws, a.resalta); er = estilo.validar(tr)
    if er: print("AVISO subtítulos:", er[:4])
    w = a.ancho; h = w * 16 // 9
    total = len(lista); lista = [x for x in lista if a.desde <= x[0] / FPS < a.hasta]
    a.salida.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(FPS), "-i", "pipe:0", "-ss", str(max(a.desde, 0)), "-i", str(a.mezcla), "-map", "0:v", "-map", "1:a",
           "-c:v", "libx264", "-preset", "slow", "-crf", str(a.crf), "-maxrate", "45M", "-bufsize", "90M", "-pix_fmt", "yuv420p", "-vf", "scale=out_color_matrix=bt709:out_range=tv,setparams=colorspace=bt709:color_primaries=bt709:color_trc=bt709",
           "-c:a", "aac", "-b:a", "320k", "-ar", "48000", "-t", f"{len(lista) / FPS:.4f}", "-movflags", "+faststart", str(a.salida)]
    cmd.remove("-nostdin"); q = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    with Pool(a.procesos) as po:
        for b in po.imap(cuadro, ((x, (w, h), tr, a.limpio, a.parpadeo) for x in lista), chunksize=2): q.stdin.write(b)
    q.stdin.close()
    if q.wait(): raise SystemExit("ffmpeg falló")
    if not a.limpio: srt(ws, a.salida.with_suffix(".srt"))
    fotos = {int(x) - 1 for x in a.fotos.split(",") if x.strip()}
    with Pool(a.procesos) as po: po.map(foto, [(x, (w, h), a.parpadeo, a.carpeta) for x in lista if x[0] in fotos], chunksize=1)
    print(f"PASA {a.salida} {len(lista)}/{total} cuadros {w}x{h}, {len(tr)} subtítulos")


if __name__ == "__main__":
    main()
