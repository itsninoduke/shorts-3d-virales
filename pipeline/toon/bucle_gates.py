"""Gates del bucle gratis en local: ocupación del sujeto, plano vacío, luz por receta y auto-exposición.
Uso: python3 bucle_gates.py <short_dir> <carpeta_stills> [--exposicion]   (escribe metricas_bucle.json en stills)."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from pipeline.toon import auto_exposicion, gates, luz  # noqa: E402


def medir(short_dir, stills):
    plan = json.loads((Path(short_dir) / "short.json").read_text(encoding="utf-8"))
    stills = Path(stills)
    checks, vacios, lucez = {}, {}, {}
    for i, p in enumerate(plan["planos"], 1):
        img, ck = stills / f"shot_{i:02d}.png", stills / f"shot_{i:02d}.check.json"
        if not img.exists():
            continue
        check = json.loads(ck.read_text(encoding="utf-8")) if ck.exists() else {}
        checks[p["id"]] = check
        espera = bool(p.get("actores"))
        v, motivo = gates.plano_vacio(img, check, espera_sujeto=espera)
        if v:
            vacios[p["id"]] = motivo
        l50 = gates.p50(img)
        lucez[p["id"]] = {"p50": round(float(l50), 1), "veredicto": luz.veredicto(l50, p["set"]["receta_luz"])}
    oc = gates.ocupacion_sujeto(checks, plan["planos"])
    return {"planos_medidos": len(checks), "ocupacion": oc, "vacios": vacios, "luz": lucez}


if __name__ == "__main__":
    short, stills = sys.argv[1], sys.argv[2]
    m = medir(short, stills)
    if "--exposicion" in sys.argv:
        rehacer, inf = auto_exposicion.ajustar(short, stills)
        m["rehacer_por_exposicion"] = rehacer
    (Path(stills) / "metricas_bucle.json").write_text(json.dumps(m, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: m[k] for k in m if k != "luz"}, ensure_ascii=False))
    print("luz fuera de banda:", {k: v for k, v in m["luz"].items() if v["veredicto"] != "ok"} if all(isinstance(v["veredicto"], str) for v in m["luz"].values()) else m["luz"])
