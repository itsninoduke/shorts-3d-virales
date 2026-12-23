"""Comando entregar (W05): copia storyboard.pdf, storyboard.jpg, clay.mp4 y estimado a la carpeta de entrega."""
import json
import shutil
import sys
from datetime import date
from pathlib import Path

LEGACY_HANDLER = "cmd_entregar"
ARCHIVOS = ("storyboard.pdf", "storyboard.jpg", "clay.mp4", "lado_a_lado.jpg", "contacto.jpg", "qa_variedad.jpg",
            "ESTIMADO.md", "NOTAS.md")


def register(sub, studio):
    p = sub.add_parser("entregar", help="Copia storyboard/clay a la carpeta de entrega")
    p.add_argument("slug")
    p.add_argument("--destino", help="carpeta; por defecto entrega_dir de config.local.json o <short>/entrega")
    p.set_defaults(handler=studio.cmd_entregar)


def run(args, studio):
    d = studio.slug_dir(args.slug)
    cfg = studio.load_config()
    destino = args.destino or cfg.get("entrega_dir")
    destino = Path(destino).expanduser() / f"{date.today().isoformat()} {args.slug}" if destino else d / "entrega"
    destino.mkdir(parents=True, exist_ok=True)
    est = d / "estimado.json"
    if est.is_file() and not (d / "ESTIMADO.md").is_file():
        data = json.loads(est.read_text(encoding="utf-8"))
        (d / "ESTIMADO.md").write_text("# Estimado del final\n\n" + "\n".join(
            f"- {k}: {v}" for k, v in data.items() if not isinstance(v, (dict, list))) + "\n", encoding="utf-8")
    copiados = []
    for name in ARCHIVOS:
        if (d / name).is_file():
            shutil.copy2(d / name, destino / name)
            copiados.append(name)
    if not copiados:
        sys.exit("No hay nada que entregar: corre storyboard y clay antes")
    print(f"Entregado en {destino}: {', '.join(copiados)}")
