"""Comando armar; registro independiente del núcleo."""
import json
import sys

LEGACY_HANDLER = "cmd_armar"


def register(sub, studio):
    p_armar = sub.add_parser("armar", aliases=["finish"], help="Ensambla video final + subtítulos")
    p_armar.add_argument("slug")
    p_armar.add_argument("--sin-aprobacion", action="store_true", help="Flujo IA: omite la aprobación de prueba explícitamente")
    p_armar.set_defaults(handler=studio.cmd_armar)


def run(args, studio):
    d = studio.slug_dir(args.slug)
    studio.check_prereqs(args.slug, "armar")
    studio.exigir_aprobacion(d, args)

    meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
    fmt = meta.get("formato", "low-poly")
    cfg = studio.load_config()
    fmt_cfg = studio.render_config(fmt, cfg, estilo=meta.get("estilo"))
    renderer = fmt_cfg.get("subs", {}).get("renderer")   # qué finalizador manda lo dice el JSON del formato

    frames_dir = d / "frames"

    audio = d / "mix.wav"
    if not audio.exists():
        audio = d / "voz_cut.wav"
    if not audio.exists():
        audio = d / "voz.wav"

    if renderer == "finish_roblox":
        studio.mark_time(args.slug, "armar_start")
        rc = studio.run_script("finish_roblox.py", ["--pro", str(frames_dir), str(audio),
                        "--fps", str(fmt_cfg["fps"]), "-o", str(studio.final_video(d))])
        if rc == 0:
            studio.mark_time(args.slug, "armar_done")
            # qa_roblox mide contra el roblox normal (cortes rápidos, 1080x1920, 3 palabras). El premium declara
            # sus propios gates en formatos/roblox-premium.json y los corre `studio.py qa`.
            if fmt == "roblox-premium":
                sys.exit(0)
            qa_args = [str(studio.final_video(d))]
            if (d / "shots.json").exists():
                qa_args += ["--shots", str(d / "shots.json")]
            rc = studio.run_script("qa_roblox.py", qa_args)
        sys.exit(rc)

    if renderer == "finish_cartoon":
        studio.mark_time(args.slug, "armar_start")
        rc = studio.run_script("finish_cartoon.py", [str(frames_dir), str(audio), "--fps", str(fmt_cfg["fps"]),
                         "--resolution", meta.get("resolution", "1080"), "-o", str(studio.final_video(d))])
        if rc == 0:
            studio.mark_time(args.slug, "armar_done")
            rc = studio.run_script("qa_cartoon.py", [str(studio.final_video(d))])
        sys.exit(rc)

    if renderer == "finish_doc":
        studio.mark_time(args.slug, "armar_start")
        rc = studio.run_script("finish_doc.py", [str(d), "--audio", str(audio), "--fps",
                                         str(fmt_cfg["fps"]), "-o", str(studio.final_video(d))])
        if rc == 0:
            studio.mark_time(args.slug, "armar_done")
            rc = studio.run_script("qa_doc.py", [str(studio.final_video(d)), "--plan", str(d / "shots.json")])
        sys.exit(rc)

    if meta.get("premium") and fmt == "low-poly":
        studio.mark_time(args.slug, "armar_start")
        rc = studio.run_script("finish_premium.py", [str(d), "--audio", str(audio), "-o", str(studio.final_video(d))])
        if rc == 0:
            studio.mark_time(args.slug, "armar_done")
            rc = studio.run_script("qa_premium.py", [str(studio.final_video(d))])
        sys.exit(rc)

    if renderer == "finish_psx":
        studio.mark_time(args.slug, "armar_start")
        psx_args = [str(frames_dir), str(audio), "--estilo", "psx",
                    "--fps", str(fmt_cfg["fps"]), "-o", str(studio.final_video(d))]
        # El perfil (p. ej. «largo») declara su entrega: `final` en el JSON del formato = x6, CRF 15 (la que miden sus gates).
        if studio.project_format(d).get("final"):
            psx_args.append("--final")
        rc = studio.run_script("finish_psx.py", psx_args)
        if rc == 0:
            studio.mark_time(args.slug, "armar_done")
            rc = studio.run_script("qa_look.py", [str(studio.final_video(d))])
        sys.exit(rc)

    # Generate subtitles first
    words_json = d / "words.json"
    if words_json.exists():
        print("Generando subtítulos...")
        studio.run_script("subs_es.py", [str(words_json), "--out-dir", str(d), "--formato", fmt])

    subs = d / "subs.ass"
    assemble_args = [str(frames_dir), str(audio), "--format", fmt, "-o", str(studio.final_video(d))]
    if fmt_cfg.get("upscale"):
        assemble_args += ["--upscale", str(fmt_cfg["upscale"])]
    if subs.exists():
        assemble_args.extend(["--subs", str(subs)])

    studio.mark_time(args.slug, "armar_start")
    rc = studio.run_script("assemble.py", assemble_args)
    if rc == 0:
        studio.mark_time(args.slug, "armar_done")
        if fmt == "3d-animado":
            rc = studio.run_script("qa_3danim.py", [str(studio.final_video(d)), "--shots", str(d / "shots.json")])
    sys.exit(rc)
