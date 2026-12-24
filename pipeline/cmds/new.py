"""Comando new; registro independiente del núcleo."""
import json
import shutil
import sys
from datetime import datetime, timezone

LEGACY_HANDLER = "cmd_new"


def register(sub, studio):
    p_new = sub.add_parser("new", help="Crea carpeta para un short nuevo")
    p_new.add_argument("slug", help="Nombre corto (ej: tiburones, brazo-dormido)")
    p_new.add_argument("formato", nargs="?", default=None,
                           help=f"Formato: {', '.join(studio.format_ids())} (default: low-poly)")
    p_new.add_argument("--estilo", choices=["actual", "psx"], default="actual")
    p_new.add_argument("--premium", action="store_true",
                           help="acabado premium opcional (render en GPU): low-poly (luz moderna, lugares vivos, órganos "
                                "reales) o roblox (mundo 3D grande, 3:4, Cycles)")
    p_new.add_argument("--format", dest="format_option", choices=studio.format_ids())
    p_new.add_argument("--resolution", choices=["1080", "1440", "2k"], default="1080",
                           help="Cartoon: 1080 o 2k; documental horizontal: 1080 o 1440")
    p_new.add_argument("--perfil", choices=["pro"], help="Cartoon: «pro» = motor de acabado completo (formatos/cartoon-pro.md)")
    p_new.add_argument("--tema", help="tema del short; «auto» usa el elegido con studio.py ideas")
    p_new.set_defaults(handler=studio.cmd_new)


def _tema(studio, args, fmt, directory):
    """--tema (W08a): guarda el tema y deja meta.json en el estado «ideas» del flujo guiado."""
    valor = getattr(args, "tema", None)
    if not valor:
        return
    import aprobaciones
    try:
        tema = aprobaciones.tema_para_new(fmt, valor, studio.shorts_dir(), directory.parent.parent)
    except ValueError as exc:
        sys.exit(f"FALLA: {exc}")
    aprobaciones.fijar_tema(directory, tema)
    print(f"  Tema: {tema}")


def run(args, studio):
    slug = args.slug
    legacy_format = getattr(args, "format_opt", None)  # nombre antiguo del destino (F5); gana sin avisar
    optional_format = legacy_format or getattr(args, "format_option", None)
    if not legacy_format and optional_format and args.formato and optional_format != args.formato:
        sys.exit("El formato posicional y --format deben coincidir")
    fmt = optional_format or args.formato or "low-poly"
    if getattr(args, "premium", False) and fmt == "roblox":
        fmt = "roblox-premium"
    if fmt not in studio.format_ids():
        sys.exit(f"Formato '{fmt}' no válido. Opciones: {', '.join(studio.format_ids())}")
    profile = studio.get_format(fmt)
    if profile.get("status") == "planned":
        sys.exit(f"Formato {fmt} registrado, pendiente de implementación (W32/W33)")
    if getattr(args, "perfil", None) == "pro" and fmt != "cartoon":
        sys.exit("El perfil pro es del formato cartoon")
    if getattr(args,"estilo","actual") == "psx" and fmt != "low-poly":
        sys.exit("El estilo psx requiere formato low-poly")
    if getattr(args, "premium", False) and fmt not in ("low-poly", "roblox-premium"):
        sys.exit("--premium requiere formato low-poly o roblox")

    if profile.get("scaffold"):
        import importlib
        module, function = profile["scaffold"].split(":", 1)
        directory = getattr(importlib.import_module(module), function)(studio, args, profile)
        meta_path = directory / "meta.json"
        meta_path.write_text(json.dumps(studio.new_meta(json.loads(meta_path.read_text(encoding="utf-8"))),
                                        ensure_ascii=False, indent=2), encoding="utf-8")
        studio.mark_time(slug, "new")
        _tema(studio, args, fmt, directory)
        return

    if fmt in studio.IA_FORMATS:
        import re
        from pipeline.ia_video.scaffold import create
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug):
            sys.exit("Slug inválido: usa minúsculas, números y guiones")
        try:
            d = create(studio.slug_dir(slug), fmt)
        except (OSError, ValueError) as exc:
            sys.exit(f"FALLA: {exc}")
        meta_path = d / "meta.json"
        meta_path.write_text(json.dumps(studio.new_meta(json.loads(meta_path.read_text(encoding="utf-8"))), ensure_ascii=False, indent=2), encoding="utf-8")
        studio.mark_time(slug, "new")
        _tema(studio, args, fmt, d)
        print(f"Short IA creado: {d}\nEdita guion.md, biblia.json y planos.json; después ejecuta lint, prompts y estimar.")
        return

    d = studio.slug_dir(slug)
    if d.exists():
        sys.exit(f"Ya existe: {d}")

    d.mkdir(parents=True)
    (d / "shots").mkdir()
    (d / "frames").mkdir()
    (d / "stills").mkdir()

    # CTA, link y keyword de ManyChat: los tuyos, de config.json (o config.local.json).
    cfg = studio.load_config()
    meta = {
        "slug": slug,
        "formato": fmt,
        "titulo": "",
        "descripcion": "",
        "tags": cfg.get("tags_default", ["shorts", "curiosidades"]),
        "hashtags": cfg.get("hashtags_default", "#shorts"),
        "cta": cfg.get("cta_default", ""),
        "link": cfg.get("link_default", ""),
        "keyword_manychat": cfg.get("keyword_default", ""),
        "mood_musica": "curioso",   # curioso, epico, neutro o tenso (carpetas de recursos/musica-cc0)
        "created": datetime.now(timezone.utc).isoformat(),
    }
    if fmt == "roblox":
        meta.update(estilo="roblox", ficcion=True)
    if fmt == "roblox-premium":
        meta.update(estilo="actual", ficcion=True, mood_musica="premium")
    pro = fmt == "cartoon" and getattr(args, "perfil", None) == "pro"
    if fmt == "cartoon":
        meta.update(estilo="cartoon", resolution=getattr(args, "resolution", "1080"), ficcion=True)
    if pro:
        meta.update(perfil="pro", resolution="2k", resalta=[], parpadeos=[])
    if getattr(args, "estilo", "actual") == "psx":
        meta["estilo"] = "psx"
    if getattr(args, "premium", False) and fmt == "low-poly":
        meta.update(estilo="psx", premium=True)   # premium parte del flujo PSX (planos, audio y puertas)
    if fmt == "informacional-corte":
        meta.update(estilo="corte", calidad="1080", etapa="stills")
    if fmt == "3d-animado":
        meta["render"] = {"motor": "cycles", "resolucion": 1080, "muestras": 96, "dispositivo": "optix"}
    meta = studio.new_meta(meta)
    (d / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    say_template = (
        "# Escribe aquí el guion (say.txt)\n"
        "# Una sola pregunta de curiosidad, 70-96 palabras, 30 segundos.\n"
        "# Estructura: gancho (0-3s) + explicación (3-25s) + remate (25-30s)\n"
    )
    if fmt == "roblox":
        say_template = (studio.SKILL_ROOT / "ejemplos/roblox-demo/guion-completo.txt").read_text(encoding="utf-8")
        shutil.copyfile(studio.SKILL_ROOT / "ejemplos/roblox-demo/escenas.py", d / "escenas.py")
        template_plan = json.loads((studio.SKILL_ROOT / "ejemplos/roblox-demo/plan-completo.json").read_text(encoding="utf-8"))
        (d / "plan.json").write_text(json.dumps(template_plan, ensure_ascii=False, indent=2), encoding="utf-8")
    if fmt == "roblox-premium":
        demo = studio.SKILL_ROOT / "ejemplos/roblox-premium-demo"
        say_template = (demo / "guion.txt").read_text(encoding="utf-8")
        shutil.copyfile(demo / "escenas.py", d / "escenas.py")
        shutil.copyfile(demo / "plan.json", d / "plan.json")
    if pro:
        demo = studio.SKILL_ROOT / "ejemplos/cartoon-pro-demo"
        say_template = (demo / "say.txt").read_text(encoding="utf-8")
        for nombre in ("planos.py", "sonido_pro.json"):
            shutil.copyfile(demo / nombre, d / nombre)
        sys.path.insert(0, str(studio.SKILL_ROOT / "setup"))
        from check import orden, pide_ampersand
        nota = "En PowerShell, pon & delante:\n" if pide_ampersand() else ""
        (d / "LEEME.md").write_text(
            "# Cartoon pro\n\nEste short empieza con el ejemplo «El radar». Escribe tu historia en say.txt, saca la voz y\n"
            "después reescribe planos.py y sonido_pro.json con los tiempos de words.json: los del ejemplo son de otra voz.\n"
            f"Primera vez (biblioteca, 141 MB):\n{nota}\n    {orden('setup/descargar_cartoon_pro.py', aviso=False)}\n\n"
            "Pasos exactos: formatos/cartoon-pro.md de la skill.\n", encoding="utf-8")
    elif fmt == "cartoon":
        say_template = (studio.SKILL_ROOT / "ejemplos/cartoon-demo/plantilla.txt").read_text(encoding="utf-8")
        shutil.copyfile(studio.SKILL_ROOT / "ejemplos/cartoon-demo/escenas.py", d / "escenas.py")
        (d / "LEEME.md").write_text(
            "# Cartoon\n\nEscribe una historia de 95–190 palabras y 30–70 s.\n"
            "Acabado completo (recomendado): tablero.json + lugares/ y pipeline/toon/armar_short.py.\n"
            "escenas.py trae ocho escenas de muestra del kit simple.\n"
            "Pasos exactos: formatos/cartoon.md de la skill.\n", encoding="utf-8")
    if fmt == "3d-animado":
        say_template = ("# ¿Qué pasa si…? / Así funciona…; 30-60 s.\n"
                        "# Una frase por línea y por plano; 1,5-3 s por plano, 2,3-3,2 palabras/s.\n"
                        "# Escribe 10-40 frases; consulta formatos/3d-animado.md.\n")
        shutil.copyfile(studio.SKILL_ROOT / "ejemplos/3d-animado-demo/escenas.py", d / "escenas.py")
    if fmt == "informacional-corte":
        say_template = ("# «Cómo funciona X por dentro»: 60-110 palabras (diana 85), 2,6-3,3 palabras/s, 8-14 frases de <= 11 palabras.\n"
                        "# Gancho de acción en 2 s que nombre lo que se ve por dentro (dentro, debajo, capa...), recorrido por capas,\n"
                        "# un dato que sorprende y un remate de escala. Consulta formatos/informacional-corte.md.\n")
        shutil.copyfile(studio.SKILL_ROOT / "ejemplos/informacional-corte-demo/escenas.py", d / "escenas.py")
    (d / "say.txt").write_text(say_template, encoding="utf-8")

    facts_template = (
        "# facts.md — Verificación de datos (NO sale en el video)\n"
        "# Cada dato empieza con \"- \" y lleva debajo mínimo 2 líneas \"Fuente N:\" con URL.\n\n"
        "- Dato 1: ...\n"
        "  Fuente 1: ... — https://...\n"
        "  Fuente 2: ... — https://...\n"
    )
    if fmt in ("roblox", "roblox-premium"):
        facts_template = "# Ficción\nHistoria original. Si introduces afirmaciones reales, documenta sus fuentes y cambia ficcion a false.\n"
    if pro:
        facts_template = (studio.SKILL_ROOT / "ejemplos/cartoon-pro-demo/facts.md").read_text(encoding="utf-8")
    elif fmt == "cartoon":
        facts_template = "# Ficción\nHistoria inventada. Si añades afirmaciones reales, documéntalas con dos fuentes por dato.\n"
    (d / "facts.md").write_text(facts_template, encoding="utf-8")

    if fmt == "3d-documental":
        from template_doc import scaffold
        meta["resolution"] = [2560, 1440] if getattr(args, "resolution", "1080") == "1440" else [1920, 1080]
        scaffold(d, meta)

    studio.mark_time(slug, "new")
    _tema(studio, args, fmt, d)
    print(f"Short creado: {d}")
    print(f"  Formato: {fmt}")
    print(f"  Siguiente: escribe el guion en {d / 'say.txt'}")
    print(f"  O dile a Claude: \"guion {slug}\"")
    if meta["keyword_manychat"] in ("", "PALABRA") or "tu-sitio.com" in meta["link"]:
        print("  Aviso: el CTA, el link y la keyword son de marcador. Pon los tuyos en "
              "pipeline/config.local.json (cta_default, link_default, keyword_default) "
              f"o edita {d / 'meta.json'}.")
