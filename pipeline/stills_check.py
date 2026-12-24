#!/usr/bin/env python3
"""Gate: valida stills de preview ANTES del render completo. FAIL bloquea render.

Verifica por cada still:
- Imagen valida (PIL puede abrirla)
- Resolución correcta para el formato
- No es frame negro/vacío (mean pixel > 10)
- Tiene sujeto (area no-fondo > 15% del frame)
- Sin rosa de textura perdida (magenta puro de Blender > 0.3% del cuadro)
- Sin piezas de personaje separadas (pies, brazos o cabeza sueltos): lo mide
  build_shots.py en Blender y lo deja en stills/shot_NN.check.json
- Hay un still por cada plano de shots.json (por id, no solo por cantidad)
"""
import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from holgura_camara import check_still as _holgura_still
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
PY = f'"{sys.executable}"' if os.name == "nt" else "python3"   # en Windows, el Python que está corriendo
PS = " (en PowerShell, pon & delante)" if os.name == "nt" else ""   # la orden empieza por una ruta entre comillas

try:
    from PIL import Image
    import numpy as np
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

FORMAT_RES = {
    "low-poly": (270, 480),
    "roblox": (1080, 1920),
    "roblox-premium": (1080, 1440),
    "cartoon": (1080, 1920),
    "3d-documental": (1920, 1080),
    "3d-animado": (1080, 1920),
    "miniatura": (1280, 720),
}

BLACK_THRESHOLD = 10
SUBJECT_MIN_RATIO = 0.15
PINK_MAX_RATIO = 0.003   # Blender pinta de magenta (255, 0, 255) las texturas que no encuentra


def detect_format(short_dir: Path) -> str:
    """Detect format from meta.json or config."""
    meta = short_dir / "meta.json"
    if meta.exists():
        try:
            data = json.loads(meta.read_text(encoding="utf-8"))
            if "formato" in data:
                return data["formato"]
        except (json.JSONDecodeError, KeyError):
            pass
    return "low-poly"


def find_stills(short_dir: Path) -> list[Path]:
    """Find still images in the short directory."""
    stills_dir = short_dir / "stills"
    if stills_dir.is_dir():
        files = sorted(stills_dir.glob("*.png")) + sorted(stills_dir.glob("*.jpg"))
        return files

    files = sorted(short_dir.glob("still_*.png")) + sorted(short_dir.glob("still_*.jpg"))
    return files


def get_shot_ids(short_dir: Path) -> list[int] | None:
    shots_file = short_dir / "shots.json"
    if not shots_file.exists():
        return None
    try:
        shots = json.loads(shots_file.read_text(encoding="utf-8"))
        return [int(x.get("id", i + 1)) for i, x in enumerate(shots)]
    except (json.JSONDecodeError, ValueError, AttributeError):
        return None


def get_shot_count(short_dir: Path) -> int | None:
    """Get expected shot count from shots.json."""
    shots_file = short_dir / "shots.json"
    if not shots_file.exists():
        return None
    try:
        shots = json.loads(shots_file.read_text(encoding="utf-8"))
        return len(shots) if isinstance(shots, list) else None
    except json.JSONDecodeError:
        return None


def check_still(img_path: Path, expected_res: tuple[int, int] | None, documental=False, alternatives=()) -> list[str]:
    """Check a single still image. Returns list of errors."""
    if not HAS_PIL:
        return []

    errors = []
    try:
        img = Image.open(img_path)
    except Exception as e:
        return [f"No se puede abrir: {e}"]

    w, h = img.size

    if expected_res:
        exp_w, exp_h = expected_res
        if (w, h) != (exp_w, exp_h) and (w, h) not in alternatives:
            errors.append(f"Resolución {w}x{h}, esperada {exp_w}x{exp_h}")

    arr = np.array(img.convert("RGB"), dtype=np.float32)
    mean_val = arr.mean()
    if mean_val < BLACK_THRESHOLD:
        errors.append(f"Frame negro/vacío (mean pixel {mean_val:.1f} < {BLACK_THRESHOLD})")

    bg_color = arr[0, 0]
    diff = np.abs(arr - bg_color).mean(axis=2)
    subject_ratio = (diff > 20).mean()
    minimum = .01 if documental else SUBJECT_MIN_RATIO
    if subject_ratio < minimum:
        errors.append(f"Sin sujeto visible ({subject_ratio:.0%} no-fondo < {minimum:.0%})")

    pink = ((arr[..., 0] > 230) & (arr[..., 1] < 40) & (arr[..., 2] > 230)).mean()
    if pink > PINK_MAX_RATIO:
        errors.append(f"Rosa de textura perdida en {pink:.1%} del cuadro (revisa rutas de texturas)")

    errors.extend(_holgura_still(img_path))

    return errors


def check_geometry(img_path: Path) -> list[str]:
    """Lee shot_NN.check.json (lo escribe build_shots.py) y falla si hay piezas separadas."""
    chk = img_path.with_suffix(".check.json")
    if not chk.exists():
        return []
    try:
        data = json.loads(chk.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return [f"{chk.name} corrupto"]
    return [f"Pieza separada: {m}" for m in data.get("piezas_separadas", [])]


def save_gate(short_dir: Path, passed: bool, results: list[dict]):
    """Write gate result to .gates/stills_check.json."""
    gates_dir = short_dir / ".gates"
    gates_dir.mkdir(exist_ok=True)
    result = {
        "gate": "stills_check",
        "passed": passed,
        "stills": results,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    (gates_dir / "stills_check.json").write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")


def main():
    p = argparse.ArgumentParser(description="Gate: valida stills de preview")
    p.add_argument("short_dir", help="carpeta del short")
    p.add_argument("--format", help="formato (low-poly, roblox, etc.)")
    p.add_argument("--json", action="store_true", dest="json_out", help="salida JSON")
    p.add_argument("--no-color", action="store_true", help="sin colores ANSI")
    args = p.parse_args()

    if not HAS_PIL:
        print(f"AVISO: PIL/numpy no instalados. Instalar: {PY} -m pip install pillow numpy{PS}", file=sys.stderr)
        print("Solo se verificara conteo de stills.", file=sys.stderr)

    short_dir = Path(args.short_dir)
    if not short_dir.is_dir():
        sys.exit(f"No es directorio: {short_dir}")

    green = "" if args.no_color else "\033[32m"
    red = "" if args.no_color else "\033[31m"
    yellow = "" if args.no_color else "\033[33m"
    reset = "" if args.no_color else "\033[0m"
    ok_sym = f"{green}✅{reset}"
    fail_sym = f"{red}❌{reset}"

    fmt = args.format or detect_format(short_dir)
    expected_res = FORMAT_RES.get(fmt)
    if fmt == "cartoon" and (short_dir / "meta.json").exists():
        meta = json.loads((short_dir / "meta.json").read_text(encoding="utf-8"))
        if meta.get("resolution") == "2k":
            expected_res = (1440, 2560)
    if fmt == "3d-documental":
        meta = json.loads((short_dir / "meta.json").read_text(encoding="utf-8"))
        expected_res = tuple(meta.get("resolution", expected_res))
    if fmt == "3d-animado":
        meta_path = short_dir / "meta.json"
        meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
        width = meta.get("render", {}).get("resolucion", 1080)
        expected_res = (width, width * 16 // 9)
    if fmt == "low-poly" and (short_dir / "meta.json").exists() \
            and json.loads((short_dir / "meta.json").read_text(encoding="utf-8")).get("premium"):
        expected_res = (810, 1440)
    expected_count = get_shot_count(short_dir)
    stills = find_stills(short_dir)

    all_results = []
    has_errors = False

    if not args.json_out:
        print(f"\n  === STILLS CHECK: {short_dir.name} ({fmt}) ===\n")

    if not stills:
        has_errors = True
        if not args.json_out:
            print(f"  {fail_sym} No se encontraron stills en {short_dir / 'stills'} ni still_*.png")
    else:
        ids = get_shot_ids(short_dir) or []
        names = {x.name for x in stills}
        missing = [i for i in ids if f"shot_{i:02d}.png" not in names]
        if missing and any(n.startswith("shot_") for n in names):
            has_errors = True
            if not args.json_out:
                print(f"  {fail_sym} Faltan stills de los planos {missing}")
        if expected_count is not None and len(stills) != expected_count:
            has_errors = True
            if not args.json_out:
                print(f"  {fail_sym} {len(stills)} stills pero shots.json tiene {expected_count} planos")
        elif not args.json_out:
            count_label = f" (= {expected_count} planos)" if expected_count else ""
            print(f"  Stills encontrados: {len(stills)}{count_label}")

        if not args.json_out:
            print()

        for still_path in stills:
            errors = (check_still(still_path, expected_res, fmt == "3d-documental",
                                 ((1080, 1920), (1440, 2560)) if fmt == "3d-animado" else ())
                      if HAS_PIL else []) + check_geometry(still_path)
            passed = len(errors) == 0
            if not passed:
                has_errors = True

            result = {"file": still_path.name, "passed": passed, "errors": errors}
            all_results.append(result)

            if not args.json_out:
                sym = ok_sym if passed else fail_sym
                print(f"  {sym} {still_path.name}")
                for e in errors:
                    print(f"      {red}{e}{reset}")

    overall = not has_errors
    save_gate(short_dir, overall, all_results)

    if args.json_out:
        print(json.dumps({"gate": "stills_check", "passed": overall, "stills": all_results}, indent=2, ensure_ascii=False))
    else:
        print()
        if overall:
            print(f"  {green}PASA{reset} — stills aprobados para render.\n")
        else:
            print(f"  {red}FALLA{reset} — corregir stills antes de render completo.\n")

    sys.exit(0 if overall else 1)


if __name__ == "__main__":
    main()
