# Added 2026-12-30 (lighting 2.0.0): offline Kling 4.5 lighting prompt composer and linter.
"""Compose and lint Kling 4.5 Preview lighting prompts. Pure local text work: no network, no credentials."""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import contract  # noqa: E402

# Light type -> (english label, CCT min K, CCT max K). Mirrors references/布光体系.md.
LIGHTS = {
    "逆光": ("backlight", 2800, 3500), "冷色顶光": ("cold top light", 5500, 6500),
    "丁达尔光": ("volumetric Tyndall light", 3200, 4000), "底光": ("under light", 2500, 3200),
    "侧光": ("side light", 3500, 5000), "硬光": ("hard light", 4000, 5500), "柔光": ("soft light", 3000, 4500),
}
LIGHT_WORDS = tuple(LIGHTS) + ("顶光", "主光", "辅光", "轮廓光", "背光", "伦勃朗", "蝴蝶光", "实景光", "窗光", "体积光",
                               "backlight", "rim light", "key light", "fill light", "side light", "top light",
                               "volumetric", "soft light", "hard light", "practical")
DIRECTION_WORDS = ("左", "右", "上方", "下方", "正面", "背后", "身后", "侧", "顶", "底", "斜", "窗外", "画外",
                   "left", "right", "above", "below", "behind", "frontal", "side", "overhead")
COLOR_WORDS = ("暖", "冷", "琥珀", "钨丝", "日光", "月光", "霓虹", "金", "蓝", "白", "绿", "橙",
               "warm", "cool", "amber", "tungsten", "daylight", "moonlight", "neon", "golden", "blue")
END_WORDS = ("结束", "最后", "落幅", "定格", "收在", "收于", "end on", "final frame", "ends on", "ending")
LEGACY = [(re.compile(r"可灵\s*(视频)?\s*4\.0|kling[- ]?(v)?4\.0[- ]?(video|视频)|remix|omni", re.I), "旧视频入口/remix 字样"),
          (re.compile(r"vidu|seedance|veo|sora|runway|hailuo", re.I), "其他模型名称"),
          (re.compile(r"@image_?\d|(?<![构插试贴])图\s*[1-9]\d?(?![\d:：])|<<<|>>>"), "旧式图片占位（4.5 用 @id）"),
          (re.compile(r"<音效>|（音乐）|\(音乐\)|<音乐>"), "旧平台声音标记（请改写为自然语言）"),
          (re.compile(r"\b(negative prompt|--ar|--v)\b", re.I), "其他平台参数写法")]
CLOCK = re.compile(r"\d+(?:\.\d+)?\s*[-–~至到]\s*\d+(?:\.\d+)?\s*(?:s\b|秒)|\d+(?:\.\d+)?\s*(?:s|秒)\s*[-–~至到]", re.I)
KELVIN = re.compile(r"(\d{4,5})\s*K\b")
RATIO = re.compile(r"\b(21:9|16:9|4:3|1:1|3:4|9:16)\b")


def _light_line(label, item):
    parts = [item.get("type", ""), item.get("direction", ""), item.get("quality", "")]
    cct = item.get("cct")
    if cct:
        parts.append(f"{cct}K")
    if item.get("color"):
        parts.append(item["color"])
    if item.get("ratio"):
        parts.append(f"光比{item['ratio']}")
    return f"{label}：" + "，".join(p for p in parts if p) + "。"


def compose(spec):
    """Build a director-mode prompt from a lighting spec dict. Raises ValueError on missing essentials."""
    action = spec.get("action", "text-video")
    if action not in contract.VIDEO_ACTIONS:
        raise ValueError("compose 只用于 4.5 视频：text-video / animate / reference-video。")
    light = spec.get("lighting") or {}
    key = light.get("key") or {}
    if not (key.get("type") and key.get("direction") and (key.get("cct") or key.get("color"))):
        raise ValueError("主光必须写明 type、direction，以及 cct 或 color。")
    shots = spec.get("shots") or []
    if not shots or any(not s.get("action") for s in shots):
        raise ValueError("至少一个镜头，且每镜须有 action。")
    g = spec.get("global") or {}
    out = []
    head = "，".join(x for x in (g.get("genre"), g.get("style")) if x)
    if head:
        out.append(f"{head}。")
    refs = spec.get("references") or []
    if action == "reference-video":
        if not refs:
            raise ValueError("reference-video 需要 references（id + role）。")
        out.append("参考图只用于锁定身份、服装与场景，不作为画面出现，第一帧直接进入剧情：")
        out += [f"@{r['id']}：{r['role']}" for r in refs]
    if action == "animate":
        out.append("从首帧画面直接开始，保持首帧的构图、主光方向与色温不跳变。")
    out.append("【光线设计】")
    out.append(_light_line("主光", key))
    for label, name in (("辅光", "fill"), ("轮廓光", "rim")):
        if light.get(name):
            out.append(_light_line(label, light[name]))
    if light.get("motivation"):
        out.append(f"光源动机：光来自画面中的{light['motivation']}，亮暗关系与之一致。")
    if light.get("atmosphere"):
        out.append(f"空气与质感：{light['atmosphere']}。")
    for i, s in enumerate(shots, 1):
        out.append(f"【镜头{i}】" + "，".join(x for x in (s.get("framing"), s.get("camera")) if x) + "。")
        out.append(s["action"].rstrip("。") + "。")
        if s.get("light_change"):
            out.append(f"光线变化：{s['light_change'].rstrip('。')}，变化由画面内事件引起，过渡连贯不闪烁。")
        if s.get("sound"):
            out.append(f"声音：{s['sound'].rstrip('。')}。")
        if i < len(shots):
            out.append(s.get("cut", "硬切到下一镜，主光方向与色温保持连续。"))
    if spec.get("end_state"):
        out.append(f"结束画面：{spec['end_state'].rstrip('。')}。")
    keep = list(spec.get("keep") or [])
    forbid = list(light.get("forbid") or [])
    tail = []
    if keep:
        tail.append("保持" + "、".join(keep))
    if forbid:
        tail.append("不出现" + "、".join(forbid))
    tail.append("画面无字幕、无文字、无水印，不出现方案之外的光源")
    out.append("；".join(tail) + "。")
    text = "\n".join(out)
    contract.preflight.prompt(text, modern=True)
    return text


def lint(text, action, ref_ids=(), ratio=None):
    """Return {'errors': [...], 'warnings': [...], 'tips': [...]} for a Kling 4.5 / Image 4.0 prompt."""
    errors, warnings, tips = [], [], []
    try:
        contract.preflight.prompt(text, modern=action in contract.VIDEO_ACTIONS)
    except ValueError as exc:
        errors.append(str(exc))
    for pattern, label in LEGACY:
        if pattern.search(text):
            warnings.append(f"检测到{label}，4.5 提示词中应删除或改写。")
    found = [w for w in LIGHT_WORDS if w.lower() in text.lower()]
    if not found:
        errors.append("没有写光型/主光；请至少写明主光类型。")
    if not any(w in text.lower() for w in DIRECTION_WORDS):
        warnings.append("没有写光从哪个方向来（左/右/上方/身后/窗外等）。")
    kelvins = [int(k) for k in KELVIN.findall(text)]
    if not kelvins and not any(w in text.lower() for w in COLOR_WORDS):
        warnings.append("没有色温或光色描述；建议写 K 值并配一个颜色词（如 3200K 暖琥珀）。")
    if kelvins:
        tips.append("模型对 K 值理解不稳定，K 值后请保留颜色词（暖琥珀/冷白/月光蓝）。")
    for name, (_, low, high) in LIGHTS.items():
        for m in re.finditer(re.escape(name) + r"[^。\n]{0,30}?(\d{4,5})\s*K", text):
            k = int(m.group(1))
            if not low - 300 <= k <= high + 300:
                warnings.append(f"{name}写了 {k}K，常用范围是 {low}–{high}K；确认是有意的风格化。")
    distinct = {w for w in LIGHTS if w in text}
    if len(distinct) > 3:
        warnings.append(f"同一条提示词用了 {len(distinct)} 种光型（{'、'.join(sorted(distinct))}），容易互相抵消；每镜建议 ≤3 种。")
    if action in contract.VIDEO_ACTIONS:
        clocks = CLOCK.findall(text)
        if len(clocks) >= 2:
            warnings.append("按秒切分的时间码过多；4.5 更适合按因果与镜头顺序描述，必要时只保留粗略节拍。")
        if not any(w in text.lower() for w in END_WORDS):
            warnings.append("没有写结束画面；建议写清最后一帧的构图与光线状态，便于剪辑衔接。")
        if not re.search(r"字幕|subtitle|文字|text", text, re.I):
            tips.append("可补一句“画面无字幕、无文字”。")
        if re.search(r"无配乐|没有音乐|no music|静音|mute", text, re.I):
            tips.append("接口没有声音开关；“无配乐/静音”只是意图，严格静音需交付前本地去音轨。")
    if action == "animate":
        if RATIO.search(text):
            warnings.append("首尾帧入口画幅跟随首帧，提示词里的画幅写法无效，建议删除。")
        if not re.search(r"首帧|first frame|保持|一致", text, re.I):
            tips.append("建议说明主光方向/色温与首帧一致，避免开场跳光。")
    if action == "reference-video":
        tokens = list(dict.fromkeys(contract.REF_TOKEN.findall(text)))
        if list(ref_ids) and tokens != list(ref_ids):
            errors.append(f"@id 引用 {tokens} 与传图顺序 {list(ref_ids)} 不一致。")
        lines = text.splitlines()
        for rid in tokens:
            line = next((x for x in lines if "@" + rid in x), "")
            if len(line.replace("@" + rid, "").strip(" ：:，,")) < 2:
                errors.append(f"@{rid} 所在行没有写清职责。")
        if not re.search(r"不(作为|出现在)画面|不出现在|not appear|第一帧直接", text, re.I):
            warnings.append("建议写明“参考图不作为画面出现，第一帧直接进入剧情”，并在成片后逐帧检查片头闪板。")
    if ratio and action != "animate" and RATIO.search(text) and RATIO.search(text).group(1) != ratio:
        warnings.append(f"提示词里的画幅与参数 {ratio} 不一致。")
    return {"action": action, "errors": errors, "warnings": warnings, "tips": tips,
            "light_terms": found, "kelvins": kelvins, "chars": len(text),
            "ok_to_preview": not errors, "network_requests": 0}


def main():
    p = argparse.ArgumentParser(description="可灵4.5布光提示词：离线生成与体检（不联网、不读凭据）")
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("compose")
    c.add_argument("--spec", required=True)
    c.add_argument("--out")
    lt = sub.add_parser("lint")
    lt.add_argument("--prompt-file", required=True)
    lt.add_argument("--action", choices=contract.VIDEO_ACTIONS + ("image",), required=True)
    lt.add_argument("--reference-id", action="append", default=[])
    lt.add_argument("--aspect-ratio")
    args = p.parse_args()
    if args.cmd == "compose":
        text = compose(json.loads(Path(args.spec).read_text(encoding="utf-8-sig")))
        if args.out:
            out = Path(args.out)
            if out.exists():
                raise SystemExit("输出文件已存在，请换名，避免覆盖已确认的提示词。")
            out.write_text(text + "\n", encoding="utf-8")
        report = lint(text, json.loads(Path(args.spec).read_text(encoding="utf-8-sig")).get("action", "text-video"))
        print(json.dumps({"prompt": text, "lint": report}, ensure_ascii=False, indent=2))
    else:
        text = Path(args.prompt_file).read_text(encoding="utf-8-sig").strip()
        print(json.dumps(lint(text, args.action, args.reference_id, args.aspect_ratio), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError) as exc:
        sys.exit(str(exc))
