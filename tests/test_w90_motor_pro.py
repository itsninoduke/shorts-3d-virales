"""W90: contratos del motor pro, sin Blender, descargas ni servicios externos."""
import ast
import hashlib
import io
import json
import os
import sys
import tarfile
import zipfile
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
PRO = ROOT / "blender/pro"
CACHE = Path("/workspace/cache")
ARCHIVOS_PRO = sorted(
    p for p in PRO.glob("*.py")
    if not p.name.startswith(("prueba_", "lug_pruebas"))
)


def _cargar(ruta):
    """Ejecuta el módulo real aislado, sin alterar sys.path ni dejar un bpy falso global."""
    archivo = ROOT / ruta
    modulo = ModuleType("_w90_" + archivo.stem)
    modulo.__file__ = str(archivo)
    exec(compile(archivo.read_text(encoding="utf-8"), str(archivo), "exec"), modulo.__dict__)
    return modulo


@pytest.mark.parametrize("archivo", ARCHIVOS_PRO, ids=lambda p: p.name)
def test_motor_no_usa_hash_de_python(archivo):
    arbol = ast.parse(archivo.read_text(encoding="utf-8"))
    nombres, modulos = {"hash"}, {"builtins", "__builtins__"}
    for n in ast.walk(arbol):
        if isinstance(n, ast.ImportFrom) and n.module == "builtins":
            nombres.update(a.asname or a.name for a in n.names if a.name == "hash")
        if isinstance(n, ast.Import):
            modulos.update(a.asname or a.name for a in n.names if a.name == "builtins")
    llamadas = []
    for n in ast.walk(arbol):
        if not isinstance(n, ast.Call):
            continue
        f = n.func
        if (isinstance(f, ast.Name) and f.id in nombres or
                isinstance(f, ast.Attribute) and f.attr == "hash" and
                isinstance(f.value, ast.Name) and f.value.id in modulos):
            llamadas.append(n.lineno)
    assert not llamadas, f"{archivo.relative_to(ROOT)}: hash() inestable en líneas {llamadas}"


@pytest.mark.parametrize("archivo", ARCHIVOS_PRO, ids=lambda p: p.name)
def test_motor_no_depende_del_workspace_w90(archivo):
    lineas = [i for i, s in enumerate(archivo.read_text(encoding="utf-8").splitlines(), 1)
              if "/workspace/w90" in s]
    assert not lineas, f"{archivo.relative_to(ROOT)}: ruta fija en líneas {lineas}"


@pytest.mark.parametrize("nombre,variable,local", [
    ("LIB", "CARTOON_PRO_LIB", "cartoon-pro"),
    ("CC0", "CARTOON_CC0", "cartoon-cc0"),
    ("FUENTES", "CARTOON_FUENTES", "fonts"),
])
@pytest.mark.parametrize("entorno,hay_cache,hay_local,esperado", [
    ("valido", True, True, "entorno"),
    ("ausente", True, True, "cache"),
    ("inexistente", True, True, "cache"),
    ("ausente", False, True, "local"),
    ("inexistente", False, True, "local"),
    ("ausente", False, False, "local"),
])
def test_rutas_priorizan_entorno_cache_y_recursos(
        monkeypatch, tmp_path, nombre, variable, local, entorno, hay_cache, hay_local, esperado):
    for var in ("CARTOON_PRO_LIB", "CARTOON_CC0", "CARTOON_FUENTES"):
        monkeypatch.delenv(var, raising=False)
    elegida = tmp_path / "preferida"
    if entorno != "ausente":
        monkeypatch.setenv(variable, str(elegida))
    recurso = ROOT / "recursos" / local

    def existe(p):
        # Caché virtual: no exige una máquina Linux ni inventa el nombre de su subcarpeta.
        return ((entorno == "valido" and p == elegida) or
                (hay_cache and p.is_relative_to(CACHE)) or
                (hay_local and p == recurso))

    with monkeypatch.context() as m:
        m.setattr(Path, "is_dir", existe)
        rutas = _cargar("blender/pro/rutas.py")
    resultado = getattr(rutas, nombre)
    if nombre == "FUENTES" and esperado == "cache":
        esperado = "local"                  # las fuentes viajan dentro del skill: no tienen caché
    if esperado == "cache":
        assert resultado != CACHE and resultado.is_relative_to(CACHE), (
            f"{nombre}: con caché disponible se eligió {resultado}"
        )
    else:
        assert resultado == (elegida if esperado == "entorno" else recurso)
    if nombre == "LIB":
        assert rutas.IMG == resultado / "img"


class _Cycles:
    def __init__(self, disponibles, soportados):
        self.disponibles = disponibles
        self.soportados = soportados
        self.intentos = []
        self.consultas = 0
        self.devices = []
        self._tipo = "NONE"

    @property
    def compute_device_type(self):
        return self._tipo

    @compute_device_type.setter
    def compute_device_type(self, tipo):
        self.intentos.append(tipo)
        if tipo != "NONE" and tipo not in self.soportados:
            raise TypeError("backend no incluido en este Blender")
        self._tipo = tipo

    def get_devices(self):
        self.consultas += 1
        self.devices = [SimpleNamespace(type=t, use=True) for t in ("CPU", *self.disponibles)]


def _elegir_gpu(preferencias):
    archivo = PRO / "escena.py"
    arbol = ast.parse(archivo.read_text(encoding="utf-8"))
    nodos = [n for n in arbol.body if
             isinstance(n, ast.FunctionDef) and n.name == "elegir_gpu" or
             isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "GPUS" for t in n.targets)]
    assert len(nodos) == 2
    bpy = ModuleType("bpy")
    bpy.context = SimpleNamespace(preferences=SimpleNamespace(
        addons={"cycles": SimpleNamespace(preferences=preferencias)}))
    espacio = {"bpy": bpy, "os": os}
    exec(compile(ast.Module(body=nodos, type_ignores=[]), str(archivo), "exec"), espacio)
    return espacio["elegir_gpu"]


@pytest.mark.parametrize("disponibles,soportados,entorno,pedida,esperada", [
    (("CUDA", "OPTIX"), ("OPTIX", "CUDA"), None, None, "OPTIX"),
    (("CUDA",), ("OPTIX", "CUDA"), None, None, "CUDA"),
    (("METAL",), ("METAL",), None, None, "METAL"),
    ((), ("OPTIX", "CUDA", "HIP", "METAL", "ONEAPI"), None, None, None),
    ((), (), None, None, None),
    (("OPTIX", "CUDA"), ("OPTIX", "CUDA"), "CUDA", None, "CUDA"),
    (("OPTIX", "METAL"), ("OPTIX", "METAL"), "METAL", None, "METAL"),
    (("OPTIX",), ("OPTIX", "CUDA"), "CUDA", None, None),
    (("OPTIX", "CUDA", "METAL"), ("OPTIX", "CUDA", "METAL"), "METAL", "CUDA", "CUDA"),
])
def test_elegir_gpu(monkeypatch, disponibles, soportados, entorno, pedida, esperada):
    monkeypatch.delenv("CARTOON_GPU", raising=False)
    if entorno is not None:
        monkeypatch.setenv("CARTOON_GPU", entorno)
    p = _Cycles(disponibles, soportados)
    assert _elegir_gpu(p)(pedida) == esperada
    assert p.compute_device_type == (esperada or "NONE")
    if esperada:
        assert p.consultas > 0
        assert all(d.use == (d.type == esperada) for d in p.devices)
    if pedida or entorno:
        assert p.intentos == [pedida or entorno] + ([] if esperada else ["NONE"])
    elif esperada == "OPTIX":
        assert p.intentos == ["OPTIX"]


@pytest.fixture
def cartoon():
    return _cargar("pipeline/cartoon_pro.py")


def test_leer_planos_acepta_literales_foto_y_no_ejecuta_codigo(cartoon, tmp_path):
    archivo = tmp_path / "planos.py"
    archivo.write_text('''raise RuntimeError("este guion no se debe ejecutar")
@plano("02", 1.25, 2.5, foto=1.75, lugar="taller", tipo="medio", que="Mira el coche")
def segundo(t):
    raise RuntimeError("no ejecutar el cuerpo")

@plano("01", 0, 1.25, foto=0.5, lugar="calle", tipo="general", que="Sale el coche",
       angulo=-15, continuidad={"props": ["coche"], "visible": True, "extra": None})
def primero(t):
    pass
''', encoding="utf-8")
    planos = cartoon.leer_planos(archivo)
    assert [p["plano"] for p in planos] == ["01", "02"]
    assert [(p["ini"], p["fin"], p["foto"]) for p in planos] == [(0.0, 1.25, 0.5), (1.25, 2.5, 1.75)]
    assert planos[0]["angulo"] == -15
    assert planos[0]["continuidad"] == {"props": ["coche"], "visible": True, "extra": None}
    assert planos[1]["lugar"] == "taller"
    assert "def primero" in planos[0]["fuente"]


@pytest.mark.parametrize("argumentos", [
    'str(1), 0, 2',
    '"01", 1 - 1, 2',
    '"01", 0, 1 + 1',
    '"01", 0, fin',
    '"01", 0, 2, foto=1 / 2',
    '"01", 0, 2, lugar="ca" + "lle"',
    '"01", 0, 2, **{"foto": 1 / 2}',
])
def test_leer_planos_rechaza_valores_calculados(cartoon, tmp_path, argumentos):
    archivo = tmp_path / "planos.py"
    archivo.write_text(f"fin = 2\n@plano({argumentos})\ndef p(t): pass\n", encoding="utf-8")
    with pytest.raises(ValueError, match="valores escritos a mano"):
        cartoon.leer_planos(archivo)


def test_planos_a_shots_empiezan_en_uno_y_redondean_a_30_fps(cartoon, tmp_path):
    archivo = tmp_path / "planos.py"
    limites = [0, 0.35, 0.75, 1.05, 1.11]
    archivo.write_text("\n".join(
        f'@plano("{i:02d}", {a}, {b})\ndef p{i}(t): pass'
        for i, (a, b) in enumerate(zip(limites, limites[1:]), 1)
    ), encoding="utf-8")
    planos = cartoon.leer_planos(archivo)
    shots = cartoon.a_shots(planos, [])
    assert shots[0]["start_frame"] == 1
    assert [s["end_frame"] for s in shots] == [10, 22, 32, 33]
    for p, s in zip(planos, shots):
        assert s["start_frame"] == round(p["ini"] * 30) + 1
        assert s["end_frame"] == round(p["fin"] * 30)
        assert s["n_frames"] == s["end_frame"] - s["start_frame"] + 1
    assert all(b["start_frame"] == a["end_frame"] + 1 for a, b in zip(shots, shots[1:]))


@pytest.mark.parametrize("formato", ["low-poly", "3d-documental"])
@pytest.mark.parametrize("fallo", [None, "tar", "copia"])
def test_cloud_pack_limpia_temporal_incluso_si_falla(monkeypatch, tmp_path, formato, fallo):
    cloud = _cargar("pipeline/cloud_pack.py")
    skill = tmp_path / "skill"
    (skill / "recursos").mkdir(parents=True)
    (skill / "blender").mkdir()
    (skill / "recursos/props_largo.json").write_text(
        json.dumps({"props": {"mesa": {"id": "mesa"}}}), encoding="utf-8")
    for nombre in ("escena_demo.py", "escenas_doc.py", "kit_doc.py"):
        (skill / "blender" / nombre).write_text("prop('mesa')\n", encoding="utf-8")
    cache = tmp_path / "cache"
    origen = cache / "mesa"
    origen.mkdir(parents=True)
    for nombre in ("uno.obj", "dos.obj"):
        (origen / nombre).write_bytes(b"v 0 0 0\n")
    short = tmp_path / "shorts/demo"
    short.mkdir(parents=True)
    (short / "meta.json").write_text(json.dumps({"formato": formato}), encoding="utf-8")
    temporal, salida = tmp_path / "copia_temporal", tmp_path / "demo.tar"
    creadas, copiadas = [], []

    def crear_temporal(**kwargs):
        temporal.mkdir()
        creadas.append(temporal)
        return str(temporal)

    monkeypatch.setattr(cloud, "SKILL", skill)
    monkeypatch.setattr(cloud, "polyhaven_dirs", lambda: [cache])
    monkeypatch.setattr(cloud, "tempfile", SimpleNamespace(mkdtemp=crear_temporal))
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["cloud_pack.py", "demo", "-o", str(salida)])
    if fallo == "copia":
        escribir = Path.write_bytes

        def falla_segunda_copia(p, datos):
            if p.is_relative_to(temporal):
                copiadas.append(p)
                if len(copiadas) == 2:
                    raise OSError("fallo de copia simulado")
            return escribir(p, datos)

        monkeypatch.setattr(Path, "write_bytes", falla_segunda_copia)
    elif fallo == "tar":
        agregar = tarfile.TarFile.add

        def falla_tar(t, nombre, arcname=None, recursive=True, **kwargs):
            agregar(t, nombre, arcname=arcname, recursive=recursive, **kwargs)
            if arcname == "polyhaven":
                raise OSError("fallo de tar simulado")

        monkeypatch.setattr(tarfile.TarFile, "add", falla_tar)
    if fallo:
        with pytest.raises(OSError, match=f"fallo de {fallo} simulado"):
            cloud.main()
    else:
        cloud.main()
        with tarfile.open(salida) as t:
            assert {"polyhaven/mesa/uno.obj", "polyhaven/mesa/dos.obj", "render_plan.json"} <= set(t.getnames())
    assert creadas == [temporal]
    if fallo == "copia":
        assert len(copiadas) == 2
    assert not temporal.exists(), f"{formato}: quedó la copia temporal tras {fallo or 'empaquetar'}"
    assert sorted(p.name for p in origen.iterdir()) == ["dos.obj", "uno.obj"]


@pytest.mark.skipif(not (ROOT / "setup/empaquetar_zip.py").exists(),
                    reason="herramienta interna: no viaja en el zip del alumno")
def test_zip_excluye_pruebas_pro_y_conserva_el_motor(monkeypatch, tmp_path):
    empaquetar = _cargar("setup/empaquetar_zip.py")
    raiz = tmp_path / "skill"
    motor = raiz / "blender/pro"
    motor.mkdir(parents=True)
    nombres = {p.name for p in PRO.glob("*.py")}
    excluidos = {n for n in nombres if n.startswith(("prueba_", "lug_pruebas"))}
    assert excluidos and nombres - excluidos
    for nombre in nombres:
        (motor / nombre).write_text("# módulo de prueba\n", encoding="utf-8")
    archivos = empaquetar.archivos
    monkeypatch.setattr(empaquetar, "archivos", lambda: archivos(raiz))
    # El contrato aquí es el contenido del zip; los gates visuales no requieren ejecutarse.
    monkeypatch.setattr(empaquetar, "comandos_gates", lambda args: [])
    salida = tmp_path / "motor.zip"
    empaquetar.main([str(salida)])
    with zipfile.ZipFile(salida) as z:
        assert set(z.namelist()) == {f"canal-faceless/blender/pro/{n}" for n in nombres - excluidos}


@pytest.fixture
def descargar(monkeypatch):
    # El script reconfigura stdout al importarse; no debe cambiar la captura de pytest.
    with monkeypatch.context() as m:
        m.setattr(sys, "stdout", io.StringIO())
        m.setattr(sys, "stderr", io.StringIO())
        modulo = _cargar("setup/descargar_cartoon_pro.py")

    def sin_red(*args, **kwargs):
        pytest.fail("la prueba debe usar exclusivamente el tar local")

    monkeypatch.setattr(modulo, "bajar", sin_red)
    return modulo


def _tar_local(tmp_path, miembros):
    archivo = tmp_path / "biblioteca.tar"
    with tarfile.open(archivo, "w") as t:
        for nombre, contenido in miembros.items():
            info = tarfile.TarInfo(nombre)
            info.size = len(contenido)
            t.addfile(info, io.BytesIO(contenido))
    ficha = {"version": "prueba-local", "sha256": hashlib.sha256(archivo.read_bytes()).hexdigest(),
             "archivos": ["img/cielo.jpg"], "bytes": archivo.stat().st_size}
    return archivo, ficha


@pytest.mark.parametrize("fallo", ["huella", "ruta"])
def test_instalar_rechaza_tar_incorrecto_y_conserva_biblioteca(descargar, tmp_path, fallo):
    miembros = {"img/cielo.jpg": b"imagen de prueba"}
    if fallo == "ruta":
        miembros["../fuera.txt"] = b"no extraer"
    archivo, ficha = _tar_local(tmp_path, miembros)
    if fallo == "huella":
        ficha["sha256"] = "0" * 64
    destino = tmp_path / "instalacion/biblioteca"
    destino.mkdir(parents=True)
    (destino / "anterior.txt").write_bytes(b"conservar")
    mensaje = "no coincide con su huella" if fallo == "huella" else "entrada que no se admite"
    with pytest.raises(ValueError, match=mensaje):
        descargar.instalar(destino, ficha, archivo=archivo)
    assert (destino / "anterior.txt").read_bytes() == b"conservar"
    assert list(destino.iterdir()) == [destino / "anterior.txt"]
    assert list(destino.parent.iterdir()) == [destino]
    assert not list(tmp_path.rglob("fuera.txt"))


def test_instalar_acepta_tar_correcto(descargar, tmp_path):
    archivo, ficha = _tar_local(tmp_path, {"img/cielo.jpg": b"imagen de prueba"})
    destino = tmp_path / "instalacion/biblioteca"
    descargar.instalar(destino, ficha, archivo=archivo)
    assert (destino / "img/cielo.jpg").read_bytes() == b"imagen de prueba"
    assert json.loads((destino / "version.json").read_text(encoding="utf-8")) == {
        "version": ficha["version"], "sha256": ficha["sha256"]}
    assert descargar.lista(destino, ficha)
    assert list(destino.parent.iterdir()) == [destino]


def _capas(dato, ruta="sonido_pro"):
    if isinstance(dato, dict):
        for k, valor in dato.items():
            if k == "capas":
                assert isinstance(valor, list) and valor, f"{ruta}.capas debe contener capas"
                for i, capa in enumerate(valor):
                    assert isinstance(capa, dict), f"{ruta}.capas[{i}] debe ser un objeto"
                    yield f"{ruta}.capas[{i}]", capa
            yield from _capas(valor, f"{ruta}.{k}")
    elif isinstance(dato, list):
        for i, valor in enumerate(dato):
            yield from _capas(valor, f"{ruta}[{i}]")


@pytest.fixture
def capas_radar():
    capas = list(_capas(json.loads((ROOT / "ejemplos/cartoon-pro-demo/sonido_pro.json").read_text(encoding="utf-8"))))
    assert capas, "radar debe tener capas de sonido"
    return capas


def test_radar_solo_nombra_recetas_existentes(capas_radar):
    arbol = ast.parse((ROOT / "pipeline/toon/foley.py").read_text(encoding="utf-8"))
    # hacer() admite tanto RECETAS como los generadores de sonido con parámetros.
    nombres = {n.name for n in arbol.body if isinstance(n, ast.FunctionDef)
               and n.args.args and n.args.args[0].arg == "rng"}
    recetas = next(n.value for n in arbol.body if isinstance(n, ast.Assign)
                   and any(isinstance(t, ast.Name) and t.id == "RECETAS" for t in n.targets))
    nombres.update(ast.literal_eval(k) for k in recetas.keys)
    errores = [(ruta, capa.get("s")) for ruta, capa in capas_radar if capa.get("s") not in nombres]
    assert not errores, f"Recetas de foley inexistentes: {errores}"


def test_radar_no_usa_archivos_de_audio(capas_radar):
    # k.f es una frecuencia del sintetizador; solo capa.f apunta a un archivo.
    errores = [ruta for ruta, capa in capas_radar if "f" in capa]
    assert not errores, f"Capas con archivos de audio: {errores}"


# ------------------------------------------------ nada viejo pasa por nuevo
GUION = '''import math
PASO = 2
def ayuda(x):
    return x * PASO
@plano("01", 0, 0.5, lugar="calle", tipo="general", que="Sale el coche")
def p1(t):
    ayuda(1)
@plano("02", 0.5, 1, lugar="calle", tipo="medio", que="Frena")
def p2(t):
    t.luz(1)
'''


@pytest.fixture
def corto(monkeypatch, tmp_path):
    """Short pro mínimo con el motor cambiado por uno que solo deja archivos: (carpeta, módulo, studio, args)."""
    sys.path.insert(0, str(ROOT / "pipeline"))
    import studio
    cartoon = _cargar("pipeline/cartoon_pro.py")
    d = tmp_path / "shorts" / "corto"
    d.mkdir(parents=True)
    (d / "planos.py").write_text(GUION, encoding="utf-8")
    (d / "meta.json").write_text(json.dumps({"formato": "cartoon", "perfil": "pro"}), encoding="utf-8")
    (d / "words.json").write_text("[]", encoding="utf-8")
    (d / "shots.json").write_text(json.dumps(cartoon.a_shots(cartoon.leer_planos(d / "planos.py"), [])), encoding="utf-8")
    for nombre in ("check_prereqs", "exigir_aprobacion", "mark_time"):
        monkeypatch.setattr(studio, nombre, lambda *a, **k: None)
    monkeypatch.setattr(studio, "gate_specs", lambda *a, **k: [])
    monkeypatch.setattr(cartoon, "_blender", lambda s: "blender")
    pedidos = []

    def dibujar(short, planos, salida, blender, muestras, escala, extra=(), partir=True, procesos=None, al_acabar=None):
        for p in planos:
            pedidos.append(p["plano"])
            (salida / p["plano"]).mkdir(parents=True, exist_ok=True)
            for g in range(round(p["ini"] * 30), round(p["fin"] * 30)):
                (salida / p["plano"] / f"{g:05d}.png").write_bytes(b"x")
            if al_acabar:
                al_acabar(p["plano"])
        return []

    monkeypatch.setattr(cartoon, "dibujar", dibujar)

    def render(**k):
        pedidos.clear()
        args = SimpleNamespace(**{"slug": "corto", "shots": "all", "force": False, "cuadros": "", "cambiados": False, "muestras": None, **k})
        cartoon.render(studio, args, d, json.loads((d / "meta.json").read_text()), cartoon.leer_planos(d / "planos.py"))
        return list(pedidos)

    return SimpleNamespace(d=d, cartoon=cartoon, studio=studio, render=render)


def _reescribir(corto, viejo, nuevo):
    s = (corto.d / "planos.py").read_text(encoding="utf-8")
    assert viejo in s
    (corto.d / "planos.py").write_text(s.replace(viejo, nuevo), encoding="utf-8")


@pytest.mark.parametrize("viejo,nuevo,cambian", [
    ("t.luz(1)", "t.luz(2)", ["02"]),
    ("return x * PASO", "return x + PASO", ["01"]),
    ("PASO = 2", "PASO: int = 3", ["01", "02"]),
    ("import math", "import math as m", ["01", "02"]),
    ("t.luz(1)", "t.luz(1)  # comentario", []),
])
def test_cambiados_solo_dibuja_lo_que_cambio(corto, viejo, nuevo, cambian):
    assert corto.render() == ["01", "02"]
    assert corto.render(cambiados=True) == []
    _reescribir(corto, viejo, nuevo)
    assert corto.render(cambiados=True) == cambian


def test_cambiados_redibuja_si_falta_un_cuadro_o_cambia_la_calidad(corto):
    corto.render()
    (corto.d / "frames/02/00020.png").unlink()
    assert corto.render(cambiados=True) == ["02"]
    assert corto.render(cambiados=True, muestras=128) == ["01", "02"]


def test_reparar_un_cuadro_exige_que_el_resto_del_plano_sea_actual(corto):
    corto.render()
    assert corto.render(cuadros="3") == ["01"]
    _reescribir(corto, "t.luz(1)", "t.luz(2)")
    with pytest.raises(SystemExit, match="--shots 2"):
        corto.render(cuadros="20")
    assert corto.render(cuadros="3") == ["01"]


def test_recibir_no_borra_planos_locales_sin_limpiar(corto, tmp_path):
    corto.render()
    nube = tmp_path / "nube"
    (nube / "frames").mkdir(parents=True)
    (nube / "frames/render.json").write_text((corto.d / "frames/render.json").read_text())
    (nube / "corto_final.mp4").write_bytes(b"v")
    tar = tmp_path / "c.tar"
    with tarfile.open(tar, "w") as t:
        for f in ("frames/render.json", "corto_final.mp4"):
            t.add(nube / f, arcname=f)
    args = SimpleNamespace(slug="corto", modo="frames", tar=str(tar), limpiar=False, final=False)
    with pytest.raises(SystemExit, match="--limpiar"):
        corto.cartoon.recibir(corto.studio, args, corto.d, {}, [])
    assert (corto.d / "frames/01/00000.png").is_file()
    args.limpiar = True
    corto.cartoon.recibir(corto.studio, args, corto.d, {}, [])
    assert not (corto.d / "frames/01").exists() and corto.studio.final_video(corto.d).is_file()


def test_clay_dry_run_no_borra_ni_dibuja(corto, capsys):
    viejo = corto.d / "clay/pro/01/00000.png"
    viejo.parent.mkdir(parents=True)
    viejo.write_bytes(b"x")
    args = SimpleNamespace(slug="corto", shots="all", dry_run=True, medir=False, motivo=None, solo_ensamblar=False)
    corto.cartoon.clay(corto.studio, args, corto.d, {}, corto.cartoon.leer_planos(corto.d / "planos.py"))
    assert viejo.is_file() and capsys.readouterr().out.count("render_pro.py") == 2


def test_final_mas_viejo_que_el_ultimo_render_no_pasa(corto):
    import finish_gate
    video = corto.d / "corto_final.mp4"
    video.write_bytes(b"v")
    os.utime(video, (1, 1))
    corto.render()
    assert any("más viejo" in e for e in finish_gate.check_render(corto.d, video))
    os.utime(video)
    assert not any("más viejo" in e for e in finish_gate.check_render(corto.d, video))


def test_montaje_admite_varias_pantallas_partidas_y_rellena_huecos(tmp_path):
    acabado = _cargar("pipeline/acabado_pro.py")
    planos = {"01": {"g0": 0, "n": 3, "clima": "dia"}, "02": {"g0": 6, "n": 3, "clima": "dia"}}
    for i, g0 in (("a1", 3), ("a2", 3), ("b1", 9), ("b2", 9)):
        planos[i] = {"g0": g0, "n": 3, "clima": "dia", "franja": [int(i[1]), 0, 0]}
    (tmp_path / "planos.json").write_text(json.dumps(planos), encoding="utf-8")
    for i, p in planos.items():
        (tmp_path / i).mkdir()
        (tmp_path / i / f"{p['g0']:05d}.png").write_bytes(b"x")         # borrador: solo el primer cuadro de cada tres
    lista, falta = acabado.guion(tmp_path)
    assert [x[1] for x in lista] == ["01"] * 3 + ["a1+a2"] * 3 + ["02"] * 3 + ["b1+b2"] * 3
    assert falta
    for _, _, ruta, _, base in acabado.rellenar(lista):
        for r in ([x[1] for x in ruta] if isinstance(ruta, list) else [ruta]) + ([base] if base else []):
            assert Path(r).is_file(), r


def test_revision_caduca_si_cambian_los_cuadros():
    sys.path[:0] = [str(ROOT / "pipeline"), str(ROOT / "tests")]
    import shutil
    import rondas
    from PIL import Image
    from test_rondas import short_sintetico, veredicto
    d = short_sintetico(frames=True)
    try:
        rondas.registrar(d, "review", veredicto("review"))
        assert rondas.gate(d, "review")[0]
        Image.new("RGB", (90, 160), "red").save(d / "frames/frame_0035.png")
        ok, lineas = rondas.gate(d, "review")
        assert not ok and "[4]" in lineas[0]
    finally:
        shutil.rmtree(d)


@pytest.mark.parametrize("falta", ["nor", "rough"])
def test_texturas_incompletas_se_vuelven_a_bajar(descargar, monkeypatch, tmp_path, falta):
    for t in descargar.TEXTURAS:
        (tmp_path / "texturas" / t).mkdir(parents=True)
        for mapa in ("diff", "nor", "rough"):
            (tmp_path / "texturas" / t / f"{t}_{mapa}.jpg").write_bytes(b"x")
    pedidos = []
    monkeypatch.setattr(descargar.subprocess, "run", lambda *a, **k: pedidos.append(a) or SimpleNamespace(returncode=0))
    descargar.texturas(tmp_path)
    assert not pedidos
    (tmp_path / "texturas" / descargar.TEXTURAS[0] / f"{descargar.TEXTURAS[0]}_{falta}.jpg").unlink()
    descargar.texturas(tmp_path)
    assert len(pedidos) == 1
