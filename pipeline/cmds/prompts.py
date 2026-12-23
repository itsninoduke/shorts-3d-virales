"""Comando prompts; registro independiente del núcleo."""


LEGACY_HANDLER = "cmd_prompts"


def register(sub, studio):
    p_ia = sub.add_parser("prompts", help="Flujo local de microhistorias IA")
    p_ia.add_argument("slug")
    p_ia.set_defaults(handler=studio.cmd_prompts)


def run(args, studio):
    raise SystemExit("Este comando requiere un short micro-historia-3d o micro-drama-cine")
