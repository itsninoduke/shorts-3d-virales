"""Comando estimar; registro independiente del núcleo."""
import json
import sys
from pathlib import Path

LEGACY_HANDLER = "cmd_estimar"


def register(sub, studio):
    p_estimar = sub.add_parser("estimar", help="Mide un cuadro Cycles/OptiX y estima horas GPU")
    p_estimar.add_argument("slug")
    p_estimar.add_argument("--shot", type=int, default=1)
    p_estimar.add_argument("--precios", type=Path, help="Tabla local de tarifas verificadas (microhistorias IA)")
    p_estimar.add_argument("--medicion", help="reutiliza un JSON medido en la GPU, sin render local")
    p_estimar.add_argument("--motor", choices=["cycles", "eevee"])
    p_estimar.add_argument("--resolucion", type=int, choices=[1080, 1440])
    p_estimar.add_argument("--muestras", type=int, choices=range(64, 129))
    p_estimar.add_argument("--segundos", type=float, help="duración objetivo si aún no hay plan")
    p_estimar.add_argument("--modo", choices=["calidad", "rapido"], default="calidad")
    p_estimar.add_argument("--gpu", choices=["alta", "media", "baja", "ninguna"], default="media",
                           help="tu tarjeta gráfica (alta: 16 GB+, media: 8-12 GB, baja: 6 GB o AMD/Intel, ninguna: solo CPU)")
    p_estimar.add_argument("--jobs", type=int, default=1, help="renders a la vez en tu equipo")
    p_estimar.add_argument("--json", action="store_true")
    p_estimar.set_defaults(handler=studio.cmd_estimar)


def run(args, studio):
    sys.path.insert(0, str(studio.PIPELINE_DIR))
    from estimate_3danim import estimate
    d = studio.slug_dir(args.slug)
    meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
    medido = args.medicion or (d / "benchmark" / "medicion.json").exists()
    if meta.get("formato") != "3d-animado" or not medido:
        import estimador
        import registro
        formato = meta.get("formato", "low-poly")
        e = estimador.estimar(d, formato, args.segundos, args.modo, args.gpu, max(1, args.jobs),
                              perfil=registro.project_format(d, formato=formato))
        (d / "estimacion.json").write_text(json.dumps(e, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(e, ensure_ascii=False) if args.json else estimador.mensaje(e))
        return
    options = studio.render_options(args, meta)
    path = Path(args.medicion) if args.medicion else d / "benchmark" / "medicion.json"
    if not args.medicion:
        studio.validate_render_request(args, meta)
        path.parent.mkdir(exist_ok=True)
        rc = studio.run_script("render.py", [str(studio.BLENDER_DIR / "scene_lowpoly_base.blend"), str(path.parent),
                                     "--format", "3d-animado", "--short", str(d), "--mode", "stills",
                                     "--shots", str(args.shot), "--benchmark", str(path), *options])
        if rc:
            sys.exit(rc)
    try:
        result = estimate(d, path, int(options[options.index("--resolucion") + 1]),
                          int(options[options.index("--muestras") + 1]))
    except (OSError, ValueError, KeyError) as exc:
        sys.exit(f"No se puede estimar: {exc}")
    (d / "estimacion.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{result['frames']} cuadros × {result['seconds_per_frame']:.3f} s/cuadro = {result['gpu_hours']:.3f} horas GPU")
    print(result["note"])
