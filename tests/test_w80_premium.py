"""Modo premium del low-poly (W80): registro, comandos, empaquetado, acabado, QA y ayudantes sin Blender."""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline"))
sys.path.insert(0, str(ROOT / "setup"))

import buscar_modelo
import cloud_pack
import descargar_premium
import finish_premium
import plan_hash
import qa_premium
import registro


def _short(tmp_path, premium=True, **extra):
    d = tmp_path / "shorts" / "x"
    d.mkdir(parents=True)
    meta = {"slug": "x", "formato": "low-poly", "estilo": "psx", **extra}
    if premium:
        meta["premium"] = True
    (d / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    return d


def test_premium_es_capa_opcional_sobre_psx(tmp_path):
    normal = registro.project_format(_short(tmp_path / "a", premium=False))
    premium = registro.project_format(_short(tmp_path / "b"))
    assert normal["resolution"] == [270, 480] and premium["resolution"] == [810, 1440]
    assert premium["final"]["resolution"] == premium["qa"]["resolution"][0] == [1620, 2880]
    assert premium["plan"] == normal["plan"] and premium["lint"] == normal["lint"]      # mismo guion y planos
    ids = [g["id"] for g in premium["gates"]["qa"]]
    assert "qa_premium" in ids and "qa_lowpoly_psx" not in ids
    assert premium["gates"]["render"] == normal["gates"]["render"]                      # no salta ninguna puerta


def test_new_premium_y_formato_equivocado(tmp_path):
    def new(*args):
        return subprocess.run([sys.executable, str(ROOT / "pipeline/studio.py"), "new", *args], cwd=tmp_path,
                              capture_output=True, encoding="utf-8", text=True)

    assert new("y", "low-poly", "--premium").returncode == 0
    meta = json.loads((tmp_path / "shorts/y/meta.json").read_text(encoding="utf-8"))
    assert meta["premium"] is True and meta["estilo"] == "psx"
    r = new("z", "cartoon", "--premium")   # roblox ya tiene su propio premium (W81)
    assert r.returncode != 0 and "low-poly" in r.stderr


def test_kit_premium_entra_en_la_huella_solo_si_es_premium(tmp_path):
    nombres = lambda d: {f.name for f in plan_hash.archivos_kit(d)}
    assert "kit_premium.py" in nombres(_short(tmp_path / "a"))
    assert "kit_premium.py" not in nombres(_short(tmp_path / "b", premium=False))


def test_nube_lleva_los_modelos_que_nombra_la_escena(tmp_path, monkeypatch):
    cache = tmp_path / "ph"
    (cache / "Sofa_01/textures").mkdir(parents=True)
    Image.new("RGB", (2048, 2048)).save(cache / "Sofa_01/textures/a.png")
    (cache / "Otro_01").mkdir()
    monkeypatch.setattr(cloud_pack, "polyhaven_dirs", lambda: [cache])
    d = _short(tmp_path)
    (d / "escenas.py").write_text('P.prop("Sofa_01")\nP.prop("Falta_02")\n', encoding="utf-8")
    tmp, ids, faltan = cloud_pack.props_premium(d)
    assert ids == ["Sofa_01"] and faltan == ["Falta_02"]
    assert Image.open(tmp / "Sofa_01/textures/a.png").size == (1024, 1024)


def test_organos_se_unen_con_indices_corridos_y_no_se_inventan(tmp_path):
    a = "v 0 0 0\nv 1 0 0\nv 0 1 0\nvn 0 0 1\nf 1//1 2//1 3//1\n"
    out = descargar_premium.unir_obj([a, a])
    assert "f 1//1 2//1 3//1" in out and "f 4//2 5//2 6//2" in out
    tabla = tmp_path / "t.txt"
    tabla.write_text("concept id\tname\telement file id\nFMA1\tx\tFJ1\nFMA1\tx\tFJ2\n", encoding="utf-8")
    assert descargar_premium.piezas(tabla, "FMA1") == ["FJ1", "FJ2"]
    assert descargar_premium.piezas(tabla, "FMA2") == []
    assert "CC BY 4.0" in descargar_premium.CREDITO


def test_buscador_solo_acepta_licencias_que_permiten_video(tmp_path, monkeypatch):
    assert buscar_modelo.licencia_ok("by") and buscar_modelo.licencia_ok("cc0")
    for mala in ("by-nc", "by-sa", "by-nd", "", None):
        assert not buscar_modelo.licencia_ok(mala)
    monkeypatch.setenv("MODELOS_CACHE", str(tmp_path))
    with pytest.raises(ValueError):
        buscar_modelo.bajar({"licencia": "by-nc", "uid": "u", "fuente": "objaverse"}, "x", 1, "alto")
    d = tmp_path / "s/assets/modelos/cerdo"
    d.mkdir(parents=True)
    (d / "licencia.json").write_text(json.dumps({"licencia": "CC-BY-4.0", "nombre": "Pig", "autor": "A", "url": "u"}), encoding="utf-8")
    assert "Pig" in buscar_modelo.creditos(tmp_path / "s")[0]


def _cuadro(nivel=80, size=(810, 1440), semilla=1):
    rng = np.random.default_rng(semilla)
    a = rng.normal(nivel, 30, (size[1], size[0], 3)) * np.array([1.2, 1.0, .75])
    return Image.fromarray(a.clip(0, 255).astype(np.uint8))


def test_color_por_plano_lleva_un_cuadro_oscuro_a_la_banda():
    img = _cuadro(45)
    out = finish_premium.acabar_cuadro(img, finish_premium.medir_grade(img))
    assert out.size == (810, 1440)
    y = np.asarray(out, np.float32) @ np.array([.2126, .7152, .0722]) / 255
    antes = np.asarray(img, np.float32) @ np.array([.2126, .7152, .0722]) / 255
    assert antes.mean() < y.mean() and .2 < y.mean() < .46


def test_subtitulos_blancos_al_79_y_rotulos(tmp_path):
    finish_premium.escribir_ass(tmp_path / "s.ass", [{"t0": 0, "t1": 1.5, "text": "hola {x}"}],
                                [{"t0": 1, "t1": 2, "style": "dato", "text": "68 AÑOS"}])
    t = (tmp_path / "s.ass").read_text(encoding="utf-8")
    assert "\\pos(810,2275)" in t and "hola (x)" in t and "68 AÑOS" in t


def test_qa_premium_rechaza_un_pixelado_x6_y_una_luz_fuera_de_banda():
    rng = np.random.default_rng(2)
    tono = np.linspace(2, 245, 2880)[:, None, None] * np.array([1.0, .85, .62])[None, None, :]
    a = np.repeat(tono, 1620, axis=1) + rng.normal(0, 14, (2880, 1620, 3))
    bueno = Image.fromarray(a.clip(0, 255).astype(np.uint8))
    assert not qa_premium.evaluar([qa_premium.medir(bueno)])[1]
    bloques = bueno.resize((270, 480), Image.NEAREST).resize((1620, 2880), Image.NEAREST)
    assert any("detalle_fino" in e for e in qa_premium.evaluar([qa_premium.medir(bloques)])[1])
    negro = Image.new("RGB", (1620, 2880))
    assert any("luma_media" in e for e in qa_premium.evaluar([qa_premium.medir(negro)])[1])


def test_organos_y_lamparas_documentados():
    doc = (ROOT / "formatos/low-poly.md").read_text(encoding="utf-8")
    for clave in ("## Premium", "--premium", "BodyParts3D", "kit_premium", "descargar_premium.py", "CC BY"):
        assert clave in doc
