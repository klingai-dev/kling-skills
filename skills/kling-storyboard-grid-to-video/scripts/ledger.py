# 2026-12-30: release adaptation, kling-storyboard-grid-to-video
# Modified 2026-12-29: standalone task tracking and honest human QC; no asset-business dependency.
"""Local task index and human QC only. Never automatically claim artistic approval."""
import argparse
import json
import sys
from pathlib import Path

import account
import jobs
import preflight

RESULTS = ("pass", "rework")


def accept(filename, result, note="", reviewer=""):
    path = jobs.checked_path(filename)
    if result not in RESULTS or not reviewer.strip():
        raise ValueError("须有pass/rework和实际人工验收人。")
    with jobs.state_lock(path):
        state = json.loads(path.read_text(encoding="utf-8"))
        if state.get('skill_name') != account.package_metadata()['skillId']:
            raise ValueError('非本技能原单，不写入验收结果。')
        file = state.get("file")
        if state.get("status") != "succeeded" or not file or preflight.sha(file) != state.get("file_sha256"):
            raise ValueError("须有成功原单、已下载且未变化的文件，再记录人工QC。")
        if result == "pass" and (state.get("media_check") != "passed" or not note.strip()):
            raise ValueError("pass须技术检查通过和实际人工QC备注；未检查不得通过。")
        state["qc"] = {"result": result, "reviewer": reviewer.strip(), "note": note.strip(),
                       "source": "human_attestation_not_ai_vision", "file_sha256": state["file_sha256"]}
        jobs.save(path, state)
    return {"status": "recorded", "state": str(path), "qc": state["qc"]}


def build(folder, output, title="可灵AI多宫格转视频｜四格、六格与九宫格分镜任务执行索引"):
    root = Path(folder)
    if not root.is_dir():
        raise ValueError("请提供任务记录目录。")
    skill_id = account.package_metadata()['skillId']
    rows, skipped = [], []
    for path in sorted(root.iterdir()):
        if not path.is_file() or path.is_symlink() or path.suffix != ".json" or path.name.endswith(".review.json"):
            continue
        try:
            state = json.loads(path.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            skipped.append(path.name)
            continue
        if isinstance(state, dict) and state.get("action") and state.get('skill_name') == skill_id:
            rows.append((path, state))
        else:
            skipped.append(path.name)
    lines = [f"# {title}", "", "本地执行记录，不是注册/支付转化，也不代表AI看过画面。", "",
             "|state|类型|模型/路由|状态|人工QC|产物|SHA256|真实用量|账单|", "|---|---|---|---|---|---|---|---|---|"]
    def cell(value):
        return str(value).replace("|", "\\|").replace("\n", " ")
    for path, state in rows:
        fields = [path, state["action"], str(state.get("model")) + "/" + str(state.get("route")), state.get("status"),
                  (state.get("qc") or {}).get("result", "not_run"), state.get("file", "—"), state.get("file_sha256", "—"),
                  json.dumps(state.get("usage") or {}, ensure_ascii=False), state.get("billing_status", "unknown")]
        lines.append("|" + "|".join(map(cell, fields)) + "|")
    lines += ["", f"有效记录{len(rows)}，非本技能或无效记录跳过{len(skipped)}：{', '.join(skipped) or '无'}。"]
    target = Path(output)
    if target.exists() or target.is_symlink():
        raise ValueError("索引目标已存在，不覆盖。")
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("x", encoding="utf-8") as out:
        out.write("\n".join(lines) + "\n")
    return {"file": str(target.resolve()), "records": len(rows), "skipped": skipped}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dir", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    print(json.dumps(build(args.dir, args.output), ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError) as exc:
        sys.exit(str(exc))
