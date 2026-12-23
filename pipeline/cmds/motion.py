"""Comando motion (W10): texto a movimiento desde la biblioteca de clips, con tomas por semilla."""
import sys

LEGACY_HANDLER = "cmd_motion"


def register(sub, studio):
    p = sub.add_parser("motion", help="Elige un movimiento por texto y lo hornea en tomas")
    p.add_argument("slug", nargs="?", help="short donde guardar las tomas (no hace falta con --listar)")
    p.add_argument("descripcion", nargs="?", help="p. ej. «se agacha»")
    p.add_argument("--tomas", type=int, default=3)
    p.add_argument("--rig", default="humano_lowpoly",
                   help="humano_lowpoly, r6, palitos, maniqui o humano_realista")
    p.add_argument("--listar", action="store_true", help="lista la biblioteca y cuántos clips tiene")
    p.add_argument("--categoria", help="filtra --listar por categoría")
    p.add_argument("--generar", action="store_true", help="usa el modelo generativo local si hay GPU")
    p.set_defaults(handler=lambda a: run(a, studio))


def run(args, studio):
    from pipeline import motion
    indice = motion.cargar_indice()
    if args.listar:
        clips = [c for c in indice["clips"] if not args.categoria or c["categoria"] == args.categoria]
        for c in clips:
            print(f"  {c['nombre']:34s} {c['categoria']:10s} {c['segundos']:>4}s  {', '.join(c['etiquetas'][:5])}")
        total = indice["total"]
        print(f"\n{len(clips)} clips listados ({total} en la biblioteca; objetivo 200).")
        if total < 200:
            print(f"Faltan {200 - total} para llegar a 200.")
        return
    if not args.slug or not args.descripcion:
        sys.exit("Uso: motion <slug> \"<descripción>\" [--tomas 3]   o   motion --listar")
    if args.rig not in motion.RIGS:
        sys.exit(f"Rig desconocido: {args.rig}. Rigs: {', '.join(motion.RIGS)}")
    if args.generar:
        try:
            motion.generador_local(args.descripcion, tomas=args.tomas)
        except RuntimeError as error:
            print(f"AVISO: {error}")
            print("Sigo con la biblioteca de clips.")
    seleccion = motion.seleccionar(args.descripcion, tomas=args.tomas, indice=indice, rig=args.rig)
    if not seleccion:
        sys.exit(f"Ningún clip encaja con «{args.descripcion}». Prueba otras palabras o `motion --listar`.")
    carpeta = studio.slug_dir(args.slug) / "motion"
    archivos = motion.guardar_tomas(carpeta, args.descripcion, seleccion)
    clip = seleccion["clip"]
    print(f"«{args.descripcion}» -> {clip['nombre']} ({clip['categoria']}, {clip['segundos']} s, puntos {clip['puntos']})")
    if seleccion["alternativas"]:
        print("  otras opciones: " + ", ".join(seleccion["alternativas"]))
    for archivo in archivos:
        print(f"  toma: {archivo}")
