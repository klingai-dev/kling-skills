# Modified 2026-12-29: execution index only; asset facts belong to 00_资产台账.md.
"""任务执行索引，不是资产事实库。人工 QC 统一存入任务 state 的 qc 字段。"""
import argparse
import json
import sys
from pathlib import Path

import assets

RESULTS = ("pass", "rework")


def accept(filename, result, note="", reviewer=""):
    if result not in RESULTS:
        raise ValueError("验收结论须为 pass 或 rework。")
    return assets.record_qc(filename, "approved" if result == "pass" else "rejected", note, reviewer)


def build(folder, output, title="任务执行索引"):
    root = Path(folder)
    if not root.is_dir():
        raise ValueError("请提供任务记录目录。")
    rows = []
    skipped = []
    for path in sorted(root.iterdir()):
        if not path.is_file() or path.is_symlink() or path.suffix != ".json" or path.name.endswith(".review.json"):
            continue
        try:
            state = assets.load_json(path)
        except (ValueError, OSError):
            skipped.append(path.name)
            continue
        if state.get("action"):
            rows.append((path, state))
    lines = [f"# {title}", "", "仅为任务执行索引；资产身份、版本、场次与复用事实以 00_资产台账.md 为唯一来源。", "",
             "| state | 类型 | 模型 / 路由 | 状态 | 人工 QC | 产物 | SHA256 | 用量 |", "|---|---|---|---|---|---|---|---|"]
    def cell(value):
        return str(value).replace("|", "\\|").replace("\n", " ")
    for path, state in rows:
        lines.append("| " + " | ".join(map(cell, [str(path), state["action"], str(state.get("model", "")) + " / " + str(state.get("route", "")), state.get("status", ""), (state.get("qc") or {}).get("result", "not_run"), state.get("file", "—"), state.get("file_sha256", "—"), json.dumps(state.get("usage") or {}, ensure_ascii=False)])) + " |")
    lines += ["", f"读取 {len(rows)} 条执行记录；无效 JSON 跳过 {len(skipped)} 条：{', '.join(skipped) or '无'}。", "人工 QC 不自动评分；此索引及离线脚本测试不代表画面通过。"]
    return {"status": "written", "file": assets.write_new(output, "\n".join(lines) + "\n"), "records": len(rows), "skipped": skipped}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="action", required=True)
    sub = subs.add_parser("build")
    sub.add_argument("--dir", required=True)
    sub.add_argument("--output", required=True)
    sub.add_argument("--title", default="任务执行索引")
    args = parser.parse_args()
    print(json.dumps(build(args.dir, args.output, args.title), ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError) as exc:
        sys.exit(str(exc))
