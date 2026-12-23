"""Comando clay (W05): prueba de movimiento en arcilla -> clay.mp4 (540x960, con voz y subtítulos)."""
import json
import sys

LEGACY_HANDLER = "cmd_clay"


def register(sub, studio):
    p = sub.add_parser("clay", help="Prueba de movimiento en arcilla (clay.mp4)")
    p.add_argument("slug")
    p.add_argument("--shots", default="all")
    p.add_argument("--dry-run", action="store_true", help="solo lista los comandos de Blender")
    p.add_argument("--medir", action="store_true", help="solo mide el movimiento de clay/frames (primer vs último cuadro, >= 3 %%)")
    p.add_argument("--motivo", help="con --shots: deja anotado por qué un plano se queda como está al tope de rondas")
    p.add_argument("--solo-ensamblar", action="store_true", help="arma clay.mp4 con los frames de clay/frames")
    p.set_defaults(handler=studio.cmd_clay)


def run(args, studio):
    import clay
    import render
    d = studio.slug_dir(args.slug)
    meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
    fmt = meta.get("formato", "low-poly")
    if fmt in clay.SIN_CLAY:
        sys.exit(f"El formato {fmt} no usa clay de Blender (su storyboard ya son los fotogramas o gráficos). "
                 "Usa aprobar --sin-clay.")
    perfil = studio.get_format(fmt)
    fps = perfil["fps"]
    if getattr(args, "motivo", None):
        if args.shots == "all":
            sys.exit("--motivo necesita --shots con los planos concretos")
        clay.anotar_motivo(d, [int(x) for x in args.shots.split(",") if x.strip()], args.motivo)
        print("Motivo anotado en clay/rondas.json")
        return
    if getattr(args, "medir", False):
        try:
            ms = clay.medir_planos(d)
        except (OSError, ValueError) as exc:
            sys.exit(f"FALLA: {exc}")
        for m in ms:
            if m["pixeles_cambiados_pct"] is None:
                print(f"  plano {m['plano']:2d}: sin medir ({m.get('nota') or 'faltan cuadros'}): baja `clay/frames` de la nube "
                      f"a shorts/{args.slug}/clay/frames y repite `clay --medir`")
            else:
                print(f"  plano {m['plano']:2d}: {m['pixeles_cambiados_pct']} % {'OK' if m['ok'] else 'BAJO (menos de 3 % de movimiento)'}")
        sys.exit(0 if all(m["ok"] for m in ms) else 1)
    if not args.solo_ensamblar:
        blend = studio.BLENDER_DIR / perfil["blend"]
        cfg = studio.load_config()
        blender = "blender" if args.dry_run else render.find_blender(cfg.get("blender_bin", "blender"))
        try:
            res = clay.render_clay(d, fmt, blend, blender, fps, args.shots, meta.get("estilo", "actual"), args.dry_run)
        except ValueError as exc:
            sys.exit(f"FALLA: {exc}")
        if args.dry_run:
            for c in res:
                print(" ".join(map(str, c)))
            return
        if res:
            sys.exit(f"Planos con error: {res}")
    salida, nota = clay.ensamblar(d, d / "clay" / "frames", fps)
    print(f"clay.mp4 listo ({nota}): {salida}")
