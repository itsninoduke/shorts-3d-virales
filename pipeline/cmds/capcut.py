"""Comando capcut (W09): media + borrador de CapCut + sfx_timeline.csv + manifest + LEEME."""
import sys


def register(sub, studio):
    p = sub.add_parser("capcut", help="Exporta a CapCut: media, borrador, sfx_timeline.csv, manifest y LEEME")
    p.add_argument("slug")
    p.add_argument("--instalar", action="store_true", help="copia el borrador a la carpeta de CapCut (con CapCut cerrado)")
    p.set_defaults(handler=lambda a: run(a, studio))


def run(args, studio):
    import capcut_export
    d = studio.slug_dir(args.slug)
    try:
        m = capcut_export.exportar(d, instalar_en_capcut=args.instalar)
    except (FileNotFoundError, RuntimeError) as exc:
        sys.exit(f"FALLA: {exc}")
    print(f"capcut: {m['pistas']['clips_audio']} clips de audio (1 voz, 1 música, {m['pistas']['sfx']} SFX) en "
          f"{m['pistas']['audio']} pistas -> {d / 'capcut'}")
    for a in m["avisos"]:
        print("AVISO:", a)
    print(f"  Lee {d / 'capcut' / 'LEEME.md'} (camino 1: borrador; camino 2: arrastrar).")
