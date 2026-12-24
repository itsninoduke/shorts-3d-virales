"""W60: el 3d-animado y el cartoon llegan al final sellado por el camino oficial (calco 3d-animado de pocos planos con
tramos, voz estirada para la cola, variedad desde shots.json, malla humana en la caja). Sin Blender ni GPU."""
import json
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / 'pipeline'))
import estirar_voz  # noqa: E402
import lint_es  # noqa: E402
import plan_check  # noqa: E402
import qa_variedad  # noqa: E402

TEXTO = ("Mira esta gota de agua. Parece quieta, pero por dentro no descansa. Si la agrandas, aparecen motas de polvo, "
         "burbujas y sales que chocan todo el tiempo. Acércate más y el agua deja de ser lisa: son piezas diminutas que se "
         "agarran y se sueltan sin parar. Se sujetan unas a otras como imanes flojos. Por eso la gota aguanta redonda sobre "
         "una hoja. Y por eso se desarma en cuanto la tocas con el dedo.")


def test_lint_calco_3danim_no_pide_frase_por_plano_ni_30s_de_voz():
    err, _ = lint_es.lint(TEXTO, 28.6, "3d-animado", calco=True)
    assert err == []
    err, _ = lint_es.lint(TEXTO, 28.6, "3d-animado", calco=False)
    assert any("planos" in e for e in err) and any("Duración" in e for e in err)


def test_lint_calco_3danim_sigue_exigiendo_voz_minima():
    err, _ = lint_es.lint(TEXTO, 12.0, "3d-animado", calco=True)
    assert any("Duración" in e for e in err)


def _short(tmp_path, calco, n_planos=5):
    (tmp_path / "meta.json").write_text(json.dumps({"formato": "3d-animado", "calco": calco}), encoding="utf-8")
    shots = [{"id": i + 1, "start_s": i * 6.0, "end_s": (i + 1) * 6.0, "description": "x"} for i in range(n_planos)]
    (tmp_path / "shots.json").write_text(json.dumps(shots), encoding="utf-8")
    (tmp_path / "say.txt").write_text(TEXTO, encoding="utf-8")
    return tmp_path


def test_plan_check_calco_3danim_acepta_pocos_planos(tmp_path):
    d = _short(tmp_path, True)
    assert plan_check.check_shots(d, 30.0) == []


def test_plan_check_3danim_normal_sigue_exigiendo_10_planos(tmp_path):
    d = _short(tmp_path, False)
    assert any("min 10" in e for e in plan_check.check_shots(d, 30.0))


def test_variedad_prefiere_shots_con_lugar(tmp_path):
    (tmp_path / "meta.json").write_text(json.dumps({"formato": "3d-animado"}), encoding="utf-8")
    (tmp_path / "plan.json").write_text(json.dumps([{"start_word": 0, "end_word": 3, "description": "a"}]), encoding="utf-8")
    (tmp_path / "shots.json").write_text(json.dumps([{"id": 1, "start_s": 0, "end_s": 5, "lugar": "estadio", "tipo": "general",
                                                       "camara": "dolly"}]), encoding="utf-8")
    plan, _, _ = qa_variedad._cargar_plan(tmp_path)
    assert plan[0]["lugar"] == "estadio"


def test_estirar_voz_factor():
    assert estirar_voz.factor_necesario(28.24, 30.0, 1.4) == pytest_approx(28.6 / 28.24)
    assert estirar_voz.factor_necesario(20.0, 30.0, 1.4) > 1.4   # cola enorme: no es un ajuste de %
    assert estirar_voz.factor_necesario(29.0, 30.0, 1.4) == 1.0


def pytest_approx(x):
    import pytest
    return pytest.approx(x, rel=1e-6)


def test_estirar_voz_reescribe_voz_palabras_y_sfx(tmp_path):
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=300:duration=30", str(tmp_path / "voz.wav")],
                   check=True)
    (tmp_path / "words.json").write_text(json.dumps([{"word": "a", "start": 0.0, "end": 28.24}]), encoding="utf-8")
    (tmp_path / "sfx_hits.json").write_text(json.dumps([{"time": 10.0, "file": "x.wav"}]), encoding="utf-8")
    r = estirar_voz.estirar(tmp_path, 30.0, 1.4)
    w = json.loads((tmp_path / "words.json").read_text(encoding="utf-8"))
    assert abs(w[0]["end"] - 28.6) < 0.01 and r["factor"] > 1
    assert abs(json.loads((tmp_path / "sfx_hits.json").read_text(encoding="utf-8"))[0]["time"] - 10.0 * r["factor"]) < 0.01
    assert (tmp_path / "voz_orig.wav").is_file()
    estirar_voz.estirar(tmp_path, 30.0, 1.4)      # idempotente: parte de los originales
    assert abs(json.loads((tmp_path / "words.json").read_text(encoding="utf-8"))[0]["end"] - 28.6) < 0.01


def test_cloud_box_baja_la_malla_humana_del_3danimado():
    bash = (RAIZ / "pipeline/cloud_box.sh").read_text(encoding="utf-8")
    assert "descargar_miniatura.py humano" in bash and '"formato": "3d-animado"' in bash


def test_cloud_box_usa_oidn_en_la_caja():
    assert "W25_DENOISER" in (RAIZ / "pipeline/cloud_box.sh").read_text(encoding="utf-8")


def test_recibir_trae_y_funde_camara_json(tmp_path):
    import importlib
    rec = importlib.import_module("cmds.recibir") if False else None
    sys.path.insert(0, str(RAIZ / "pipeline"))
    from cmds import recibir
    assert "camara.json" in recibir.PERMITIDO["frames"]
    dst, a, b = tmp_path / "camara.json", tmp_path / "a.json", tmp_path / "b.json"
    a.write_text(json.dumps({"fps": 30, "planos": {"1": [1], "2": [2]}}), encoding="utf-8")
    b.write_text(json.dumps({"fps": 30, "planos": {"4": [4]}}), encoding="utf-8")
    recibir._fundir_camara(dst, a)
    recibir._fundir_camara(dst, b)
    assert sorted(json.loads(dst.read_text(encoding="utf-8"))["planos"]) == ["1", "2", "4"]


def test_cloud_box_devuelve_camara_json():
    assert "camara_poses.json" in (RAIZ / "pipeline/cloud_box.sh").read_text(encoding="utf-8")


def test_recibir_deriva_camara_json_de_camara_poses(tmp_path):
    sys.path.insert(0, str(RAIZ / "pipeline"))
    from cmds import recibir
    assert "camara_poses.json" in recibir.PERMITIDO["frames"]
    a, b = tmp_path / "a.json", tmp_path / "b.json"
    a.write_text(json.dumps({"1": [1], "2": [2]}), encoding="utf-8")
    b.write_text(json.dumps({"4": [4]}), encoding="utf-8")
    d = tmp_path / "short"; d.mkdir()
    recibir._fundir_poses(d, a)
    recibir._fundir_poses(d, b)
    cj = json.loads((d / "camara.json").read_text(encoding="utf-8"))
    assert sorted(cj["planos"]) == ["1", "2", "4"] and cj["fps"] == 30


def test_partir_frames_grupos_y_partes(tmp_path):
    import tarfile
    sys.path.insert(0, str(RAIZ / "pipeline"))
    import partir_frames as pf
    assert pf.MAX_MB == 400
    assert pf.grupos({"1": 300, "2": 200, "3": 250, "4": 100}, 400) == [["1"], ["2"], ["3", "4"]]
    assert pf.grupos({"1": 900}, 400) == [["1"]]          # un plano solo no se parte
    short = tmp_path / "corto"
    (short / "frames").mkdir(parents=True)
    shots = [{"id": 1, "start_frame": 1, "end_frame": 2}, {"id": 2, "start_frame": 3, "end_frame": 4}]
    (short / "shots.json").write_text(json.dumps(shots), encoding="utf-8")
    (short / "frames" / "render.json").write_text(json.dumps({"shots": {"1": {"plano": "a"}, "2": {"plano": "b"}}}), encoding="utf-8")
    for n in range(1, 5):
        (short / "frames" / f"frame_{n:04d}.png").write_bytes(b"x" * 600_000)
    (short / "camara_poses.json").write_text("{}", encoding="utf-8")
    partes = pf.partir(short, tmp_path / "out", max_mb=1)   # 1 MB: cada plano (1,2 MB) va solo
    assert len(partes) == 2
    with tarfile.open(partes[0]) as t:
        nombres = t.getnames()
    assert "camara_poses.json" in nombres and "frames/frame_0001.png" in nombres and "frames/frame_0003.png" not in nombres
    with tarfile.open(partes[1]) as t:
        assert json.loads(t.extractfile("frames/render.json").read())["shots"].keys() == {"2"}


def test_cloud_box_parte_en_400mb_por_defecto():
    txt = (RAIZ / "pipeline/cloud_box.sh").read_text(encoding="utf-8")
    assert 'CLOUD_PARTE_MB:-400' in txt and "partir_frames.py" in txt


def test_recibir_poses_nuevas_ganan_a_camara_json_viejo(tmp_path):
    import tarfile
    sys.path.insert(0, str(RAIZ / "pipeline"))
    from cmds import recibir
    origen, d = tmp_path / "o", tmp_path / "d"
    origen.mkdir(); d.mkdir()
    (origen / "camara.json").write_text(json.dumps({"fps": 30, "planos": {"2": ["viejo"]}}), encoding="utf-8")
    (origen / "camara_poses.json").write_text(json.dumps({"2": ["nuevo"]}), encoding="utf-8")
    recibir._fundir_camara(d / "camara.json", origen / "camara.json")
    recibir._fundir_poses(d, origen / "camara_poses.json")
    assert json.loads((d / "camara.json").read_text(encoding="utf-8"))["planos"]["2"] == ["nuevo"]


def test_cloud_box_baja_assets_cc0_del_cartoon():
    txt = (RAIZ / "pipeline/cloud_box.sh").read_text(encoding="utf-8")
    assert "descargar_escena_cartoon.py" in txt and "W22_CC0" in txt and "/workspace/cache/cartoon-cc0" in txt


def test_cloud_box_lee_url_sin_salto_de_linea_final(tmp_path):
    import subprocess
    f = tmp_path / "put.txt"
    f.write_bytes(b"https://x/a?b=1")                       # printf '%s' no deja \n: el bucle no debe perder la URL
    out = subprocess.run(["bash", "-c", 'PUTS=(); while IFS= read -r _l || [[ -n "$_l" ]]; do _l="$(printf %s "$_l" | tr -d "\\r ")"; [[ -z "$_l" ]] || PUTS+=("$_l"); done < "$1"; echo ${#PUTS[@]} ${PUTS[0]}', "_", str(f)],
                         capture_output=True, encoding="utf-8", text=True).stdout.strip()
    assert out == "1 https://x/a?b=1"
    assert 'read -r _l || [[ -n "$_l" ]]' in (RAIZ / "pipeline/cloud_box.sh").read_text(encoding="utf-8")


def test_cloud_box_repite_plan_check_antes_del_render_final():
    txt = (RAIZ / "pipeline/cloud_box.sh").read_text(encoding="utf-8")
    i = txt.index("frames) APR=()")
    assert txt.index("plan_check.py", i) < txt.index("studio.py render", i)


def test_partir_frames_no_lleva_tiempos_de_otra_etapa():
    txt = (RAIZ / "pipeline/partir_frames.py").read_text(encoding="utf-8")
    assert 'glob("tiempos_*.json")' not in txt and "tiempos_frames.json" in txt


def test_qa_cartoon_calco_acepta_ritmo_del_original_y_libre_no():
    import sys
    sys.path.insert(0, str(RAIZ / "pipeline"))
    import qa_cartoon as q
    rangos = [(i * 2.4, (i + 1) * 2.4) for i in range(24)]
    libre = q.evaluate(57.6, rangos, .5, .8, .95)
    calco = q.evaluate(57.6, rangos, .5, .8, .95, calco=True)
    assert not libre["passed"] and calco["passed"]


def test_qa_cartoon_calco_limites_medidos_en_el_original():
    src = (Path(__file__).resolve().parents[1] / "pipeline" / "qa_cartoon.py").read_text(encoding="utf-8")
    assert '(18, 70), (.8, 3.0)' in src


def test_escenas_toon_vehiculo_acepta_roll_y_elev():
    src = (Path(__file__).resolve().parents[1] / "blender" / "escenas_toon.py").read_text(encoding="utf-8")
    assert 'veh.get("roll")' in src and 'veh.get("elev"' in src


def _kit():
    return (Path(__file__).resolve().parents[1] / "blender" / "kit_toon.py").read_text(encoding="utf-8")


def test_figura_inclina_el_tronco_desde_la_cadera():
    src = _kit()
    # torso, cabeza, cara y brazos cuelgan de un pivote en la cadera: la cabeza ya no se separa del cuerpo al inclinarse
    assert "self.tronco = vacio(nombre + \"_tronco\", (0, 0, CADERA_Z))" in src
    assert "self.tronco.rotation_euler = (math.radians(p.get(\"torso\", 0)), 0, 0)" in src
    assert "self.torso.rotation_euler" not in src.split("def pose(self, nombre, c")[1].split("_z0 = 0.0")[0]


def test_patrulla_kenney_franja_pegada_y_barra_sobre_el_techo():
    src = _kit()
    assert "KENNEY_SUBE = 0.3" in src and "KENNEY_TECHO = 1.4" in src
    bloque = src.split("def vehiculo(")[2] if False else src
    assert 'caja("franja", (0.02, 1.5, 0.14)' in src          # placas laterales, no una losa de 2,3 m
    assert 'TECHO + 0.1' in src                                # barra de luces apoyada en el techo (antes flotaba)
    assert "1.56 * 1.45" not in src


def test_conductor_con_escala_inversa_del_auto():
    src = (Path(__file__).resolve().parents[1] / "blender" / "escenas_toon.py").read_text(encoding="utf-8")
    assert "asiento.scale = tuple(1.0 / v for v in raiz.scale)" in src


def test_cabina_pov_con_techo_y_bajos():
    src = _kit()
    for nombre in ("techo_cabina", "bajos_tablero", "piso_cabina"):
        assert f'"{nombre}"' in src


def test_holgura_camara_bloquea_cuadro_tapado_y_deja_pasar_escenas(tmp_path):
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))
    import numpy as np
    from PIL import Image
    import holgura_camara as hc
    # camara dentro de un modelo: casi todo un color liso con degradado suave
    tapado = np.full((192, 108, 3), (120, 60, 30), dtype=np.uint8)
    tapado[:, :, 0] = np.linspace(100, 140, 108).astype(np.uint8)[None, :]
    tapado[:20, :10] = (200, 220, 255)
    # escena normal: cielo arriba, asfalto y pasto abajo
    normal = np.zeros((192, 108, 3), dtype=np.uint8)
    normal[:70] = (120, 190, 255)
    normal[70:130] = (110, 110, 120)
    normal[130:] = (90, 170, 60)
    d = tmp_path / "frames"
    d.mkdir()
    for i in range(1, 13):
        Image.fromarray(tapado if 4 <= i <= 9 else normal).save(d / f"frame_{i:04d}.png")
    errs = hc.check_frames(d, paso=1)
    assert len(errs) == 1 and "0004-0009" in errs[0]
    assert hc.check_still(d / "frame_0005.png") and not hc.check_still(d / "frame_0001.png")
    # un solo cuadro suelto no bloquea el render (transicion)
    for f in d.glob("*.png"):
        f.unlink()
    for i in range(1, 8):
        Image.fromarray(tapado if i == 3 else normal).save(d / f"frame_{i:04d}.png")
    assert hc.check_frames(d, paso=1) == []


def test_finish_gate_y_stills_check_llaman_a_holgura_camara():
    base = Path(__file__).resolve().parents[1] / "pipeline"
    assert "holgura_camara" in (base / "finish_gate.py").read_text(encoding="utf-8")
    assert "holgura_camara" in (base / "stills_check.py").read_text(encoding="utf-8")


def test_render_con_huella_de_escena_no_caduca_por_critic_sobre_otros_planos(tmp_path):
    import json, sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))
    import finish_gate, plan_hash
    d = tmp_path / "s"
    (d / "frames").mkdir(parents=True)
    (d / ".gates").mkdir()
    shots = [{"id": 1, "desc": "a"}, {"id": 2, "desc": "b"}]
    (d / "shots.json").write_text(json.dumps(shots), encoding="utf-8")
    corto = {"planos": [{"a": 1, "b": 5, "camara": {"tamano": .1}}, {"a": 6, "b": 9, "camara": {"tamano": .2}}]}
    (d / "short.json").write_text(json.dumps(corto), encoding="utf-8")
    stamp = {str(s["id"]): {"epoch": 1000.0, "plano": plan_hash.shot_hash(s),
                            "escena": plan_hash.escena_hash(d, s["id"])} for s in shots}
    (d / "frames" / "render.json").write_text(json.dumps({"shots": stamp}), encoding="utf-8")
    for g in ("critic", "stills_check"):
        (d / ".gates" / f"{g}.json").write_text("{}", encoding="utf-8")
    errs = finish_gate.check_render(d, None)
    assert not any("antes del último" in e for e in errs), errs
    # cambiar la cámara del plano 2 en short.json caduca SOLO ese render
    corto["planos"][1]["camara"]["tamano"] = .05
    (d / "short.json").write_text(json.dumps(corto), encoding="utf-8")
    errs = finish_gate.check_render(d, None)
    assert any("escena cambiada" in e and "2" in e and "1," not in e for e in errs), errs
