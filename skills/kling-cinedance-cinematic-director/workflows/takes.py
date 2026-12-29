#!/usr/bin/env python3
"""离线版本对比与明确选片。只读取已挂接原件；不提交任务、不写原单、不代签验收。"""
import argparse
import copy
from contextlib import contextmanager
from html import escape
import json
from pathlib import Path
import re
import sys

import cinema as c


FIELDS = {"prompt": "提示词", "duration": "时长", "generation": "生成设置或参考图",
          "dialogue": "对白", "continuity": "连戏设计", "requires_accepted_shots": "前置镜头"}
NINE = dict(zip(c.NINE, ("语境", "画面规格", "调度", "景别与镜头", "运镜", "动作", "物理", "灯光", "声音")))
ERRORS = (ValueError, OSError, TypeError, AttributeError, KeyError, IndexError, OverflowError)


@contextmanager
def check(message):
    """Don't leak paths, FFmpeg logs, original requests, or account records into a report."""
    try:
        yield
    except ERRORS:
        raise ValueError(message) from None


def catalog(plan, rt, sid):
    c.require(rt["project_id"] == plan["project_id"] and rt["schema_version"] == c.VERSION
              and rt["plan_sha256"] == c.digest(plan), "项目或计划已变更")
    source = c.selected(plan, sid)
    current = rt["shots"].get(sid, {"revision": source["revision"]})
    entries = [current] + [h["previous"] for h in reversed(rt["history"]) if h.get("shot") == sid
                           and h.get("event") in ("revision", "attachment_replaced", "restore")]
    # A repeated restore may archive the identical attachment again. Never collapse by
    # revision alone: even the same video may have several distinct original orders.
    result = {}
    snapshot = c.digest(rt)
    for entry in entries:
        rev = entry["revision"]
        c.require(type(rev) is int and rev >= 1, "存档版本号无效")
        identity = c.digest([snapshot, sid, rev, entry.get("patch", {}), entry.get("attachment")])
        result.setdefault(identity, entry)
    codes = [key[:12] for key in result]
    c.require(len(set(codes)) == len(codes), "片号冲突，停止选片")
    return dict(zip(codes, result.values()))


def with_take(plan, rt, sid, entry):
    """Try the historical cumulative patch against today's other shots, not yesterday's."""
    with check("历史镜头与当前计划、连戏或依赖关系不兼容"):
        patch = entry.get("patch", {})
        c.require(isinstance(patch, dict) and set(patch) <= set(FIELDS) | {"nine"}, "非法修订")
        shot_entry = {"revision": entry["revision"], "patch": patch, "attachment": entry.get("attachment"), "qc": None}
        trial = dict(rt, shots={**rt["shots"], sid: shot_entry})
        current = c.effective_plan(plan, trial)
    return current, trial


def verify_original(current, rt, sid, base):
    a = rt["shots"][sid].get("attachment")
    c.require(isinstance(a, dict), "未挂接原片，不能复用")
    with check("原片缺失、路径不安全或内容已变化"):
        media = c.local_file(a["media"], base)
        c.require(c.file_hash(media) == a["media_sha256"], "原片指纹不符")
    with check("原单缺失、路径不安全或内容已变化"):
        state = c.local_file(a["state"], base)
        c.require(c.file_hash(state) == a["state_sha256"], "原单指纹不符")
    with check("版本、工单规格或参考素材与存档不符"):
        c.verify_attached(current, rt, sid, base)
    with check("原请求、回执、挂接证据或完整解码未通过，请复核原记录及本地 FFmpeg"):
        shot = c.selected(current, sid)
        fresh = c.verify_bridge(current, shot, base, state, media, a["bridge_evidence"])
        # verify_bridge returns a new inspection timestamp. Never substitute it for
        # the actual historical attachment, even after a successful recheck.
        c.require(a.get("attached_at") and all(a.get(k) == v for k, v in fresh.items()
                                              if k not in ("attached_at", "limits")), "与历史挂接不符")
    return a


def dependencies(current, rt, sid, base):
    needed = set(c.selected(current, sid).get("requires_accepted_shots", []))
    for s in reversed(current["shots"]):
        if s["id"] in needed:
            needed.update(s.get("requires_accepted_shots", []))
    for s in current["shots"]:
        dep = s["id"]
        if dep in needed:
            with check("前置镜头 " + dep + " 的原片、验收或依赖待复核"):
                c.require(not rt["shots"][dep].get("dependency_review_needed"), "上游变更")
                c.require_qc(current, rt, dep, base)
                verify_original(current, rt, dep, base)


def preview(a, destination):
    # Render self-contained local H.264 proxies, never HTML paths into private media
    # directories. Strip source metadata and never overwrite an existing proxy.
    with check("对比副本制作或核验失败，请核对本地 FFmpeg 和文件"):
        c.ffmpeg(["-protocol_whitelist", "file,pipe", "-i", a["media"], "-map", "0:v:0", "-map", "0:a:0?",
                  "-map_metadata", "-1", "-map_chapters", "-1", "-vf",
                  "scale='min(960,iw)':'min(960,ih)':force_original_aspect_ratio=decrease:force_divisible_by=2,setsar=1",
                  "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ac", "2",
                  "-movflags", "+faststart", "-n", str(destination)])
        m = c.probe(destination)
        c.require(abs(m["duration"] - a["measured"]["duration"]) < 0.35 and
                  m["has_audio"] == a["measured"]["has_audio"] and
                  c.file_hash(a["media"]) == a["media_sha256"], "预览与来源不符")


def design_notes(shot):
    # Brief directions help viewers locate changes. Never emit the prompt, raw
    # evidence, or paths. Only show ordinary short, plain-language directions.
    notes = []
    for key in ('camera', 'action'):
        line = shot['nine'][key].strip()
        if re.fullmatch(r'[\w\s，。、：；！？“”‘’（）°.,;!?()\-]{1,120}', line) and not re.search(r'[\w.-]{36,}', line):
            notes.append(NINE[key] + '：' + line)
    return notes


def differences(shot, active, a, active_attachment):
    changes = [label for key, label in FIELDS.items() if shot.get(key) != active.get(key)]
    changes.extend(label for key, label in NINE.items() if shot["nine"][key] != active["nine"][key])
    if active_attachment and a:
        if a["media_sha256"] != active_attachment.get("media_sha256"):
            changes.append("原片不同")
        elif a["state_sha256"] != active_attachment.get("state_sha256"):
            changes.append("同片不同原单")
    return changes


PAGE = '''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; media-src file:; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>镜头对比</title>
<style>
body{margin:4vw;background:#12151b;color:#edf2f6;font:16px/1.55 system-ui,sans-serif}
main{display:flex;gap:1em;overflow-x:auto;padding-bottom:1em}article{flex:0 0 clamp(300px,40vw,650px);padding:1em;background:#212633;border-radius:14px}
video,.empty{background:#090b11;width:100%;aspect-ratio:16/10;object-fit:contain;display:block}
.empty{display:grid;place-items:center}h2{margin:0 0 .5em}small,p{color:#b8c5d1}b{color:#76e6ce}.blocked{color:#ffc084}
</style></head><body>'''


def render(sid, rows):
    html = [PAGE, '<h1>' + escape(sid) + ' · 镜头对比</h1>',
            '<p>横向滚动查看各版，分别点播放，听声时请暂停另一版。对比用的是本地副本，变化按工单标出，并非画面判断。</p>',
            '<p>选好后在对话里说“用哪一镜的哪一版”。同版有多条，请带上片号。复用不重拍，仍需看听和接点复核。</p><main>']
    for row in rows:
        title = ('当前 · ' if row['current'] else '') + row['version']
        html.append('<article><h2>' + escape(title) + '</h2><small>片号 ' + escape(row['take']) + '</small>')
        if row.get('preview'):
            html.append('<video controls playsinline preload="metadata" src="' + escape(row['preview']) + '"></video>')
            html.append('<p>' + escape(row['details']) + '</p>')
        else:
            html.append('<div class="empty">暂无可核验预览</div>')
        if row['available']:
            html.append('<b>可用 · 不代表验收通过</b>')
        else:
            html.append('<b class="blocked">不可用 · ' + escape(row['reason']) + '</b>')
        if not row['current'] and 'changes' in row:
            html.append('<p>与当前相比：' + escape('、'.join(row['changes']) or '工单设计相同') + '</p>')
        if row.get('design'):
            html.append('<p>本版设计（非实拍判断）</p>' + '<br>'.join(escape(line) for line in row['design']))
        html.append('</article>')
    return ''.join(html) + '</main></body></html>\n'


def versions(plan, rt, sid, base, out):
    choices = catalog(plan, rt, sid)
    active = c.selected(c.effective_plan(plan, rt), sid)
    active_attachment = rt['shots'].get(sid, {}).get('attachment')
    dest = Path(out).absolute()
    c.require(not dest.exists() and not any(p.is_symlink() for p in (dest, *dest.parents)), "请指定全新的非链接目录")
    dest.mkdir(parents=True, mode=0o700, exist_ok=False)
    rows = []
    for i, (code, entry) in enumerate(choices.items()):
        row = {"version": "V%d" % entry["revision"], "take": code, "current": i == 0, "available": False}
        rows.append(row)
        try:
            current, trial = with_take(plan, rt, sid, entry)
            shot = c.selected(current, sid)
            row["design"] = design_notes(shot)
            row["changes"] = differences(shot, active, None, None)
            a = verify_original(current, trial, sid, base)
            row["changes"] = differences(shot, active, a, active_attachment)
            m = a["measured"]
            row["details"] = "原片 %.2f 秒 · %d × %d · %s" % (m["duration"], m["width"], m["height"],
                                                               "有音轨" if m["has_audio"] else "无音轨")
            name = "take-" + code + ".mp4"
            preview(a, dest / name)
            row["preview"] = name
            dependencies(current, trial, sid, base)
            row["available"] = True
        except ValueError as exc:
            row["reason"] = str(exc)
    page = dest / "index.html"
    with page.open("x", encoding="utf-8") as f:
        f.write(render(sid, rows))
    return {"status": "versions", "shot": sid, "html": str(page), "versions": rows,
            "generation_tasks": 0, "network_requests": 0}


def restore(plan, rt, sid, base, version, take, confirm=False):
    c.require(confirm is True, "须用户明确指定镜头和版本，同版多条还须指定片号")
    choices = catalog(plan, rt, sid)
    c.require(take in choices and "V%d" % choices[take]["revision"] == version,
              "版本与片号不匹配或对比页已过期，请重新比对，不能猜选")
    c.require(take != next(iter(choices)), "已经是当前片段，不重复切换")
    current, trial = with_take(plan, rt, sid, choices[take])
    verify_original(current, trial, sid, base)
    dependencies(current, trial, sid, base)
    # Stage all writes in memory. Keep all original records, including the outgoing
    # shot's QC; the incoming original is identical but gets no inherited pass.
    updated = copy.deepcopy(trial)
    updated["history"].append({"event": "restore", "shot": sid, "at": c.now(), "take": take,
                               "revision": choices[take]["revision"], "previous": copy.deepcopy(rt["shots"][sid])})
    c.invalidate_edges(current, updated, sid, "复用历史版本，重新检查接点: " + sid + " " + version)
    affected = {sid}
    downstream = []
    for i, s in enumerate(current["shots"]):
        if set(s.get("requires_accepted_shots", [])) & affected:
            affected.add(s["id"])
            downstream.append(s["id"])
            updated["shots"].setdefault(s["id"], {"revision": s["revision"]})["dependency_review_needed"] = sid
            # Even across a scene boundary the dependent shot's incoming junction
            # must be rechecked. A flag alone does not block assembly of an old cut.
            key = current["shots"][i - 1]["id"] + "->" + s["id"]
            edge = updated["edges"].get(key)
            if edge and edge.get("result") != "invalidated":
                reason = "前置镜头已切换: " + sid + " " + version
                updated["history"].append({"event": "edge_invalidated", "edge": key, "previous": edge,
                                           "reason": reason, "at": c.now()})
                updated["edges"][key] = {"result": "invalidated", "reason": reason}
    rt.update(updated)
    return {"status": "restored", "shot": sid, "revision": choices[take]["revision"], "take": take,
            "visual_qc": "required", "junctions": "recheck", "dependency_review_needed": downstream,
            "generation_tasks": 0, "network_requests": 0}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    for name in ("versions", "restore"):
        p = modes.add_parser(name, allow_abbrev=False)
        for key in ("plan", "runtime", "shot"):
            p.add_argument("--" + key, required=True)
        if name == "versions":
            p.add_argument("--out", required=True, help="新建对比目录，含 index.html 和本地预览")
        else:
            p.add_argument("--version", required=True, help="例如 V2")
            p.add_argument("--take", required=True, help="本次对比页的片号")
            p.add_argument("--confirm", action="store_true", help="仅在用户已明确选定后传入")
    args = parser.parse_args(argv)
    try:
        planfile = c.local_file(args.plan, '.')
        runtime = c.local_file(args.runtime, '.')
        c.require(not planfile.samefile(runtime), "计划与运行记录不能是同一文件")
        plan = c.read_json(planfile)
        c.validate(plan)
        rt = c.runtime_for(plan, runtime)
        if args.mode == "versions":
            result = versions(plan, rt, args.shot, planfile.parent, args.out)
        else:
            before = c.digest(rt)
            result = restore(plan, rt, args.shot, planfile.parent, args.version, args.take, args.confirm)
            c.require(c.digest(c.read_json(runtime)) == before and c.digest(c.read_json(planfile)) == c.digest(plan),
                      "核验期间项目已变化，请重新对比")
            c.save_runtime(runtime, rt)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except ERRORS as exc:
        print(json.dumps({"status": "blocked", "error": str(exc), "network_requests": 0,
                          "generation_tasks": 0}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
