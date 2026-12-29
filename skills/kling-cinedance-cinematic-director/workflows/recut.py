#!/usr/bin/env python3
"""已验装配的独立导演剪辑：preview 只读，render 须确认当前摘要，locate 只认新版时间线。"""
import argparse
import json
import os
from pathlib import Path
import re
import sys
import tempfile

import cinema as c
import timeedit as t


INTENTS = {'director': '导演原版', 'emotion': '情绪加强', 'suspense': '悬疑反转',
           'trailer15': '15秒预告', 'social': '社交快节奏'}
OFFLINE = dict(generation_tasks=0, network_requests=0, runtime_changed=False)
FORMAT = 'director-recut/1'


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _tracks(path, fps, duration_ms, sound, approval=None):
    """Check decoded frame clock, not merely the container duration (audio can hide short video)."""
    args = ['-protocol_whitelist', 'file,pipe', '-i', str(path), '-map', '0:v:0', '-vf', 'showinfo=checksum=0']
    if sound:
        args += ['-map', '0:a:0', '-af', 'ashowinfo']
    log = c.ffmpeg(args + ['-f', 'null', '-'])
    if approval is not None:
        tag = re.search(r'^\s*comment\s*:\s*director-recut/1:([0-9a-f]{64})\s*$', log.split('Stream mapping:', 1)[0], re.M)
        c.require(tag and tag[1] == approval, '新版视频未绑定本版方案，拒绝混用相同时长的其他版本')
    clock = re.search(r'Parsed_showinfo_[^\n]*config in time_base:\s*(\d+)/(\d+)', log)
    c.require(clock and int(clock[2]), '视频时间基不可核验')
    tick = int(clock[1]) / int(clock[2])
    frames = re.findall(r'Parsed_showinfo_[^\n]*?\] n:\s*(\d+)\s+pts:\s*(-?\d+)', log)
    # The original MKV-based assembly rounds video timestamps to milliseconds.
    c.require(len(frames) * 1000 == duration_ms * fps and all(
        int(n) == i and abs(int(pts) * tick - i / fps) <= 0.002 for i, (n, pts) in enumerate(frames)),
        '画面帧数或时标不符；不得补帧、变速或沿用不准确的接点')
    samples = 0
    if sound:
        for pts, rate, count in re.findall(r'Parsed_ashowinfo_[^\n]*?\] n:\s*\d+\s+pts:\s*(-?\d+).*?rate:(\d+) nb_samples:(\d+)', log):
            c.require(int(rate) == 48000 and abs(int(pts) - samples) <= 96, '音轨采样率或时间戳不连续，暂停剪辑')
            samples += int(count)
        c.require(duration_ms * 48 <= samples < duration_ms * 48 + 1024, '音轨不足或超出 AAC 尾包容差，禁止补齐')
    return dict(decoded_frames=len(frames), decoded_audio_samples=samples)


def _source(plan, runtime, manifest):
    path = c.local_file(plan, '.')
    p = c.read_json(path)
    rt = c.runtime_for(p, c.local_file(runtime, '.'))
    mp = c.local_file(manifest, '.')
    # Public locator checks the effective plan, *all* state/media/QC hashes, original
    # junctions, manifest time ranges, film digest + full decode. No plan-only fallback.
    src = t.locate(p, rt, path.parent, '00:00', manifest=mp)['source']
    m = c.read_json(mp)
    c.require(c.digest(m) == src['manifest_sha256'], '原版清单已变动')
    current = c.effective_plan(p, rt)
    for left, right in zip(m['shots'], m['shots'][1:]):
        edge = m['junctions'][left['id'] + '->' + right['id']]
        total = sum(rt['shots'][s['id']]['attachment']['measured']['duration'] for s in (left, right))
        c.require(edge.get('reviewer') and edge.get('reviewed_at') and all(
            edge.get(prefix + key) == row[key] for prefix, row in [('from_', left), ('to_', right)]
            for key in ('revision', 'media_sha256', 'spec_sha256')) and
            c.review_checks(edge.get('checks'), c.EDGE, total) == 'passed', '原版接点审核失效')
    film = c.local_file('film.mp4', mp.parent)
    measured = m['measured']
    fps = round(measured['fps'])
    src.update(width=measured['width'], height=measured['height'], fps=fps, audio_policy=m['audio_policy'],
               tracks=_tracks(film, fps, src['timeline_ms'], measured['has_audio']))
    return src, film, m['shots'], current, rt


def _proposal(plan, runtime, manifest, edit, directory):
    c.require(isinstance(edit, dict) and set(edit) == {'edition', 'intent', 'tradeoff', 'audio_policy', 'segments'}
              and _text(edit['edition']) and edit['intent'] in INTENTS and _text(edit['tradeoff'])
              and edit['audio_policy'] in ('mute', 'keep') and isinstance(edit['segments'], list) and edit['segments'],
              '须给版本名 edition、intent、取舍 tradeoff、音轨策略 audio_policy 和逐段 segments；不接受其他字段')
    src, film, rows, current, rt = _source(plan, runtime, manifest)
    policy = edit['audio_policy']
    c.require(policy == 'mute' or src['audio_policy'] == 'keep', '无声原版不能恢复声音，请另行原版装配')
    by_id = {s['id']: s for s in rows}
    cursor, timeline, junctions, used, included = 0, [], [], {}, set()
    for index, part in enumerate(edit['segments'], 1):
        c.require(isinstance(part, dict) and set(part) == {'shot_id', 'in_ms', 'out_ms', 'reason', 'sound_note'}
                  and _text(part['reason']) and _text(part['sound_note']), '逐段只收镜号、入出点、叙事理由和声音取舍')
        sid, a, b = part['shot_id'], part['in_ms'], part['out_ms']
        c.require(sid in by_id, '未知原镜号: ' + str(sid))
        row = by_id[sid]
        shot = c.selected(current, sid)
        length = row['end_ms'] - row['start_ms']
        c.require(type(a) is int and type(b) is int and 0 <= a < b <= length, sid + ' 镜内毫秒越界或区间为空')
        c.require(a * src['fps'] % 1000 == b * src['fps'] % 1000 == 0, sid + ' 剪点须落在整帧，不能暗中舍入')
        ranges = used.setdefault(row['media_sha256'], [])
        c.require(all(b <= lo or a >= hi for lo, hi in ranges), sid + ' 同一媒体片段重叠，禁止重复凑时长')
        ranges.append((a, b))
        included.add(sid)
        full = a == 0 and b == length
        dialogue = shot.get('dialogue', [])
        if policy == 'keep':
            c.require(rt['shots'][sid]['attachment']['measured']['has_audio'] is True, sid + ' 原镜缺音轨，不能将原版补静音当原声')
            c.require(full or not dialogue, sid + ' 含计划对白，无逐字时码；保声只能整镜取用，不能截句')
        if timeline:
            junctions.append(dict(left=index - 1, right=index, at_ms=cursor, picture='pending', sound='pending'))
        end = cursor + b - a
        timeline.append(dict(part, index=index, start_ms=cursor, end_ms=end, revision=row['revision'],
                             film_in_ms=row['start_ms'] + a, film_out_ms=row['start_ms'] + b,
                             task_id=row['task_id'], media_sha256=row['media_sha256'], spec_sha256=row['spec_sha256'],
                             planned_dialogue=dialogue, full_shot=full))
        cursor = end
    if edit['intent'] == 'director':
        c.require([s['shot_id'] for s in timeline] == list(by_id) and all(s['full_shot'] for s in timeline)
                  and policy == src['audio_policy'], '导演原版须原序全长并沿用原版声音策略')
    if edit['intent'] == 'trailer15':
        c.require(cursor == 15000, f'15秒预告须恰好15000毫秒，当前{cursor}毫秒；素材不足请换目标，不凑时长')
    omitted = [dict(shot_id=s['id'], planned_dialogue=s.get('dialogue', [])) for s in current['shots'] if s['id'] not in included]
    proposal = dict(format=FORMAT, source=src, edit=edit, intent_label=INTENTS[edit['intent']],
                    output_dir=str(directory), duration_ms=cursor, timeline=timeline, omitted_shots=omitted,
                    editing='hard_cuts_from_assembled_film', junctions=junctions,
                    review=dict(picture='pending', sound='pending', dialogue='pending', full_playback='pending'),
                    limits=['剪法与取舍来自方案；不识别剧情、台词实录或音画同步。',
                            '仅裁切已装配画面及其同步声或整版去声；不复制旧字幕，不加声、不补时。',
                            '全部接点与整片须重新人工观看和听检，技术通过不等于可交付。',
                            '新版意见只用 recut locate 和本版 timeline.json，禁套原版时间线。'], **OFFLINE)
    return proposal, film


def _encode(proposal, film, work):
    """Bound memory on reverse-order edits: independent clips, no split graph buffering a whole film."""
    fps = proposal['source']['fps']
    keep = proposal['edit']['audio_policy'] == 'keep'
    files = []
    for part in proposal['timeline']:
        name = 'clip-%04d.mov' % part['index']
        a, b = part['film_in_ms'], part['film_out_ms']
        vf = f'trim=start_frame={a * fps // 1000}:end_frame={b * fps // 1000},settb=1/{fps},setpts=N'
        args = ['-protocol_whitelist', 'file,pipe', '-i', str(film), '-map', '0:v:0', '-vf', vf,
                '-vsync', '0', '-c:v', 'libx264', '-crf', '18', '-pix_fmt', 'yuv420p', '-video_track_timescale', str(fps * 1000)]
        if keep:
            af = f'atrim=start_sample={a * 48}:end_sample={b * 48},asetpts=N/SR/TB'
            args += ['-map', '0:a:0', '-af', af, '-c:a', 'pcm_s16le']
        else:
            args += ['-an']
        c.ffmpeg(args + ['-n', str(work / name)])
        files.append("file '" + name + "'\n")
    index = work / 'clips.txt'
    index.write_text(''.join(files), encoding='ascii')
    video = work / 'cut.mp4'
    c.ffmpeg(['-protocol_whitelist', 'file,pipe', '-f', 'concat', '-safe', '1', '-i', str(index),
              '-map', '0:v:0', '-map', '0:a?', '-c:v', 'copy', '-c:a', 'aac', '-map_metadata', '-1',
              '-metadata', 'comment=' + FORMAT + ':' + c.digest(proposal), '-movflags', '+faststart', '-n', str(video)])
    return video


def _measure(video, proposal):
    m = c.probe(video)
    src, ms = proposal['source'], proposal['duration_ms']
    keep = proposal['edit']['audio_policy'] == 'keep'
    c.require(m['decoded'] is True and m['width'] == src['width'] and m['height'] == src['height']
              and abs(m['fps'] - src['fps']) < 0.1 and m['has_audio'] == keep
              and abs(m['duration'] * 1000 - ms) <= 12, '新版成片尺寸、时长、帧率或音轨不符')
    return dict(m, **_tracks(video, src['fps'], ms, keep, c.digest(proposal)))


def _target(out):
    dest = Path(out).absolute()
    c.require(not dest.exists() and not dest.is_symlink() and '..' not in dest.parts
              and not any(p.is_symlink() for p in dest.parents), '输出须为全新非链接目录，拒绝覆盖')
    return dest


def preview(plan, runtime, manifest, edit, out):
    proposal, _ = _proposal(plan, runtime, manifest, c.read_json(c.local_file(edit, '.')), _target(out))
    return dict(status='preview', confirmation_required=True, proposal_sha256=c.digest(proposal), proposal=proposal, **OFFLINE)


def render(plan, runtime, manifest, edit, out, confirm):
    c.require(isinstance(confirm, str) and c.SHA.fullmatch(confirm), '须经用户明确确认当前完整方案摘要')
    dest = _target(out)
    proposal, film = _proposal(plan, runtime, manifest, c.read_json(c.local_file(edit, '.')), dest)
    c.require(confirm == c.digest(proposal), '确认已过期或方案不符，须重新预览并获确认')
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix='.recut-') as root:
        work = Path(root)
        video = _encode(proposal, film, work)
        measured = _measure(video, proposal)
        # Reject edits to plan, active takes, input media, approval or destination during the encode.
        c.require(preview(plan, runtime, manifest, edit, dest)['proposal_sha256'] == confirm, '渲染期间输入变化，需重新预览')
        record = dict(status='rendered_pending_review', proposal=proposal, proposal_sha256=confirm,
                      measured=measured, final_human_review='required', **OFFLINE)
        c.save_new(work / 'timeline.json', record)
        dest.mkdir(exist_ok=False)
        for name in ('cut.mp4', 'timeline.json'):
            os.link(work / name, dest / name)
    return dict(record, video=str(dest / 'cut.mp4'), timeline_file=str(dest / 'timeline.json'))


def locate(plan, runtime, manifest, timeline, request):
    path = c.local_file(timeline, '.')
    obj = c.read_json(path)
    c.require(set(obj) == {'status', 'final_human_review', 'proposal', 'proposal_sha256', 'measured', *OFFLINE}
              and all(obj[k] == v for k, v in OFFLINE.items())
              and obj.get('status') == 'rendered_pending_review' and obj.get('final_human_review') == 'required',
              '请指定本版 timeline.json；原版清单或伪验收无效')
    proposal, _ = _proposal(plan, runtime, manifest, obj['proposal']['edit'], path.parent)
    c.require(c.digest(proposal) == obj['proposal_sha256'] == c.digest(obj['proposal']), '新版时间线已过期或被修改')
    video = c.local_file('cut.mp4', path.parent)
    measured = _measure(video, proposal)
    c.require(c.digest(measured) == c.digest(obj['measured']), '新版成片与时间线不符')
    selection = t.parse_request(request)
    start, end = selection['start_ms'], selection['end_ms']
    limit = proposal['duration_ms']
    c.require(start < limit and (end is None or end <= limit), '超出新版时间范围，不回退原版')
    hits = []
    for row in proposal['timeline']:
        lo, hi = row['start_ms'], row['end_ms']
        if start >= hi or (start < lo if end is None else end <= lo):
            continue
        hits.append(dict(index=row['index'], shot_id=row['shot_id'], revision=row['revision'],
                         in_ms=row['in_ms'] + max(start, lo) - lo,
                         out_ms=None if end is None else row['in_ms'] + min(end, hi) - lo))
    return dict(status='located', edition=proposal['edit']['edition'], proposal_sha256=obj['proposal_sha256'],
                cut_sha256=measured['file_sha256'], selection=selection, hits=hits, final_human_review='required', **OFFLINE)


class _Once(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, self.dest) is not None:
            parser.error(option_string + ' 只能指定一次')
        setattr(namespace, self.dest, values)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = p.add_subparsers(dest='command', required=True)
    actions = {'preview': preview, 'render': render, 'locate': locate}
    for name in actions:
        sub = commands.add_parser(name, allow_abbrev=False)
        fields = ['plan', 'runtime', 'manifest']
        fields += ['timeline', 'request'] if name == 'locate' else ['edit', 'out']
        if name == 'render':
            fields.append('confirm')
        for field in fields:
            sub.add_argument('--' + field, action=_Once, required=True)
    args = vars(p.parse_args(argv))
    try:
        result = actions[args.pop('command')](**args)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0
    except (ValueError, OSError, AttributeError, KeyError, TypeError, IndexError, OverflowError) as exc:
        print(json.dumps(dict(status='blocked', error=str(exc), **OFFLINE), ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
