"""Comando qa-miniatura; registro independiente del núcleo."""
import sys

LEGACY_HANDLER = "cmd_qa_miniatura"


def register(sub, studio):
    p_qa_thumb = sub.add_parser("qa-miniatura", help="Gate 16:9, luma, texto y sujeto; PASA/FALLA")
    p_qa_thumb.add_argument("slug")
    p_qa_thumb.add_argument("--preview", action="store_true")
    p_qa_thumb.set_defaults(handler=studio.cmd_qa_miniatura)


def run(args, studio):
    d = studio.slug_dir(args.slug)
    sys.exit(studio.run_script("qa_thumb.py", [str(d / ("thumbnail_preview.png" if args.preview else "thumbnail.png"))]))
