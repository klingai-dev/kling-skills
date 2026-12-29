"""Run one reviewed step at a time. Never submits on lock, preview or dry-run."""
import argparse
import copy
import json
import re
import sys
import tempfile
from pathlib import Path

import account
import api_errors
import contract
import jobs
import preflight
import review
import studio

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"workflows"))
import storyboard as sb
from visuals import IDS, image_prompts, prompt_for


def check_project(plan, base):
    sb.require(plan, base)
    if plan["schema_version"] != sb.VERSION:
        raise ValueError("旧版保留原计划。请另建 2.1 项目并核对镜头与参考职责。")
    if len(plan["colossi"]) != 1:
        raise ValueError("此流程只接受一个共享巨物。请按主体拆分设计稿。")
    if plan["direction"] == "user_colossus" and re.search("占位|待确认|待锁定|待按用户|临时重载舰|待用户",sb.dump(plan)):
        raise ValueError("用户模板仍有占位设定，请先补齐真实设计和镜头。")
    refs = {r["id"]: r for r in plan["references"]}
    if not all(k in refs for k in IDS):
        raise ValueError("双图目录不完整。")
    if any(s["route"] != "multi_reference" or tuple(b["id"] for b in s["reference_bindings"]) != IDS
           for s in plan["shots"] if s["route"] != "reuse_existing"):
        raise ValueError("双图项目每个新镜头都须使用同一对巨物图和环境图。")
    return refs


def path_in(base, raw):
    p = Path(raw)
    if p.is_symlink() or not p.is_file() or base not in p.resolve().parents or p.absolute() != p.resolve():
        raise ValueError("请使用项目内的非链接图片或任务文件。")
    return p.resolve()


def approved_image(plan, base, rid, source, owned, reviewer, note):
    file_or_state = path_in(base,source)
    task_id = None
    if owned:
        if not (reviewer and reviewer.strip() and note and note.strip()):
            raise ValueError("复用自有图需注明审阅人和该图的真实审阅意见。")
        path = file_or_state
    else:
        state = sb.load(file_or_state)
        qc = state.get("qc") or {}
        orig = state.get("original_response") or {}
        rows = orig.get("data")
        rows = rows if isinstance(rows,list) else [rows]
        task_id = str(state.get("task_id") or "")
        ext = state.get("external_task_id")
        matches = [r for r in rows if isinstance(r,dict) and str(r.get("id")) == task_id
                   and r.get("external_id") == ext and r.get("status") == "succeeded"]
        if (not task_id or not ext or str(orig.get("code"))!="0" or len(matches)!=1
                or not any(o.get("type")=="image" and (not state.get("output_id") or str(o.get("id"))==str(state["output_id"]))
                           for o in matches[0].get("outputs",[]))
                or state.get("action")!="image" or state.get("route")!=contract.ROUTES["image"]
                or state.get("status")!="succeeded" or state.get("media_check")!="passed"
                or state.get("prompt_sha256")!=sb.design_hash(plan,rid)
                or state.get("settings")!={"result_type":"single","n":1,"resolution":"2k","aspect_ratio":"16:9"}
                or qc.get("result")!="pass" or not qc.get("reviewer","").strip() or not qc.get("note","").strip()):
            raise ValueError(rid+" 回执、图稿提示词、规格或人工审阅不符。")
        path = path_in(base,state["file"])
        reviewer, note = qc["reviewer"], qc["note"]
        if state.get("file_sha256") != sb.sha(path) or qc.get("file_sha256") != state["file_sha256"]:
            raise ValueError(rid+" 文件已变化，请重新审图。")
    _, meta = contract.image_value(str(path))
    lock = dict(sha256=meta["sha256"], design_sha256=sb.design_hash(plan,rid), reviewer=reviewer,
                note=note, origin="owned" if owned else "generated",task_id=task_id)
    return dict(local_path=str(path.relative_to(base)), availability="provided",lock=lock)


def lock_pair(args, plan, base):
    sb.same_directory(args.project,args.output)
    new = copy.deepcopy(plan)
    refs = check_project(new,base)
    for rid, prefix in zip(IDS,("giant","city")):
        owned = getattr(args,prefix+"_owned")
        source = owned or getattr(args,prefix+"_state")
        refs[rid].update(approved_image(plan,base,rid,source,bool(owned),args.reviewer,getattr(args,prefix+"_note")))
    if refs["K_REF"]["lock"]["sha256"] == refs["C_REF"]["lock"]["sha256"]:
        raise ValueError("巨物和场景图不能是同一文件内容。")
    changed = [a["id"] for a in plan["references"] if a["id"] in IDS and
               a.get("lock",{}).get("sha256") != refs[a["id"]]["lock"]["sha256"]]
    if not changed:
        raise ValueError("两图未变化，复用原锁定项目。")
    affected = []
    new["version"] += 1
    for shot in new["shots"]:
        if not any(b["id"] in changed for b in shot["reference_bindings"]):
            continue
        affected.append(shot["id"])
        shot["version"] += 1
        shot["qc"] = dict(status="not_run",evidence_path=None,evidence_sha256=None)
        shot["media"] = dict(path=None,sha256=None,task_id=None)
    check_project(new,base)
    sb.exclusive(args.output,new)
    return dict(project=args.output, changed=changed, affected=affected, generation_tasks=0, network_requests=0)


def run_item(args, plan, base):
    refs = check_project(plan,base)
    item = args.item
    options = ["--state",args.state,"--aspect-ratio","16:9"]
    if item in IDS:
        if refs[item]["availability"]=="provided":
            raise ValueError("当前项目已有该图，默认复用。返修须从未锁定的设计稿另建新版本。")
        action = "image"
        prompt = image_prompts(plan)[item]
    else:
        shot = sb.select(plan,item)
        if shot["route"]!="multi_reference" or not sb.pair_ready(plan):
            raise ValueError("请先取得并审核两张独立参考图，使用 lock 命令绑定，再预览视频。")
        if shot["media"]["path"] or shot["media"]["task_id"] or shot["qc"]["status"]!="not_run":
            raise ValueError("该镜已有成果，先核对原任务。明确返修后使用新版镜头。")
        action = "reference-video"
        prompt = prompt_for(plan,shot).strip()
        options += ["--duration",str(int(shot["duration_s"])),"--resolution","1080p","--prompt-mode","director"]
        for b in shot["reference_bindings"]:
            rid = b["id"]
            path = path_in(base,base/refs[rid]["local_path"])
            options += ["--reference",str(path),"--reference-id",rid,"--reference-role",b["role"]]
    if args.dry_run:
        options.append("--dry-run")
    if args.submit_approved:
        options += ["--submit-approved",args.submit_approved]
    if args.quote_file:
        options += ["--quote-file",args.quote_file]
    with tempfile.TemporaryDirectory() as tmp:
        source = Path(tmp)/"prompt.txt"
        sb.exclusive(source,prompt,True)
        request = studio.parser().parse_args([action,"--prompt-file",str(source)]+options)
        request.region = account.region()
        materials=[]
        body=studio.build(request,materials)
        if action=="reference-video":
            if [m["id"] for m in materials]!=list(IDS) or any(
                    m["sha256"] != refs[m["id"]]["lock"]["sha256"] for m in materials):
                raise ValueError("组装请求时参考图变化，停止。")
        return review.handle(request,body,materials,contract.ROUTES[action],studio.api)


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    commands=cli.add_subparsers(dest="command",required=True)
    lock=commands.add_parser("lock")
    lock.add_argument("--output",required=True)
    lock.add_argument("--reviewer")
    for prefix in ("giant","city"):
        source=lock.add_mutually_exclusive_group(required=True)
        source.add_argument("--"+prefix+"-state")
        source.add_argument("--"+prefix+"-owned")
        lock.add_argument("--"+prefix+"-note")
    run=commands.add_parser("run")
    for cmd in (run,lock):
        cmd.add_argument("project")
    run.add_argument("--item",required=True)
    run.add_argument("--state",required=True)
    run.add_argument("--quote-file")
    mode=run.add_mutually_exclusive_group()
    mode.add_argument("--dry-run",action="store_true")
    mode.add_argument("--submit-approved")
    args=cli.parse_args()
    plan=sb.load(args.project)
    base=Path(args.project).resolve().parent
    result=(run_item if args.command=="run" else lock_pair)(args,plan,base)
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=="__main__":
    try:
        main()
    except api_errors.BalanceError as exc:
        sys.exit(json.dumps(api_errors.guidance(exc.code),ensure_ascii=False))
    except (sb.PlanError,ValueError,OSError,KeyError,TypeError) as exc:
        sys.exit(str(exc) or "操作未完成，若已有任务请查原单。")
