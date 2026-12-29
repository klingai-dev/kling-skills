# Added 2026-12-29: explicit, offline association; execution state is NOT a storyboard.
"""Bind a successful original state to one exact project/shot handoff; write a new sidecar only.
Never submit, alter project/state, auto-map artistic QC, or accept unknown/rejected as success.
"""
import argparse
import json
import sys
from pathlib import Path

import contract
import jobs
import media
import preflight

ACTION = {'text_video': 'text-video', 'first_last_frame': 'animate', 'multi_reference': 'reference-video'}


def read(path):
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise ValueError('绑定输入须为实际非链接本地文件。')
    return json.loads(path.read_text(encoding='utf-8-sig'))


def matching_receipt(state):
    """Check consistency of the persisted official-shaped receipt, NOT backend authenticity.

    Local JSON can be fabricated. Only a separately authorized original /tasks request can
    establish server truth; this offline bridge never sends that request implicitly.
    """
    if state.get('status') != 'succeeded':
        raise ValueError('绑定只接受原成功终态。')
    task_id = preflight.identifier(state.get('task_id'))
    external_id = preflight.identifier(state.get('external_task_id'))
    response = state.get('original_response')
    if not isinstance(response, dict) or str(response.get('code')) != '0':
        raise ValueError('原响应须为code=0的完整官方格式封装，不接受非空占位或错误回执。')
    data = response.get('data')
    rows = data if isinstance(data, list) else [data] if isinstance(data, dict) else []
    candidates = [r for r in rows if isinstance(r, dict) and str(r.get('id')) == task_id]
    if len(candidates) != 1:
        raise ValueError('原响应须唯一对应state.task_id，不能拼接其他任务或重复候选。')
    row = candidates[0]
    if str(row.get('external_id', '')) != external_id or row.get('status') != 'succeeded':
        raise ValueError('原响应id/external_id/status与当前state不匹配，不绑定拼凑任务。')
    if row.get('product_type') not in (None, 'video'):
        raise ValueError('原响应媒体类型不是video。')
    if state.get('output_id') is not None:
        outputs = row.get('outputs') or []
        if not isinstance(outputs, list) or not any(isinstance(o, dict) and str(o.get('id')) == str(state['output_id']) and o.get('type') == 'video' for o in outputs):
            raise ValueError('原响应不包含当前state.output_id视频，不能绑定其他输出。')
    return row


def bind(project_path, handoff_path, shot_id, state_path, output):
    plan, handoff, state = read(project_path), read(handoff_path), read(state_path)
    shot = next((s for s in plan.get('shots', []) if s.get('id') == shot_id), None)
    task = next((t for t in handoff.get('tasks', []) if t.get('shot_id') == shot_id), None)
    if (not shot or not task or handoff.get('project_id') != plan.get('project_id')
            or handoff.get('project_version') != plan.get('version') or task.get('shot_version') != shot.get('version')
            or task.get('route') != shot.get('route') or task.get('duration_s') != shot.get('duration_s')):
        raise ValueError('必须使用当前project/shot版本对应的实际export交接文件。')
    action = ACTION.get(task.get('route'))
    if not action or state.get('action') != action or state.get('route') != contract.ROUTES[action] or state.get('model') != contract.MODEL:
        raise ValueError('规划与执行入口/模型不符；reuse_existing不伪装成远程任务。')
    settings = state.get('settings', {})
    if (state.get('status') != 'succeeded' or not state.get('task_id') or not state.get('external_task_id')
            or state.get('media_check') != 'passed' or not state.get('original_response')):
        raise ValueError('只绑定真实原成功回执、task/external编号和已下载技术检查通过的文件；unknown/rejected不映射成功。')
    matching_receipt(state)
    prompt = str(task.get('prompt', '')).strip()
    if not prompt or state.get('prompt_sha256') != jobs.key_hash(prompt):
        raise ValueError('执行提示词与交接prompt不符；不能仅凭镜头编号绑定。')
    if (settings.get('duration') != task.get('duration_s') or settings.get('resolution') != task.get('resolution')
            or settings.get('prompt_mode') != task.get('mode')
            or (action != 'animate' and settings.get('aspect_ratio') != task.get('aspect_ratio'))
            or (action == 'animate' and 'aspect_ratio' in settings)):
        raise ValueError('执行参数不符；planning字段不是API payload。')
    expected = []
    if action == 'reference-video':
        if plan.get('schema_version') == '2.1.0' and any(b['id'] in ('K_REF','C_REF') for b in shot['reference_bindings']):
            refs = {r['id']:r for r in plan['references']}
            if (task.get('reference_gate') != 'preview_only' or [m.get('id') for m in state.get('materials', [])[:2]] != ['K_REF','C_REF']
                    or any(m.get('sha256') != refs[m['id']].get('lock',{}).get('sha256') for m in state['materials'][:2])):
                raise ValueError('绑定须匹配当前已审双图。')
        expected = [(r['local_path'], r['id'], r['role']) for r in task.get('references', [])]
    elif action == 'animate':
        frames = task.get('frame_inputs', {})
        expected = [(frames['first_id'], 'first', '首帧')]
        if frames.get('last_id'):
            expected.append((frames['last_id'], 'last', '尾帧'))
    materials = state.get('materials', [])
    if len(materials) != len(expected):
        raise ValueError('参考材料数量与交接不符。')
    base = Path(handoff.get('project_directory', Path(project_path).resolve().parent))
    for material, (raw, label, role) in zip(materials, expected):
        if not raw or '://' in raw:
            raise ValueError('严格项目绑定须使用当前本地参考文件，不以URL字符串假称字节绑定。')
        path = Path(raw)
        path = path if path.is_absolute() else base / path
        if path.is_symlink() or not path.is_file() or material.get('hash_kind') != 'content' or preflight.sha(path) != material.get('sha256') or material.get('id') != label or material.get('responsibility') != role:
            raise ValueError('参考字节/id/职责变化，旧执行不能绑定当前镜头。')
    file = Path(state.get('file', ''))
    if file.is_symlink() or not file.is_file() or preflight.sha(file) != state.get('file_sha256'):
        raise ValueError('当前本地成片不存在或文件哈希已变化。')
    measured = media.probe(file)
    destination = jobs.checked_path(output)
    if destination.exists() or destination.is_symlink() or destination in (Path(project_path).resolve(), Path(handoff_path).resolve(), Path(state_path).resolve(), file.resolve()):
        raise ValueError('绑定sidecar须为新文件，不覆盖项目/交接/state/素材。')
    binding = {'schema': 'cyber-colossus-execution-binding/1', 'project_id': plan['project_id'],
               'project_version': plan['version'], 'shot_id': shot_id, 'shot_version': shot['version'],
               'project': str(Path(project_path).resolve()), 'project_sha256': preflight.sha(project_path),
               'handoff': str(Path(handoff_path).resolve()), 'handoff_sha256': preflight.sha(handoff_path),
               'state': str(Path(state_path).resolve()), 'state_sha256': preflight.sha(state_path),
               'task_id': state['task_id'], 'external_task_id': state['external_task_id'],
               'region': state.get('region'), 'credential_sha256': state.get('credential_sha256'),
               'route': state['route'], 'model': state['model'], 'prompt_sha256': state['prompt_sha256'],
               'file': str(file.resolve()), 'file_sha256': state['file_sha256'], 'measured': measured,
               'receipt_consistency': 'matched_local_original_response', 'backend_authenticity': 'not_verified',
               'human_qc': 'not_run', 'business_state_mutated': False, 'generation_tasks': 0, 'network_requests': 0}
    destination.parent.mkdir(parents=True, exist_ok=True)
    jobs.save(destination, binding, create=True)
    return dict(binding_file=str(destination), **binding)


def verify(filename):
    binding = read(filename)
    if binding.get('schema') != 'cyber-colossus-execution-binding/1':
        raise ValueError('不是本包显式绑定记录。')
    for key in ('project', 'handoff', 'state', 'file'):
        path = Path(binding[key])
        if path.is_symlink() or not path.is_file() or preflight.sha(path) != binding[key + '_sha256']:
            raise ValueError('绑定已失效：' + key + '已变化；重新核对当前版本并新建sidecar。')
    # Also catches changed reference bytes, original state status, task IDs and route.
    state = read(binding['state'])
    matching_receipt(state)
    for key in ('task_id', 'external_task_id', 'route', 'model', 'prompt_sha256', 'file_sha256'):
        if state.get(key) != binding.get(key):
            raise ValueError('绑定已失效：sidecar与原state的' + key + '不匹配。')
    for material in state.get('materials', []):
        raw = material.get('source', '')
        if material.get('hash_kind') == 'content' and raw != '内嵌base64图片':
            path = Path(raw)
            if path.is_symlink() or not path.is_file() or preflight.sha(path) != material['sha256']:
                raise ValueError('绑定失效：原本地参考字节变化。')
    return {'status': 'binding_verified', 'binding_file': str(Path(filename).resolve()), 'shot_id': binding['shot_id'],
            'file': binding['file'], 'receipt_consistency': 'matched_local_original_response',
            'backend_authenticity': 'not_verified', 'human_qc': 'not_run', 'generation_tasks': 0, 'network_requests': 0}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    cmds = p.add_subparsers(dest='action', required=True)
    sub = cmds.add_parser('bind')
    sub.add_argument('--project', required=True)
    sub.add_argument('--handoff', required=True)
    sub.add_argument('--shot-id', required=True)
    sub.add_argument('--state', required=True)
    sub.add_argument('--output', required=True)
    sub = cmds.add_parser('verify')
    sub.add_argument('--binding', required=True)
    args = p.parse_args()
    result = bind(args.project, args.handoff, args.shot_id, args.state, args.output) if args.action == 'bind' else verify(args.binding)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, KeyError, TypeError) as exc:
        sys.exit(str(exc))
