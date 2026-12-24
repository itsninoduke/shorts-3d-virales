#!/usr/bin/env python3
"""Gate final: verifica TODO antes de entregar. FALLA bloquea la publicación.

Chequea:
- lint pasó (.lint_pass) y es más nuevo que say.txt
- plan_check y stills_check pasaron (plan_check: más nuevo que say.txt, facts.md, words.json y
  shots.json; stills_check: más nuevo que los stills)
- critic pasó en modo AUTO (revisor independiente). Un critic manual (--result) solo se
  acepta con --aceptar-critic-manual, y queda como aviso.
- qa_short pasa: se corre EN LÍNEA sobre el video final (no se fía de un pase viejo)
- Video final <slug>_final.mp4 con audio + video
- Duración 20-45 s (Roblox: 35-60 s) y resolución del formato
- Loudness: audio.target_lufs del formato/perfil ± qa.lufs.tol (registro.loudness: la misma diana que mix y qa)
- Subtítulos, thumbnail (aviso), meta.json completo (título, descripción, tags, cta), frames
- Render vigente: frames/render.json sella todos los planos, ninguno con --force, todos después
  del último stills_check y critic; ningún «render --force» después del último critic que pasó;
  y el video final es más nuevo que los frames y que esos dos gates
"""
import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from registro import get_format, load_formats, project_format, loudness, gate_specs, gate_inputs, gate_command, validate_meta
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

PIPELINE_DIR = Path(__file__).resolve().parent
_CFG_PATH = PIPELINE_DIR / "config.json"
_CFG = json.loads(_CFG_PATH.read_text(encoding="utf-8")) if _CFG_PATH.exists() else {}

FORMAT_RES = {name: tuple(profile["qa"]["resolution"][0]) for name, profile in load_formats().items()}
DURATION = get_format()["qa"]["duration_s"]
REQUIRED_META = {"titulo", "descripcion", "tags", "cta"}
PLAN_INPUTS = ("say.txt", "facts.md", "words.json", "shots.json", "meta.json")  # lo que revisa plan_check


def detect_format(short_dir: Path) -> str:
    meta = short_dir / "meta.json"
    if meta.exists():
        try:
            return json.loads(meta.read_text(encoding="utf-8")).get("formato", "low-poly")
        except (json.JSONDecodeError, KeyError):
            pass
    return "low-poly"


def expected_resolutions(short_dir: Path, profile: dict) -> list:
    candidates = profile["qa"]["resolution"]
    if profile["qa"].get("resolution_from_meta"):
        meta_path = short_dir / "meta.json"
        meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
        if meta.get("resolution"):
            return [meta["resolution"]]
    return candidates


def _newest(paths) -> float:
    return max((x.stat().st_mtime for x in paths), default=0.0)


def check_prior_gate(short_dir: Path, gate_name: str, aceptar_manual: bool = False) -> tuple[bool, str]:
    """Un gate previo pasó, sigue vigente y (critic) lo puso un revisor independiente."""
    gate_file = short_dir / ".gates" / f"{gate_name}.json"
    if not gate_file.exists():
        return False, f"{gate_name} no se ha corrido"
    try:
        data = json.loads(gate_file.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, KeyError):
        return False, f"{gate_name}.json corrupto"
    if gate_name == "critic":
        import critic
        ok, mensaje = critic.comprobar_gate(short_dir, data)
        if not ok:
            return False, mensaje
    elif not data.get("passed"):
        errors = data.get("errors", [])
        return False, f"{gate_name} FALLÓ: {errors[0] if errors else 'sin detalle'}"
    if gate_name == "plan_check":
        inputs = tuple(gate_inputs(short_dir, gate_name)) or PLAN_INPUTS
        if detect_format(short_dir) == "3d-documental":
            meta = json.loads((short_dir / "meta.json").read_text(encoding="utf-8"))
            inputs += ("plan.json", "meta.json", "datos.csv", "datos.json", meta.get("datos", "datos.csv"), "escenas.py")
        changed = [f for f in inputs
                   if (short_dir / f).exists() and (short_dir / f).stat().st_mtime > gate_file.stat().st_mtime]
        if changed:
            return False, (f"plan_check caducó: {', '.join(changed)} cambió después "
                           "(vuelve a correr studio.py shot_plan o revisar)")
    if gate_name in ("stills_check", "critic"):
        stills = list((short_dir / "stills").glob("*.png")) if (short_dir / "stills").is_dir() else []
        if _newest(stills) > gate_file.stat().st_mtime:
            return False, f"{gate_name} caducó: hay stills más nuevos que el gate (vuelve a correr revisar)"
    for pattern in gate_inputs(short_dir, gate_name):
        if any(path.is_file() and path.stat().st_mtime > gate_file.stat().st_mtime for path in short_dir.glob(pattern)):
            return False, f"{gate_name} caducó: cambió {pattern}"
    if gate_name == "critic" and data.get("modo") != "auto":
        if aceptar_manual:
            return True, "critic manual aceptado con --aceptar-critic-manual (no es revisión independiente)"
        return False, ("critic en modo manual: no cuenta. Corre `studio.py revisar <slug>` "
                       "(critic --auto, revisor independiente)")
    return True, ""


def check_negros(short_dir: Path, video: Path) -> list[str]:
    """Tramos casi negros del video final, con plano y segundo."""
    from holgura_camara import check_video
    try:
        shots = json.loads((short_dir / "shots.json").read_text(encoding="utf-8"))
        shots = shots if isinstance(shots, list) else []
    except (OSError, ValueError):
        shots = []
    try:
        return check_video(video, shots)
    except (OSError, subprocess.CalledProcessError, ValueError) as e:
        return [f"no se pudo medir la luz del video: {e}"]


def check_subs_carteles(short_dir: Path) -> list[str]:
    """Avisos de subtítulos cartoon que tapan un cartel (o que no se pudieron comprobar)."""
    try:
        pos = json.loads((short_dir / "subs_pos.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    if not pos.get("carteles"):
        return ["sin carteles.json: no se comprobó si los subtítulos tapan carteles (renderiza con el skill actual)"]
    return [f"el subtítulo «{s['text']}» ({s['t0']:.2f}-{s['t1']:.2f} s) tapa un cartel: no cabe arriba ni abajo"
            for s in pos.get("sin_sitio", [])]


def check_render(short_dir: Path, video: Path | None) -> list[str]:
    """Errores si los frames o el video no salen de un render con los gates vigentes."""
    errs = []
    stamp_path = short_dir / "frames" / "render.json"
    shots_path = short_dir / "shots.json"
    if not stamp_path.exists():
        return ["frames sin sello de render (frames/render.json): vuelve a correr studio.py render"]
    try:
        stamp = json.loads(stamp_path.read_text(encoding="utf-8")).get("shots", {})
        shots = json.loads(shots_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as e:
        return [f"no se pudo leer render.json o shots.json: {e}"]
    ids = [str(s.get("id", i + 1)) for i, s in enumerate(shots)]
    faltan = [i for i in ids if i not in stamp]
    if faltan:
        errs.append(f"planos sin renderizar desde el último cambio: {', '.join(faltan)}")
    forzados = [i for i in ids if stamp.get(i, {}).get("forzado")]
    if forzados:
        errs.append(f"planos renderizados con --force (sin gates): {', '.join(forzados)}. "
                    "Pasa revisar y vuelve a renderizarlos sin --force")
    borradores = [i for i in ids if stamp.get(i, {}).get("modo") == "rapido"]
    if borradores:
        errs.append(f"planos en modo rápido (borrador): {', '.join(borradores)}. "
                    "Vuelve a renderizarlos con `render --modo calidad` para entregar")
    # W56: plan_check corrido DESPUÉS del render no invalida un plano cuyo contenido no cambió (huella en el sello).
    gates = [short_dir / ".gates" / f"{spec['id']}.json"
             for spec in gate_specs(project_format(short_dir), "render")]
    gate_t = max((g.stat().st_mtime for g in gates if g.exists()), default=0.0)
    import plan_hash
    por_id = {str(s.get("id", i + 1)): s for i, s in enumerate(shots)}
    cambiados = [i for i in ids if i in stamp and stamp[i].get("plano") and stamp[i]["plano"] != plan_hash.shot_hash(por_id[i])]
    if cambiados:
        errs.append(f"planos cambiados después del render: {', '.join(cambiados)} (vuelve a renderizarlos)")
    gate_t_sin_plan = max((g.stat().st_mtime for g in gates if g.exists() and g.stem != "plan_check"), default=0.0)
    esc_cambiados = [i for i in ids if i in stamp and stamp[i].get("escena")
                     and stamp[i]["escena"] != plan_hash.escena_hash(short_dir, i)]
    if esc_cambiados:
        errs.append(f"escena cambiada después del render (short.json o planos.py): {', '.join(esc_cambiados)} (vuelve a renderizarlos)")
    # W70: el kit (blender/*, etc.) cambió después del render. Sellos sin huella de kit (anteriores) no se miran.
    if any(stamp.get(i, {}).get("kit") for i in ids):
        kit_actual = plan_hash.kit_hash(short_dir)
        kit_cambiado = [i for i in ids if stamp.get(i, {}).get("kit") and stamp[i]["kit"] != kit_actual]
        if kit_cambiado:
            errs.append(f"kit de Blender cambiado después del render (actualizaste el skill o editaste el kit): planos "
                        f"{', '.join(kit_cambiado)} (vuelve a renderizarlos)")
    viejos = []
    for i in ids:
        if i not in stamp:
            continue
        if stamp[i].get("plano") and stamp[i].get("escena"):
            # Con huella de plano y de escena: el render vale mientras ninguna cambie. Un critic o stills_check
            # corrido después sobre OTROS planos no obliga a renderizar de nuevo los que no tocaste.
            continue
        limite = gate_t_sin_plan if stamp[i].get("plano") else gate_t   # sin huella de escena: regla de W56
        if float(stamp[i].get("epoch", 0)) < limite:
            viejos.append(i)
    if viejos:
        errs.append(f"planos renderizados antes del último stills_check/critic: {', '.join(viejos)} "
                    "(vuelve a renderizarlos)")
    times_path = short_dir / ".times.json"
    if times_path.exists():
        try:
            times = json.loads(times_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            times = []
        ult_pass = max((t["epoch"] for t in times if t.get("stage") == "critic_pass"), default=0.0)
        if any(t.get("stage") == "render_force_sin_gates" and t["epoch"] > ult_pass for t in times):
            errs.append("hubo un render --force después del último critic que pasó")
    if video is not None and video.exists():
        frames = [f for f in (short_dir / "frames").glob("*") if f.suffix in (".png", ".jpg")]
        ref = max([gate_t] + [f.stat().st_mtime for f in frames])
        if (short_dir / "planos.py").is_file():     # cartoon pro: los cuadros van en subcarpetas; manda la hora del sello
            ref = max([ref] + [float(v.get("epoch", 0)) for v in stamp.values()])
        if video.stat().st_mtime < ref:
            errs.append(f"{video.name} es más viejo que los frames o los gates: vuelve a correr armar")
    return errs


def check_caras(short_dir: Path) -> list[str]:
    """Un calco low-poly/PSX exige cara de foto real en cada personaje; sin ella avisa y no pasa."""
    try:
        meta = json.loads((short_dir / "meta.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    if not meta.get("calco") or detect_format(short_dir) not in ("low-poly", "psx", "lowpoly"):
        return []
    nombres = []
    for archivo in ("plan.json", "shots.json"):
        try:
            data = json.loads((short_dir / archivo).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        listas = [data.get("personajes", [])] if isinstance(data, dict) else []
        planos = data.get("planos", []) if isinstance(data, dict) else data
        listas += [p.get("personajes") or ([p["character"]] if p.get("character") else [])
                   for p in planos if isinstance(p, dict)]
        for lista in listas:
            for item in lista or []:
                nombre = item.get("nombre") or item.get("id") if isinstance(item, dict) else item
                if nombre and nombre not in nombres:
                    nombres.append(nombre)
    if not nombres:
        return []
    import character_psx
    # `studio.py character asignar`: meta.json «caras» dice qué personaje registrado hace cada nombre del plan
    # (y «-» = animal u objeto sin cara). Lo que no está en la tabla se busca tal cual.
    return character_psx.gate_cara(character_psx.nombres_con_cara(nombres, meta.get("caras")))


def check_lint(short_dir: Path) -> tuple[bool, str]:
    mark, say = short_dir / ".lint_pass", short_dir / "say.txt"
    if not mark.exists():
        return False, "lint no ha pasado (studio.py lint <slug>)"
    if say.exists() and say.stat().st_mtime > mark.stat().st_mtime:
        return False, "say.txt cambió después del último lint: vuelve a correr lint"
    return True, ""


def run_qa(short_dir: Path, video: Path) -> tuple[bool, str]:
    """Ejecuta en línea todos los gates QA declarados por el formato/estilo."""
    for spec in gate_specs(project_format(short_dir), "qa"):
        try:
            cmd = gate_command(spec, short_dir, video)
            result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
            data = json.loads(result.stdout[result.stdout.index("{"):result.stdout.rindex("}") + 1])
        except (ValueError, OSError) as exc:
            return False, f"{spec['id']} no respondió: {exc}"
        if result.returncode or not data.get("passed"):
            reasons = data.get("errors") or data.get("reasons") or data.get("warnings") or ["sin detalle"]
            return False, spec["id"] + " FALLA: " + "; ".join(reasons)
    return True, ""


def probe_video(video: Path) -> dict | None:
    cmd = [
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration:stream=width,height,codec_type,r_frame_rate",
        "-of", "json", str(video),
    ]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30)
        if r.returncode == 0:
            return json.loads(r.stdout)
    except (subprocess.TimeoutExpired, json.JSONDecodeError):
        pass
    return None


def measure_lufs(video: Path) -> float | None:
    cmd = [
        "ffmpeg", "-i", str(video), "-af", "loudnorm=print_format=json",
        "-f", "null", "-",
    ]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
        stderr = r.stderr
        json_start = stderr.rindex("{")
        json_end = stderr.rindex("}") + 1
        data = json.loads(stderr[json_start:json_end])
        return float(data.get("input_i", 0))
    except (ValueError, json.JSONDecodeError, subprocess.TimeoutExpired):
        return None


def find_final_video(short_dir: Path) -> Path | None:
    # Nombre único: shorts/<slug>/<slug>_final.mp4 (lo escribe studio.py armar).
    exact = short_dir / f"{short_dir.resolve().name}_final.mp4"
    if exact.exists():
        return exact
    candidates = list(short_dir.glob("*_final.mp4")) + list(short_dir.glob("*_final.mov"))
    return candidates[0] if candidates else None


def read_aceptados(short_dir: Path) -> list[dict]:
    """Planos con aceptación humana aún vigente; nunca se fía del pase de un sello anterior."""
    import rondas
    try:
        aceptados = rondas.aceptados_bajo_barra(short_dir, "review")
        if rondas.critic_aceptado(short_dir) and check_prior_gate(short_dir, "critic")[0]:
            aceptados += rondas.aceptados_bajo_barra(short_dir, "stills")
        return aceptados
    except (OSError, ValueError, KeyError):
        return []


def save_gate(short_dir: Path, passed: bool, checks: list[dict]):
    gates_dir = short_dir / ".gates"
    gates_dir.mkdir(exist_ok=True)
    result = {
        "gate": "finish",
        "passed": passed,
        "checks": checks,
        "aceptados_bajo_barra": next((c.get("aceptados_bajo_barra", []) for c in checks
                                     if c.get("check") == "planos_aceptados"), []),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    (gates_dir / "finish.json").write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")


def main():
    p = argparse.ArgumentParser(description="Gate final: verifica todo antes de entregar")
    p.add_argument("short_dir", help="carpeta del short")
    p.add_argument("--skip-prior", action="store_true", help="no chequear gates previos (lint, plan, stills, critic)")
    p.add_argument("--aceptar-critic-manual", action="store_true",
                   help="acepta un critic hecho a mano (--result); queda como aviso")
    p.add_argument("--json", action="store_true", dest="json_out", help="salida JSON")
    p.add_argument("--no-color", action="store_true", help="sin colores ANSI")
    args = p.parse_args()

    short_dir = Path(args.short_dir)
    if not short_dir.is_dir():
        sys.exit(f"No es directorio: {short_dir}")

    green = "" if args.no_color else "\033[32m"
    red = "" if args.no_color else "\033[31m"
    yellow = "" if args.no_color else "\033[33m"
    reset = "" if args.no_color else "\033[0m"
    ok_sym = f"{green}✅{reset}"
    fail_sym = f"{red}❌{reset}"
    warn_sym = f"{yellow}⚠️{reset}"

    fmt = detect_format(short_dir)
    profile = project_format(short_dir)
    checks = []
    errors = []
    warnings = []

    if not args.json_out:
        print(f"\n  === FINISH GATE: {short_dir.name} ({fmt}) ===\n")

    # 1. Prior gates
    if not args.skip_prior:
        prior = [("lint", check_lint(short_dir))] + [
            (g, check_prior_gate(short_dir, g, args.aceptar_critic_manual))
            for g in (spec["id"] for spec in gate_specs(profile, "final"))]
        for gate, (ok, msg) in prior:
            status = "pass" if ok else "fail"
            checks.append({"check": gate, "status": status, "detail": msg})
            if not ok:
                errors.append(msg)
            elif msg:
                warnings.append(msg)
            if not args.json_out:
                print(f"  {ok_sym if ok else fail_sym} {gate}")
                if msg:
                    print(f"      {(red if not ok else yellow)}{msg}{reset}")

    # 1a. Voz de prueba (`voz --en-seco`): nunca se sella un final con ella
    if (short_dir / "voz_prueba.json").exists():
        msg = ("voz de prueba (voz --en-seco): genera tu voz con `studio.py voz <slug>` (o --voz-propia) "
               "y repite desde cortar")
        errors.append(msg)
        checks.append({"check": "voz_real", "status": "fail", "detail": msg})
        if not args.json_out:
            print(f"  {fail_sym} Voz real\n      {red}{msg}{reset}")

    # 1b. Las notas bajas no se dispensan por agotar rondas ni por un sello viejo.
    import rondas
    for etapa, estado in rondas.cargar(short_dir)["etapas"].items():
        if estado["rondas"]:
            ok, lineas = rondas.gate(short_dir, etapa)
            detalle = "; ".join(l for l in lineas if l.startswith(("FALLA", "VEREDICTO")))
            checks.append({"check": f"rondas_{etapa}", "status": "pass" if ok else "fail", "detail": detalle})
            if not ok:
                errors.append(detalle)
    aceptados = read_aceptados(short_dir)
    if aceptados:
        resumen = "; ".join(f"plano {a['plano']} ({a['etapa']}): {a['score']:g}/10 — {a['motivo']}" for a in aceptados)
        checks.append({"check": "planos_aceptados", "status": "pass", "detail": resumen,
                       "aceptados_bajo_barra": aceptados})
        warnings.append(f"{len({a['plano'] for a in aceptados})} plano(s) bajo la barra, aceptados por ti: {resumen}")
        if not args.json_out:
            for a in aceptados:
                print(f"ACEPTADO plano {a['plano']} ({a['etapa']}): {a['score']:g}/10 — {a['motivo']}")

    # 2. Final video
    video = find_final_video(short_dir)
    if video is None:
        errors.append("Video final no encontrado (*_final.mp4)")
        checks.append({"check": "video_final", "status": "fail", "detail": "no existe"})
        if not args.json_out:
            print(f"  {fail_sym} Video final")
    else:
        info = probe_video(video)
        if info is None:
            errors.append(f"ffprobe falló en {video.name}")
            checks.append({"check": "video_final", "status": "fail", "detail": "ffprobe falló"})
            if not args.json_out:
                print(f"  {fail_sym} Video final (ffprobe falló)")
        else:
            streams = info.get("streams", [])
            has_video = any(s.get("codec_type") == "video" for s in streams)
            has_audio = any(s.get("codec_type") == "audio" for s in streams)
            duration = float(info["format"].get("duration", 0))
            video_stream = next((s for s in streams if s.get("codec_type") == "video"), {})
            w = int(video_stream.get("width", 0))
            h = int(video_stream.get("height", 0))

            # Streams
            if not has_video or not has_audio:
                missing = []
                if not has_video:
                    missing.append("video")
                if not has_audio:
                    missing.append("audio")
                errors.append(f"Falta stream: {', '.join(missing)}")
            checks.append({"check": "streams", "status": "pass" if (has_video and has_audio) else "fail"})
            if not args.json_out:
                print(f"  {ok_sym if (has_video and has_audio) else fail_sym} Streams: {'video+audio' if (has_video and has_audio) else 'incompleto'}")

            # Duration
            duration_limits = profile["qa"]["duration_s"]
            dur_ok = duration_limits["min"] <= duration <= duration_limits["max"]
            if not dur_ok:
                errors.append(f"Duración {duration:.1f}s fuera de [{duration_limits['min']}-{duration_limits['max']}]")
            checks.append({"check": "duration", "status": "pass" if dur_ok else "fail", "value": round(duration, 1)})
            if not args.json_out:
                print(f"  {ok_sym if dur_ok else fail_sym} Duración: {duration:.1f}s")

            # Resolution
            allowed = expected_resolutions(short_dir, profile)
            expected = tuple(allowed[0])
            res_ok = [w, h] in allowed
            if not res_ok:
                if h > w:
                    warnings.append(f"Resolución {w}x{h}, esperada {expected[0]}x{expected[1]}")
                else:
                    errors.append(f"Resolución {w}x{h}, esperada {expected[0]}x{expected[1]}")
            checks.append({"check": "resolution", "status": "pass" if res_ok else "warn", "value": f"{w}x{h}"})
            if not args.json_out:
                sym = ok_sym if res_ok else (warn_sym if h > w else fail_sym)
                print(f"  {sym} Resolución: {w}x{h}")

            # LUFS
            LUFS = loudness(profile, float(_CFG.get("target_lufs", -10.4)), float(_CFG.get("lufs_tolerance", 0.5)))
            lufs = measure_lufs(video)
            if lufs is not None:
                lufs_ok = abs(lufs - LUFS["target"]) <= LUFS["tol"]
                if not lufs_ok:
                    errors.append(f"LUFS {lufs:.1f} fuera de {LUFS['target']} ± {LUFS['tol']}")
                checks.append({"check": "lufs", "status": "pass" if lufs_ok else "fail", "value": round(lufs, 2)})
                if not args.json_out:
                    print(f"  {ok_sym if lufs_ok else fail_sym} LUFS: {lufs:.1f} (diana {LUFS['target']} ± {LUFS['tol']})")

            # QA en línea sobre ESTE video (cola, fundido, cobertura de subtítulos...)
            qa_ok, qa_msg = run_qa(short_dir, video)
            if not qa_ok:
                errors.append(qa_msg)
            checks.append({"check": "qa", "status": "pass" if qa_ok else "fail", "detail": qa_msg})
            if not args.json_out:
                print(f"  {ok_sym if qa_ok else fail_sym} qa_short (en línea)")
                if qa_msg:
                    print(f"      {red}{qa_msg}{reset}")

    # 3. Subtitles
    subs = list(short_dir.glob("*.srt")) + list(short_dir.glob("*.ass"))
    subs_ok = len(subs) > 0
    if not subs_ok:
        warnings.append("No hay subtítulos (.srt/.ass)")
    checks.append({"check": "subtitles", "status": "pass" if subs_ok else "warn"})
    if not args.json_out:
        print(f"  {ok_sym if subs_ok else warn_sym} Subtítulos: {'sí' if subs_ok else 'no'}")

    # 4. Thumbnail
    thumb = list(short_dir.glob("thumbnail.*")) + list(short_dir.glob("thumb.*"))
    thumb_ok = len(thumb) > 0
    if not thumb_ok:
        warnings.append("No hay thumbnail (thumbnail.png)")
    checks.append({"check": "thumbnail", "status": "pass" if thumb_ok else "warn"})
    if not args.json_out:
        print(f"  {ok_sym if thumb_ok else warn_sym} Thumbnail: {'sí' if thumb_ok else 'no'}")

    # 5. meta.json
    meta_path = short_dir / "meta.json"
    meta_ok = False
    if meta_path.exists():
        try:
            meta = validate_meta(json.loads(meta_path.read_text(encoding="utf-8")))
            missing = REQUIRED_META - set(meta.keys())
            if missing:
                errors.append(f"meta.json faltan campos: {missing}")
            else:
                meta_ok = True
        except ValueError as exc:
            errors.append(f"meta.json inválido: {exc}")
    else:
        errors.append("meta.json no existe")
    checks.append({"check": "meta", "status": "pass" if meta_ok else "fail"})
    if not args.json_out:
        print(f"  {ok_sym if meta_ok else fail_sym} meta.json")

    # 6. Render frames
    frames_dir = short_dir / "frames"
    if frames_dir.is_dir():
        frame_count = len(list(frames_dir.glob("*.png"))) + len(list(frames_dir.glob("*.jpg")))
        frames_ok = frame_count > 0
        if not frames_ok:
            errors.append("Carpeta frames/ vacía")
        checks.append({"check": "frames", "status": "pass" if frames_ok else "fail", "count": frame_count})
        if not args.json_out:
            print(f"  {ok_sym if frames_ok else fail_sym} Frames: {frame_count}")

    # 6b. Holgura de cámara: ningún tramo con la cámara dentro de un modelo
    if frames_dir.is_dir():
        from holgura_camara import check_frames as _holgura
        hol_errs = _holgura(frames_dir)
        errors.extend(hol_errs)
        checks.append({"check": "holgura_camara", "status": "fail" if hol_errs else "pass", "detail": "; ".join(hol_errs)})
        if not args.json_out:
            print(f"  {fail_sym if hol_errs else ok_sym} Holgura de cámara")
            for e in hol_errs:
                print(f"      {red}{e}{reset}")

    # 6c. Cuadros casi negros en el video final (cámara dentro de un objeto de varias caras)
    if video is not None and video.exists():
        negro_errs = check_negros(short_dir, video)
        errors.extend(negro_errs)
        checks.append({"check": "cuadros_negros", "status": "fail" if negro_errs else "pass", "detail": "; ".join(negro_errs)})
        if not args.json_out:
            print(f"  {fail_sym if negro_errs else ok_sym} Cuadros negros")
            for e in negro_errs:
                print(f"      {red}{e}{reset}")

    # 6d. Subtítulos sobre carteles (cartoon): finish_cartoon los movió; aquí se avisa si alguno no cupo
    subs_avisos = check_subs_carteles(short_dir)
    warnings.extend(subs_avisos)
    if subs_avisos:
        checks.append({"check": "subs_carteles", "status": "warn", "detail": "; ".join(subs_avisos)})
        if not args.json_out:
            print(f"  {warn_sym} Subtítulos y carteles")

    # 7. Render vigente (frames sellados sin --force y después de los gates; video más nuevo)
    render_errs = check_render(short_dir, video)
    errors.extend(render_errs)
    checks.append({"check": "render_vigente", "status": "fail" if render_errs else "pass",
                   "detail": "; ".join(render_errs)})
    if not args.json_out:
        print(f"  {fail_sym if render_errs else ok_sym} Render vigente")
        for e in render_errs:
            print(f"      {red}{e}{reset}")

    # 8. Caras de foto en los calcos (W04)
    cara_errs = check_caras(short_dir)
    errors.extend(cara_errs)
    checks.append({"check": "caras_foto", "status": "fail" if cara_errs else "pass", "detail": "; ".join(cara_errs)})
    if not args.json_out:
        print(f"  {fail_sym if cara_errs else ok_sym} Caras de foto")
        for e in cara_errs:
            print(f"      {red}{e}{reset}")

    # Verdict
    passed = len(errors) == 0
    save_gate(short_dir, passed, checks)

    if args.json_out:
        print(json.dumps({
            "gate": "finish",
            "passed": passed,
            "errors": errors,
            "warnings": warnings,
            "checks": checks,
            "aceptados_bajo_barra": aceptados,
        }, indent=2, ensure_ascii=False))
    else:
        print()
        if warnings:
            for w in warnings:
                print(f"  {yellow}AVISO{reset} {w}")
        if errors:
            for e in errors:
                print(f"  {red}ERROR{reset} {e}")
        print()
        if passed:
            if aceptados:
                n = len({a['plano'] for a in aceptados})
                print(f"  {green}PASA CON {n} PLANO(S) BAJO LA BARRA, aceptados por ti{reset}.\n")
            elif warnings:
                print(f"  {green}PASA{reset} (con {len(warnings)} aviso(s)) — listo para publicar.\n")
            else:
                print(f"  {green}PASA{reset} — listo para publicar.\n")
        else:
            print(f"  {red}FALLA{reset} — {len(errors)} bloqueante(s). Corregir antes de entregar.\n")

    sys.exit(0 if passed else 1)


if __name__ == "__main__":
    main()
