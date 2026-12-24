#!/usr/bin/env python3
"""W09: exporta un short a CapCut (Mac 8.x, formato draft_info.json).

Salida en <short>/capcut/:
  media/        video_con_subs.mp4, video_sin_subs.mp4 (mudo, sin subtítulos), voz.wav, musica.wav, sfx/NN_nombre.wav
  draft/<«slug - sound layers»>/   borrador listo para copiar a la carpeta de proyectos de CapCut
  sfx_timeline.csv, capcut_manifest.json, LEEME.md (con el plan B por arrastre)

Pistas del borrador: 1 de video (mudo) + «Voz» + «Música» + «SFX» (los que se pisan van a otra pista).
Tiempos en microsegundos, alineados a la rejilla de cuadros del formato. Entrada de audio: mix_stems/ de
`audio --stems` (W06); si no existe se pide correrlo.
"""
import sys as _sys, pathlib as _pl; _sys.path.insert(0, str(_pl.Path(__file__).resolve().parent))  # hermanos importables aunque corra con python -I
import copy
import csv
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path

AQUI = Path(__file__).resolve().parent
SEED = AQUI.parent / "recursos" / "capcut_seed" / "draft_base.json"
CAPCUT_DRAFTS = Path(os.environ.get("CAPCUT_DRAFTS_DIR") or
                     Path.home() / "Movies/CapCut/User Data/Projects/com.lveditor.draft")
US = 1_000_000
PICO_SFX_DB = -3.0          # los wav sueltos se normalizan a este pico; el volumen del segmento compensa


def uid():
    return str(uuid.uuid4()).upper()


def _run(cmd, **kw):
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", **kw)
    if r.returncode:
        raise RuntimeError(f"{cmd[0]} falló: {r.stderr[-400:]}")
    return r.stdout


def sonda(path):
    j = json.loads(_run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height,r_frame_rate,channels",
                         "-show_entries", "format=duration", "-of", "json", str(path)]))
    v = next((s for s in j["streams"] if s["codec_type"] == "video"), None)
    num, den = (v["r_frame_rate"].split("/") + ["1"])[:2] if v else ("0", "1")
    return {"duracion": float(j["format"]["duration"]), "ancho": v and v["width"], "alto": v and v["height"],
            "fps": float(num) / float(den) if v else None, "tiene_audio": any(s["codec_type"] == "audio" for s in j["streams"])}


def pico_db(path):
    import re
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af", "volumedetect", "-f", "null", "-"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    m = re.search(r"max_volume:\s*(-?[\d.]+) dB", r.stderr)
    return float(m.group(1)) if m else 0.0


def normalizar(src, dst, pico=PICO_SFX_DB, t0=None, dur=None):
    """Copia a wav 24 bits con pico `pico` dBFS (opcional recorte). Devuelve la ganancia aplicada en dB:
    el segmento de CapCut usa el inverso para conservar el nivel de la mezcla."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    corte = (["-ss", f"{t0:.3f}", "-t", f"{dur:.3f}"] if t0 is not None else [])
    tmp = dst.with_suffix(".tmp.wav")
    _run(["ffmpeg", "-y", "-loglevel", "error", *corte, "-i", str(src), "-c:a", "pcm_f32le", str(tmp)])
    p = pico_db(tmp)
    g = pico - p if p > -80 else 0.0
    _run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(tmp), "-af", f"volume={g:.2f}dB", "-ar", "48000",
          "-c:a", "pcm_s24le", str(dst)])
    tmp.unlink()
    return g


def cuadro(t, fps):
    return round(round(t * fps) / fps * US)


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()[:16]


# ---- borrador ----------------------------------------------------------------------------------------
def _seed():
    return json.loads(SEED.read_text(encoding="utf-8"))


def _extras(seed, mats, ids=("speeds", "placeholder_infos", "sound_channel_mappings", "vocal_separations")):
    refs = []
    for k in ids:
        m = copy.deepcopy(seed["plantillas"]["extras"][k])
        m["id"] = uid()
        mats[k].append(m)
        refs.append(m["id"])
    return refs


def asignar_pistas(clips, umbral_us=2000):
    """clips = [(inicio, fin, ...)]. Reparte en pistas sin solape (2 ms de umbral). Devuelve lista de pistas."""
    pistas = []
    for c in sorted(clips, key=lambda c: c[0]):
        for p in pistas:
            if c[0] >= p[-1][1] - umbral_us:
                p.append(c)
                break
        else:
            pistas.append([c])
    return pistas


def construir_borrador(info, nombre, destino):
    """info: dict con video{path,duracion_us,ancho,alto,fps}, voz{path,dur_us,vol}, musica{...}, sfx[{path,t_us,dur_us,vol,etiqueta}]."""
    seed = _seed()
    d = copy.deepcopy(seed["draft"])
    tp = seed["plantillas"]
    mats = d["materials"]
    v = info["video"]
    dur_total = v["duracion_us"]
    d.update(id=uid(), name=nombre, duration=dur_total, fps=float(v["fps"]),
             create_time=int(time.time()), update_time=int(time.time()))
    d["canvas_config"] = {"ratio": "original", "width": v["ancho"], "height": v["alto"], "background": None}
    tracks = []

    # video mudo
    vm = copy.deepcopy(tp["video_material"])
    vm.update(id=uid(), path=str(v["path"]), material_name=Path(v["path"]).name, duration=dur_total,
              width=v["ancho"], height=v["alto"], has_audio=False)
    mats["videos"].append(vm)
    vs = copy.deepcopy(tp["video_segment"])
    vs.update(id=uid(), material_id=vm["id"], volume=0.0, last_nonzero_volume=1.0,
              source_timerange={"start": 0, "duration": dur_total}, target_timerange={"start": 0, "duration": dur_total},
              render_index=0, track_render_index=0)
    vs["clip"]["transform"] = {"x": 0.0, "y": 0.0}
    vs["clip"]["scale"] = {"x": 1.0, "y": 1.0}
    mats["canvases"].append({**copy.deepcopy(tp["extras"]["canvases"]), "id": uid()})
    mats["material_colors"].append({**copy.deepcopy(tp["extras"]["material_colors"]), "id": uid()})
    vs["extra_material_refs"] = [mats["canvases"][-1]["id"], mats["material_colors"][-1]["id"],
                                 *_extras(seed, mats)]
    vt = {**copy.deepcopy(tp["video_track"]), "id": uid(), "type": "video", "name": "", "segments": [vs]}
    tracks.append(vt)

    def pista_audio(nombre_pista, items):
        for i, fila in enumerate(asignar_pistas(items)):
            segs = []
            for ini, fin, a in fila:
                am = {"app_id": 0, "category_id": "", "category_name": "local", "check_flag": 1,
                      "copyright_limit_type": "none", "duration": a["dur_us"], "effect_id": "", "formula_id": "",
                      "id": uid(), "intensifies_path": "", "is_ai_clone_tone": False, "is_text_edit_overdub": False,
                      "is_ugc": False, "local_material_id": uid(), "music_id": uid(),
                      "name": a["etiqueta"], "path": str(a["path"]), "source_platform": 0, "team_id": "", "text_id": "",
                      "tone_category_id": "", "tone_category_name": "", "tone_effect_id": "", "tone_effect_name": "",
                      "tone_speaker": "", "tone_type": "", "type": "extract_music", "video_id": "", "wave_points": []}
                mats["audios"].append(am)
                s = copy.deepcopy(tp["video_segment"])
                for k in ("clip", "uniform_scale", "hdr_settings", "enable_lut", "enable_hsl", "enable_color_curves",
                          "enable_hsl_curves", "enable_color_wheels", "enable_video_mask", "enable_mask_stroke",
                          "enable_mask_shadow", "enable_color_adjust_pro", "enable_smart_color_adjust",
                          "enable_color_match_adjust", "enable_color_correct_adjust", "enable_adjust_mask",
                          "enable_adjust", "color_correct_alg_result", "caption_info", "lyric_keyframes",
                          "digital_human_template_group_id", "responsive_layout", "cartoon", "intensifies_audio"):
                    s.pop(k, None)
                s.update(id=uid(), material_id=am["id"], volume=a["vol"], last_nonzero_volume=a["vol"],
                         source_timerange={"start": 0, "duration": fin - ini},
                         target_timerange={"start": ini, "duration": fin - ini},
                         render_index=0, track_render_index=0,
                         extra_material_refs=_extras(seed, mats))
                segs.append(s)
            etiqueta = nombre_pista if i == 0 else f"{nombre_pista} {i + 1}"
            tracks.append({**copy.deepcopy(tp["video_track"]), "id": uid(), "type": "audio", "name": etiqueta,
                           "is_default_name": False, "segments": segs})

    for nombre_pista, clave in (("Voz", "voz"), ("Música", "musica")):
        a = info[clave]
        pista_audio(nombre_pista, [(0, a["dur_us"], a)])
    pista_audio("SFX", [(a["t_us"], a["t_us"] + a["dur_us"], a) for a in info["sfx"]])
    for n, t in enumerate(tracks):
        for s in t["segments"]:
            s["render_index"] = n
            s["track_render_index"] = n
    d["tracks"] = tracks

    destino = Path(destino)
    destino.mkdir(parents=True, exist_ok=True)
    for sub in ("Resources", "adjust_mask", "common_attachment", "matting", "qr_upload", "smart_crop"):
        (destino / sub).mkdir(exist_ok=True)
    txt = json.dumps(d, ensure_ascii=False)
    for f in ("draft_info.json", "draft_info.json.bak", "template-2.tmp"):
        (destino / f).write_text(txt, encoding="utf-8")
    ahora = int(time.time() * US)
    meta = copy.deepcopy(seed["meta"])
    draft_id = uid()
    meta.update(draft_id=draft_id, draft_name=nombre, draft_fold_path=str(CAPCUT_DRAFTS / nombre),
                draft_root_path=str(CAPCUT_DRAFTS), tm_draft_create=ahora, tm_draft_modified=ahora, tm_duration=dur_total)
    medios = [{"type": 0, "value": []}, {"type": 1, "value": []}, {"type": 2, "value": []}, {"type": 3, "value": []},
              {"type": 6, "value": []}, {"type": 7, "value": []}, {"type": 8, "value": []}]
    tam = 0
    archivos = [(v["path"], v["duracion_us"], v["ancho"], v["alto"], 0)] + [
        (a["path"], a["dur_us"], 0, 0, 1) for a in [info["voz"], info["musica"], *info["sfx"]]]
    for ruta, dur, w, h, tipo in archivos:
        tam += Path(ruta).stat().st_size
        medios[0]["value"].append({
            "ai_group_type": "", "create_time": int(time.time()), "duration": dur, "enter_from": 0, "extra_info": Path(ruta).name,
            "file_Path": str(ruta), "height": h, "id": uid().lower(), "import_time": int(time.time()), "import_time_ms": ahora,
            "item_source": 1, "md5": "", "metetype": "video" if tipo == 0 else "music",
            "roughcut_time_range": {"duration": dur, "start": 0}, "sub_time_range": {"duration": -1, "start": -1},
            "type": 0 if tipo == 0 else 1, "width": w})
    meta["draft_materials"] = medios
    meta["draft_timeline_materials_size_"] = tam
    (destino / "draft_meta_info.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    (destino / "draft_settings").write_text(
        f"[General]\ndraft_create_time={int(time.time())}\ndraft_last_edit_time={int(time.time())}\nreal_edit_keys=1\nreal_edit_seconds=1\n", encoding="utf-8")
    (destino / "draft_virtual_store.json").write_text(json.dumps({"draft_materials": [], "draft_virtual_store": [
        {"type": 0, "value": [{"creation_time": 0, "display_name": "", "filter_type": 0, "id": "", "import_time": 0,
                               "import_time_us": 0, "sort_sub_type": 0, "sort_type": 0, "subdraft_filter_type": 0}]},
        {"type": 1, "value": []}, {"type": 2, "value": []}]}), encoding="utf-8")
    (destino / "timeline_layout.json").write_text(json.dumps({"dockItems": [{"dockIndex": 0, "ratio": 1, "timelineIds": [uid()],
                                                                             "timelineNames": ["Timeline 01"]}], "layoutOrientation": 1}), encoding="utf-8")
    (destino / "performance_opt_info.json").write_text('{"manual_cancle_precombine_segs":null,"need_auto_precombine_segs":null}', encoding="utf-8")
    return {"draft_id": draft_id, "tracks": tracks, "meta": meta}


def instalar(destino, nombre, draft_id, duracion_us, ancho_alto=None):
    """Copia el borrador a la carpeta de proyectos de CapCut y lo anota al principio del índice raíz (con copia)."""
    if subprocess.run(["pgrep", "-xq", "CapCut"]).returncode == 0:
        raise RuntimeError("CapCut está abierto: ciérralo (reescribe su lista de proyectos al salir) y repite.")
    CAPCUT_DRAFTS.mkdir(parents=True, exist_ok=True)
    final = CAPCUT_DRAFTS / nombre
    if final.exists():
        shutil.rmtree(final)
    shutil.copytree(destino, final)
    raiz = CAPCUT_DRAFTS / "root_meta_info.json"
    idx = json.loads(raiz.read_text(encoding="utf-8")) if raiz.exists() else {"all_draft_store": [], "draft_ids": 0, "root_path": str(CAPCUT_DRAFTS)}
    if raiz.exists():
        shutil.copy2(raiz, raiz.with_name(f"root_meta_info.json.bak-{int(time.time())}"))
    e = copy.deepcopy(_seed()["entrada_root"])
    ahora = int(time.time() * US)
    e.update(draft_fold_path=str(final), draft_root_path=str(CAPCUT_DRAFTS), draft_id=draft_id, draft_name=nombre,
             draft_cover=str(final / "draft_cover.jpg"), draft_json_file=str(final / "draft_info.json"),
             tm_draft_create=ahora, tm_draft_modified=ahora, tm_duration=duracion_us)
    idx["all_draft_store"] = [x for x in idx["all_draft_store"] if x.get("draft_name") != nombre]
    idx["all_draft_store"].insert(0, e)
    idx["draft_ids"] = len(idx["all_draft_store"])
    raiz.write_text(json.dumps(idx, ensure_ascii=False), encoding="utf-8")
    return final


# ---- exportación completa ------------------------------------------------------------------------------
def _buscar_final(d):
    extra = sorted((d / "exports").glob("*.mp4")) if (d / "exports").is_dir() else []
    for c in [*sorted(d.glob("*_final.mp4")), d / "final.mp4", *extra]:
        if c.exists():
            return c
    raise FileNotFoundError("No hay video final (<slug>_final.mp4); corre `final` primero.")


def exportar(dir_short, fps=None, formato=None, instalar_en_capcut=False):
    d = Path(dir_short)
    slug = d.name
    meta = json.loads((d / "meta.json").read_text(encoding="utf-8")) if (d / "meta.json").exists() else {}
    formato = formato or meta.get("formato", "low-poly")
    final = _buscar_final(d)
    st = d / "mix_stems"
    if not (st / "voice.wav").exists():
        raise FileNotFoundError("Faltan los stems: corre `studio.py audio <slug> --stems` (W06) y repite.")
    hits = json.loads((d / "sfx_hits.json").read_text(encoding="utf-8")) if (d / "sfx_hits.json").exists() else []
    cc = d / "capcut"
    media = cc / "media"
    if media.exists():
        shutil.rmtree(media)
    media.mkdir(parents=True)
    s = sonda(final)
    fps = float(fps or _fps_formato(formato) or s["fps"])
    dur = s["duracion"]
    # videos: con subtítulos (el final, con su audio) y sin subtítulos y mudo
    shutil.copy2(final, media / "video_con_subs.mp4")
    sin = _video_sin_subs(d, s, fps, media / "video_sin_subs.mp4")
    mudo = media / "video_sin_subs.mp4"
    if not sin:
        _run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(final), "-an", "-c:v", "copy", str(mudo)])
    ps = sonda(mudo)
    avisos = [] if sin else ["No hay cuadros sin subtítulos: video_sin_subs.mp4 es el final sin audio y trae los subtítulos quemados."]
    if abs((ps["fps"] or fps) - fps) > 0.01:
        avisos.append(f"El video va a {ps['fps']:.2f} fps y el formato pide {fps:g}: se exporta tal cual, sin retemporizar.")
        fps = ps["fps"]
    # audio
    gv = normalizar(st / "voice.wav", media / "voz.wav")
    gm = normalizar(st / "music.wav", media / "musica.wav") if (st / "music.wav").exists() else None
    sfx_info, filas = [], []
    stems = sorted((st / "sfx").glob("*.wav"))
    for i, h in enumerate(hits[:len(stems)]):
        t = h["time"]
        fd = sonda(stems[i])["duracion"]
        largo = min(float(h.get("dur") or 1.2), fd - t) + 0.05
        largo = max(0.1, min(largo, fd - t))
        nombre = stems[i].stem
        g = normalizar(stems[i], media / "sfx" / f"{nombre}.wav", t0=t, dur=largo)
        t_us = cuadro(t, fps)
        dus = int(round(sonda(media / "sfx" / f"{nombre}.wav")["duracion"] * US))
        vol = min(10.0, 10 ** (-g / 20))
        if 10 ** (-g / 20) > 10:
            avisos.append(f"{nombre}: el volumen necesario supera 10x; queda en 10x.")
        sfx_info.append({"path": media / "sfx" / f"{nombre}.wav", "t_us": t_us, "dur_us": dus, "vol": vol,
                         "etiqueta": f"{i + 1:02d} - {h.get('tag') or nombre}"})
        filas.append([i + 1, round(t_us / US, 3), round(t_us / US * fps), f"sfx/{nombre}.wav", h.get("gain"), h.get("pan", 0),
                      h.get("dist", "near"), h.get("motivo", "")])
    voz_dur = int(round(sonda(media / "voz.wav")["duracion"] * US))
    mus_dur = int(round(sonda(media / "musica.wav")["duracion"] * US)) if gm is not None else 0
    info = {"video": {"path": mudo, "duracion_us": int(round(ps["duracion"] * US)), "ancho": ps["ancho"], "alto": ps["alto"], "fps": fps},
            "voz": {"path": media / "voz.wav", "dur_us": voz_dur, "vol": min(10.0, 10 ** (-gv / 20)), "etiqueta": "Voz"},
            "musica": {"path": media / "musica.wav", "dur_us": mus_dur or voz_dur,
                       "vol": min(10.0, 10 ** (-(gm or 0) / 20)) if gm is not None else 0.0, "etiqueta": "Música"},
            "sfx": sfx_info}
    nombre = f"{slug} - sound layers"
    b = construir_borrador(info, nombre, cc / "draft" / nombre)
    # portada
    _run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{min(1.0, dur / 2):.2f}", "-i", str(mudo), "-frames:v", "1",
          str(cc / "draft" / nombre / "draft_cover.jpg")])
    with open(cc / "sfx_timeline.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["n", "tiempo_s", "cuadro", "archivo", "ganancia_db", "pan", "distancia", "motivo"])
        w.writerows(filas)
    pistas_audio = [t for t in b["tracks"] if t["type"] == "audio"]
    manifest = {
        "version": 1, "slug": slug, "formato": formato, "fps": fps, "duracion_s": round(dur, 3),
        "resolucion": [ps["ancho"], ps["alto"]], "borrador": nombre, "draft_id": b["draft_id"],
        "media": {"video_con_subs": "media/video_con_subs.mp4", "video_sin_subs": "media/video_sin_subs.mp4",
                  "video_sin_subs_real": bool(sin), "voz": "media/voz.wav", "musica": "media/musica.wav",
                  "sfx": [f"media/sfx/{Path(a['path']).name}" for a in sfx_info]},
        "pistas": {"video": 1, "audio": len(pistas_audio), "clips_audio": 2 + len(sfx_info),
                   "voz": 1, "musica": 1, "sfx": len(sfx_info)},
        "sha256": {p.name: sha(p) for p in [media / "voz.wav", media / "musica.wav", media / "video_sin_subs.mp4"]},
        "avisos": avisos, "plan_b": "Arrastra media/ a CapCut y coloca cada SFX en su tiempo con sfx_timeline.csv (ver LEEME.md).",
        "instalado_en": None,
    }
    if instalar_en_capcut:
        try:
            ruta = instalar(cc / "draft" / nombre, nombre, b["draft_id"], info["video"]["duracion_us"])
            manifest["instalado_en"] = str(ruta)
        except RuntimeError as exc:
            manifest["avisos"].append(str(exc))
    (cc / "capcut_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (cc / "LEEME.md").write_text(_leeme(manifest, nombre, fps), encoding="utf-8")
    return manifest


def _fps_formato(formato):
    try:
        sys.path.insert(0, str(AQUI))
        import registro
        return registro.get_format(formato)["fps"]
    except Exception:
        return None


def _video_sin_subs(d, s, fps, out):
    """Reensambla desde los cuadros (sin subtítulos) a la resolución del final. False si no hay cuadros."""
    fr = d / "frames"
    png = sorted(fr.glob("*.png")) if fr.is_dir() else []
    if not png:
        return False
    nombre = png[0].name
    import re
    m = re.match(r"(.*?)(\d+)(\.png)$", nombre)
    if not m:
        return False
    patron = f"{m.group(1)}%0{len(m.group(2))}d.png"
    fps_in = s["fps"] or fps
    _run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", f"{fps_in:g}", "-start_number", str(int(m.group(2))),
          "-i", str(fr / patron), "-vf", f"scale={s['ancho']}:{s['alto']}:flags=neighbor", "-an", "-c:v", "libx264",
          "-pix_fmt", "yuv420p", "-crf", "16", str(out)])
    return True


def _leeme(m, nombre, fps):
    n = m["pistas"]["sfx"]
    return f"""# CapCut de {m['slug']}

Todo está en esta carpeta. Dos caminos.

## Camino 1: abrir el borrador «{nombre}»
1. Cierra CapCut del todo (Cmd+Q). Si lo dejas abierto, reescribe su lista de proyectos al salir y borra el borrador.
2. En esta carpeta del short corre: `python3 pipeline/studio.py capcut {m['slug']} --instalar`
   (copia `draft/{nombre}` a `~/Movies/CapCut/User Data/Projects/com.lveditor.draft` y lo anota en la lista).
3. Abre CapCut: el proyecto «{nombre}» sale primero. Lleva {m['pistas']['audio']} pistas de audio (Voz, Música y {n} SFX,
   cada uno en su tiempo) y la imagen en una pista aparte, muda.
4. Si CapCut pide «relinkear» medios, apunta a la carpeta `media/` de aquí. No muevas ni renombres `media/`.

## Camino 2 (plan B, siempre funciona): arrastrar
1. Abre CapCut, crea un proyecto nuevo de {m['resolucion'][0]}x{m['resolucion'][1]} a {fps:g} fps.
2. Arrastra `media/video_sin_subs.mp4` a la línea de tiempo (es mudo y no lleva subtítulos; los pones con los de CapCut).
   Si prefieres los subtítulos quemados usa `media/video_con_subs.mp4` y silencia su audio.
3. Arrastra `media/voz.wav` y `media/musica.wav` al segundo 0, cada uno en su pista.
4. Abre `sfx_timeline.csv`: cada fila dice en qué segundo (y cuadro) va `media/sfx/NN_nombre.wav`. Colócalos ahí.
   Los wav ya traen su nivel, paneo y distancia: no toques su volumen.

## Qué hay
- `media/video_con_subs.mp4`: el video final tal cual.
- `media/video_sin_subs.mp4`: sin subtítulos y sin audio{'' if m['media']['video_sin_subs_real'] else ' (OJO: aquí no había cuadros sin subtítulos; trae los subtítulos quemados)'}.
- `media/voz.wav`, `media/musica.wav`, `media/sfx/*.wav`: las capas de la mezcla, normalizadas; el borrador sube su volumen
  para conservar la sonoridad de `mix.wav`.
- `capcut_manifest.json`: lista de todo con sus huellas.
"""


def main():
    import argparse
    p = argparse.ArgumentParser(description="Exporta un short a CapCut")
    p.add_argument("short")
    p.add_argument("--instalar", action="store_true", help="copia el borrador a CapCut (CapCut cerrado)")
    a = p.parse_args()
    m = exportar(a.short, instalar_en_capcut=a.instalar)
    print(f"capcut: {m['pistas']['clips_audio']} clips de audio en {m['pistas']['audio']} pistas -> {a.short}/capcut")
    for x in m["avisos"]:
        print("AVISO:", x)


if __name__ == "__main__":
    main()
