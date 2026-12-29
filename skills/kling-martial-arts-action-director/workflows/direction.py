"""Offline action direction for fictional performances. Never calls a provider."""
from pathlib import Path
import copy, csv, math, re

# label, one visual question. These are directing intentions, not API controls.
MODES = {
 'track': ('高速跟拍','主体加速时，背景地标能否交代前进方向？'),
 'low': ('低机位追踪','脚下与地面是否可辨，抬高时是否丢了主体？'),
 'pov': ('第一人称','视点始终属于同一人吗？切回客观镜头前有没有切点？'),
 'fpv': ('FPV穿行','从通道到出口的路径是否开放，是否发生穿人穿墙？'),
 'long': ('动作长镜头','起幅到落幅是否连续可达，有没有暗切或换人？'),
 'ramp': ('变速跟随','慢的是哪个反应，何时恢复原速？'),
 'environment': ('环境反馈','环境变化有明确来由，且未盖住人物吗？'),
 'group': ('多人调度','谁接过视觉中心，其他人去向是否清楚？'),
 'fixed': ('固定观察','人物轮廓与前后位置能否在同一画面读清？')}
ACCENTS={'lead':'起势','peak':'重拍','release':'收束','link':'推进'}
# label, editable field, competing explanation, smallest edit, how to test.
ISSUES={
 'impact':('打击感弱','impact','反应与动作脱节，或镜头先切走了','只补一处跟随表演的衣料、表情或环境余动；不靠闪白','静音看，能否指出动作开始、回应出现和局面改变？'),
 'dance':('像排舞','response','双方同时复位，或表演原本要求同步','只改回应的先后关系，保留已定结局','两人不再无缘无故同步停下；原设定若是同步动作则不改。'),
 'slow':('拖沓','pace','起幅在等待，或有意留白被误读','只去掉无信息的等待；保留反应，不增加事件','第一处有效变化是否提前，关键回应是否仍完整？'),
 'uniform':('全程一个速度','pace','节拍虽密但每次停顿等长','限定一处短停，写出恢复动作的触发点','能否辨别本段唯一的重拍和回速点？'),
 'blur':('太快看不清','camera','关键变化时机位也在急转，或原片压缩严重','只在关键回应时稳住同侧构图，先不降低动作速度','静音正常速度看一遍，谁先谁后是否说得清？'),
 'axis':('左右跳变','camera','换机位前丢了地标，也可能发生真实换位','先让固定地标与双方同框，再换观察角度','前后位置由连续画面解释，不靠猜测。'),
 'overlap':('穿模或粘连','camera','轮廓重叠，也可能是单帧模糊','保留位置和结局，调整观察距离，让两个轮廓之间留白','逐帧看遮挡前中后，身份、衣色与轮廓不互换。'),
 'stiff':('人物僵硬','response','只有摄影机在动，人物表情和衣摆没有变化','用一个明确视线或衣料回应替代静止等待','固定背景作参照，人物本身发生了可见变化吗？'),
 'crowd':('多人看不清主次','camera','同一拍有多个视觉中心','只改镜头跟随对象，其余人保持原位置','一眼能认出这一拍的主角和其他人的去向吗？'),
 'effect':('特效遮挡','impact','高亮先于表演，或遮住结果','只改环境反馈，避开轮廓，不新增特效','不靠强光是否仍能读出结果？')}


def need(ok, message):
    if not ok: raise ValueError(message)


def text(s):
    return isinstance(s,str) and bool(s.strip()) and s.strip()==s and '\n' not in s and '\r' not in s


def stamp(b):return f"{b['start']}–{b['end']}秒"


def validate_shot(s):
    beats=s['nine']['beats']
    if not any('direction' in b for b in beats):return
    count=0
    for i,b in enumerate(beats,1):
        d=b.get('direction');key=f"{s['id']} 第{i}拍："
        need(isinstance(d,dict) and all(text(d.get(k)) for k in ('impact','pace','subject','trigger','landing','protect','mode','accent')),key+'专项卡不完整')
        need(d['mode'] in MODES and d['accent'] in ACCENTS,key+'未知运镜或节奏角色')
        count+=int(d['accent']=='peak')
        need(d['impact']!=b['move'] and b['move']!=b['response'],key+'不要用同一句话充当回应')
        lines=[x for x in s['prompt'].splitlines() if x.startswith(stamp(b)+'：')]
        need(len(lines)==1 and all(v in lines[0] for v in (b['move'],b['response'],b['result'],b['camera'],d['impact'],d['pace'])),key+'分拍和生成提示词不一致；按镜内时段逐行核对')
    need(count==1,s['id']+' 每个专项镜头要标一个视觉重拍，可为反应或刻意留白')


def peak_evidence(s,review):
    for b in s['nine']['beats']:
        if b.get('direction',{}).get('accent')!='peak':continue
        for k in ('physics','readability','tempo','camera'):
            row=review['checks'][k]
            if row['result']=='passed':
                need(any(b['start']<=e['time_seconds']<b['end'] for e in row['evidence']), k+' 缺少当前重拍区间的看片证据；若成片偏移先复核原片节拍')


def safe(v):
    t=str(v)
    return "'"+t if t.lstrip().startswith(('=','+','-','@')) else t


def export(plan,dest,ids):
    lines=['# 动作导演表','', '时间按镜内计算。重拍表示观众最该看清的瞬间，不是新收费任务。下列为设计意图，不是成片诊断。','']
    csvrows=[['镜号','版','镜内秒','作用','动作','回应','可见结果','打击感或反馈','节奏','机位','主体','跟随触发','路径','落幅','避挡重点','复看问题']]
    for s in plan['shots']:
        if s['id'] not in ids:continue
        beats=s['nine']['beats'];lengths=[round(b['end']-b['start'],3) for b in beats]
        lines+= [f"## {s['id']} · 第{s['revision']}版｜{s['duration']} 秒",'','拍长（秒）：'+' → '.join(map(str,lengths)),'']
        if len(lengths)>=3 and len(set(lengths))==1:lines+=['复核：拍长完全相同。若不是刻意齐拍，比较是否每次都重复停住。','']
        for i,b in enumerate(beats):
            d=b.get('direction',{});label,probe=MODES.get(d.get('mode'),('按原机位','回看能否分清主体与方向？'))
            role=ACCENTS.get(d.get('accent'),'原计划');pace=d.get('pace','未细分，按原节拍');impact=d.get('impact',s['nine']['physics'])
            trigger=d.get('trigger',b['move']);end=d.get('landing',b['result']);subject=d.get('subject','按原计划');protect=d.get('protect','重点轮廓')
            csvrows.append([s['id'],s['revision'],stamp(b),role,b['move'],b['response'],b['result'],impact,pace,label,subject,trigger,b['camera'],end,protect,probe])
            flags=[]
            if lengths[i]>4:flags.append('长拍需确认是否有意留白或持续变化')
            if lengths[i]<.45:flags.append('短拍需回看是否读得清')
            if i and b['result']==beats[i-1]['result']:flags.append('连续两拍结果相同，检查是否原地复位')
            if i and b['camera']!=beats[i-1]['camera'] and lengths[i]<.8:flags.append('短时间换机位，留意方向')
            lines+=[f'### 第{i+1}拍 · {stamp(b)} · {role}',f"- 因果：{b['move']} → {b['response']} → {b['result']}",f'- 反馈：{impact}。节奏：{pace}。',f"- {label}：主体为{subject}；{trigger} → {b['camera']} → {end}。保留：{protect}。",f'- 复看：{probe}']+['- 提醒：'+x for x in flags]+['']
    with (Path(dest)/'direction.csv').open('x',encoding='utf-8-sig',newline='') as f:csv.writer(f).writerows([[safe(v) for v in row] for row in csvrows])
    with (Path(dest)/'direction.md').open('x',encoding='utf-8') as f:f.write('\n'.join(lines))


def replace_one(s, beat, issue, replacement):
    nine=copy.deepcopy(s['nine']);beats=nine['beats']
    need(type(beat)==int and 1<=beat<=len(beats),'拍号超出范围')
    need(issue in ISSUES or issue=='shift','未知问题类型')
    i=beat-1;b=beats[i];prompt=s['prompt'];d=b.get('direction',{})
    if issue=='shift':
        need(beat<len(beats) and type(replacement) in (int,float) and math.isfinite(replacement),'移动切分点须给出下一拍及有效镜内秒数')
        nxt=beats[i+1];need(b['start']<replacement<nxt['end'] and replacement!=b['end'],'新分拍点越界或未变化')
        tags=[stamp(b),stamp(nxt)]
        b['end']=nxt['start']=replacement
        for old,new in zip(tags,[stamp(b),stamp(nxt)]):
            need(prompt.count('\n'+old+'：')==1 or (prompt.startswith(old+'：') and prompt.count(old+'：')==1),'原始时间标签不唯一，请先人工核对')
            prompt='\n'.join(new+x[len(old):] if x.startswith(old+'：') else x for x in prompt.split('\n'))
    else:
        key=ISSUES[issue][1];owner=d if key in ('pace','impact') else b
        need(text(replacement) and len(replacement)<=280 and '@' not in replacement and not re.search(r'\d+\s*[–-]\s*\d+\s*秒',replacement),'只填本拍一处简短变化，不改图像引用或时间标签')
        if key not in owner:
            # Legacy plans: append the new cue only to one uniquely identifiable beat.
            key='response' if key=='impact' else 'move';owner=b;replacement=owner[key]+'，'+replacement
        old=owner[key];need(text(old) and old!=replacement,'替换内容无变化')
        lines=prompt.split('\n');hits=[n for n,x in enumerate(lines) if x.startswith(stamp(b)+'：') and x.count(old)==1]
        need(len(hits)==1 and all(old not in line for line in s.get('dialogue',[])), '无法唯一定位原拍或会影响已锁台词，保留原稿并人工核对')
        n=hits[0];lines[n]=lines[n].replace(old,replacement,1);prompt='\n'.join(lines)
        owner[key]=replacement
        summary='camera' if key=='camera' else 'action' if key in ('response','move') else None
        if summary and old in nine[summary]:
            need(nine[summary].count(old)==1,'总述重复该句，请先人工核对')
            nine[summary]=nine[summary].replace(old,replacement,1)
    result={'nine':nine,'prompt':prompt}
    validate_shot(dict(s,**result))
    return result
