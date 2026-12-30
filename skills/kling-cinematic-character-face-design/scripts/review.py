# 2026-12-29: single-use scoped confirmation with price, access and draft provenance.
import time
import video45 as v45
"""Local review of a single chargeable request. The host obtains consent in the chat."""
import hashlib
import json
import secrets
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import account
import jobs


def asset_label(media_type, label, source):
    if "://" in source:
        uri = urlsplit(source)
        source = urlunsplit((uri.scheme, uri.netloc, uri.path, "", ""))
    return {"type": media_type, "id": label, "source": source}


def digest(value):
    encoded = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def preview_path(state):
    return state.with_name(state.name + ".review.json")


def cancel(filename):
    state = Path(filename).resolve()
    if not state.parent.exists():
        return {"status": "no_pending_review", "generation_tasks": 0}
    path = preview_path(state)
    with jobs.state_lock(path):
        if state.exists():
            raise ValueError("已有提交记录，请用 collect 查询原单。")
        path.unlink(missing_ok=True)
    return {"status": "cancelled", "generation_tasks": 0}


def handle(args, body, assets, route, api):
    state = Path(args.state).resolve()
    region = account.region()
    settings = body["settings"]
    is_image = args.action == "image"
    contents = body.get("contents", [])
    prompt = body["prompt"] if "prompt" in body else (contents[0]["text"] if contents else None)
    default_ratio = "沿用边界帧构图" if args.action in ("animate", "frames") else "接口默认（未指定）"
    preview = {
        "status": "dry_run" if args.dry_run else "awaiting_confirmation",
        "dry_run": args.dry_run, "action": args.action, "route": route, "region": region,
        "prompt": prompt, "assets": assets, "inputs": [m["type"] for m in contents] or ["prompt"],
        "settings": settings, "aspect_ratio": settings.get("aspect_ratio", default_ratio),
        "resolution": settings.get("resolution", "接口默认（未指定）"),
        "planned_tasks": 1, "generation_tasks": 0,
        "billing_type": "可灵图片生成，1 张" if is_image else "可灵视频生成，1 段",
    }
    if not is_image:
        preview["duration_seconds"] = settings.get("duration", "接口默认（未指定）")
    v45.annotate(preview,args,route,body)
    if args.dry_run:
        return preview

    key, _ = account.key_and_source()
    key_hash = hashlib.sha256(key.encode()).hexdigest() if key else None
    fingerprint = digest([account.USER_AGENT, str(state), region, route, args.action, body, assets, preview.get("access"), preview.get("account_estimate"),preview.get("public_price_reference")])
    path = preview_path(state)
    state.parent.mkdir(parents=True, exist_ok=True)
    with jobs.state_lock(path):
        if state.exists():
            raise FileExistsError(state)
        saved = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        same_request = saved.get("fingerprint") == fingerprint and 0 <= time.time()-saved.get("created",0)<900
        if args.submit_approved is None:
            if not same_request or saved.get("credential") != key_hash or saved.get("used"):
                saved = {"created": int(time.time()), "id": secrets.token_hex(16), "fingerprint": fingerprint,
                         "credential": key_hash, "used": False}
                jobs.save(path, saved)
            preview.update(review_id=saved["id"],review_expires_unix=saved["created"]+900)
            return preview

        if saved.get("used"):
            raise ValueError("本次确认已使用，请核对原任务记录。")
        account_changed = saved.get("credential") != key_hash
        if not same_request or saved.get("id") != args.submit_approved or account_changed:
            raise ValueError("预览已失效或与本次请求不符。请重新展示完整预览，等待用户确认。")
        if not key:
            raise ValueError("请先绑定可灵账号，再继续这次确认过的生成。")
        args.review_until=saved['created']+900
        v45.need(account.region()==region and account.key_and_source()[0]==key and route==v45.route(args),'账号或模型变化，需新预览')
        if args.action==v45.FINAL:
            v45.reserve(args,api,key)
        saved["used"] = True
        jobs.save(path, saved)
        return jobs.submit_once(api, route, key, body, args, region)
