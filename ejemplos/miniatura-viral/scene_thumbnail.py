"""
Scene spec for the 'miniatura-viral' example — a YouTube thumbnail.

Cycles render at 1280×720. Text added in post-production with Pillow.
No bpy imports here — pure data.
"""

SCENE = {
    "resolution": (1280, 720),
    "engine": "CYCLES",
    "samples": 256,
    "denoising": True,
    "color_space": "sRGB",
    "output_format": "PNG",

    "background": {
        "type": "radial_gradient",
        "center_color": "#0A1030",
        "edge_color": "#000005",
    },

    "camera": {
        "type": "perspective",
        "focal_length_mm": 50,
        "f_stop": 2.8,
        "focus_object": "personaje",
        "location": (0, -3, 1.2),
        "look_at": (0, 0, 1.0),
    },

    "elements": [
        {
            "name": "personaje",
            "type": "character",
            "character_id": "hero",
            "face": "scared",
            "eye_scale": 1.8,
            "motion": "frozen",
            "location": (0.3, 0, 0),
            "scale": (1.0, 1.0, 1.0),
            "eye_glow": {
                "color": "#FF0000",
                "strength": 8.0,
            },
        },
        {
            "name": "reloj_gigante",
            "type": "mesh_clock",
            "time_display": "3:00",
            "scale": (0.8, 0.8, 0.1),
            "location": (-0.5, 0.3, 1.2),
            "rotation": (0, 0, 0.1),
            "material": {
                "color": "#F0F0F0",
                "roughness": 0.3,
                "emission": "#FFFFFF",
                "emission_strength": 0.5,
            },
        },
        {
            "name": "cama_destruida",
            "type": "cube_cluster",
            "count": 5,
            "scale": (0.6, 0.4, 0.15),
            "location": (0, 1.5, 0.5),
            "rotation": (0.1, 0, -0.05),
            "material": {"color": "#F0F0F0", "roughness": 0.8},
            "scatter_offset": 0.1,
        },
        {
            "name": "particulas_z",
            "type": "text_particles",
            "text": "Z",
            "count": 12,
            "size_range": (0.03, 0.12),
            "material": {
                "color": "#6060FF",
                "emission": "#6060FF",
                "emission_strength": 3.0,
            },
            "volume": {"center": (0, 0, 1), "radius": 2.0},
        },
    ],

    "lighting": {
        "type": "dramatic",
        "key": {"energy": 300, "color": "#4060FF", "angle": 45},
        "rim": {"energy": 200, "color": "#FF0000", "angle": -160},
        "ambient": {"energy": 10, "color": "#0A0A30"},
    },
}

TEXT_OVERLAY = {
    "layers": [
        {
            "text": "¿Y SI DEJAS\nDE DORMIR?",
            "font": "Montserrat-Bold",
            "size_px": 72,
            "color": "#FFFFFF",
            "stroke": {"color": "#000000", "width": 4},
            "position": "top_left",
            "margin": (40, 40),
            "shadow": {"offset": (3, 3), "blur": 8, "color": "#000000AA"},
        },
        {
            "text": "72 H",
            "font": "JetBrainsMono",
            "size_px": 96,
            "color": "#FF0000",
            "stroke": {"color": "#000000", "width": 5},
            "position": "bottom_right",
            "margin": (40, 40),
            "shadow": {"offset": (4, 4), "blur": 10, "color": "#000000CC"},
        },
    ],
}
