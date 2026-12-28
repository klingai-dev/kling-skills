# Adapted for the kling-clamp-manga image and video release.
"""Local review of a single chargeable request. The host obtains consent in the chat."""
import hashlib
import json
import secrets
from pathlib import Path
import os
import time
import safe_log
import vault

import account
import jobs
import purchase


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


def handle(args, body, assets, route, api, *, identity=None):
    state = jobs.checked_path(args.state)
    region = args.region
    settings = body["settings"]
    preview = {
        "status": "dry_run" if args.dry_run else "awaiting_confirmation",
        "dry_run": args.dry_run, "action": args.action, "route": route, "region": region,
        "model": route.rsplit("/",1)[1], "product": "Kling Image 4.0",
        "prompt": body["prompt"] if "prompt" in body else body["contents"][0]["text"], "assets": assets,
        "inputs": [m["type"] for m in body["contents"]] if "contents" in body else ["prompt"], "settings": settings,
        "planned_tasks": 1, "generation_tasks": 0, "state": str(state),
        "billing_type": f"图片单张生成。输入 {len(assets)} 张参考图，输出 1 张 {settings['resolution']}。" if args.action=="image" else args._art["billing_type"],
        **args._art,
    }
    if args.action!="image":
        preview["image_tasks"]=0
        preview["video_tasks_planned"]=1
    return confirm(args,body,assets,route,api,preview,identity)


TTL = 900


def fresh(saved):
    t = saved.get('created')
    return type(t) is int and 0 <= time.time()-t < TTL and saved.get('used') is False


def load(path):
    if path.is_symlink():
        raise ValueError('预览记录不可为链接。')
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}


def bind():
    if os.getenv('KLING_API_KEY','').strip():
        raise ValueError('当前已由宿主提供凭据，请先在宿主侧切换来源。')
    area = account.region()
    generation = secrets.token_hex(32)
    with jobs.state_lock(vault.private()/('bind-'+area)):
        import trial_pricing
        first = trial_pricing.missing()
        vault.exchange(area,generation)
        return {'status':'bound','first_bind':first,'region':area,'needs_new_review':True,'generation_tasks':0}


def confirm(args,body,assets,route,api,preview,selection_identity=None):
    visible = preview.get('prompt') or preview.get('text')
    safe_log.check_content(visible)
    safe_log.check_content(preview.get("estimate"))
    if purchase.quote(args):
        preview["quote"]=purchase.quote(args)
        if not getattr(args,"estimate",None):
            preview["estimate"]=preview["quote"]["estimated_credits"]+" "+preview["quote"]["pool"]+"积分，"+preview["quote"]["basis"]
    if not preview.get("quote"):
        preview["estimate"]="本账号费率待核对，暂不可提交"
    if args.dry_run:
        return preview
    state=jobs.checked_path(args.state)
    area=args.region
    if area!=account.region():
        raise ValueError('预览区域已变更。')
    key,source,epoch=account.snapshot()
    if selection_identity is not None and selection_identity != (key, source, epoch):
        raise ValueError("账号已变更，请按当前账号重新预览。")
    safe_log.check_content(visible,key)
    safe_log.check_content(preview.get("estimate"),key)
    if key and key in json.dumps(body,ensure_ascii=False):
        raise ValueError('输入中包含当前凭据，未提交。')
    # Bind the actual route and explicit/auto intent. A changed model always needs a new review.
    choice = preview.get("model_selection", {}).get("mode", "fixed")
    mark = digest([account.USER_AGENT, str(state),area,route,args.action,body,assets,choice,preview.get("model_selection"),preview.get("estimate")])
    mark=digest([mark,preview.get("quote"),getattr(args,"_review_scope",None)])
    identity = dict(credential=jobs.key_hash(key) if key else None,source=source,epoch=epoch)
    path=preview_path(state)
    state.parent.mkdir(parents=True,exist_ok=True)
    with jobs.state_lock(path):
        if state.exists():
            if key and state.is_file() and not state.is_symlink() and state.stat().st_size<1024*1024:
                try:
                    previous=load(state)
                    ident=safe_log.identifier(previous.get('task_id'))
                    same_account=previous.get('credential_sha256')==jobs.key_hash(key) and previous.get('region')==area
                    same_task=previous.get('action')==args.action and previous.get('route')==route
                except (TypeError,ValueError,AttributeError,OSError):
                    pass
                else:
                    if same_account and same_task and key not in ident:
                        raise ValueError('已有任务 '+ident+'，请用 collect 查询原单，未重复提交。')
            raise FileExistsError()
        saved=load(path)
        same=(fresh(saved) and not saved.get('binding') and saved.get('fingerprint')==mark and
              all(saved.get(k)==v for k,v in identity.items()))
        if args.submit_approved is None:
            if not same:
                saved=dict(identity,id=secrets.token_hex(16),created=int(time.time()),used=False,
                           fingerprint=mark,region=area,state_tag=digest(str(state)),release=account.USER_AGENT)
                jobs.save(path,saved)
            if preview.get("quote") and key:
                preview["review_id"]=saved["id"]
            else:
                preview["status"]="needs_bind" if not key else "needs_price"
            preview.update(expires_at_unix=saved['created']+TTL,needs_bind=not bool(key))
            return preview
        if not same or not args.submit_approved or saved.get('id')!=args.submit_approved:
            raise ValueError('预览已失效或与本次请求不符，请重新预览并确认。')
        if not key:
            raise ValueError('请先绑定账号，绑定后重新预览并确认。')
        if not fresh(saved) or account.snapshot()!=(key,source,epoch) or account.region()!=area:
            raise ValueError('预览已超时或账号已变更，请重新确认。')
        if not preview.get("quote"):
            raise ValueError("请先核实单次总积分和报价依据，重新预览后再确认。")
        saved['used']=True
        jobs.save(path,saved)
        return jobs.submit_once(api,route,key,body,args,area,identity=(key,source,epoch))
