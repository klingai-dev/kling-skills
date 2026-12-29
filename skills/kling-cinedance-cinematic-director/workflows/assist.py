#!/usr/bin/env python3
"""离线辅助审片：从当前挂接生成任务、校验观察、导出待人工复核的报告。不写 runtime。"""
import argparse
import json
import math
from pathlib import Path
import re
import sys
import tempfile

import cinema as c
from cinema import require


QUESTIONS = {
    "角色": "脸部轮廓、发型和辨识特征是否稳定？未见定稿参考，不判断是否同一人。",
    "服装": "领口、袖口、纹理和穿戴状态在转身或接点有无突变？区分光色变化。",
    "手部": "放大可见手指和接触面，核对左右手、抓握、遮挡与穿插。",
    "动作": "对照起势、接触、受力和收势，检查前后镜是否重复、跳步或反向。",
    "道具": "数量、指向、所处一侧和持有人是否与上一可见状态相符？",
    "视线": "区分目光、身体朝向和屏幕侧，反打时是否仍指向对象？",
    "光线": "比较主光、投影、肤色和亮度，区分有动机的光源变化。",
    "节奏": "回放停顿和落点，核对意图内切镜、黑场和空拍；仅据抽帧不可推断完整节奏。",
}
LIMIT = "仅供人工复核。技术提示不等于画面错误，观察不能代替署名看听、接点验收或授权返修。"
BINDING = ("revision", "spec_sha256", "media_sha256", "state_sha256")
COST = {"network_requests": 0, "generation_tasks": 0}


def number(x):
    return type(x) in (int, float) and math.isfinite(x)


def snapshot(plan, rt, base, sid, recheck=False):
    """Bind just this shot and its two possible junctions; unrelated QC can change."""
    require(rt.get("plan_sha256") == c.digest(plan) and rt.get("project_id") == plan["project_id"],
            "runtime 与原计划不匹配")
    current = c.effective_plan(plan, rt)
    shots = current["shots"]
    i = shots.index(c.selected(current, sid))
    context = {}
    for role, j in (("previous", i - 1), ("current", i), ("next", i + 1)):
        if not 0 <= j < len(shots):
            continue
        shot = shots[j]
        key = shot["id"]
        item = {"shot_id": key, "revision": shot["revision"], "available": False}
        context[role] = item
        if role != "current" and rt["shots"].get(key, {}).get("attachment") is None:
            continue
        a = c.verify_attached(current, rt, key, base)
        if recheck:
            # Never use an arbitrary user-supplied path or a fabricated attachment summary.
            checked = c.verify_bridge(current, shot, base, a["state"], a["media"], a["bridge_evidence"])
            require(all(checked[k] == a[k] for k in BINDING + ("task_id", "output_id", "measured")),
                    key + " 重新核对原单与媒体测量不符")
        m = a["measured"]
        require(m["decoded"] is True and m["file_sha256"] == a["media_sha256"]
                and number(m["duration"]) and abs(m["duration"] - shot["duration"]) <= 0.35,
                key + " 非当前挂接实测时长")
        item.update({k: a[k] for k in BINDING})
        item.update(available=True, attachment_sha256=c.digest(a), media=str(c.local_file(a["media"], base)),
                    duration=m["duration"], cut_seconds=min(shot["duration"], m["duration"]),
                    continuity=shot["continuity"], nine=shot["nine"])
    return context


# FFmpeg PTS relative to the input timeline, not frame number divided by nominal fps.
NUM = r"([-+0-9.eE]+)"


def pts(log):
    # settb=AVTB before showinfo permits exact microseconds; pts_time in logs is rounded.
    rows = re.findall(r"\[Parsed_showinfo_[^\]]+\]\s+n:\s*(\d+)\s+pts:\s*(-?\d+)\s+pts_time:", log)
    times = [int(t) / 1000000 for _, t in rows]
    require(times and all(int(n) == i and number(t) and t >= 0 and (not i or t > times[i-1])
                          for i, ((n, _), t) in enumerate(zip(rows, times))),
            "无法核对视频帧的递增时间戳，停止标点")
    return times


def video_input(item):
    return ["-protocol_whitelist", "file,pipe", "-i", item["media"], "-map", "0:v:0", "-an", "-sn", "-dn"]


def scan(item, target):
    filt = "scale=320:320:force_original_aspect_ratio=decrease:force_divisible_by=2,format=yuv420p,"
    if target:
        filt += "blackdetect=d=0.12:pic_th=0.98:pix_th=0.08,freezedetect=n=-50dB:d=0.8,scdet=t=18,"
    log = c.ffmpeg(video_input(item) + ["-vf", filt + "settb=AVTB,showinfo=checksum=0", "-f", "null", "-"], 300)
    times = pts(log)
    duration = item["duration"]
    require(times[-1] < duration and times[0] < item["cut_seconds"], "帧时间戳超出挂接时长，请核对轨道")
    risks = []

    def add(category, start, end, evidence, suggestion):
        require(0 <= start < duration and start <= end <= duration, "检测时间异常")
        risks.append(dict(category=category, status="技术提示", confidence="中", time_seconds=start,
                          end_seconds=end, evidence=evidence, suggestion=suggestion, shot_id=item["shot_id"]))

    for start, end in re.findall(r"\[(?:Parsed_)?blackdetect[^\]]*\]\s+black_start:" + NUM + r" black_end:" + NUM, log):
        add("近黑画面", float(start), float(end), "近黑面积达到 98%，持续至少 0.12 秒",
            "在原片核对是否设计内淡出、遮挡或意外黑场。")
    frozen = None
    for event, when in re.findall(r"\[(?:Parsed_)?freezedetect[^\]]*\]\s+lavfi.freezedetect.freeze_(start|end): "  + NUM, log):
        if event == "start":
            frozen = float(when)
        elif frozen is not None:
            add("疑似定帧", frozen, float(when), "低变动持续至少 0.8 秒（−50 dB）", "逐帧辨别静止表演与重复画面。")
            frozen = None
    if frozen is not None:
        add("疑似定帧", frozen, times[-1], "低变动持续至少 0.8 秒，至最后取样帧仍未恢复", "核对尾部停顿和出点。")
    for score, when in re.findall(r"\[(?:Parsed_)?scdet[^\]]*\]\s+lavfi.scd.score: " + NUM + r", lavfi.scd.time: " + NUM, log):
        add("画面突变", float(when), float(when), "帧间变化分数 " + score + "（阈值 18）", "回看突变前后，排除有意切镜、闪光或快速运动。")
    return times, sorted(risks, key=lambda x: x["time_seconds"])


def sample(times, cut, role, risks):
    first = 0
    last = max(i for i, t in enumerate(times) if t < cut)
    indices = {first, last}
    if role == "current":
        indices.add(len(times)-1)
        for second in range(1, math.ceil(times[-1])):
            indices.add(min(range(len(times)), key=lambda i: abs(times[i]-second)))
        for r in risks[:8]:
            i = min(range(len(times)), key=lambda n: abs(times[n]-r["time_seconds"]))
            indices.update([max(0, i-1), i, min(i+1, len(times)-1)])
    else:
        indices = {last if role == "previous" else first}
    return sorted(indices), first, last


def extract(root, role, item, times, indices):
    expr = "+".join("eq(n,%d)" % i for i in indices)
    # Reserve a separate band; never paint over the hand, prop, or face under review.
    filt = ("select='" + expr + "',scale=960:720:force_original_aspect_ratio=decrease:force_divisible_by=2,"
            "pad=960:764:(ow-iw)/2:(oh-ih-44)/2,setsar=1,")
    label = "drawtext=text='" + role + "   %{pts} s':fontcolor=white:fontsize=28:x=12:y=726,"
    with tempfile.TemporaryDirectory(dir=root) as td:
        def render(overlay, prefix):
            pattern = str(Path(td) / prefix).replace("%", "%%") + "-%04d.jpg"
            log = c.ffmpeg(video_input(item) + ["-vf", filt + overlay + "settb=AVTB,showinfo=checksum=0",
                           "-vsync", "0", "-q:v", "2", "-n", pattern], 300)
            require(pts(log) == [times[i] for i in indices], "抽帧与扫描时间不一致")
            return sorted(Path(td).glob(prefix + "-*.jpg"))
        try:
            images = render(label, "stamp")
            stamped = True
        except ValueError as exc:
            if not any(s in str(exc).lower() for s in ("drawtext", "font")):
                raise
            images = render("", "plain")  # FFmpeg builds without freetype: keep time in filenames/manifest.
            stamped = False
        require(len(images) == len(indices), "抽帧数不符")
        frames = {}
        for i, image in zip(indices, images):
            filename = "frames/%s-%05d-%.6fs.jpg" % (role, i, times[i])
            path = root / filename
            image.rename(path)
            frames[i] = dict(shot_id=item["shot_id"], role=role, time_seconds=times[i], frame_index=i,
                             file=filename, sha256=c.file_hash(path), stamped=stamped)
        return frames


def montage(root, pairs):
    args = []
    for pair in pairs:
        for frame in pair:
            args.extend(["-protocol_whitelist", "file,pipe", "-i", str(root / frame["file"])])
    filt = "[0:v][1:v]hstack=inputs=2"
    if len(pairs) == 2:
        filt += "[a];[2:v][3:v]hstack=inputs=2[b];[a][b]vstack=inputs=2"
    path = root / "junctions.jpg"
    c.ffmpeg(args + ["-filter_complex", filt, "-frames:v", "1", "-q:v", "2", "-update", "1", "-n", str(path)])
    return dict(file=path.name, sha256=c.file_hash(path), rows=[[f["file"] for f in pair] for pair in pairs])


def unknown(category):
    return dict(category=category, status="未知", time_seconds=None, confidence="未知",
                evidence="未取得可核验视觉观察", suggestion=QUESTIONS[category])


def blank(task):
    return dict(task_id=task["task_id"], source="none", observer="", observations=[unknown(k) for k in QUESTIONS])


def prepare(plan, rt, base, sid, out):
    root = Path(out).absolute()
    require(not root.exists() and not root.is_symlink(), "任务目录已存在，不覆盖")
    context = snapshot(plan, rt, base, sid, recheck=True)
    root.mkdir(parents=True, mode=0o700, exist_ok=False)
    (root / "frames").mkdir()
    frames, endpoints, technical = [], {}, []
    for role, item in context.items():
        if not item["available"]:
            continue
        times, risks = scan(item, role == "current")
        indices, first, last = sample(times, item["cut_seconds"], role, risks)
        images = extract(root, role, item, times, indices)
        frames.extend(images.values())
        endpoints[role] = (images.get(first), images.get(last))
        if role == "current":
            technical = risks
    start, end = endpoints["current"]
    pairs = []
    if "previous" in endpoints:
        pairs.append([endpoints["previous"][1], start])
    if "next" in endpoints:
        pairs.append([end, endpoints["next"][0]])
    board = montage(root, pairs or [[start, end]])
    require(snapshot(plan, rt, base, sid) == context, "抽帧期间媒体发生变化")
    task = dict(schema="cinema.assist/1", project_id=plan["project_id"], plan_sha256=c.digest(plan), shot_id=sid,
                context=context, frames=frames, montage=board, technical=technical, questions=QUESTIONS,
                instruction="仅使用获准的视觉能力，先看真实视频或列出的抽帧，区分计划与画面；逐类给镜内秒、可见证据、置信度和人工复看建议；看不清标未知。" + LIMIT)
    task["task_id"] = c.digest(task)
    c.save_new(root / "observations.template.json", blank(task))
    c.save_new(root / "task.json", task)  # completion marker; partial outputs are not tasks
    return dict(status="task_ready", shot_id=sid, task=str(root / "task.json"), task_id=task["task_id"],
                frames=len(frames), montage=str(root / board["file"]), technical_count=len(technical),
                visual_qc="unknown", requires_human_review=True, **COST)


def load_task(plan, rt, base, task_path):
    path = c.local_file(str(Path(task_path).absolute()), ".")
    task = c.read_json(path)
    token = task.pop("task_id")
    require(token == c.digest(task) and task["schema"] == "cinema.assist/1", "任务内容或版本已变化")
    task["task_id"] = token
    require(task["project_id"] == plan["project_id"] and task["plan_sha256"] == c.digest(plan)
            and c.digest(task["context"]) == c.digest(snapshot(plan, rt, base, task["shot_id"])),
            "镜头或相邻挂接已变更，须重新生成辅助任务")
    for image in task["frames"] + [task["montage"]]:
        name = image["file"]
        require(name == "junctions.jpg" or re.fullmatch(r"frames/(previous|next|current)-\d+-\d+\.\d+s\.jpg", name),
                "抽帧路径无效")
        require(c.file_hash(c.local_file(name, path.parent)) == image["sha256"], "抽帧或拼图已变化")
    return task


def line(value):
    return isinstance(value, str) and 0 < len(value) <= 1000 and value.strip() and value.isprintable()


def point(task, source, sid, t):
    item = next((v for v in task["context"].values() if v["shot_id"] == sid and v["available"]), None)
    require(item and number(t) and 0 <= t < item["duration"], "时间点须为当前已挂接镜头内的有限秒数，不含片尾边界")
    if source == "frames":
        require(any(f["shot_id"] == sid and f["time_seconds"] == t for f in task["frames"]),
                "仅看抽帧须原样引用 task.frames 的镜头与时间")


def normalize(task, raw):
    require(isinstance(raw, dict) and set(raw) == {"task_id", "source", "observer", "observations"}
            and raw["task_id"] == task["task_id"], "观察输入须绑定同一任务，禁止加入验收字段")
    source, rows = raw["source"], raw["observations"]
    if source == "none":
        require(raw == blank(task), "未观看不可填入视觉结论；省略 --observations 即可")
        return raw
    require(source in ("frames", "video") and line(raw["observer"]) and isinstance(rows, list)
            and 1 <= len(rows) <= 256, "须记录实际观察来源、观察者和非空观察列表")
    seen = set()
    for r in rows:
        require(isinstance(r, dict) and set(r) - {"peer"} == set(unknown("角色")), "观察字段不符，禁止导入 QC 结果或动作")
        cat, status, t = r["category"], r["status"], r["time_seconds"]
        require(cat in QUESTIONS and status in ("疑点", "可见", "未知") and line(r["evidence"])
                and line(r["suggestion"]), "类别、状态或证据/建议不符")
        if status == "未知":
            require(r["confidence"] == "未知", "未知须明确标未知置信度")
        else:
            require(r["confidence"] in ("低", "中", "高") and t is not None
                    and r["evidence"] != unknown(cat)["evidence"], "可见观察/疑点须有时点、实际证据和置信度")
        if t is not None:
            point(task, source, task["shot_id"], t)
        if "peer" in r:
            peer = r["peer"]
            require(isinstance(peer, dict) and set(peer) == {"shot_id", "time_seconds"} and t is not None
                    and peer["shot_id"] != task["shot_id"], "接点须提供另一镜 ID 和两侧时间")
            point(task, source, peer["shot_id"], peer["time_seconds"])
        seen.add(cat)
    rows = rows + [unknown(k) for k in QUESTIONS if k not in seen]
    require(len(rows) <= 256, "补齐未知分类后最多 256 条观察")
    return dict(raw, observations=rows)


def build_report(task, raw):
    data = normalize(task, raw)
    item = task["context"]["current"]
    return dict(schema="cinema.assist.report/1", project_id=task["project_id"], shot_id=task["shot_id"],
                **{k: item[k] for k in BINDING}, **data, technical=task["technical"],
                requires_human_review=True, limits=LIMIT, **COST)


def load_report(plan, rt, base, task_path, report_path):
    """Board entry: verify task, current attachments, images, report bindings and every marker."""
    task = load_task(plan, rt, base, task_path)
    report = c.read_json(report_path)
    token = report.pop("report_id")
    raw = {k: report[k] for k in blank(task)}
    require(c.digest(report) == token == c.digest(build_report(task, raw)), "报告变更或不属于本次辅助审片")
    return dict(report, report_id=token)


def safe(s):
    # Treat observation strings as plain data, including possible Markdown links or HTML.
    return s.translate(str.maketrans("\\`*_<>{}[]()#!|&~", "＼｀＊＿＜＞｛｝［］（）＃！｜＆～"))


def markdown(task, report):
    item = task["context"]["current"]
    source = {"none": "无视觉观察", "video": "视频观察", "frames": "抽帧观察（不覆盖帧间运动或声音）"}[report["source"]]
    lines = ["# 辅助审片 · %s 第 %d 版" % (report["shot_id"], item["revision"]), "", LIMIT, "",
             source + (" · " + safe(report["observer"]) if report["observer"] else ""),
             "", "时间均为各镜原片内秒数，不是成片时间。实测 %.3f 秒，计划截取至 %.3f 秒。" % (item["duration"], item["cut_seconds"]),
             "", "媒体 SHA256：`%s`  " % report["media_sha256"], "任务：`%s`" % report["task_id"], "", "## 人工回看顺序", ""]
    rows = report["technical"] + report["observations"]
    for r in sorted(rows, key=lambda r: r["time_seconds"] if r["time_seconds"] is not None else math.inf):
        t = r["time_seconds"]
        when = "未定位" if t is None else "%.6f 秒" % t
        if r.get("end_seconds", t) != t:
            when += " 至 %.6f 秒" % r["end_seconds"]
        if "peer" in r:
            when += " ↔ %s %.6f 秒" % (r["peer"]["shot_id"], r["peer"]["time_seconds"])
        lines += ["- **%s · %s｜%s**（置信度：%s）  " % (when, r["category"], r["status"], r["confidence"]),
                  "  证据：" + safe(r["evidence"]) + "  ", "  建议：" + safe(r["suggestion"])]
    if not report["technical"]:
        lines += ["", "本次未触发近黑、低变动或突变阈值，不能据此判定无问题。"]
    lines += ["", "## 接点拼图索引", "", "见原任务目录 junctions.jpg，自上而下，每行从左到右：", ""]
    for pair in task["montage"]["rows"]:
        lines.append("- " + " → ".join("`" + name + "`" for name in pair))
    for role, label in (("previous", "前镜"), ("next", "后镜")):
        other = task["context"].get(role)
        if other and not other["available"]:
            lines.append("- %s %s 未挂接，接点未知。" % (label, other["shot_id"]))
    lines += ["", "## 人工复核", "", "- [ ] 定位各疑点，核实遮挡、设计内切镜及误报。",
              "- [ ] 完整播放当前版本并听声，逐项比对已确认参考和前后镜。",
              "- [ ] 由实际审核人另行署名记录逐镜与接点 QC；返修须单独确认。", ""]
    return "\n".join(lines)


def export_report(task, raw, out):
    report = build_report(task, raw)
    report["report_id"] = c.digest(report)
    text = markdown(task, report)
    root = Path(out).absolute()
    root.mkdir(mode=0o700, parents=True, exist_ok=False)
    with (root / "report.md").open("x", encoding="utf-8") as f:
        f.write(text)
    c.save_new(root / "report.json", report)
    return dict(status="report_ready", report=str(root / "report.json"), markdown=str(root / "report.md"),
                shot_id=task["shot_id"], source=report["source"], requires_human_review=True, **COST)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("prepare", "check", "report"):
        p = sub.add_parser(name)
        p.add_argument("--plan", required=True)
        p.add_argument("--runtime", required=True)
        if name == "prepare":
            p.add_argument("--shot", required=True)
        else:
            p.add_argument("--task", required=True)
            group = p.add_mutually_exclusive_group()
            group.add_argument("--observations")
            if name == "check":
                group.add_argument("--report")
        if name != "check":
            p.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    try:
        plan = c.read_json(args.plan)
        c.validate(plan)
        rt = c.runtime_for(plan, args.runtime)
        base = Path(args.plan).absolute().parent
        if args.command == "prepare":
            result = prepare(plan, rt, base, args.shot, args.out)
        elif args.command == "check" and args.report:
            report = load_report(plan, rt, base, args.task, args.report)
            result = dict(status="report_current", shot_id=report["shot_id"], requires_human_review=True, **COST)
        else:
            task = load_task(plan, rt, base, args.task)
            raw = c.read_json(args.observations) if args.observations else blank(task)
            if args.command == "check":
                normalize(task, raw)
                result = dict(status="observations_current" if args.observations else "task_current",
                              shot_id=task["shot_id"], requires_human_review=True, **COST)
            else:
                result = export_report(task, raw, args.out)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (ValueError, OSError, TypeError, KeyError, AttributeError, OverflowError) as exc:
        print(json.dumps(dict(status="blocked", error=str(exc), **COST), ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
