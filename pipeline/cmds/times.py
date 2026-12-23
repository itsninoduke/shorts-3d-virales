"""Comando times; registro independiente del núcleo."""
import json
import sys

LEGACY_HANDLER = "cmd_times"


def register(sub, studio):
    p_times = sub.add_parser("times", help="Muestra reporte de tiempos")
    p_times.add_argument("slug")
    p_times.set_defaults(handler=studio.cmd_times)


def run(args, studio):
    d = studio.slug_dir(args.slug)
    times_path = d / ".times.json"
    if not times_path.exists():
        sys.exit(f"Sin datos de tiempo para {args.slug}")

    times = json.loads(times_path.read_text(encoding="utf-8"))
    if not times:
        sys.exit("Archivo de tiempos vacío")

    print(f"\n  === Tiempos: {args.slug} ===\n")

    for i, entry in enumerate(times):
        ts = entry["ts"][:19].replace("T", " ")
        stage = entry["stage"]
        if i > 0:
            delta = entry["epoch"] - times[i - 1]["epoch"]
            m = int(delta // 60)
            s = int(delta % 60)
            print(f"  {ts}  {stage:20s}  (+{m}m {s}s)")
        else:
            print(f"  {ts}  {stage:20s}")

    total = times[-1]["epoch"] - times[0]["epoch"]
    h = int(total // 3600)
    m = int((total % 3600) // 60)
    print(f"\n  Total: {h}h {m}m\n")
