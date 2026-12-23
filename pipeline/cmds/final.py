"""Comando final; registro independiente del núcleo."""
import sys

LEGACY_HANDLER = "cmd_final"


def register(sub, studio):
    p_fin = sub.add_parser("final", help="Gate final antes de publicar (finish_gate)")
    p_fin.add_argument("slug")
    p_fin.set_defaults(handler=studio.cmd_final)


def run(args, studio):
    """Gate final (finish_gate): lint, plan, stills, critic, qa, frames, audio y meta."""
    d = studio.slug_dir(args.slug)
    studio.check_prereqs(args.slug, "qa")
    rc = studio.run_script("finish_gate.py", [str(d)])
    studio.mark_time(args.slug, "final_pass" if rc == 0 else "final_fail")
    sys.exit(rc)
