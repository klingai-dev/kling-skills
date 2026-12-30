"""Create a new local draft from a timed action plan. Never changes a runtime."""
import argparse,os,sys
from pathlib import Path
import cinema as c
import direction as d
from sheet import SIZES

def compose(plan,shot,style,mode,out,map_file=None,locks=(),reveals=()):
    p=c.read_json(plan);c.validate(p)
    s=c.selected(p,shot);g=s['generation']
    c.require(Path(plan).resolve().parent==Path(out).resolve().parent,'新稿须与原稿同目录以保留相对素材路径')
    c.require('director' not in s and 'sheet' not in s and s['revision']==1,'只处理全新草案，已有工单走返修')
    c.require(g.get('prompt_mode','director')=='director','精确执行原词不可自动增写')
    s['director']=dict(style=style,mode=mode,locks=list(locks),reveals=list(reveals))
    prefix=''
    if map_file:
        c.require(g['action']=='text-video' and not g['references'],'已有参考或指定首尾帧，不能覆盖')
        m=c.read_json(map_file)
        f=c.local_file('sheet.png',Path(map_file).parent)
        c.require(m['sha256']==c.file_hash(f),'板图变化，重新核对')
        c.require(tuple(m['size'])==SIZES[m['ratio']] and g['aspect_ratio'] in (m['ratio'],'adaptive'),'画幅不一致')
        m['confirmed']=False
        prefix=d.sheet_prefix(m)+'\n'
        s['sheet']=m
        asset_id='Sheet'+shot[:59]
        p['assets'].append(dict(id=asset_id,kind='reference_sheet',status='ready',
           identity_lock=[v['position']+' '+v['role'] for v in m['panels']],
           source=dict(kind='local',path=os.path.relpath(f,Path(out).resolve().parent),sha256=m['sha256'])))
        del g['aspect_ratio']
        g.update(action='animate',references=[dict(type='first_frame',id='first',role='首帧',asset_id=asset_id)])
    # Preserve the exact source text including dialogue and all native reference ids.
    s['prompt']=prefix+d.CAMERA[mode]+d.STYLES[style]+'\n'+s['prompt']
    # Keep the key reaction readable at the chosen beat, never in an advance synopsis.
    for b in s['nine']['beats']:
        card=b.get('direction',{})
        if card.get('accent')!='peak':continue
        cue='这一拍看清'+card['subject']+'，画面中保留'+card['protect']+'。'
        s['prompt']='\n'.join(line+cue if line.startswith(d.stamp(b)+'：') else line for line in s['prompt'].split('\n'))
    c.validate(p);c.save_new(out,p)
    return p

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ('plan','shot','out'):parser.add_argument('--'+key,required=True)
    parser.add_argument('--style',choices=d.STYLES,required=True)
    parser.add_argument('--mode',choices=d.CAMERA,required=True)
    parser.add_argument('--map',dest='map_file')
    parser.add_argument('--lock',dest='locks',action='append',default=[])
    parser.add_argument('--reveal',action='append',default=[],metavar='BEAT=DETAIL')
    a=vars(parser.parse_args())
    try:
        a['reveals']=[dict(beat=int(i),detail=word) for i,word in (r.split('=',1) for r in a.pop('reveal'))]
        compose(**a);print('已另存镜头草稿。未调用模型。')
    except (ValueError,TypeError,OSError,KeyError) as e:sys.exit(str(e))
