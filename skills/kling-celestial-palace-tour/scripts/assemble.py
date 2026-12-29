# Added 2026-12-29: compact local finishing, informed by kling-ang-lee-film assemble.py.
"""Local real MP4 concatenation; explicit silent/clip/external audio, SRT/burned subtitles, PNG cover.
No network, generation, music creation, lipsync, automatic alignment, transitions or overwrite.
"""
import argparse
import json
import math
import os
import sys
import tempfile
from pathlib import Path

import media


def num(value, name, low=0, high=86400):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not low <= value <= high:
        raise ValueError(f"{name}须为范围{low}–{high}内的有限数字。")
    return float(value)


def fields(obj, allowed, label):
    if not isinstance(obj, dict) or set(obj) - set(allowed):
        raise ValueError(f"{label}不是对象或含未实现字段；不静默忽略。")


def local_file(raw, base):
    if not isinstance(raw, str) or not raw.strip() or '://' in raw:
        raise ValueError("输入须为本地文件路径。")
    path = Path(raw)
    path = path if path.is_absolute() else base / path
    if path.is_symlink() or not path.is_file():
        raise ValueError("输入文件不存在或为符号链接。")
    return path.resolve()


def load_plan(filename):
    source = Path(filename)
    if source.is_symlink() or not source.is_file():
        raise ValueError("时间线须为实际本地JSON文件。")
    plan = json.loads(source.read_text(encoding='utf-8-sig'))
    fields(plan, ('width', 'height', 'fps', 'segments', 'audio_mode', 'audio', 'subtitles'), '时间线')
    base = source.resolve().parent
    width, height, fps = plan.get('width'), plan.get('height'), plan.get('fps', 24)
    if any(type(v) is not int or v % 2 or not 240 <= v <= 3840 for v in (width, height)):
        raise ValueError("width/height须为240–3840的偶数像素；本地规格不代表模型原生输出。")
    if type(fps) is not int or fps not in (24, 25, 30, 50, 60):
        raise ValueError("fps须为24/25/30/50/60。")
    raws = plan.get('segments')
    if not isinstance(raws, list) or not 1 <= len(raws) <= 100:
        raise ValueError("segments须为1–100个已存在视频段。")
    segments, end = [], 0.0
    for i, seg in enumerate(raws):
        fields(seg, ('clip', 'at', 'duration', 'source_start'), f'segments[{i}]')
        clip = local_file(seg.get('clip'), base)
        if clip.suffix.lower() not in ('.mp4', '.mov', '.m4v'):
            raise ValueError("镜头必须为MP4/MOV/M4V，不接受媒体清单或图片伪装成视频。")
        at = num(seg.get('at'), 'at')
        duration = num(seg.get('duration'), 'duration', 0.2, 3600)
        start = num(seg.get('source_start', 0), 'source_start')
        if abs(at - end) > 0.01:
            raise ValueError("segments须按顺序从0秒首尾相接，不留间隙或重叠。")
        segments.append({'clip': clip, 'at': at, 'duration': duration, 'source_start': start})
        end = at + duration
    if end > 86400:
        raise ValueError("本地时间线不能超过24小时。")
    mode = plan.get('audio_mode')
    if mode not in ('silent', 'clip', 'external'):
        raise ValueError("必须明确audio_mode=silent/clip/external，不猜测声音路线。")
    audio = None
    if mode == 'external':
        raw = plan.get('audio')
        fields(raw, ('file', 'start'), 'audio')
        audio = {'file': local_file(raw.get('file'), base), 'start': num(raw.get('start', 0), 'audio.start')}
    elif plan.get('audio') is not None:
        raise ValueError("silent/clip不接受外部audio，不擅自混音。")
    subs = plan.get('subtitles', [])
    if not isinstance(subs, list) or len(subs) > 10000:
        raise ValueError("subtitles须为不超过10000条的数组。")
    cleaned, previous = [], 0.0
    for i, sub in enumerate(subs):
        fields(sub, ('start', 'end', 'text'), f'subtitles[{i}]')
        text = sub.get('text')
        if not isinstance(text, str) or not text.strip() or len(text) > 200 or any(ord(c) < 32 and c != '\n' for c in text):
            raise ValueError("字幕须为1–200字符正文，不含异常控制字符。")
        start, stop = num(sub.get('start'), 'subtitle.start'), num(sub.get('end'), 'subtitle.end')
        if start < previous or stop - start < 0.2 or stop > end + 0.01:
            raise ValueError("字幕须按时间顺序、不重叠、每条≥0.2秒且不超时间线。")
        cleaned.append({'start': start, 'end': stop, 'text': text.strip()})
        previous = stop
    return dict(width=width, height=height, fps=fps, segments=segments, audio_mode=mode,
                audio=audio, subtitles=cleaned, total=end)


def srt_time(seconds):
    ms = round(seconds * 1000)
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f'{h:02d}:{m:02d}:{s:02d},{ms:03d}'


def srt_text(subs):
    return '\n'.join(f"{i}\n{srt_time(s['start'])} --> {srt_time(s['end'])}\n{s['text']}\n" for i, s in enumerate(subs, 1))


def output_path(raw, suffix, sources):
    path = Path(raw).absolute()
    config = Path(os.getenv('KLING_STORAGE_ROOT') or Path.home() / '.config' / 'kling').expanduser().resolve()
    if path.suffix.lower() != suffix or path.exists() or path.is_symlink() or path.resolve() in sources or config in path.resolve().parents:
        raise ValueError("输出须为指定后缀的新文件，不能覆盖任何输入/已有文件或写入授权目录。")
    return path


def publish(source, target):
    # Same filesystem: atomic create. Cross-device: exclusive create, still no overwrite.
    try:
        os.link(source, target)
    except OSError as exc:
        import errno
        if exc.errno != errno.EXDEV:
            raise
        with target.open('xb') as out, source.open('rb') as inp:
            import shutil
            shutil.copyfileobj(inp, out)


def build(plan_path, output, srt_path=None, burn=False, cover_at=None, cover_path=None):
    plan = load_plan(plan_path)
    sources = {Path(plan_path).resolve(), *(s['clip'] for s in plan['segments'])}
    if plan['audio']:
        sources.add(plan['audio']['file'])
    target = output_path(output, '.mp4', sources)
    subs, total, mode = plan['subtitles'], plan['total'], plan['audio_mode']
    if burn and not subs:
        raise ValueError("烧录字幕须有非空subtitles；缺libass会停止。")
    if srt_path and not subs:
        raise ValueError("--srt须有非空subtitles。")
    sidecar = output_path(srt_path or str(target.with_suffix('.srt')), '.srt', sources | {target.resolve()}) if subs and (not burn or srt_path) else None
    cover = None
    if cover_path is not None and cover_at is None:
        raise ValueError("--cover必须同时指定--cover-at。")
    if cover_at is not None:
        second = num(cover_at, 'cover-at', 0, total)
        if second >= total - 0.05:
            raise ValueError("cover-at须位于成片范围内且避开末尾。")
        cover = output_path(cover_path or str(target.with_name(target.stem + '-cover.png')), '.png', sources | {target.resolve(), sidecar.resolve() if sidecar else target.resolve()})
    source_info = []
    for seg in plan['segments']:
        info = media.probe(seg['clip'])
        if info['duration'] + 0.08 < seg['source_start'] + seg['duration']:
            raise ValueError("源镜头短于剪辑范围，不自动补帧/慢放。")
        if mode == 'clip' and not info['has_audio']:
            raise ValueError("clip路线每个镜头须有原音轨，不自动补静音。")
        source_info.append({'file': str(seg['clip']), **info})
    if plan['audio']:
        info = media.audio_info(plan['audio']['file'])
        if abs(info['duration'] - plan['audio']['start'] - total) > 0.25:
            raise ValueError("外部音频可用时长须与成片差≤0.25秒；不自动拉伸/补静音/对齐。")
    for path in (target, sidecar, cover):
        if path:
            path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.kling-palace-edit-', dir=target.parent) as work:
        root = Path(work)
        for i, seg in enumerate(plan['segments']):
            vf = f"scale={plan['width']}:{plan['height']}:force_original_aspect_ratio=decrease,pad={plan['width']}:{plan['height']}:(ow-iw)/2:(oh-ih)/2,fps={plan['fps']},setsar=1"
            args = ['-hide_banner', '-nostdin', '-n', '-xerror', '-protocol_whitelist', 'file,pipe', '-i', str(seg['clip']), '-ss', str(seg['source_start']), '-t', str(seg['duration']), '-map', '0:v:0', '-vf', vf]
            args += ['-map', '0:a:0', '-c:a', 'aac', '-b:a', '192k', '-ar', '48000', '-ac', '2'] if mode == 'clip' else ['-an']
            media.run(args + ['-c:v', 'libx264', '-preset', 'veryfast', '-crf', '18', '-pix_fmt', 'yuv420p', str(root / f'piece{i:04d}.mp4')], cwd=root)
        listing = root / 'segments.txt'
        listing.write_text(''.join(f"file 'piece{i:04d}.mp4'\n" for i in range(len(plan['segments']))), encoding='utf-8')
        media.run(['-hide_banner', '-nostdin', '-n', '-protocol_whitelist', 'file,pipe', '-f', 'concat', '-safe', '1', '-i', str(listing), '-c', 'copy', str(root / 'joined.mp4')], cwd=root)
        final = root / 'final.mp4'
        args = ['-hide_banner', '-nostdin', '-n', '-protocol_whitelist', 'file,pipe', '-i', str(root / 'joined.mp4')]
        if mode == 'external':
            args += ['-protocol_whitelist', 'file,pipe', '-ss', str(plan['audio']['start']), '-i', str(plan['audio']['file'])]
        args += ['-map', '0:v:0']
        if burn:
            (root / 'subs.srt').write_text(srt_text(subs), encoding='utf-8')
            args += ['-vf', "subtitles=subs.srt:force_style='FontSize=16,Outline=2,Shadow=0,Alignment=2,MarginV=24'", '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '18', '-pix_fmt', 'yuv420p']
        elif mode == 'clip':
            # AAC packet padding can shift demuxer concat timestamps. Render the explicit
            # output CFR again; this is not source stretching, audio mixing or gap filling.
            args += ['-vf', f"fps={plan['fps']}", '-c:v', 'libx264', '-preset', 'veryfast',
                     '-crf', '18', '-pix_fmt', 'yuv420p']
        else:
            args += ['-c:v', 'copy']
        if mode == 'external':
            args += ['-map', '1:a:0', '-c:a', 'aac', '-b:a', '192k', '-ar', '48000', '-ac', '2']
        elif mode == 'clip':
            args += ['-map', '0:a:0', '-c:a', 'copy']
        else:
            args += ['-an']
        media.run(args + ['-t', str(total), '-movflags', '+faststart', str(final)], cwd=root)
        measured = media.probe(final)
        if abs(measured['duration'] - total) > 0.4 or (measured['width'], measured['height']) != (plan['width'], plan['height']) or abs(measured['fps'] - plan['fps']) > 0.05 or measured['has_audio'] != (mode != 'silent'):
            raise ValueError("装配实测时长/尺寸/帧率/音轨不符，未交付。")
        if sidecar:
            (root / 'subs.srt').write_text(srt_text(subs), encoding='utf-8')
        if cover:
            media.run(['-hide_banner', '-nostdin', '-n', '-protocol_whitelist', 'file,pipe', '-ss', str(second), '-i', str(final), '-frames:v', '1', '-update', '1', str(root / 'cover.png')], cwd=root)
        # Precheck every target again. Each publish is exclusive; a racing collision is reported,
        # not deleted. Already-created outputs are retained and must be inspected by the operator.
        if any(path.exists() or path.is_symlink() for path in (target, sidecar, cover) if path):
            raise ValueError("装配期间目标已存在，停止且不覆盖。")
        publish(final, target)
        if sidecar:
            publish(root / 'subs.srt', sidecar)
        if cover:
            publish(root / 'cover.png', cover)
    return {'status': 'assembled', 'generation_tasks': 0, 'network_requests': 0, 'file': str(target),
            'measured': measured, 'file_sha256': measured['file_sha256'], 'segments': len(plan['segments']),
            'source_media': source_info, 'audio_mode': mode, 'subtitle_mode': 'burned' if burn else 'sidecar' if subs else 'none',
            'srt': str(sidecar) if sidecar else None, 'cover': str(cover) if cover else None,
            'visual_qc': 'not_run', 'audio_qc': 'not_run', 'business_plan_binding': 'not_bound'}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='action', required=True).add_parser('build')
    sub.add_argument('--plan', required=True)
    sub.add_argument('--output', required=True)
    sub.add_argument('--srt')
    sub.add_argument('--burn-subtitles', action='store_true')
    sub.add_argument('--cover-at', type=float)
    sub.add_argument('--cover')
    args = p.parse_args()
    print(json.dumps(build(args.plan, args.output, args.srt, args.burn_subtitles, args.cover_at, args.cover), ensure_ascii=False))


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, KeyError, TypeError) as exc:
        sys.exit(str(exc))
