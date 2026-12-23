"""Comando list; registro independiente del núcleo."""
import json

LEGACY_HANDLER = "cmd_list"


def register(sub, studio):
    p_list = sub.add_parser("list", help="Lista todos los shorts")
    p_list.set_defaults(handler=studio.cmd_list)


def run(_args, studio):
    sd = studio.shorts_dir()
    if not sd.exists():
        print("Sin shorts. Corre: studio.py new <slug> <formato>")
        return

    dirs = sorted(d for d in sd.iterdir() if d.is_dir() and (d / "meta.json").exists())
    if not dirs:
        print("Sin shorts. Corre: studio.py new <slug> <formato>")
        return

    print(f"\n  {'SLUG':20s}  {'FORMATO':15s}  {'PROGRESO':10s}  TÍTULO")
    print(f"  {'─'*20}  {'─'*15}  {'─'*10}  {'─'*30}")

    for d in dirs:
        meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
        slug = d.name
        fmt = meta.get("formato", "?")
        titulo = meta.get("titulo", "")[:30]

        if fmt in studio.IA_FORMATS:
            from pipeline.ia_video.cli import state
            states = state(d)
            done, total = sum(bool(value) for value in states.values()), len(states)
        else:
            done = sum(1 for step in studio.project_format(d)["steps"] if studio.step_done(d, step))
            total = len(studio.project_format(d)["steps"])
        progress = f"{done}/{total}"

        print(f"  {slug:20s}  {fmt:15s}  {progress:10s}  {titulo}")
    print()
