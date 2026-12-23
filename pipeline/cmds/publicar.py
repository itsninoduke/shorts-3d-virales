"""Comando publicar; registro independiente del núcleo."""
import sys

LEGACY_HANDLER = "cmd_publicar"


def register(sub, studio):
    p_pub = sub.add_parser("publicar", help="Genera manifest de subida a YouTube")
    p_pub.add_argument("slug")
    p_pub.add_argument("--public", action="store_true", help="Subir como público")
    p_pub.set_defaults(handler=studio.cmd_publicar)


def run(args, studio):
    d = studio.slug_dir(args.slug)
    studio.check_prereqs(args.slug, "publicar")

    pub_args = [str(d)]
    if args.public:
        pub_args.append("--public")

    studio.mark_time(args.slug, "publicar_start")
    rc = studio.run_script("publicar.py", pub_args)
    if rc == 0:
        studio.mark_time(args.slug, "publicar_done")
    sys.exit(rc)
