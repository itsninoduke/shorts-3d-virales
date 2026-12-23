"""Auto-exposición por plano (diferencia 4): mide el p50 de cada still, lo compara con la banda de la luz del plano y
escribe `exposicion` (paradas) en short.json. Un plano que cambia más de 0,15 paradas se vuelve a renderizar.
Uso: python3 auto_exposicion.py <short_dir> <carpeta_stills>"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from pipeline.toon import gates, luz  # noqa: E402

TOPE_PARADAS = 3.5


def ajustar(short_dir, stills, idx=None):
    short = Path(short_dir) / "short.json"
    plan = json.loads(short.read_text(encoding="utf-8"))
    rehacer, informe = [], {}
    for p in plan["planos"]:
        img = Path(stills) / f"shot_{p['id']:02d}.png"
        if not img.exists() or (idx and p["id"] not in idx):
            continue
        l50 = gates.p50(img)
        rid = p["set"]["receta_luz"]
        d = luz.paradas(l50, rid)
        ver = luz.veredicto(l50, rid)
        informe[p["id"]] = {"p50": round(float(l50), 1), "paradas": d, "veredicto": ver}
        if abs(d) > luz.TOPE_PARADAS_RERENDER:
            p["exposicion"] = round(max(-TOPE_PARADAS, min(TOPE_PARADAS, p.get("exposicion", 0.0) + d)), 3)
            rehacer.append(p["id"])
    short.write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
    return rehacer, informe


if __name__ == "__main__":
    r, inf = ajustar(sys.argv[1], sys.argv[2])
    print("rehacer", r)
    for k, v in inf.items():
        print(k, v)
