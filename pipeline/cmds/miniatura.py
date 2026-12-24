"""Comando miniatura; registro independiente del núcleo."""
import os
import json
import sys

LEGACY_HANDLER = "cmd_miniatura"


def register(sub, studio):
    p_mini = sub.add_parser("miniatura", help="Renderiza thumbnail")
    p_mini.add_argument("slug")
    p_mini.add_argument("--ref", help="PNG/JPEG de referencia: genera un plan editable")
    p_mini.add_argument("--plan", help="Ruta a un thumb_plan.json existente")
    p_mini.add_argument("--paneles", type=int, choices=[2, 3])
    p_mini.add_argument("--crop", type=int, nargs=4, help="Encuadre de la referencia: x0 y0 x1 y1")
    p_mini.add_argument("--solo-plan", action="store_true", help="No requiere Blender")
    p_mini.add_argument("--regenerar-plan", action="store_true", help="Reemplaza explícitamente el plan existente")
    p_mini.add_argument("--preview", action="store_true", help="EEVEE 1280x720; conserva el master")
    p_mini.add_argument("--blender", help="Ruta al ejecutable de Blender")
    p_mini.add_argument("--instruccion", help="Describe la miniatura en lenguaje natural (W24)")
    p_mini.add_argument("--observaciones", help="JSON con lo que ves en la referencia")
    p_mini.add_argument("--preset", choices=["documental"])
    p_mini.add_argument("--etapas", help="arcilla,color,final")
    p_mini.add_argument("--escala", type=float)
    p_mini.add_argument("--muestras", type=int)
    p_mini.add_argument("--verificar", action="store_true", help="Cajas verdes por objeto")
    p_mini.add_argument("--cortinilla", help="Referencia para la cortinilla 50/50")
    p_mini.add_argument("--recolor", nargs=2, metavar=("OBJETO", "COLOR"))
    p_mini.add_argument("--referencia-prompt")
    p_mini.set_defaults(handler=studio.cmd_miniatura)


def run(args, studio):
    d = studio.slug_dir(args.slug)

    meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
    fmt = meta.get("formato", "low-poly")

    nuevo = (fmt == "miniatura" or (d / "thumb_plan.json").exists()
             or any(getattr(args, key, None) for key in
                    ("ref", "plan", "paneles", "solo_plan", "preview", "regenerar_plan", "crop", "blender",
                     "instruccion", "etapas", "verificar", "cortinilla", "recolor", "preset")))
    if nuevo:
        arguments = [str(d)]
        for name in ("ref", "plan", "paneles", "blender", "instruccion", "observaciones", "preset", "etapas", "escala",
                     "muestras", "cortinilla", "referencia_prompt"):
            value = getattr(args, name, None)
            if value:
                arguments.extend(["--" + name.replace("_", "-"), str(value)])
        if getattr(args, "recolor", None):
            arguments.extend(["--recolor"] + list(args.recolor))
        for name in ("solo_plan", "preview", "regenerar_plan", "verificar"):
            if getattr(args, name, False):
                arguments.append("--" + name.replace("_", "-"))
        if getattr(args, "crop", None):
            arguments.extend(["--crop"] + [str(x) for x in args.crop])
        studio.mark_time(args.slug, "miniatura_start")
        rc = studio.run_script("thumbnail.py", arguments)
        studio.mark_time(args.slug, "miniatura_step_ok" if rc == 0 else "miniatura_fail")
        sys.exit(rc)

    blend = studio.BLENDER_DIR / "scene_thumbnail_base.blend"
    if not blend.exists():
        sys.exit(f"Escena de miniatura no encontrada: {blend}")

    out = d / "thumbnail.png"
    studio.mark_time(args.slug, "miniatura_start")

    rc = studio.run_script("render.py", [str(blend), str(d), "--format", "miniatura"])
    if rc == 0:
        pngs = sorted(d.glob("frame_*.png"))
        if pngs:
            os.replace(pngs[0], out)   # en Windows rename falla si ya existe
            for extra in pngs[1:]:
                extra.unlink()
        studio.mark_time(args.slug, "miniatura_done")
        print(f"Miniatura: {out}")
    sys.exit(rc)
