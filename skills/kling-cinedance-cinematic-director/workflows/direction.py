"""Director's room: compare treatments, prepare a matched pilot, keep the chosen branch.
Only local files, no account calls, no approval or paid submission.
"""
import argparse
import copy
import json
from pathlib import Path
import sys
import cinema as c
import desk
import takes

ZERO = {'generation_tasks':0,'network_requests':0}
HEAD = ('id','name','thesis','perspective','reveal','ending','tradeoff','test')
VISUAL = ('camera','optics','action','lighting','sound')
BEAT = ('shot','stage','emotion','information','device','cut')


def text(x):
    return isinstance(x,str) and x.strip() and not any(ord(ch)<32 and ch not in '\n\t\r' for ch in x)


def compile_plans(plan, suite, base):
    c.validate(plan)
    c.require('direction' not in plan, '请用未定方向的基准方案，已制作项目不直接套改')
    c.require(suite['project_id']==plan['project_id'], '方案不是同一故事')
    sid=suite['pilot']; c.selected(plan,sid)
    inv=suite['invariants']
    c.require(isinstance(inv,list) and inv and all(text(x) for x in inv),'先写不能改变的事实、动作和对白')
    opts=suite['options']; c.require(isinstance(opts,list) and 1<=len(opts)<=5,'方向数量应为 1–5')
    baseplan=copy.deepcopy(plan)
    for asset in baseplan['assets']:
        src=asset['source']
        if src['kind']=='local':
            f=c.local_file(src['path'],base); sha=c.file_hash(f)
            c.require(not src.get('sha256') or src['sha256']==sha,'原参考素材已变化')
            src.update(path=str(f),sha256=sha)
    results={}; pilots=[]
    for opt in opts:
        c.require(all(text(opt.get(k)) for k in HEAD),'导演卡缺视角、揭示策略、代价或验收点')
        key=opt['id']
        c.require(key in list('ABCDE') and key not in results,'请用不重复的大写 A–E 方案号')
        p=copy.deepcopy(baseplan)
        beats=opt['beats']
        c.require([b['shot'] for b in beats]==[s['id'] for s in p['shots']],'节拍必须按原顺序覆盖全部镜头')
        elapsed=0; curve=[]
        for s,b in zip(p['shots'],beats):
            c.require(set(b)==set(BEAT+VISUAL+('intensity','prompt')),'导演节拍只可填写规定字段，不可改镜号、时长、身份或素材')
            c.require(all(text(b.get(k)) for k in BEAT+VISUAL+('prompt',)),'请补全观众信息、视听设计和切点依据')
            c.require(type(b['intensity']) is int and 1<=b['intensity']<=10,'强度必须是 1–10 的整数')
            s['nine'].update({k:b[k] for k in VISUAL})
            s['prompt']=b['prompt'].strip()
            s['intent']=b['stage']+' · '+b['information']
            curve.append(dict({k:b[k] for k in BEAT+('intensity',)},start_ms=elapsed,end_ms=elapsed+s['duration']*1000))
            elapsed+=s['duration']*1000
            if s['id']==sid:
                for prior in pilots:
                    c.require(b['prompt'].strip()!=prior['prompt'].strip() and sum(b[k].strip()!=prior[k].strip() for k in VISUAL)>=2,
                              '同镜至少改变两项表演或视听选择，并分别写出完整提示词')
                pilots.append(b)
        for earlier in results.values():
            old=earlier['direction']
            c.require(opt['name']!=old['name'] and opt['thesis']!=old['thesis'] and any(opt[k]!=old[k] for k in ('perspective','reveal','ending')),
                      '不要仅换滤镜：需有独立表达及视角、揭示策略或结尾差异')
        p['direction']=dict({k:opt[k] for k in HEAD},pilot=sid,beats=curve,invariants=inv,
                            source_sha256=c.digest(plan), options_sha256=c.digest(suite))
        c.validate(p)
        results[key]=p
    return results


def write_page(data, dest):
    template=Path(__file__).with_name('treatment.html').read_text(encoding='utf-8')
    js=json.dumps(data,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026')
    with Path(dest).open('x',encoding='utf-8') as f: f.write(template.replace('__DIRECTOR_DATA__',js))


def pitch(plan,suite,base,out):
    plans=compile_plans(plan,suite,base)
    root=Path(out).absolute();root.mkdir(exist_ok=False,parents=True)
    summary=dict(title=suite.get('title') or plan['project_id'],story=plan['facts']['story'],pilot=suite['pilot'],
                 invariants=suite['invariants'],options=[],seconds=sum(s['duration'] for s in plan['shots']))
    hashes={}
    for key,p in plans.items():
        d=copy.deepcopy(p['direction']); hashes[key]=c.digest(p)
        for b,s in zip(d['beats'],p['shots']):
            b.update({k:s['nine'][k] for k in VISUAL})
            b['prompt']=s['prompt']
        summary['options'].append(d)
        c.save_new(root/key/'plan.json',p)
    write_page(summary,root/'index.html')
    pack=dict(project=plan['project_id'],pilot=suite['pilot'],plans=hashes,page=c.file_hash(root/'index.html'))
    pack['id']=c.digest(pack); c.save_new(root/'room.json',pack)
    return dict(status='proposals',room_id=pack['id'],directions=list(hashes),pilot=suite['pilot'],page=str(root/'index.html'),**ZERO)


def open_room(root, key):
    root=Path(root).absolute()
    cfg=c.read_json(root/'room.json');token=cfg.pop('id')
    c.require(c.digest(cfg)==token and cfg['page']==c.file_hash(root/'index.html'),'方案或比较页变化，需重新对照')
    c.require(key in list('ABCDE') and key in cfg['plans'],'该方向不存在')
    folder=root/key; c.require(not folder.is_symlink(),'方案目录不可为链接')
    plan=c.read_json(folder/'plan.json');c.validate(plan)
    c.require(c.digest(plan)==cfg['plans'][key] and plan['direction']['id']==key,'方向计划已变，请核对选项')
    rt=c.runtime_for(plan,folder/'runtime.json')
    return token,folder,plan,rt


def pilot(root,key,out):
    token,base,p,rt=open_room(root,key);sid=p['direction']['pilot']
    c.require(not rt['shots'].get(sid,{}).get('patch'),'返修版不再是原候选；用单镜返修流程')
    c.require(not (base/'runtime.json').exists() or rt.get('desk',{}).get('mode')=='pilot','已进入正式制作，不能改写进度')
    desk.mode_set(p,rt,base,'pilot',sid)
    data=desk.snapshot(p,rt,base)
    c.require(data['queue']==[sid],'缺参考、依赖未通过或已有原单；核对审片台，不重拍')
    c.prepare(p,rt,base,out,[sid])
    preview=desk.preview_order(out,sid)
    if not (base/'runtime.json').exists(): c.save_new(base/'runtime.json',rt)
    return dict(status='preview_only',room_id=token,option=key,shot=sid,watch=p['direction']['test'],preview=preview,**ZERO)


def elected(root,key,token,out,confirmed):
    expected,base,p,rt=open_room(root,key)
    c.require(confirmed and token==expected,'用户需明确选定本轮方向，不能沿用过期方案号')
    sid=p['direction']['pilot'];record=rt['shots'].get(sid,{})
    c.require(not record.get('patch'),'试拍设计已变化，不能当作原对照方案选定')
    if record.get('attachment'):
        takes.verify_original(c.effective_plan(p,rt),rt,sid,base)
    state=desk.snapshot(p,rt,base)
    row=next(r for r in state['rows'] if r['id']==sid)
    c.require(row['status']!='记录待核','选定前请核对原片或原单')
    result=dict(status='direction_selected',option=key,room_id=expected,plan=str(base/'plan.json'),runtime=str(base/'runtime.json'),
                plan_sha256=c.digest(p),pilot=sid,pilot_status=row['status'],pilot_verified=row['status']=='已确认',
                note='继续同一方案目录，保留原单。选择拍法不是验收或付费授权；只对未制作镜头按需预览。',**ZERO)
    c.save_new(out,result);return result


def stills(root,items,out):
    c.require(len(items)>=2 and len({x[0] for x in items})==len(items),'至少选两版已核对关键帧')
    rows=[]; sources=[]; manifest={}
    for key,raw in items:
        token,folder,p,_=open_room(root,key)
        path=c.local_file(Path(raw).absolute(),folder)
        c.require(path.suffix.lower() in ('.png','.jpg','.jpeg') and 0<path.stat().st_size<=30*1024**2,'须使用已确认的本地 PNG/JPEG')
        with path.open('rb') as file: header=file.read(8)
        c.require(header.startswith((b'\x89PNG\r\n\x1a\n',b'\xff\xd8\xff')),'图片内容不符')
        manifest[key]=c.file_hash(path); sources.append(path)
        d=copy.deepcopy(p['direction']);d['still']=key+'.jpg'
        for b,s in zip(d['beats'],p['shots']): b.update({k:s['nine'][k] for k in VISUAL},prompt=s['prompt'])
        rows.append(d)
    dest=Path(out).absolute();dest.mkdir(exist_ok=False,parents=True)
    for path,row in zip(sources,rows):
        c.ffmpeg(['-protocol_whitelist','file,pipe','-i',str(path),'-map','0:v:0','-map_metadata','-1','-frames:v','1','-vf',"scale='min(1100,iw)':-2",'-q:v','2','-update','1','-n',str(dest/row['still'])])
        c.require(manifest[row['id']]==c.file_hash(path),'预览期间参考图改变')
    write_page(dict(title='试拍关键帧对比',story=p['facts']['story'],options=rows,pilot=p['direction']['pilot'],invariants=d['invariants'],seconds=sum(s['duration'] for s in p['shots'])),dest/'index.html')
    c.save_new(dest/'sources.json',dict(room_id=token,originals=manifest))
    return dict(status='keyframe_comparison',room_id=token,page=str(dest/'index.html'),**ZERO)


def compare(root,keys,out):
    c.require(len(keys)>=2 and len(set(keys))==len(keys),'请至少选择两个不同的已试拍方向')
    rows=[];sources=[];control=None;summary=None
    for key in keys:
        token,folder,p,rt=open_room(root,key); sid=p['direction']['pilot']
        c.require(not rt['shots'].get(sid,{}).get('patch'),'试拍已返修，不能混入同条件对照')
        cur=c.effective_plan(p,rt);shot=c.selected(cur,sid)
        c.require(rt['shots'].get(sid,{}).get('attachment'),'缺少 '+key+' 的试拍原片')
        a=takes.verify_original(cur,rt,sid,folder)
        spec=c.spec_for(cur,shot,folder,True)
        marks=c.digest([spec[k] for k in ('shot_id','action','route','model','settings','materials','dialogue','continuity')])
        c.require(control in (None,marks),'镜头、素材、对白或规格不一致')
        control=marks
        if summary is None: summary=dict(story=p['facts']['story'],title='同镜试拍对比',pilot=sid,invariants=p['direction']['invariants'],seconds=sum(s['duration'] for s in p['shots']))
        d=copy.deepcopy(p['direction']); d.update(clip=key+'.mp4')
        for b,s in zip(d['beats'],p['shots']): b.update({k:s['nine'][k] for k in VISUAL},prompt=s['prompt'])
        rows.append(d); sources.append(a)
    root=Path(out).absolute();root.mkdir(exist_ok=False,parents=True)
    for a,r in zip(sources,rows): takes.preview(a,root/r['clip'])
    write_page(dict(summary,options=rows),root/'index.html')
    return dict(status='pilot_comparison',room_id=token,page=str(root/'index.html'),directions=keys,**ZERO)


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    commands=parser.add_subparsers(dest='cmd',required=True)
    for op in ('pitch','pilot','compare','choose','stills'):
        sub=commands.add_parser(op)
        sub.add_argument('--out',required=True)
        if op=='pitch':
            sub.add_argument('--plan',required=True); sub.add_argument('--directions',required=True)
        elif op=='stills':
            sub.add_argument('--room',required=True);sub.add_argument('--still',nargs=2,action='append',required=True)
        else:
            sub.add_argument('--room',required=True)
            sub.add_argument('--option',required=True,action='append' if op=='compare' else 'store')
        if op=='choose':
            sub.add_argument('--room-id',required=True); sub.add_argument('--confirm',action='store_true')
    args=parser.parse_args(argv)
    try:
        if args.cmd=='pitch':
            result=pitch(c.read_json(args.plan),c.read_json(args.directions),Path(args.plan).absolute().parent,args.out)
        elif args.cmd=='pilot': result=pilot(args.room,args.option,args.out)
        elif args.cmd=='stills': result=stills(args.room,args.still,args.out)
        elif args.cmd=='compare': result=compare(args.room,args.option,args.out)
        else: result=elected(args.room,args.option,args.room_id,args.out,args.confirm)
        print(json.dumps(result,ensure_ascii=False,indent=2));return 0
    except (OSError,KeyError,ValueError,AttributeError,TypeError,RuntimeError) as exc:
        print(json.dumps(dict(status='blocked',error=str(exc),**ZERO),ensure_ascii=False),file=sys.stderr);return 2

if __name__=='__main__': sys.exit(main())
