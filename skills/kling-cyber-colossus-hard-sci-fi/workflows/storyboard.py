#!/usr/bin/env python3
# Modified 2026-12-29 for kling-cyber-colossus-hard-sci-fi 2.1.0: offline planning, evidence and revision.
"""Offline colossus storyboard planning. No network, credentials, upload or generation.
Only planning checks are automatic; rendered-picture QC is a human evidence record.
"""
import argparse
import copy
import datetime as dt
import hashlib
import json
import math
import os
from pathlib import Path
import re
import sys
from visuals import prompt_for, image_prompts, IDS as PAIR

VERSION = "2.1.0"
ID = r"^[A-Za-z][A-Za-z0-9_-]{0,63}$"
CHECKS = ("scale", "structure", "city_continuity", "light", "emotion_camera", "sound")


def text(nullable=False):
    return {"type": ["string", "null"] if nullable else "string", "minLength": 1}


def enum(*values):
    return {"enum": list(values)}


def num(low=0):
    return {"type": "number", "minimum": low}


def arr(item, low=0):
    return {"type": "array", "items": item, "minItems": low}


def obj(properties, optional=()):
    return {"type": "object", "properties": properties,
            "required": [k for k in properties if k not in optional], "additionalProperties": False}


def mapping(value):
    return {"type": "object", "additionalProperties": value}


IDENT = {"type": "string", "pattern": ID}
BOOL = {"type": "boolean"}
IDS = arr(IDENT)
STATE = obj({"label": text(), "min_z_m": num(), "max_z_m": num()})
QC = obj({"status": enum("not_run", "needs_review", "passed", "failed"),
          "evidence_path": text(True), "evidence_sha256": text(True)})
REF = obj({"id": IDENT, "local_path": text(True), "responsibility": text(),
           "availability": enum("placeholder", "provided"),
           "visual_brief": text(), "lock": obj({"sha256":text(), "design_sha256":text(), "reviewer":text(), "note":text(),
                        "origin":enum("generated","owned"), "task_id":text(True)})}, optional=("lock","visual_brief"))
SHOT = obj({
    "id": IDENT, "title": text(), "version": {"type": "integer", "minimum": 1},
    "start_s": num(), "duration_s": num(3), "end_s": num(), "scene": text(),
    "story_beat": text(), "start_state": text(), "end_state": text(), "main_action": text(),
    "continuity_note": text(True), "world_fact_ids": IDS, "group_ids": IDS,
    "city_layer_ids": arr(IDENT, 1), "city_state": mapping(STATE), "colossus_ids": IDS,
    "colossus_state": mapping(mapping(text())),
    "declared_changes": arr(obj({"entity_type": enum("colossus", "city_layer"),
        "entity_id": IDENT, "field": text(), "from": {}, "to": {}, "reason": text()})),
    "photography": obj({"shot_size": enum("extreme_closeup", "closeup", "mid", "wide", "macro_wide"),
        "angle": text(), "movement": text(), "optical_intent": text()}),
    "emotion": obj({"from": text(), "to": text(), "mapping": text()}),
    "lighting": obj({"light_ids": arr(IDENT, 1), "shadow_direction": text(),
        "edge": text(), "scatter": enum("none", "thin"), "scatter_cause": text(True)}),
    "vertical_span": BOOL,
    "scale_references": arr(obj({"colossus_id": IDENT, "anchor_id": IDENT,
        "target_area_pct": num(), "in_same_frame": BOOL, "intermediate_anchor_id": text(True),
        "vertical_gap_m": num()})),
    "cameras": arr(obj({"id": IDENT, "shot_size": text(), "angle": text(),
        "movement": text(), "switch_trigger": text(True)}), 1),
    "multi_camera_note": text(True),
    "route": enum("text_video", "first_last_frame", "multi_reference", "reuse_existing"),
    "frame_inputs": obj({"first_id": text(True), "last_id": text(True)}),
    "reference_bindings": arr(obj({"id": IDENT, "role": text(), "use": enum("identity", "structure", "scene", "material", "scale")})),
    "prompt": text(), "sound_intent": obj({"ambience": text(), "music": text(),
        "narration_text": {"type": "string"}, "tts_voice_id": text(True),
        "provided_audio_ids": IDS, "handling": enum("undecided", "keep_user_audio", "strip_local")}),
    "human_qc_items": arr(text(), 1),
    "media": obj({"path": text(True), "sha256": text(True), "task_id": text(True)}), "qc": QC,
})
SCHEMA = obj({
    "schema_version": enum(VERSION,"2.0.0"), "project_id": IDENT, "title": text(),
    "direction": enum("peng_city_shadow", "orbital_megastructure", "user_colossus"),
    "version": {"type": "integer", "minimum": 1},
    "spec": obj({"target_duration_s": num(3), "aspect_ratio": enum("16:9"),
        "delivery_resolution": enum("1080p"), "delivery_fps": enum(24), "language": text(),
        "post_4k_requested": BOOL}),
    "sources": arr(obj({"id": IDENT, "kind": enum("user_brief", "reference", "science_reference", "creative_design", "unknown"),
        "label": text(), "locator": text(True), "confirmed": BOOL}), 1),
    "world": obj({"timeline": text(), "summary": text(), "facts": arr(obj({"id": IDENT,
        "claim": text(), "classification": enum("known", "speculative", "fictional", "unknown"),
        "source_ids": arr(IDENT, 1), "confirmed": BOOL, "limitation": text()}), 1)}),
    "colossi": arr(obj({"id": IDENT, "label": text(),
        "dimensions_m": mapping(num(0.001)), "structure_anchors": mapping(text()),
        "scale_anchors": arr(obj({"id": IDENT, "kind": enum("human", "vehicle", "building", "platform"),
            "known_size_m": num(0.001), "source_ids": arr(IDENT, 1)}), 1),
        "source_ids": arr(IDENT, 1)}), 1),
    "city_layers": arr(obj({"id": IDENT, "label": text(), "min_z_m": num(),
        "max_z_m": num(), "source_ids": arr(IDENT, 1)}), 1),
    "groups": arr(obj({"id": IDENT, "label": text(), "identity_anchors": arr(text(), 1),
        "source_ids": arr(IDENT, 1)}), 1),
    "lights": arr(obj({"id": IDENT, "type": enum("sun", "practical", "emitter", "reflection"),
        "origin": text(), "direction": text(), "parent_light_id": text(True),
        "source_ids": arr(IDENT, 1)}), 1),
    "references": arr(REF), "audio_assets": arr(REF), "shots": arr(SHOT, 1),
    "recommendation": obj({"pilot_shot_id": IDENT,
        "status": enum("not_offered", "offered", "accepted", "declined", "ignored", "lookup_only"),
        "verification_points": arr(text(), 1), "next_action": text()}),
    "revision_history": arr(obj({"version": {"type": "integer", "minimum": 2},
        "base_version": {"type": "integer", "minimum": 1}, "shot_id": IDENT,
        "reason": text(), "changed_fields": arr(text(), 1), "impact_shot_ids": IDS, "recorded_at": text()})),
})
SCHEMA.update({"$schema": "https://json-schema.org/draft/2020-12/schema", "$id": "urn:kling-cyber-colossus-hard-sci-fi:storyboard:2.1.0", "title": "Offline colossus storyboard 2.1.0"})


class PlanError(Exception):
    pass


def now():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def sha(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for block in iter(lambda: f.read(65536), b""):
            h.update(block)
    return h.hexdigest()


def reject_constant(value):
    raise PlanError("Non-finite JSON number: " + value)


def load(path):
    p = Path(path)
    if p.stat().st_size > 4 * 1024 * 1024:
        raise PlanError("JSON exceeds 4 MiB")
    return json.loads(p.read_text(encoding="utf-8"), parse_constant=reject_constant)


def dump(value):
    return json.dumps(value, ensure_ascii=False, indent=2) + "\n"


def exclusive(path, value, raw=False):
    p = Path(path)
    if p.exists() or p.is_symlink():
        raise PlanError("Refusing to overwrite existing path: " + str(p))
    if any(part == ".." for part in p.parts):
        raise PlanError("Output path cannot contain '..'")
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("x", encoding="utf-8") as f:
        f.write(value if raw else dump(value))


def local(base, value):
    if not isinstance(value, str) or not value or "\x00" in value:
        raise PlanError("Invalid local file path")
    p = Path(value)
    if p.is_absolute() or any(x == ".." for x in p.parts) or "://" in value:
        raise PlanError("Asset paths must be relative, local and within project directory")
    root = Path(base).resolve()
    target = (root / p).resolve()
    if target != root and root not in target.parents:
        raise PlanError("Asset path escapes project directory")
    return target


def shape(schema, value, path="$", errors=None):
    errors = [] if errors is None else errors
    types = schema.get("type")
    if isinstance(types, str):
        types = [types]
    ok = {"object": isinstance(value, dict), "array": isinstance(value, list),
        "string": isinstance(value, str), "boolean": isinstance(value, bool),
        "number": isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value),
        "integer": isinstance(value, int) and not isinstance(value, bool), "null": value is None}
    if types and not any(ok.get(t, False) for t in types):
        errors.append(path + ": type must be " + "/".join(types))
        return errors
    if "enum" in schema and (value not in schema["enum"] or isinstance(value, bool) and value not in (True, False)):
        errors.append(path + ": invalid enum value")
    if value is None:
        return errors
    if isinstance(value, str):
        if len(value.strip()) < schema.get("minLength", 0):
            errors.append(path + ": empty text")
        if "pattern" in schema and not re.fullmatch(schema["pattern"], value):
            errors.append(path + ": invalid identifier")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if value < schema.get("minimum", -math.inf):
            errors.append(path + ": below minimum")
    if isinstance(value, list):
        if len(value) < schema.get("minItems", 0):
            errors.append(path + ": too few items")
        for i, item in enumerate(value):
            shape(schema.get("items", {}), item, f"{path}[{i}]", errors)
    if isinstance(value, dict):
        props = schema.get("properties", {})
        for k in schema.get("required", []):
            if k not in value:
                errors.append(path + ": missing " + k)
        for k, item in value.items():
            if k in props:
                shape(props[k], item, path + "." + k, errors)
            elif schema.get("additionalProperties") is False:
                errors.append(path + ": unknown field " + k)
            elif isinstance(schema.get("additionalProperties"), dict):
                shape(schema["additionalProperties"], item, path + "." + k, errors)
    return errors


def index(items, name, errors):
    out = {}
    for item in items:
        key = item["id"]
        if key in out:
            errors.append(name + ": duplicate id " + key)
        out[key] = item
    return out


def lint(plan, base):
    errors = shape(SCHEMA, plan)
    warnings = []
    if errors:
        return {"valid": False, "errors": errors, "warnings": warnings, "qc_scope": "schema and plan only; no image assessment"}
    sources = index(plan["sources"], "sources", errors)
    facts = index(plan["world"]["facts"], "facts", errors)
    colossi = index(plan["colossi"], "colossi", errors)
    layers = index(plan["city_layers"], "city_layers", errors)
    groups = index(plan["groups"], "groups", errors)
    lights = index(plan["lights"], "lights", errors)
    refs = index(plan["references"], "references", errors)
    audio = index(plan["audio_assets"], "audio_assets", errors)
    shots = index(plan["shots"], "shots", errors)

    def ids(values, table, where):
        if len(set(values)) != len(values):
            errors.append(where + ": duplicate id")
        for value in values:
            if value not in table:
                errors.append(where + ": unknown id " + value)

    def path_check(value, where, required=False):
        if value is None:
            if required:
                errors.append(where + ": missing actual file")
            return None
        try:
            p = local(base, value)
            if required and not p.is_file():
                errors.append(where + ": file does not exist " + value)
            return p
        except PlanError as e:
            errors.append(where + ": " + str(e))
            return None

    for fact in facts.values():
        where = "fact " + fact["id"]
        ids(fact["source_ids"], sources, where)
        selected = [sources[x] for x in fact["source_ids"] if x in sources]
        if fact["classification"] == "known" and not any(s["kind"] == "science_reference" and s["locator"] for s in selected):
            errors.append(where + ": known scientific claim requires a locatable science_reference")
        if any(s["kind"] == "unknown" for s in selected):
            if fact["confirmed"] or fact["classification"] != "unknown":
                errors.append(where + ": unknown source cannot establish a fact")
        if fact["classification"] == "unknown" and fact["confirmed"]:
            errors.append(where + ": unknown claim cannot be confirmed")
        if fact["confirmed"] and not all(s["confirmed"] for s in selected):
            errors.append(where + ": confirmed claim uses an unconfirmed source")
        if not fact["confirmed"]:
            warnings.append(where + ": not user-confirmed; remains a proposed setting")
        if fact["classification"] in ("speculative", "fictional", "unknown"):
            warnings.append(where + ": " + fact["classification"] + "; not scientific proof")
    for entity in list(colossi.values()) + list(layers.values()) + list(groups.values()) + list(lights.values()):
        ids(entity["source_ids"], sources, "entity " + entity["id"])
    for c in colossi.values():
        if not c["dimensions_m"] or len(c["structure_anchors"]) < 2:
            errors.append(c["id"] + ": dimensions and at least two structural anchors required")
        index(c["scale_anchors"], c["id"] + " scale anchors", errors)
        for anchor in c["scale_anchors"]:
            ids(anchor["source_ids"], sources, "scale anchor " + anchor["id"])
    for layer in layers.values():
        if layer["max_z_m"] <= layer["min_z_m"]:
            errors.append(layer["id"] + ": invalid city altitude interval")
    for light in lights.values():
        if re.search(r"未知|无源|不明|unknown|unspecified", light["origin"], re.I):
            errors.append(light["id"] + ": physical light origin is unspecified")
        if light["type"] == "reflection":
            if light["parent_light_id"] not in lights or light["parent_light_id"] == light["id"]:
                errors.append(light["id"] + ": reflection needs a different registered parent light")
        elif light["parent_light_id"] is not None:
            errors.append(light["id"] + ": non-reflection light cannot have a parent")
        seen = set()
        current = light
        while current and current["parent_light_id"] is not None:
            if current["id"] in seen:
                errors.append(light["id"] + ": cyclic reflected-light chain")
                break
            seen.add(current["id"])
            current = lights.get(current["parent_light_id"])
    for ref in refs.values():
        p = path_check(ref["local_path"], "reference " + ref["id"], ref["availability"] == "provided")
        if ref["availability"] == "placeholder":
            warnings.append("reference " + ref["id"] + ": no actual reference file; do not upload or generate as if bound")
        elif p and p.is_file() and p.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp"):
            errors.append("reference " + ref["id"] + ": image file extension required")

        lock = ref.get("lock")
        if lock:
            if ref["availability"] != "provided" or not p or not p.is_file() or sha(p) != lock["sha256"]:
                errors.append(ref["id"] + ": 已审图内容有变化，重新核对")
            if ref["id"] not in PAIR or design_hash(plan,ref["id"]) != lock["design_sha256"]:
                errors.append(ref["id"] + ": 设计条件改变，请重新审图")
            if not lock["reviewer"].strip() or not lock["note"].strip() or (lock["origin"]=="generated" and not lock["task_id"]):
                errors.append(ref["id"]+": 缺审图记录")
    if pair_ready(plan) and refs["K_REF"]["lock"]["sha256"] == refs["C_REF"]["lock"]["sha256"]:
        errors.append("巨物与环境必须是两张不同的参考图")
    for asset in audio.values():
        p = path_check(asset["local_path"], "audio " + asset["id"], asset["availability"] == "provided")
        if asset["availability"] == "placeholder":
            warnings.append("audio " + asset["id"] + ": no actual audio file")
        elif p and p.is_file() and p.suffix.lower() not in (".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg"):
            errors.append("audio " + asset["id"] + ": supported local audio extension required")

    cursor = 0.0
    prev = None
    last_structure = {}
    last_city = {}
    for s in plan["shots"]:
        where = "shot " + s["id"]
        if not math.isclose(s["start_s"], cursor, abs_tol=1e-6) or not math.isclose(s["end_s"], s["start_s"] + s["duration_s"], abs_tol=1e-6):
            errors.append(where + ": non-contiguous or inconsistent start/duration/end")
        if s["duration_s"] > 45 or not float(s["duration_s"]).is_integer():
            errors.append(where + ": each planned video task is limited to 3-45 seconds; split explicitly")
        cursor = s["end_s"]
        if prev and s["start_state"] != prev["end_state"] and not s["continuity_note"]:
            errors.append(where + ": start state does not follow previous end state; explicit discontinuity note required")
        ids(s["world_fact_ids"], facts, where + " world facts")
        if not s["world_fact_ids"]:
            errors.append(where + ": fact source links required")
        ids(s["colossus_ids"], colossi, where + " colossi")
        ids(s["city_layer_ids"], layers, where + " city layers")
        ids(s["group_ids"], groups, where + " groups")
        ids(s["sound_intent"]["provided_audio_ids"], audio, where + " audio assets")
        if s["photography"]["shot_size"] in ("wide", "macro_wide") and len(s["city_layer_ids"]) < 2:
            errors.append(where + ": macro view requires at least two explicit city layers")
        ids(s["lighting"]["light_ids"], lights, where + " lights")
        if s["lighting"]["scatter"] == "thin" and not s["lighting"]["scatter_cause"]:
            errors.append(where + ": thin scattering needs an explicit medium/cause and registered source")
        if re.search(r"无源|迷幻彩雾|unknown|unspecified", s["lighting"]["shadow_direction"], re.I):
            errors.append(where + ": shadow direction undefined")
        if set(s["colossus_state"]) != set(s["colossus_ids"]):
            errors.append(where + ": explicit colossus state must match visible IDs")
        if set(s["city_state"]) != set(s["city_layer_ids"]):
            errors.append(where + ": explicit city layer state must match visible IDs")

        def changed(kind, entity, field, old, new):
            return any(d["entity_type"] == kind and d["entity_id"] == entity and d["field"] == field and d["from"] == old and d["to"] == new for d in s["declared_changes"])

        for cid, state in s["colossus_state"].items():
            if cid not in colossi:
                continue
            expected = last_structure.get(cid, colossi[cid]["structure_anchors"])
            if set(state) != set(colossi[cid]["structure_anchors"]):
                errors.append(where + ": missing/extra structural anchors " + cid)
            for field, value in state.items():
                if field in expected and value != expected[field] and not changed("colossus", cid, field, expected[field], value):
                    errors.append(where + ": undeclared structural drift " + cid + "." + field)
            last_structure[cid] = state
        for lid, state in s["city_state"].items():
            if lid not in layers:
                continue
            expected = last_city.get(lid, {k: layers[lid][k] for k in ("label", "min_z_m", "max_z_m")})
            if state["max_z_m"] <= state["min_z_m"]:
                errors.append(where + ": invalid visible city altitude " + lid)
            for field, value in state.items():
                if value != expected[field] and not changed("city_layer", lid, field, expected[field], value):
                    errors.append(where + ": undeclared city-layer drift " + lid + "." + field)
            last_city[lid] = state
        for scale in s["scale_references"]:
            cid = scale["colossus_id"]
            if cid not in s["colossus_ids"]:
                errors.append(where + ": scale reference points to nonvisible colossus " + cid)
            if cid in colossi:
                anchors = {x["id"]: x for x in colossi[cid]["scale_anchors"]}
                if scale["anchor_id"] not in anchors:
                    errors.append(where + ": unknown scale anchor " + scale["anchor_id"])
                if scale["intermediate_anchor_id"] is not None and scale["intermediate_anchor_id"] not in anchors:
                    errors.append(where + ": unknown intermediate anchor")
        for cid in s["colossus_ids"]:
            if cid not in colossi:
                continue
            c = colossi[cid]
            anchors = {x["id"]: x for x in c["scale_anchors"]}
            if max(c["dimensions_m"].values(), default=0) >= 100:
                eligible = [a for a in s["scale_references"] if a["colossus_id"] == cid and a["in_same_frame"] and 0.5 <= a["target_area_pct"] <= 2 and anchors.get(a["anchor_id"], {}).get("kind") in ("human", "vehicle")]
                if not eligible:
                    errors.append(where + ": >=100m colossus requires same-frame human/vehicle target area 0.5%-2%")
                if s["vertical_span"] and not any(a["intermediate_anchor_id"] in anchors and anchors[a["intermediate_anchor_id"]]["kind"] in ("building", "platform") and a["vertical_gap_m"] > 0 for a in eligible):
                    errors.append(where + ": vertical span needs an intermediate building/platform and explicit positive vertical gap")
        close = s["photography"]["shot_size"] in ("closeup", "extreme_closeup")
        if close and (not prev or prev["photography"]["shot_size"] not in ("wide", "macro_wide")):
            warnings.append(where + ": closeup lacks immediate prior macro context")
        pos = plan["shots"].index(s)
        if close and (pos == len(plan["shots"]) - 1 or plan["shots"][pos + 1]["photography"]["shot_size"] not in ("wide", "macro_wide")):
            errors.append(where + ": isolated closeup must return to macro space in the next shot")
        if len(s["cameras"]) > 1:
            if not s["multi_camera_note"] or any(c["switch_trigger"] is None for c in s["cameras"][1:]):
                errors.append(where + ": multi-camera design needs narrative triggers and a non-guarantee note")
            warnings.append(where + ": model-controlled internal cuts are not guaranteed; split into tasks for exact editing")
        index(s["cameras"], where + " cameras", errors)
        binding_ids = [b["id"] for b in s["reference_bindings"]]
        ids(binding_ids, refs, where + " reference bindings")
        if plan["schema_version"] == VERSION and pair_ready(plan) and s["route"] != "reuse_existing":
            if s["route"] != "multi_reference" or tuple(binding_ids) != PAIR:
                errors.append(where + ": 锁定项目只接受原双图，不能换成无图或其他参考")
        if plan["schema_version"] == VERSION and s["route"] == "multi_reference" and set(PAIR).intersection(binding_ids):
            if tuple(binding_ids[:2]) != PAIR or [b["use"] for b in s["reference_bindings"][:2]] != ["structure","scene"]:
                errors.append(where + ": 先巨物结构，后城市环境，缺一不可")
            if any(b["role"] != refs.get(b["id"],{}).get("responsibility") for b in s["reference_bindings"][:2]):
                errors.append(where + ": 双图职责与项目不一致")
        if plan["schema_version"] == VERSION and s["route"] == "multi_reference":
            if re.search(r"\[fictional\]|\[known\]|同画幅参照=|(?:True|False|None)\b|target_area_pct|MID_BUILDING|API精确|科学证明|人工核对|验证通过", prompt_for(plan,s) if not errors else s["prompt"]):
                errors.append(where + ": 模型提示词混入内部说明或校验字段")
        if s["route"] == "multi_reference":
            if not 1 <= len(binding_ids) <= 9:
                errors.append(where + ": multi-reference requires 1-9 refer_image inputs")
            if any(s["frame_inputs"].values()):
                errors.append(where + ": multi-reference cannot mix first/last frames")
            tokens = re.findall(r"@([A-Za-z][A-Za-z0-9_-]*)", s["prompt"])
            if list(dict.fromkeys(tokens)) != binding_ids:
                errors.append(where + ": @id mentions must exactly match bound reference IDs")
            for rid in binding_ids:
                if rid in refs and refs[rid]["availability"] != "provided":
                    warnings.append(where + ": bound reference " + rid + " has no actual file; execution blocked")
        elif s["route"] == "first_last_frame":
            if not s["frame_inputs"]["first_id"] or binding_ids:
                errors.append(where + ": first-frame route requires first_id and no reference-image mixing")
            for fid in s["frame_inputs"].values():
                if fid and fid not in refs:
                    errors.append(where + ": unknown frame reference " + fid)
                elif fid and refs[fid]["availability"] != "provided":
                    warnings.append(where + ": no actual first/last-frame file; execution blocked")
            if re.search(r"@[A-Za-z]", s["prompt"]):
                errors.append(where + ": @id is reserved for multi-reference route")
        else:
            if binding_ids or any(s["frame_inputs"].values()) or re.search(r"@[A-Za-z]", s["prompt"]):
                errors.append(where + ": non-reference route cannot contain frame inputs, bindings or @id")
        media = path_check(s["media"]["path"], where + " media", s["media"]["path"] is not None or s["route"] == "reuse_existing" or s["qc"]["status"] in ("passed", "failed"))
        if s["media"]["sha256"] and media and media.is_file() and sha(media) != s["media"]["sha256"]:
            errors.append(where + ": media SHA-256 mismatch")
        if s["qc"]["status"] in ("passed", "failed"):
            ep = path_check(s["qc"]["evidence_path"], where + " human QC evidence", True)
            if not s["qc"]["evidence_sha256"]:
                errors.append(where + ": human QC evidence hash required")
            elif ep and ep.is_file():
                if sha(ep) != s["qc"]["evidence_sha256"]:
                    errors.append(where + ": human QC evidence hash mismatch")
                try:
                    form = load(ep)
                    errors.extend(check_form(form, s, base))
                    if s["qc"]["status"] == "passed" and any(v != "passed" for v in form.get("checks", {}).values()):
                        errors.append(where + ": cannot mark passed with failed/not_run human checks")
                except (PlanError, ValueError, OSError) as e:
                    errors.append(where + ": unreadable human evidence " + str(e))
        elif s["qc"]["evidence_path"] is not None or s["qc"]["evidence_sha256"] is not None:
            errors.append(where + ": unreviewed status cannot pretend to have passed evidence")
        prev = s
    if not math.isclose(cursor, plan["spec"]["target_duration_s"], abs_tol=1e-6) or not math.isclose(sum(s["duration_s"] for s in plan["shots"]), cursor, abs_tol=1e-6):
        errors.append("timeline: total shot duration does not equal target duration")
    if not any(s["photography"]["shot_size"] in ("wide", "macro_wide") for s in plan["shots"]):
        errors.append("timeline: macro world view required")
    if plan["recommendation"]["pilot_shot_id"] not in shots:
        errors.append("recommendation: unknown pilot shot")
    if plan["spec"]["post_4k_requested"]:
        warnings.append("4K is an explicit post-production request, not native model resolution or detail")
    return {"valid": not errors, "errors": errors, "warnings": warnings,
        "shot_count": len(plan["shots"]), "total_duration_s": sum(s["duration_s"] for s in plan["shots"]),
        "qc_counts": {k: sum(s["qc"]["status"] == k for s in plan["shots"]) for k in ("not_run", "needs_review", "passed", "failed")},
        "qc_scope": "Checks schema, plan consistency and integrity of human evidence only; does not judge generated pixels, physics, sound or playability."}


FORM_SCHEMA = obj({"shot_id": IDENT, "reviewer": text(), "reviewed_at": text(), "human_confirmed": enum(True),
    "media_path": text(), "media_sha256": text(),
    "checks": obj({k: enum("passed", "failed", "not_run") for k in CHECKS}), "notes": text()})


def check_form(form, shot, base):
    errors = shape(FORM_SCHEMA, form, "human QC")
    if errors:
        return errors
    if form["human_confirmed"] is not True:
        errors.append("human QC: explicit human_confirmed true required")
    if form["shot_id"] != shot["id"]:
        errors.append("human QC: wrong shot id")
    if form["media_path"] != shot["media"]["path"] or form["media_sha256"] != shot["media"]["sha256"]:
        errors.append("human QC: evidence must bind exact current media path and hash")
    try:
        stamp = dt.datetime.fromisoformat(form["reviewed_at"].replace("Z", "+00:00"))
        if stamp.tzinfo is None or stamp > dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=5):
            errors.append("human QC: timestamp must include timezone and not be in the future")
        p = local(base, form["media_path"])
        if not p.is_file() or sha(p) != form["media_sha256"]:
            errors.append("human QC: missing/mismatched actual media file")
    except (ValueError, PlanError, OSError):
        errors.append("human QC: invalid timestamp or local media")
    return errors


def require(plan, base):
    result = lint(plan, base)
    if not result["valid"]:
        raise PlanError("Invalid storyboard:\n" + "\n".join(result["errors"]))
    return result


def select(plan, sid):
    for s in plan["shots"]:
        if s["id"] == sid:
            return s
    raise PlanError("Unknown shot: " + sid)


def patched(plan, sid, patch):
    if not isinstance(patch, dict) or not patch:
        raise PlanError("Patch must be a nonempty JSON object of complete top-level shot fields")
    forbidden = {"id", "version", "qc", "media"}
    unknown = set(patch) - set(SHOT["properties"])
    if unknown or set(patch) & forbidden:
        raise PlanError("Patch cannot alter identity/version/QC/media or unknown fields: " + ",".join(sorted(unknown | (set(patch) & forbidden))))
    out = copy.deepcopy(plan)
    shot = select(out, sid)
    shot.update(copy.deepcopy(patch))
    return out


def impact(plan, sid, patch, base):
    candidate = patched(plan, sid, patch)
    original = select(plan, sid)
    fields = sorted(k for k, v in patch.items() if original[k] != v)
    if not fields:
        raise PlanError("Patch has no changes")
    position = next(i for i, s in enumerate(plan["shots"]) if s["id"] == sid)
    affected = {sid}
    reasons = {sid: ["edited fields: " + ", ".join(fields)]}
    temporal = set(fields) & {"start_s", "duration_s", "end_s", "start_state", "end_state", "continuity_note"}
    spatial = set(fields) & {"reference_bindings","route","colossus_state", "city_state", "declared_changes", "colossus_ids", "city_layer_ids", "lighting", "scale_references"}
    composition = set(fields) & {"photography", "cameras", "multi_camera_note"}
    if temporal or composition:
        for i in (position - 1, position + 1):
            if 0 <= i < len(plan["shots"]):
                neighbour = plan["shots"][i]["id"]
                affected.add(neighbour)
                reasons.setdefault(neighbour, []).append("check state/timing/macro return at cut")
    if spatial:
        for s in plan["shots"]:
            if s["id"] != sid and (set(s["colossus_ids"]) & set(original["colossus_ids"]) or set(s["city_layer_ids"]) & set(original["city_layer_ids"])):
                affected.add(s["id"])
                reasons.setdefault(s["id"], []).append("shared structural/city/light/scale continuity; manual dependency review only")
    review = lint(candidate, base)
    return {"base_version": plan["version"], "shot_id": sid, "changed_fields": fields,
        "impact_shot_ids": [s["id"] for s in plan["shots"] if s["id"] in affected], "reasons": reasons,
        "candidate_validation": review, "other_qc_preserved": True,
        "action": "Only edited shot is invalidated on revision. Other passed records are preserved, not automatically re-approved; inspect dependency risks before reuse."}


def same_directory(source, output):
    if Path(source).resolve().parent != Path(output).resolve().parent:
        raise PlanError("Versioned project output must remain in the same project directory to preserve relative asset paths")


def revision(plan, sid, patch, reason, base):
    info = impact(plan, sid, patch, base)
    out = patched(plan, sid, patch)
    out["version"] += 1
    s = select(out, sid)
    s["version"] += 1
    s["qc"] = {"status": "not_run", "evidence_path": None, "evidence_sha256": None}
    # Existing media belongs to previous prompt/version. Leave original file on disk.
    s["media"] = {"path": None, "sha256": None, "task_id": None}
    out["revision_history"].append({"version": out["version"], "base_version": plan["version"],
        "shot_id": sid, "reason": reason, "changed_fields": info["changed_fields"],
        "impact_shot_ids": info["impact_shot_ids"], "recorded_at": now()})
    require(out, base)
    return out, info


def design_hash(plan, rid):
    return hashlib.sha256(image_prompts(plan)[rid].encode()).hexdigest()


def pair_ready(plan):
    refs = {r["id"]: r for r in plan["references"]}
    return all(refs.get(k,{}).get("lock") and refs[k]["availability"]=="provided" for k in PAIR)


def export(plan, project_path, destination):
    base = Path(project_path).resolve().parent
    report = require(plan, base)
    dest = Path(destination)
    if dest.exists() or dest.is_symlink() or ".." in dest.parts:
        raise PlanError("Export requires a new directory; never merge or overwrite")
    if base == dest.resolve():
        raise PlanError("Export directory cannot replace project directory")
    # Compute every deliverable before creating output directory.
    facts = "# 世界观事实卡\n\n已知/推测/虚构/未知分列；未确认事项不成为永久事实。\n\n"
    for f in plan["world"]["facts"]:
        facts += f"## {f['id']} [{f['classification']}] {'已确认' if f['confirmed'] else '待确认'}\n{f['claim']}\n\n来源：{', '.join(f['source_ids'])}；边界：{f['limitation']}\n\n"
    facts += "## 来源注册\n" + "\n".join(f"- {s['id']}：{s['label']}；{s['kind']}；定位={s['locator']}；确认={s['confirmed']}" for s in plan["sources"]) + "\n"
    cards = "# 结构与尺度卡\n\n设定与构图目标，不是像素测量或科学证明。\n\n"
    for c in plan["colossi"]:
        cards += f"## {c['id']} {c['label']}\n尺寸（米）：{json.dumps(c['dimensions_m'], ensure_ascii=False)}\n\n结构锚点：{json.dumps(c['structure_anchors'], ensure_ascii=False)}\n\n尺度锚点：{json.dumps(c['scale_anchors'], ensure_ascii=False)}\n\n"
    cards += "## 城市层级\n" + "\n".join(f"- {l['id']} {l['label']}：{l['min_z_m']:g}–{l['max_z_m']:g}米" for l in plan["city_layers"]) + "\n"
    board = f"# {plan['title']}｜分镜 v{plan['version']}\n\n总计划{plan['spec']['target_duration_s']:g}秒；未生成。\n\n"
    qc = "# 人工验收表\n\n自动输出不代表验收通过。实际图像、播放、声音和尺度均须人工检查；无素材记 not_run。\n\n|镜头|当前QC|检查项|证据|\n|---|---|---|---|\n"
    prompts = "# 逐镜提示词\n\n镜头时长单独传入。带 @ 的职责行按图片顺序排列，缺图或未审时只供预览。\n\n"
    tasks = []
    refs = {r["id"]: r for r in plan["references"]}
    images = []
    img_md = "# 参考图制作单 · 先分别审图，再制作镜头\n\n"
    for rid, copy_text in image_prompts(plan).items():
        if not any(rid in [b["id"] for b in s["reference_bindings"]] for s in plan["shots"]):
            continue
        stage = "locked" if refs[rid].get("lock") else ("review" if refs[rid]["availability"]=="provided" else "needs_image")
        images.append(dict(id=rid, prompt=copy_text, role=refs[rid]["responsibility"], stage=stage,
                           model="kling-4.0", resolution="2k", aspect_ratio="16:9", n=1, paid_approval="not_requested"))
        img_md += f"## {rid} · {stage} · 16:9 · 2K\n\n{copy_text}\n\n"
    for s in plan["shots"]:
        mood, light = s["emotion"], s["lighting"]
        moves = " → ".join((x["switch_trigger"] or "") + x["angle"]+"，"+x["movement"] for x in s["cameras"])
        board += (f"## {s['id']} {s['title']}｜{s['start_s']:g}–{s['end_s']:g} 秒\n\n{s['scene']}。{s['story_beat']}\n\n"
                  f"- 主动作　{s['main_action']}\n- 起止　{s['start_state']} → {s['end_state']}\n"
                  f"- 情绪　{mood['from']} → {mood['to']}\n- 摄影　{moves}\n"
                  f"- 光影　{light['shadow_direction']}，{light['edge']}\n\n")
        prompts += f"## {s['id']} {s['title']} · {s['duration_s']:g} 秒\n```text\n" + prompt_for(plan, s) + "```\n\n"
        qc += f"|{s['id']}|{s['qc']['status']}|{'；'.join(s['human_qc_items'])}|{s['qc']['evidence_path'] or '未运行'}|\n"
        bound = [refs[b["id"]] for b in s["reference_bindings"]]
        frames = [refs[f] for f in s["frame_inputs"].values() if f]
        missing = [r["id"] for r in bound + frames if r["availability"] != "provided"]
        tasks.append({"shot_id": s["id"], "shot_version": s["version"], "route": s["route"],
            "generation_needed": s["route"] != "reuse_existing", "model_family": "Video4.5", "duration_s": s["duration_s"],
            "resolution": "1080p", "mode": "director", "aspect_ratio": "16:9",
            "references": [{"id": b["id"], "role": b["role"], "local_path": refs[b["id"]]["local_path"]} for b in s["reference_bindings"]],
            "frame_inputs": {k: refs[v]["local_path"] if v else None for k, v in s["frame_inputs"].items()},
            "reference_gate": ("blocked_missing_files" if missing else
                "blocked_review" if set(PAIR).intersection(b["id"] for b in s["reference_bindings"]) and not pair_ready(plan)
                else "preview_only"),
            "missing_reference_ids": missing, "prompt": prompt_for(plan, s), "sound_intent": s["sound_intent"],
            "audio_assets": [a for a in plan["audio_assets"] if a["id"] in s["sound_intent"]["provided_audio_ids"]],
            "existing_media": s["media"], "manual_qc_status": s["qc"]["status"],
            "paid_approval": "not_requested", "execution_status": "not_run", "task_id": None})
    handoff = {"schema_version": VERSION, "project_id": plan["project_id"], "project_version": plan["version"],
        "plan_only": True, "reference_images":images, "validation": report, "project_directory": str(base), "tasks": tasks,
        "contract": {"task_seconds": "3-45", "default_video": "5s / 1080p / director / 16:9", "selected_task_durations_are_explicit_overrides": True,
            "video_routes": "flat4.5 text / first-last frames / 1-9 refer_image; never mix first-frame and reference-image routes",
            "image": "Review and lock K_REF then C_REF before video. Reuse reviewed inputs or create each missing image with Image4.0, 2k.",
            "recovery": "Resume original task with GET /tasks and execution-layer persisted state; never re-submit to recover",
            "audio": "No reliable sound switch; strip_local means local post-processing only. Optional separate official-voice TTS; no music generation, cloning, lip sync or automatic millisecond sync.",
            "delivery": "50s film is multiple tasks plus local assembly. Verify actual 1080p/24fps file, not native 4K. FFmpeg availability must be checked by execution layer.",
            "approval": "This export does not authorize upload or paid generation. On explicit production request, execution layer must preview each prompt/input/parameters/task count/price and obtain fresh approval.",
            "scope": "This is a handoff manifest, not an API payload or a successful generation record."}}
    guide = "# 执行交接\n\n双图流程先看 reference-images.md。分别核对巨物和环境，锁定后再导出。缺图或未审不执行视频。只做方案可到此停止。先建议代表性主镜小样，人工确认尺度/结构/光源后继续原短片；用户拒绝、忽略或只查单即停止推荐，不扩成通用全能任务。\n\n" + "\n".join("- " + v for v in handoff["contract"].values() if isinstance(v, str)) + "\n\n未执行：账号检查、上传、图片/视频/TTS生成、实际播放QC、混音和拼接。\n"
    contents = {"reference-images.md":img_md, "storyboard.md": board, "world-facts.md": facts, "structure-scale.md": cards,
        "prompts.md": prompts, "human-qc.md": qc, "execution-handoff.md": guide,
        "execution-handoff.json": dump(handoff), "validation.json": dump(report)}
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.mkdir()
    for name, content in contents.items():
        exclusive(dest / name, content, True)
    return {"export_directory": str(dest.resolve()), "files": list(contents), "file_count": len(contents), "generation_tasks_submitted": 0}


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--version", action="version", version=VERSION)
    sub = p.add_subparsers(dest="command", required=True)
    init = sub.add_parser("init", help="Create one of three proposed direction plans")
    init.add_argument("--direction", choices=("peng_city_shadow", "orbital_megastructure", "user_colossus"), required=True)
    init.add_argument("--output", required=True)
    schema = sub.add_parser("schema", help="Write exact JSON schema without overwriting")
    schema.add_argument("--output", required=True)
    for name in ("validate", "export", "impact", "revision", "qc-record"):
        x = sub.add_parser(name)
        x.add_argument("project")
        if name == "validate":
            x.add_argument("--report")
        else:
            x.add_argument("--output", required=True)
        if name in ("impact", "revision", "qc-record"):
            x.add_argument("--shot", required=True)
        if name in ("impact", "revision"):
            x.add_argument("--patch", required=True)
        if name == "revision":
            x.add_argument("--reason", required=True)
        if name == "qc-record":
            x.add_argument("--form", required=True)
    return p


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if args.command == "schema":
            exclusive(args.output, SCHEMA)
            result = {"schema": args.output}
        elif args.command == "init":
            # Import only the local template module, no service libraries.
            from directions import make_plan
            plan = make_plan(args.direction)
            require(plan, Path(args.output).resolve().parent)
            exclusive(args.output, plan)
            result = {"project": args.output, "direction": args.direction, "status": "proposed_not_generated"}
        else:
            plan = load(args.project)
            base = Path(args.project).resolve().parent
            if args.command == "validate":
                result = lint(plan, base)
                if args.report:
                    exclusive(args.report, result)
                print(dump(result), end="")
                return 0 if result["valid"] else 2
            require(plan, base)
            if args.command == "export":
                result = export(plan, args.project, args.output)
            elif args.command == "impact":
                result = impact(plan, args.shot, load(args.patch), base)
                exclusive(args.output, result)
            elif args.command == "revision":
                if not args.reason.strip():
                    raise PlanError("Revision reason must be nonempty")
                same_directory(args.project, args.output)
                out, info = revision(plan, args.shot, load(args.patch), args.reason, base)
                exclusive(args.output, out)
                result = {"project": args.output, "project_version": out["version"], "impact": info, "generation_tasks_submitted": 0}
            else:
                same_directory(args.project, args.output)
                shot = select(plan, args.shot)
                form = load(args.form)
                form_errors = check_form(form, shot, base)
                if form_errors:
                    raise PlanError("Invalid human QC form:\n" + "\n".join(form_errors))
                if any(v == "not_run" for v in form["checks"].values()):
                    raise PlanError("QC record needs all six human checks run; incomplete review cannot be passed")
                evidence = Path(args.form).resolve()
                if base not in evidence.parents:
                    raise PlanError("Human QC evidence must be within the project directory")
                out = copy.deepcopy(plan)
                out["version"] += 1
                s = select(out, args.shot)
                s["qc"] = {"status": "passed" if all(v == "passed" for v in form["checks"].values()) else "failed",
                    "evidence_path": str(evidence.relative_to(base)), "evidence_sha256": sha(evidence)}
                require(out, base)
                exclusive(args.output, out)
                result = {"project": args.output, "qc_status": s["qc"]["status"], "scope": "Records explicit human review evidence only; not automatic image approval"}
        print(dump(result), end="")
        return 0
    except (PlanError, OSError, ValueError, KeyError, TypeError) as e:
        print(dump({"error": str(e), "generation_tasks_submitted": 0}), end="", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
