# New 2026-12-27: local output presets for finished film output.
# Modified 2026-12-28 (kling-zhang-yimou-style-film 2.1.0): cinema, widescreen and vertical presets added.
"""Output presets for local film assembly. Local only; no network."""

PRESETS = {
    "cinema": {"width": 1920, "height": 1080, "fps": 24, "label": "电影横屏 16:9 24fps"},
    "widescreen": {"width": 2160, "height": 1080, "fps": 24, "label": "银幕宽屏 2:1 24fps"},
    "vertical": {"width": 1080, "height": 1920, "fps": 30, "label": "竖屏短剧 9:16 30fps"},
    "douyin": {"width": 1080, "height": 1920, "fps": 30, "label": "抖音 竖屏 9:16"},
    "kuaishou": {"width": 1080, "height": 1920, "fps": 30, "label": "快手 竖屏 9:16"},
    "shipinhao": {"width": 1080, "height": 1920, "fps": 30, "label": "视频号 竖屏 9:16"},
    "xiaohongshu": {"width": 1080, "height": 1440, "fps": 30, "label": "小红书 竖版 3:4"},
    "bilibili": {"width": 1920, "height": 1080, "fps": 30, "label": "B站 横屏 16:9"},
}


def names():
    return tuple(PRESETS)


def get(name):
    if name not in PRESETS:
        raise ValueError("输出规格仅支持：" + "、".join(names()) + "。")
    item = PRESETS[name]
    return {"width": item["width"], "height": item["height"], "fps": item["fps"]}
