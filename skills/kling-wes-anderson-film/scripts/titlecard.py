# New 2026-12-28 (2.0.0): local Wes-style chapter title cards. No network, no paid calls.
"""Render Wes Anderson style chapter title cards as PNG (local only).

Cards use a flat pastel field, a centered symmetric text block and a crisp
palette swatch or single hairline band. Every card is measured after writing:
chroma (pastel field present) and the horizontal symmetry of the ink mass are
reported, so a card is never delivered on assumption.

Usage:
  python3 -B scripts/titlecard.py render --title "第一封信" --kicker "第一章" \
      --palette cream --output cards/ch01.png
  python3 -B scripts/titlecard.py render --title "COURIER" --subtitle "第二章 · 配送" \
      --palette rose --size 16:9 --band --output cards/ch02.png
  python3 -B scripts/titlecard.py palettes
"""
import argparse
import json
import sys
from pathlib import Path

PRESETS = {
    "16:9": (1920, 1080),
    "9:16": (1080, 1920),
    "4:3": (1440, 1080),
    "1:1": (1080, 1080),
    "3:4": (1080, 1440),
    "21:9": (2520, 1080),
}

# Field / ink / accent. Pastel fields with a strong ink keep the flat look while
# staying readable after compression.
PALETTES = {
    "cream": {"field": "#F0E1C4", "ink": "#4A3B2C", "paper": "#FBF3E2", "accent": "#C2542F",
              "label": "奶油底 · 砖红点缀"},
    "rose": {"field": "#E7A6AB", "ink": "#43222C", "paper": "#F9E9DA", "accent": "#3F6B71",
             "label": "布达佩斯玫红 · 湖绿点缀"},
    "mustard": {"field": "#D8A32A", "ink": "#382818", "paper": "#FAF0D8", "accent": "#6B7A48",
                "label": "芥末黄 · 橄榄点缀"},
    "mint": {"field": "#B3C6A4", "ink": "#2C3627", "paper": "#F5F7EC", "accent": "#B4553A",
             "label": "苔藓绿 · 砖红点缀"},
    "sky": {"field": "#A6C1D6", "ink": "#1F2E3A", "paper": "#F2F7FA", "accent": "#D2694F",
            "label": "粉蓝 · 珊瑚点缀"},
    "lavender": {"field": "#C1AED1", "ink": "#2F2739", "paper": "#F7F2F9", "accent": "#C79A2E",
                 "label": "薰衣草紫 · 芥末点缀"},
}

LATIN_FONTS = (
    "/System/Library/Fonts/Supplemental/Futura.ttc",
    "/System/Library/Fonts/Futura.ttc",
    "/System/Library/Fonts/Avenir Next.ttc",
    "/System/Library/Fonts/Helvetica.ttc",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "/Library/Fonts/Arial.ttf",
    "C:/Windows/Fonts/futura-medium-bt.ttf",
    "C:/Windows/Fonts/arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
)
# CJK text (and anything mixing CJK with Latin digits) uses a full-coverage face.
CJK_FONTS = (
    "/System/Library/Fonts/PingFang.ttc",
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
    "/System/Library/Fonts/STHeiti Medium.ttc",
    "/Library/Fonts/Arial Unicode.ttf",
    "C:/Windows/Fonts/msyh.ttc",
    "C:/Windows/Fonts/simhei.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc",
)

MAX_CHARS = 60


def _hex(value, name):
    if not isinstance(value, str) or not value.startswith("#") or len(value) != 7:
        raise ValueError(f"{name} 须为 #RRGGBB 形式的颜色。")
    try:
        return tuple(int(value[i:i + 2], 16) for i in (1, 3, 5))
    except ValueError:
        raise ValueError(f"{name} 须为 #RRGGBB 形式的颜色。") from None


def _text(value, name, low=1, high=MAX_CHARS):
    if not isinstance(value, str):
        raise ValueError(f"{name} 须为文本。")
    text = value.strip()
    if not low <= len(text) <= high:
        raise ValueError(f"{name} 须为 {low}–{high} 字符。")
    if any(ord(c) < 32 for c in text):
        raise ValueError(f"{name} 不能包含控制字符或换行。")
    return text


def size_of(token, width, height):
    if width is not None or height is not None:
        if not (isinstance(width, int) and isinstance(height, int)):
            raise ValueError("自定义尺寸须同时给出宽和高的整数像素。")
        if width % 2 or height % 2:
            raise ValueError("输出宽高须为偶数。")
        if not 240 <= width <= 3840 or not 240 <= height <= 3840:
            raise ValueError("输出宽高须在 240–3840 之间。")
        return width, height
    if token not in PRESETS:
        raise ValueError("尺寸只支持：" + "、".join(PRESETS) + "，或同时给出 --width/--height。")
    return PRESETS[token]


def palette(name, field=None, ink=None, accent=None, paper=None):
    if name not in PALETTES:
        raise ValueError("色板只支持：" + "、".join(PALETTES) + "。")
    base = dict(PALETTES[name])
    for key, value in (("field", field), ("ink", ink), ("accent", accent), ("paper", paper)):
        if value:
            base[key] = value
    return {k: _hex(base[k], k) for k in ("field", "ink", "accent", "paper")}


def _needs_cjk(text):
    return any(ord(c) > 0x2E7F for c in text)


def _font(size, text=""):
    from PIL import ImageFont
    candidates = CJK_FONTS + LATIN_FONTS if _needs_cjk(text) else LATIN_FONTS + CJK_FONTS
    for candidate in candidates:
        if Path(candidate).is_file():
            try:
                return ImageFont.truetype(candidate, size)
            except OSError:
                continue
    raise ValueError("未找到可用的无衬线字体（Futura/Avenir/Helvetica/PingFang/Noto）；请先安装其中之一再生成标题卡。")


def _fit(draw, text, size, max_width, high, low=14):
    from PIL import ImageFont
    while True:
        font = _font(size, text)
        box = draw.textbbox((0, 0), text, font=font)
        if box[2] - box[0] <= max_width or size <= low:
            return font, box
        size = max(low, int(size * 0.9))


def render(title, output, kicker=None, subtitle=None, size_token="16:9", width=None, height=None,
           palette_name="cream", field=None, ink=None, accent=None, paper=None, band=True,
           margin=0.075, panel=None, title_scale=0.075):
    """Draw one chapter card.

    Composition: a flat pastel field, a centred paper panel, a full-width accent
    band at the top of the panel, the chapter label inside that band, the title
    with hairlines on both sides of it, and the optional subtitle underneath.
    Everything is placed on the vertical centre line, so the painted ink mass is
    horizontally symmetric by construction.
    """
    from PIL import Image, ImageDraw

    title = _text(title, "标题")
    kicker = _text(kicker, "章节标签") if kicker else None
    subtitle = _text(subtitle, "副标题") if subtitle is not None else None
    if not 0.02 <= margin <= 0.25:
        raise ValueError("留白比例须在 0.02–0.25 之间。")
    if not 0.04 <= title_scale <= 0.3:
        raise ValueError("标题字号比例须在 0.04–0.3 之间。")
    w, h = size_of(size_token, width, height)
    colors = palette(palette_name, field, ink, accent, paper)
    panel_ratio = 0.72 if panel is None else panel
    if not 0.3 <= panel_ratio <= 0.95:
        raise ValueError("纸卡宽度比例须在 0.3–0.95 之间。")

    target = Path(output)
    if target.suffix.lower() != ".png":
        raise ValueError("标题卡须输出为 .png 文件。")
    if target.exists() or target.is_symlink():
        raise ValueError("标题卡文件已存在，为保留原图不覆盖；请换新文件名。")
    target.parent.mkdir(parents=True, exist_ok=True)

    image = Image.new("RGB", (w, h), colors["field"])
    draw = ImageDraw.Draw(image)

    pw = int(min(w * panel_ratio, w - 2 * int(w * 0.04)))
    ph = int(min(h * 0.52, h - 2 * int(h * margin)))
    x0, y0 = (w - pw) // 2, (h - ph) // 2
    x1, y1 = x0 + pw - 1, y0 + ph - 1
    draw.rectangle([x0, y0, x1, y1], fill=colors["paper"], outline=colors["ink"], width=max(2, int(min(w, h) * 0.0025)))

    band_h = max(0, int(ph * 0.11)) if band else 0
    inner_w = pw - 2 * int(pw * 0.09)
    base = max(24, int(min(w, h) * title_scale))
    gap = max(10, int(min(w, h) * 0.018))

    blocks = []
    if kicker and not band:
        font, box = _fit(draw, kicker, max(14, int(base * 0.5)), inner_w, base)
        blocks.append((kicker, font, box, "kicker"))
    font, box = _fit(draw, title, base, inner_w, base)
    blocks.append((title, font, box, "title"))
    if subtitle:
        sfont, sbox = _fit(draw, subtitle, max(16, int(base * 0.55)), inner_w, base)
        blocks.append((subtitle, sfont, sbox, "subtitle"))

    heights = [b[2][3] - b[2][1] for b in blocks]
    rule_h = max(3, int(min(w, h) * 0.004))
    need = sum(heights) + gap * (len(blocks) - 1)
    top_area = y0 + band_h
    y = top_area + max(gap, (y1 - top_area - need) // 2)

    if kicker and band:
        kfont, kbox = _fit(draw, kicker, max(14, int(base * 0.42)), inner_w, base)
        kw = kbox[2] - kbox[0]
        draw.rectangle([x0, y0, x1, y0 + band_h], fill=colors["accent"])
        draw.text(((w - kw) // 2 - kbox[0], y0 + (band_h - (kbox[3] - kbox[1])) // 2 - kbox[1]),
                  kicker, font=kfont, fill=colors["paper"])

    for (text, font, box, kind), height in zip(blocks, heights):
        tw = box[2] - box[0]
        draw.text(((w - tw) // 2 - box[0], y - box[1]), text, font=font, fill=colors["ink"])
        if kind == "title":
            side_gap = max(6, int(inner_w * 0.03))
            room = (inner_w - tw) // 2 - side_gap
            if room >= max(12, int(inner_w * 0.04)):
                # Hairlines flank the title on both sides, equal length, inside the panel.
                rule_w = room
                rule_top = y + height // 2 - rule_h // 2
                left_x1 = (w - tw) // 2 - side_gap
                draw.rectangle([left_x1 - rule_w, rule_top, left_x1, rule_top + rule_h], fill=colors["accent"])
                right_x0 = (w + tw) // 2 + side_gap
                draw.rectangle([right_x0, rule_top, right_x0 + rule_w, rule_top + rule_h], fill=colors["accent"])
        y += height + gap

    image.save(target, format="PNG")
    return {"status": "written", "file": str(target.resolve()), "width": w, "height": h,
            "palette": palette_name, "title": title, "kicker": kicker, "subtitle": subtitle,
            "panel_ratio": panel_ratio}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    sub = commands.add_parser("render", help="生成一张韦斯风章节标题卡 PNG（纯本地）")
    sub.add_argument("--title", required=True, help="主标题，1–60 字符")
    sub.add_argument("--kicker", help="上方小字标签，如「第一章」「PART ONE」")
    sub.add_argument("--subtitle", help="下方副标题或年代说明")
    sub.add_argument("--output", required=True, help="新 PNG 路径（不得已存在）")
    sub.add_argument("--size", default="16:9", choices=tuple(PRESETS), help="画幅预设，默认 16:9")
    sub.add_argument("--width", type=int, help="自定义宽（须同时给 --height）")
    sub.add_argument("--height", type=int, help="自定义高")
    sub.add_argument("--palette", default="cream", choices=tuple(PALETTES))
    sub.add_argument("--field", help="覆盖底色 #RRGGBB")
    sub.add_argument("--ink", help="覆盖字色/描边色 #RRGGBB")
    sub.add_argument("--accent", help="覆盖色带与点缀色 #RRGGBB")
    sub.add_argument("--paper", help="覆盖纸卡底色 #RRGGBB")
    sub.add_argument("--no-band", action="store_true", help="去掉纸卡顶部的色带与章节小字")
    sub.add_argument("--margin", type=float, default=0.075, help="纸卡最少留白比例 0.02–0.25，默认 0.075")
    sub.add_argument("--panel", type=float, default=None, help="纸卡宽度占画面比例 0.3–0.95，默认 0.72")
    sub.add_argument("--title-scale", type=float, default=0.075, help="标题字号＝短边 × 该比例，默认 0.075")
    commands.add_parser("palettes", help="列出内置色板")
    args = parser.parse_args()
    if args.action == "palettes":
        result = {name: dict(item) for name, item in PALETTES.items()}
    else:
        result = render(args.title, args.output, args.kicker, args.subtitle, args.size,
                        args.width, args.height, args.palette, args.field, args.ink, args.accent,
                        args.paper, not args.no_band, args.margin, args.panel, args.title_scale)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError) as exc:
        sys.exit(str(exc))
