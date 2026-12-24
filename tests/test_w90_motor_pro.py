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


def test_todas_las_recetas_de_foley_suenan(monkeypatch):
    np = pytest.importorskip("numpy")
    monkeypatch.syspath_prepend(str(ROOT / "pipeline/toon"))
    foley = _cargar("pipeline/toon/foley.py")
    for nombre in foley.RECETAS:
        x = foley.hacer(nombre, 3)
        assert x.ndim == 1 and np.isfinite(x).all() and .3 < abs(x).max() <= 1.0, nombre
        assert np.array_equal(x, foley.hacer(nombre, 3)), f"{nombre} cambia con la misma semilla"


def test_el_resorte_baila_el_tono_y_se_apaga():
    np = pytest.importorskip("numpy")
    foley = _cargar("pipeline/toon/foley.py")
    x, n = foley.hacer("resorte", 1, f=165, seg=.75), 2400
    frec = np.fft.rfftfreq(1 << 15, 1 / foley.SR)
    m = (frec > 60) & (frec < 520)
    tono = [frec[m][abs(np.fft.rfft(x[i:i + n] * np.hanning(n), 1 << 15))[m].argmax()] for i in range(0, 6 * n, n)]
    assert max(tono) - min(tono) > 30                                       # un golpe seco no baila
    assert (x[-n:] ** 2).mean() < .01 * (x[:n] ** 2).mean()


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
        cartoon.render(studio, args, d, json.loads((d / "meta.json").read_text(encoding="utf-8")), cartoon.leer_planos(d / "planos.py"))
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
    (nube / "frames/render.json").write_text((corto.d / "frames/render.json").read_text(encoding="utf-8"), encoding="utf-8")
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


@pytest.mark.parametrize("gpu,salto", [([("0", 44.0)], False), ([], True)])
def test_clay_dibuja_todos_los_cuadros_con_nvidia_y_deja_las_hojas(corto, monkeypatch, gpu, salto):
    vistos, scripts = [], []
    monkeypatch.setattr(corto.cartoon, "tarjetas", lambda: gpu)
    def dibujar(d, planos, crudo, blender, muestras, escala, extra=(), partir=True):
        vistos.append((len(planos), tuple(extra), partir))
        for p in planos:
            (crudo / p["plano"]).mkdir(parents=True, exist_ok=True)
            (crudo / p["plano"] / "00000.png").write_bytes(b"x")
        return []
    monkeypatch.setattr(corto.cartoon, "dibujar", dibujar)
    monkeypatch.setattr(corto.studio, "run_script", lambda n, a, **k: scripts.append((n, a)) or 0)
    args = SimpleNamespace(slug="corto", shots="all", dry_run=False, medir=False, motivo=None, solo_ensamblar=False)
    planos = corto.cartoon.leer_planos(corto.d / "planos.py")
    assert corto.cartoon.clay(corto.studio, args, corto.d, {}, planos) is True
    assert vistos == [(2, ("--salto", "3") if salto else (), not salto)]
    assert [n for n, _ in scripts] == ["acabado_pro.py", "hojas_pro.py"] and "--planos" not in scripts[1][1]
    (corto.d / "clay/hojas").mkdir(parents=True)
    args.shots = "2"
    corto.cartoon.clay(corto.studio, args, corto.d, {}, planos)
    assert [n for n, _ in scripts[2:]] == ["acabado_pro.py", "hojas_pro.py"] and scripts[-1][1][-2:] == ["--planos", "02"]


def test_clay_de_unos_planos_en_una_caja_nueva_da_hojas_sin_montar(corto, monkeypatch, capsys):
    """Sin los demás planos no hay película que montar: antes se caía al buscar el primer cuadro del plano 01."""
    scripts = []
    def dibujar(d, planos, crudo, *a, **k):
        for p in planos:
            (crudo / p["plano"]).mkdir(parents=True, exist_ok=True)
            (crudo / p["plano"] / "00030.png").write_bytes(b"x")
        return []
    monkeypatch.setattr(corto.cartoon, "tarjetas", lambda: [("0", 44.0)])
    monkeypatch.setattr(corto.cartoon, "dibujar", dibujar)
    monkeypatch.setattr(corto.studio, "run_script", lambda n, a, **k: scripts.append((n, a)) or 0)
    args = SimpleNamespace(slug="corto", shots="2", dry_run=False, medir=False, motivo=None, solo_ensamblar=False)
    assert corto.cartoon.clay(corto.studio, args, corto.d, {}, corto.cartoon.leer_planos(corto.d / "planos.py")) is True
    assert [n for n, _ in scripts] == ["hojas_pro.py"] and "Sin clay.mp4" in capsys.readouterr().out


def test_stills_saca_aparte_el_cuadro_del_medio_si_la_foto_es_otro_momento(corto, monkeypatch, capsys):
    """El revisor del final puntúa el cuadro del medio: un plano con `foto` lo enseñaba por primera vez con la película ya pagada."""
    dibujados, revelados = [], []
    def dibujar(d, planos, crudo, blender, muestras, escala, extra=(), partir=True):
        dibujados.append((crudo.name, {p["plano"]: extra(p) for p in planos}))
        return []
    monkeypatch.setattr(corto.cartoon, "dibujar", dibujar)
    monkeypatch.setattr(corto.cartoon, "_revelar_fotos", lambda todos, cuales, crudo, destino, tam: revelados.append((destino, [p["plano"] for p in cuales])))
    planos = corto.cartoon.leer_planos(corto.d / "planos.py")
    planos[0]["foto"] = planos[0]["ini"] + .1
    planos[1].pop("foto", None)
    viejo = corto.d / "stills/medio/shot_02.png"
    viejo.parent.mkdir(parents=True)
    viejo.write_bytes(b"x")
    args = SimpleNamespace(slug="corto", shots="all", muestras=None)
    corto.cartoon.stills(corto.studio, args, corto.d, {}, planos)
    n = round(planos[0]["fin"] * 30) - round(planos[0]["ini"] * 30)
    assert dibujados == [("stills", {planos[0]["plano"]: ("--cuadros", "4"), planos[1]["plano"]: ("--momentos", "1")}),
                         ("medio", {planos[0]["plano"]: ("--cuadros", str((n + 1) // 2))})]
    assert revelados == [(corto.d / "stills", ["01", "02"]), (corto.d / "stills/medio", ["01"])]
    assert not viejo.exists() and "cuadro del medio" in capsys.readouterr().out


def _cuadros_de_prueba(carpeta, planos, paso=1, destello=None):
    """Cuadros grises lisos: {plano: (primer cuadro global, cuántos)}; `destello` = (plano, cuadro local) con una mancha blanca."""
    from PIL import Image
    (carpeta).mkdir(parents=True, exist_ok=True)
    (carpeta / "planos.json").write_text(json.dumps({p: {"g0": g0, "n": n, "clima": "dia"} for p, (g0, n) in planos.items()}), encoding="utf-8")
    for p, (g0, n) in planos.items():
        (carpeta / p).mkdir(exist_ok=True)
        for i in range(0, n, paso):
            im = Image.new("RGB", (54, 96), (90, 90, 90))
            if destello == (p, i + 1):
                im.paste((255, 255, 255), (9, 19, 36, 58))
            im.save(carpeta / p / f"{g0 + i:05d}.png")


def test_hojas_de_movimiento_cazan_el_cuadro_que_parpadea(tmp_path):
    hojas = _cargar("pipeline/hojas_pro.py")
    c, s = tmp_path / "pro", tmp_path / "hojas"
    _cuadros_de_prueba(c, {"01": (0, 12), "02": (12, 11), "03": (23, 8)}, destello=("02", 5))
    r = hojas.hojas(c, s)
    assert [(x["plano"], x["cuadro"]) for x in r] == [("02", 5)] and r == json.loads((s / "fogonazos.json").read_text(encoding="utf-8"))
    assert sorted(f.name for f in s.glob("*.jpg")) == ["corte_01_02.jpg", "corte_02_03.jpg", "mov_01.jpg", "mov_02.jpg", "mov_03.jpg"]
    # rehacer un plano no toca las hojas de los demás ni olvida sus sospechas
    for f in s.glob("*.jpg"):
        f.write_bytes(b"vieja")
    assert [x["plano"] for x in hojas.hojas(c, s, ["01"])] == ["02"]
    assert sorted(f.name for f in s.glob("*.jpg") if f.read_bytes() != b"vieja") == ["corte_01_02.jpg", "mov_01.jpg"]
    assert hojas.seguidos(c, s, "02", 4, 6).is_file()
    with pytest.raises(ValueError, match="no tiene cuadros"):
        hojas.seguidos(c, s, "02", 40, 50)


def test_hojas_de_planos_salteados_no_inventan_cortes(tmp_path):
    hojas = _cargar("pipeline/hojas_pro.py")
    c, s = tmp_path / "pro", tmp_path / "hojas"
    _cuadros_de_prueba(c, {"01": (0, 9), "02": (9, 9), "07": (60, 9)})
    hojas.hojas(c, s)
    assert sorted(f.name for f in s.glob("corte_*.jpg")) == ["corte_01_02.jpg"]


def test_hojas_con_uno_de_cada_tres_y_pantalla_partida(tmp_path):
    hojas = _cargar("pipeline/hojas_pro.py")
    c, s = tmp_path / "pro", tmp_path / "hojas"
    _cuadros_de_prueba(c, {"01": (0, 12), "a1": (12, 9), "a2": (12, 9), "04": (21, 9)}, paso=3, destello=("01", 4))
    assert [n for n, _ in hojas.cuadros(c)["a1"]] == [1, 4, 7]
    assert hojas.hojas(c, s) == []                              # con huecos no se puede decir que un cuadro parpadea
    assert sorted(f.name for f in s.glob("corte_*.jpg")) == ["corte_01_a1.jpg", "corte_01_a2.jpg", "corte_a2_04.jpg"]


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


def test_ruta_no_pierde_el_rumbo_en_los_puntos_intermedios():
    """Un cuadro que cae justo en un punto de la ruta conserva el giro (antes quedaba a 0° durante un cuadro)."""
    import math
    np = pytest.importorskip("numpy")
    arbol = ast.parse((PRO / "rodaje.py").read_text(encoding="utf-8"))
    coche = next(n for n in arbol.body if isinstance(n, ast.ClassDef) and n.name == "Coche")
    ruta = next(n for n in coche.body if isinstance(n, ast.FunctionDef) and n.name == "ruta")
    espacio = {"np": np, "math": math, "mundo": SimpleNamespace(alto_suelo=lambda x, y: 0.0)}
    exec(compile(ast.Module([ruta], []), "ruta", "exec"), espacio)
    coche = espacio["ruta"](SimpleNamespace(), [(8.0, 1.85, 40), (9.0, 1.85, 18), (9.5, 1.6, 6), (10.0, .4, -5), (11.0, -3, -20)])
    giros = [coche.f(k / 30)[3] % 360 for k in range(240, 331)]              # 9,0, 9,5 y 10,0 s son cuadros exactos
    saltos = [abs((b - a + 180) % 360 - 180) for a, b in zip(giros, giros[1:])]
    assert max(saltos) < 6, max(saltos)
    assert all(90 < g < 270 for g in giros)


def test_ruta_rechaza_segundos_repetidos():
    import math
    np = pytest.importorskip("numpy")
    arbol = ast.parse((PRO / "rodaje.py").read_text(encoding="utf-8"))
    coche = next(n for n in arbol.body if isinstance(n, ast.ClassDef) and n.name == "Coche")
    ruta = next(n for n in coche.body if isinstance(n, ast.FunctionDef) and n.name == "ruta")
    espacio = {"np": np, "math": math, "mundo": SimpleNamespace(alto_suelo=lambda x, y: 0.0)}
    exec(compile(ast.Module([ruta], []), "ruta", "exec"), espacio)
    for tiempos in ((1.0, 1.0, 2.0), (1.0, 3.0, 2.0)):
        with pytest.raises(ValueError, match="en aumento"):
            espacio["ruta"](SimpleNamespace(), [(s, 0., i) for i, s in enumerate(tiempos)])


def test_giros_con_clave_eligen_la_terna_cercana():
    """`make_compatible` solo quita vueltas enteras; la otra terna equivalente daba un barrido de cámara en un cuadro."""
    texto = (PRO / "rodaje.py").read_text(encoding="utf-8")
    assert "make_compatible" not in texto
    pone_clave = lambda n: isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "keyframe_insert"
    def con_clave(lazo):
        """Los canales que reciben clave dentro del lazo: escritos a mano o recorridos con `for o, k in (…)`."""
        canales = {n.args[0].value for n in ast.walk(lazo) if pone_clave(n) and isinstance(n.args[0], ast.Constant)}
        for n in ast.walk(lazo):
            if isinstance(n, ast.For) and n is not lazo and any(pone_clave(x) for x in ast.walk(n)):
                canales |= {c.value for c in ast.walk(n.iter) if isinstance(c, ast.Constant)}
        return canales
    lazos = [n for n in ast.walk(ast.parse(texto)) if isinstance(n, ast.For)
             and any("to_euler('XYZ', previa) if previa else" in ast.unparse(h) for h in n.body if isinstance(h, ast.Assign))]
    assert len(lazos) == 2                                   # la cámara y los coches
    for lazo in lazos:                                       # el giro elegido se queda con su clave en ese mismo cuadro
        assert {"location", "rotation_euler"} <= con_clave(lazo)


def test_efectos_nunca_usan_escala_cero():
    """Una escala 0 con desenfoque de movimiento barre toda la imagen durante un cuadro."""
    arbol = ast.parse((PRO / "efectos.py").read_text(encoding="utf-8"))
    ceros = [n.lineno for n in ast.walk(arbol) if isinstance(n, ast.Assign)
             and any(isinstance(o, ast.Attribute) and o.attr == "scale" for o in n.targets)
             for t in ast.walk(n.value) if isinstance(t, ast.Tuple) and t.elts
             and all(isinstance(e, ast.Constant) and e.value == 0 for e in t.elts)]
    assert not ceros, ceros
    # los trozos que encogen hasta desaparecer también tienen un mínimo
    encoge = [ast.unparse(n.value) for n in ast.walk(arbol) if isinstance(n, ast.Assign)
              and any(isinstance(o, ast.Attribute) and o.attr == "scale" for o in n.targets)]
    encoge = [e for e in encoge if "_suave(vida" in e or "_suave(dura" in e]
    assert len(encoge) == 3 and all("0.0001" in e for e in encoge), encoge


def _poner_de(nombre, **cierre):
    """La función `poner(f)` de un efecto, sin Blender: se saca del archivo y se le da su cierre a mano."""
    import math
    import random
    dentro = next(n for n in _funcion("efectos.py", nombre).body if isinstance(n, ast.FunctionDef) and n.name == "poner")
    espacio = {"math": math, "random": random, **cierre}
    exec(compile(ast.Module([_funcion("efectos.py", "_suave"), _funcion("efectos.py", "_ocultar"), dentro], []), nombre, "exec"), espacio)
    return espacio["poner"]


def test_gotas_y_salpicaduras_nacen_y_mueren_sin_escala_cero():
    """La gota medía 0 justo en el cuadro en que nace, y la salpicadura, al final de su vida."""
    np = pytest.importorskip("numpy")
    gota, abajo = SimpleNamespace(), np.array((0., 0., -1.))
    poner = _poner_de("gotas_cristal", piezas=[(gota, np.zeros(3), abajo, 0., .5, True)], ini=10, fin=200, tam=.014, escala=1.)
    for f in range(0, 220):
        poner(f)
        assert min(gota.scale) >= 1e-4, (f, gota.scale)
    aro, corona = SimpleNamespace(), SimpleNamespace()
    for s in (0., .49, .9999999):
        poner = _poner_de("salpicaduras", piezas=[(aro, corona, s)], ini=0, fin=60, vida=8, semilla=3, zona=(-1, 1, -1, 1), suelo=0., tam=.1)
        for f in range(-2, 64):
            poner(f)
            assert min(*aro.scale, *corona.scale) >= 1e-4, (f, aro.scale, corona.scale)


def _funcion(archivo, nombre, clase=None):
    """Una función del motor sin importar Blender: se lee del archivo y se ejecuta con piezas de mentira."""
    cuerpo = ast.parse((PRO / archivo).read_text(encoding="utf-8")).body
    if clase:
        cuerpo = next(n for n in cuerpo if isinstance(n, ast.ClassDef) and n.name == clase).body
    return next(n for n in cuerpo if isinstance(n, ast.FunctionDef) and n.name == nombre)


def test_la_tinta_se_calcula_con_la_camara_del_mismo_cuadro():
    """El contorno engorda con la distancia a la cámara: calculado después de dibujar, salía con el grosor del cuadro anterior."""
    pasos = []
    fg = SimpleNamespace(tinta_por_camara=lambda cam, g: pasos.append("tinta"), actualizar_todas=lambda g: pasos.append("dibuja"))
    espacio = {"fg": fg}
    exec(compile(ast.Module([_funcion("rodaje.py", "poner", "Toma")], []), "poner", "exec"), espacio)
    toma = SimpleNamespace(s=SimpleNamespace(frame_set=lambda c: pasos.append(c)), seg=lambda c: c / 30, mueve=lambda g: pasos.append("mueve"), cam=None)
    espacio["poner"](toma, 40)
    assert pasos == [40, "mueve", "tinta", "dibuja"]


def test_bocanada_nace_porosa_y_se_oculta_al_apagarse():
    """El polvo nunca es macizo (parecía plastilina) y lo que ya no se ve se oculta en vez de encoger a cero."""
    ocultas = []
    espacio = {"_ocultar": ocultas.append}
    exec(compile(ast.Module([_funcion("efectos.py", "_poner_bocanada")], []), "bocanada", "exec"), espacio)
    poner = espacio["_poner_bocanada"]
    nueva, vieja, apagada, minima = (SimpleNamespace() for _ in range(4))
    poner(nueva, (0, 0, 0), .5, 1.0, 0.0, .5, (0, 0, 0))
    poner(vieja, (0, 0, 0), .5, .3, 1.0, .5, (0, 0, 0))
    poner(apagada, (0, 0, 0), .5, 0.0, .5, .5, (0, 0, 0))
    poner(minima, (0, 0, 0), 0.0, 1.0, .5, .5, (0, 0, 0))
    assert 0 < nueva.color[1] < .5 < vieja.color[1]
    assert nueva.scale == (.5,) * 3 and ocultas == [apagada, minima]


def test_quien_llama_a_la_bocanada_da_la_erosion_de_cero_a_uno():
    """Con el rango viejo (-1 a 1) la bocanada recién nacida salía maciza."""
    arbol = ast.parse((PRO / "efectos.py").read_text(encoding="utf-8"))
    erosiones = [ast.unparse(n.args[4]) for n in ast.walk(arbol) if isinstance(n, ast.Call)
                 and isinstance(n.func, ast.Name) and n.func.id == "_poner_bocanada"]
    assert len(erosiones) == 4 and all(e.startswith("_suave(") for e in erosiones), erosiones


def _figuras():
    return ast.parse((PRO / "figuras.py").read_text(encoding="utf-8"))


def test_falda_y_vuelo_miran_hacia_afuera():
    """La falda baja anillo a anillo: si U×V no sigue ese avance, sus caras miran adentro y la tinta la tapa de negro."""
    np = pytest.importorskip("numpy")
    bloque = next(n for n in ast.walk(_figuras()) if isinstance(n, ast.If) and "falda" in ast.unparse(n.test) and "pon_anillos" in ast.unparse(n))
    puestos = []
    malla = SimpleNamespace(pon_anillos=lambda clave, C, U, V: puestos.append((clave, C, U, V)))
    ns = dict(np=np, math=__import__("math"), H0=np.array((0., 0., .9)), up=np.array((0., 0., 1.)), w=1., andar=None, an=1., tr=1.,
              d=dict(falda="#6A44A0"), self=SimpleNamespace(z=malla, h=malla, fase=0.))
    exec(compile(ast.Module(body=[bloque], type_ignores=[]), "figuras.py", "exec"), ns)
    assert sorted({c for c, *_ in puestos}) == ["falda", "vuelo"] and len(puestos) == 4
    for clave, C, U, V in puestos:
        assert (np.cross(U, V) @ (C[-1] - C[0]) > 0).all(), f"{clave}: caras al revés"


def test_gorra_cierra_en_la_coronilla():
    """El frente alto de la gorra se apaga hacia el centro: si no, acaba en pico y se ve el cielo por el agujero."""
    np = pytest.importorskip("numpy")
    gorra = next(n for n in _figuras().body if isinstance(n, ast.FunctionDef) and n.name == "_gorra")
    forma = next(n for n in gorra.body if isinstance(n, ast.FunctionDef) and n.name == "forma")
    ns = dict(np=np, math=__import__("math"), R=.17)
    exec(compile(ast.Module(body=[forma], type_ignores=[]), "figuras.py", "exec"), ns)
    P = np.array([ns["forma"](a, .001, 1.12) for a in np.linspace(0, 6.28, 24)])
    assert np.ptp(P, axis=0).max() < .002 * .17 + 1e-3 and np.ptp(P[:, 2]) < 1e-3
    perfil = [ns["forma"](0., float(np.cos(t)), .10 + 1.02 * float(np.sin(t)))[2] for t in np.linspace(0, np.pi / 2 - .001, 26)]
    assert max(perfil) - perfil[-1] < .01 * .17, "la gorra vuelve a subir más por delante que en la coronilla"


def test_el_final_de_la_mezcla_no_corta_en_seco():
    """Un ambiente que llega vivo al último cuadro se apaga en curva; el resto de la pista queda igual."""
    np = pytest.importorskip("numpy")
    arbol = ast.parse((ROOT / "pipeline/mezcla_pro.py").read_text(encoding="utf-8"))
    cierra = next(n for n in arbol.body if isinstance(n, ast.FunctionDef) and n.name == "cierra")
    seg = next(n.value.value for n in arbol.body if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "CIERRE_S")
    ns = dict(np=np, SR=48000)
    exec(compile(ast.Module(body=[cierra], type_ignores=[]), "mezcla_pro.py", "exec"), ns)
    x = np.sin(np.arange(2 * 48000) * .06)[None].repeat(2, 0) * .3
    y, c = ns["cierra"](x, seg), int(seg * 48000)
    rms = lambda s: 20 * np.log10(np.sqrt((s ** 2).mean()))
    assert rms(y[:, -4800:]) < rms(x[:, -4800:]) - 22 and np.array_equal(y[:, :-c], x[:, :-c])
    assert ns["cierra"](x, 0) is x and np.array_equal(x[:, -10:], np.sin(np.arange(2 * 48000) * .06)[None].repeat(2, 0)[:, -10:] * .3)
    assert abs(ns["cierra"](x, 1e308)[:, -1]).max() < 1e-9, "un cierre más largo que la pista vale como la pista entera"
    # en la mezcla de verdad se apagan las tres familias: música, efectos y ambientes
    cuerpo = next(n for n in arbol.body if isinstance(n, ast.FunctionDef) and n.name == "mezclar").body
    pone = lambda nombre: next(i for i, n in enumerate(cuerpo) if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == nombre)
    trozo = compile(ast.Module(cuerpo[pone("seg"):pone("todo") + 1], []), "mezclar", "exec")
    for plan, largo in (({}, seg), ({"cierre": None}, seg), ({"cierre": 1.0}, 1.0)):
        ns.update(plan=plan, CIERRE_S=seg, vz=np.zeros_like(x), mus=x, pistas=[("golpe", x)], camas=[("motor", x)])
        exec(trozo, ns)
        k = int(largo * 48000)
        for pista in (ns["mus"], ns["pistas"][0][1], ns["camas"][0][1]):
            assert abs(pista[:, -1]).max() < 1e-9 and np.array_equal(pista[:, :-k], x[:, :-k]) and not np.array_equal(pista[:, -k:], x[:, -k:])


def test_el_codo_cerrado_no_saca_puntos_de_tinta():
    """Con los brazos en jarras los anillos de dentro se cruzaban y la tinta asomaba como un punto negro en el codo."""
    np = pytest.importorskip("numpy")
    ns = dict(np=np, math=__import__("math"))
    exec(compile(ast.Module([_funcion("figuras.py", "_anillos_tubo"), _funcion("figuras.py", "codo", "_Malla")], []), "figuras.py", "exec"), ns)
    n, m = 20, 16
    a, t = np.linspace(0, 2 * np.pi, m, endpoint=False), np.linspace(0, np.pi, n)
    codo = np.stack((np.cos(t) * .03, 0 * t, np.sin(t) * .03), 1)              # la curva cierra a 3 cm y la manga mide 5
    recto = np.stack((0 * t, 0 * t, np.linspace(0, .5, n)), 1)

    def tubo(C):
        P, U, V = ns["_anillos_tubo"](C, np.full(n, .05))
        return (P[:, None] + np.cos(a)[None, :, None] * U[:, None] + np.sin(a)[None, :, None] * V[:, None]).reshape(-1, 3).astype(np.float32)

    def doblado(C):
        malla = SimpleNamespace(rango={"manga": (0, n, m)}, co=tubo(C)); ns["codo"](malla, "manga", C, .9)
        return malla.co

    pasa = lambda co: -(co.reshape(n, m, 3)[3:-3] * (codo / .03)[3:-3, None]).sum(-1).min()     # lo que se pasa del centro de la curva
    assert pasa(tubo(codo)) > .015 and pasa(doblado(codo)) < .001
    assert np.array_equal(tubo(recto), doblado(recto)), "un brazo estirado no se toca"


def test_la_melena_no_tapa_la_cara():
    """El peinado de la conductora es una esfera recortada por su borde: la cara queda libre y ningún punto se va al infinito."""
    np = pytest.importorskip("numpy")
    texto = (PRO / "figuras.py").read_text(encoding="utf-8")
    borde = next(n for n in ast.parse(texto).body if isinstance(n, ast.Assign) and n.targets[0].id == "MELENA")
    ns = dict(np=np, math=__import__("math"), functools=__import__("functools"), R=.25)
    exec(compile(ast.Module([borde, *(_funcion("figuras.py", f) for f in ("_anillos_tubo", "_tubo_estatico", "_melena_malla"))], []), "figuras.py", "exec"), ns)
    piezas = {nombre: (np.array(V), F) for nombre, V, F, _ in ns["_melena_malla"]()}
    assert list(piezas) == ["melena", "borde", "mechones"]
    for V, F in piezas.values():
        assert np.isfinite(V).all() and abs(V).max() < .25 * 1.4 and max(max(q) for q in F) < len(V) and min(len(q) for q in F) > 2
    x, y, z = (piezas["melena"][0] / .25).T
    asoma = np.sqrt(x ** 2 + y ** 2 + z ** 2) > 1.0
    assert not (asoma & (y < 0) & (abs(x) < .55) & (z < .05) & (z > -.7)).any(), "tapa los ojos o la boca"
    assert (asoma & (y > .5)).sum() > 500, "la nuca lleva pelo"


def test_cada_clima_tiene_su_sombra_de_dibujante():
    """`Toma.camara` pide la sombra del clima del plano: si falta un clima, el plano no se monta."""
    def dicc(archivo, nombre):
        arbol = ast.parse((PRO / archivo).read_text(encoding="utf-8"))
        return ast.literal_eval(next(n.value for n in arbol.body if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == nombre))
    sombra = dicc("figuras.py", "SOMBRA")
    assert set(sombra) == set(dicc("rodaje.py", "NIVEL"))
    assert all(len(v) == 2 and all(c.startswith("#") and len(c) == 7 for c in v) for v in sombra.values())
    assert "self._lado()" in ast.unparse(_funcion("rodaje.py", "camara", "Toma")), "la luz del plano no llega a las figuras"


def test_el_panorama_del_cielo_se_puede_comprimir():
    """Con lente larga solo se ve la bruma del horizonte: `luz(panorama=…)` lleva al cielo los grados y la altura que pide el plano."""
    llamadas = []
    espacio = {"escena": SimpleNamespace(cielo=lambda clima, **k: llamadas.append((clima, k)), sol=lambda *a: "sol")}
    exec(compile(ast.Module([_funcion("rodaje.py", "luz", "Toma")], []), "luz", "exec"), espacio)
    toma = SimpleNamespace(clima="dia", cam=None)
    espacio["luz"](toma, giro=188, panorama=(90., 20., .02)); espacio["luz"](toma)
    assert (toma.sol, toma.az) == ("sol", 225)
    pedido, normal = llamadas[0][1], llamadas[1][1]
    assert (pedido["ancho"], pedido["alto"], pedido["base"], pedido["giro"]) == (90., 20., .02, 188)
    cielo = _funcion("escena.py", "cielo")
    de_serie = dict(zip([a.arg for a in cielo.args.args][-len(cielo.args.defaults):], map(ast.literal_eval, cielo.args.defaults)))
    assert all(normal[k] == de_serie[k] for k in ("ancho", "alto", "base")), "sin pedir nada, el cielo es el de siempre"
    nodo = ast.unparse(cielo)
    assert "v.name = 'v'" in nodo and "math.radians(alto)" in nodo and "v.inputs[2].default_value = base" in nodo


def _con_metodos(archivo, clase, *nombres, **espacio):
    """Una clase de mentira con los métodos de verdad, sin Blender."""
    exec(compile(ast.Module([_funcion(archivo, n, clase) for n in nombres], []), clase, "exec"), espacio)
    return type(clase, (), {n: espacio[n] for n in nombres})


def test_la_sombra_sigue_al_sol_aunque_la_luz_vaya_despues_de_la_camara():
    """El lado de sombra se calculaba solo en `camara`: con `luz` después, las figuras quedaban iluminadas por el sol de serie."""
    import math
    lados = []
    Toma = _con_metodos("rodaje.py", "Toma", "luz", "_lado", math=math, fg=SimpleNamespace(lado=lambda x, clima: lados.append((round(x, 3), clima))),
                        escena=SimpleNamespace(cielo=lambda *a, **k: None, sol=lambda *a: None))
    t = Toma(); t.clima, t.cam, t.rumbo, t.az = "tarde", None, 0.0, 225
    t.luz(az=90)
    assert not lados, "sin cámara todavía no hay lado"
    t.cam = object(); t._lado(); t.luz(az=270)
    assert lados == [(.56, "tarde"), (-.56, "tarde")]


def test_la_banda_del_parabrisas_solo_se_va_cuando_la_chapa_se_hunde():
    """`choca` la borraba al montar el plano: faltaba antes del golpe, y también en un toque que no hunde nada."""
    import math
    np = pytest.importorskip("numpy")
    Coche = _con_metodos("rodaje.py", "Coche", "choca", np=np, math=math, ARBOL=(6.3, 2.), FPS=30, veh=SimpleNamespace(chocar=lambda *a: None))
    for hunde, esperado in ((False, [False, False, False]), (True, [False, True, False])):
        banda, cada = SimpleNamespace(hide_render=False), []
        c = Coche(); c.cenefa, c.v, c.r = banda, None, dict(frente=2.2, tronco_y=1.7)
        c.t = SimpleNamespace(cada=cada, c=lambda s: round(s * 30) + 1)
        c.choca(2.0, hunde=hunde)
        visto = []
        for s in (1.9, 2.1, 1.0):                             # también hacia atrás: el orden de los cuadros no importa
            for f in cada: f(s)
            visto.append(banda.hide_render)
        assert visto == esperado
    alta = ast.unparse(_funcion("rodaje.py", "__init__", "Coche"))
    assert "self.v.objetos.append(self.cenefa)" in alta and "self.v.partes['cenefa'] = self.cenefa" in alta, "`ocultar` la dejaba flotando"


def test_las_lineas_de_velocidad_esperan_fuera_aunque_se_abra_la_lente():
    """Apagadas esperan justo fuera del cuadro: con la lente a la mitad, el cuadro ve el doble y asomaban."""
    salida = []
    for lejos in (1., 2.):
        poner = _poner_de("lineas_velocidad", semilla=13, cantidad=14, mx=.2, my=.36, ini=10, fin=20, lejos=lejos, me=None, _mover=lambda me, v: salida.append(v))
        for f, activa in ((5, False), (15, True), (25, False)):
            poner(f)
            radios = [((x / .2) ** 2 + (y / .36) ** 2) ** .5 / lejos for x, y, _z in salida[-1]]
            assert (min(radios) * lejos < 1.01) if activa else min(radios) > 2 ** .5, (lejos, f, min(radios))
