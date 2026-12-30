"""Check and fit a storyboard board as a Kling 4.5 first-frame reference sheet. Local only, no network."""
import argparse, io, json, sys
from pathlib import Path
import flow, preflight

def target(ratio):
    a,b=ratio.split(':');return int(a)/int(b)

def report(path,p,s):
    m=preflight.image(path);w,h=m['width'],m['height'];r=target(p['ratio'])
    issues=[]
    if abs(w/h-r)>0.01: issues.append(f'整板比例与成片画幅{p["ratio"]}不一致，用 fit 只在整板外圈补黑边居中')
    if not (300<=w<=4096 and 300<=h<=4096): issues.append('宽高须各在300–4096像素')
    cw,ch=w//s['cols'],h//s['rows']
    if min(cw,ch)<256: issues.append('单格短边不足256像素')
    return dict(file=str(Path(path).resolve()),width=w,height=h,ratio=p['ratio'],cols=s['cols'],rows=s['rows'],
                cell_width=cw,cell_height=ch,passed=not issues,issues=issues,visual_qc='not_run',generation_tasks=0)

def fit(src,ratio,out):
    from PIL import Image, ImageOps
    src=Path(src)
    if src.is_symlink() or not src.is_file() or src.suffix.lower() not in ('.png','.jpg','.jpeg'):
        raise ValueError('请提供本地非链接PNG/JPEG整板。')
    if src.stat().st_size>30*1024**2: raise ValueError('整板须在30MB以内。')
    out=Path(out)
    if out.exists() or out.is_symlink(): raise ValueError('输出不得覆盖已有文件。')
    if out.suffix.lower() not in ('.png','.jpg','.jpeg'): raise ValueError('输出须为PNG或JPEG。')
    r=target(ratio)
    with Image.open(src) as raw:
        img=ImageOps.exif_transpose(raw).convert('RGBA')
    rgb=Image.new('RGB',img.size,'black');rgb.paste(img,mask=img.getchannel('A'))
    w,h=rgb.size
    cw,ch=(w,round(w/r)) if w/h>=r else (round(h*r),h)
    cw+=cw%2;ch+=ch%2
    # Only shrink when the canvas exceeds the reference-sheet limits; never enlarge the source.
    limit_scale=min(1.0,4096/cw,4096/ch,(8388608/(cw*ch))**0.5)
    if limit_scale<1.0:
        cw=max(300,(int(cw*limit_scale)//2)*2);ch=max(300,(int(ch*limit_scale)//2)*2)
        nw,nh=max(1,int(w*limit_scale)),max(1,int(h*limit_scale))
        rgb=rgb.resize((nw,nh),Image.Resampling.LANCZOS);w,h=nw,nh
    if cw<300 or ch<300: raise ValueError('整板过小，补边后宽高仍不足300像素。')
    canvas=Image.new('RGB',(cw,ch),'black');x=(cw-w)//2;y=(ch-h)//2;canvas.paste(rgb,(x,y))
    out.parent.mkdir(parents=True,exist_ok=True)
    if out.suffix.lower()=='.png': canvas.save(out,'PNG')
    else: canvas.save(out,'JPEG',quality=93)
    info=preflight.image(out)
    return dict(action='local_fit',file=str(out.resolve()),source=str(src.resolve()),source_size=[w,h],
                output_size=[info['width'],info['height']],margins=dict(left=x,top=y,right=cw-w-x,bottom=ch-h-y),
                note='仅外圈补黑并居中，不裁剪、不拉伸、不加文字或标记。',visual_qc='not_run',generation_tasks=0)

def main():
    c=argparse.ArgumentParser(description=__doc__);cmd=c.add_subparsers(dest='op',required=True)
    a=cmd.add_parser('check');a.add_argument('--plan',required=True);a.add_argument('--id',required=True);a.add_argument('--board')
    b=cmd.add_parser('fit');b.add_argument('--input',required=True);b.add_argument('--ratio',required=True,choices=['21:9','16:9','4:3','1:1','3:4','9:16']);b.add_argument('--out',required=True)
    x=c.parse_args()
    try:
        if x.op=='fit':print(json.dumps(fit(x.input,x.ratio,x.out),ensure_ascii=False));return
        p=flow.read(x.plan);flow.check(p);s=next(i for i in p['shots'] if i['id']==x.id)
        if flow.route(s)!='first_frame':raise ValueError('只有整板当首帧路线需要按成片画幅核对整板；多图参考路线按参考图处理。')
        path=x.board or s.get('board')
        if not path:raise ValueError('请提供整板路径。')
        print(json.dumps(report(Path(x.plan).parent/path,p,s),ensure_ascii=False))
    except (StopIteration,KeyError,ValueError,OSError,TypeError) as e:sys.exit('请核对整板与计划。'+str(e))

if __name__=='__main__':main()
