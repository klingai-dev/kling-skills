"""Offline creative brief → one image request. Never authenticates or uploads."""
from pathlib import Path
import json
import re
import unicodedata
from decimal import Decimal

import photos
import visual
import safe_log

ROOT = Path(__file__).resolve().parents[1]
STYLES = json.loads((ROOT / 'references/styles.json').read_text(encoding='utf-8'))
MODES = {'text': (0, '纯文生图'), 'solo': (1, '单人转绘'),
         'group': (1, '双人合照转绘'), 'pair': (2, '两张独照同框')}
RATIOS = ('1:1', '3:4', '4:3', '2:3', '3:2', '9:16', '16:9', '21:9', 'auto')
# Public international list units are a non-binding illustration, never an account quote.
LIST_UNITS = {'2k': 16, '4k': 24, '8k': 40}
FIELDS = visual.FIELDS | {'style','mode','images','people','source_positions','positions','scene','pose',
          'finish','aspect_ratio','resolution','keep','avoid','layout'}


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("请删除方案中重复的字段。")
        result[key] = value
    return result


def read_brief(filename):
    p = Path(filename).expanduser().resolve()
    if not p.is_file() or p.stat().st_size > 512 * 1024:
        raise ValueError("请提供有效的小型 JSON 方案文件。")
    try:
        data = json.loads(p.read_text(encoding='utf-8-sig'), object_pairs_hook=unique)
    except (UnicodeError, json.JSONDecodeError):
        raise ValueError("请检查 JSON 语法与 UTF-8 编码。") from None
    if not isinstance(data, dict) or set(data) - FIELDS:
        raise ValueError("请核对方案字段，支持 " + '、'.join(sorted(FIELDS)))
    return data, p.parent


def clean(value, field):
    if not isinstance(value, str) or not value.strip() or '\x00' in value:
        raise ValueError("请在 "+field+" 中填写非空文本。")
    value = value.strip()
    if re.search(r'[@＠]\s*ref\d', value, re.I):
        raise ValueError("请用人物 A、B 表达归属，参考编号由脚本生成。")
    safe_log.check_content(value)
    return value


def strings(data, key, default=None):
    value = data.get(key, default if default is not None else [])
    if not isinstance(value, list):
        raise ValueError("请用数组填写 "+key+"。")
    return [clean(v, key) for v in value]


def normalized(name):
    text = unicodedata.normalize("NFKC", clean(name, "style")).casefold()
    text = re.sub(r"[《》「」〈〉\s_・·\-‐‑–—―]+", "", text)
    return re.sub(r"(?:的)?(?:画风|畫風|风格|風格|风|風)$", "", text)


def style_id(name):
    key = normalized(name)
    if key in ('custom','自定义','自訂'):
        return 'custom'
    for code, style in STYLES.items():
        if key in {normalized(item) for item in (code, style["title"], *style["aliases"])}:
            return code
    raise ValueError("请选择一种画风，可选 " + "、".join(STYLES) + " 或 custom。")


def style_subset(names=None, frame=False, preferred=None):
    """Expand a single CLAMP group or pick its labeled example for a cross-author comparison."""
    if names is None:
        return list(STYLES)
    if not names:
        raise ValueError("请选择至少一种画风。")
    group = [k for k, v in STYLES.items() if v["artist"] == "CLAMP"]
    requested = []
    for name in names:
        if normalized(name) == "clamp":
            requested.append("clamp")
        elif frame and name == "keep":
            requested.append("keep")
        else:
            requested.append(style_id(name))
    mixed = any(k not in group + ["clamp", "keep"] for k in requested)
    reps = group
    if "clamp" in requested and mixed:
        # Honor an explicit title first. Otherwise reuse the current brief when possible.
        chosen = [k for k in requested if k in group]
        if not chosen and preferred and preferred != "keep" and normalized(preferred) != "clamp":
            current = style_id(preferred)
            if current in group:
                chosen = [current]
        reps = chosen or ["sakura"]
    codes = []
    for key in requested:
        for k in (reps if key == "clamp" else [key]):
            if k not in codes:
                codes.append(k)
    return codes


def choice(data, field, allowed, default=None):
    value = data.get(field, default)
    if not isinstance(value, str) or value not in allowed:
        raise ValueError("请检查 "+field+"，可选 "+'、'.join(allowed)+"。")
    return value


def locations(data, key):
    loc = strings(data, key, ["画面左侧", "画面右侧"])
    if len(loc) != 2 or loc[0] == loc[1]:
        raise ValueError("请为 A、B 指定两个不同的位置。")
    return loc


def prepare(data, base):
    mode = choice(data, 'mode', MODES)
    count, label = MODES[mode]
    data = data.copy()
    for field in {"images"} | visual.ARRAYS:
        if field in data:
            data[field]=strings(data,field)
    for field in ("style_notes","library_dir"):
        if field in data:
            data[field]=clean(data[field],field)
    images = visual.inputs(data)
    if len(images) != count:
        raise ValueError(f"请检查素材，{label}需要 {count} 张照片。合照用 group，两张独照用 pair。")
    if 'source_positions' in data and mode != 'group':
        raise ValueError("仅双人合照使用 source_positions。")
    people = strings(data, 'people')
    subjects = {'solo':1, 'group':2, 'pair':2}.get(mode, len(people))
    if len(people) > 2 or ('people' in data and len(people) != subjects):
        raise ValueError("请按人物数量填写 people，双人按 A、B 顺序分别说明。")
    if len(people) == 2 and people[0] == people[1]:
        raise ValueError("请分别描述两人的辨识特征，双胞胎也可用衣着或动作区分。")
    scene = clean(data['scene'], 'scene') if 'scene' in data else ''
    empty = mode=='text' and 'people' in data and not people
    if mode == 'text' and not (scene or people):
        raise ValueError("请提供原创角色或场景描述，文生图无需照片。")
    pose = choice(data, 'pose', ('keep','stage'), 'keep' if mode in ('solo','group') else 'stage')
    if pose == 'keep' and mode not in ('solo','group'):
        raise ValueError("仅单人照和双人合照可保留原姿势。")
    if 'positions' in data and (subjects != 2 or pose == 'keep'):
        raise ValueError("仅重新构图的双人画面可指定 positions。")
    finish = choice(data, 'finish', ('color','ink'), 'color')
    ratio = choice(data, 'aspect_ratio', RATIOS, '4:3' if subjects == 2 else '3:4')
    resolution = choice(data, 'resolution', LIST_UNITS, '2k')
    layout = choice(data, 'layout', ('single','page'), 'single')
    keep, avoid = (clean(data[k], k) if k in data else '' for k in ('keep','avoid'))
    if layout == 'page' and pose == 'keep':
        raise ValueError("请明确选择重新构图 pose=stage 后再制作分格页。")
    contents, assets = [], []
    for i, raw in enumerate(images,1):
        file = visual.local(base,raw)
        payload = photos.image_value(str(file))
        if i == 2 and payload == contents[0]['url']:
            raise ValueError("请提供两张不同的独照，若两人已同框请改用 group。")
        role = {'solo': '人物 A', 'group': '人物 A、B 同框', 'pair': '人物 ' + 'AB'[i-1]}[mode]
        contents.append({'type':'refer_image','id':f'ref{i}','url':payload})
        assets.append({'type':'refer_image','id':f'ref{i}','source':file.name,'role':role,'purpose':'subject'})
    subject = []
    if mode == 'text':
        subject.append("纯环境或物件插画，画中不出现人物。" if empty else "根据以下设定创作全新的漫画画面。")
    elif mode == 'solo':
        subject.append("以 @ref1 中的主体为唯一人物 A。")
    elif mode == 'group':
        a,b = locations(data,'source_positions')
        subject.append(f"从同一张合照 @ref1 辨认两人，原图{a}是人物 A，原图{b}是人物 B。")
    else:
        subject.append("人物 A 仅取自第一张独照 @ref1 ，人物 B 仅取自第二张独照 @ref2 。统一景别、地平线、光向和空间透视，两人共处同一场景，禁止左右拼贴。")
    if people:
        subject.extend(f"人物 {k}，{v.rstrip('。')}。" for k,v in zip('AB',people))
    if count:
        subject.append("把照片完整转绘为手绘漫画。保留每个人原本的年龄感、肤色明度、脸型、眉眼间距、发型轮廓和独有辨识点。身份特征优先于画风夸张。")
        if pose == 'keep':
            subject.append("沿用原图视角、姿态、人物相对位置、表情及衣着。转化笔触、明暗、材质和环境表现。")
        else:
            subject.append("重新安排构图与动作，未指定改变的服装和配饰仍归原主。")
    if subjects == 2:
        if pose == 'stage':
            a,b = locations(data,'positions')
            subject.append(f"成画中 A 在{a}，B 在{b}。")
        subject.append("仅这两个角色，按各自特征独立描绘面部，动作归属清楚。不要互换发型、衣饰或五官，不合脸、不复制、不添加旁人。")
    elif subjects == 1:
        subject.append("只有一位主角，避免分身或背景路人。")
    if scene:
        subject.append("画面情境与动作按以下设定处理。"+scene.rstrip('。')+"。")
    elif mode == 'pair':
        subject.append("两人并肩站在同一屋檐下，一人望向檐外，另一人循着对方的视线看去，留出自然距离。")
    if keep:
        subject.append("务必保留"+keep.rstrip('。')+"。")
    owner, style_count, notes = visual.append_styles(data,base,contents,assets)
    return dict(mode=mode, count=len(assets), subject_count=count, style_count=style_count,
                owner=owner, style_lines=notes, subjects=subjects, empty=empty, lines=subject, contents=contents, assets=assets,
                finish=finish, layout=layout, avoid=avoid, ratio=ratio, resolution=resolution)


def compose(plan, code):
    visual.validate(code,plan["owner"],plan["style_count"])
    custom=code=="custom"
    s = dict(artist="",title="自定义画风",label="按指定画风样本创作",check="核对人物归属、媒介、线条与色块，避免照搬样本内容。") if custom else STYLES[code]
    ink, page = plan['finish']=='ink', plan['layout']=='page'
    medium = "纯黑白墨稿，无彩色" if ink else "彩色手绘漫画"
    target = "一页无字漫画，按从上到下的顺序分格，跨格保持主体特征一致" if page else "单幅无字插画，整个画面为一个连续空间"
    if custom:
        finish = "纯黑白，保留样本的明暗层次" if ink else "全彩，保持样本的媒介和质感"
        lines=[f"{finish}，{target}。"]
        for line in plan["lines"]:
            lines.append(line.replace("手绘漫画","指定画风的作品").replace("漫画画面","画面"))
    else:
        lines = [f"{medium}，{target}。以 {s['artist']}《{s['title']}》的线条与构图为画风参考，角色和剧情服从本次设定。"]
        lines += plan['lines']
        paint = s[plan['finish']]
        if plan['empty']:
            paint = s.get('empty_' + plan['finish'], paint)
        lines += ["以指定主体和场景为准安排笔触与装饰。",s['empty_line' if plan['empty'] else 'line'],paint]
        if not plan['empty'] and s['artist']!='CLAMP':
            lines.append("只画本次设定，不添加漫画原作人物或标识。")
        if plan['subjects']:
            lines.append(s['two' if plan['subjects']==2 else 'one'])
    lines.extend(plan["style_lines"])
    if plan["style_count"] and plan["subject_count"]:
        lines.append("辨识特征和人物比例以人物图为准，画风样本中的脸只用于研究线条与着色。")
    if plan["style_count"] and ink:
        lines.append("色彩关系转为黑白明暗，不加入彩色。")
    if page:
        panel = "窄格给局部细节，宽格留给空旷远景，交替形成停顿。" if code=='clover' else "保持指定分格顺序，利用远景与特写的变化表现时间。"
        lines.append(panel if plan['empty'] else s.get('page',panel))
    if custom:
        lines.append("无标题、对白框、签名或标志。")
    else:
        lines += [s['empty_avoid' if plan['empty'] else 'avoid'], "无标题、文字、对白框、签名或标志，避免三维渲染和照片皮肤。"]
    if plan['subject_count']:
        lines.append("逐人画全眼鼻与嘴唇，口型与人物图一致，避免省略嘴部。" if plan["style_count"] else "逐人画全眼鼻与嘴唇，口型与参考一致，避免省略嘴部。")
    if plan['avoid']:
        lines.append("另需避免"+plan['avoid'].rstrip('。')+"。")
    prompt='\n'.join(lines)
    en=sum(c.isascii() for c in prompt)
    if en * 21 + (len(prompt)-en) * 50 > 50000 * 21:
        raise ValueError("请精简文字，提示词超过图片接口混合长度限制。")
    safe_log.check_content(prompt)
    settings=dict(result_type='single',n=1,resolution=plan['resolution'],aspect_ratio=plan['ratio'])
    body=dict(contents=[{'type':'prompt','text':prompt}, *plan['contents']],settings=settings)
    meta=dict(style=code,artist=s['artist'],style_name=s['title'],direction=s['label'],mode=plan['mode'],
              finish=plan['finish'],layout=plan['layout'],check='保持无人，检查留白、轮廓和主体细节。' if plan['empty'] else s['check'],
              reference_count=plan['count'],subject_image_count=plan['subject_count'],style_image_count=plan['style_count'],output_count=1)
    return body, meta


def reference_price(plan):
    base = LIST_UNITS[plan['resolution']]
    extra = Decimal("0.8") * plan['count']
    return dict(output_units=base, reference_units=str(extra), total_units=str(base + extra),
                note="仅供对照，按海外公开图片单价估算，不能当作账号报价或提交授权。")
