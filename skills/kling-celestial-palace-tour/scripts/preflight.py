# Modified 2026-12-29: offline decoding, distinct image/video prompt limits, raw receipts and usage.
"""No network unless public_url(resolve=True) is explicitly used by downloading."""
import hashlib
import io
import ipaddress
import json
import re
import socket
from pathlib import Path
from urllib.parse import urlsplit

import jobs

_ID = re.compile(r"[A-Za-z0-9_.:-]{1,160}")


def digest(value):
    return bytes_hash(json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode())


def bytes_hash(data):
    return hashlib.sha256(data).hexdigest()


def sha(path):
    with Path(path).open("rb") as f:
        h = hashlib.sha256()
        for data in iter(lambda: f.read(1024 * 1024), b""):
            h.update(data)
        return h.hexdigest()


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


def image_bytes(data):
    if not 0 < len(data) <= 30 * 1024**2:
        raise ValueError("图片须为 30MB 以内 PNG/JPEG。")
    try:
        from PIL import Image
    except ImportError:
        return image_ffmpeg(data)
    try:
        with Image.open(io.BytesIO(data)) as im:
            width, height = im.size
            if (min(width, height) < 300 or 2 * max(width, height) > 5 * min(width, height)
                    or width * height > 50000000 or im.format not in ("PNG", "JPEG")):
                raise ValueError()
            im.verify()
        with Image.open(io.BytesIO(data)) as im:
            im.load()
    except Exception:
        raise ValueError("PNG/JPEG须完整解码：宽高≥300px、比例0.4–2.5、本包本地安全像素上限5000万。") from None
    return {"width": width, "height": height, "decoded": True, "bytes": len(data)}


def image_ffmpeg(data):
    """Fallback for an already-installed FFmpeg, not ffprobe or online dependency installation."""
    import struct
    import subprocess
    import media
    width = height = None
    if data.startswith(b"\x89PNG\r\n\x1a\n") and len(data) >= 24 and data[12:16] == b"IHDR":
        width, height = struct.unpack(">II", data[16:24])
    elif data.startswith(b"\xff\xd8"):
        pos = 2
        while pos + 4 <= len(data):
            if data[pos] != 255:
                break
            while pos < len(data) and data[pos] == 255:
                pos += 1
            if pos >= len(data):
                break
            marker, pos = data[pos], pos + 1
            if marker in (0xD8, 0xD9) or 0xD0 <= marker <= 0xD7:
                continue
            length = int.from_bytes(data[pos:pos + 2], "big")
            if length < 2 or pos + length > len(data):
                break
            if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF) and length >= 7:
                height, width = struct.unpack(">HH", data[pos + 3:pos + 7])
                break
            pos += length
    if (not width or not height or min(width, height) < 300 or width * height > 50000000
            or not 0.4 <= width / height <= 2.5):
        raise ValueError("图片格式/尺寸未通过，须PNG/JPEG、宽高≥300px、比例0.4–2.5。")
    try:
        proc = subprocess.run([media.exe(), "-hide_banner", "-nostdin", "-xerror", "-f", "image2pipe", "-i", "pipe:0",
                               "-map", "0:v:0", "-f", "null", "-"], input=data, capture_output=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        raise ValueError("本地图片完整解码未完成，未提交。") from None
    if proc.returncode:
        raise ValueError("图片完整解码失败，未提交。")
    return {"width": width, "height": height, "decoded": True, "bytes": len(data),
            "inspection_tool": "ffmpeg_full_decode_not_ffprobe"}


def image(path):
    if Path(path).is_symlink() or not Path(path).is_file():
        raise ValueError("图片不可为链接。")
    return image_bytes(Path(path).read_bytes())


def prompt_budget(text, english, nonenglish):
    ascii_count = sum(c.isascii() for c in text)
    if ascii_count * nonenglish + (len(text) - ascii_count) * english > english * nonenglish:
        raise ValueError(f"提示词预算：英文/{english} + 非英文/{nonenglish} ≤ 1。")


def prompt(text, modern=False):
    if not text or not text.strip():
        raise ValueError("提示词不能为空。")
    if any(ord(c) < 32 and c not in "\n\t\r" for c in text):
        raise ValueError("提示词含异常控制字符。")
    # Image4.0 <=7 total references uses 50000/21000; 8-10 is checked separately by contract.build.
    prompt_budget(text, 52000 if modern else 50000, 22000 if modern else 21000)


def identifier(value):
    if isinstance(value, bool) or not isinstance(value, (str, int)) or not _ID.fullmatch(str(value)):
        raise ValueError("服务标识格式异常，未采用。")
    return str(value)


def number(value):
    if isinstance(value, bool) or not re.fullmatch(r"[0-9]{1,16}(?:\.[0-9]{1,16})?", str(value)):
        raise ValueError("用量数值格式异常；原始回执保留。")
    return value


def billing(rows):
    # Preserve the array and every Decimal string verbatim. cash has CNY/USD currency;
    # unit is credits with package_type, not money, and has no currency. Never sum accounts.
    return rows


def raw_response(row):
    return getattr(row, "original_response", row)


def result_info(row, output):
    info = {"status": row.get("status"), "original_response": raw_response(row),
            "billing": row.get("billing"), "billing_status": "reported" if row.get("billing") is not None else "unknown",
            "usage": row.get("usage"), "usage_status": "reported" if row.get("usage") is not None else "unknown"}
    for key in ("create_time", "update_time", "external_id", "usage"):
        if key in row:
            info[key] = row[key]
    notes = []
    if output.get("id") is not None:
        try:
            info["output_id"] = identifier(output["id"])
        except ValueError:
            notes.append("output.id异常；原回执保留")
    if output.get("duration") is not None:
        try:
            info["actual_duration"] = number(output["duration"])
        except ValueError:
            info["actual_duration_raw"] = output["duration"]
            notes.append("outputs.duration异常；不当计费用量")
    if notes:
        info["technical_field_notes"] = notes
    if output.get("resolution") is not None:
        info["actual_resolution"] = output["resolution"]
    # usage includes output_duration, credits and future authentic fields without filtering them away.
    return info


def record_result(path, state, row, output, result):
    with jobs.state_lock(path):
        current = json.loads(path.read_text(encoding="utf-8"))
        if any(current.get(k) != state.get(k) for k in ("task_id", "external_task_id", "credential_sha256", "route")):
            raise ValueError("查询期间原记录变化，请停止。")
        current.setdefault("response_history", []).append(raw_response(row))
        current["original_response"] = raw_response(row)
        current["status"] = row.get("status")
        current.update(billing=row.get("billing"), usage=row.get("usage"),
                       billing_status="reported" if row.get("billing") is not None else "unknown",
                       usage_status="reported" if row.get("usage") is not None else "unknown")
        # Never carry a previous output's duration/identity into a response with no such field.
        for name in ("actual_duration", "actual_duration_raw", "actual_resolution", "output_id", "technical_field_notes"):
            current.pop(name, None)
        jobs.save(path, current)  # Terminal, raw receipt AND usage/billing survive optional parsing.
        info = result_info(row, output)
        current.update(info)
        jobs.save(path, current)
    result.update(info)


def record_media(path, measured):
    with jobs.state_lock(path):
        current = json.loads(path.read_text(encoding="utf-8"))
        current["measured"] = measured
        current["media_check"] = "passed" if measured.get("decoded") else "not_run_or_failed"
        jobs.save(path, current)


def record_file(path, file_path):
    with jobs.state_lock(path):
        current = json.loads(path.read_text(encoding="utf-8"))
        # A second download must never inherit the previous file's decode result.
        current.pop("measured", None)
        current.pop("media_check_note", None)
        current.update(file=file_path, file_sha256=sha(file_path), media_check="not_run", qc={"result": "not_run"})
        jobs.save(path, current)


def record_check_failure(path, note):
    with jobs.state_lock(path):
        current = json.loads(path.read_text(encoding="utf-8"))
        current.update(media_check="not_run_or_failed", media_check_note=note)
        jobs.save(path, current)
