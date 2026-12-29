"""Film output presets for local assembly; not distribution/upload tools."""
PRESETS = {
    "film-landscape": {"width": 1920, "height": 1080, "fps": 24},
    "film-vertical": {"width": 1080, "height": 1920, "fps": 24},
}


def names():
    return tuple(PRESETS)


def get(name):
    if name not in PRESETS:
        raise ValueError("成片规格仅支持：" + "、".join(names()) + "。")
    return dict(PRESETS[name])
