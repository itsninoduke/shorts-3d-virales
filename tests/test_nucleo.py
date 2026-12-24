"""Contrato de extensión W01: archivos externos, CLI previa y gates declarativos."""
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace

from pipeline import registro, studio, lint_es, plan_check, finish_gate, qa_short

ROOT = Path(__file__).resolve().parents[1]


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")


class RegistryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=ROOT, prefix=".w01-test-")
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.formats = self.base / "formatos"
        self.formats.mkdir()

    def toy(self, **override):
        data = {"id": "juguete", "schema_version": 1, "extends": "low-poly", "fps": 12,
                "resolution": [320, 480], **override}
        write(self.formats / "juguete.json", data)
        return data

    def environment(self):
        return patch.dict(os.environ, {"FABRICA_FORMATOS_DIR": str(self.formats)})

    def test_current_formats_and_fps(self):
        formats = registro.load_formats()
        self.assertEqual(set(formats), {"low-poly", "roblox", "cartoon", "3d-documental", "miniatura",
                                       "3d-animado", "micro-historia-3d", "micro-drama-cine", "informacional-corte",
                                       "resulta-que", "roblox-premium"})
        for name, profile in formats.items():
            self.assertEqual(profile["fps"], 1 if name == "miniatura" else 30)
        self.assertEqual(formats["informacional-corte"]["status"], "ready")
        self.assertEqual(registro.get_format("low-poly", estilo="psx")["lint"]["wps"]["target"], 3.4)

    def test_toy_from_temporary_directory_without_core_edit(self):
        self.toy()
        profile = registro.get_format("juguete", directories=[self.formats])
        self.assertEqual(profile["fps"], 12)
        self.assertEqual(profile["resolution"], [320, 480])
        self.assertEqual(profile["lint"]["words"]["min"], 70)
        profile["lint"]["words"]["min"] = 1
        self.assertEqual(registro.get_format("juguete", directories=[self.formats])["lint"]["words"]["min"], 70)

    def test_lint_and_plan_use_external_bands(self):
        self.toy(lint={"words": {"min": 2, "max": 4}, "sentences": {"min": 1, "max": 2},
                       "wps": {"min": 1, "max": 5, "target": 3}},
                 plan={"count": {"min": 1, "max": 1}, "shot_duration": {"min": .5, "max": 1.5},
                       "align_words": False})
        project = self.base / "demo"
        write(project / "meta.json", {"formato": "juguete"})
        (project / "say.txt").write_text("Una breve frase.", encoding="utf-8")
        write(project / "shots.json", [{"id": 1, "start_s": 0, "end_s": 1, "description": "Prueba"}])
        with self.environment():
            self.assertFalse(lint_es.lint("Una breve frase.", formato="juguete")[0])
            self.assertFalse(plan_check.check_say(project))
            self.assertFalse(plan_check.check_shots(project, 1))
            self.assertFalse(plan_check.check_word_alignment(project))
            self.assertTrue(lint_es.lint("demasiadas palabras para este formato corto", formato="juguete")[0])

    def test_qa_uses_external_limits_and_fps(self):
        self.toy(qa={"duration_s": {"min": 1, "max": 3, "target": 2}, "resolution": [[320, 480]]})
        project = self.base / "demo"
        write(project / "meta.json", {"formato": "juguete"})
        video = project / "demo_final.mp4"
        video.touch()
        info = {"format": {"duration": "2"}, "streams": [
            {"codec_type": "video", "width": 320, "height": 480, "r_frame_rate": "12/1"},
            {"codec_type": "audio"}]}
        with self.environment(), patch.object(sys, "argv", ["qa_short", str(video), "--json"]), \
             patch.object(qa_short, "probe", return_value=info), \
             patch.object(qa_short, "measure_loudness", return_value=(-15.0, -2)), redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit) as result:
                qa_short.main()
            self.assertEqual(result.exception.code, 0)
            info["streams"][0]["r_frame_rate"] = "10/1"
            with self.assertRaises(SystemExit) as result:
                qa_short.main()
            self.assertEqual(result.exception.code, 1)

    def test_config_defaults_come_from_registry(self):
        self.toy()
        config = self.base / "config.json"
        write(config, {"format_registry": "formatos", "formats": {"juguete": {"fps": 7}}})
        with self.environment():
            self.assertEqual(registro.load_config(config, local=False)["formats"]["juguete"]["fps"], 12)
        self.assertEqual(registro.render_config("roblox", {"formats": {"roblox": {"fps": 11}}})["fps"], 11)

    def test_empty_styles_replace_inherited_styles_and_psx_survives_config(self):
        self.assertEqual(registro.get_format("roblox")["styles"], {})
        self.assertEqual(registro.get_format("roblox", estilo="psx")["subs"]["profile"], "roblox")
        config = studio.load_config()
        profile = registro.render_config("low-poly", config, estilo="psx")
        self.assertEqual(profile["samples"], 1)
        self.assertEqual(profile["subs"]["profile"], "psx")

    def test_documentary_requires_requested_resolution(self):
        write(self.base / "meta.json", {"formato": "3d-documental", "resolution": [2560, 1440]})
        allowed = finish_gate.expected_resolutions(self.base, registro.get_format("3d-documental"))
        self.assertEqual(allowed, [[2560, 1440]])

    def test_render_stamp_expires_when_added_render_gate_is_newer(self):
        self.toy(gates={"render": [{"id": "extra"}], "final": [{"id": "extra"}]})
        write(self.base / "meta.json", {"formato": "juguete"})
        write(self.base / "shots.json", [{"id": 1}])
        write(self.base / "frames/render.json", {"shots": {"1": {"epoch": 20, "forzado": False}}})
        write(self.base / ".gates/extra.json", {"passed": True})
        os.utime(self.base / ".gates/extra.json", (30, 30))
        with self.environment():
            self.assertTrue(finish_gate.check_render(self.base, None))

    def test_duplicate_unknown_and_circular_formats_fail(self):
        write(self.formats / "low-poly.json", {"id": "low-poly"})
        with self.assertRaisesRegex(ValueError, "duplicado"):
            registro.load_formats([self.formats])
        (self.formats / "low-poly.json").unlink()
        self.toy(extends="no-existe")
        with self.assertRaisesRegex(ValueError, "desconocido"):
            registro.load_formats([self.formats])
        self.toy(extends="juguete")
        with self.assertRaisesRegex(ValueError, "circular"):
            registro.load_formats([self.formats])

    def test_invalid_values_rejected(self):
        for value in (0, -1, True, "30", float("nan")):
            with self.subTest(fps=value):
                self.toy(fps=value)
                with self.assertRaisesRegex(ValueError, "fps"):
                    registro.load_formats([self.formats])
        self.toy(resolution=[320, 0])
        with self.assertRaisesRegex(ValueError, "resolution"):
            registro.load_formats([self.formats])

    def test_unknown_format_does_not_fall_back(self):
        with self.assertRaisesRegex(ValueError, "desconocido"):
            registro.get_format("errata")

    def test_added_gate_is_run_by_qa_and_finish(self):
        self.toy(gates={"qa": [{"id": "extra", "script": "plan_check.py", "args": ["{short}", "--json"]}]})
        project = self.base / "demo"
        write(project / "meta.json", {"formato": "juguete"})
        result = SimpleNamespace(returncode=1, stdout='{"passed": false, "errors": ["gate externo"]}', stderr="")
        with self.environment(), patch.object(finish_gate.subprocess, "run", return_value=result) as call:
            passed, reason = finish_gate.run_qa(project, project / "final.mp4")
            self.assertFalse(passed)
            self.assertIn("gate externo", reason)
            self.assertEqual(Path(call.call_args.args[0][2]).name, "plan_check.py")
        with self.environment(), patch.object(studio, "slug_dir", return_value=project), \
             patch.object(studio, "check_prereqs"), patch.object(studio, "mark_time"), \
             patch.object(studio, "run_script", return_value=1) as call:
            with self.assertRaises(SystemExit) as result:
                studio.cmd_qa(SimpleNamespace(slug="demo"))
            self.assertEqual(result.exception.code, 1)
            self.assertEqual(call.call_args.args[0], "plan_check.py")
            self.assertFalse((project / ".qa_pass").exists())

    def test_added_prior_gate_expires_with_its_declared_inputs(self):
        self.toy(gates={"final": [{"id": "extra", "inputs": ["plan.json"]}]})
        project = self.base / "demo"
        write(project / "meta.json", {"formato": "juguete"})
        write(project / "plan.json", [])
        write(project / ".gates/extra.json", {"passed": True})
        with self.environment():
            self.assertTrue(finish_gate.check_prior_gate(project, "extra")[0])
            self.assertTrue(studio.gate_passed(project, "extra"))
            when = (project / ".gates/extra.json").stat().st_mtime + 2
            os.utime(project / "plan.json", (when, when))
            self.assertFalse(finish_gate.check_prior_gate(project, "extra")[0])
            self.assertFalse(studio.gate_passed(project, "extra"))

    def test_gate_script_cannot_escape_pipeline(self):
        with self.assertRaisesRegex(ValueError, "fuera de pipeline"):
            registro.gate_command({"script": "../SKILL.md"}, self.base)

    def test_external_command_discovered_without_studio_edit(self):
        commands = self.base / "cmds"
        commands.mkdir()
        (commands / "saludo.py").write_text(
            'def register(sub, studio):\n'
            '    parser = sub.add_parser("saludo")\n'
            '    parser.set_defaults(handler=lambda args: print("extensión local"))\n', encoding="utf-8")
        with patch.dict(os.environ, {"FABRICA_COMANDOS_DIR": str(commands)}), redirect_stdout(io.StringIO()) as output:
            studio.main(["saludo"])
        self.assertEqual(output.getvalue().strip(), "extensión local")

    def test_new_step_outputs_and_prerequisites_come_from_json(self):
        self.toy(steps=["new", "paso"], step_files={"paso": ["salida.json"]}, prereqs={"qa": ["paso"]})
        write(self.base / "meta.json", {"formato": "juguete"})
        with self.environment(), patch.object(studio, "slug_dir", return_value=self.base):
            self.assertFalse(studio.step_done(self.base, "paso"))
            with self.assertRaisesRegex(SystemExit, "paso"):
                studio.check_prereqs("demo", "qa")
            write(self.base / "salida.json", {})
            self.assertTrue(studio.step_done(self.base, "paso"))
            studio.check_prereqs("demo", "qa")

    def test_scaffold_hook_creates_format_without_core_changes(self):
        self.toy(scaffold="fabrica_test_hook:create")
        def create(context, args, profile):
            directory = context.slug_dir(args.slug)
            write(directory / "meta.json", {"slug": args.slug, "formato": profile["id"], "propio": True})
            return directory
        with self.environment(), patch.dict(sys.modules, {"fabrica_test_hook": SimpleNamespace(create=create)}), \
             patch.object(studio, "shorts_dir", return_value=self.base):
            studio.cmd_new(SimpleNamespace(slug="hook", formato="juguete"))
        meta = json.loads((self.base / "hook/meta.json").read_text(encoding="utf-8"))
        self.assertTrue(meta["propio"])
        self.assertEqual(meta["aprobado"], {})

    def test_custom_adapter_is_not_classified_as_ia_video(self):
        self.toy(adapter="fabrica_test_hook:dispatch", steps=["new"])
        # El proceso nuevo importa studio después de descubrir el formato externo.
        with self.environment():
            result = subprocess.run([sys.executable, "-I", str(ROOT / "pipeline/studio.py"), "new", "demo", "juguete"],
                                    cwd=self.base, capture_output=True, encoding="utf-8", text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            result = subprocess.run([sys.executable, "-I", str(ROOT / "pipeline/studio.py"), "list"],
                                    cwd=self.base, capture_output=True, encoding="utf-8", text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("1/1", result.stdout)

    def test_legacy_commands_and_w34_options(self):
        parser = studio.build_parser()
        help_text = parser.format_help()
        old = ("character new prompts montar guion lint voz cortar planos shot_plan stills render estimar audio "
               "armar finish miniatura props qa-miniatura revisar qa final publicar status mark times list").split()
        for command in old + ["storyboard", "prueba", "aprobar", "lote"]:
            self.assertIn(command, help_text)
        for command in ("armar", "finish", "montar", "lote"):
            self.assertTrue(parser.parse_args([command, "demo", "--sin-aprobacion"]).sin_aprobacion)
        self.assertEqual(parser.parse_args(["estimar", "demo", "--precios", "tabla.json"]).precios, Path("tabla.json"))

    def test_w34_commands_reach_existing_adapter(self):
        project = self.base / "demo"
        write(project / "meta.json", {"formato": "micro-drama-cine"})
        from pipeline.ia_video import cli
        with patch.object(studio, "slug_dir", return_value=project), patch.object(cli, "dispatch", return_value=True) as call:
            for command in ("storyboard", "prueba", "aprobar", "lote", "montar", "armar", "estimar"):
                studio.main([command, "demo"])
                self.assertEqual(call.call_args.args[1].command, command)

    def test_absolute_skill_and_project_in_current_directory(self):
        self.toy()
        with self.environment():
            result = subprocess.run([sys.executable, "-I", str(ROOT / "pipeline/studio.py"), "new", "demo", "juguete"],
                                    cwd=self.base, capture_output=True, encoding="utf-8", text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        meta = json.loads((self.base / "shorts/demo/meta.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["formato"], "juguete")
        self.assertEqual(meta["schema_version"], 1)
        self.assertEqual(meta["aprobado"], {})
        self.assertEqual(meta["$schema"], "canal-faceless/pipeline/formatos/meta.schema.json")
        self.assertNotIn("file:", meta["$schema"])
        registro.validate_meta(meta)

    def test_ia_new_includes_schema_and_approval_block(self):
        with patch.object(studio, "shorts_dir", return_value=self.base), redirect_stdout(io.StringIO()):
            studio.cmd_new(SimpleNamespace(slug="ia", formato="micro-historia-3d"))
        meta = json.loads((self.base / "ia/meta.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["aprobado"], {})
        registro.validate_meta(meta)

    def test_legacy_meta_and_invalid_approval(self):
        self.assertEqual(registro.validate_meta({"formato": "roblox"}), {"formato": "roblox"})
        meta = registro.new_meta({"slug": "demo", "formato": "roblox"})
        meta["aprobado"] = True
        with self.assertRaisesRegex(ValueError, "aprobado"):
            registro.validate_meta(meta)

    def test_planned_format_is_not_scaffolded(self):
        planeado = dict(registro.get_format("informacional-corte"), status="planned")
        with patch.object(studio, "shorts_dir", return_value=self.base), \
                patch.object(studio, "get_format", return_value=planeado):
            with self.assertRaisesRegex(SystemExit, "pendiente"):
                studio.cmd_new(SimpleNamespace(slug="corte", formato="informacional-corte"))
        self.assertFalse((self.base / "corte").exists())

    def test_studio_passes_registered_fps_to_roblox_encoder(self):
        project = self.base / "demo"
        write(project / "meta.json", {"formato": "roblox"})
        with patch.object(studio, "slug_dir", return_value=project), \
             patch.object(studio, "check_prereqs"), patch.object(studio, "mark_time"), \
             patch.object(studio, "exigir_aprobacion"), \
             patch.object(studio, "run_script", return_value=0) as call:
            with self.assertRaises(SystemExit):
                studio.cmd_armar(SimpleNamespace(slug="demo"))
        args = call.call_args_list[0].args[1]
        self.assertEqual(args[args.index("--fps") + 1], "30")

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "Requiere ffmpeg y ffprobe")
    def test_roblox_technical_demo_ffprobe_is_30_over_1(self):
        """Demo sintética de ensamblado; no acredita render ni parecido visual."""
        from PIL import Image
        from pipeline import finish_roblox
        frames = self.base / "frames"
        frames.mkdir()
        first = frames / "frame_0001.png"
        Image.new("RGB", (1080, 1920), "#75bdeb").save(first)
        fps = registro.get_format("roblox")["fps"]
        for index in range(2, fps + 1):
            os.link(first, frames / f"frame_{index:04d}.png")
        audio = self.base / "mix.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                        "sine=frequency=440:duration=1", str(audio)], check=True, capture_output=True)
        video = self.base / "roblox_demo.mp4"
        finish_roblox.encode(frames, audio, video, fps=fps,
                             words=[{"word": "Prueba", "start": 0, "end": .9}])
        result = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                 "stream=r_frame_rate,width,height", "-of", "json", str(video)],
                                check=True, capture_output=True, encoding="utf-8", text=True)
        stream = json.loads(result.stdout)["streams"][0]
        self.assertEqual(stream["r_frame_rate"], "30/1")
        self.assertEqual((stream["width"], stream["height"]), (1080, 1920))


if __name__ == "__main__":
    unittest.main()
