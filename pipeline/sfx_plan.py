#!/usr/bin/env python3
"""W06: eventos del plan -> sfx_hits.json por reglas, con tabla por formato.

Entradas: plan.json (planos con start_s/end_s o start_word/end_word, cam_type/camara, sfx, eventos por
cuadro), words.json (para convertir palabras a segundos y colocar palabras clave) y el formato.
Salida: lista de hits {"file", "time", "gain", "tag", "motivo"} que lee mix_audio.py.

Reglas (recursos/sfx-reglas.json):
  - whoosh en cada corte (roblox, cartoon) o en cada barrido de cámara;
  - palabras clave del plano o de la voz -> SFX temático;
  - `sfx` explícito del plano y `eventos` por cuadro (3d-animado: cuadro -> SFX);
  - relleno hasta la densidad mínima del formato (roblox >= 0,85 SFX/s; cartoon >= 1 cada 4 s);
  - ganancia limitada para que el pico del SFX quede >= 6 dB bajo el pico de la voz.
"""
import sys as _sys, pathlib as _pl; _sys.path.insert(0, str(_pl.Path(__file__).resolve().parent))  # hermanos importables aunque corra con python -I
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RECURSOS = AQUI.parent / "recursos"
REGLAS = RECURSOS / "sfx-reglas.json"
SFX_DIR = RECURSOS / "sfx-cc0"


def _tls():
    """Raíces TLS extra (certifi o llavero de macOS): el Python de python.org no trae ninguna."""
    ruta = str(Path(__file__).resolve().parents[1] / "setup")
    if ruta not in sys.path:
        sys.path.append(ruta)
    from descargar_assets import contexto_tls
    return contexto_tls()


def cargar_reglas():
    return json.loads(REGLAS.read_text(encoding="utf-8"))


def perfil(formato, reglas=None, estilo=None, variante=None):
    """Perfil de audio: _defecto < sfx-reglas.json < clave `audio` del JSON del formato (la que manda).
    `estilo` y `variante` (perfil de duración, p. ej. largo) aplican sus propios cambios de `audio`."""
    reglas = reglas or cargar_reglas()
    prof = {**reglas["perfiles"]["_defecto"], **reglas["perfiles"].get(formato, {})}
    try:
        sys.path.insert(0, str(AQUI))
        import registro
        prof.update(registro.get_format(formato, estilo=estilo, perfil=variante).get("audio", {}))
    except Exception:
        pass
    return prof


def cargar_libreria(sfx_dir=SFX_DIR):
    """tag -> [rutas relativas a sfx_dir], solo archivos que existen."""
    lista = json.loads((Path(sfx_dir) / "sfx_list.json").read_text(encoding="utf-8"))
    lib = {}
    for items in lista["categories"].values():
        for it in items:
            if (Path(sfx_dir) / it["file"]).exists():
                lib.setdefault(it["tag"], []).append(it["file"])
    return lib


def licencia_de(rel):
    """CC BY si el archivo vive en sfx-ccby; propio/CC0 en el resto."""
    return "CC BY 4.0" if "sfx-ccby" in rel else "propio (CC0)"


class _Elegir:
    """Reparte los archivos de un tag en rotación para no repetir el mismo clip seguido."""
    def __init__(self, lib):
        self.lib, self.n = lib, {}

    def __call__(self, tag):
        opts = self.lib.get(tag)
        if not opts:
            return None
        i = self.n.get(tag, 0)
        self.n[tag] = i + 1
        return opts[i % len(opts)]


def _plan_tiempos(plan, palabras, duracion):
    """Devuelve [(inicio, fin, item)] con segundos, venga el plan en segundos o en índices de palabra."""
    out = []
    for i, it in enumerate(plan):
        if "start_s" in it:
            ini, fin = float(it["start_s"]), float(it.get("end_s", it["start_s"]))
        else:
            sw, ew = int(it["start_word"]), int(it.get("end_word", it["start_word"]))
            if not palabras:
                raise ValueError("el plan usa start_word y falta words.json")
            ini = float(palabras[min(sw, len(palabras) - 1)]["start"])
            fin = float(palabras[min(ew, len(palabras) - 1)]["end"])
        out.append((ini, fin, it))
    if out and not duracion:
        duracion = out[-1][1]
    return out, duracion


def construir_hits(plan, palabras, formato, duracion=None, fps=30, reglas=None, libreria=None, etiquetas=None):
    reglas = reglas or cargar_reglas()
    prof = perfil(formato, reglas)
    lib = libreria if libreria is not None else cargar_libreria()
    elegir = _Elegir(lib)
    niv = reglas["nivel_vs_voz_db"]
    off = float(prof.get("sfx_offset_db", 0))
    sep = float(reglas["separacion_min_s"])
    palabras = palabras or []
    planos, duracion = _plan_tiempos(plan, palabras, duracion)
    if palabras:
        duracion = max(duracion or 0, float(palabras[-1]["end"]))
    hits = []

    cur = {"pan": 0.0, "dist": None}

    def poner(t, tag, motivo, archivo=None, gain=None, forzar=False):
        rel = archivo or elegir(tag)
        if not rel or t < 0 or (duracion and t > duracion):
            return False
        if not forzar and any(abs(h["time"] - t) < sep and h["tag"] == tag for h in hits):
            return False
        hits.append({"file": rel, "time": round(float(t), 3), "gain": gain if gain is not None else round(niv.get(tag, -10) + off, 1),
                     "tag": tag, "motivo": motivo})
        hits[-1]["dur"] = reglas["duracion_max_s"].get(tag, reglas["duracion_max_s"]["_defecto"])
        if cur["pan"]:
            hits[-1]["pan"] = cur["pan"]
        if cur["dist"]:
            hits[-1]["dist"] = cur["dist"]
        return True

    claves = [(re.compile(p, re.I), tag) for p, tag in reglas["palabras_clave"].items()]
    for i, (ini, fin, it) in enumerate(planos):
        cam = str(it.get("camara") or it.get("cam_type") or "").lower()
        # pantalla -> panorama: x 0..1 -> (x-0.5)*0.6, fuera de pantalla +-0.5 (tope +-0.6)
        if "pan" in it:
            cur["pan"] = max(-0.6, min(0.6, float(it["pan"])))
        elif "x" in it:
            cur["pan"] = round((float(it["x"]) - 0.5) * 0.6, 3)
        else:
            cur["pan"] = 0.0
        cur["dist"] = it.get("dist")
        wpc = prof["whoosh_por_corte"]
        corte_whoosh = i > 0 and (wpc is True or (wpc and int(i * float(wpc) + 1e-9) != int((i - 1) * float(wpc) + 1e-9)))
        if corte_whoosh:
            poner(max(0.0, ini - 0.05), reglas["tag_whoosh"], f"corte {i + 1}")
        if cam in prof["whoosh_camara"] and not corte_whoosh:
            poner(ini, reglas["tag_whoosh"], f"cámara {cam} en plano {i + 1}")
        elif cam in prof["whoosh_camara"] and (fin - ini) > 1.6:   # barrido dentro del plano
            poner(ini + (fin - ini) * 0.5, reglas["tag_whoosh"], f"barrido {cam} plano {i + 1}")
        if prof.get("sfx_etiqueta") and etiquetas:        # informacional-corte: golpe suave al aparecer cada etiqueta 3D
            for u in etiquetas.get(str(i + 1), []):
                poner(ini + float(u) * (fin - ini) + 0.03, "pop", f"etiqueta en plano {i + 1}")
        for nombre in it.get("sfx") or []:
            tag = reglas["alias_sfx"].get(str(nombre).lower(), str(nombre).lower())
            ruta = nombre if "/" in str(nombre) else None
            poner(ini + 0.05, tag, f"plan: {nombre}", archivo=ruta)
        for ev in it.get("eventos") or []:
            t = float(ev["cuadro"]) / fps if "cuadro" in ev else float(ev["time"])
            nombre = str(ev["sfx"])
            tag = reglas["alias_sfx"].get(nombre.lower(), nombre.lower())
            poner(t, tag, f"evento {nombre}", archivo=nombre if "/" in nombre else None, forzar=True)
        # palabras clave: la palabra dicha manda; si no hay palabras, el texto del plano
        usados = set()
        for pw in palabras:
            if ini - 1e-6 <= float(pw["start"]) < fin:
                for rx, tag in claves:
                    if tag not in usados and rx.search(pw["word"]) and not any(
                            h["tag"] == tag and abs(h["time"] - float(pw["start"])) < 4.0 for h in hits):
                        usados.add(tag)
                        poner(pw["start"], tag, f"palabra «{pw['word']}»")
        if not palabras:
            txt = " ".join(str(it.get(k, "")) for k in ("voz", "descripcion", "description", "accion", "texto"))
            for rx, tag in claves:
                if rx.search(txt):
                    poner(ini + 0.1, tag, f"texto del plano {i + 1}")
                    break
    if prof.get("riser_remate_s") and planos:
        idx = next((i for i, (_, _, it) in enumerate(planos) if it.get("remate")), len(planos) - 1)
        t_r = planos[idx][0]
        cur["pan"], cur["dist"] = 0.0, None
        poner(max(0.0, t_r - float(prof["riser_remate_s"])), "riser", "riser en J antes del remate", forzar=True)
        poner(t_r, "impact", "golpe suave del remate", forzar=True)
    alt = float(prof.get("pan_alterno", 0) or 0)
    # relleno hasta la densidad mínima
    minimo = int(prof["densidad_min_s"] * (duracion or 0) + 0.9999)
    onsets = sorted({float(p["start"]) for p in palabras})
    rel_tags = [t for t in reglas["relleno_tags"] if t in lib] or list(lib)
    k = 0
    guard = 0
    while len(hits) < minimo and rel_tags and guard < 4 * minimo + 20:
        guard += 1
        ts = sorted([0.0] + [h["time"] for h in hits] + [duracion])
        hueco = max(zip(ts, ts[1:]), key=lambda p: p[1] - p[0])
        if hueco[1] - hueco[0] < 2 * sep:
            break
        medio = (hueco[0] + hueco[1]) / 2
        if onsets:
            medio = min(onsets, key=lambda o: abs(o - medio))
            if not hueco[0] + sep <= medio <= hueco[1] - sep:
                medio = (hueco[0] + hueco[1]) / 2
        tag = rel_tags[k % len(rel_tags)]
        k += 1
        share = float(prof.get("whoosh_share", 0) or 0)
        if share and "whoosh" in lib and sum(1 for h in hits if h["tag"] == "whoosh") < share * (len(hits) + 1):
            tag = reglas["tag_whoosh"]
        poner(medio, tag, "relleno de densidad", forzar=True)
    hits.sort(key=lambda h: h["time"])
    if alt:
        for n, h in enumerate(hits):
            if "pan" not in h:
                h["pan"] = alt if n % 2 else -alt
    marcar_heroes(hits, int(prof.get("heroes", 0)), reglas)
    return hits


def marcar_heroes(hits, n, reglas):
    """1-3 momentos más grandes: nunca se recortan bajo palabras, cerca del centro, nivel hero (`hero`)."""
    cand = [h for h in hits if h["tag"] in reglas["hero_tags"]]
    cand.sort(key=lambda h: h["gain"], reverse=True)
    for h in cand[:max(0, n)]:
        h["hero"] = True
        h["gain"] = reglas["hero_nivel_db"] + 0.0
        h["pan"] = round(h.get("pan", 0.0) * 0.5, 3)
        if h.get("dist") == "far":
            h["dist"] = "mid"


def pico_db(path):
    """Pico de muestra en dBFS (volumedetect). None si ffmpeg no lo mide."""
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af", "volumedetect", "-f", "null", "-"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    m = re.search(r"max_volume:\s*(-?[\d.]+) dB", r.stderr)
    return float(m.group(1)) if m else None


def nivel50_db(path, voz=False):
    """Nivel de los 50 ms más fuertes (RMS, dBFS) en la banda 1-4 kHz, la que decide si se entiende la voz. Para la voz: percentil 40 de las ventanas con habla.
    Sin numpy cae al pico de volumedetect."""
    try:
        import numpy as np
        r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", "16000", "-af", "highpass=f=1000,lowpass=f=4000",
                            "-f", "f32le", "-"],
                           capture_output=True)
        x = np.frombuffer(r.stdout, dtype=np.float32).astype(np.float64)
        n = 800
        k = len(x) // n
        if k == 0:
            return pico_db(path)
        rms = np.sqrt((x[:k * n].reshape(k, n) ** 2).mean(axis=1))
        rms = rms[rms > 1e-4] if voz else rms
        if not len(rms):
            return pico_db(path)
        v = np.percentile(rms, 40) if voz else rms.max()
        return float(20 * np.log10(max(v, 1e-9)))
    except ImportError:
        return pico_db(path)


def _banda_voz(voz_wav):
    """Nivel 1-4 kHz de la voz cada 50 ms (dBFS), para recortar SFX que caen sobre una palabra."""
    import numpy as np
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(voz_wav), "-ac", "1", "-ar", "16000", "-af",
                        "highpass=f=1000,lowpass=f=4000", "-f", "f32le", "-"], capture_output=True)
    x = np.frombuffer(r.stdout, dtype=np.float32).astype(np.float64)
    k = len(x) // 800
    rms = np.sqrt((x[:k * 800].reshape(k, 800) ** 2).mean(axis=1))
    return 20 * np.log10(np.maximum(rms, 1e-9))


def limitar_a_voz(hits, voz_wav, sfx_dir=SFX_DIR, margen_db=None, formato=None):
    """Nivela cada hit respecto a la voz (tabla nivel_vs_voz_db + offset del formato) y lo limita a que su
    pico quede <= pico de la voz - 6 dB. Con `formato` recalcula la ganancia desde el pico real del archivo."""
    reglas = cargar_reglas()
    margen = margen_db if margen_db is not None else float(reglas["pico_bajo_voz_db"])
    pv = pico_db(voz_wav)
    if pv is None:
        return hits
    techo = pv - margen
    off = float(perfil(formato, reglas).get("sfx_offset_db", 0)) if formato else None
    cache, cache50 = {}, {}
    pv50 = nivel50_db(voz_wav, voz=True)
    try:
        banda_voz = _banda_voz(voz_wav)
    except ImportError:
        banda_voz = None
    margen_palabra = float(reglas.get("margen_sobre_palabra_db", 11))
    for h in hits:
        f = Path(sfx_dir) / h["file"]
        if h["file"] not in cache:
            cache[h["file"]] = pico_db(f) if f.exists() else None
        p = cache[h["file"]]
        if p is not None and off is not None:
            objetivo = reglas["hero_nivel_db"] if h.get("hero") else reglas["nivel_vs_voz_db"].get(h["tag"], -10) + off
            if h["file"] not in cache50:
                cache50[h["file"]] = nivel50_db(f)
            h["gain"] = round(pv50 + objetivo - cache50[h["file"]], 1)
        if p is not None and off is not None and banda_voz is not None and not h.get("hero"):
            # recorte bajo palabra: el SFX no pasa de (voz local - margen) en 1-4 kHz; en huecos de voz no se recorta
            a = int(h["time"] / 0.05)
            b = a + max(1, int(min(h.get("dur", 1.2), 1.2) / 0.05))
            tramo = banda_voz[a:b]
            if len(tramo) and tramo.max() > pv50 - 18:
                local = float(tramo.max())
                h["gain"] = round(min(h["gain"], local - margen_palabra - cache50[h["file"]]), 1)
        if p is not None and p + h["gain"] > techo:
            h["gain"] = round(techo - p, 1)
    return hits


def creditos_ccby(hits, sfx_dir=SFX_DIR):
    """Líneas de crédito para los hits CC BY usados (lee sfx-ccby/CREDITOS.txt)."""
    usados = sorted({h["file"] for h in hits if "sfx-ccby" in h["file"]})
    if not usados:
        return ""
    txt = (Path(sfx_dir).parent / "sfx-ccby" / "CREDITOS.txt").read_text(encoding="utf-8")
    bloques = []
    for u in usados:
        nombre = u.split("sfx-ccby/")[-1]
        m = re.search(rf"^{re.escape(nombre)}\n((?:  .*\n?)+)", txt, re.M)
        bloques.append(f"{nombre}\n{m.group(1) if m else '  (ver sfx-ccby/CREDITOS.txt)'}")
    return "Efectos CC BY 4.0 usados (pon el crédito en la descripción):\n\n" + "\n".join(bloques)


def escribir(dir_short, formato=None, fps=None, voz=None):
    d = Path(dir_short)
    plan = json.loads((d / "plan.json").read_text(encoding="utf-8"))
    pal = json.loads((d / "words.json").read_text(encoding="utf-8")) if (d / "words.json").exists() else []
    meta = json.loads((d / "meta.json").read_text(encoding="utf-8")) if (d / "meta.json").exists() else {}
    formato = formato or meta.get("formato", "low-poly")
    voz = voz or next((d / n for n in ("voz_cut.wav", "voz.wav") if (d / n).exists()), None)
    dur = None
    if voz and voz.exists():
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(voz)],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        try:
            dur = float(r.stdout.strip())
        except ValueError:
            pass
    et = None
    if (d / "etiquetas.json").exists():
        try:
            et = json.loads((d / "etiquetas.json").read_text(encoding="utf-8")).get("planos")
        except ValueError:
            et = None
    hits = construir_hits(plan, pal, formato, dur, fps=fps or 30, etiquetas=et)
    if voz and voz.exists():
        limitar_a_voz(hits, voz, formato=formato)
    (d / "sfx_hits.json").write_text(json.dumps(hits, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    cred = creditos_ccby(hits)
    if cred:
        (d / "sfx_creditos.txt").write_text(cred + "\n", encoding="utf-8")
    return hits, dur


def main():
    ap = argparse.ArgumentParser(description="plan.json -> sfx_hits.json")
    ap.add_argument("short", help="carpeta del short")
    ap.add_argument("--formato")
    a = ap.parse_args()
    hits, dur = escribir(a.short, a.formato)
    print(f"{len(hits)} hits" + (f" en {dur:.1f}s ({len(hits) / dur:.2f}/s)" if dur else ""))


if __name__ == "__main__":
    main()


# ---- SFX desde texto (comando `sfx --generar`) ---------------------------------------------------
def _fish_sfx(texto, dur, out, api_base, token):
    """Herramienta de efectos de Fish (de pago por efecto). Devuelve True si escribió `out`."""
    import urllib.request
    req = urllib.request.Request(
        f"{api_base}/v1/sound-effects",
        data=json.dumps({"prompt": texto, "duration_seconds": int(max(1, round(dur)))}).encode(),
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=120, context=_tls()) as r:
            datos = r.read()
        if not datos or datos[:1] == b"{":
            return False
        Path(out).write_bytes(datos)
        return True
    except Exception:
        return False


def sfx_desde_texto(texto, out, dur=2.0, usar_fish=True, reglas=None):
    """Crea un SFX con Fish; si no hay key, saldo o red, usa la receta/clip de la biblioteca más cercano.

    Devuelve {"origen": "fish"|"receta", "archivo": ruta, "tag": ...}.
    """
    reglas = reglas or cargar_reglas()
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    if usar_fish:
        try:
            import fish_tts
            token = fish_tts.api_key()
            if token and _fish_sfx(texto, dur, out, fish_tts.load_config()["fish_api_base"], token):
                return {"origen": "fish", "archivo": str(out), "tag": None}
        except Exception:
            pass
    tag = next((t for p, t in reglas["palabras_clave"].items() if re.search(p, texto, re.I)), None)
    tag = tag or reglas["alias_sfx"].get(texto.strip().lower().split()[0] if texto.strip() else "", None) or "whoosh"
    lib = cargar_libreria()
    rel = (lib.get(tag) or lib.get("whoosh") or next(iter(lib.values())))[0]
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(SFX_DIR / rel), "-t", str(dur), "-ar", "48000",
                    str(out)], check=True)
    return {"origen": "receta", "archivo": str(out), "tag": tag, "base": rel}
