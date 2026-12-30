"""Check the opening frames of a downloaded Kling 4.5 video and trim a flashing reference sheet.
Local only: no network, no model, no automatic judgement of the cut point. Python 3.9+ with FFmpeg."""
import argparse, json, os, re, statistics, subprocess, sys, tempfile
from pathlib import Path
import media

SHOW = re.compile(r'Parsed_showinfo.*?\bn:\s*(\d+)\s+pts:\s*-?\d+\s+pts_time:(-?[\d.]+)')
THUMB = (64, 36)
MATCH = 8.0

def _check_new(path):
    p = Path(path)
    if p.exists() or p.is_symlink():
        raise ValueError('目标已存在，不覆盖：' + str(p))
    return p

def _read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))

def _thumb(path):
    w, h = THUMB
    proc = subprocess.run([media.exe(), '-hide_banner', '-nostdin', '-protocol_whitelist', 'file,pipe', '-i', str(path),
                           '-map', '0:v:0', '-frames:v', '1', '-vf', f'scale={w}:{h}:flags=area', '-pix_fmt', 'rgb24',
                           '-f', 'rawvideo', 'pipe:1'], stdin=subprocess.DEVNULL, capture_output=True, timeout=120)
    if proc.returncode or len(proc.stdout) != w * h * 3:
        raise ValueError('无法读取比对帧：' + str(path))
    return proc.stdout

def _mad(a, b):
    return sum(abs(x - y) for x, y in zip(a, b)) / len(a)

def inspect(source, folder, count=12):
    src = Path(source).absolute()
    if src.suffix.lower() not in {'.mp4', '.mov', '.m4v'}:
        raise ValueError('仅处理本地 MP4/MOV/M4V。')
    m = media.probe(src)
    d = _check_new(folder); d.mkdir(parents=True)
    stderr = media.run(['-hide_banner', '-nostdin', '-n', '-protocol_whitelist', 'file,pipe', '-i', str(src), '-map', '0:v:0', '-an',
                        '-vf', 'showinfo', '-frames:v', str(count), '-fps_mode', 'passthrough', str((d / 'frame_%02d.png').absolute())])
    parsed = [(int(n), float(t)) for n, t in SHOW.findall(stderr)]
    files = sorted(d.glob('frame_*.png'))
    if not files:
        raise ValueError('未能抽出开头画面，请检查素材。')
    frames = []
    for i, f in enumerate(files):
        n, t = parsed[i] if i < len(parsed) else (i, round(i / max(1.0, m['fps']), 6))
        frames.append(dict(n=n, pts_time=t, file=f.name, sha256=media.sha(f)))
    if m['file_sha256'] != media.sha(src):
        raise ValueError('原片在检查期间发生变化，请重新核对。')
    data = dict(source=m, frames_checked=len(frames), frames=frames, visual_qc='not_run', generation_tasks=0,
                note='按原始顺序抽出的开头画面；切点须逐张查看后确认，工具不自动判断。')
    (d / 'frames.json').write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf8')
    return data

def _extract_sets(trimmed, outdir, clean_png, prev_png):
    checks = []
    sets = [('normal', []), ('ignore_editlist', ['-ignore_editlist', '1'])]
    ref = _thumb(clean_png)
    prev = _thumb(prev_png) if prev_png else None
    for name, extra in sets:
        pattern = (outdir / ('check_%02d.png' if name == 'normal' else 'check_raw_%02d.png')).absolute()
        media.run(['-hide_banner', '-nostdin', '-n', '-protocol_whitelist', 'file,pipe', *extra, '-i', str(trimmed), '-map', '0:v:0', '-an',
                   '-frames:v', '5', '-fps_mode', 'passthrough', str(pattern)])
        files = sorted(outdir.glob('check_[0-9][0-9].png' if name == 'normal' else 'check_raw_*.png'))
        if not files:
            checks.append(dict(name=name + '_frames', passed=False, detail='未抽出画面'))
            continue
        first = _thumb(files[0])
        diff = _mad(first, ref)
        detail = f'首帧与所确认的干净帧平均像素差 {diff:.2f}/255（上限 {MATCH}）'
        if prev is not None:
            detail += f'；与前一帧的差值 {_mad(first, prev):.2f}'
        checks.append(dict(name=name + '_starts_at_clean_frame', passed=diff <= MATCH, detail=detail, frames=[f.name for f in files]))
        bad = []
        for f in files:
            px = _thumb(f)
            mean = sum(px) / len(px)
            sd = statistics.pstdev(px)
            if mean < 4 and sd < 3:
                bad.append(f.name)
        checks.append(dict(name=name + '_no_black_frames', passed=not bad, detail='黑帧：' + ('、'.join(bad) if bad else '无')))
    return checks

def verify(original, trimmed, clean, inspect_dir, outdir, t=None):
    original, trimmed = Path(original).absolute(), Path(trimmed).absolute()
    meta = _read(Path(inspect_dir) / 'frames.json')
    if media.sha(original) != meta['source']['file_sha256']:
        raise ValueError('原片与检查记录不一致，请重新检查。')
    frames = {f['n']: f for f in meta['frames']}
    if clean not in frames:
        raise ValueError('所确认的干净帧不在已检查范围内，请扩大抽帧范围。')
    if t is None:
        t = frames[clean]['pts_time'] - frames[0]['pts_time']
    d = _check_new(outdir); d.mkdir(parents=True)
    clean_png = Path(inspect_dir) / frames[clean]['file']
    prev_png = Path(inspect_dir) / frames[clean - 1]['file'] if clean > 0 and clean - 1 in frames else None
    checks = _extract_sets(trimmed, d, clean_png, prev_png)
    before = media.probe(original); after = media.probe(trimmed)
    expected = before['duration'] - max(0.0, t)
    tolerance = max(0.15, 2.0 / max(1.0, before['fps']))
    delta = abs(after['duration'] - expected)
    checks.append(dict(name='duration', passed=delta <= tolerance,
                       detail=f'原片 {before["duration"]:.3f}s，剪去 {max(0.0, t):.3f}s，应为 {expected:.3f}s，实测 {after["duration"]:.3f}s（容差 {tolerance:.3f}s）'))
    if before['has_audio']:
        try:
            a0 = media.audio_info(original)['duration']; a1 = media.audio_info(trimmed)['duration']
            ok = after['has_audio'] and abs((a0 - max(0.0, t)) - a1) <= 0.25
            detail = f'原音轨 {a0:.3f}s，剪后音轨 {a1:.3f}s，应与画面同步剪去 {max(0.0, t):.3f}s'
        except ValueError as e:
            ok, detail = False, '音轨读取失败：' + str(e)
        checks.append(dict(name='audio_sync', passed=ok, detail=detail))
    else:
        checks.append(dict(name='no_audio', passed=not after['has_audio'], detail='原片无音轨，剪后也不应有音轨'))
    passed = all(c['passed'] for c in checks)
    return dict(passed=passed, checks=checks, verification_dir=str(d), original=before, trimmed=after,
                compare=dict(before_cut=str(prev_png) if prev_png else None, first_clean=str(clean_png)))

def trim(source, inspect_dir, clean, confirmed_by, out):
    if not isinstance(confirmed_by, str) or not confirmed_by.strip():
        raise ValueError('须由用户确认实际切点，并提供确认说明后才裁剪；工具不按固定帧数猜。')
    if clean == 0:
        raise ValueError('所确认的首帧已经是干净全屏画面，无需裁剪；直接交付原片。')
    src = Path(source).absolute()
    meta = _read(Path(inspect_dir) / 'frames.json')
    if media.sha(src) != meta['source']['file_sha256']:
        raise ValueError('原片与检查记录不一致，请重新检查。')
    frames = {f['n']: f for f in meta['frames']}
    if clean not in frames or any(n not in frames for n in range(0, clean + 1)):
        raise ValueError('抽帧范围没有完整覆盖切点之前的每一帧，请扩大检查范围后重新确认。')
    x = clean
    t = frames[clean]['pts_time'] - frames[0]['pts_time']
    if t <= 0:
        t = x / max(1.0, meta['source']['fps'])
    target = _check_new(out)
    target.parent.mkdir(parents=True, exist_ok=True)
    report_path = _check_new(str(target) + '.opening.json')
    before = media.probe(src)
    with tempfile.TemporaryDirectory(prefix='.kling-open-', dir=target.parent) as work:
        temp = Path(work) / ('trimmed' + (target.suffix or '.mp4'))
        args = ['-hide_banner', '-nostdin', '-n', '-protocol_whitelist', 'file,pipe', '-i', str(src),
                '-vf', f'trim=start_frame={x},setpts=PTS-STARTPTS']
        if before['has_audio']:
            args += ['-af', f'atrim=start={t:.6f},asetpts=PTS-STARTPTS']
        args += ['-fps_mode', 'passthrough', '-c:v', 'libx264', '-crf', '18', '-preset', 'fast']
        args += ['-c:a', 'aac'] if before['has_audio'] else ['-an']
        args += [str(temp)]
        media.run(args)
        result = verify(src, temp, clean, inspect_dir, str(target) + '.verify', t)
        if not result['passed']:
            failed = '；'.join(c['name'] + '：' + c['detail'] for c in result['checks'] if not c['passed'])
            raise ValueError('裁剪后复验未通过，未交付剪辑版，原片未改动。请回原片重新确认切点并换新文件名重试。' + failed)
        try:
            os.link(temp, target)
        except FileExistsError:
            raise ValueError('裁剪期间目标已存在，未覆盖。') from None
    report = dict(action='local_opening_trim', generation_tasks=0, original=str(src), trimmed=str(target),
                  frames_removed=x, removed_seconds=round(t, 6), clean_frame_index=clean, confirmed_by=confirmed_by,
                  original_sha256=before['file_sha256'], trimmed_sha256=media.sha(target),
                  verification=result, visual_qc='not_run',
                  note='自动比对只是像素近似与时长检查；仍需人工播放确认首帧干净、过渡自然和音画同步。原片与剪辑版分开交付。')
    with report_path.open('x', encoding='utf8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    return report

def main():
    c = argparse.ArgumentParser(description=__doc__); cmd = c.add_subparsers(dest='op', required=True)
    a = cmd.add_parser('inspect'); a.add_argument('--input', required=True); a.add_argument('--out', required=True); a.add_argument('--frames', type=int, default=12)
    b = cmd.add_parser('trim'); b.add_argument('--input', required=True); b.add_argument('--inspect', required=True); b.add_argument('--clean-frame', type=int, required=True); b.add_argument('--confirmed-by', required=True); b.add_argument('--out', required=True)
    d = cmd.add_parser('verify'); d.add_argument('--input', required=True); d.add_argument('--trimmed', required=True); d.add_argument('--inspect', required=True); d.add_argument('--clean-frame', type=int, required=True); d.add_argument('--out', required=True)
    x = c.parse_args()
    try:
        if x.op == 'inspect':
            if not 1 <= x.frames <= 60: raise ValueError('抽帧数量须在1–60之间。')
            r = inspect(x.input, x.out, x.frames)
        elif x.op == 'trim':
            r = trim(x.input, x.inspect, x.clean_frame, x.confirmed_by, x.out)
        else:
            r = verify(x.input, x.trimmed, x.clean_frame, x.inspect, x.out)
        print(json.dumps(r, ensure_ascii=False))
        if x.op == 'verify' and not r['passed']: sys.exit(2)
    except (ValueError, OSError, KeyError) as e:
        sys.exit('未继续：' + str(e))

if __name__ == '__main__':
    main()
