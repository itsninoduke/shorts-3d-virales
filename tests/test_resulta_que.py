"""Formato resulta-que: lint, voz (sin Fish), fichas, elecciones y composición. Sin red ni créditos."""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

SKILL = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(SKILL), str(SKILL / "pipeline")]
import registro  # noqa: E402
from pipeline.resulta_que import caza, elegir, guion as G, jurado, render, subida, voz  # noqa: E402

STUDIO = SKILL / "pipeline" / "studio.py"

CL = ["Resulta que Nintendo tuvo", "una empresa de taxis", "antes de vender un solo videojuego.", "Todo empezó en",
      "mil ochocientos ochenta y nueve,", "cuando Fusajiro Yamauchi", "se puso a fabricar cartas de flores", "en Kioto.",
      "Setenta años después", "puso a Mickey en sus barajas,", "pero su presidente", "quería mucho más.",
      "Así que montó sus taxis", "e incluso probó a vender arroz instantáneo,", "y nada de eso funcionó.",
      "Entonces vio a un empleado de mantenimiento", "jugando con un brazo extensible", "que él mismo había hecho.",
      "Lo mandó a fabricar,", "fue un exitazo,", "y ese mismo empleado,", "Gunpei Yokoi,", "inventó después la Game Boy."]


def guion_bueno():
    cl = [{"texto": t, "mostrar": "foto real"} for t in CL]
    for i in (2, 14, 19):
        cl[i]["meme"] = True
    g = {"texto": "[excited] " + " ".join(CL), "clausulas": cl,
         "mapa_cifras": [["mil ochocientos ochenta y nueve", "1889"]],
         "momentos": [{"momento": "x", "material": list("abcdefgh")}], "diana_s": 33,
         "titulos": ["Nintendo Tuvo Taxis Antes Que Mario"] * 3}
    g["diana_s"] = round(G.estimar_s(g["texto"]))
    return g


def test_formato_registrado():
    p = registro.get_format("resulta-que")
    assert p["resolution"] == [1440, 2560] and p["audio"]["target_lufs"] == -17
    assert p["qa"]["resolution"] == [[1440, 2560]]


def test_lint_pasa_y_falla():
    g = guion_bueno()
    assert G.revisar(g)[0] == []
    malo = json.loads(json.dumps(g))
    malo["texto"] = malo["texto"].replace("Resulta que Nintendo", "¿Sabías que Nintendo") + " Sígueme."
    malo["momentos"] = []
    fallos = " | ".join(G.revisar(malo)[0])
    for trozo in ("Resulta que", "CTA", "puerta de material", "cláusulas unidas"):
        assert trozo in fallos


def test_titulos():
    assert subida.titulos_validos(["Nintendo Tuvo Taxis Antes Que Mario"] * 3) == []
    assert len(subida.titulos_validos(["Corto", "x" * 41])) == 3


def test_alinear_reparte_lo_que_whisper_no_casa():
    tokens = "en mil ochocientos ochenta y nueve empezó".split()
    wh = [{"word": "en", "start": 0.0, "end": 0.2}, {"word": "1889", "start": 0.2, "end": 1.8},
          {"word": "empezó", "start": 1.8, "end": 2.2}]
    out = voz.alinear(tokens, wh, 2.3)
    assert [p["w"] for p in out] == tokens
    assert all(a["s"] < b["s"] for a, b in zip(out, out[1:])) and out[-1]["s"] == 1.8


def test_apretar_acorta_pausas_sin_tocar_palabras():
    sr = voz.SR
    tono = 0.5 * np.sin(2 * np.pi * 220 * np.arange(int(0.4 * sr)) / sr).astype(np.float32)
    mudo = np.zeros(int(0.8 * sr), np.float32)
    x = np.concatenate([mudo, tono, mudo, tono, mudo])
    palabras = [{"w": "hola.", "s": 0.8, "e": 1.2}, {"w": "adiós", "s": 2.0, "e": 2.4}]
    y, nuevas = voz.apretar(x, palabras)
    assert len(y) / sr < 1.5
    assert nuevas[0]["s"] < 0.05
    hueco = nuevas[1]["s"] - nuevas[0]["e"]
    assert 0.2 <= hueco <= 0.35


def _palabras(guion, paso=0.3):
    return [{"w": w, "s": round(i * paso, 3), "e": round(i * paso + 0.25, 3)}
            for i, w in enumerate(G.say(guion).split())]


def test_tarjetas_parte_las_largas_sin_romper_la_cifra():
    g = guion_bueno()
    pal = _palabras(g, 0.42)
    ts = voz.tarjetas(pal, g, pal[-1]["e"])
    assert ts[0]["t0"] == 0 and ts[-1]["t1"] == pytest.approx(pal[-1]["e"] + 0.25)
    assert all(a["t1"] == b["t0"] for a, b in zip(ts, ts[1:]))
    assert all(t["t1"] - t["t0"] >= 0.6 for t in ts) and len(ts) > len(CL)
    cifra = voz.tokens_protegidos(pal, g)
    assert cifra and not cifra & {t["i0"] for t in ts}


def test_unidades_junta_la_cifra_y_conserva_tildes():
    g = guion_bueno()
    textos = [u["texto"] for u in render.unidades(_palabras(g), g)]
    assert "1889" in textos and "AÑOS" in textos and "KIOTO" in textos and "OCHENTA" not in textos


def test_licencias():
    assert caza.licencia_de("CC BY-SA 4.0") == "cc-by-sa" and caza.licencia_de("CC0") == "cc0"
    assert caza.licencia_de("Public domain") == "pd" and caza.licencia_de("CC BY 2.0") == "cc-by"
    assert caza.licencia_de("CC BY-NC 2.0") is None and caza.licencia_de("Fair use") is None


def _proyecto(tmp_path, colores):
    base = tmp_path / "demo"
    base.mkdir()
    g = {"clausulas": [{"texto": "a b"} for _ in colores]}
    (base / "guion.json").write_text(json.dumps(g), encoding="utf-8")
    (base / "tarjetas.json").write_text(json.dumps(
        [{"n": i, "clausula": i, "t0": i - 1, "t1": i, "texto": "a b"} for i in range(1, len(colores) + 1)]), encoding="utf-8")
    lineas = []
    rng = np.random.default_rng(1)
    for i, c in enumerate(colores, 1):
        img = tmp_path / f"{i}.png"
        ruido = rng.integers(0, 40, (6, 8, 3))
        Image.fromarray(np.clip(np.array(c) + (ruido if max(c) > 30 else 0), 0, 255).astype(np.uint8)).resize(
            (800, 600), Image.NEAREST).save(img)
        caza.guardar(base, "h1", f"c{i}_a", str(img), datos={"licencia": "propio", "autor": "test", "clase": "foto",
                     "tema": f"tema {i}", "verificado": "test", "url_fuente": "propio", "url_licencia": "propio"})
        lineas.append(f"{i} h1/c{i}_a.png")
    (base / "elecciones.txt").write_text("\n".join(lineas), encoding="utf-8")
    return base


def test_guardar_exige_ficha(tmp_path):
    img = tmp_path / "x.png"
    Image.new("RGB", (800, 600), "white").save(img)
    with pytest.raises(ValueError, match="ficha incompleta"):
        caza.guardar(tmp_path, "h1", "c1_a", str(img), datos={"clase": "foto"})


def test_chequeo_bloquea_oscuras(tmp_path):
    base = _proyecto(tmp_path, [(200, 90, 60), (10, 10, 12)])
    fallos, _ = elegir.chequear(base)
    assert any("tarjeta 2: oscura" in f for f in fallos)
    assert not any("tarjeta 1:" in f for f in fallos)


def test_jurado_clasifica(tmp_path):
    for k, t in enumerate(("1 9 bien\n2 5 no se entiende\n3 7 ok", "1 8 bien\n2 6 flojo\n3 7 ok"), 1):
        (tmp_path / f"p{k}.txt").write_text(t, encoding="utf-8")
    r = jurado.notas(tmp_path, [tmp_path / "p1.txt", tmp_path / "p2.txt"])
    assert r["recazar"] == [2] and r["mirar"] == [3]


def test_marca_de_un_juez_obliga_a_cambiar(tmp_path):
    (tmp_path / "elecciones.txt").write_text("1 h1/a.png\n2 h1/b.png\n", encoding="utf-8")
    (tmp_path / "p1.txt").write_text("1 9 bien\n2 1 MARCA", encoding="utf-8")
    (tmp_path / "p2.txt").write_text("1 9 bien\n2 8 bien", encoding="utf-8")
    (tmp_path / "jurado").mkdir()
    r = jurado.notas(tmp_path, [tmp_path / "p1.txt", tmp_path / "p2.txt"])
    assert r["recazar"] == [2] and r["mirar"] == []
    assert jurado.marcas_sin_cambiar(tmp_path) == [2]
    (tmp_path / "elecciones.txt").write_text("1 h1/a.png\n2 h1/b.png foco=0,0,0.5,0.5\n", encoding="utf-8")
    assert jurado.marcas_sin_cambiar(tmp_path) == []


def test_tarjeta_va_centrada_con_el_borde_en_1280(tmp_path):
    img = tmp_path / "v.png"
    Image.new("RGB", (900, 900), (250, 120, 0)).save(img)
    t = render.Tarjeta(img, {"foco": None, "ss": 0}, {"tipo": "imagen"}, 1.0, tmp_path / "tmp")
    lienzo = Image.new("RGB", (1440, 2560), (0, 0, 0))
    t.pegar(lienzo, 0)
    assert (t.w, t.h) == (826, 826) and t.y + t.h == 1280 and t.x == 307
    assert lienzo.getpixel((720, 1279)) == (250, 120, 0)
    assert lienzo.getpixel((t.x, t.y)) != (250, 120, 0)          # esquina redondeada
    capa, x, y = render.capa_palabra("NINTENDO")
    assert abs(x + capa.width / 2 - 720) <= 1 and abs(y + capa.height / 2 - 1500) <= 1


def test_new_y_lint_por_studio(tmp_path):
    def studio(*a):
        return subprocess.run([sys.executable, str(STUDIO), *a], cwd=tmp_path, capture_output=True, encoding="utf-8", text=True)
    assert studio("new", "d", "resulta-que").returncode == 0
    d = tmp_path / "shorts/d"
    assert studio("lint", "d").returncode == 1
    (d / "guion.json").write_text(json.dumps(guion_bueno(), ensure_ascii=False), encoding="utf-8")
    r = studio("lint", "d")
    assert r.returncode == 0, r.stdout + r.stderr
    assert (d / "say.txt").read_text(encoding="utf-8").startswith("Resulta que")
    r = studio("voz", "d", "--en-seco")
    assert r.returncode == 0 and "no se llamó a Fish" in r.stdout
    r = studio("estimar", "d")
    assert r.returncode == 0 and '"creditos_imagen_video": 0' in r.stdout
    assert studio("cazar", "d").returncode == 0 and (d / "caza/h4.md").is_file()
    assert studio("render", "d").returncode != 0
