#!/usr/bin/env python3
"""Gate: revisor IA independiente que puntúa cada still de preview. FALLA si algún plano < 7/10.

Modos:
  --auto        Abre una sesión NUEVA de Claude Code (`claude -p`) que no vio cómo se hizo el
                short: abre cada PNG con su herramienta Read y lo juzga contra la descripción del
                plano (shots.json). Es el modo que cuenta para el render y para finish_gate.
  --result X    Carga un JSON de puntuaciones hecho a mano. Queda marcado como "manual":
                finish_gate no lo acepta salvo con --aceptar-critic-manual.
  (sin nada)    Imprime el prompt para pasarlo a mano.

Puntúa cada plano de 1 a 10 en composición, claridad, estilo e interés. Resultado en
.gates/critic.json.
"""
import argparse
import json
import subprocess
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from claude_cli import buscar_claude
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
PY = f'"{sys.executable}"' if os.name == "nt" else "python3"   # en Windows, el Python que está corriendo
PS = " (en PowerShell, pon & delante)" if os.name == "nt" else ""   # la orden empieza por una ruta entre comillas

PASS_THRESHOLD = 7
MAX_RONDAS = 4  # regla del formato low-poly: máximo 4 rondas por plano
TIMEOUT_S = 900

PROMPT_TEMPLATE = """Eres un director de arte DURO revisando los stills de preview de un short vertical 3D faceless
(formato {formato}). No hiciste este short: júzgalo como un espectador que lo ve en el teléfono.

Abre CADA imagen con la herramienta Read antes de puntuarla. Estas son las imágenes y lo que
cada plano TIENE que mostrar (la voz dice el texto entre comillas mientras se ve el plano):

{planos}

Puntúa cada plano del 1 al 10 en:
- composicion: encuadre, sujeto grande y legible en un teléfono, sin cortes raros en los bordes.
- claridad: ¿se entiende la idea del plano SOLO con la imagen? Si no muestra lo que pide su
  descripción, claridad <= 5.
- estilo: coherente con {formato} (low-poly PSX: píxel grande, colores planos, luz simple).
- interes: engancha, no es genérico.

Defectos que obligan a promedio < 7 (lístalos en fixes):
- personajes con piezas separadas (pies, brazos o cabeza flotando sin tocar el cuerpo);
- texto ilegible (letras fundidas, poco contraste, demasiado pequeño);
- cuadro vacío, negro o rosa (textura perdida), objetos recortados sin sentido en el borde;
- el sujeto principal metido en la franja del 66 % al 82 % de la altura, donde van los subtítulos.

Responde SOLO con JSON válido, sin texto antes ni después:
{{"shots": [{{"id": 1, "composicion": 8, "claridad": 7, "estilo": 9, "interes": 7, "promedio": 7.75,
  "nota": "qué se ve en una frase", "fixes": []}}], "verdict": "PASA"}}
"""


def find_stills(short_dir: Path) -> list[Path]:
    stills_dir = short_dir / "stills"
    if stills_dir.is_dir():
        return sorted(stills_dir.glob("*.png")) + sorted(stills_dir.glob("*.jpg"))
    return sorted(short_dir.glob("still_*.png")) + sorted(short_dir.glob("still_*.jpg"))


def detect_format(short_dir: Path) -> str:
    meta = short_dir / "meta.json"
    if meta.exists():
        try:
            return json.loads(meta.read_text(encoding="utf-8")).get("formato", "low-poly")
        except json.JSONDecodeError:
            pass
    return "low-poly"


def shot_info(short_dir: Path) -> dict[int, dict]:
    """id -> {descripcion, texto hablado} desde shots.json y words.json."""
    info = {}
    shots_p, words_p = short_dir / "shots.json", short_dir / "words.json"
    if not shots_p.exists():
        return info
    shots = json.loads(shots_p.read_text(encoding="utf-8"))
    words = json.loads(words_p.read_text(encoding="utf-8")) if words_p.exists() else []
    for i, s in enumerate(shots):
        sid = int(s.get("id", i + 1))
        a, b = s.get("start_word"), s.get("end_word")
        texto = " ".join(w["word"] for w in words[a:b + 1]) if words and a is not None else ""
        info[sid] = {"descripcion": s.get("description", ""), "texto": texto}
    return info


CALCO_BLOQUE = """
ESTE SHORT ES UN CALCO de otro video. Junto a cada plano tienes el cuadro del ORIGINAL. Juzga si NUESTRO still
comunica lo mismo que el original para quien lo ve en el teléfono: el mismo sujeto, la misma acción, el mismo
lugar y el mismo rótulo o gag. El estilo del formato (low-poly PSX, 3D animado o cartoon) y una utilería más simple que la del original son
esperados y NO restan. Sí resta (claridad <= 5 y lo anotas en fixes) que falte el sujeto, la acción o el
elemento que hace entender el plano. La descripción escrita es solo una ayuda: manda lo que se ve en el original.
Los rótulos de texto, los números sobreimpresos y los subtítulos se añaden DESPUÉS, al armar el video: el still
no los trae y no debes restar ni pedirlos (sí juzga que el espacio y el objeto donde irán se entiendan).
"""


def calco_refs(short_dir: Path) -> dict[int, Path]:
    """id de plano -> cuadro del video original, solo si el proyecto es un calco (meta.json «calco») y shots.json
    trae `ref` con archivo existente. Con esto el critic juzga la fidelidad al original, no una lista de props."""
    try:
        meta = json.loads((short_dir / "meta.json").read_text(encoding="utf-8"))
        shots = json.loads((short_dir / "shots.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not meta.get("calco"):
        return {}
    refs = {}
    for i, shot in enumerate(shots):
        ref = shot.get("ref") if isinstance(shot, dict) else None
        if ref and (short_dir / ref).is_file():
            refs[int(shot.get("id", i + 1))] = (short_dir / ref).resolve()
    return refs


def still_id(path: Path, fallback: int) -> int:
    digits = "".join(c for c in path.stem if c.isdigit())
    return int(digits) if digits else fallback


def build_prompt(short_dir: Path, stills: list[Path], formato: str) -> str:
    info = shot_info(short_dir)
    refs = calco_refs(short_dir)
    lineas = []
    for i, s in enumerate(stills, 1):
        sid = still_id(s, i)
        d = info.get(sid, {})
        original = f"\n  Original (cuadro que se calca): {refs[sid]}" if sid in refs else ""
        lineas.append(f"- Plano {sid}: {s.resolve()}{original}\n  Debe mostrar: {d.get('descripcion') or '(sin descripción)'}"
                      f"\n  Voz: «{d.get('texto', '')}»")
    prompt = PROMPT_TEMPLATE
    if formato == "3d-documental":
        prompt = prompt.replace("short vertical 3D faceless", "documental horizontal 16:9")
        prompt = prompt.replace("como un espectador que lo ve en el teléfono", "en una pantalla horizontal")
        prompt = prompt.replace("sujeto grande y legible en un teléfono", "datos y títulos grandes y legibles")
        prompt = prompt.replace("(low-poly PSX: píxel grande, colores planos, luz simple)",
                                "(estudio gris claro, sombras suaves, arcilla sin rasgos y gráficos editoriales)")
        prompt = prompt.replace("- el sujeto principal metido en la franja del 66 % al 82 % de la altura, donde van los subtítulos.",
                                "- números sin unidad, escalas confusas o títulos con altura inferior al 2,5 % del cuadro.")
    if formato == "3d-animado":     # W60: 3D animado = Cycles fotorrealista tipo infografía animada, no low-poly PSX
        prompt = prompt.replace("(low-poly PSX: píxel grande, colores planos, luz simple)",
                                "(3D animado en Cycles: materiales y luz realistas, tomas de infografía animada; NO es low-poly PSX y no restes por no serlo)")
    if formato == "cartoon":        # mundo 3D realista con figuras dibujadas: tampoco es low-poly PSX
        prompt = prompt.replace("(low-poly PSX: píxel grande, colores planos, luz simple)",
                                "(mundo 3D con materiales y luz de verdad, y figuras de dibujo animado con cabeza blanca redonda y línea de tinta; NO es low-poly PSX)")
    prompt = prompt.format(formato=formato, planos="\n".join(lineas))
    if refs:
        prompt += CALCO_BLOQUE
    if formato == "cartoon":
        prompt += ("\nPara cartoon: cabezas blancas redondas grandes y caras dibujadas, "
                   "cuerpos pequeños con ropa de color, mundo con materiales y luz realistas. "
                   "Subtítulos de 1–2 palabras blancos bold centrados al 68 % de altura. "
                   "Revisa que la cara se lea y el mundo contraste con el personaje.\n")
    return prompt


def run_auto(short_dir: Path, stills: list[Path], formato: str) -> dict | None:
    """Revisor independiente: una sesión nueva de Claude Code que solo puede leer archivos."""
    claude = buscar_claude()
    if not claude:
        print("No encuentro Claude Code (ni en el PATH ni en CLAUDE_CODE_EXECPATH): instálalo, o usa --result con un JSON.",
              file=sys.stderr)
        return None
    prompt = build_prompt(short_dir, stills, formato)
    stills_dir = stills[0].parent.resolve()
    ref_dirs = sorted({str(p.parent) for p in calco_refs(short_dir).values()})
    cmd = [claude, "-p",
           "--tools", "Read", "--allowedTools", "Read",
           "--add-dir", str(stills_dir), *[x for d in ref_dirs for x in ("--add-dir", d)],
           "--output-format", "text", "--no-session-persistence", "--strict-mcp-config"]
    try:
        r = subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=TIMEOUT_S,
                           cwd=str(stills_dir), encoding="utf-8", errors="replace")
    except subprocess.TimeoutExpired:
        print(f"El revisor tardó más de {TIMEOUT_S} s.", file=sys.stderr)
        return None
    if r.returncode != 0:
        print(f"claude falló: {(r.stderr or r.stdout)[:300]}", file=sys.stderr)
        return None
    out = r.stdout.strip()
    try:
        data = json.loads(out[out.index("{"):out.rindex("}") + 1])
    except (ValueError, json.JSONDecodeError) as e:
        print(f"No se pudo leer el JSON del revisor: {e}\n{out[:400]}", file=sys.stderr)
        return None
    # El promedio lo calcula el gate, no el revisor.
    for s in data.get("shots", []):
        notas = [s.get(k) for k in ("composicion", "claridad", "estilo", "interes")]
        if all(isinstance(n, (int, float)) for n in notas):
            s["promedio"] = round(sum(notas) / 4, 2)
    return data


def load_rondas(short_dir: Path) -> dict[int, int]:
    """Rondas ya gastadas por plano (revisiones del critic independiente que lo dejaron bajo el umbral)."""
    p = short_dir / ".gates" / "critic_rondas.json"
    if not p.exists():
        return {}
    try:
        return {int(k): int(v) for k, v in json.loads(p.read_text(encoding="utf-8")).items()}
    except (json.JSONDecodeError, ValueError):
        return {}


def save_rondas(short_dir: Path, rondas: dict[int, int]):
    gates_dir = short_dir / ".gates"
    gates_dir.mkdir(exist_ok=True)
    (gates_dir / "critic_rondas.json").write_text(
        json.dumps({str(k): v for k, v in sorted(rondas.items())}, indent=2), encoding="utf-8")


def count_rondas(result: dict, reviewed_ids, rondas: dict[int, int]) -> dict[int, int]:
    """Suma una ronda a cada plano revisado en esta pasada que sigue bajo el umbral."""
    nuevas = dict(rondas)
    reviewed = {int(i) for i in reviewed_ids}
    for shot in result.get("shots", []):
        i = int(shot.get("id", -1))
        if i in reviewed and float(shot.get("promedio", 0)) < PASS_THRESHOLD:
            nuevas[i] = nuevas.get(i, 0) + 1
    return nuevas


def evaluate_result(result: dict, expected_ids: list[int], rondas: dict[int, int] | None = None, short_dir=None
                    ) -> tuple[bool, list[str]]:
    """Las rondas agotadas nunca dispensan una nota baja; solo su aceptación humana vigente."""
    errors = []
    aceptados = set()
    if short_dir is not None:
        import rondas as R
        if R.critic_aceptado(short_dir):
            aceptados = {a["plano"] for a in R.aceptados_bajo_barra(short_dir, "stills")}
    shots = result.get("shots", [])
    got = {int(s.get("id", -1)) for s in shots}
    falt = [i for i in expected_ids if i not in got]
    if falt:
        errors.append(f"El revisor no puntuó los planos {falt}")
    for shot in shots:
        avg = float(shot.get("promedio", 0))
        if avg < PASS_THRESHOLD and int(shot.get("id", -1)) not in aceptados:
            fixes = shot.get("fixes", [])
            errors.append(f"Plano #{shot.get('id', '?')}: {avg:.1f}/10 — "
                          f"{'; '.join(fixes) if fixes else 'sin fixes especificados'}"
                          f" (ronda {(rondas or {}).get(int(shot.get('id', -1)), 0)}/{MAX_RONDAS})")
    return len(errors) == 0, errors


def comprobar_gate(short_dir: Path, data: dict) -> tuple[bool, str]:
    """Revalida también los sellos viejos que dejaban pasar por agotar rondas."""
    import rondas as R
    scores = data.get("scores")
    if data.get("kept") and not scores:
        return False, "critic FALLÓ: el sello antiguo dispensó notas bajas; repite la revisión"
    if scores:
        ids = [still_id(s, i) for i, s in enumerate(find_stills(short_dir), 1)]
        ok, errors = evaluate_result(scores, ids, short_dir=short_dir)
        if not ok:
            return False, "critic FALLÓ: " + "; ".join(errors)
    e = R.cargar(short_dir)["etapas"].get("stills")
    if e and e["rondas"]:
        ok, lineas = R.gate(short_dir, "stills")
        if not ok:
            return False, "; ".join(l for l in lineas if l.startswith("FALLA"))
    if data.get("passed") or (scores and data.get("modo") == "auto" and R.critic_aceptado(short_dir)):
        return True, ""
    return False, "critic FALLÓ: " + "; ".join(data.get("errors") or ["sin detalle"])


def save_gate(short_dir: Path, passed: bool, result: dict | None, errors: list[str], modo: str):
    gates_dir = short_dir / ".gates"
    gates_dir.mkdir(exist_ok=True)
    (gates_dir / "critic.json").write_text(json.dumps({
        "gate": "critic", "passed": passed, "modo": modo, "errors": errors, "scores": result,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }, indent=2, ensure_ascii=False), encoding="utf-8")


def previous_scores(short_dir: Path) -> dict[int, dict]:
    p = short_dir / ".gates" / "critic.json"
    if not p.exists():
        return {}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    if data.get("modo") != "auto":
        return {}
    return {int(s["id"]): s for s in (data.get("scores") or {}).get("shots", []) if "id" in s}


def main():
    p = argparse.ArgumentParser(description="Gate: revisor IA de stills")
    p.add_argument("short_dir", help="carpeta del short")
    p.add_argument("--auto", action="store_true", help="revisor independiente con claude -p")
    p.add_argument("--shots", default="all", help="con --auto: re-revisar solo estos planos (1,5)")
    p.add_argument("--result", help="JSON con puntuaciones hechas a mano (modo manual)")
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

    stills = find_stills(short_dir)
    formato = detect_format(short_dir)
    if not stills:
        print(f"No hay stills en {short_dir}. Corre stills primero.", file=sys.stderr)
        sys.exit(1)
    all_ids = [still_id(s, i) for i, s in enumerate(stills, 1)]

    if args.result:
        rp = Path(args.result)
        if not rp.exists():
            sys.exit(f"No existe: {rp}")
        try:
            result = json.loads(rp.read_text(encoding="utf-8"))
        except json.JSONDecodeError as e:
            sys.exit(f"JSON inválido: {e}")
        modo = "manual"
    elif args.auto:
        review = stills
        if args.shots != "all":
            want = {int(x) for x in args.shots.split(",") if x.strip()}
            # Un still que cambió después del último critic se revisa también, aunque no lo pidas.
            prev_p = short_dir / ".gates" / "critic.json"
            t_prev = prev_p.stat().st_mtime if prev_p.exists() else 0.0
            review = [s for i, s in enumerate(stills, 1)
                      if still_id(s, i) in want or s.stat().st_mtime > t_prev]
        if not args.json_out:
            print(f"\n  === CRITIC (revisor independiente): {short_dir.name} ===\n")
            print(f"  Enviando {len(review)} stills a una sesión nueva de Claude...")
        result = run_auto(short_dir, review, formato)
        if result is None:
            save_gate(short_dir, False, None, ["el revisor no respondió"], "auto")
            print(f"\n  {red}FALLA{reset} — el revisor no respondió.\n")
            sys.exit(1)
        if args.shots != "all":
            prev = previous_scores(short_dir)
            nuevos = {int(s["id"]): s for s in result.get("shots", []) if "id" in s}
            prev.update(nuevos)
            result["shots"] = [prev[i] for i in sorted(prev)]
        modo = "auto"
    else:
        print(f"\n  === CRITIC: {short_dir.name} ===\n")
        print(f"  Recomendado: {PY} \"{Path(__file__).resolve()}\" <short> --auto (revisor independiente){PS}")
        print("  Modo manual: pasa este prompt a Claude.\n")
        print(build_prompt(short_dir, stills, formato))
        print(f"\n  Luego: {PY} \"{Path(__file__).resolve()}\" \"{short_dir}\" --result respuesta.json"
              f" (queda marcado como manual){PS}\n")
        sys.exit(0)

    rondas = load_rondas(short_dir)
    if modo == "auto":  # solo el revisor independiente gasta rondas; el manual no
        reviewed = [still_id(s, i) for i, s in enumerate(stills, 1) if s in review]
        rondas = count_rondas(result, reviewed, rondas)
        save_rondas(short_dir, rondas)
    else:
        rondas = {}
    import rondas as R
    R.invalidar_aceptaciones(short_dir, "stills")  # un veredicto nuevo exige otra decisión humana
    passed, errors = evaluate_result(result, all_ids, rondas)
    save_gate(short_dir, passed, result, errors, modo)

    if args.json_out:
        print(json.dumps({"gate": "critic", "passed": passed, "modo": modo, "errors": errors,
                          "scores": result}, indent=2, ensure_ascii=False))
        sys.exit(0 if passed else 1)

    if modo == "manual":
        print(f"\n  === CRITIC (manual): {short_dir.name} ===\n")
        print(f"  {yellow}AVISO{reset} puntuación manual: no cuenta como revisión independiente.\n")
    for shot in result.get("shots", []):
        avg = float(shot.get("promedio", 0))
        sym = f"{green}✅{reset}" if avg >= PASS_THRESHOLD else f"{red}❌{reset}"
        nota = f" — {shot['nota']}" if shot.get("nota") else ""
        print(f"  {sym} Plano #{shot.get('id', '?')}: {avg:.1f}/10{nota}")
        for fix in shot.get("fixes", []):
            print(f"      → {fix}")
    print()
    if passed:
        print(f"  {green}PASA{reset} — todos los planos >= {PASS_THRESHOLD}/10.\n")
    else:
        print(f"  {red}FALLA{reset} — corregir:\n")
        for e in errors:
            print(f"    {red}{e}{reset}")
        print()
    sys.exit(0 if passed else 1)


if __name__ == "__main__":
    main()
