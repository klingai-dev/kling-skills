#!/usr/bin/env python3
"""Social realist short film planning, Python 3.9+, standard library, fully offline.
No media inspection, media generation, network calls, or pricing estimates.
"""
import argparse
import copy
import csv
import hashlib
import io
import json
import math
import re
import sys
from pathlib import Path

VERSION = "2.1.0"
ID = re.compile(r"^[A-Za-z][A-Za-z0-9_-]{0,63}$")
MODES = {"complete_script", "synopsis", "one_line", "reference_material"}
CHECKS = ("identity", "space_props", "time_trim", "sound_rights", "script_locks", "observation")
STATUS = {"pass", "fail", "not_run"}


def dumps(value):
    return json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n"


def load_json(path):
    def pairs(items):
        out = {}
        for key, value in items:
            if key in out:
                raise ValueError("重复 JSON 键: " + key)
            out[key] = value
        return out
    def constant(value):
        raise ValueError("非有限 JSON 数字: " + value)
    with Path(path).open(encoding="utf-8") as stream:
        return json.load(stream, object_pairs_hook=pairs, parse_constant=constant)


def fingerprint(project):
    return hashlib.sha256(dumps(project).encode("utf-8")).hexdigest()


def number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def text(value):
    return isinstance(value, str) and bool(value.strip())


def location_key(card):
    return "county" if "county" in card and "location" not in card else "location"


def is_pending(tag):
    return "pending" in (tag.get("source_kind"), tag.get("setting_type"))


def scene_setting(project, space):
    card = project["fact_card"]
    def display(tag):
        if is_pending(tag):
            return "待确认（不推定）"
        return tag["label"].strip()
    return (display(space.get("location", card[location_key(card)])),
            display(space.get("era", card["era"])))


def _validate(project):
    issues = []
    def issue(level, code, path, message):
        issues.append({"severity": level, "code": code, "path": path, "message": message})
    def error(code, path, message):
        issue("error", code, path, message)
    def warn(code, path, message):
        issue("warning", code, path, message)
    def obj(value, path):
        if not isinstance(value, dict):
            error("TYPE_OBJECT", path, "须为对象")
            return {}
        return value
    def arr(value, path):
        if not isinstance(value, list):
            error("TYPE_ARRAY", path, "须为数组")
            return []
        return value
    def txt(value, path, empty=False):
        if not isinstance(value, str) or (not empty and not value.strip()):
            error("TYPE_TEXT", path, "须为字符串" + ("" if empty else "且不能为空"))
    def enum(value, options, path):
        if not isinstance(value, str) or value not in options:
            error("ENUM", path, "允许值: " + "/".join(sorted(options)))
    def boolean(value, path):
        if type(value) is not bool:
            error("TYPE_BOOLEAN", path, "须为布尔值")
    def strings(value, path):
        values = arr(value, path)
        for i, v in enumerate(values):
            txt(v, f"{path}[{i}]")
        return values
    def entities(value, path):
        out = {}
        for i, raw in enumerate(arr(value, path)):
            p = f"{path}[{i}]"
            item = obj(raw, p)
            ident = item.get("id")
            if not isinstance(ident, str) or not ID.fullmatch(ident):
                error("INVALID_ID", p + ".id", "字母起始、1–64 位 ASCII 字母数字下划线连字符")
            elif ident in out:
                error("DUPLICATE_ID", p + ".id", "本集合 ID 重复")
            else:
                out[ident] = item
        return out
    def refs(value, known, path):
        out = set()
        for i, ident in enumerate(arr(value, path)):
            if not isinstance(ident, str) or ident not in known:
                error("UNKNOWN_ID", f"{path}[{i}]", "引用不存在的 ID")
            elif ident in out:
                error("DUPLICATE_REF", f"{path}[{i}]", "引用重复")
            else:
                out.add(ident)
        return out

    project = obj(project, "project")
    if project.get("schema_version") not in ("2.0.0", VERSION):
        error("SCHEMA_VERSION", "schema_version", "支持 2.0.0 和 2.1.0")
    if not isinstance(project.get("project_id"), str) or not ID.fullmatch(project.get("project_id", "")):
        error("INVALID_ID", "project_id", "项目 ID 格式无效")
    txt(project.get("title"), "title")
    brief = obj(project.get("brief"), "brief")
    mode = brief.get("input_mode")
    enum(mode, MODES, "brief.input_mode")
    scope = brief.get("creative_mode")
    enum(scope, {"original", "expand", "preserve"}, "brief.creative_mode")
    txt(brief.get("source_text"), "brief.source_text")
    strings(brief.get("boundaries"), "brief.boundaries")
    target = brief.get("target_duration", 30)
    if not number(target) or not 10 <= target <= 180:
        error("TARGET_DURATION", "brief.target_duration", "成片目标为 10–180 秒；省略时 30 秒")
    enum(brief.get("pace", "balanced"), {"observational", "balanced", "fast"}, "brief.pace")
    boolean(brief.get("pace_observation_confirmed", False), "brief.pace_observation_confirmed")
    if mode == "complete_script" and scope != "preserve":
        error("COMPLETE_SCRIPT_SCOPE", "brief.creative_mode", "完整剧本须 preserve，不得擅自扩写关系事件对白结局")
    if scope == "expand" and brief.get("expansion_confirmed") is not True:
        error("EXPANSION_CONFIRMATION", "brief.expansion_confirmed", "扩展须用户确认")
    original = scope in {"original", "expand"} and mode != "complete_script"
    if original and brief.get("pace") == "fast" and brief.get("pace_observation_confirmed") is not True:
        error("FAST_OBSERVATION_CONFLICT", "brief.pace", "原创快节奏与至少一镜 8–30 秒观察需先确认；不能偷偷删去观察镜")

    groups = {key: entities(project.get(key), key) for key in ("roles", "spaces", "props", "sounds", "references", "shots")}
    roles, spaces, props, sounds, references, shots = [groups[k] for k in ("roles", "spaces", "props", "sounds", "references", "shots")]
    if not roles: error("NO_ROLES", "roles", "至少一位人物")
    if not spaces: error("NO_SPACES", "spaces", "至少一个具体空间")
    if not shots: error("NO_SHOTS", "shots", "至少一镜")
    # Namespaced ownership avoids collisions among role/space/prop/sound IDs.
    owners = {f"{kind}:{ident}" for kind, values in groups.items() if kind in {"roles", "spaces", "props", "sounds"} for ident in values}
    for ident, ref in references.items():
        p = "references." + ident
        enum(ref.get("kind"), {"image", "video", "audio", "text"}, p + ".kind")
        enum(ref.get("responsibility"), {"identity", "space", "prop", "sound", "visible_fact", "motion"}, p + ".responsibility")
        enum(ref.get("status"), {"existing", "planned"}, p + ".status")
        txt(ref.get("path"), p + ".path")
        txt(ref.get("description"), p + ".description")
        refs(ref.get("owner_ids"), owners, p + ".owner_ids")
        enum(ref.get("rights"), {"user_owned", "licensed", "pending", "not_applicable"}, p + ".rights")
        boolean(ref.get("new_task_confirmed", False), p + ".new_task_confirmed")
        if ref.get("status") == "planned":
            warn("PLANNED_REFERENCE", p, "仅计划路径，不证明文件、素材或任务存在；已有资产优先复用")
        if ref.get("responsibility") == "identity" and ref.get("kind") not in {"image", "video"}:
            error("REFERENCE_RESPONSIBILITY", p, "身份参考须图像或视频；不强制每角色两张身份板")
        if ref.get("responsibility") == "sound" and ref.get("kind") not in {"audio", "video"}:
            error("REFERENCE_RESPONSIBILITY", p, "声音参考须音频或带声视频")
        expected = {"identity": "roles:", "space": "spaces:", "prop": "props:", "sound": "sounds:"}.get(ref.get("responsibility"))
        owner_values = ref.get("owner_ids") if isinstance(ref.get("owner_ids"), list) else []
        if ref.get("rights") == "pending":
            warn("REFERENCE_RIGHTS_PENDING", p, "参考授权待核，不是生成/发布许可；工具不提交任务")
        if expected and not any(isinstance(x, str) and x.startswith(expected) for x in owner_values):
            error("REFERENCE_OWNER", p, "参考职责与所有者不一致")
    for kind in ("roles", "spaces", "props", "sounds"):
        for ident, item in groups[kind].items():
            p = kind + "." + ident
            txt(item.get("name"), p + ".name")
            txt(item.get("description"), p + ".description")
            keeps = strings(item.get("keep"), p + ".keep")
            if not keeps: error("NO_KEEP", p + ".keep", "至少一项保持项")
            ids = refs(item.get("reference_ids"), references, p + ".reference_ids")
            for rid in ids:
                if f"{kind}:{ident}" not in references[rid].get("owner_ids", []):
                    error("REFERENCE_OWNER", p + ".reference_ids", "参考未登记本对象职责")

    card = obj(project.get("fact_card"), "fact_card")
    def check_setting(raw, path):
        value = obj(raw, path)
        txt(value.get("label"), path + ".label")
        enum(value.get("setting_type"), {"fictional", "user_declared", "visible_material", "pending"}, path + ".setting_type")
        enum(value.get("source_kind"), {"user", "visible_material", "pending"}, path + ".source_kind")
        txt(value.get("source_locator"), path + ".source_locator")
        if is_pending(value):
            warn("FACT_PENDING", path, "地点或年代待确认，导出时不采用推测标签")

    # Read the old key in place. Rewriting the input would invalidate existing QC fingerprints.
    if "location" in card and "county" in card and card["location"] != card["county"]:
        error("LOCATION_CONFLICT", "fact_card", "新旧地点记录不一致，请核对后只保留 location")
    key = location_key(card)
    check_setting(card.get(key), "fact_card." + key)
    check_setting(card.get("era"), "fact_card.era")
    facts = entities(card.get("assertions"), "fact_card.assertions")
    for ident, fact in facts.items():
        p = "fact_card.assertions." + ident
        txt(fact.get("claim"), p + ".claim")
        enum(fact.get("kind"), {"location", "county", "era", "life_system", "space", "other"}, p + ".kind")
        enum(fact.get("source_kind"), {"user", "visible_material", "pending"}, p + ".source_kind")
        txt(fact.get("source_locator"), p + ".source_locator")
        enum(fact.get("verification"), {"user_declared", "visually_observed", "unverified"}, p + ".verification")
        required = {"user": "user_declared", "visible_material": "visually_observed", "pending": "unverified"}.get(fact.get("source_kind"))
        if required and fact.get("verification") != required:
            error("FACT_SOURCE_MISMATCH", p, "核实状态只能对应用户陈述、用户可见资料观察或待核；不是历史核实")
        if fact.get("source_kind") == "pending":
            warn("FACT_PENDING", p, "待核事实不可当已核实历史；成片前核对或撤回")
    strings(card.get("limitations"), "fact_card.limitations")
    systems = {}
    for ident, space in spaces.items():
        p = "spaces." + ident
        for key in ("location", "era"):
            if key in space:
                check_setting(space[key], p + "." + key)
        txt(space.get("layout"), p + ".layout")
        txt(space.get("public_activity"), p + ".public_activity")
        strings(space.get("lighting"), p + ".lighting")
        systems[ident] = entities(space.get("life_systems"), p + ".life_systems")
        for lid, life in systems[ident].items():
            q = p + ".life_systems." + lid
            for key in ("label", "era_signal", "visible_detail"):
                txt(life.get(key), q + "." + key)
            refs(life.get("fact_ids"), facts, q + ".fact_ids")
        if original and len(systems[ident]) < 2:
            warn("SPACE_SYSTEMS_THIN", p, "原创空间建议呈现两种生活方式的可见细节；观察镜另作硬校验")
    policy = obj(project.get("audio_policy", {}), "audio_policy")
    for key in ("voiceover", "music", "subtitles"):
        boolean(policy.get(key, False), "audio_policy." + key)
    for ident, sound in sounds.items():
        p = "sounds." + ident
        kind = sound.get("kind")
        enum(kind, {"ambience", "scene_music", "dialogue", "voiceover"}, p + ".kind")
        source = obj(sound.get("source"), p + ".source")
        enum(source.get("status"), {"user_declared", "visible", "pending"}, p + ".source.status")
        txt(source.get("location"), p + ".source.location")
        if source.get("status") == "pending" or not text(source.get("location")):
            error("SOUND_SOURCE_MISSING", p, "不能强造不存在/未确认的声源；先确认或移除声音")
        rid = source.get("reference_id")
        if rid is not None:
            if not isinstance(rid, str) or rid not in references:
                error("UNKNOWN_ID", p + ".source.reference_id", "声音参考不存在")
            elif references[rid].get("responsibility") != "sound":
                error("REFERENCE_RESPONSIBILITY", p, "声音来源引用须声明 sound 职责")
        rights = obj(sound.get("rights"), p + ".rights")
        enum(rights.get("status"), {"user_owned", "licensed", "pending", "not_applicable"}, p + ".rights.status")
        txt(rights.get("proof", ""), p + ".rights.proof", True)
        if kind == "scene_music":
            if policy.get("music", False) is not True:
                error("MUSIC_OPT_IN", p, "默认无音乐；场景音乐须明确选择")
            if rights.get("status") not in {"user_owned", "licensed"} or not text(rights.get("proof")):
                error("MUSIC_RIGHTS", p, "场景音乐须用户所有或已授权及凭据；不得伪造版权")
        elif rights.get("status") == "pending":
            error("SOUND_RIGHTS_PENDING", p, "引用声音版权待核，不得当可用素材")
        if kind == "voiceover" and policy.get("voiceover", False) is not True:
            error("VOICEOVER_OPT_IN", p, "默认无解释旁白")

    story = obj(project.get("story"), "story")
    story_sets = {k: entities(story.get(k, []), "story." + k) for k in ("relationships", "events", "dialogue")}
    ending = story.get("ending")
    if ending is not None:
        ending = obj(ending, "story.ending")
        txt(ending.get("id"), "story.ending.id")
        txt(ending.get("text"), "story.ending.text")
    for kind, values in story_sets.items():
        for ident, item in values.items():
            p = "story." + kind + "." + ident
            txt(item.get("text"), p + ".text")
            if kind == "relationships":
                refs(item.get("role_ids"), roles, p + ".role_ids")
            if kind == "dialogue" and (not isinstance(item.get("role_id"), str) or item.get("role_id") not in roles):
                error("UNKNOWN_ID", p + ".role_id", "对白发言角色不存在")
    locks = project.get("script_locks")
    locked = mode == "complete_script"
    if locked:
        locks = obj(locks, "script_locks")
        if any(key not in locks or key not in story for key in ("relationships", "events", "dialogue", "ending")) or not isinstance(story.get("ending"), dict):
            error("SCRIPT_LOCK_STRUCTURE", "script_locks", "完整剧本须显式锁定关系、事件、对白数组（可为空）及结局对象（开放结局也需描述）")
        if locks.get("status") != "user_confirmed":
            error("SCRIPT_LOCK_CONFIRMATION", "script_locks.status", "完整剧本锁定清单须用户确认；工具不自动提取或假称理解全文")
        for key in ("relationships", "events", "dialogue", "ending"):
            if locks.get(key) != story.get(key):
                error("SCRIPT_LOCK_CHANGED", "story." + key, "人物关系/事件/对白/结局与用户锁定字面值不一致")
        chars = arr(locks.get("characters"), "script_locks.characters")
        seen_chars = set()
        for i, raw in enumerate(chars):
            item = obj(raw, f"script_locks.characters[{i}]")
            rid = item.get("role_id")
            if not isinstance(rid, str) or rid not in roles:
                error("UNKNOWN_ID", "script_locks.characters", "锁定人物不存在")
            elif rid in seen_chars:
                error("DUPLICATE_REF", "script_locks.characters", "锁定人物重复")
            else:
                seen_chars.add(rid)
                if item.get("name") != roles[rid].get("name"):
                    error("SCRIPT_LOCK_CHANGED", "roles." + rid + ".name", "锁定人物名称改变")
        if seen_chars != set(roles):
            error("SCRIPT_CHARACTERS_CHANGED", "roles", "完整剧本不得增删人物；原文群众可登记为非角色公共活动")
        warn("SCRIPT_SEMANTICS_MANUAL", "script_locks", "仅核对字面锁项与覆盖；动作/提示词是否改变原意必须人工逐项审读")

    coverage = {k: set() for k in ("roles", "relationships", "events", "dialogue")}
    total = 0.0
    observations = []
    ordered = list(shots.values())
    def states(raw, path, shot):
        value = obj(raw, path)
        result = {}
        for kind in ("roles", "props", "space", "sounds"):
            part = obj(value.get(kind), path + "." + kind)
            result[kind] = part
            known = groups[kind] if kind != "space" else None
            if known is not None:
                for ident, state in part.items():
                    if ident not in known:
                        error("UNKNOWN_ID", path + "." + kind + "." + ident, "连戏状态引用未知 ID")
                expected = shot.get({"roles": "role_ids", "props": "prop_ids", "sounds": "sound_ids"}[kind], [])
                if isinstance(expected, list) and set(x for x in expected if isinstance(x, str)) != set(part):
                    error("STATE_COVERAGE", path + "." + kind, "状态 ID 须完整等于本镜对应引用 ID")
            for ident, raw_state in part.items():
                p = path + "." + kind + "." + ident
                if kind in {"roles", "props"}:
                    state = obj(raw_state, p)
                    required = ("wardrobe", "screen_position", "direction", "task_state") if kind == "roles" else ("holder", "location", "state")
                    for key in required:
                        if kind == "props" and key == "holder":
                            holder = state.get(key)
                            if holder is not None and (not isinstance(holder, str) or holder not in roles):
                                error("UNKNOWN_ID", p + ".holder", "持有者须角色 ID 或 null")
                        else:
                            txt(state.get(key), p + "." + key)
                    if kind == "roles":
                        enum(state.get("screen_position"), {"left", "right", "center", "offscreen", "unknown"}, p + ".screen_position")
                        enum(state.get("direction"), {"left_to_right", "right_to_left", "still", "front", "back", "unknown"}, p + ".direction")
                else:
                    txt(raw_state, p)
        return result

    last = None
    for i, shot in enumerate(ordered):
        sid = shot["id"]
        p = "shots." + sid
        if shot.get("number") != i + 1 or type(shot.get("number")) is not int:
            error("SHOT_NUMBER", p + ".number", "镜号必须按数组顺序从 1 连续递增")
        if type(shot.get("version")) is not int or shot.get("version", 0) < 1:
            error("SHOT_VERSION", p + ".version", "版本须正整数")
        space_id = shot.get("space_id")
        if not isinstance(space_id, str) or space_id not in spaces:
            error("UNKNOWN_ID", p + ".space_id", "空间不存在")
        role_ids = refs(shot.get("role_ids"), roles, p + ".role_ids")
        coverage["roles"].update(role_ids)
        refs(shot.get("prop_ids"), props, p + ".prop_ids")
        refs(shot.get("sound_ids"), sounds, p + ".sound_ids")
        refs(shot.get("fact_ids"), facts, p + ".fact_ids")
        rids = refs(shot.get("reference_ids"), references, p + ".reference_ids")
        valid_owners = {"roles:" + r for r in role_ids} | {"spaces:" + str(space_id)} | {"props:" + r for r in shot.get("prop_ids", []) if isinstance(r, str)} | {"sounds:" + r for r in shot.get("sound_ids", []) if isinstance(r, str)}
        for rid in rids:
            owners_for_ref = references[rid].get("owner_ids", [])
            if isinstance(owners_for_ref, list) and references[rid].get("responsibility") not in {"motion", "visible_fact"} and not any(owner in valid_owners for owner in owners_for_ref):
                error("REFERENCE_SHOT_DUTY", p + ".reference_ids", "参考不属于本镜人物/空间/道具/声音")
        for kind in ("relationships", "events", "dialogue"):
            key = {"relationships": "relationship_ids", "events": "event_ids", "dialogue": "dialogue_ids"}[kind]
            coverage[kind].update(refs(shot.get(key, []), story_sets[kind], p + "." + key))
        eid = shot.get("ending_id")
        if eid is not None and (not isinstance(eid, str) or not ending or eid != ending.get("id")):
            error("UNKNOWN_ID", p + ".ending_id", "结局 ID 不存在")
        txt(shot.get("action"), p + ".action")
        camera = obj(shot.get("camera"), p + ".camera")
        enum(camera.get("framing"), {"EWS", "WS", "MWS", "MS", "MCU", "CU", "ECU"}, p + ".camera.framing")
        enum(camera.get("movement"), {"locked", "handheld", "slow_pan", "slow_tilt", "slow_push", "slow_pull", "tracking"}, p + ".camera.movement")
        enum(camera.get("axis_side"), {"A", "B", "on_axis", "unknown"}, p + ".camera.axis_side")
        txt(camera.get("position"), p + ".camera.position")
        gen, edit = shot.get("generation_duration"), shot.get("edit_duration")
        if not number(gen) or not 3 <= gen <= 45:
            error("GENERATION_DURATION", p + ".generation_duration", "单任务请求须 3–45 秒；不能请求 2 秒")
        if not number(edit) or edit <= 0:
            error("EDIT_DURATION", p + ".edit_duration", "剪辑时长须正数")
        else:
            total += edit
        trim = obj(shot.get("trim"), p + ".trim")
        start, end = trim.get("start"), trim.get("end")
        if not number(start) or not number(end) or not number(gen) or not number(edit) or not (0 <= start < end <= gen) or not math.isclose(end - start, edit, abs_tol=0.001):
            error("TRIM_RANGE", p + ".trim", "须 0≤start<end≤生成秒数，end-start 等于剪辑秒数")
        obs = obj(shot.get("observation", {"enabled": False}), p + ".observation")
        boolean(obs.get("enabled", False), p + ".observation.enabled")
        if obs.get("enabled") is True:
            observations.append(sid)
            if camera.get("movement") != "locked" or not number(edit) or not 8 <= edit <= 30:
                error("OBSERVATION_DURATION_CAMERA", p, "观察镜须固定机位、剪辑 8–30 秒；固定不代表人物不行动")
            for key in ("character_task", "public_activity", "era_information"):
                txt(obs.get(key), p + ".observation." + key)
            sys_ids = refs(obs.get("life_system_ids"), systems.get(space_id, {}) if isinstance(space_id, str) else {}, p + ".observation.life_system_ids")
            labels = {systems[space_id][lid].get("label", "").strip().casefold() for lid in sys_ids} if isinstance(space_id, str) and space_id in systems else set()
            if len(sys_ids) < 2 or len(labels) < 2:
                error("OBSERVATION_LIFE_SYSTEMS", p, "观察镜须可见并置两类不同标签的生活系统，不以解释旁白替代；真实类别仍须人工审读")
            if not role_ids:
                error("OBSERVATION_PERSON_TASK", p, "观察镜须有人物具体任务")
        cont = obj(shot.get("continuity"), p + ".continuity")
        current_in = states(cont.get("in"), p + ".continuity.in", shot)
        current_out = states(cont.get("out"), p + ".continuity.out", shot)
        bridge = shot.get("bridge_from_previous")
        if bridge is not None: txt(bridge, p + ".bridge_from_previous")
        if last:
            previous, previous_out = last
            differences = []
            for kind in ("roles", "props", "sounds", "space"):
                if kind == "space" and previous.get("space_id") != space_id: continue
                for ident in set(previous_out[kind]) & set(current_in[kind]):
                    if previous_out[kind][ident] != current_in[kind][ident]:
                        differences.append(kind + ":" + ident)
            old_side = previous.get("camera", {}).get("axis_side") if isinstance(previous.get("camera"), dict) else None
            if previous.get("space_id") == space_id and {old_side, camera.get("axis_side")} == {"A", "B"}:
                differences.append("camera:axis_side")
            if differences:
                if text(bridge):
                    warn("CONTINUITY_BRIDGED", p, "声明转场/中间行动待人工核对: " + ", ".join(differences))
                else:
                    error("CONTINUITY_MISMATCH", p, "上一镜出场与本镜入场状态跳变，须修正或写明行动/转场: " + ", ".join(differences))
        last = shot, current_out
        media = obj(shot.get("media", {"status": "planned", "path": None}), p + ".media")
        enum(media.get("status"), {"planned", "generated", "user_supplied"}, p + ".media.status")
        if media.get("path") is not None: txt(media.get("path"), p + ".media.path")
        if media.get("status") == "planned":
            warn("MEDIA_NOT_RUN", p + ".media", "计划媒体未生成/未观看；路径仅占位，不代表文件存在")
        elif not text(media.get("path")):
            error("MEDIA_PATH", p + ".media.path", "声明已有媒体须提供路径，仍需人工实际观看")
    if number(target) and not math.isclose(total, target, abs_tol=0.001):
        error("TOTAL_DURATION", "shots", f"剪辑合计 {total:g} 秒，不等于目标 {target:g} 秒")
    if not observations:
        if original:
            error("OBSERVATION_REQUIRED", "shots", "原创/扩展默认至少一镜 8–30 秒固定观察，含具体任务、周围生活痕迹、时代信息")
        else:
            warn("STYLE_OBSERVATION_OPTIONAL", "shots", "锁定/完整剧本无观察镜可以通过，不擅自改写，仅提示纪实风格较弱")
    if locked:
        for kind in coverage:
            expected = set(roles) if kind == "roles" else set(story_sets[kind])
            if coverage[kind] != expected:
                error("SCRIPT_LOCK_COVERAGE", "shots." + kind, "完整剧本锁定内容未完整覆盖")
        if ending and (not ordered or ordered[-1].get("ending_id") != ending.get("id")):
            error("SCRIPT_ENDING_COVERAGE", "shots", "末镜须引用锁定结局，不新增悲苦或强加迁离")
    return issues, total, observations


def validate_project(project):
    """Static declaration checks only. Does not open or watch any media."""
    try:
        issues, total, observations = _validate(project)
    except (TypeError, AttributeError, KeyError, ValueError) as exc:
        issues, total, observations = [{"severity": "error", "code": "MALFORMED_STRUCTURE", "path": "project", "message": "嵌套结构非法: " + str(exc)}], None, []
    return {"schema_version": VERSION, "valid": not any(i["severity"] == "error" for i in issues),
            "media_inspected": False, "history_verified": False, "total_edit_duration": total,
            "observation_shots": observations, "issues": issues,
            "scope": "静态 JSON 校验，不证明素材存在、画面语义、历史真实性或版权实际有效"}


# Stable small API for other local entrypoints.
validate = validate_project


def require_valid(project):
    report = validate_project(project)
    if not report["valid"]:
        codes = sorted({i["code"] for i in report["issues"] if i["severity"] == "error"})
        raise ValueError("结构校验失败: " + ", ".join(codes))
    return report


def new_directory(path):
    directory = Path(path)
    if directory.exists():
        raise ValueError("输出目录已存在；请指定新路径，禁止覆盖原状态或媒体: " + str(path))
    directory.mkdir(parents=True, exist_ok=False)
    return directory


def write_new(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as stream:
        stream.write(dumps(value))


def prompt_for_shot(project, shot):
    """Produce a plan, not a claim that any reference or generated media exists."""
    maps = {k: {i["id"]: i for i in project[k]} for k in ("roles", "spaces", "props", "sounds", "references")}
    space = maps["spaces"][shot["space_id"]]
    location, era = scene_setting(project, space)
    lines = [f"{shot['id']} v{shot['version']}｜生成请求 {shot['generation_duration']:g} 秒；剪辑 {shot['edit_duration']:g} 秒。",
             f"剪辑取生成片段 [{shot['trim']['start']:g}, {shot['trim']['end']:g}) 秒；生成秒数不是成片秒数。",
             f"本镜设定｜地点：{location}。年代：{era}。",
             "按现场光源保留肤色和材质。让动作与停顿呈现人物处境，保留原定表演和情节。",
             f"空间：{space['name']}；{space['layout']}", "光线：" + "；".join(space["lighting"]),
             f"镜头：{shot['camera']['framing']}，{shot['camera']['movement']}，{shot['camera']['position']}，轴侧 {shot['camera']['axis_side']}。",
             "行动：" + shot["action"]]
    for kind, label, key in (("roles", "人物", "role_ids"), ("props", "道具", "prop_ids"), ("spaces", "空间", None)):
        ids = shot[key] if key else [shot["space_id"]]
        for ident in ids:
            item = maps[kind][ident]
            lines.append(f"{label}保持 {item['name']}：" + "；".join(item["keep"]))
    obs = shot.get("observation", {})
    if obs.get("enabled"):
        lines.append("固定观察：" + "；".join(obs[k] for k in ("character_task", "public_activity", "era_information")) + "。保持机位，留足完成动作的时间。")
        systems = {item["id"]: item for item in space["life_systems"]}
        lines.append("同框细节：" + "；".join(systems[key]["visible_detail"] for key in obs["life_system_ids"]))
    if shot["sound_ids"]:
        for ident in shot["sound_ids"]:
            sound = maps["sounds"][ident]
            lines.append(f"声音 {sound['name']}：{sound['description']}；声源 {sound['source']['location']}；授权声明 {sound['rights']['status']}（须人工复核）。")
    else:
        lines.append("不新增未确认声源；当前未计划音轨。")
    dialogue = {item["id"]: item for item in project.get("story", {}).get("dialogue", [])}
    for ident in shot.get("dialogue_ids", []):
        item = dialogue[ident]
        lines.append(f"锁定/声明对白 {maps['roles'][item['role_id']]['name']}：{item['text']}")
    for ident in shot["reference_ids"]:
        ref = maps["references"][ident]
        lines.append(f"参考职责 {ident}：{ref['responsibility']}，{ref['description']}；{ref['status']} 路径 {ref['path']}（工具未看过）。")
    policy = project.get("audio_policy", {})
    disabled = [label for key, label in (("voiceover", "解释旁白"), ("music", "配乐/场景音乐"), ("subtitles", "字幕")) if not policy.get(key, False)]
    if disabled: lines.append("默认禁加：" + "、".join(disabled) + "。")
    lines.append("负面约束：不强造声源、不伪称历史核实、不替换人物关系事件对白结局、不用空镜或解释旁白冒充人物观察。")
    return "\n".join(lines) + "\n"


def qc_template(project):
    return {"project_id": project["project_id"], "reviewer": "", "results": [
        {"shot_id": s["id"], "version": s["version"], "status": "not_run", "basis": "not_run",
         "checks": {k: "not_run" for k in CHECKS}, "evidence": "", "notes": [], "measurements": {},
         "media_path": s.get("media", {}).get("path")} for s in project["shots"]]}


def export_project(project, output):
    report = require_valid(project)
    directory = new_directory(output)
    (directory / "prompts").mkdir()
    for shot in project["shots"]:
        (directory / "prompts" / f"{shot['id']}_v{shot['version']}.txt").write_text(prompt_for_shot(project, shot), encoding="utf-8")
    columns = ["shot_id", "version", "space_id", "generation_seconds", "edit_seconds", "trim_start", "trim_end", "camera", "action", "observation", "reference_ids", "media_status", "planned_media_path", "location", "era"]
    rows = []
    spaces = {item["id"]: item for item in project["spaces"]}
    for shot in project["shots"]:
        rows.append([shot["id"], shot["version"], shot["space_id"], shot["generation_duration"], shot["edit_duration"], shot["trim"]["start"], shot["trim"]["end"], shot["camera"]["movement"], shot["action"], shot.get("observation", {}).get("enabled", False), ";".join(shot["reference_ids"]), shot.get("media", {}).get("status", "planned"), shot.get("media", {}).get("path") or "", *scene_setting(project, spaces[shot["space_id"]])])
    def safe_csv(value):
        if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
            return "'" + value
        return value
    with (directory / "storyboard.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(columns)
        writer.writerows([[safe_csv(v) for v in row] for row in rows])
    def md(value):
        return str(value).replace("|", "\\|").replace("\n", "<br>")
    table = ["# " + project["title"], "", "纯本地计划。planned 路径仅占位，未生成或观看媒体。", "",
             "生成请求每任务 3–45 秒；可从 ≥3 秒片段裁出 2 秒剪辑镜。潜在费用依实际生成请求计算，不依剪辑秒数；本工具无价格/计费/支付。", "",
             "| " + " | ".join(columns) + " |", "| " + " | ".join(["---"] * len(columns)) + " |"]
    table.extend("| " + " | ".join(md(v) for v in row) + " |" for row in rows)
    (directory / "storyboard.md").write_text("\n".join(table) + "\n", encoding="utf-8")
    checklist = """# 人工 QC：未执行，不代表自动通过

工具不会观看、试听、测量或核实素材。拿到真实媒体后人工逐镜填写 qc_template.json 的副本，再调用 qc 登记。

- identity：人物身份、衣着、行动是否对应保持项；已有资产优先复用；缺失且真跨镜才确认新增参考任务，不强制两张板。
- space_props：逐镜核对地点与年代、跨时段的保留物和变化物、空间地标/轴侧/进出方向/道具持有与位置，核对上一镜出场和下一镜入场；有 bridge 不等于自动证明成立。
- time_trim：实测生成片段、剪辑片段与裁切点；成片合计；生成请求合法性不能用 2 秒剪辑时长替代。
- sound_rights：逐一试听声源、位置、声画对应；有来源现场环境声/明确许可场景音乐；版权凭据与素材真伪必须人工核对。
- script_locks：对照用户全文/锁定清单核关系事件对白结局；字面通过不保证动作语义未改变。
- observation：固定观察中的动作、两种生活方式的痕迹及时代信息可见，独处场景不添加路人；完整剧本无观察镜仅记录风格提示，不强加。

每项使用 pass / fail / not_run。只登记人工提供的结果或测量；没有看过/听过就填 not_run。
"""
    (directory / "qc_checklist.md").write_text(checklist, encoding="utf-8")
    write_new(directory / "qc_template.json", qc_template(project))
    write_new(directory / "validation.json", report)
    manifest = {"project_id": project["project_id"], "state_fingerprint": fingerprint(project), "offline": True,
                "media_inspected": False, "generation_seconds": sum(s["generation_duration"] for s in project["shots"]),
                "edit_seconds": report["total_edit_duration"], "billing": "不计价；实际生成秒数与剪辑秒数不同，本操作无付费任务",
                "files": sorted(str(p.relative_to(directory)) for p in directory.rglob("*") if p.is_file())}
    write_new(directory / "manifest.json", manifest)
    return {"output": str(directory), "files": manifest["files"] + ["manifest.json"], "media_inspected": False}


def qc_project(project, results=None):
    """Register user-supplied human review only, never inspect media."""
    require_valid(project)
    if results is None:
        results = qc_template(project)
    if not isinstance(results, dict) or results.get("project_id") != project["project_id"] or not isinstance(results.get("results"), list):
        raise ValueError("QC 须对象、匹配 project_id 与 results 数组")
    reviewer = results.get("reviewer", "")
    if not isinstance(reviewer, str): raise ValueError("reviewer 须字符串")
    by_id = {s["id"]: s for s in project["shots"]}
    registered = {}
    for item in results["results"]:
        if not isinstance(item, dict): raise ValueError("QC 行须对象")
        sid = item.get("shot_id")
        if not isinstance(sid, str) or sid not in by_id or sid in registered: raise ValueError("QC 未知或重复镜号")
        if item.get("version") != by_id[sid]["version"] or type(item.get("version")) is not int: raise ValueError("QC 版本不匹配")
        status = item.get("status")
        if not isinstance(status, str) or status not in STATUS: raise ValueError("QC status 须 pass/fail/not_run")
        checks = item.get("checks")
        if not isinstance(checks, dict) or set(checks) != set(CHECKS) or any(not isinstance(v, str) or v not in STATUS for v in checks.values()): raise ValueError("QC 六项 checks 必须完整且取合法值")
        has_review = any(v != "not_run" for v in checks.values()) or status != "not_run"
        if has_review and (item.get("basis") != "human" or not text(reviewer) or not text(item.get("evidence"))):
            raise ValueError("人工结果须 basis=human、reviewer、evidence；不能自动宣称看过")
        if not has_review and item.get("basis") != "not_run": raise ValueError("未执行结果 basis 须 not_run")
        if status == "pass" and any(v != "pass" for v in checks.values()): raise ValueError("pass 要求六项全部 pass")
        if status == "fail" and not any(v == "fail" for v in checks.values()): raise ValueError("fail 要求至少一项 fail")
        if status == "not_run" and any(v == "fail" for v in checks.values()): raise ValueError("有 fail 不得登记 not_run")
        measurements = item.get("measurements", {})
        if not isinstance(measurements, dict): raise ValueError("measurements 须对象")
        for key, value in measurements.items():
            if key not in {"measured_generation_duration", "measured_edit_duration", "measured_trim_start", "measured_trim_end"} or not number(value) or value < 0:
                raise ValueError("只接受非负人工实测秒数字段")
        if measurements and (item.get("basis") != "human" or not text(item.get("evidence"))): raise ValueError("实测须人工依据")
        if not isinstance(item.get("notes", []), list) or any(not isinstance(v, str) for v in item.get("notes", [])): raise ValueError("notes 须字符串数组")
        media_path = item.get("media_path")
        if media_path is not None and not text(media_path): raise ValueError("media_path 须字符串或 null")
        if has_review and not text(media_path): raise ValueError("人工检查须填写实际审阅媒体路径；工具不判断其内容/存在")
        registered[sid] = copy.deepcopy(item)
    for item in qc_template(project)["results"]:
        if item["shot_id"] not in registered: registered[item["shot_id"]] = item
    ordered = [registered[s["id"]] for s in project["shots"]]
    deviations = []
    for row in ordered:
        shot = by_id[row["shot_id"]]
        expected = {"measured_generation_duration": shot["generation_duration"], "measured_edit_duration": shot["edit_duration"], "measured_trim_start": shot["trim"]["start"], "measured_trim_end": shot["trim"]["end"]}
        for key, measured in row.get("measurements", {}).items():
            if not math.isclose(measured, expected[key], abs_tol=0.001):
                deviations.append({"shot_id": row["shot_id"], "key": key, "planned_seconds": expected[key], "human_measured_seconds": measured, "difference_seconds": measured - expected[key]})
    return {"schema_version": VERSION, "project_id": project["project_id"], "state_fingerprint": fingerprint(project),
            "reviewer": reviewer, "media_inspected_by_tool": False, "basis": "registered_human_or_not_run",
            "counts": {k: sum(i["status"] == k for i in ordered) for k in sorted(STATUS)}, "results": ordered, "measurement_deviations": deviations,
            "note": "结果仅登记用户提供的人工判断/实测；未提供项为 not_run。"}


def deep_merge(base, patch):
    out = copy.deepcopy(base)
    for key, value in patch.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = deep_merge(out[key], value)
        else:
            out[key] = copy.deepcopy(value)
    return out


def repair_plan(project, shot_ids, changes=None, qc_report=None, allow_passed=False):
    """New snapshot + impact plan. No mutation, no rerender, no media overwrite."""
    source_validation = validate_project(project)
    repairable = {"GENERATION_DURATION", "EDIT_DURATION", "TRIM_RANGE", "TOTAL_DURATION", "OBSERVATION_REQUIRED", "OBSERVATION_DURATION_CAMERA", "OBSERVATION_LIFE_SYSTEMS", "OBSERVATION_PERSON_TASK", "CONTINUITY_MISMATCH", "STATE_COVERAGE"}
    blocked = [i for i in source_validation["issues"] if i["severity"] == "error" and i["code"] not in repairable and not (i["code"] == "TYPE_TEXT" and i["path"].startswith("shots."))]
    if blocked:
        raise ValueError("源状态含不可安全定位返修的结构/全局错误: " + ", ".join(sorted({i["code"] for i in blocked})))
    if not isinstance(shot_ids, list) or not shot_ids or any(not isinstance(s, str) for s in shot_ids) or len(set(shot_ids)) != len(shot_ids):
        raise ValueError("指定至少一个不重复镜号")
    known = {s["id"]: s for s in project["shots"]}
    if any(s not in known for s in shot_ids): raise ValueError("指定镜号不存在")
    changes = {} if changes is None else changes
    if not isinstance(changes, dict) or any(s not in shot_ids for s in changes): raise ValueError("changes 仅允许指定镜号")
    passed = set()
    if qc_report is not None:
        if not isinstance(qc_report, dict) or qc_report.get("project_id") != project["project_id"] or qc_report.get("state_fingerprint") != fingerprint(project):
            raise ValueError("QC 项目/状态指纹不匹配，不能沿用过时通过结果")
        # Recheck register schema instead of trusting arbitrary pass strings.
        checked = qc_project(project, {"project_id": project["project_id"], "reviewer": qc_report.get("reviewer", ""), "results": qc_report.get("results")})
        passed = {i["shot_id"] for i in checked["results"] if i["status"] == "pass"}
        if set(shot_ids) & passed and not allow_passed:
            raise ValueError("选中了通过镜；默认保留。确认确需返修后显式 --allow-passed")
    allowed = {"action", "space_id", "camera", "observation", "continuity", "bridge_from_previous", "generation_duration", "edit_duration", "trim", "reference_ids", "fact_ids", "role_ids", "prop_ids", "sound_ids", "event_ids", "relationship_ids", "dialogue_ids", "ending_id"}
    protected = {"role_ids", "event_ids", "relationship_ids", "dialogue_ids", "ending_id"}
    candidate = copy.deepcopy(project)
    impacts = []
    selected = set(shot_ids)
    ordered = project["shots"]
    for i, original in enumerate(ordered):
        sid = original["id"]
        if sid not in selected: continue
        patch = changes.get(sid, {})
        if not isinstance(patch, dict) or set(patch) - allowed: raise ValueError("镜头补丁含不可编辑字段；禁止改 ID/镜号/版本/媒体/全局锁项")
        if project["brief"]["input_mode"] == "complete_script" and any(key in patch and patch[key] != original.get(key) for key in protected):
            raise ValueError("完整剧本返修不得改人物/关系/事件/对白/结局引用；动作语义仍需人工审读")
        replacement = deep_merge(original, patch)
        replacement["version"] = original["version"] + 1
        replacement["media"] = {"status": "planned", "path": f"planned/{sid}_v{replacement['version']}.mp4"}
        candidate["shots"][i] = replacement
        dependencies = []
        for j, other in enumerate(ordered):
            if j == i: continue
            shared = []
            for key, label in (("role_ids", "人物"), ("prop_ids", "道具"), ("sound_ids", "声音")):
                if set(original[key]) & set(other[key]) or set(replacement[key]) & set(other[key]): shared.append(label)
            if other["space_id"] in (original["space_id"], replacement["space_id"]): shared.append("空间")
            if abs(j - i) == 1: shared.append("相邻出入场/裁切/节奏")
            if shared:
                dependencies.append({"shot_id": other["id"], "relation": "upstream" if j < i else "downstream", "shared": shared,
                                     "action": "仅人工核对连戏；未自动加入返修、未失效原通过结果"})
        impacts.append({"shot_id": sid, "from_version": original["version"], "to_version": replacement["version"],
                        "old_media": copy.deepcopy(original.get("media")), "new_media": replacement["media"],
                        "changed_fields": sorted(patch), "dependencies": dependencies,
                        "manual_lock_review": project["brief"]["input_mode"] == "complete_script"})
    validation = validate_project(candidate)
    plan = {"schema_version": VERSION, "project_id": project["project_id"], "source_state_fingerprint": fingerprint(project),
            "candidate_state_fingerprint": fingerprint(candidate), "selected_shots": shot_ids, "impacts": impacts,
            "preserved_shots": [s["id"] for s in ordered if s["id"] not in selected],
            "preserved_passed_shots": sorted(passed - selected), "explicitly_reopened_passed_shots": sorted(passed & selected),
            "original_state_mutated": False, "media_overwritten": False, "media_tasks_submitted": False,
            "status": "ready_for_human_review" if validation["valid"] else "needs_plan_correction", "source_validation": source_validation, "validation": validation,
            "note": "指定镜产生新版本计划。上下游仅提示人工核对，不自动重生成或改写通过镜；planned 媒体未创建。"}
    return candidate, plan


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version=VERSION)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("validate", "export", "qc", "repair-plan"):
        p = sub.add_parser(name)
        p.add_argument("--state", required=True, help="UTF-8 JSON 项目状态")
        if name == "validate": p.add_argument("--out", help="可选新 JSON 报告路径")
        else: p.add_argument("--out", required=True, help="新输出目录（export/repair-plan）或新 JSON 文件（qc）")
        if name == "qc": p.add_argument("--results", help="人工结果 JSON；不传则全 not_run")
        if name == "repair-plan":
            p.add_argument("--shots", nargs="+", required=True, help="例如 S02 S04；只返修这些镜号")
            p.add_argument("--changes", help="镜号到局部补丁的 JSON 文件，可不传")
            p.add_argument("--qc", help="本状态对应的登记 QC 报告")
            p.add_argument("--allow-passed", action="store_true", help="显式确认重开已通过的指定镜")
    args = parser.parse_args(argv)
    try:
        project = load_json(args.state)
        if args.command == "validate":
            result = validate_project(project)
            if args.out: write_new(args.out, result)
            print(dumps(result), end="")
            return 0 if result["valid"] else 2
        if args.command == "export":
            print(dumps(export_project(project, args.out)), end="")
            return 0
        if args.command == "qc":
            report = qc_project(project, load_json(args.results) if args.results else None)
            write_new(args.out, report)
            print(dumps({"output": args.out, "counts": report["counts"], "media_inspected_by_tool": False}), end="")
            return 0
        candidate, plan = repair_plan(project, args.shots, load_json(args.changes) if args.changes else None,
                                      load_json(args.qc) if args.qc else None, args.allow_passed)
        directory = new_directory(args.out)
        write_new(directory / "state.repaired.json", candidate)
        write_new(directory / "repair-plan.json", plan)
        print(dumps({"output": str(directory), "selected_shots": args.shots, "status": plan["status"], "media_tasks_submitted": False}), end="")
        return 0 if plan["validation"]["valid"] else 2
    except (OSError, ValueError, TypeError, KeyError) as exc:
        print(dumps({"error": str(exc), "offline": True, "media_inspected": False}), end="")
        return 2


if __name__ == "__main__":
    sys.exit(main())
