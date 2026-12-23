"""Comando ficha (W08a): ficha de guion/plan con sus opciones (botones)."""
import json
import sys

LEGACY_HANDLER = "cmd_ficha"


def register(sub, studio):
    p = sub.add_parser("ficha", help="Muestra la ficha de una etapa (guion, plan, voz, personaje) con sus opciones")
    p.add_argument("slug")
    p.add_argument("etapa", choices=["guion", "plan", "voz", "personaje"])
    p.add_argument("--json", action="store_true")
    p.set_defaults(handler=studio.cmd_ficha)


def run(args, studio):
    import aprobaciones
    d = studio.slug_dir(args.slug)
    if not (d / "meta.json").exists():
        sys.exit(f"No existe: {d}")
    f = aprobaciones.ficha(d, args.etapa)
    print(json.dumps(f, ensure_ascii=False, indent=2) if args.json else aprobaciones.texto_ficha(f))
