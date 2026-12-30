"""Offline edit sheet / one unit per request. Python 3.9+. No batch POST.
2.1.0: grid boards default to a single first-frame reference sheet (Kling 4.5 method);
multi-image reference stays as an explicit fallback route."""
import argparse, csv, json, math, re, sys, tempfile
from pathlib import Path
import account, contract, preflight, studio

KIND = 'grid'
SLUG = account.package_metadata()['skillId']
SHEET = ("REFERENCE SHEET. The first frame is not part of the film: it is a reference sheet. "
         "The sheet is silent and is not shown: the film begins on the very next frame with a hard cut to shot 1, "
         "full frame, and never shows the sheet or its panels again. The panels are design reference only. "
         "All timings count from the cut.")
SHEET_CHARS = 16000
GRID_ROLE = '只借整板中各格构图、人物位置与节拍顺序，逐时展开为全屏画面'

def need(ok,msg):
    if not ok: raise ValueError(msg)

def text(t):
    need(isinstance(t,str) and t.strip() and '\x00' not in t,'需提供非空正文')
    return t

def ident(t):
    need(re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]{0,39}',text(t)),'编号须字母开头、只含英文数字或 _ -')
    return t

def read(p): return json.loads(Path(p).read_text(encoding='utf-8-sig'))

def out(p,x):
    with Path(p).open('x',encoding='utf8') as f: json.dump(x,f,ensure_ascii=False,indent=2)

def video_stage(s): return KIND!='story' or s['mode']=='keyframe'

def route(s): return s.get('route','first_frame') if KIND=='grid' else ''

def num(v):
    return str(int(v)) if float(v).is_integer() else ('%g' % v)

def position(s,pos):
    c=s['cols']; row,col=divmod(pos-1,c)
    if s['rows']==1: return f'从左数第{col+1}格'
    if c==1: return f'从上数第{row+1}格'
    return f'第{row+1}行从左数第{col+1}格'

def beat_pos(s,k):
    order=s.get('order') or list(range(1,len(s['beats'])+1))
    return order[k-1]

def spans(s):
    a=0;rows=[]
    for r in s['beats']:
        rows.append((a,r['end'],r));a=r['end']
    return rows

def check(p):
    need(p['skill']==SLUG,'请使用对应的技能包')
    ident(p['project']);text(p['look'])
    need(p['ratio'] in contract.VIDEO_RATIOS[:-1],'项目必须选定可用的固定画幅')
    need(isinstance(p['shots'],list) and 1<=len(p['shots'])<=100,'项目需1–100个单元')
    previous=None; seen=set(); total=0
    for s in p['shots']:
        i=ident(s['id']); need(i.lower() not in seen,'镜号重复');seen.add(i.lower())
        need(type(s['revision']) is int and s['revision']>0,'版本号须为正整数')
        need(type(s['seconds']) is int and 3<=s['seconds']<=(30 if KIND=='action' else 45),'时长越界，请先拆镜确认')
        text(s['in']);text(s['out']);text(s['body']);total+=s['seconds']
        if previous and previous!=s['in']: need(isinstance(s.get('transition'),str) and s['transition'].strip(),'上下镜状态不符，须补转场或修正起态')
        previous=s['out']
        if KIND=='story':
            need(s['mode'] in ('direct','keyframe') and type(s['verbatim']) is bool,'指定 direct/keyframe 及是否复用原文')
            if s['mode']=='keyframe': text(s['frame'])
            if s['mode']=='direct': need(not s.get('board') and not s.get('last'),'直出不可暗带首尾帧')
        else:
            need(s['source'] in ('existing','design'),'明确从已有板还是从构思开始')
            if s['source']=='existing': text(s.get('board'))
            b=s['beats'];need(isinstance(b,list) and (1 if KIND=='action' else 2)<=len(b)<=(8 if KIND=='action' else 9),'节拍数超出板容量')
            start=0
            for n,row in enumerate(b,1):
                need(type(row['n']) is int and row['n']==n,'按确认的时间顺序填写，序号须从1连续')
                v=row['end'];need(type(v) in (float,int) and math.isfinite(v) and start<v<=s['seconds'],'节拍必须严格递增且不能越界');start=v
                text(row['action']);text(row['camera'])
            need(start==s['seconds'],'节拍末点须等于本段时长')
            if KIND=='action':
                need(isinstance(s['cast'],list) and len(s['cast'])>0 and len(set(s['cast']))==len(s['cast']),'列出每位角色的唯一编号')
                for name in s['cast']: ident(name)
            else:
                need(s['cut'] in ('continuous','cuts'),'区分连续动作和内部切镜')
                need(type(s['cols']) is int and type(s['rows']) is int and min(s['cols'],s['rows'])>0 and len(b)==s['cols']*s['rows'],'行列与格数不符')
                if s['source']=='existing' or s.get('order'):
                    order=s['order'];need(isinstance(order,list) and all(type(o) is int for o in order) and sorted(order)==list(range(1,len(b)+1)),'已有板须核对每拍在原图的位置，不可漏格、重格')
                need(route(s) in ('first_frame','references'),'route 只能为 first_frame（整板当首帧）或 references（多图参考备选）')
                if route(s)=='first_frame':
                    need(not s.get('sheet_ratio') or s['sheet_ratio']==p['ratio'],'整板当首帧时画布比例须等于成片画幅，由整板决定画幅；不能用 sheet_ratio 另设比例')
                    a,c=p['ratio'].split(':');cell=(int(a)/int(c))*s['rows']/s['cols']
                    need(0.4<=cell<=2.5,'当前行列使单格比例超出0.4–2.5，请改用更接近方形的行列或拆分本段')
        names=set()
        for r in s.get('refs',[]):
            k=ident(r['id']);text(r['role']);text(r['path']);need(k not in names and k!='board','参考ID重复或为保留名');names.add(k)
        need(len(names)<=(9 if KIND=='story' else 8),'图片数量超出本流程规划上限，先确认取舍')
    need(type(p['total']) is int and total==p['total'],'总时长与各段合计不符')

def timings(s):
    a=0;lines=[]
    for r in s.get('beats',[]):
        lines.append(f"{r['n']}. {num(a)}–{num(r['end'])}s　{r['action']}；机位：{r['camera']}");a=r['end']
    return '\n'.join(lines)

def board_prompt(p,s):
    return (f"{s['rows']}行{s['cols']}列等大分格分镜板，整张画布{p['ratio']}。"
            "每格是一幅独立的完整分镜画面，人物、服装、场景与道具统一。"
            "格内不写任何数字、字母、角标、时间码、对白、箭头、水印或装饰边框，只保留等大分格的细线。")

def grid_first_prompt(p,s):
    pmap='Panel Map: 整板为%d行%d列；' % (s['rows'],s['cols']) + '；'.join(
        f"{position(s,beat_pos(s,k))}是第{k}拍（{num(a)}–{num(e)}秒）的构图参考：{r['action']}"
        for k,(a,e,r) in enumerate(spans(s),1)) + '。只借各格的人物位置、构图与节拍顺序，不把各格当作连续画幅。'
    shots='\n'.join(f"Shot {k}，{num(a)}–{num(e)}秒，{r['camera']}。{r['action']}。" for k,(a,e,r) in enumerate(spans(s),1))
    motion=('各拍是同一条连续动作轨迹，机位与视线连续演进，不切镜。' if s['cut']=='continuous'
            else '只在各拍边界切镜，切点前后动作与视线匹配。')
    tail=('开场第一帧直接全屏进入Shot 1，参考板与各格此后不再出现；人物不从格中飞出，不平移或扫视整板版面；'
          '画面不出现格线、分隔框、编号、时间码、箭头、文字、水印或分屏。')
    prompt='\n'.join([SHEET,pmap,f"画面设定：{p['look']}。起态：{s['in']}。末态：{s['out']}。"+s.get('transition',''),
                      s['body'],shots,motion+tail])
    need(len(prompt)<=SHEET_CHARS,'整板首帧提示词超过16000字符保守上限，请精简正文或拆分本段')
    return prompt

def grid_reference_prompt(p,s,ref):
    common=f"{p['look']}。起始：{s['in']}。结束：{s['out']}。"+s.get('transition','')
    order='→'.join(f"第{k}拍取{position(s,beat_pos(s,k))}" for k in range(1,len(s['beats'])+1))
    motion='同机位轨迹连续演进，不切镜。' if s['cut']=='continuous' else '只在指定节拍边界切镜，前后动作匹配。'
    core='\n'.join([common,s['body'],'物理位置从左上角起逐行编号；按时间播放：'+order,timings(s)])
    return '\n'.join(filter(None,['@board '+GRID_ROLE,ref,core,
        motion+'第一帧即全屏剧情，禁止格线、编号、时间码、箭头、文字、分屏和整板闪现；人物不从格中飞出，不平移扫视整板。']))

def prompts(p,s):
    common=f"{p['look']}。起始：{s['in']}。结束：{s['out']}。"+s.get('transition','')
    ref='\n'.join('@'+r['id']+' '+r['role'] for r in s.get('refs',[]))
    if KIND=='story':
        frame='单张无字干净起始帧，不拼图。'+p['look']+'。'+s.get('frame','') if video_stage(s) else ''
        note='参考图只用于锁定对应身份、场景或道具，不拼贴成整板、不分屏带入画面；第一帧即全屏剧情。' if (ref and not frame) else ''
        body=s['body'] if s['verbatim'] else common+'\n'+s['body']
        return ('\n'.join(filter(None,[ref,frame])) if frame else '', '\n'.join(filter(None,['' if frame else ref,note,body])))
    if KIND=='action':
        lead='2行4列动作预演板，按从左到右、从上到下。只画黑色火柴人、浅灰空间线和动作箭头，英文短标，余格留空。粗铅笔白底，落脚点、地平线、实线肢体方向和虚线整体位移；标明景别和镜头运动。角色固定编号：'+','.join(s['cast'])
        role='仅借动作顺序、空间、重心与轨迹，不借火柴人外观'
        motion='保持起势、重心转移、落地和回稳的物理连贯性，机位与视线不越轴。'
        where='；'.join(f"第{r['n']}拍在第{(r['n']-1)//4+1}行第{(r['n']-1)%4+1}格" for r in s['beats'])
        core='\n'.join([common,s['body'],timings(s),'预演板2行4列，物理位置从左上角起逐行编号：'+where+'。'])
        frame='\n'.join(filter(None,[lead,s['body']+'\n'+timings(s)]))
        movie='\n'.join(filter(None,['@board '+role,ref,core,
            motion+'从第一帧起就是全屏真实人物与场景，禁止格线、时间码、编号、箭头、整板闪现和分屏；人物不从格中飞出，不平移扫视整板。']))
        return frame,movie
    # grid
    if route(s)=='first_frame':
        frame='\n'.join(filter(None,[ref,board_prompt(p,s),'统一设定：'+p['look']+'。']))
        return frame,grid_first_prompt(p,s)
    frame='\n'.join(filter(None,[ref,board_prompt(p,s),'统一设定：'+p['look']+'。']))
    return frame,grid_reference_prompt(p,s,ref)

def local(folder,name):
    t=folder/text(name);need(not t.is_symlink() and t.is_file() and t.suffix.lower() in ('.png','.jpg','.jpeg'),'需要本地非链接PNG/JPEG：'+str(name));return str(t.absolute())

def check_board(p,s,path):
    m=preflight.image(path);w,h=m['width'],m['height']
    a,b=p['ratio'].split(':');target=int(a)/int(b)
    need(abs(w/h-target)<=0.01,f'整板{w}x{h}的比例与成片画幅{p["ratio"]}不一致；请先用 sheet.py fit 只在整板外圈补黑边居中，不拉伸、不裁剪')
    need(300<=w<=4096 and 300<=h<=4096,'整板宽高须各在300–4096像素；可先用 sheet.py fit 等比缩小')
    need(min(w//s['cols'],h//s['rows'])>=256,'单格短边不足256像素，细节不清；请减少格数或换更大的整板')
    return dict(width=w,height=h,ratio=p['ratio'],cell_width=w//s['cols'],cell_height=h//s['rows'])

def pack(p,s,folder,stage):
    image=stage=='image';has=video_stage(s);frame,video=prompts(p,s)
    if image:
        need(has and not s.get('board') and s.get('source')!='existing','已有图应直接复用；不自动制图')
    refs=[] if image and KIND=='action' else s.get('refs',[])
    if not image and KIND=='action':
        for name in s['cast']:
            need(any(r['id']==name and r.get('kind')=='three_view' for r in refs),'缺少角色三视图：'+name)
    if image: action='image'
    elif has:
        board=local(folder,s.get('board'));need(s.get('approved_sha256')==preflight.sha(board),'先人工确认对应定稿图及其内容指纹')
        if KIND=='story': action='animate';refs=[]
        elif KIND=='grid' and route(s)=='first_frame':
            check_board(p,s,board);action='animate';refs=[]
        elif KIND=='grid':
            action='reference-video'; refs=[dict(id='board',role=GRID_ROLE,path=board)]+refs
        else: action='reference-video'; refs=[dict(id='board',role=video.splitlines()[0][7:],path=board)]+refs
    else: action='reference-video' if refs else 'text-video'
    opts=[]
    if action=='animate':
        opts+=['--first',board]
        if s.get('last'): opts+=['--last',local(folder,s['last'])]
    else:
        ratio=s.get('sheet_ratio',p['ratio']) if image and KIND!='story' else p['ratio']
        opts+=['--aspect-ratio',ratio]
    for r in refs: opts+=['--reference',local(folder,r['path']),'--reference-id',r['id'],'--reference-role',r['role']]
    return action,opts,frame if image else video

def export(p,folder):
    d=Path(folder); d.mkdir(parents=True,exist_ok=False);at=0; pictures=0
    def cell(s): return "'"+s if isinstance(s,str) and s.lstrip().startswith(('=','+','-','@')) else s
    with (d/'shots.csv').open('x',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f);w.writerow(['编号','版本','起秒','止秒','起态','终态','转场','内容','节拍','路径','待确认'])
        for s in p['shots']:
            i=s['id'];im,vid=prompts(p,s);make=bool(im and not s.get('board'));pictures+=int(make)
            if make: (d/(i+'-image.txt')).write_text(im,encoding='utf8')
            (d/(i+'-video.txt')).write_text(vid,encoding='utf8')
            w.writerow([cell(x) for x in [i,s['revision'],at,at+s['seconds'],s['in'],s['out'],s.get('transition',''),s['body'],timings(s),s.get('mode',s.get('source')),'制图后审图' if make else ('核对定稿' if im else '核对正文')]])
            at+=s['seconds']
    out(d/'plan.json',p)
    return dict(folder=str(d),planned_new_images=pictures,planned_clips=len(p['shots']),seconds=at,generation_tasks=0,note='假设全做且其他参考已齐，不含另制资产、旁白与返修；不是授权。plan.json 是归档，素材路径相对原计划。')

def run(a):
    src=Path(a.plan).absolute();p=read(src);check(p)
    if a.op=='export':return export(p,a.out)
    s=next((x for x in p['shots'] if x['id']==a.id),None);need(s,'无此镜号')
    if a.op=='fingerprint':
        need(video_stage(s),'本镜无需预制底图');path=local(src.parent,s.get('board'));return dict(file=path,sha256=preflight.sha(path),approved=False,generation_tasks=0)
    action,opts,prompt=pack(p,s,src.parent,a.stage)
    if a.stage=='video': opts+=['--duration',str(s['seconds']),'--resolution',a.resolution]
    if a.quote_file: opts+=['--quote-file',a.quote_file]
    if a.dry_run: opts+=['--dry-run']
    if a.submit_approved: opts+=['--submit-approved',a.submit_approved]
    with tempfile.TemporaryDirectory() as d:
        t=Path(d)/'prompt.txt';t.write_text(prompt,encoding='utf8')
        args=studio.parser().parse_args([action,'--state',a.state,'--prompt-file',str(t)]+opts)
        context=dict(project=p['project'],unit=s['id'],revision=s['revision'],stage=a.stage,kind=KIND,unit_sha256=preflight.digest([p['look'],p['ratio'],s]))
        args.shot_context=context
        result=studio.submit(args)
        if a.submit_approved: return {k:result.get(k) for k in ('task_id','external_task_id','status','model')}
        result['unit']=context
        return result

def main():
    c=argparse.ArgumentParser(description=__doc__);cmd=c.add_subparsers(dest='op',required=True)
    for mode in ['export','fingerprint','request']:
        r=cmd.add_parser(mode);r.add_argument('--plan',required=True)
        if mode=='export':r.add_argument('--out',required=True)
        else:r.add_argument('--id',required=True)
        if mode!='request':continue
        r.add_argument('--stage',choices=['image','video'],required=True);r.add_argument('--state',required=True)
        r.add_argument('--resolution',choices=['480p','1080p'],default='1080p');r.add_argument('--quote-file')
        g=r.add_mutually_exclusive_group();g.add_argument('--dry-run',action='store_true');g.add_argument('--submit-approved')
    print(json.dumps(run(c.parse_args()),ensure_ascii=False))
if __name__=='__main__':
    try:main()
    except (ValueError,OSError,TypeError,KeyError,AttributeError,IndexError) as e:sys.exit('未继续；若已有提交记录只查原单。'+str(e))
