"""Comando planos; registro independiente del núcleo."""
import json
import sys

LEGACY_HANDLER = "cmd_planos"


def register(sub, studio):
    p_planos = sub.add_parser("planos", help="Instrucciones para escribir plan de planos")
    p_planos.add_argument("slug")
    p_planos.set_defaults(handler=studio.cmd_planos)


def run(args, studio):
    d = studio.slug_dir(args.slug)
    studio.check_prereqs(args.slug, "planos")

    words_path = d / "words.json"
    words = json.loads(words_path.read_text(encoding="utf-8"))
    total_dur = words[-1]["end"] if words else 0
    n_words = len(words)

    meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
    fmt = meta.get("formato", "low-poly")
    cfg = studio.load_config()
    fps = studio.render_config(fmt, cfg)["fps"]

    if fmt == "3d-documental":
        print(f"Edita {d / 'plan.json'}: capítulos, gráficos, escenas e insertos; mediana de plano 3–8 s.")
        print(f"studio.py shot_plan {args.slug} ajusta el plan temporal a la duración de la voz.")
        studio.mark_time(args.slug, "planos_start")
        return
    if meta.get("estilo") == "psx":
        proposal = d / "plan.json"
        if proposal.exists():
            sys.exit("plan.json ya existe; revísalo y corre studio.py shot_plan")
        rc = studio.run_script("shot_plan.py", [str(words_path), "--estilo", "psx", "--plan-out",
                                         str(proposal), "-o", str(d / "shots.json")])
        sys.exit(rc)

    print(f"\n=== PLANOS para {args.slug} ({fmt}) ===\n")
    print(f"Palabras: {n_words}, duración: {total_dur:.1f}s, fps: {fps}")
    if fmt == "roblox-premium":
        print("Planos: 4–12 en 26–45 s, de 2 a 16 s; corta al empezar una frase. La cámara nunca se detiene.")
    elif fmt == "roblox":
        print("Planos: 30–60 en 35–60 s; mediana 0,8–1,6 s. Puedes usar start_s/end_s para reacciones.")
    elif fmt == "cartoon":
        print("Planos: 35–70, 0,8–2 s, mediana 0,8–1,8 s\n")
    elif fmt == "3d-animado":
        print("Una frase por plano; 1,5-3 s por plano.\n")
    else:
        print(f"Planos diana: ~9 (cada ~{total_dur/9:.1f}s)\n")
    print("Claude: escribe plan.json con la lista de planos.")
    print(f"Carpeta: {d}\n")
    print("Formato plan.json:")
    print('  [')
    print('    {"start_word": 0, "end_word": 8, "cam_type": "medium", "description": "intro",')
    print('     "lugar": "sala", "tipo": "medio", "camara": "dolly", "props": []},')
    print('    {"start_word": 9, "end_word": 20, "cam_type": "close", "description": "detalle",')
    print('     "lugar": "laboratorio", "tipo": "primer_plano", "camara": "fija", "props": ["organ"]},')
    print('    ...')
    print('  ]')
    print(f"\nstart_word/end_word = índices 0-based en words.json ({n_words} palabras)")
    print("cam_type: close, medium, wide, top, dolly")
    print("\nCampos de variedad (el gate qa_variedad los pide al correr `storyboard`; sin `lugar` falla):")
    print("  lugar  (obligatorio): el escenario del plano, una o dos palabras (\"sala\", \"cocina\", \"cielo\").")
    try:
        from variedad import limites, TIPOS, CAMARAS
        import registro
        lim = limites(registro.get_format(fmt))
        print(f"         Al menos {lim['lugares_min']} lugares distintos; ninguno más del {lim['lugar_max_pct']} % del tiempo.")
        print(f"  tipo   ({'/'.join(TIPOS)}): si lo omites sale de cam_type (wide/top=general, medium=medio, close=primer_plano).")
        print(f"  camara ({'/'.join(CAMARAS)}): si la omites cuenta como fija (dolly con cam_type dolly) y qa_variedad "
              f"permite como mucho {lim['fija_max_pct']} % de planos con cámara fija: pon travelling, paneo, dolly u orbita "
              f"en al menos 1 de cada 4 planos.")
    except Exception:
        print("  tipo (general/medio/primer_plano/inserto/contraplano/pov) y camara (fija/travelling/paneo/dolly/orbita/mano).")
    print("  Ponlos ahora: si faltan, `storyboard` falla en qa_variedad y tienes que rehacer los stills.")
    print(f"\nDespués corre: studio.py shot_plan {args.slug}")
    print("  (convierte plan.json + words.json -> shots.json con frame ranges)")

    studio.mark_time(args.slug, "planos_start")
