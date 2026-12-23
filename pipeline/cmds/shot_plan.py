"""Comando shot_plan; registro independiente del núcleo."""
import json
import sys

LEGACY_HANDLER = "cmd_shot_plan"


def register(sub, studio):
    p_sp = sub.add_parser("shot_plan", help="Convierte plan.json + words.json en shots.json")
    p_sp.add_argument("slug")
    p_sp.set_defaults(handler=studio.cmd_shot_plan)


def _es_tablero(d):
    """Cartoon de acabado completo: `armar_short.py` ya escribe shots.json desde tablero.json (no hay plan.json)."""
    try:
        meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return meta.get("formato") == "cartoon" and (d / "short.json").exists()


def _validar_tablero(args, studio, d):
    """Mismo gate plan_check, sin reconvertir nada: el plan de planos es el shots.json del tablero."""
    for nombre in ("shots.json", "words.json"):
        if not (d / nombre).exists():
            sys.exit(f"No existe {d / nombre}. Vuelve a correr pipeline/toon/armar_short.py (ver formatos/cartoon.md).")
    print("Ruta tablero: shots.json viene de armar_short.py; solo corro el gate plan_check.")
    studio.mark_time(args.slug, "planos_done")
    rc = studio.run_script("plan_check.py", [str(d)])
    studio.mark_time(args.slug, "plan_check_pass" if rc == 0 else "plan_check_fail")
    if rc == 0:
        print(f"Siguiente: studio.py stills {args.slug}")
    else:
        print("Corrige tablero.json (o say.txt / facts.md), vuelve a correr armar_short.py y repite shot_plan.")
    sys.exit(rc)


def run(args, studio):
    """Convert plan.json + words.json into shots.json with frame ranges."""
    d = studio.slug_dir(args.slug)
    plan = d / "plan.json"
    words = d / "words.json"

    if _es_tablero(d):
        return _validar_tablero(args, studio, d)

    if not plan.exists():
        sys.exit(f"No existe {plan}. Crea plan.json primero (ver 'studio.py planos {args.slug}').")
    if not words.exists():
        sys.exit(f"No existe {words}.")

    meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
    fmt = meta.get("formato", "low-poly")

    try:  # aviso temprano: qa_variedad (en `storyboard`) exige `lugar` en cada plano
        import variedad
        _, faltan = variedad.normalizar(json.loads(plan.read_text(encoding="utf-8")))
        if faltan and fmt != "3d-documental":
            print(f"AVISO: los planos {faltan[:12]} no traen `lugar` (o `tipo` válido) en plan.json; `storyboard` fallará en "
                  f"qa_variedad. Añádelos ahora (ver `studio.py planos {args.slug}`).")
    except Exception:
        pass
    sp_args = [str(words), str(plan), "-o", str(d / "shots.json"), "--format", fmt]
    if meta.get("estilo") == "psx":
        sp_args += ["--estilo", "psx"]
    voice = d / "voz_cut.wav"
    if not voice.exists():
        voice = d / "voz.wav"
    if voice.exists():
        sp_args += ["--audio", str(voice)]
    rc = studio.run_script("shot_plan.py", sp_args)
    if rc != 0:
        sys.exit(rc)
    studio.mark_time(args.slug, "planos_done")
    # Gate: guion + fuentes + planos. Si falla, no se renderiza.
    rc = studio.run_script("plan_doc.py" if fmt == "3d-documental" else "plan_check.py", [str(d)])
    studio.mark_time(args.slug, "plan_check_pass" if rc == 0 else "plan_check_fail")
    if rc == 0:
        print(f"Siguiente: escribe {d / 'escenas.py'} (una función plano_N(kit, shot) por plano)"
              f" y corre: studio.py stills {args.slug}")
    sys.exit(rc)
