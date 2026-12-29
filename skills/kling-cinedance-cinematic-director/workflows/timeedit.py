#!/usr/bin/env python3
"""按成片时间定位返修候选（只读）。计划预演须显式 --plan-only。"""
import argparse
import json
from pathlib import Path
import re
import sys
import unicodedata

import cinema as c


# Only explicit timestamps. Never turn arbitrary numbers or an approximate span into a cut.
_CN = '零〇一二两三四五六七八九十'
_NUMBER = rf'(?:[0-9]+(?:\.[0-9]+)?|[{_CN}]+)'
_STAMP = re.compile(rf'(?:第\s*)?(?:(?P<clock>[0-9]+:[0-9]+(?:\.[0-9]+)?)|'
                    rf'(?:(?P<minute>[0-9]+)\s*分钟?\s*)?(?P<second>{_NUMBER})\s*(?:秒钟?|[sS](?![a-zA-Z])))')
_SEP = r'(?:到|至|——|[-~～〜–—－])'
_SHORT = re.compile(rf'(?:第\s*)?({_NUMBER})\s*{_SEP}\s*$')
_HINT = '请只给一个明确的成片时间点或区间，例如 00:05.250、第3秒到第7秒；多处请分开定位。'


def _seconds(value):
    if value[0] in _CN:
        value = value.replace('两', '二').replace('〇', '零')
        c.require(re.fullmatch(r'[零一二三四五六七八九]|[一二三四五六七八九]?十[一二三四五六七八九]?', value), _HINT)
        digits = '零一二三四五六七八九'
        tens, ten, ones = value.partition('十')
        if not ten:
            return digits.index(value) * 1000
        return (digits.index(tens or '一') * 10 + digits.index(ones or '零')) * 1000
    whole, _, frac = value.partition('.')
    c.require(len(frac) <= 3, '最多精确到毫秒；不自动舍入。')
    return int(whole) * 1000 + int(frac.ljust(3, '0'))


def _millis(stamp):
    if stamp['clock']:
        minute, sec = stamp['clock'].split(':')
        c.require(len(sec.partition('.')[0]) == 2, '请使用 mm:ss 格式，秒为两位。')
    else:
        minute, sec = stamp['minute'], stamp['second']
    ms = _seconds(sec)
    c.require(minute is None or ms < 60000, '分秒格式中的秒必须小于60。')
    return int(minute or 0) * 60000 + ms


def parse_request(request):
    """Return milliseconds without inventing a duration for a point or rewriting intent."""
    c.require(isinstance(request, str) and 0 < len(request) <= 2000, _HINT)
    text = unicodedata.normalize('NFKC', request).strip()
    stamps = list(_STAMP.finditer(text))
    c.require(1 <= len(stamps) <= 2, _HINT)
    first, last = stamps[0], stamps[-1]
    left, right = text[:first.start()], text[last.end():]
    start, end = _millis(first), None
    if len(stamps) == 2:
        c.require(re.fullmatch(_SEP, text[first.end():last.start()].strip()), _HINT)
        end = _millis(last)
    else:
        # 12–17秒: only inherit a seconds unit, never infer minutes or hours.
        short = _SHORT.search(left)
        if short:
            c.require(not first['clock'] and not first['minute'], _HINT)
            left = left[:short.start()]
            start, end = _seconds(short[1]), start
    before, after = left.rstrip(), right.lstrip()
    # Reject stray delimiters and malformed stamps (including partial matches of a clock),
    # open ranges, relative times, and multiple alternatives. No best-effort clipping.
    c.require(not re.search(rf'([0-9.+−负分秒第]|[0-9]\s*[:,]|{_SEP}|(大概|约|差不多)在?|前|后|倒数|每|这|那)$', before)
              and not re.match(rf'([0-9.:+−分秒帧半]|,\s*[0-9]|{_SEP}|左右|附近|之前|之后|以[前后上下内]|前|后|起|开始|多|或|和\s*第?[0-9])', after)
              and not re.search(rf'[0-9]\s*[:分秒]|[0-9]\s*[-~–—至到]\s*[0-9]|镜头?内|片段内|第[0-9{_CN}]+个?镜|[Ss][0-9]+', left + ' ' + right), _HINT)
    if end is None and not (first['clock'] or first[0].startswith('第')):
        c.require(not re.search(r'(持续|时长|长达|新增|增加|延长|缩短|剪成|改成|改为|插入|删去|删除|补)到?$', before), _HINT)
    c.require(end is not None or not before.endswith('从'), _HINT)
    c.require(end is None or end > start, '区间终点须大于起点，不交换、不补时长。')
    note = re.sub(r'^的', '', (left + right).strip(' ,。;:、\n\t'))
    return {'kind': 'point' if end is None else 'range', 'start_ms': start, 'end_ms': end,
            'intent': note, 'request': request}


def _timeline(current):
    rows, start = [], 0
    for s in current['shots']:
        end = start + s['duration'] * 1000
        rows.append(dict(id=s['id'], revision=s['revision'], start_ms=start, end_ms=end))
        start = end
    return rows


def _verify(plan, rt, current, base, manifest_path, rows):
    path = c.local_file(manifest_path, '.')
    manifest = c.read_json(path)
    c.require(manifest.get('schema_version') == c.VERSION and manifest.get('project_id') == plan['project_id']
              and manifest.get('plan_sha256') == c.digest(plan) and manifest.get('runtime_sha256') == c.digest(rt),
              '装配清单不属于当前项目/计划/runtime，须重新核对版本。')
    c.require(manifest.get('editing') == 'hard_cuts' and manifest.get('audio_policy') in ('keep', 'mute')
              and isinstance(manifest.get('shots'), list) and len(manifest['shots']) == len(rows), '不是当前硬切装配清单。')
    c.require(c.digest(manifest.get('junctions')) == c.digest(rt['edges']), '清单接点与当前验收不符。')
    for i, (expected, row) in enumerate(zip(rows, manifest['shots'])):
        sid = expected['id']
        c.require(all(type(row.get(k)) is type(v) and row[k] == v for k, v in expected.items()),
                  sid + ' 镜序、版本或毫秒边界与当前工单不符，缺边界的旧成片须重新装配。')
        a = c.require_qc(current, rt, sid, base)  # all originals, not only the requested shot
        c.require(all(row.get(k) == a[k] and a[k] for k in ('spec_sha256', 'state_sha256', 'media_sha256',
                                                            'task_id', 'external_task_id'))
                  and row.get('reviewer') == rt['shots'][sid]['qc']['reviewer'], sid + ' 任务、规格、媒体或审核人不符。')
        if i:
            edge = rows[i - 1]['id'] + '->' + sid
            c.require(rt['edges'].get(edge, {}).get('result') == 'passed', '接点失效: ' + edge)
    film = c.local_file('film.mp4', path.parent)
    saved = manifest['measured']
    c.require(saved.get('file_sha256') == c.file_hash(film), 'film.mp4 内容与装配清单哈希不符。')
    actual = c.probe(film)
    c.require(c.digest(actual) == c.digest(saved), 'film.mp4 实测哈希或规格与清单不符。')
    fps = actual['fps']
    length_ms = rows[-1]['end_ms']
    c.require(actual['decoded'] is True and actual['has_audio'] == (manifest['audio_policy'] == 'keep')
              and any(abs(fps - f) < 0.1 for f in (24, 25, 30))
              and all(16 <= actual[k] <= 4096 and actual[k] % 2 == 0 for k in ('width', 'height'))
              and abs(actual['duration'] - length_ms / 1000) <= max(0.2, len(rows) / fps), '成片规格不满足装配要求。')
    return {'film_sha256': actual['file_sha256'], 'manifest_sha256': c.digest(manifest),
            'measured_duration_ms': round(actual['duration'] * 1000)}


def _impact(current, ids):
    # Reuse the exact cinema junction policy on an empty scratch index, never on runtime.
    scratch = {'edges': {}, 'history': []}
    for sid in ids:
        c.invalidate_edges(current, scratch, sid, '范围预览')
    affected, dependent, retained = set(ids), [], []
    for shot in current['shots']:
        sid = shot['id']
        if sid not in affected:
            retained.append(sid)
            if affected.intersection(shot.get('requires_accepted_shots', [])):
                dependent.append(sid)
                affected.add(sid)
    return {'junctions_to_review': list(scratch['edges']), 'dependencies_to_review': dependent,
            'retained_shot_ids': retained}


def locate(plan, rt, base, request, *, manifest=None, plan_only=False):
    """Read-only preview; exactly one of a real assembly manifest and plan_only=True."""
    c.require((manifest is not None) != plan_only, '须指定成片清单，或显式选择计划预演。')
    selection = parse_request(request)
    c.validate(plan)
    c.require(rt.get('schema_version') == c.VERSION and rt.get('project_id') == plan['project_id']
              and rt.get('plan_sha256') == c.digest(plan), 'runtime 与项目或计划不符。')
    current = c.effective_plan(plan, rt)
    rows = _timeline(current)
    c.require([r['id'] for r in rows] == [s['id'] for s in plan['shots']], 'runtime 不得改写镜头 ID。')
    source = dict(mode='plan_only' if plan_only else 'assembled', project_id=plan['project_id'],
                  plan_sha256=c.digest(plan), runtime_sha256=c.digest(rt), timeline_ms=rows[-1]['end_ms'])
    if not plan_only:
        source.update(_verify(plan, rt, current, base, manifest, rows))
    limit = min(source['timeline_ms'], source.get('measured_duration_ms', source['timeline_ms']))
    start, end = selection['start_ms'], selection['end_ms']
    c.require(start < limit and (end is None or end <= limit),
              '时间越界；有效范围 [00:00.000, ' + _tc(limit) + ')，终点仅可作为区间右边界。')
    hits = []
    for row, shot in zip(rows, current['shots']):
        lo, hi = row['start_ms'], row['end_ms']
        if start >= hi or (start < lo if end is None else end <= lo):
            continue
        hits.append(dict(row, relative_start_ms=max(start, lo) - lo,
                         relative_end_ms=None if end is None else min(end, hi) - lo,
                         full_shot=end is not None and start <= lo and end >= hi,
                         duration_seconds=shot['duration'], context=shot['nine']['context']))
    ids = [h['id'] for h in hits]
    impact = _impact(current, ids)
    impact.update(whole_tasks_if_all_selected=len(hits), whole_seconds_if_all_selected=sum(h['duration_seconds'] for h in hits),
                  price=None, partial_regeneration=False)
    result = dict(status='preview', source=source, selection=selection, shot_ids=ids, cross_shot=len(ids) > 1,
                  hits=hits, impact_if_all_selected=impact, confirmation_required=True,
                  generation_tasks=0, network_requests=0, runtime_changed=False)
    result['choices'] = ['仅标记', '指定镜头 ID 和保留项，逐镜整镜返修', '严格保留区间外画面，另议拆镜或本地剪辑']
    result['next_steps'] = ['确认范围及逐镜修改方案', '逐镜 revise → prepare', '核对完整预览、报价，付费另行单独授权']
    result['preview'] = render(result)
    return result


def _tc(ms):
    minutes, rest = divmod(ms, 60000)
    seconds, millis = divmod(rest, 1000)
    return f'{minutes:02}:{seconds:02}.{millis:03}'


def _span(start, end):
    return _tc(start) if end is None else f'[{_tc(start)}, {_tc(end)})'


def render(result):
    src, s, impact = result['source'], result['selection'], result['impact_if_all_selected']
    mode = '计划预演（未核验成片，不可当作实片定位）' if src['mode'] == 'plan_only' else '成片已核验 ' + src['film_sha256'][:12]
    label = '跨镜' if result['cross_shot'] else '单镜'
    lines = [f"{mode} · {src['project_id']} · {label} {_span(s['start_ms'], s['end_ms'])}",
             '用户原话：' + json.dumps(s['request'], ensure_ascii=False)]
    for h in result['hits']:
        role = '整镜' if h['full_shot'] else ('点位' if s['kind'] == 'point' else '局部')
        lines.append(f"{h['id']} r{h['revision']} {_span(h['start_ms'], h['end_ms'])}（{h['duration_seconds']}秒）"
                     f"→ 镜内{role} {_span(h['relative_start_ms'], h['relative_end_ms'])}｜设计：{h['context']}")
    if result['cross_shot']:
        lines.append('跨镜不自动合并；若想改成一个连续镜头，须先另定剪点、任务和保留范围。')
    lines.extend([f"若全部重生：按当前整镜共 {len(result['hits'])} 个任务、{impact['whole_seconds_if_all_selected']} 秒核价，金额未知。"
                  '单任务内部切镜不能局部重生；命中镜内的其他画面也可能改变。',
                  '保留其他镜头：' + ('、'.join(impact['retained_shot_ids']) or '无') +
                  '；复核接点：' + ('、'.join(impact['junctions_to_review']) or '无') +
                  '；复核依赖：' + ('、'.join(impact['dependencies_to_review']) or '无') + '。复核不等于重做。',
                  '请选择：' + '；'.join(str(i) + '. ' + choice for i, choice in enumerate(result['choices'], 1)) + '。',
                  '仅预览，未改动、未提交。整镜返修须先' + '，再'.join(result['next_steps']) + '。'])
    return '\n'.join(lines)


class _Once(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, self.dest) is not None:
            parser.error(option_string + ' 只能给一次，请分开定位。')
        setattr(namespace, self.dest, values)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument('--plan', action=_Once, required=True)
    p.add_argument('--runtime', action=_Once, help='当前 runtime.json；成片模式必填')
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument('--manifest', action=_Once, help='assemble 交付目录的 manifest.json，同目录须有 film.mp4')
    source.add_argument('--plan-only', action='store_true', help='仅按计划时长预演')
    p.add_argument('--request', '--text', action=_Once, required=True, help='含一个时间点或区间的用户原话')
    p.add_argument('--json', action='store_true', help='同时输出机器可读字段')
    args = p.parse_args(argv)
    try:
        c.require(args.plan_only or args.runtime, '成片模式必须提供 --runtime。')
        plan_path = c.local_file(args.plan, '.')
        plan = c.read_json(plan_path)
        rt = c.runtime_for(plan, c.local_file(args.runtime, '.') if args.runtime is not None else None)
        result = locate(plan, rt, plan_path.parent, args.request, manifest=args.manifest, plan_only=args.plan_only)
        print(json.dumps(result, ensure_ascii=False, indent=2) if args.json else result['preview'])
        return 0
    except (ValueError, KeyError, AttributeError, TypeError, OSError, OverflowError) as exc:
        print(json.dumps(dict(status='blocked', error=str(exc), generation_tasks=0, network_requests=0,
                              runtime_changed=False), ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
