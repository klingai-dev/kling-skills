# Modified 2026-12-29: FFmpeg full decode without ffprobe; local-only protocols and mute copies.
"""Real local media inspection. No network or paid generation; absence of ffprobe is not a pass."""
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
        raise ValueError("本地媒体完整解码需要预置 FFmpeg 或 imageio-ffmpeg（见 requirements.txt）。") from None


def run(args, timeout=600, cwd=None):
    p = subprocess.run([exe(), *args], stdin=subprocess.DEVNULL, capture_output=True,
                       timeout=timeout, cwd=cwd)
    if p.returncode:
        raise ValueError("媒体解码失败，请核对媒体与已确认规格。")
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
    stderr = run(["-hide_banner", "-nostdin", "-xerror", "-protocol_whitelist", "file,pipe", "-i", str(path), "-map", "0:v:0", "-map", "0:a?",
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
            "decoded": True, "inspection_tool": "ffmpeg_full_decode_not_ffprobe", "file_sha256": sha(path)}


def audio_info(filename):
    """Duration and decodability of a local audio file."""
    path = Path(filename)
    if not path.is_file() or path.is_symlink() or not 0 < path.stat().st_size <= 2 * 1024**3:
        raise ValueError("音频须为非链接、2GB以内的可读本地文件。")
    stderr = run(["-hide_banner", "-nostdin", "-xerror", "-protocol_whitelist", "file,pipe", "-i", str(path), "-map", "0:a:0", "-f", "null", "-"], 300)
    inputs = stderr.split("Output #", 1)[0]
    dur = re.search(r"Duration: (\d+):(\d+):(\d+(?:\.\d+)?)", inputs)
    if not dur or "Audio:" not in inputs or "error while" in stderr.lower():
        raise ValueError("无法读取音频时长或完整解码。")
    hours, minutes, seconds = map(float, dur.groups())
    return {"duration": hours * 3600 + minutes * 60 + seconds, "decoded": True, "file_sha256": sha(path)}


def mute(filename, output):
    """Explicit local action; copy video to a new file and remove every audio stream."""
    import os
    import tempfile
    path, target = Path(filename), Path(output).absolute()
    before = probe(path)
    import account
    if (target.suffix.lower() not in ('.mp4', '.mov', '.m4v') or target.exists() or target.is_symlink()
            or target.resolve() == path.resolve() or account.config_dir() in target.resolve().parents):
        raise ValueError("静音副本须为新MP4/MOV/M4V，不得覆盖原片/已有目标或写入授权目录。")
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".kling-mute-", dir=target.parent) as work:
        temp = Path(work) / ("muted" + (target.suffix or ".mp4"))
        run(["-hide_banner", "-nostdin", "-xerror", "-protocol_whitelist", "file,pipe", "-i", str(path),
             "-map", "0:v:0", "-c:v", "copy", "-an", str(temp)])
        measured = probe(temp)
        if measured["has_audio"]:
            raise ValueError("静音副本仍有音轨，未发布。")
        try:
            os.link(temp, target)
        except FileExistsError:
            raise ValueError("静音期间目标已存在，未覆盖。") from None
    return {"action": "local_mute", "generation_tasks": 0, "file": str(target),
            "measured": measured, "original_sha256": before["file_sha256"], "visual_qc": "not_run"}
