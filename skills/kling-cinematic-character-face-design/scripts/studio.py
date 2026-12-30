# 2026-12-29: 4.5 Preview, native references, draft conversion, receipt checks.
"""可灵图像与视频创作。生成调用使用可灵开放平台当前账号。"""
import argparse
import base64
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path
from urllib import error, parse, request

import account
import jobs
import review
from download import fetch_output

import video45 as v45
ROUTES = v45.ROUTES
VIDEO_RATIOS = ("16:9", "9:16", "1:1", "3:4", "4:3", "21:9")
IMAGE_RATIOS = (*VIDEO_RATIOS, "3:2", "2:3")


def https_url(raw):
    parsed = parse.urlsplit(raw)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("远程素材需要可读取的 HTTPS URL")
    return raw


def image_value(raw):
    if "://" in raw:
        return https_url(raw)
    path = Path(raw)
    if path.suffix.lower() not in {".png", ".jpg", ".jpeg"} or not 0 < path.stat().st_size <= 30 * 1024**2:
        raise ValueError("本地图片须为 30 MB 以内的 PNG 或 JPEG")
    data = path.read_bytes()
    if not (data.startswith(b"\x89PNG\r\n\x1a\n") or data.startswith(b"\xff\xd8\xff")):
        raise ValueError("本地素材内容不是 PNG 或 JPEG")
    v45.validate_image(data)
    return base64.b64encode(data).decode("ascii")


# 2026-12-29: validate named prompt bindings before local review or submission.
def check_references(prompt, media):
    import re
    used = set(re.findall(r"(?<![a-zA-Z0-9_.])@([A-Za-z][A-Za-z0-9_]*)", prompt))
    bound = {label for _, label, _ in media}
    unknown = sorted(used - bound)
    missing = sorted(bound - used)
    if unknown:
        raise ValueError("提示词引用了未绑定的素材：" + ", ".join(unknown))
    if missing:
        raise ValueError("请在提示词中说明这些素材的职责：" + ", ".join("@" + x for x in missing))


def build(args, assets=None):
    route = v45.route(args)
    if args.action == v45.FINAL:
        return v45.draft_body(args, assets if assets is not None else [])
    modern = route.endswith(v45.MODEL)
    prompt = Path(args.prompt_file).read_text(encoding="utf-8").strip()
    if not prompt:
        raise ValueError("提示词为空")
    v45.prompt_limit(prompt,args,route)
    if args.action == "text-video":
        check_references(prompt, [])
        return {"prompt": prompt, "settings": v45.settings(args,modern)}
    media = []
    if args.action == "image":
        if len(args.reference) > 10:
            raise ValueError("同一张成图最多接受 10 张参考图")
        settings = {"result_type": "single", "n": 1, "resolution": "2k", "aspect_ratio": args.aspect_ratio}
    elif args.action == "animate":
        media.append(("first_frame", "start", args.first))
        if args.last:
            media.append(("last_frame", "end", args.last))
        settings = v45.settings(args, modern)
    elif args.action == 'reference-video':
        v45.need(1 <= len(args.reference) <= 9, '多参考视频需 1–9 张图')
        settings = v45.settings(args, modern)
    else:
        media.append((args.role, "source", args.source_url))
        if len(args.reference) > 1:
            raise ValueError("本入口每次参考视频改编接受一张外观参考图")
        settings = {"duration": args.duration} if args.duration is not None else {}
    for i, raw in enumerate(getattr(args, "reference", []), 1):
        media.append(("refer_image", f"ref{i}", raw))
    if args.action == 'animate' and modern:
        import re
        used = set(re.findall(r'(?<![A-Za-z0-9_.])@([A-Za-z][A-Za-z0-9_]*)',prompt))
        v45.need(used <= {m[1] for m in media},'首尾帧引用不存在，不能混入参考图')
    else:
        check_references(prompt, media)
    if args.action == 'reference-video':
        import re
        ids = list(dict.fromkeys(re.findall(r'@(ref[0-9]+)', prompt)))
        v45.need(ids==[x[1] for x in media],'传图顺序必须与首次引用顺序一致')
    contents = [{"type": "prompt", "text": prompt}]
    for role, label, raw in media:
        value = https_url(raw) if role in ("base_video", "feature_video") else image_value(raw)
        contents.append({"type": role, "id": label, "url": value})
        if assets is not None:
            assets.append(review.asset_label(role, label, raw))
    return {"contents": contents, "settings": settings}


def api(region, route, key, body=None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = request.Request(account.HOSTS[region] + route, data=data, headers={
        "Authorization": "Bearer " + key, "User-Agent": account.user_agent(), "Content-Type": "application/json"})
    try:
        with request.build_opener(account.NoRedirect()).open(req, timeout=60) as response:
            obj = json.load(response)
    except error.HTTPError as exc:
        raise ValueError(f"可灵接口返回 HTTP {exc.code}") from exc
    if str(obj.get("code")) != "0":
        raise ValueError(f"API code={obj.get('code')} request_id={obj.get('request_id')}")
    return obj["data"]


def get_key():
    key, _ = account.key_and_source()
    if not key:
        raise ValueError("缺少可灵凭证。用 bind 完成浏览器授权，或由宿主提供 KLING_API_KEY。")
    return key


def submit(args):
    assets = []
    body = build(args, assets)
    return review.handle(args, body, assets, v45.route(args), api)


def collect(args):
    path = Path(args.state)
    state = json.loads(path.read_text(encoding="utf-8"))
    if state["region"] not in account.HOSTS or state["action"] not in ROUTES:
        raise ValueError("任务记录中的区域或类型无效")
    v45.need(account.region()==state['region'],'请切回原任务所在区域')
    key = get_key()
    v45.need(state.get('credential_sha256') in (None,v45.digest(key)),'请使用原任务账号')
    if args.wait < 0:
        raise ValueError("等待秒数须为非负整数")
    if args.task_id and state.get("task_id") and str(state["task_id"]) != args.task_id:
        raise ValueError("该记录已对应其他任务")
    deadline = time.monotonic() + args.wait
    kind = "image" if state["action"] == "image" else "video"
    while True:
        if not state.get("task_id"):
            state = jobs.recover(api, path, key, args.task_id)
        task_id = state.get("task_id")
        result = {"status": "submission_unknown", "state": str(path)}
        if task_id:
            rows = api(state["region"], "/tasks?" + parse.urlencode({"task_ids": task_id}), key)
            row = next((r for r in rows if str(r.get("id")) == str(task_id)), None)
            if row is None:
                result = {"task_id": task_id, "status": "not_yet_visible"}
            else:
                status = row["status"]
                result = {"task_id": task_id, "status": status}
                result.update(v45.record(path,state,row,kind))
                result.update(model=state.get('model'),stage=state.get('stage'),settings=state.get('settings'))
                if status == "succeeded":
                    url = next((m.get("url") for m in row.get("outputs", []) if m.get("type") == kind and m.get("url")), None)
                    if not url:
                        raise ValueError("服务端已完成但未返回对应媒体，请用原任务查询。")
                    url = https_url(url)
                    if args.output:
                        target = Path(args.output)
                        if target.exists() or target.is_symlink() or target.resolve() in (path.resolve(),review.preview_path(path).resolve()):
                            raise ValueError("输出不能覆盖既有文件或任务记录")
                        fetch_output(url, target)
                        result["file"] = str(target.resolve())
                    else:
                        result["url"] = url
                    return result
                if status == "failed":
                    raise ValueError(f"生成失败，任务号 {task_id}。{row.get('message') or ''}")
                if status not in ("submitted", "processing"):
                    return result
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return result
        time.sleep(min(10, remaining))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("auth", help="只读查看账号状态与区域")
    commands.add_parser("bind", help="用浏览器绑定当前账号")
    commands.add_parser("costs", help="只读查询资源包，不代表报价或模型授权")
    for name in ROUTES:
        sub = commands.add_parser(name)
        sub.add_argument('--estimate',help='核实后的账号估算、计量单位和依据，禁止凭据')
        if name == v45.FINAL:
            sub.add_argument('--draft-state',required=True)
            sub.add_argument('--watched-id',required=True,help='用户观看并选择后，由助手填入产物ID')
        else:
            sub.add_argument('--prompt-file',required=True)
        if name in v45.VIDEO or name==v45.FINAL:
            sub.add_argument('--access',choices=['unknown','denied','verified'],default='unknown')
        if name in v45.VIDEO:
            sub.add_argument('--model',choices=['4.5','4.5-preview','4.0'],default='4.5')
            sub.add_argument('--resolution',choices=['480p','1080p'],default='1080p')
            sub.add_argument('--prompt-mode',choices=['director','precision'])
            sub.add_argument('--duration',type=int,choices=range(3,46),default=5)
        sub.add_argument("--state", required=True, help="每项任务一个固定 JSON 路径")
        mode = sub.add_mutually_exclusive_group()
        mode.add_argument("--dry-run", action="store_true", help="本地预检，不保存预览编号")
        mode.add_argument("--submit-approved", metavar="REVIEW_ID", help="用户确认本次预览后提交一次")
        if name in ("image", "remix", "reference-video"):
            sub.add_argument("--reference", action="append", default=[])
        if name == "image":
            sub.add_argument("--aspect-ratio", choices=IMAGE_RATIOS, default="16:9")
        if name in ('text-video','reference-video'):
            sub.add_argument('--aspect-ratio',choices=(*VIDEO_RATIOS,'adaptive'),default='16:9')
        if name == 'remix':
            sub.add_argument('--duration',type=int,choices=range(3,31))
        if name == "animate":
            sub.add_argument("--first", required=True)
            sub.add_argument("--last")
        if name == "remix":
            sub.add_argument("--role", choices=("base_video", "feature_video"), required=True)
            sub.add_argument("--source-url", required=True)
    sub = commands.add_parser("cancel-review", help="作废本地预览")
    sub.add_argument("--state", required=True)
    sub = commands.add_parser("collect", help="查询原任务，可下载结果")
    sub.add_argument("--state", required=True)
    sub.add_argument("--output")
    sub.add_argument("--task-id", help="在控制台核实后的系统任务号，仅用于修复原记录")
    sub.add_argument("--wait", type=int, default=0)
    args = parser.parse_args()
    if args.action == "bind":
        node = shutil.which("node")
        if not node:
            parser.error("浏览器绑定需要 Node.js 18+")
        raise SystemExit(subprocess.call([node, str(Path(__file__).with_name("bind.mjs")), account.region()]))
    if args.action == "auth":
        region = account.region()
        key, source = account.key_and_source()
        result = {"region": region, "credentials": account.credential_status(region, key), "source": source}
    elif args.action == 'costs':
        now=int(time.time()*1000)
        info=api(account.region(),'/account/costs?'+parse.urlencode({'start_time':now-86400000,'end_time':now}),get_key())
        v45.need(str(info.get('code','0'))=='0' and isinstance(info.get('resource_pack_subscribe_infos'),list),'资源包查询不完整，请核实控制台')
        cols=('resource_pack_name','resource_pack_type','resource_pack_tier','resource_pack_applicable_models','effective_time','invalid_time','status','remaining_quantity','unit')
        result={'as_of_ms':now,'region':account.region(),'not_quote_or_permission':True,'packs':[{k:p[k] for k in cols if k in p} for p in info['resource_pack_subscribe_infos']]}
    elif args.action == "cancel-review":
        result = review.cancel(args.state)
    elif args.action == "collect":
        result = collect(args)
    else:
        result = submit(args)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except FileExistsError:
        sys.exit("该任务记录已存在，请用 collect 查询原单。")
    except (ValueError, KeyError, OSError) as exc:
        sys.exit(str(exc))
