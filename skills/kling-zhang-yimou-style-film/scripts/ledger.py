# New 2026-12-27: manual acceptance record and delivery ledger.
# Modified 2026-12-28 (kling-zhang-yimou-style-film 2.1.0): film delivery ledger wording.
"""Manual acceptance records and a local delivery ledger (Markdown).

No automatic artistic scoring: a person records pass or rework with a note.
"""
import argparse
import json
import sys
import time
from pathlib import Path

import jobs

RESULTS = ("pass", "rework")


def _load_state(filename):
    path = jobs.checked_path(filename)
    if not path.exists():
        raise ValueError("任务记录不存在，请核对路径。")
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        raise ValueError("任务记录不是有效 JSON。") from None
    if not isinstance(state, dict) or not state.get("action"):
        raise ValueError("该文件不是本工具的任务记录。")
    return path, state


def accept(filename, result, note=""):
    if result not in RESULTS:
        raise ValueError("验收结论只能是 pass 或 rework。")
    note = (note or "").strip()
    if len(note) > 500 or any(ord(c) < 32 and c not in "\n\t" for c in note):
        raise ValueError("验收备注不超过 500 字且不含异常字符。")
    path, state = _load_state(filename)
    if state.get("action") == "lip-face":
        raise ValueError("人脸识别只是对口型前置步骤，不需要单独验收。")
    if state.get("status") != "succeeded":
        raise ValueError("只有已成功生成的任务可以记录验收结论。")
    if result == "pass" and not state.get("file"):
        raise ValueError("尚未下载成片文件；请先 collect --output 下载后再验收。")
    if result == "pass" and state.get("file") and not Path(state["file"]).is_file():
        raise ValueError("记录的成片文件已不存在，不能标记通过。")
    with jobs.state_lock(path):
        state = json.loads(path.read_text(encoding="utf-8"))
        when = time.time_ns() // 1_000_000
        record = {"result": result, "note": note, "at_ms": when, "output_id": state.get("output_id"),
                  "file": state.get("file"), "model": state.get("model")}
        history = state.get("acceptance_history")
        if not isinstance(history, list):
            history = []
        if state.get("acceptance") and (not history or history[-1] != state["acceptance"]):
            # Records written before history existed keep their earlier conclusion once.
            history.append(state["acceptance"])
        history.append(record)
        state["acceptance_history"] = history
        state["acceptance"] = record
        jobs.save(path, state)
    return {"status": "recorded", "state": str(path), "acceptance": record}


def _cells(state):
    settings = state.get("settings") or {}
    measured = state.get("measured") or {}
    usage = state.get("usage")
    billing = state.get("billing")
    if isinstance(usage, dict) and usage:
        usage_text = json.dumps(usage, ensure_ascii=False)[:160].replace("|", "/")
    else:
        usage_text = "未返回"
    if isinstance(billing, list) and billing:
        billing_text = json.dumps(billing, ensure_ascii=False)[:160].replace("|", "/")
    else:
        billing_text = "未返回"
    spec = []
    if measured.get("width") and measured.get("height"):
        spec.append(f"{measured['width']}x{measured['height']}")
    if measured.get("fps"):
        spec.append(f"{float(measured['fps']):g}fps")
    if "duration" in measured:
        spec.append(f"{float(measured['duration']):.2f}s")
    if measured:
        spec.append("有音轨" if measured.get("has_audio") else "无音轨")
    if not spec and settings:
        spec = [f"{k}={v}" for k, v in sorted(settings.items())]
    accept = state.get("acceptance") or {}
    verdict = {"pass": "通过", "rework": "返修"}.get(accept.get("result"), "未验收")
    if accept.get("note"):
        verdict += f"：{accept['note'][:80]}"
    file = state.get("file") or ""
    return [Path(file).name if file else "—", str(state.get("action", "")), str(state.get("model", "")),
            str(state.get("status", "")), " ".join(str(s) for s in spec) or "—", usage_text, billing_text, verdict]


def build(folder, output, title="交付清单"):
    root = Path(folder)
    if not root.is_dir():
        raise ValueError("请提供交付记录所在目录。")
    target = Path(output).absolute()
    if target.exists() or target.is_symlink():
        raise ValueError("交付清单文件已存在，为保留原文件不覆盖；请换新文件名。")
    rows = []
    for p in sorted(root.iterdir()):
        if not p.is_file() or p.suffix.lower() != ".json" or p.name.endswith(".review.json"):
            continue
        try:
            state = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(state, dict) or not state.get("action") or state.get("action") == "lip-face":
            continue
        rows.append((state.get("created_ms") or 0, p.name, state))
    rows.sort(key=lambda r: (r[0], r[1]))
    lines = [f"# {title}", "", f"日期：{time.strftime('%Y-%m-%d')}；记录数：{len(rows)}。", ""]
    if not rows:
        lines.append("暂无任务记录。")
    else:
        lines += ["| 文件 | 类型 | 模型 | 状态 | 实测规格 | 用量 | 账单 | 验收 |",
                  "|---|---|---|---|---|---|---|---|"]
        for _, _, state in rows:
            lines.append("| " + " | ".join(_cells(state)) + " |")
        passed = sum(1 for _, _, s in rows if (s.get("acceptance") or {}).get("result") == "pass")
        rework = sum(1 for _, _, s in rows if (s.get("acceptance") or {}).get("result") == "rework")
        lines += ["", f"汇总：通过 {passed} 项，返修 {rework} 项，其余未验收。验收结论由人工记录，不代表自动质量评分。"]
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("x", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return {"status": "written", "file": str(target), "records": len(rows)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    sub = commands.add_parser("build", help="扫描任务记录目录，生成镜头验收与交付清单 Markdown")
    sub.add_argument("--dir", required=True, help="任务记录所在目录")
    sub.add_argument("--output", required=True, help="新交付清单 .md 路径（不得已存在）")
    sub.add_argument("--title", default="交付清单")
    args = parser.parse_args()
    print(json.dumps(build(args.dir, args.output, args.title), ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError) as exc:
        sys.exit(str(exc))
