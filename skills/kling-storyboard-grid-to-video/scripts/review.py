# 2026-12-30: release adaptation, kling-storyboard-grid-to-video
# Modified 2026-12-29: exact 4.5/material/region/account/quotation authorization, zero remote preview.
"""Host must show the whole preview and obtain explicit authorization in the NEXT user turn."""
import json
import secrets
import time

import account
import contract
import jobs
import preflight
import pricing

TTL = 900


def digest(value):
    return preflight.digest(value)


def preview_path(state):
    return state.with_name(state.name + ".review.json")


def cancel(filename):
    state = jobs.checked_path(filename)
    if not state.parent.exists():
        return {"status": "no_pending_review", "generation_tasks": 0}
    path = preview_path(state)
    with jobs.state_lock(path):
        if state.exists():
            raise ValueError("已有提交记录，只 collect 查询原单。")
        path.unlink(missing_ok=True)
    return {"status": "cancelled", "generation_tasks": 0}


def fresh(saved):
    t = saved.get("created")
    return type(t) is int and 0 <= time.time() - t < TTL and saved.get("used") is False


def load(path):
    if path.is_symlink():
        raise ValueError("预览记录不可为链接。")
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def handle(args, body, materials, route, api):
    settings = body["settings"]
    white = contract.precision(args, args.region) if args.action in contract.VIDEO_ACTIONS else None
    quote = pricing.estimate(args, route, settings)
    prompt = body.get("prompt") or next(c["text"] for c in body.get("contents", []) if c["type"] == "prompt")
    preview = {"status": "dry_run" if args.dry_run else "awaiting_confirmation", "dry_run": args.dry_run,
               "action": args.action, "route": route, "api_base": account.HOSTS[args.region],
               "model": route.rsplit("/", 1)[1], "region": args.region, "prompt": prompt,
               "prompt_sha256": jobs.key_hash(prompt), "materials": materials, "settings": settings,
               "payload_sha256": digest(body), "planned_tasks": 1, "generation_tasks": 0,
               "billing_type": "B端图片生成/每张" if args.action == "image" else "B端视频生成/每秒输出视频",
               "price": quote, "precision_whitelist": white,
               "skillId": account.package_metadata()["skillId"], "skillVersion": account.package_metadata()["skillVersion"],
               "channel": None if account.dnt() else account.package_metadata()["channel"],
               "audio_policy": "没有 sound 开关；无配乐仅提示意图+人工听检；严格静音需本地后期去音轨",
               "visual_qc": "not_run", "network_requests": 0,
               "authorization_instruction": "完整展示本次预览；下一条用户明确批准后，才运行 --submit-approved REVIEW_ID"}
    if args.action == "reference-video":
        preview["required_manual_qc"] = "片头逐帧检查参考板闪现，核对角色造型、动作节奏、道具方位和每图职责；逐拍检查入画方向、动作衔接、编号与边框是否入片。不自动拼板或裁切。"
    if args.dry_run:
        return preview  # No snapshot, auth query, events, review file or device identity.
    state = jobs.checked_path(args.state)
    if args.region != account.region():
        raise ValueError("区域已变化，请重新预览。")
    key, source = account.snapshot()  # Local credential read only; NOT credential_status or model probing.
    cred = jobs.key_hash(key) if key else None
    if white and white["declaration"]["account_sha256"] != cred:
        raise ValueError("precision 声明不属于本地当前凭据；请先绑定，再独立重新预览确认。")
    if key and key in json.dumps(body, ensure_ascii=False):
        raise ValueError("输入包含凭据，未提交。")
    mark = digest([account.USER_AGENT, account.user_agent(), account.package_metadata(), account.dnt(), str(state), args.region, route, args.action, body, materials, quote, white])
    if getattr(args, 'shot_context', None):  # 2026-12-29: bind version & optional private archive to the review.
        mark = digest([mark, args.shot_context, preview['channel']])
    path = preview_path(state)
    state.parent.mkdir(parents=True, exist_ok=True)
    with jobs.state_lock(path):
        if state.exists():
            raise FileExistsError(state)
        saved = load(path)
        # Bind the approved token to the exact body, including the external order ID.
        def seal(row):
            payload = digest(dict(body, options={'external_task_id': row.get('external_task_id')}))
            return digest([mark, payload, row.get('created'), row.get('nonce'), cred, source, args.region, preview['channel']])[:32]
        same = (fresh(saved) and saved.get('region') == args.region and saved.get('nonce')
                and saved.get('external_task_id') and saved.get('id') == seal(saved)
                and saved.get("fingerprint") == mark and saved.get("credential") == cred
                and saved.get("source") == source)
        if args.submit_approved is None:
            if not same:
                saved = {"nonce": secrets.token_hex(16), "created": int(time.time()), "used": False,
                         "fingerprint": mark, "credential": cred, "source": source,
                         "external_task_id": secrets.token_hex(16), "region": args.region}
                saved['id'] = seal(saved)
                jobs.save(path, saved)
            actual = dict(body, options={"external_task_id": saved["external_task_id"]})
            preview.update(review_id=saved["id"], expires_at_unix=saved["created"] + TTL,
                           needs_bind=not bool(key), account_binding="local_credential_sha256" if key else "unbound",
                           account_fingerprint=cred, credential_source=source,
                           external_task_id=saved["external_task_id"], options=actual["options"],
                           payload_sha256=digest(actual))
            return preview
        if not same or saved.get("id") != args.submit_approved or not args.submit_approved:
            raise ValueError("授权已失效：请求/素材/区域/账号/模型/报价/白名单变化或超时，请重新预览并取得下一条用户确认。")
        if not key:
            raise ValueError("没有凭据，未提交；先单独绑定，再重新完整预览确认。")
        if account.snapshot() != (key, source) or account.region() != args.region:
            raise ValueError("账号或区域已变化，未提交。")
        saved["used"] = True
        jobs.save(path, saved)
        args.external_task_id = saved["external_task_id"]
        args.review_materials, args.review_quote = materials, quote
        return jobs.submit_once(api, route, key, body, args, args.region, identity=(key, source))
