"""Comando status; registro independiente del núcleo."""
import json
import sys

LEGACY_HANDLER = "cmd_status"


def register(sub, studio):
    p_status = sub.add_parser("status", help="Muestra progreso del short")
    p_status.add_argument("slug")
    p_status.set_defaults(handler=studio.cmd_status)


def run(args, studio):
    d = studio.slug_dir(args.slug)
    if not d.exists():
        sys.exit(f"No existe: {d}")

    meta_path = d / "meta.json"
    if meta_path.exists():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        fmt = meta.get("formato", "?")
        titulo = meta.get("titulo", "(sin título)")
        print(f"\n  {args.slug} ({fmt})")
        if titulo:
            print(f"  Título: {titulo}")
    else:
        print(f"\n  {args.slug}")

    print()
    for step in studio.project_format(d)["steps"]:
        done = studio.step_done(d, step)
        icon = "\033[32m✓\033[0m" if done else "\033[90m·\033[0m"
        print(f"  {icon} {step}")

    # Time tracking summary
    times_path = d / ".times.json"
    if times_path.exists():
        times = json.loads(times_path.read_text(encoding="utf-8"))
        if times:
            first = times[0]["epoch"]
            last = times[-1]["epoch"]
            elapsed = last - first
            h = int(elapsed // 3600)
            m = int((elapsed % 3600) // 60)
            print(f"\n  Tiempo total: {h}h {m}m")
            print(f"  Último paso: {times[-1]['stage']}")
    print()
