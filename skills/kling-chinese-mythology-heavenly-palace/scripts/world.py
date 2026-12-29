"""Local design drafts and handoffs. No account access or generation."""
from pathlib import Path
import argparse
import json
import sys
import workflow as wf
import jobs

# Name, law, geography, scale, culture, motif, exclusion, landmarks, light, depth, moving element.
ATLAS = {
'palace':('九重天宫','天河沿层檐分流，殿阁按分水高度叠建','廊柱压左，侧殿沿云崖逐层退远','一层栏板只及柱脚石座的六分之一','值水者在栏板开槽处放下量水尺','三叉分水纹','不出现完整居中的宫城', ['一道缺口的白玉栏','三层青绿斗拱','朱漆通天柱列'],'晨光从右侧擦过旧金木构','右侧留白云海，露出远处低一层的屋檐','檐口水线分成三股'),
'kunlun':('昆仑仙境','暖泉融出岩台，居所只建在不积冰的等高线','黑石断崖夹住三层冰湖，最上层有缺口','每层泉台都比贴壁石屋高出十倍','泉工用温水槽解冻木闸','凿入玄岩的月牙形导水槽','不建漂浮天宫，不把峰顶铺满金瓦',['有缺口的冰湖','贴壁黑石屋','下游半月泉眼'],'左后冷光切出白冰与玄岩边界','右下峡谷留出一段看不见底的冰蓝','雪线下唯一一股暖雾沿岩壁上行'),
'dragon':('东海龙宫','横向潮流穿过礁脊，门洞顺流而开，聚落躲在背流面','左侧礁环缺一角，三道拱肋跨向右下深沟','贝槽小舟仅及拱脚的一道刻痕','潮工在低处贝槽收取沉下的珠砂','缺口螺旋纹','不照搬陆地飞檐、火焰或天空云海',['缺口礁环','三道向右倾的贝肋拱','拱脚珠砂槽'],'上方青白天光穿水，在暗色贝层上留下窄亮边','右下深沟转入墨青，保留水体纵深','珠砂逆着沉降方向悬成一条弧线'),
'nether':('幽冥地府','此岸保存地名，彼岸只剩倒影；渡口依旧河道迁移','黑石滩三道旧水线，一座偏右的断桥止于水中','窄渡舟长度等于桥墩宽度的一半','渡工在潮线翻面无字陶牌','中断的双线水纹','不套西式地狱、血腥或整片红光',['三道浅灰水线','断桥方墩','岸边陶牌架'],'左岸冷白磷光擦过湿陶，远处近黑','平静河面隔开断桥与彼岸','水中的倒影比桥面多出最后一跨'),
'primal':('上古洪荒','神木的旧根系被抬升，河流改沿根槽分岔','赤土裂谷横穿盘根，根脊起于左下，末端悬空','整片成熟林只相当于根皮上一道裂缝','无人聚落，根槽边的冲积层记录汛期','向外分叉的三叶根脉','不添神殿、牌楼或人物',['悬空断根','三岔红土河床','树皮缝里的整片林冠'],'低位逆光照亮赤土断层与粗砺木质','根间开口露出远处深褐平原','一条河沿旧根爬上坡顶'),
'classic':('山海经幻想','迁徙兽群在盐崖磨角，积年凹槽收集露水，形成孤立草带','两道白盐崖夹住一条弯曲绿带，东侧留窄口','角痕宽过一整棵乔木的树冠','无人聚落，仅以蹄印与倒伏草带暗示栖息者','错开的双弧刻痕','不添加建筑、题字或凭空现身的怪兽',['双弧盐崖','新月形草带','东侧巨大蹄坑'],'清早侧光让盐壳的冷白与草尖暖绿分离','弯道后是空旷的干湖底','悬露只聚在双弧角痕内'),
'civilization':('神话文明','聚落以潮位分配公共空间，落潮为市，涨潮为港','环形玄武岩台地向内倾，堤脚留出浅滩','每层晒台恰可停靠三艘窄舟','织户在堤岸收起晒帆，给潮水留出通道','折线潮位刻尺','不用无功能纹饰或脱离地貌的巨殿',['环形石堤','三级晒台','堤脚系舟槽'],'暖色侧光擦过湿石与粗麻帆','石堤内侧留出深靛色港池','涨潮时整片织市浮离石台')}


def draft(realm,theme,civil=False,film=False):
    if not theme.strip() or (civil and realm=='civilization'):raise ValueError('需主题；文明本身无需叠加。')
    name,law,terrain,scale,culture,motif,avoid,anchors,light,depth,anomaly=ATLAS[realm]
    p=wf.template(); w=p['world']; a=p['space']; b=p['brief']
    w.update(realm=realm,law=law,terrain=terrain,scale=scale,culture=culture,motif=motif,avoid=avoid,overlay='civilization' if civil else '')
    if civil or realm=='civilization':
        if civil:
            w.update(resource='待定：当地资源',public_space='待定：公共用途',trace='待定：使用痕迹')
        else:w.update(resource='粗麻帆布',public_space='随潮浮沉的织市晒台',trace='靠船绳磨出的浅槽')
    b.update(theme=theme,strict_source=False,myth_sources=[dict(entity=name,status='original',original_addition='以该主题为灵感的原创场景草案，不是古籍复原。')])
    a.update(camera_position='站在'+anchors[0]+'边缘，看向'+anchors[1],anchors=list(anchors),light_material=light,negative_space=depth,people_count=0,people_position_action='无人；生活信息通过环境痕迹表现',rhythm=motif,anomaly=anomaly,composition='open')
    if realm=='palace':a.update(composition='giant',pressure_side='左',overflow_edges=['顶','左'],architecture_anchors=list(anchors))
    p['shots']=[]
    beats=[('世界尺度',a['camera_position'],'固定',scale),('构造逻辑','沿'+anchors[1]+'侧缘望向'+anchors[2],'轻微横移',law),('生活或生态证据','贴近'+anchors[2]+'，背景保留'+anchors[0],'固定',culture)]
    for n,(purpose,pos,motion,evidence) in enumerate(beats[:3 if film else 1],1):
        facts=dict(camera_position=pos)
        if n>1:facts.update(composition='open',anomaly='不新增异象，保留同一机制的局部痕迹')
        p['shots'].append(dict(id=f'S{n:02}',version=1,purpose=purpose,evidence=evidence,facts=facts,duration=5,camera_motion=motion,environment_layers=[],references=[],continuity=dict(people_costume='无人',motion_direction='保持原轴线',light=light,medium_direction=depth,landmarks='；'.join(anchors))))
    return p


def sheet(p,recipient=None):
    w=p['world']; a=p['space']; b=p['brief']; realm=ATLAS[w['realm']][0]; pilot=p['pilot_shot']
    if recipient:
        wf.gate(p,'pilot')
        if not wf.approved(p,'pilot'):raise ValueError('用户尚未采用当前主图。')
        # Stills-only projects need no approved storyboard.
    lines=['# '+b['theme'],'', '设计交接 · '+recipient if recipient else '美术草案 · 仅供讨论，不代表已获批准或已生成媒体','',f"{realm} · {'写实' if b['rendering']=='realistic' else '国漫'} · {'清雅' if b['density']=='elegant' else '极繁'}",'']
    for k,label in zip(('law','terrain','scale','culture','motif','avoid','resource','public_space','trace'),('世界法则','空间关系','尺度证据','生活或生态','反复纹样','排除项','资源','公共空间','使用痕迹')):
        if w.get(k):lines.append('- '+label+'：'+w[k])
    lines.extend(['','## 主场景保持项','、'.join(a['anchors']),a['light_material'],a['negative_space'],a['anomaly'],a['people_position_action'],'','## 来源边界'])
    for r in b['myth_sources']:
        lines.append('- '+' · '.join(str(r[k]) for k in ('entity','status','source_title','locator','source_quote','original_addition') if r.get(k)))
    if not recipient:
        lines.extend(['','## 拟定画面（仅设计意图）'])
        for s in p['shots']:
            f={**a,**s['facts']};lines.append(f"- {s['id']} {s.get('purpose','')}｜{s.get('evidence','')}｜{f['camera_position']}｜{s['camera_motion']}，{s['duration']}秒（仅视频计划）")
    else:
        asset=p['assets'][pilot]['keyframe']; info=asset['qc']['report']; receipt=wf.read(asset['state']) if asset.get('state') else {}
        if asset.get('state') and (receipt.get('download',{}).get('sha256')!=asset['sha256'] or receipt.get('status') not in ('succeed','succeeded') or receipt.get('action')!='image'):raise ValueError('原图回执与交付媒体不匹配。')
        lines.extend(['','## 已采用主图（不自动传输）',f"{pilot} · 设计修订 {p['revision']} · {Path(asset['file']).name} · {asset['width']}×{asset['height']}",'SHA256：'+asset['sha256'],'原任务：'+str(receipt.get('task_id') or '外部采用，未关联生成单'),'人工验收：'+str(info['checks']),'空间版次：'+wf.token(p,'space'),'授权范围、审核备注与源文件由项目方另核对后转交。不得从本卡推定可发布或作其他用途。',{'资产工作室':'保持建筑与地貌比例，派生材质、时段和多视角母资产。','仙侠场景视频':'核对是否无人、镜号与前后景；有角色的主图不是干净空景。','电影导演':'沿用已定世界规则，另排剧情、场次和人物调度。','角色选角':'只提供人群尺度、环境与服饰材质依据，身份和候选尚待独立确认。'}[recipient]])
    return '\n'.join(lines)+'\n'


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    commands=parser.add_subparsers(dest='op',required=True)
    for op in ['draft','sheet','handoff']:
        sub=commands.add_parser(op);sub.add_argument('--project',required=True,type=Path)
        if op=='draft':
            sub.add_argument('--realm',required=True,choices=tuple(ATLAS));sub.add_argument('--theme',required=True)
            sub.add_argument('--civil',action='store_true');sub.add_argument('--film',action='store_true')
        else:sub.add_argument('--output',required=True,type=Path)
        if op=='handoff':sub.add_argument('--to',required=True,choices=['资产工作室','仙侠场景视频','电影导演','角色选角'])
    args=parser.parse_args()
    if args.op=='draft':
        out=args.project;out.parent.mkdir(parents=True,exist_ok=True)
        jobs.save(out,draft(args.realm,args.theme,args.civil,args.film),create=True)
    else:
        out=args.output
        if out.suffix.lower()!='.md':raise ValueError('交接文件应为新 Markdown 文档。')
        text=sheet(wf.read(args.project),getattr(args,'to',None));out.parent.mkdir(parents=True,exist_ok=True)
        with out.open('x',encoding='utf-8') as f:f.write(text)
    print(json.dumps({'output':str(out),'operation':args.op,'generation_tasks':0},ensure_ascii=False))


if __name__=='__main__':
    try:main()
    except (ValueError,TypeError,OSError,KeyError) as exc:sys.exit(str(exc))
