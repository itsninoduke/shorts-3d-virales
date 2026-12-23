"""Comando audio; registro independiente del núcleo."""
import json
import sys

LEGACY_HANDLER = "cmd_audio"


def register(sub, studio):
    p_audio = sub.add_parser("audio", help="Mezcla voz + música + SFX")
    p_audio.add_argument("slug")
    p_audio.add_argument("--lufs", type=float, default=None, help="diana de loudness (p. ej. -14; por defecto la del formato: audio.target_lufs)")
    p_audio.add_argument("--stems", action="store_true", help="escribe mix_stems/ (voz, música, un wav por SFX)")
    p_audio.add_argument("--crujiente", action="store_true", help="voz de micro barato (corta sobre 3,4 kHz)")
    p_audio.set_defaults(handler=studio.cmd_audio)


def run(args, studio):
    d = studio.slug_dir(args.slug)
    studio.check_prereqs(args.slug, "audio")

    voice = d / "voz_cut.wav"
    if not voice.exists():
        voice = d / "voz.wav"

    cmd_args = [str(voice), "-o", str(d / "mix.wav")]
    meta0 = json.loads((d / "meta.json").read_text(encoding="utf-8"))
    cmd_args += ["--perfil", meta0.get("formato", "low-poly")]
    if meta0.get("estilo"):
        cmd_args += ["--estilo", meta0["estilo"]]
    if meta0.get("perfil"):
        cmd_args += ["--variante", meta0["perfil"]]
    if getattr(args, "lufs", None) is not None:
        cmd_args += ["--lufs", str(args.lufs)]
    if getattr(args, "stems", False):
        cmd_args += ["--stems", str(d / "mix_stems")]
    if getattr(args, "crujiente", False):
        cmd_args += ["--crujiente"]

    # Música por mood (meta.json "mood_musica", por defecto "curioso").
    meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
    mood = meta.get("mood_musica", "curioso")
    if meta.get("formato") == "3d-documental":
        cmd_args += ["--music-gain", str(meta.get("musica_gain_db", -22))]
    music_dir = studio.RECURSOS_DIR / "musica-cc0"
    pick = meta.get("musica")
    if pick and (music_dir / pick).exists():
        cmd_args.extend(["--music", str(music_dir / pick)])
    elif music_dir.is_dir():
        mood_dir = music_dir / mood if (music_dir / mood).is_dir() else music_dir
        tracks = sorted(list(mood_dir.rglob("*.mp3")) + list(mood_dir.rglob("*.wav")))
        if tracks:
            cmd_args.extend(["--music", str(tracks[0])])
            print(f"Música ({mood}): {tracks[0].name}")

    # SFX hits if available
    sfx_hits = d / "sfx_hits.json"
    if sfx_hits.exists():
        cmd_args.extend(["--sfx", str(sfx_hits)])

    studio.mark_time(args.slug, "audio_start")
    rc = studio.run_script("mix_audio.py", cmd_args)
    if rc == 0:
        studio.mark_time(args.slug, "audio_done")
    sys.exit(rc)
