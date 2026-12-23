"""Comando voz; registro independiente del núcleo."""
import sys

LEGACY_HANDLER = "cmd_voz"


def register(sub, studio):
    p_voz = sub.add_parser("voz", help="Genera voz con Fish Audio")
    p_voz.add_argument("slug")
    p_voz.add_argument("--voz-propia", metavar="ARCHIVO", help="usa tu grabación en vez de Fish")
    p_voz.add_argument("--en-seco", action="store_true", help="sin Fish (0 créditos): voz de PRUEBA local para seguir; final la rechaza")
    p_voz.set_defaults(handler=studio.cmd_voz)


def run(args, studio):
    d = studio.slug_dir(args.slug)
    studio.check_prereqs(args.slug, "voz")

    say = d / "say.txt"
    out = d / "voz.wav"

    studio.mark_time(args.slug, "voz_start")
    rc = studio.run_script("fish_tts.py", [str(say), "-o", str(out)] +
                          (["--voz-propia", args.voz_propia] if getattr(args, "voz_propia", None) else []) +
                          (["--en-seco"] if getattr(args, "en_seco", False) else []))
    if rc == 0 and not getattr(args, "en_seco", False):
        studio.mark_time(args.slug, "voz_done")
    sys.exit(rc)
