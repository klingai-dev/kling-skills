"""Shared preflight and response checks. No storage, networking or side effects."""
import io
import json
import re


def parse_version(argv, identity, flag):
    expected = identity.rsplit("/", 1)[-1]
    if (argv[1:3] != [flag, expected] or argv.count(flag) != 1
            or any(s.startswith(flag+"=") for s in argv[1:])):
        raise ValueError("请在子命令前传入一次 --skill-version " + expected + "。")
    del argv[1:3]


def unauthorized(exc, key):
    try:
        raw = exc.read(8193)
        obj = json.loads(raw) if len(raw) <= 8192 else {}
    except (ValueError, OSError, RecursionError, TypeError):
        obj = {}
    if not isinstance(obj, dict):
        obj = {}
    reason = {"invalid api key": "invalid_key", "密钥无效": "invalid_key", "秘钥无效": "invalid_key",
              "account not found": "missing_account", "账户不存在": "missing_account",
              "账号不存在": "missing_account"}.get(str(obj.get("message") or obj.get("msg") or "").strip().lower(), "unclassified")
    ref = obj.get("request_id")
    if (not isinstance(ref, str) or not re.fullmatch(r"[A-Za-z0-9_-]{3,80}", ref)
            or any(v and v in ref for v in (key, key[:4], key[-4:]))):
        ref = "unavailable"
    return "rejected " + reason + " request_id=" + ref


def auth_fields(status):
    if status.startswith("rejected "):
        _, reason, rid = status.split()
        return dict(credentials="rejected", auth_reason=reason, request_id=rid.split("=", 1)[1])
    return dict(credentials=status)


def match_receipt(state, row, required=True):
    ids = [str(row[k]) for k in ("external_id", "external_task_id") if row.get(k)]
    original = state.get("external_task_id")
    if (required and not ids) or any(i != original for i in ids):
        raise ValueError("原任务外部编号缺失或不符，请保留原单核验，未解除保护。")
    if row.get("status") not in ("submitted", "processing", "succeeded", "failed"):
        raise ValueError("原任务状态未知，请保留原单核验。")
    return bool(ids and original)


def check_timeout(row, task_id):
    if any(str(row.get(k, "")).strip().lower() in ("生成超时", "generation timeout", "generation timed out")
           for k in ("message", "status_msg", "task_status_msg")):
        raise ValueError("生成超时，请查询原任务 " + task_id + "，未自动重提。")


def validate_image(data, suffix):
    try:
        from PIL import Image
        fmt = "PNG" if suffix.lower() == ".png" else "JPEG"
        with Image.open(io.BytesIO(data), formats=[fmt]) as im:
            if im.width * im.height > 85000000 or getattr(im, "n_frames", 1) != 1:
                raise ValueError()
            im.verify()
        with Image.open(io.BytesIO(data), formats=[fmt]) as im:
            im.load()
    except ImportError:
        raise ValueError("请先配置 Pillow 以验证 PNG 或 JPEG。") from None
    except Exception:
        raise ValueError("请使用完整且后缀相符的单帧 PNG 或 JPEG。") from None

# Modified: release, approval and request safeguards.
