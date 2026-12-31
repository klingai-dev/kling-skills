# 2026-12-30: release adaptation, kling-storyboard-sketch-previs
# Modified 2026-12-29: current flat Kling4.5 and Image4.0 reference-count budgets; no legacy v1 video.
"""Offline request validation; no discovery calls, fallback models or remix API."""
import base64
import json
import re
import time
from pathlib import Path

import preflight

ROUTES = {"image": "/image-generation/kling-4.0"}
VIDEO_ACTIONS = ()
IMAGE_RATIOS = ("21:9", "16:9", "4:3", "1:1", "3:4", "9:16", "3:2", "2:3")
IMAGE_PROMPT_BUDGETS = {"ordinary": (50000, 21000), "many_references": (10000, 4200)}
REF_ID = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,63}\Z")
REF_TOKEN = re.compile(r"@([A-Za-z][A-Za-z0-9_-]{0,63})")


def image_value(raw):
    """HTTPS is syntax-only offline; base64 and files are fully decoded locally."""
    if raw.startswith("https://"):
        preflight.public_url(raw)
        return raw, {"source": raw, "sha256": preflight.digest(raw), "hash_kind": "url_string",
                     "input_check": "HTTPS地址语法通过；远端内容/尺寸/可读性未联网检查", "visual_qc": "not_run"}
    if "://" in raw:
        raise ValueError("远程图片只接受公开 HTTPS。")
    if raw.startswith("base64:"):
        try:
            data = base64.b64decode(raw[7:], validate=True)
        except (ValueError, TypeError):
            raise ValueError("图片 base64 无效。") from None
        label = "内嵌base64图片"
    else:
        path = Path(raw)
        if path.is_symlink() or not path.is_file() or path.suffix.lower() not in (".png", ".jpg", ".jpeg"):
            raise ValueError("本地图片须为非链接 PNG/JPEG 文件。")
        if not 0 < path.stat().st_size <= 30 * 1024**2:
            raise ValueError("图片须为 30MB 以内。")
        data, label = path.read_bytes(), str(path.resolve())
    measured = preflight.image_bytes(data)
    return base64.b64encode(data).decode("ascii"), {"source": label, "sha256": preflight.bytes_hash(data),
            "hash_kind": "content", "input_check": "实际本地完整解码通过", "measured": measured, "visual_qc": "not_run"}


def references(args, prompt, limit, require_ids):
    raws = getattr(args, "reference", []) or []
    ids = getattr(args, "reference_id", []) or []
    roles = getattr(args, "reference_role", []) or []
    if not 1 <= len(raws) <= limit:
        raise ValueError(f"本入口参考图片须为 1–{limit} 张。")
    if require_ids:
        if len(ids) != len(raws) or len(roles) != len(raws):
            raise ValueError("每张多图参考必须提供 id 和独立职责。")
        if any(not REF_ID.fullmatch(x) for x in ids) or len(set(ids)) != len(ids):
            raise ValueError("参考 id 必须为唯一字母开头标识。")
        if any(not x.strip() for x in roles):
            raise ValueError("每张参考图职责不能为空。")
        tokens = list(dict.fromkeys(REF_TOKEN.findall(prompt)))
        if tokens != ids:
            raise ValueError("提示词须按传图顺序 @id 引用每图，无缺失或未知引用。")
        if any(not any(re.match(r'^\s*@' + re.escape(label) + r'(?![A-Za-z0-9_-])', line)
                       and REF_TOKEN.findall(line) == [label] and role.strip() in line
                       for line in prompt.splitlines()) for label, role in zip(ids, roles)):
            raise ValueError("提示词须按传图顺序逐行以 @id 开头，单行只标一个id并写明该图职责；CLI声明不能替代。")
    else:
        ids = [f"ref{i}" for i in range(1, len(raws) + 1)]
        roles = ["图片参考"] * len(raws)
    return list(zip(raws, ids, roles))


def build(args, materials):
    action = args.action
    if action not in ROUTES:
        raise ValueError("本包不提供旧视频 remix；参考片分析后重新拍摄。")
    prompt = Path(args.prompt_file).read_text(encoding="utf-8-sig").strip()
    preflight.prompt(prompt, modern=action in VIDEO_ACTIONS)
    if action == "image":
        ratio = getattr(args, "aspect_ratio", "1:1")
        if ratio not in IMAGE_RATIOS:
            raise ValueError("不支持的图片画幅。")
        # Package boundary, NOT API maximum: official Image4.0 also has series/n>1/4k/8k/auto.
        s = {"result_type": "single", "n": 1, "resolution": "2k", "aspect_ratio": ratio}
        refs = getattr(args, "reference", []) or []
        if len(refs) > 10:
            raise ValueError("Kling 4.0 图片最多 10 张参考图。")
        budget = IMAGE_PROMPT_BUDGETS["many_references" if len(refs) >= 8 else "ordinary"]
        preflight.prompt_budget(prompt, *budget)
        items = references(args, prompt, 10, True) if refs else []
    contents = [{"type": "prompt", "text": prompt}]
    for index, (raw, label, role) in enumerate(items):
        value, material = image_value(raw)
        typ = "refer_image"
        contents.append({"type": typ, "id": label, "url": value})
        material.update(type=typ, id=label, responsibility=role)
        materials.append(material)
    return {"contents": contents, "settings": s}
