"""Comando storyboard (W05): stills -> storyboard.pdf + storyboard.jpg. Los formatos de video IA los atiende su adaptador."""
import sys

LEGACY_HANDLER = "cmd_storyboard"


def register(sub, studio):
    p = sub.add_parser("storyboard", help="Storyboard PDF/JPG con lado a lado (stills ya renderizados)")
    p.add_argument("slug")
    p.add_argument("--ref", help="carpeta con pNN.jpg del original (por defecto <short>/ref)")
    p.add_argument("--titulo")
    p.set_defaults(handler=studio.cmd_storyboard)


def run(args, studio):
    import storyboard
    d = studio.slug_dir(args.slug)
    try:
        r = storyboard.construir(d, titulo=getattr(args, "titulo", None), ref_dir=getattr(args, "ref", None))
    except ValueError as exc:
        sys.exit(f"FALLA: {exc}")
    print(f"Storyboard: {r['vinetas']} viñetas, {r['paginas']} páginas, qa_variedad {'PASA' if r['qa_variedad'] else 'FALLA'}")
    print(f"  {r['pdf']}\n  {r['jpg']}")
    print("  Siguiente: studio.py clay " + args.slug + " (con Blender local; sin él, en la nube: formatos/render-nube.md, "
          "`cloud_pack.py --etapa clay`) y luego studio.py aprobar " + args.slug)
