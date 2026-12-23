"""Comando todo (W08b): voz -> plan -> stills -> render con música, SFX y subtítulos en paralelo."""
import sys

LEGACY_HANDLER = "cmd_todo"


def register(sub, studio):
    p = sub.add_parser("todo", help="Corre de una vez los pasos que faltan (el audio se hace mientras renderiza)")
    p.add_argument("slug")
    p.add_argument("--modo", choices=["calidad", "rapido"], default="calidad")
    p.add_argument("--sin-aprobacion", action="store_true", help="solo corridas automáticas explícitas; queda anotado")
    p.add_argument("--simular", action="store_true", help="solo muestra el orden, no ejecuta")
    p.set_defaults(handler=studio.cmd_todo)


def run(args, studio):
    import orquesta
    d = studio.slug_dir(args.slug)
    if not (d / "meta.json").exists():
        sys.exit(f"No existe: {d}")
    steps = studio.project_format(d)["steps"]
    ejecutar = (lambda a: 0) if args.simular else orquesta.ejecutor_studio(str(d.parent.parent))
    res = orquesta.correr_todo(args.slug, steps, lambda s: studio.step_done(d, s), ejecutar,
                               args.modo, args.sin_aprobacion)
    print("Orden: " + (" -> ".join(res["orden"]) or "(nada pendiente)") + ("  [render y audio a la vez]" if res["paralelo"] else ""))
    if not res["hecho"]:
        sys.exit(f"FALLA en «{res['fallo']}»: {res['motivo']}")
    print("Listo." if not args.simular else "Simulación: no se ejecutó nada.")
