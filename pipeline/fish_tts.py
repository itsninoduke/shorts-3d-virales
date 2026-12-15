#!/usr/bin/env python3 -I
"""Texto ES -> voz.wav via Fish Audio. Punto unico de voz del canal faceless."""
import argparse
import json
import os
import sys
import urllib.request
import urllib.error
from pathlib import Path

CONFIG = Path(__file__).resolve().parent / "config.json"


def load_config():
    if not CONFIG.exists():
        sys.exit(f"Falta {CONFIG}")
    cfg = json.loads(CONFIG.read_text())
    if not cfg.get("fish_voice_id"):
        sys.exit("fish_voice_id vacio en config.json — pon tu voice_id de Fish Audio")
    return cfg


def fish_tts(text: str, voice_id: str, out_path: Path, api_base: str):
    """Llama a Fish Audio TTS y guarda el wav."""
    token = os.environ.get("FISH_API_KEY", "")
    if not token:
        env_file = Path.home() / ".config" / "maquinaia" / ".env"
        if env_file.exists():
            for line in env_file.read_text().splitlines():
                if line.startswith("FISH_API_KEY=") or line.startswith("FISH_TOKEN="):
                    token = line.split("=", 1)[1].strip().strip("'\"")
                    break
    if not token:
        sys.exit("FISH_API_KEY no encontrado. Exportalo o ponlo en ~/.config/maquinaia/.env")

    payload = json.dumps({
        "text": text,
        "reference_id": voice_id,
        "format": "wav",
        "latency": "normal",
    }).encode()

    req = urllib.request.Request(
        f"{api_base}/v1/tts",
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_bytes(resp.read())
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")[:500]
        sys.exit(f"Fish TTS error {e.code}: {body}")

    size_kb = out_path.stat().st_size / 1024
    print(f"voz guardada: {out_path} ({size_kb:.0f} KB)")


def main():
    p = argparse.ArgumentParser(description="Fish TTS para canal-faceless")
    p.add_argument("text_file", help="archivo .txt con el guion (say.txt)")
    p.add_argument("-o", "--out", help="ruta de salida (default: mismo dir, voz.wav)")
    args = p.parse_args()

    cfg = load_config()
    text_path = Path(args.text_file)
    if not text_path.exists():
        sys.exit(f"No existe: {text_path}")

    text = text_path.read_text().strip()
    if not text:
        sys.exit("El archivo de texto esta vacio")

    word_count = len(text.split())
    max_words = int(cfg["target_duration_s"] * cfg["target_wps"] * 1.15)
    if word_count > max_words:
        print(f"AVISO: {word_count} palabras (maximo recomendado ~{max_words} para {cfg['target_duration_s']}s)")

    out = Path(args.out) if args.out else text_path.parent / "voz.wav"
    fish_tts(text, cfg["fish_voice_id"], out, cfg["fish_api_base"])


if __name__ == "__main__":
    main()
