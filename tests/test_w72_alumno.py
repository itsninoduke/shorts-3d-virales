"""W72: fallos del alumno nuevo (ruta tablero de cartoon, voz de prueba sin Fish, ejemplo). Sin Blender ni créditos."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest

SKILL = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(SKILL), str(SKILL / "pipeline"), str(SKILL / "blender")]
STUDIO = SKILL / "pipeline" / "studio.py"
SIN_FISH = {k: v for k, v in os.environ.items() if not k.startswith("FISH_")}
HAY_VOZ = bool(shutil.which("ffmpeg") and (shutil.which("say") or shutil.which("espeak-ng") or os.name == "nt"))


def studio(cwd, *a):
    return subprocess.run([sys.executable, str(STUDIO), *a], cwd=cwd, capture_output=True, encoding="utf-8", text=True, env=SIN_FISH)


def _tablero_largo(fuente):
    """24 frases de 5 palabras (~40 s): tablero propio de un alumno, con conectores que meten fundidos."""
    arranques = ["Entonces", "Pero", "Luego", "Mientras"]
    nombres = "uno dos tres cuatro cinco seis siete ocho nueve diez once doce".split()
    recetas = ["establecer", "decir", "explicar", "detalle", "pensar", "caminar"]
    frases, beats, palabras, t = [], [], [], 0.0
    for i in range(24):
        ini = f"{arranques[i % 4]} {nombres[i % 12]} {'ya' if i < 12 else 'aún'}"
        frase = f"{ini} mira todo{'.' if i % 4 == 3 else ''}"
        frases.append(frase)
        quien = [] if recetas[i % 6] == "detalle" else ["granjero"]
        beats.append({"en": ini, "receta": recetas[i % 6], "quien": quien, "objetivo": None if quien else "buzon"})
        for w in frase.split():
            palabras.append({"w": w, "s": round(t, 3), "e": round(t + 0.28, 3), "f0": int(round(t * 30)) + 1,
                             "f1": int(round((t + 0.28) * 30)) + 1})
            t += 0.33
    shutil.copytree(SKILL / "ejemplos/cartoon-tablero/lugares", fuente / "lugares")
    (fuente / "say.txt").write_text("\n".join(frases), encoding="utf-8")
    (fuente / "palabras.json").write_text(json.dumps(palabras), encoding="utf-8")
    (fuente / "tablero.json").write_text(json.dumps({"lugar": "llanura/mediodia_postal", "luz_por_tiempo": False,
                                                     "reparto": {"granjero": {"base": "granjero"}}, "beats": beats}),
                                         encoding="utf-8")


def test_shot_plan_funciona_en_la_ruta_tablero(tmp_path):
    fuente = tmp_path / "fuente"
    fuente.mkdir()
    _tablero_largo(fuente)
    assert studio(tmp_path, "new", "largo", "cartoon").returncode == 0
    d = tmp_path / "shorts/largo"
    r = subprocess.run([sys.executable, str(SKILL / "pipeline/toon/armar_short.py"), str(fuente), str(d)],
                       capture_output=True, encoding="utf-8", text=True)
    assert r.returncode == 0, r.stderr
    plan = json.loads((d / "short.json").read_text(encoding="utf-8"))["planos"]
    assert any(x["entrada"]["fundido"] for x in plan), "el tablero de prueba debe traer fundidos"
    antes = (d / "shots.json").read_bytes()
    r = studio(tmp_path, "shot_plan", "largo")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "PASA" in r.stdout and "plan.json" not in r.stdout + r.stderr
    assert json.loads((d / ".gates/plan_check.json").read_text(encoding="utf-8"))["passed"]
    assert (d / "shots.json").read_bytes() == antes


@pytest.mark.skipif(not HAY_VOZ, reason="sin voz local en esta máquina")
def test_en_seco_deja_voz_de_prueba_que_final_rechaza(tmp_path):
    assert studio(tmp_path, "new", "tt", "low-poly").returncode == 0
    d = tmp_path / "shorts/tt"
    (d / "say.txt").write_text("La luna se aleja de la Tierra cada año un poco más.", encoding="utf-8")
    r = studio(tmp_path, "voz", "tt", "--en-seco")
    assert r.returncode == 0 and "VOZ DE PRUEBA" in r.stdout, r.stdout + r.stderr
    assert (d / "voz.wav").stat().st_size > 1000 and (d / "voz_prueba.json").exists()
    g = subprocess.run([sys.executable, str(SKILL / "pipeline/finish_gate.py"), str(d), "--skip-prior", "--json"],
                       capture_output=True, encoding="utf-8", text=True)
    assert g.returncode != 0 and "voz_real" in g.stdout
    # la voz real quita la marca y todo lo derivado de la prueba
    for n in ("voz_cut.wav", "words.json", "mix.wav", "tt_final.mp4"):
        (d / n).write_bytes(b"x")
    shutil.copy(d / "voz.wav", tmp_path / "mia.wav")
    r = studio(tmp_path, "voz", "tt", "--voz-propia", str(tmp_path / "mia.wav"))
    assert r.returncode == 0, r.stdout + r.stderr
    assert not any((d / n).exists() for n in ("voz_prueba.json", "voz_cut.wav", "words.json", "mix.wav", "tt_final.mp4"))
    # y --en-seco después no pisa la voz real
    real = (d / "voz.wav").read_bytes()
    studio(tmp_path, "voz", "tt", "--en-seco")
    assert (d / "voz.wav").read_bytes() == real and not (d / "voz_prueba.json").exists()


def test_sin_voz_local_avisa_claro(tmp_path, monkeypatch, capsys):
    import fish_tts
    monkeypatch.setattr(fish_tts, "_voz_sistema", lambda texto, out: "")
    fish_tts.voz_de_prueba("hola", tmp_path / "voz.wav")
    assert "--voz-propia" in capsys.readouterr().out
    assert not (tmp_path / "voz_prueba.json").exists()


def _montar(tmp_path, actor, extra=None, puntos=None):
    import escenas_toon
    (tmp_path / "lugares/l").mkdir(parents=True)
    (tmp_path / "lugares/l/construir.py").write_text(
        f"def construir(k, plano):\n    return {puntos or {}!r}\n", encoding="utf-8")
    plano = {"id": "S01", "a": 1, "b": 30, "set": {"lugar": "l", "receta_luz": "mediodia_postal"}, "actores": [actor],
             "camara": {}, **(extra or {})}
    (tmp_path / "short.json").write_text(json.dumps({"reparto": {}, "planos": [plano]}), encoding="utf-8")
    k = MagicMock()
    k.figura.return_value.raiz.scale = [1.0, 1.0, 1.0]
    k.figura.return_value.punto_cabeza.return_value = (0, 0, 1)
    k.vehiculo.return_value = (MagicMock(), {"conductor": (0, 0, 0)})
    escenas_toon.montar(k, tmp_path, "S01")
    return k


def _actor(pose):
    return {"id": "a", "en": [2, 3], "beats": [{"c": 1, "pose": pose}]}


def test_sentado_tiene_asiento(tmp_path):
    k = _montar(tmp_path, _actor("senta"))
    k.asiento.assert_called_once_with((2, 3, 0), 1.0)


@pytest.mark.parametrize("pose,extra,puntos", [
    ("pie", None, None), ("senta", {"vehiculo": {"conductor": "a"}}, None),
    ("senta", None, {"sin_asiento": True})])
def test_sin_asiento_cuando_no_toca(tmp_path, pose, extra, puntos):
    _montar(tmp_path, _actor(pose), extra, puntos).asiento.assert_not_called()


def test_gorra_sin_panel_que_la_cruce():
    """El panel blanco viejo se metía dentro de la gorra y salía a trozos: el escudo sobresale entero del frente."""
    src = (SKILL / "blender/kit_toon.py").read_text(encoding="utf-8")
    assert '"gorra_frente"' not in src
    ns = {}
    exec(next(l for l in src.splitlines() if l.startswith("ESCUDO_GORRA")), ns)
    (x, y, z), (rx, ry, rz) = ns["ESCUDO_GORRA"]
    copa_y = 0.005 - 0.24 * (1 - ((z - 0.20) / 0.13) ** 2) ** 0.5   # frente de la copa a la altura del escudo
    assert y - ry < copa_y - 0.008 and rx < 0.07


def test_ejemplo_tablero_un_solo_personaje_y_buzon():
    ej = SKILL / "ejemplos/cartoon-tablero"
    t = json.loads((ej / "tablero.json").read_text(encoding="utf-8"))
    assert list(t["reparto"]) == ["granjero"]
    assert {q for b in t["beats"] for q in b["quien"]} == {"granjero"}
    assert all(b["quien"] or b.get("objetivo") == "buzon" for b in t["beats"])
    assert "def _buzon" in (ej / "lugares/llanura/construir.py").read_text(encoding="utf-8")
    assert "no llega a la duración" in (ej / "README.md").read_text(encoding="utf-8").lower()
    palabras = json.loads((ej / "palabras.json").read_text(encoding="utf-8"))
    assert [p["w"] for p in palabras] == (ej / "say.txt").read_text(encoding="utf-8").split()


def test_la_luz_del_beat_manda_sobre_la_del_lugar():
    from pipeline.toon import director
    pal = [{"w": w, "s": i * .3, "e": i * .3 + .25, "f0": i * 9 + 1, "f1": i * 9 + 8}
           for i, w in enumerate("uno dos tres cuatro cinco seis".split())]
    plan = director.construir({"lugar": "llanura/mediodia_postal", "luz_por_tiempo": False, "beats": [
        {"en": "uno dos", "receta": "establecer"}, {"en": "tres cuatro", "receta": "pensar", "luz": "noche_luna"},
        {"en": "cinco seis", "receta": "pensar"}]}, pal)
    assert [p["set"]["luz"] for p in plan["planos"]] == ["mediodia_postal", "noche_luna", "mediodia_postal"]


def test_el_torso_torneado_mira_hacia_fuera():
    """Con las normales hacia dentro la tinta del casco invertido no se ve (torso sin contorno)."""
    src = (SKILL / "blender/kit_toon.py").read_text(encoding="utf-8")
    torno = src.split("def _lathe(", 1)[1].split("\ndef ", 1)[0]
    assert "recalc_face_normals" in torno


def test_el_trigo_de_noche_no_brilla():
    src = (SKILL / "blender/kit_toon.py").read_text(encoding="utf-8")
    trigal = src.rsplit("def trigal(", 1)[1].split("\ndef ", 1)[0]
    assert "_verde_dia()" in trigal
