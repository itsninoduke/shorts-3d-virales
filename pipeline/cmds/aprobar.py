"""Comando aprobar (W05): escribe aprobado.json con la huella del plan. render y armar lo exigen."""
import sys

LEGACY_HANDLER = "cmd_aprobar"


def register(sub, studio):
    p = sub.add_parser("aprobar", help="Aprueba storyboard + clay (puerta de render y armar)")
    p.add_argument("slug")
    p.add_argument("--sin-clay", action="store_true", help="el formato no tiene clay o el visto bueno cubre solo el storyboard")
    p.add_argument("--nota", default="")
    p.add_argument("--estado", action="store_true", help="solo muestra si la aprobación vigente existe")
    p.set_defaults(handler=studio.cmd_aprobar)


def run(args, studio):
    import aprobacion
    d = studio.slug_dir(args.slug)
    if getattr(args, "estado", False):
        ok, motivo = aprobacion.estado(d)
        print(("APROBADO — " if ok else "SIN APROBAR — ") + motivo)
        sys.exit(0 if ok else 1)
    try:
        data = aprobacion.aprobar(d, sin_clay=args.sin_clay, nota=args.nota)
    except ValueError as exc:
        sys.exit(f"FALLA: {exc}")
    print(f"Aprobado ({data['fecha']}). Ya puedes correr render y armar. Si cambias el plan, la aprobación caduca.")
