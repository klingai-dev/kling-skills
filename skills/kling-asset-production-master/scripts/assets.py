# New 2026-12-29: read-only asset facts from 00_资产台账.md; execution QC only writes task states.
"""本地资产快照、版本预检与交接；主事实源始终为 00_资产台账.md。

主台账须包含唯一的 assets JSON 代码块（schema 命令给出样例）。snapshot
仅复制该块并附主台账 SHA256；任何事实更改必须先改主台账再导出。
本工具不建第二个可变资产库、不生成素材、不自动评价画面。
"""
import argparse
import json
import re
import sys
import time
from pathlib import Path

import jobs
import media

SCHEMA_VERSION = "1.0"
CATEGORIES = ("CHAR", "ENS", "PROP", "PROD", "SCENE", "SHOT")
LAYOUTS = ("single_subject", "character_grid", "prop_turnaround", "multi_subject", "scene", "shot", "unknown")
STATUSES = ("draft", "in_progress", "ready", "blocked", "retired")
QC_RESULTS = ("approved", "rejected", "pending", "not_run")
SOURCES = ("user_input", "kling_generation", "reuse", "mixed")
HEX = re.compile(r"[0-9a-f]{64}")
ID = re.compile(r"(CHAR|ENS|PROP|PROD|SCENE|SHOT)-[A-Za-z0-9][A-Za-z0-9_-]{0,79}")


def schema(example="single"):
    """Additive 1.0 examples: changing a view does not change the visual version."""
    qc = {"result": "not_run", "reviewer": "", "note": "", "at_ms": None}
    row = {"asset_id": "CHAR-001", "version": 1, "parent_version": None,
           "category": "CHAR", "name": "角色甲", "status": "draft", "view": "front",
           "layout": "single_subject", "source": {"kind": "user_input", "description": "用户提供的实际首帧", "paths": ["inputs/角色甲.png"]},
           "keep": ["身份、服装与配饰"], "unknown": ["未展示的背面结构"], "scene_refs": ["SCENE-001"],
           "task_state": None, "artifacts": [{"path": "inputs/角色甲.png", "sha256": "0" * 64,
               "view": "front", "origin": "user_input", "task_state": None, "qc": dict(qc)}], "qc": dict(qc)}
    if example != "single":
        scene = example == "scene-views"
        mixed = example == "mixed-views"
        row.update(asset_id="SCENE-001" if scene else "PROD-001", category="SCENE" if scene else "PROD",
                   name="同一场景四机位" if scene else "同一产品正侧背", view="multi_view",
                   layout="scene" if scene else "single_subject", task_state=None,
                   keep=["视觉版本、结构、材质及比例一致"], unknown=["未证实的隐藏结构"])
        row["source"] = {"kind": "mixed" if mixed else "kling_generation", "description": "同一资产同一视觉版本的不同独立视角，不因换视角升级版本", "paths": []}
        views = ("baseline", "camera_a", "camera_b", "camera_c") if scene else ("front", "side", "back")
        row["artifacts"] = []
        for i, view in enumerate(views):
            origin = "user_input" if mixed and i < 2 else "kling_generation"
            row["artifacts"].append({"path": f"inputs/{view}.png" if origin == "user_input" else f"outputs/{row['asset_id']}-v1-{view}.png",
                "sha256": "0" * 64, "view": view, "origin": origin,
                "task_state": f"tasks/{row['asset_id']}-v1-{view}.json" if origin == "kling_generation" else None,
                "qc": dict(qc)})
    return {"schema_version": SCHEMA_VERSION, "assets": [row]}


def load_json(path):
    path = Path(path)
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 8 * 1024**2:
        raise ValueError("JSON 输入须为非链接、8MB 以内的实际文件。")
    obj = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(obj, dict):
        raise ValueError("JSON 根节点须为对象。")
    return obj


def ledger_facts(filename):
    raw = Path(filename).absolute()
    if raw.name != "00_资产台账.md" or raw.is_symlink() or not raw.is_file() or raw.stat().st_size > 8 * 1024**2:
        raise ValueError("请提供非链接的 00_资产台账.md 主台账（≤8MB）。")
    path = raw.resolve()
    blocks = []
    for block in re.findall(r"^```json\s*\n(.*?)^```\s*$", path.read_text(encoding="utf-8-sig"), re.M | re.S):
        try:
            value = json.loads(block)
        except ValueError:
            continue
        if isinstance(value, dict) and "assets" in value:
            blocks.append(value)
    if len(blocks) != 1:
        raise ValueError("主台账须包含且只包含一个含 assets 的 JSON 事实块。")
    return path, media.sha(path), blocks[0]


def resolve_file(raw, root):
    if not isinstance(raw, str) or not raw.strip() or "\x00" in raw or "://" in raw:
        raise ValueError("产物及任务记录须使用本地实际路径，不使用远程 URL。")
    path = Path(raw).expanduser()
    if not path.is_absolute():
        path = root / path
    if path.is_symlink():
        raise ValueError("资产文件及任务记录不可为符号链接。")
    return path.absolute()


def text(value, field, *, empty=False):
    if not isinstance(value, str) or (not empty and not value.strip()) or len(value) > 2000 or any(ord(c) < 32 and c not in "\n\t" for c in value):
        raise ValueError(f"{field} 须为有效文本，最多 2000 字。")


def string_list(value, field):
    if not isinstance(value, list) or len(value) > 500:
        raise ValueError(f"{field} 须为字符串数组（≤500 项）。")
    for item in value:
        text(item, field)


def verify_qc(qc, field="qc"):
    if not isinstance(qc, dict) or qc.get("result") not in QC_RESULTS:
        raise ValueError(field + ".result 须为 approved/rejected/pending/not_run。")
    text(qc.get("note", ""), field + ".note", empty=True)
    text(qc.get("reviewer", ""), field + ".reviewer", empty=qc["result"] != "approved")
    if qc["result"] == "approved" and (type(qc.get("at_ms")) is not int or qc["at_ms"] <= 0):
        raise ValueError(field + " 的 approved 须附人工验收人和 at_ms，离线脚本通过不能代替画面验收。")


def verify_facts(facts):
    if facts.get("schema_version") != SCHEMA_VERSION or not isinstance(facts.get("assets"), list):
        raise ValueError("主台账 JSON 须包含 schema_version=1.0 和 assets 数组。")
    if len(facts["assets"]) > 10000:
        raise ValueError("单份快照最多 10000 个版本。")
    seen = {}
    for row in facts["assets"]:
        if not isinstance(row, dict):
            raise ValueError("每个资产版本须为对象。")
        ident, ver = row.get("asset_id"), row.get("version")
        if not isinstance(ident, str) or not ID.fullmatch(ident) or row.get("category") != ident.split("-", 1)[0]:
            raise ValueError("资产 ID 须以 CHAR/ENS/PROP/PROD/SCENE/SHOT- 开头且类别一致。")
        if type(ver) is not int or ver < 1 or (ident, ver) in seen:
            raise ValueError("版本须为正整数且同一稳定资产 ID 不可重复版本。")
        if row.get("status") not in STATUSES or row.get("layout") not in LAYOUTS:
            raise ValueError("资产 status 或 layout 不在 schema 枚举内。")
        for field in ("name", "view"):
            text(row.get(field), field)
        for field in ("keep", "unknown", "scene_refs"):
            string_list(row.get(field), field)
        source = row.get("source")
        if not isinstance(source, dict) or source.get("kind") not in SOURCES:
            raise ValueError("source.kind 须为 user_input/kling_generation/reuse/mixed。")
        text(source.get("description"), "source.description")
        string_list(source.get("paths", []), "source.paths")
        if row.get("task_state") is not None:
            text(row["task_state"], "task_state")
        artifacts = row.get("artifacts")
        if not isinstance(artifacts, list) or len(artifacts) > 100:
            raise ValueError("artifacts 须为产物数组（≤100 项）。")
        provenance_required = (source["kind"] == "mixed" or (len(artifacts) > 1 and
            (source["kind"] == "kling_generation" or row.get("task_state") or any(
                isinstance(a, dict) and (a.get("origin") == "kling_generation" or a.get("task_state")) for a in artifacts))))
        paths = set()
        for artifact in artifacts:
            if not isinstance(artifact, dict):
                raise ValueError("每项产物须包含 path 和 sha256。")
            text(artifact.get("path"), "artifacts.path")
            if artifact["path"] in paths:
                raise ValueError("同一版本不可重复产物路径。")
            paths.add(artifact["path"])
            if not isinstance(artifact.get("sha256"), str) or not HEX.fullmatch(artifact["sha256"]):
                raise ValueError("产物 sha256 须为真实文件的 64 位小写十六进制散列。")
            if provenance_required and (not artifact.get("origin") or not artifact.get("view")):
                raise ValueError("多任务生成或 mixed 资产必须逐文件登记 origin 和 view，不能只用 row.task_state。")
            if artifact.get("view") is not None:
                text(artifact["view"], "artifacts.view")
            if artifact.get("origin") is not None and artifact["origin"] not in ("user_input", "kling_generation", "reuse"):
                raise ValueError("artifacts.origin 须为 user_input/kling_generation/reuse。")
            if source["kind"] != "mixed" and artifact.get("origin") not in (None, source["kind"]):
                raise ValueError("产物 origin 与 source.kind 不一致；实际混合来源须明确使用 mixed。")
            if artifact.get("task_state") is not None:
                text(artifact["task_state"], "artifacts.task_state")
            if artifact.get("qc") is not None:
                verify_qc(artifact["qc"], "artifacts.qc")
        verify_qc(row.get("qc"))
        seen[(ident, ver)] = row
    for (ident, ver), row in seen.items():
        parent = row.get("parent_version")
        if (ver == 1 and parent is not None) or (ver > 1 and (type(parent) is not int or parent != ver - 1 or (ident, parent) not in seen)):
            raise ValueError("v1 的 parent_version 须为 null；后续版本须引用同 ID 的前一版本，保留旧版本。")
    return seen


def artifact_check(row, artifact, root):
    """Prove one file independently. Only old single-file facts inherit row QC/state."""
    detailed = len(row["artifacts"]) > 1 or row["source"]["kind"] == "mixed"
    origin = artifact.get("origin") or row["source"]["kind"]
    view = artifact.get("view") or row["view"]
    task_raw = artifact.get("task_state")
    if not detailed and task_raw is None:
        task_raw = row.get("task_state")
    qc = artifact.get("qc")
    inherited = qc is None and not detailed
    if qc is None:
        qc = row["qc"] if inherited else {"result": "not_run"}
    path = resolve_file(artifact["path"], root)
    exists = path.is_file() and path.stat().st_size > 0
    actual = media.sha(path) if exists else None
    match = actual == artifact["sha256"] if exists else False
    reasons = []
    if not exists:
        reasons.append("产物缺失")
    elif not match:
        reasons.append("产物内容已变化，SHA256 不符")
    if qc.get("result") != "approved":
        reasons.append("逐文件人工 QC 未批准")
    if qc.get("file_sha256") is not None and qc["file_sha256"] != artifact["sha256"]:
        reasons.append("产物 QC SHA256 不符")
    if qc.get("file") and resolve_file(qc["file"], root).resolve() != path.resolve():
        reasons.append("产物 QC 文件路径不符")
    task_path, task_id, task_status = None, None, None
    if origin == "kling_generation" and not task_raw:
        reasons.append("生成产物缺少独立 task_state；多文件不继承 row.task_state")
    if task_raw:
        task_path = resolve_file(task_raw, root)
        if not task_path.is_file():
            reasons.append("task_state 缺失")
        else:
            try:
                state = load_json(task_path)
            except (ValueError, OSError):
                state = {}
                reasons.append("task_state 不可读取或格式无效")
            task_id, task_status = state.get("task_id"), state.get("status")
            task_qc = state.get("qc") or {}
            if not state.get("action") or task_status not in ("succeeded", "succeed"):
                reasons.append("独立原任务未成功或不是实际任务记录")
            if task_qc.get("result") != "approved":
                reasons.append("独立原任务 QC 未批准")
            else:
                # Explicit artifact QC must agree with every field supplied by the main ledger.
                if any(task_qc.get(k) != qc.get(k) for k in ("result", "reviewer", "note", "at_ms")):
                    reasons.append("主台账逐文件 QC 与独立任务 QC 不一致")
                if not inherited and any(task_qc.get(k) != v for k, v in qc.items() if k != "file"):
                    reasons.append("产物 QC 附加字段与独立任务 QC 不一致")
            state_file = resolve_file(state["file"], task_path.parent) if state.get("file") else None
            if not state_file or state_file.resolve() != path.resolve():
                reasons.append("独立任务 file 与该产物路径不符")
            if task_qc.get("file_sha256") != artifact["sha256"]:
                reasons.append("独立任务 QC 未绑定该产物 SHA256")
            if state.get("file_sha256") is not None and state["file_sha256"] != artifact["sha256"]:
                reasons.append("独立任务 file_sha256 与该产物不符")
            if task_qc.get("file") and resolve_file(task_qc["file"], task_path.parent).resolve() != path.resolve():
                reasons.append("独立任务 QC 文件路径不符")
    return {"path": str(path), "sha256": artifact["sha256"], "exists": exists, "sha256_matches": match,
            "view": view, "origin": origin, "task_state": str(task_path) if task_path else None,
            "task_id": task_id, "task_status": task_status, "qc": dict(qc),
            "qc_scope": "legacy_single_file_row" if inherited else "artifact", "ready_eligible": not reasons, "reasons": reasons}


def readiness(row, root):
    reasons = []
    if row["qc"]["result"] != "approved":
        reasons.append("资产视觉版本整体人工 QC 未批准")
    if not row["artifacts"]:
        reasons.append("没有实际产物")
    files = [artifact_check(row, artifact, root) for artifact in row["artifacts"]]
    generated_states = {}
    for item in files:
        if item["origin"] == "kling_generation" and item["task_state"]:
            generated_states.setdefault(str(Path(item["task_state"]).resolve()), []).append(item)
    for group in generated_states.values():
        if len(group) > 1:
            for item in group:
                item["reasons"].append("多个生成视角复用了同一个 task_state，须逐文件独立原单")
                item["ready_eligible"] = False
    for item in files:
        reasons.extend(item["view"] + "：" + reason for reason in item["reasons"])
    if row["status"] in ("blocked", "retired"):
        reasons.append("资产状态为 blocked/retired，禁止复用")
    return {"asset_id": row["asset_id"], "version": row["version"], "ready_eligible": not reasons,
            "reusable": not reasons, "reasons": reasons, "artifacts": files}


def read_snapshot(snapshot, ledger):
    path, sha, facts = ledger_facts(ledger)
    obj = load_json(snapshot)
    if obj.get("schema_version") != SCHEMA_VERSION or obj.get("source_sha256") != sha or obj.get("facts") != facts or obj.get("source_ledger") != str(path):
        raise ValueError("快照与当前主台账不一致或已过期；先改 00_资产台账.md，再重新 snapshot。")
    rows = verify_facts(facts)
    checks = {key: readiness(row, path.parent) for key, row in rows.items()}
    for key, row in rows.items():
        if row["status"] == "ready" and not checks[key]["reusable"]:
            raise ValueError(f"{key[0]} v{key[1]} 不可标记 ready：" + "；".join(checks[key]["reasons"]))
    return obj, rows, checks, path


def write_new(path, content):
    path = Path(path).absolute()
    if path.exists() or path.is_symlink():
        raise ValueError("输出已存在；为保留原快照与交接文件不覆盖，请换新路径。")
    if path.name in ("00_资产台账.md", ".credentials", "identity.json", "kling.env"):
        raise ValueError("输出不能覆盖主台账或授权文件。")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as out:
        out.write(content)
    return str(path)


def snapshot(ledger, output):
    path, sha, facts = ledger_facts(ledger)
    rows = verify_facts(facts)
    for row in rows.values():
        check = readiness(row, path.parent)
        if row["status"] == "ready" and not check["reusable"]:
            raise ValueError("不能导出未经人工批准且缺少真实文件的 ready 版本：" + "；".join(check["reasons"]))
    obj = {"schema_version": SCHEMA_VERSION, "source_ledger": str(path), "source_sha256": sha,
           "exported_at_ms": time.time_ns() // 1000000, "facts": facts}
    return {"status": "written", "file": write_new(output, json.dumps(obj, ensure_ascii=False, indent=2) + "\n"), "versions": len(facts["assets"])}


def validate(snapshot_file, ledger):
    _, rows, checks, _ = read_snapshot(snapshot_file, ledger)
    return {"status": "validated", "fact_source": "00_资产台账.md", "versions": len(rows), "checks": list(checks.values()), "visual_acceptance": "仅引用人工 QC，脚本不进行画面验收"}


def get_row(rows, ident, version):
    try:
        return rows[(ident, version)]
    except KeyError:
        raise ValueError("主台账没有该资产 ID/版本。") from None


def ready(snapshot_file, ledger, ident, version):
    _, rows, checks, _ = read_snapshot(snapshot_file, ledger)
    row = get_row(rows, ident, version)
    check = checks[(ident, version)]
    if not check["reusable"]:
        raise ValueError("不能 ready/复用：" + "；".join(check["reasons"]))
    return dict(check, status="eligible_only", ledger_status=row["status"], message="仅验证资格；如需标记 ready，请人工更新主台账后重新导出。")


def next_version(snapshot_file, ledger, ident):
    _, rows, _, _ = read_snapshot(snapshot_file, ledger)
    versions = [v for a, v in rows if a == ident]
    if not versions:
        raise ValueError("主台账没有该稳定资产 ID。")
    parent = max(versions)
    old = rows[(ident, parent)]
    proposal = dict(old, version=parent + 1, parent_version=parent, status="draft", task_state=None,
                    artifacts=[], qc={"result": "not_run", "reviewer": "", "note": "", "at_ms": None})
    proposal["source"] = {"kind": "reuse", "description": f"视觉变更建议自 {ident} v{parent}；保持项需人工确认，旧版不覆盖；仅换视角不升级版本", "paths": []}
    return {"status": "proposal_only", "append_to_main_ledger": proposal, "preserved_version": parent}


def record_qc(filename, result, note="", reviewer=""):
    if result not in QC_RESULTS:
        raise ValueError("QC 结论须为 approved/rejected/pending/not_run。")
    text(note, "note", empty=True)
    text(reviewer, "reviewer", empty=result != "approved")
    path = jobs.checked_path(filename)
    if not path.is_file():
        raise ValueError("任务记录不存在。")
    with jobs.state_lock(path):
        state = load_json(path)
        if not state.get("action"):
            raise ValueError("不是本工具的实际任务记录。")
        file = None
        sha = None
        if result == "approved":
            if state.get("status") not in ("succeeded", "succeed") or not state.get("file"):
                raise ValueError("仅真实成功任务且已下载产物可标记 approved；离线预检不等于画面验收。")
            file = resolve_file(state["file"], path.parent)
            if not file.is_file() or file.stat().st_size <= 0:
                raise ValueError("产物已不存在或为空，不可批准。")
            sha = media.sha(file)
            expected = state.get("file_sha256") or (state.get("measured") or {}).get("file_sha256")
            if expected and sha != expected:
                raise ValueError("产物内容已变化，原任务验收失效，请核对原片。")
        qc = {"result": result, "reviewer": reviewer.strip(), "note": note.strip(), "at_ms": time.time_ns() // 1000000,
              "file": str(file) if file else state.get("file"), "file_sha256": sha,
              "output_id": state.get("output_id"), "model": state.get("model")}
        history = state.get("qc_history") or []
        if not isinstance(history, list):
            raise ValueError("qc_history 格式错误。")
        if state.get("qc") and (not history or history[-1] != state["qc"]):
            history.append(state["qc"])
        history.append(qc)
        state.update(qc=qc, qc_history=history)
        jobs.save(path, state)
    return {"status": "qc_recorded", "state": str(path), "qc": qc, "message": "仅写任务执行记录；请将该人工结论核对回主台账再导出快照。"}


def preflight_first(args):
    if getattr(args, "layout", None) != "single_subject":
        raise ValueError("animate 首帧必须显式 --layout single_subject；四列角色拼板、道具三视图和多人板不能直接使用。请提供合格独立首帧；新增生成须单独付费确认。")
    supplied = [getattr(args, name, None) for name in ("asset_snapshot", "asset_ledger", "asset_id", "asset_version")]
    check = {"type": "layout_preflight", "layout": "single_subject", "visual_qc": "not_run", "basis": "用户显式声明，非视觉识别", "independent_first_frame_required": True}
    if any(v is not None for v in supplied):
        if not all(v is not None for v in supplied):
            raise ValueError("资产首帧复用须同时提供 --asset-snapshot/--asset-ledger/--asset-id/--asset-version。")
        obj, rows, _, root = read_snapshot(supplied[0], supplied[1])
        row = get_row(rows, supplied[2], supplied[3])
        ready(supplied[0], supplied[1], supplied[2], supplied[3])
        if row["layout"] != "single_subject" or row["view"] in ("four_column", "three_view", "turnaround", "contact_sheet"):
            raise ValueError("资产台账记录的是拼板/三视图或非单主体，不能以声明覆盖，须提供额外合格单主体首帧。")
        first = resolve_file(args.first, root.parent)
        selected = next((a for a in row["artifacts"] if resolve_file(a["path"], root.parent).resolve() == first.resolve()), None)
        if selected and selected.get("view") in ("four_column", "three_view", "turnaround", "contact_sheet"):
            raise ValueError("所选产物视角记录为拼板/三视图，不能直接用作单主体动画首帧。")
        if selected is None:
            raise ValueError("--first 与所声明的通过资产版本产物路径不符。")
        check.update(asset_id=row["asset_id"], version=row["version"], source_sha256=obj["source_sha256"], visual_qc="approved", basis="主台账人工 QC 与实际文件 SHA256")
    return check


def export(snapshot_file, ledger, output_dir):
    obj, rows, checks, _ = read_snapshot(snapshot_file, ledger)
    root = Path(output_dir).absolute()
    manifest, markdown = root / "manifest.json", root / "资产交接.md"
    if any(p.exists() or p.is_symlink() for p in (manifest, markdown)):
        raise ValueError("交接文件已存在，不覆盖，请换新目录。")
    data = dict(obj, kind="read_only_handoff", execution_checks=list(checks.values()), visual_acceptance="人工 QC；脚本测试不代表画面验收")
    lines = ["# 资产交接", "", "主事实源：00_资产台账.md。此交接为只读快照，不是第二个事实库。", "",
             "主台账 SHA256：`" + obj["source_sha256"] + "`", "", "| 资产 / 版本 | 类别 | 状态 | 展示视角 / 布局 | 人工 QC | 可复用 | 场次引用 |", "|---|---|---|---|---|---|---|"]
    def cell(v):
        return str(v).replace("|", "\\|").replace("\n", " ")
    for key, row in sorted(rows.items()):
        ck = checks[key]
        lines.append("| " + " | ".join(map(cell, [f"{key[0]} v{key[1]}（父版本 {row['parent_version']}）", row["category"], row["status"], row["view"] + " / " + row["layout"], row["qc"]["result"], "是" if ck["reusable"] else "否", ", ".join(row["scene_refs"])])) + " |")
    for key, row in sorted(rows.items()):
        ck = checks[key]
        lines += ["", f"- {key[0]} v{key[1]} 来源：{cell(row['source']['description'])}", "- 保持项：" + cell("；".join(row["keep"])), "- 未知项：" + cell("；".join(row["unknown"])), "- 人工 QC：" + cell(json.dumps(row["qc"], ensure_ascii=False)), "- 任务 state：" + cell(row.get("task_state") or "无，用户提供/本地资产"), "- 产物及 SHA256：" + cell(json.dumps(ck["artifacts"], ensure_ascii=False)), "- 不可复用原因：" + cell("；".join(ck["reasons"]) or "无"), ""]
    lines += ["离线脚本测试/验收仅证明执行逻辑，不代表画面验收；未做视觉识别、身份一致性或动作效果验收。仅视觉变更建议追加版本，不覆盖已通过资产；新增、切换视角或同视觉版本内单面纠错应在同一 asset_id/version 的 artifacts 中登记，保留已通过面。"]
    first = write_new(manifest, json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    second = write_new(markdown, "\n".join(lines) + "\n")
    return {"status": "exported", "manifest": first, "markdown": second, "versions": len(rows)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="action", required=True)
    sub = subs.add_parser("schema", help="输出主台账唯一 JSON 事实块样例，不是画面验收")
    sub.add_argument("--example", choices=("single", "product-views", "scene-views", "mixed-views"), default="single",
                     help="同一 asset_id/version 内按 artifacts.view 登记多视角，非新版本")
    sub = subs.add_parser("snapshot", help="仅导出主台账的只读事实快照")
    sub.add_argument("--ledger", required=True)
    sub.add_argument("--output", required=True)
    for name in ("validate", "ready", "next-version", "export"):
        sub = subs.add_parser(name)
        sub.add_argument("--snapshot", required=True)
        sub.add_argument("--ledger", required=True)
        if name in ("ready", "next-version"):
            sub.add_argument("--asset-id", required=True)
        if name == "ready":
            sub.add_argument("--version", type=int, required=True)
        if name == "export":
            sub.add_argument("--output-dir", required=True)
    sub = subs.add_parser("qc", help="仅将明确的人工 QC 写入原任务 state，不写主台账")
    sub.add_argument("--state", required=True)
    sub.add_argument("--result", choices=QC_RESULTS, required=True)
    sub.add_argument("--reviewer", default="", help="approved 必须注明实际人工验收人")
    sub.add_argument("--note", default="")
    args = parser.parse_args()
    if args.action == "schema":
        result = schema(args.example)
    elif args.action == "snapshot":
        result = snapshot(args.ledger, args.output)
    elif args.action == "qc":
        result = record_qc(args.state, args.result, args.note, args.reviewer)
    elif args.action == "validate":
        result = validate(args.snapshot, args.ledger)
    elif args.action == "ready":
        result = ready(args.snapshot, args.ledger, args.asset_id, args.version)
    elif args.action == "next-version":
        result = next_version(args.snapshot, args.ledger, args.asset_id)
    else:
        result = export(args.snapshot, args.ledger, args.output_dir)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError, TypeError) as exc:
        sys.exit(str(exc))
