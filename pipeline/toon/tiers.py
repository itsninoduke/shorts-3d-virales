"""Tiers de render Cycles (diferencia 2): muestras, umbrales, rebotes y obturador 0,22 sobre 1440x2560."""
BASE = (1440, 2560)
OBTURADOR = 0.22
TIERS = {
    "best": {"pct": 100, "muestras": 48, "umbral": 0.03, "denoise": "alto", "prefiltro": "preciso",
             "rebotes": {"max": 6, "dif": 3, "glos": 3, "trans": 4, "transp": 32}, "clamp_indirecto": 8,
             "subdiv": None, "s_cuadro_rtx5070": 10.1, "gpu_min_gb": 16},
    "balanced": {"pct": 75, "muestras": 24, "umbral": 0.05, "denoise": "equilibrado", "prefiltro": "rapido",
                 "rebotes": {"max": 4, "dif": 2, "glos": 2, "trans": 3, "transp": 24}, "clamp_indirecto": 4,
                 "subdiv": None, "s_cuadro_rtx5070": 4.71, "gpu_min_gb": 12},
    "fast": {"pct": 75, "muestras": 16, "umbral": 0.08, "denoise": "rapido", "prefiltro": "rapido",
             "rebotes": {"max": 3, "dif": 1, "glos": 1, "trans": 2, "transp": 16}, "clamp_indirecto": 4,
             "subdiv": 1, "s_cuadro_rtx5070": 2.73, "gpu_min_gb": 0},
    "draft": {"pct": 50, "muestras": 16, "umbral": 0.08, "denoise": "rapido", "prefiltro": "rapido",
              "rebotes": {"max": 3, "dif": 1, "glos": 1, "trans": 2, "transp": 16}, "clamp_indirecto": 4,
              "subdiv": 1, "s_cuadro_rtx5070": 1.97, "gpu_min_gb": 0},
    "stills": {"pct": 30, "muestras": 16, "umbral": 0.08, "denoise": "rapido", "prefiltro": "rapido",
               "rebotes": {"max": 3, "dif": 1, "glos": 1, "trans": 2, "transp": 16}, "clamp_indirecto": 4,
               "subdiv": 1, "s_cuadro_rtx5070": 1.24, "gpu_min_gb": 0, "sin_desenfoque": True},
}
PREPARACION_S_POR_PLANO = 21


def elegir_tier(gpu_gb):
    """Tier recomendado por la memoria de la GPU (best >= 16 GB, balanced >= 12 GB, el resto fast)."""
    if gpu_gb >= 16:
        return "best"
    return "balanced" if gpu_gb >= 12 else "fast"


def resolucion(tier):
    t = TIERS[tier]
    return round(BASE[0] * t["pct"] / 100), round(BASE[1] * t["pct"] / 100)


def obturador(tier):
    """El desenfoque de movimiento está siempre encendido salvo en los stills."""
    return 0.0 if TIERS[tier].get("sin_desenfoque") else OBTURADOR


def factor_gpu(gpu_gb, amd_o_intel=False, cpu=False):
    if cpu:
        return 15.0
    if amd_o_intel or gpu_gb <= 6:
        return 3.0
    return 1.75 if gpu_gb <= 8 else 1.0


def estimar_render_min(cuadros, planos, tier, gpu_gb=16, paralelo=1):
    """Minutos de render: cuadros x s/cuadro (RTX 5070) x factor GPU + 21 s por plano, entre planos en paralelo."""
    s = cuadros * TIERS[tier]["s_cuadro_rtx5070"] * factor_gpu(gpu_gb) + planos * PREPARACION_S_POR_PLANO
    return round(s / 60 / max(1, paralelo), 1)
