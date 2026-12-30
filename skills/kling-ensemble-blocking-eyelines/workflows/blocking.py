#!/usr/bin/env python3
"""多人对话戏站位、180° 轴线与视线的本地检查和俯视站位图渲染。

纯本地、零网络：只读场景 JSON，做几何计算，输出 SVG/CSV/Markdown/提示词草稿。
仅依赖 Python 3.9+ 标准库；Pillow 可选，只用于 --png。

用法：
  python3 workflows/blocking.py check  --scene SCENE.json
  python3 workflows/blocking.py render --scene SCENE.json --out DIR [--png] [--force]
"""
import argparse
import csv
import json
import math
import re
import sys
from pathlib import Path
from xml.sax.saxutils import escape

FONT = "PingFang SC, Microsoft YaHei, Noto Sans CJK SC, sans-serif"
COLOR_RE = re.compile(r"#[0-9A-Fa-f]{6}\Z")
CHAR_ID_RE = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,63}\Z")  # 同时可作可灵 @id
ITEM_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}\Z")  # 用作文件名
COS50 = math.cos(math.radians(50))
ON_AXIS_DIST = 0.15
MIN_GAP = 0.4
OCCLUDE_SX = 0.12
OCCLUDE_DEPTH = 0.3
SAME_PLANE = 0.5
DEFAULT_FOV = 50
SINGLE_WORDS = ("近景", "特写", "单人", "过肩")
DISCLAIMER = "本报告由本地几何计算生成，只检查站位、轴线与视线的规划；生成后的画面仍须人工逐镜核对。"
CSV_HEADER = ["镜号", "节拍", "镜头类型", "时长", "画面从左到右", "前后景", "视线", "轴线侧", "检查结果"]
CAM_COLORS = {"ok": "#2E9E4F", "crossed": "#D62828", "crossed_explained": "#F28C28",
              "on_axis": "#8D8D8D", "not_checked": "#5C7AEA", "no_axis": "#5C7AEA"}
AXIS_LABELS = {"ok": "参考侧", "crossed": "越轴（未说明）", "crossed_explained": "已说明越轴",
               "on_axis": "轴上中性机位", "not_checked": "插入镜头不检查", "no_axis": "本节拍未设轴线"}
FREE_LOOKS = {"floor": "低头看着地面", "地面": "低头看着地面", "地板": "低头看着地板", "down": "低头",
              "ceiling": "抬头看着天花板", "天花板": "抬头看着天花板", "window": "看向窗外", "窗外": "看向窗外",
              "away": "移开视线", "door": "看向门口", "门口": "看向门口", "phone": "低头看着手机", "手机": "低头看着手机"}
POSES = {"站": "站着", "坐": "坐着", "蹲": "蹲着", "躺": "躺着"}


# ---------------------------------------------------------------- 基础几何

def is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1])


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1]


def cross(a, b):
    return a[0] * b[1] - a[1] * b[0]


def norm(v):
    return math.hypot(v[0], v[1])


def unit(v):
    n = norm(v)
    return (v[0] / n, v[1] / n) if n > 1e-9 else None


def sign(v, eps=1e-9):
    return 1 if v > eps else (-1 if v < -eps else 0)


def parse_point(text):
    if not isinstance(text, str) or not text.startswith("point:"):
        return None
    parts = text[6:].split(",")
    if len(parts) != 2:
        return None
    try:
        x, y = float(parts[0]), float(parts[1])
    except ValueError:
        return None
    return (x, y) if math.isfinite(x) and math.isfinite(y) else None


# ---------------------------------------------------------------- 结构校验

def validate(scene):
    """返回 (errors, warnings)。errors 为结构性问题，存在时不做几何计算。"""
    errors, warnings = [], []
    if not isinstance(scene, dict):
        return ["场景文件顶层必须是 JSON 对象。"], warnings
    if scene.get("schema_version") != 1 or isinstance(scene.get("schema_version"), bool):
        errors.append("schema_version 必须为 1。")
    if not isinstance(scene.get("scene_id"), str) or not scene["scene_id"].strip():
        errors.append("缺少 scene_id（场次编号，如 S03）。")
    room = scene.get("room")
    width = depth = None
    if not isinstance(room, dict) or not is_num(room.get("width")) or not is_num(room.get("depth")) \
            or room["width"] <= 0 or room["depth"] <= 0:
        errors.append("room.width / room.depth 必须是正数（单位米）。")
    else:
        width, depth = room["width"], room["depth"]
        feats = room.get("features", [])
        if not isinstance(feats, list):
            errors.append("room.features 必须是列表。")
        else:
            for i, f in enumerate(feats):
                if not isinstance(f, dict) or not all(is_num(f.get(k)) for k in ("x", "y", "w", "d")):
                    errors.append(f"room.features 第 {i + 1} 项的 x/y/w/d 必须是数字。")
                elif not isinstance(f.get("name", ""), str):
                    errors.append(f"room.features 第 {i + 1} 项的 name 必须是文字。")

    chars = {}
    clist = scene.get("characters")
    if not isinstance(clist, list) or not clist:
        errors.append("characters 必须是非空列表。")
        clist = []
    for c in clist:
        if not isinstance(c, dict):
            errors.append("characters 中每项必须是对象。")
            continue
        cid = c.get("id")
        if not isinstance(cid, str) or not CHAR_ID_RE.fullmatch(cid):
            errors.append(f"角色 id「{cid}」须以英文字母开头，只含字母、数字、_、-（也用作参考图 @id）。")
            continue
        if cid in chars:
            errors.append(f"角色 id 重复：{cid}。")
            continue
        chars[cid] = c
        if not isinstance(c.get("name"), str) or not c["name"].strip():
            errors.append(f"角色 {cid} 缺少中文名 name。")
        if not isinstance(c.get("color"), str) or not COLOR_RE.fullmatch(c["color"]):
            errors.append(f"角色 {cid} 的颜色「{c.get('color')}」必须是 #RRGGBB 格式。")
        for key in ("look", "pronoun"):
            if key in c and not isinstance(c[key], str):
                errors.append(f"角色 {cid} 的 {key} 必须是文字。")

    beats = {}
    blist = scene.get("beats")
    if not isinstance(blist, list) or not blist:
        errors.append("beats 必须是非空列表。")
        blist = []
    for b in blist:
        if not isinstance(b, dict):
            errors.append("beats 中每项必须是对象。")
            continue
        bid = b.get("id")
        if not isinstance(bid, str) or not ITEM_ID_RE.fullmatch(bid):
            errors.append(f"节拍 id「{bid}」只能含字母、数字、_、-（用于文件名）。")
            continue
        if bid in beats:
            errors.append(f"节拍 id 重复：{bid}。")
            continue
        beats[bid] = b
        pos = b.get("positions")
        placed = {}
        if not isinstance(pos, dict) or not pos:
            errors.append(f"{bid}：positions 必须是非空对象。")
            pos = {}
        for cid, p in pos.items():
            if cid not in chars:
                errors.append(f"{bid}：positions 引用了不存在的角色「{cid}」。")
            elif not isinstance(p, dict) or not is_num(p.get("x")) or not is_num(p.get("y")):
                errors.append(f"{bid}：{cid} 的坐标 x/y 必须是数字。")
            elif "pose" in p and not isinstance(p["pose"], str):
                errors.append(f"{bid}：{cid} 的 pose 必须是文字。")
            else:
                placed[cid] = (p["x"], p["y"])
        looks = b.get("looks", {})
        if not isinstance(looks, dict):
            errors.append(f"{bid}：looks 必须是对象。")
            looks = {}
        for cid, target in looks.items():
            if cid not in chars:
                errors.append(f"{bid}：looks 引用了不存在的角色「{cid}」。")
                continue
            if not isinstance(target, str) or not target.strip():
                errors.append(f"{bid}：{cid} 的视线目标必须是文字。")
                continue
            if target.startswith("point:") and parse_point(target) is None:
                errors.append(f"{bid}：{cid} 的视线目标「{target}」坐标格式应为 point:x,y。")
            elif target in chars and cid in placed and target not in placed:
                warnings.append(f"{bid}：{chars[cid].get('name', cid)} 看向的 {target} 在本节拍没有站位，视线方向无法计算。")
            elif target == cid:
                errors.append(f"{bid}：{cid} 不能看向自己。")
        facing = b.get("facing", {})
        if not isinstance(facing, dict):
            errors.append(f"{bid}：facing 必须是对象。")
        else:
            for cid, ang in facing.items():
                if cid not in chars:
                    errors.append(f"{bid}：facing 引用了不存在的角色「{cid}」。")
                elif not is_num(ang):
                    errors.append(f"{bid}：{cid} 的 facing 角度必须是数字。")
        speaking = b.get("speaking")
        if speaking is not None:
            sp = [speaking] if isinstance(speaking, str) else speaking
            if not isinstance(sp, list) or any(s not in chars for s in sp):
                errors.append(f"{bid}：speaking 引用了不存在的角色。")
        axis = b.get("axis")
        if axis is None:
            if len(placed) >= 2:
                errors.append(f"{bid}：有两人以上站位，必须给出 axis（本节拍视线轴的两个角色）。")
        elif (not isinstance(axis, list) or len(axis) != 2 or axis[0] == axis[1]
              or any(a not in chars for a in axis)):
            errors.append(f"{bid}：axis 必须是两个不同且存在的角色 id。")
        elif any(a not in placed for a in axis):
            errors.append(f"{bid}：axis 中的角色必须在本节拍有站位。")
        elif norm(sub(placed[axis[1]], placed[axis[0]])) < 1e-6:
            errors.append(f"{bid}：axis 两人坐标重合，无法确定轴线。")
        for key in ("summary", "props"):
            if key in b and not isinstance(b[key], str):
                errors.append(f"{bid}：{key} 必须是文字。")
        if width is not None:
            for cid, (x, y) in placed.items():
                if not (0 <= x <= width and 0 <= y <= depth):
                    warnings.append(f"{bid}：{chars[cid].get('name', cid)} 的位置 ({x}, {y}) 超出房间范围 "
                                    f"{width}×{depth} m，请确认坐标。")
        ids = list(placed)
        for i in range(len(ids)):
            for j in range(i + 1, len(ids)):
                gap = norm(sub(placed[ids[i]], placed[ids[j]]))
                if gap < MIN_GAP:
                    warnings.append(f"{bid}：{chars[ids[i]].get('name')} 与 {chars[ids[j]].get('name')} 相距 "
                                    f"{gap:.2f} m（<{MIN_GAP} m），几乎重叠，建议拉开或确认是拥抱/贴身动作。")

    slist = scene.get("shots")
    seen = set()
    if not isinstance(slist, list) or not slist:
        errors.append("shots 必须是非空列表。")
        slist = []
    for s in slist:
        if not isinstance(s, dict):
            errors.append("shots 中每项必须是对象。")
            continue
        sid = s.get("id")
        if not isinstance(sid, str) or not ITEM_ID_RE.fullmatch(sid):
            errors.append(f"镜号「{sid}」只能含字母、数字、_、-（用于文件名）。")
            continue
        if sid in seen:
            errors.append(f"镜号重复：{sid}。")
            continue
        seen.add(sid)
        bid = s.get("beat")
        if bid not in beats:
            errors.append(f"{sid}：引用了不存在的节拍「{bid}」。")
            continue
        placed = {k: v for k, v in (beats[bid].get("positions") or {}).items()
                  if isinstance(v, dict) and is_num(v.get("x")) and is_num(v.get("y"))}
        if not isinstance(s.get("type", ""), str) or not isinstance(s.get("move", ""), str):
            errors.append(f"{sid}：type / move 必须是文字。")
        cam = s.get("camera")
        if not isinstance(cam, dict) or not is_num(cam.get("x")) or not is_num(cam.get("y")):
            errors.append(f"{sid}：camera.x / camera.y 必须是数字。")
            continue
        fov = cam.get("fov", DEFAULT_FOV)
        if not is_num(fov) or not 10 <= fov <= 120:
            errors.append(f"{sid}：fov「{fov}」必须在 10–120 度之间。")
        aim = cam.get("aim")
        if is_num(aim):
            pass
        elif isinstance(aim, str) and aim.startswith("point:"):
            pt = parse_point(aim)
            if pt is None:
                errors.append(f"{sid}：aim「{aim}」坐标格式应为 point:x,y。")
            elif norm(sub(pt, (cam["x"], cam["y"]))) < 1e-6:
                errors.append(f"{sid}：aim 点与机位重合，无法确定拍摄方向。")
        elif isinstance(aim, str) and aim in chars:
            if aim not in placed:
                errors.append(f"{sid}：aim 的角色 {aim} 在节拍 {bid} 没有站位。")
            elif norm(sub(tuple(placed[aim][k] for k in ("x", "y")), (cam["x"], cam["y"]))) < 1e-6:
                errors.append(f"{sid}：机位与 {aim} 的位置重合。")
        else:
            errors.append(f"{sid}：aim「{aim}」必须是存在的角色 id、point:x,y 或角度数字。")
        if "duration" in s and (not is_num(s["duration"]) or s["duration"] <= 0):
            errors.append(f"{sid}：duration 必须是正数（秒）。")
        for field in ("opening", "end_state", "props"):
            if not isinstance(s.get(field, ""), str):
                errors.append(f"{sid}：{field} 必须为文字。")
        dialogue = s.get("dialogue", [])
        if not isinstance(dialogue, list):
            errors.append(f"{sid}：dialogue 必须是列表。")
        else:
            for line in dialogue:
                if (not isinstance(line, dict)
                    or any(not isinstance(line.get(f), str) or line[f] not in placed for f in ("who", "to"))
                    or not isinstance(line.get("text"), str) or not line["text"].strip()
                    or any(not isinstance(line.get(f, ""), str) for f in ("language", "tone", "reaction"))):
                    errors.append(f"{sid}：dialogue 应包含在场的 who、to 与非空原句 text，语种、语气和反应须为文字。")
        acting = s.get("acting")
        if acting is not None:
            if not isinstance(acting, dict) or acting.get("who") not in chars:
                errors.append(f"{sid}：acting.who 必须是存在的角色 id。")
            elif any(not isinstance(acting.get(k, ""), str) for k in ("want", "obstacle", "tactic", "watch")):
                errors.append(f"{sid}：acting 的 want/obstacle/tactic/watch 必须是文字。")
        refs = s.get("references", [])
        if not isinstance(refs, list):
            errors.append(f"{sid}：references 必须是列表。")
        else:
            rids = set()
            for r in refs:
                if (not isinstance(r, dict) or not isinstance(r.get("id"), str) or not CHAR_ID_RE.fullmatch(r["id"])
                        or not isinstance(r.get("role"), str) or not r["role"].strip()):
                    errors.append(f"{sid}：每个参考图须有字母开头的 id 与非空职责 role。")
                elif r["id"] in rids:
                    errors.append(f"{sid}：参考图 id 重复：{r['id']}。")
                else:
                    rids.add(r["id"])
        ca = s.get("cross_axis")
        if ca is not None and (not isinstance(ca, dict) or not isinstance(ca.get("reason", ""), str)):
            errors.append(f"{sid}：cross_axis 必须是含 reason 文字的对象。")
    for key in ("title", "style"):
        if key in scene and not isinstance(scene[key], str):
            errors.append(f"{key} 必须是文字。")
    return errors, warnings


# ---------------------------------------------------------------- 几何分析

def is_reaction(shot):
    return "反应" in (shot.get("type") or "")


def is_insert(shot):
    t = shot.get("type") or ""
    return "插入" in t or "空镜" in t


def explained(shot):
    ca = shot.get("cross_axis")
    return isinstance(ca, dict) and bool(str(ca.get("reason", "")).strip())


def positions_of(beat):
    return {cid: (p["x"], p["y"]) for cid, p in beat["positions"].items()}


def look_target(beat, cid, chars):
    """(kind, value)：char/point/camera/text/None。"""
    target = (beat.get("looks") or {}).get(cid)
    if target is None:
        return None, None
    if target in chars:
        return "char", target
    if target.startswith("point:"):
        return "point", parse_point(target)
    if target.strip().lower() == "camera":
        return "camera", None
    return "text", target.strip()


def look_vector(beat, cid, chars):
    pos = positions_of(beat)
    kind, value = look_target(beat, cid, chars)
    if cid not in pos:
        return None
    if kind == "char" and value in pos:
        return unit(sub(pos[value], pos[cid]))
    if kind == "point":
        return unit(sub(value, pos[cid]))
    return None


def facing_vector(beat, cid, chars):
    ang = (beat.get("facing") or {}).get(cid)
    if is_num(ang):
        rad = math.radians(ang)
        return (math.cos(rad), math.sin(rad))
    return look_vector(beat, cid, chars)


def camera_dir(shot, beat):
    cam = shot["camera"]
    c = (cam["x"], cam["y"])
    aim = cam.get("aim")
    if is_num(aim):
        rad = math.radians(aim)
        return (math.cos(rad), math.sin(rad))
    if aim.startswith("point:"):
        return unit(sub(parse_point(aim), c))
    return unit(sub(positions_of(beat)[aim], c))


def side_word(v, r, eps=0.05):
    lr = dot(v, r)
    return ("画右" if lr > 0 else "画左") if abs(lr) > eps else ""


def describe_dir(v, d, r):
    """把世界方向 v 换算成画面方向描述，返回 (描述, 左右符号)。"""
    sw = side_word(v, r)
    lr = dot(v, r)
    if dot(v, (-d[0], -d[1])) > COS50:
        return ("近乎朝向镜头" + (f"（偏{sw}）" if sw else "")), sign(lr, 0.05)
    if dot(v, d) > COS50:
        return ("背向镜头" + (f"（偏{sw}）" if sw else "")), sign(lr, 0.05)
    return ("看向" + (sw or "正前方")), sign(lr, 0.05)


def describe_facing(f, d, r):
    if f is None:
        return ""
    if dot(f, (-d[0], -d[1])) > COS50:
        return "面向镜头"
    if dot(f, d) > COS50:
        return "背对镜头"
    return "身体朝向" + ("画右" if dot(f, r) > 0 else "画左")


def free_look_text(text):
    return FREE_LOOKS.get(text.lower(), FREE_LOOKS.get(text, f"看着{text}"))


def shot_geometry(shot, beat, chars):
    cam = shot["camera"]
    c = (cam["x"], cam["y"])
    fov = cam.get("fov", DEFAULT_FOV)
    half = math.radians(fov) / 2
    d = camera_dir(shot, beat)
    r = (d[1], -d[0])
    entries, looks = [], {}
    pos = positions_of(beat)
    for cid, p in pos.items():
        rel = sub(p, c)
        depth, lateral = dot(rel, d), dot(rel, r)
        a = math.atan2(lateral, depth)
        lv = look_vector(beat, cid, chars)
        kind, value = look_target(beat, cid, chars)
        if lv is not None:
            desc, lr = describe_dir(lv, d, r)
        elif kind == "camera":
            desc, lr = "直视镜头", 0
        elif kind == "text":
            desc, lr = free_look_text(value), 0
        else:
            desc, lr = "", 0
        looks[cid] = {"kind": kind, "target": value, "desc": desc, "lr": lr}
        if depth > 0 and abs(a) <= half + 1e-9:
            sx = math.tan(a) / math.tan(half)
            col = "画左" if sx < -1 / 3 else ("画右" if sx > 1 / 3 else "画中")
            entries.append({"id": cid, "name": chars[cid]["name"], "screen": col, "sx": round(sx, 3),
                            "depth": round(depth, 3), "pose": beat["positions"][cid].get("pose", ""),
                            "facing": describe_facing(facing_vector(beat, cid, chars), d, r),
                            "look": desc})
    if entries:
        ds = [e["depth"] for e in entries]
        lo, hi = min(ds), max(ds)
        for e in entries:
            if len(entries) == 1:
                e["layer"] = "主体"
            elif hi - lo < SAME_PLANE:
                e["layer"] = "同一景深"
            else:
                t = (e["depth"] - lo) / (hi - lo)
                e["layer"] = "前景" if t < 1 / 3 else ("后景" if t > 2 / 3 else "中景")
    entries.sort(key=lambda e: e["sx"])
    return {"c": c, "d": d, "r": r, "fov": fov, "in_frame": entries, "looks": looks}


def analyze(scene):
    errors, warnings = validate(scene)
    result = {"scene_id": scene.get("scene_id") if isinstance(scene, dict) else None,
              "beats": [], "shots": [], "errors": errors, "warnings": list(warnings), "notes": []}
    if errors:
        return result, None
    chars = {c["id"]: c for c in scene["characters"]}
    beats = {b["id"]: b for b in scene["beats"]}
    name = lambda cid: chars[cid]["name"]
    warns, notes = result["warnings"], result["notes"]
    geo, issues = {}, {}

    def add(level, sid, msg):
        issues.setdefault(sid, []).append({"level": level, "message": msg})
        (warns if level == "warning" else notes).append(f"{sid}：{msg}")

    shots_by_beat = {}
    for s in scene["shots"]:
        geo[s["id"]] = shot_geometry(s, beats[s["beat"]], chars)
        shots_by_beat.setdefault(s["beat"], []).append(s)
        issues.setdefault(s["id"], [])

    axis_side = {}
    prev = None
    for b in scene["beats"]:
        bid = b["id"]
        pos = positions_of(b)
        shots = shots_by_beat.get(bid, [])
        info = {"id": bid, "summary": b.get("summary", ""), "axis": b.get("axis"), "axis_status": None,
                "reference_side": None, "reference_shot": None}
        if not b.get("axis"):
            info["axis_status"] = "none"
            for s in shots:
                axis_side[s["id"]] = ("no_axis", 0, None)
            result["beats"].append(info)
            prev = None
            continue
        A, B = b["axis"]
        vec = sub(pos[B], pos[A])
        pair_txt = f"{name(A)}—{name(B)}"
        ref, inherited = None, False
        if prev and prev["ref"] is not None and set(prev["pair"]) == {A, B}:
            same_order = prev["pair"] == (A, B)
            pvec = prev["vec"] if same_order else (-prev["vec"][0], -prev["vec"][1])
            if dot(unit(pvec), unit(vec)) > 0:
                ref = prev["ref"] if same_order else -prev["ref"]
                inherited = True
                info["axis_status"] = "inherited"
                notes.append(f"{bid}：沿用 {prev['id']} 的轴线 {pair_txt} 与参考侧。")
            else:
                info["axis_status"] = "rebuilt"
                notes.append(f"{bid}：轴线在 {bid} 重建——人物走位使 {pair_txt} 的左右关系翻转，"
                             f"之后的镜头以本节拍第一个常规机位为准，建议用一个运动镜头或中性机位过渡。")
        elif prev:
            info["axis_status"] = "rebuilt"
            old = "—".join(name(x) for x in prev["pair"])
            notes.append(f"{bid}：轴线在 {bid} 重建——视线轴由 {old} 变为 {pair_txt}，"
                         f"建议用一个能同时看到新旧关系的镜头（如全景或跟拍）交代换轴。")
        else:
            info["axis_status"] = "established"
            notes.append(f"{bid}：建立轴线 {pair_txt}。")

        def measure(s):
            g = geo[s["id"]]
            rel = sub(g["c"], pos[A])
            dist = abs(cross(vec, rel)) / norm(vec)
            return sign(cross(vec, rel)), dist

        if not inherited:
            candidates = [s for s in shots if not is_insert(s) and measure(s)[1] >= ON_AXIS_DIST]
            pick = next((s for s in candidates if not explained(s)), candidates[0] if candidates else None)
            if pick is not None:
                ref = measure(pick)[0]
                info["reference_shot"] = pick["id"]
        info["reference_side"] = None if ref is None else ("+" if ref > 0 else "-")
        ref_shot = info["reference_shot"] or (prev["ref_shot"] if inherited else None)
        info["reference_shot"] = ref_shot
        for s in shots:
            side, dist = measure(s)
            sid = s["id"]
            if is_insert(s):
                status = "not_checked"
            elif dist < ON_AXIS_DIST:
                status = "on_axis"
                add("note", sid, f"机位在轴线 {pair_txt} 上（距轴线 {dist:.2f} m），属中性机位，可用于过渡或换轴。")
            elif ref is None or side == ref:
                status = "ok"
            elif explained(s):
                status = "crossed_explained"
                add("note", sid, f"已说明越轴：{s['cross_axis']['reason'].strip()}。")
            else:
                status = "crossed"
                where = f"移到与 {ref_shot} 相同的一侧" if ref_shot else "移回参考侧"
                add("warning", sid, f"越轴——机位跑到轴线 {pair_txt} 的另一侧，剪接后两人在画面中左右互换、"
                                    f"视线方向反转。建议：把机位{where}；若是刻意越轴，在 cross_axis.reason 写明原因。")
            axis_side[sid] = (status, side, round(dist, 3))
        result["beats"].append(info)
        prev = {"id": bid, "pair": (A, B), "vec": vec, "ref": ref, "ref_shot": ref_shot}

    # 每节拍：视线匹配、左右连续
    for b in scene["beats"]:
        bid = b["id"]
        shots = shots_by_beat.get(bid, [])
        crossed_ok = lambda s: axis_side[s["id"]][0] == "crossed_explained"

        def single(s, cid):
            ids = [e["id"] for e in geo[s["id"]]["in_frame"]]
            if ids == [cid]:
                return True
            aim = s["camera"].get("aim")
            return aim == cid and any(w in (s.get("type") or "") for w in SINGLE_WORDS)

        looks = b.get("looks") or {}
        cids = list(positions_of(b))
        for i in range(len(cids)):
            for j in range(i + 1, len(cids)):
                A, B = cids[i], cids[j]
                if looks.get(A) != B or looks.get(B) != A:
                    continue
                for sa in shots:
                    if is_insert(sa) or not single(sa, A):
                        continue
                    for sb in shots:
                        if sb is sa or is_insert(sb) or not single(sb, B):
                            continue
                        la = geo[sa["id"]]["looks"][A]["lr"]
                        lb = geo[sb["id"]]["looks"][B]["lr"]
                        if la and lb and la == lb:
                            word = "画右" if la > 0 else "画左"
                            key = f"{sa['id']}/{sb['id']}"
                            if crossed_ok(sa) or crossed_ok(sb):
                                add("note", key, f"{name(A)}与{name(B)}的视线都朝{word}，属于已说明越轴的预期结果。")
                            else:
                                add("warning", key, f"视线不匹配——{name(A)}在 {sa['id']} 里看向{word}，"
                                                    f"{name(B)}在 {sb['id']} 里也看向{word}，剪在一起像两人看着同一方向。"
                                                    f"建议：两个机位放在轴线同一侧，让两人视线方向相反。")
        axis = b.get("axis")
        if axis:
            A, B = axis
            last = None
            for s in shots:
                fr = {e["id"]: e["sx"] for e in geo[s["id"]]["in_frame"]}
                if A in fr and B in fr:
                    order = sign(fr[A] - fr[B])
                    if last is not None and order and last[1] and order != last[1]:
                        msg = (f"左右互换——{name(A)}在 {last[0]['id']} 中位于{name(B)}"
                               f"{'左' if last[1] < 0 else '右'}侧，在 {s['id']} 中变到"
                               f"{'左' if order < 0 else '右'}侧。")
                        if crossed_ok(s) or crossed_ok(last[0]):
                            add("note", s["id"], msg + "已说明越轴，属于预期。")
                        else:
                            add("warning", s["id"], msg + f"建议：把 {s['id']} 机位移到与 {last[0]['id']} 相同的一侧。")
                    last = (s, order or (last[1] if last else 0))

    # 每镜：遮挡、直视镜头、说话人、空画面
    for s in scene["shots"]:
        sid, b = s["id"], beats[s["beat"]]
        g = geo[sid]
        fr = g["in_frame"]
        for i in range(len(fr)):
            for j in range(i + 1, len(fr)):
                e1, e2 = fr[i], fr[j]
                if abs(e1["sx"] - e2["sx"]) < OCCLUDE_SX and abs(e1["depth"] - e2["depth"]) > OCCLUDE_DEPTH:
                    near, far = (e1, e2) if e1["depth"] < e2["depth"] else (e2, e1)
                    add("warning", sid, f"可能遮挡：近者挡住远者——{near['name']}几乎挡在{far['name']}正前方。"
                                        f"建议：横向移动机位，或让其中一人错开站位。")
        for e in fr:
            if g["looks"][e["id"]]["kind"] == "camera":
                add("warning", sid, f"{e['name']}直视镜头——剧情片一般避免演员直视镜头，除非是刻意的独白或打破第四面墙。")
        if not fr and not is_insert(s):
            add("note", sid, "画面内没有任何角色；若是空镜或插入镜头，请在 type 里写‘插入’或‘空镜’。")
        sp = b.get("speaking")
        speakers = [sp] if isinstance(sp, str) else (sp or [])
        if speakers and not is_reaction(s) and not is_insert(s):
            ids = {e["id"] for e in fr}
            for spk in speakers:
                if spk not in ids:
                    add("note", sid, f"说话人{name(spk)}不在画内，若为反应镜头请在 type 里写‘反应’。")

    for s in scene["shots"]:
        sid = s["id"]
        g = geo[sid]
        status, side, dist = axis_side[sid]
        result["shots"].append({
            "id": sid, "beat": s["beat"], "type": s.get("type", ""), "duration": s.get("duration"),
            "camera": {"x": g["c"][0], "y": g["c"][1], "fov": g["fov"],
                       "direction_deg": round(math.degrees(math.atan2(g["d"][1], g["d"][0])), 1)},
            "axis_side": status, "axis_side_label": AXIS_LABELS[status], "axis_distance": dist,
            "in_frame": [{k: e[k] for k in ("id", "name", "screen", "layer", "sx", "depth", "pose", "facing", "look")}
                         for e in g["in_frame"]],
            "out_of_frame": [name(c) for c in positions_of(beats[s["beat"]]) if c not in {e["id"] for e in g["in_frame"]}],
            "issues": issues.get(sid, []),
        })
    # 视线不匹配以“SHa/SHb”记录，也挂到两个镜头上
    for key, lst in issues.items():
        if "/" in key:
            for part in key.split("/"):
                for row in result["shots"]:
                    if row["id"] == part:
                        row["issues"].extend({"level": x["level"], "message": f"（与 {key}）" + x["message"]} for x in lst)
    return result, geo


# ---------------------------------------------------------------- 提示词

def build_prompt(scene, shot, row, geo):
    chars = {c["id"]: c for c in scene["characters"]}
    beat = next(b for b in scene["beats"] if b["id"] == shot["beat"])
    lines = [f"@{r['id']}：{r['role'].strip()}，只参考外观" for r in shot.get("references", [])]
    parts = []
    stype = (shot.get("type") or "").strip() or "镜头"
    move = (shot.get("move") or "").strip()
    if move:
        parts.append(f"{stype}，{move if move.startswith('镜头') else '镜头' + move}。")
    else:
        parts.append(f"{stype}，固定机位。")
    fr = row["in_frame"]
    in_ids = {e["id"] for e in fr}
    if fr:
        pos_words = {"画左": "画面左侧", "画中": "画面中间", "画右": "画面右侧"}
        layer_words = {"前景": "前景", "中景": "中景", "后景": "稍远的后景"}
        multi = len(fr) > 1
        segs = []
        for e in fr:
            c = chars[e["id"]]
            look = f"（{c['look'].strip()}）" if (c.get("look") or "").strip() else ""
            layer = layer_words.get(e["layer"], "") if multi else ""
            seg = f"{pos_words[e['screen']]}{layer}是{c['name']}{look}"
            pose = (e.get("pose") or "").strip()
            if pose:
                seg += "，" + POSES.get(pose, pose)
            if e["facing"]:
                seg += "，" + e["facing"]
            segs.append(seg)
        parts.append("；".join(segs) + "。")
    else:
        parts.append("画面中没有人物。")
    g = geo[shot["id"]]
    look_segs = []
    for e in fr:
        lk = g["looks"][e["id"]]
        nm = e["name"]
        if lk["kind"] == "char":
            tn = chars[lk["target"]]["name"]
            desc = lk["desc"]
            if lk["target"] in in_ids:
                look_segs.append(f"{nm}看着{tn}")
            elif desc.startswith("近乎朝向镜头"):
                look_segs.append(f"{nm}看着画外的{tn}，视线贴近镜头一侧但不直视镜头")
            elif desc.startswith("背向镜头"):
                look_segs.append(f"{nm}背对镜头看着画外的{tn}")
            else:
                look_segs.append(f"{nm}望向{desc[2:]}，看着画外的{tn}" if desc.startswith("看向画")
                                 else f"{nm}看着画外的{tn}")
        elif lk["kind"] == "point":
            look_segs.append(f"{nm}{lk['desc']}" if lk["desc"].startswith("看向") else f"{nm}视线{lk['desc']}")
        elif lk["kind"] in ("camera", "text"):
            look_segs.append(f"{nm}{lk['desc']}")
    if look_segs:
        parts.append("；".join(look_segs) + "。")
    opening = shot.get("opening", "").strip()
    if opening:
        landing = parts[1:]
        parts = [parts[0], opening.rstrip("。") + "。"]
    acting = shot.get("acting")
    if acting:
        who = chars[acting["who"]]
        pron = (who.get("pronoun") or "").strip() or who["name"]
        want, obstacle = (acting.get("want") or "").strip(), (acting.get("obstacle") or "").strip()
        tactic, watch = (acting.get("tactic") or "").strip(), (acting.get("watch") or "").strip()
        first = ""
        if want:
            first = who["name"] + ("" if want.startswith(("想", "要")) else "想") + want
        if obstacle:
            first = f"{first}，{obstacle}" if first else obstacle
        second = "，".join(x for x in (tactic, watch) if x)
        if second:
            second = pron + second
        sent = "；".join(x for x in (first, second) if x)
        if sent:
            parts.append(sent + "。")
    if opening:
        parts.append("镜头停稳时，" + "".join(landing))
    for line in shot.get("dialogue", []):
        language, tone = line.get("language", "").strip(), line.get("tone", "").strip()
        voice = ("用" + language if language else "") + tone
        parts.append(f"{chars[line['who']]['name']}对{chars[line['to']]['name']}{voice}说：“{line['text']}”")
        if line.get("reaction", "").strip():
            parts.append(line["reaction"].strip().rstrip("。") + "。")
    if shot.get("end_state", "").strip():
        parts.append(shot["end_state"].strip().rstrip("。") + "。")
    props = (shot.get("props", beat.get("props")) or "").strip()
    if props:
        parts.append(f"场景中有{props}。")
    style = (scene.get("style") or "").strip()
    if style:
        parts.append(style.rstrip("。") + "。")
    body = "".join(parts)
    return ("\n".join(lines) + "\n" + body) if lines else body


# ---------------------------------------------------------------- 绘图（SVG 与可选 PNG 共用图元）

class Canvas:
    def __init__(self, scene, beat, shots, geo, statuses):
        room = scene["room"]
        self.W, self.D = room["width"], room["depth"]
        xs = [0, self.W] + [geo[s["id"]]["c"][0] for s in shots]
        ys = [0, self.D] + [geo[s["id"]]["c"][1] for s in shots]
        self.xmin, self.xmax = min(xs) - 0.7, max(xs) + 0.7
        self.ymin, self.ymax = min(ys) - 0.7, max(ys) + 0.7
        self.S, self.left, self.top = 100.0, 30.0, 80.0
        self.width = max(int(self.left * 2 + (self.xmax - self.xmin) * self.S), 800)
        self.map_h = (self.ymax - self.ymin) * self.S
        self.height = int(self.top + self.map_h + 150)
        self.ops = []

    def p(self, x, y):
        return (round(self.left + (x - self.xmin) * self.S, 1), round(self.top + (self.ymax - y) * self.S, 1))

    def rect(self, x, y, w, h, fill, stroke="none", sw=1.0, opacity=1.0):
        self.ops.append(("rect", x, y, w, h, fill, stroke, sw, opacity))

    def line(self, a, b, stroke, sw=2.0, dash=None):
        self.ops.append(("line", a, b, stroke, sw, dash))

    def poly(self, pts, fill, stroke="none", sw=1.0, opacity=1.0):
        self.ops.append(("poly", pts, fill, stroke, sw, opacity))

    def circle(self, c, r, fill, stroke="none", sw=1.0):
        self.ops.append(("circle", c, r, fill, stroke, sw))

    def text(self, xy, s, size=12, fill="#222222", anchor="middle", bold=False):
        self.ops.append(("text", xy, s, size, fill, anchor, bold))

    def arrow(self, a, b, color, sw=2.0, dash=None, head=9.0):
        v = unit(sub(b, a))
        if v is None:
            return
        self.line(a, (b[0] - v[0] * head * 0.8, b[1] - v[1] * head * 0.8), color, sw, dash)
        n = (-v[1], v[0])
        base = (b[0] - v[0] * head, b[1] - v[1] * head)
        self.poly([b, (base[0] + n[0] * head * 0.5, base[1] + n[1] * head * 0.5),
                   (base[0] - n[0] * head * 0.5, base[1] - n[1] * head * 0.5)], color)

    # SVG ----------------------------------------------------------------
    def svg(self):
        out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.width}" height="{self.height}" '
               f'viewBox="0 0 {self.width} {self.height}" font-family="{FONT}">',
               f'<rect x="0" y="0" width="{self.width}" height="{self.height}" fill="#FFFFFF"/>']
        for op in self.ops:
            kind = op[0]
            if kind == "rect":
                _, x, y, w, h, fill, stroke, sw, op_ = op
                out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}" stroke="{stroke}" '
                           f'stroke-width="{sw}" fill-opacity="{op_}"/>')
            elif kind == "line":
                _, a, b, stroke, sw, dash = op
                d = f' stroke-dasharray="{dash[0]} {dash[1]}"' if dash else ""
                out.append(f'<line x1="{a[0]}" y1="{a[1]}" x2="{b[0]}" y2="{b[1]}" stroke="{stroke}" '
                           f'stroke-width="{sw}" stroke-linecap="round"{d}/>')
            elif kind == "poly":
                _, pts, fill, stroke, sw, op_ = op
                ps = " ".join(f"{round(x, 1)},{round(y, 1)}" for x, y in pts)
                out.append(f'<polygon points="{ps}" fill="{fill}" fill-opacity="{op_}" stroke="{stroke}" '
                           f'stroke-width="{sw}"/>')
            elif kind == "circle":
                _, c, r, fill, stroke, sw = op
                out.append(f'<circle cx="{c[0]}" cy="{c[1]}" r="{r}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>')
            elif kind == "text":
                _, xy, s, size, fill, anchor, bold = op
                w = ' font-weight="bold"' if bold else ""
                out.append(f'<text x="{xy[0]}" y="{xy[1]}" font-size="{size}" fill="{fill}" text-anchor="{anchor}" '
                           f'dominant-baseline="middle"{w}>{escape(s)}</text>')
        out.append("</svg>")
        return "\n".join(out) + "\n"

    # PNG（Pillow 可选） --------------------------------------------------
    def png(self, path):
        try:
            from PIL import Image, ImageDraw, ImageFont
        except ImportError:
            return "skipped_no_pillow", None
        font_note = None
        candidates = ["/System/Library/Fonts/PingFang.ttc", "/System/Library/Fonts/STHeiti Medium.ttc",
                      "/System/Library/Fonts/STHeiti Light.ttc", "/System/Library/Fonts/Hiragino Sans GB.ttc",
                      "C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/msyh.ttf",
                      "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
                      "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc",
                      "/usr/share/fonts/google-noto-cjk/NotoSansCJK-Regular.ttc"]
        font_path = next((c for c in candidates if Path(c).is_file()), None)
        cache = {}

        def font(size, bold=False):
            key = (size, bold)
            if key not in cache:
                try:
                    cache[key] = ImageFont.truetype(font_path, int(size)) if font_path else ImageFont.load_default()
                except OSError:
                    cache[key] = ImageFont.load_default()
            return cache[key]

        if not font_path:
            font_note = "未找到中文字体，PNG 中的中文可能无法显示，请以 SVG 为准。"

        def rgba(color, alpha=1.0):
            if color in (None, "none"):
                return None
            c = color.lstrip("#")
            return (int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16), int(round(alpha * 255)))

        img = Image.new("RGBA", (self.width, self.height), (255, 255, 255, 255))
        for op in self.ops:
            layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
            dr = ImageDraw.Draw(layer)
            kind = op[0]
            if kind == "rect":
                _, x, y, w, h, fill, stroke, sw, op_ = op
                dr.rectangle([x, y, x + w, y + h], fill=rgba(fill, op_), outline=rgba(stroke),
                             width=max(1, int(round(sw))) if stroke != "none" else 0)
            elif kind == "line":
                _, a, b, stroke, sw, dash = op
                width = max(1, int(round(sw)))
                if dash:
                    total = norm(sub(b, a))
                    v = unit(sub(b, a))
                    t = 0.0
                    while v and t < total:
                        e = min(t + dash[0], total)
                        dr.line([(a[0] + v[0] * t, a[1] + v[1] * t), (a[0] + v[0] * e, a[1] + v[1] * e)],
                                fill=rgba(stroke), width=width)
                        t = e + dash[1]
                else:
                    dr.line([a, b], fill=rgba(stroke), width=width)
            elif kind == "poly":
                _, pts, fill, stroke, sw, op_ = op
                dr.polygon([tuple(p) for p in pts], fill=rgba(fill, op_), outline=rgba(stroke))
            elif kind == "circle":
                _, c, r, fill, stroke, sw = op
                dr.ellipse([c[0] - r, c[1] - r, c[0] + r, c[1] + r], fill=rgba(fill), outline=rgba(stroke),
                           width=max(1, int(round(sw))) if stroke != "none" else 0)
            elif kind == "text":
                _, xy, s, size, fill, anchor, bold = op
                f = font(size, bold)
                try:
                    box = dr.textbbox((0, 0), s, font=f)
                    tw, th = box[2] - box[0], box[3] - box[1]
                except AttributeError:
                    tw, th = dr.textsize(s, font=f)
                x = xy[0] - tw / 2 if anchor == "middle" else (xy[0] - tw if anchor == "end" else xy[0])
                dr.text((x, xy[1] - th / 2 - 1), s, font=f, fill=rgba(fill))
            img = Image.alpha_composite(img, layer)
        img.convert("RGB").save(path, "PNG")
        return "generated", font_note


def clip_line(a, v, w, h):
    lo, hi = -1e9, 1e9
    for p, dv, mx in ((a[0], v[0], w), (a[1], v[1], h)):
        if abs(dv) < 1e-12:
            if not 0 <= p <= mx:
                return None
            continue
        t1, t2 = (0 - p) / dv, (mx - p) / dv
        lo, hi = max(lo, min(t1, t2)), min(hi, max(t1, t2))
    if lo > hi:
        return None
    return (a[0] + v[0] * lo, a[1] + v[1] * lo), (a[0] + v[0] * hi, a[1] + v[1] * hi)


def draw_beat(scene, beat, shots, geo, statuses):
    cv = Canvas(scene, beat, shots, geo, statuses)
    chars = {c["id"]: c for c in scene["characters"]}
    pos = positions_of(beat)
    S = cv.S
    title = f"{scene['scene_id']}「{scene.get('title', '')}」 {beat['id']}：{beat.get('summary', '')}"
    cv.text((cv.width / 2, 28), title, 18, "#111111", bold=True)
    cv.text((cv.width / 2, 54), "俯视站位图（上方为远墙，单位米）", 12, "#666666")
    x0, y0 = cv.p(0, cv.D)
    cv.rect(x0, y0, cv.W * S, cv.D * S, "#FAF7F2", "#333333", 2.5)
    for f in scene["room"].get("features", []):
        fx, fy = cv.p(f["x"], f["y"] + f["d"])
        cv.rect(fx, fy, max(f["w"] * S, 2), max(f["d"] * S, 2), "#D5D5D5", "#9A9A9A", 1.0)
        mx, my = f["x"] + f["w"] / 2, f["y"] + f["d"] / 2
        if f["w"] < 0.35 and f["w"] <= f["d"]:  # 窄长的侧墙门：名字写在上端
            cv.text(cv.p(f["x"], f["y"] + f["d"] + 0.15), f.get("name", ""), 12, "#555555", "start")
        elif f["d"] < 0.35:  # 贴前后墙的门/窗：名字写在房间内侧
            cv.text(cv.p(mx, f["y"] - 0.17 if my > cv.D / 2 else f["y"] + f["d"] + 0.17), f.get("name", ""),
                    12, "#555555")
        else:
            cv.text(cv.p(mx, my), f.get("name", ""), 12, "#555555")
    # 轴线
    if beat.get("axis"):
        A, B = beat["axis"]
        v = sub(pos[B], pos[A])
        seg = clip_line(pos[A], v, cv.W, cv.D)
        if seg:
            cv.line(cv.p(*seg[0]), cv.p(*seg[1]), "#D62828", 2.0, (10, 6))
        mid = ((pos[A][0] + pos[B][0]) / 2, (pos[A][1] + pos[B][1]) / 2)
        n = unit((-v[1], v[0]))
        lp = cv.p(mid[0] + n[0] * 0.32, mid[1] + n[1] * 0.32)
        cv.text(lp, f"轴线 {chars[A]['name']}—{chars[B]['name']}", 13, "#D62828", bold=True)
    # 机位
    taken = [cv.p(*geo[s["id"]]["c"]) for s in shots] + [cv.p(*p) for p in pos.values()]
    for s in shots:
        g = geo[s["id"]]
        color = CAM_COLORS[statuses[s["id"]]]
        c, d, half = g["c"], g["d"], math.radians(g["fov"]) / 2
        base = math.atan2(d[1], d[0])
        R = 1.5
        pts = [cv.p(*c)] + [cv.p(c[0] + R * math.cos(base - half + 2 * half * k / 16),
                                  c[1] + R * math.sin(base - half + 2 * half * k / 16)) for k in range(17)]
        cv.poly(pts, color, "none", 1.0, 0.16)
        r = (d[1], -d[0])
        tip = (c[0] + d[0] * 0.22, c[1] + d[1] * 0.22)
        b1 = (c[0] - d[0] * 0.1 + r[0] * 0.12, c[1] - d[1] * 0.1 + r[1] * 0.12)
        b2 = (c[0] - d[0] * 0.1 - r[0] * 0.12, c[1] - d[1] * 0.1 - r[1] * 0.12)
        cv.poly([cv.p(*tip), cv.p(*b1), cv.p(*b2)], color, "#222222", 1.0, 1.0)
        options = [(-d[0] * 0.38, -d[1] * 0.38), (r[0] * 0.42, r[1] * 0.42), (-r[0] * 0.42, -r[1] * 0.42),
                   (-d[0] * 0.38 + r[0] * 0.4, -d[1] * 0.38 + r[1] * 0.4),
                   (-d[0] * 0.38 - r[0] * 0.4, -d[1] * 0.38 - r[1] * 0.4), (-d[0] * 0.7, -d[1] * 0.7)]
        cpx = cv.p(*c)

        def clash(q):
            return any(abs(q[0] - t[0]) < 34 and abs(q[1] - t[1]) < 18 for t in taken if t != cpx)
        spot = next((cv.p(c[0] + o[0], c[1] + o[1]) for o in options
                     if not clash(cv.p(c[0] + o[0], c[1] + o[1]))), cv.p(c[0] + options[0][0], c[1] + options[0][1]))
        taken.append(spot)
        cv.text(spot, s["id"], 12, color, bold=True)
    # 视线、朝向、角色
    rad = 0.22
    speaking = beat.get("speaking")
    speakers = [speaking] if isinstance(speaking, str) else (speaking or [])
    for cid, p in pos.items():
        color = chars[cid]["color"]
        kind, value = look_target(beat, cid, chars)
        lv = look_vector(beat, cid, chars)
        if lv is not None:
            if kind == "char":
                end = (pos[value][0] - lv[0] * (rad + 0.06), pos[value][1] - lv[1] * (rad + 0.06))
            else:
                end = value
            start = (p[0] + lv[0] * (rad + 0.04), p[1] + lv[1] * (rad + 0.04))
            cv.arrow(cv.p(*start), cv.p(*end), color, 2.0, (7, 5))
        f = facing_vector(beat, cid, chars)
        if f is not None:
            cv.arrow(cv.p(p[0] + f[0] * rad, p[1] + f[1] * rad), cv.p(p[0] + f[0] * 0.55, p[1] + f[1] * 0.55),
                     "#333333", 3.0, None, 10.0)
    for cid, p in pos.items():
        c = chars[cid]
        if cid in speakers:
            cv.circle(cv.p(*p), (rad + 0.07) * S, "none", "#111111", 3.0)
        cv.circle(cv.p(*p), rad * S, c["color"], "#FFFFFF", 2.0)
        cv.text(cv.p(*p), c["name"], 13 if len(c["name"]) <= 3 else 11, "#FFFFFF", bold=True)
        sub_lines = []
        pose = beat["positions"][cid].get("pose", "")
        if pose:
            sub_lines.append(pose)
        kind, value = look_target(beat, cid, chars)
        if kind == "camera":
            sub_lines.append("视线：直视镜头")
        elif kind == "text":
            sub_lines.append("视线：" + free_look_text(value))
        for k, t in enumerate(sub_lines):
            x, y = cv.p(p[0], p[1] - rad - 0.14 - 0.17 * k)
            cv.text((x, y), t, 11, "#444444")
    # 比例尺
    sx, sy = cv.p(0, 0)
    sy += 22
    cv.line((sx, sy), (sx + S, sy), "#333333", 2.0)
    cv.text((sx + S / 2, sy + 12), "1 米", 11, "#333333")
    # 图例
    ly = cv.top + cv.map_h + 40
    x = 30.0
    cv.text((x, ly), "图例：", 12, "#111111", "start", True)
    x += 46
    cv.circle((x + 8, ly), 8, "#888888", "#111111", 3.0)
    cv.text((x + 22, ly), "角色（黑圈=说话人）", 11, "#333333", "start")
    x += 150
    cv.arrow((x, ly), (x + 30, ly), "#555555", 3.0, None, 9.0)
    cv.text((x + 36, ly), "身体朝向", 11, "#333333", "start")
    x += 100
    cv.arrow((x, ly), (x + 30, ly), "#555555", 2.0, (7, 5))
    cv.text((x + 36, ly), "视线", 11, "#333333", "start")
    x += 76
    cv.line((x, ly), (x + 30, ly), "#D62828", 2.0, (10, 6))
    cv.text((x + 36, ly), "180° 轴线", 11, "#333333", "start")
    ly2 = ly + 28
    x = 76.0
    for key, label in (("ok", "合规机位"), ("crossed", "越轴未说明"), ("crossed_explained", "已说明越轴"),
                       ("on_axis", "轴上中性机位"), ("not_checked", "插入镜头/未检查")):
        cv.poly([(x, ly2 - 7), (x, ly2 + 7), (x + 14, ly2)], CAM_COLORS[key], "#222222", 1.0, 1.0)
        cv.text((x + 20, ly2), label, 11, "#333333", "start")
        x += 34 + 12 * len(label)
    ly3 = ly2 + 28
    cv.text((30, ly3), "扇形为机位视野（FOV）；字母编号为镜号。本图只是规划，生成画面须人工逐镜核对。", 11, "#666666", "start")
    return cv


# ---------------------------------------------------------------- 输出

def shot_cells(row):
    fr = row["in_frame"]
    lr = " → ".join(f"{e['name']}({e['screen']})" for e in fr) or "（无人物）"
    layers = "；".join(f"{e['name']}:{e['layer']}" for e in fr) or "—"
    looks = "；".join(f"{e['name']}→{e['look']}" for e in fr if e["look"]) or "—"
    res = "；".join(("⚠" if x["level"] == "warning" else "ℹ") + x["message"] for x in row["issues"]) or "通过"
    return lr, layers, looks, res


def check_file(path):
    try:
        scene = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        return {"scene_id": None, "beats": [], "shots": [], "errors": [f"场景文件无法读取或不是合法 JSON：{exc}"],
                "warnings": [], "notes": []}, None, None
    result, geo = analyze(scene)
    return result, geo, scene


def render(scene_path, out_dir, png=False, force=False):
    result, geo, scene = check_file(scene_path)
    if result["errors"]:
        return {"status": "refused", "reason": "场景存在结构性错误，未生成任何文件。", "errors": result["errors"]}, 1
    out = Path(out_dir)
    if out.exists() and not out.is_dir():
        return {"status": "refused", "reason": f"输出路径 {out} 已存在且不是目录。"}, 1
    if out.exists() and any(out.iterdir()) and not force:
        return {"status": "refused", "reason": f"输出目录 {out} 已存在且非空；如确认覆盖请加 --force。"}, 1
    (out / "prompts").mkdir(parents=True, exist_ok=True)
    rows = {r["id"]: r for r in result["shots"]}
    statuses = {r["id"]: r["axis_side"] for r in result["shots"]}
    files, png_status, font_notes = [], "not_requested", set()
    prompts = {}
    for s in scene["shots"]:
        text = build_prompt(scene, s, rows[s["id"]], geo)
        prompts[s["id"]] = text
        target = out / "prompts" / f"{s['id']}.txt"
        target.write_text(text + "\n", encoding="utf-8")
        files.append(str(target))
    images = {}
    for b in scene["beats"]:
        shots = [s for s in scene["shots"] if s["beat"] == b["id"]]
        cv = draw_beat(scene, b, shots, geo, statuses)
        svg = out / f"blocking_{b['id']}.svg"
        svg.write_text(cv.svg(), encoding="utf-8")
        files.append(str(svg))
        images[b["id"]] = [svg.name]
        if png:
            status, note = cv.png(out / f"blocking_{b['id']}.png")
            png_status = status
            if status == "generated":
                files.append(str(out / f"blocking_{b['id']}.png"))
                images[b["id"]].append(f"blocking_{b['id']}.png")
            if note:
                font_notes.add(note)
    with (out / "shots.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(CSV_HEADER)
        for r in result["shots"]:
            lr, layers, looks, res = shot_cells(r)
            w.writerow([r["id"], r["beat"], r["type"], "" if r["duration"] is None else r["duration"], lr, layers,
                        looks, r["axis_side_label"], res])
    files.append(str(out / "shots.csv"))
    (out / "check.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    files.append(str(out / "check.json"))
    (out / "blocking_report.md").write_text(report(scene, result, images, prompts), encoding="utf-8")
    files.append(str(out / "blocking_report.md"))
    summary = {"status": "rendered", "out": str(out.resolve()), "files": [str(Path(f).resolve()) for f in files],
               "png": png_status, "errors": len(result["errors"]), "warnings": result["warnings"],
               "notes": result["notes"]}
    if font_notes:
        summary["png_note"] = "；".join(sorted(font_notes))
    return summary, 0


def md_cell(v):
    return str(v).replace("|", "\\|").replace("\n", " ")


def report(scene, result, images, prompts):
    chars = scene["characters"]
    room = scene["room"]
    L = [f"# {scene['scene_id']} {scene.get('title', '')} 站位与视线规划", "", f"> {DISCLAIMER}", "",
         "## 场次概况", "",
         f"- 房间：{room['width']} × {room['depth']} {room.get('unit', 'm')}（俯视，原点左下角，x 向右、y 向远墙）",
         "- 角色：" + "；".join(f"{c['name']}（{c['id']}，{c['color']}）" + (f"：{c['look']}" if c.get("look") else "")
                             for c in chars),
         f"- 节拍 {len(scene['beats'])} 个，镜头 {len(scene['shots'])} 个；"
         f"错误 {len(result['errors'])}，警告 {len(result['warnings'])}，提示 {len(result['notes'])}。"]
    if scene.get("style"):
        L.append(f"- 风格：{scene['style']}")
    L += ["", "## 节拍站位图", ""]
    names = {c["id"]: c["name"] for c in chars}
    status_words = {"established": "建立", "inherited": "沿用上一节拍", "rebuilt": "重建", "none": "未设"}
    for info, b in zip(result["beats"], scene["beats"]):
        axis = "—".join(names[a] for a in b["axis"]) if b.get("axis") else "无"
        L.append(f"### {b['id']}：{b.get('summary', '')}")
        L.append("")
        L.append(f"轴线：{axis}（{status_words.get(info['axis_status'], '')}）"
                 + (f"，参考机位 {info['reference_shot']}" if info.get("reference_shot") else ""))
        L.append("")
        for img in images.get(b["id"], []):
            L.append(f"![{b['id']} 站位图]({img})")
        L.append("")
    L += ["## 镜头表", "", "|" + "|".join(CSV_HEADER) + "|", "|" + "---|" * len(CSV_HEADER)]
    for r in result["shots"]:
        lr, layers, looks, res = shot_cells(r)
        L.append("|" + "|".join(md_cell(x) for x in (r["id"], r["beat"], r["type"],
                                                     "" if r["duration"] is None else r["duration"],
                                                     lr, layers, looks, r["axis_side_label"], res)) + "|")
    L += ["", "## 问题清单", ""]
    for title, key in (("错误（必须修改）", "errors"), ("警告（建议修改）", "warnings"), ("提示", "notes")):
        L.append(f"### {title}")
        L.append("")
        L += [f"- {m}" for m in result[key]] or ["- 无"]
        L.append("")
    L += ["## 每镜提示词草稿", "",
          "以下为可灵 4.5 提示词草稿；时长、画幅等由执行参数传入，不写进正文。", ""]
    for s in scene["shots"]:
        L += [f"### {s['id']}（{s.get('type', '')}）", "", "```text", prompts[s["id"]], "```", ""]
    return "\n".join(L)


def main(argv=None):
    p = argparse.ArgumentParser(description="多人对话戏站位、轴线与视线本地检查（零网络）。")
    sp = p.add_subparsers(dest="cmd", required=True)
    c = sp.add_parser("check", help="检查场景 JSON，打印结果，不写文件")
    c.add_argument("--scene", required=True)
    r = sp.add_parser("render", help="检查并输出站位图、镜头表、报告与提示词草稿")
    r.add_argument("--scene", required=True)
    r.add_argument("--out", required=True)
    r.add_argument("--png", action="store_true", help="Pillow 可用时同时输出 PNG")
    r.add_argument("--force", action="store_true", help="允许写入已存在且非空的目录")
    args = p.parse_args(argv)
    if args.cmd == "check":
        result, _, _ = check_file(args.scene)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 1 if result["errors"] else 0
    summary, code = render(args.scene, args.out, args.png, args.force)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return code


if __name__ == "__main__":
    sys.exit(main())
