"""Comando lote (W08b): `lote N` procesa los N siguientes de la cola; `lote <slug>` sigue siendo el flujo de video IA."""
import sys

LEGACY_HANDLER = "cmd_lote"


def register(sub, studio):
    p_ia = sub.add_parser("lote", help="`lote N`: procesa N shorts de la cola. `lote <slug>`: flujo local de microhistorias IA")
    p_ia.add_argument("slug")
    p_ia.add_argument("--sin-aprobacion", action="store_true")
    p_ia.set_defaults(handler=studio.cmd_lote)


def run(args, studio):
    if args.slug.isdigit():
        import orquesta
        from pathlib import Path
        cola = orquesta.procesar(studio, Path.cwd(), int(args.slug), args.sin_aprobacion)
        orquesta.mostrar(cola)
        sys.exit(1 if any(c["estado"] == "fallo" for c in cola) else 0)
    raise SystemExit("Este comando requiere un short micro-historia-3d o micro-drama-cine (o un número: `lote 3`)")
