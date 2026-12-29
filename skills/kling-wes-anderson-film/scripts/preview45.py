# Modified 2026-12-27: Kling 4.5 Preview for text-to-video and first/last-frame video.
"""Kling 4.5 Preview: region policy, input checks and preview wording."""
MODEL = "kling-4.5-preview"
LEGACY = "kling-4.0"
ALIASES = {"4.5": MODEL, "4.5-preview": MODEL, MODEL: MODEL, "4.0": LEGACY, LEGACY: LEGACY}
ROUTES = {
    "text-video": "/text-to-video/kling-4.5-preview",
    "animate": "/image-to-video/kling-4.5-preview",
}


def choose(args, region, legacy):
    """Do not route an explicit model request to a different region/version."""
    requested = getattr(args, "model", None)
    auto = requested in (None, "auto")
    access = getattr(args, "model_selection", {}).get("access_45", "unknown")
    eligible = region == "cn" and args.action in ROUTES and access == "granted"
    model = (MODEL if eligible else LEGACY) if auto else ALIASES[requested]
    if model == MODEL:
        if access == "denied":
            raise ValueError("当前账号没有此项 4.5 权限，未提交。")
        if region != "cn":
            raise ValueError("4.5 Preview 仅接入北京区，不跨区提交，也不自动改用 4.0。")
        if args.action not in ROUTES:
            raise ValueError("4.5 Preview 仅支持文生视频和图生视频（首帧/可选尾帧）。")
        return ROUTES[args.action]
    if auto and args.action in ("text-video", "animate"):
        issue = None
        if getattr(args, "resolution", None) == "480p" or getattr(args, "prompt_mode", None):
            issue = "480p 样片和提示词模式需要 4.5"
        elif getattr(args, "aspect_ratio", None) == "adaptive":
            issue = "4.0 不支持自适应画幅"
        elif (getattr(args, "duration", None) or 0) > 30:
            issue = "4.0 单段最长 30 秒"
        if issue:
            raise ValueError("当前默认使用 4.0。" + issue + "。请确认调整方案后重新预览，未提交。")
    if getattr(args, "resolution", None) not in (None, "1080p") or getattr(args, "prompt_mode", None):
        raise ValueError("本包 4.0 不支持 480p 样片和 4.5 提示词模式。")
    if getattr(args, "aspect_ratio", None) == "adaptive":
        raise ValueError("adaptive 只适用于本包的 4.5 Preview 文生视频。")
    return legacy[args.action]


def validate_prompt(text):
    # Match the mixed-language budget without rounding at the boundary.
    ascii_count = sum(c.isascii() for c in text)
    if ascii_count * 22 + (len(text) - ascii_count) * 52 > 52000 * 22:
        raise ValueError("提示词超过 4.5 长度预算：英文字符数/52000 + 非英文字符数/22000 不得超过 1。")


def frame_dimensions(buf):
    if (buf.startswith(b"\x89PNG\r\n\x1a\n") and len(buf) >= 33
            and buf[8:16] == b"\x00\x00\x00\rIHDR"):
        return int.from_bytes(buf[16:20], "big"), int.from_bytes(buf[20:24], "big")
    if buf.startswith(b"\xff\xd8"):
        pos = 2
        while pos < len(buf) and buf[pos] == 255:
            while pos < len(buf) and buf[pos] == 255:
                pos += 1
            if pos + 3 > len(buf):
                break
            marker = buf[pos]
            pos += 1
            if marker in (0xD9, 0xDA):
                break
            if marker == 0x01 or 0xD0 <= marker <= 0xD8:
                continue
            length = int.from_bytes(buf[pos:pos + 2], "big")
            if length < 2 or pos + length > len(buf):
                break
            if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC) and length >= 8:
                return int.from_bytes(buf[pos + 5:pos + 7], "big"), int.from_bytes(buf[pos + 3:pos + 5], "big")
            pos += length
    raise ValueError("无法读取边界帧尺寸，请换用有效的 PNG 或 JPEG。")


def validate_frame(data):
    w, h = frame_dimensions(data)
    if min(w, h) < 300 or 2 * max(w, h) > 5 * min(w, h):
        raise ValueError(f"边界帧为 {w}×{h}，宽、高均需至少 300px，宽高比限 2:5 至 5:2。")


def settings_for(args, modern):
    duration = args.duration
    hi = 45 if modern else 30
    if duration is not None and not 3 <= duration <= hi:
        raise ValueError(f"当前模型视频时长须为 3–{hi} 秒的整数。")
    settings = {}
    if modern:
        settings.update(resolution="1080p", prompt_mode="director")
    elif args.action in ("text-video", "animate") and duration is None:
        duration = 5
    if duration is not None:
        settings["duration"] = duration
    if args.action == "text-video":
        settings["aspect_ratio"] = args.aspect_ratio or ("adaptive" if modern else "16:9")
    return settings


def describe(preview, body, args):
    if preview.get("model") != MODEL:
        return
    cfg = body["settings"]
    if "duration" not in cfg:
        preview["duration_seconds"] = "优先识别提示词，未识别则按 30 秒生成并计费"
    if args.action == "animate":
        preview["aspect_ratio"] = "跟随首帧"
    elif cfg.get("aspect_ratio") == "adaptive":
        preview["aspect_ratio"] = "adaptive：优先识别提示词，未识别则用 16:9"
    preview["stage"] = "direct_final"
    preview["billing_type"] = "可灵 B 端视频生成（Kling 4.5 Preview，1080p），1 段"
