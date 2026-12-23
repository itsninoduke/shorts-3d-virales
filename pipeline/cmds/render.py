"""Comando render; registro independiente del núcleo."""
import json
import sys

LEGACY_HANDLER = "cmd_render"


def register(sub, studio):
    p_render = sub.add_parser("render", help="Render completo en Blender")
    p_render.add_argument("slug")
    p_render.add_argument("--shots", default="all", help="all o 1,3,5 (repetir solo esos)")
    p_render.add_argument("--cuadros", default="",
                          help="re-renderiza SOLO estos cuadros (1081,1212), p. ej. los que `recibir` dijo que faltan; "
                               "no borra los demás")
    p_render.add_argument("--cambiados", action="store_true",
                          help="cartoon pro: dibuja solo los planos que cambiaron o no están completos")
    p_render.add_argument("--force", action="store_true", help="renderiza aunque falten gates")
    p_render.add_argument("--motor", choices=["cycles", "eevee"])
    p_render.add_argument("--resolucion", type=int, choices=[1080, 1440])
    p_render.add_argument("--muestras", type=int, choices=range(64, 129))
    p_render.add_argument("--preview", action="store_true", help="3d-animado: 540x960, 16 muestras, salida separada")
    p_render.add_argument("--modo", choices=["calidad", "rapido"], default="calidad",
                          help="rapido: un solo render sin revisar cuadros; deja «borrador» y no pasa `final`")
    p_render.add_argument("--sin-aprobacion", action="store_true", help="solo corridas automáticas explícitas; queda anotado")
    p_render.set_defaults(handler=studio.cmd_render)


AVISO_RAPIDO = """
⚠️ OJO: ASÍ EL VIDEO SALE PEOR.
El modo rápido quita las revisiones que sostienen la calidad:
- Un solo vistazo a una hoja de contacto, con tope de 2 rondas.
- Nadie mira los cuadros ya renderizados: fallos de cara, manos, sincronía o recortes llegan al video.
- Un único render por plano, sin correcciones posteriores.
Ahorra tiempo de trabajo; no mejora nada. El resultado queda marcado como «borrador» y no pasa `final`.
"""


def _anotar_modo(d, shots_arg, modo):
    """Anota en frames/render.json el modo de los planos recién renderizados; `final` rechaza los borradores."""
    stamp = d / "frames" / "render.json"
    if not stamp.is_file():
        return
    data = json.loads(stamp.read_text(encoding="utf-8"))
    shots = data.get("shots", {})
    ultimo = max((i.get("epoch", 0) for i in shots.values()), default=0)
    ids = [k for k, i in shots.items() if i.get("epoch", 0) >= ultimo - 2] if shots_arg != "all" else list(shots)
    for k in ids:
        shots[k]["modo"] = modo
    stamp.write_text(json.dumps(data, indent=2), encoding="utf-8")


def run(args, studio):
    d = studio.slug_dir(args.slug)
    studio.check_prereqs(args.slug, "render")
    studio.exigir_aprobacion(d, args)

    meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
    fmt = meta.get("formato", "low-poly")
    modo = getattr(args, "modo", "calidad")
    if modo == "rapido":
        print(AVISO_RAPIDO)
        if fmt == "3d-animado":
            args.muestras = getattr(args, "muestras", None) or 64
        elif not getattr(args, "motor", None) and str(studio.get_format(fmt).get("engine", "")).upper() != "EEVEE":
            args.motor = "eevee"
    studio.validate_render_request(args, meta)
    cfg = studio.load_config()

    blend_name = studio.get_format(fmt)["blend"]
    blend = studio.BLENDER_DIR / blend_name

    if not blend.exists():
        sys.exit(f"Escena no encontrada: {blend}")

    # El preview es independiente de los cuadros y sellos finales.
    preview = getattr(args, "preview", False)
    if not args.force and not preview:
        pend = [g for g in (spec["id"] for spec in studio.gate_specs(studio.project_format(d), "render"))
                if not studio.gate_passed(d, g)]
        if pend:
            sys.exit(f"Gates sin pasar: {', '.join(pend)}. Corre: studio.py revisar {args.slug} "
                     f"(el critic cuenta solo en modo --auto, revisor independiente; "
                     f"--force se salta los gates y queda anotado).")
    elif args.force and not preview:
        studio.mark_time(args.slug, "render_force_sin_gates")

    frames_dir = d / "preview" / "frames" if preview else d / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    cuadros = (getattr(args, "cuadros", "") or "").strip()
    if cuadros and args.shots == "all":
        sys.exit("--cuadros necesita --shots con los planos a los que pertenecen esos cuadros")
    if args.shots == "all":
        for old in frames_dir.glob("*.png"):
            old.unlink()
        (frames_dir / studio.RENDER_STAMP).unlink(missing_ok=True)

    print(f"Renderizando ({fmt})...")
    studio.mark_time(args.slug, "render_start")

    rc = studio.run_script("render.py", [str(blend), str(frames_dir), "--format", fmt,
                                  "--short", str(d), "--mode", "frames", "--shots", args.shots,
                                  "--estilo", ("actual" if fmt in ("roblox", "roblox-premium") else "premium" if meta.get("premium") else meta.get("estilo", "actual")),
                                  *studio.render_options(args, meta)]
                                 + (["--cuadros", cuadros] if cuadros else [])
                                 + (["--resolution", meta.get("resolution", "1080")] if fmt == "cartoon" else []))
    if rc != 0:
        sys.exit(rc)

    # El upscale NEAREST del low-poly lo hace armar (ffmpeg), sin carpeta intermedia.
    if preview:
        print(f"Preview listo: {frames_dir}")
        return
    studio.write_render_stamp(d, args.shots, forzado=bool(args.force))
    _anotar_modo(d, args.shots, modo)
    studio.mark_time(args.slug, "render_done")
    n = len(list(frames_dir.glob("*.png")))
    print(f"Render completo: {n} frames")
