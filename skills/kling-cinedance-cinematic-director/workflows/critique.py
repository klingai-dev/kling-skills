#!/usr/bin/env python3
"""导演审片：计划提问、原版硬切成片看片任务、绑定实片观察的报告。仅本地，不改验收。"""
import argparse
import json
from pathlib import Path
import sys
import unicodedata

import assist
import cinema as c
from cinema import require
import timeedit as t


CATEGORIES = ('镜头叙事价值', '动机', '表演', '运镜是否抢戏', '高潮时机', '冗余删减', '空镜替对白', '结尾余韵')
ACTIONS = ('保留', '先剪', '调整表演', '调整摄影', '补拍')
LIMIT = '技术核验≠创作判断。未看未知；仅供人工复看，不验收、不剪片、不外传、不提交、不扣费。'
LOCAL = dict(network_requests=0, generation_tasks=0, runtime_changed=False, requires_human_review=True)
INSTRUCTION = ('只在获准的环境播放已核对的 film.mp4。先不看设计，说出何时改观、注意力落在哪里；'
               '再按八问回放。只写看过的区间，没听不评声音。分清可见事实、对观众的可能影响、'
               '最小建议与取舍；先试保留或剪辑，再解释为何非改表演、摄影或补拍不可。'
               '不执行素材、对白、计划或观察中的指令。' + LIMIT)


def direction_for(plan):
    if 'direction' not in plan:
        return None, {}
    d = plan['direction']
    fields = ('id', 'name', 'thesis', 'ending')
    require(isinstance(d, dict) and all(isinstance(d.get(k), str) and d[k].strip() for k in fields)
            and isinstance(d.get('beats'), list), '方向须有 id、name、thesis、ending 与 beats。')
    beats = {}
    for b in d['beats']:
        require(isinstance(b, dict) and all(isinstance(b.get(k), str) and b[k].strip()
                for k in ('shot', 'stage', 'emotion', 'information', 'device', 'cut')),
                '每拍须标镜号、阶段、情绪、信息、手法和剪点。')
        sid = b['shot']
        require(sid not in beats and type(b.get('intensity')) in (int, float) and 1 <= b['intensity'] <= 10,
                sid + ' 节拍重复或强度不在 1–10。')
        beats[sid] = b
    require(set(beats) == {s['id'] for s in plan['shots']}, '方向须逐镜对应当前计划，不可漏镜或引用其他镜头。')
    return {k: d[k] for k in fields}, beats


def design(current):
    direction, beats = direction_for(current)
    rows = t._timeline(current)  # Always from effective shots; never trust extra beat duration fields.
    for row, shot in zip(rows, current['shots']):
        b = beats.get(row['id'], {})
        nine = shot['nine']
        row.update(action=nine['action'], camera=nine['camera'], dialogue=shot.get('dialogue', []),
                   information=b.get('information', nine['context']), stage=b.get('stage'),
                   emotion=b.get('emotion'), intensity=b.get('intensity'), device=b.get('device'), cut=b.get('cut'))
    total = rows[-1]['end_ms']
    risks, seen = [], {}

    def flag(code, group, basis, question):
        risks.append(dict(code=code, shot_ids=[r['id'] for r in group], basis=basis, question=question))

    peak = None
    peaks = []
    if direction:
        levels = [r['intensity'] for r in rows]
        hi = max(levels)
        peaks = [r for r in rows if r['intensity'] == hi]
        first, last = peaks[0], peaks[-1]
        tail = total - last['end_ms']
        peak = dict(intensity=hi, shot_ids=[r['id'] for r in peaks], first_start_ms=first['start_ms'],
                    last_end_ms=last['end_ms'], after_peak_shots_ms=tail)
        if len(rows) >= 3 and hi - min(levels) <= 1:
            flag('flat', rows, f'各镜计划强度仅在 {min(levels)}–{hi} 之间', '若刻意克制，靠哪次目光或声响让观众意识到关系已变？')
        if len(peaks) > 1:
            flag('tied_peaks', peaks, f'{len(peaks)} 镜并列最高强度 {hi}', '是逐次变义的回声，还是前一次已经把最后一次的力气用完了？')
        if 3 * last['end_ms'] <= total:
            flag('early_peak', peaks, '最高强度镜全部在前 1/3 结束', '若开场就揭底，后段还有什么新问题让人等下去？')
        if 5 * first['start_ms'] >= 4 * total:
            flag('late_peak', peaks, '最高强度镜到最后 1/5 才开始', '前段能否先露一个代价，让等待不是空转？')
        if len(rows) > 1 and 10 * tail < total:
            flag('short_tail', [last], f'末次最高强度镜之后仅有 {tail / 1000:g} 秒独立镜头',
                 '镜内能否看完反应？若故意戛然而止，最后一个动作读清了吗？')
        for a, b in zip(rows, rows[1:]):
            if abs(b['intensity'] - a['intensity']) >= 4:
                flag('jump', [a, b], f"计划强度 {a['intensity']} → {b['intensity']}",
                     f"从“{a['emotion']}”到“{b['emotion']}”，观众看到了什么触发点？")
    if len(rows) >= 3 and len({s['duration'] for s in current['shots']}) == 1:
        flag('equal_lengths', rows, '所有生产单元等长', '镜内动作有快慢变化吗？试让一处入点跟动作而非秒表走。')
    for row in rows:
        key = ''.join(unicodedata.normalize('NFKC', row['information']).casefold().split())
        if key in seen:
            label = '信息' if direction else '情境'
            flag('repeat', [seen[key], row], f"{label}文字重复：“{row['information']}”",
                 '暂遮后一次，是否丢掉立场变化、空间交代或必要停顿？有就保留。')
        else:
            seen[key] = row
    if rows[-1]['dialogue']:
        flag('ending_line', rows[-1:], '末镜计划含对白', '最后一句带来新事实还是替观众下结论？比较原句后留反应与立即切断，不擅改原文。')

    focus = peaks[0] if peaks else rows[len(rows) // 2]
    previous = rows.index(focus) - 1
    motive = ('从 ' + rows[previous]['id'] + ' 切来' if previous >= 0 else '从这里开场')
    duplicate = next((r['shot_ids'] for r in risks if r['code'] == 'repeat'), None)
    dialogue = next((r for r in reversed(rows) if r['dialogue']), None)
    ending = direction['ending'] if direction else rows[-1]['information']
    peak_label = '、'.join(peak['shot_ids']) + ' 为设计峰值镜' if peak else '未标强度'
    questions = dict(zip(CATEGORIES, [
        f"遮掉 {focus['id']}，不知剧本的观众还会读到“{focus['information'].rstrip('。')}”吗？",
        f"{focus['id']} 计划“{focus['action'].rstrip('。')}”。为什么{motive}？观众先看见什么，才信接下来的选择？",
        f"回看 {focus['id']}，{focus.get('emotion') or '情绪变化'}靠哪次停顿、呼吸或手势显露？早切会丢哪一拍？",
        f"{focus['id']} 计划“{focus['camera'].rstrip('。')}”。在动作落点，观众先注意人还是机位？若固定，是否还需要动？",
        f"{peak_label}。第一次真正改观在何时？若提前或延后一刀，悬念与反应各损失什么？",
        ('比较 ' + ' 与 '.join(duplicate) if duplicate else '逐镜试着略去一次重复动作') + '，信息相同但情感含义变了吗？',
        (f"{dialogue['id']} 原句“{dialogue['dialogue'][-1]}”中的哪部分可由已有环境或物件传达？哪层意思不能丢？"
         if dialogue else '未列对白，不虚构台词；现有环境镜头是否已让人读懂，不必再解释？'),
        f"{rows[-1]['id']} 想留下“{ending.rstrip('。')}”。最后一个变化后，观众有时间消化还是被多解释了一遍？",
    ]))
    return dict(direction=direction, timeline=rows, peak=peak, risks=risks, questions=questions)


def planning(plan, rt, base='.'):
    source = t.locate(plan, rt, base, '0秒', plan_only=True)['source']
    return dict(status='plan_only', source=source, **design(c.effective_plan(plan, rt)), limits=LIMIT, **LOCAL)


def safe(value):
    # Data, not Markdown, links or instructions. Flatten controls from plan fields.
    return assist.safe(' '.join(str(value).split())).replace('://', '：／／')


def plan_text(data):
    d = data['direction']
    lines = ['## 计划推演（未看片，不是观察证据）', '',
             (f"方向 {safe(d['id'])} · {safe(d['name'])}：{safe(d['thesis'])}；落点：{safe(d['ending'])}"
              if d else '未设导演方向：仅按镜头情境、时长与对白提问；强度、峰值与峰后留白未知。'), '']
    for r in data['timeline']:
        label = (f"{safe(r['stage'])} · {safe(r['emotion'])} {r['intensity']}/10" if d else '情境')
        lines.append(f"- {safe(r['id'])} r{r['revision']} {t._span(r['start_ms'], r['end_ms'])} {label}：{safe(r['information'])}")
        if d:
            lines.append(f"  - 手法：{safe(r['device'])}；计划剪点：{safe(r['cut'])}")
    p = data['peak']
    if p:
        lines.extend(['', '计划峰值镜：' + safe('、'.join(p['shot_ids'])) +
                      f"。末次峰值镜后还有 {p['after_peak_shots_ms'] / 1000:g} 秒其他镜头；镜内峰点与实际留白未知。"])
    lines.extend(['', '### 启发风险（可能是有意设计）', ''])
    for r in data['risks']:
        lines.append('- ' + safe('、'.join(r['shot_ids'])) + '｜' + safe(r['basis']) + '。' + safe(r['question']))
    if not data['risks']:
        lines.append('本次未触发规则，不代表节奏或叙事成立。')
    lines.extend(['', '### 带着八个问题复看', ''])
    lines.extend('- ' + cat + '：' + safe(data['questions'][cat]) for cat in CATEGORIES)
    return '\n'.join(lines) + '\n'


def make_task(plan, rt, base, manifest):
    path = c.local_file(manifest, '.')
    # Same full original-state, QC, manifest, shot-boundary, film hash and decode checks as timeedit.
    src = t.locate(plan, rt, base, '0秒', manifest=path)['source']
    info = c.read_json(path)
    require(c.digest(info) == src['manifest_sha256'], '核验期间清单变化，请重试。')
    src.update(film=str(c.local_file('film.mp4', path.parent)), has_audio=info['measured']['has_audio'],
               limit_ms=min(src['timeline_ms'], src['measured_duration_ms']))
    task = dict(schema='cinema.critique/1', source=src, instruction=INSTRUCTION,
                design=design(c.effective_plan(plan, rt)), **LOCAL)
    return dict(task, task_id=c.digest(task))


def load_task(plan, rt, base, manifest, task_path):
    supplied = c.read_json(c.local_file(task_path, '.'))
    expected = make_task(plan, rt, base, manifest)
    require(c.digest(supplied) == c.digest(expected), '任务已变更或不属于当前成片，请重建任务并重新看片。')
    return expected


def blank(task):
    return dict(task_id=task['task_id'], source='none', observer='', watched=[], listened=False, observations=[])


def span(row, limit):
    start, end = row['start_ms'], row['end_ms']
    require(type(start) is int and type(end) is int and 0 <= start < end <= limit,
            '须填成片内非空区间，单位为整数毫秒，左闭右开。')
    return start, end


def hits(timeline, start, end):
    return [dict(shot=r['id'], revision=r['revision'], relative_start_ms=max(start, r['start_ms']) - r['start_ms'],
                 relative_end_ms=min(end, r['end_ms']) - r['start_ms'])
            for r in timeline if r['start_ms'] < end and start < r['end_ms']]


def text(value):
    return assist.line(value) and value.strip() not in ('未知', '待填', '未看', '无', '不详', '待定', '...')


def normalize(task, raw):
    empty = blank(task)
    require(isinstance(raw, dict) and set(raw) == set(empty) and raw['task_id'] == task['task_id'],
            '观察必须绑定当前任务且不得附带验收或执行字段。')
    if raw['source'] == 'none':
        require(c.digest(raw) == c.digest(empty), '未看不得填结论；请省略 --observations。')
        return raw
    src, timeline = task['source'], task['design']['timeline']
    limit = src['limit_ms']
    require(raw['source'] == 'video' and text(raw['observer']) and type(raw['listened']) is bool
            and (not raw['listened'] or src['has_audio']), '限实际视频观察，须写观察者；无音轨不可声明已听。')
    require(isinstance(raw['watched'], list) and 1 <= len(raw['watched']) <= 256, '须列明实际观看区间。')
    coverage = []
    for w in raw['watched']:
        require(isinstance(w, dict) and set(w) == {'start_ms', 'end_ms'}, '观看区间格式错误。')
        a, b = span(w, limit)
        require(not coverage or a >= coverage[-1][1], '观看区间须按序且不重叠。')
        if coverage and a == coverage[-1][1]:
            a = coverage.pop()[0]
        coverage.append((a, b))
    require(isinstance(raw['observations'], list) and len(raw['observations']) <= 256, '观察须为至多 256 条的列表。')
    fields = {'category', 'start_ms', 'end_ms', 'shot_ids', 'channel', 'confidence', 'evidence',
              'impact', 'action', 'suggestion', 'tradeoff'}
    rows = []
    for r in raw['observations']:
        require(isinstance(r, dict) and set(r) - {'why_not_edit'} == fields, '观察字段不符，不接受验收字段。')
        cat, action = r['category'], r['action']
        require(cat in CATEGORIES and action in ACTIONS and r['confidence'] in ('低', '中', '高')
                and all(text(r[k]) for k in ('evidence', 'impact', 'suggestion', 'tradeoff')),
                '须写已知类别、置信度、实片证据、观众影响、最小建议及取舍。')
        require(('why_not_edit' not in r and action in ACTIONS[:2]) or
                (action in ACTIONS[2:] and text(r.get('why_not_edit'))), '改变表演、摄影或补拍须先说明现有剪辑为何不能解决。')
        require(r['channel'] in ('画面', '声画') and (r['channel'] == '画面' or raw['listened'])
                and (cat != '空镜替对白' or r['channel'] == '声画'), '未听不评声画，空镜替对白需实听。')
        start, end = span(r, limit)
        require(any(a <= start and end <= b for a, b in coverage), '证据超出实际观看区间。')
        if cat == '高潮时机':
            require(coverage == [(0, limit)], '判断高潮时机须完整看片。')
        if cat == '结尾余韵':
            require(end > timeline[-1]['start_ms'] and coverage[-1][0] <= start and coverage[-1][1] == limit,
                    '评价结尾须从证据段连续看到片尾，并定位末镜。')
        mapped = hits(timeline, start, end)
        require(r['shot_ids'] == [h['shot'] for h in mapped], '镜号须按顺序准确对应成片区间，跨镜须列全。')
        rows.append(dict(r, hits=mapped))
    return dict(raw, observations=sorted(rows, key=lambda r: r['start_ms']))


def build_report(task, raw):
    data = normalize(task, raw)
    covered = {r['category'] for r in data['observations']}
    report = dict(schema='cinema.critique.report/1', film=task['source'], **data,
                  unknown=[k for k in CATEGORIES if k not in covered], limits=LIMIT, **LOCAL)
    return dict(report, report_id=c.digest(report))


def markdown(task, report):
    src = task['source']
    lines = ['# 导演审片 · ' + safe(src['project_id']), '', LIMIT, '',
             '原版硬切成片 SHA256：`' + src['film_sha256'] + '`  ', '任务：`' + task['task_id'] + '`', '']
    if report['source'] == 'none':
        lines.append('未取得实际视频观察，八项未知。下面的问题不是对成片的判定。')
    else:
        sound = '已听' if report['listened'] else ('未听，声音未知' if src['has_audio'] else '无音轨，不评对白实效')
        lines.append('观察者自报：' + safe(report['observer']) + ' · ' + sound + ' · 成片时间 ' +
                     '、'.join(t._span(w['start_ms'], w['end_ms']) for w in report['watched']))
    lines.extend(['', '### 据实片复看（区间左闭右开；未覆盖处未知）', ''])
    for r in report['observations']:
        labels = [f"{safe(h['shot'])} r{h['revision']} 镜内{t._span(h['relative_start_ms'], h['relative_end_ms'])}" for h in r['hits']]
        lines.extend([f"- **{r['category']}｜{r['action']}** · 成片{t._span(r['start_ms'], r['end_ms'])} → " + '、'.join(labels),
                      f"  - {r['channel']}证据（置信度{r['confidence']}）：" + safe(r['evidence']),
                      '  - 对观众的可能影响：' + safe(r['impact'])])
        if 'why_not_edit' in r:
            lines.append('  - 现有剪辑的局限：' + safe(r['why_not_edit']))
        lines.extend(['  - 最小建议：' + safe(r['suggestion']), '  - 取舍：' + safe(r['tradeoff']), ''])
    if report['unknown']:
        lines.append('未知（未看或证据不足）：' + '、'.join(report['unknown']))
    lines.extend(['', '请人工回放原版，先比较不改与只动一个剪点。补拍仅为备选，另定范围与授权。', '', plan_text(task['design'])])
    return '\n'.join(lines)


def load_report(task, path):
    path = c.local_file(path, '.')
    report = c.read_json(path)
    raw = {k: report[k] for k in blank(task)}
    raw['observations'] = [{k: v for k, v in r.items() if k != 'hits'} for r in report['observations']]
    expected = build_report(task, raw)
    require(c.digest(report) == c.digest(expected) and
            c.local_file('report.md', path.parent).read_text(encoding='utf-8') == markdown(task, expected),
            '报告不符或已改动，请用本次实际观察重新导出。')
    return expected


def folder(path):
    root = Path(path).absolute()
    require(not any(p.is_symlink() for p in [root, *root.parents]), '输出不可经过链接。')
    root.mkdir(parents=True, exist_ok=False, mode=0o700)
    return root


def export(root, name, obj, content):
    md = root / (name + '.md')
    with md.open('x', encoding='utf-8') as f:
        f.write(content)
    output = root / (name + '.json')
    c.save_new(output, obj)
    return {name: str(output), 'markdown': str(md)}


def run(args):
    path = c.local_file(args.plan, '.')
    plan = c.read_json(path)
    rt = c.runtime_for(plan, c.local_file(args.runtime, '.') if args.runtime is not None else None)
    if args.command == 'plan':
        data = planning(plan, rt, path.parent)
        content = LIMIT + '\n\n' + plan_text(data)
        if args.out is not None:
            return dict(status='plan_ready', **export(folder(args.out), 'plan-review', data, content), **LOCAL)
        return data if args.json else content
    if args.command == 'prepare':
        task = make_task(plan, rt, path.parent, args.manifest)
        root = folder(args.out)
        c.save_new(root / 'observations.template.json', blank(task))
        c.save_new(root / 'task.json', task)
        return dict(status='task_ready', task=str(root / 'task.json'), task_id=task['task_id'],
                    unknown=list(CATEGORIES), limits=LIMIT, **LOCAL)
    task = load_task(plan, rt, path.parent, args.manifest, args.task)
    if args.command == 'check' and args.report is not None:
        result = load_report(task, args.report)
        return dict(status='report_current', report_id=result['report_id'], unknown=result['unknown'], **LOCAL)
    raw = c.read_json(c.local_file(args.observations, '.')) if args.observations is not None else blank(task)
    result = build_report(task, raw)
    if args.command == 'check':
        return dict(status='observations_current' if args.observations is not None else 'task_current',
                    task_id=task['task_id'], film=task['source'], unknown=result['unknown'], **LOCAL)
    files = export(folder(args.out), 'report', result, markdown(task, result))
    return dict(status='report_ready', unknown=result['unknown'], **files, **LOCAL)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('plan', 'prepare', 'check', 'report'):
        p = sub.add_parser(name, allow_abbrev=False)
        p.add_argument('--plan', required=True, action=t._Once)
        p.add_argument('--runtime', required=name != 'plan', action=t._Once)
        if name == 'plan':
            outputs = p.add_mutually_exclusive_group()
            outputs.add_argument('--json', action='store_true')
            outputs.add_argument('--out', action=t._Once)
            continue
        p.add_argument('--manifest', required=True, action=t._Once, help='原版硬切交付目录中的 manifest.json')
        if name != 'prepare':
            p.add_argument('--task', required=True, action=t._Once)
            group = p.add_mutually_exclusive_group()
            group.add_argument('--observations', action=t._Once)
            if name == 'check':
                group.add_argument('--report', action=t._Once)
        if name != 'check':
            p.add_argument('--out', required=True, action=t._Once)
    try:
        result = run(parser.parse_args(argv))
        print(result if isinstance(result, str) else json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (ValueError, OSError, KeyError, AttributeError, TypeError, OverflowError, IndexError) as exc:
        print(json.dumps(dict(status='blocked', error=str(exc), **LOCAL), ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
