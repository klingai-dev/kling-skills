"""Evidence-aware notes or a one-variable proposal; no generation, no account."""
import argparse, math, json, sys, copy
from pathlib import Path
import cinema as c
import direction as d

SHIFT=('节拍重分配','boundary','上一拍占时太长或反应被挤掉','只移动两拍的分界，总长不变','比较动作起点、结果停留与下一镜接点。')


def check_source(note,scan,media):
    c.require(bool(scan)==bool(media),'需同时给出采样索引和原媒体')
    if not scan:
        c.require(not any(k in note for k in ('observation','at','reviewer','basis','offset')), '没有原片时只接收用户反馈，不创建看片证据')
        return None,'未提供原片，以下为待验证假设。'
    meta=c.read_json(scan);src=c.local_file(media,'.');sha=c.file_hash(src)
    c.require(meta['media_sha256']==sha,'索引对应不同视频，请重新扫片')
    sec=note.get('at');c.require(type(sec) in (int,float) and math.isfinite(sec) and 0<=meta['start']<=sec<meta['end'] and sec<c.probe(src)['duration'],'时间点不属于该扫描区间或源片')
    c.require(note.get('basis') in ('human','assistant') and d.text(note.get('observation')),'需实际回看和填写画面观察，不能以帧差代替')
    if note['basis']=='human':c.require(d.text(note.get('reviewer')),'人工观察需要署名')
    who='助手看片记录' if note['basis']=='assistant' else '人工观察：'+note['reviewer']
    return sha,f"{who}｜源片 {sec:g} 秒：{note['observation']}。这条观察不是验收通过。"


def make(note,out,plan=None,runtime=None,scan=None,media=None):
    c.require(isinstance(note,dict) and d.text(note.get('complaint')),'需要用户的问题描述')
    issue=note['issue'];c.require(issue in d.ISSUES or issue=='shift','未知问题')
    label,field,why,fix,check=SHIFT if issue=='shift' else d.ISSUES[issue]
    sha,evidence=check_source(note,scan,media)
    dest=Path(out);c.require(not dest.exists() and not dest.is_symlink(),'请使用新目录')
    lines=[f'# {label}｜单项修改建议','',f"**反馈**：{note['complaint']}",'',evidence,'',f'- 可能原因：{why}。',f'- 先试：{fix}。',f'- 验证：{check}','']
    proposal=None
    if plan:
        c.require(runtime and not Path(runtime).is_symlink(),'指定当前项目记录路径，不使用软链接')
        original=c.read_json(plan);c.validate(original);rt=c.runtime_for(original,runtime)
        current=c.effective_plan(original,rt);sid=note['shot'];s=c.selected(current,sid);bnum=note['beat']
        c.require(type(bnum)==int and 1<=bnum<=len(s['nine']['beats']),'拍号超出当前镜头')
        c.require(note.get('revision')==s['revision'],'改稿对应的版本已经过期')
        b=s['nine']['beats'][bnum-1];active=rt['shots'].get(sid,{}).get('attachment') or {}
        if active:c.verify_attached(current,rt,sid,Path(plan).absolute().parent)
        if sha:
            c.require(not active or active['media_sha256']==sha,'源片不是已挂接镜头，请按外片独立分析')
            offset=note.get('offset',0);c.require(type(offset) in (int,float) and 0<=offset<=note['at'] and (not active or offset==0),'镜头源片起点错误')
            c.require(b['start']<=note['at']-offset<b['end'],'源片时间未映射至目标拍，先核实剪辑入点')
        change=d.replace_one(s,bnum,issue,note['replacement'])
        proposal={'kind':'one_beat_revision','shot':sid,'revision':s['revision'],'plan_sha256':c.digest(original),'shot_sha256':c.digest(s),'attached_media_sha256':active.get('media_sha256'),'scan_media_sha256':sha,'beat':bnum,'issue':issue,'replacement':note['replacement'],'changes':change}
        # Exercise the normal version gate on an isolated in-memory copy only.
        c.revise(original,copy.deepcopy(rt),sid,proposal,label)
        old=s['prompt'].splitlines();new=change['prompt'].splitlines()
        lines += [f"## {sid} · 第{s['revision']}版 · 第{bnum}拍（镜内{d.stamp(b)}）",'', '只调整 **'+{'impact':'反馈','pace':'速度变化','response':'角色回应','camera':'摄影机路线','boundary':'相邻两拍的分界'}[field]+'**。角色身份、镜头总长、前后状态、素材与其余镜头不变。','']
        for x,y in zip(old,new):
            if x!=y:lines += ['- 原：'+x,'- 改：'+y,'']
        lines+=['### 可复制的完整提示词','',change['prompt'],'','此稿未采用、未送拍。采用前核对分拍、原始限制和相邻接点。若重新制作，按独立片段而非单个节拍计任务，须重新确认费用。']
    else:
        c.require(not runtime and not any(k in note for k in ('shot','beat','revision','offset')), '未关联项目，不能把外部视频当作项目镜头')
        if 'replacement' in note:
            c.require(d.text(note['replacement']),'外片改写应是可复制的短句')
            lines+=['**建议替换句**：'+note['replacement'],'']
        lines+=['外部片段只做诊断与文字建议，不覆盖原片。先在原素材上检查是否能靠调整剪辑解决。若要重拍，单建镜头计划，不继承外部订单或授权。']
    dest.mkdir(mode=0o700,parents=True)
    (dest/'review.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    if proposal:c.save_new(dest/'proposal.json',proposal)
    return {'status':'proposal' if proposal else 'notes_only','evidence':'observation' if sha else 'hypothesis','visual_qc':'not_run','network_requests':0,'generation_tasks':0}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('note','out','plan','runtime','scan','media'):p.add_argument('--'+k,required=k in ('note','out'))
    a=vars(p.parse_args())
    try:
        a['note']=c.read_json(a['note']);print(json.dumps(make(**a),ensure_ascii=False))
    except (ValueError,TypeError,OSError,KeyError) as e:
        print('暂停：'+str(e),file=sys.stderr);sys.exit(2)
