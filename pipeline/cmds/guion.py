"""Comando guion; registro independiente del núcleo."""
import json
import sys

LEGACY_HANDLER = "cmd_guion"


def register(sub, studio):
    p_guion = sub.add_parser("guion", help="Instrucciones para escribir el guion")
    p_guion.add_argument("slug")
    p_guion.add_argument("--tema", help="fija o cambia el tema antes de escribir el guion")
    p_guion.set_defaults(handler=studio.cmd_guion)


def run(args, studio):
    d = studio.slug_dir(args.slug)
    if not d.exists():
        sys.exit(f"No existe: {d}. Corre 'studio.py new {args.slug} <formato>' primero.")

    if getattr(args, "tema", None):
        import aprobaciones
        aprobaciones.fijar_tema(d, args.tema.strip(), etapa="guion")
    meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
    fmt = meta.get("formato", "low-poly")
    if meta.get("tema"):
        print(f"Tema: {meta['tema']}")
    if meta.get("estado") == "ideas":
        import aprobaciones
        aprobaciones.fijar_tema(d, meta["tema"], etapa="guion")

    if fmt == "3d-documental":
        print(f"Escribe un documental de 3–8 minutos con capítulos en {d / 'say.txt'}.")
        print(f"Revisa datos.csv, facts.md y plan.json. Guía: {studio.FORMATOS_DIR / '3d-documental.md'}")
        studio.mark_time(args.slug, "guion_start")
        return

    print(f"\n=== GUION para {args.slug} ({fmt}) ===\n")
    print("Claude: escribe say.txt y facts.md para este short.")
    print(f"Carpeta: {d}\n")
    if fmt == "roblox-premium":
        print("«En este mundo, <regla rara>» → ejemplos → «solo hay una regla» → «pero lo raro es…» → héroe → suceso → giro → vuelta al principio.")
        print("Solo narrador, 70–140 palabras, 26–45 s; 4–12 planos largos con la cámara siempre en movimiento.")
        print(f"Guía: {studio.FORMATOS_DIR / 'roblox.md'} (sección Premium)")
        studio.mark_time(args.slug, "guion_start")
        return
    if fmt == "roblox":
        print("Historia de 100–140 palabras y 35–60 s: noob, pro, hacker, mamá; diálogo y remate.")
        print("Usa «» o MAYÚSCULAS para gritos rojos; 30–60 planos, mediana 0,8–1,6 s.")
        print(f"Guía: {studio.FORMATOS_DIR / 'roblox.md'}")
        studio.mark_time(args.slug, "guion_start")
        return
    print("Reglas:")
    if fmt == "cartoon":
        print("  - Narrador, deseo, obstáculo, escalada y giro irónico")
        print("  - 95–190 palabras (3,2 pal/s); duración real 30–70 s; español neutro y tuteo")
        print(f"Guía y ejemplos: {studio.FORMATOS_DIR / 'cartoon.md'}")
        studio.mark_time(args.slug, "guion_start")
        return
    print("  - UNA pregunta central de curiosidad (curiosity gap); el gate plan_check admite como máximo 2 preguntas")
    print("  - 30-60 s; 70-192 palabras" if fmt == "3d-animado" else "  - 70-96 palabras (diana 83)")
    print("  - 3.0-3.6 palabras/segundo (diana 3.4); 25-30 s" if meta.get("estilo") == "psx"
          else "  - 2.3-3.2 palabras/segundo (diana 2.77)")
    print("  - Una frase por plano de 1,5-3 s (10-40 planos)" if fmt == "3d-animado" else "  - 4-8 frases")
    print("  - Español neutro, tuteo, cero voseo")
    print("  - Sin salvedades, sin fillers")
    print("  - Cada dato con 2+ fuentes en facts.md")
    print(f"\nFormato: {fmt}")

    guide_path = studio.FORMATOS_DIR / f"{fmt}.md"
    if guide_path.exists():
        print(f"Guía de formato: {guide_path}")

    print(f"\nArchivos a crear:")
    print(f"  {d / 'say.txt'}       — lo que dice la voz, EXACTO")
    print(f"  {d / 'facts.md'}      — verificación de datos")
    print(f"  {d / 'meta.json'}     — llena título y descripción")

    studio.mark_time(args.slug, "guion_start")
