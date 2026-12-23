"""Comando revisar; registro independiente del núcleo."""
import sys

LEGACY_HANDLER = "cmd_revisar"


def register(sub, studio):
    p_rev = sub.add_parser("revisar", help="stills_check + critic --auto (antes del render)")
    p_rev.add_argument("slug")
    p_rev.add_argument("--shots", default="all", help="all o 1,3,5 (re-revisar solo esos)")
    p_rev.set_defaults(handler=studio.cmd_revisar)


def run(args, studio):
    """Gates de los stills: stills_check (técnico) + critic --auto (revisor independiente)."""
    d = studio.slug_dir(args.slug)
    studio.check_prereqs(args.slug, "render")
    studio.mark_time(args.slug, "revisar_start")
    rc = studio.run_script("stills_check.py", [str(d)])
    if rc != 0:
        studio.mark_time(args.slug, "stills_check_fail")
        sys.exit(rc)
    critic_args = [str(d), "--auto"]
    if args.shots != "all":
        critic_args += ["--shots", args.shots]
    rc = studio.run_script("critic.py", critic_args)
    studio.mark_time(args.slug, "critic_pass" if rc == 0 else "critic_fail")
    if rc == 0:
        print(f"Siguiente: studio.py render {args.slug}")
    sys.exit(rc)
