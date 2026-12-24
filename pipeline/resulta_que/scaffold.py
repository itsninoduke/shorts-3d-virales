"""new <slug> resulta-que: carpeta con las plantillas del formato."""
import json
import sys
from datetime import datetime, timezone

from .comun import escribir


def create(studio, args, profile):
    d = studio.slug_dir(args.slug)
    if d.exists():
        sys.exit(f"Ya existe: {d}")
    d.mkdir(parents=True)
    (d / "medios").mkdir()
    escribir(d / "meta.json", {"slug": args.slug, "formato": profile["id"], "titulo": "", "descripcion": "",
                              "tags": ["shorts", "datoscuriosos"], "cta": "", "hashtag": "",   # el tema del short, p. ej. #historia
                              "created": datetime.now(timezone.utc).isoformat()})
    escribir(d / "guion.json", {
        "titulo": "", "diana_s": 33,
        "texto": "[excited] Resulta que …",
        "clausulas": [{"texto": "Resulta que …", "mostrar": "qué tarjeta se ve", "cifras": []}],
        "mapa_cifras": [["mil ochocientos ochenta y nueve", "1889"]],
        "momentos": [{"momento": "qué pasó", "material": ["foto o video real que ya encontraste"]}]})
    (d / "fuentes.txt").write_text("# Una URL leída por línea, con el dato que respalda\n", encoding="utf-8")
    escribir(d / "cifras.json", [{"id": "D01", "valores": ["1889"], "fuentes": ["https://…", "https://…"]}])
    print(f"Short creado: {d}\nEdita guion.json, fuentes.txt y cifras.json. Guía: formatos/resulta-que.md")
    return d
