"""Single drama cutaway. Local planning and handoff only. Use tour.item for review."""
from pathlib import Path
import argparse, json, uuid
import tour as t

PURPOSES={
 'establish': ('环境建立','Wide establishing view. Keep the entrance, approach and a sense of scale legible in one frame.'),
 'mood': ('情绪空镜','A restrained detail or medium view with negative space. Linger on a trace left in the space.'),
 'transition': ('转场空镜','Compose around one clear cut motif, keeping the opening and closing compositions clean.')}


def plan(a):
    purpose,framing=PURPOSES[a.purpose]
    for key in ('location','visual','label','anchor','light','before','after','motion','camera'):
        t.need(t.nonempty(getattr(a,key)), '空镜信息不能为空：'+key)
    t.need((a.source=='existing')==bool(a.file),'使用定稿图请选择 existing 并给出原图，不自动改成文字生成')
    if a.source!='existing': t.need(not a.rights and not a.empty_checked and not a.note,'只有采用定稿图才填写图像检查记录')
    info=dict(label=a.label,purpose=purpose,light=a.light,anchor=a.anchor,before=a.before,after=a.after)
    still=f'{a.location}. {a.visual}. {framing} Cinematic period drama, believable scale, one frame, {a.ratio}.'
    motion=f'One continuous {a.seconds}-second take. {a.camera}. {a.motion}. Lock spatial layout, straight lines and object count. Do not introduce new objects.'
    s=dict(id='S01',iv=1,vv=1,source=a.source,seconds=a.seconds,resolution=a.resolution,title=a.location,space=a.location,frame=purpose,wonder=a.visual,activity='无人',move=a.camera,still=still,motion=motion,link=a.before+' → '+a.after)
    p=dict(format='palace-tour/2',project_id=uuid.uuid4().hex,version=1,mode='flex',theme='plate',look='script',ratio=a.ratio,shots=[s],plate=info)
    if a.source=='existing':
        t.need(a.rights and a.empty_checked and t.nonempty(a.note),'须确认图像使用权、无人画面及实图观察')
        src=Path(a.file); t.need(not src.is_symlink() and src.is_file(),'请提供本地原图')
        t.ratio_ok(t.preflight.image(src),p)
        s['input']=dict(file=str(src.resolve()),sha256=t.preflight.sha(src),note=a.note,approved=True,empty_checked=True)
    card=t.board(p); dest=t.jobs.checked_path(Path(a.folder)/'tour-v1.json')
    dest.parent.mkdir(parents=True,exist_ok=False)
    return dict(plan=t.save(dest,p),generation_tasks=0,**card)


def handoff(a):
    path=t.jobs.checked_path(a.plan); p=t.read(path); root=path.parent; rows=t.check(p)
    t.need('plate' in p and path.name==f"tour-v{p['version']}.json" and not (root/f"tour-v{p['version']+1}.json").exists(),'请使用最新空镜版本')
    # Requires both QC and signed-off edit handles. No plan alone counts as footage.
    t.timeline(root,p); s=rows[0]; state=t.read(t.target(root,s,'video')); file=Path(state['file'])
    m=t.media.probe(file); t.need(t.preflight.sha(file)==state['file_sha256'],'交接素材有变')
    record=dict(scene=p['plate'],project_version=p['version'],shot=s['id'],source=s['source'],video_version=s['vv'],
                location=s['space'],visual=s['wonder'],movement=s['motion'],ratio=p['ratio'],
                actual={k:m.get(k) for k in ('duration','width','height','fps','has_audio')},
                media=file.name,sha256=state['file_sha256'],task_id=state['task_id'],
                image_sha256=None if s['source']=='text' else t.preflight.sha(Path(t.first(root,p,s)[0])),
                qc_note=state['qc']['note'],cut_note=t.read(root/f"joins-v{p['version']}.json")['note'],
                scope='原片内部交接；未证明与未提供的相邻正片匹配。剪辑副本另验。')
    dest=root/f"handoff-v{p['version']}.json"
    if dest.exists(): t.need(t.read(dest)==record,'交接记录变化，禁止覆盖')
    else: t.save(dest,record)
    return dict(handoff=str(dest),generation_tasks=0)


def main():
    parser=argparse.ArgumentParser(description=__doc__); sub=parser.add_subparsers(dest='cmd',required=True)
    new=sub.add_parser('new'); new.add_argument('folder'); new.add_argument('--purpose',choices=PURPOSES,required=True)
    for k in ('location','visual','anchor','light','motion'): new.add_argument('--'+k,required=True)
    new.add_argument('--label',default='未编号空镜');new.add_argument('--camera',default='Locked camera')
    new.add_argument('--before',default='前镜未提供，保留起幅');new.add_argument('--after',default='后镜未提供，保留落幅')
    new.add_argument('--ratio',choices=['16:9','9:16'],default='16:9');new.add_argument('--seconds',type=int,default=5)
    new.add_argument('--resolution',choices=['1080p','480p'],default='1080p');new.add_argument('--source',choices=['existing','generate','text'],default='text')
    new.add_argument('--file');new.add_argument('--note');new.add_argument('--rights',action='store_true');new.add_argument('--empty-checked',action='store_true')
    sub.add_parser('handoff').add_argument('plan');a=parser.parse_args()
    return plan(a) if a.cmd=='new' else handoff(a)


if __name__=='__main__':
    try: print(json.dumps(main(),ensure_ascii=False,indent=2))
    except (ValueError,TypeError,KeyError,OSError,IndexError) as error:
        raise SystemExit('核对空镜及验收记录，不自动生成：'+str(error))
