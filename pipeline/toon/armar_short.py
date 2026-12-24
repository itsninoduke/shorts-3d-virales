#!/usr/bin/env python3
"""Arma shorts/<slug>/ desde tablero.json + palabras.json (director de beats): short.json, shots.json, escenas.py,
lugares/, meta.json y voz. Uso: python3 pipeline/toon/armar_short.py <carpeta_fuente> <shorts/slug>"""
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from pipeline.toon import director, ritmo, sonido  # noqa: E402
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ESCENAS = '''"""Generado por armar_short.py: cada plano se monta desde short.json con el intérprete del formato cartoon."""
from escenas_toon import PLANOS_DE
PLANOS = PLANOS_DE(__file__)
'''


TIPO_DE_CLASE = {"ancho": "general", "aereo": "general", "medio_ancho": "medio", "medio": "medio", "medio_cerrado": "medio",
                 "cerrado": "primer_plano", "extra_cerrado": "primer_plano", "detalle": "inserto"}


def variedad_de_plano(p):
    """W60: `lugar`, `tipo` y `camara` de un plano de short.json para qa_variedad (el lugar cuenta cada rincón: un rincón
    es otra vista del escenario con otro fondo; la cabina del coche es `pov`)."""
    clase = p["camara"]["clase"]
    tipo = TIPO_DE_CLASE.get(clase, "medio")
    if p.get("receta") == "detalle":
        tipo = "inserto"
    if p.get("variante") in ("pov", "cabina"):
        tipo = "pov"
    lugar = p["set"]["lugar"]
    rincon = p["set"].get("rincon")
    if rincon and rincon != "principal":
        lugar = f"{lugar}/{rincon}"
    mover = (p["camara"].get("mover") or {}).get("nombre") or ""
    camara = "fija" if not mover else ("dolly" if mover.startswith(("empuje", "alejar")) else "travelling")
    return {"lugar": lugar, "tipo": tipo, "camara": camara, "angulo": f"giro{int(round(p['camara'].get('giro', 0) / 20.0)) * 20}"}


def armar(fuente, destino, slug=None):
    fuente, destino = Path(fuente), Path(destino)
    destino.mkdir(parents=True, exist_ok=True)
    t = json.loads((fuente / "tablero.json").read_text(encoding="utf-8"))
    w = json.loads((fuente / "palabras.json").read_text(encoding="utf-8"))
    plan = director.construir(t, w, slug or destino.name)
    ck = director.check(plan)
    if ck["errores"]:
        raise ValueError(ck["errores"])
    from pipeline.toon import ganchos
    plan["w10_clips"] = ganchos.anotar_w10(plan)  # W10: clip de la biblioteca por movimiento + parpadeos
    ok_caras, err_caras = ganchos.gate_caras(plan)  # W04: caras del atlas y cadencia
    if not ok_caras:
        raise ValueError(err_caras)
    (destino / "short.json").write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
    shots = []
    for i, p in enumerate(plan["planos"], 1):
        # W72: en un fundido los planos se montan encima y plan_check lo cuenta como hueco. shots.json va contiguo: el
        # plano termina donde empieza el siguiente (esos cuadros ya los pisaba el render del plano siguiente).
        fin = min(p["b"], plan["planos"][i]["a"] - 1) if i < len(plan["planos"]) else p["b"]
        n = fin - p["a"] + 1
        shots.append({"id": i, "start_s": round((p["a"] - 1) / 30, 3), "end_s": round(fin / 30, 3), "start_frame": p["a"],
                      "end_frame": fin, "n_frames": n, "start_word": None, "end_word": None, "words": p["en"],
                      "cam_type": p["camara"]["clase"], "description": p.get("muestra") or p["receta"], "props": [],
                      "still_u": 0.6, **variedad_de_plano(p)})
    (destino / "shots.json").write_text(json.dumps(shots, ensure_ascii=False, indent=1), encoding="utf-8")
    (destino / "escenas.py").write_text(ESCENAS, encoding="utf-8")
    mf = destino / "meta.json"   # W70: conserva titulo, tags, CTA... que ya puso `studio.py new`
    meta = json.loads(mf.read_text(encoding="utf-8")) if mf.exists() else {}
    meta.update({"formato": "cartoon", "slug": destino.name, "render": {"motor": "cycles"}})
    mf.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    (destino / "words.json").write_text(json.dumps([{"word": x["w"], "start": x["s"], "end": x["e"]} for x in w],
                                                   ensure_ascii=False), encoding="utf-8")
    if (destino / "lugares").exists():
        shutil.rmtree(destino / "lugares")
    shutil.copytree(fuente / "lugares", destino / "lugares", ignore=shutil.ignore_patterns("__pycache__"))
    for n in ("voz.wav", "say.txt", "guion.txt"):
        if (fuente / n).exists():
            shutil.copy(fuente / n, destino / n)
    (destino / "sonido.json").write_text(json.dumps(sonido.plan_sonido(plan), ensure_ascii=False, indent=1), encoding="utf-8")
    g = ritmo.gate_plan(plan)
    (destino / "gate_plan.json").write_text(json.dumps(g, ensure_ascii=False, indent=1), encoding="utf-8")
    return plan, g


if __name__ == "__main__":
    plan, g = armar(sys.argv[1], sys.argv[2])
    print("planos", len(plan["planos"]), "gate", "PASA" if g["pasa"] else "FALLA", g["fallos"])
