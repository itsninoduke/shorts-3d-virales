"""Comando stills; registro independiente del núcleo."""
import json
import sys

LEGACY_HANDLER = "cmd_stills"


def register(sub, studio):
    p_stills = sub.add_parser("stills", help="Render de stills de preview")
    p_stills.add_argument("slug")
    p_stills.add_argument("--shots", default="all", help="all o 1,3,5 (repetir solo esos)")
    p_stills.add_argument("--motor", choices=["cycles", "eevee"])
    p_stills.add_argument("--resolucion", type=int, choices=[1080, 1440])
    p_stills.add_argument("--muestras", type=int, choices=range(64, 129))
    p_stills.add_argument("--preview", action="store_true", help="3d-animado: 540x960, 16 muestras, salida separada")
    p_stills.set_defaults(handler=studio.cmd_stills)


def run(args, studio):
    d = studio.slug_dir(args.slug)
    studio.check_prereqs(args.slug, "stills")

    meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
    fmt = meta.get("formato", "low-poly")
    studio.validate_render_request(args, meta)

    blend_name = studio.get_format(fmt)["blend"]
    blend = studio.BLENDER_DIR / blend_name

    if not blend.exists():
        sys.exit(f"Escena no encontrada: {blend}")

    if not (d / "escenas.py").exists():
        sys.exit(f"Falta {d / 'escenas.py'}: una función plano_N(kit, shot) por plano "
                 f"(ver ejemplos/ y blender/kit_lowpoly.py).")

    preview = getattr(args, "preview", False)
    stills_dir = d / "preview" / "stills" if preview else d / "stills"
    stills_dir.mkdir(parents=True, exist_ok=True)

    print(f"Renderizando stills de preview ({fmt})...")
    studio.mark_time(args.slug, "stills_start")
    rc = studio.run_script("render.py", [str(blend), str(stills_dir), "--format", fmt,
                                  "--short", str(d), "--mode", "stills", "--shots", args.shots,
                                  "--estilo", ("actual" if fmt in ("roblox", "roblox-premium") else "premium" if meta.get("premium") else meta.get("estilo", "actual")),
                                  *studio.render_options(args, meta)]
                                 + (["--resolution", meta.get("resolution", "1080")] if fmt == "cartoon" else []))
    if rc == 0:
        studio.mark_time(args.slug, "stills_done")
        n = len(list(stills_dir.glob("*.png")))
        print(f"  {n} stills en {stills_dir}")
        if preview:
            print("  Preview 540x960: revisión local; no acredita los gates del render final.")
        else:
            print("  Siguiente: abre cada still y corre los gates (stills_check + critic --auto):")
            print(f"    studio.py revisar {args.slug}")
    sys.exit(rc)
