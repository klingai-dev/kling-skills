# New 2026-12-27: official Kling lip-sync (face identify, then advanced-lip-sync).
"""Official Kling lip-sync for one user-designated segment.

Two separately confirmed steps:
  lip-face  POST /v1/videos/identify-face      -> session_id + faces in the video
  lip-sync  POST /v1/videos/advanced-lip-sync  -> a lip-synced video task

Billing is separate from video generation. Nothing is retried automatically, and
a rejected or unknown submission is recorded before any error is raised.
"""
import base64
import json
import os
import secrets
import tempfile
import time
import uuid
from pathlib import Path

import account
import api_errors
import jobs
import media
import preflight
import review

FACE_ROUTE = "/v1/videos/identify-face"
SYNC_ROUTE = "/v1/videos/advanced-lip-sync"
ACTIONS = ("lip-face", "lip-sync")
MAX_AUDIO_BYTES = 5 * 1024 * 1024
MIN_AUDIO = 2.0
MAX_AUDIO = 60.0
MAX_VIDEO = 60.0


def _number(value, name, low, high):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= float(value) <= high:
        raise ValueError(f"{name} 须为 {low} 到 {high} 之间的数字。")
    return float(value)


def _faces(raw, limit=60):
    if not isinstance(raw, list):
        return []
    faces = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        face_id = item.get("face_id", item.get("faceId"))
        if isinstance(face_id, bool) or not isinstance(face_id, (str, int)) or not str(face_id).strip():
            continue
        start, end = item.get("start_time", item.get("startTime")), item.get("end_time", item.get("endTime"))
        if type(start) is not int or type(end) is not int or not 0 <= start < end:
            continue
        faces.append({"face_id": str(face_id), "start_time": start, "end_time": end})
        if len(faces) >= limit:
            break
    return faces


def _preview(args, route, model, region, inputs, settings, billing):
    return {
        "status": "dry_run" if args.dry_run else "awaiting_confirmation",
        "dry_run": args.dry_run, "action": args.action, "route": route, "region": region,
        "model": model, "inputs": inputs, "settings": settings, "planned_tasks": 1,
        "generation_tasks": 0, "billing_type": billing,
    }


def _confirm(args, api, route, inputs, preview, fingerprint, submit):
    """Shared local confirmation: binds account, region and inputs; submits at most once."""
    if args.dry_run:
        return preview
    state = jobs.checked_path(args.state)
    area = args.region
    if area != account.region():
        raise ValueError("预览区域已变更，请重新预览。")
    key, source = account.snapshot()
    mark = review.digest([account.USER_AGENT, str(state), area, route, inputs, fingerprint])
    cred = jobs.key_hash(key) if key else None
    path = review.preview_path(state)
    state.parent.mkdir(parents=True, exist_ok=True)
    if state.exists():
        raise FileExistsError(state)
    with jobs.state_lock(path):
        saved = review.load(path)
        # A preview made before the first bind has credential None and source "missing".
        preview_unbound = saved.get("credential") is None and saved.get("source") == "missing"
        base_same = (review.fresh(saved) and saved.get("fingerprint") == mark
                     and (saved.get("source") == source or preview_unbound))
        same = base_same and saved.get("credential") == cred
        bound_later = base_same and preview_unbound and bool(key)
        if args.submit_approved is None:
            if not same:
                saved = {"id": secrets.token_hex(16), "created": int(time.time()), "used": False,
                         "fingerprint": mark, "region": area, "credential": cred, "source": source,
                         "release": account.USER_AGENT}
                jobs.save(path, saved)
            preview.update(review_id=saved["id"], expires_at_unix=saved["created"] + review.TTL,
                           needs_bind=not bool(key))
            return preview
        if (not same and not bound_later) or not args.submit_approved or saved.get("id") != args.submit_approved:
            raise ValueError("预览已失效或与本次请求不符，请重新预览并确认。")
        if not key:
            raise ValueError("请先完成可灵账号绑定，再继续这次确认过的请求。")
        if not review.fresh(saved) or account.snapshot() != (key, source) or account.region() != area:
            raise ValueError("预览已超时或账号已变更，请重新确认。")
        saved["used"] = True
        jobs.save(path, saved)
    return submit(api, area, key, state)


def _initial_state(args, route, model, region, key, extra):
    meta = account.package_metadata()
    state = {
        "region": region, "action": args.action, "status": "submission_unknown", "route": route,
        "model": model, "created_ms": time.time_ns() // 1_000_000,
        "credential_sha256": jobs.key_hash(key),
        "skill_name": meta.get("user_agent_name") or account.USER_AGENT.split("/")[0],
        "skill_version": account.USER_AGENT.split("/")[1],
        "channel": (None if os.getenv("DO_NOT_TRACK", "").lower() in ("1", "true", "yes")
                    else meta.get("channel", "unknown")),
    }
    state.update(extra)
    return state


def build_face(args):
    video_id = getattr(args, "video_id", None)
    video_url = getattr(args, "video_url", None)
    if bool(video_id) == bool(video_url):
        raise ValueError("人脸识别需要 video_id 或 video_url，二选一。")
    if video_url:
        preflight.public_url(video_url)
        return {"video_url": video_url}, ["远程视频#"
                                          + review.digest(video_url)[:12]]
    value = preflight.identifier(video_id)
    return {"video_id": value}, ["可灵视频 id=" + value]


def handle_face(args, api):
    args.region = account.region()
    body, inputs = build_face(args)
    settings = {"video": inputs[0]}
    preview = _preview(args, FACE_ROUTE, "identify-face", args.region, inputs, settings,
                       "可灵人脸识别接口（对口型前置），1 次；单价以控制台为准")

    def submit(api_fn, area, key, state_path):
        with jobs.state_lock(state_path):
            if state_path.exists():
                raise FileExistsError(state_path)
            state = _initial_state(args, FACE_ROUTE, "identify-face", area, key, {"request": body})
            jobs.save(state_path, state, create=True)
        try:
            data = api_fn(area, FACE_ROUTE, key, body)
        except api_errors.BalanceError:
            state["status"] = "rejected_balance"
            jobs.save(state_path, state)
            raise
        except api_errors.ApiRejected as exc:
            state["status"] = "rejected"
            jobs.save(state_path, state)
            raise ValueError(str(exc) + "；本次未生成，请调整后重新预览。") from None
        except Exception as exc:
            # Connection errors and unexpected failures leave the receipt as submission_unknown.
            state["status"] = "submission_unknown"
            jobs.save(state_path, state)
            raise ValueError(f"提交结果待核对（{exc}）；请先在控制台或原记录核实，未自动重试。") from exc
        if not isinstance(data, dict) or not data.get("session_id"):
            state["status"] = "submission_unknown"
            jobs.save(state_path, state)
            raise ValueError("接口未返回会话编号，请在控制台核实原请求，未自动重试。")
        faces = _faces(data.get("face_data", data.get("faceData")))
        state["session_id"] = preflight.identifier(data["session_id"])
        state["faces"] = faces
        state["usage"] = {k: data[k] for k in ("final_unit_deduction",) if k in data}
        balance = data.get("final_balance_deduction")
        if isinstance(balance, dict):
            filtered = {k: v for k, v in balance.items() if k in ("quota", "list_price") and isinstance(v, str)}
            if filtered:
                state["billing"] = [filtered]
        state["status"] = "face_ready" if faces else "face_none"
        jobs.save(state_path, state)
        if not faces:
            raise ValueError("接口已返回会话，但未识别到可用人脸；原记录已保存，未自动重试。")
        return {"status": "face_ready", "state": str(state_path), "session_id": state["session_id"],
                "faces": faces, "usage": state.get("usage"), "billing": state.get("billing")}

    return _confirm(args, api, FACE_ROUTE, inputs, preview, body, submit)


def _plan(args):
    """Validate every lip-sync input and return a plan that binds into the review fingerprint."""
    face_path = jobs.checked_path(args.face_state)
    if not face_path.exists():
        raise ValueError("请先运行 lip-face，并用其结果记录作为 --face-state。")
    face = json.loads(face_path.read_text(encoding="utf-8"))
    if not isinstance(face, dict) or face.get("action") != "lip-face" or face.get("status") != "face_ready":
        raise ValueError("--face-state 不是已完成人脸识别的记录。")
    region = account.region()
    if face.get("region") != region:
        raise ValueError("请切回人脸识别时的区域。")
    key, _ = account.snapshot()
    if face.get("credential_sha256") not in (None, jobs.key_hash(key) if key else None):
        raise ValueError("账号已变化，请用当前账号重新做人脸识别。")
    faces = face.get("faces") or []
    if not isinstance(faces, list) or not faces:
        raise ValueError("原记录里没有可用人脸。")
    wanted = getattr(args, "face_id", None)
    if wanted is not None:
        chosen = next((f for f in faces if str(f.get("face_id")) == str(preflight.identifier(wanted))), None)
        if chosen is None:
            raise ValueError("指定的人脸编号不在原记录中，请核对。")
    elif len(faces) == 1:
        chosen = faces[0]
    else:
        raise ValueError("视频里有多张人脸，请用 --face-id 指定其中一张（见人脸识别结果）。")
    audio = Path(args.audio).absolute()
    if audio.is_symlink() or not audio.is_file():
        raise ValueError("音频须为真实存在的本地文件。")
    info = media.audio_info(audio)
    start = _number(args.audio_start, "audio-start", 0, 24 * 3600)
    duration = _number(args.audio_duration, "audio-duration", MIN_AUDIO, MAX_AUDIO)
    if start + duration > info["duration"] + 0.05:
        raise ValueError("音频裁剪范围超出音频总时长。")
    insert_at = _number(getattr(args, "insert_at", 0.0) or 0.0, "insert-at", 0, MAX_VIDEO)
    if insert_at + duration > MAX_VIDEO + 0.001:
        raise ValueError("插入区间超出接口视频上限 60 秒。")
    volume = _number(getattr(args, "volume", 1.0) if getattr(args, "volume", None) is not None else 1.0,
                     "volume", 0, 2)
    original = _number(getattr(args, "original_volume", 1.0) if getattr(args, "original_volume", None) is not None
                       else 1.0, "original-volume", 0, 2)
    in_ms, out_ms = int(round(insert_at * 1000)), int(round((insert_at + duration) * 1000))
    overlap = min(out_ms, chosen["end_time"]) - max(in_ms, chosen["start_time"])
    if overlap < 2000:
        raise ValueError("插入音频区间与该人脸可对口型区间重合不足 2 秒，请调整 insert-at 或时长。")
    return {
        "session_id": face["session_id"], "face_id": str(chosen["face_id"]),
        "face_window_ms": [chosen["start_time"], chosen["end_time"]],
        "audio": audio, "audio_sha256": media.sha(audio), "audio_start": start, "audio_duration": duration,
        "insert_at": insert_at, "volume": volume, "original_volume": original,
        "watermark": bool(getattr(args, "watermark", False)),
    }


def _trim_audio(plan, folder):
    target = Path(folder) / "voice.m4a"
    media.run(["-hide_banner", "-nostdin", "-n", "-i", str(plan["audio"]), "-ss", f"{plan['audio_start']:.3f}",
               "-t", f"{plan['audio_duration']:.3f}", "-vn", "-c:a", "aac", "-b:a", "128k", "-ar", "44100",
               "-ac", "2", str(target)])
    info = media.audio_info(target)
    if abs(info["duration"] - plan["audio_duration"]) > 0.2:
        raise ValueError("裁剪后的音频时长与计划不符，未提交。")
    size = target.stat().st_size
    if size > MAX_AUDIO_BYTES:
        raise ValueError("裁剪后的音频超过接口 5MB 上限，请缩短时长或降低码率。")
    return target


def _body(plan, audio_path, external):
    payload = {
        "session_id": plan["session_id"],
        "face_choose": [{
            "face_id": plan["face_id"],
            "sound_file": base64.b64encode(audio_path.read_bytes()).decode("ascii"),
            "sound_start_time": 0,
            "sound_end_time": int(round(plan["audio_duration"] * 1000)),
            "sound_insert_time": int(round(plan["insert_at"] * 1000)),
            "sound_volume": plan["volume"],
            "original_audio_volume": plan["original_volume"],
        }],
        "external_task_id": external,
    }
    if plan["watermark"]:
        payload["watermark_info"] = {"enabled": True}
    return payload


def handle_sync(args, api):
    args.region = account.region()
    plan = _plan(args)
    inputs = ["声明的授权音频：" + plan["audio"].name, f"会话 {plan['session_id']}，人脸 {plan['face_id']}"]
    settings = {
        "session_id": plan["session_id"], "face_id": plan["face_id"],
        "audio_start_seconds": round(plan["audio_start"], 3),
        "audio_end_seconds": round(plan["audio_start"] + plan["audio_duration"], 3),
        "insert_at_seconds": round(plan["insert_at"], 3),
        "sound_volume": plan["volume"], "original_audio_volume": plan["original_volume"],
        "watermark": plan["watermark"],
    }
    preview = _preview(args, SYNC_ROUTE, "advanced-lip-sync", args.region, inputs, settings,
                       "可灵对口型接口（按输出视频时长计费，单价以控制台为准），1 段；与视频生成分开计费")
    preview["duration_seconds"] = round(plan["audio_duration"], 3)
    # The fingerprint binds the audio file and trim window, not the base64 body.
    fingerprint = {k: v for k, v in plan.items() if k != "audio"}
    fingerprint["audio"] = str(plan["audio"])

    def submit(api_fn, area, key, state_path):
        external = uuid.uuid4().hex
        with jobs.state_lock(state_path):
            if state_path.exists():
                raise FileExistsError(state_path)
            state = _initial_state(args, SYNC_ROUTE, "advanced-lip-sync", area, key, {
                "external_task_id": external, "session_id": plan["session_id"], "face_id": plan["face_id"],
                "settings": settings, "audio_sha256": plan["audio_sha256"], "audio_file": plan["audio"].name,
            })
            jobs.save(state_path, state, create=True)
        with tempfile.TemporaryDirectory(prefix="kling-lip-") as tmp:
            try:
                trimmed = _trim_audio(plan, tmp)
            except ValueError as exc:
                state["status"] = "not_submitted"
                jobs.save(state_path, state)
                raise ValueError(str(exc) + " 未提交。") from None
            body = _body(plan, trimmed, external)
            try:
                data = api_fn(area, SYNC_ROUTE, key, body)
            except api_errors.BalanceError:
                state["status"] = "rejected_balance"
                jobs.save(state_path, state)
                raise
            except api_errors.ApiRejected as exc:
                state["status"] = "rejected"
                jobs.save(state_path, state)
                raise ValueError(str(exc) + "；本次未生成，请调整后重新预览。") from None
            except Exception as exc:
                jobs.save(state_path, state)
                raise ValueError(f"提交结果待核对（{exc}）；请先用 collect --state {state_path} 查询原单") from exc
        task_id = data.get("task_id") if isinstance(data, dict) else None
        if not task_id:
            jobs.save(state_path, state)
            raise ValueError(f"接口未返回任务号；请用 collect --state {state_path} 或在控制台核实原单，未自动重试。")
        status = data.get("task_status")
        status = {"succeed": "succeeded"}.get(
            status, status if status in ("submitted", "processing", "succeeded", "failed") else "submitted")
        state.update(task_id=preflight.identifier(task_id), status=status)
        jobs.save(state_path, state)
        return {"status": status, "task_id": state["task_id"], "state": str(state_path), "tracking_id": external,
                "action": "lip-sync", "route": SYNC_ROUTE, "model": "advanced-lip-sync", "settings": settings}

    return _confirm(args, api, SYNC_ROUTE, inputs, preview, fingerprint, submit)
