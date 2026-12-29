# New 2026-12-28 (2.0.0): local platform size presets for the finished short.
"""Platform output presets for local assembly. Local only; no network."""

PRESETS = {
    "douyin": {"width": 1080, "height": 1920, "fps": 30, "label": "抖音 / 快手 竖屏 9:16"},
    "kuaishou": {"width": 1080, "height": 1920, "fps": 30, "label": "快手 竖屏 9:16"},
    "shipinhao": {"width": 1080, "height": 1920, "fps": 30, "label": "视频号 竖屏 9:16"},
    "xiaohongshu": {"width": 1080, "height": 1440, "fps": 30, "label": "小红书 竖版 3:4"},
    "bilibili": {"width": 1920, "height": 1080, "fps": 30, "label": "B站 横屏 16:9"},
}


def names():
    return tuple(PRESETS)


def get(name):
    if name not in PRESETS:
        raise ValueError("平台规格仅支持：" + "、".join(names()) + "。")
    item = PRESETS[name]
    return {"width": item["width"], "height": item["height"], "fps": item["fps"]}
