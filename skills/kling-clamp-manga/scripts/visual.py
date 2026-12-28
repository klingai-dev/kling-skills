"""Resolve explicitly assigned roles offline. Never fetch a gallery URL."""
import base64
from hashlib import sha256
import json
from pathlib import Path
import photos

INDEX = json.loads((Path(__file__).resolve().parents[1]/"references/gallery.json").read_text(encoding="utf-8"))
ITEMS = {r["id"]: (code,r) for code,rows in INDEX.items() for r in rows}
SAMPLE_DIR = Path(__file__).resolve().parents[1]/"assets/samples"
SAMPLES = json.loads((Path(__file__).resolve().parents[1]/"references/samples.json").read_text(encoding="utf-8"))
SAMPLE_IDS = {r["id"]:(code,r) for code,rows in SAMPLES.items() for r in rows}
ARRAYS = {"subject_images", "style_images", "style_ids"}
FIELDS = ARRAYS | {"style_notes", "library_dir"}
MEDIA = {
    "auto":"保持首帧的原始媒介、质感、明暗关系和空间深度，不改变表现方式。",
    "photo":"保持真人实拍质感、肤理、镜头景深与自然光影，避免插画化或磨皮。",
    "2d":"保持原有二维画法、描线粗细、上色边界和阴影层次。",
    "3d":"保持原有三维造型、材质、体积、光照和景深。",
    "watercolor":"保持水彩纸纹、透明叠色与湿画边缘，色块随物体运动，不逐帧抖动。",
    "oil":"保持油彩笔触、厚涂肌理、色块边缘与光影关系。"
}

def local(base, name):
    if "://" in name or "\x00" in name:
        raise ValueError("请使用已授权的本地图片或图库目录。")
    return (base/Path(name).expanduser()).resolve()

def inputs(data, frame=False):
    if frame:
        if set(data) & (ARRAYS | {"library_dir"}):
            raise ValueError("保留原图时仅指定首尾帧。人物图或画风图换风格请用 reference。")
        if "images" in data and "first_frame" in data or "last" in data and "last_frame" in data:
            raise ValueError("首尾帧各填一次，请勿混用新旧字段。")
        return [data["first_frame"]] if "first_frame" in data else data.get("images",[])
    if set(data) & {"first_frame","last_frame","last","medium"}:
        raise ValueError("首尾帧和媒介只用于 frame，不能混入人物或画风参考。")
    if "images" in data and (data.get("style_images") or data.get("style_ids")):
        raise ValueError("混合输入请把人物明确列入 subject_images，画风单列。没有指定人物时移除 images。")
    if "images" in data and "subject_images" in data:
        raise ValueError("人物图请只填 subject_images，移除旧字段 images。")
    return data.get("subject_images",data.get("images",[]))

def gallery(code=None, directory=None):
    groups = {}
    builtin=directory is None
    if builtin:
        directory=SAMPLE_DIR
    for k in INDEX:
        rows=SAMPLES.get(k,[]) if builtin else INDEX[k]
        if code and k!=code:
            continue
        entries=[]
        for row in rows:
            status="未检查本地文件"
            if directory is not None:
                f = directory/row["file"]
                status="文件缺失"
                if f.is_file() and not f.is_symlink():
                    status="可用" if f.stat().st_size<=30*1024**2 and sha256(f.read_bytes()).hexdigest()==row["sha256"] else "校验不符"
            entries.append(dict(id=row["id"],title=row["label"],file=row["file"],status=status))
        groups[k]=entries
    if not groups:
        raise ValueError("请选择八种内置画风之一。")
    return dict(generation_tasks=0,styles=groups,
                sources="references/samples.md" if builtin else "references/gallery.md",
                note="含示例的款式可直接使用编号，空列表表示只提供文字预设。" if builtin else "外部图库仅核对已提供的本地文件。")

def append_styles(data, base, contents, assets):
    """Style files follow subject files. Only refer_image and id go to the API."""
    paths, ids = data.get("style_images",[]), data.get("style_ids",[])
    total=len(paths)+len(ids)
    if total>4:
        raise ValueError("本方案最多配四张画风图，建议先选一张脸部和一张全图。")
    if not ids and "library_dir" in data:
        raise ValueError("仅复用旧版外部图库时才同时指定 library_dir 和 style_ids。")
    builtin="library_dir" not in data
    db=SAMPLE_IDS if builtin else ITEMS
    entries=[(local(base,p),None) for p in paths]
    owner=None
    for key in ids:
        if key not in db:
            raise ValueError("未找到对应样本。内置编号用 gallery 查询，不填 library_dir。旧编号需自备外部图库。")
        code,row=db[key]
        if owner and owner!=code:
            raise ValueError("单次方案请选择同一作品的图库编号。")
        owner=code
        f=(SAMPLE_DIR if builtin else local(base,data["library_dir"]))/row["file"]
        if f.is_symlink() or not f.is_file():
            raise ValueError("未找到选定样本 "+row["file"]+"，请检查安装文件或外部目录。")
        entries.append((f,row))
    notes=[]
    for i,(path,row) in enumerate(entries,1):
        value=photos.image_value(str(path))
        if any(item["url"]==value for item in contents):
            raise ValueError("同一文件重复使用或同时分配给人物和画风。请明确唯一用途。")
        raw=base64.b64decode(value)
        if row and sha256(raw).hexdigest()!=row["sha256"]:
            raise ValueError("选定图库文件内容已变更。请核对原文件或明确按自带画风图重新选择。")
        w,h=photos.frame_dimensions(raw)
        key="ref"+str(len(contents)+1)
        contents.append(dict(type="refer_image",id=key,url=value))
        info=dict(type="refer_image",id=key,source=path.name,role="画风 "+str(i),
                  purpose="style",width=w,height=h)
        if row:
            info["gallery_id"]=row["id"]
            info["origin"]="bundled" if builtin else "local_library"
            if builtin:
                info["role"]="原创画风参考 · "+row["label"]
        else:
            info["origin"]="user"
        assets.append(info)
        scope="四格局部仅供观察五官的用线、眼睑和鼻唇的概括方式，不照搬四格布局" if row and row["id"].endswith("-face") else "只参考笔触、轮廓、色彩关系与明暗组织"
        if row and row.get("guide"):
            scope="只参考"+row["guide"]
        notes.append("@"+key+" 是画风样本，"+scope+"。")
    if entries:
        who="身份与人数只按人物图及本次设定。" if len(contents)>total else "人物和场景只按本次文字设定创作。"
        notes.append(who+"不移植画风图中人物的身份、发型、服装、姿势、场景、画格、文字或标识。")
    if data.get("style_notes"):
        notes.append("画法细节，"+data["style_notes"].rstrip("。")+"。")
    return owner, total, notes

def validate(code, owner, count):
    if owner and code not in (owner, "custom"):
        raise ValueError("图库作品与指定画风不一致，请重新选择对应编号。")
    if code=="custom" and not count:
        raise ValueError("自定义画风需要画风图，请提供 style_images 或选定本地图库编号。")
