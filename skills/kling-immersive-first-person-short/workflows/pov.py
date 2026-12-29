#!/usr/bin/env python3
"""Offline POV planning and human-evidence gate. Python standard library only.
No account lookup, upload, generation, task polling, event reporting or network.
"""
import argparse
import copy
import datetime as dt
import hashlib
import json
import math
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

VERSION = "2.0.0"
ASPECTS = {"21:9", "16:9", "4:3", "1:1", "3:4", "9:16", "adaptive"}
ASSET_TYPES = {"R", "E", "C", "H", "P", "Q"}
ASSET_DUTIES = {"R": "pov_anchor", "E": "space_layout", "C": "character_identity", "H": "hand_contact", "P": "prop_state", "Q": "quality_style"}
DIMENSIONS = ("pov", "space", "contact", "identity", "props", "sound", "continuity", "event", "facts")
BODY_ANCHORS = {"none", "hands", "shoes", "sleeves", "chest_edge", "blurred_partial_reflection"}
STATUS = {"planned", "queued", "running", "succeeded", "failed", "cancelled"}
BAD_POV = re.compile(r"第三人称|third[- ]person|主角.{0,8}(正脸|全身|背影)|外部.{0,10}(跟拍|拍摄主角)|展示自己的(正脸|全身|背影)", re.I)


class GateError(ValueError):
    pass


def now():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def digest(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def load(path):
    try:
        with Path(path).open(encoding="utf-8") as f:
            return json.load(f, parse_constant=lambda value: (_ for _ in ()).throw(ValueError("Non-finite JSON number: " + value)))
    except (OSError, ValueError) as exc:
        raise GateError("Cannot read JSON: %s: %s" % (path, exc)) from exc


def exclusive(path, value, text=False):
    p = Path(path)
    if not p.parent.is_dir():
        raise GateError("Output parent directory does not exist: %s" % p.parent)
    try:
        with p.open("x", encoding="utf-8") as f:
            f.write(value if text else json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    except FileExistsError as exc:
        raise GateError("NO OVERWRITE: %s" % p) from exc
    return str(p.resolve())


def local_path(base, value):
    if not isinstance(value, str) or not value.strip():
        raise GateError("A nonempty local file path is required")
    if re.match(r"^[a-zA-Z]+://", value):
        raise GateError("Only local files are accepted; no downloading")
    return (Path(base) / value).resolve()


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def integer(value, low=1, high=None):
    return isinstance(value, int) and not isinstance(value, bool) and value >= low and (high is None or value <= high)


def text_list(value):
    return isinstance(value, list) and bool(value) and all(nonempty(x) for x in value)


def old_house():
    facts = {"protagonist_pov": "protagonist_eyes", "language": "zh-CN", "aspect_ratio": "16:9",
             "target_duration": 15, "sound_intention": "保留门响、脚步及环境声；默认无配乐", "music": "none",
             "story_facts": ["主角来到老屋门前，推开木门，停在门槛内侧。"], "dialogue": [],
             "post_text_authorized": False}
    states = [
        {"location": "门前一步", "heading": "朝北看木门", "door": "关闭", "hand": "右手放低", "light": "西窗暖光"},
        {"location": "门前一步", "heading": "朝北看木门", "door": "关闭", "hand": "右手握住门把", "light": "西窗暖光"},
        {"location": "门前一步", "heading": "朝北看门内", "door": "向内开启", "hand": "右手离开门把", "light": "西窗暖光"},
        {"location": "门槛内侧", "heading": "朝北看屋内桌面", "door": "向内开启", "hand": "右手放低", "light": "西窗暖光"}]
    jobs = ["确认入口并握住门把", "推开木门看见门内", "跨过门槛停下确认屋内"]
    gazes = [
        {"start": "门前的旧木门", "trigger": "看见门把", "path": "视线向右下轻移到门把", "end": "门把与右手接触处"},
        {"start": "门把接触处", "trigger": "木门受推开始转动", "path": "随门打开抬眼看向屋内", "end": "门内地板"},
        {"start": "门内地板", "trigger": "跨过门槛站稳", "path": "缓慢抬眼看向北墙前的桌面", "end": "北墙前桌面"}]
    evidence = [["右手五指合拢握住门把，门把轻微受压"], ["门扇绕左侧合页向内转动，门口缝隙扩大露出地板"], ["门槛从视野下缘经过，前景地板接近后停止移动"]]
    shots = []
    for i in range(3):
        shots.append({"id": "S%02d" % (i + 1), "revision": 1, "segment": "老屋开门", "story_job": jobs[i],
                      "duration": 5, "scene_id": "old_house", "camera_pov": "protagonist_eyes", "gaze": gazes[i],
                      "body_anchor": {"kind": "hands" if i < 2 else "none", "reason": "手与门把交互" if i < 2 else "抬眼确认空间，无需身体入画"},
                      "contact": {"actor": "右手", "object": "木门把", "action": "握住" if i == 0 else "向内推门并松手", "feedback": evidence[i][0]} if i < 2 else None,
                      "visible_event_evidence": evidence[i], "start_state": states[i], "end_state": states[i + 1],
                      "refs": [], "input": {"mode": "text"}, "negative_locks": ["不展示主角正脸、全身或背影", "不以声音替代开门的可见运动"],
                      "output": {"status": "planned", "task_id": None, "file": None, "qc": None}})
    return {"schema_version": VERSION,
            "project": {"id": "old-house-pov", "title": "老屋开门", "plan_version": 1, "locked_facts": facts,
                        "note": "三镜十五秒未运行方案示例，不是已经生成或验收的视频。"},
            "assets": [], "scenes": [{"id": "old_house", "axes": "北=木门与北墙；西=暖光窗；主角由南向北进门",
                                     "entrances": "南侧木门入口，门左侧合页，向内开启", "light": "西窗稳定暖光", "landmarks": ["木门", "门槛", "北墙前旧木桌"]}],
            "shots": shots}


def shape_errors(plan):
    errors = []
    def wrong(message):
        errors.append({"code": "schema_shape", "message": message})
    def strings(obj, keys, label):
        if not isinstance(obj, dict):
            wrong(label + " must be an object")
            return
        for key in keys:
            if key in obj and obj[key] is not None and not isinstance(obj[key], str):
                wrong(label + "." + key + " must be a string")
    project = plan.get("project", {})
    strings(project, ("id", "title"), "project")
    if isinstance(project, dict):
        strings(project.get("locked_facts", {}), ("protagonist_pov", "language", "aspect_ratio", "sound_intention", "resolution", "music"), "locked_facts")
    for group in ("scenes", "assets", "shots"):
        items = plan.get(group, [])
        if not isinstance(items, list):
            wrong(group + " must be a list")
            continue
        for obj in items:
            strings(obj, ("id", "type", "layout", "scene_id", "camera_pov", "story_job", "aspect_ratio", "resolution"), group)
            if not isinstance(obj, dict):
                continue
            if group == "assets":
                for key in ("reference_duties", "fixed_traits", "allowed_variation"):
                    if key in obj and (not isinstance(obj[key], list) or any(not isinstance(x, str) for x in obj[key])):
                        wrong("assets." + key + " must be a text list")
            if group == "shots":
                if "input" in obj:
                    strings(obj["input"], ("mode", "first_frame", "last_frame"), "shot.input")
                if "output" in obj:
                    strings(obj["output"], ("status", "task_id", "file", "qc"), "shot.output")
                if "body_anchor" in obj:
                    strings(obj["body_anchor"], ("kind", "reason"), "shot.body_anchor")
                if "transition" in obj:
                    strings(obj["transition"], ("kind", "reason"), "shot.transition")
                if "negative_locks" in obj and (not isinstance(obj["negative_locks"], list) or any(not isinstance(x, str) for x in obj["negative_locks"])):
                    wrong("negative_locks must be a text list")
                if "refs" in obj:
                    if not isinstance(obj["refs"], list):
                        wrong("shot.refs must be a list")
                    else:
                        for ref in obj["refs"]:
                            strings(ref, ("asset_id", "duty"), "shot.refs")
    return errors


def lint(plan, base="."):
    errors, warnings = [], []
    def need(test, code, message):
        if not test:
            errors.append({"code": code, "message": message})
    if not isinstance(plan, dict):
        return {"decision": "NO-RUN", "errors": [{"code": "schema", "message": "Root must be an object"}], "warnings": []}
    shape = shape_errors(plan)
    if shape:
        return {"decision": "NO-RUN", "errors": shape, "warnings": [], "meaning": "Schema shape failed; no media inspected."}
    need(plan.get("schema_version") == VERSION, "version", "schema_version must be 2.0.0")
    project = plan.get("project") or {}
    if not isinstance(project, dict):
        project = {}
    facts = project.get("locked_facts") or {}
    if not isinstance(facts, dict):
        facts = {}
    need(nonempty(project.get("id")) and nonempty(project.get("title")), "project", "project.id/title required")
    need(integer(project.get("plan_version", 1)), "plan_version", "project.plan_version must be a positive integer")
    need(project.get("needs_user_adaptation") is not True, "user_adaptation", "Original user input has not been incorporated; adapt the sample plan without rewriting locked facts")
    need(facts.get("protagonist_pov") == "protagonist_eyes", "pov", "Strict protagonist-eye POV must be locked")
    need(nonempty(facts.get("language")), "language", "Original dialogue language must be locked")
    need(facts.get("aspect_ratio") in ASPECTS, "aspect_ratio", "Unsupported aspect_ratio")
    need(integer(facts.get("target_duration")), "target_duration", "Positive integer target_duration required")
    need(nonempty(facts.get("sound_intention")), "sound", "Sound intention required; no-music is not mute")
    need(facts.get("resolution", "1080p") in {"480p", "1080p"}, "resolution", "Only 480p/1080p")
    if facts.get("music", "none") != "none":
        need(facts.get("music_authorized") is True, "music_authorization", "Music requires explicit authorization")
    for key in ("story_facts", "dialogue"):
        value = facts.get(key, [])
        need(isinstance(value, list) and all(nonempty(x) for x in value), "facts", key + " must be a text list; [] is allowed")
    scenes, assets, shots = plan.get("scenes"), plan.get("assets", []), plan.get("shots")
    if not isinstance(scenes, list):
        scenes = []
        need(False, "scenes", "scenes must be a list")
    if not isinstance(assets, list):
        assets = []
        need(False, "assets", "assets must be a list")
    if not isinstance(shots, list):
        shots = []
        need(False, "shots", "shots must be a list")
    need(bool(scenes) and bool(shots), "empty", "At least one scene and shot required")
    scene_map, asset_map, ids = {}, {}, set()
    for scene in scenes:
        if not isinstance(scene, dict):
            need(False, "scene_schema", "Scene must be an object")
            continue
        sid = scene.get("id")
        need(nonempty(sid) and sid not in scene_map, "scene_id", "Scene IDs must be nonempty and unique")
        if nonempty(sid):
            scene_map[sid] = scene
        need(all(nonempty(scene.get(k)) for k in ("axes", "entrances", "light")) and text_list(scene.get("landmarks")), "space", "Scene %s needs axes/entrances/light/landmarks" % sid)
    for asset in assets:
        if not isinstance(asset, dict):
            need(False, "asset_schema", "Asset must be an object")
            continue
        aid = asset.get("id")
        need(nonempty(aid) and aid not in asset_map, "asset_id", "Asset IDs must be nonempty and unique")
        if nonempty(aid):
            asset_map[aid] = asset
        need(asset.get("type") in ASSET_TYPES, "asset_type", "Asset %s type must be R/E/C/H/P/Q" % aid)
        need(asset.get("layout", "single_view") in {"single_view", "planning_board"}, "asset_layout", "Unknown asset layout")
        need(text_list(asset.get("reference_duties")) and len(asset.get("reference_duties", [])) == 1, "asset_duty", "Each asset must have exactly one reference duty")
        need(text_list(asset.get("fixed_traits")), "asset_traits", "Asset %s fixed_traits required" % aid)
        need(asset.get("reference_duties") == [ASSET_DUTIES.get(asset.get("type"))], "asset_duty", "Asset type must keep its single canonical responsibility")
        need(isinstance(asset.get("allowed_variation", []), list) and all(nonempty(x) for x in asset.get("allowed_variation", [])), "asset_variation", "allowed_variation must be a text list")
    previous = None
    total = 0
    for shot in shots:
        if not isinstance(shot, dict):
            need(False, "shot_schema", "Shot must be an object")
            continue
        sid = shot.get("id")
        label = "Shot %s: " % sid
        need(nonempty(sid) and sid not in ids, "shot_id", label + "nonempty stable unique ID required")
        if nonempty(sid):
            ids.add(sid)
        need(integer(shot.get("revision", 1)), "revision", label + "revision must be a positive integer")
        duration = shot.get("duration")
        need(integer(duration, 3, 45), "duration", label + "duration must be an integer 3-45 seconds")
        if integer(duration, 3, 45):
            total += duration
        need(nonempty(shot.get("story_job")), "story_job", label + "one principal story_job required")
        if "story_jobs" in shot:
            need(isinstance(shot["story_jobs"], list) and len(shot["story_jobs"]) == 1, "story_job", label + "multiple principal jobs are not allowed")
        need(shot.get("camera_pov", facts.get("protagonist_pov")) == "protagonist_eyes", "pov", label + "camera must be protagonist eyes")
        # Do not scan negative locks or all character descriptions: other people's faces are allowed.
        positive = " ".join(str(shot.get(k, "")) for k in ("story_job", "gaze", "camera_description", "visible_event_evidence"))
        need(not BAD_POV.search(positive), "pov_leak", label + "positive directions declare third-person/protagonist exterior")
        need(shot.get("scene_id") in scene_map, "scene_reference", label + "unknown scene_id")
        gaze = shot.get("gaze") or {}
        need(isinstance(gaze, dict) and all(nonempty(gaze.get(k)) for k in ("start", "trigger", "path", "end")), "gaze", label + "gaze start/trigger/path/end required")
        body = shot.get("body_anchor") or {}
        need(isinstance(body, dict) and body.get("kind") in BODY_ANCHORS, "body", label + "only permitted partial body anchors, including none")
        if isinstance(body, dict) and body.get("kind") == "none":
            need(nonempty(body.get("reason")), "body_reason", label + "none requires a reason, not forced hands")
        contact = shot.get("contact")
        if contact is not None:
            need(isinstance(contact, dict) and all(nonempty(contact.get(k)) for k in ("actor", "object", "action", "feedback")), "contact", label + "contact needs actor/object/action and visible feedback")
        evidence = shot.get("visible_event_evidence")
        need(text_list(evidence), "visible_evidence", label + "major event needs explicit physically visible evidence")
        if text_list(evidence):
            need(not all(re.search(r"^(只|仅|only|sound only|audio only)|仅有声音|只有声音", e, re.I) for e in evidence), "visible_evidence", label + "sound-only evidence is not visible evidence")
        for key in ("start_state", "end_state"):
            state = shot.get(key)
            need(isinstance(state, dict) and bool(state) and all(isinstance(v, (str, int, float, bool)) and nonempty(str(v)) for v in state.values()), "state", label + key + " must describe substantive scalar state")
        if previous is not None:
            same = previous.get("end_state") == shot.get("start_state")
            transition = shot.get("transition") or {}
            explicit = (isinstance(transition, dict) and transition.get("kind") in {"time_jump", "location_jump"}
                        and nonempty(transition.get("reason")) and text_list(transition.get("visible_bridge"))
                        and transition.get("from_state") == previous.get("end_state") and transition.get("to_state") == shot.get("start_state"))
            need((same and previous.get("scene_id") == shot.get("scene_id")) or explicit, "continuity", label + "start_state and scene must inherit previous end_state or supply an explicit visible transition")
        previous = shot
        refs = shot.get("refs", [])
        if not isinstance(refs, list):
            need(False, "refs", label + "refs must be a list")
            refs = []
        ref_ids = []
        for ref in refs:
            if not isinstance(ref, dict):
                need(False, "ref_schema", label + "reference must have asset_id/duty")
                continue
            aid = ref.get("asset_id")
            need(aid in asset_map, "asset_reference", label + "unknown asset: %s" % aid)
            if aid in asset_map:
                ref_ids.append(aid)
                asset = asset_map[aid]
                need(ref.get("duty") in asset.get("reference_duties", []), "ref_duty", label + "reference duty must match single asset responsibility")
        need(len(ref_ids) == len(set(ref_ids)), "ref_duplicate", label + "duplicate reference ID")
        inp = shot.get("input", {"mode": "text"})
        if not isinstance(inp, dict):
            inp = {}
        mode = inp.get("mode")
        need(mode in {"text", "first_frame", "first_last_frame", "multi_reference"}, "input_mode", label + "unknown input mode")
        first, last = inp.get("first_frame"), inp.get("last_frame")
        if mode in {"first_frame", "first_last_frame"}:
            need(first in asset_map, "first_frame", label + "first frame must resolve to an asset")
            if mode == "first_last_frame":
                need(last in asset_map, "last_frame", label + "last frame must resolve to an asset")
            else:
                need(not last, "last_frame", label + "last frame requires first_last_frame mode")
            need(not refs, "mixed_inputs", label + "first/last frames cannot mix with multi-reference inputs")
        elif mode == "multi_reference":
            need(1 <= len(refs) <= 9 and not first and not last, "mixed_inputs", label + "multi_reference needs 1-9 images and no first/last frames")
        else:
            need(not refs and not first and not last, "mixed_inputs", label + "text mode must not silently ignore supplied images")
        used = set(ref_ids + [x for x in (first, last) if nonempty(x)])
        for aid in used:
            asset = asset_map.get(aid, {})
            need(asset.get("layout", "single_view") == "single_view", "planning_board", label + "planning boards cannot be animated or passed as ordinary single reference images")
            try:
                p = local_path(base, asset.get("source_path"))
                exists = p.is_file() and p.stat().st_size > 0
                need(exists, "asset_file", label + "referenced asset must exist locally: %s" % p)
                need(bool(re.fullmatch(r"[0-9a-f]{64}", str(asset.get("sha256", "")))), "asset_hash", label + "referenced asset SHA256 required")
                if exists:
                    need(digest(p) == asset.get("sha256"), "asset_hash", label + "asset changed; update by explicit review")
            except GateError as exc:
                need(False, "asset_file", label + str(exc))
        out = shot.get("output", {"status": "planned"})
        need(isinstance(out, dict) and out.get("status", "planned") in STATUS, "output_status", label + "use generated status, not an invented visual pass")
        if isinstance(out, dict) and out.get("status") == "succeeded":
            if not out.get("qc"):
                warnings.append(label + "generated success has no human QC; not a visual acceptance")
        if "mode" in shot or "sound" in shot:
            need(False, "old_api_fields", label + "flat 4.5 must not contain obsolete top-level mode/sound")
        if shot.get("resolution", facts.get("resolution", "1080p")) not in {"480p", "1080p"}:
            need(False, "resolution", label + "unsupported resolution")
        if shot.get("aspect_ratio", facts.get("aspect_ratio")) != facts.get("aspect_ratio"):
            need(False, "aspect_ratio", label + "shot must keep project aspect ratio")
    need(total == facts.get("target_duration"), "duration_total", "Sum of shot durations must equal locked target_duration")
    representative = None
    reused = [s.get("id") for s in shots if isinstance(s, dict) and isinstance(s.get("output"), dict) and s["output"].get("qc")]
    if not errors and not reused and not project.get("representative_shot_recommended") and not project.get("representative_shot"):
        representative = {"shot_id": shots[0]["id"], "optional": True,
                          "note": "仅推荐一次代表镜核验；不强制新增图或试拍，不授权生成。已有合格镜应直接复用。"}
    return {"decision": "NO-RUN" if errors else "RUN", "errors": errors, "warnings": warnings,
            "meaning": "RUN only means offline plan preflight passed; NOT generated, authorized or visually accepted.",
            "representative_recommendation": representative, "qc_records_present_not_verified": reused}


def require_plan(plan, base):
    report = lint(plan, base)
    if report["decision"] != "RUN":
        raise GateError("NO-RUN: " + "; ".join(x["message"] for x in report["errors"]))
    return report


def find_shot(plan, sid):
    matches = [s for s in plan.get("shots", []) if s.get("id") == sid]
    if len(matches) != 1:
        raise GateError("Exactly one existing shot ID required: %s" % sid)
    return matches[0]


def selected_shots(plan, value=None):
    if not value:
        return plan["shots"]
    ids = value.split(",")
    if len(ids) != len(set(ids)) or any(not x for x in ids):
        raise GateError("Selected shot IDs must be nonempty and unique")
    requested = set(ids)
    for sid in requested:
        find_shot(plan, sid)
    return [s for s in plan["shots"] if s["id"] in requested]


def prompt_text(plan, base, selection=None):
    require_plan(plan, base)
    facts = plan["project"]["locked_facts"]
    assets = {a["id"]: a for a in plan.get("assets", [])}
    scenes = {s["id"]: s for s in plan["scenes"]}
    lines = ["POV EXECUTION PLAN / 未生成、未授权、未视觉验收", "Project: " + plan["project"]["title"],
             "事实锁：" + json.dumps(facts.get("story_facts", []), ensure_ascii=False),
             "原台词（逐字保留；语言 %s）：%s" % (facts["language"], json.dumps(facts.get("dialogue", []), ensure_ascii=False))]
    project_input = plan["project"].get("original_input")
    if project_input:
        lines.append("原始用户输入（保留，不得用示例剧情替代）：" + str(project_input))
    repair_scope = plan.get("repair_scope") or {}
    allowed = repair_scope.get("affected_shots") if isinstance(repair_scope, dict) else None
    if allowed:
        if selection and not set(selection.split(",")).issubset(set(allowed)):
            raise GateError("Repair prompts may only target affected shots; reuse unchanged neighbors and verify seams")
        selection = selection or ",".join(allowed)
        lines.append("本次返修限定镜头：%s；其他镜头只复用与验接缝；须新的生成授权。" % ",".join(allowed))
    for shot in selected_shots(plan, selection):
        scene = scenes[shot["scene_id"]]
        gaze, body = shot["gaze"], shot["body_anchor"]
        lines.extend(["", "=== %s / revision %s ===" % (shot["id"], shot.get("revision", 1)),
                      "规格：%s秒；%s；%s。" % (shot["duration"], facts["aspect_ratio"], shot.get("resolution", facts.get("resolution", "1080p"))),
                      "POV锁：镜头就是主角双眼，严格第一人称眼睛机位；不从外部展示主角正脸、全身、背影，不靠第三人称裁切伪装。其他人物可正常露脸。",
                      "单镜主要叙事任务：" + shot["story_job"],
                      "视线链：%s -> 触发：%s -> 视线/转头路径：%s -> 落点：%s。" % (gaze["start"], gaze["trigger"], gaze["path"], gaze["end"]),
                      "空间：方向轴 %s；入口 %s；光源 %s；地标 %s。" % (scene["axes"], scene["entrances"], scene["light"], " / ".join(scene["landmarks"])),
                      "身体锚点：%s；%s。仅允许手、鞋、袖、胸前边缘、模糊局部反射；none 不强迫出现手。" % (body["kind"], body.get("reason", "按动作自然入画"))])
        contact = shot.get("contact")
        if contact:
            lines.append("接触：%s 对 %s 执行 %s；可见受力/反馈：%s。" % tuple(contact[k] for k in ("actor", "object", "action", "feedback")))
        else:
            lines.append("接触：无指定接触；不人为追加手部动作。")
        lines.append("重大事件可见证据：" + " / ".join(shot["visible_event_evidence"]) + "；声音不能替代这些画面证据。")
        lines.append("首状态：" + json.dumps(shot["start_state"], ensure_ascii=False, sort_keys=True))
        lines.append("尾状态（后镜继承）：" + json.dumps(shot["end_state"], ensure_ascii=False, sort_keys=True))
        if shot.get("transition"):
            lines.append("明确跳转：" + json.dumps(shot["transition"], ensure_ascii=False))
        inp = shot.get("input", {"mode": "text"})
        lines.append("输入路线：" + inp["mode"] + "；首尾帧与多图参考不可混用。")
        for key in ("first_frame", "last_frame"):
            if inp.get(key):
                a = assets[inp[key]]
                lines.append("%s=@%s；职责 %s；来源 %s；固定特征 %s。" % (key, a["id"], a["reference_duties"][0], a["source_path"], " / ".join(a["fixed_traits"])))
        for ref in shot.get("refs", []):
            a = assets[ref["asset_id"]]
            lines.append("@%s = %s；类型 %s；唯一职责 %s；固定 %s；允许变化 %s。" % (a["id"], a["source_path"], a["type"], ref["duty"], " / ".join(a["fixed_traits"]), " / ".join(a.get("allowed_variation", [])) or "无"))
        if not shot.get("refs") and inp["mode"] == "text":
            lines.append("参考职责：当前纯文本，无强制新增参考素材。")
        music_note = "默认无配乐，不等于静音" if facts.get("music", "none") == "none" else "显式配乐意图：%s；本地装配不自动添加配乐" % facts["music"]
        lines.append("声音：%s；%s；台词不得改写或翻译。" % (facts["sound_intention"], music_note))
        if shot.get("repair_from"):
            lines.append("本次返修（以实际失败QC为依据，未执行）：" + json.dumps(shot["repair_from"], ensure_ascii=False, sort_keys=True))
            lines.append("只改以上受影响问题，不裁切修POV；未失败邻镜不重做，返修后重新人工验收及验证接缝。")
        lines.append("禁项：主角外部展示、空间镜像翻转、接触穿模、用音效代替事件、身份/道具漂移、未授权文字。" + " / ".join(shot.get("negative_locks", [])))
    return "\n".join(lines) + "\n"


def run_local(args, timeout=120):
    try:
        result = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise GateError("Local media command paused: %s" % exc) from exc
    return result


def media_probe(path):
    """Decode actual video; ffmpeg stderr is supported when ffprobe is absent."""
    p = Path(path)
    if not p.is_file() or p.stat().st_size == 0:
        raise GateError("Real nonempty media file required: %s" % p)
    ffmpeg, ffprobe = shutil.which("ffmpeg"), shutil.which("ffprobe")
    if not ffmpeg:
        raise GateError("PAUSED: ffmpeg unavailable; cannot verify actual video/decode")
    # Decode without changing the file. -nostdin prevents a hidden interactive wait.
    result = run_local([ffmpeg, "-nostdin", "-hide_banner", "-v", "info", "-i", str(p), "-map", "0:v:0", "-map", "0:a?", "-f", "null", "-"])
    if result.returncode:
        raise GateError("Not a decodable real video: %s: %s" % (p, result.stderr[-1200:]))
    if ffprobe:
        probe = run_local([ffprobe, "-v", "error", "-show_streams", "-show_format", "-of", "json", str(p)])
        if probe.returncode:
            raise GateError("ffprobe failed; no guessed specifications")
        info = json.loads(probe.stdout)
        videos = [s for s in info.get("streams", []) if s.get("codec_type") == "video"]
        if len(videos) != 1:
            raise GateError("Exactly one video stream required")
        v = videos[0]
        ratio = v.get("avg_frame_rate", "0/1").split("/")
        fps = float(ratio[0]) / float(ratio[1]) if len(ratio) == 2 and float(ratio[1]) else 0
        audio = [{"codec": s.get("codec_name"), "sample_rate": int(s.get("sample_rate", 0)), "channels": s.get("channels"), "layout": s.get("channel_layout", "")}
                 for s in info.get("streams", []) if s.get("codec_type") == "audio"]
        meta = {"codec": v.get("codec_name"), "width": v.get("width"), "height": v.get("height"), "fps": fps,
                "pixel_format": v.get("pix_fmt"), "duration": float(info.get("format", {}).get("duration", v.get("duration", 0))),
                "audio": audio, "probe": "ffprobe+ffmpeg-decode"}
    else:
        header = result.stderr.split("Stream mapping:", 1)[0].split("Output #", 1)[0]
        video_lines = [x for x in header.splitlines() if "Stream #" in x and "Video:" in x]
        if len(video_lines) != 1:
            raise GateError("Exactly one video stream required; ffmpeg stderr insufficient")
        line = video_lines[0]
        v = re.search(r"Video:\s*([^ ,]+)", line)
        size = re.search(r"\b(\d{2,6})x(\d{2,6})\b", line)
        fps_match = re.search(r"\b([0-9.]+)\s+fps\b", line)
        pixel = re.search(r",\s*([a-z0-9]+)(?:\([^)]*\))?,\s*\d+x\d+", line)
        duration = re.search(r"Duration:\s*(\d+):(\d+):([\d.]+)", header)
        if not all((v, size, fps_match, pixel, duration)):
            raise GateError("PAUSED: cannot prove dimensions/fps/codec/pixel format/duration from ffmpeg stderr")
        audio = []
        for a in [x for x in header.splitlines() if "Stream #" in x and "Audio:" in x]:
            match = re.search(r"Audio:\s*([^ ,]+).*?,\s*(\d+) Hz,\s*([^,]+)", a)
            if not match:
                raise GateError("PAUSED: audio specification unverified")
            layout = match[3].strip()
            channels = 1 if layout == "mono" else 2 if layout == "stereo" else layout
            audio.append({"codec": match[1], "sample_rate": int(match[2]), "channels": channels, "layout": layout})
        meta = {"codec": v[1], "width": int(size[1]), "height": int(size[2]), "fps": float(fps_match[1]), "pixel_format": pixel[1],
                "duration": int(duration[1]) * 3600 + int(duration[2]) * 60 + float(duration[3]), "audio": audio,
                "probe": "ffmpeg-stderr+decode"}
    if not meta["fps"] or not meta["duration"] or not meta["width"] or not meta["height"]:
        raise GateError("PAUSED: incomplete actual media specifications")
    return meta


def parse_time(value):
    if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value >= 0:
        return float(value)
    if isinstance(value, str):
        match = re.fullmatch(r"(?:(\d+):)?(\d{1,2}):(\d{2}(?:\.\d+)?)", value)
        if match and int(match[2]) < 60 and float(match[3]) < 60:
            return int(match[1] or 0) * 3600 + int(match[2]) * 60 + float(match[3])
    raise GateError("Evidence time must be nonnegative seconds or mm:ss.mmm/hh:mm:ss.mmm")


def validate_review(plan, shot, form, base):
    """Check a human form, never infer a visual result from a hash or field."""
    if not isinstance(form, dict):
        raise GateError("Mandatory human review form must be an object")
    if form.get("shot_id") != shot["id"] or form.get("revision") != shot.get("revision", 1):
        raise GateError("QC shot_id/revision does not match the current shot")
    reviewer = form.get("reviewer")
    if not isinstance(reviewer, dict) or not nonempty(reviewer.get("name")) or form.get("human_reviewed") is not True:
        raise GateError("Named human reviewer and human_reviewed=true are mandatory")
    try:
        reviewed = dt.datetime.fromisoformat(form.get("reviewed_at", "").replace("Z", "+00:00"))
        if reviewed.tzinfo is None or reviewed > dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=5):
            raise ValueError("timezone/future review")
    except (TypeError, ValueError) as exc:
        raise GateError("Actual reviewed_at with timezone required; no future reviews") from exc
    media = form.get("media")
    out = shot.get("output") or {}
    if not isinstance(media, dict) or not isinstance(out, dict):
        raise GateError("QC media and original output state records required")
    if out.get("status") != "succeeded" or media.get("state") != out.get("status"):
        raise GateError("QC requires matching succeeded original output and media state")
    if media.get("task_id") != out.get("task_id"):
        raise GateError("QC task_id must match original output; if no task both must be null")
    actual = local_path(base, media.get("file"))
    expected = local_path(base, out.get("file"))
    if actual != expected or not actual.is_file() or actual.stat().st_size == 0:
        raise GateError("QC must reference the original real nonempty media file")
    sha = media.get("sha256")
    if not isinstance(sha, str) or not re.fullmatch(r"[0-9a-f]{64}", sha) or digest(actual) != sha:
        raise GateError("Expired or missing media SHA256; changed files require a new human review")
    meta = media_probe(actual)
    dims = form.get("dimensions")
    if not isinstance(dims, dict) or any(k not in dims for k in DIMENSIONS):
        raise GateError("QC requires explicit POV/space/contact/identity/props/sound/continuity/event/facts dimensions")
    failed = []
    for key, item in dims.items():
        if key not in DIMENSIONS + ("text",):
            raise GateError("Unknown QC dimension: " + key)
        if not isinstance(item, dict) or item.get("result") not in {"pass", "fail", "n/a"}:
            raise GateError("Every dimension requires pass/fail/n/a")
        result = item["result"]
        if result == "n/a":
            if key in {"pov", "space", "continuity", "event", "facts"} or not nonempty(item.get("reason")):
                raise GateError("n/a requires a substantive reason and is forbidden for POV/space/continuity/event")
            if key == "contact" and shot.get("contact"):
                raise GateError("A specified contact cannot be marked n/a")
            continue
        evidence = item.get("evidence")
        if not isinstance(evidence, list) or not evidence:
            raise GateError("No fabricated pass/fail: each dimension needs timestamped human evidence: " + key)
        for e in evidence:
            if not isinstance(e, dict) or not nonempty(e.get("observation")):
                raise GateError("Human observation required for every evidence entry")
            start = parse_time(e.get("time", e.get("start_sec")))
            end = parse_time(e.get("end_sec", start))
            if end < start or end > meta["duration"] + 0.1:
                raise GateError("Evidence timestamp outside actual media or invalid interval")
        if result == "fail":
            failed.append(key)
    outcome = "failed" if failed else "passed"
    if form.get("overall") != outcome:
        raise GateError("Claimed overall is inconsistent with dimension evidence; no fake pass")
    # The second hash catches modifications during probe. This is not a trust signature.
    if digest(actual) != sha:
        raise GateError("Media changed during review recording")
    return {"outcome": outcome, "failed_dimensions": failed, "media": {"file": str(actual), "sha256": sha, "metadata": meta}}


def record_qc(plan, shot, form, base):
    result = validate_review(plan, shot, form, base)
    return {"schema_version": VERSION, "kind": "pov-human-qc", "project_id": plan["project"]["id"],
            "shot_id": shot["id"], "revision": shot.get("revision", 1), "recorded_at": now(),
            "review_form": form, "form_sha256": hashlib.sha256(canonical(form)).hexdigest(),
            "outcome": result["outcome"], "failed_dimensions": result["failed_dimensions"], "media": result["media"],
            "scope": "Records a named human's claims and checks file/state/evidence consistency; no automatic visual conclusion."}


def verify_qc(plan, shot, report, base):
    if not isinstance(report, dict) or report.get("kind") != "pov-human-qc" or report.get("project_id") != plan["project"]["id"]:
        raise GateError("A real matching pov-human-qc record is required")
    form = report.get("review_form")
    if report.get("shot_id") != shot["id"] or report.get("revision") != shot.get("revision", 1):
        raise GateError("Stale QC shot/revision")
    if hashlib.sha256(canonical(form)).hexdigest() != report.get("form_sha256"):
        raise GateError("Review form snapshot was changed")
    result = validate_review(plan, shot, form, base)
    if (result["outcome"] != report.get("outcome") or result["failed_dimensions"] != report.get("failed_dimensions")
            or result["media"]["sha256"] != (report.get("media") or {}).get("sha256")
            or result["media"]["file"] != (report.get("media") or {}).get("file")):
        raise GateError("QC record conflicts with its actual media/form")
    return result


REPAIR_ACTIONS = {
    "pov": {"reference_types": ["R", "E"], "action": "重建严格主角双眼机位与视线链；禁止用裁切第三人称修复POV泄漏。"},
    "space": {"reference_types": ["E"], "action": "修E空间锚图：方向轴、入口、光源、地标；按前镜尾状态重建空间。"},
    "contact": {"reference_types": ["H", "P"], "action": "修H手部与P物件接触，补接触点、受力和可见反馈，不追加无关动作。"},
    "identity": {"reference_types": ["C"], "action": "修C角色身份与固定特征；允许其他人物正常露脸，不暴露主角外貌。"},
    "props": {"reference_types": ["P"], "action": "修P道具形态、位置、数量和状态。"},
    "sound": {"reference_types": [], "action": "按原语言与声音意图修音；不改台词，不把无配乐当作静音。"},
    "continuity": {"reference_types": ["E"], "action": "修E及本镜首尾状态继承；仅验证邻镜接缝，不重生成已通过邻镜。"},
    "event": {"reference_types": ["E", "P"], "action": "补重大事件物理可见证据；声音不能代替画面变化。"},
    "text": {"reference_types": ["Q"], "action": "文字交给经本次明确授权的后期；未授权时暂停，不假称已修复。"},
    "facts": {"reference_types": [], "action": "恢复用户锁定的事实、剧情、台词及原语言；不擅自补写或改编。"}}


def qc_paths(plan, base, supplied=None):
    paths = supplied or [s.get("output", {}).get("qc") for s in plan["shots"] if s.get("output", {}).get("qc")]
    if not paths:
        raise GateError("Actual QC records are required; never infer failures from plan text")
    resolved = [local_path(base, p) for p in paths]
    if len(resolved) != len(set(resolved)):
        raise GateError("Duplicate QC paths")
    return resolved


def repair_plan(plan, plan_path, supplied=None):
    base = Path(plan_path).resolve().parent
    require_plan(plan, base)
    reports, seen = [], set()
    for path in qc_paths(plan, base, supplied):
        report = load(path)
        shot = find_shot(plan, report.get("shot_id"))
        if shot["id"] in seen:
            raise GateError("Multiple QC records for the same shot; select one current review")
        seen.add(shot["id"])
        verify_qc(plan, shot, report, base)
        reports.append((shot, report, path))
    failures = [(s, r, p) for s, r, p in reports if r["outcome"] == "failed"]
    if not failures:
        raise GateError("No actual failed QC: do not remake passed shots")
    new = copy.deepcopy(plan)
    new["project"]["plan_version"] = new["project"].get("plan_version", 1) + 1
    # Do not inherit generation authority. Passed neighbor shot objects remain byte-for-byte equivalent.
    for owner in (new, new["project"]):
        for key in ("authorization", "generation_authorization", "execution_authorization"):
            owner.pop(key, None)
    affected, seams = [], []
    for old, report, path in failures:
        shot = find_shot(new, old["id"])
        affected.append(shot["id"])
        shot["revision"] = old.get("revision", 1) + 1
        actions = []
        for dimension in report["failed_dimensions"]:
            action = copy.deepcopy(REPAIR_ACTIONS[dimension])
            action["dimension"] = dimension
            action["evidence"] = copy.deepcopy(report["review_form"]["dimensions"][dimension]["evidence"])
            if dimension == "text":
                action["requires_new_post_authorization"] = True
            actions.append(action)
        shot["repair_from"] = {"qc_file": str(path), "media_sha256": report["media"]["sha256"],
                               "revision": old.get("revision", 1), "actions": actions,
                               "requires_new_generation_authorization": True}
        shot["output"] = {"status": "planned", "task_id": None, "file": None, "qc": None}
        for key in ("authorization", "generation_authorization", "execution_authorization"):
            shot.pop(key, None)
        index = plan["shots"].index(old)
        if index:
            neighbor = plan["shots"][index - 1]
            seams.append({"left": neighbor["id"], "right": old["id"], "boundary": copy.deepcopy(neighbor["end_state"]), "action": "只验证接缝，不重做未失败邻镜"})
        if index + 1 < len(plan["shots"]):
            neighbor = plan["shots"][index + 1]
            seams.append({"left": old["id"], "right": neighbor["id"], "boundary": copy.deepcopy(neighbor["start_state"]), "action": "只验证接缝，不重做未失败邻镜"})
    new["repair_scope"] = {"previous_plan": str(Path(plan_path).resolve()), "affected_shots": affected,
                           "preserved_shots": [s["id"] for s in plan["shots"] if s["id"] not in affected],
                           "seam_verification": seams, "authorized": False, "requires_new_generation_authorization": True,
                           "note": "Local proposal only; no media generated, no old authorization reused."}
    return new


def signature(meta, mute=False):
    return (meta["width"], meta["height"], round(meta["fps"], 3), meta["codec"], meta["pixel_format"],
            () if mute else tuple((a["codec"], a["sample_rate"], a["channels"], a["layout"]) for a in meta["audio"]))


def assemble(plan, plan_path, output, mute=False, selection=None):
    base = Path(plan_path).resolve().parent
    require_plan(plan, base)
    destination = Path(output).resolve()
    if destination.exists():
        raise GateError("NO OVERWRITE: %s" % destination)
    if not destination.parent.is_dir() or destination.suffix.lower() not in {".mp4", ".mov", ".mkv"}:
        raise GateError("Existing output directory and explicit mp4/mov/mkv destination required")
    if Path(str(destination) + ".assembly.json").exists():
        raise GateError("NO OVERWRITE: assembly receipt already exists")
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise GateError("PAUSED: ffmpeg unavailable, assembly not performed")
    shots = selected_shots(plan, selection)
    positions = [plan["shots"].index(s) for s in shots]
    if positions and positions != list(range(positions[0], positions[-1] + 1)):
        raise GateError("PAUSED: a selected assembly range must be contiguous; do not silently skip neighboring shots")
    checked = []
    for shot in shots:
        out = shot.get("output") or {}
        if not out.get("qc"):
            raise GateError("PAUSED: each selected shot needs actual human passed QC")
        record = load(local_path(base, out["qc"]))
        result = verify_qc(plan, shot, record, base)
        if result["outcome"] != "passed":
            raise GateError("PAUSED: failed QC shot cannot be assembled: " + shot["id"])
        actual = result["media"]
        if len(actual["metadata"]["audio"]) > 1:
            raise GateError("PAUSED: multiple audio streams require an explicit separate audio plan")
        if abs(actual["metadata"]["duration"] - shot["duration"]) > 0.15:
            raise GateError("PAUSED: actual duration differs from plan; no silent trim/speed changes")
        facts = plan["project"]["locked_facts"]
        nominal = int(shot.get("resolution", facts.get("resolution", "1080p"))[:-1])
        meta = actual["metadata"]
        if abs(min(meta["width"], meta["height"]) - nominal) > 2:
            raise GateError("PAUSED: actual pixel dimensions conflict with declared resolution; no silent upscale")
        aspect = facts["aspect_ratio"]
        if aspect != "adaptive":
            a, b = (float(x) for x in aspect.split(":"))
            meta = actual["metadata"]
            if abs(meta["width"] / meta["height"] - a / b) > 0.01:
                raise GateError("PAUSED: actual aspect ratio conflicts with plan; no crop/scale")
        checked.append({"shot_id": shot["id"], **actual})
    if not checked or any(signature(c["metadata"], mute) != signature(checked[0]["metadata"], mute) for c in checked[1:]):
        raise GateError("PAUSED: dimensions/fps/codec/pixel-format/audio differ; no silent conversion")
    # Temporary files live only beside the explicitly selected output. No other directory is written.
    with tempfile.TemporaryDirectory(prefix="pov-assemble-", dir=str(destination.parent)) as temp:
        listing = Path(temp) / "concat.txt"
        def quote(path):
            return "'" + str(path).replace("'", "'\\''") + "'"
        listing.write_text("".join("file %s\n" % quote(c["file"]) for c in checked), encoding="utf-8")
        staged = Path(temp) / ("staged" + destination.suffix)
        cmd = [ffmpeg, "-nostdin", "-hide_banner", "-v", "error", "-n", "-f", "concat", "-safe", "0", "-i", str(listing), "-map", "0:v:0"]
        cmd.extend(["-an"] if mute else ["-map", "0:a?"])
        cmd.extend(["-c", "copy", str(staged)])
        result = run_local(cmd)
        if result.returncode:
            raise GateError("Assembly failed, no claimed output: " + result.stderr[-1200:])
        meta = media_probe(staged)
        if signature(meta, mute) != signature(checked[0]["metadata"], mute):
            raise GateError("PAUSED: assembled media specifications changed unexpectedly")
        target = sum(c["metadata"]["duration"] for c in checked)
        if abs(meta["duration"] - target) > 0.2:
            raise GateError("PAUSED: assembled duration mismatch")
        for c in checked:
            if digest(c["file"]) != c["sha256"]:
                raise GateError("Source media changed during assembly")
        # x-mode protects against a race and never overwrites an existing deliverable.
        with staged.open("rb") as src, destination.open("xb") as dst:
            shutil.copyfileobj(src, dst)
    receipt = {"kind": "pov-local-assembly", "created_at": now(), "file": str(destination), "sha256": digest(destination),
               "shots": checked, "metadata": meta, "edit": "hard_cut", "scale_crop_speed_change": False,
               "mute_explicit": mute, "music_added": False, "note": "Technical assembly; human claims remain in separate QC records."}
    exclusive(str(destination) + ".assembly.json", receipt)
    return receipt


def parser():
    cli = argparse.ArgumentParser(description="Offline POV plan/QC/repair/assembly; never generates or uses accounts")
    cli.add_argument("--version", action="version", version=VERSION)
    commands = cli.add_subparsers(dest="command", required=True)
    init = commands.add_parser("init", help="Create a never-run old-house plan, without overwriting")
    init.add_argument("--output", required=True)
    init.add_argument("--title")
    init.add_argument("--original-input", help="Preserve original text; sample shots still need human adaptation")
    for name in ("lint", "prompt", "qc", "repair", "assemble"):
        sub = commands.add_parser(name)
        sub.add_argument("plan", help="Local project JSON; its relative media/QC paths resolve from its directory")
        sub.add_argument("--output", required=name != "lint")
        if name in {"prompt", "assemble"}:
            group = sub.add_mutually_exclusive_group()
            group.add_argument("--shot", help="One stable existing shot ID")
            group.add_argument("--shots", help="Comma-separated existing IDs, preserving plan order")
        if name == "qc":
            sub.add_argument("--shot", required=True)
            sub.add_argument("--form", required=True, help="Mandatory human review JSON; media paths relative to plan")
        if name == "repair":
            sub.add_argument("--qc", action="append", help="Exact current QC path; may repeat. Default: output.qc records")
        if name == "assemble":
            sub.add_argument("--mute", action="store_true", help="Explicitly remove audio; default preserves actual tracks and adds no music")
    return cli


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if args.command == "init":
            plan = old_house()
            if args.title:
                plan["project"]["title"] = args.title
            if args.original_input:
                plan["project"]["original_input"] = args.original_input
                plan["project"]["needs_user_adaptation"] = True
                plan["project"]["note"] += " 原输入仅保存；示例分镜不是对该输入的自动改写。"
            path = exclusive(args.output, plan)
            print(json.dumps({"created": path, "status": "planned", "generated": False}, ensure_ascii=False))
            return 0
        plan_path = Path(args.plan).resolve()
        plan = load(plan_path)
        base = plan_path.parent
        if args.command == "lint":
            report = lint(plan, base)
            if args.output:
                exclusive(args.output, report)
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return 0 if report["decision"] == "RUN" else 2
        require_plan(plan, base)
        if args.command == "prompt":
            path = exclusive(args.output, prompt_text(plan, base, args.shot or args.shots), text=True)
            result = {"created": path, "generated": False, "authorized": False}
        elif args.command == "qc":
            shot = find_shot(plan, args.shot)
            report = record_qc(plan, shot, load(args.form), base)
            path = exclusive(args.output, report)
            result = {"created": path, "human_recorded_outcome": report["outcome"], "auto_visual_judgment": False,
                      "next": "Explicitly set this shot output.qc to the created path; original plan is not modified."}
        elif args.command == "repair":
            if Path(args.output).resolve().parent != base:
                raise GateError("Repair version must be saved beside the original plan to preserve unchanged relative paths")
            repaired = repair_plan(plan, plan_path, args.qc)
            path = exclusive(args.output, repaired)
            result = {"created": path, "affected_shots": repaired["repair_scope"]["affected_shots"],
                      "generated": False, "requires_new_generation_authorization": True}
        else:
            report = assemble(plan, plan_path, args.output, args.mute, args.shot or args.shots)
            result = {"created": report["file"], "sha256": report["sha256"], "receipt": report["file"] + ".assembly.json"}
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (GateError, OSError, TypeError, KeyError, ValueError, AttributeError) as exc:
        print("NO-RUN / PAUSED: %s" % exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
