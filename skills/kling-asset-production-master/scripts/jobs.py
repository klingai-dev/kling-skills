# Modified 2026-12-27: recorded model/route/settings/skill attribution; 1103 and balance handling.
"""Local receipts and recovery of chargeable Kling generation requests."""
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
    # Keep one stable inode per receipt. The OS releases the lock if the process exits.
    with path.with_name(path.name + ".lock").open("a+b") as lock:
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
            raise ValueError("原 state 正在处理，请稍后用原记录查询") from exc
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
        raise ValueError("请使用独立、非链接的任务记录，不要指向授权文件。")
    dest = p.resolve()
    if account.config_dir() in dest.parents:
        raise ValueError("请在项目内保存任务记录，不要写入授权配置目录。")
    return dest


def query_external(api, state, key):
    external = state["external_task_id"]
    rows = api(state["region"], "/tasks?" + urlencode({"external_task_ids": external}), key)
    if not isinstance(rows, list):
        raise ValueError("外部任务号查询返回的格式异常，请稍后再查原记录")
    if not rows:
        return None
    if len(rows) == 1 and rows[0].get("id"):
        identifier = rows[0].get("external_id") or rows[0].get("external_task_id")
        if identifier and str(identifier) == external:
            return rows[0]
    raise ValueError("查询结果未能验证外部任务号；请核对原单，确认系统任务号后可用 collect --task-id")


def assign_task(path, state, row):
    import preflight
    ext = row.get("external_id") or row.get("external_task_id")
    if ext and state.get("external_task_id") and str(ext) != state["external_task_id"]:
        raise ValueError("返回的编号与原请求不符。")
    status = row.get("status") or "submitted"
    if status not in ("submitted", "processing", "succeeded", "failed"):
        status = "submitted"
    state.update(task_id=preflight.identifier(row["id"]), status=status)
    output = next((o for o in row.get("outputs") or [] if o.get("type") in ("video", "image")), {})
    state.update(preflight.result_info(dict(row, status=status), output))
    save(path, state)
    return state


def submit_once(api, route, key, body, args, region, *, identity=None):
    import model_access
    import preview45
    track = (identity is not None and region == "cn"
             and route == preview45.ROUTES.get(args.action))
    path = checked_path(args.state)
    path.parent.mkdir(parents=True, exist_ok=True)
    fingerprint = key_hash(json.dumps(body, sort_keys=True, separators=(",", ":")))
    cred = key_hash(key)
    with state_lock(path):
        if path.exists():
            raise FileExistsError(path)
        meta = account.package_metadata()
        state = {
            "region": region, "action": args.action, "status": "submission_unknown",
            "created_ms": time.time_ns() // 1_000_000, "external_task_id": uuid.uuid4().hex,
            "payload_sha256": fingerprint, "credential_sha256": cred, "route": route,
            "model": route.rsplit("/", 1)[1], "settings": dict(body.get("settings") or {}),
            "skill_name": meta.get("user_agent_name") or account.USER_AGENT.split("/")[0],
            "skill_version": account.USER_AGENT.split("/")[1],
            "qc": {"result": "not_run"},
            "channel": (None if os.getenv("DO_NOT_TRACK", "").strip().lower() in ("1", "true", "yes")
                        else meta.get("channel", "unknown")),
        }
        if args.action == "animate":
            state["input_layout"] = getattr(args, "layout", None)
            if getattr(args, "asset_id", None):
                state["asset_ref"] = {"asset_id": args.asset_id, "version": args.asset_version}
        if getattr(args, "model_selection", None):
            state["model_selection"] = dict(args.model_selection)
        state["prompt_sha256"] = key_hash(body.get("prompt") or next(
            (c.get("text", "") for c in body.get("contents", []) if c.get("type") == "prompt"), ""))
        save(path, state, create=True)
        body.setdefault("options", {})["external_task_id"] = state["external_task_id"]
        try:
            row = api(region, route, key, body)
            if not isinstance(row, dict) or not row.get("id"):
                raise ValueError("接口未返回任务号")
        except api_errors.BalanceError as exc:
            state["status"] = "rejected_balance"
            state["error_code"] = exc.code
            save(path, state)
            raise
        except model_access.ResourceDenied:
            state["status"] = "rejected_resource"
            state["error_code"] = "1103"
            save(path, state)
            if track:
                model_access.remember(identity, region, args.action, "denied")
            raise ValueError("接口拒绝了此项 4.5 请求（1103）。请核对权限和原单，未切换模型或重提。") from None
        except api_errors.ApiRejected as exc:
            # A definite rejection creates no task; keep the receipt record complete.
            state["status"] = "rejected"
            save(path, state)
            raise ValueError(str(exc) + "；本次未生成，请调整后重新预览。") from None
        except Exception as exc:
            # Preserve the receipt even if the connection failed after the server accepted the POST.
            raise ValueError(f"提交结果待核对（{exc}）；请先用 collect --state {path} 查询原单") from exc
        try:
            receipt = assign_task(path, state, row)
        except Exception as exc:
            raise ValueError(f"已受理但回执核对失败（{exc}）；请用 collect --state {path} 查询原单") from exc
        if (track and row.get("status") in ("submitted", "processing", "succeeded")
                and type(row.get("id")) in (str, int)):
            model_access.remember(identity, region, args.action, "granted")
        return receipt


def recover(api, path, key, task_id):
    with state_lock(path):
        state = json.loads(path.read_text(encoding="utf-8"))
        if state["region"] != account.region():
            raise ValueError("请切回原任务区域和账号后再查询，不能跨区发送凭证。")
        if state.get("credential_sha256") not in (None, key_hash(key)):
            raise ValueError("账号已变化，请切回原凭据。")
        if state.get("task_id"):
            if task_id and str(state["task_id"]) != task_id:
                raise ValueError("该记录已对应其他任务")
            return state
        if task_id:
            rows = api(state["region"], "/tasks?" + urlencode({"task_ids": task_id}), key)
            row = next((item for item in rows if str(item.get("id")) == task_id), None)
            external = (row or {}).get("external_id") or (row or {}).get("external_task_id")
            if row and state.get("external_task_id") and not external:
                raise ValueError("返回结果未回显原外部编号，不能确认归属。")
            if external and state.get("external_task_id") and str(external) != state["external_task_id"]:
                raise ValueError("指定任务号与原外部任务号不符")
        elif state.get("external_task_id"):
            row = query_external(api, state, key)
        else:
            raise ValueError("请在可灵控制台核实本次任务后，用 collect --task-id 登记")
        if row:
            expected = "image" if state["action"] == "image" else "video"
            kind = row.get("product_type")
            output_types = {o.get("type") for o in row.get("outputs", [])} & {"image", "video"}
            if ((kind in ("image", "video") and kind != expected)
                    or (row.get("status") == "succeeded" and output_types and expected not in output_types)):
                raise ValueError("候选任务的媒体类型与原记录不符，请继续核对原单")
            assign_task(path, state, row)
        return state
