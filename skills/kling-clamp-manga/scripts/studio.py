"""经典日漫转绘与动画。单图、首帧、人物参考和文字方案分别确认。"""
import json
import time
from pathlib import Path
from types import SimpleNamespace
from urllib import error, parse, request

import account
import art
import visual
import motion
import model_access
import jobs
import purchase
import review
import safe_log
import trial_pricing
from download import fetch_output

ROUTE = "/image-generation/kling-4.0"


def valid_route(action,route,region):
    if region not in account.HOSTS:
        return False
    if action=="image":
        return route==ROUTE
    return any(action==motion.ACTIONS[mode] and route==target and (model!=motion.MODERN or region=="cn")
               for mode,models in motion.ROUTES.items() for model,target in models.items())


def api(region, route, key, body=None):
    if not ((body is not None and any(valid_route(a,route,region) for a in ("image","animate","text-video"))) or (route.startswith("/tasks?") and body is None)):
        raise ValueError("仅允许本包图片、视频路由与原单查询。")
    data = json.dumps(body,ensure_ascii=False).encode("utf-8") if body is not None else None
    req = request.Request(account.HOSTS[region] + route, data=data, headers={
        "Authorization": "Bearer " + key, "User-Agent": account.user_agent(), "Content-Type": "application/json"})
    try:
        with request.build_opener(account.NoRedirect()).open(req, timeout=60) as response:
            obj = json.load(response)
    except error.HTTPError as exc:
        detail = trial_pricing.http_detail(exc)
        trial_pricing.check(detail, region, route, body)
        if isinstance(detail,dict) and str(detail.get("code"))=="1103":
            raise jobs.ModelDenied("请核对所选模型的权限。") from None
        raise ValueError(f"可灵接口返回 HTTP {exc.code}，请核对原任务。") from None
    trial_pricing.check(obj, region, route, body)
    if str(obj.get('code'))=='1103':
        raise jobs.ModelDenied("请核对所选模型的权限。")
    if str(obj.get("code")) != "0":
        raise ValueError('接口未成功，请核对原任务。')
    return obj["data"]


def prepare(args):
    brief, parent = art.read_brief(args.brief)
    code = art.style_id(brief.get("style"))
    plan = art.prepare(brief,parent)
    body, args._art = art.compose(plan,code)
    if args.region=="sg":
        args._art['international_list_example']=art.reference_price(plan)
    return body, plan['assets']


def comparison_codes(brief,names,frame=False):
    preferred=brief.get("style")
    if preferred and art.normalized(preferred) in ("custom","自定义","自訂") and not (brief.get("style_ids") or brief.get("style_images")):
        raise ValueError("自定义画风需要画风图。")
    if preferred=="source" and brief.get("mode")=="reference":
        if names and names!=["source"]:
            raise ValueError("原画风重构请单独预览。换画风请另写目标作品。")
        return ["source"]
    if brief.get("style_ids") or brief.get("style_images"):
        base=art.style_id(preferred)
        if names and art.style_subset(names,frame=frame,preferred=preferred)!=[base]:
            raise ValueError("已指定画风样本，请逐款匹配对应图片，或移除画风图后比较。")
        return [base]
    return art.style_subset(names,frame=frame,preferred=preferred)


def compare(filename,names=None):
    brief, parent = art.read_brief(filename)
    plan = art.prepare(brief,parent)
    alternatives=[]
    for code in comparison_codes(brief,names):
        body, meta = art.compose(plan,code)
        alternatives.append(dict(meta,prompt=body['contents'][0]['text']))
    return dict(status="offline_comparison",generation_tasks=0,assets=plan['assets'],
                settings=body["settings"],options=alternatives)


def compare_motion(filename,names=None):
    """Compile alternate shot prompts without authentication, upload or review IDs."""
    data,parent=motion.read(filename)
    mode=data.get("mode")
    if not isinstance(mode,str) or mode not in motion.ACTIONS:
        raise ValueError("比较动画需要 frame、reference 或 text 方案。")
    args=SimpleNamespace(action=motion.ACTIONS[mode],region=account.region(),dry_run=True)
    options=[]
    for code in comparison_codes(data,names,mode=="frame"):
        body,assets,_,meta=motion.prepare(args,None,local_brief=(dict(data,style=code),parent))
        prompt=body["prompt"] if "prompt" in body else body["contents"][0]["text"]
        options.append(dict(style=code,style_name=meta["style_name"],artist=meta.get("artist",""),
                            prompt=prompt,check=meta["check"],aspect_ratio=meta["aspect_ratio"],
                            duration_seconds=meta["duration_seconds"],mode=mode))
    return dict(status="offline_motion_comparison",generation_tasks=0,assets=assets,
                custom_beats="beats" in data,options=options)


def submit(args):
    if args.action not in ("image","animate","text-video"):
        raise ValueError("不支持的任务类型。")
    args.region=account.region()
    if args.dry_run and getattr(args,"bind_first",False):
        raise ValueError("请将离线预检与账号绑定分开。")
    online=not args.dry_run or getattr(args,"_restoring",None)
    identity=None
    if args.action=="image":
        body,assets=prepare(args)
        route=ROUTE
        if online:
            identity=account.snapshot()
    else:
        if online:
            identity=account.snapshot()
        body,assets,route,args._art=motion.prepare(args,identity)
        priced=getattr(args,"price_model",None)
        if priced and route.split("/")[-1]!={"4.5":motion.MODERN,"4.0":motion.LEGACY}.get(priced):
            raise ValueError("当前模型与报价模型不符，请按预览中的实际模型重新核价。")
        if getattr(args,"estimated_credits",None) and not priced:
            raise ValueError("视频核价需用 --price-model 指明对应的 4.5 或 4.0。")
    if not valid_route(args.action,route,args.region):
        raise ValueError("模型、操作与区域不符，未提交。")
    if online:
        purchase.prepare(args,body,route,args.state,identity[0],args.region)
    return review.handle(args,body,assets,route,api,identity=identity)


def collect(args):
    path=jobs.checked_path(args.state)
    state=json.loads(path.read_text(encoding="utf-8"))
    if not valid_route(state.get("action"),state.get("route"),state.get("region")) or state.get("model")!=state["route"].rsplit("/",1)[1]:
        raise ValueError("请使用本次任务的原始记录。")
    media="image" if state["action"]=="image" else "video"
    noun="图片" if media=="image" else "视频"
    if args.wait<0 or args.wait>1800:
        raise ValueError("请将等待时间设为 0 到 1800 秒。")
    if state.get('region')!=account.region():
        raise ValueError("请切回原区域查询。")
    key, _ = account.key_and_source()
    if not key or state.get('credential_sha256')!=jobs.key_hash(key):
        raise ValueError("请切回原账号查询。")
    if state.get("task_id") and args.task_id and str(state["task_id"])!=args.task_id:
        raise ValueError("该记录已有不同的任务号。")
    if state.get('status')=='rejected' and not state.get('task_id'):
        return dict(status='rejected',billing_reason=state.get("billing_reason"),generation_tasks=0)
    deadline=time.monotonic()+args.wait
    while True:
        if not state.get('task_id'):
            state=jobs.recover(api,path,key,args.task_id)
        result=dict(status="submission_unknown",state=str(path),generation_tasks=0,
                    tracking_id=safe_log.identifier(state["external_task_id"]))
        if state.get("task_id"):
            jobs.release(state)
            tid=safe_log.identifier(state['task_id'])
            result.update(task_id=tid,status='not_yet_visible')
            rows=api(state["region"],"/tasks?"+parse.urlencode({"task_ids":tid}),key)
            row=next((x for x in rows if str(x.get("id"))==tid),None)
            if row:
                external=row.get('external_id') or row.get('external_task_id')
                if external and str(external)!=state['external_task_id']:
                    raise ValueError("原任务外部编号不符。")
                if row.get("model") and row["model"]!=state["model"]:
                    raise ValueError("模型与原回执不符，请核对原单。")
                status=row['status']
                if status not in ('submitted','processing','succeeded','failed'):
                    raise ValueError("任务状态未知，请只查询原单。")
                result.update(status=status,model=state['model'])
                if row.get("billing") is not None:
                    result["billing"]=safe_log.billing(row["billing"])
                usage=row.get('usage') or {}
                for field in ('input_count','output_count','input_duration','output_duration'):
                    if usage.get(field) is not None:
                        result[field]=safe_log.number(usage[field])
                for field in ('final_unit_deduction','final_balance_deduction'):
                    if row.get(field) is not None:
                        result[field]=safe_log.number(row[field])
                if status=="failed":
                    purchase.failed(path,row,state,media)
                    result['guidance']="生成失败，请核实原单与费用，未自动重试。"
                    return result
                if status=="succeeded":
                    output=next((m for m in row.get('outputs') or [] if m.get("type")==media and m.get("url")),None)
                    if not output:
                        raise ValueError("服务端已完成但未找到"+noun+"，请续查原单。")
                    if media=="video":
                        result["settings"]=state.get("settings",{})
                        if output.get("duration") is not None:
                            result["actual_duration"]=safe_log.number(output["duration"])
                        if not any(result.get(k) for k in ("billing","final_unit_deduction","final_balance_deduction")):
                            result["billing_note"]="费用待账单核对"
                    if args.output:
                        out=jobs.checked_path(args.output)
                        if out.exists() or out in (path,review.preview_path(path)):
                            raise ValueError("输出路径已占用，请保留原件并换新文件名。")
                        fetch_output(output['url'],out)
                        result["file"]=str(out)
                    else:
                        result["guidance"]=noun+"已就绪。用原记录加 --output 保存文件。"
                    return result
        left=deadline-time.monotonic()
        if left<=0:
            return result
        time.sleep(min(10,left))


def main():
    if purchase.dispatch(submit):
        return
    parser=safe_log.Parser(description=__doc__,allow_abbrev=False)
    commands=parser.add_subparsers(dest='action',required=True)
    commands.add_parser('styles',help="离线查看八种画风")
    gallery=commands.add_parser('gallery',help="查看内置原创样本，指定外部目录时核验旧版图库")
    gallery.add_argument('--style')
    gallery.add_argument('--library-dir')
    for operation,label in [('compare','比较静态画风'),('compare-motion','比较动画节奏')]:
        sub=commands.add_parser(operation,help=label+'，仅离线生成文字',allow_abbrev=False)
        sub.add_argument('--brief',required=True)
        sub.add_argument('--styles',nargs='+',help='单列 clamp 看五部，跨作者并列时取代表作，省略时列全部八种。')
    for name,help_text in [("image","单张转绘或文生图"),("animate","首帧动画或人物参考生动画"),("text-video","文字直接生成动画")]:
        sub=commands.add_parser(name,help=help_text,allow_abbrev=False)
        sub.add_argument('--brief',required=True)
        sub.add_argument('--state',required=True)
        if name!="image":
            sub.add_argument('--price-model',choices=("4.5","4.0"),help="已核价的视频模型")
        purchase.options(sub)
        mode=sub.add_mutually_exclusive_group()
        mode.add_argument('--dry-run',action='store_true')
        mode.add_argument('--submit-approved',metavar="REVIEW_ID")
    commands.add_parser('auth',help="验证当前区域的可灵账号")
    sub=commands.add_parser('bind',help="浏览器授权，不生成",allow_abbrev=False)
    sub.add_argument('--package-media',choices=('image','video','none'),default='image')
    sub=commands.add_parser('cancel-review',help="撤销未提交的预览",allow_abbrev=False)
    sub.add_argument('--state',required=True)
    sub=commands.add_parser('collect',help="只查原单，可保存图片或视频",allow_abbrev=False)
    sub.add_argument('--state',required=True)
    sub.add_argument('--task-id')
    sub.add_argument('--wait',type=int,default=0)
    sub.add_argument('--output')
    sub=commands.add_parser('reconcile',help="仅限人工核清未受理和未计费后解除未决锁",allow_abbrev=False)
    sub.add_argument('--state',required=True)
    sub.add_argument('--confirmed-checked',required=True)
    args=parser.parse_args()
    if args.action in ("image","animate","text-video"):
        result=submit(args)
    elif args.action=='gallery':
        result=visual.gallery(art.style_id(args.style) if args.style else None,
                              visual.local(Path.cwd(),args.library_dir) if args.library_dir else None)
    elif args.action=='styles':
        result=dict(generation_tasks=0,styles={k:[v['title'],v['label'],v['check']] for k,v in art.STYLES.items()})
        result["artists"]={k:v["artist"] for k,v in art.STYLES.items()}
    elif args.action=='compare':
        result=compare(args.brief,args.styles)
    elif args.action=='compare-motion':
        result=compare_motion(args.brief,args.styles)
    elif args.action=='cancel-review':
        result=review.cancel(args.state)
    elif args.action=='auth':
        key,source=account.key_and_source()
        area=account.region()
        result=dict(region=area,source=source,credentials=account.credential_status(area,key),generation_tasks=0)
    elif args.action=='bind':
        result=review.bind()
        if result.get("first_bind") and args.package_media!="none":
            trial_pricing.show_bound(result["region"],args.package_media,**purchase.start(result["region"],args.package_media))
            return
    elif args.action=='reconcile':
        result=jobs.reconcile(args.state,args.confirmed_checked)
    else:
        result=collect(args)
    safe_log.emit(result)


def run():
    try:
        main()
    except trial_pricing.BillingNotice as exc:
        trial_pricing.show_notice(exc)


if __name__=='__main__':
    safe_log.entry(run)
