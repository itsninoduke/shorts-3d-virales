"""Comandos sfx y voces (W06). `sfx` arma sfx_hits.json desde el plan; `voces` pone el speaker en words.json."""
import json
import sys


def register(sub, studio):
    p = sub.add_parser("sfx", help="Plan de SFX por reglas (sfx_hits.json) o un SFX desde texto")
    p.add_argument("slug")
    p.add_argument("--generar", metavar="TEXTO", help="crea un SFX desde texto (Fish; si no, receta) en sfx_propios/")
    p.add_argument("--nombre", default=None, help="nombre del archivo con --generar")
    p.add_argument("--duracion", type=float, default=2.0)
    p.add_argument("--sin-fish", action="store_true", help="no gastar créditos de Fish: solo recetas")
    p.set_defaults(handler=lambda a: run_sfx(a, studio))
    v = sub.add_parser("voces", help="Pone `speaker` en words.json según el guion con >> PERSONAJE:")
    v.add_argument("slug")
    v.set_defaults(handler=lambda a: run_voces(a, studio))


def run_sfx(args, studio):
    import sfx_plan
    d = studio.slug_dir(args.slug)
    if args.generar:
        nombre = args.nombre or "sfx_" + "".join(c if c.isalnum() else "_" for c in args.generar.lower())[:30]
        r = sfx_plan.sfx_desde_texto(args.generar, d / "sfx_propios" / f"{nombre}.wav", args.duracion,
                                     usar_fish=not args.sin_fish)
        print(f"SFX ({r['origen']}): {r['archivo']}")
        return
    hits, dur = sfx_plan.escribir(d)
    dens = f", {len(hits) / dur:.2f} SFX/s" if dur else ""
    print(f"sfx_hits.json: {len(hits)} hits{dens}")
    if (d / "sfx_creditos.txt").exists():
        print("  Usa efectos CC BY: pega sfx_creditos.txt en la descripción del video.")


def run_voces(args, studio):
    import guion_dialogo
    d = studio.slug_dir(args.slug)
    if not (d / "words.json").exists():
        sys.exit("Falta words.json: corre `cortar` primero.")
    pal = guion_dialogo.aplicar_a_carpeta(d)
    print(f"speaker en {sum(1 for p in pal if p.get('speaker'))}/{len(pal)} palabras")
