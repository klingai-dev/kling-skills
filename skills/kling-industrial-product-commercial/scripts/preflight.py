# Modified 2026-12-27: bounded, non-chargeable input checks and safe result persistence.
"""Bounded, non-chargeable input checks and safe task result persistence."""
import ipaddress
import json
import re
import socket
from urllib.parse import urlsplit

import jobs

_ID = re.compile(r"[A-Za-z0-9_.:-]{1,160}")
_NUM = re.compile(r"[0-9]{1,10}(?:\.[0-9]{1,10})?")


def public_url(raw, resolve=False):
    uri = urlsplit(raw)
    if uri.scheme != "https" or not uri.hostname or uri.username or uri.password or uri.port not in (None, 443):
        raise ValueError("请提供无内嵌凭据的 HTTPS 媒体地址。")
    host = uri.hostname.lower()
    if host in ("localhost", "localhost.localdomain") or host.endswith((".local", ".internal", ".lan")):
        raise ValueError("拒绝本机或内网媒体地址。")
    try:
        addr = ipaddress.ip_address(host)
    except ValueError:
        addr = None
    if addr is not None and not addr.is_global:
        raise ValueError("拒绝非公网媒体地址。")
    if resolve:
        found = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
        if not found or any(not ipaddress.ip_address(r[4][0]).is_global for r in found):
            raise ValueError("拒绝解析到非公网的下载地址。")
    return raw


def image(path):
    try:
        from PIL import Image
    except ImportError:
        raise ValueError("本地图片解码需要预置 Pillow（见 requirements.txt），未提交；本包仅接本地图片，请先准备依赖与合法本地文件。") from None
    if path.is_symlink() or not path.is_file():
        raise ValueError("请提供非链接的图片文件。")
    if path.stat().st_size > 30 * 1024**2:
        raise ValueError("图片超过 30MB，未提交。")
    try:
        with Image.open(path) as im:
            width, height = im.size
            if (min(width, height) < 300 or 2 * max(width, height) > 5 * min(width, height)
                    or width * height > 50000000 or im.format not in ("PNG", "JPEG")):
                raise ValueError()
            im.verify()
        with Image.open(path) as im:
            im.load()
    except Exception:
        raise ValueError("图片须为可完整解码的 PNG/JPEG：宽高均≥300px，宽高比 2:5 至 5:2，像素数≤5000万。") from None


def prompt_sanity(text):
    """Shared text validity only; each action applies its own official budget."""
    if not text or not text.strip():
        raise ValueError("提示词为空，未提交。")
    if "\x00" in text or any(ord(c) < 32 and c not in "\n\t\r" for c in text):
        raise ValueError("提示词包含异常控制字符。")


def image_prompt(text, reference_count=0):
    """Image4.0 budgets; do not apply the narrower Video4.0 budget."""
    prompt_sanity(text)
    if type(reference_count) is not int or not 0 <= reference_count <= 10:
        raise ValueError("同一张成图最多接受 10 张参考图。")
    ascii_count = sum(c.isascii() for c in text)
    other = len(text) - ascii_count
    english_limit, other_limit = (50000, 21000) if reference_count <= 7 else (10000, 4200)
    # Integer cross-products avoid floating rounding at exact mixed boundaries.
    if ascii_count * other_limit + other * english_limit > english_limit * other_limit:
        raise ValueError(f"Image4.0 提示词超过对应参考数量预算：英文字符数/{english_limit} + 非英文字符数/{other_limit} 不得超过 1。")


def prompt(text, modern=False):
    """Video-only budgets, unchanged for 4.5 and 4.0."""
    prompt_sanity(text)
    ascii_count = sum(c.isascii() for c in text)
    other = len(text) - ascii_count
    if modern:
        if ascii_count * 22 + other * 52 > 52000 * 22:
            raise ValueError("提示词超过 4.5 长度预算：英文字符数/52000 + 非英文字符数/22000 不得超过 1。")
    elif ascii_count * 11000 + other * 26000 > 26000 * 11000:
        raise ValueError("提示词超过 4.0 长度预算：英文字符数/26000 + 非英文字符数/11000 不得超过 1。")


def identifier(value):
    if isinstance(value, bool) or not isinstance(value, (str, int)) or not _ID.fullmatch(str(value)):
        raise ValueError("服务返回的标识格式异常，未采用。")
    return str(value)


def number(value):
    if isinstance(value, bool) or not _NUM.fullmatch(str(value)):
        raise ValueError("计量数据格式无效。")
    return value


def billing(rows):
    if isinstance(rows, dict):
        rows = [rows]
    keys = ("charge_type", "cash_type", "package_type", "currency", "unit")
    nums = ("amount", "list_price_original", "list_price", "price", "discount")
    out = []
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        item = {}
        for k, v in row.items():
            if k in nums and re.fullmatch(r"[0-9.]{1,20}", str(v)):
                item[k] = v
            elif k in keys and re.fullmatch(r"[a-zA-Z_]{1,20}", str(v)):
                item[k] = v
        out.append(item)
    return out


def result_info(row, output):
    info = {"status": row.get("status")}
    returned_model = row.get("model") or row.get("model_name")
    if isinstance(returned_model, str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", returned_model):
        info["reported_model"] = returned_model
        info["model_evidence"] = "service_response"
    if output.get("id") is not None:
        info["output_id"] = identifier(output["id"])
    if output.get("duration") is not None:
        info["actual_duration"] = number(output["duration"])
    if output.get("resolution") in ("480p", "1080p", "720p", "2k", "4k"):
        info["actual_resolution"] = output["resolution"]
    usage = {k: number(v) for k, v in (row.get("usage") or {}).items()
             if k in ("output_duration", "input_duration", "image_count", "video_count") and v is not None}
    if usage:
        info["usage"] = usage
    if row.get("billing") is not None:
        info["billing"] = billing(row["billing"])
    return info


def record_result(path, state, row, output, result):
    info = result_info(row, output)
    with jobs.state_lock(path):
        current = json.loads(path.read_text(encoding="utf-8"))
        if any(current.get(k) != state.get(k) for k in ("task_id", "external_task_id", "credential_sha256", "route")):
            raise ValueError("查询期间原记录变化，请停止。")
        current.update(info)
        jobs.save(path, current)
    result.update(info)


def record_media(path, measured):
    with jobs.state_lock(path):
        current = json.loads(path.read_text(encoding="utf-8"))
        current["measured"] = measured
        jobs.save(path, current)


def record_file(path, file_path):
    """Remember the latest downloaded file so manual acceptance and the ledger can check it."""
    with jobs.state_lock(path):
        current = json.loads(path.read_text(encoding="utf-8"))
        import media
        current["file"] = file_path
        current["file_sha256"] = media.sha(file_path)
        current["qc"] = {"result": "not_run"} # A new download is never an artistic approval.
        jobs.save(path, current)
