#!/usr/bin/env python3
"""Convierte `calcos/<formato>/plan_calco.json` + `biblia.json` en un short de video IA que pasa el validador estricto.

Uso: python3 desde_calco.py <carpeta_calco> <carpeta_destino>
Crea planos.json, biblia.json, guion.md y meta.json. No genera nada de pago.
"""
import json
import re
import shutil
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from pipeline.ia_video.common import FPS, read_json, write_json
from pipeline.ia_video import guion

SPEAKER = re.compile(r">>\s*([^\s:]+)\s*:\s*(\"[^\"]+\")")


def dialogos(voz, duracion):
    cues, start = [], 0.5
    for who, line in SPEAKER.findall(voz or ""):
        words = len(line.split())
        end = min(duracion, round(start + max(1.0, words / 2.5), 2))
        cues.append({"personaje": who.lower(), "texto": line, "inicio": round(start, 2), "fin": end})
        start = end
    return cues


def convertir(calco, destino):
    calco, destino = Path(calco), Path(destino)
    plan = read_json(calco / "plan_calco.json")
    bible = read_json(calco / "biblia.json")
    sibling = read_json(calco / "planos.json") if (calco / "planos.json").is_file() else {"planos": []}
    emotions = {s["plano"]: s.get("emocion") for s in sibling["planos"]}
    generations = plan.get("generaciones", {})
    shots = []
    for raw in plan["planos"]:
        n = raw["n"]
        duration = round(round((raw["fin"] - raw["ini"]) * FPS) / FPS, 6)
        gid = raw.get("generacion")
        shot = {"plano": n, "personajes": raw.get("personajes") or [], "lugar": raw["lugar"], "tipo": raw["tipo"],
                "camara": raw["camara"], "angulo": raw["angulo"], "angulo_lugar": raw.get("angulo_lugar"),
                "encuadre": raw.get("lente") and f"{raw['lente']} lens", "accion": raw["accion"],
                "duracion": duration, "emocion": raw.get("emocion") or emotions.get(n) or "nostalgia",
                "arco": raw["arco"], "transicion": "corte", "dialogos": dialogos(raw.get("voz"), duration),
                "continuidad": bool(raw.get("continuidad")), "extras": raw.get("extras", []), "props": raw.get("props", []),
                "fotograma_inicial": (raw.get("fotograma_inicial") or {}).get("archivo", f"imagenes/{n:02d}.png")}
        if gid:
            shot.update(generacion=gid, recorte_inicio=raw.get("recorte_inicio", 0),
                        duracion_generacion=generations[gid]["segundos_generados"])
        shots.append({k: v for k, v in shot.items() if v not in (None, [], "")} | {"dialogos": shot["dialogos"]})
    first = (plan.get("prueba") or {}).get("generacion", "").split()
    result = {"formato": plan["formato"], "titulo_pie": plan["titulo_pie"], "modelo_imagen": "nano-banana",
              "modelo_video": "seedance", "musica_emocion": sibling.get("musica_emocion", "nostalgia"),
              "planos": shots}
    if first:
        result["escena_prueba"] = {"generacion": first[0]}
    destino.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(calco / "biblia.json", destino / "biblia.json")
    write_json(destino / "planos.json", result)
    (destino / "guion.md").write_text(guion.render(result), encoding="utf-8")
    write_json(destino / "meta.json", {"slug": destino.name, "formato": plan["formato"], "titulo": plan["titulo_pie"]})
    for folder in ("referencias", "imagenes", "clips", "voces"):
        (destino / folder).mkdir(exist_ok=True)
    return destino


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    print(convertir(*sys.argv[1:]))
