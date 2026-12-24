#!/usr/bin/env python3
"""Crea personajes de reparto con CARA DE FOTO: retrato neutro + 5 expresiones fotográficas (Gemini image, API directa).

  python3 setup/retratos_gemini.py amigo "friendly man in his 30s, short brown hair, light stubble" --ropa "camisa verde"
Genera <dir>/neutra,susto,dolor,llanto,sonrisa,ojos_x (.png) y llama a character_psx.create_character.
Clave: GEMINI_API_KEY (entorno o el .env de la skill). Nunca se imprime. Los retratos son personas sintéticas.
"""
import argparse
import base64
import io
import json
import os
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline"))
import character_psx as cp  # noqa: E402
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

MODELO = os.environ.get("GEMINI_IMAGE_MODEL", "gemini-2.5-flash-image")


def _tls():
    """Raíces TLS extra (certifi o llavero de macOS): el Python de python.org no trae ninguna."""
    ruta = str(Path(__file__).resolve().parents[1] / "setup")
    if ruta not in sys.path:
        sys.path.append(ruta)
    from descargar_assets import contexto_tls
    return contexto_tls()


def clave():
    k = os.environ.get("GEMINI_API_KEY")
    if k:
        return k
    for linea in (Path(__file__).resolve().parents[1] / ".env").read_text(encoding="utf-8").splitlines():
        if linea.startswith("GEMINI_API_KEY="):
            return linea.split("=", 1)[1].strip().strip('"')
    raise SystemExit("Falta GEMINI_API_KEY")


def llamar(partes):
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{MODELO}:generateContent"
    body = json.dumps({"contents": [{"parts": partes}], "generationConfig": {"responseModalities": ["IMAGE"]}}).encode()
    req = urllib.request.Request(url, body, {"Content-Type": "application/json", "x-goog-api-key": clave()})
    with urllib.request.urlopen(req, timeout=180, context=_tls()) as r:
        data = json.loads(r.read())
    for c in data.get("candidates", []):
        for p in c.get("content", {}).get("parts", []):
            inl = p.get("inlineData") or p.get("inline_data")
            if inl:
                return base64.b64decode(inl["data"])
    raise RuntimeError("Gemini no devolvió imagen: " + json.dumps(data)[:200])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("nombre")
    ap.add_argument("descripcion")
    ap.add_argument("--ropa", default="camisa roja")
    ap.add_argument("--salida", type=Path, default=ROOT / "recursos/psx/_retratos")
    a = ap.parse_args()
    d = a.salida / a.nombre
    d.mkdir(parents=True, exist_ok=True)
    neutra = d / "neutra.png"
    if not neutra.is_file():
        neutra.write_bytes(llamar([{"text": (
            f"Photorealistic front-facing passport-style headshot of a fictional person: {a.descripcion}. Neutral relaxed "
            "expression, mouth closed, eyes open looking straight at the camera, plain light grey background, even soft "
            "lighting, head and shoulders centered, no text.")}]))
    raw = neutra.read_bytes()
    for e in cp.EXPRESSIONS[1:]:
        f = d / f"{e}.png"
        if not f.is_file():
            f.write_bytes(llamar([{"text": cp.edit_prompt(e)},
                                  {"inlineData": {"mimeType": "image/png", "data": base64.b64encode(raw).decode()}}]))
        print("ok", a.nombre, e)
    cp.create_character(a.nombre, neutra, expressions_dir=d, ropa_text=a.ropa)
    print("personaje creado:", a.nombre)


if __name__ == "__main__":
    main()
