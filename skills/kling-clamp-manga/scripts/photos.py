# Adapted from kling-character-builder, for local photo validation.
import base64
from pathlib import Path

def frame_dimensions(buf):
    if (buf.startswith(b"\x89PNG\r\n\x1a\n") and len(buf) >= 33
            and buf[8:16] == b"\x00\x00\x00\rIHDR"):
        return int.from_bytes(buf[16:20], "big"), int.from_bytes(buf[20:24], "big")
    if buf.startswith(b"\xff\xd8"):
        pos = 2
        while pos < len(buf) and buf[pos] == 255:
            while pos < len(buf) and buf[pos] == 255:
                pos += 1
            if pos + 3 > len(buf):
                break
            marker = buf[pos]
            pos += 1
            if marker in (0xD9, 0xDA):
                break
            if marker == 0x01 or 0xD0 <= marker <= 0xD8:
                continue
            length = int.from_bytes(buf[pos:pos + 2], "big")
            if length < 2 or pos + length > len(buf):
                break
            if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC) and length >= 8:
                return int.from_bytes(buf[pos+5:pos+7], "big"), int.from_bytes(buf[pos+3:pos+5], "big")
            pos += length
    raise ValueError("无法读取参考图尺寸，请换用有效的 PNG 或 JPEG。")


def validate_frame(data):
    w, h = frame_dimensions(data)
    if min(w, h) < 300 or 2 * max(w, h) > 5 * min(w, h):
        raise ValueError(f"输入参考图为 {w}×{h}，宽、高均需至少 300px，宽高比限 2:5 至 5:2。")


def image_value(raw):
    if "://" in raw:
        raise ValueError("请使用经授权的本地照片，转绘不接受远程地址。")
    path = Path(raw)
    if not path.is_file():
        raise ValueError("请检查照片路径，找不到本地文件。")
    if path.suffix.lower() not in {".png", ".jpg", ".jpeg"} or not 0 < path.stat().st_size <= 30 * 1024**2:
        raise ValueError("图片须为 30 MB 以内的 PNG 或 JPEG")
    data = path.read_bytes()
    if not (data.startswith(b"\x89PNG\r\n\x1a\n") or data.startswith(b"\xff\xd8\xff")):
        raise ValueError("本地素材内容不是 PNG 或 JPEG")
    w,h=frame_dimensions(data)
    validate_frame(data)
    if min(w,h)<=0 or w*h>85000000:
        raise ValueError("图片尺寸异常，请检查原文件。")
    if data.startswith(b"\x89PNG"):
        import zlib
        pos=8
        kinds=[]
        while pos+12<=len(data):
            size=int.from_bytes(data[pos:pos+4],"big")
            end=pos+size+12
            chunk=data[pos+4:pos+8]
            if end>len(data) or zlib.crc32(data[pos+4:end-4])!=int.from_bytes(data[end-4:end],"big"):
                raise ValueError("图片数据损坏，未提交。")
            kinds.append(chunk)
            pos=end
            if chunk==b"IEND":break
        if path.suffix.lower()!=".png" or b"IDAT" not in kinds or kinds[-1:]!=[b"IEND"] or pos!=len(data):
            raise ValueError("图片后缀不匹配或 PNG 不完整。")
    elif path.suffix.lower()==".png" or not data.endswith(b"\xff\xd9") or b"\xff\xda" not in data:
        raise ValueError("图片后缀不匹配或 JPEG 不完整。")
    try:
        from PIL import Image
    except ImportError:
        Image=None
    if Image is not None:
        import io
        try:
            with Image.open(io.BytesIO(data), formats=("PNG","JPEG")) as img:img.load()
        except Exception:
            raise ValueError("图片解码失败，请更换完整原图。") from None
    return base64.b64encode(data).decode("ascii")


