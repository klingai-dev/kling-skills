# Modified 2026-12-29: generic B-end once-only submission, full raw receipts, no model fallback.
"""Local request receipts. Unknown means recover the original order, never another POST."""
import copy
import hashlib
import json
import os
import tempfile
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlencode

import account
import api_errors


@contextmanager
def state_lock(path):
    lockfile = path.with_name(path.name + ".lock")
    if lockfile.is_symlink():
        raise ValueError("任务锁不可为链接。")
    with lockfile.open("a+b") as lock:
        if not lock.tell():
            lock.write(b"1")
            lock.flush()
        lock.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except (BlockingIOError, PermissionError) as exc:
            raise ValueError("原 state 正在处理，请稍后查询原记录。") from exc
        yield


def save(path, state, *, create=False):
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".kling-state-", delete=False) as out:
        tmp = Path(out.name)
        try:
            out.write(json.dumps(state, ensure_ascii=False).encode("utf-8"))
            out.flush()
            os.fsync(out.fileno())
            out.close()
            if create:
                os.link(tmp, path)
            else:
                os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)


def key_hash(key):
    return hashlib.sha256(key.encode()).hexdigest()


def checked_path(filename):
    p = Path(filename).absolute()
    if (p.is_symlink() or p.name.endswith((".lock", ".review.json"))
            or p.name in (".credentials", "identity.json", "kling.env")):
        raise ValueError("请用独立非链接任务记录，不要指向授权文件。")
    dest = p.resolve()
    if account.config_dir() in dest.parents:
        raise ValueError("任务记录不得写入授权配置目录。")
    return dest


def task_query(*, task_ids=None, external_task_ids=None):
    """Official /tasks contract: exactly ONE nonempty selector, including comma-separated batches."""
    import preflight
    if (task_ids is None) == (external_task_ids is None):
        raise ValueError("查单task_ids/external_task_ids必须且只能二选一。")
    name, value = ("task_ids", task_ids) if task_ids is not None else ("external_task_ids", external_task_ids)
    ids = str(value).split(",")
    if not ids or any(not item for item in ids):
        raise ValueError("查单编号不能为空。")
    checked = [preflight.identifier(item) for item in ids]
    return "/tasks?" + urlencode({name: ",".join(checked)})


def query_external(api, state, key):
    rows = api(state["region"], task_query(external_task_ids=state["external_task_id"]), key)
    if not isinstance(rows, list):
        raise ValueError("查单格式异常，只继续查原单。")
    if not rows:
        return None
    if len(rows) == 1 and rows[0].get("id"):
        identifier = rows[0].get("external_id") or rows[0].get("external_task_id")
        if identifier and str(identifier) == state["external_task_id"]:
            return rows[0]
    raise ValueError("未能核对原外部任务号，请在控制台核对后 collect --task-id。")


def assign_task(path, state, row):
    import preflight
    state.setdefault("response_history", []).append(preflight.raw_response(row))
    state["original_response"] = preflight.raw_response(row)
    save(path, state)  # Raw acceptance survives even an invalid ID/status/technical field.
    ext = row.get("external_id") or row.get("external_task_id")
    if ext and str(ext) != state["external_task_id"]:
        raise ValueError("返回编号与原请求不符。")
    status = row.get("status") or "submitted"
    if status not in ("submitted", "processing", "succeeded", "failed"):
        raise ValueError("未知任务状态；保留原响应，不能自动重提。")
    state.update(task_id=preflight.identifier(row["id"]), status=status)
    save(path, state)
    outputs = row.get("outputs")
    expected = "image" if state["action"] == "image" else "video"
    output = next((o for o in outputs if isinstance(o, dict) and o.get("type") == expected), {}) if isinstance(outputs, list) else {}
    state.update(preflight.result_info(row, output))
    state["status"] = status  # Retain the submitted default if the creation row omitted status.
    save(path, state)
    return state


def submit_once(api, route, key, body, args, region, *, identity=None):
    import preflight
    path = checked_path(args.state)
    path.parent.mkdir(parents=True, exist_ok=True)
    with state_lock(path):
        if path.exists():
            raise FileExistsError(path)
        actual = copy.deepcopy(body)
        actual.setdefault("options", {})["external_task_id"] = getattr(args, "external_task_id", None) or uuid.uuid4().hex
        meta = account.package_metadata()
        state = {"region": region, "action": args.action, "status": "submission_unknown",
                 "created_ms": time.time_ns() // 1000000, "external_task_id": actual["options"]["external_task_id"],
                 "request_payload": actual, "payload_sha256": preflight.digest(actual), "credential_sha256": key_hash(key),
                 "credential_source": identity[1] if identity else None, "route": route,
                 "model": route.rsplit("/", 1)[1], "settings": actual["settings"],
                 "skill_name": meta["skillId"], "skill_version": meta["skillVersion"],
                 "user_agent": account.user_agent(), "channel": None if account.dnt() else meta["channel"],
                 "qc": {"result": "not_run"}, "billing": None, "billing_status": "unknown",
                 "usage": None, "usage_status": "unknown",
                 "precision_whitelist_sha256": (getattr(args, "review_precision", None) or {}).get("sha256"),
                 "materials": getattr(args, "review_materials", []), "quote": getattr(args, "review_quote", None)}
        prompt = actual.get("prompt") or next((c.get("text", "") for c in actual.get("contents", []) if c["type"] == "prompt"), "")
        state["prompt_sha256"] = key_hash(prompt)
        save(path, state, create=True)  # BEFORE any POST. Never delete to repeat an unknown order.
        try:
            row = api(region, route, key, actual)
            if not isinstance(row, dict) or not row.get("id"):
                state["original_response"] = preflight.raw_response(row)
                save(path, state)
                raise ValueError("未返回可核对任务号。")
        except (api_errors.BalanceError, api_errors.ApiRejected) as exc:
            state.update(status="rejected_balance" if isinstance(exc, api_errors.BalanceError) else "rejected",
                         error_code=getattr(exc, "code", None), original_response=getattr(exc, "original_response", None))
            save(path, state)
            raise
        except Exception as exc:
            if getattr(exc, "original_response", None) is not None:
                state["original_response"] = exc.original_response
            state["error_type"] = type(exc).__name__
            save(path, state)
            raise ValueError("提交结果未知；原 state 已保留，只 collect 核对原单，不自动跨区、换模型或重提。") from None
        try:
            return assign_task(path, state, row)
        except Exception:
            raise ValueError("已受理但回执核对未完成；原响应已保存，只 collect 查原单。") from None


def recover(api, path, key, task_id):
    with state_lock(path):
        state = json.loads(path.read_text(encoding="utf-8"))
        current_identity = account.snapshot()
        if (state["region"] != account.region() or state.get("credential_sha256") != key_hash(key)
                or current_identity[0] != key or state.get("credential_source") not in (None, current_identity[1])):
            raise ValueError("账号/区域/凭据来源变化，请切回原身份查单。")
        if state.get("task_id"):
            if task_id and str(state["task_id"]) != task_id:
                raise ValueError("原记录已对应其他任务号。")
            return state
        if task_id:
            rows = api(state["region"], task_query(task_ids=task_id), key)
            row = next((r for r in rows if str(r.get("id")) == task_id), None)
            ext = (row or {}).get("external_id") or (row or {}).get("external_task_id")
            if row and str(ext or "") != state.get("external_task_id"):
                raise ValueError("候选任务未核对原外部编号。")
        else:
            row = query_external(api, state, key)
        if row:
            expected = "image" if state["action"] == "image" else "video"
            if row.get("product_type") in ("image", "video") and row["product_type"] != expected:
                raise ValueError("候选任务媒体类型不符。")
            assign_task(path, state, row)
        return state
