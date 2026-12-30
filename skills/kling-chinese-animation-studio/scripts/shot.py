# Modified 2026-12-29: single-shot handoff for original animated shorts.
"""Single-shot handoff to the B-end client. Re-export the approved project locally before any preview or submit."""
import argparse,json,sys,tempfile,subprocess,re
from pathlib import Path
import studio,bridge,preflight

def one(rows,k,s):
    matches=[row for row in rows if row.get(k)==s]
    if len(matches)!=1:raise ValueError('镜头缺失或重复。')
    return matches[0]

def run(a):
    sid=a.shot_id
    if not re.fullmatch('[A-Za-z0-9_-]{1,64}',sid): raise ValueError('镜号仅允许英文、数字、下划线与连字符。')
    plan,h=bridge.read(a.project),bridge.read(a.handoff)
    shot=one(plan['shots'],'id',sid); t=one(h['tasks'],'shot_id',sid)
    if h['project_id']!=plan['project_id'] or h['project_version']!=plan['version'] or t['shot_version']!=shot['version'] or t['route']!=shot['route'] or t['duration_s']!=shot['duration_s']: raise ValueError('不是当前镜头，请重新导出。')
    action=bridge.ACTION.get(t['route'])
    if not action: raise ValueError('本地复用镜头不创建远程任务。')
    ctx=dict(project_id=plan['project_id'],project_version=plan['version'],shot_id=sid,shot_version=shot['version'],project_sha256=preflight.sha(a.project),handoff_sha256=preflight.sha(a.handoff))
    with tempfile.TemporaryDirectory() as temp:
        path=Path(temp)/'check'; script=Path(__file__).resolve().parents[1]/'workflows/storyboard.py'
        cmd=[sys.executable,'-B',str(script),'export',str(Path(a.project).resolve()),'--shot',sid,'--out',str(path)]
        if getattr(a,'previous',None):
            cmd+=['--previous',a.previous]
            ctx['previous_sha256']=preflight.sha(a.previous)
        proc=subprocess.run(cmd,capture_output=True,timeout=35)
        if getattr(a,'previous',None) and preflight.sha(a.previous)!=ctx['previous_sha256']:raise ValueError('前序衔接记录有变化，请重新核对。')
        if proc.returncode:raise ValueError('当前项目未通过重新导出校验，先单独检查分镜。')
        new=bridge.read(path/'execution-handoff.json'); fresh=one(new['tasks'],'shot_id',sid)
        for k in ('shot_version','route','duration_s','resolution','mode','aspect_ratio','prompt','references','frame_inputs'):
            if fresh.get(k)!=t.get(k): raise ValueError('导出内容已变化，重新导出并确认：'+k)
        base=Path(new.get('project_directory') or Path(a.project).resolve().parent).resolve()
        if h.get('project_directory') and Path(h['project_directory']).resolve()!=base and any(not Path(r).is_absolute() for r in list(t.get('frame_inputs',{}).values())+[x['local_path'] for x in t.get('references',[])]):raise ValueError('相对素材根目录不一致。')
        def local(raw):
            if '://' in raw: raise ValueError('项目绑定要求本地授权图片。')
            p=base/raw
            if p.is_symlink() or not p.is_file():raise ValueError('缺少真实本地图片。')
            return str(p.absolute())
        prompt=Path(temp)/'shot.txt';prompt.write_text(t['prompt'].strip(),encoding='utf8')
        argv=[action,'--prompt-file',str(prompt),'--duration',str(t['duration_s']),'--resolution',t['resolution'],'--prompt-mode',t['mode'],'--state',a.state]
        if action=='animate':
            frames=t['frame_inputs'];argv+=['--first',local(frames['first_id'])]
            if frames.get('last_id'):argv+=['--last',local(frames['last_id'])]
        else:argv+=['--aspect-ratio',t['aspect_ratio']]
        if action=='reference-video':
            for r in t['references']:argv+=['--reference',local(r['local_path']),'--reference-id',r['id'],'--reference-role',r['role']]
        if a.dry_run:argv+=['--dry-run']
        for flag in ('quote_file','precision_whitelist_file','submit_approved'):
            if getattr(a,flag):argv+=['--'+flag.replace('_','-'),getattr(a,flag)]
        args=studio.parser().parse_args(argv);args.shot_context=ctx
        if preflight.sha(a.project)!=ctx['project_sha256'] or preflight.sha(a.handoff)!=ctx['handoff_sha256']:raise ValueError('预览期间项目变化。')
        res=studio.submit(args)
        if a.submit_approved: return dict(shot_context=ctx,state=a.state,status=res.get('status'),task_id=res.get('task_id'),external_task_id=res.get('external_task_id'))
        return dict(res,shot_context=ctx)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('project','handoff','shot-id','state'):p.add_argument('--'+k,required=True)
    p.add_argument('--previous',help='兼容预留。本版单片工作流无需传入；不支持的前序衔接记录会停止交接。')
    p.add_argument('--quote-file');p.add_argument('--precision-whitelist-file');g=p.add_mutually_exclusive_group();g.add_argument('--dry-run',action='store_true');g.add_argument('--submit-approved')
    try:print(json.dumps(run(p.parse_args()),ensure_ascii=False))
    except (ValueError,KeyError,TypeError,OSError,subprocess.TimeoutExpired) as e:sys.exit(str(e))
