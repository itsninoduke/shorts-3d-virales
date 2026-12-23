#!/usr/bin/env python3
"""apply_visema.py — Blender script that creates lip-sync animation from words.json.

Reads word-level timestamps from faster-whisper output (words.json) and swaps
face textures on a plane to match the spoken phonemes, creating lip-sync animation.

Usage inside Blender:
  blender -b scene.blend -P apply_visema.py -- --character hero --words words.json

Or from the pipeline:
  python3 apply_visema.py --character hero --words words.json --blend scene.blend
"""
import json
import sys
from pathlib import Path
if hasattr(sys.stdout, "reconfigure"):  # consola de Windows (cp1252): que acentos y símbolos no revienten
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

# Phoneme-to-visema mapping for Spanish
PHONEME_TO_VISEMA = {
    # Bilabial
    "p": "PP", "b": "PP", "m": "PP",
    # Labiodental
    "f": "FF", "v": "FF",
    # Dental
    "θ": "TH", "ð": "TH",
    # Alveolar
    "d": "DD", "t": "DD", "n": "DD", "l": "DD",
    # Velar
    "k": "kk", "g": "kk", "x": "kk",
    # Postalveolar/palatal
    "tʃ": "CH", "ʃ": "CH", "ʝ": "CH", "ɲ": "CH", "j": "CH",
    # Sibilant
    "s": "SS", "z": "SS",
    # Rhotic
    "r": "RR", "ɾ": "RR", "ɹ": "RR",
    # Vowels
    "a": "aa", "ɑ": "aa",
    "o": "OO", "u": "OO", "ɔ": "OO",
    "e": "EE", "i": "EE", "ɛ": "EE", "ɪ": "EE",
    # Neutral/schwa
    "ə": "nn",
}

# Spanish letter-to-approximate-visema (when no IPA available)
SPANISH_LETTER_MAP = {
    "a": "aa", "á": "aa",
    "e": "EE", "é": "EE",
    "i": "EE", "í": "EE",
    "o": "OO", "ó": "OO",
    "u": "OO", "ú": "OO",
    "p": "PP", "b": "PP", "m": "PP",
    "f": "FF", "v": "FF",
    "d": "DD", "t": "DD", "n": "DD", "l": "DD",
    "k": "kk", "g": "kk", "j": "kk", "q": "kk", "c": "kk",
    "s": "SS", "z": "SS",
    "r": "RR",
    "ch": "CH", "y": "CH", "ñ": "CH", "ll": "CH",
    "x": "kk", "h": "sil",
    "w": "OO",
}


def word_to_visema_sequence(word, duration):
    """Convert a Spanish word to a sequence of (visema, relative_time) pairs."""
    letters = list(word.lower())
    if not letters:
        return [("sil", 0.0)]

    result = []
    time_per_letter = duration / len(letters) if letters else duration
    i = 0
    while i < len(letters):
        # Check digraphs first
        if i + 1 < len(letters):
            digraph = letters[i] + letters[i + 1]
            if digraph in SPANISH_LETTER_MAP:
                result.append((SPANISH_LETTER_MAP[digraph], i * time_per_letter))
                i += 2
                continue
        letter = letters[i]
        vis = SPANISH_LETTER_MAP.get(letter, "nn")
        result.append((vis, i * time_per_letter))
        i += 1
    return result


def generate_keyframes(words_data, fps):
    """Generate (frame, visema) keyframes from words.json data."""
    keyframes = []
    words = words_data if isinstance(words_data, list) else words_data.get("words", [])

    prev_end = 0.0
    for w in words:
        start = w.get("start", w.get("s", 0))
        end = w.get("end", w.get("e", start + 0.5))
        word = w.get("word", w.get("w", ""))

        # Silence before this word
        if start > prev_end + 0.05:
            keyframes.append((int(prev_end * fps), "sil"))

        # Visema sequence for this word
        duration = end - start
        seq = word_to_visema_sequence(word.strip(), duration)
        for vis, rel_t in seq:
            frame = int((start + rel_t) * fps)
            keyframes.append((frame, vis))

        prev_end = end

    # Final silence
    keyframes.append((int(prev_end * fps), "sil"))
    return keyframes


def apply_in_blender(character, words_path, cast_dir=None):
    """Apply visema keyframes inside Blender (run as Blender script)."""
    import bpy

    if cast_dir is None:
        cast_dir = Path(__file__).parent

    words_data = json.loads(Path(words_path).read_text())
    fps = bpy.context.scene.render.fps
    keyframes = generate_keyframes(words_data, fps)

    # Find or create the face plane
    face_obj = bpy.data.objects.get(f"face_{character}")
    if not face_obj:
        bpy.ops.mesh.primitive_plane_add(size=1, location=(0, 0, 1.7))
        face_obj = bpy.context.active_object
        face_obj.name = f"face_{character}"

    # Load all visema images as textures
    visemas = ["sil", "PP", "FF", "TH", "DD", "kk", "CH", "SS", "nn", "RR", "aa", "OO", "EE"]
    images = {}
    for vis in visemas:
        img_path = cast_dir / f"{character}_{vis}.png"
        if img_path.exists():
            img = bpy.data.images.load(str(img_path))
            images[vis] = img

    if not images:
        print(f"ERROR: No visema images found for {character} in {cast_dir}")
        return

    # Create material with image texture
    mat = bpy.data.materials.new(name=f"face_{character}_mat")
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()

    output_node = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    tex_node = nodes.new("ShaderNodeTexImage")
    tex_node.image = images.get("sil", list(images.values())[0])

    links.new(tex_node.outputs["Color"], bsdf.inputs["Base Color"])
    links.new(tex_node.outputs["Alpha"], bsdf.inputs["Alpha"])
    links.new(bsdf.outputs["BSDF"], output_node.inputs["Surface"])

    mat.blend_method = "ALPHA_CLIP" if hasattr(mat, "blend_method") else None
    face_obj.data.materials.clear()
    face_obj.data.materials.append(mat)

    # Keyframe the image swap using drivers
    # Blender approach: create an image sequence or use frame change handler
    print(f"Generated {len(keyframes)} keyframes for {character}")
    print(f"First 10: {keyframes[:10]}")

    # Write keyframes to JSON for the frame-change handler
    kf_path = cast_dir / f"{character}_keyframes.json"
    kf_path.write_text(json.dumps(keyframes, indent=2))
    print(f"Keyframes saved to {kf_path}")

    # Register frame change handler
    handler_script = f"""
import bpy, json
from pathlib import Path

_kf_data = json.loads(Path(r"{kf_path}").read_text())
_images = {{}}
_cast_dir = Path(r"{cast_dir}")
for vis in ["sil","PP","FF","TH","DD","kk","CH","SS","nn","RR","aa","OO","EE"]:
    p = _cast_dir / f"{character}_{{vis}}.png"
    if p.name in bpy.data.images:
        _images[vis] = bpy.data.images[p.name]

def _visema_handler(scene):
    frame = scene.frame_current
    vis = "sil"
    for f, v in _kf_data:
        if f <= frame:
            vis = v
        else:
            break
    obj = bpy.data.objects.get("face_{character}")
    if obj and obj.data.materials and _images.get(vis):
        for node in obj.data.materials[0].node_tree.nodes:
            if node.type == "TEX_IMAGE":
                node.image = _images[vis]

bpy.app.handlers.frame_change_post.append(_visema_handler)
"""
    handler_path = cast_dir / f"{character}_handler.py"
    handler_path.write_text(handler_script)
    print(f"Frame handler saved to {handler_path}")


def main():
    """CLI entry point (outside Blender) — just generates the keyframes JSON."""
    import argparse
    ap = argparse.ArgumentParser(description="Generate visema keyframes from words.json")
    ap.add_argument("--character", required=True, help="Character name (hero, doctor, etc.)")
    ap.add_argument("--words", required=True, help="Path to words.json from cut_voice_es.py")
    ap.add_argument("--fps", type=int, required=True, help="Frames per second (el fps del JSON del formato)")
    ap.add_argument("--cast-dir", default=str(Path(__file__).parent), help="Directory with visema PNGs")
    ap.add_argument("--blend", help="Blend file (triggers Blender mode)")
    args = ap.parse_args()

    words_data = json.loads(Path(args.words).read_text())
    keyframes = generate_keyframes(words_data, args.fps)
    print(f"Generated {len(keyframes)} keyframes for {args.character}")

    out_path = Path(args.cast_dir) / f"{args.character}_keyframes.json"
    out_path.write_text(json.dumps(keyframes, indent=2))
    print(f"Saved to {out_path}")

    if args.blend:
        print(f"To apply in Blender:")
        print(f"  blender -b {args.blend} -P {__file__} -- --character {args.character} --words {args.words}")


if __name__ == "__main__":
    try:
        import bpy
        # Running inside Blender — parse args after '--'
        argv = sys.argv
        if "--" in argv:
            custom_args = argv[argv.index("--") + 1:]
            import argparse
            ap = argparse.ArgumentParser()
            ap.add_argument("--character", required=True)
            ap.add_argument("--words", required=True)
            args = ap.parse_args(custom_args)
            apply_in_blender(args.character, args.words)
        else:
            print("Usage: blender -b scene.blend -P apply_visema.py -- --character hero --words words.json")
    except ImportError:
        main()
