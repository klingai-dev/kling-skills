"""原创末日漫剧：离线校稿、单镜交接、跨集承接。Python 3.9+，不执行生成。"""
import argparse
import copy
import json
import re
import sys
from pathlib import Path

PACE = {'探索': (8, 15), '冲击': (4, 8), '战斗': (4, 8), '情感': (8, 12),
        '空镜': (6, 10), '追逃': (6, 12), '转折': (4, 6)}
DIRECTIONS = {'纪实沉浸': '近身跟拍、保留呼吸与重量', '史诗悲壮': '远景压缩人物，逆光剪影',
              '恐怖惊悚': '负空间压迫构图、低照度收窄视域'}
FACTS = ('damage', 'props', 'open', 'paid')
WORDS = 'kind source beat place camera action space cut sound route'
FIELDS = set(WORDS.split() + ['duration_s', 'cast', 'lines', 'visible', 'in', 'change', 'echo', 'references', 'frame_inputs'])


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def load(path):
    def unique(pairs):
        check(len(dict(pairs)) == len(pairs), 'JSON 键重复')
        return dict(pairs)
    f = Path(path)
    check(not f.is_symlink() and f.is_file(), '只读本地非链接文件：' + str(f))
    data = json.loads(f.read_text(encoding='utf-8-sig'), object_pairs_hook=unique)
    check(isinstance(data, dict), '根必须是 JSON 对象')
    return data


def dump(value):
    return json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n'


def text(value):
    return isinstance(value, str) and value.strip() and not re.search(r'[\x00-\x1f@]', value)


def words(obj, names):
    for key in names.split():
        check(text(obj.get(key)), key + ' 缺失或不是单行正文（@ 留给参考图）')


def pos(x):
    return type(x) is int and x > 0


def facts(obj, cast):
    check(set(obj) == set(FACTS) and set(obj['damage']) == set(cast), '状态四栏或损伤名单不符')
    for key in FACTS:
        check(isinstance(obj[key], dict), key + ' 应为对象')
        for name, v in obj[key].items():
            check(text(name), '状态名为空')
            if key == 'damage':
                check(isinstance(v, list) and all(map(text, v)) and len(v) == len(set(v)), '损伤应为不重复列表')
            else:
                check(text(v), name + ' 缺少状态')
    check(not obj['open'].keys() & obj['paid'].keys(), '线索不能同时待解和已解')


def check_card(c):
    words(c, 'series project_id director world lead last_image')
    check(c['schema'] == 'rain-card/1' and pos(c['episode']) and pos(c['version'])
          and c['lead'] in c['closing']['open'] and c['director'] in DIRECTIONS, '不是有效续集卡')
    facts(c['closing'], c['characters'])
    for character in c['characters'].values():
        words(character, 'anchor voice')


def start(p, previous):
    words(p, 'series title project_id director world lead pilot')
    check(pos(p['version']) and pos(p['episode']) and pos(p['duration_s']), '版本、集数、总秒数须为正整数')
    check(p['director'] in DIRECTIONS and p['characters'] and '旁白' not in p['characters'], '导演方向或角色表不符')
    for role in p['characters'].values():
        words(role, 'anchor voice')
    state = copy.deepcopy(p['opening'])
    facts(state, p['characters'])
    if p['episode'] == 1:
        check(not previous and 'previous' not in p, '首集不接前卡')
    else:
        check(previous, '续集必须提供 --previous 上集/next.json')
        c = load(previous)
        check_card(c)
        check(p['series'] == c['series'] and c['episode'] + 1 == p['episode']
              and p['project_id'] != c['project_id'] and p['previous'] == {k: c[k] for k in ('project_id', 'version')}, '前卡集数、系列或版本错误')
        check(p['world'] == c['world'] and all(p['characters'].get(k) == v for k, v in c['characters'].items()), '跨集世界规则、外形或声音漂移')
        for field in FACTS:
            check(all(state[field].get(k) == v for k, v in c['closing'][field].items()), '跨集状态未承接：' + field)
        check(all(state[k] == c['closing'][k] for k in ('open', 'paid')), '不得跳过埋线或回收')
        check(c['lead'] in p['shots'][0].get('echo', []) or c['lead'] in p['shots'][0]['change'].get('paid', {}), '续集首镜须回应或回收上集钩子')
    return state


def continuity(s, state):
    check(set(s['in']) == {'damage', 'props'}, '入镜状态只含 damage 和 props')
    for key in ('damage', 'props'):
        check(s['in'][key] == state[key], '入镜不连续 ' + key + '；应为 ' + str(state[key]))
    visible = s['visible']
    check(isinstance(visible, list) and set(visible) <= state['props'].keys(), '未登记道具')
    d = s['change']
    check(isinstance(d, dict) and set(d) <= {*FACTS, 'evidence'}, '未知状态操作')
    if d:
        words(d, 'evidence')
        check(any(d.get(k) for k in FACTS), '缺变更项')
    for who, wound in d.get('damage', {}).items():
        check(who in s['cast'] and wound not in state['damage'][who], '损伤须可见、不能重复')
        state['damage'][who].append(wound)
    for prop, value in d.get('props', {}).items():
        check(prop in visible and value != state['props'][prop], '道具变化要入画且不同于原状态')
        state['props'][prop] = value
    for k, value in d.get('paid', {}).items():
        check(k in state['open'], '未埋先收或二次回收：' + k)
        del state['open'][k]
        state['paid'][k] = value
    for k, value in d.get('open', {}).items():
        check(k not in state['open'] and k not in state['paid'], '线索编号不可重用：' + k)
        state['open'][k] = value
    check(isinstance(s.get('echo', []), list) and set(s.get('echo', [])) <= state['open'].keys(), '照应了不存在的悬念')
    facts(state, s['in']['damage'])


def voices(s, offset, timeline, seen):
    check(isinstance(s['lines'], list), '无台词也须写 lines: []')
    for cue in s['lines']:
        words(cue, 'speaker text idea')
        a, b, speaker = cue['start_ms'], cue['end_ms'], cue['speaker']
        check(type(a) is type(b) is int and 0 <= a < b <= s['duration_s'] * 1000, '音轨时间越界')
        vo = speaker == '旁白'
        check(vo or speaker in s['cast'], '说话人未列入本镜表演表')
        if timeline:
            last = timeline[-1]
            gap = 500 if vo != (last['speaker'] == '旁白') else 0
            check(offset + a - last['end_ms'] >= gap, '台词逆序/重叠或对白旁白间隔不足500ms（含跨镜）')
        normalized = re.sub(r'[^\w]', '', cue['text']).lower()
        check(normalized and (not vo or len(normalized) * 1000 <= (b-a)*3), '空白台词或旁白超过每秒3个文字字符')
        for token in (('text', normalized), ('idea', cue['idea'])):
            check(seen.setdefault(token, vo) == vo, '旁白与对白重复文字或信息点')
        timeline.append(dict(cue, shot_id=s['id'], start_ms=offset+a, end_ms=offset+b))


def materials(s, base):
    def local(path):
        check(text(path) and '://' not in path, '参考图只接受本地文件')
        f = base / path
        check(f.suffix.lower() in ('.jpg', '.jpeg', '.png') and not f.is_symlink() and f.is_file()
              and 0 < f.stat().st_size <= 30 * 1024**2, '参考图缺失或不符：' + str(f))
        return str(f.resolve())
    refs, frames = s.get('references', []), s.get('frame_inputs', {})
    check(isinstance(refs, list) and isinstance(frames, dict), '参考栏类型错误')
    if s['route'] == 'multi_reference':
        check(1 <= len(refs) <= 9 and not frames, '多参考须1至9图，不混首尾帧')
        for r in refs:
            words(r, 'role')
            check(re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]{0,63}', r['id']), '非法参考标识')
            r['local_path'] = local(r['local_path'])
        for k in ('id', 'role', 'local_path'):
            check(len({r[k] for r in refs}) == len(refs), '多参考重复：' + k)
    elif s['route'] == 'first_last_frame':
        check(not refs and 'first_id' in frames and set(frames) <= {'first_id', 'last_id'}, '需首帧，不混多参考')
        for name in frames:
            frames[name] = local(frames[name])
    else:
        check(s['route'] == 'text_video' and not refs and not frames, '纯文生不能夹带图片或路由错误')


def prompt(p, s, first, last):
    rows = ['@' + r['id'] + ' ' + r['role'] for r in s.get('references', [])]
    rows.extend(['单一连续电影画面，不出现参考板、拼格或分屏。半写实3D末日科幻，低饱和旧工业质感，体积光中有细尘。',
                 DIRECTIONS[p['director']] + '。' + p['world'], s['place'] + '。' + s['camera']])
    if first:
        rows.append('开场' + str(p['hook']['at_s']) + '秒内：' + p['hook']['image'])
    for who, acting in s['cast'].items():
        rows.append(who + '：' + p['characters'][who]['anchor'] + '。' + '；'.join(s['in']['damage'][who]))
        rows.append('表演：' + '，'.join(acting[k] for k in ('cause', 'face', 'body')))
    for prop in s['visible']:
        rows.append('入镜时' + prop + '：' + s['in']['props'][prop])
    rows.extend([s['action'], s['space']])
    if s['change']:
        rows.append('须看清：' + s['change']['evidence'])
    if last:
        rows.append('末尾留白' + str(p['tail_s']) + '秒，渐暗。')
    rows.append('不加字幕、水印、配乐、旁白或口播；保持惯性，无瞬移，无凭空复原。')
    return '\n'.join(rows)


def validate(p, base, previous):
    shots = p['shots']
    check(isinstance(shots, list) and shots, '请先完成分镜')
    state = start(p, previous)
    words(p['hook'], 'image')
    check(pos(p['hook']['at_s']) and p['hook']['at_s'] <= 3, '首钩须在前3秒')
    ids, timeline, seen, warnings, offset = set(), [], {}, [], 0
    for s in shots:
        sid = s['id']
        try:
            check(re.fullmatch(r'S[0-9]{2,5}', sid) and sid not in ids and pos(s['version']), '镜号或镜版错误')
            ids.add(sid)
            check(set(s) <= FIELDS | {'id', 'version'}, '未识别镜头字段')
            words(s, WORDS)
            seconds = s['duration_s']
            check(pos(seconds) and 3 <= seconds <= 45 and s['kind'] in PACE, '时长或节拍类型错误')
            lo, hi = PACE[s['kind']]
            if not lo <= seconds <= hi:
                warnings.append(f'{sid} {s["kind"]}建议{lo}–{hi}秒，请复核节奏')
            check(isinstance(s['cast'], dict) and s['cast'].keys() <= p['characters'].keys(), '角色未登记')
            check(s['kind'] != '空镜' or not s['cast'], '空镜不可出现角色')
            for acting in s['cast'].values():
                words(acting, 'cause face body tone')
            continuity(s, state)
            voices(s, offset, timeline, seen)
            materials(s, base)
            offset += seconds * 1000
        except (KeyError, TypeError, AttributeError, ValueError) as e:
            raise ValueError(f'{sid}：{e}') from None
    tail = p['tail_s']
    check(pos(tail) and 3 <= tail <= min(5, shots[-1]['duration_s']) and
          (not timeline or timeline[-1]['end_ms'] <= offset-tail*1000), '末镜须留3至5秒无台词空间')
    check(offset == p['duration_s'] * 1000 and p['pilot'] in ids, '总时长或指定试镜不符')
    end = shots[-1]
    check(p['lead'] in state['open'] and (p['lead'] in end.get('echo', []) or p['lead'] in end['change'].get('open', {})), '末镜未带出待解线索')
    card = {k: p[k] for k in ('series', 'episode', 'project_id', 'version', 'director', 'world', 'characters', 'lead')}
    card.update(schema='rain-card/1', closing=state, last_image=end['action'], human_qc='not_run')
    return card, timeline, warnings


def revise(p, s, patch):
    check(patch.keys() <= FIELDS, '只替换镜头业务字段，不接受镜号、版本或项目补丁')
    fields = sorted(k for k in patch if s.get(k) != patch[k])
    check(fields, '无变更')
    i = p['shots'].index(s)
    old = copy.deepcopy(s)
    s.update(patch)
    s['version'] += 1
    p['version'] += 1
    p['duration_s'] += s['duration_s'] - old['duration_s']
    def touches(shot):
        change = shot['change']
        return set(shot['cast']) | set(shot['visible']) | set(shot.get('echo', [])) | set(change.get('open', {})) | set(change.get('paid', {}))
    affected = touches(old) | touches(s)
    rest = p['shots'][i+1:]
    return {'changed': fields, 'shot': s['id'], 'previous_shot_version': old['version'],
            'check_cuts': [x['id'] for x in p['shots'][max(0, i-1):i+2] if x != s],
            'check_shared_anchors': {x['id']: sorted(affected & touches(x)) for x in rest if affected & touches(x)},
            'retime_audio_subtitles': [x['id'] for x in rest] if 'duration_s' in fields else [],
            'recheck_voice': bool(set(fields) & {'duration_s', 'cast', 'lines', 'sound'}),
            'review': '保留旧版；仅交接本镜。新版本必须重导续集卡并复核下集，不继承旧授权或验收。'}


def export(p, s, base, out, card, timeline, warnings, impact):
    sid = s['id']
    body = prompt(p, s, s is p['shots'][0], s is p['shots'][-1])
    task = dict(shot_id=sid, shot_version=s['version'], route=s['route'], duration_s=s['duration_s'],
                resolution='1080p', mode='director', aspect_ratio='16:9', prompt=body,
                references=s.get('references', []), frame_inputs=s.get('frame_inputs', {}))
    handoff = dict(project_id=p['project_id'], project_version=p['version'], project_directory=str(base),
                   tasks=[task], plan_only=True, generation_tasks=0, network_requests=0, warnings=warnings)
    board = [f"# {p['series']} · 第{p['episode']}集 {p['title']} v{p['version']}",
             f"{p['director']} / {p['duration_s']}秒；仅交接 {sid}，未生成、未验收。", *warnings]
    offset = 0
    for x in p['shots']:
        end = offset + x['duration_s']
        board.extend([f"## {x['id']} v{x['version']} · {offset}–{end}s · {x['source']} · {x['beat']}",
                      f"{x['place']} / {x['camera']}。{x['action']}。{x['space']}。转场：{x['cut']}",
                      '声音设计（非生成参数）：' + x['sound']])
        if x['change']:
            board.append('状态证据：' + x['change']['evidence'])
        if x.get('echo'):
            board.append('照应：' + '、'.join(x['echo']))
        for name, a in x['cast'].items():
            board.append(name + '：' + ' → '.join(a[k] for k in ('cause', 'face', 'body', 'tone')))
        for cue in x['lines']:
            board.append(f"- {cue['start_ms']}–{cue['end_ms']}ms（镜内） {cue['speaker']}：{cue['text']}")
        board.append('验收：□ 原意与线索 □ 角色和轴线 □ 损伤与持物 □ 声画与留白。记录：____')
        offset = end
    board.append('续集待答：' + card['closing']['open'][card['lead']])
    files = {'storyboard.md': '\n\n'.join(board) + '\n', 'project.json': dump(p), 'lines.json': dump(timeline),
             'next.json': dump(card), 'execution-handoff.json': dump(handoff), sid + '.txt': body}
    if impact:
        files['impact.json'] = dump(impact)
    out.mkdir(parents=True, exist_ok=False)
    for name, content in files.items():
        with (out / name).open('x', encoding='utf-8') as f:
            f.write(content)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='cmd', required=True)
    for name in ('validate', 'export', 'revise', 'next'):
        q = sub.add_parser(name)
        q.add_argument('file', type=Path, help='next 读取上集 next.json，其余读取项目 JSON')
        if name != 'next':
            q.add_argument('--previous', help='续集必传上集 next.json')
        if name != 'validate':
            q.add_argument('--out', type=Path, required=True, help='next 用新文件，其余用新目录')
        if name in ('export', 'revise'):
            q.add_argument('--shot', required=name == 'revise')
        if name == 'revise':
            q.add_argument('--patch', required=True)
    args = parser.parse_args()
    p = load(args.file)
    base = args.file.resolve().parent
    if args.cmd == 'next':
        check_card(p)
        draft = {k: p[k] for k in ('series', 'director', 'world', 'characters')}
        draft.update(episode=p['episode']+1, project_id='', version=1, opening=p['closing'],
                     previous={k: p[k] for k in ('project_id', 'version')}, title='', lead='', duration_s=0,
                     pilot='S01', tail_s=3, hook={'at_s': 2, 'image': ''}, shots=[])
        with args.out.open('x', encoding='utf-8') as f:
            f.write(dump(draft))
        return {'status': 'draft', 'respond_to': p['lead'], 'last_image': p['last_image']}
    card, lines, warnings = validate(p, base, args.previous)
    result = dict(status='valid', shots=len(p['shots']), duration_s=p['duration_s'], warnings=warnings,
                  generation_tasks=0, network_requests=0, human_qc='not_run')
    if args.cmd == 'validate':
        return result
    sid = args.shot or p['pilot']
    s = next((x for x in p['shots'] if x['id'] == sid), None)
    check(s, '镜号不存在：' + sid)
    impact = None
    if args.cmd == 'revise':
        impact = revise(p, s, load(args.patch))
        card, lines, warnings = validate(p, base, args.previous)
    export(p, s, base, args.out, card, lines, warnings, impact)
    return dict(result, status='plan_only', shot=sid, duration_s=p['duration_s'], warnings=warnings,
                shot_version=s['version'], out=str(args.out), impact=impact)


if __name__ == '__main__':
    try:
        print(dump(main()), end='')
    except (ValueError, TypeError, KeyError, AttributeError, OSError, IndexError) as exc:
        sys.exit('未通过：' + str(exc))
