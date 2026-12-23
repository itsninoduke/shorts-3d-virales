"""
setup_shot.py — Configura un shot en la escena low-poly base.
Se llama desde render_mac.sh o directo para posicionar cámara + props.

Uso:
  blender --background scene_lowpoly_base.blend --python setup_shot.py -- \
    --shot-index 0 \
    --cam-type "medium" \
    --start-frame 1 \
    --end-frame 90 \
    --output /path/to/frames/

Tipos de cámara:
  close   — primer plano, cara del personaje
  medium  — plano medio, cintura para arriba
  wide    — plano general, cuerpo entero
  top     — cenital
  dolly   — dolly lento hacia adelante (animado)
"""

import bpy
import math
import sys
import os
import tempfile

def get_args():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    else:
        argv = []

    args = {}
    i = 0
    while i < len(argv):
        if argv[i] == "--shot-index":
            args["shot_index"] = int(argv[i + 1])
            i += 2
        elif argv[i] == "--cam-type":
            args["cam_type"] = argv[i + 1]
            i += 2
        elif argv[i] == "--start-frame":
            args["start_frame"] = int(argv[i + 1])
            i += 2
        elif argv[i] == "--end-frame":
            args["end_frame"] = int(argv[i + 1])
            i += 2
        elif argv[i] == "--output":
            args["output"] = argv[i + 1]
            i += 2
        else:
            i += 1
    return args


CAM_PRESETS = {
    "close": {
        "location": (0.3, -2.0, 1.7),
        "rotation": (math.radians(85), 0, math.radians(5)),
        "lens": 85,
    },
    "medium": {
        "location": (0, -3.5, 1.3),
        "rotation": (math.radians(82), 0, 0),
        "lens": 50,
    },
    "wide": {
        "location": (0, -5.5, 1.0),
        "rotation": (math.radians(80), 0, 0),
        "lens": 35,
    },
    "top": {
        "location": (0, -0.5, 4.0),
        "rotation": (math.radians(10), 0, 0),
        "lens": 35,
    },
    "dolly": {
        "start_location": (0, -6.0, 1.2),
        "end_location": (0, -3.5, 1.3),
        "rotation": (math.radians(82), 0, 0),
        "lens": 50,
    },
}


def setup_camera(cam_type, start_frame, end_frame):
    cam = bpy.data.objects.get("Camera_916")
    if not cam:
        return

    preset = CAM_PRESETS.get(cam_type, CAM_PRESETS["medium"])

    if cam_type == "dolly":
        cam.rotation_euler = preset["rotation"]
        cam.data.lens = preset["lens"]
        cam.location = preset["start_location"]
        cam.keyframe_insert(data_path="location", frame=start_frame)
        cam.location = preset["end_location"]
        cam.keyframe_insert(data_path="location", frame=end_frame)
        for fc in cam.animation_data.action.fcurves:
            for kp in fc.keyframe_points:
                kp.interpolation = 'LINEAR'
    else:
        cam.location = preset["location"]
        cam.rotation_euler = preset["rotation"]
        cam.data.lens = preset["lens"]
        cam.animation_data_clear()


def main():
    args = get_args()
    cam_type = args.get("cam_type", "medium")
    start_frame = args.get("start_frame", 1)
    end_frame = args.get("end_frame", 90)
    # Sin --output: carpeta temporal del sistema (vale en Mac, Linux y Windows).
    output = args.get("output") or os.path.join(tempfile.gettempdir(), "frames")

    scene = bpy.context.scene
    scene.frame_start = start_frame
    scene.frame_end = end_frame

    setup_camera(cam_type, start_frame, end_frame)

    os.makedirs(output, exist_ok=True)
    scene.render.filepath = os.path.join(output, f"frame_")

    shot_idx = args.get("shot_index", 0)
    print(f"Shot {shot_idx}: cam={cam_type} frames={start_frame}-{end_frame} output={output}")


if __name__ == "__main__":
    main()
