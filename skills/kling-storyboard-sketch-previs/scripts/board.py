"""离线九格：校验镜表、编写无字底图提示词、排版独立 SVG 审阅图。仅用 Python 3.9+ 标准库。"""
import argparse
import base64
import json
import math
import re
import struct
import sys
import zlib
from html import escape
from pathlib import Path

NUMBERS = '①②③④⑤⑥⑦⑧⑨'
RATIOS = ('1:1', '16:9', '9:16', '4:3', '3:4', '3:2', '2:3', '21:9')
RED, BLUE = '#d32035', '#075cd7'
CAMERAS = '固定 推进 拉远 上升 下降 左移 右移 左摇 右摇 上摇 下摇 跟拍 环绕 变焦推近 变焦拉远'.split()


def require(ok, why):
    if not ok:
        raise ValueError(why)


def unique(pairs):
    obj = {}
    for key, value in pairs:
        require(key not in obj, 'JSON 重复字段：' + key)
        obj[key] = value
    return obj


def text(value, name, cap):
    require(isinstance(value, str) and value.strip() and value == value.strip()
            and len(value) <= cap and all(c.isprintable() or c == '　' for c in value),
            f'{name} 须为 1–{cap} 字单行文本，不留首尾空白')
    return value


def number(x):
    return type(x) in (int, float) and 0 <= x <= 1_000_000


def vector(cell, color, needed, label):
    if not needed:
        require(color not in cell, label + '固定机位或静止动作不得画相应箭头：' + color)
        return
    v = cell.get(color)
    require(isinstance(v, list) and len(v) == 4 and all(number(x) and 0.04 <= x <= 0.96 for x in v),
            label + color + ' 需填 [起点x,起点y,终点x,终点y]，各值 0.04–0.96')
    dx, dy = v[2] - v[0], v[3] - v[1]
    require(math.hypot(dx, dy) >= 0.10, label + color + ' 箭头太短')
    if color == 'red':
        direction = cell['camera'][0]
        require({'左': dx < 0, '右': dx > 0, '上': dy < 0, '下': dy > 0}.get(direction, True),
                label + '红箭头与运镜方向不符')


def plan(path):
    p = json.loads(Path(path).read_text(encoding='utf-8-sig'), object_pairs_hook=unique)
    require(isinstance(p, dict) and p.get('mode') in ('single', 'multi'), 'mode 只允许 single 或 multi')
    single = p['mode'] == 'single'
    require(p.get('ratio') in RATIOS, 'ratio 请选择 ' + '、'.join(RATIOS))
    fields = {'story', 'style', 'continuity', 'space', 'limit'}
    allowed = fields | {'mode', 'ratio', 'cells', 'refs'}
    if single:
        allowed.add('duration')
        require(number(p.get('duration')) and p['duration'] > 0, '单镜须填写正数 duration（秒）')
    require(set(p) <= allowed, '模式不符或未知字段：' + ', '.join(sorted(set(p) - allowed)))
    for key in sorted(fields):
        text(p.get(key), key, 500)
    refs = p.get('refs', [])
    require(isinstance(refs, list) and len(refs) <= 10, 'refs 须为最多十条用途说明')
    for ref in refs:
        text(ref, '参考用途', 160)
    cells = p.get('cells')
    require(isinstance(cells, list) and len(cells) == 9, 'cells 必须恰好九格')
    previous, shots = -1, set()
    limits = {'size': 5, 'angle': 8, 'view': 300, 'action': 12}
    keys = set(limits) | {'n', 'camera', 'moving', 'red', 'blue', 'dialogue', 'time' if single else 'shot'}
    for i, c in enumerate(cells, 1):
        label = f'第{i}格：'
        require(isinstance(c, dict) and type(c.get('n')) is int and c['n'] == i, label + 'n 必须按 1–9 顺序')
        require(set(c) <= keys, label + '模式不符或未知字段：' + ', '.join(sorted(set(c) - keys)))
        if single:
            t = c.get('time')
            require(number(t) and previous < t <= p['duration'] and len(str(t)) <= 12,
                    label + 'time 必须在时长内严格递增，单位为秒')
            previous = t
        else:
            shot = text(c.get('shot'), label + 'shot', 10)
            require(shot not in shots, label + '重复镜号 ' + shot)
            shots.add(shot)
        for key, cap in limits.items():
            text(c.get(key), label + key, cap)
        if 'dialogue' in c:
            text(c['dialogue'], label + 'dialogue', 22)
        require(c.get('camera') in CAMERAS, label + 'camera 请选择 ' + '、'.join(CAMERAS))
        require(type(c.get('moving')) is bool, label + 'moving 须为 true 或 false')
        require(not (c['moving'] and c['action'] in ('静止', '不动', '站稳不动', '无动作')), label + '静止动作请设 moving=false')
        vector(c, 'red', c['camera'] != '固定', label)
        vector(c, 'blue', c['moving'], label)
    return p


def mode(p):
    return (f"单镜连续 · {p['duration']} 秒 · 九个时刻，不切镜" if p['mode'] == 'single'
            else '多镜分镜 · 九个独立镜头，按叙事顺序切换')


def stamp(c):
    return c['shot'] if 'shot' in c else f"{c['time']}s"


def prompt(p, cell, change):
    if cell:
        layout = (f'只生成一张填满画幅的第{cell}格替换单图，不画拼图或相邻格。'
                  '其余八格的构图、人物状态和本地标注保持原版，不重绘。')
    else:
        layout = ('生成一张严格等分的三行三列九宫格。九格从左至右、从上至下依次铺满，'
                  '每格比例与全幅相同；无边框、分割线、留白、跨格元素或大小格。')
    context = mode(p)
    if cell:
        context = ('来自同一连续镜头，保留前后时刻的空间衔接' if p['mode'] == 'single' else '独立镜头，仅画一个画面')
    lines = [layout, p['ratio'] + '。' + context + '。', '画风：' + p['style'], '剧情：' + p['story'],
             '身份与道具：' + p['continuity'], '空间与轴线：' + p['space'], '边界：' + p['limit']]
    for i, ref in enumerate(p.get('refs', []), 1):
        lines.append(f'@ref{i} {ref}')
    for c in p['cells']:
        n = c['n']
        if cell and abs(n - cell) > 1:
            continue
        tag = ('只作连续性依据，不画' if cell and n != cell else '目标' if cell else '')
        lines.append(f"{tag}第{n}格（{stamp(c)}）｜{c['size']}、{c['angle']}、{c['camera']}｜{c['action']}：{c['view']}")
    if cell and change:
        lines.append(f'仅第{cell}格修改：' + text(change, '修改内容', 240))
    lines.append('保持人物左右关系、视线与道具状态。推拉体现占幅变化，横移体现视差，摇镜体现取景变化。'
                 '以上编号和说明仅作构图指令。画面内不得出现任何文字、数字、箭头、标签、字幕、图例或水印。')
    return '\n'.join(lines) + '\n'


# 仅检查本地已验图的容器和像素尺寸，不代替解码、语义识别或授权审查。
def dimensions(data):
    if data.startswith(b'\x89PNG\r\n\x1a\n'):
        pos, size, has_pixels = 8, None, False
        while pos + 12 <= len(data):
            length, tag = struct.unpack_from('>I4s', data, pos)
            end = pos + 8 + length
            require(end + 4 <= len(data) and zlib.crc32(data[pos+4:end]) == int.from_bytes(data[end:end+4], 'big'),
                    'PNG 块截断或 CRC 错误')
            if pos == 8:
                require(tag == b'IHDR' and length == 13, '缺少 PNG 图头')
                size = struct.unpack_from('>II', data, 16)
            require(tag != b'acTL', '只接受静态 PNG')
            if tag == b'IDAT' and length:
                has_pixels = True
            pos = end + 4
            if tag == b'IEND' and not length and has_pixels and pos == len(data):
                return ('png', *size)
    if data.startswith(b'\xff\xd8') and data.endswith(b'\xff\xd9'):
        pos, size = 2, None
        while pos + 4 <= len(data) and data[pos] == 255:
            tag = data[pos+1]
            if tag == 255:
                pos += 1
                continue
            length = int.from_bytes(data[pos+2:pos+4], 'big')
            require(2 <= length <= len(data) - pos - 2, 'JPEG 段长度无效')
            if tag in (0xC0, 0xC1, 0xC2) and length >= 8:
                h, w = struct.unpack_from('>HH', data, pos + 5)
                size = w, h
            if tag == 0xDA and size:
                return ('jpeg', *size)
            pos += 2 + length
    raise ValueError('须为完整静态 PNG 或 JPEG')


def source(path, ratio):
    p = Path(path)
    require(p.is_file() and 0 < p.stat().st_size <= 30 * 1024**2, f'{p}：须为 30 MiB 内本地图')
    data = p.read_bytes()
    kind, w, h = dimensions(data)
    require(0 < w*h <= 50_000_000 and abs(w/h/ratio - 1) <= 0.01,
            f'{p}：{w}×{h} 的像素数或比例不符，请先核对画幅，禁止拉伸')
    return w, h, 'data:image/' + kind + ';base64,' + base64.b64encode(data).decode('ascii')


def arrow(coords, w, h, color):
    x, y, x2, y2 = (v * scale for v, scale in zip(coords, [w, h, w, h]))
    a = math.degrees(math.atan2(y2 - y, x2 - x))
    length = math.hypot(x2 - x, y2 - y)
    head = min(17, length * 0.4)
    d = f'M0 0 H{length} m{-head} {-head*.65} L{length} 0 l{-head} {head*.65}'
    return (f'<g transform="translate({x} {y}) rotate({a})" fill="none" stroke-linecap="round" stroke-linejoin="round">'
            f'<path d="{d}" stroke="#fff" stroke-width="11"/><path d="{d}" stroke="{color}" stroke-width="6"/></g>')


def label(x, y, value, size=24, color='#192a40', bold=False):
    weight = 700 if bold else 500
    return f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" font-weight="{weight}">{escape(value)}</text>'


def render(p, args):
    order = args.order or list(range(1, 10))
    require(sorted(order) == list(range(1, 10)), '--order 必须是 1–9 各一次')
    replacements = {}
    for item in args.replace:
        require(re.fullmatch('[1-9]=.+', item), '--replace 使用 格号=路径')
        n = int(item[0])
        require(n not in replacements, f'第{n}格重复指定替换图')
        replacements[n] = item[2:]
    rw, rh = map(int, p['ratio'].split(':'))
    w, h = 640, round(640 * rh / rw)
    gap = 22
    cap = 136 if any('dialogue' in c for c in p['cells']) else 98
    width, height = 3*w + 4*gap, 76 + 3*(h + cap + gap)
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{width}" height="{height}" '
           f'viewBox="0 0 {width} {height}" font-family="PingFang SC,Microsoft YaHei,Noto Sans CJK SC,sans-serif">',
           f'<rect width="{width}" height="{height}" fill="#132338"/>',
           label(gap, 49, '分镜审阅   /   ' + mode(p), 30, '#ffffff', True),
           label(width-490, 49, p['ratio'], 26, '#c7d3df'),
           f'<rect x="{width-350}" y="13" width="328" height="50" rx="12" fill="#fff"/>',
           label(width-322, 48, '红＝机位', 28, RED, True), label(width-166, 48, '蓝＝动作', 28, BLUE, True)]
    images = {}
    defs = []
    for i, c in enumerate(p['cells']):
        slot = order[i] - 1
        grid = bool(args.grid) and i+1 not in replacements
        path = replacements.get(i+1) or args.grid or args.tiles[slot]
        if path not in images:
            iw, ih, uri = source(path, rw/rh)
            name = f'img{len(images)}'
            images[path] = (name, iw, ih)
            defs.append(f'<image id="{name}" width="{iw}" height="{ih}" xlink:href="{uri}"/>')
        name, iw, ih = images[path]
        left, top, cw, ch = 0, 0, iw, ih
        if grid:
            col, row = slot % 3, slot // 3
            left, top = round(iw*col/3), round(ih*row/3)
            cw, ch = round(iw*(col+1)/3) - left, round(ih*(row+1)/3) - top
            require(cw and ch, '底图不足三行三列')
        x, y = gap + (i % 3)*(w+gap), 76 + (i // 3)*(h+cap+gap)
        # 令视口与原格同比例，避免非整除图像边缘采到相邻格。
        scale = min(w / cw, h / ch)
        vw, vh = cw * scale, ch * scale
        svg += [f'<g id="cell-{i+1}" transform="translate({x} {y})">',
                f'<rect width="{w}" height="{h+cap}" fill="#fff"/>',
                f'<svg x="{(w-vw)/2}" y="{(h-vh)/2}" width="{vw}" height="{vh}" viewBox="{left} {top} {cw} {ch}" overflow="hidden" preserveAspectRatio="xMidYMid meet">'
                f'<use xlink:href="#{name}"/></svg>']
        for key, color in [('red', RED), ('blue', BLUE)]:
            if key in c:
                svg.append(arrow(c[key], w, h, color))
        svg += [label(14, h+37, NUMBERS[i], 34, bold=True), label(62, h+36, stamp(c), 24),
                label(333, h+36, c['size'], 26, bold=True), label(458, h+36, c['angle'], 20, '#526175'),
                label(16, h+78, '机位 · ' + c['camera'], 24, RED if 'red' in c else '#526175', True),
                label(252, h+78, '动作 · ' + c['action'], 23, BLUE if 'blue' in c else '#526175', True)]
        if 'dialogue' in c:
            svg.append(label(16, h+116, '对白  ' + c['dialogue'], 23))
        svg.append('</g>')
    svg[1:1] = ['<defs>', *defs, '</defs>']
    return '\n'.join([*svg, '</svg>']) + '\n'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='cmd', required=True)
    check = sub.add_parser('check', help='校验九格镜表')
    draft = sub.add_parser('prompt', help='输出整板或单格无字提示词')
    draw = sub.add_parser('render', help='将已验图排为有标注的审阅 SVG')
    for cmd in (check, draft, draw):
        cmd.add_argument('plan', help='UTF-8 镜表 JSON')
        if cmd is not check:
            cmd.add_argument('-o', '--output', required=True, type=Path, help='新文件，不覆盖')
    draft.add_argument('--cell', type=int, choices=range(1, 10), help='指定只出一格')
    draft.add_argument('--change', help='单格返修内容，须与新镜表一致')
    inputs = draw.add_mutually_exclusive_group(required=True)
    inputs.add_argument('--grid', help='无字等分底图')
    inputs.add_argument('--tiles', nargs=9, metavar='FILE', help='九张无字图，按原顺序')
    draw.add_argument('--verified', action='store_true', required=True, help='已人工核验来源、可解码、无字、顺序、等分与箭头对应关系')
    draw.add_argument('--order', nargs=9, type=int, metavar='N', help='新位置依次取原图哪格，文字始终使用新镜表')
    draw.add_argument('--replace', action='append', default=[], metavar='N=FILE', help='在重排后替换第 N 格，可重复')
    args = parser.parse_args()
    p = plan(args.plan)
    report = {'mode': p['mode'], 'ratio': p['ratio'], 'cells': len(p['cells'])}
    if args.cmd != 'check':
        if args.cmd == 'prompt':
            require(args.output.suffix.lower() == '.txt', '提示词后缀必须为 .txt')
            require(args.cell or args.change is None, '--change 必须指定 --cell')
            require(args.change != '', '--change 不能为空')
            result = prompt(p, args.cell, args.change)
        else:
            require(args.output.suffix.lower() == '.svg', '审阅图后缀必须为 .svg')
            result = render(p, args)
        with args.output.open('x', encoding='utf-8') as f:
            f.write(result)
        report['output'] = str(args.output)
    print(json.dumps(report, ensure_ascii=False))


if __name__ == '__main__':
    try:
        main()
    except FileExistsError:
        sys.exit('文件已存在，请另取版本名。')
    except (ValueError, OSError, RecursionError) as exc:
        sys.exit(f'九格处理失败：{exc}')
