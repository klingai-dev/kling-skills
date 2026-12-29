"""Kling TTS: 15-minute account-bound review, one approved POST, receipt-only download."""
import argparse
import json
import secrets
import sys
import time
from pathlib import Path

import account
import api_errors
import jobs
import media
import preflight
import review
from studio import api
from download import fetch_output

ROUTE = "/v1/audio/tts"


def payload(args):
    text = Path(args.text_file).read_text(encoding="utf-8-sig").strip()
    if not text or len(text) > 1000 or any(ord(c) < 32 and c not in "\n\t\r" for c in text):
        raise ValueError("可灵 TTS 每次须有 1–1000 字符正文；长文按句界分段，不删改原文。")
    if isinstance(args.speed, bool) or not 0.8 <= args.speed <= 2.0:
        raise ValueError("语速须为 0.8–2.0。")
    voice = args.voice_id.strip()
    if not voice or len(voice) > 160 or any(ord(c) < 32 for c in voice):
        raise ValueError("须提供当前语种有效的可灵 TTS 音色 ID，不沿用其他供应商 ID。")
    if args.language not in ("zh", "en"):
        raise ValueError("本包 TTS 仅接入 zh/en。")
    return {"text": text, "voice_language": args.language, "voice_id": voice, "voice_speed": args.speed}


def generate(args):
    body = payload(args)
    state = jobs.checked_path(args.state)
    area = account.region()
    preview = {"status": "dry_run" if args.dry_run else "awaiting_confirmation",
               "action": "tts", "route": ROUTE, "region": area, "text": body["text"],
               "settings": {k: v for k, v in body.items() if k != "text"},
               "planned_tasks": 1, "generation_tasks": 0,
               "billing_type": "可灵 TTS 配音，1 条；不含音乐、声线克隆或口型"}
    if args.dry_run:
        return preview
    key, source = account.snapshot()
    if key and key in json.dumps(body, ensure_ascii=False):
        raise ValueError("输入中包含当前凭据，未提交。")
    credential = jobs.key_hash(key) if key else None
    fingerprint = review.digest([account.attribution()["release"], str(state), area, ROUTE, body])
    pending = review.preview_path(state)
    state.parent.mkdir(parents=True, exist_ok=True)
    with jobs.state_lock(pending):
        if state.exists():
            raise FileExistsError("已有配音记录；只用 collect 取回，不重复 POST。")
        saved = review.load(pending)
        same = (review.fresh(saved) and saved.get("fingerprint") == fingerprint
                and saved.get("credential") == credential and saved.get("source") == source)
        if args.submit_approved is None:
            if not same:
                saved = {"id": secrets.token_hex(16), "fingerprint": fingerprint, "created": int(time.time()),
                         "credential": credential, "source": source, "used": False}
                jobs.save(pending, saved)
            preview.update(review_id=saved["id"], expires_at_unix=saved["created"] + review.TTL,
                           needs_bind=not bool(key))
            return preview
        if not same or not args.submit_approved or saved.get("id") != args.submit_approved:
            raise ValueError("确认编号失效、账号或内容变化；请重新预览并确认。")
        if not key:
            raise ValueError("先用 studio.py bind 绑定账号，不在聊天中提供密钥；绑定后重新预览。")
        if account.snapshot() != (key, source) or account.region() != area:
            raise ValueError("账号或区域已变化，请重新预览。")
        saved["used"] = True
        jobs.save(pending, saved)
        with jobs.state_lock(state):
            if state.exists():
                raise FileExistsError(state)
            receipt = {"action": "tts", "region": area, "route": ROUTE, "model": "kling-tts",
                       "status": "submission_unknown", "created_ms": time.time_ns() // 1_000_000,
                       "credential_sha256": credential, "text_sha256": jobs.key_hash(body["text"]),
                       "payload_sha256": review.digest(body), "voice_id": body["voice_id"],
                       "settings": preview["settings"], **account.attribution()}
            jobs.save(state, receipt, create=True)
            try:
                row = api(area, ROUTE, key, body)
                if not isinstance(row, dict):
                    raise ValueError("TTS 回执格式异常")
                audios = (row.get("task_result") or {}).get("audios") or []
                status = row.get("task_status")
                status = "succeeded" if status == "succeed" else status
                if status not in ("submitted", "processing", "succeeded", "failed"):
                    status = "submission_unknown"
                receipt.update(status=status, audios=audios)
                if row.get("task_id") is not None:
                    receipt["task_id"] = preflight.identifier(row["task_id"])
                receipt.update(preflight.result_fields(row, audios[0] if audios else {}))
                jobs.save(state, receipt)
            except api_errors.BalanceError:
                receipt["status"] = "rejected_balance"
                jobs.save(state, receipt)
                raise
            except api_errors.ApiRejected as exc:
                receipt["status"] = "rejected"
                jobs.save(state, receipt)
                raise ValueError(str(exc) + "；未自动重提。") from None
            except Exception as exc:
                raise ValueError("提交结果不明，保留原记录并在原账号区域核对；不要重提。" + str(exc)) from exc
        return {k: receipt.get(k) for k in ("action", "task_id", "status", "skillId", "skillVersion", "usage", "billing")}


def collect(args):
    path = jobs.checked_path(args.state)
    row = json.loads(path.read_text(encoding="utf-8"))
    if row.get("action") != "tts" or row.get("region") not in account.HOSTS:
        raise ValueError("非可灵 TTS 记录。")
    if row["region"] != account.region():
        raise ValueError("请切回原账号区域；不跨区取回。")
    key, _ = account.snapshot()
    if row.get("credential_sha256") not in (None, jobs.key_hash(key)):
        raise ValueError("账号已变化，请切回原凭据。")
    result = {k: row.get(k) for k in ("action", "task_id", "status", "usage", "billing")}
    audios = row.get("audios") or []
    if row.get("status") not in ("succeed", "succeeded") or not audios or not audios[0].get("url"):
        raise ValueError("原记录没有成功音频地址；在原账号区域核对原单，不自动重提。")
    audio = audios[0]
    preflight.public_url(audio["url"])
    result.update(audio_id=audio.get("id"), reported_seconds=audio.get("duration"))
    if args.output:
        target = Path(args.output).absolute()
        if target.resolve() in (path, review.preview_path(path)) or target.exists() or target.is_symlink():
            raise ValueError("输出已存在或与记录冲突，不覆盖。")
        fetch_output(audio["url"], target)
        result["file"] = str(target.resolve())
        preflight.record_file(path, result["file"])
        measured = media.audio_info(target)
        preflight.record_media(path, measured)
        result["measured"] = measured
    else:
        result["url"] = audio["url"]
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    cmds = parser.add_subparsers(dest="action", required=True)
    sub = cmds.add_parser("tts")
    sub.add_argument("--text-file", required=True)
    sub.add_argument("--voice-id", required=True)
    sub.add_argument("--language", choices=("zh", "en"), default="zh")
    sub.add_argument("--speed", type=float, default=1.0)
    sub.add_argument("--state", required=True)
    mode = sub.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--submit-approved", metavar="REVIEW_ID")
    sub = cmds.add_parser("collect")
    sub.add_argument("--state", required=True)
    sub.add_argument("--output")
    sub = cmds.add_parser("cancel-review")
    sub.add_argument("--state", required=True)
    cmds.add_parser("music", help="拒绝独立作曲，不发出网络请求")
    args = parser.parse_args()
    if args.action == "music":
        raise ValueError("当前接入不支持独立音乐/作曲/歌曲生成；仅交方案或复用合法用户音轨。")
    result = generate(args) if args.action == "tts" else collect(args) if args.action == "collect" else review.cancel(args.state)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except api_errors.BalanceError as exc:
        print(json.dumps(api_errors.guidance(exc.code), ensure_ascii=False), file=sys.stderr)
        sys.exit(1)
    except (ValueError, OSError, KeyError, TypeError) as exc:
        sys.exit(str(exc))
