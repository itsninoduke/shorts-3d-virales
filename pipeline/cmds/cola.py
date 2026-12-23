"""Comando cola (W08b): add / run / ver. Un gate roto no frena los demás shorts de la cola."""
import sys
from pathlib import Path

LEGACY_HANDLER = "cmd_cola"


def register(sub, studio):
    p = sub.add_parser("cola", help="Cola de shorts: add <slug>, run, ver")
    p.add_argument("accion", choices=["add", "run", "ver"])
    p.add_argument("objetivo", nargs="?", metavar="slug")
    p.add_argument("--modo", choices=["calidad", "rapido"], default="calidad")
    p.add_argument("--sin-aprobacion", action="store_true")
    p.set_defaults(handler=studio.cmd_cola)


def run(args, studio):
    import orquesta
    base = Path.cwd()
    if args.accion == "add":
        if not args.objetivo or not (studio.slug_dir(args.objetivo) / "meta.json").exists():
            sys.exit("Indica un slug que exista: studio.py cola add <slug>")
        try:
            orquesta.cola_add(base, args.objetivo, args.modo)
        except ValueError as exc:
            sys.exit(f"FALLA: {exc}")
        print(f"En la cola: {args.objetivo} ({args.modo})")
    elif args.accion == "run":
        cola = orquesta.procesar(studio, base, None, args.sin_aprobacion)
        orquesta.mostrar(cola)
        if any(c["estado"] == "fallo" for c in cola):
            sys.exit(1)
        return
    orquesta.mostrar(orquesta.leer_cola(base))
