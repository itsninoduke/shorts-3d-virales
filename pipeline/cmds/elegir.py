"""Comando elegir (resulta-que): chequea elecciones.txt contra los umbrales."""
import sys


def register(sub, studio):
    p = sub.add_parser("elegir", help="resulta-que: chequea elecciones.txt (oscuras, repetidas, fichas…)")
    p.add_argument("slug")
    p.set_defaults(handler=lambda a: run(a, studio))


def run(a, studio):
    sys.path.insert(0, str(studio.SKILL_ROOT))
    from pipeline.resulta_que import elegir
    fallos, avisos = elegir.chequear(studio.slug_dir(a.slug))
    for x in avisos:
        print("AVISO", x)
    for x in fallos:
        print("FALLA", x)
    if fallos:
        sys.exit(1)
    print("PASA elecciones")
