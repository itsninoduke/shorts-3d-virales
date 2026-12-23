"""Comando lint; registro independiente del núcleo."""
import json
import sys
from datetime import datetime, timezone

LEGACY_HANDLER = "cmd_lint"


def register(sub, studio):
    p_lint = sub.add_parser("lint", help="Verifica el guion con lint_es.py")
    p_lint.add_argument("slug")
    p_lint.set_defaults(handler=studio.cmd_lint)


def run(args, studio):
    d = studio.slug_dir(args.slug)
    studio.check_prereqs(args.slug, "lint")

    say = d / "say.txt"
    if not say.exists():
        sys.exit(f"No existe: {say}")

    text = say.read_text(encoding="utf-8").strip()
    if text.startswith("#"):
        lines = [l for l in text.splitlines() if not l.strip().startswith("#")]
        text = "\n".join(lines).strip()
        if not text:
            sys.exit("say.txt solo tiene comentarios. Escribe el guion primero.")

    meta_path = d / "meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
    lint_args = [str(say)]
    if meta.get("formato") and meta["formato"] != "3d-documental":
        lint_args += ["--formato", meta["formato"]]
    if meta.get("estilo") == "psx":
        lint_args += ["--estilo", "psx"]
        if meta.get("perfil") == "largo":
            lint_args += ["--perfil", "largo", "--guion-formato", meta.get("guion_formato", "que-pasaria-si")]
    if meta.get("calco"):   # calco aprobado de un video ajeno: sin la apertura «¿Qué pasa si…?»
        lint_args += ["--calco"]
    if meta.get("formato") in ("cartoon", "3d-animado") and (d / "words.json").exists():
        words = json.loads((d / "words.json").read_text(encoding="utf-8"))
        if words:
            lint_args += ["--duration", str(words[-1]["end"])]
    if meta.get("formato") == "3d-documental":
        rc = studio.run_script("plan_doc.py", [str(d), "--lint"])
    else:
        rc = studio.run_script("lint_es.py", lint_args)
    if rc == 0:
        (d / ".lint_pass").write_text(datetime.now(timezone.utc).isoformat(), encoding="utf-8")
        studio.mark_time(args.slug, "lint_pass")
    else:
        (d / ".lint_pass").unlink(missing_ok=True)   # un pase viejo no abre el candado
        studio.mark_time(args.slug, "lint_fail")
    sys.exit(rc)
