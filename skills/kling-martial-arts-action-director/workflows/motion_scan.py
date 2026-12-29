#!/usr/bin/env python3
"""只读扫描本地视频的画面变化，输出复看时间窗；不执行视觉验收。"""
import argparse
import json
import math
import os
from pathlib import Path
import re
from statistics import median
import struct
import subprocess
import sys
import zlib

import cinema as c

FPS, LIMIT, TILES = 10, 45, 12
W, H = 384, 216
FORMATS = {'.mp4': 'mov', '.mov': 'mov', '.m4v': 'mov', '.mkv': 'matroska', '.webm': 'matroska'}


def decode(src, start, duration, count, first=None):
    # Unlike cinema.probe, do not decode the entire file. Both passes share the
    # same seek + fps grid; trim by sample index, not by a second approximate seek.
    vf = f'fps={FPS}:start_time=0:round=up,'
    if first is None:
        vf += 'scale=96:54,format=gray'
    else:
        vf += (f'trim=start_frame={first},setpts=PTS-STARTPTS,'
               f'scale={W}:{H}:force_original_aspect_ratio=decrease,'
               f'pad={W}:{H}:(ow-iw)/2:(oh-ih)/2,format=rgb24')
    cmd = [c.ffmpeg_exe(), '-hide_banner', '-nostdin', '-nostats', '-xerror',
           '-max_alloc', '134217728', '-max_pixels', '16777216', '-threads', '1',
           '-filter_threads', '1', '-protocol_whitelist', 'file', '-f', FORMATS[src.suffix.lower()],
           '-ss', f'{start:.6f}', '-t', f'{duration:.6f}', '-i', str(src), '-map', '0:V:0',
           '-an', '-vf', vf, '-frames:v', str(count), '-threads', '1', '-f', 'rawvideo', 'pipe:1']
    try:
        env = {k: os.environ[k] for k in ('PATH', 'SYSTEMROOT', 'TMPDIR') if k in os.environ}
        p = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, timeout=90, env=env)
    except subprocess.TimeoutExpired:
        raise ValueError('解码超时，请缩短扫描范围') from None
    c.require(p.returncode == 0 and p.stdout, '未解出画面，请检查容器、视频流和扫描起点')
    header = p.stderr.decode(errors='replace').split('Stream mapping:', 1)[0]
    d = re.search(r'(?m)^  Duration: (\d+):(\d+):([\d.]+)', header)
    sar = re.search(r'Video: .*?SAR (\d+):(\d+)', header)
    c.require(d and (not sar or sar[1] == sar[2]), '需可核验时长、方形像素的本地视频')
    length = int(d[1]) * 3600 + int(d[2]) * 60 + float(d[3])
    size = 96 * 54 if first is None else W * H * 3
    c.require(len(p.stdout) % size == 0, '采样帧不完整')
    return length, [p.stdout[i:i + size] for i in range(0, len(p.stdout), size)]


def changes(frames, times):
    delta = [round(sum(abs(x - y) for x, y in zip(a, b)) / len(a), 3)
             for a, b in zip(frames, frames[1:])]
    baseline = round(median(delta), 4) if delta else 0
    # A lone cut in a short window can itself dominate the median.
    threshold = round(min(64, max(24, 3 * baseline)), 3)
    low, sudden, peaks = [], [], []
    begin = 0
    for i, value in enumerate(delta + [math.inf]):  # close a trailing low run
        if value > 1:
            if i - begin >= FPS // 2:
                low.append({'start': times[begin], 'end': times[i]})
            begin = i + 1
    for i, value in enumerate(delta):
        event = {'time': times[i + 1], 'delta': value}
        if value >= threshold:
            sudden.append(event)
        elif (value > max(1, baseline) and i > 0 and i + 1 < len(delta)
              and delta[i - 1] < value >= delta[i + 1]):
            peaks.append(event)
    peaks.sort(key=lambda item: -item['delta'])
    return {'low_change': low, 'sudden_changes': sudden, 'relative_peaks': peaks[:5],
            'median_delta': baseline, 'sudden_threshold': threshold}


# 3×5 digit rows in octal: portable labels even without drawtext or system fonts.
DIGITS = dict(zip('0123456789:. ', ('75557', '26227', '71747', '71717', '55711', '74717',
                                    '74757', '71111', '75757', '75717', '02020', '00002', '00000')))


def grid_png(images, index, columns):
    width, height = W * columns, (H + 32) * math.ceil(len(index) / columns)
    stride = width * 3 + 1  # leading PNG filter byte per row
    pixels = bytearray(stride * height)
    for i, (rgb, item) in enumerate(zip(images, index)):
        offset = (i // columns) * (H + 32) * stride + (i % columns) * W * 3 + 1
        for y in range(H):
            pos = offset + y * stride
            pixels[pos:pos + W * 3] = rgb[y * W * 3:(y + 1) * W * 3]
        minutes, ms = divmod(round(item['target_seconds'] * 1000), 60000)
        label = f'{i+1:02}  {minutes//60:02}:{minutes%60:02}:{ms//1000:02}.{ms%1000:03}'
        for x, char in enumerate(label):
            color = b'\x61\xe3\xff' if x < 2 else b'\xff\xff\xff'
            for y, mask in enumerate(DIGITS[char]):
                line = b''.join((color if int(mask) & bit else b'\0\0\0') * 4 for bit in (4, 2, 1))
                for k in range(4):
                    pos = offset + (H + 6 + y * 4 + k) * stride + (12 + x * 16) * 3
                    pixels[pos:pos + len(line)] = line

    def chunk(tag, data):
        return struct.pack('>I', len(data)) + tag + data + struct.pack('>I', zlib.crc32(tag + data))
    header = struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0)
    return b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', header) + chunk(b'IDAT', zlib.compress(pixels)) + chunk(b'IEND', b'')


def report(d):
    lines = ['# 画面变化复看索引', '',
             f"源片 {d['start']:.3f}–{d['end']:.3f} 秒，{d['sample_count']} 个采样点。所有时间均从文件头起算。",
             f"聚焦 {d['focus']:.3f} 秒（{d['focus_reason']}）。按行从左至右看编号和目标时间码，并回到原片连看、听检。",
             '', '![复看时间窗](focus.png)', '',
             '每秒取 10 个样本，计算相邻 96×54 灰度图像素绝对差的均值（0–255）。时间为采样目标，不是精确帧时间。',
             '低变化：差值 ≤ 1 持续至少 0.5 秒。' + ('、'.join(
                 f"{x['start']:.3f}–{x['end']:.3f} 秒" for x in d['low_change']) or '无记录。')]
    for title, key in [(f"突然变化（差值 ≥ {d['sudden_threshold']:.3f}）", 'sudden_changes'),
                       ('相对峰值（高于中位数及低变化阈值，排除突变，至多五处）', 'relative_peaks')]:
        lines.extend(['', f'## {title}'])
        lines.extend([f"- {x['time']:.3f} 秒，差值 {x['delta']:.3f}" for x in d[key]] or ['无记录。'])
    if d['sample_count'] < 2:
        lines += ['', '仅取到单个样本，无法计算帧间差。']
    lines += ['', '切镜、光照、运镜、压缩和采样重复都可能影响差值；短促或局部变化也可能漏掉。',
              '本索引仅辅助定位，不推断打击感、速度、穿模或跳轴；未执行视觉验收，未标记不等于通过。']
    return '\n'.join(lines) + '\n'


def scan(media, out, start=0., duration=LIMIT, focus=None):
    src, dest = c.local_file(media, '.'), Path(out).absolute()
    c.require(src.suffix.lower() in FORMATS and 0 < src.stat().st_size <= 2 * 1024**3,
              '仅支持不超过 2 GiB 的本地 MP4/MOV/M4V/MKV/WebM 视频')
    c.require(not dest.exists() and not any(p.is_symlink() for p in (dest, *dest.parents)), '输出须为全新非链接目录')
    c.require(math.isfinite(start) and start >= 0 and 0 < duration <= LIMIT, '起点须非负，时长须大于 0 且不超过 45 秒')
    c.require(focus is None or start <= focus < start + duration, '聚焦点须为扫描区间内的源片绝对秒')
    sha = c.file_hash(src)
    length, gray = decode(src, start, duration, math.ceil(duration * FPS))
    end = min(length, round(start + duration, 6), round(start + len(gray) / FPS, 6))
    times = [round(start + i / FPS, 6) for i in range(len(gray))]
    times = [t for t in times if t < end]
    c.require(times and (focus is None or focus < end), '起点或聚焦点超出可用画面')
    data = changes(gray[:len(times)], times)
    events = data['sudden_changes'] or data['relative_peaks']
    reason = '指定时间'
    if focus is None:
        if events:
            focus = max(events, key=lambda event: event['delta'])['time']
            reason = '最大突变' if data['sudden_changes'] else '相对峰值'
        else:
            focus, reason = (start + end) / 2, '区间中点'
    count = min(len(times), TILES)
    first = min(len(times) - count, max(0, round((focus - start) * FPS) - count // 2))
    index = [{'sample': i + 1, 'target_seconds': t} for i, t in enumerate(times[first:first + count])]
    _, rgb = decode(src, start, duration, count, first)
    c.require(len(rgb) == count and c.file_hash(src) == sha, '复看画面不足或源片已变化')
    data.update(media_sha256=sha, start=start, end=end, focus=focus, focus_reason=reason,
                sample_fps=FPS, sample_count=len(times), grid='focus.png', columns=min(4, count),
                frames=index, visual_qc='not_run', network_requests=0, generation_tasks=0)
    png = grid_png(rgb, index, data['columns'])
    dest.mkdir(mode=0o700, parents=True, exist_ok=False)
    with (dest / data['grid']).open('xb') as f:
        f.write(png)
    with (dest / 'report.md').open('x', encoding='utf-8') as f:
        f.write(report(data))
    c.save_new(dest / 'scan.json', data)
    return data


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--media', required=True, help='本地 MP4/MOV/M4V/MKV/WebM')
    parser.add_argument('--out', required=True, help='全新目录')
    parser.add_argument('--start', type=float, default=0., help='源片起点秒，默认 0')
    parser.add_argument('--duration', type=float, default=LIMIT, help='扫描秒数，默认及上限 45，片尾截断')
    parser.add_argument('--focus', type=float, help='区间内的源片绝对秒，不含结束点')
    try:
        print(json.dumps(scan(**vars(parser.parse_args())), ensure_ascii=False))
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
