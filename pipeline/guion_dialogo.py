#!/usr/bin/env python3
"""W06: guion con varios personajes -> voces por personaje y `speaker` en words.json.

Formato del guion (say.txt):
    >> MAMA: "Hijo, a cenar."
    >> NOOB: "Cinco minutos más."
    Una línea sin «>>» sigue con el último personaje (o NARRADOR si es la primera).
voces.json (junto al guion):
    {"MAMA": {"voice_id": "...", "efecto": null}, "HACKER": {"voice_id": "...", "efecto": "distorsion"}}
Efectos: distorsion (roblox G3, voz de hacker), crujiente (micro barato), robot, radio.
"""
import difflib
import json
import re
import subprocess
import sys
import unicodedata
from pathlib import Path

LINEA = re.compile(r"^\s*>>\s*([^:]+?)\s*:\s*(.*)$")
GAP_S = 0.12

EFECTOS = {
    "distorsion": "asetrate=44100*0.88,aresample=44100,aecho=0.8:0.7:18:0.5,acrusher=bits=8:mode=log:aa=1,highpass=f=120,lowpass=f=5500",
    "crujiente": "highpass=f=250," + ",".join(["lowpass=f=3300:poles=2"] * 6),
    "robot": "afftfilt=real='hypot(re,im)*cos(0)':imag='hypot(re,im)*sin(0)':win_size=512:overlap=0.75",
    "radio": "highpass=f=400,lowpass=f=3000,acrusher=bits=10:mode=lin:aa=1",
}


def cadena_voz(nombre):
    """Cadena de filtros ffmpeg (entrada y salida de audio) para un efecto de voz con nombre.

    internet_viejo: video viejo de internet, intensidad 0,7 (low-poly). Paso alto 92 Hz, graves recortados,
    realce de medios, compresión, saturación tanh, exciter de agudos, muesca a 5,65 kHz, limitador y mono.
    """
    if nombre == "internet_viejo":
        return (",".join([
            "highpass=f=92:poles=2", "bass=g=-6.3:f=220",
            "equalizer=f=500:t=q:w=1.4:g=-3.1", "equalizer=f=1000:t=q:w=1.0:g=6.3",
            "equalizer=f=2000:t=q:w=1.4:g=3.7", "equalizer=f=3500:t=q:w=1.4:g=2.8",
            "acompressor=threshold=0.1:ratio=4:attack=5:release=60:makeup=1.26",
            "volume=4.2dB", "asoftclip=type=tanh:threshold=0.7", "volume=-4.2dB",
            # exciter propio: agudos saturados mezclados en pequeña cantidad
            "asplit=2[ex_a][ex_b];[ex_b]highpass=f=6500,volume=8.5dB,asoftclip=type=tanh,lowpass=f=16000,volume=-26dB[ex_c];"
            "[ex_a][ex_c]amix=inputs=2:normalize=0",
            "equalizer=f=5650:t=q:w=2.0:g=-12.6", "treble=g=1.05:f=9000",
            "alimiter=limit=0.89", "pan=mono|c0=c0"]))
    if nombre in EFECTOS:
        return EFECTOS[nombre]
    raise ValueError(f"efecto de voz desconocido: {nombre}")


def es_fuerte(texto):
    """Línea fuerte (roblox): termina en «!» o lleva «¡»; sube 2 dB."""
    t = texto.strip()
    return t.endswith("!") or "¡" in t


def _norm(t):
    t = unicodedata.normalize("NFD", t.lower())
    return re.sub(r"[^a-z0-9ñ]", "", "".join(c for c in t if unicodedata.category(c) != "Mn"))


def parsear(texto):
    """-> [{"speaker", "texto"}]. Quita comillas y notas (#)."""
    segs, actual = [], "NARRADOR"
    for linea in texto.splitlines():
        if not linea.strip() or linea.strip().startswith("#"):
            continue
        m = LINEA.match(linea)
        if m:
            actual, resto = m.group(1).strip().upper(), m.group(2).strip()
        else:
            resto = linea.strip()
        resto = resto.strip().strip('"“”«»').strip()
        if resto:
            segs.append({"speaker": actual, "texto": resto})
    return segs


def es_dialogo(texto):
    return any(LINEA.match(l) for l in texto.splitlines())


def personajes(segs):
    out = []
    for s in segs:
        if s["speaker"] not in out:
            out.append(s["speaker"])
    return out


def cargar_voces(carpeta, segs, defecto_voice_id):
    """voces.json del short; los personajes sin entrada usan la voz por defecto. Devuelve y escribe."""
    ruta = Path(carpeta) / "voces.json"
    voces = json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else {}
    cambio = False
    for p in personajes(segs):
        if p not in voces:
            voces[p] = {"voice_id": defecto_voice_id, "efecto": None}
            cambio = True
    if cambio or not ruta.exists():
        ruta.write_text(json.dumps(voces, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return voces


def _dur(wav):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(wav)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    return float(r.stdout.strip())


def _lufs(wav):
    r = subprocess.run(["ffmpeg", "-i", str(wav), "-af", "ebur128=peak=true", "-f", "null", "-"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    m = re.findall(r"I:\s*(-?[\d.]+) LUFS", r.stderr)
    return float(m[-1]) if m else None


def sintetizar(segs, voces, carpeta, tts, out_wav, narrador="NARRADOR"):
    """Genera un trozo por frase con la voz de su personaje, aplica el efecto y los une en out_wav.

    `tts(texto, voice_id, ruta_wav)` es la llamada a Fish (inyectada para poder probar sin red).
    Las líneas de personaje entran con 0,12 s de aire a cada lado, igualan su sonoridad a la del narrador
    (+2 dB si son «fuertes») y quedan con pico <= -1 dBFS. Escribe voz_segmentos.json y devuelve la lista.
    """
    carpeta = Path(carpeta)
    tmp = carpeta / "_voz_trozos"
    tmp.mkdir(exist_ok=True)
    lista, t = [], 0.0
    aire = tmp / "aire.wav"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono",
                    "-t", str(GAP_S), str(aire)], check=True)
    narr = narrador if any(s["speaker"] == narrador for s in segs) else segs[0]["speaker"]
    crudos = []
    for i, s in enumerate(segs):
        raw = tmp / f"{i:03d}_raw.wav"
        tts(s["texto"], voces[s["speaker"]]["voice_id"], raw)
        crudos.append(raw)
    ref = [x for x in (_lufs(r) for r, s in zip(crudos, segs) if s["speaker"] == narr) if x is not None]
    ref_lufs = sum(ref) / len(ref) if ref else None
    trozos = []
    for i, (s, raw) in enumerate(zip(segs, crudos)):
        final = tmp / f"{i:03d}.wav"
        ef = voces[s["speaker"]].get("efecto")
        cadena = "aresample=44100,aformat=channel_layouts=mono" + (f",{cadena_voz(ef)}" if ef else "")
        fuerte = es_fuerte(s["texto"])
        if s["speaker"] != narr:
            propio = _lufs(raw)
            ajuste = (ref_lufs - propio) if (ref_lufs is not None and propio is not None) else 0.0
            cadena += f",volume={ajuste + (2.0 if fuerte else 0.0):.2f}dB,alimiter=limit=0.89"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(raw), "-af", cadena, "-ar", "44100", str(final)],
                       check=True)
        d = _dur(final)
        personaje = s["speaker"] != narr
        if personaje:
            trozos.append(aire)
            t += GAP_S
        lista.append({"speaker": s["speaker"], "texto": s["texto"], "fuerte": fuerte, "start": round(t, 3), "end": round(t + d, 3)})
        t += d
        trozos.append(final)
        if personaje:
            trozos.append(aire)
            t += GAP_S
    concat = tmp / "lista.txt"
    # solo el nombre: ffmpeg lo resuelve junto a la lista, así un apóstrofo en la carpeta no corta la ruta
    concat.write_text("".join(f"file '{p.name}'\n" for p in trozos), encoding="utf-8")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(concat),
                    "-ar", "44100", str(out_wav)], check=True)
    (carpeta / "voz_segmentos.json").write_text(json.dumps(lista, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return lista


def asignar_speakers(palabras, segs):
    """Pone `speaker` en el 100 % de las palabras alineando los tokens del guion con los de Whisper."""
    esperado = []   # (token normalizado, speaker, fuerte)
    for s in segs:
        for tok in s["texto"].split():
            n = _norm(tok)
            if n:
                esperado.append((n, s["speaker"], es_fuerte(s["texto"])))
    tokens = [_norm(p["word"]) for p in palabras]
    sm = difflib.SequenceMatcher(None, [e[0] for e in esperado], tokens, autojunk=False)
    asignado = [None] * len(palabras)
    fuerte = [False] * len(palabras)
    for a, b, n in sm.get_matching_blocks():
        for k in range(n):
            asignado[b + k] = esperado[a + k][1]
            fuerte[b + k] = esperado[a + k][2]
    # huecos: el del vecino anterior; si es el principio, el siguiente asignado; si no hay, el primer personaje
    previo = None
    for i, v in enumerate(asignado):
        if v is None:
            asignado[i] = previo
        else:
            previo = v
    sig = None
    for i in range(len(asignado) - 1, -1, -1):
        if asignado[i] is None:
            asignado[i] = sig
        else:
            sig = asignado[i]
    for p, v, f in zip(palabras, asignado, fuerte):
        p["speaker"] = v or (segs[0]["speaker"] if segs else "NARRADOR")
        p["fuerte"] = bool(f)
    return palabras


def aplicar_a_carpeta(carpeta):
    d = Path(carpeta)
    texto = (d / "say.txt").read_text(encoding="utf-8")
    segs = parsear(texto)
    ruta = d / "words.json"
    pal = json.loads(ruta.read_text(encoding="utf-8"))
    asignar_speakers(pal, segs)
    ruta.write_text(json.dumps(pal, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return pal


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("uso: guion_dialogo.py <carpeta-del-short>   (pone speaker en words.json)")
    pal = aplicar_a_carpeta(sys.argv[1])
    print(f"speaker en {sum(1 for p in pal if p.get('speaker'))}/{len(pal)} palabras")
