"""Local media probing, decode checks, and no-clobber publication."""
import hashlib
import json
import os
import shutil
import subprocess
from fractions import Fraction
from pathlib import Path


def fingerprint(path):
    path = Path(path)
    digest = hashlib.sha256()
    with path.open('rb') as src:
        for block in iter(lambda: src.read(1024 * 1024), b''):
            digest.update(block)
    return {'file': str(path.resolve()), 'bytes': path.stat().st_size, 'sha256': digest.hexdigest()}


def publish(source, target):
    source, target = Path(source), Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    # A hard link atomically refuses an existing file, including dangling symlinks.
    try:
        os.link(source, target)
    except FileExistsError as exc:
        raise ValueError('目标已存在，拒绝覆盖；请选新版本文件名。') from exc
    except OSError as exc:
        raise ValueError('无法安全发布文件；原成品未覆盖。') from exc
    source.unlink()


def ffmpeg():
    selected = os.getenv('KLING_FFMPEG') or shutil.which('ffmpeg')
    if selected:
        return selected
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError as exc:
        raise ValueError('缺少FFmpeg；先检查宿主工具，未安装时只交素材包。') from exc


def run_ffmpeg(arguments, timeout=120):
    result = subprocess.run([ffmpeg(), '-hide_banner', '-loglevel', 'error', '-nostdin', *arguments],
                            capture_output=True, timeout=timeout)
    if result.returncode:
        # Do not echo input paths or signed URLs from FFmpeg diagnostics.
        raise ValueError('本地媒体处理失败；请检查源文件、编码和工具版本。')


def probe(path, decode=False):
    path = Path(path).resolve()
    if not path.is_file() or not path.stat().st_size:
        raise ValueError('媒体文件不存在或为空。')
    if path.suffix.lower() in {'.png', '.jpg', '.jpeg'}:
        try:
            from PIL import Image
            with Image.open(path) as im:
                im.verify()
            with Image.open(path) as im:
                im.load()
                info = {'type': 'image', 'format': im.format, 'width': im.width, 'height': im.height}
        except ImportError as exc:
            raise ValueError('图片预检需要Pillow；缺依赖时暂停，不跳过解码校验。') from exc
        except Exception as exc:
            raise ValueError('图片无法完整解码。') from exc
    else:
        try:
            import av
            with av.open(str(path)) as container:
                video = next(iter(container.streams.video), None)
                audio = next(iter(container.streams.audio), None)
                duration = float(container.duration / av.time_base) if container.duration is not None else None
                info = {'type': 'video' if video else 'audio', 'format': container.format.name,
                        'duration': duration, 'audio_streams': len(container.streams.audio)}
                if video:
                    info.update(width=video.codec_context.width, height=video.codec_context.height,
                                fps=float(video.average_rate or 0), codec=video.codec_context.name,
                                color_transfer=str(video.codec_context.color_trc))
                elif not audio:
                    raise ValueError('无可用媒体流。')
                if decode:
                    count = sum(1 for _ in container.decode())
                    if not count:
                        raise ValueError('没有可解码帧。')
                    info['decoded_frames'] = count
                    if video and video.frames and count < video.frames:
                        raise ValueError('解码帧数少于容器声明，疑似截断。')
        except ImportError:
            binary = shutil.which('ffprobe')
            if not binary:
                raise ValueError('媒体探测需要PyAV或ffprobe；缺工具时暂停。')
            proc = subprocess.run([binary, '-v', 'error', '-show_streams', '-show_format', '-of', 'json', str(path)],
                                  capture_output=True, timeout=30)
            if proc.returncode:
                raise ValueError('媒体探测失败。')
            data = json.loads(proc.stdout)
            video = next((s for s in data['streams'] if s['codec_type'] == 'video'), None)
            info = {'type': 'video' if video else 'audio', 'format': data['format']['format_name'],
                    'duration': float(data['format']['duration']),
                    'audio_streams': sum(s['codec_type'] == 'audio' for s in data['streams'])}
            if video:
                info.update(width=video['width'], height=video['height'],
                            fps=float(Fraction(video.get('avg_frame_rate') or '0/1')), codec=video['codec_name'],
                            color_transfer=video.get('color_transfer', 'unknown'))
            if decode:
                run_ffmpeg(['-i', str(path), '-f', 'null', '-'])
        except Exception as exc:
            raise ValueError('媒体无法解析或解码。') from exc
    return {**fingerprint(path), **info, 'decode_checked': bool(decode or info['type'] == 'image')}
