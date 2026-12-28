"""Single-use, local approvals for commands that formerly only took a submit flag."""
from pathlib import Path
import hashlib
import json
import os
import secrets
import time


def options(parser):
    parser.add_argument('--estimate', help='本单报价、单位及依据')
    parser.add_argument('--submit-approved', help='用户确认后使用本次预览的 review_id')


def review(args, view, body, key, identity):
    quote = (args.estimate or '').strip()
    view.update(estimate=quote, generation_tasks=0)
    ticket = args.submit_approved
    if not quote or not key:
        if ticket:
            raise ValueError('请先绑定账号并核对报价，再重新预览。')
        return dict(view, status='needs_quote_or_account')
    def digest(raw):
        return hashlib.sha256(raw.encode()).hexdigest()
    root = Path.cwd() / '.kling-reviews'
    root.mkdir(mode=0o700, exist_ok=True)
    if root.is_symlink():
        raise ValueError('请使用独立项目目录。')
    mark = digest(json.dumps([identity, digest(key), view, body], ensure_ascii=False, sort_keys=True))
    if not ticket:
        ticket = secrets.token_hex(16)
        with os.fdopen(os.open(root / ticket, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), 'w') as f:
            json.dump(dict(mark=mark, when=time.time()), f)
        return dict(view, status='awaiting_confirmation', review_id=ticket)
    if len(ticket) != 32 or any(c not in '0123456789abcdef' for c in ticket):
        raise ValueError('请重新预览。')
    path = root / ticket
    if path.is_symlink() or not path.is_file():
        raise ValueError('无效确认单。')
    saved = json.loads(path.read_text())
    if saved['mark'] != mark or not 0 <= time.time()-saved['when'] < 900:
        raise ValueError('任务、报价或账号已改变，或确认已过期。请重新预览。')
    with (root / (ticket + '.used')).open('x') as f:
        f.write('consumed')
    return None
