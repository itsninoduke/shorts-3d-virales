"""Adaptador de los formatos IA para studio.py; el flujo clásico queda intacto."""
from datetime import datetime, timezone
from pathlib import Path

from . import aprobacion, qa_lipsync, variedad_ia
from .common import generations, load_project, local_path, read_json, write_json
from .guion import check_sync


def inputs(base):
    paths = [base / name for name in ("guion.md", "biblia.json", "planos.json")]
    paths += list((base / "clips").glob("*.mp4")) + list((base / "voces").glob("*"))
    if (base / "planos.json").is_file():
        for shot in read_json(base / "planos.json").get("planos", []):
            if shot.get("voz"):
                paths.append(local_path(base, shot["voz"]))
    return [p for p in paths if p.is_file()]


def current_gate(base, name, video=None):
    path = base / ".gates" / f"{name}.json"
    if not path.is_file():
        return False
    try:
        if not read_json(path).get("passed"):
            return False
        dependencies = inputs(base)
        if video:
            if not video.is_file():
                return False
            dependencies.append(video)
        return all(p.stat().st_mtime <= path.stat().st_mtime for p in dependencies)
    except (ValueError, OSError, TypeError):
        return False


def state(base):
    video = base / f"{base.name}_final.mp4"
    def fresh(name, complete=False):
        path = base / name
        try:
            if not path.is_file() or any((base / p).stat().st_mtime > path.stat().st_mtime
                                        for p in ("guion.md", "planos.json", "biblia.json")):
                return False
            return not complete or read_json(path).get("estado") == "ESTIMADO"
        except (OSError, ValueError, TypeError):
            return False
    return {"new": (base / "meta.json").is_file(), "guion": (base / "guion.md").is_file(),
            "lint": current_gate(base, "lint_historia"),
            "prompts": fresh("prompts.json"), "estimar": fresh("estimado.json", complete=True),
            "storyboard": fresh("storyboard.pdf") and (base / "storyboard.jpg").is_file(),
            "aprobado": aprobacion.estado(base)[0] if (base / "planos.json").is_file() else False,
            "clips": len(list((base / "clips").glob("*.mp4"))), "montar": video.is_file(),
            "qa": current_gate(base, "qa_historia", video)}


def dispatch(studio, args):
    base = studio.slug_dir(args.slug)
    cmd = args.command
    if cmd in ("mark", "times"):
        return False
    try:
        if cmd in ("estimar", "prueba", "aprobar", "lote") and qa_lipsync.falta_motor():
            print(f"AVISO: antes de gastar créditos, {qa_lipsync.falta_motor()}. Sin él, `qa` y `final` no terminan.")
        if cmd in ("guion", "planos"):
            print(f"Edita {base / 'guion.md'}, biblia.json y planos.json; conserva los mismos campos en guion y plan.")
            print("8–16 planos de 1,3–5 s; 25–60 s; ≥ 4 lugares; tipo, cámara y ángulo en cada plano; gancho → tensión → [GIRO] → remate.")
            print(f"Guía: {studio.FORMATOS_DIR / (read_json(base / 'meta.json')['formato'] + '.md')}")
            return True
        if cmd == "status":
            for key, value in state(base).items():
                print(f"{key}: {value}")
            return True
        if cmd == "lint":
            passed, reasons = True, []
            try:
                plan, _ = load_project(base)
                check_sync(base, plan)
            except (OSError, ValueError, KeyError, TypeError) as exc:
                passed, reasons = False, [str(exc)]
            (base / ".gates").mkdir(exist_ok=True)
            write_json(base / ".gates/lint_historia.json", {"passed": passed, "reasons": reasons,
                       "ts": datetime.now(timezone.utc).isoformat()})
            print(("PASA" if passed else "FALLA") + " — " + ("; ".join(reasons) or "guion y plan sincronizados"))
            raise SystemExit(0 if passed else 1)
        if cmd in ("prompts", "estimar"):
            flags = [str(base)]
            if cmd == "estimar":
                flags += ["--estimar"]
                if getattr(args, "precios", None):
                    flags += ["--precios", str(args.precios)]
            raise SystemExit(studio.run_script("ia_video/prompts.py", flags))
        if cmd == "storyboard":
            raise SystemExit(studio.run_script("ia_video/storyboard_ia.py", [str(base)]))
        if cmd == "prueba":
            plan, _ = load_project(base)
            pilot = (plan.get("escena_prueba") or {"generacion": generations(plan)[0]["id"]})["generacion"]
            gen = next(g for g in generations(plan) if g["id"] == pilot)
            print(f"Escena de prueba {pilot}: planos {[s['plano'] for s in gen['planos']]}, {gen['segundos_solicitados']:g} s, "
                  f"prompt en prompts/{pilot}.txt, clip en {gen['clip']}.")
            print("Lanza SOLO esta generación (y los fotogramas de sus planos), muéstrala y pide el sí. Después: studio.py aprobar.")
            return True
        if cmd == "aprobar":
            raise SystemExit(studio.run_script("ia_video/aprobacion.py", ["aprobar", str(base)]))
        if cmd == "lote":
            flags = ["lote", str(base)] + (["--sin-aprobacion"] if getattr(args, "sin_aprobacion", False) else [])
            raise SystemExit(studio.run_script("ia_video/aprobacion.py", flags))
        if cmd in ("armar", "finish", "montar"):
            flags = [str(base)] + (["--sin-aprobacion"] if getattr(args, "sin_aprobacion", False) else [])
            raise SystemExit(studio.run_script("ia_video/montar.py", flags))
        if cmd in ("qa", "final"):
            plan, _ = load_project(base)
            check_sync(base, plan)
            video = studio.final_video(base)
            if not video.is_file():
                raise ValueError("Falta el video final: ejecuta studio.py montar")
            repeated, _ = variedad_ia.check_imagenes(base, variedad_ia.normalizar_planos(plan))
            if repeated:
                raise ValueError("Variedad de fotogramas: " + "; ".join(repeated))
            stale = [p.name for p in inputs(base) if p.stat().st_mtime > video.stat().st_mtime]
            if stale:
                raise ValueError("Montaje desactualizado; vuelve a montar después de editar: " + ", ".join(stale))
            # Gate de boca/voz : una boca solo se mueve en sus frases citadas; la narración no mueve bocas.
            rc = studio.run_script("ia_video/qa_lipsync.py", [str(base), "--reporte", str(base / ".gates/qa_lipsync.json")])
            if rc:
                raise SystemExit(rc)
            raise SystemExit(studio.run_script("ia_video/qa_historia.py", [str(video), "--reporte", str(base / ".gates/qa_historia.json")]))
        raise ValueError(f"'{cmd}' no pertenece al flujo IA local. Usa guion, lint, prompts, estimar, storyboard, prueba, aprobar, lote, montar, qa o final. "
                         "Claude genera imágenes y video por MCP tras tu sí; importa voces locales opcionales.")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise SystemExit(f"FALLA: {exc}") from None
