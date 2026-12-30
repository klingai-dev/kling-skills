# New 2026-12-27: parse user-provided LRC subtitle timing into timed subtitle lines.
# Modified 2026-12-28 (kling-zhang-yimou-style-film 2.1.0): film subtitle wording; the user supplies the text.
"""Parse an LRC subtitle/dialogue timing file into timed lines for subtitles and timeline planning.

Local only: no network, no paid calls. The user supplies their own text; nothing is written for them.
"""
import json
import re
import sys
from pathlib import Path

STAMP = re.compile(r"\[(\d{1,3}):(\d{1,2})(?:[.:](\d{1,3}))?\]")
META = re.compile(r"^\[([a-zA-Z#]+):(.*)\]$")
WORD_TAG = re.compile(r"<\d{1,3}:\d{1,2}(?:[.:]\d{1,3})?>")
MAX_LINES = 2000
MIN_GAP = 0.08


def _seconds(minutes, seconds, frac):
    value = int(minutes) * 60 + int(seconds)
    if frac:
        value += int(frac) / (10 ** len(frac))
    return value


def parse(text):
    """Return {"metadata": {...}, "offset_ms": int, "lines": [{"start", "text", "raw"}]}."""
    if not isinstance(text, str):
        raise ValueError("字幕内容须为文本。")
    metadata = {}
    offset_ms = 0
    entries = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        meta = META.match(line)
        if meta and not STAMP.match(line):
            key, value = meta.group(1).lower(), meta.group(2).strip()
            if key == "offset":
                try:
                    offset_ms = int(float(value))
                except ValueError:
                    raise ValueError("LRC 的 offset 须为整数毫秒。") from None
            else:
                metadata[key] = value
            continue
        stamps = list(STAMP.finditer(line))
        if not stamps:
            continue
        body = WORD_TAG.sub("", line[stamps[-1].end():]).strip()
        if not body:
            continue
        for match in stamps:
            entries.append({"start": _seconds(*match.groups()), "text": body})
    if not entries:
        raise ValueError("字幕文件中没有可用的带时间轴字幕行（需要 [mm:ss.xx] 格式）。")
    entries.sort(key=lambda e: e["start"])
    # A positive offset moves lines earlier, the common LRC player convention.
    shift = offset_ms / 1000.0
    lines = []
    for entry in entries:
        start = max(0.0, round(entry["start"] - shift, 3))
        lines.append({"start": start, "text": entry["text"]})
    if len(lines) > MAX_LINES:
        raise ValueError(f"字幕行数超过上限 {MAX_LINES}。")
    return {"metadata": metadata, "offset_ms": offset_ms, "lines": lines}


def decode(data):
    # A UTF-8 BOM is reported as such; plain UTF-8 must be tried before utf-8-sig.
    if data.startswith(b"\xef\xbb\xbf"):
        try:
            return data.decode("utf-8-sig"), "utf-8-sig"
        except UnicodeError:
            pass
    for encoding in ("utf-8", "utf-16", "gb18030"):
        try:
            return data.decode(encoding), encoding
        except (UnicodeError, LookupError):
            continue
    raise ValueError("字幕文件编码无法识别，请转为 UTF-8。")


def load(path):
    p = Path(path)
    if p.is_symlink() or not p.is_file():
        raise ValueError("字幕文件须为真实存在的本地 .lrc 文件。")
    if p.stat().st_size > 1024 * 1024:
        raise ValueError("字幕文件超过 1MB。")
    text, encoding = decode(p.read_bytes())
    result = parse(text)
    result["encoding"] = encoding
    return result


def to_subtitles(lines, total, hold=4.0):
    """Give each line an end time: next line start minus a small gap, clamped to total."""
    if isinstance(total, bool) or not isinstance(total, (int, float)) or total <= 0:
        raise ValueError("时间线总时长须为正数。")
    subtitles = []
    for i, line in enumerate(lines):
        start = line["start"]
        if start >= total - 0.2:
            raise ValueError(f"第 {i + 1} 行字幕起点 {start:.2f}s 超出时间线 {total:.2f}s。")
        if i + 1 < len(lines):
            end = min(total, lines[i + 1]["start"] - MIN_GAP)
        else:
            end = min(total, start + hold)
        if end - start < 0.2:
            raise ValueError(f"第 {i + 1} 行字幕时长不足 0.2 秒，请检查时间戳。")
        text = line["text"]
        if len(text) > 200 or any(ord(c) < 32 and c not in "\n" for c in text):
            raise ValueError(f"第 {i + 1} 行字幕过长或含异常字符。")
        subtitles.append({"start": round(start, 3), "end": round(end, 3), "text": text})
    return subtitles


def main():
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lrc", required=True, help="用户自备的 .lrc 字幕时间轴文件")
    parser.add_argument("--total", type=float, help="成片总时长（秒）；提供时一并输出字幕起止时间")
    args = parser.parse_args()
    result = load(args.lrc)
    out = {"encoding": result["encoding"], "metadata": result["metadata"],
           "offset_ms": result["offset_ms"], "lines": result["lines"]}
    if args.total is not None:
        out["subtitles"] = to_subtitles(result["lines"], args.total)
    print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError) as exc:
        sys.exit(str(exc))
