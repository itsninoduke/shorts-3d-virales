"""W53: fallos del skill al hacer los FINALES (duración por perfil, python -I, LUFS único, nube→finish_gate, qa_thumb)."""
import ast
import io
import json
import os
import subprocess
import sys
import tarfile
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
PIPE = ROOT / "pipeline"
sys.path.insert(0, str(PIPE))
import finish_gate  # noqa: E402
import mix_audio  # noqa: E402
import qa_short  # noqa: E402
import registro  # noqa: E402
import sfx_plan  # noqa: E402

SIN_FISH = {k: v for k, v in os.environ.items() if not k.startswith("FISH_")}

PROBE = r"""
import importlib, runpy, sys
script, names = sys.argv[1], sys.argv[2:]
try:
    runpy.run_path(script, run_name="__probe__")
except SystemExit:
    pass
bad = []
for n in names:
    try:
        importlib.import_module(n)
    except ImportError as exc:
        bad.append(f"{n}: {exc}")
print("\n".join(bad))
sys.exit(1 if bad else 0)
"""


def _locales(dirpath: Path):
    return {p.stem for p in dirpath.glob("*.py")} | {p.name for p in dirpath.iterdir() if p.is_dir() and (p / "__init__.py").exists()}


def _imports_hermanos(path: Path):
    """Nombres de módulos hermanos que el script importa, en cualquier parte (también dentro de funciones)."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    locales = _locales(path.parent) - {path.stem}
    if path.parent != PIPE:
        locales |= set()
    nombres, relativo = set(), False
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            nombres |= {a.name.split(".")[0] for a in n.names}
        elif isinstance(n, ast.ImportFrom):
            if n.level:
                relativo = True
            elif n.module:
                nombres.add(n.module.split(".")[0])
    return sorted(nombres & locales), relativo, "__main__" in path.read_text(encoding="utf-8")


def scripts_lanzables():
    """Todo .py de pipeline/ (y subcarpetas con scripts) que studio.run_script o un gate pueden lanzar."""
    out = []
    for f in sorted(PIPE.glob("*.py")) + sorted((PIPE / "ia_video").glob("*.py")):
        if f.name == "__init__.py":
            continue
        hermanos, relativo, es_script = _imports_hermanos(f)
        if relativo or not es_script:
            continue  # biblioteca (import relativo) o módulo sin punto de entrada
        out.append((f, hermanos))
    return out


class ScriptsConPythonI(unittest.TestCase):
    def test_hay_scripts_que_probar(self):
        nombres = {f.name for f, _ in scripts_lanzables()}
        for esperado in ("mix_audio.py", "qa_short.py", "finish_gate.py", "fish_tts.py"):
            self.assertIn(esperado, nombres)

    def test_cada_script_importa_sus_hermanos_con_python_I(self):
        """Con `python -I` sys.path[0] no es la carpeta del script: cada script (y sus imports perezosos, p. ej.
        `import sfx_plan` dentro de main) tiene que resolverlos por sí mismo."""
        malos = []
        for f, hermanos in scripts_lanzables():
            r = subprocess.run(["nice", "-n", "10", sys.executable, "-I", "-c", PROBE, str(f), *hermanos],
                               cwd=tempfile.gettempdir(), capture_output=True, encoding="utf-8", text=True, timeout=120,
                               env=SIN_FISH, stdin=subprocess.DEVNULL)
            if r.returncode != 0:
                malos.append(f"{f.relative_to(PIPE)}: {(r.stdout + r.stderr).strip()[-300:]}")
        self.assertEqual(malos, [])


def correr_qa_short(carpeta, duracion, lufs, *argv, ancho=1080, alto=1920, meta=None):
    """Corre qa_short.main con ffprobe/ffmpeg simulados; devuelve (código de salida, JSON)."""
    carpeta = Path(carpeta)
    if meta is not None:
        (carpeta / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    video = carpeta / "x_final.mp4"
    video.touch()
    info = {"format": {"duration": str(duracion)}, "streams": [
        {"codec_type": "video", "width": ancho, "height": alto, "r_frame_rate": "30/1"}, {"codec_type": "audio"}]}
    salida = io.StringIO()
    with patch.object(sys, "argv", ["qa_short", str(video), "--json", *argv]), \
         patch.object(qa_short, "probe", return_value=info), \
         patch.object(qa_short, "measure_loudness", return_value=(lufs, -2.0)), \
         redirect_stdout(salida):
        with unittest.TestCase().assertRaises(SystemExit) as r:
            qa_short.main()
    texto = salida.getvalue()
    return r.exception.code, json.loads(texto[texto.index("{"):]) if "{" in texto else {}


class DuracionPorPerfil(unittest.TestCase):
    """El calco low-poly «largo» dura 57,5 s: la duración permitida sale del perfil, no de 20-45 fijo."""

    def test_perfil_largo_es_conocido_y_trae_su_duracion(self):
        largo = registro.get_format("low-poly", perfil="largo")
        self.assertEqual((largo["qa"]["duration_s"]["min"], largo["qa"]["duration_s"]["max"]), (45, 65))
        self.assertEqual(largo["qa"]["resolution"], [[1620, 2880]])

    def test_sin_perfil_57s_falla_por_duracion(self):
        with tempfile.TemporaryDirectory() as d:
            codigo, res = correr_qa_short(d, 57.5, -15.0, "--formato", "low-poly")
        self.assertEqual(codigo, 1)
        self.assertTrue(any("Duración 57.5" in e for e in res["errors"]), res["errors"])

    def test_perfil_largo_por_flag_acepta_57s(self):
        with tempfile.TemporaryDirectory() as d:
            codigo, res = correr_qa_short(d, 57.5, -15.0, "--formato", "low-poly", "--perfil", "largo", ancho=1620, alto=2880)
        self.assertEqual(codigo, 0, res)
        self.assertEqual(res["checks"]["duracion_s"], 57.5)

    def test_perfil_largo_por_meta_json(self):
        with tempfile.TemporaryDirectory() as d:
            codigo, res = correr_qa_short(d, 57.5, -15.0, meta={"formato": "low-poly", "perfil": "largo"}, ancho=1620, alto=2880)
        self.assertEqual(codigo, 0, res)

    def test_perfil_largo_en_el_master_x6(self):
        with tempfile.TemporaryDirectory() as d:
            codigo, res = correr_qa_short(d, 57.5, -15.0, "--perfil", "largo", ancho=1620, alto=2880)
        self.assertEqual(codigo, 0, res)

    def test_corto_es_el_perfil_base(self):
        self.assertEqual(registro.get_format("low-poly", perfil="corto"), registro.get_format("low-poly"))

    def test_perfil_desconocido_se_niega_con_la_lista(self):
        with tempfile.TemporaryDirectory() as d:
            codigo, _ = correr_qa_short(d, 30, -15.0, "--perfil", "gigante")
        self.assertIn("Perfil desconocido", str(codigo))
        self.assertIn("largo", str(codigo))

    def test_la_duracion_de_largo_sigue_acotada(self):
        with tempfile.TemporaryDirectory() as d:
            codigo, _ = correr_qa_short(d, 90.0, -15.0, "--perfil", "largo", ancho=1620, alto=2880)
        self.assertEqual(codigo, 1)

    def test_los_gates_de_qa_pasan_el_perfil(self):
        gates = registro.get_format("low-poly", perfil="largo")["gates"]["qa"]
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "meta.json").write_text(json.dumps({"formato": "low-poly", "perfil": "largo"}), encoding="utf-8")
            cmd = registro.gate_command(gates[0], d)
        self.assertIn("--perfil", cmd)
        self.assertEqual(cmd[cmd.index("--perfil") + 1], "largo")


CASOS = [("low-poly", None, None), ("low-poly", "psx", None), ("low-poly", None, "largo"), ("roblox", None, None),
         ("cartoon", None, None), ("3d-animado", None, None), ("3d-documental", None, None),
         ("informacional-corte", None, None), ("micro-historia-3d", None, None), ("micro-drama-cine", None, None)]


class LufsUnico(unittest.TestCase):
    """Mezcla y gates leen la diana del mismo sitio: `audio.target_lufs` del JSON del formato."""

    def test_mezcla_y_gates_comparten_numero_por_formato(self):
        for formato, estilo, perfil in CASOS:
            with self.subTest(formato=formato, estilo=estilo, perfil=perfil):
                prof = registro.get_format(formato, estilo=estilo, perfil=perfil)
                diana = registro.loudness(prof)
                mezcla = sfx_plan.perfil(formato, estilo=estilo, variante=perfil)["target_lufs"]
                self.assertEqual(diana["target"], float(mezcla))
                self.assertEqual(qa_short.targets(prof)["lufs"], diana)
                self.assertEqual(diana["target"], float(prof["audio"]["target_lufs"]))

    def test_no_hay_un_segundo_numero_en_qa(self):
        """qa.lufs solo lleva la tolerancia; la diana vive en audio.target_lufs."""
        for formato in registro.format_ids():
            for perfil in (None, *registro.get_format(formato).get("perfiles", {})):
                prof = registro.get_format(formato, perfil=perfil)
                self.assertNotIn("target", (prof["qa"].get("lufs") or {}), (formato, perfil))

    def test_low_poly_ya_no_discrepa_15_contra_10_4(self):
        base = registro.loudness(registro.get_format("low-poly"))
        self.assertEqual(base["target"], -15.0)
        self.assertEqual(registro.loudness(registro.get_format("low-poly", perfil="largo"))["target"], -15.0)
        self.assertEqual(registro.loudness(registro.get_format("cartoon"))["target"], -15.0)
        self.assertEqual(registro.loudness(registro.get_format("roblox"))["target"], -14.0)

    def test_qa_short_mide_contra_la_diana_del_formato(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(correr_qa_short(d, 30, -15.2, "--formato", "low-poly")[0], 0)
            codigo, res = correr_qa_short(d, 30, -10.4, "--formato", "low-poly")   # la diana vieja ya no vale
        self.assertEqual(codigo, 1)
        self.assertTrue(any("LUFS" in e for e in res["errors"]))
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(correr_qa_short(d, 50, -14.2, "--formato", "roblox")[0], 0)

    def test_config_json_ya_no_pisa_al_formato(self):
        with patch.dict(qa_short._CFG, {"target_lufs": -3.0}):
            self.assertEqual(qa_short.targets(registro.get_format("roblox"))["lufs"]["target"], -14.0)

    def test_mix_audio_usa_la_diana_del_perfil_y_su_tolerancia(self):
        import numpy as np, wave
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            wav = d / "voz.wav"
            t = np.arange(48000 * 3) / 48000
            pcm = (np.sin(2 * np.pi * 220 * t) * 0.2 * 32767).astype("<i2")
            with wave.open(str(wav), "wb") as w:
                w.setnchannels(1); w.setsampwidth(2); w.setframerate(48000); w.writeframes(pcm.tobytes())
            for formato, esperado in (("roblox", -14.0), ("low-poly", -15.0)):
                out = d / f"{formato}.wav"
                r = subprocess.run(["nice", "-n", "10", sys.executable, "-I", str(PIPE / "mix_audio.py"), str(wav), "--perfil", formato,
                                    "-o", str(out)], capture_output=True, encoding="utf-8", text=True, cwd=d, env=SIN_FISH)
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertAlmostEqual(mix_audio.measure_lufs(out), esperado, delta=0.5)

    def test_sfx_reglas_no_discrepa_del_json_de_formato(self):
        reglas = json.loads((ROOT / "recursos" / "sfx-reglas.json").read_text(encoding="utf-8"))["perfiles"]
        for formato, datos in reglas.items():
            if formato in registro.format_ids() and "target_lufs" in datos:
                self.assertEqual(float(datos["target_lufs"]), registro.loudness(registro.get_format(formato))["target"], formato)

    def test_cartoon_lee_sus_dianas_del_json(self):
        from pipeline.toon import sonido, voz
        audio = registro.get_format("cartoon")["audio"]
        self.assertEqual((sonido.MASTER_LUFS, sonido.MASTER_TP, sonido.VOZ_LUFS), (audio["target_lufs"], audio["tp_max_db"], audio["voz_lufs"]))
        self.assertEqual(voz.LUFS_VOZ, audio["voz_lufs"])

    def test_ia_video_lee_la_diana_del_json(self):
        from pipeline.ia_video import common
        for formato in common.FORMATS:
            diana = common.lufs_objetivo({"formato": formato})
            self.assertEqual(diana, {"target": -14.0, "tol": 1.0}, formato)

    def test_finish_gate_no_trae_diana_propia(self):
        self.assertFalse(hasattr(finish_gate, "LUFS"))


FIXTURES = Path(__file__).resolve().parent / "fixtures"


CON_FIXTURES = unittest.skipUnless((FIXTURES / "m03_final_1280.jpg").exists(), "material interno: no viaja en el zip")


class QaThumbViñeta(unittest.TestCase):
    """Miniatura de tres paneles: la viñeta y el grano partían el suelo en franjas de color y las zapatillas
    claras pasaban por «letras»: 4-5 bloques de texto donde hay 3 títulos."""

    def _check(self, nombre):
        import qa_thumb
        from PIL import Image
        with Image.open(FIXTURES / nombre) as im:
            return qa_thumb.check_image(im.convert("RGB"))

    @CON_FIXTURES
    def test_final_m03_pasa_y_cuenta_tres_titulos(self):
        r = self._check("m03_final_1280.jpg")
        self.assertEqual(r["status"], "PASA", r["reasons"])
        self.assertEqual(r["metrics"]["text_blocks"], 3)

    @CON_FIXTURES
    def test_viñeta_y_grano_no_cuentan_como_bloques(self):
        r = self._check("m03_vineta_grano_1280.jpg")
        self.assertEqual(r["status"], "PASA", r["reasons"])
        self.assertEqual(r["metrics"]["text_blocks"], 3)
        self.assertGreaterEqual(r["metrics"]["text_area"], .03)

    @CON_FIXTURES
    def test_postproceso_vineta_y_grano_sobre_el_final(self):
        import qa_thumb
        import thumbnail
        from PIL import Image
        with Image.open(FIXTURES / "m03_final_1280.jpg") as im:
            base = im.convert("RGB")
        post = thumbnail.postproceso(base, {"vineta": .35, "grano": 3})
        post.paste(base.crop((0, 0, base.width, 150)), (0, 0))   # las etiquetas se dibujan DESPUÉS del post
        r = qa_thumb.check_image(post)
        self.assertEqual(r["metrics"]["text_blocks"], 3, r["reasons"])

    def test_un_rotulo_blanco_sobre_color_sigue_contando(self):
        """El filtro de letras no tira los rótulos reales: blanco puro sobre una caja roja."""
        from PIL import Image, ImageDraw, ImageFont
        import thumb_vision
        im = Image.new("RGB", (1280, 720), (40, 60, 90))
        d = ImageDraw.Draw(im)
        d.rectangle((100, 80, 700, 200), fill=(214, 13, 15))
        try:
            fuente = ImageFont.truetype(str(ROOT / "recursos" / "fonts" / "Anton-400.ttf"), 90)
        except OSError:
            fuente = ImageFont.load_default()
        d.text((130, 90), "AHORRO", font=fuente, fill=(255, 255, 255))
        self.assertGreaterEqual(len(thumb_vision.text_regions(im)), 1)


STUDIO = PIPE / "studio.py"


def studio(cwd, *a):
    return subprocess.run([sys.executable, str(STUDIO), *a], cwd=cwd, capture_output=True, encoding="utf-8", text=True, env=SIN_FISH)


def hacer_tar(destino, miembros):
    """miembros: {ruta_en_el_tar: bytes}"""
    with tarfile.open(destino, "w") as tf:
        for nombre, datos in miembros.items():
            import io as _io
            info = tarfile.TarInfo(nombre)
            info.size = len(datos)
            info.mtime = time.time()
            tf.addfile(info, _io.BytesIO(datos))


def sello(ids, **extra):
    ahora = time.time()
    return json.dumps({"shots": {str(i): {"ts": "x", "epoch": ahora, "forzado": False, **extra} for i in ids}}).encode()


PNG = b"\x89PNG\r\n\x1a\n"


class NubeTerminaEnElMismoFinishGate(unittest.TestCase):
    """Un final renderizado en la caja entra por `recibir` y sale por finish_gate, con el mismo sello que en local."""

    def proyecto(self, d, ids=(1, 2, 3)):
        self.assertEqual(studio(d, "new", "tt", "low-poly").returncode, 0)
        corto = Path(d) / "shorts" / "tt"
        (corto / "shots.json").write_text(json.dumps([{"id": i} for i in ids]), encoding="utf-8")
        return corto

    def test_frames_con_sello_se_reciben_y_pasan_el_check_de_render(self):
        with tempfile.TemporaryDirectory() as d:
            corto = self.proyecto(d)
            hacer_tar(Path(d) / "tt_frames.tar", {"frames/0001.png": PNG, "frames/0002.png": PNG, "frames/0003.png": PNG,
                                                  "frames/render.json": sello([1, 2, 3]),
                                                  "tiempos_frames.json": b"{}"})
            r = studio(d, "recibir", "tt", "tt_frames.tar")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("sello de render: 3/3", r.stdout)
            self.assertEqual(len(list((corto / "frames").glob("*.png"))), 3)
            import finish_gate
            self.assertEqual(finish_gate.check_render(corto, None), [])   # el check de «Render vigente» de finish_gate
            marca = json.loads((corto / "frames" / "render.json").read_text(encoding="utf-8"))
            self.assertEqual(marca["shots"]["1"]["nube"]["tar"], "tt_frames.tar")

    def test_sin_sello_se_rechaza(self):
        with tempfile.TemporaryDirectory() as d:
            corto = self.proyecto(d)
            hacer_tar(Path(d) / "tt_frames.tar", {"frames/0001.png": PNG})
            r = studio(d, "recibir", "tt", "tt_frames.tar")
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("NO pasó por `studio.py render`", r.stdout + r.stderr)
            self.assertEqual(list((corto / "frames").glob("*.png")), [])

    def test_con_force_o_modo_rapido_se_rechaza(self):
        for extra, texto in (({"forzado": True}, "--force"), ({"modo": "rapido"}, "rápido")):
            with self.subTest(extra=extra), tempfile.TemporaryDirectory() as d:
                self.proyecto(d)
                datos = json.loads(sello([1, 2, 3]))
                datos["shots"]["2"].update(extra)
                hacer_tar(Path(d) / "tt_frames.tar", {"frames/0001.png": PNG, "frames/render.json": json.dumps(datos).encode()})
                r = studio(d, "recibir", "tt", "tt_frames.tar")
                self.assertNotEqual(r.returncode, 0)
                self.assertIn(texto, r.stdout + r.stderr)

    def test_rutas_peligrosas_y_archivos_ajenos_se_rechazan(self):
        with tempfile.TemporaryDirectory() as d:
            self.proyecto(d)
            for nombre in ("../fuera.txt", "/etc/pasa.txt", "skill/pipeline/config.json"):
                hacer_tar(Path(d) / "mal.tar", {"frames/render.json": sello([1, 2, 3]), nombre: b"x"})
                r = studio(d, "recibir", "tt", "mal.tar")
                self.assertNotEqual(r.returncode, 0, nombre)
            self.assertFalse((Path(d).parent / "fuera.txt").exists())

    def test_dos_cajas_se_fusionan_y_final_pide_los_que_faltan(self):
        with tempfile.TemporaryDirectory() as d:
            corto = self.proyecto(d)
            hacer_tar(Path(d) / "a.tar", {"frames/0001.png": PNG, "frames/render.json": sello([1])})
            hacer_tar(Path(d) / "b.tar", {"frames/0002.png": PNG, "frames/0003.png": PNG, "frames/render.json": sello([2, 3])})
            r1 = studio(d, "recibir", "tt", "a.tar")
            self.assertIn("1/3", r1.stdout)
            self.assertIn("faltan 2, 3", r1.stdout)
            r2 = studio(d, "recibir", "tt", "b.tar")
            self.assertIn("3/3", r2.stdout, r2.stdout + r2.stderr)
            self.assertEqual(sorted(json.loads((corto / "frames" / "render.json").read_text(encoding="utf-8"))["shots"]), ["1", "2", "3"])

    def test_final_encadenado_pide_audio_y_no_salta_pasos(self):
        with tempfile.TemporaryDirectory() as d:
            self.proyecto(d)
            hacer_tar(Path(d) / "a.tar", {"frames/0001.png": PNG, "frames/0002.png": PNG, "frames/0003.png": PNG,
                                          "frames/render.json": sello([1, 2, 3])})
            r = studio(d, "recibir", "tt", "a.tar", "--final")
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("mix.wav", r.stdout + r.stderr)

    def test_cloud_box_exige_sello_y_documenta_recibir(self):
        caja = (PIPE / "cloud_box.sh").read_text(encoding="utf-8")
        self.assertIn("SELLO_OK", caja)
        self.assertIn("exit 4", caja)
        self.assertIn("studio.py recibir", caja)
        self.assertEqual(subprocess.run(["bash", "-n", str(PIPE / "cloud_box.sh")]).returncode, 0)

    def test_docs_dicen_el_comando_exacto(self):
        nube = (ROOT / "formatos" / "render-nube.md").read_text(encoding="utf-8")
        skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        for texto in (nube, skill):
            self.assertIn("studio.py recibir <slug> <slug>_frames.tar --final", texto)
            self.assertIn("finish_gate", texto)
        self.assertIn("script propio de caja", skill)


def palabras(texto, inicio=0.0, paso=0.3, pausas=None):
    """words.json sintético SIN puntuación (como lo entrega whisper); `pausas` = {índice: hueco_extra_s}."""
    out, t = [], inicio
    for i, w in enumerate(texto.split()):
        t += (pausas or {}).get(i, 0)
        out.append({"word": w, "start": round(t, 3), "end": round(t + .25, 3)})
        t += paso
    return out


class SubtitulosNoCruzanFrases(unittest.TestCase):
    """El final de una frase y el principio de la otra no comparten subtítulo: «ajedrez mundial Nadie», «sal Échala»."""

    CASOS = [("Es la campeona de ajedrez mundial Nadie lo sabe", 3, "Es la campeona de ajedrez mundial. Nadie lo sabe."),
             ("Mide cuánta sal Échala toda junta hoy", 3, "Mide cuánta sal. Échala toda junta hoy.")]

    def textos(self, subs):
        return [s["text"] for s in subs]

    def test_pausa_de_whisper_separa_frases(self):
        import subs_es
        for texto, idx, _ in self.CASOS:
            inicio = texto.split().index("Nadie" if "Nadie" in texto else "Échala")
            w = palabras(texto, pausas={inicio: .5})
            ts = self.textos(subs_es.group_words(w, {"max_words": 4, "max_chars": 40}))
            self.assertFalse(any(("mundial Nadie" in t) or ("sal Échala" in t) for t in ts), ts)

    def test_el_guion_corta_aunque_whisper_no_traiga_puntuacion_ni_pausa(self):
        import subs_es
        for texto, _, guion in self.CASOS:
            ts = self.textos(subs_es.group_words(palabras(texto), {"max_words": 4, "max_chars": 40}, guion))
            self.assertFalse(any(("mundial Nadie" in t) or ("sal Échala" in t) for t in ts), ts)

    def test_punto_con_comillas_o_signo_de_cierre(self):
        import subs_es
        w = [{"word": "dijo", "start": 0, "end": .2}, {"word": "«no».", "start": .25, "end": .5},
             {"word": "Luego", "start": .55, "end": .8}, {"word": "se", "start": .85, "end": 1}]
        self.assertEqual(self.textos(subs_es.group_words(w, {"max_words": 4, "max_chars": 40})), ["dijo «no».", "Luego se"])

    def test_agrupar_comun_tambien_corta(self):
        import subtitulos
        w = palabras("de ajedrez mundial Nadie lo sabe", pausas={3: .5})
        g = subtitulos.agrupar(w, {"max_words": 4})
        self.assertEqual(self.textos(g)[0], "de ajedrez mundial")

    def test_perfiles_sin_pausas_agrupan_igual_que_antes(self):
        """Sin pausas largas ni fin de frase en medio, roblox/low-poly/cartoon dan los mismos grupos."""
        import subs_es, subtitulos, roblox_subs
        w = palabras("uno dos tres cuatro cinco seis siete ocho nueve diez once doce")
        self.assertEqual(self.textos(subs_es.group_words(w, {"max_words": 4, "max_chars": 60})),
                         ["uno dos tres cuatro", "cinco seis siete ocho", "nueve diez once doce"])
        self.assertEqual(self.textos(subtitulos.agrupar(w, subtitulos.perfil("cartoon")))[0], "uno dos")
        fr = roblox_subs.frases([dict(x) for x in w])
        self.assertEqual(fr[0]["texto"].split()[0], "uno")
        self.assertTrue(all(len(f["texto"].split()) <= 4 for f in fr))
        for formato in ("low-poly", "roblox", "cartoon", "3d-animado"):
            prof = subs_es.subs_profile(formato)
            subs = subs_es.group_words(w, prof)
            self.assertEqual(" ".join(self.textos(subs)), " ".join(x["word"] for x in w), formato)


class SilencioFinalDeLaVoz(unittest.TestCase):
    def test_voz_con_silencio_de_sobra_se_recorta_antes_de_la_cola(self):
        import numpy as np, wave
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            wav = d / "voz.wav"
            t = np.arange(48000 * 2) / 48000
            pcm = np.concatenate([(np.sin(2 * np.pi * 220 * t) * 0.3 * 32767), np.zeros(48000 * 3)]).astype("<i2")
            with wave.open(str(wav), "wb") as w:
                w.setnchannels(1); w.setsampwidth(2); w.setframerate(48000); w.writeframes(pcm.tobytes())
            self.assertAlmostEqual(mix_audio.silencio_final(wav), 3.0, delta=0.15)
            out = d / "mix.wav"
            r = subprocess.run([sys.executable, "-I", str(PIPE / "mix_audio.py"), str(wav), "--perfil", "roblox", "-o", str(out)],
                               capture_output=True, encoding="utf-8", text=True, cwd=d, env=SIN_FISH)
            self.assertEqual(r.returncode, 0, r.stderr)
            # 2 s de voz + 0,3 s de silencio conservado + 0,5 s de cola = 2,8 s (no 5,5 s)
            self.assertAlmostEqual(mix_audio.get_duration(out), 2.8, delta=0.2)
            cola = mix_audio.get_duration(out) - 2.0
            self.assertLessEqual(cola, 1.5)
            self.assertGreaterEqual(cola, 0.25)

    def test_voz_sin_silencio_sobrante_no_se_toca(self):
        import numpy as np, wave
        with tempfile.TemporaryDirectory() as d:
            wav = Path(d) / "voz.wav"
            t = np.arange(48000 * 2) / 48000
            pcm = np.concatenate([(np.sin(2 * np.pi * 220 * t) * 0.3 * 32767), np.zeros(int(48000 * .2))]).astype("<i2")
            with wave.open(str(wav), "wb") as w:
                w.setnchannels(1); w.setsampwidth(2); w.setframerate(48000); w.writeframes(pcm.tobytes())
            self.assertEqual(mix_audio.recortar_silencio_final(wav, Path(d) / "x.wav"), wav)


if __name__ == "__main__":
    unittest.main()
