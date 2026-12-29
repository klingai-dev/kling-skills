"""Approved local hard-cut assembly, no stretching/cropping or hidden upscaling."""
import argparse
import json
import tempfile
import time
from pathlib import Path
import sys

import jobs
import media
import workflow


def plan(project):
    workflow.gate(project, 'assembly')
    spec = project['brief']['spec']
    if spec.get('dynamic_range', 'sdr') != 'sdr':
        raise ValueError('本地装配仅实现SDR；HDR保真需另外核对工具链。')
    timeline = project['timeline']
    if timeline.get('transition') != 'cut':
        raise ValueError('本入口仅实现硬切；短淡化须另用经确认的宿主工具。')
    sound = timeline.get('sound')
    if sound not in ('environment', 'original', 'silent') or sound != project['brief']['sound']:
        raise ValueError('时间线声音须与已确认简报一致。')
    clips = []
    for item in timeline['items']:
        asset = project['assets'][item['shot_id']]['video']
        info = media.probe(asset['file'], decode=True)
        if info.get('color_transfer') in ('16', '18', 'smpte2084', 'arib-std-b67'):
            raise ValueError('HDR源不进入SDR默认转码；请另行确认保真或色调映射方案。')
        if (info['width'], info['height']) != (spec['width'], spec['height']):
            raise ValueError('源镜头尺寸与交付不符；不自动裁切、拉伸或超分。先确认调整方案。')
        start, end = float(item.get('in', 0)), float(item.get('out', info['duration']))
        if not 0 <= start < end <= info['duration'] + 0.01:
            raise ValueError('剪辑入出点超出实际媒体时长。')
        if sound != 'silent' and not info['audio_streams']:
            raise ValueError('保留原轨的镜头缺少音轨；不自动生成或添加静音，先确认声音方案。')
        clips.append({'shot_id': item['shot_id'], 'file': asset['file'], 'sha256': info['sha256'],
                      'in': start, 'out': end, 'seconds': end - start})
    return {'clips': clips, 'spec': spec, 'sound': sound, 'duration': sum(c['seconds'] for c in clips),
            'fingerprint': workflow.token(project, 'continuity')}


def assemble(project_path, output, approved=False):
    project_path, output = Path(project_path).resolve(), Path(output).resolve()
    project = workflow.read(project_path)
    manifest = plan(project)
    if not approved:
        return {'status': 'awaiting_local_assembly_confirmation', 'generation_tasks': 0,
                'plan': manifest, 'output': str(output)}
    if output.exists() or output.is_symlink() or output == project_path:
        raise ValueError('输出已存在或覆盖制作记录；使用新版本文件名。')
    if output.suffix.lower() != '.mp4':
        raise ValueError('本入口交付MP4。')
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.palace-edit-', dir=output.parent) as directory:
        directory = Path(directory)
        normalized = []
        for i, clip in enumerate(manifest['clips']):
            path = directory / f'clip-{i:03d}.mp4'
            args = ['-ss', str(clip['in']), '-i', clip['file'], '-t', str(clip['seconds']),
                    '-map', '0:v:0', '-vf', f"fps={manifest['spec']['fps']}",
                    '-c:v', 'libx264', '-crf', '18', '-pix_fmt', 'yuv420p']
            args += ['-an'] if manifest['sound'] == 'silent' else ['-map', '0:a:0', '-c:a', 'aac', '-ar', '48000', '-ac', '2']
            media.run_ffmpeg([*args, '-n', str(path)])
            normalized.append(path)
        listing = directory / 'concat.txt'
        listing.write_text(''.join(f"file '{path.name}'\n" for path in normalized), encoding='utf-8')
        final = directory / 'final.mp4'
        media.run_ffmpeg(['-f', 'concat', '-safe', '1', '-i', str(listing), '-c', 'copy',
                          '-movflags', '+faststart', '-n', str(final)])
        info = media.probe(final, decode=True)
        spec = manifest['spec']
        if (info['width'], info['height']) != (spec['width'], spec['height']) or abs(info['fps'] - spec['fps']) > 0.02:
            raise ValueError('导出尺寸或帧率未通过技术验收。')
        if abs(info['duration'] - manifest['duration']) > 0.2:
            raise ValueError('导出时长与剪辑计划不符。')
        if manifest['sound'] == 'silent' and info['audio_streams']:
            raise ValueError('静音导出仍有音轨。')
        if manifest['sound'] != 'silent' and not info['audio_streams']:
            raise ValueError('原轨导出缺音轨。')
        if workflow.token(workflow.read(project_path), 'continuity') != manifest['fingerprint']:
            raise ValueError('制作记录在剪辑期间变更；停止发布。')
        media.publish(final, output)
    info.update(file=str(output), status='technical_pass_final_viewing_pending',
                plan=manifest, exported_ms=time.time_ns() // 1_000_000)
    with jobs.state_lock(project_path):
        project = workflow.read(project_path)
        project.setdefault('exports', []).append(info)
        jobs.save(project_path, project)
    return {'status': info['status'], 'file': str(output), 'media': info, 'generation_tasks': 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project', required=True)
    parser.add_argument('--output', required=True)
    parser.add_argument('--assemble-approved', action='store_true', help='用户确认本次时间线、本地转码和声音路线后执行')
    args = parser.parse_args()
    print(json.dumps(assemble(args.project, args.output, args.assemble_approved), ensure_ascii=False))


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, KeyError, TypeError) as exc:
        sys.exit(str(exc))
