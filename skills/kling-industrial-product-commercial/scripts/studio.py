#!/usr/bin/env python3
# Industrial commercial 2.0.0; approved single submissions and commercial fact gate.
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
import api_errors
import jobs
import commercial
import media
import model_access
import preflight
import preview45 as v45
import review
from download import fetch_output

ROUTES = {
    "image": "/image-generation/kling-4.0",
    "text-video": "/text-to-video/kling-4.5-preview",
    "animate": "/image-to-video/kling-4.5-preview",
    "remix": "/omni-video/kling-4.0",
}
VIDEO_RATIOS = ("16:9", "9:16", "1:1", "3:4", "4:3", "21:9")
IMAGE_RATIOS = (*VIDEO_RATIOS, "3:2", "2:3")


def https_url(raw):
    preflight.public_url(raw)
    parsed = parse.urlsplit(raw)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("远程素材需要可读取的 HTTPS URL")
    return raw


def image_value(raw, frame45=False):
    if "://" in raw:
        raise ValueError("本包图片输入须先取得合法本地副本，以完成实际解码、尺寸与内容预检。")
    path = Path(raw)
    if path.suffix.lower() not in (".png", ".jpg", ".jpeg") or not 0 < path.stat().st_size <= 30 * 1024**2:
        raise ValueError("本地图片须为 30 MB 以内的 PNG 或 JPEG")
    preflight.image(path)
    data = path.read_bytes()
    if not (data.startswith(b"\x89PNG\r\n\x1a\n") or data.startswith(b"\xff\xd8\xff")):
        raise ValueError("本地素材内容不是 PNG 或 JPEG")
    if frame45:
        v45.validate_frame(data)
    return base64.b64encode(data).decode("ascii")


def build(args, assets=None, *, route=None):
    if assets is None:
        assets = []
    region = getattr(args, "region", None) or account.region()
    if route is None:
        route = v45.choose(args, region, ROUTES)
    modern = route in v45.ROUTES.values()
    if args.action == "remix" and getattr(args, "model", None) != "4.0":
        raise ValueError("remix 仅支持用户显式选择 4.0；不冒充 4.5，也不静默切换。")
    if args.action in ("animate", "text-video") and getattr(args, "reference", []):
        raise ValueError("本包 4.5 仅接首尾帧子集；refer_image 不与边界帧混传。")
    prompt = Path(args.prompt_file).read_text(encoding="utf-8-sig").strip() if args.prompt_file else ""
    if not prompt:
        raise ValueError("本任务需要非空提示词文件。")
    if args.action == "image":
        preflight.image_prompt(prompt, len(args.reference))
    else:
        preflight.prompt(prompt, modern)
        if modern:
            v45.validate_prompt(prompt)
    items = []
    if args.action == "image":
        ratio = args.aspect_ratio or "1:1"
        settings = {"result_type": "single", "n": 1, "resolution": "2k", "aspect_ratio": ratio}
    elif args.action in ("text-video", "animate"):
        settings = v45.settings_for(args, modern)
    else:
        settings = {}
        if args.duration is not None:
            if not 3 <= args.duration <= 30:
                raise ValueError("参考视频改编时长须为 3–30 秒的整数。")
            settings["duration"] = args.duration
        settings.update(audio=args.audio, resolution="1080p")
    if args.action == "text-video":
        return {"prompt": prompt, "settings": settings}
    if args.action == "animate":
        if not args.first:
            raise ValueError("请提供合格首帧，当前 4.5 和 4.0 均不支持仅尾帧。")
        if "://" in args.first or (args.last and "://" in args.last):
            raise ValueError("工业首尾帧入口须用本地文件完整解码与尺寸核对，远程帧先取得合法本地副本。")
        image_value(args.first, modern)
        if args.last:
            image_value(args.last, modern)
            w, h = v45.frame_dimensions(Path(args.first).read_bytes())
            lw, lh = v45.frame_dimensions(Path(args.last).read_bytes())
            if abs((lw / lh) / (w / h) - 1) > 0.01:
                raise ValueError("首尾帧画幅不一致；须匹配首帧，不自动裁切。")
        items.append(("first_frame", "start", args.first))
        if args.last:
            items.append(("last_frame", "end", args.last))
    if args.action == "remix":
        items.append((args.role, "source", args.source_url))
        if len(args.reference) > 1:
            raise ValueError("本入口每次参考视频改编接受一张外观参考图")
    for i, raw in enumerate(getattr(args, "reference", []), 1):
        items.append(("refer_image", f"ref{i}", raw))
    contents = [{"type": "prompt", "text": prompt}]
    for role, label, raw in items:
        value = https_url(raw) if role in ("base_video", "feature_video") else image_value(raw, modern)
        contents.append({"type": role, "id": label, "url": value})
        assets.append(review.asset_label(role, label, raw))
    return {"contents": contents, "settings": settings}


def api(region, route, key, body=None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = request.Request(account.HOSTS[region] + route, data=data, headers={
        "Authorization": "Bearer " + key, "User-Agent": account.user_agent(), "Content-Type": "application/json"})
    modern_route = route in v45.ROUTES.values()
    try:
        with request.build_opener(account.NoRedirect()).open(req, timeout=60) as response:
            obj = json.load(response)
    except error.HTTPError as exc:
        try:
            detail = json.loads(exc.read(8192))
        except (OSError, ValueError):
            detail = {}
        api_errors.check(detail)
        if isinstance(detail, dict) and str(detail.get("code")) == "1103":
            raise model_access.ResourceDenied() from None
        if 400 <= exc.code < 500:
            raise api_errors.ApiRejected(f"可灵接口返回 HTTP {exc.code}") from None
        raise ValueError(f"可灵接口返回 HTTP {exc.code}") from exc
    api_errors.check(obj)
    if str(obj.get("code")) == "1103":
        raise model_access.ResourceDenied()
    if str(obj.get("code")) != "0":
        raw_code = str(obj.get("code"))
        safe_code = raw_code if raw_code.isdigit() and len(raw_code) <= 9 else "UNKNOWN"
        raise api_errors.ApiRejected(f"可灵接口未受理（code={safe_code}）")
    return obj["data"]


def get_key():
    key, _ = account.snapshot()
    if not key:
        raise ValueError("缺少可灵凭证。用 bind 完成浏览器授权，或由宿主提供 KLING_API_KEY。")
    return key


def submit(args):
    assets = []
    args.region = account.region()
    if not getattr(args, "commercial_plan", None) or not getattr(args, "shot_id", None):
        raise ValueError("工业工作流必须配对提供 --commercial-plan 与 --shot-id；未提交。")
    # Gate before any large media encoding as well as again at approved submission.
    args.commercial_binding = commercial.gate(args.commercial_plan, args.shot_id, args)
    identity = account.snapshot() if args.action in model_access.ACTIONS and args.region == "cn" else None
    args.model_selection = model_access.selection(args, args.region, identity)
    route = v45.choose(args, args.region, ROUTES)
    body = build(args, assets, route=route)
    assets.append(args.commercial_binding)
    return review.handle(args, body, assets, route, api, identity=identity)


def collect(args):
    path = jobs.checked_path(args.state)
    state = json.loads(path.read_text(encoding="utf-8"))
    if state["region"] not in account.HOSTS or state["action"] not in ROUTES:
        raise ValueError("任务记录中的区域或类型无效")
    if state.get("status") in ("not_submitted", "rejected", "rejected_resource", "rejected_balance"):
        raise ValueError("该记录明确未受理；请核对原单与权限，不重提原 state；调整方案须独立新预览。")
    if state.get("route") in v45.ROUTES.values() and state["region"] != "cn":
        raise ValueError("4.5 Preview 仅支持北京区任务。")
    if state["region"] != account.region():
        raise ValueError("请切回原任务区域和账号后再查询，不能跨区发送凭证。")
    key = get_key()
    if state.get("credential_sha256") not in (None, jobs.key_hash(key)):
        raise ValueError("账号已变化，请切回原凭据。")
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
        result = {"status": "submission_unknown", "state": str(path), "model": state.get("model"), "route": state.get("route")}
        if state.get("external_task_id"):
            result["tracking_id"] = state["external_task_id"]
        if task_id:
            rows = api(state["region"], "/tasks?" + parse.urlencode({"task_ids": task_id}), key)
            row = next((r for r in rows if str(r.get("id")) == str(task_id)), None)
            if row is None:
                result = {"task_id": task_id, "status": "not_yet_visible", "model": state.get("model"), "route": state.get("route")}
            else:
                if row.get("external_id") and state.get("external_task_id") and row["external_id"] != state["external_task_id"]:
                    raise ValueError("原任务外部编号不符。")
                status = row["status"]
                if status not in ("submitted", "processing", "succeeded", "failed"):
                    raise ValueError("任务状态未知，请只查询原单。")
                result = {"task_id": task_id, "status": status, "model": state.get("model"), "route": state.get("route")}
                if status in ("submitted", "processing"):
                    preflight.record_result(path, state, row, {}, result)
                if state.get("external_task_id"):
                    result["tracking_id"] = state["external_task_id"]
                if status == "succeeded":
                    media_rows = [m for m in row.get("outputs") or [] if m.get("type") == kind]
                    output = next((m for m in media_rows if m.get("url")), media_rows[0] if media_rows else {})
                    preflight.record_result(path, state, row, output, result)
                    url = output.get("url")
                    if not url:
                        raise ValueError("服务端已完成但未返回对应媒体，请用原任务查询。")
                    url = https_url(url)
                    if args.output:
                        target = Path(args.output)
                        if (target.exists() or target.is_symlink()
                                or target.resolve() in (path, review.preview_path(path))):
                            raise ValueError("输出文件已存在或与记录冲突，为保留原片不覆盖；请换新文件名。")
                        fetch_output(url, target)
                        result["file"] = str(target.resolve())
                        preflight.record_file(path, result["file"])
                        state["file"] = result["file"]
                        if kind == "video":
                            try:
                                measured = media.probe(target)
                            except ValueError as exc:
                                result["media_check"] = "not_run_or_failed"
                                result["media_check_note"] = str(exc)
                            else:
                                preflight.record_media(path, measured)
                                result["measured"] = measured
                    else:
                        result["url"] = url
                    return result
                if status == "failed":
                    preflight.record_result(path, state, row, {}, result)
                    raise ValueError(f"生成失败，任务号 {task_id}；请在原区域核对，未自动重提。")
            if not state.get("task_id"):
                return result
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return result
        time.sleep(min(10, remaining))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("auth", help="只读查看账号状态、区域与 4.5 Preview 权限依据")
    commands.add_parser("bind", help="用浏览器绑定当前账号")
    for name in ROUTES:
        sub = commands.add_parser(name)
        sub.add_argument("--prompt-file", required=True,
                         help="UTF-8 提示词文本文件；文生视频、首尾帧生成和图像生成都需要")
        sub.add_argument("--state", required=True, help="每项任务一个固定 JSON 路径")
        sub.add_argument("--commercial-plan", help="工业工作流必填，与 --shot-id 成对；本地产品事实 JSON")
        sub.add_argument("--shot-id", help="工业工作流必填，计划内实际镜头 ID")
        mode = sub.add_mutually_exclusive_group()
        mode.add_argument("--dry-run", action="store_true", help="本地预检，不保存预览编号")
        mode.add_argument("--submit-approved", metavar="REVIEW_ID", help="用户确认本次预览后提交一次")
        if name in ("image", "remix"):
            sub.add_argument("--reference", action="append", default=[])
        if name == "image":
            sub.add_argument("--aspect-ratio", choices=IMAGE_RATIOS, default="1:1")
        if name in ("text-video", "animate"):
            sub.add_argument("--model", choices=("4.5-preview", "4.5", "4.0"), default="4.5-preview",
                             help="默认明确请求 4.5 Preview；4.0 仅供另行确认，不自动降级")
            sub.add_argument("--resolution", choices=("1080p",))
            sub.add_argument("--prompt-mode", choices=("director",))
        if name == "text-video":
            sub.add_argument("--aspect-ratio", choices=(*VIDEO_RATIOS, "adaptive"),
                             help="默认明确 16:9；adaptive 须另行显式选择")
        if name in ("text-video", "animate", "remix"):
            sub.add_argument("--duration", type=int, default=None if name == "remix" else 5,
                             help="秒；4.5 Preview 为 3–45 整数，4.0 为 3–30 整数")
        if name == "animate":
            sub.add_argument("--first", required=True)
            sub.add_argument("--last")
        if name == "remix":
            sub.add_argument("--model", choices=("4.0",), required=True, help="明确选择旧模型；独立确认本次预览")
            sub.add_argument("--role", choices=("base_video", "feature_video"), required=True)
            sub.add_argument("--source-url", required=True)
            sub.add_argument("--audio", choices=("native", "original"), default="native")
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
        identity = account.snapshot()
        key, source = identity
        credentials = account.credential_status(region, key)
        result = {"region": region, "credentials": credentials, "source": source,
                  "access_45": {name: model_access.check(identity, region, name)[0]
                                for name in model_access.ACTIONS}}
        if credentials == "rejected":
            result["access_45"] = {name: "unknown" for name in model_access.ACTIONS}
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
    except api_errors.BalanceError as exc:
        print(json.dumps(api_errors.guidance(exc.code), ensure_ascii=False), file=sys.stderr)
        sys.exit(1)
    except FileExistsError:
        sys.exit("该任务记录已存在，请用 collect 查询原单。")
    except KeyboardInterrupt:
        sys.exit("操作中断。如已发起提交，请只查原记录。")
    except (ValueError, KeyError, OSError, TypeError) as exc:
        sys.exit(str(exc))
