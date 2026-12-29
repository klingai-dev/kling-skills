"""Local industrial delivery sizes; scale and pad, never crop."""
PRESETS = {"commercial-landscape": {"width": 1920, "height": 1080, "fps": 30},
           "commercial-vertical": {"width": 1080, "height": 1920, "fps": 30}}

def names(): return tuple(PRESETS)

def get(name): return dict(PRESETS[name])
