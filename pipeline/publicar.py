#!/usr/bin/env python3
"""Prepara la subida a YouTube: escribe upload_manifest.json con título, descripción (con tu CTA),
tags y privacidad. NO sube nada: tú subes el video a mano en YouTube Studio con ese manifest.
Por defecto marca el video como «unlisted» (no listado); --public lo marca como público.
El CTA y el link salen de meta.json; si faltan, de config.json (cta_default, link_default)
o de config.local.json.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from audiencia import CRITERIO
from creditos import SIN_REGISTRO, creditos_del_short
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

CONFIG = Path(__file__).resolve().parent / "config.json"


def load_meta(slug_dir: Path) -> dict:
    """Lee metadata del short (título, descripción, tags)."""
    meta_path = slug_dir / "meta.json"
    if not meta_path.exists():
        sys.exit(f"Falta {meta_path} — créalo con título, descripción y tags")
    return json.loads(meta_path.read_text(encoding="utf-8"))


def load_config() -> dict:
    """config.json y, si existe, config.local.json encima (privado del alumno)."""
    cfg = json.loads(CONFIG.read_text(encoding="utf-8-sig")) if CONFIG.exists() else {}
    local = CONFIG.with_name("config.local.json")
    if local.exists():
        cfg.update(json.loads(local.read_text(encoding="utf-8-sig")))
    return cfg


def build_description(meta: dict, short: Path | None = None) -> str:
    """Descripción con tu CTA arriba, tu link y los créditos CC BY del short, y los hashtags al final."""
    cfg = load_config()
    desc = meta.get("descripcion", "")
    cta = meta.get("cta") or cfg.get("cta_default", "")
    link = meta.get("link") or cfg.get("link_default", "")
    # Hashtags del short (meta.json "hashtags") o los tuyos por defecto (config "hashtags_default").
    tags = meta.get("hashtags") or cfg.get("hashtags_default", "#shorts")
    if isinstance(tags, list):
        tags = " ".join(t if t.startswith("#") else f"#{t}" for t in tags)

    cred = creditos_del_short(short)[0] if short else []
    bloque = ""
    if cred:   # «resulta-que» ya trae su bloque «Créditos:»: solo se añade lo que falte
        nuevos = [c for c in cred if c not in desc]
        if nuevos:
            bloque = ("" if "Créditos:" in desc else "Créditos:\n") + "\n".join(f"- {c}" for c in nuevos) + "\n\n"

    return f"""{cta}

{desc}

{link}

{bloque}{tags}"""


def upload_youtube(video_path: Path, meta: dict, privacy: str = "unlisted", short: Path | None = None):
    """Revisa el video y escribe upload_manifest.json (no sube nada)."""
    title = meta.get("titulo", video_path.stem)
    desc = build_description(meta, video_path.parent if short is None else short)
    tags = meta.get("tags") or load_config().get("tags_default", ["shorts", "curiosidades"])

    print(f"\n  === SUBIDA A YOUTUBE ===")
    print(f"  Video:      {video_path}")
    print(f"  Título:     {title}")
    print(f"  Privacidad: {dict(unlisted='no listado', public='público', private='privado').get(privacy, privacy)}")
    print(f"  Etiquetas:  {', '.join(tags)}")
    print(f"  CTA:        {desc.splitlines()[0] if desc else '(vacío)'}")

    # Check if video exists and has reasonable size
    if not video_path.exists():
        sys.exit(f"No existe el video: {video_path}")
    size_mb = video_path.stat().st_size / (1024 * 1024)
    if size_mb < 0.1:
        sys.exit(f"Video muy chico ({size_mb:.1f} MB) — probablemente corrupto")
    print(f"  Tamaño:     {size_mb:.1f} MB")

    # Duration check
    dur_cmd = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(video_path)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if dur_cmd.returncode == 0:
        dur = float(dur_cmd.stdout.strip())
        print(f"  Duración:   {dur:.1f}s")
        if dur > 180:
            print("  AVISO: pasa de 180 s (3 minutos): YouTube ya no lo clasifica como Short")

    # Write upload manifest for manual or automated upload
    manifest = {
        "video": str(video_path),
        "title": title,
        "description": desc,
        "tags": tags,
        "privacy": privacy,
        "category": "28",  # Science & Technology
    }
    manifest_path = video_path.parent / "upload_manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n  Manifest: {manifest_path}")
    print(f"  Para subir manualmente: abre YouTube Studio y usa este manifest.")
    print(f"  La subida automática por API no viene incluida: sube a mano y revisa antes de publicar.")
    if not creditos_del_short(video_path.parent if short is None else short)[1]:
        print(f"  {SIN_REGISTRO}")
    print(f"  {CRITERIO}\n")

    return manifest


def main():
    p = argparse.ArgumentParser(description="Publicar short faceless en YouTube")
    p.add_argument("slug_dir", help="carpeta del short (con meta.json y *_final.mp4)")
    p.add_argument("--public", action="store_true", help="subir como público (default: unlisted)")
    p.add_argument("--video", help="ruta al mp4 (default: busca *_final.mp4 en slug_dir)")
    args = p.parse_args()

    slug_dir = Path(args.slug_dir)
    if not slug_dir.is_dir():
        sys.exit(f"No existe directorio: {slug_dir}")

    meta = load_meta(slug_dir)

    if args.video:
        video = Path(args.video)
    else:
        finals = list(slug_dir.glob("*_final.mp4"))
        if not finals:
            sys.exit(f"No hay *_final.mp4 en {slug_dir}")
        video = finals[0]

    privacy = "public" if args.public else "unlisted"
    upload_youtube(video, meta, privacy, slug_dir)


if __name__ == "__main__":
    main()
