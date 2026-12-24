"""W90: las notas bajas bloquean; solo una aceptación humana vigente puede dispensar un plano."""
import json
import sys
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline"))
import critic  # noqa: E402
import finish_gate  # noqa: E402
import rondas as R  # noqa: E402
from test_rondas import short_sintetico, veredicto  # noqa: E402
import pytest
from PIL import Image
import os
import shutil
from datetime import datetime


def _res(*pares):
    return {"shots": [{"id": i, "promedio": p, "fixes": [f"arreglar {i}"]} for i, p in pares]}


class SelloEstricto(unittest.TestCase):
    def test_plano_con_cuatro_rondas_bloquea(self):
        res = _res((1, 8.0), (2, 5.5))
        ok, errs = critic.evaluate_result(res, [1, 2], {2: 4})
        self.assertFalse(ok)
        self.assertIn("arreglar 2", errs[0])

    def test_plano_con_menos_rondas_bajo_7_bloquea(self):
        ok, errs = critic.evaluate_result(_res((1, 8.0), (2, 5.5)), [1, 2], {2: 3})
        self.assertFalse(ok)
        self.assertIn("Plano #2", errs[0])

    def test_sin_rondas_bloquea(self):
        ok, _ = critic.evaluate_result(_res((2, 6.9)), [2])
        self.assertFalse(ok)

    def test_cuenta_solo_planos_revisados_y_bajo_umbral(self):
        res = _res((1, 8.0), (2, 5.5), (3, 6.0))
        r = critic.count_rondas(res, [1, 2], {2: 1, 3: 3})
        self.assertEqual(r, {2: 2, 3: 3})

    def test_cuarta_ronda_agota_y_sigue_fallando(self):
        res = _res((2, 5.5))
        r = {2: 3}
        r = critic.count_rondas(res, [2], r)
        ok, _ = critic.evaluate_result(res, [2], r)
        self.assertFalse(ok)

    def test_sello_finish_registra_solo_aceptacion_con_critic_auto_vigente(self):
        d = short_sintetico()
        self.addCleanup(shutil.rmtree, d)
        R.registrar(d, "stills", veredicto(notas={2: 5}))
        critic.save_gate(d, False, _res((1, 8), (2, 5), (3, 8), (4, 8), (5, 8), (6, 8)), [], "auto")
        R.aceptar_bajo_barra(d, "stills", [2], "Acepto este plano por decisión editorial")
        aceptados = finish_gate.read_aceptados(d)
        self.assertEqual([a["plano"] for a in aceptados], [2])
        checks = [{"check": "planos_aceptados", "aceptados_bajo_barra": aceptados}]
        finish_gate.save_gate(d, True, checks)
        self.assertEqual(json.loads((d / ".gates/finish.json").read_text(encoding="utf-8"))["aceptados_bajo_barra"], aceptados)
        critic.save_gate(d, True, _res((2, 5)), [], "manual")
        R.aceptar_bajo_barra(d, "stills", [2], "Acepto este plano por decisión editorial")
        self.assertEqual(finish_gate.read_aceptados(d), [])
        critic.save_gate(d, False, None, ["el revisor no respondió"], "auto")
        self.assertEqual(finish_gate.read_aceptados(d), [])


@pytest.fixture
def proyecto():
    d = short_sintetico(frames=True)
    yield d
    shutil.rmtree(d)


def _tope(d, etapa="stills", film=8.5):
    for _ in range(2):
        R.registrar(d, etapa, veredicto(etapa, notas={4: 5}, film=film))


def _cambiar(d, pid=4, color="red", etapa="stills"):
    p = d / (f"stills/shot_{pid:02d}.png" if etapa == "stills" else f"frames/frame_{(pid - 1) * 10 + 1:04d}.png")
    # Misma fecha: el contenido, y no tocar el archivo, debe decidir.
    antes = p.stat()
    Image.new("RGB", (90, 160), color).save(p)
    os.utime(p, ns=(antes.st_atime_ns, antes.st_mtime_ns))


def test_tope_con_nota_5_falla_y_no_sella_stills(proyecto):
    _tope(proyecto)
    ok, lineas = R.gate(proyecto, "stills")
    assert not ok
    assert "FALLA plano 4: 5 < 7 — mueve la cámara 15 grados. Se acabaron las rondas: rehaz el plano desde cero (otra puesta en escena) y márcalo con --rehacer 4, o quítalo del guion." in lineas
    assert not (proyecto / "stills_review.ok").exists()


def test_rehacer_sin_cambio_se_rechaza_aunque_se_toque_el_archivo(proyecto):
    _tope(proyecto)
    p = proyecto / "stills/shot_04.png"
    p.touch()
    with pytest.raises(ValueError, match="no cambió el contenido"):
        R.rehacer(proyecto, "stills", [4])
    assert R.cargar(proyecto)["etapas"]["stills"]["extra_rehacer"] == 0


@pytest.mark.parametrize("etapa", ["stills", "review"])
def test_rehacer_cambiado_da_una_ronda_y_nota_8_pasa(proyecto, etapa):
    _tope(proyecto, etapa)
    _cambiar(proyecto, etapa=etapa)
    R.rehacer(proyecto, etapa, [4])
    assert "REHECHOS desde cero: [4]" in R.brief(proyecto, etapa, 3)
    with pytest.raises(ValueError, match="pendientes"):
        R.rehacer(proyecto, etapa, [4])
    v, _ = R.registrar(proyecto, etapa, veredicto(etapa, notas={4: 8, 2: 9}))
    assert v["shots"]["4"]["score"] == 8
    assert v["shots"]["2"]["score"] == 8  # no tocado: conserva nota
    assert R.gate(proyecto, etapa)[0]
    with pytest.raises(ValueError, match="Tope de 3 rondas"):
        R.registrar(proyecto, etapa, veredicto(etapa))


def test_rehacer_repetible_solo_marcados_y_sin_reusar_la_ronda(proyecto):
    _tope(proyecto)
    _cambiar(proyecto, 2)
    with pytest.raises(ValueError, match="último revisor marcó"):
        R.rehacer(proyecto, "stills", [2, 4])
    for color in ("red", "blue"):
        _cambiar(proyecto, color=color)
        R.rehacer(proyecto, "stills", [4])
        R.registrar(proyecto, "stills", veredicto(notas={4: 5}))
        assert not R.gate(proyecto, "stills")[0]
        with pytest.raises(ValueError, match="no cambió"):
            R.rehacer(proyecto, "stills", [4])
    R.una_ronda_mas(proyecto, "stills")
    v, _ = R.registrar(proyecto, "stills", veredicto(notas={4: 8}, fixes={4: "mueve la cámara"}))
    assert v["shots"]["4"]["score"] == 5  # rehacer solo afecta a su siguiente ronda


def test_rehacer_que_revierte_antes_del_veredicto_se_rechaza(proyecto):
    _tope(proyecto)
    p = proyecto / "stills/shot_04.png"
    original = p.read_bytes()
    _cambiar(proyecto)
    R.rehacer(proyecto, "stills", [4])
    p.write_bytes(original)
    with pytest.raises(ValueError, match="volvieron al contenido"):
        R.registrar(proyecto, "stills", veredicto())


def test_rehacer_varios_planos_concede_una_sola_ronda(proyecto):
    for _ in range(2):
        R.registrar(proyecto, "stills", veredicto(notas={2: 5, 4: 5}))
    for pid in (2, 4):
        _cambiar(proyecto, pid)
    R.rehacer(proyecto, "stills", [2, 4])
    R.registrar(proyecto, "stills", veredicto())
    assert R.gate(proyecto, "stills")[0]
    with pytest.raises(ValueError, match="Tope de 3 rondas"):
        R.registrar(proyecto, "stills", veredicto())


def test_final_bajo_bloquea_y_rehacer_lo_somete_a_nuevo_veredicto(proyecto):
    _tope(proyecto)
    R.registrar(proyecto, "stills", veredicto(notas={4: 5}), final=True)
    assert not R.gate(proyecto, "stills")[0]
    _cambiar(proyecto)
    R.rehacer(proyecto, "stills", [4])
    R.registrar(proyecto, "stills", veredicto())
    assert R.gate(proyecto, "stills")[0]


@pytest.mark.parametrize("motivo", [None, "", "   ", "muy corto", "x" * 14])
def test_aceptar_sin_motivo_suficiente_se_rechaza(proyecto, motivo):
    _tope(proyecto)
    with pytest.raises(ValueError, match="15 caracteres"):
        R.aceptar_bajo_barra(proyecto, "stills", [4], motivo)
    assert not R.gate(proyecto, "stills")[0]


@pytest.mark.parametrize("etapa", ["stills", "review"])
def test_aceptar_y_cambiar_cuadro_anula_sin_depender_de_mtime(proyecto, etapa):
    _tope(proyecto, etapa)
    a = R.aceptar_bajo_barra(proyecto, etapa, [4], "Acepto el plano por su valor narrativo")
    assert a["fecha"] and a["planos"] == [4] and a["notas"] == {"4": 5}
    ok, lineas = R.gate(proyecto, etapa)
    assert ok and any(l.startswith("ACEPTADO plano 4: 5") and a["motivo"] in l for l in lineas)
    assert f"VEREDICTO {etapa}: PASA CON 1 PLANO(S) BAJO LA BARRA, aceptados por ti." in lineas
    _cambiar(proyecto, etapa=etapa)  # en review cambia un cuadro fuera del centro
    assert not R.gate(proyecto, etapa)[0]
    assert not R.aceptados_bajo_barra(proyecto, etapa)


def test_nuevo_veredicto_anula_y_cuadro_sin_revisar_no_se_acepta(proyecto):
    R.registrar(proyecto, "stills", veredicto(notas={4: 5}))
    R.aceptar_bajo_barra(proyecto, "stills", [4], "Acepto el plano por su valor narrativo")
    R.registrar(proyecto, "stills", veredicto(notas={4: 5}))
    assert not R.gate(proyecto, "stills")[0]
    _cambiar(proyecto)
    with pytest.raises(ValueError, match="cambiaron desde el último veredicto"):
        R.aceptar_bajo_barra(proyecto, "stills", [4], "Acepto el plano por su valor narrativo")


def test_pelicula_baja_falla_incluso_aceptando_los_planos(proyecto):
    _tope(proyecto, film=5)
    R.aceptar_bajo_barra(proyecto, "stills", [4], "Acepto el plano por su valor narrativo")
    ok, lineas = R.gate(proyecto, "stills")
    assert not ok and "FALLA película: 5 < 8" in lineas
    assert not R.critic_aceptado(proyecto)


def test_aceptar_un_plano_no_dispensa_otros(proyecto):
    R.registrar(proyecto, "stills", veredicto(notas={2: 5, 4: 5}))
    R.aceptar_bajo_barra(proyecto, "stills", [4], "Acepto el plano por su valor narrativo")
    ok, lineas = R.gate(proyecto, "stills")
    assert not ok and any(l.startswith("FALLA plano 2") for l in lineas)
    assert not R.critic_aceptado(proyecto)


def test_cambiar_un_plano_no_anula_la_aceptacion_del_otro(proyecto):
    R.registrar(proyecto, "stills", veredicto(notas={2: 5, 4: 5}))
    R.aceptar_bajo_barra(proyecto, "stills", [2, 4], "Acepto estos planos por su valor narrativo")
    _cambiar(proyecto, 2)
    assert [a["plano"] for a in R.aceptados_bajo_barra(proyecto, "stills")] == [4]
    assert not R.gate(proyecto, "stills")[0]


def test_estado_viejo_sin_campos_nuevos_y_fallback_por_fecha(proyecto):
    _tope(proyecto)
    estado = R.cargar(proyecto)
    e = estado["etapas"]["stills"]
    for k in ("extra_rehacer", "rehechos", "rehacer_pendiente", "parches_revisados", "aceptaciones"):
        e.pop(k)
    for v in e["rondas"]:
        v.pop("hashes")
    R.guardar(proyecto, estado)
    assert not R.gate(proyecto, "stills")[0]
    with pytest.raises(ValueError, match="no cambió"):
        R.rehacer(proyecto, "stills", [4])
    _cambiar(proyecto)
    fecha = datetime.fromisoformat(e["rondas"][-1]["fecha"]).timestamp() + 1
    os.utime(proyecto / "stills/shot_04.png", (fecha, fecha))
    R.rehacer(proyecto, "stills", [4])
    R.registrar(proyecto, "stills", veredicto())
    assert R.gate(proyecto, "stills")[0]


@pytest.mark.parametrize("pase_viejo", [False, True])
def test_finish_no_sella_nota_5_sin_aceptacion(proyecto, pase_viejo):
    import studio
    _tope(proyecto)
    scores = _res(*[(i, 5 if i == 4 else 8) for i in range(1, 7)])
    critic.save_gate(proyecto, pase_viejo, scores, ["Plano #4: 5/10"], "auto")
    assert not finish_gate.check_prior_gate(proyecto, "critic")[0]
    assert not studio.gate_passed(proyecto, "critic")
    R.aceptar_bajo_barra(proyecto, "stills", [4], "Acepto el plano por su valor narrativo")
    assert finish_gate.check_prior_gate(proyecto, "critic")[0]
    assert studio.gate_passed(proyecto, "critic")
    critic.save_gate(proyecto, pase_viejo, scores, [], "auto")
    assert not R.critic_aceptado(proyecto)  # también caduca ante un nuevo critic
    assert not finish_gate.check_prior_gate(proyecto, "critic")[0]


def test_aceptacion_no_dispensa_otro_plano_del_critic(proyecto):
    _tope(proyecto)
    critic.save_gate(proyecto, False, _res(*[(i, 5 if i in (2, 4) else 8) for i in range(1, 7)]), [], "auto")
    R.aceptar_bajo_barra(proyecto, "stills", [4], "Acepto el plano por su valor narrativo")
    assert not finish_gate.check_prior_gate(proyecto, "critic")[0]


def test_cli_rehacer_aceptacion_y_motivo(proyecto, tmp_path):
    # Un proyecto de prueba: nunca se usa la carpeta shorts/ del repositorio.
    d = tmp_path / "shorts/demo"
    d.parent.mkdir()
    shutil.copytree(proyecto, d)
    _tope(d)

    def cli(*args):
        return subprocess.run([sys.executable, str(ROOT / "pipeline/studio.py"), "auditar", "demo", *args],
                              cwd=tmp_path, capture_output=True, encoding="utf-8", text=True)

    assert cli("--rehacer", "4").returncode == 1
    assert cli("--aceptar-bajo-barra", "4").returncode == 1
    assert cli("--motivo", "un motivo sin aceptación").returncode == 1
    aceptado = cli("--aceptar-bajo-barra", "4", "--motivo", "Acepto el plano por su valor narrativo")
    assert aceptado.returncode == 0, aceptado.stderr
    assert "ACEPTADO plano 4: 5" in aceptado.stdout
    assert "PASA CON 1 PLANO(S) BAJO LA BARRA, aceptados por ti" in aceptado.stdout
    _cambiar(d)
    assert cli("--gate").returncode == 1
    rehecho = cli("--rehacer", "4")
    assert rehecho.returncode == 0, rehecho.stderr
    v = tmp_path / "veredicto.json"
    v.write_text(json.dumps(veredicto()), encoding="utf-8")
    assert cli("--veredicto", str(v)).returncode == 0
    assert cli("--gate").returncode == 0
    ayuda = cli("--help").stdout
    assert "dueña del canal" in ayuda and "un agente nunca" in ayuda


@pytest.mark.parametrize("aceptar", [False, True])
@pytest.mark.parametrize("json_out", [False, True])
def test_finish_main_no_sella_o_declara_la_aceptacion(monkeypatch, capsys, aceptar, json_out):
    d = short_sintetico()  # sin frames: los controles de video se simulan abajo
    try:
        _tope(d)
        meta = {"formato": "low-poly", "titulo": "Prueba", "descripcion": "Prueba", "tags": ["prueba"], "cta": "Prueba"}
        (d / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
        scores = _res(*[(i, 5 if i == 4 else 8) for i in range(1, 7)])
        critic.save_gate(d, True, scores, [], "auto")  # el sello antiguo mentía
        if aceptar:
            R.aceptar_bajo_barra(d, "stills", [4], "Acepto el plano por su valor narrativo")
        (d / "prueba_final.mp4").write_bytes(b"video simulado")
        monkeypatch.setattr(finish_gate, "check_lint", lambda *_: (True, ""))
        monkeypatch.setattr(finish_gate, "gate_specs", lambda *_: [{"id": "critic"}])
        monkeypatch.setattr(finish_gate, "probe_video", lambda *_: {
            "streams": [{"codec_type": "video", "width": 1080, "height": 1920}, {"codec_type": "audio"}],
            "format": {"duration": 30}})
        target = finish_gate.loudness(finish_gate.project_format(d))["target"]
        monkeypatch.setattr(finish_gate, "measure_lufs", lambda *_: target)
        monkeypatch.setattr(finish_gate, "run_qa", lambda *_: (True, ""))
        for nombre in ("check_render", "check_caras", "check_negros", "check_subs_carteles"):
            monkeypatch.setattr(finish_gate, nombre, lambda *_: [])
        monkeypatch.setattr(sys, "argv", ["finish_gate.py", str(d), "--no-color"] + (["--json"] if json_out else []))
        with pytest.raises(SystemExit) as salida:
            finish_gate.main()
        assert salida.value.code == (0 if aceptar else 1)
        sello = json.loads((d / ".gates/finish.json").read_text(encoding="utf-8"))
        assert sello["passed"] is aceptar
        assert bool(sello["aceptados_bajo_barra"]) is aceptar
        texto = capsys.readouterr().out
        if json_out:
            assert json.loads(texto)["aceptados_bajo_barra"] == sello["aceptados_bajo_barra"]
        elif aceptar:
            assert "ACEPTADO plano 4" in texto
            assert "PASA CON 1 PLANO(S) BAJO LA BARRA, aceptados por ti" in texto
        else:
            assert "FALLA plano 4: 5 < 7" in texto
    finally:
        shutil.rmtree(d)


if __name__ == "__main__":
    unittest.main()
