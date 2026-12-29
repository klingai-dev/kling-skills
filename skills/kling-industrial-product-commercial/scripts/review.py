# Modified 2026-12-27: model selection bound into the review; 15-minute confirmation.
# Local review of a single chargeable request. The host obtains consent in the chat.
"""Local review of a single chargeable request. The host obtains consent in the chat."""
import hashlib
import json
import os
import secrets
import time
from pathlib import Path

import account
import commercial
import jobs
import model_access
import preview45 as v45

TTL = 900


def asset_label(media_type, label, source):
    remote = "://" in source
    if remote:
        source = "远程素材#" + digest(source)[:12]
    else:
        source = Path(source).name
    return {"type": media_type, "id": label, "source": source,
            "input_check": "仅校验 HTTPS 地址；可读性、尺寸与内容未联网核实" if remote else "实际本地文件已完整解码校验",
            "visual_qc": "not_run"}


def digest(value):
    encoded = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def preview_path(state):
    return state.with_name(state.name + ".review.json")


def cancel(filename):
    state = jobs.checked_path(filename)
    if not state.parent.exists():
        return {"status": "no_pending_review", "generation_tasks": 0}
    path = preview_path(state)
    with jobs.state_lock(path):
        if state.exists():
            raise ValueError("已有提交记录，请用 collect 查询原单。")
        path.unlink(missing_ok=True)
    return {"status": "cancelled", "generation_tasks": 0}


def fresh(saved):
    t = saved.get("created")
    return type(t) is int and 0 <= time.time() - t < TTL and saved.get("used") is False


def load(path):
    if path.is_symlink():
        raise ValueError("预览记录不可为链接。")
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def handle(args, body, assets, route, api, *, identity=None):
    state = jobs.checked_path(args.state)
    region = args.region
    settings = body["settings"]
    is_image = args.action == "image"
    contents = body.get("contents", [])
    prompt = body.get("prompt") or next((m["text"] for m in contents if m.get("type") == "prompt"), None)
    default_ratio = "沿用边界帧构图" if args.action in ("animate", "frames") else "接口默认（未指定）"
    preview = {
        "status": "dry_run" if args.dry_run else "awaiting_confirmation",
        "dry_run": args.dry_run, "action": args.action, "route": route, "region": region,
        "prompt": prompt, "assets": assets, "inputs": [m["type"] for m in contents] or ["prompt"],
        "settings": settings, "aspect_ratio": settings.get("aspect_ratio", default_ratio),
        "resolution": settings.get("resolution", "接口默认（未指定）"),
        "planned_tasks": 1, "generation_tasks": 0,
        "billing_type": "可灵 B 端图片生成，1 张" if is_image else "可灵 B 端视频生成，1 段",
    }
    if not is_image:
        preview["duration_seconds"] = settings.get("duration", "接口默认（未指定）")
    preview["model"] = route.rsplit("/", 1)[1]
    if args.action in model_access.ACTIONS:
        preview["model_selection"] = args.model_selection
    preview["commercial_gate"] = getattr(args, "commercial_binding", {})
    v45.describe(preview, body, args)
    return confirm(args, body, assets, route, api, preview, identity)


def confirm(args, body, assets, route, api, preview, selection_identity=None):
    key_for_check, _ = account.snapshot()
    if key_for_check and key_for_check in json.dumps([body, assets], ensure_ascii=False):
        raise ValueError("输入包含当前凭据，未展示或提交。")
    if args.dry_run:
        return preview
    state = jobs.checked_path(args.state)
    area = args.region
    if area != account.region():
        raise ValueError("预览区域已变更，请重新预览。")
    key, source = account.snapshot()
    if selection_identity is not None and selection_identity != (key, source):
        raise ValueError("账号已变更，请按当前账号重新预览。")
    if key and key in json.dumps(body, ensure_ascii=False):
        raise ValueError("输入中包含当前凭据，未提交。")
    # Bind the actual route and explicit/auto intent. A changed model always needs a new review.
    choice = preview.get("model_selection", {}).get("mode", "fixed")
    mark = digest([account.USER_AGENT, str(state), area, route, args.action, body, assets, choice])
    cred = jobs.key_hash(key) if key else None
    path = preview_path(state)
    state.parent.mkdir(parents=True, exist_ok=True)
    with jobs.state_lock(path):
        if state.exists():
            raise FileExistsError(state)
        saved = load(path)
        base_same = (fresh(saved) and saved.get("fingerprint") == mark
                     and saved.get("source") == source)
        same = base_same and saved.get("credential") == cred
        if args.submit_approved is None:
            if not same:
                saved = {"id": secrets.token_hex(16), "created": int(time.time()), "used": False,
                         "fingerprint": mark, "region": area, "credential": cred, "source": source,
                         "release": account.USER_AGENT}
                jobs.save(path, saved)
            preview.update(review_id=saved["id"], expires_at_unix=saved["created"] + TTL,
                           needs_bind=not bool(key))
            return preview
        # Binding or changing credentials always requires a fresh account-bound preview.
        if not same:
            raise ValueError("预览已失效或与本次请求不符，请重新预览并确认。")
        if not args.submit_approved or saved.get("id") != args.submit_approved:
            raise ValueError("预览已失效或与本次请求不符，请重新预览并确认。")
        if not key:
            raise ValueError("请先完成可灵账号绑定，再继续这次确认过的生成。")
        if args.action in model_access.ACTIONS and choice == "auto":
            current = model_access.selection(args, area, (key, source))
            if (current["access_45"] == "granted") != (route in v45.ROUTES.values()):
                raise ValueError("当前默认模型已变化，请重新预览并确认。")
        if not fresh(saved) or account.snapshot() != (key, source) or account.region() != area:
            raise ValueError("预览已超时或账号已变更，请重新确认。")
        # Re-run the business gate at actual approved submission; source/plan edits revoke approval.
        current_gate = commercial.gate(args.commercial_plan, args.shot_id, args)
        if current_gate != getattr(args, "commercial_binding", None):
            raise ValueError("商业计划或来源文件在审批期间变化，请重新预览。")
        saved["used"] = True
        jobs.save(path, saved)
        return jobs.submit_once(api, route, key, body, args, area, identity=(key, source))
