"""Build one continuous animation shot from an approved frame, subject references, or text."""
import base64
import json
import math
import re
from pathlib import Path
import art
import visual
import photos
import safe_log
import model_access

RULES = json.loads((art.ROOT / "references/motion.json").read_text(encoding="utf-8"))
MODERN, LEGACY = "kling-4.5-preview", "kling-4.0"
ROUTES = {
    "frame": {MODERN: "/image-to-video/"+MODERN, LEGACY: "/image-to-video/"+LEGACY},
    "reference": {MODERN: "/image-to-video/"+MODERN, LEGACY: "/omni-video/"+LEGACY},
    "text": {model: "/text-to-video/"+model for model in (LEGACY, MODERN)}
}
ACTIONS = {"frame":"animate", "reference":"animate", "text":"text-video"}
FIELDS = visual.FIELDS | {"first_frame","last_frame","medium","source_positions"} | set("mode images last style people positions scene keep avoid duration resolution aspect_ratio model beats camera sound".split())
RATIOS = ("16:9","9:16","1:1","4:3","3:4","21:9")

def clean(value):
    value = art.clean(value, "动画方案")
    if re.search(r"[@＠]\s*[\w-]", value):
        raise ValueError("请用 A 和 B 描述人物，图片编号由脚本填写。")
    return value

def read(filename):
    path = Path(filename).expanduser().resolve()
    if not path.is_file() or path.stat().st_size > 524288:
        raise ValueError("请提供有效的动画 JSON 方案文件。")
    obj = json.loads(path.read_text(encoding='utf-8-sig'), object_pairs_hook=art.unique)
    if not isinstance(obj,dict) or set(obj)-FIELDS:
        raise ValueError("存在未知字段，请对照 references/animation.md。")
    arrays = {"images","people","positions","source_positions","beats"} | visual.ARRAYS
    for field in arrays:
        if field in obj:
            if not isinstance(obj[field],list) or (not obj[field] and field not in visual.ARRAYS):
                raise ValueError(field+" 应为非空数组。")
            obj[field]=[clean(s) for s in obj[field]]
    for key in set(obj)-arrays-{"duration"}:
        obj[key]=clean(obj[key])
    return obj,path.parent

def select(raw, area, identity, action):
    names={"auto":None,"4.5":MODERN,MODERN:MODERN,"4.0":LEGACY,LEGACY:LEGACY}
    if raw not in names:
        raise ValueError("视频模型可选 auto、4.5 或 4.0。")
    requested=names[raw]
    if requested==LEGACY:
        return dict(model=LEGACY,mode="explicit",access_45="not_checked",reason="按用户指定使用可灵 4.0。")
    status,source=model_access.check(identity,area,action)
    if requested==MODERN and status in ("denied","unsupported"):
        raise ValueError("该账号或区域不支持本次 4.5 Preview 操作。未切换模型或区域。")
    model=requested or (MODERN if status=="granted" else LEGACY)
    if requested:
        reason="用户指定 4.5 Preview。" + ("当前权限未经核实，提交可能被拒绝。" if status=="unknown" else "")
    elif status=="granted":
        reason="当前账号有对应操作的有效授权记录，优先预览 4.5 Preview。"
    else:
        reason="未确认本次 4.5 的可用性，当前预览选择 4.0。模型变化需重新确认。"
    return dict(model=model,mode="explicit" if requested else "auto",access_45=status,source=source,reason=reason)

def prepare(args,identity, *, local_brief=None):
    if local_brief is None:
        data,base=read(args.brief)
    else:
        if identity is not None or not getattr(args,"dry_run",False):
            raise ValueError("多风格预览仅可在离线模式使用。")
        data,base=local_brief
    mode=data.get("mode")
    if not isinstance(mode,str) or mode not in ACTIONS or ACTIONS[mode]!=args.action:
        raise ValueError("animate 需要 frame 或 reference 方案，text-video 需要 text 方案。")
    frame=mode=="frame"
    images=visual.inputs(data,frame)
    last=data.get("last_frame",data.get("last"))
    has_style=bool(data.get("style_images") or data.get("style_ids"))
    if mode=="text" and set(data) & (visual.ARRAYS|{"library_dir"}):
        raise ValueError("带图视频请用 animate 的 reference 方案。")
    if frame and data.get("medium","auto") not in visual.MEDIA:
        raise ValueError("请从 auto、photo、2d、3d、watercolor、oil 中指定原图媒介。")
    people=data.get("people",[])
    n=len(people)
    if n not in (1,2) or len(set(people))!=n:
        raise ValueError("请给出一人或两人各自可辨认的外貌，双人按 A、B 排列。")
    if (frame and len(images)!=1) or (mode=="reference" and len(images) not in (1,n) and not (has_style and not images)) or (mode=="text" and images):
        raise ValueError("frame 用一张成稿，reference 需要人物图或画风图，text 不放图片。")
    if frame and "aspect_ratio" in data:
        raise ValueError("画幅由首帧决定，请删除 aspect_ratio 或换用合适的首帧。")
    if not frame and not data.get("scene"):
        raise ValueError("请说明角色所在场景和景别。")
    pos=data.get("positions",["画面左侧","画面右侧"] if n==2 else ["画面主体"])
    if len(set(pos))!=n or len(pos)!=n:
        raise ValueError("人物位置要与人数对应，双人不能填相同位置。")
    style=data.get("style","keep" if frame else "")
    same=style=="source"
    if same and (mode!="reference" or len(images)!=1 or has_style):
        raise ValueError("source 仅用一张人物图保留人物与原画风并重新构图。另给画风图请用 custom。")
    if "source_positions" in data and (mode!="reference" or len(images)!=1 or n!=2):
        raise ValueError("source_positions 只指一张合照上的两位原人物。")
    if style not in ("keep","source"):
        style=art.style_id(style)
    if style=="keep" and not frame:
        raise ValueError("参考图或文字创作须选一种目标画风。")
    if frame and style=="custom":
        raise ValueError("保留原图用 keep，另给画风图请用 reference。")
    choice=select(data.get("model","auto"),args.region,identity,args.action)
    model=choice["model"]
    modern=model==MODERN
    duration=data.get("duration",5)
    if type(duration)!=int or not 3<=duration<=(45 if modern else 30):
        raise ValueError("本镜时长须为 3 至 %d 的整数秒，未自动截短。"%(45 if modern else 30))
    resolution=data.get("resolution","1080p")
    if resolution not in (("480p","1080p") if modern else ("1080p",)):
        raise ValueError("本包视频支持 1080p。480p 样片需 4.5 Preview，请核对模型。")
    cfg=dict(duration=duration,resolution=resolution)
    if modern:
        cfg["prompt_mode"]="director"
    if not frame:
        ratio=data.get("aspect_ratio","16:9")
        if ratio not in RATIOS:
            raise ValueError("未支持的参考或文字视频画幅，请查看视频方案说明。")
        cfg["aspect_ratio"]=ratio
    contents=[]; assets=[]
    files=list(images)
    if last:
        files.append(last)
    for i,raw in enumerate(files):
        if "://" in raw:
            raise ValueError("请使用获授权的本地图片。")
        path=visual.local(base,raw)
        value=photos.image_value(str(path))
        w,h=photos.frame_dimensions(base64.b64decode(value))
        g=math.gcd(w,h)
        dims=f"{w//g}:{h//g}"
        if frame:
            role,label=("first_frame","start") if not i else ("last_frame","end")
            if i==0:
                ratio=dims
            elif dims!=ratio:
                raise ValueError("首尾帧画幅不同，请先确认两帧的取景，未裁切或提交。")
        else:
            if i and contents[0]['url']==value:
                raise ValueError("两张独照内容相同，请核对 A、B。")
            role,label="refer_image",f"ref{i+1}"
        contents.append(dict(type=role,id=label,url=value))
        assets.append(dict(type=role,id=label,source=path.name,width=w,height=h,purpose=role if frame else 'subject',
                          role=("起始画面" if not i else "结束画面") if frame else ("人物 "+"AB"[i] if len(images)==2 else ("人物 A、B 同框" if n==2 else "人物 A"))))
    custom=style=="custom"
    owner,style_count,notes=visual.append_styles(data,base,contents,assets) if not frame else (None,0,[])
    visual.validate(style,owner,style_count)
    if same:
        assets[0].update(purpose="subject_and_style",role="人物与原画风（同一张图）")
    rules=RULES["keep" if custom or same else style]
    title="沿用人物图的画风" if same else "沿用原图" if style=="keep" else "自定义画风" if custom else art.STYLES[style]["title"]
    artist="" if style=="keep" or custom or same else art.STYLES[style]["artist"]
    kind="人物视频" if frame or custom or same else "二维手绘角色动画"
    lines=[f"一段 {duration} 秒的{kind}，连续单镜头。"]
    if frame:
        lines.append("从给定首帧原构图自然起动。保留原图画风、明度、服装纹样、镜头距离与人物身份。")
        lines.append(visual.MEDIA[data.get("medium","auto")])
        if data.get("style_notes"):
            lines.append("原图特征，"+data["style_notes"].rstrip("。")+"。")
        if style!="keep":
            lines.append(f"借用《{title}》的动作节奏，原画设定优先。")
    else:
        if same:
            lines.append("以 @ref1 同时保留人物外貌和原图的媒介、材质、用色及光影方式。按指定新场景重新构图，起始姿势无需复制。")
        elif custom:
            lines.append("从第一帧开始保持画风样本的媒介、质感与表现手法，运动中持续一致。")
        else:
            lines.append(f"以 {artist}《{title}》的绘画语言表现本次人物，从第一帧开始就是完整的二维动画场景。"+rules["look"])
        if mode=="reference":
            if len(images)==2:
                lines.append("@ref1 仅作 A 的外观参考，@ref2 仅作 B 的外观参考。二人置于同一空间。")
            elif images and not same:
                lines.append("@ref1 仅作"+("两人各自的外貌" if n==2 else "人物外貌")+"参考。")
            if n==2 and len(images)==1:
                a,b=art.locations(data,"source_positions")
                lines.append(f"原图{a}是 A，原图{b}是 B。人物对应关系不随镜头站位改变。")
            lines.append("不展示参考图、拼贴或分屏，避免变身过渡。")
        lines.extend(notes)
    if "scene" in data:
        lines.append(data["scene"].rstrip('。')+'。')
    for code,place,person in zip("AB",pos,people):
        lines.append(f"{code} 在{place}，{person.rstrip('。')}。")
    if n==2:
        lines.append("全程只有这两人。发型、眼睛和配饰各归原主，维持前后遮挡与接触关系，动作各有起止，避免同步复制表情。")
    else:
        lines.append(("只出现这一人" if frame or custom or same else "只画这一人")+"，五官、发型和衣饰在所有帧保持一致。")
    if not frame and rules.get("rhythm"):
        lines.append("只表现给定的人物与情节。保留原有发型、衣着和配饰，不加入原作角色、标志或变身道具。")
    if rules.get("rhythm") and "beats" not in data:
        lines.append(rules["rhythm"])
    beats=data.get("beats",rules["duo" if n==2 else "solo"])
    if len(beats)!=3:
        raise ValueError("beats 请依次写起始、动作、收势三段。")
    if duration>10 and "beats" not in data:
        raise ValueError("长镜头请按时长写清三段动作，避免简单动作被拉长。")
    a,b=round(duration*.24),round(duration*.76)
    for start,end,beat in zip([0,a,b],[a,b,duration],beats):
        lines.append(f"{start}–{end} 秒，{beat.rstrip('。')}。")
    if last:
        lines.append("动作在结束前缓入指定尾帧，按尾帧的人物位置与表情收住。")
    lines.append("镜头："+data.get("camera","固定机位，保持原景别，人物动作和环境变化带动节奏").rstrip("。")+"。")
    lines.append("声音意图："+data.get("sound","只留符合场景的轻微环境声，无对白、无配乐").rstrip("。")+"。")
    if "keep" in data:lines.append("持续保持"+data["keep"].rstrip("。")+"。")
    lines.append("眼鼻嘴清晰完整。人物骨骼自然运动，发梢和衣料有惯性，阴影和遮挡跟随形体。避免整张平移、人物橡皮变形、面部跳变、闪烁和新增字幕。")
    if "avoid" in data:lines.append("另需避免"+data["avoid"].rstrip("。")+"。")
    prompt="\n".join(lines)
    safe_log.check_content(prompt)
    ascii_count=sum(c.isascii() for c in prompt)
    if ascii_count*22+(len(prompt)-ascii_count)*52>52000*22:
        raise ValueError("请精简动画方案。")
    body=({"prompt":prompt} if mode=="text" else {"contents":[dict(type="prompt",text=prompt)]+contents})
    body["settings"]=cfg
    check=rules["check"]
    if "beats" in data:
        check="逐段核对“"+" → ".join(b.rstrip("。") for b in beats)+"”。核查起止和动作归属，保持人物外貌、衣饰与媒介连续。"
    if frame:
        check+="对照原图核对开头的构图与质感。" if not last else "分别对照首尾两张图检查开场和落点。"
    if style_count:
        check+="画风图中的人物、服装、拼格和文字不得混入镜头。"
    meta=dict(mode=mode,model_selection=choice,style=style,style_name=title,check=check,
              aspect_ratio=ratio,duration_seconds=duration,reference_count=len(assets),output_count=1,
              stage="draft" if resolution=="480p" else "direct_final",
              billing_type=f"视频单次生成，{len(assets)} 张输入图，{duration} 秒，{resolution}。不创建生图任务。",
              product="Kling 4.5 Preview" if modern else "Kling 4.0 Video")
    meta.update(subject_image_count=0 if frame else len(images),style_image_count=style_count,
                frame_count=len(files) if frame else 0)
    if artist:
        meta["artist"]=artist
    if frame:
        meta["medium"]=data.get("medium","auto")
        meta["aspect_origin"]="首帧"
        if style!="keep" and "beats" in data:
            meta["direction"]="采用自定义动作，首帧的视觉风格优先。"
    if mode=="reference" and modern:meta["opening_check"]="检查开头是否短暂出现参考图拼格，保留原片。"
    if resolution=="480p":meta["draft_note"]="本次仅出样片，不自动转正或加收正片费用。"
    return body,assets,ROUTES[mode][model],meta
