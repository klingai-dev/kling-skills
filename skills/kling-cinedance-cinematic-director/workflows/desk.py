"""Local review desk. No submission, remote fetch, approval or automatic acceptance."""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from html import escape
import cinema as c

MODES = {'pilot':'先试拍再制作', 'step':'逐镜导演', 'full':'完整制作'}
STATES = {'submitted':'已提交', 'processing':'生成中', 'succeeded':'待下载或核对原片',
          'rejected':'已拒绝', 'rejected_balance':'余额不足', 'rejected_resource':'资源不足', 'failed':'生成失败'}


def bill(state):
    rows = state.get('billing')
    lines = []
    if isinstance(rows, list):
        for item in rows:
            if not isinstance(item, dict) or not re.fullmatch(r'\d+(?:\.\d+)?', str(item.get('amount'))):
                lines.append('账项待核'); continue
            unit = item.get('charge_type')
            if unit == 'unit' and not item.get('currency'):
                tag = {'video':'视频','image':'图片','audio':'音频'}.get(item.get('package_type'),'未分类')
                lines.append(str(item['amount'])+' '+tag+'积分')
            elif unit == 'cash' and item.get('currency') in ('CNY','USD'):
                tag = {'balance':'正式','test_balance':'测试','reward_balance':'奖励'}.get(item.get('cash_type'),'未分类')
                lines.append(tag+'余额 '+str(item['amount'])+(' 人民币元' if item['currency']=='CNY' else ' 美元'))
            else:
                lines.append('账项待核')
    return ' / '.join(lines) or '扣费未知'


def check_state(spec, state, preview=False):
    for k in ('action','model','route','prompt_sha256','settings'):
        c.require(spec[k]==state.get(k),'原任务与镜头不匹配：'+k)
    if not preview: c.require(state.get('external_task_id') and state.get('status'),'缺少原单编号或状态')
    keys = ('id','type','responsibility','sha256','hash_kind')
    def sig(items):
        return [[m.get(k) for k in keys] for m in items]
    c.require(sig(spec['materials'])==sig(state.get('materials',[])),'原素材与镜头不匹配')


def track(plan, rt, base, sid, source):
    curr = c.effective_plan(plan,rt)
    s = c.selected(curr,sid)
    spec = c.spec_for(curr,s,base,True)
    path = c.local_file(Path(source).absolute(),base)
    st = c.read_json(path)
    check_state(spec,st)
    key = str(st['external_task_id'])
    jobs = rt.setdefault('desk',{}).setdefault('jobs',{})
    item = dict(shot=sid, revision=s['revision'], spec=c.digest(spec), state=str(path),
                credential=st.get('credential_sha256'), region=st.get('region'), payload=st.get('payload_sha256'))
    c.require(not jobs.get(key) or jobs[key]==item,'同一原单不可转挂另一个镜头/版本')
    for other, old in jobs.items():
        if other != key:
            c.require(old['state']!=str(path) and (old['shot'],old['revision'])!=(sid,s['revision']), '已有在册任务；查原单或确认返修新版本')
    jobs[key] = item


def snapshot(plan,rt,base):
    cur = c.effective_plan(plan,rt)
    desk = rt.get('desk',{})
    mode = desk.get('mode')
    pilot = desk.get('pilot')
    rows, approved, links = [], set(), {}
    assets = {a['id']:a for a in cur['assets']}
    cursor = 0
    for s in cur['shots']:
        sid,v = s['id'],s['revision']
        ent = rt['shots'].get(sid,{})
        att = ent.get('attachment')
        status,op,media = '未生成','预览制作方案',None
        reasons, charges, ids = [], [], set()
        history = [h['previous'] for h in rt['history'] if h.get('shot')==sid and isinstance(h.get('previous'),dict)]
        for past in [ent]+list(reversed(history)):
            orig = past.get('attachment') or {}
            key = str(orig.get('external_task_id') or '')
            if not key or key in ids: continue
            ids.add(key)
            try:
                path = c.local_file(orig['state'],base)
                c.require(c.file_hash(path)==orig['state_sha256'],'原单变化')
                text = bill(c.read_json(path))
            except (OSError,ValueError,KeyError): text = '原单待核'
            charges.append('V%d · %s'%(past['revision'],text))
        try:
            spec = c.spec_for(cur,s,base)
            for m in spec['materials']:
                if not m['sha256'] or assets[m['asset_id']]['status']!='ready': reasons.append('待确认 '+m['asset_id'])
            for dep in s.get('requires_accepted_shots',[]):
                if dep not in approved: reasons.append('待 '+dep+' 验收')
            if att:
                a = c.verify_attached(cur,rt,sid,base)
                media = Path(a['media']).resolve().as_uri()
                links[sid] = a
                result = (ent.get('qc') or {}).get('result')
                if result=='passed':
                    if ent.get('dependency_review_needed'): reasons.append('复核前置镜头变化：'+ent['dependency_review_needed'])
                    c.require_qc(cur,rt,sid,base)
                    status,op = '已确认','查看历史版本' if history else '查看原片'
                    if not reasons: approved.add(sid)
                elif result=='failed': status,op = '待返修','修改或选用旧版'
                else: status,op = '待审片','看片并记录意见'
            for key,job in desk.get('jobs',{}).items():
                if job['shot']!=sid or key in ids: continue
                st = c.read_json(c.local_file(job['state'],base))
                c.require(str(st['external_task_id'])==key and all(st.get(k)==job[f] for k,f in [('payload_sha256','payload'),('credential_sha256','credential'),('region','region')]),'任务来源已变')
                line='V%d · %s'%(job['revision'],bill(st))
                if job['revision']==v: charges.insert(0,line)
                else: charges.append(line)
                if st['status'] not in ('succeeded','failed','rejected','rejected_balance','rejected_resource') and job['revision']!=v:
                    reasons.append('旧版任务未结，只查原单')
                if job['revision']==v:
                    c.require(not att and job['spec']==c.digest(spec),'原单与当前挂接不符')
                    check_state(spec,st)
                    status = STATES.get(st['status'],'受理未知')
                    op = '核对原单，不重提' if st['status']!='succeeded' else '下载并核对原片'
            if not att and status=='未生成' and reasons: op='查看待办'
            if att and status=='已确认' and reasons:
                status,op='待复核','确认依赖变化'
                approved.discard(sid)
        except (OSError,KeyError,ValueError,TypeError):
            status,op,media = '记录待核','检查素材和原单',None
            approved.discard(sid)
        rows.append(dict(id=sid, title=s.get('intent') or s['nine']['context'], seconds=s['duration'],start=cursor,
                         revision=v,status=status,action=op,notes=reasons,charges=charges,media=media,
                         camera=s['nine']['camera'],acting=s['nine']['action'],history=len(history),
                         score=len(s['generation']['references'])*2+len(s.get('dialogue',[]))))
        cursor+=s['duration']
    junctions=[]
    for l,r in zip(rows,rows[1:]):
        x,y=l['id'],r['id']
        if x not in links or y not in links: continue
        edge=rt['edges'].get(x+'->'+y,{})
        ok=edge.get('result')=='passed' and all(edge.get(k+'_'+f)==links[sid][f] for k,sid in [('from',x),('to',y)] for f in ('revision','media_sha256','spec_sha256'))
        if not ok:
            junctions.append(x+' → '+y)
            r['notes'].append('复看与 '+x+' 的衔接')
    open_rows=[r for r in rows if r['id'] not in approved]
    def ready(r): return r['status']=='未生成' and not r['notes']
    suggestion=max((r for r in open_rows if ready(r)),key=lambda r:r['score'],default=None)
    offering=[]
    if mode=='pilot':
        offering=[r['id'] for r in rows if r['id']==pilot and ready(r)]
        note='试拍已通过，请选逐镜或完整制作' if pilot in approved else '只试拍 '+pilot+'，看完再决定是否继续'
    elif mode=='step':
        offering=[r['id'] for r in open_rows[:1] if ready(r)]
        note='按分镜顺序，一次一镜；看过并确认后再继续'
    elif mode=='full':
        offering=[r['id'] for r in open_rows if ready(r)]
        note='仅准备已就绪镜头；逐项确认费用，依赖验收后再解锁下一批'
    else: note='先选制作模式。只看分镜不需要选择，也不会生成。'
    if not open_rows: note='先复看衔接，再剪辑。' if junctions else '单镜已确认，请执行装配检查并看听整片。'
    direction=cur.get('direction')
    if direction:
        beats={b['shot']:b for b in direction['beats']}
        for r in rows:
            b=beats[r['id']]
            r['target']='观众目标：%s · 强度 %s/10。%s　原定切点：%s'%(b['emotion'],b['intensity'],b['information'],b['cut'])
            if rt['shots'].get(r['id'],{}).get('patch'): r['target']+='（已修订，请对照现版本重看。）'
        if not mode and any(ready(r) and r['id']==direction.get('pilot') for r in rows): suggestion=next(r for r in rows if r['id']==direction['pilot'])
    return dict(project=cur['project_id'], direction=direction,story=cur['facts']['story'],mode=mode,pilot=pilot,rows=rows,seconds=cursor,
                verified=len(approved),junctions=junctions,queue=offering,suggestion=suggestion['id'] if suggestion else None,
                note=note, generation_tasks=0,network_requests=0)


def add_findings(data, plan, rt, base, reports):
    import assist
    for task, report in reports:
        result=assist.load_report(plan,rt,base,Path(task).absolute(),Path(report).absolute())
        row=next(r for r in data['rows'] if r['id']==result['shot_id'])
        c.require(row.get('media') and row['revision']==result['revision'] and 'review' not in row,'辅助审片目标缺失、过期或重复')
        row['review']={k:result[k] for k in ('technical','observations','source')}
    return data


def render(data, demo=False):
    h=escape
    rows=data['rows']
    mode=MODES.get(data['mode'],'未选择制作模式')
    title='最后的春天' if demo else data['project']
    badge='交互演示 · 虚构进度与账项 · 无真实视频' if demo else '本地快照 · 更新进度请在对话中刷新'
    parts=['''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; media-src file:; base-uri 'none'; form-action 'none'"><title>分镜审片台</title>
<style>*{box-sizing:border-box}body{margin:0;background:#121515;color:#edf2ea;font:15px/1.65 system-ui,sans-serif}main{max-width:1130px;margin:auto;padding:36px 4%}header,nav,.row,.meter,.tools{display:flex;align-items:center;gap:12px;flex-wrap:wrap}header{justify-content:space-between;border-bottom:1px solid #38413e;padding-bottom:14px}small,.dim,footer{color:#aab8b2;font-size:13px}strong,.good{color:#b7ed96}h1{font-size:32px;margin:22px 0 0}p{margin:8px 0 14px}h2{font-size:18px;margin-top:25px}button,textarea{font:inherit;border-radius:9px;background:#202725;color:inherit;border:1px solid #405048;padding:8px 14px}button{cursor:pointer;font-size:14px}button:hover,button.on,button:focus-visible{border-color:#b7ed96;color:#b7ed96;background:#29392b}.meter{gap:4px;flex-wrap:nowrap;margin:18px 0}.meter i{height:8px;background:#3a4241;border-radius:5px}.meter .pass{background:#a6da87}.meter .fix{background:#f19973}article{background:#1c2220;border:1px solid #36413c;border-radius:16px;margin:16px 0;padding:18px}section{display:grid;gap:8px;margin:14px 0 22px}details{background:#1a1e1d;border-radius:10px;overflow:hidden}summary{cursor:pointer;padding:14px;list-style:none}summary:hover{background:#242b28}.row{display:grid;grid-template-columns:55px minmax(150px,1fr) 100px 130px 120px 105px}.id{font:600 15px monospace;color:#b6cfc4}.warn{color:#ffaf8a}.meta{font-size:13px;color:#afbbb6;overflow-wrap:anywhere}.box{padding:6px 20px 16px;border-top:1px solid #323a37}video{width:min(100%,600px);margin-top:14px;display:block}textarea{width:100%;margin:10px 0;resize:vertical}footer{border-top:1px solid #38413e;padding:14px 0}#pick{color:#b7ed96}button[data-msg]{font-size:13px}button b{display:block;text-align:left;font-weight:500;font-size:12px;opacity:.75} @media(max-width:850px){.row{grid-template-columns:55px 1fr 85px}.row .meta{font-size:12px}h1{font-size:26px}main{padding:18px 3%}} </style><main>''']
    parts.append('<header><strong>CINEDANCE　/　分镜审片台</strong><small>'+badge+'</small></header><h1>'+h(title)+'</h1><p class="dim">'+h(data['story'])+'</p>')
    if data.get('direction'):
        d=data['direction']
        parts.append('<article><strong>当前拍法 · '+h(d['id']+' '+d['name'])+'</strong><p>'+h(d['thesis'])+'</p><small>片尾目标：'+h(d['ending'])+'</small></article>')
    parts.append('<div class="tools"><strong>已确认 %d / %d 镜</strong>　%d 秒　·　%s</div><div class="meter">'%(data['verified'],len(rows),data['seconds'],h(mode)))
    for r in rows:
        color={'已确认':'pass','待返修':'fix'}.get(r['status'],'')
        parts.append('<i class="%s" style="flex:%d" title="%s"></i>'%(color,r['seconds'],h(r['id'])))
    parts.append('</div><article><nav>')
    for code,desc in [('pilot','先看一镜，再定方向'),('step','每拍一镜，停下审阅'),('full','按依赖准备就绪镜头')]:
        msg='选择'+MODES[code]+'，只预览下一步，暂不生成。'
        parts.append('<button class="%s" data-msg="%s">%s<b>%s</b></button>'%('on' if code==data['mode'] else '',h(msg),MODES[code],desc))
    parts.append('</nav><p>'+h(data['note'])+'</p><small>可准备：'+h('、'.join(data['queue']) or '暂未排入')+'　·　待复看衔接：'+h('、'.join(data['junctions']) or '暂无已知事项')+'</small></article>')
    parts.append('<nav><b>镜头清单</b><button class="on" data-filter="all">全部</button><button data-filter="todo">待处理</button><button data-filter="ok">已确认</button><small>展开查看调度、费用和操作</small></nav><section>')
    for r in rows:
        sid=h(r['id']); status=r['status']; cls='good' if status=='已确认' else ('warn' if status!='未生成' else 'dim')
        costs='；'.join(r['charges']) or '无在册账项'
        parts.append('<details data-state="%s"><summary class="row"><span class="id">%s</span><span>%s</span><span class="meta">%ds · V%d</span><span class="%s">%s</span><span class="meta">%s</span><span class="meta">%s ›</span></summary><div class="box">'%('ok' if status=='已确认' and not r['notes'] else 'todo',sid,h(r['title']),r['seconds'],r['revision'],cls,h(status),h(r['charges'][0] if r['charges'] else '无在册账项'),h(r['action'])))
        if r['media']: parts.append('<video controls preload="none" src="'+h(r['media'])+'"></video>')
        parts.append('<p>时间线　%d–%d 秒　·　%s</p><p>镜头　%s<br>动作　%s</p><p class="meta">视频账项　%s</p>'%(r['start'],r['start']+r['seconds'],h('；'.join(r['notes']) or status),h(r['camera']),h(r['acting']),h(costs)))
        if 'target' in r: parts.append('<p>'+h(r['target'])+'</p>')
        if 'review' in r:
            rev=r['review']; unknown=[]
            parts.append('<b>辅助审片 · 镜内时间，须人工复核</b>')
            for kind,markers in [('技术提示',rev['technical']),('视觉观察',rev['observations'])]:
                for point in markers:
                    if point['status']=='未知':
                        unknown.append(point['category']); continue
                    t=float(point['time_seconds'])
                    parts.append('<p><button data-jump="%.6f">%.3f 秒 ↗</button> %s · %s · %s（%s）<br>%s<br>建议：%s</p>'%(t,t,kind,h(point['category']),h(point['status']),h(point['confidence']),h(point['evidence']),h(point['suggestion'])))
            if unknown: parts.append('<p class="dim">尚不能判断：'+h('、'.join(unknown))+'</p>')
        ops=[('查看方案','查看 '+sid+' 的分镜和运镜方案')]
        if status=='未生成': ops.append(('试拍预览','先预览 '+sid+' 试拍，告诉我还缺什么和预计费用'))
        elif r['media'] or demo:
            ops.extend([('辅助审片','请辅助检查 '+sid+'，标出问题时间与证据，不自动返修'),('指定修改','只调整 '+sid+'：请填写改动。先给方案和费用，不改其他镜头。')])
        else: ops.append(('核对原单','请核对 '+sid+' 的原任务，不要重提'))
        if r['media'] or (demo and status!='未生成'):
            ops.append(('写审片意见','对 '+sid+' V'+str(r['revision'])+' 的意见：请填写看过的时间、画面和声音。先记录意见，不自动重拍。'))
        if r['history']: ops.append(('版本对比','并排对比 '+sid+' 的可用历史版本，不生成'))
        parts.append('<nav>'+''.join('<button data-msg="'+h(msg)+'">'+h(label)+'</button>' for label,msg in ops)+'</nav></div></details>')
    parts.append('''</section><article><nav><strong>给导演的意见</strong><button data-msg="第12秒到第17秒改成人物特写，先列出涉及哪些镜头和费用，不要直接重拍。">按时间返修示例</button></nav><textarea id="draft" rows="2" placeholder="点击上方操作生成指令，或直接写下修改意见。"></textarea><nav><button id="copy">复制到对话</button><small id="pick" role="status">这里只起草意见，不提交、不付费。</small></nav></article><footer>每个版本的已知视频账项单列；无在册账项不等于免费。实际扣费以原账单为准，不含独立图片或配音。仅复核衔接不代表必须重拍。</footer></main>
<script>const $=s=>document.querySelector(s),all=s=>document.querySelectorAll(s);all('[data-jump]').forEach(b=>b.onclick=()=>{const v=b.closest('details').querySelector('video');if(!v)return;const go=()=>{v.pause();v.currentTime=Number(b.dataset.jump);v.focus()};if(v.readyState)go();else{v.addEventListener('loadedmetadata',go,{once:true});v.load()}});all('[data-filter]').forEach(b=>b.onclick=()=>{all('[data-filter]').forEach(a=>a.classList.toggle('on',a===b));all('details').forEach(d=>d.hidden=b.dataset.filter!=='all'&&d.dataset.state!==b.dataset.filter)});all('[data-msg]').forEach(b=>b.onclick=()=>{$('#draft').value=b.dataset.msg;$('#draft').focus();$('#pick').textContent='可修改后复制回对话，尚未执行。'});$('#copy').onclick=async()=>{let d=$('#draft');d.select();if(!d.value)return;try{await navigator.clipboard.writeText(d.value);$('#pick').textContent='已复制，请粘贴到对话中。'}catch(e){$('#pick').textContent='已选中，请按 ⌘C 或 Ctrl+C 复制。'}};</script></html>''')
    return ''.join(parts)


def mode_set(plan,rt,base,mode,pilot=None):
    c.require(mode in MODES,'请选择试拍、逐镜或完整制作')
    if mode=='pilot':
        c.require(pilot,'请先确认代表镜号')
        c.selected(plan,pilot)
    else: c.require(not pilot,'逐镜或完整制作不附带试拍')
    rt.setdefault('desk',{}).update(mode=mode,pilot=pilot)


def preview_order(folder, sid):
    # Always construct the *actual* zero-network preview from the selected local order.
    root=Path(folder)
    c.require(c.ID.fullmatch(sid),'镜号错误')
    order=c.read_json(root/(sid+'.workorder.json'))
    c.require(order['shot_id']==sid and order['ready_for_generation'],'本镜暂未就绪，检查素材、声明或前镜')
    options=order['settings']
    cmd=[sys.executable,'-B',str(Path(__file__).resolve().parent.parent/'scripts'/'studio.py'),order['action'],
         '--dry-run','--prompt-file',str(root/(sid+'.prompt.txt')),'--state',str(root/(sid+'.preview-only.json'))]
    for k in ('duration','resolution','prompt_mode','aspect_ratio'):
        if k in options: cmd+=['--'+k.replace('_','-'),str(options[k])]
    for m in order['materials']:
        if m['type']=='refer_image': cmd+=['--reference',m['source'],'--reference-id',m['id'],'--reference-role',m['responsibility']]
        else: cmd+=['--first' if m['type']=='first_frame' else '--last',m['source']]
    proc=subprocess.run(cmd,text=True,capture_output=True,timeout=90)
    c.require(proc.returncode==0,'预览未就绪：'+proc.stderr[:400])
    result=json.loads(proc.stdout)
    c.require(result['status']=='dry_run' and result['generation_tasks']==result['network_requests']==0,'非离线预览')
    check_state(order,result,preview=True)
    return result


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('command',choices=['board','mode','track','next'])
    p.add_argument('--plan',required=True)
    p.add_argument('--runtime')
    p.add_argument('--mode',choices=list(MODES))
    p.add_argument('--shot'); p.add_argument('--state'); p.add_argument('--out')
    p.add_argument('--assist',nargs=2,action='append',metavar=('TASK','REPORT'),help='给 board 追加本镜已验证的任务和辅助审片报告')
    p.add_argument('--preview',action='store_true', help='仅 next；按实际工单离线预检，绝不提交')
    a=p.parse_args(argv)
    try:
        c.require(not a.assist or (a.command=='board' and a.runtime),'只有已有进度的 board 可导入辅助报告')
        c.require(not a.preview or a.command=='next','只有 next 支持预览')
        plan=c.read_json(a.plan); c.validate(plan)
        base=Path(a.plan).absolute().parent
        if a.command!='board': c.require(a.runtime,'需项目进度文件')
        if a.runtime:
            c.require(Path(a.runtime).resolve()!=Path(a.plan).resolve(),'不能覆盖原计划')
            if a.command!='mode': c.require(Path(a.runtime).is_file(),'找不到指定进度，禁止以空项目代替')
        rt=c.runtime_for(plan,a.runtime)
        if a.command=='mode': mode_set(plan,rt,base,a.mode,a.shot)
        if a.command=='track':
            c.require(a.shot and a.state,'需镜号和真实任务状态文件')
            track(plan,rt,base,a.shot,a.state)
        data=snapshot(plan,rt,base)
        if a.assist: add_findings(data,plan,rt,base,a.assist)
        if a.command in ('track','mode'): c.save_runtime(a.runtime,rt)
        if a.command=='next':
            c.require(a.out and data['queue'],'暂无可准备任务，先核对模式、素材、原单或审片进度')
            ids=data['queue']
            if a.shot:
                c.require(a.shot in ids,'当前模式不可准备此镜')
                ids=[a.shot]
            data['prepared']=c.prepare(plan,rt,base,a.out,ids)
            if a.preview: data['previews']={sid:preview_order(a.out,sid) for sid in ids}
        if a.command=='board' and a.out:
            target=Path(a.out); target.mkdir(parents=True,exist_ok=False)
            (target/'index.html').write_text(render(data),encoding='utf-8')
            c.save_new(target/'board.json',data)
        print(json.dumps(data,ensure_ascii=False,indent=2)); return 0
    except (ValueError, OSError, KeyError, TypeError, AttributeError, subprocess.TimeoutExpired) as exc:
        print(json.dumps(dict(status='blocked',error=str(exc),network_requests=0,generation_tasks=0),ensure_ascii=False),file=sys.stderr); return 2


if __name__=='__main__': sys.exit(main())
