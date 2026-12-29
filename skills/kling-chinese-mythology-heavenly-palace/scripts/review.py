"""Local review of a single chargeable request. The host obtains consent in the chat."""
import hashlib
import json
import secrets
import time
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import account
import jobs

REVIEW_TTL_SECONDS = 15 * 60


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


def read_preview(path):
    if not path.exists():
        return {}
    saved = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(saved, dict) or not {'fingerprint', 'used', 'id'} <= saved.keys():
        raise ValueError('预览路径已被其他文件占用，拒绝覆盖或撤销。')
    return saved


def cancel(filename):
    state = Path(filename).resolve()
    if not state.parent.exists():
        return {"status": "no_pending_review", "generation_tasks": 0}
    path = preview_path(state)
    with jobs.state_lock(path):
        if state.exists():
            raise ValueError("已有提交记录，请用 collect 查询原单。")
        read_preview(path)
        path.unlink(missing_ok=True)
    return {"status": "cancelled", "generation_tasks": 0}


def handle(args, body, assets, route, api):
    state = Path(args.state).resolve()
    region = account.region()
    settings = body["settings"]
    is_image = args.action == "image"
    contents = body.get("contents", [])
    prompt = body["prompt"] if "prompt" in body else contents[0]["text"]
    default_ratio = "跟随首帧" if args.action in ("animate", "animate45", "frames") else "接口默认（未指定）"
    ledger = next((item for item in assets if item['type'] == 'production_ledger'), None)
    preview = {
        "status": "dry_run" if args.dry_run else "awaiting_confirmation",
        "dry_run": args.dry_run, "action": args.action, "route": route, "region": region,
        "prompt": prompt, "assets": assets, "inputs": [m["type"] for m in contents] or ["prompt"],
        "settings": settings, "aspect_ratio": settings.get("aspect_ratio", default_ratio),
        "resolution": settings.get("resolution", "接口默认（未指定）"),
        "planned_tasks": 1, "generation_tasks": 0, "billing_known": False,
        "estimated_amount": None, "fee_notice": "可能扣费，费用金额未知，以原任务实际账单为准。",
        "billing_type": "可灵图片生成，1 张" if is_image else "可灵视频生成，1 段",
    }
    if ledger:
        preview.update(project=ledger['source'], shot_id=ledger['id'], project_sha256=ledger['sha256'])
    if not is_image:
        preview["duration_seconds"] = settings.get("duration", "接口默认（未指定）")
    if args.dry_run:
        return preview

    key, _ = account.key_and_source()
    key_hash = hashlib.sha256(key.encode()).hexdigest() if key else None
    fingerprint = digest([account.USER_AGENT, str(state), region, route, args.action, body, assets])
    path = preview_path(state)
    state.parent.mkdir(parents=True, exist_ok=True)
    with jobs.state_lock(path):
        if state.exists():
            raise FileExistsError(state)
        saved = read_preview(path)
        now = int(time.time() * 1000)
        created = saved.get('created_ms')
        window = REVIEW_TTL_SECONDS * 1000
        fresh = (type(created) is int and 0 <= now - created < window
                 and saved.get('expires_at_ms') == created + window)
        # Missing credentials are a distinct preview context, never a wildcard.
        matches = (fresh and saved.get('fingerprint') == fingerprint
                   and saved.get('credential') == key_hash and saved.get('used') is False)
        if args.submit_approved is None:
            if not matches:
                saved = {'id': secrets.token_hex(16), 'fingerprint': fingerprint,
                         'credential': key_hash, 'used': False,
                         'created_ms': now, 'expires_at_ms': now + window}
                jobs.save(path, saved)
            preview.update(review_id=saved['id'], expires_at_ms=saved['expires_at_ms'],
                           review_ttl_seconds=REVIEW_TTL_SECONDS, credential_present=bool(key))
            return preview

        if saved.get('used'):
            raise ValueError('本次确认已使用，请核对原任务记录。')
        if not matches or saved.get('id') != args.submit_approved:
            raise ValueError('预览已失效、超过15分钟或与本次请求／账号不符。请重新展示完整预览，等待用户确认。')
        if not key:
            raise ValueError('请先绑定可灵账号，再重新预览并取得本次确认。')
        saved["used"] = True
        jobs.save(path, saved)
        return jobs.submit_once(api, route, key, body, args, region, ledger=ledger)
