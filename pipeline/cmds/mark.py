"""Comando mark; registro independiente del núcleo."""
import sys

LEGACY_HANDLER = "cmd_mark"


def register(sub, studio):
    p_mark = sub.add_parser("mark", help="Registra timestamp de una fase")
    p_mark.add_argument("slug")
    p_mark.add_argument("stage", help="Nombre de la fase (ej: wait, review, render_start)")
    p_mark.set_defaults(handler=studio.cmd_mark)


def run(args, studio):
    d = studio.slug_dir(args.slug)
    if not d.exists():
        sys.exit(f"No existe: {d}")

    studio.mark_time(args.slug, args.stage)
    print(f"Marcado: {args.slug} -> {args.stage}")
