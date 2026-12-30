"""Split an explicitly confirmed, borderless regular sheet. Index order is user-supplied, never inferred."""
import argparse,json,sys
from pathlib import Path
from PIL import Image,ImageOps,ImageDraw,ImageFont
import flow,preflight

def arrange(plan,unit,src,order,dest):
    p=flow.read(plan);flow.check(p);s=next(x for x in p['shots'] if x['id']==unit)
    c,r=s['cols'],s['rows'];n=c*r
    if sorted(order)!=list(range(1,n+1)): raise ValueError('请按时间顺序给出各格在原板的物理位置，1开始、不重复')
    src=Path(src);d=Path(dest)
    if src.is_symlink() or not src.is_file() or src.stat().st_size>30*1024**2: raise ValueError('请提供本地不超过30MB的非链接图片')
    raw=src.read_bytes();preflight.image_bytes(raw)
    import io
    with Image.open(io.BytesIO(raw)) as img: base=ImageOps.exif_transpose(img).convert('RGB')
    w,h=base.size
    if min(w//c,h//r)<100:raise ValueError('单格尺寸过小')
    d.mkdir(parents=True,exist_ok=False);gallery=Image.new('RGB',(900,((n+2)//3)*224),'#101824');draw=ImageDraw.Draw(gallery)
    mapping=[]
    for k,pos in enumerate(order,1):
        y,x=divmod(pos-1,c);rect=(round(x*w/c),round(y*h/r),round((x+1)*w/c),round((y+1)*h/r));im=base.crop(rect)
        fn=f'beat-{k:02d}.png';im.save(d/fn)
        Y,X=divmod(k-1,3);X*=300;Y*=224
        im.thumbnail((288,184));gallery.paste(im,(X+(300-im.width)//2,Y+4+(184-im.height)//2));draw.text((X+12,Y+196),f"T{k:02d}   /   source {pos}   /   end {s['beats'][k-1]['end']}s",fill='#B5ECDB')
        mapping.append(dict(time_index=k,source_cell=pos,rect=rect,file=fn,sha256=preflight.sha(d/fn),beat=s['beats'][k-1]))
    gallery.save(d/'review-only.png');result=dict(source_sha256=preflight.bytes_hash(raw),unit=unit,order=mapping,visual_qc='not_run',generation_tasks=0)
    flow.out(d/'mapping.json',result);return result
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for key in ['plan','id','source','order','out']:p.add_argument('--'+key,required=True)
    a=p.parse_args()
    try:print(json.dumps(arrange(a.plan,a.id,a.source,[int(i) for i in a.order.split(',')],a.out),ensure_ascii=False))
    except (StopIteration,KeyError,ValueError,OSError,TypeError) as e:sys.exit('请核对镜号、源图与读序。'+str(e))
