"""Kling B API contracts, draft provenance and fee preview. No autonomous submission."""
import hashlib, json, time, re
from pathlib import Path
from datetime import datetime, timezone
from decimal import Decimal
from urllib.parse import urlencode
import account, jobs

MODEL='kling-4.5-preview'
FINAL='draft-to-video'
VIDEO=('text-video','animate','reference-video')
ROUTES={'image':'/image-generation/kling-4.0','remix':'/omni-video/kling-4.0',
        'text-video':'/text-to-video/'+MODEL,'animate':'/image-to-video/'+MODEL,
        'reference-video':'/image-to-video/'+MODEL,FINAL:'/draft-to-video/'+MODEL}
PRICE='https://klingai.com/document-api/pricing/base/video'

def need(ok,note):
    if not ok:raise ValueError(note)

def digest(key):return hashlib.sha256(key.encode()).hexdigest()

def route(a):
    path=ROUTES[a.action]
    if a.action in VIDEO and a.model=='4.0':
        need(a.action!='reference-video' and a.resolution=='1080p' and a.duration<=30 and not a.prompt_mode and getattr(a,'aspect_ratio',None)!='adaptive','指定 4.0 与本次规格不兼容，不能更改后自动重发')
        path=path.replace(MODEL,'kling-4.0')
    if path.endswith(MODEL):
        need(account.region()=='cn','本包仅接入中国区 4.5，不自动换区域或模型')
        if a.access=='denied':raise ValueError('权限不足，已停止')
        if a.submit_approved is not None:
            need(a.access=='verified','请先人工核实当前账号对本路线及模式的权限，重新预览并确认')
    return path

def settings(a,modern):
    out={'duration':a.duration,'resolution':a.resolution}
    if modern:out['prompt_mode']=a.prompt_mode or 'director'
    if a.action!='animate':out['aspect_ratio']=a.aspect_ratio
    return out

def prompt_limit(text,a,path):
    need(not any(ord(c)<32 and c not in '\r\n\t' for c in text),'提示词含异常控制字符')
    if a.action=='image':en,other=(10000,4200) if len(a.reference)>7 else (50000,21000)
    elif path.endswith(MODEL):en,other=52000,22000
    else:en,other=26000,11000
    ascii_n=sum(c.isascii() for c in text)
    need(ascii_n*other+(len(text)-ascii_n)*en<=en*other,'超出本路线混合字符预算，请保留原意后调整')

def validate_image(data):
    from io import BytesIO
    try:from PIL import Image
    except ImportError:raise ValueError('本地图片输入需 Pillow；见运行手册，未提交') from None
    try:
        with Image.open(BytesIO(data)) as im:
            w,h=im.size
            need(im.format in ('JPEG','PNG') and min(w,h)>=300 and 2*max(w,h)<=5*min(w,h) and w*h<=50000000 and not getattr(im,'is_animated',False),'invalid')
            im.verify()
        with Image.open(BytesIO(data)) as im:im.load()
    except Exception:raise ValueError('需完整 PNG/JPEG，宽高均至少 300，比例 2:5 至 5:2，至多 5000 万像素') from None

def expiration(value):
    s=str(value).strip()
    try:
        if re.fullmatch('[0-9]{10}|[0-9]{13}',s):return int(s)/(1000 if len(s)==13 else 1)
        t=datetime.fromisoformat(s.replace('Z','+00:00'))
        if t.tzinfo:return t.timestamp()
    except (OverflowError,ValueError,OSError):pass
    return None

def record(path,state,row,kind):
    need(not row.get('external_id') or row['external_id']==state.get('external_task_id'),'外部任务号不符')
    info={k:row[k] for k in ('status','usage','billing') if row.get(k) is not None}
    if row['status']=='succeeded':
        outputs=[o for o in row.get('outputs',[]) if o.get('type')==kind]
        need(len(outputs)==1,'产物缺失或不唯一，请核实原单')
        o=outputs[0];info.update(output_id=o.get('id'),actual_duration=o.get('duration'),actual_resolution=o.get('resolution'))
        if state.get('stage')=='draft':
            need(o.get('resolution') in (None,'480p'),'实际分辨率与样片记录不符')
            ex=o.get('expires_at');epoch=expiration(ex)
            info.update(draft_id=o.get('id'),expires_at=ex,expires_utc=datetime.fromtimestamp(epoch,timezone.utc).isoformat() if epoch else None)
    with jobs.state_lock(path):
        now=json.loads(path.read_text(encoding='utf-8'))
        need(all(now.get(k)==state.get(k) for k in ('task_id','credential_sha256','external_task_id','route')),'原任务变更')
        if now.get('draft_id') and info.get('draft_id')!=now['draft_id']:raise ValueError('样片编号变更，需核对原单')
        now.update(info);jobs.save(path,now)
    return info

def load_draft(a):
    path=Path(a.draft_state).resolve();s=json.loads(path.read_text(encoding='utf-8'))
    need(path!=Path(a.state).resolve(),'正片必须另建记录')
    need(s.get('action') in VIDEO and s.get('route')==ROUTES[s['action']] and s.get('stage')=='draft' and s.get('settings',{}).get('resolution')=='480p' and s.get('actual_resolution') in (None,'480p') and s.get('region')==account.region()=='cn','需要同区 4.5 的 480p 原单')
    need(s.get('status')=='succeeded' and s.get('task_id') and s.get('draft_id') and s.get('draft_id')==s.get('output_id') and str(s['draft_id'])==a.watched_id,'需查到成功样片，观看后选择其产物编号，不是任务号')
    need((expiration(s.get('expires_at')) or 0)>time.time(),'转正期限未知或已过期，请核对原单，不重投')
    need(not s.get('final_state'),'已登记正片任务，只可续查原正片')
    if not a.dry_run:
        key,_=account.key_and_source();need(key and s.get('credential_sha256')==digest(key),'请使用样片原账号')
    return path,s

def draft_body(a,assets):
    path,s=load_draft(a)
    seconds=(s.get('usage') or {}).get('output_duration') or s['settings']['duration']
    need(re.fullmatch(r'\d{1,2}(?:\.\d+)?',str(seconds)) and 3<=Decimal(str(seconds))<=45,'原单计费秒数异常')
    a.origin={'state':str(path),'task_id':s['task_id'],'draft_id':a.watched_id,'expires_at':s['expires_at'],'seconds':str(seconds),'aspect_ratio':s['settings'].get('aspect_ratio','随原首帧'),'original_mode':s['settings'].get('prompt_mode'),'credential':s['credential_sha256']}
    assets.append({k:v for k,v in a.origin.items() if k!='credential'})
    return {'draft_id':a.watched_id,'settings':{'resolution':'1080p'}}

def reserve(a,api,key):
    # Just before one approved conversion, verify the original output on the server.
    path,s=load_draft(a)
    need(s.get('credential_sha256')==digest(key)==a.origin['credential'],'账号变更')
    rows=api('cn','/tasks?'+urlencode({'task_ids':s['task_id']}),key)
    need(len(rows)==1 and str(rows[0]['id'])==str(s['task_id']) and rows[0].get('status')=='succeeded','原单未核验')
    row=rows[0];outs=[o for o in row.get('outputs',[]) if o.get('type')=='video']
    need(not row.get('external_id') or row['external_id']==s['external_task_id'],'原单外部编号不一致')
    need(len(outs)==1 and str(outs[0].get('id'))==a.watched_id and outs[0].get('resolution') in (None,'480p') and outs[0].get('expires_at')==a.origin['expires_at'],'样片已变化，请重新查单及预览')
    current=(row.get('usage') or {}).get('output_duration')
    need(current is None or str(current)==a.origin['seconds'],'计费依据变化，请重新查单')
    with jobs.state_lock(path):
        _,new=load_draft(a)
        need(new==s and s['task_id']==a.origin['task_id'] and s['expires_at']==a.origin['expires_at'] and time.time()<a.review_until and account.key_and_source()[0]==key,'预览过期或原记录变更')
        s['final_state']=str(Path(a.state).resolve());jobs.save(path,s)

def annotate(preview,a,path,body):
    model=path.rsplit('/',1)[1];res=body['settings'].get('resolution')
    stage='image' if a.action=='image' else 'conversion' if a.action==FINAL else 'draft' if res=='480p' else 'direct'
    a.stage=stage
    preview.update(model=model,stage=stage,account_estimate=a.estimate or '账户价格待核实')
    if model!=MODEL:return
    if stage=='conversion':
        preview.update(inputs=['draft_id'],draft_id=a.watched_id,aspect_ratio=a.origin['aspect_ratio'],duration_seconds=a.origin['seconds'])
    n=Decimal(str(preview['duration_seconds']));rate=Decimal('0.4' if stage=='draft' else '1.5')
    preview.update(access=a.access,public_price_reference={'as_of':'2026-12-29','url':PRICE,'credits_per_second':str(rate),'estimated_credits':str(n*rate),'not_account_quote':True},billing_type={'direct':'1080p 直接出片','draft':'480p 付费样片，不含转正','conversion':'原样片转 1080p，另行计费'}[stage])
    if stage=='draft':preview['optional_later_credits']=str(n*Decimal('1.5'))
