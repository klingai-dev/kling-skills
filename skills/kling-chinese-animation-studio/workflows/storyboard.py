"""Offline Chinese animation shot planner. No network, no authorization or rendering."""
import argparse, csv, json, re, sys
from pathlib import Path

# visual grammar, movement, editorial note, review cue, sound direction
ART = {
 '水墨': ('宣纸本色，淡墨破浓墨，远景干笔、近处湿笔，留出大片未落墨的空处', '主体轮廓稳住，先行笔再收势，只在动作落点洇开，余波慢半拍', '动作停稳后留白，必要时另做叠化', '墨色是否越过主体边缘，留白有没有被雾填满', '箫声留空，落点后再接一声泛音'),
 '剪纸': ('镂空纸边，前后两层套色，平视可见手剪小缺口，保留原配色', '硬纸片绕单一铰点分拍摆动，停一下再弹回，关节外保持刚性', '踩动作重音硬切', '关节是否漂移，纸边有没有变软或长出厚体积', '木鱼短点，第二拍留空'),
 '工笔重彩': ('绢本细线闭合，矿物色平涂，水纹或云纹有序反复，纹样疏密有别', '眼神先到，身段画弧跟上，落点亮相一拍，衣带或装饰稍后收住', '亮相后硬切，跨时空可另做叠化', '闭合线是否断开，纹样是否滑动，亮相是否可读', '锣鼓在落点收住，不压念白'),
 '木偶': ('微缩布景，手刻木纹与棉麻接缝可辨，柔光方向固定，脚下有接触影', '重心先移再抬动肢体，分成几个清楚的定格姿态，落地后停一拍', '稳定姿态间硬切', '足底是否漂移，木纹是否爬动，身体是否变成橡胶', '木块轻响，停顿后拨一根弦')
}

def need(value, error):
    if not value: raise ValueError(error)

def text(x): return isinstance(x, str) and x.strip() and '\n' not in x and '\r' not in x and '\0' not in x

def ident(x): return text(x) and re.fullmatch('[A-Za-z][A-Za-z0-9_-]{0,63}', x)

def number(x): return type(x) is int and x>0

def pack(x): return json.dumps(x,ensure_ascii=False,indent=2)+'\n'

def safe(x): return "'"+x if isinstance(x,str) and x.lstrip().startswith(('=', '+','-', '@')) else x

def write(path,body):
    with path.open('x',encoding='utf-8') as out: out.write(body)

def validate(p):
    need(set(p)==set('project_id version title style ratio resolution total_s palette assets scenes shots'.split()),'项目字段与模板不符')
    need(ident(p['project_id']) and number(p['version']) and text(p['title']),'项目标识、版本或片名无效')
    need(p['style'] in ART and text(p['palette']),'请选择一种画法并填写全片色板')
    need(p['ratio'] in ('16:9','9:16','4:3','3:4','1:1','21:9') and p['resolution'] in ('480p','1080p'),'规格不支持')
    need(isinstance(p['shots'],list) and p['shots'] and number(p['total_s']),'需要镜头和计划总秒数')
    for lib in ('assets','scenes'):
        need(isinstance(p[lib],dict) and all(ident(k) and text(v) for k,v in p[lib].items()),'资产ID或说明不合规')
    need(not set(p['assets']).intersection(p['scenes']),'角色/道具和场景不能重号')
    ids=set(); prev=None; total=0; bound={}
    for s in p['shots']:
        sid=s['id']; need(ident(sid) and sid.lower() not in ids and number(s['version']),'镜号重复或版本无效'); ids.add(sid.lower())
        choices=s.get('takes',{})
        need(isinstance(choices,dict) and set(choices)<=set(ART) and all(text(v) for v in choices.values()),sid+' 画法分案不合规')
        if 'cut_reason' in s: need(text(s['cut_reason']),sid+' 转场说明为空')
        need(set(s)<=set('id version scene cast duration_s camera start action end focus vo route references frame_inputs cut_reason takes'.split()),sid+' 含不支持字段，不能静默忽略')
        need(s['scene'] in p['scenes'] and isinstance(s['cast'],list) and len(s['cast'])==len(set(s['cast'])) and set(s['cast'])<=set(p['assets']),sid+' 缺场景或资产')
        need(all(text(s[k]) for k in ('start','action','end','camera','focus')) and (s.get('vo','')=='' or text(s['vo'])),sid+' 请写清起势、主动作、落点、镜头和检查重点')
        if prev and (prev['end']!=s['start'] or prev['scene']!=s['scene']): need(text(s.get('cut_reason')),sid+' 接点不符或换景，请核对或注明cut_reason')
        prev=s; n=s['duration_s']; need(number(n) and 3<=n<=45,sid+' 时长须为3–45整数秒');total+=n
        refs=s.get('references',[]); frames=s.get('frame_inputs',{}); route=s['route']
        need(isinstance(refs,list) and isinstance(frames,dict),sid+' 素材格式错误')
        if route=='text_video': need(not refs and not frames,sid+' 文字镜头不能夹带素材')
        elif route=='first_last_frame':
            need(not refs and 'first_id' in frames and set(frames)<={'first_id','last_id'} and all(text(v) and '://' not in v for v in frames.values()),sid+' 必须有本地首帧且不混用多参考')
        elif route=='multi_reference':
            need(not frames and 1<=len(refs)<=9,sid+' 多参考需1–9张，不混首尾帧')
            labels=set();roles=set();paths=set()
            for r in refs:
                i=r['id'];role=r['role'];file=r['local_path']
                need(set(r)=={'id','role','local_path'} and i in s['cast']+[s['scene']] and i not in labels and text(role) and '@' not in role and role not in roles and text(file) and '://' not in file and file not in paths,sid+' 检查图号、独立职责与本地路径')
                need(bound.setdefault(i,file)==file,sid+' 同一资产引用不同来源，先确认并分版本')
                labels.add(i);roles.add(role);paths.add(file)
        else: raise ValueError(sid+' 生成路径未知')
    need(total==p['total_s'],'镜头总时长与目标不一致')

def task(p,s):
    style=p['style']; art,motion,*_=ART[style]; refs=s.get('references',[])
    motion=s.get('takes',{}).get(style,motion)
    scope=s['cast']+[s['scene']]; assets={**p['assets'],**p['scenes']}
    lines=['@'+r['id']+' '+r['role']+'：'+assets[r['id']] for r in refs]
    lines += ['原创'+style+'动画，单一连续画面，不分格，不出现设定板、题字或字幕。'+art+'。'+p['palette']+'。',
              '造型与场景：'+'；'.join(assets[k] for k in scope),s['camera']+'。起势：'+s['start']+'。主动作：'+s['action']+'。落点：'+s['end']+'。',
              '表演节奏：'+motion+'。本镜重点：'+s['focus']+'。不加对白、旁白或配乐。']
    return dict(shot_id=s['id'],shot_version=s['version'],duration_s=s['duration_s'],route=s['route'],resolution=p['resolution'],mode='director',aspect_ratio=None if s['route']=='first_last_frame' else p['ratio'],prompt='\n'.join(lines),references=refs,frame_inputs=s.get('frame_inputs',{}),text_only_anchors=[i for i in scope if i not in [r['id'] for r in refs]] if s['route']!='first_last_frame' else [],status='not_run')

def compare(p,s):
    out=[f"# {p['title']} · {s['id']} · 四种拍法（文字提案）",'',f"同一镜 {s['duration_s']} 秒｜{s['camera']}。{s['start']} → {s['action']} → {s['end']}。",'固定辨识点与构图。下列是四个独立方向，不要拼入同一条视频。']
    for style,(paint,move,cut,qc,music) in ART.items():
        move=s.get('takes',{}).get(style,move)
        out += ['', '## '+style,paint+'。'+move+'。','剪辑：'+cut+'。声音设计：'+music+'。','试拍看点：'+qc+'？']
    return '\n'.join(out)+'\n'

def export(p,source,chosen,out):
    out.mkdir(parents=True,exist_ok=False)
    chosen_ids={s['id'] for s in chosen}; tasks=[task(p,s) for s in chosen]
    handoff=dict(project_id=p['project_id'],project_version=p['version'],project_directory=str(source.parent.resolve()),tasks=tasks,submitted=0)
    write(out/'execution-handoff.json',pack(handoff))
    style=p['style']; paint,move,cut,qc,music=ART[style]
    card=[p['title']+' · '+style,p['palette'],paint,move,'动作接点：'+cut,'民乐提示（非音轨）：'+music,'','角色与道具']
    card += [k+'：'+v for k,v in p['assets'].items()]+['','场景']+[k+'：'+v for k,v in p['scenes'].items()]
    card+=['','仅为画面计划，文字锚点不等于传图。参考图须核对来源、授权、构图和版本。']
    write(out/'lookbook.md','\n\n'.join(card)+'\n')
    elapsed=0; notes=['# 待人工验收 · 未生成','请看完整片段；抽帧仅用于定位。'+qc+'？','检查片头闪板、主体色板、动作方向、声画、字幕及相邻镜头。']
    with (out/'shots.csv').open('x',newline='',encoding='utf-8-sig') as f:
        w=csv.writer(f); w.writerow(['镜号','镜版','本次候选','起秒','止秒','场景','角色/道具','机位','起势','主动作','落点','转场说明','旁白草案（未合成）','验收重点','素材模式'])
        for s in p['shots']:
            sid=s['id']; stop=elapsed+s['duration_s'];pick=sid in chosen_ids
            w.writerow([safe(v) for v in [sid,s['version'],'是' if pick else '否',elapsed,stop,s['scene'],'/'.join(s['cast']),s['camera'],s['start'],s['action'],s['end'],s.get('cut_reason',cut),s.get('vo',''),s['focus'],s['route']]])
            if pick:notes+=['',f"## {sid} · v{s['version']} · {elapsed}–{stop} 秒",s['focus'],s['start']+' → '+s['end'],'实际片段与时间点：____ 观察：____ 保留项：____ 仅改：____ 复核人和结论：待核']
            elapsed=stop
    for t in tasks:write(out/(t['shot_id']+'.txt'),t['prompt']+'\n')
    write(out/'review.md','\n\n'.join(notes)+'\n')

def main():
    ap=argparse.ArgumentParser(description=__doc__); sub=ap.add_subparsers(dest='cmd',required=True)
    for key in ['check','compare','export','revise']:
        q=sub.add_parser(key);q.add_argument('project',type=Path)
        if key!='check':
            q.add_argument('--shot',required=key!='export');q.add_argument('--out',required=True,type=Path)
        if key=='revise':
            q.add_argument('--field',choices=['action','camera','focus','vo'],required=True);q.add_argument('--value',required=True)
    a=ap.parse_args();src=a.project
    need(src.is_file() and not src.is_symlink(),'项目必须是本地普通文件')
    p=json.loads(src.read_text(encoding='utf-8-sig'));validate(p)
    result=dict(project=p['project_id'],version=p['version'],seconds=p['total_s'],submitted=0)
    if a.cmd!='check':
        shots=[s for s in p['shots'] if a.shot is None or s['id']==a.shot];need(shots,'镜号不存在')
        s=shots[0];result['selected']=[row['id'] for row in shots]
        if a.cmd=='compare':write(a.out,compare(p,s))
        elif a.cmd=='export':export(p,src,shots,a.out)
        else:
            need(src.resolve().parent==a.out.resolve().parent,'新项目须与原项目同目录，避免相对素材错位')
            need(s.get(a.field,'')!=a.value,'未发生变化');i=p['shots'].index(s)
            if a.field=='action': s.pop('takes',None)
            s[a.field]=a.value;s['version']+=1;p['version']+=1;validate(p)
            result.update(version=p['version'],changed=a.field,check_neighbors=[p['shots'][j]['id'] for j in (i-1,i+1) if 0<=j<len(p['shots'])],next_step='旁白另行处理，不重拍画面' if a.field=='vo' else '只重新导出指定镜号，重新预览和授权')
            write(a.out,pack(p))
    print(pack(result))

if __name__=='__main__':
    try:main()
    except (ValueError,TypeError,KeyError,AttributeError,OSError) as exc:sys.exit('分镜检查未通过：'+str(exc))
