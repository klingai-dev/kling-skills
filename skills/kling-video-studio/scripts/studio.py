"""可灵 AI 视频工作室。生成调用使用可灵开放平台当前账号。"""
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

ROUTES = {
    "image": "/image-generation/kling-4.0",
    "text-video": "/text-to-video/kling-4.0",
    "frames": "/image-to-video/kling-4.0",
    "reference": "/omni-video/kling-4.0",
    "edit": "/omni-video/kling-4.0",
}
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
    return base64.b64encode(data).decode("ascii")


def build(args, assets=None):
    prompt = Path(args.prompt_file).read_text(encoding="utf-8").strip()
    if not prompt:
        raise ValueError("提示词为空")
    settings = {}
    for field in ("duration", "resolution", "aspect_ratio", "audio"):
        value = getattr(args, field, None)
        if value is not None:
            settings[field] = value
    if args.action == "text-video":
        return {"prompt": prompt, "settings": settings}
    slots = []
    if args.action == "image":
        if len(args.reference) > 10:
            raise ValueError("单张关键帧最多接受 10 张参考图")
        settings.update(result_type="single", n=1, resolution="2k")
        slots = [("refer_image", f"ref{i}", value) for i, value in enumerate(args.reference, 1)]
    elif args.action == "frames":
        if not (args.first or args.last):
            raise ValueError("请提供首帧或尾帧。只有外观参考时用 reference。")
        if args.first:
            slots.append(("first_frame", "start", args.first))
        slots.extend(("middle_frame", f"mid{i}", value) for i, value in enumerate(args.middle, 1))
        if args.last:
            slots.append(("last_frame", "end", args.last))
        if len(slots) > 10:
            raise ValueError("首、中、尾关键帧总数最多 10 张")
    else:
        if args.action == "edit":
            slots.append(("base_video", "source", args.source_url))
        if args.action == "reference":
            if not args.ref:
                raise ValueError("请提供至少一份松散参考；仅锁定首尾画面时用 frames")
            if args.first:
                slots.append(("first_frame", "start", args.first))
            if args.last:
                slots.append(("last_frame", "end", args.last))
        roles = {"image": "refer_image", "video": "feature_video"}
        for i, (kind, value) in enumerate(args.ref, 1):
            if kind not in roles:
                raise ValueError("--ref 类型请使用 image 或 video")
            slots.append((roles[kind], f"r{i}", value))
        num_videos = sum(role in ("feature_video", "base_video") for role, _, _ in slots)
        num_images = len(slots) - num_videos
        if num_images > 10 or num_videos > 5:
            raise ValueError("单次任务最多 10 张图片（含边界帧）、5 段视频，含待编辑原片")
        if args.audio == "original" and not num_videos:
            raise ValueError("保留原声需要输入视频")
    contents = [{"type": "prompt", "text": prompt}]
    for role, label, value in slots:
        url = https_url(value) if role in ("feature_video", "base_video") else image_value(value)
        contents.append({"type": role, "id": label, "url": url})
        if assets is not None:
            assets.append(review.asset_label(role, label, value))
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
    return review.handle(args, body, assets, ROUTES[args.action], api)


def collect(args):
    path = Path(args.state)
    state = json.loads(path.read_text(encoding="utf-8"))
    if state["region"] not in account.HOSTS or state["action"] not in ROUTES:
        raise ValueError("任务记录中的区域或类型无效")
    key = get_key()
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
                if status == "succeeded":
                    url = next((m.get("url") for m in row.get("outputs", []) if m.get("type") == kind and m.get("url")), None)
                    if not url:
                        raise ValueError("服务端已完成但未返回对应媒体，请用原任务查询。")
                    url = https_url(url)
                    if args.output:
                        target = Path(args.output)
                        if target.resolve() == path.resolve():
                            raise ValueError("输出文件不能覆盖任务记录")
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
    for name in ROUTES:
        sub = commands.add_parser(name)
        sub.add_argument("--prompt-file", required=True)
        sub.add_argument("--state", required=True, help="每项任务一个固定 JSON 路径")
        mode = sub.add_mutually_exclusive_group()
        mode.add_argument("--dry-run", action="store_true", help="本地预检，不保存预览编号")
        mode.add_argument("--submit-approved", metavar="REVIEW_ID", help="用户确认本次预览后提交一次")
        if name == "image":
            sub.add_argument("--reference", action="append", default=[])
            sub.add_argument("--aspect-ratio", choices=IMAGE_RATIOS, default="16:9")
        else:
            sub.add_argument("--duration", type=int, choices=range(3, 31), default=None if name == "edit" else 5)
            sub.add_argument("--resolution", choices=("720p", "1080p", "4k"))
        if name in ("reference", "edit", "text-video"):
            sub.add_argument("--aspect-ratio", choices=VIDEO_RATIOS, default="16:9" if name == "text-video" else None)
        if name in ("frames", "reference"):
            sub.add_argument("--first")
            sub.add_argument("--last")
        if name == "frames":
            sub.add_argument("--middle", action="append", default=[])
        if name in ("reference", "edit"):
            sub.add_argument("--ref", nargs=2, action="append", default=[], metavar=("TYPE", "FILE_OR_URL"),
                             help="按提示词的引用顺序传 image 或 video，可多次使用")
            sub.add_argument("--audio", choices=("native", "original"))
        if name == "edit":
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
