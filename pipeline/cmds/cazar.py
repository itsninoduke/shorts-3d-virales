"""Comando cazar (resulta-que): encargos, búsqueda con licencia y guardado con ficha."""
import sys


def register(sub, studio):
    p = sub.add_parser("cazar", help="resulta-que: busca y guarda tarjetas con ficha de licencia")
    p.add_argument("slug", help="short (para «buscar» da igual)")
    p.add_argument("accion", nargs="?", default="encargos", choices=["encargos", "buscar", "guardar", "estado", "hojas"])
    p.add_argument("args", nargs="*", help="buscar: consulta · guardar: grupo nombre [URL|archivo]")
    p.add_argument("--fuente", choices=["commons", "openverse"], default="commons")
    p.add_argument("--commons", help="«File:…» de Wikimedia Commons (rellena licencia y autor)")
    p.add_argument("--reaccion")
    p.add_argument("--tiempo", help="texto de una tarjeta de tiempo propia")
    for campo in ("clase", "tema", "que", "verificado", "licencia", "autor", "url-fuente", "url-licencia"):
        p.add_argument("--" + campo)
    p.set_defaults(handler=lambda a: run(a, studio))


def run(a, studio):
    sys.path.insert(0, str(studio.SKILL_ROOT))
    from pipeline.resulta_que import caza, elegir
    d = studio.slug_dir(a.slug)
    if a.accion == "buscar":
        for r in caza.buscar(" ".join(a.args), a.fuente):
            print(f"{r['titulo']}\n    {r['w']}x{r['h']} {r['licencia']} · {r['autor'][:50]} · {r['url']}")
        return
    if a.accion == "guardar":
        if len(a.args) < 2:
            sys.exit("uso: cazar <slug> guardar <grupo> <cN_a> [URL|archivo]")
        datos = {"clase": a.clase, "tema": a.tema, "que": a.que, "verificado": a.verificado, "licencia": a.licencia,
                 "autor": a.autor, "url_fuente": a.url_fuente, "url_licencia": a.url_licencia}
        print(caza.guardar(d, a.args[0], a.args[1], a.args[2] if len(a.args) > 2 else None, commons=a.commons,
                           reaccion=a.reaccion, tiempo=a.tiempo, datos=datos))
        return
    if a.accion == "estado":
        for c, n in caza.estado(d).items():
            print(f"c{c}: {n}" + ("  VACÍA: caza de relleno" if not n else "  flaca" if n < 2 else ""))
        return
    if a.accion == "hojas":
        for p in elegir.hojas(d):
            print(p)
        return
    for p in caza.encargos(d):
        print(p)
    print("Lanza los 4 cazadores A LA VEZ (un subagente por archivo, modelo grande) y luego «cazar <slug> estado».")
