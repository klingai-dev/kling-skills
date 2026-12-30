# 2026-12-30: release adaptation, kling-storyboard-grid-to-video
# Modified 2026-12-29: kling-storyboard-grid-to-video independent TTS; raw synchronous receipt, never re-POST.
"""可选可灵 TTS：一次单独确认、一次 POST；同步音频回执本地恢复，不自动重提。"""
import argparse
import json
import math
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
    if not text or len(text) > 1000:
        raise ValueError("可灵 TTS 每次须有 1–1000 字符；长文另行分段确认，不自动删改。")
    if any(ord(c) < 32 and c not in "\n\t\r" for c in text):
        raise ValueError("TTS 正文含异常控制字符。")
    if not math.isfinite(args.speed) or not 0.8 <= args.speed <= 2.0:
        raise ValueError("语速须为 0.8–2.0。")
    preflight.identifier(args.voice_id)
    return {"text": text, "voice_language": args.language, "voice_id": args.voice_id, "voice_speed": args.speed}


def normalize(row):
    if not isinstance(row, dict):
        raise ValueError("TTS 回执格式无效，保留原单。")
    audios = row.get("audios")
    if audios is None:
        audios = (row.get("task_result") or {}).get("audios", [])
    if not isinstance(audios, list):
        raise ValueError("TTS audios 返回格式无效，保留原单。")
    clean = []
    for audio in audios:
        if not isinstance(audio, dict) or not audio.get("url"):
            continue
        item = {"url": preflight.public_url(audio["url"])}
        if audio.get("id") is not None:
            item["id"] = preflight.identifier(audio["id"])
        if audio.get("duration") is not None:
            item["duration"] = preflight.number(audio["duration"])
        clean.append(item)
    status = row.get("task_status") or row.get("status")
    # The real synchronous route may return only audios, with no task_id/task_status.
    if clean and status in (None, "succeed", "succeeded", "success"):
        status = "succeeded"
    elif status in ("failed", "fail"):
        status = "failed"
    else:
        status = "response_unknown"
    out = {"status": status, "audios": clean}
    if row.get("task_id") is not None:
        out["task_id"] = preflight.identifier(row["task_id"])
    if row.get("usage") is not None:
        out["usage"] = row["usage"]
    if row.get("billing") is not None:
        out["billing"] = preflight.billing(row["billing"])
    return out


def generate(args):
    body = payload(args)
    state = jobs.checked_path(args.state)
    area = account.region()
    preview = {"status": "dry_run" if args.dry_run else "awaiting_confirmation", "action": "tts", "route": ROUTE,
               "model": "kling-tts", "region": area, "text": body["text"], "settings": {k: v for k, v in body.items() if k != "text"},
               "planned_tasks": 1, "generation_tasks": 0,
               "billing_type": "可灵 B 端 TTS 独立朗读，1次请求（实际计费单位未核查）；不含配乐、声线克隆或口型",
               "price": {"amount": None, "amount_status": "unknown", "display": "金额未知，费用类型TTS/1次朗读请求；实际计费单位未核查，未查询实时价格"},
               "payload_sha256": review.digest(body), "network_requests": 0, "materials": [],
               "authorization_instruction": "完整展示预览和未知费用，下一条用户单独明确批准本次朗读后才运行 --submit-approved REVIEW_ID。",
               "skillId": account.package_metadata()["skillId"], "skillVersion": account.package_metadata()["skillVersion"],
               "channel": None if account.dnt() else account.package_metadata()["channel"]}
    if args.dry_run:
        return preview
    key, source = account.snapshot()
    if key and key in json.dumps(body, ensure_ascii=False):
        raise ValueError("输入包含凭据，未提交。")
    cred = jobs.key_hash(key) if key else None
    fingerprint = review.digest([account.USER_AGENT, account.user_agent(), account.package_metadata(), account.dnt(),
                                 str(state), area, ROUTE, body, preview['price'], preview['billing_type']])
    pending = review.preview_path(state)
    state.parent.mkdir(parents=True, exist_ok=True)
    with jobs.state_lock(pending):
        if state.exists():
            raise FileExistsError("已有 TTS 记录；只 collect 取回，不重复 POST。")
        saved = review.load(pending)
        def seal(row):
            return review.digest([fingerprint, row.get('nonce'), row.get('created'), cred, source])[:32]
        same = (review.fresh(saved) and saved.get('nonce') and saved.get('id') == seal(saved)
                and saved.get("fingerprint") == fingerprint
                and saved.get("credential") == cred and saved.get("source") == source)
        if args.submit_approved is None:
            if not same:
                saved = {"nonce": secrets.token_hex(16), "created": int(time.time()), "fingerprint": fingerprint,
                         "credential": cred, "source": source, "used": False}
                saved['id'] = seal(saved)
                jobs.save(pending, saved)
            preview.update(review_id=saved["id"], expires_at_unix=saved["created"] + review.TTL,
                           needs_bind=not bool(key), account_fingerprint=cred, credential_source=source)
            return preview
        if not same or saved.get("id") != args.submit_approved or not key:
            raise ValueError("确认已失效、内容/账号变化或未绑定；重新预览并等待用户单独确认。")
        if account.snapshot() != (key, source) or account.region() != area:
            raise ValueError("账号或区域已变化，未提交。")
        saved["used"] = True
        jobs.save(pending, saved)
        with jobs.state_lock(state):
            meta = account.package_metadata()
            receipt = {"action": "tts", "region": area, "status": "submission_unknown", "route": ROUTE,
                       "model": "kling-tts", "created_ms": time.time_ns() // 1000000,
                       "credential_sha256": cred, "credential_source": source, "payload_sha256": review.digest(body),
                       "text_sha256": jobs.key_hash(body["text"]), "settings": preview["settings"],
                       "skill_name": meta.get("user_agent_name") or account.USER_AGENT.split("/")[0],
                       "skill_version": account.USER_AGENT.split("/")[1], "qc": {"result": "not_run"},
                       "channel": None if account.dnt() else meta["channel"], "user_agent": account.user_agent(),
                       "billing": None, "billing_status": "unknown"}
            jobs.save(state, receipt, create=True)
            try:
                row = api(area, ROUTE, key, body)
                receipt["original_response"] = preflight.raw_response(row)
                jobs.save(state, receipt)
                receipt.update(normalize(row))
                receipt["billing_status"] = "reported" if row.get("billing") is not None else "unknown"
                jobs.save(state, receipt)
            except api_errors.BalanceError as exc:
                receipt.update(status="rejected_balance", error_code=exc.code, original_response=getattr(exc, "original_response", None))
                jobs.save(state, receipt)
                raise
            except api_errors.ApiRejected as exc:
                receipt["original_response"] = getattr(exc, "original_response", None)
                receipt["status"] = "rejected"
                jobs.save(state, receipt)
                raise ValueError("TTS 明确未受理；保留原记录，不自动重提。") from None
            except Exception as exc:
                if getattr(exc, "original_response", None) is not None:
                    receipt["original_response"] = exc.original_response
                jobs.save(state, receipt)
                raise ValueError("TTS 提交结果不明，原 state 已保留；在原账号区域核对原单，不重提。") from None
    return {k: receipt.get(k) for k in ("action", "task_id", "status", "model", "route")}


def collect(args):
    path = jobs.checked_path(args.state)
    row = json.loads(path.read_text(encoding="utf-8"))
    if (row.get("action") != "tts" or row.get("region") not in account.HOSTS
            or row.get('skill_name') != account.package_metadata()['skillId']
            or row.get('route') != ROUTE or row.get('model') != 'kling-tts'):
        raise ValueError("非可灵 TTS 回执。")
    result = {k: row.get(k) for k in ("action", "task_id", "status", "model", "route")}
    audios = row.get("audios") or []
    if row.get("status") not in ("succeed", "succeeded") or not audios or not audios[0].get("url"):
        raise ValueError("原回执无成功音频；在原账号区域控制台核对原单，不虚构查单路由、不自动重提。")
    audio = audios[0]
    result.update(audio_id=audio.get("id"), reported_seconds=audio.get("duration"))
    if args.output:
        target = Path(args.output).absolute()
        if target.resolve() in (path, review.preview_path(path)):
            raise ValueError("输出不能覆盖任务记录。")
        fetch_output(audio["url"], target)
        preflight.record_file(path, str(target.resolve()))
        result.update(file=str(target.resolve()), file_sha256=media.sha(target))
        try:
            measured = media.audio_info(target)
        except ValueError as exc:
            preflight.record_check_failure(path, str(exc))
            result.update(media_check="not_run_or_failed", media_check_note=str(exc))
        else:
            preflight.record_media(path, measured)
            result.update(media_check="passed", measured=measured)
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
    args = parser.parse_args()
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
