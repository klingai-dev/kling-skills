"""Compile one local timeline. No authentication, uploads or task submission."""
import json
import re
from pathlib import Path
import preview45
import safe_log


def line(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("请补齐镜头描述、状态与时间信息。")
    safe_log.check_content(value)
    return value.strip()


def state(values):
    if not isinstance(values, dict) or not values:
        raise ValueError("请至少跟踪一项跨镜状态。")
    return "，".join(line(key) + "为" + line(value) for key, value in values.items())


def compile_plan(plan):
    style = plan["style"]
    shots = plan["shots"]
    if style not in ("continuous", "cuts") or not isinstance(shots,list) or not shots:
        raise ValueError("请指定 continuous 或 cuts 并列出镜头。")
    if type(plan["seconds"]) is not int or not 3 <= plan["seconds"] <= 45:
        raise ValueError("时长应为 3–45 秒，长片请按动作边界另分段。")
    opening = "全程一镜到底，连续跟随，不切镜。" if style == "continuous" else "按以下镜头切换。"
    lines = [line(plan["locks"]), opening]
    timeline = []
    previous = None
    elapsed = 0
    ids = set()
    for shot in shots:
        name = line(shot["id"])
        if name in ids or not re.fullmatch(r"[A-Za-z0-9_-]{1,32}",name):
            raise ValueError("请使用唯一的镜号。")
        ids.add(name)
        length = shot["seconds"]
        if type(length) is not int or length < 1:
            raise ValueError("时长须为正整数秒。")
        start, end = shot["in"], shot["out"]
        before, after = state(start), state(end)
        if start.keys() != end.keys():
            raise ValueError("请逐项保留 " + name + " 的起止状态字段。")
        reset = shot.get("transition")
        if reset is not None:
            if previous is None or style == "continuous":
                raise ValueError("请仅在明确切镜的非首镜注明跳时或转场。")
            lines.append("转场，" + line(reset))
        elif previous is not None and previous != start:
            bad = sorted(k for k in set(previous)|set(start) if previous.get(k)!=start.get(k))
            raise ValueError("请核对 " + name + " 开场衔接，变化项为 " + "、".join(bad))
        label = "节拍" if style == "continuous" else "镜头"
        text = f"{label} {name}（{elapsed}–{elapsed+length} 秒）。"
        if previous is None or reset is not None:
            text += before + "。"
        text += line(shot["camera"]) + "。" + line(shot["action"])
        if "dialogue" in shot:
            text += " " + line(shot["dialogue"])
        if "sound" in shot:
            text += " " + line(shot["sound"])
        text += " 落点，" + after + "。"
        lines.append(text)
        timeline.append(dict(id=name, start=elapsed, end=elapsed+length, check=after))
        elapsed += length
        previous = end
    if elapsed != plan["seconds"]:
        raise ValueError("时长合计与目标秒数不一致。")
    prompt = "\n".join(lines)
    preview45.validate_prompt(prompt)
    return dict(prompt=prompt, timeline=timeline, duration=elapsed, generation_tasks=0)


def main():
    parser = safe_log.Parser(description=__doc__,allow_abbrev=False)
    parser.add_argument("plan", type=Path)
    parser.add_argument("--out",type=Path)
    args = parser.parse_args()
    try:
        result = compile_plan(json.loads(args.plan.read_text(encoding="utf-8-sig")))
    except (KeyError, TypeError, AttributeError, json.JSONDecodeError):
        raise ValueError("请核对分镜 JSON，参考 examples/handoff.json。") from None
    if args.out:
        with args.out.open("x",encoding="utf-8") as stream:
            stream.write(result["prompt"]+"\n")
    safe_log.emit(result)


if __name__ == "__main__":
    safe_log.entry(main)
