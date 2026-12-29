"""Scoped permission evidence. Default 4.5 never falls back after denial/uncertainty.

No remote probing. Evidence comes only from an approved creation response or a
fresh, credential-bound trusted-host assertion; preview/receipt files are not evidence.
"""
import hashlib
import hmac
import json
import os
import stat
import time

import account
import jobs

ACTIONS = ("text-video", "animate")
MAX_AGE = 900
HOST_FIELD = "KLING_45_ACCESS"
MODEL = "kling-4.5-preview"


class ResourceDenied(Exception):
    """The requested resource returned Kling business code 1103."""


def _secret(identity, action):
    key, source = identity
    scope = json.dumps([account.USER_AGENT, "cn", MODEL, source, action],
                       separators=(",", ":")).encode()
    return hmac.new(key.encode(), scope, "sha256").hexdigest()


def _dir():
    return account.config_dir() / "access45"


def _path(secret):
    return _dir() / ("evidence-" + secret[:32] + ".json")


def _tag(secret, when, status):
    return hmac.new(secret.encode(), f"{when}:{status}".encode(), hashlib.sha256).hexdigest()


def _recent(secret, now):
    path = _path(secret)
    if _dir().is_symlink() or path.is_symlink():
        return None
    try:
        meta = path.lstat()
    except FileNotFoundError:
        return None
    if (not stat.S_ISREG(meta.st_mode) or meta.st_size > 512
            or (os.name != "nt" and (meta.st_uid != os.getuid() or meta.st_mode & 0o077))):
        raise ValueError()
    record = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(record, dict):
        raise ValueError()
    when, status = record.get("time"), record.get("state")
    if (type(when) is not int or status not in ("granted", "denied", "unknown")
            or not hmac.compare_digest(_tag(secret, when, status), record.get("tag", ""))):
        raise ValueError()
    return (when, status) if 0 <= now - when < MAX_AGE else None


def remember(identity, region, action, status):
    """Use only an already approved real response, never a preview or receipt file."""
    if (not identity or not identity[0] or region != "cn" or action not in ACTIONS
            or status not in ("granted", "denied", "unknown")):
        return
    try:
        secret = _secret(identity, action)
        path = _path(secret)
        if _dir().is_symlink():
            return
        _dir().mkdir(parents=True, exist_ok=True, mode=0o700)
        with jobs.state_lock(path):
            if path.is_symlink():
                return
            when = int(time.time())
            jobs.save(path, {"time": when, "state": status, "tag": _tag(secret, when, status)})
            if os.name != "nt":
                os.chmod(path, 0o600)
    except (OSError, ValueError, TypeError, RuntimeError):
        # Optional cache failure must never cause another submission or hide a task ID.
        return


def _host(raw, identity, action, now):
    if not raw or len(raw) > 2048:
        return None
    obj = json.loads(raw)
    if not isinstance(obj, dict) or obj.get("region") != "cn":
        return None
    when, allowed = obj.get("checked_at"), obj.get(action)
    if (type(when) is not int or not 0 <= now - when < MAX_AGE or type(allowed) is not bool
            or not hmac.compare_digest(jobs.key_hash(identity[0]), obj.get("key_sha256", ""))):
        return None
    return when, "granted" if allowed else "denied"


def check(identity, region, action):
    if region != "cn" or action not in ACTIONS:
        return "unsupported", "region_or_action"
    if not identity or not identity[0]:
        return "unknown", "no_identity"
    now = int(time.time())
    try:
        recent = _recent(_secret(identity, action), now)
        if HOST_FIELD in os.environ:
            host = _host(os.environ[HOST_FIELD], identity, action, now)
            if not host:
                return "unknown", "unverified_host"
            if host[1] == "denied" or not recent or recent[1] == "granted" or host[0] > recent[0]:
                return host[1], "host"
        if recent:
            return recent[1], "recent_response"
    except (OSError, TypeError, ValueError, RuntimeError):
        return "unknown", "unverified"
    return "unknown", "no_evidence"


def selection(args, region, identity):
    action = args.action
    requested = getattr(args, "model", None) or "4.5"
    if action not in ACTIONS or requested in ("4.0", "kling-4.0"):
        return {"mode": "explicit" if action in ACTIONS else "fixed", "access_45": "not_checked",
                "reason": "用户明确选择 Kling 4.0。" if action in ACTIONS else "该操作固定使用 Kling 4.0。"}
    if requested == "auto":
        raise ValueError("本包不提供自动降级选型；默认 4.5，只有用户明确选择时才用 --model 4.0。")
    status, source = check(identity, region, action)
    if status == "unsupported":
        raise ValueError("4.5 Preview 仅接入北京区；sg 不支持，未提交，不跨区、不自动改用 4.0。")
    if status == "denied":
        raise ValueError("当前账号无此项 4.5 权限，未提交。请核对权限；拒绝后不换模型重提。")
    reason = "本技能默认明确使用 Kling 4.5 Preview。"
    if status == "unknown":
        reason += "权限尚未确认，提交可能被拒绝；必须先展示本预览并获一次明确确认，不会自动换模型。"
    else:
        reason += "当前操作存在有效的权限依据。"
    return {"mode": "explicit", "access_45": status, "source": source, "reason": reason}
