"""Comando montar; registro independiente del núcleo."""


LEGACY_HANDLER = "cmd_montar"


def register(sub, studio):
    p_ia = sub.add_parser("montar", help="Flujo local de microhistorias IA")
    p_ia.add_argument("slug")
    p_ia.add_argument("--sin-aprobacion", action="store_true")
    p_ia.set_defaults(handler=studio.cmd_montar)


def run(args, studio):
    raise SystemExit("Este comando requiere un short micro-historia-3d o micro-drama-cine")
