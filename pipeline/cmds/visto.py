"""Comando visto (W08a): registra el visto bueno de una etapa (guion, plan, voz, personaje)."""
import sys

LEGACY_HANDLER = "cmd_visto"


def register(sub, studio):
    v = sub.add_parser("visto", help="Registra el visto bueno de una etapa (el alumno eligió «Aprobar»)")
    v.add_argument("slug")
    v.add_argument("etapa", choices=["ideas", "guion", "plan", "voz", "personaje"])
    v.add_argument("--nota", default="")
    v.set_defaults(handler=studio.cmd_visto)


def run(args, studio):
    import aprobaciones
    d = studio.slug_dir(args.slug)
    if not (d / "meta.json").exists():
        sys.exit(f"No existe: {d}")
    try:
        meta = aprobaciones.aprobar_etapa(d, args.etapa, args.nota)
    except ValueError as exc:
        sys.exit(f"FALLA: {exc}")
    print(f"Visto bueno de «{args.etapa}» registrado. Estado: {meta['estado']}")
