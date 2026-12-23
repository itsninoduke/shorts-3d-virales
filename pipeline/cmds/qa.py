"""Comando qa; registro independiente del núcleo."""
import json
import sys
from datetime import datetime, timezone

LEGACY_HANDLER = "cmd_qa"


def register(sub, studio):
    p_qa = sub.add_parser("qa", help="QA gate (mide vs dianas virales)")
    p_qa.add_argument("slug")
    p_qa.set_defaults(handler=studio.cmd_qa)


def run(args, studio):
    d = studio.slug_dir(args.slug)
    studio.check_prereqs(args.slug, "qa")

    video = studio.final_video(d)
    studio.mark_time(args.slug, "qa_start")
    rc = 0
    for spec in studio.gate_specs(studio.project_format(d), "qa"):
        command = studio.gate_command(spec, d, video)
        # run_script conserva el mismo contrato público y los tests previos.
        from pathlib import Path
        script = str(Path(command[2]).relative_to(studio.PIPELINE_DIR))
        gate_rc = studio.run_script(script, command[3:])
        rc = rc or gate_rc
    if rc == 0:
        (d / ".qa_pass").write_text(datetime.now(timezone.utc).isoformat(), encoding="utf-8")
        studio.mark_time(args.slug, "qa_pass")
    else:
        (d / ".qa_pass").unlink(missing_ok=True)   # un pase viejo no abre el candado
        studio.mark_time(args.slug, "qa_fail")
    sys.exit(rc)
