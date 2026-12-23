"""W73: cuadros casi negros en el video final y subtítulos que esquivan carteles."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL / "pipeline"))

import finish_cartoon as fc  # noqa: E402
import finish_gate  # noqa: E402
import holgura_camara as hc  # noqa: E402
import subs_carteles  # noqa: E402

CLARO = (150.0, 0.0, 12.0)


def test_hueco_oscuro_con_detalle_entre_cuadros_claros_bloquea():
    hueco = (36.0, 0.8, 4.6)
    assert hc.tramos_negros([CLARO] * 10 + [hueco] * 8 + [CLARO] * 10, 30) == [(10, 17)]


def test_negro_liso_bloquea_aunque_dure_hasta_el_final():
    assert hc.tramos_negros([CLARO] * 5 + [(20.0, 1.0, 0.3)] * 90, 30) == [(5, 94)]


def test_escena_oscura_con_dibujo_no_bloquea():
    espacio = (15.0, 0.95, 5.5)
    noche = (73.0, 0.3, 4.0)
    assert hc.tramos_negros([CLARO] * 10 + [espacio] * 200, 30) == []
    assert hc.tramos_negros([noche] * 100, 30) == []
    assert hc.tramos_negros([CLARO] * 10 + [(30.0, 0.9, 4.0)] * 90 + [CLARO] * 10, 30) == []


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="sin ffmpeg")
def test_check_video_dice_plano_y_segundo(tmp_path):
    for i in range(1, 61):
        Image.new("RGB", (108, 192), (8, 8, 8) if 31 <= i <= 39 else (120, 180, 230)).save(tmp_path / f"f_{i:03d}.png")
    video = tmp_path / "v.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", "30", "-i", str(tmp_path / "f_%03d.png"),
                    "-pix_fmt", "yuv420p", str(video)], check=True)
    shots = [{"id": 8, "start_frame": 1, "end_frame": 30}, {"id": 9, "start_frame": 31, "end_frame": 60}]
    (tmp_path / "shots.json").write_text(json.dumps(shots), encoding="utf-8")
    errs = finish_gate.check_negros(tmp_path, video)
    assert len(errs) == 1 and "plano 9" in errs[0] and "segundo 1.00-1.30" in errs[0]


def _caja_sub(size, texto):
    x0, y0, x1, y1 = fc.subtitle_layer(size, texto).getbbox()
    return (x0 / size[0], y0 / size[1], x1 / size[0], y1 / size[1])


def test_sin_carteles_el_subtitulo_no_se_mueve():
    subs = [{"t0": 0.0, "t1": 1.0, "text": "Hola"}]
    assert fc.colocar((1080, 1920), subs, 30, {}) == ([0], [])


def test_el_subtitulo_se_aparta_del_cartel():
    size = (1080, 1920)
    cartel = [0.2, 0.66, 0.8, 0.74]
    dys, sin_sitio = fc.colocar(size, [{"t0": 0.0, "t1": 1.0, "text": "Días sin"}], 30, {10: [cartel]})
    assert dys[0] != 0 and not sin_sitio
    x0, y0, x1, y1 = _caja_sub(size, "Días sin")
    dy = dys[0] / size[1]
    assert y0 + dy > cartel[3] or y1 + dy < cartel[1]


def test_si_no_cabe_queda_anotado_y_el_gate_avisa(tmp_path):
    todo = [0.0, 0.0, 1.0, 1.0]
    dys, sin_sitio = fc.colocar((1080, 1920), [{"t0": 0.0, "t1": 1.0, "text": "Nada"}], 30, {5: [todo]})
    assert dys == [0] and sin_sitio[0]["text"] == "Nada"
    (tmp_path / "subs_pos.json").write_text(json.dumps({"carteles": True, "sin_sitio": sin_sitio}), encoding="utf-8")
    assert "Nada" in finish_gate.check_subs_carteles(tmp_path)[0]


def test_encode_mueve_el_texto_en_el_video_y_lo_anota(tmp_path):
    if not shutil.which("ffmpeg"):
        pytest.skip("sin ffmpeg")
    frames = tmp_path / "frames"
    frames.mkdir()
    base = Image.new("RGB", (1080, 1920), (90, 90, 90))
    ImageDraw.Draw(base).rectangle((200, 1280, 880, 1400), fill=(120, 30, 30))
    for i in range(1, 7):
        base.save(frames / f"frame_{i:04d}.png")
    (tmp_path / "carteles.json").write_text(json.dumps(
        {"planos": {"1": {"1": [[200 / 1080, 1280 / 1920, 880 / 1080, 1400 / 1920]]}}}), encoding="utf-8")
    wav = tmp_path / "a.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "anullsrc", "-t", "0.2", str(wav)], check=True)
    fc.encode(frames, wav, tmp_path / "v.mp4", 30, [{"word": "cartel", "start": 0.0, "end": 0.2}])
    pos = json.loads((tmp_path / "subs_pos.json").read_text(encoding="utf-8"))
    assert pos["carteles"] and pos["movidos"] and not pos["sin_sitio"]


def test_carteles_de_varias_cajas_se_suman(tmp_path):
    from cmds.recibir import _fundir_carteles
    a, b = tmp_path / "a.json", tmp_path / "b.json"
    a.write_text(json.dumps({"planos": {"1": {"1": []}, "2": {"9": []}}}), encoding="utf-8")
    b.write_text(json.dumps({"planos": {"2": {"10": []}}}), encoding="utf-8")
    _fundir_carteles(a, b)
    assert subs_carteles.cargar(a) == {1: [], 10: []}


def test_el_render_exporta_los_carteles_y_viajan_de_la_caja():
    assert "carteles.exportar" in (SKILL / "blender" / "build_shots.py").read_text(encoding="utf-8")
    assert "carteles.json" in (SKILL / "pipeline" / "cloud_box.sh").read_text(encoding="utf-8")


def test_recibir_acepta_carteles_en_el_tar_de_frames_y_las_partes_lo_llevan():
    from cmds.recibir import PERMITIDO
    assert "carteles.json" in PERMITIDO["frames"]
    assert "carteles.json" in (SKILL / "pipeline" / "partir_frames.py").read_text(encoding="utf-8")
