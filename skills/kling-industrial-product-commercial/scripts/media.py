"""Real local media inspection. No network or paid generation."""
import hashlib
import re
import shutil
import subprocess
from pathlib import Path


def exe():
    binary = shutil.which("ffmpeg")
    if binary:
        return binary
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        raise ValueError("本地媒体验收与剪辑需要预置 FFmpeg 或 imageio-ffmpeg（见 requirements.txt）。") from None


def run(args, timeout=600, cwd=None):
    p = subprocess.run([exe(), "-protocol_whitelist", "file,pipe", *args], stdin=subprocess.DEVNULL, capture_output=True,
                       timeout=timeout, cwd=cwd)
    if p.returncode:
        raise ValueError("视频解码或装配失败，请核对媒体与已确认规格。")
    return p.stderr.decode("utf-8", errors="replace")


def sha(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for b in iter(lambda: f.read(1024 * 1024), b""):
            h.update(b)
    return h.hexdigest()


def probe(filename):
    path = Path(filename)
    if not path.is_file() or path.is_symlink() or not 0 < path.stat().st_size <= 2 * 1024**3:
        raise ValueError("视频须为非链接、2GB以内的可读本地文件。")
    stderr = run(["-hide_banner", "-nostdin", "-xerror", "-err_detect", "explode", "-i", str(path), "-map", "0:v:0", "-map", "0:a?", 
                  "-f", "null", "-"], 300)
    inputs = stderr.split("Output #", 1)[0]
    if "corrupt" in stderr.lower() or "error while" in stderr.lower() or "invalid data" in stderr.lower():
        raise ValueError("无法验证视频时长、尺寸、帧率或完整解码。")
    dur = re.search(r"Duration: (\d+):(\d+):(\d+(?:\.\d+)?)", inputs)
    vline = next((l for l in inputs.splitlines() if "Video:" in l), "")
    dims = re.search(r"(?<![\w.])(\d{2,5})x(\d{2,5})(?!\d)", vline)
    fps = re.search(r"(\d+(?:\.\d+)?) fps", vline)
    if not dur or not dims or not fps:
        raise ValueError("无法验证视频时长、尺寸、帧率或完整解码。")
    hours, minutes, seconds = map(float, dur.groups())
    return {"duration": hours * 3600 + minutes * 60 + seconds, "width": int(dims[1]),
            "height": int(dims[2]), "fps": float(fps[1]), "has_audio": "Audio:" in inputs,
            "decoded": True, "file_sha256": sha(path)}


def audio_info(filename):
    """Duration and decodability of a local audio file."""
    path = Path(filename)
    if not path.is_file() or path.is_symlink() or not 0 < path.stat().st_size <= 2 * 1024**3:
        raise ValueError("音频须为非链接、2GB以内的可读本地文件。")
    stderr = run(["-hide_banner", "-nostdin", "-xerror", "-err_detect", "explode", "-i", str(path), "-map", "0:a:0", "-f", "null", "-"], 300)
    inputs = stderr.split("Output #", 1)[0]
    dur = re.search(r"Duration: (\d+):(\d+):(\d+(?:\.\d+)?)", inputs)
    if not dur or "Audio:" not in inputs or "error while" in stderr.lower():
        raise ValueError("无法读取音频时长或完整解码。")
    hours, minutes, seconds = map(float, dur.groups())
    return {"duration": hours * 3600 + minutes * 60 + seconds, "decoded": True, "file_sha256": sha(path)}
