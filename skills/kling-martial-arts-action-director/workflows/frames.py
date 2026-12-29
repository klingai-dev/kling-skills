"""Sample a local clip for human inspection, never infer visual success."""
import argparse,json,math,sys
from pathlib import Path
import cinema as c


def sample(media,out,start=0.0,step=0.25,count=12):
    src=c.local_file(media,'.');dest=Path(out)
    c.require(not dest.exists() and not dest.is_symlink(), '抽帧输出目录必须全新')
    c.require(math.isfinite(start) and start>=0 and math.isfinite(step) and 0.01<=step<=60 and 1<=count<=36,'起点、间隔或数量不合法')
    info=c.probe(src)
    c.require(start<info['duration'],'起点超出片长')
    dest.mkdir(parents=True,mode=0o700)
    frames=[]
    for i in range(count):
        sec=start+step*i
        if sec>=info['duration']:break
        f=dest/('%03d.png'%(i+1))
        c.ffmpeg(['-protocol_whitelist','file,pipe','-ss','%.6f'%sec,'-i',str(src),'-map','0:v:0','-frames:v','1','-an','-vf','scale=480:270:force_original_aspect_ratio=decrease,pad=480:270:(ow-iw)/2:(oh-ih)/2,setsar=1','-n',str(f)])
        if not f.exists():break
        frames.append({'sample':i+1,'target_seconds':round(sec,6),'image':f.name})
    c.require(frames,'未抽到画面，不作判断')
    cols=min(4,len(frames)); rows=math.ceil(len(frames)/cols)
    grid=dest/'grid.png'
    c.ffmpeg(['-protocol_whitelist','file,pipe','-start_number','1','-i',str(dest/'%03d.png'),'-vf','tile=%dx%d:nb_frames=%d'%(cols,rows,len(frames)),'-frames:v','1','-n',str(grid)])
    c.require(grid.is_file() and grid.stat().st_size and info['file_sha256']==c.file_hash(src),'拼图缺失或源片变化')
    d={'media_sha256':info['file_sha256'],'grid':grid.name,'columns':cols,'frames':frames,'visual_qc':'not_run','network_requests':0,'generation_tasks':0,'note':'由左到右逐行读取，时间是请求采样点，不是精确帧时间；回看原片核对声音与帧间动作。'}
    c.save_new(dest/'index.json',d);return d

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--media',required=True);p.add_argument('--out',required=True)
    p.add_argument('--start',type=float,default=0);p.add_argument('--step',type=float,default=.25);p.add_argument('--count',type=int,default=12)
    try:print(json.dumps(sample(**vars(p.parse_args())),ensure_ascii=False))
    except (ValueError,OSError) as e:sys.exit(str(e))
