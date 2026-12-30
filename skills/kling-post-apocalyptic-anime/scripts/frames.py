"""Extract inspection frames locally. No model, no network, no automatic visual QC."""
from pathlib import Path
import json, argparse, sys
import media

def extract(source,folder):
    p=Path(source).absolute();d=Path(folder)
    if p.suffix.lower() not in {'.mp4','.mov','.m4v'}: raise ValueError('仅处理本地 MP4/MOV/M4V。')
    m=media.probe(p);duration=m['duration'];d.mkdir(parents=True,exist_ok=False)
    samples=[]
    for i,frac in enumerate([0,.1,.3,.5,.7,.9,.98]):
        sec=max(0,min(duration*frac,duration-2/max(1,m['fps'])))
        out=d/('f%d.png'%i)
        media.run(['-nostdin','-n','-protocol_whitelist','file,pipe','-ss','%.4f'%sec,'-i',str(p),'-map','0:v:0','-an','-frames:v','1','-vf','scale=640:640:force_original_aspect_ratio=decrease',str(out.absolute())])
        if not out.is_file() or not out.stat().st_size:raise ValueError('抽帧不足，请检查素材。')
        samples.append(dict(file=out.name,requested_seconds=round(sec,4),sha256=media.sha(out)))
    if m['file_sha256']!=media.sha(p):raise ValueError('原片变化，请重新核对。')
    data=dict(source=m,samples=samples,visual_qc='not_run',audio_qc='not_run',generation_tasks=0)
    (d/'frames.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf8');return data
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--input',required=True);p.add_argument('--out',required=True);a=p.parse_args()
    try:print(json.dumps(extract(a.input,a.out),ensure_ascii=False))
    except (ValueError,OSError) as e:sys.exit(str(e))
