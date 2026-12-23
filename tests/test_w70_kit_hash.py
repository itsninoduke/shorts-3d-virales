"""W70: el sello del render guarda la huella del kit; un cambio del kit caduca el render."""
import json
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL / "pipeline"))
import finish_gate  # noqa: E402
import plan_hash  # noqa: E402
import studio  # noqa: E402


def _skill(tmp_path):
    root = tmp_path / "skill"
    for rel, texto in {
        "blender/build_shots.py": "import kit_lowpoly\nimport kit_toon\n",
        "blender/kit_lowpoly.py": "x = 1\n",
        "blender/kit_toon.py": "def f():\n    from toon import luz\n",
        "blender/sets_psx.py": "y = 1\n",
        "pipeline/toon/luz.py": "z = 1\n",
    }.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(texto, encoding="utf-8")
    return root


def _short(tmp_path, formato, escenas=""):
    d = tmp_path / formato
    (d / "frames").mkdir(parents=True)
    (d / "meta.json").write_text(json.dumps({"formato": formato}), encoding="utf-8")
    (d / "shots.json").write_text(json.dumps([{"id": 1}]), encoding="utf-8")
    if escenas:
        (d / "escenas.py").write_text(escenas, encoding="utf-8")
    return d


def test_kit_de_otro_formato_no_cambia_la_huella(tmp_path):
    root, low, toon = _skill(tmp_path), _short(tmp_path, "low-poly"), _short(tmp_path, "cartoon")
    antes_low, antes_toon = plan_hash.kit_hash(low, root), plan_hash.kit_hash(toon, root)
    (root / "pipeline/toon/luz.py").write_text("z = 2\n", encoding="utf-8")
    assert plan_hash.kit_hash(low, root) == antes_low
    assert plan_hash.kit_hash(toon, root) != antes_toon


def test_lo_que_importa_escenas_entra_y_crlf_no_cuenta(tmp_path):
    root, d = _skill(tmp_path), _short(tmp_path, "low-poly", "import sets_psx\n")
    antes = plan_hash.kit_hash(d, root)
    (root / "blender/kit_lowpoly.py").write_bytes(b"x = 1\r\n")
    assert plan_hash.kit_hash(d, root) == antes
    (root / "blender/sets_psx.py").write_text("y = 2\n", encoding="utf-8")
    assert plan_hash.kit_hash(d, root) != antes


def test_formatos_reales_incluyen_su_kit(tmp_path):
    for formato, kit in [("low-poly", "kit_lowpoly.py"), ("roblox", "kit_roblox.py"), ("cartoon", "kit_toon.py"),
                         ("3d-documental", "render_w23.py"), ("3d-animado", "kit_3danim.py"),
                         ("informacional-corte", "geom_rotulo.py")]:
        nombres = {f.name for f in plan_hash.archivos_kit(_short(tmp_path, formato))}
        assert {"build_shots.py", kit} <= nombres, formato
        assert "registro.py" not in nombres
        if formato != "cartoon":
            assert "kit_toon.py" not in nombres, formato


def _errores_kit(d):
    return [e for e in finish_gate.check_render(d, None) if "kit de Blender" in e]


def test_sello_nuevo_caduca_y_sello_viejo_no(tmp_path):
    d = _short(tmp_path, "low-poly")
    studio.write_render_stamp(d, "all", False)
    sello = d / "frames" / "render.json"
    data = json.loads(sello.read_text(encoding="utf-8"))
    assert data["shots"]["1"]["kit"] == plan_hash.kit_hash(d)
    assert not _errores_kit(d)
    data["shots"]["1"]["kit"] = "0" * 16
    sello.write_text(json.dumps(data), encoding="utf-8")
    assert _errores_kit(d)
    del data["shots"]["1"]["kit"]   # sello anterior a W70: se trata como antes
    sello.write_text(json.dumps(data), encoding="utf-8")
    assert not _errores_kit(d)
