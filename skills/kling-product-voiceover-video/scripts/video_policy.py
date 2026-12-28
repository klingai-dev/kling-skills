"""Select the billed video endpoint before preview. Never calls the network."""
import argparse
import base64
import hashlib
import hmac
import json
import os
import time

MODEL = 'kling-4.5-preview'
ROUTES = {'/text-to-video/kling-4.0': 'text-video', '/image-to-video/kling-4.0': 'animate'}
CHOICES = ('auto', '4.5', MODEL, '4.0', 'kling-4.0')


class Once(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, self.dest, None) is not None:
            parser.error('模型只能指定一次。')
        setattr(namespace, self.dest, values)


def option(parser, *aliases):
    parser.add_argument('--video-model', *aliases, action=Once,
                        choices=CHOICES + (('kling-v4-5-preview',) if aliases else ()),
                        help='auto / 4.5 / 4.0。按最终预览的模型逐笔确认。')


def access(region, key, action):
    if region != 'cn':
        return 'unsupported'
    if not key:
        return 'unknown'
    try:
        raw = os.environ.get('KLING_45_ACCESS', '')
        if not raw or len(raw) > 2048:
            return 'unknown'
        item = json.loads(raw)
        fields = ('animate', 'frames') if action == 'animate' else (action,)
        values = [item[name] for name in fields if name in item]
        if (item['region'] == region and type(item['checked_at']) is int
                and 0 <= time.time() - item['checked_at'] < 900
                and hmac.compare_digest(item['key_sha256'], hashlib.sha256(key.encode()).hexdigest())
                and values and all(type(v) is bool and v == values[0] for v in values)):
            return 'granted' if values[0] else 'denied'
    except (KeyError, ValueError, TypeError, RecursionError):
        pass
    return 'unknown'


def validate_prompt(text):
    # Match the mixed-language budget without rounding at the boundary.
    ascii_count = sum(c.isascii() for c in text)
    if ascii_count * 22 + (len(text) - ascii_count) * 52 > 52000 * 22:
        raise ValueError("4.5 提示词超过长度预算：英文字符数/52000 + 非英文字符数/22000 不得超过 1。")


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
    raise ValueError("无法读取边界帧尺寸，请换用有效的 PNG 或 JPEG。")


def validate_frame(data):
    w, h = frame_dimensions(data)
    if min(w, h) < 300 or 2 * max(w, h) > 5 * min(w, h):
        raise ValueError(f"输入边界帧为 {w}×{h}，宽、高均需至少 300px，宽高比限 2:5 至 5:2。")


def choose(args, body, route, region=None, key=None):
    requested = getattr(args, 'video_model', None) or 'auto'
    action = ROUTES.get(route)
    if requested in ('4.0', 'kling-4.0'):
        return route
    if requested not in ('auto', '4.5', MODEL, 'kling-v4-5-preview'):
        raise ValueError('无效的视频模型。')
    explicit = requested != 'auto'

    def legacy(reason):
        if explicit:
            raise ValueError('4.5 Preview 无法用于本单，未提交。' + reason)
        return route

    if not action:
        return legacy('请保留原操作和全部素材，核对模型。')
    settings = body['settings']
    parts = body.get('contents', [])
    roles = [p['type'] for p in parts if p['type'] != 'prompt']
    duration = settings.get('duration', 5)
    if (set(settings) - {'resolution', 'aspect_ratio', 'duration', 'dynamic_range'}
            or settings.get('dynamic_range', 'sdr') != 'sdr' or getattr(args, 'explicit_dynamic', False)
            or settings.get('resolution', '1080p') != '1080p' or getattr(args, 'watermark', False)
            or type(duration) is not int or not 3 <= duration <= 45
            or (action == 'animate' and (roles not in (['first_frame'], ['first_frame', 'last_frame'])
                                       or 'aspect_ratio' in settings))
            or (action == 'text-video' and (roles or settings.get('aspect_ratio','16:9') not in
                                            ('16:9', '9:16', '1:1', 'adaptive')))):
        return legacy('请核对输入角色、画幅、时长或分辨率。')
    if region is None:
        import account
        region = account.region()
        if region == 'cn' and os.getenv('KLING_45_ACCESS'):
            key = account.key_and_source()[0]
    status = access(region, key, action)
    if status in ('denied', 'unsupported') or (not explicit and status != 'granted'):
        return legacy('当前区域或账号不支持。')
    prompt = body.get('prompt') or next((p['text'] for p in parts if p['type'] == 'prompt'), '')
    try:
        validate_prompt(prompt)
        for part in parts:
            if part['type'] != 'prompt' and not part['url'].startswith('https://'):
                validate_frame(base64.b64decode(part['url'], validate=True))
    except (ValueError, KeyError, TypeError):
        return legacy('请核对提示词或边界帧。')
    settings.pop('dynamic_range', None)
    settings.update(resolution='1080p', prompt_mode='director')
    if action == 'text-video':
        settings.setdefault('aspect_ratio','16:9')
    return route.rsplit('/', 1)[0] + '/' + MODEL
