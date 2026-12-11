"""Generate, resume and review individual items in a Kling project."""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib import parse, request

import account
import project
import sequence
from mediaio import current, https_url, request_fingerprint, state_path, write_json

ROUTES = {"image": "/image-generation/kling-4.0", "video": "/image-to-video/kling-4.0"}


def api(area, route, key, payload=None):
    body = None if payload is None else json.dumps(payload).encode()
    req = request.Request(account.HOSTS[area] + route, data=body, headers={
        "User-Agent": account.user_agent(), "Authorization": "Bearer " + key, "Content-Type": "application/json"})
    with request.build_opener(account.NoRedirect()).open(req, timeout=60) as response:
        data = json.load(response)
    if data.get("code") != 0:
        raise ValueError(f"API code={data.get('code')} request_id={data.get('request_id')}")
    return data["data"]


def submit(root, doc, item, kind, dry):
    payload = project.payload(root, doc, item, kind)
    fingerprint = request_fingerprint(payload)
    state_file = state_path(root, item, kind)
    if dry:
        return {"dry_run": True, "route": ROUTES[kind], "settings": payload["settings"],
                "inputs": [part["type"] for part in payload["contents"]]}
    if state_file.exists():
        state = json.loads(state_file.read_text(encoding="utf-8"))
        if state.get("fingerprint") != fingerprint:
            raise ValueError(f"本版本的生成内容已变更。如需重新生成，先更新 {kind}_take。")
        return {"existing": True, **state}
    area = account.region()
    key, _ = account.key_and_source()
    account.require_accepted(account.credential_status(area, key))
    state_file.parent.mkdir(parents=True, exist_ok=True)
    state = {"item": item["id"], "kind": kind, "region": area, "fingerprint": fingerprint,
             "take": item.get(kind + "_take", 1), "status": "submission_unknown"}
    with state_file.open("x", encoding="utf-8") as f:
        json.dump(state, f)
        f.flush()
        os.fsync(f.fileno())
    data = api(area, ROUTES[kind], key, payload)
    if not data.get("id"):
        raise ValueError("提交状态未知，请核对原区域控制台任务记录后续查。")
    state.update(task_id=str(data["id"]), status=data.get("status", "submitted"))
    write_json(state_file, state)
    return state


def download(root, state, url):
    https_url(url)
    directory = root / "media" / state["item"]
    directory.mkdir(parents=True, exist_ok=True)
    with request.urlopen(url, timeout=120) as src, tempfile.NamedTemporaryFile(dir=directory, delete=False) as f:
        tmp = Path(f.name)
        try:
            header = src.read(16)
            if state["kind"] == "video" and header[4:8] == b"ftyp":
                suffix = ".mp4"
            elif state["kind"] == "image" and header.startswith(b"\x89PNG\r\n\x1a\n"):
                suffix = ".png"
            elif state["kind"] == "image" and header.startswith(b"\xff\xd8\xff"):
                suffix = ".jpg"
            elif state["kind"] == "image" and header.startswith(b"RIFF") and header[8:12] == b"WEBP":
                suffix = ".webp"
            else:
                raise ValueError("下载内容未识别为预期图片或 MP4，请续查原任务。")
            f.write(header)
            shutil.copyfileobj(src, f)
            f.close()
            dest = directory / (state["kind"] + "-v" + str(state["take"]) + suffix)
            os.replace(tmp, dest)
            return dest.relative_to(root).as_posix()
        finally:
            tmp.unlink(missing_ok=True)


def collect(root, item, kind, wait, take):
    path = state_path(root, item, kind, take)
    state = json.loads(path.read_text(encoding="utf-8"))
    if state.get("artifact") and (root / state["artifact"]).is_file():
        return state
    task_id = state.get("task_id")
    if not task_id:
        raise ValueError("提交状态未知，请先核对原区域任务号，再回填 task_id。请勿重新提交。")
    key, _ = account.key_and_source()
    if not key:
        account.require_accepted("missing")
    deadline = time.monotonic() + wait
    while True:
        rows = api(state["region"], "/tasks?" + parse.urlencode({"task_ids": task_id}), key)
        row = next((r for r in rows if str(r.get("id")) == str(task_id)), None)
        if not row:
            raise ValueError("当前查不到该任务，请稍后用原任务记录续查。")
        status = row["status"]
        if status not in ("submitted", "processing", "succeeded", "failed"):
            raise ValueError("无法识别任务状态，请续查原任务。")
        if status == "succeeded":
            result = next((r for r in row.get("outputs", []) if r.get("type") == kind and r.get("url")), None)
            if not result:
                raise ValueError("任务完成，尚未取得对应媒体链接。")
            state["artifact"] = download(root, state, result["url"])
        if status in ("succeeded", "failed"):
            state["status"] = status
            write_json(path, state)
            return state
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return {**state, "status": status}
        time.sleep(min(remaining, 5))


def review_draft(path, doc, items, selected, fetch_frames):
    preference = path.with_suffix(".review.json")
    if selected is None and preference.exists():
        selected = json.loads(preference.read_text(encoding="utf-8"))["format"]
    if selected is None:
        return {"status": "awaiting_review_format", "question": "镜头已拆好。你想用哪种方式审稿？",
                "options": {"excel": "Excel 表格，逐行改镜头、台词和时长",
                            "html": "HTML 网页，在浏览器里看图、改镜头"}}
    if selected == "excel":
        import workbook
        output = workbook.export(path, doc, fetch_frames)
    elif selected == "html":
        output = project.review(path, doc, items)
    else:
        raise ValueError("审稿方式须为 excel 或 html")
    write_json(preference, {"format": selected})
    return {"status": "ready", "format": selected, **output}


def main():
    parser = argparse.ArgumentParser(description=__doc__, epilog="账号检查 --auth-status；浏览器设备授权 --bind")
    if sys.argv[1:] == ["--auth-status"]:
        area = account.region()
        key, source = account.key_and_source()
        status = account.credential_status(area, key)
        print(json.dumps({"credentials": status, "source": source, "region": area}))
        account.require_accepted(status)
        return
    if sys.argv[1:] == ["--bind"]:
        node = shutil.which("node")
        if not node:
            raise ValueError("浏览器绑定需要 Node.js 18+")
        raise SystemExit(subprocess.call([node, str(Path(__file__).with_name("bind.mjs")), account.region()]))
    commands = parser.add_subparsers(dest="action", required=True)
    for name in ["plan", *project.KINDS, "collect", "review", project.REVIEW, "workbook", "apply-sheet", "approve"]:
        cmd = commands.add_parser(name)
        cmd.add_argument("--project", required=True, type=Path)
        if name == "review":
            cmd.add_argument("--format", choices=("excel", "html"), help="用户选定的审稿方式")
        if name in ("review", "workbook"):
            cmd.add_argument("--fetch-frames", action="store_true", help="下载项目指定的 HTTPS 首帧并嵌入工作簿")
        if name == "apply-sheet":
            cmd.add_argument("--sheet", required=True, type=Path, help="导演修改过的 Excel 工作簿")
        if name in (*project.KINDS, "collect"):
            cmd.add_argument("--item", required=True, help="项目内稳定的图片或镜头编号")
        if name in project.KINDS:
            cmd.add_argument("--dry-run", action="store_true")
        if name == "collect":
            cmd.add_argument("--kind", choices=project.KINDS, default="image")
            cmd.add_argument("--wait", type=int, default=0)
            cmd.add_argument("--take", type=int, help="续查指定旧版")
    args = parser.parse_args()
    path = args.project.resolve()
    doc = json.loads(path.read_text(encoding="utf-8-sig"))
    items = project.validate(doc)
    if args.action == "plan":
        result = project.plan(doc, items)
    elif args.action == "review":
        result = review_draft(path, doc, items, args.format, args.fetch_frames)
    elif args.action == project.REVIEW:
        result = project.review(path, doc, items)
    elif args.action == "workbook":
        import workbook
        result = workbook.export(path, doc, args.fetch_frames)
    elif args.action == "apply-sheet":
        import workbook
        result = workbook.apply(path, doc, args.sheet)
    elif args.action == "approve":
        result = {"approved_clips": sequence.approve(doc)}
        for key, group in sequence.groups(doc).items():
            state = current(path.parent, group, "video", lambda: project.payload(path.parent, doc, group, "video"))
            if state["status"] == "stale":
                doc.setdefault("clip_takes", {})[key] = group["video_take"] + 1
        write_json(path, doc)
    else:
        if args.item in items:
            item = items[args.item]
        elif args.action == "video":
            if not sequence.approved(doc):
                raise ValueError("生成片段前请确认当前故事板。")
            item = sequence.groups(doc).get(args.item)
        elif args.action == "collect" and args.kind == "video":
            # A submitted clip remains collectible after re-editing or regrouping the board.
            import re
            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,59}", args.item):
                raise ValueError("片段编号无效")
            item = {"id": args.item, "video_take": doc.get("clip_takes", {}).get(args.item, 1)}
        else:
            item = None
        if not item:
            raise ValueError("找不到项目编号 " + args.item)
        if args.action == "collect":
            result = collect(path.parent, item, args.kind, args.wait, args.take)
        else:
            if args.action == "video" and any(s.get("clip_id") for s in items.values()) and not sequence.approved(doc):
                raise ValueError("生成视频前请确认当前故事板。")
            result = submit(path.parent, doc, item, args.action, args.dry_run)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except FileExistsError:
        sys.exit("该版本已有提交记录，请使用 collect 续查。")
    except (KeyError, ValueError, OSError, TypeError) as exc:
        sys.exit(str(exc))
