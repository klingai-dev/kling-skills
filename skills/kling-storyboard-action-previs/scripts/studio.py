# 2026-12-30: release adaptation, kling-storyboard-action-previs
# Modified 2026-12-29: kling-storyboard-action-previs B-end current Kling 4.5 flat API; no legacy video/remix or account auto-probes.
"""Explicit image/text-video/animate/reference-video; previews are offline and submission is once-only."""
import argparse
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path
from urllib import error, parse, request

import account
import api_errors
import contract
import jobs
import ledger
import media
import preflight
import review
from download import fetch_output

ROUTES = contract.ROUTES


class ResponseDict(dict):
    pass


class ResponseList(list):
    pass


def build(args, materials=None, *, route=None):
    if route is not None and route != ROUTES.get(args.action):
        raise ValueError("不允许替换为旧接口或模型。")
    return contract.build(args, materials if materials is not None else [])


def rejected(obj, status=None):
    try:
        api_errors.check(obj)
    except api_errors.BalanceError as exc:
        exc.original_response = obj
        raise
    code = str(obj.get("code", "")) if isinstance(obj, dict) else ""
    if status is None and (not isinstance(obj, dict) or not code.strip() or obj.get('code') is None):
        exc = ValueError('缺少业务码，受理结果未知，请只查原单。')
        exc.original_response = obj
        raise exc
    if status is not None or code != "0":
        exc = api_errors.ApiRejected("可灵接口明确未受理（请核对原回执与权限；不自动重提或换模型）。")
        exc.code, exc.original_response = code or str(status), obj
        raise exc


def api(region, route, key, body=None):
    if region not in account.HOSTS:
        raise ValueError("未知区域。")
    if body is not None and route not in (*ROUTES.values(), "/v1/audio/tts"):
        raise ValueError("拒绝未列明的生成接口。")
    if body is None:
        uri = parse.urlsplit(route)
        selectors = parse.parse_qs(uri.query, keep_blank_values=True)
        if (uri.scheme or uri.netloc or uri.path != "/tasks" or uri.fragment or len(selectors) != 1
                or not set(selectors) <= {"task_ids", "external_task_ids"}
                or any(len(values) != 1 or not values[0] for values in selectors.values())):
            raise ValueError("GET/tasks必须且只能选择task_ids或external_task_ids。")
        jobs.task_query(**{name: values[0] for name, values in selectors.items()})
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    req = request.Request(account.HOSTS[region] + route, data=data, headers={"Authorization": "Bearer " + key,
                          "User-Agent": account.user_agent(), "Content-Type": "application/json"})
    try:
        with request.build_opener(account.NoRedirect()).open(req, timeout=60) as response:
            obj = json.load(response)
    except error.HTTPError as exc:
        try:
            obj = json.loads(exc.read())
        except (ValueError, OSError):
            obj = {"http_status": exc.code, "response": "unparseable"}
        if 400 <= exc.code < 500:
            rejected(obj, exc.code)
        failure = ValueError("网关/服务器错误，受理结果未知。")
        failure.original_response = obj
        raise failure from None
    if not isinstance(obj, dict):
        failure = ValueError("响应封装异常，受理结果未知。")
        failure.original_response = obj
        raise failure
    rejected(obj)
    value = obj.get("data")
    if isinstance(value, list):
        out = ResponseList(ResponseDict(row) if isinstance(row, dict) else row for row in value)
        for row in out:
            if isinstance(row, ResponseDict):
                row.original_response = obj
    elif isinstance(value, dict):
        out = ResponseDict(value)
    else:
        failure = ValueError("响应data格式未知。")
        failure.original_response = obj
        raise failure
    out.original_response = obj
    return out


def submit(args):
    args.region = getattr(args, "region", None) or account.region()
    materials = []
    body = build(args, materials)
    return review.handle(args, body, materials, ROUTES[args.action], api)


def collect(args):
    path = jobs.checked_path(args.state)
    state = json.loads(path.read_text(encoding="utf-8"))
    if state.get("skill_name") != account.package_metadata()["skillId"]:
        raise ValueError("请用原技能查询，不混用来源。")
    if (state.get("region") not in account.HOSTS or state.get("action") not in ROUTES
            or state.get("route") != ROUTES[state["action"]]
            or state.get("model") != ROUTES[state["action"]].rsplit('/', 1)[1]):
        raise ValueError("原记录区域/类型/路由不符，不切换模型查询。")
    if state.get("status") in ("not_submitted", "rejected", "rejected_resource", "rejected_balance"):
        raise ValueError("原请求明确未受理；保留原 state，调整方案须另建新预览并授权。")
    if state["region"] != account.region():
        raise ValueError("请切回原任务区域，不能跨区发送凭据。")
    key, source = account.snapshot()
    if not key or state.get("credential_sha256") != jobs.key_hash(key):
        raise ValueError("账号已变化或缺少原凭据，请切回原身份。")
    if state.get("credential_source") not in (None, source):
        raise ValueError("凭据来源变化，请核对原身份。")
    if args.wait < 0:
        raise ValueError("等待秒数须为非负。")
    if args.task_id and state.get("task_id") and str(state["task_id"]) != args.task_id:
        raise ValueError("原记录已对应其他任务号。")
    deadline = time.monotonic() + args.wait
    kind = "image" if state["action"] == "image" else "video"
    while True:
        if not state.get("task_id"):
            state = jobs.recover(api, path, key, args.task_id)
        task_id = state.get("task_id")
        result = {"status": "submission_unknown", "state": str(path), "task_id": task_id,
                  "model": state["model"], "route": state["route"], "external_task_id": state.get("external_task_id")}
        if task_id:
            rows = api(state["region"], jobs.task_query(task_ids=task_id), key)
            if not isinstance(rows, list):
                raise ValueError("查单响应异常，只查原单。")
            matches = [r for r in rows if isinstance(r, dict) and str(r.get('id')) == str(task_id)]
            if len(matches) > 1:
                raise ValueError('原任务号匹配多个结果，不采用歧义回执。')
            row = matches[0] if matches else None
            if row is None:
                result["status"] = "not_yet_visible"
            else:
                jobs.check_external(row, state['external_task_id'])
                if row.get('product_type') in ('image', 'video') and row['product_type'] != kind:
                    raise ValueError('媒体类型与原单不符，不采用该回执。')
                outputs = row.get("outputs")
                if outputs is not None and not isinstance(outputs, list):
                    preflight.record_result(path, state, row, {}, result)
                    raise ValueError("原终态/回执已保存，outputs格式未知，只查原单。")
                media_rows = [o for o in outputs or [] if isinstance(o, dict) and o.get("type") == kind]
                output = next((o for o in media_rows if o.get("url")), media_rows[0] if media_rows else {})
                preflight.record_result(path, state, row, output, result)
                status = row.get("status")
                if status not in ("submitted", "processing", "succeeded", "failed"):
                    raise ValueError("原响应/未知状态已落盘，继续查询原单，不重提。")
                if status == "failed":
                    raise ValueError("生成失败，原终态/原响应/真实用量已保存；不自动重提。")
                if status == "succeeded":
                    if not output.get("url"):
                        raise ValueError("原单完成但无对应媒体；终态已保存，继续核对原单。")
                    url = preflight.public_url(output["url"])
                    if args.output:
                        target = Path(args.output).absolute()
                        if target.resolve() in (path, review.preview_path(path)):
                            raise ValueError("输出不能覆盖任务记录。")
                        fetch_output(url, target)
                        preflight.record_file(path, str(target.resolve()))
                        result.update(file=str(target.resolve()), file_sha256=preflight.sha(target))
                        try:
                            measured = media.probe(target) if kind == "video" else preflight.image(target)
                        except ValueError as exc:
                            preflight.record_check_failure(path, str(exc))
                            result.update(media_check="not_run_or_failed", media_check_note=str(exc))
                        else:
                            preflight.record_media(path, measured)
                            result.update(measured=measured, media_check="passed")
                    else:
                        result["url"] = url
                    return result
        if not task_id:
            return result
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return result
        time.sleep(min(10, remaining))


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    commands = p.add_subparsers(dest="action", required=True)
    commands.add_parser("auth", help="明确执行才联网只读查凭据状态；生成预览不调用")
    commands.add_parser("bind", help="用户单独要求才运行官方浏览器设备绑定")
    for name in ROUTES:
        sub = commands.add_parser(name)
        sub.add_argument("--prompt-file", required=True)
        sub.add_argument("--state", required=True)
        sub.add_argument("--quote-file", help="可选的可追溯有效报价JSON，不是实际账单")
        mode = sub.add_mutually_exclusive_group()
        mode.add_argument("--dry-run", action="store_true")
        mode.add_argument("--submit-approved", metavar="REVIEW_ID")
        if name == "image":
            sub.add_argument("--reference", action="append", default=[])
            sub.add_argument("--reference-id", action="append", default=[])
            sub.add_argument("--reference-role", action="append", default=[])
            sub.add_argument("--aspect-ratio", choices=contract.IMAGE_RATIOS, default="1:1")
        else:
            sub.add_argument("--duration", type=int, default=5)
            sub.add_argument("--resolution", choices=("480p", "1080p"), default="1080p")
            sub.add_argument("--prompt-mode", choices=("director", "precision"), default="director")
            sub.add_argument("--precision-whitelist-file", help="企业白名单声明：enabled/model/region/account_sha256/source/expires_at")
            if name != "animate":
                sub.add_argument("--aspect-ratio", choices=contract.VIDEO_RATIOS, default="16:9")
            if name == "animate":
                sub.add_argument("--first", required=True)
                sub.add_argument("--last")
            if name == "reference-video":
                sub.add_argument("--reference", action="append", default=[])
                sub.add_argument("--reference-id", action="append", default=[])
                sub.add_argument("--reference-role", action="append", default=[])
    sub = commands.add_parser("collect")
    sub.add_argument("--state", required=True)
    sub.add_argument("--output")
    sub.add_argument("--task-id")
    sub.add_argument("--wait", type=int, default=0)
    sub = commands.add_parser("cancel-review")
    sub.add_argument("--state", required=True)
    sub = commands.add_parser("accept", help="人工实际看过后记录QC，不替代AI或技术检查")
    sub.add_argument("--state", required=True)
    sub.add_argument("--result", choices=ledger.RESULTS, required=True)
    sub.add_argument("--note", default="")
    sub.add_argument("--reviewer", required=True)
    sub = commands.add_parser("mute", help="本地严格静音副本；无接口声音开关")
    sub.add_argument("--input", required=True)
    sub.add_argument("--output", required=True)
    return p


def main():
    p = parser()
    args = p.parse_args()
    if args.action == "bind":
        node = shutil.which("node")
        if not node:
            p.error("浏览器绑定需要预置Node.js 18+")
        raise SystemExit(subprocess.call([node, str(Path(__file__).with_name("bind.mjs")), account.region()]))
    if args.action == "auth":
        region = account.region()
        key, source = account.snapshot()
        result = {"region": region, "credentials": account.credential_status(region, key), "source": source,
                  "access_45": "not_probed", "precision_whitelist": "not_probed"}
    elif args.action == "collect":
        result = collect(args)
    elif args.action == "cancel-review":
        result = review.cancel(args.state)
    elif args.action == "accept":
        result = ledger.accept(args.state, args.result, args.note, args.reviewer)
    elif args.action == "mute":
        result = media.mute(args.input, args.output)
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
        sys.exit("原state已存在，禁止重复提交；只collect查原单。")
    except KeyboardInterrupt:
        sys.exit("已中断；如发起过提交，只查原state。")
    except (ValueError, OSError, KeyError, TypeError) as exc:
        sys.exit(str(exc))
