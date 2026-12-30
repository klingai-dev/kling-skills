"""Offline, unlabeled reference sheet. Pillow is optional for other workflows."""
import argparse,math,sys
from pathlib import Path
import cinema as c
import direction as d

SIZES={'16:9':(1920,1080),'9:16':(1080,1920),'1:1':(1536,1536),'4:3':(1600,1200),'3:4':(1200,1600),'21:9':(2016,864)}

def layout(items,width,height):
    # Evaluate partitions into rows, preserving reading order. Allocate space by importance.
    n=len(items);best=-math.inf
    for mask in range(1<<(n-1)):
        starts=[0]+[i+1 for i in range(n-1) if mask>>i&1]+[n]
        if len(starts)>5:continue
        rows=[items[a:b] for a,b in zip(starts,starts[1:])]
        if max(map(len,rows))>4:continue
        weights=[sum(q for _,q,_ in row) for row in rows]
        y=0;score=0;panels=[]
        for i,row in enumerate(rows):
            y2=round(height*sum(weights[:i+1])/sum(weights));x=0;total=0
            for j,(size,weight,role) in enumerate(row):
                total+=weight
                x2=round(width*total/weights[i])
                scale=min((x2-x-8)/size[0],(y2-y-8)/size[1])
                w,h=[max(1,round(a*scale)) for a in size]
                score+=weight*math.log(w*h*min(1,min(w,h)/180))
                label=('整幅' if n==1 else ('第%d行'%(i+1) if len(rows)>1 else '')+
                       (['整行','左右','左中右'][len(row)-1][j]+'侧' if 2<=len(row)<=3 else ('整行' if len(row)==1 else '从左第%d格'%(j+1))))
                panels.append(dict(position=label.replace('中侧','中间'),role=role,xywh=[(x+x2-w)//2,(y+y2-h)//2,w,h]))
                x=x2
            y=y2
        if score>best:best=score;choice=panels
    return choice

def build(manifest,out):
    try:from PIL import Image,ImageOps
    except ImportError:raise ValueError('制板需要本机已有 Pillow，也可保留独立参考图或手动制板')
    data=c.read_json(manifest);src=data['images'];dest=Path(out)
    c.require(not dest.exists() and not dest.is_symlink(),'使用新目录，禁止覆盖')
    c.require(isinstance(src,list) and 1<=len(src)<=9 and data['ratio'] in SIZES,'核对画幅与图片数量')
    size=SIZES[data['ratio']];items=[];files=[]
    for item in src:
        p=c.local_file(item['path'],Path(manifest).parent);weight=item.get('weight',1)
        c.require(type(weight)==int and 1<=weight<=3 and p.suffix.lower() in ('.jpg','.jpeg','.png'),'本地 PNG/JPEG，权重1–3')
        with Image.open(p,formats=['JPEG','PNG']) as im:
            c.require(im.width*im.height<=50000000 and getattr(im,'n_frames',1)==1,'只收单张静态图，最多5000万像素')
            wh=im.size[::-1] if im.getexif().get(274) in (5,6,7,8) else im.size
            items.append((wh,weight,item['role']));files.append((p,c.file_hash(p)))
    m=dict(size=list(size),panels=layout(items,*size),confirmed=False)
    prefix=d.sheet_prefix(m)
    sheet=Image.new('RGB',size,(115,115,115))
    for (p,sha),panel in zip(files,m['panels']):
        x,y,w,h=panel['xywh']
        c.require(c.file_hash(p)==sha,'素材已变化，重新核对')
        with Image.open(p,formats=['JPEG','PNG']) as raw:
            tile=ImageOps.exif_transpose(raw).convert('RGBA').resize((w,h),Image.Resampling.LANCZOS)
            sheet.paste(tile,(x,y),tile)
    dest.mkdir(parents=True,mode=0o700)
    with (dest/'sheet.png').open('xb') as f:sheet.save(f,'PNG')
    m.update(sha256=c.file_hash(dest/'sheet.png'),ratio=data['ratio'])
    c.save_new(dest/'map.json',m)
    with (dest/'prefix.txt').open('x',encoding='utf8') as f:f.write(prefix+'\n')
    return m

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ('manifest','out'):parser.add_argument('--'+key,required=True)
    try:build(**vars(parser.parse_args()));print('本地制板完成，须目视核对。未上传或生成视频。')
    except (ValueError,KeyError,TypeError,OSError) as e:sys.exit(str(e))
