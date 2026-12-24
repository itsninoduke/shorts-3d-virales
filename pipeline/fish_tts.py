#!/usr/bin/env python3
"""Texto ES -> voz.wav via Fish Audio. Punto único de voz del canal faceless."""
import sys as _sys, pathlib as _pl; _sys.path.insert(0, str(_pl.Path(__file__).resolve().parent))  # hermanos importables aunque corra con python -I
import argparse
import json
import os
import ssl
import sys
import urllib.request
import urllib.error
from pathlib import Path
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
PY = f'"{sys.executable}"' if os.name == "nt" else "python3"   # en Windows, el Python que está corriendo
PS = " (en PowerShell, pon & delante)" if os.name == "nt" else ""   # la orden empieza por una ruta entre comillas

CONFIG = Path(__file__).resolve().parent / "config.json"


def load_config():
    """Lee config.json y, si existe, config.local.json (privado, no va en el zip).

    El voice_id y el modelo se resuelven en este orden:
      1. variables de entorno FISH_VOICE_ID / FISH_MODEL
      2. config.local.json (fish_voice_id / fish_model) junto a config.json
      3. config.json
    """
    if not CONFIG.exists():
        sys.exit(f"Falta {CONFIG}")
    cfg = json.loads(CONFIG.read_text(encoding="utf-8-sig"))
    local = CONFIG.with_name("config.local.json")
    if local.exists():
        cfg.update(json.loads(local.read_text(encoding="utf-8-sig")))
    if os.environ.get("FISH_VOICE_ID"):
        cfg["fish_voice_id"] = os.environ["FISH_VOICE_ID"].strip()
    if os.environ.get("FISH_MODEL"):
        cfg["fish_model"] = os.environ["FISH_MODEL"].strip()
    if os.environ.get("FISH_SPEED"):
        cfg["fish_speed"] = float(os.environ["FISH_SPEED"])
    return cfg


ENV_FILE = CONFIG.parent.parent / ".env"   # .env en la raíz del skill (privado, fuera del zip)


def api_key() -> str:
    """FISH_API_KEY del entorno o del .env de la skill. Nunca se imprime."""
    token = os.environ.get("FISH_API_KEY", "").strip()
    if not token and ENV_FILE.exists():
        for line in ENV_FILE.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if line.startswith("export "):
                line = line[len("export "):].strip()
            if line.startswith(("FISH_API_KEY=", "FISH_TOKEN=")):
                token = line.split("=", 1)[1].strip().strip("'\"")
                break
    return token


def faltan_datos(cfg: dict) -> list[str]:
    """Qué dato privado de Fish falta, con dónde conseguirlo y dónde ponerlo."""
    falta = []
    if not api_key():
        falta.append("Falta la API key de Fish Audio: créala en fish.audio (menú API Keys). Luego expórtala "
                     "como variable de entorno FISH_API_KEY o crea el archivo "
                     f"{ENV_FILE} con una línea FISH_API_KEY=tu_key")
    if not cfg.get("fish_voice_id"):
        falta.append("Falta el voice id de tu voz clonada: cópialo de la página de tu voz en fish.audio. "
                     "Luego expórtalo como FISH_VOICE_ID o crea "
                     f"{CONFIG.with_name('config.local.json')} con "
                     '{"fish_voice_id": "tu_voice_id"}')
    return falta


def _tls():
    """Raíces TLS extra (certifi o llavero de macOS): el Python de python.org no trae ninguna."""
    ruta = str(Path(__file__).resolve().parents[1] / "setup")
    if ruta not in sys.path:
        sys.path.append(ruta)
    from descargar_assets import contexto_tls
    return contexto_tls()


def fish_tts(text: str, voice_id: str, out_path: Path, api_base: str, model: str = "",
             speed: float = 1.0):
    """Llama a Fish Audio TTS y guarda el wav."""
    token = api_key()

    payload = json.dumps({
        "text": text,
        "reference_id": voice_id,
        "format": "wav",
        "latency": "normal",
        # speed < 1 genera la voz más pausada (no es time-stretch posterior).
        **({"prosody": {"speed": speed, "volume": 0}} if speed and speed != 1.0 else {}),
    }).encode()

    req = urllib.request.Request(
        f"{api_base}/v1/tts",
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            **({"model": model} if model else {}),
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=120, context=_tls()) as resp:
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_bytes(resp.read())
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")[:500]
        if e.code in (401, 403):
            sys.exit(f"Fish Audio rechazó la API key (error {e.code}). Revisa que FISH_API_KEY sea "
                     "la key completa y vigente de fish.audio (menú API Keys).")
        if e.code == 402:
            sys.exit("Fish Audio dice que no tienes saldo o plan suficiente (error 402). "
                     "Revisa tu cuenta en fish.audio.")
        sys.exit(f"Fish TTS error {e.code}: {body}")
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        if isinstance(getattr(e, "reason", e), ssl.SSLCertVerificationError):
            sys.exit(f"No pude verificar el certificado de Fish Audio ({api_base}): no es falta de internet. En Mac, corre "
                     "«Install Certificates.command» (carpeta Python 3.x en Aplicaciones) y repite `voz`.")
        sys.exit(f"No pude conectar con Fish Audio ({api_base}): {getattr(e, 'reason', e)}. "
                 "Revisa tu conexión a internet y vuelve a correr `voz`.")

    size_kb = out_path.stat().st_size / 1024
    print(f"voz guardada: {out_path} ({size_kb:.0f} KB)")


def tts_a_wav(texto, voice_id, out, cfg):
    """Un trozo de texto con una voz concreta; usado por el modo diálogo."""
    fish_tts(texto, voice_id, Path(out), cfg["fish_api_base"], cfg.get("fish_model", ""),
             float(cfg.get("fish_speed", 1.0)))


def voz_propia(archivo, out):
    """--voz-propia: usa tu propia grabación en vez de Fish (se pasa a wav mono 44,1 kHz)."""
    import subprocess
    src = Path(archivo)
    if not src.exists():
        sys.exit(f"No existe tu grabación: {src}")
    out.parent.mkdir(parents=True, exist_ok=True)
    r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-vn", "-ac", "1", "-ar", "44100",
                        str(out)], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        sys.exit(f"No pude leer tu grabación con ffmpeg: {r.stderr[-300:]}")
    print(f"voz propia lista: {out} (desde {src.name}; no se gastó Fish)")


MARCA_PRUEBA = "voz_prueba.json"   # mientras exista, finish_gate no sella nada: la voz no es la tuya


def _voz_sistema(texto: str, out: Path) -> str:
    """Voz local y sin red, escrita a archivo (no suena por los parlantes). Devuelve el motor usado o "" si no hay."""
    import shutil
    import subprocess
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        txt, crudo = Path(tmp) / "guion.txt", Path(tmp) / "voz.aiff"
        txt.write_text(texto, encoding="utf-8")
        motor, cmd, env = "", None, None
        if sys.platform == "darwin" and shutil.which("say"):
            lista = subprocess.run(["say", "-v", "?"], capture_output=True, text=True, errors="replace", encoding="utf-8").stdout
            nombres = [l.split("es_")[0].strip() for l in lista.splitlines() if " es_" in l]
            voz = next((v for v in ("Paulina", "Mónica", "Jorge") if v in nombres), nombres[0] if nombres else "")
            motor, cmd = "say", ["say", *(["-v", voz] if voz else []), "-o", str(crudo), "-f", str(txt)]
        elif os.name == "nt" and shutil.which("powershell"):
            crudo = Path(tmp) / "voz_sistema.wav"
            ps = ("Add-Type -AssemblyName System.Speech; $s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                  "$s.SetOutputToWaveFile($env:CF_WAV); "
                  "$s.Speak([IO.File]::ReadAllText($env:CF_TXT, [Text.Encoding]::UTF8)); $s.Dispose()")
            motor, cmd = "System.Speech", ["powershell", "-NoProfile", "-Command", ps]
            env = {**os.environ, "CF_WAV": str(crudo), "CF_TXT": str(txt)}
        else:
            binario = shutil.which("espeak-ng") or shutil.which("espeak")
            if binario:
                crudo = Path(tmp) / "voz_sistema.wav"
                motor, cmd = Path(binario).name, [binario, "-v", "es", "-w", str(crudo), "-f", str(txt)]
        if not cmd or not shutil.which("ffmpeg"):
            return ""
        if subprocess.run(cmd, capture_output=True, env=env).returncode or not crudo.exists():
            return ""
        out.parent.mkdir(parents=True, exist_ok=True)
        r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(crudo), "-ac", "1", "-ar", "44100",
                            str(out)], capture_output=True)
        return motor if r.returncode == 0 and out.exists() and out.stat().st_size > 1000 else ""


def limpiar_prueba(out: Path):
    """Si había voz de prueba, borra lo que salió de ella (voz recortada, palabras, mezcla, video) y la marca."""
    marca = out.with_name(MARCA_PRUEBA)
    if not marca.exists():
        return
    carpeta = out.resolve().parent
    for nombre in ("voz_cut.wav", "words.json", "mix.wav", f"{carpeta.name}_final.mp4"):
        (carpeta / nombre).unlink(missing_ok=True)
    marca.unlink()


def voz_de_prueba(texto: str, out: Path):
    """--en-seco: deja un voz.wav de PRUEBA para seguir con cortar sin Fish. Nunca pisa tu voz real."""
    marca = out.with_name(MARCA_PRUEBA)
    if out.exists() and not marca.exists():
        print(f"Ya hay una voz real en {out.name}: no la toco.")
        return
    limpiar_prueba(out)
    motor = _voz_sistema(texto, out)
    if not motor:
        print("AVISO: no pude crear la voz de prueba (hace falta ffmpeg y `say` en Mac, System.Speech en Windows o "
              "`espeak-ng` en Linux). Sin voz.wav, `cortar` no corre: instala uno o usa --voz-propia tu_grabacion.m4a")
        return
    marca.write_text(json.dumps({"motor": motor, "aviso": "voz de prueba: no sirve para un final"}, ensure_ascii=False),
                     encoding="utf-8")
    print(f"VOZ DE PRUEBA en {out} ({motor}, sin Fish): sirve para cortar, planos y stills. `final` la rechaza; "
          "antes de entregar genera la tuya con `voz` (o --voz-propia) y repite desde `cortar`.")


def main():
    p = argparse.ArgumentParser(description="Fish TTS para canal-faceless")
    p.add_argument("text_file", help="archivo .txt con el guion (say.txt)")
    p.add_argument("-o", "--out", help="ruta de salida (default: mismo dir, voz.wav)")
    p.add_argument("--voz-propia", metavar="ARCHIVO", help="usa tu grabación (wav/m4a/mp3) en vez de generar voz")
    p.add_argument("--en-seco", action="store_true",
                   help="sin llamar a Fish (0 créditos): comprueba guion y config y deja una voz de PRUEBA local")
    args = p.parse_args()

    text_path = Path(args.text_file)
    if args.voz_propia:
        out = Path(args.out) if args.out else text_path.parent / "voz.wav"
        voz_propia(args.voz_propia, out)
        limpiar_prueba(out)
        return
    cfg = load_config()
    falta = faltan_datos(cfg)
    if falta and args.en_seco:
        print("AVISO (en seco): faltan datos de Fish; con ellos sí generaría la voz:")
        for x in falta:
            print(f"  - {x}")
        falta = []
    if falta:
        print("No puedo generar la voz: faltan tus datos privados de Fish Audio.", file=sys.stderr)
        for x in falta:
            print(f"  - {x}", file=sys.stderr)
        print(f"  Comprueba con: {PY} \"{Path(__file__).resolve().parent.parent / 'setup' / 'check.py'}\" (no imprime los valores){PS}", file=sys.stderr)
        sys.exit(2)
    if not text_path.exists():
        sys.exit(f"No existe: {text_path}")

    raw = text_path.read_text(encoding="utf-8")
    out = Path(args.out) if args.out else text_path.parent / "voz.wav"
    import guion_dialogo
    if guion_dialogo.es_dialogo(raw):
        segs = guion_dialogo.parsear(raw)
        voces = guion_dialogo.cargar_voces(text_path.parent, segs, cfg.get("fish_voice_id") or "en-seco")
        if args.en_seco:
            print(f"EN SECO OK: diálogo de {len(segs)} frases, {len(voces)} voces; no se llamó a Fish (0 créditos)")
            import re
            voz_de_prueba("\n".join(re.sub(r"^\s*\[[^\]]*\]\s*", "", l) for l in raw.splitlines()
                                    if not l.strip().startswith("#")).strip(), out)
            return
        lista = guion_dialogo.sintetizar(segs, voces, text_path.parent,
                                         lambda t, v, o: tts_a_wav(t, v, o, cfg), out)
        limpiar_prueba(out)
        print(f"diálogo: {len(lista)} frases, {len(voces)} voces ({', '.join(voces)}) -> {out}")
        return

    # Las líneas que empiezan con # son notas de la plantilla: no se leen en voz alta.
    text = "\n".join(l for l in raw.splitlines() if not l.strip().startswith("#")).strip()
    if not text:
        sys.exit(f"{text_path.name} está vacío o solo tiene comentarios (#): escribe el guion primero.")

    word_count = len(text.split())
    max_words, para = int(cfg["target_duration_s"] * cfg["target_wps"] * 1.15), f"para {cfg['target_duration_s']}s"
    if (text_path.parent / "meta.json").is_file():      # en un short manda el máximo de su formato, el mismo que `lint`
        import registro
        lint = registro.project_format(text_path.parent).get("lint", {})
        max_words, para = (lint.get("words") or {}).get("max"), "en su formato"
        if lint.get("mode") == "documental":            # dura minutos: el máximo sale de su duración, no de las palabras de un short
            max_words = int(lint["duration_s"]["max"] * lint["wps"]["target"])
    if max_words and word_count > max_words:
        print(f"AVISO: {word_count} palabras (máximo recomendado ~{max_words} {para})")

    if args.en_seco:
        print(f"EN SECO OK: {word_count} palabras; no se llamó a Fish (0 créditos).")
        voz_de_prueba(text, out)
        return
    fish_tts(text, cfg["fish_voice_id"], out, cfg["fish_api_base"], cfg.get("fish_model", ""),
             float(cfg.get("fish_speed", 1.0)))
    limpiar_prueba(out)


if __name__ == "__main__":
    main()
