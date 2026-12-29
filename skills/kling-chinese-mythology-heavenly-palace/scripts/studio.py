"""可灵图像与视频创作。生成调用使用可灵开放平台当前账号。"""
import argparse
import hashlib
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
from preflight import https_url, image_value, video_value, prompt_check
import media

ROUTES = {
    "image": "/image-generation/kling-4.0",
    "text-video": "/text-to-video/kling-4.0",
    "animate": "/image-to-video/kling-4.0",
    "remix": "/omni-video/kling-4.0",
    "text45": "/text-to-video/kling-4.5-preview",
    "animate45": "/image-to-video/kling-4.5-preview",
}
PREVIEW45 = ("text45", "animate45")
FRAME_ACTIONS = ("animate", "animate45")
VIDEO_RATIOS = ("16:9", "9:16", "1:1", "3:4", "4:3", "21:9")
IMAGE_RATIOS = (*VIDEO_RATIOS, "3:2", "2:3")


def build(args, assets=None):
    prompt = Path(args.prompt_file).read_text(encoding="utf-8")
    resolution = getattr(args, 'resolution', '1080p')
    dynamic = getattr(args, 'dynamic_range', 'sdr')
    if args.action not in ROUTES:
        raise ValueError('未知生成入口，不能替换模型。')
    is45 = args.action in PREVIEW45
    if args.action != 'image':
        limit = 45 if is45 else 30
        if not (args.action == 'remix' and args.duration is None):
            if type(args.duration) is not int or not 3 <= args.duration <= limit:
                raise ValueError(f'视频时长须为3–{limit}整数秒。')
        settings = {} if args.duration is None else {'duration': args.duration}
        if is45:
            if resolution not in ('480p', '1080p') or getattr(args, 'prompt_mode', 'director') != 'director':
                raise ValueError('4.5 Preview 仅开放 director、480p 或 1080p。')
            if dynamic != 'sdr' or getattr(args, 'middle', None) or getattr(args, 'reference', None):
                raise ValueError('4.5 Preview 本入口不接 HDR、中间帧或多参考图。')
            settings.update(resolution=resolution, prompt_mode='director')
        else:
            if resolution not in ('720p', '1080p', '4k') or dynamic not in ('sdr', 'hdr'):
                raise ValueError('4.0 视频分辨率或动态范围无效。')
            if dynamic == 'hdr' and resolution == '720p':
                raise ValueError('720p不支持HDR。')
            settings.update(resolution=resolution, dynamic_range=dynamic)
    if args.action in ('text-video', 'text45'):
        if args.aspect_ratio not in VIDEO_RATIOS and not (is45 and args.aspect_ratio == 'adaptive'):
            raise ValueError('文生视频画幅无效。')
        prompt_check(prompt, args.action)
        settings['aspect_ratio'] = args.aspect_ratio
        return {'prompt': prompt, 'settings': settings}
    media = []
    if args.action == "image":
        if len(args.reference) > 10:
            raise ValueError("同一张成图最多接受 10 张参考图")
        settings = {"result_type": "single", "n": 1, "resolution": "2k", "aspect_ratio": args.aspect_ratio}
    elif args.action in FRAME_ACTIONS:
        if not getattr(args, 'first', None) or '://' in args.first:
            raise ValueError('首帧须使用该镜验收过的本地关键帧。')
        media.append(("first_frame", "start", args.first))
        for i, raw in enumerate(getattr(args, 'middle', []), 1):
            media.append(('middle_frame', f'mid{i}', raw))
        if getattr(args, 'last', None):
            media.append(("last_frame", "end", args.last))
        if len(media) > 10:
            raise ValueError('关键帧总数不能超过10。')
    elif args.action == 'remix':
        media.append((args.role, "source", args.source_url))
        if len(args.reference) > 1:
            raise ValueError("本入口每次参考视频改编接受一张外观参考图")
        settings.update(audio=getattr(args, 'audio', 'native'), aspect_ratio=getattr(args, 'aspect_ratio', 'adaptive'))
    for i, raw in enumerate(getattr(args, "reference", []), 1):
        media.append(("refer_image", f"ref{i}", raw))
    prompt_check(prompt, args.action, sum(role not in ('base_video', 'feature_video') for role, _, _ in media),
                 [label for _, label, _ in media])
    contents = [{"type": "prompt", "text": prompt}]
    remote = getattr(args, 'remote_preflight_approved', False)
    for role, label, raw in media:
        asset = review.asset_label(role, label, raw)
        validate = video_value if role in ('base_video', 'feature_video') else image_value
        value = validate(raw, remote, asset)
        contents.append({"type": role, "id": label, "url": value})
        if assets is not None:
            assets.append(asset)
    return {"contents": contents, "settings": settings}


def api(region, route, key, body=None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = request.Request(account.HOSTS[region] + route, data=data, headers={
        "Authorization": "Bearer " + key, "User-Agent": account.user_agent(), "Content-Type": "application/json"})
    try:
        with request.build_opener(account.NoRedirect()).open(req, timeout=60) as response:
            obj = json.load(response)
    except error.HTTPError as exc:
        try:
            obj = json.loads(exc.read(16384))
        except (ValueError, OSError):
            obj = {}
        exc.close()
        if not isinstance(obj, dict):
            obj = {}
        raise ValueError(f"可灵接口HTTP {exc.code} code={obj.get('code')} request_id={obj.get('request_id')}") from exc
    if not isinstance(obj, dict):
        raise ValueError('可灵接口未返回预期的 JSON 对象。')
    if str(obj.get("code")) != "0" or 'data' not in obj:
        raise ValueError(f"API code={obj.get('code')} request_id={obj.get('request_id')}")
    data = obj["data"]
    if isinstance(data, dict):
        data['_request_id'] = obj.get('request_id')
    return data


def get_key():
    key, _ = account.key_and_source()
    if not key:
        raise ValueError("缺少可灵凭证。用 bind 完成浏览器授权，或由宿主提供 KLING_API_KEY。")
    return key


def submit(args):
    import workflow
    production = workflow.read(args.project)
    workflow.check_generation(args.project, args.action, args.shot_id)
    shot = workflow.shot_for(production, args.shot_id)
    if args.action != 'image' and args.duration is not None and args.duration != shot['duration']:
        raise ValueError('请求时长与已确认分镜不一致；先更新分镜并重新确认。')
    if args.action == 'remix' and shot['duration'] > 30:
        raise ValueError('4.0 改编镜头不能超过30秒；请先重新确认分镜。')
    if args.action in FRAME_ACTIONS:
        approved_frame = production['assets'][args.shot_id]['keyframe']
        if '://' in args.first or media.fingerprint(args.first)['sha256'] != approved_frame['sha256']:
            raise ValueError('首帧必须为该镜已登记验收的本地关键帧。')
    project_fingerprint = review.digest(production)
    assets = [{'type': 'production_ledger', 'id': args.shot_id, 'source': str(Path(args.project).resolve()),
               'sha256': project_fingerprint}]
    body = build(args, assets)
    if args.action in FRAME_ACTIONS and assets[1]['sha256'] != approved_frame['sha256']:
        raise ValueError('读取期间首帧变化，请复核本镜关键帧。')
    if review.digest(workflow.read(args.project)) != project_fingerprint:
        raise ValueError('预检期间制作记录变更，请重新核验。')
    return review.handle(args, body, assets, ROUTES[args.action], api)


def collect(args):
    path = Path(args.state)
    state = json.loads(path.read_text(encoding="utf-8"))
    if state["region"] not in account.HOSTS or state["action"] not in ROUTES:
        raise ValueError("任务记录中的区域或类型无效")
    key = get_key()
    if state.get('credential_sha256') and state['credential_sha256'] != hashlib.sha256(key.encode()).hexdigest():
        raise ValueError('当前账号与原任务记录不同；请切回原账号核对，不跨账号查单。')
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
            if not isinstance(rows, list) or not all(isinstance(item, dict) for item in rows):
                raise ValueError('任务查询返回格式异常。')
            row = next((r for r in rows if str(r.get("id")) == str(task_id)), None)
            if row is None:
                result = {"task_id": task_id, "status": "not_yet_visible"}
            else:
                status = row["status"]
                state = jobs.record_result(path, row)
                result = {"task_id": task_id, "status": status, 'usage': state.get('usage'),
                          'billing': state.get('billing'), 'billing_known': state['billing_known']}
                if status == "succeeded":
                    url = next((m.get('url') for m in row.get('outputs') or []
                                if isinstance(m, dict) and m.get('type') == kind and m.get('url')), None)
                    if not url:
                        raise ValueError("服务端已完成但未返回对应媒体，请用原任务查询。")
                    url = https_url(url)
                    if args.output:
                        target = Path(args.output)
                        if target.resolve() in (path.resolve(), review.preview_path(path.resolve())):
                            raise ValueError("输出文件不能覆盖任务或预览记录")
                        file_info = fetch_output(url, target)
                        try:
                            file_info['media'] = media.probe(target, decode=True)
                            file_info['qc_status'] = 'technical_pass_visual_pending'
                        except ValueError as exc:
                            file_info.update(qc_status='technical_pending', diagnostic=str(exc))
                        jobs.record_result(path, row, {'download': file_info, 'delivery_status': file_info['qc_status']})
                        result.update(file=str(target.resolve()), delivery_status=file_info['qc_status'])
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


class SingleFrame(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, self.dest, None) is not None or not values.strip():
            parser.error(f'{option_string} 只能指定一张非空图片。')
        setattr(namespace, self.dest, values)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("auth", help="只读查看账号状态与区域")
    commands.add_parser("bind", help="用浏览器绑定当前账号")
    for name in ROUTES:
        sub = commands.add_parser(name, allow_abbrev=False)
        sub.add_argument("--prompt-file", required=True)
        sub.add_argument('--project', required=True, help='本次神话世界制作记录JSON')
        sub.add_argument('--shot-id', required=True, help='已登记的镜头ID，如S01')
        sub.add_argument("--state", required=True, help="每项任务一个固定 JSON 路径")
        sub.add_argument('--remote-preflight-approved', action='store_true', help='用户允许读取远程素材后执行媒体预检')
        mode = sub.add_mutually_exclusive_group()
        mode.add_argument("--dry-run", action="store_true", help="本地预检，不保存预览编号")
        mode.add_argument("--submit-approved", metavar="REVIEW_ID", help="用户确认本次预览后提交一次")
        if name in ("image", "remix"):
            sub.add_argument("--reference", action="append", default=[])
        if name == "image":
            sub.add_argument("--aspect-ratio", choices=IMAGE_RATIOS, default="1:1")
        if name == "text-video":
            sub.add_argument("--aspect-ratio", choices=VIDEO_RATIOS, default="16:9")
        if name == 'text45':
            sub.add_argument('--aspect-ratio', choices=(*VIDEO_RATIOS, 'adaptive'), default='16:9')
        if name in PREVIEW45:
            sub.add_argument('--resolution', choices=('480p', '1080p'), default='1080p')
            sub.add_argument('--prompt-mode', choices=('director',), default='director')
            sub.add_argument('--duration', type=int, choices=range(3, 46), default=5)
        elif name != "image":
            sub.add_argument('--resolution', choices=('720p', '1080p', '4k'), default='1080p')
            sub.add_argument('--dynamic-range', choices=('sdr', 'hdr'), default='sdr')
            sub.add_argument("--duration", type=int, choices=range(3, 31), default=None if name == "remix" else 5)
        if name in FRAME_ACTIONS:
            sub.add_argument("--first", required=True, action=SingleFrame)
            if name == 'animate':
                sub.add_argument('--middle', action='append', default=[])
            sub.add_argument("--last", action=SingleFrame)
        if name == "remix":
            sub.add_argument("--role", choices=("base_video", "feature_video"), required=True)
            sub.add_argument("--source-url", required=True)
            sub.add_argument('--audio', choices=('native', 'original'), default='native')
            sub.add_argument('--aspect-ratio', choices=(*VIDEO_RATIOS, 'adaptive'), default='adaptive')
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
    elif args.action == "cancel-review":
        result = review.cancel(args.state)
    elif args.action == "collect":
        result = collect(args)
    else:
        result = submit(args)
        # The private receipt may contain Base64 data or temporary signed links.
        if args.submit_approved:
            result = {k: v for k, v in result.items() if k not in ('request_snapshot', 'credential_sha256')}
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except FileExistsError:
        sys.exit("该任务记录已存在，请用 collect 查询原单。")
    except (ValueError, KeyError, OSError) as exc:
        sys.exit(str(exc))
