"""Plan locally; preview or submit ONE reviewed item; never chain remote jobs."""
import argparse, json, sys, uuid
from pathlib import Path
from itertools import combinations
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import account, contract, jobs, media, preflight, studio
from views import ROUTES, LOOK, CUTS, make


def need(ok,msg):
    if not ok: raise ValueError(msg)


def read(path):
    path=jobs.checked_path(path)
    need(path.is_file(),'缺少项目、原单或确认记录：'+path.name)
    return json.loads(path.read_text(encoding='utf-8-sig'))


def save(path,obj):
    path=jobs.checked_path(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    jobs.save(path,obj,create=True)
    return str(path)


def nonempty(text):
    return isinstance(text,str) and text.strip()


def check(p):
    rows=p['shots']; n=len(rows)
    need(p['format']=='palace-tour/2' and p['ratio'] in ('16:9','9:16') and n in (1,3,5),'只接受单镜、三镜、五镜横竖屏')
    classic=p['mode']=='classic'
    need(p['mode'] in ('classic','flex') and (not classic or (n==5 and p['ratio']=='16:9')),'经典版须横屏五镜')
    if 'plate' in p:
        info=p['plate']
        need(not classic and n==1 and rows[0]['activity']=='无人' and p['theme']=='plate' and p['look']=='script','影视空镜仅允许独立无人镜头')
        need(all(nonempty(info.get(k)) for k in ('label','purpose','light','anchor','before','after')),'缺少场次、用途或连续性信息')
        if rows[0]['source']=='existing': need(rows[0]['input'].get('empty_checked') is True,'空镜首帧须人工核对无人')
    else: need(p['theme'] in ROUTES and p['look'] in LOOK,'核对路线与光色')
    for i,s in enumerate(rows,1):
        need(s['id']==f'S{i:02}' and all(type(s[x]) is int and s[x]>0 for x in ('iv','vv','seconds')) and 3<=s['seconds']<=45,'镜号、版本或时长不合规')
        need(s['source'] in ('generate','existing','text') and s['resolution'] in ('480p','1080p'),'来源或分辨率不符')
        need(all(nonempty(s[k]) for k in ('title','space','frame','wonder','activity','still','motion','link','move')),'镜头内容或衔接缺失')
        need(s['source']=='existing' or not s.get('input'),'只有自带首帧入口可用外部图')
        if s['source']=='existing': need(s['input']['approved'] is True and nonempty(s['input']['note']),'请先检查已有首帧及使用权')
        if classic: need(s['source']=='generate' and s['activity']!='无人','经典版只允许独立文生图和有雅事的首帧')
    for a,b in combinations(rows,2):
        need(a['wonder']!=b['wonder'] and a['frame']!=b['frame'] and a['still'].strip()!=b['still'].strip(),'主奇观、构图或首帧词重复')
    if classic:
        acts=[s['activity'] for s in rows]
        need(len(set(acts))>=4 and all(a!=b for a,b in zip(acts,acts[1:])) and acts.count('骑马')<=1,'雅事重复')
        need(any(s['space']=='露台' for s in rows) and sum(s['space'] not in ('露台','外景') for s in rows)>=3,'缺露台或室内框景不足')
    return rows


def draft(a):
    title,codes=ROUTES[a.theme]
    codes={1:codes[-1],3:codes[0]+codes[3:],5:codes}[a.count]
    p=dict(format='palace-tour/2',project_id=uuid.uuid4().hex,version=1,mode=a.mode,ratio=a.ratio,theme=a.theme,look=a.look,shots=[])
    if a.order:
        need(len(a.order)==a.count,'自选镜头数不符'); codes=a.order
    for i,c in enumerate(codes,1):
        s=make(c,a.look,a.ratio,a.seconds,a.brief,a.empty)
        last=p['shots'][-1]['title'] if i>1 else '入画'
        s.update(id=f'S{i:02}',iv=1,vv=1,source=a.source,seconds=a.seconds,resolution=a.resolution,
                 link=f'{last} → {s["title"]}：{CUTS[c]}。')
        p['shots'].append(s)
    check(p); return p


def board(p):
    rows=check(p); imgs=sum(s['source']=='generate' for s in rows)
    identity=({'plate':p['plate'],'mode':'drama-plate'} if 'plate' in p else {'route':ROUTES[p['theme']][0],'look':LOOK[p['look']][0],'mode':p['mode']})
    return {**identity,'ratio':p['ratio'],
            'initial_plan_only':{'images':imgs,'videos':len(rows),'seconds':sum(s['seconds'] for s in rows)},
            'route_card':[{k:s[k] for k in ('id','title','space','frame','wonder','activity','seconds','source','link','iv','vv')} for s in rows]}


def target(root,s,stage):
    return root/'jobs'/f"{s['id']}-{stage}-v{s['iv' if stage=='image' else 'vv']}.json"


def ratio_ok(meas,p):
    w,h=map(int,p['ratio'].split(':'))
    need(abs(meas['width']/meas['height']*h/w-1)<0.02,'画幅不合，不自动裁切或补边')


def verify(root,p,s,stage):
    # Rebuild the expected body using the actual current inputs, not a supplied request hash.
    args=prepare(root,p,s,stage,False)
    st=read(args.state); mats=[]; body=contract.build(args,mats)
    ext=preflight.identifier(st['external_task_id']); tid=preflight.identifier(st['task_id'])
    body['options']={'external_task_id':ext}; route=contract.ROUTES[args.action]
    need(st['status']=='succeeded' and st['action']==args.action and st['route']==route and st['model']==route.split('/')[-1],'原任务状态、入口或模型不符')
    need(st['skill_name']+'/'+st['skill_version']==account.USER_AGENT and st['request_payload']==body and st['payload_sha256']==preflight.digest(body) and st['settings']==body['settings'],'不是当前镜头的原始请求')
    need([(m['sha256'],m['type']) for m in mats]==[(m['sha256'],m['type']) for m in st['materials']],'参考素材有变')
    res=st['original_response']; rows=[r for r in res['data'] if str(r['id'])==tid]
    need(str(res['code'])=='0' and len(rows)==1 and str(rows[0].get('external_id') or rows[0].get('external_task_id'))==ext and rows[0]['status']=='succeeded','原始回执不符')
    need(any(o['type']==stage and o.get('url') and (st.get('output_id') is None or str(o.get('id'))==str(st['output_id'])) for o in rows[0]['outputs']),'回执中没有相应输出')
    file=Path(st['file']); qc=st['qc']
    need(not file.is_symlink() and st['media_check']=='passed' and preflight.sha(file)==st['file_sha256']==qc.get('file_sha256'),'文件或验收证据改变')
    need(qc['result']=='pass' and nonempty(qc['reviewer']) and nonempty(qc['note']),'请人工审片并记录结论')
    m=preflight.image(file) if stage=='image' else media.probe(file)
    ratio_ok(m,p)
    if stage=='video': need(s['seconds']<=m['duration']<s['seconds']+0.25,'实长与计划不符，先核对剪辑点')
    return str(file.resolve()),preflight.digest([tid,ext,st['file_sha256'],qc,st['payload_sha256']])


def first(root,p,s):
    if s['source']=='existing':
        source=s['input']; file=Path(source['file']); ratio_ok(preflight.image(file),p)
        need(preflight.sha(file)==source['sha256'],'采用的首帧发生变化')
        return str(file.resolve()),preflight.digest(source)
    return verify(root,p,s,'image')


def frame_gate(root,p):
    proofs=[first(root,p,x) for x in p['shots']]
    need(len({preflight.sha(f) for f,_ in proofs})==5,'五张首帧不得重复')
    sig=read(root/f"frames-v{p['version']}.json")
    need(nonempty(sig['by']) and nonempty(sig['note']) and sig['digest']==preflight.digest([p,proofs]),'五帧确认已失效')


def prepare(root,p,s,stage,gate=True):
    state=target(root,s,stage); path=state.with_suffix('.txt'); source=s['source']
    if stage=='image':
        need(source=='generate','已采用首帧或文生视频，不另生图')
        prompt=s['still']; cmd=['image','--aspect-ratio',p['ratio']]
    else:
        if source=='text':
            cmd=['text-video','--aspect-ratio',p['ratio']]; prompt=s['still']+'\n'+s['motion']
        else:
            if gate and p['mode']=='classic':
                frame_gate(root,p)
            cmd=['animate','--first',first(root,p,s)[0]]; prompt=s['motion']
        cmd+=['--duration',str(s['seconds']),'--resolution',s['resolution']]
    if 'plate' in p:
        prompt+='\nUnoccupied set. No people, human reflections, human shadows, distant figures, animals, captions or watermark. Preserve: '+p['plate']['anchor']+'. Lighting: '+p['plate']['light']+'.'
        if stage=='video': prompt+=' Hold the first half-second and last second stable for editing. No cut, dialogue, narration or score.'
    path=jobs.checked_path(path); path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists(): need(path.read_text(encoding='utf-8')==prompt,'提示词已变化，请创建新版本')
    else:
        with path.open('x',encoding='utf-8') as out: out.write(prompt)
    return studio.parser().parse_args(cmd+['--state',str(state),'--prompt-file',str(path)])


def confirm(root,p,a):
    need(nonempty(a.by) and nonempty(a.note),'请记录真实确认人和逐项观察')
    if p['mode']=='classic' and a.command!='frames': frame_gate(root,p)
    if a.command=='frames':
        need(p['mode']=='classic','经典五镜专属')
        items=[first(root,p,s) for s in p['shots']]
        need(len({preflight.sha(f) for f,_ in items})==5,'首帧文件重复')
    else:
        items=[verify(root,p,s,'video') for s in p['shots']]
        need(len({preflight.sha(f) for f,_ in items})==len(items),'视频文件重复')
    return save(root/f"{a.command}-v{p['version']}.json",dict(by=a.by,note=a.note,digest=preflight.digest([p,items])))


def timeline(root,p):
    if p['mode']=='classic': frame_gate(root,p)
    items=[verify(root,p,s,'video') for s in p['shots']]
    sig=read(root/f"joins-v{p['version']}.json")
    need(sig['digest']==preflight.digest([p,items]) and nonempty(sig['by']) and nonempty(sig['note']),'版本改变，请复核接点')
    w,h=(1920,1080) if p['ratio']=='16:9' else (1080,1920)
    if any(s['resolution']=='480p' for s in p['shots']):
        need(all(s['resolution']=='480p' for s in p['shots']),'不混用样片和正片')
        w,h=(854,480) if w>h else (480,854)
    seq=[]; at=0
    for (file,_),s in zip(items,p['shots']):
        seq.append(dict(clip=file,at=at,duration=s['seconds'],source_start=0)); at+=s['seconds']
    return dict(width=w,height=h,fps=24,audio_mode='silent',segments=seq)


def revision(root,p,s,a):
    image=a.command=='adopt' or a.stage=='image'
    for stage in (('image','video') if image else ('video',)):
        old=target(root,s,stage)
        if old.exists():
            need(read(old)['status'] in ('failed','rejected','rejected_balance','not_submitted','succeeded'),'待定任务先查原单')
        else: need(not old.with_name(old.name+'.review.json').exists(),'仍有待确认请求，先明确取消旧预览')
    if a.command=='adopt':
        need(p['mode']=='flex' and a.rights and nonempty(a.note) and nonempty(a.motion),'仅灵活版：需明确授权、首帧检查及匹配的运动词')
        file=Path(a.file); need(not file.is_symlink(),'请使用本地原图'); ratio_ok(preflight.image(file),p)
        if 'plate' in p: need(a.empty_checked,'换空镜首图也须确认无人')
        s.update(source='existing',input=dict(file=str(file.resolve()),sha256=preflight.sha(file),note=a.note,approved=True),motion=a.motion)
        if 'plate' in p: s['input']['empty_checked']=True
    else:
        need(nonempty(a.prompt),'请给完整替换提示词')
        if image: need(s['source']!='existing','换已有首帧请用adopt')
        s['still' if image else 'motion']=a.prompt
    if image: s['iv']+=1
    s['vv']+=1; p['version']+=1
    check(p); return save(root/f"tour-v{p['version']}.json",p)


def cli():
    parser=argparse.ArgumentParser(description=__doc__); subs=parser.add_subparsers(dest='command',required=True)
    init=subs.add_parser('new'); init.add_argument('folder'); init.add_argument('--theme',choices=ROUTES,default='moon')
    init.add_argument('--mode',choices=['classic','flex'],default='classic'); init.add_argument('--count',type=int,default=5)
    init.add_argument('--seconds',type=int,default=5); init.add_argument('--look',choices=LOOK,default='dawn')
    init.add_argument('--ratio',default='16:9'); init.add_argument('--resolution',default='1080p')
    init.add_argument('--brief',default=''); init.add_argument('--order'); init.add_argument('--empty',action='store_true')
    init.add_argument('--source',choices=['generate','text'],default='generate')
    for cmd in ('show','item','frames','joins','timeline','adopt','revise','recheck'):
        sub=subs.add_parser(cmd); sub.add_argument('plan')
        if cmd in ('item','adopt','revise'): sub.add_argument('shot')
        if cmd in ('item','revise'): sub.add_argument('stage',choices=['image','video'])
        if cmd in ('frames','joins'): sub.add_argument('--by',required=True); sub.add_argument('--note',required=True)
        if cmd=='adopt':
            sub.add_argument('--empty-checked',action='store_true'); sub.add_argument('--file',required=True); sub.add_argument('--rights',action='store_true'); sub.add_argument('--note',required=True); sub.add_argument('--motion',required=True)
        if cmd=='revise': sub.add_argument('--prompt',required=True)
        if cmd=='item':
            sub.add_argument('--quote-file'); group=sub.add_mutually_exclusive_group()
            group.add_argument('--preview',action='store_true'); group.add_argument('--submit-approved',metavar='REVIEW_ID')
    return parser.parse_args()


def run(a):
    if a.command=='new':
        p=draft(a); root=jobs.checked_path(Path(a.folder)/'tour-v1.json').parent
        root.mkdir(parents=True,exist_ok=False)
        return dict(plan=save(root/'tour-v1.json',p),**board(p))
    path=jobs.checked_path(a.plan); root=path.parent; p=read(path); rows=check(p)
    need(path.name==f"tour-v{p['version']}.json",'计划名称与版本不符')
    if a.command=='show': return board(p)
    need(not (root/f"tour-v{p['version']+1}.json").exists(),'请改用最新计划，旧单只续查')
    if a.command=='recheck':
        p['version']+=1
        return {'new_plan':save(root/f"tour-v{p['version']}.json",p),'generation_tasks':0}
    if a.command in ('frames','joins'): return {'review':confirm(root,p,a)}
    if a.command=='timeline':
        plan=timeline(root,p); dest=root/f"timeline-v{p['version']}.json"
        if dest.exists(): need(read(dest)==plan,'旧时间线已变化，不覆盖')
        else: save(dest,plan)
        return {'timeline':str(dest),'status':'verified_for_local_assembly_only'}
    s=next((r for r in rows if r['id']==a.shot),None); need(s,'未知镜号')
    if a.command in ('adopt','revise'): return {'new_plan':revision(root,p,s,a)}
    args=prepare(root,p,s,a.stage); args.quote_file=a.quote_file
    args.dry_run=not a.preview and a.submit_approved is None
    args.submit_approved=a.submit_approved
    need(not Path(args.state).exists(),'已有记录，只查原任务；返修先核实状态并升级版本')
    result=studio.submit(args)
    if a.submit_approved is not None:
        result={k:result.get(k) for k in ('model','route','status','task_id','external_task_id','usage_status','billing_status')}
    if 'plate' in p: result['scene_label']=p['plate']['label']
    return dict(result,state=args.state,shot=s['id'],project_version=p['version'])


if __name__=='__main__':
    try:
        result=run(cli()); print(json.dumps(result,ensure_ascii=False,indent=2))
    except studio.api_errors.BalanceError as exc:
        sys.exit(json.dumps(studio.api_errors.guidance(exc.code),ensure_ascii=False))
    except (OSError,ValueError,TypeError,KeyError,IndexError) as exc:
        sys.exit('停止；核对输入、版本及原单，不自动重试：'+str(exc))
