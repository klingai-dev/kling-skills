"""Kling 4.0 / 4.5 Preview input checks; remote probes require explicit approval."""
import base64
import hashlib
import ipaddress
import re
import socket
import tempfile
from pathlib import Path
from urllib import parse, request

import media


def https_url(raw):
    uri = parse.urlsplit(raw)
    if (uri.scheme != 'https' or not uri.hostname or uri.username is not None or uri.password is not None
            or uri.fragment or any(c.isspace() for c in raw)):
        raise ValueError('素材需要无用户名密码的HTTPS媒体直链。')
    return raw


def public_url(raw):
    https_url(raw)
    uri = parse.urlsplit(raw)
    for row in socket.getaddrinfo(uri.hostname, uri.port or 443, type=socket.SOCK_STREAM):
        if not ipaddress.ip_address(row[4][0]).is_global:
            raise ValueError('远端预检拒绝本机、内网与保留地址。')


class PublicRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        public_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def remote_file(raw, limit, suffix, directory):
    public_url(raw)
    path = Path(directory) / ('source' + suffix)
    with request.build_opener(PublicRedirect()).open(raw, timeout=30) as response:
        if 'text/html' in response.headers.get('Content-Type', '').lower():
            raise ValueError('素材链接返回分享网页，不是媒体文件。')
        length = response.headers.get('Content-Length')
        if length and int(length) > limit:
            raise ValueError('远端素材超过文件大小上限。')
        size = 0
        with path.open('wb') as out:
            while True:
                block = response.read(1024 * 1024)
                if not block:
                    break
                size += len(block)
                if size > limit:
                    raise ValueError('远端素材超过文件大小上限。')
                out.write(block)
    return path


def image_check(path):
    path = Path(path)
    if not path.is_file() or not 0 < path.stat().st_size <= 30_000_000:
        raise ValueError('图片须为非空、30MB以内的PNG/JPEG。')
    info = media.probe(path, decode=True)
    if info['type'] != 'image' or info.get('format') not in {'PNG', 'JPEG'}:
        raise ValueError('图片格式必须为PNG/JPEG。')
    if min(info['width'], info['height']) < 300 or not 0.4 <= info['width'] / info['height'] <= 2.5:
        raise ValueError('图片宽高均至少300px，比例须为2:5至5:2。')
    return info


def image_value(raw, remote_approved=False, asset=None):
    if '://' in raw:
        https_url(raw)
        if not remote_approved:
            raise ValueError('远程图片尚未预检；经用户允许读取后加--remote-preflight-approved，或使用本地文件。')
        suffix = Path(parse.urlsplit(raw).path).suffix.lower()
        if suffix not in {'.png', '.jpg', '.jpeg'}:
            suffix = '.png'
        with tempfile.TemporaryDirectory() as directory:
            path = remote_file(raw, 30_000_000, suffix, directory)
            info = image_check(path)
            if asset is not None:
                asset['sha256'] = info['sha256']
        return raw
    path = Path(raw)
    if path.suffix.lower() not in {'.png', '.jpg', '.jpeg'}:
        raise ValueError('本地参考图仅支持PNG/JPEG。')
    info = image_check(path)
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != info['sha256']:
        raise ValueError('预检期间图片已变化，请重新核验。')
    if asset is not None:
        asset['sha256'] = info['sha256']
    return base64.b64encode(data).decode('ascii')


def video_info(info):
    if info.get('type') != 'video' or not 0 < info.get('bytes', 0) <= 300_000_000:
        raise ValueError('视频须为300MB以内可解码视频。')
    if not ({'mp4', 'mov'} & set(info.get('format', '').split(','))):
        raise ValueError('视频容器须为MP4/MOV。')
    width, height = info['width'], info['height']
    if not (700 <= width <= 4553 and 700 <= height <= 4553 and width * height <= 8_294_400
            and 0.4 <= width / height <= 2.5):
        raise ValueError('视频尺寸、比例或像素面积不满足可灵参考视频要求。')
    if info.get('duration') is None or not 3 <= info['duration'] <= 30 or not 24 <= info.get('fps', 0) <= 60:
        raise ValueError('参考视频须为3–30秒、24–60fps。')
    return info


def video_value(raw, remote_approved=False, asset=None):
    https_url(raw)
    if not remote_approved:
        raise ValueError('参考视频须先获准读取直链；加--remote-preflight-approved执行媒体预检，不上传至第三方。')
    suffix = Path(parse.urlsplit(raw).path).suffix.lower()
    if suffix not in {'.mp4', '.mov'}:
        suffix = '.mp4'
    with tempfile.TemporaryDirectory() as directory:
        path = remote_file(raw, 300_000_000, suffix, directory)
        info = video_info(media.probe(path, decode=True))
        if asset is not None:
            asset['sha256'] = info['sha256']
    return raw


def prompt_check(text, action, image_count=0, ids=()):
    if not text.strip():
        raise ValueError('提示词为空。')
    english = sum(ord(c) < 128 for c in text)
    other = len(text) - english
    if action == 'image':
        limits = (10_000, 4_200) if image_count > 7 else (50_000, 21_000)
    elif action in ('text45', 'animate45'):
        limits = (52_000, 22_000)
    else:
        limits = (26_000, 11_000)
    if english * limits[1] + other * limits[0] > limits[0] * limits[1]:
        raise ValueError('提示词超过当前接口与参考数量的混合字符长度上限。')
    if re.search(r'<Picture\s+\d+>|\[Shot\s+\d+\]', text, re.I):
        raise ValueError('旧平台占位符未转换；请使用本次真实素材@id并说明职责。')
    refs = set(re.findall(r'(?<![A-Za-z0-9_@])@([A-Za-z0-9_]+)', text))
    if refs - set(ids):
        raise ValueError('提示词引用不存在的素材ID：' + ', '.join(sorted(refs - set(ids))))
    return {'english_chars': english, 'other_chars': other, 'limits': limits}
