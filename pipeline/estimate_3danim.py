"""Estimación a partir de un cuadro real; nunca extrapola CPU/preview a GPU final."""
import hashlib
import json
import math
from pathlib import Path


def fingerprint(short):
    # Solo insumos de escena, no configuración privada ni audio.
    digest = hashlib.sha256()
    for name in ("escenas.py", "shots.json", "words.json", "meta.json"):
        path = Path(short) / name
        if path.exists():
            digest.update(name.encode())
            digest.update(path.read_bytes())
    kit = Path(__file__).resolve().parents[1] / "blender/kit_3danim.py"
    digest.update(kit.read_bytes())
    manifest = kit.parents[1] / "recursos/assets-3d/3d-animado/manifest.json"
    if manifest.exists():
        digest.update(manifest.read_bytes())
    return digest.hexdigest()


def estimate(short, measurement, resolution=1080, samples=96):
    short = Path(short)
    data = json.loads(Path(measurement).read_text(encoding="utf-8"))
    seconds = float(data["seconds_per_frame"])
    if not math.isfinite(seconds) or seconds <= 0:
        raise ValueError("Medición de tiempo inválida")
    if data.get("preview") or data.get("backend") != "OPTIX" or data.get("engine") != "CYCLES":
        raise ValueError("La estimación de GPU exige un cuadro final Cycles/OptiX, no CPU ni preview")
    if data.get("resolution") != [resolution, resolution * 16 // 9] or data.get("samples") != samples:
        raise ValueError("La medición tiene otra resolución o muestras: repite el cuadro de prueba")
    if data.get("input_fingerprint") != fingerprint(short):
        raise ValueError("La escena o los assets cambiaron: repite el cuadro de prueba")
    shots = json.loads((short / "shots.json").read_text(encoding="utf-8"))
    frames, previous = 0, 0
    if not shots:
        raise ValueError("shots.json vacío")
    for shot in shots:
        a, b = int(shot["start_frame"]), int(shot["end_frame"])
        if a != previous + 1 or b < a:
            raise ValueError("shots.json debe contener cuadros contiguos desde 1")
        frames += b - a + 1
        previous = b
    return {"frames": frames, "seconds_per_frame": seconds, "gpu_hours": frames * seconds / 3600,
            "devices": data["devices"], "resolution": data["resolution"], "samples": samples,
            "shot": data["shot"], "frame": data["frame"], "blender": data["blender"],
            "note": "Extrapolación de un cuadro en esta GPU; no incluye colas, transferencias ni otros equipos."}
