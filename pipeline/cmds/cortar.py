"""Comando cortar; registro independiente del núcleo."""
import json
import sys

LEGACY_HANDLER = "cmd_cortar"


def register(sub, studio):
    p_cortar = sub.add_parser("cortar", help="Alinea palabras y quita silencios")
    p_cortar.add_argument("slug")
    p_cortar.add_argument("--objetivo", type=float)
    p_cortar.set_defaults(handler=studio.cmd_cortar)


def run(args, studio):
    d = studio.slug_dir(args.slug)
    studio.check_prereqs(args.slug, "cortar")

    wav = d / "voz.wav"
    studio.mark_time(args.slug, "cortar_start")
    meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
    cut_args = [str(wav), "--out-dir", str(d)]
    objective = getattr(args, "objetivo", None)
    if objective is not None or meta.get("estilo") == "psx":
        cut_args += ["--objetivo", str(objective if objective is not None else 3.4)]
    rc = studio.run_script("cut_voice_es.py", cut_args)
    if rc == 0:
        studio.mark_time(args.slug, "cortar_done")
    sys.exit(rc)
