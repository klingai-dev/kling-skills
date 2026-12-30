#!/usr/bin/env python3
"""Action Director 2.0: offline shot planning, original-order evidence, human QC and local assembly.
No network, credential reads, generation, binding or arbitrary shell execution.
"""
import argparse
import copy
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone

import direction
PACKAGE_VERSION = "2.2.0"
VERSION = "2.0.0"  # project schema, not the package version
MODEL = "kling-4.5-preview"
ROUTES = {"text-video": "/text-to-video/" + MODEL,
          "animate": "/image-to-video/" + MODEL,
          "reference-video": "/image-to-video/" + MODEL}
NINE = ("context", "format", "staging", "optics", "camera", "action", "physics", "lighting", "sound")
QC_DIMENSIONS = NINE + ("source_identity", "tempo", "readability", "outcome")
EDGE = ("identity", "screen_direction", "eyeline", "light_direction", "action_prop", "emotion", "space")
ID = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,63}\Z")
SHA = re.compile(r"[a-f0-9]{64}\Z")
RATIOS = ("21:9", "16:9", "4:3", "1:1", "3:4", "9:16", "adaptive")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(obj):
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True,
                                    separators=(",", ":")).encode()).hexdigest()


def text_hash(text):
    return hashlib.sha256(text.encode()).hexdigest()


def file_hash(filename):
    h = hashlib.sha256()
    with Path(filename).open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def read_json(filename):
    p = Path(filename)
    require(p.is_file() and not p.is_symlink(), "JSON须为真实非链接文件")
    return json.loads(p.read_text(encoding="utf-8-sig"))


def now():
    return datetime.now(timezone.utc).isoformat()


def save_new(filename, value):
    p = Path(filename)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("x", encoding="utf-8") as f:
        json.dump(value, f, ensure_ascii=False, indent=2)
        f.write("\n")


def save_runtime(filename, value):
    """Only the explicitly selected runtime is replaced; original states/media stay read-only."""
    p = Path(filename)
    require(not p.is_symlink(), "runtime不可为链接")
    p.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=p.parent,
                                     prefix=".cinema-runtime-", delete=False) as f:
        temp = Path(f.name)
        json.dump(value, f, ensure_ascii=False, indent=2)
        f.flush()
        os.fsync(f.fileno())
    try:
        os.replace(temp, p)
    finally:
        temp.unlink(missing_ok=True)


def local_file(raw, base):
    p = Path(raw)
    p = p if p.is_absolute() else Path(base) / p
    require(p.is_file() and not p.is_symlink(), "素材/媒体缺失或是链接: " + str(p))
    require(not any(parent.is_symlink() for parent in p.parents), "素材路径不可经过链接")
    require(p.name not in (".credentials", "identity.json", "kling.env"), "不可读取账号配置")
    return p.resolve()


def material(asset, ref, base, strict=False):
    src = asset["source"]
    if src["kind"] == "planned":
        require(not strict, "计划素材未就绪: " + asset["id"])
        return {"asset_id": asset["id"], "id": ref["id"], "type": ref["type"],
                "responsibility": ref["role"], "source": src.get("description", "待用户提供"),
                "hash_kind": "unavailable", "sha256": None}
    if src["kind"] == "local":
        p = local_file(src["path"], base)
        require(p.suffix.lower() in (".png", ".jpg", ".jpeg"), "图像素材须为PNG/JPEG")
        sha = file_hash(p)
        require(not src.get("sha256") or src["sha256"] == sha, "确认素材内容已变化")
        source, kind = str(p), "content"
    else:
        from urllib.parse import urlsplit
        import ipaddress
        source = src["url"]
        u = urlsplit(source)
        require(u.scheme == "https" and u.hostname and not u.username and not u.password
                and u.port in (None, 443) and not u.fragment, "参考地址须为无凭据HTTPS")
        host = u.hostname.lower()
        require(host not in ("localhost", "localhost.localdomain") and not host.endswith(
            (".local", ".internal", ".lan")), "拒绝本机/内网参考地址")
        try:
            addr = ipaddress.ip_address(host)
        except ValueError:
            addr = None
        require(addr is None or addr.is_global, "拒绝非公网参考地址")
        kind, sha = "url_string", digest(source)
    return {"asset_id": asset["id"], "id": ref["id"], "type": ref["type"],
            "responsibility": ref["role"], "source": source, "hash_kind": kind, "sha256": sha}


def validate(plan):
    require(plan.get("schema_version") == VERSION, "schema_version须为2.0.0")
    require(ID.fullmatch(plan.get("project_id", "")), "project_id格式错误")
    require(plan.get("language") in ("zh", "en"), "language须为zh/en")
    require(plan.get("purpose") in ("story", "trailer", "advert", "mv", "concept", "offline_test"), "purpose错误")
    facts = plan.get("facts", {})
    require(isinstance(facts.get("sources"), list) and facts["sources"] and all(isinstance(x, str) and x.strip() for x in facts["sources"])
            and isinstance(facts.get("story"), str) and facts["story"].strip(), "必须记录用户故事事实和来源")
    require(isinstance(facts.get("dialogue", []), list) and all(isinstance(x, str) for x in facts.get("dialogue", [])), "facts.dialogue须为原文台词数组")
    assets = plan.get("assets", [])
    require(isinstance(assets, list), "assets须为数组")
    ids = [a.get("id") for a in assets]
    require(all(isinstance(i, str) and ID.fullmatch(i) for i in ids) and len(set(ids)) == len(ids), "资产ID重复或错误")
    amap = {a["id"]: a for a in assets}
    for a in assets:
        require(a.get("kind") in ("character", "scene", "prop", "first_frame", "last_frame", "review_board", "reference_sheet"), "资产kind错误")
        require(a.get("status") in ("planned", "identity_confirmed", "ready"), "资产status错误")
        require(a.get("source", {}).get("kind") in ("planned", "local", "https"), "素材来源错误")
        require(isinstance(a.get("identity_lock"), list) and a["identity_lock"] and all(isinstance(x, str) and x.strip() for x in a["identity_lock"]), "资产必须有身份/场地/道具保持项数组")
        if a["source"]["kind"] == "planned":
            require(isinstance(a["source"].get("description"), str) and a["source"]["description"].strip(), "计划素材须说明待提供内容")
        if a["source"]["kind"] == "local":
            require(bool(a["source"].get("path")), "local素材缺path")
        if a["source"]["kind"] == "https":
            require(bool(a["source"].get("url")), "HTTPS素材缺url")
    shots = plan.get("shots", [])
    require(isinstance(shots, list) and shots, "shots不能为空")
    sids = [s.get("id") for s in shots]
    require(all(isinstance(i, str) and ID.fullmatch(i) for i in sids) and len(set(sids)) == len(sids), "镜头ID重复或错误")
    for index, s in enumerate(shots):
        sid = s["id"]
        require(type(s.get("revision")) is int and s["revision"] >= 1, sid + " revision错误")
        require(type(s.get("duration")) is int and 3 <= s["duration"] <= 45, sid + " duration须为3–45整数秒")
        require(isinstance(s.get("prompt"), str) and s["prompt"].strip() and "<<<" not in s["prompt"], sid + " prompt为空或旧标签")
        require(not any(ord(c) < 32 and c not in "\n\r\t" for c in s["prompt"]), sid + " prompt控制字符错误")
        ac = sum(c.isascii() for c in s["prompt"])
        require(ac * 22000 + (len(s["prompt"]) - ac) * 52000 <= 52000 * 22000, sid + " prompt超出4.5预算")
        require(all(isinstance(s.get("nine", {}).get(k), str) and s["nine"][k].strip() for k in NINE), sid + " 缺镜头九维")
        require(isinstance(s.get("dialogue", []), list) and all(isinstance(x, str) for x in s.get("dialogue", [])), sid + " dialogue须为原文台词数组")
        for line in s.get("dialogue", []):
            require(line in facts.get("dialogue", []) and line in s["prompt"], sid + " 台词必须来自用户原文并原样进入prompt")
        require(s["prompt"] == s["prompt"].strip(), sid + " 提示词首尾不得有多余空白")
        beats = s["nine"].get("beats")
        require(isinstance(beats, list) and beats, sid + " 缺分拍表")
        cursor = 0
        for beat in beats:
            require(isinstance(beat, dict) and all(type(beat.get(k)) in (int, float) and math.isfinite(beat[k]) for k in ("start", "end")), sid + " 分拍时间无效")
            require(beat["start"] == cursor and cursor < beat["end"] <= s["duration"], sid + " 分拍有空隙、重叠或越界")
            require(all(isinstance(beat.get(k), str) and beat[k].strip() for k in ("move","response","result","camera")), sid + " 分拍须有画面变化、回应、结果和镜头")
            cursor = beat["end"]
        require(cursor == s["duration"], sid + " 末拍未到本镜结束")
        direction.validate_shot(s)
        g = s.get("generation", {})
        require("references" in g, sid + " 文生也须显式给空references")
        require(g.get("action") in ROUTES and g.get("model") == MODEL, sid + " action/model错误")
        require(g.get("resolution") in ("480p", "1080p"), sid + " resolution错误")
        require(g.get("prompt_mode", "director") == "director" or
                (g.get("prompt_mode") == "precision" and bool(g.get("precision_declaration_file"))), sid + " precision缺声明")
        refs = g.get("references", [])
        require(isinstance(refs, list), sid + " references须为数组")
        if g["action"] == "text-video":
            require(not refs, sid + " 文生不能混参考")
        elif g["action"] == "animate":
            require([r.get("type") for r in refs] in (["first_frame"], ["first_frame", "last_frame"]), sid + " 首尾帧入口错误")
            require([(r.get("id"), r.get("role")) for r in refs] == [("first", "首帧"), ("last", "尾帧")][:len(refs)], sid + " 首尾帧ID与职责不符")
            require("aspect_ratio" not in g, sid + " 首尾帧不发送画幅")
        else:
            require(1 <= len(refs) <= 9 and all(r.get("type") == "refer_image" for r in refs), sid + " 多图须1–9张独立refer_image")
        if g["action"] != "animate":
            require(g.get("aspect_ratio") in RATIOS, sid + " 画幅错误")
        rids = [r.get("id") for r in refs]
        require(len(set(rids)) == len(rids), sid + " 参考ID重复")
        for r in refs:
            require(isinstance(r.get("id"), str) and ID.fullmatch(r["id"]) and r.get("role"), sid + " 参考缺ID/职责")
            require(r.get("asset_id") in amap, sid + " 引用未知资产")
            a = amap[r["asset_id"]]
            require(not (r["type"] in ("first_frame", "last_frame") and a["kind"] == "review_board"), sid + " 拼板仅资产评审，不作首尾帧")
            if a["kind"] == "character":
                require(a["status"] in ("identity_confirmed", "ready"), sid + " 角色身份未确认，先选角确认而非默认重选脸")
        if g["action"] == "reference-video":
            tokens = list(dict.fromkeys(re.findall(r"@([A-Za-z][A-Za-z0-9_-]{0,63})", s["prompt"])))
            require(tokens == rids, sid + " prompt的@id须与传图顺序一致")
            require(all(any("@" + r["id"] in line and r["role"] in line for line in s["prompt"].splitlines()) for r in refs), sid + " @id所在行须写独立职责")
        direction.check_director(s, amap)
        c = s.get("continuity", {})
        require(c.get("scene_id") in amap and amap[c["scene_id"]]["kind"] == "scene", sid + " 场地ID错误")
        require(c.get("axis_id") and c.get("camera_side") in ("A", "B", "neutral"), sid + " 缺轴线/机位侧")
        require(c.get("transition_in", "continuous") in ("continuous", "ellipsis", "new_scene"), sid + " transition_in错误")
        for endpoint in ("start", "end"):
            ep = c.get(endpoint, {})
            require(all(ep.get(k) for k in ("location", "layout", "light_direction")), sid + " 缺场地/地标/光向")
            require(isinstance(ep.get("characters"), dict), sid + " characters状态错误")
            for cid, ch in ep["characters"].items():
                require(cid in amap and amap[cid]["kind"] == "character", sid + " 状态引用未知角色")
                require(type(ch.get("visible")) is bool, sid + " 必须区分可见/画外角色")
                require(all(ch.get(k) is not None for k in ("body_facing", "gaze", "screen_side", "appearance_state", "action_state", "prop_state", "emotion")), sid + " 缺人物连戏状态")
                pos = ch.get("position_m", [])
                require(isinstance(pos, list) and len(pos) == 3 and all(type(v) in (int, float) and math.isfinite(v) for v in pos), sid + " position_m须为三维米坐标")
                require(ch["screen_side"] in ("left", "right", "center", "offscreen"), sid + " 屏幕方位错误")
        deps = s.get("requires_accepted_shots", [])
        require(isinstance(deps, list) and len(set(deps)) == len(deps) and all(x in sids[:index] for x in deps), sid + " 依赖只能指向成片顺序在前的镜头")
        if not index:
            continue
        prev = shots[index - 1]["continuity"]
        transition = c.get("transition_in", "continuous")
        if transition == "new_scene":
            require(c.get("transition_reason"), sid + " 新场景须有叙事原因")
            continue
        require(prev["scene_id"] == c["scene_id"], sid + " 同一连续场次却切换场地ID")
        changes = c.get("intentional_changes", {})
        require(isinstance(changes, dict) and all(isinstance(v, str) and v.strip() for v in changes.values()), sid + " intentional_changes须逐项解释")
        require(transition != "ellipsis" or c.get("transition_reason"), sid + " 省略时间须解释")
        def check_equal(key, left, right):
            require(left == right or key in changes, sid + " 连戏断裂: " + key)
        for k in ("location", "layout", "light_direction"):
            if k in ("location", "layout") and prev["end"][k] != c["start"][k]:
                require(transition == "ellipsis", sid + " 连续场次不得用解释掩盖场地/布局变化: " + k)
            check_equal(k, prev["end"][k], c["start"][k])
        if prev["axis_id"] == c["axis_id"] and prev["camera_side"] != c["camera_side"]:
            require(c.get("axis_strategy") in ("neutral_reestablish", "motivated_crossing") and c.get("axis_evidence"), sid + " 越轴须中性重建/画内越轴及证据")
        else:
            require(prev["axis_id"] == c["axis_id"] or c.get("axis_evidence"), sid + " 轴线改变未重建")
        for cid in set(prev["end"]["characters"]) & set(c["start"]["characters"]):
            left, right = prev["end"]["characters"][cid], c["start"]["characters"][cid]
            for k in ("appearance_state", "action_state", "prop_state", "emotion", "position_m", "body_facing", "gaze"):
                check_equal(cid + "." + k, left[k], right[k])
            if left["visible"] and right["visible"] and not c.get("axis_evidence"):
                check_equal(cid + ".screen_side", left["screen_side"], right["screen_side"])
    return {"status": "valid", "shots": len(shots), "assets": len(assets),
            "planned_seconds": sum(s["duration"] for s in shots), "generation_tasks": 0, "network_requests": 0}


def runtime_for(plan, filename):
    if filename and Path(filename).exists():
        rt = read_json(filename)
        require(rt.get("schema_version") == VERSION and rt.get("plan_sha256") == digest(plan), "计划已变更：旧runtime不可冒充当前计划")
    else:
        rt = {"schema_version": VERSION, "plan_sha256": digest(plan), "project_id": plan["project_id"],
              "shots": {}, "edges": {}, "history": []}
    return rt


def effective_plan(plan, rt):
    out = copy.deepcopy(plan)
    for s in out["shots"]:
        r = rt["shots"].get(s["id"], {})
        s.update(copy.deepcopy(r.get("patch", {})))
        s["revision"] = r.get("revision", s["revision"])
    validate(out)
    return out


def selected(plan, sid):
    shot = next((s for s in plan["shots"] if s["id"] == sid), None)
    require(shot is not None, "未知镜头: " + sid)
    return shot


def spec_for(plan, shot, base, strict=False):
    amap = {a["id"]: a for a in plan["assets"]}
    mats = [material(amap[r["asset_id"]], r, base, strict) for r in shot["generation"]["references"]]
    g = shot["generation"]
    settings = {"duration": shot["duration"], "resolution": g["resolution"], "prompt_mode": g.get("prompt_mode", "director")}
    if g["action"] != "animate":
        settings["aspect_ratio"] = g["aspect_ratio"]
    return {"shot_id": shot["id"], "revision": shot["revision"], "prompt": shot["prompt"],
            "prompt_sha256": text_hash(shot["prompt"]), "action": g["action"], "route": ROUTES[g["action"]],
            "model": g["model"], "settings": settings, "materials": mats,
            "nine": shot["nine"], "continuity": shot["continuity"], "dialogue": shot.get("dialogue", [])}


def ffmpeg_exe():
    binary = shutil.which("ffmpeg")
    if binary:
        return binary
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        raise ValueError("暂停：需预置FFmpeg或imageio-ffmpeg；不自动安装") from None


def ffmpeg(args, timeout=600):
    try:
        p = subprocess.run([ffmpeg_exe(), "-hide_banner", "-nostdin", "-xerror", *args],
                           stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        raise ValueError("本地FFmpeg执行未完成") from None
    require(p.returncode == 0, "FFmpeg完整解码/装配失败: " + p.stderr.decode(errors="replace")[-1800:])
    return p.stderr.decode(errors="replace")


def probe(filename):
    p = local_file(str(filename), ".")
    require(0 < p.stat().st_size <= 2 * 1024 ** 3, "视频须为2GB以内非空文件")
    log = ffmpeg(["-protocol_whitelist", "file,pipe", "-i", str(p), "-map", "0:v:0", "-map", "0:a?", "-f", "null", "-"], 300)
    inp = log.split("Output #", 1)[0]
    d = re.search(r"Duration: (\d+):(\d+):(\d+(?:\.\d+)?)", inp)
    v = next((x for x in inp.splitlines() if "Video:" in x), "")
    dims = re.search(r"(?<![\w.])(\d{2,5})x(\d{2,5})(?!\d)", v)
    fps = re.search(r"(\d+(?:\.\d+)?) fps", v)
    sar = re.search(r"SAR (\d+):(\d+)", v)
    require(d and dims and fps, "视频时长/尺寸/帧率不可核验")
    require(not sar or sar[1] == sar[2], "本工作流需方形像素；非方形像素先人工确认显示比例并另建标准化副本")
    require(not any(x in log.lower() for x in ("corrupt", "error while", "invalid data")), "视频有解码错误")
    h, m, sec = map(float, d.groups())
    return {"duration": h * 3600 + m * 60 + sec, "width": int(dims[1]), "height": int(dims[2]),
            "fps": float(fps[1]), "has_audio": "Audio:" in inp, "decoded": True,
            "inspection_tool": "ffmpeg_full_decode", "file_sha256": file_hash(p)}


def prepare(plan, rt, base, out, shot_ids=None):
    current = effective_plan(plan, rt)
    require(not Path(out).exists(), "工单输出已存在，不覆盖")
    orders = []
    for shot in current["shots"]:
        if shot_ids and shot["id"] not in shot_ids:
            continue
        spec = spec_for(current, shot, base)
        reasons = []
        amap = {a["id"]: a for a in current["assets"]}
        for r, mat in zip(shot["generation"]["references"], spec["materials"]):
            if mat["sha256"] is None or amap[r["asset_id"]]["status"] != "ready":
                reasons.append("资产待确认/交付: " + r["asset_id"])
        if shot.get("sheet") and not shot["sheet"].get("confirmed"):
            reasons.append("设定板待确认位置、职责和首帧闪板风险")
        for dep in shot.get("requires_accepted_shots", []):
            entry = rt["shots"].get(dep, {})
            if not entry.get("qc") or entry["qc"].get("result") != "passed":
                reasons.append("依赖镜头待当前版本验收: " + dep)
            else:
                verify_attached(current, rt, dep, base)
                require_qc(current, rt, dep, base)
        if shot["generation"].get("prompt_mode") == "precision":
            reasons.append("precision账号声明须执行层核验并单独确认")
        orders.append(dict(spec, spec_sha256=digest(spec), ready_for_generation=not reasons,
                           blocked_reasons=reasons, generation_tasks=0, network_requests=0))
    require(orders and (not shot_ids or set(shot_ids) <= {s["id"] for s in current["shots"]}), "所选镜头错误")
    dest = Path(out)
    dest.mkdir(parents=True, exist_ok=False)
    for order in orders:
        sid = order["shot_id"]
        (dest / (sid + ".prompt.txt")).write_text(order["prompt"], encoding="utf-8")
        save_new(dest / (sid + ".workorder.json"), order)
    summary = {"status": "prepared", "schema_version": VERSION, "plan_sha256": digest(plan),
               "shots": [o["shot_id"] for o in orders], "generation_tasks": 0, "network_requests": 0,
               "execution": "仅导出工单；执行层重新预览当前素材/账号/报价，下一条用户批准后单镜提交。"}
    import csv
    with (dest / "beats.csv").open("x",encoding="utf-8-sig",newline="") as fh:
        w=csv.writer(fh)
        w.writerow(["镜号","版本","镜内起秒","镜内止秒","动作画面","回应","结果","镜头","状态"])
        for item in orders:
            for b in item["nine"]["beats"]:
                cells=[b[k] for k in ("move","response","result","camera")]
                w.writerow([item["shot_id"],item["revision"],b["start"],b["end"],*["'"+v if v.lstrip().startswith(("=","+","-","@")) else v for v in cells],"可预览" if item["ready_for_generation"] else "待条件"])
    direction.export(current, dest, [o["shot_id"] for o in orders])
    save_new(dest / "manifest.json", summary)
    return summary


def receipt_rows(raw):
    if isinstance(raw, list):
        return [r for r in raw if isinstance(r, dict)]
    if not isinstance(raw, dict):
        return []
    if "data" in raw:
        require(str(raw.get("code", "0")) == "0", "原回执code不是成功封装")
        return receipt_rows(raw["data"])
    return [raw]


def verify_bridge(plan, shot, base, state_path, media_path, evidence):
    spec = spec_for(plan, shot, base, strict=True)
    state_file = local_file(state_path, base)
    state = read_json(state_file)
    require(state.get("status") == "succeeded", "原state未成功；unknown/rejected/failed不能挂接")
    require(state.get("skill_name") == "kling-martial-arts-action-director" and state.get("skill_version") in (VERSION, "2.1.0", PACKAGE_VERSION), "任务包身份或版本不符")
    if 'shot_context' in state:
        ctx = state['shot_context']
        require(ctx.get('project_id') == plan['project_id'] and ctx.get('shot_id') == shot['id'] and ctx.get('revision') == shot['revision'] and ctx.get('spec_sha256') == digest(spec), '镜号、版本或工单已变化')
    for k in ("action", "route", "model", "settings", "prompt_sha256"): 
        require(state.get(k) == spec[k], "原state与当前镜头不符: " + k)
    require(SHA.fullmatch(str(state.get("credential_sha256", ""))), "缺原账号指纹")
    require(state.get("region") in ("cn", "sg"), "缺原账号区域")
    require(state.get("task_id") and state.get("external_task_id"), "缺真实task/external编号")
    require(evidence.get("reviewer") and evidence.get("reviewed_at") and evidence.get("evidence"), "挂接须人工原记录证据")
    require(evidence.get("kind") in ("actual_request_capture", "manual_account_record"), "挂接证据类型错误")
    for k, expected in (("state_sha256", file_hash(state_file)), ("credential_sha256", state["credential_sha256"]),
                        ("region", state["region"]), ("task_id", state["task_id"]), ("external_task_id", state["external_task_id"])):
        require(evidence.get(k) == expected, "人工原账号记录/挂接证据不符: " + k)
    body = state.get("request_body") or state.get("actual_body") or evidence.get("actual_body")
    require(isinstance(body, dict), "原state未保存实际body：补人工核对的原请求body，不接受只填prompt hash")
    require(body.get("options", {}).get("external_task_id") == state["external_task_id"], "实际body外部编号不符")
    actual_prompt = body.get("prompt") or next((c.get("text") for c in body.get("contents", []) if c.get("type") == "prompt"), None)
    require(actual_prompt == spec["prompt"] and text_hash(actual_prompt) == state["prompt_sha256"], "实际body prompt不符")
    require(body.get("settings") == spec["settings"] and digest(body) == state.get("payload_sha256"), "实际body指纹/settings不符")
    contents = [c for c in body.get("contents", []) if c.get("type") != "prompt"]
    require(len(contents) == len(spec["materials"]), "实际body素材数量不符")
    mats = state.get("materials", [])
    require(len(mats) == len(spec["materials"]), "原state素材数量不符")
    import base64
    for expected, actual, item in zip(spec["materials"], mats, contents):
        for k in ("id", "type", "responsibility", "sha256", "hash_kind"):
            require(actual.get(k) == expected[k], "原素材指纹/职责/顺序不符: " + k)
        require(item.get("type") == expected["type"] and item.get("id") == expected["id"], "body素材类型/顺序不符")
        value = item.get("url", "")
        if expected["hash_kind"] == "url_string":
            require(value == expected["source"] and digest(value) == expected["sha256"], "body参考URL指纹不符")
        else:
            try:
                data = base64.b64decode(value, validate=True)
            except (ValueError, TypeError):
                raise ValueError("实际body内嵌素材无效") from None
            require(hashlib.sha256(data).hexdigest() == expected["sha256"], "body内嵌素材字节不符")
    rows = receipt_rows(state.get("original_response"))
    row = next((r for r in rows if str(r.get("id")) == str(state["task_id"])), None)
    require(row and row.get("status") == "succeeded", "原回执不证明当前任务成功")
    require(str(row.get("external_id") or row.get("external_task_id") or "") == str(state["external_task_id"]), "原回执外部编号缺失/不符")
    require(row.get("product_type") in (None, "video"), "原回执不是视频")
    output = next((o for o in row.get("outputs", []) if o.get("type") == "video" and str(o.get("id")) == str(state.get("output_id"))), None)
    require(output and output.get("url"), "原回执缺匹配输出ID/URL")
    media = local_file(media_path, base)
    sha = file_hash(media)
    require(state.get("file") and Path(state["file"]).resolve() == media and state.get("file_sha256") == sha, "实际媒体不是原state下载文件/哈希不符")
    require(evidence.get("media_sha256") == sha and evidence.get("output_id") == state.get("output_id")
            and evidence.get("output_url") == output["url"], "人工下载来源/媒体证据不符")
    require(state.get("media_check") == "passed" and state.get("measured", {}).get("decoded") is True, "原state技术检查未通过")
    measured = probe(media)
    require(abs(measured["duration"] - shot["duration"]) <= 0.35, "媒体实际时长与工单偏离，先确认剪辑规格")
    require(state["measured"].get("file_sha256") in (None, sha), "原技术测量对应旧媒体")
    return {"revision": shot["revision"], "spec_sha256": digest(spec), "prompt_sha256": spec["prompt_sha256"],
            "materials_sha256": digest(spec["materials"]), "state": str(state_file), "state_sha256": file_hash(state_file),
            "media": str(media), "media_sha256": sha, "measured": measured, "task_id": state["task_id"],
            "external_task_id": state["external_task_id"], "output_id": state["output_id"],
            "credential_sha256": state["credential_sha256"], "region": state["region"],
            "bridge_evidence": evidence, "bridge_mode": "captured_body" if state.get("request_body") or state.get("actual_body") else "manual_body_evidence",
            "limits": ["离线核对不能认证服务端/账号真实身份，原账号与下载来源由所列审核人负责", "URL指纹只证明地址；远端图片内容不由离线CLI认证", "未进行自动视觉或听觉验收"],
            "attached_at": now()}


def verify_attached(plan, rt, sid, base):
    shot = selected(plan, sid)
    entry = rt["shots"].get(sid, {})
    a = entry.get("attachment")
    require(a is not None, sid + " 缺当前真实媒体挂接")
    require(a["revision"] == shot["revision"] and a["spec_sha256"] == digest(spec_for(plan, shot, base, True)), sid + " 工单/素材/修订已变化")
    require(file_hash(local_file(a["state"], base)) == a["state_sha256"], sid + " 原state已变化，须重新核对挂接")
    require(file_hash(local_file(a["media"], base)) == a["media_sha256"], sid + " 媒体哈希已变化")
    return a


def invalidate_edges(plan, rt, sid, reason):
    index = [s["id"] for s in plan["shots"]].index(sid)
    # The changed baseline requires downstream junction re-review in the same scene, not re-generation.
    scene = plan["shots"][index]["continuity"]["scene_id"]
    for i in range(max(1, index), len(plan["shots"])):
        left, right = plan["shots"][i - 1], plan["shots"][i]
        if i > index + 1 and right["continuity"]["scene_id"] != scene:
            break
        key = left["id"] + "->" + right["id"]
        old = rt["edges"].get(key)
        if old:
            rt["history"].append({"event": "edge_invalidated", "edge": key, "previous": old, "reason": reason, "at": now()})
        rt["edges"][key] = {"result": "invalidated", "reason": reason}


def attach_state(plan, rt, sid, base, state, media, evidence):
    current = effective_plan(plan, rt)
    shot = selected(current, sid)
    a = verify_bridge(current, shot, base, state, media, evidence)
    old = rt["shots"].setdefault(sid, {"revision": shot["revision"]})
    if old.get("attachment"):
        rt["history"].append({"event": "attachment_replaced", "shot": sid, "previous": copy.deepcopy(old), "at": now()})
    old.update(attachment=a, qc=None)
    invalidate_edges(current, rt, sid, "媒体重新挂接: " + sid)
    return {"status": "attached", "shot": sid, "revision": shot["revision"], "bridge_mode": a["bridge_mode"],
            "media_sha256": a["media_sha256"], "visual_qc": "not_run", "generation_tasks": 0, "network_requests": 0}


def review_checks(checks, names, duration):
    require(isinstance(checks, dict) and set(checks) == set(names), "人工QC须覆盖全部规定维度")
    for name in names:
        c = checks[name]
        require(c.get("result") in ("passed", "failed"), "QC维度必须passed/failed: " + name)
        evidence = c.get("evidence", [])
        require(isinstance(evidence, list) and evidence, "缺可定位时间证据: " + name)
        for e in evidence:
            require(type(e.get("time_seconds")) in (int, float) and math.isfinite(e["time_seconds"])
                    and 0 <= e["time_seconds"] <= duration + 0.05 and isinstance(e.get("note"), str) and e["note"].strip(), "QC时间/描述无效: " + name)
    return "passed" if all(c["result"] == "passed" for c in checks.values()) else "failed"


def record_qc(plan, rt, sid, base, review):
    current = effective_plan(plan, rt)
    shot = selected(current, sid)
    a = verify_attached(current, rt, sid, base)
    require(review.get("reviewer") and review.get("reviewed_at") and review.get("method") == "human_view_and_listen", "QC必须署名人工观看/听检")
    require(review.get("revision") == shot["revision"] and review.get("media_sha256") == a["media_sha256"]
            and review.get("spec_sha256") == a["spec_sha256"], "QC对应旧revision/spec/media")
    result = review_checks(review.get("checks"), QC_DIMENSIONS, a["measured"]["duration"])
    direction.peak_evidence(shot, review)
    direction.check_opening(shot, review)
    qc = dict(review, result=result, recorded_at=now(), automated_visual_recognition=False)
    idx = [s["id"] for s in current["shots"]].index(sid)
    edge_review = review.get("junction_before")
    if edge_review:
        require(idx > 0, "首镜无前接点")
        prev = current["shots"][idx - 1]
        pa = verify_attached(current, rt, prev["id"], base)
        require(edge_review.get("from_shot") == prev["id"] and edge_review.get("to_shot") == sid, "接点镜头ID不符")
        require(edge_review.get("from_revision") == prev["revision"] and edge_review.get("to_revision") == shot["revision"], "接点修订不符")
        require(edge_review.get("from_media_sha256") == pa["media_sha256"] and edge_review.get("to_media_sha256") == a["media_sha256"], "接点媒体哈希不符")
        er = review_checks(edge_review.get("checks"), EDGE, pa["measured"]["duration"] + a["measured"]["duration"])
        require(type(edge_review.get("out_time_seconds")) in (int, float) and 0 <= edge_review["out_time_seconds"] <= pa["measured"]["duration"]
                and type(edge_review.get("in_time_seconds")) in (int, float) and 0 <= edge_review["in_time_seconds"] <= a["measured"]["duration"], "接点须标明前镜出点/后镜入点")
        key = prev["id"] + "->" + sid
        rt["edges"][key] = dict(edge_review, result=er, reviewer=review["reviewer"], reviewed_at=review["reviewed_at"],
                               from_spec_sha256=pa["spec_sha256"], to_spec_sha256=a["spec_sha256"], recorded_at=now())
    rt["shots"][sid]["qc"] = qc
    return {"status": "qc_recorded", "shot": sid, "result": result, "automated_visual_recognition": False,
            "generation_tasks": 0, "network_requests": 0}


def require_qc(plan, rt, sid, base):
    a = verify_attached(plan, rt, sid, base)
    q = rt["shots"][sid].get("qc") or {}
    require(q.get("reviewer") and q.get("reviewed_at") and q.get("method") == "human_view_and_listen", sid + " 缺署名人工验收")
    require(q.get("result") == "passed" and q.get("revision") == a["revision"] and q.get("media_sha256") == a["media_sha256"]
            and q.get("spec_sha256") == a["spec_sha256"], sid + " 人工QC未通过/哈希失效")
    require(review_checks(q.get("checks"), QC_DIMENSIONS, a["measured"]["duration"]) == "passed", sid + " 人工QC维度未通过")
    direction.peak_evidence(selected(plan, sid), q)
    direction.check_opening(selected(plan, sid), q)
    return a


def revise(plan, rt, sid, patch, reason):
    require(reason and reason.strip(), "返修须说明具体缺陷")
    if isinstance(patch, dict) and patch.get('kind') == 'one_beat_revision':
        source = selected(effective_plan(plan, rt), sid)
        require(patch.get('plan_sha256') == digest(plan) and patch.get('shot_sha256') == digest(source) and patch.get('shot') == sid and patch.get('revision') == source['revision'], '改稿不是当前镜头版本；重新生成对照稿')
        active = rt['shots'].get(sid,{}).get('attachment') or {}
        require(patch.get('attached_media_sha256') == active.get('media_sha256'), '挂接画面已改变，请重新复核')
        if patch.get('scan_media_sha256') and active:
            require(active.get('media_sha256') == patch['scan_media_sha256'], '诊断用片与当前镜头不符')
        rebuilt = direction.replace_one(source, patch['beat'], patch['issue'], patch['replacement'])
        require(rebuilt == patch.get('changes'), '非单变量改稿，需重新核对')
        patch = rebuilt
    require(isinstance(patch, dict) and patch and set(patch) <= {"prompt", "nine", "continuity", "generation", "duration", "dialogue", "requires_accepted_shots"}, "返修patch字段错误")
    current = effective_plan(plan, rt)
    oldshot = selected(current, sid)
    entry = rt["shots"].setdefault(sid, {"revision": oldshot["revision"]})
    replacement = copy.deepcopy(oldshot)
    replacement.update(copy.deepcopy(patch))
    replacement["revision"] += 1
    candidate = copy.deepcopy(current)
    candidate["shots"] = [replacement if s["id"] == sid else s for s in candidate["shots"]]
    validate(candidate)
    rt["history"].append({"event": "revision", "shot": sid, "reason": reason, "previous": copy.deepcopy(entry), "at": now()})
    merged = dict(entry.get("patch", {}), **copy.deepcopy(patch))
    entry.update(revision=replacement["revision"], patch=merged, attachment=None, qc=None)
    invalidate_edges(candidate, rt, sid, "指定返修改变连续性基线: " + sid)
    affected = {sid}
    for s in candidate["shots"]:
        if set(s.get("requires_accepted_shots", [])) & affected:
            affected.add(s["id"])
            rt["shots"].setdefault(s["id"], {"revision": s["revision"]})["dependency_review_needed"] = sid
    return {"status": "revised", "shot": sid, "revision": replacement["revision"],
            "invalidated": "目标媒体/QC与同场下游接点；其他已通过镜头媒体和13项QC保留", "generation_tasks": 0, "network_requests": 0}


def assemble(plan, rt, base, out, audio_policy="mute", subtitles=None, cover=False, width=1920, height=1080, fps=24):
    current = effective_plan(plan, rt)
    target = Path(out).absolute()
    require(not target.exists() and not target.is_symlink(), "交付目标已存在，不覆盖")
    require(type(width) is int and type(height) is int and width % 2 == height % 2 == 0 and 16 <= width <= 4096 and 16 <= height <= 4096, "输出尺寸须为16–4096偶数")
    require(fps in (24, 25, 30), "fps须为24/25/30")
    require(audio_policy in ("mute", "keep"), "音轨策略仅mute/keep；本CLI不自动配乐或混入人声")
    attachments = []
    for i, s in enumerate(current["shots"]):
        a = require_qc(current, rt, s["id"], base)
        measured = probe(a["media"])
        require(measured["file_sha256"] == a["media_sha256"] and abs(measured["duration"] - s["duration"]) <= 0.35, "装配前媒体技术状态已变化")
        require(measured["duration"] >= s["duration"] - 0.05, "片段短于剪辑工单，禁止自动重复补帧")
        attachments.append(a)
        if i:
            p = current["shots"][i - 1]
            edge = rt["edges"].get(p["id"] + "->" + s["id"], {})
            pa = attachments[i - 1]
            require(edge.get("reviewer") and edge.get("reviewed_at"), "接点缺署名人工验收")
            require(edge.get("result") == "passed" and edge.get("from_revision") == p["revision"] and edge.get("to_revision") == s["revision"]
                    and edge.get("from_media_sha256") == pa["media_sha256"] and edge.get("to_media_sha256") == a["media_sha256"]
                    and edge.get("from_spec_sha256") == pa["spec_sha256"] and edge.get("to_spec_sha256") == a["spec_sha256"], "接点未验收/旧哈希: " + p["id"] + "->" + s["id"])
            require(review_checks(edge.get("checks"), EDGE, pa["measured"]["duration"] + a["measured"]["duration"]) == "passed", "接点维度未通过")
    subtitle_path = local_file(subtitles, base) if subtitles else None
    if subtitle_path:
        text = subtitle_path.read_text(encoding="utf-8-sig")
        require(subtitle_path.suffix.lower() == ".srt" and re.search(r"\d\d:\d\d:\d\d,\d{3} --> \d\d:\d\d:\d\d,\d{3}", text), "字幕须为用户审核过的SRT侧挂文件")
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".cinema-assemble-", dir=target.parent) as work:
        work = Path(work)
        for i, (s, a) in enumerate(zip(current["shots"], attachments)):
            dst = work / ("part-%04d.mkv" % i)
            inputs = ["-protocol_whitelist", "file,pipe", "-i", a["media"]]
            if audio_policy == "keep" and not a["measured"]["has_audio"]:
                inputs += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
            filt = "scale=%d:%d:force_original_aspect_ratio=decrease:force_divisible_by=2,pad=%d:%d:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=%d,format=yuv420p" % (width, height, width, height, fps)
            args = inputs + ["-map", "0:v:0", "-vf", filt, "-t", str(s["duration"]), "-c:v", "libx264", "-preset", "medium", "-crf", "18"]
            if audio_policy == "mute":
                args += ["-an"]
            else:
                args += ["-map", "0:a:0" if a["measured"]["has_audio"] else "1:a:0", "-af", "apad", "-c:a", "pcm_s16le", "-ar", "48000", "-ac", "2"]
            ffmpeg(args + ["-n", str(dst)])
            probe(dst)
        concat = work / "concat.txt"
        concat.write_text("".join("file 'part-%04d.mkv'\n" % i for i in range(len(attachments))), encoding="utf-8")
        deliver = work / "deliver"
        deliver.mkdir()
        video = deliver / "film.mp4"
        ffmpeg(["-protocol_whitelist", "file,pipe", "-f", "concat", "-safe", "1", "-i", str(concat), "-map", "0:v:0", "-map", "0:a?", "-c:v", "copy", "-c:a", "aac", "-t", str(sum(s["duration"] for s in current["shots"])), "-movflags", "+faststart", "-n", str(video)])
        measured = probe(video)
        expected = sum(s["duration"] for s in current["shots"])
        require(abs(measured["duration"] - expected) <= max(0.2, len(attachments) / fps), "装配成片时长不符")
        require(measured["width"] == width and measured["height"] == height and abs(measured["fps"] - fps) < 0.1, "装配成片规格不符")
        require(measured["has_audio"] == (audio_policy == "keep"), "装配成片音轨不符")
        if cover:
            ffmpeg(["-protocol_whitelist", "file,pipe", "-i", str(video), "-frames:v", "1", "-update", "1", "-n", str(deliver / "cover.jpg")])
        if subtitle_path:
            shutil.copyfile(subtitle_path, deliver / "subtitles.srt")
        manifest = {"schema_version": VERSION, "project_id": current["project_id"], "plan_sha256": digest(plan),
                    "runtime_sha256": digest(rt), "assembled_at": now(), "editing": "hard_cuts",
                    "normalization": "保持画幅比例缩放+补边，无自动裁切", "audio_policy": audio_policy,
                    "measured": measured, "shots": [{"id": s["id"], "revision": s["revision"], "task_id": a["task_id"],
                    "external_task_id": a["external_task_id"], "state_sha256": a["state_sha256"], "spec_sha256": a["spec_sha256"],
                    "media_sha256": a["media_sha256"], "reviewer": rt["shots"][s["id"]]["qc"]["reviewer"]} for s, a in zip(current["shots"], attachments)],
                    "junctions": copy.deepcopy(rt["edges"]), "generation_tasks": 0, "network_requests": 0,
                    "final_human_review": "required: 实际观看整片接点、字幕/音量/黑场/封面后交付；技术装配不代表视觉验收或音画同步保证"}
        save_new(deliver / "manifest.json", manifest)
        (deliver / "delivery-checklist.md").write_text("# 成片交付复核\n\n- [ ] 从头到尾观看film.mp4，检查接点、黑帧和重复帧\n- [ ] 人工听检声音、合法素材与音量；mute应没有音轨\n- [ ] 字幕内容和时间码由用户确认；侧挂字幕不是内嵌\n- [ ] 封面、片名、画幅、时长和实际任务清单确认\n- [ ] 归档原计划、runtime、原state、素材及返修历史（原件只读）\n", encoding="utf-8")
        # Exclusive directory reservation and hard links: no existing output is overwritten, even in a race.
        target.mkdir(exist_ok=False)
        for item in deliver.iterdir():
            os.link(item, target / item.name)
    return {"status": "assembled", "directory": str(target), "video": str(target / "film.mp4"),
            "measured": measured, "generation_tasks": 0, "network_requests": 0, "final_human_review": "required"}


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    for name in ("validate", "prepare", "attach-state", "qc", "revise", "assemble"):
        s = sub.add_parser(name)
        s.add_argument("--plan", required=True)
        if name != "validate":
            s.add_argument("--runtime", required=name not in ("prepare",))
        if name in ("attach-state", "qc", "revise"):
            s.add_argument("--shot", required=True)
        if name == "prepare":
            s.add_argument("--shot", action="append")
            s.add_argument("--out", required=True)
        if name == "attach-state":
            s.add_argument("--state", required=True)
            s.add_argument("--media", required=True)
            s.add_argument("--evidence", required=True)
        if name == "qc":
            s.add_argument("--review", required=True)
        if name == "revise":
            s.add_argument("--patch", required=True)
            s.add_argument("--reason", required=True)
        if name == "assemble":
            s.add_argument("--out", required=True)
            s.add_argument("--audio-policy", choices=("mute", "keep"), required=True)
            s.add_argument("--subtitles")
            s.add_argument("--cover", action="store_true")
            s.add_argument("--width", type=int, default=1920)
            s.add_argument("--height", type=int, default=1080)
            s.add_argument("--fps", type=int, default=24)
    return p


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        plan = read_json(args.plan)
        result = validate(plan)
        base = Path(args.plan).absolute().parent
        if args.command != "validate":
            rt = runtime_for(plan, args.runtime)
            if args.command == "prepare":
                result = prepare(plan, rt, base, args.out, args.shot)
            elif args.command == "attach-state":
                require(Path(args.runtime).absolute() not in (Path(args.plan).absolute(), Path(args.state).absolute(), Path(args.media).absolute(), Path(args.evidence).absolute()), "runtime不可覆盖原始输入")
                result = attach_state(plan, rt, args.shot, base, str(Path(args.state).absolute()), str(Path(args.media).absolute()), read_json(args.evidence))
                save_runtime(args.runtime, rt)
            elif args.command == "qc":
                require(Path(args.runtime).absolute() not in (Path(args.plan).absolute(), Path(args.review).absolute()), "runtime不可覆盖原始输入")
                result = record_qc(plan, rt, args.shot, base, read_json(args.review))
                save_runtime(args.runtime, rt)
            elif args.command == "revise":
                require(Path(args.runtime).absolute() not in (Path(args.plan).absolute(), Path(args.patch).absolute()), "runtime不可覆盖原始输入")
                patch = read_json(args.patch)
                if isinstance(patch, dict) and patch.get('kind') == 'one_beat_revision' and rt['shots'].get(args.shot,{}).get('attachment'):
                    verify_attached(effective_plan(plan, rt), rt, args.shot, base)
                result = revise(plan, rt, args.shot, patch, args.reason)
                save_runtime(args.runtime, rt)
            else:
                result = assemble(plan, rt, base, args.out, args.audio_policy, str(Path(args.subtitles).absolute()) if args.subtitles else None, args.cover, args.width, args.height, args.fps)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (ValueError, OSError, KeyError, TypeError, json.JSONDecodeError) as exc:
        print(json.dumps({"status": "blocked", "error": str(exc), "generation_tasks": 0, "network_requests": 0}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
