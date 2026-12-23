"""Comando tema (W08a): fija el tema de un short (y deja el estado en «ideas»); sirve al documental."""
import sys

LEGACY_HANDLER = "cmd_tema"


def register(sub, studio):
    p = sub.add_parser("tema", help="Fija o cambia el tema de un short")
    p.add_argument("slug")
    p.add_argument("tema", nargs="+")
    p.set_defaults(handler=studio.cmd_tema)


def run(args, studio):
    import aprobaciones
    d = studio.slug_dir(args.slug)
    if not (d / "meta.json").exists():
        sys.exit(f"No existe: {d}")
    tema = " ".join(args.tema).strip()
    usados = [t for t in aprobaciones.temas_usados(studio.shorts_dir())
              if aprobaciones._norm(t) != aprobaciones._norm(tema) and aprobaciones._norm(t) != aprobaciones._norm(args.slug.replace("-", " "))]
    meta = aprobaciones.fijar_tema(d, tema)
    if aprobaciones.repetido(tema, [t for t in usados if t != meta.get("titulo")]):
        print("Aviso: este tema se parece a otro short tuyo. Si quieres otro ángulo, cámbialo con studio.py tema.")
    print(f"Tema de {args.slug}: {tema}")
    if meta.get("formato") == "3d-documental":
        print("Siguiente: investiga las cifras (datos.csv y facts.md con 2 fuentes por dato) y escribe el guion.")
    else:
        print(f"Siguiente: studio.py guion {args.slug}")
