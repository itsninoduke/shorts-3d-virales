"""Comando jurado (resulta-que): hoja ciega, notas, duelo y comparación."""
import sys


def register(sub, studio):
    p = sub.add_parser("jurado", help="resulta-que: jurado ciego de las tarjetas")
    p.add_argument("slug")
    p.add_argument("accion", nargs="?", default="hoja", choices=["hoja", "notas", "duelo", "versus"])
    p.add_argument("args", nargs="*", help="notas: p_1.txt p_2.txt · duelo: tarjeta ref… · versus: hoja1 hoja2")
    p.set_defaults(handler=lambda a: run(a, studio))


def run(a, studio):
    sys.path.insert(0, str(studio.SKILL_ROOT))
    from pipeline.resulta_que import jurado
    d = studio.slug_dir(a.slug)
    if a.accion == "notas":
        r = jurado.notas(d, a.args)
        print(f"media {r['media']} · re-cazar {r['recazar']} · mirar {r['mirar']}")
    elif a.accion == "duelo":
        print(jurado.duelo(d, int(a.args[0]), a.args[1:]))
    elif a.accion == "versus":
        print(*jurado.versus(d, a.args[0], a.args[1]))
    else:
        print(jurado.hoja_tarjetas(d))
        print(f"Encargo para 2 jueces frescos: {d / 'jurado' / 'encargo.txt'}")
