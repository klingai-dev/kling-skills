#!/usr/bin/env python3
"""Industrial commercial fact gate and real-file delivery ledger (local, no network).

All claims are conservatively gated as factual claims, not only numeric performance.
JSON receipts are local execution evidence, not engineering validation or signatures
from the service. Human reviewers remain responsible for the truth of input evidence.
"""
import argparse
import copy
import hashlib
import json
import math
import re
import sys
import time
from pathlib import Path

import jobs
import media
import preflight

CATEGORIES = ('appearance', 'detail', 'function', 'exploded', 'pcb', 'operation')
VIEWS = ('front', 'side', 'rear', 'detail')
STRUCTURE_KINDS = ('technical_document', 'user_confirmed_structure')
FACT_KINDS = (*STRUCTURE_KINDS, 'product_document', 'test_report', 'user_confirmation', 'reference_image',
              'product_image', 'user_parameter', 'brand_asset')
ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,79}')
RUNTIME_FIELDS = ('state', 'file', 'qc', 'execution')
SHOT_DESIGN_SCOPE = 'shot-v1'


def text(value, label):
    if not isinstance(value, str) or not value.strip() or any(ord(c) < 32 and c not in '\n\t\r' for c in value):
        raise ValueError(label + ' 须为非空文本。')
    return value


def local(base, value, label):
    text(value, label)
    if '://' in value:
        raise ValueError(label + ' 须为本地可核对文件；远程来源先合法取得本地副本。')
    p = Path(value).expanduser()
    p = p if p.is_absolute() else base / p
    if p.is_symlink() or not p.is_file() or p.stat().st_size == 0:
        raise ValueError(label + ' 须为非链接、非空真实文件。')
    return p.resolve()


def load(path):
    p = Path(path).absolute()
    if p.is_symlink() or not p.is_file() or p.stat().st_size > 5 * 1024**2:
        raise ValueError('计划须为非链接、5MB 以内的本地 JSON。')
    obj = json.loads(p.read_text(encoding='utf-8-sig'))
    if not isinstance(obj, dict):
        raise ValueError('计划须为 JSON 对象。')
    return p.resolve(), obj


def indexed(rows, field, label, nonempty=False):
    if not isinstance(rows, list) or (nonempty and not rows):
        raise ValueError(label + ' 须为' + ('非空' if nonempty else '') + '数组。')
    result = {}
    for item in rows:
        if not isinstance(item, dict) or not isinstance(item.get(field), str) or not ID.fullmatch(item[field]):
            raise ValueError(label + ' 的 ' + field + ' 格式无效。')
        if item[field] in result:
            raise ValueError(label + ' ID 重复：' + item[field])
        result[item[field]] = item
    return result


def references(raw, target, label, nonempty=False):
    if not isinstance(raw, list) or (nonempty and not raw) or any(not isinstance(x, str) for x in raw):
        raise ValueError(label + ' 须为' + ('非空' if nonempty else '') + ' ID 数组。')
    if len(set(raw)) != len(raw) or any(x not in target for x in raw):
        raise ValueError(label + ' 存在重复或无效引用。')
    return raw


def design(plan):
    obj = copy.deepcopy(plan)
    for shot in obj.get('shots', []):
        for key in RUNTIME_FIELDS:
            shot.pop(key, None)
    return obj


def digest(value):
    encoded = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()
    return hashlib.sha256(encoded).hexdigest()


def shot_design(plan, shot, source_assets):
    """Execution scope: shared facts/claims/coverage plus this shot only.

    Other shots and total_duration are excluded. Full-plan SHA still binds every
    paid approval in review.py, independently of reusable per-shot execution/QC.
    """
    current = copy.deepcopy(shot)
    for key in RUNTIME_FIELDS:
        current.pop(key, None)
    scoped_assets = [a for a in source_assets if a['type'] in ('fact_source', 'coverage') or
                     (a['type'] in ('prompt_file', 'first_frame') and a['id'] == shot['shot_id'])]
    return digest({'scope': SHOT_DESIGN_SCOPE, 'schema_version': plan['schema_version'],
                   'product_id': plan['product_id'], 'product_name': plan['product_name'],
                   'facts': plan['facts'], 'claims': plan['claims'], 'coverage': plan['coverage'],
                   'shot': current, 'source_assets': scoped_assets})


def scoped_sha(result, shot_id):
    """Never accidentally substitute the global diagnostic hash for execution."""
    return result['shot_design_sha256'][shot_id]


def validate(path):
    p, plan = load(path)
    if type(plan.get('schema_version')) is not int or plan['schema_version'] != 1:
        raise ValueError('schema_version 必须为整数 1。')
    if not isinstance(plan.get('product_id'), str) or not ID.fullmatch(plan['product_id']):
        raise ValueError('product_id 格式无效。')
    text(plan.get('product_name'), 'product_name')
    facts = indexed(plan.get('facts'), 'fact_id', 'facts')
    claims = indexed(plan.get('claims'), 'claim_id', 'claims')
    shots = indexed(plan.get('shots'), 'shot_id', 'shots', True)
    all_ids = [plan['product_id'], *facts, *claims, *shots]
    if len(all_ids) != len(set(all_ids)):
        raise ValueError('产品、事实、声明、镜头 ID 必须全局唯一。')
    source_assets = []
    for fid, fact in facts.items():
        text(fact.get('label'), fid + '.label')
        if not isinstance(fact.get('value'), (str, int, float)) or isinstance(fact.get('value'), bool):
            raise ValueError(fid + '.value 须为文字或有限数字。')
        if isinstance(fact['value'], float) and not math.isfinite(fact['value']):
            raise ValueError(fid + '.value 不是有限数字。')
        if isinstance(fact['value'], str):
            text(fact['value'], fid + '.value')
        if fact.get('status') not in ('confirmed', 'inferred', 'unknown'):
            raise ValueError(fid + '.status 无效。')
        src = fact.get('source')
        if not isinstance(src, dict) or not all(k in src for k in ('kind', 'path', 'note')):
            raise ValueError(fid + '.source 必须包含 kind/path/note。')
        if not all(isinstance(src[k], str) for k in ('kind', 'path', 'note')):
            raise ValueError(fid + '.source 字段须为文本。')
        if fact['status'] == 'confirmed':
            if src['kind'] not in FACT_KINDS:
                raise ValueError(fid + ' confirmed 来源种类无效。')
            text(src['note'], fid + '.source.note（页码/章节/确认范围）')
            evidence = local(p.parent, src['path'], fid + '.source.path')
            if src['kind'] in ('product_image', 'reference_image'):
                preflight.image(evidence)
            source_assets.append({'type': 'fact_source', 'id': fid, 'sha256': media.sha(evidence)})
    for cid, claim in claims.items():
        text(claim.get('text'), cid + '.text')
        ids = references(claim.get('fact_ids'), facts, cid + '.fact_ids', True)
        if any(facts[f]['status'] != 'confirmed' for f in ids):
            raise ValueError(cid + ' 声明只能引用有可核对来源的 confirmed 事实。')
    coverage = plan.get('coverage')
    if not isinstance(coverage, list):
        raise ValueError('coverage 须为数组。')
    covered = {}
    for item in coverage:
        if not isinstance(item, dict) or item.get('view') not in VIEWS or item['view'] in covered:
            raise ValueError('coverage.view 无效或重复。')
        img = local(p.parent, item.get('path'), 'coverage.path')
        preflight.image(img)
        covered[item['view']] = media.sha(img)
        source_assets.append({'type': 'coverage', 'id': item['view'], 'sha256': covered[item['view']]})
    for sid, shot in shots.items():
        if shot.get('category') not in CATEGORIES:
            raise ValueError(sid + '.category 无效。')
        if type(shot.get('duration')) is not int or not 3 <= shot['duration'] <= 45:
            raise ValueError(sid + '.duration 须为 3–45 整数秒。')
        references(shot.get('claim_ids'), claims, sid + '.claim_ids')
        required = references(shot.get('required_fact_ids'), facts, sid + '.required_fact_ids')
        if any(facts[f]['status'] != 'confirmed' for f in required):
            raise ValueError(sid + ' required_fact_ids 全部须 confirmed。')
        if shot['category'] in ('exploded', 'pcb'):
            if not required or any(facts[f]['source']['kind'] not in STRUCTURE_KINDS for f in required):
                raise ValueError(sid + ' 爆炸/PCB 镜头需非空 confirmed 结构事实，来源仅 technical_document/user_confirmed_structure。')
        if 'concept_only' in shot and type(shot['concept_only']) is not bool:
            raise ValueError(sid + '.concept_only 须为布尔值。')
        if shot.get('concept_only'):
            if (shot['category'] != 'function' or shot['claim_ids'] or
                    not isinstance(shot.get('concept_label'), str) or '非实测' not in shot['concept_label']):
                raise ValueError(sid + ' 概念示意仅 function、无性能claim，并须显著标注非实测；不豁免爆炸/PCB门禁。')
        if 'orbit_degrees' in shot:
            degree = shot['orbit_degrees']
            if type(degree) not in (int, float) or not math.isfinite(degree) or not 0 <= degree <= 360:
                raise ValueError(sid + '.orbit_degrees 须为 0–360 有限数字。')
            if degree >= 180 and (not {'front', 'side', 'rear'} <= covered.keys() or
                                  len({covered[k] for k in ('front', 'side', 'rear')}) != 3):
                raise ValueError(sid + ' 大角度环绕需 front/side/rear 三份可核对且非重复视图；单图不得自动 360。')
        for key in ('prompt_file', 'first_frame'):
            if shot.get(key) is not None:
                f = local(p.parent, shot[key], sid + '.' + key)
                if key == 'first_frame':
                    preflight.image(f)
                else:
                    preflight.prompt(f.read_text(encoding='utf-8-sig').strip(), True)
                source_assets.append({'type': key, 'id': sid, 'sha256': media.sha(f)})
    total = sum(s['duration'] for s in shots.values())
    if type(plan.get('total_duration')) is not int or plan['total_duration'] != total:
        raise ValueError('total_duration 必须为所有镜头 duration 之和。')
    global_sha = digest([design(plan), source_assets])
    shot_shas = {sid: shot_design(plan, shot, source_assets) for sid, shot in shots.items()}
    return p, plan, {'status': 'valid', 'schema_version': 1, 'product_id': plan['product_id'],
                     'shots': len(shots), 'total_duration': total,
                     'plan_sha256': media.sha(p), 'design_sha256': global_sha, 'global_design_sha256': global_sha,
                     'shot_design_sha256': shot_shas, 'execution_design_scope': SHOT_DESIGN_SCOPE,
                     'source_assets': source_assets, 'engineering_validation': False,
                     'human_material_logo_parameter_qc': 'required', 'generation_tasks': 0}


def gate(path, shot_id, args=None):
    p, plan, result = validate(path)
    shot = next((s for s in plan['shots'] if s['shot_id'] == shot_id), None)
    if shot is None:
        raise ValueError('shot_id 不存在于商业计划。')
    if args is not None:
        if args.action != 'image' and getattr(args, 'duration', None) != shot['duration']:
            raise ValueError('实际请求 duration 与商业镜头计划不一致。')
        for planned, actual in (('prompt_file', 'prompt_file'), ('first_frame', 'first')):
            if shot.get(planned):
                current = getattr(args, actual, None)
                if not current or Path(current).resolve() != local(p.parent, shot[planned], planned):
                    raise ValueError('实际输入与镜头计划 ' + planned + ' 不一致。')
    return {'type': 'commercial_plan', 'product_id': plan['product_id'], 'shot_id': shot_id,
            'plan': str(p), 'plan_sha256': result['plan_sha256'],
            'design_sha256': scoped_sha(result, shot_id), 'shot_design_sha256': scoped_sha(result, shot_id),
            'design_scope': SHOT_DESIGN_SCOPE, 'global_design_sha256': result['global_design_sha256'],
            'category': shot['category'], 'duration': shot['duration'],
            'claim_ids': shot['claim_ids'], 'required_fact_ids': shot['required_fact_ids'],
            'human_qc': 'not_run', 'engineering_validation': False}


def match_receipt(plan_path, plan, shot, state_path, file_path, design_sha):
    receipt_path, receipt = load(state_path)
    file = local(plan_path.parent, file_path, '镜头产物')
    binding = receipt.get('commercial') or {}
    if (receipt.get('status') != 'succeeded' or not receipt.get('task_id') or
            receipt.get('action') not in ('text-video', 'animate', 'remix') or
            binding.get('product_id') != plan['product_id'] or binding.get('shot_id') != shot['shot_id'] or
            binding.get('plan') != str(plan_path) or binding.get('design_sha256') != design_sha or
            binding.get('shot_design_sha256') != design_sha or binding.get('design_scope') != SHOT_DESIGN_SCOPE):
        raise ValueError('须为本产品、本镜头、原计划的实际 succeeded+task_id 回执；不能借用别镜头成功。')
    preflight.identifier(receipt['task_id'])
    if (not receipt.get('file') or Path(receipt['file']).resolve() != file or
            receipt.get('file_sha256') != media.sha(file)):
        raise ValueError('产物路径/sha256 与下载回执不符；先 collect 到新文件。')
    if not receipt.get('model') or receipt.get('model') != str(receipt.get('route', '')).rsplit('/', 1)[-1]:
        raise ValueError('回执实际模型/路由缺失或冲突。')
    if receipt.get('settings', {}).get('duration') != shot['duration']:
        raise ValueError('原任务时长与镜头计划不一致。')
    measured = media.probe(file)
    if abs(measured['duration'] - shot['duration']) > 0.5:
        raise ValueError('产物实测时长与分镜不一致；另行明确调整计划并重新验收。')
    return receipt_path, receipt, file, measured


def record_shot(path, shot_id, state, file):
    p, plan, result = validate(path)
    with jobs.state_lock(p):
        p, plan, result = validate(p)
        shot = next((s for s in plan['shots'] if s['shot_id'] == shot_id), None)
        if shot is None:
            raise ValueError('shot_id 不存在。')
        sp, receipt, fp, measured = match_receipt(p, plan, shot, state, file, scoped_sha(result, shot_id))
        for other in plan['shots']:
            e = other.get('execution') or {}
            if other['shot_id'] != shot_id and (e.get('state') == str(sp) or
                    (e.get('task_id') == str(receipt['task_id']) and e.get('region') == receipt.get('region'))):
                raise ValueError('原任务已被另一个镜头占用，不能复用成功记录。')
        shot.update(state=str(sp), file=str(fp), qc={'decision': 'not_run'})
        shot['execution'] = {'state': str(sp), 'task_id': str(receipt['task_id']), 'region': receipt.get('region'),
                             'actual_model': receipt.get('reported_model') or receipt['model'], 'route': receipt['route'],
                             'model_evidence': receipt.get('model_evidence', 'request_route'), 'file_sha256': media.sha(fp),
                             'design_sha256': scoped_sha(result, shot_id), 'shot_design_sha256': scoped_sha(result, shot_id),
                             'design_scope': SHOT_DESIGN_SCOPE, 'measured': measured,
                             'recorded_ms': time.time_ns() // 1000000}
        # Preserve only actual usage/billing when present; never insert invented zeros.
        for key in ('usage', 'billing'):
            if key in receipt:
                shot['execution'][key] = receipt[key]
        jobs.save(p, plan)
    return {'status': 'recorded', 'shot_id': shot_id, 'file': str(fp), 'task_id': str(receipt['task_id']),
            'qc': 'not_run', 'engineering_validation': False}


def bound_shot(p, plan, shot, result):
    e = shot.get('execution') or {}
    if not shot.get('state') or not shot.get('file'):
        raise ValueError('缺实际回执/文件。')
    sp, receipt, fp, measured = match_receipt(p, plan, shot, shot['state'], shot['file'], scoped_sha(result, shot['shot_id']))
    if (e.get('file_sha256') != measured['file_sha256'] or e.get('task_id') != str(receipt['task_id']) or
            e.get('actual_model') != (receipt.get('reported_model') or receipt['model']) or e.get('state') != str(sp) or
            e.get('route') != receipt['route'] or e.get('region') != receipt.get('region') or
            e.get('design_sha256') != scoped_sha(result, shot['shot_id']) or
            e.get('shot_design_sha256') != scoped_sha(result, shot['shot_id']) or
            e.get('design_scope') != SHOT_DESIGN_SCOPE):
        raise ValueError('登记执行记录与实际原任务不符。')
    return receipt, fp, measured


def qc(path, shot_id, decision, reviewer, note):
    if decision not in ('passed', 'failed'):
        raise ValueError('decision 仅支持 passed/failed。')
    text(reviewer, '实际人工 reviewer')
    if reviewer.strip().lower() in ('ai', 'auto', 'system', 'assistant', 'unknown', 'test', '待确认', '自动', '人工'):
        raise ValueError('reviewer 须为真实人工姓名，不可用自动/占位身份。')
    text(note, 'QC note（材质/标识/参数/结构及声明核对结论）')
    p, _, _ = validate(path)
    with jobs.state_lock(p):
        p, plan, result = validate(p)
        shot = next((s for s in plan['shots'] if s['shot_id'] == shot_id), None)
        if shot is None:
            raise ValueError('shot_id 不存在。')
        receipt, fp, measured = bound_shot(p, plan, shot, result)
        shot['qc'] = {'decision': decision, 'reviewer': reviewer.strip(), 'note': note.strip(),
                      'file': str(fp), 'file_sha256': measured['file_sha256'],
                      'task_id': str(receipt['task_id']), 'design_sha256': scoped_sha(result, shot_id),
                      'shot_design_sha256': scoped_sha(result, shot_id), 'design_scope': SHOT_DESIGN_SCOPE,
                      'reviewed_ms': time.time_ns() // 1000000}
        jobs.save(p, plan)
    return {'status': 'qc_recorded', 'shot_id': shot_id, 'decision': decision, 'engineering_validation': False}


def delivery(path):
    try:
        p, plan, result = validate(path)
    except (ValueError, OSError, KeyError, TypeError) as exc:
        return {'status': 'blocked', 'incomplete': [{'item': 'plan_validation', 'reason': str(exc)}],
                'delivered_files': [], 'engineering_validation': False}
    incomplete, ready = [], []
    seen_tasks, seen_files = set(), set()
    for shot in plan['shots']:
        try:
            receipt, fp, measured = bound_shot(p, plan, shot, result)
            task = (receipt.get('region'), str(receipt['task_id']))
            if task in seen_tasks or str(fp) in seen_files:
                raise ValueError('镜头复用相同任务或文件，不能计算为独立完成。')
            seen_tasks.add(task); seen_files.add(str(fp))
            q = shot.get('qc') or {}
            if (q.get('decision') != 'passed' or not str(q.get('reviewer') or '').strip() or
                    not str(q.get('note') or '').strip() or q.get('file') != str(fp) or
                    q.get('file_sha256') != measured['file_sha256'] or
                    q.get('task_id') != str(receipt['task_id']) or
                    q.get('design_sha256') != scoped_sha(result, shot['shot_id']) or
                    q.get('shot_design_sha256') != scoped_sha(result, shot['shot_id']) or
                    q.get('design_scope') != SHOT_DESIGN_SCOPE):
                raise ValueError('缺绑定实际文件、原任务和原计划的人工 passed QC。')
            ready.append({'shot_id': shot['shot_id'], 'file': str(fp), 'sha256': measured['file_sha256'],
                          'task_id': str(receipt['task_id']), 'actual_model': receipt.get('reported_model') or receipt['model'],
                          'model_evidence': receipt.get('model_evidence', 'request_route'),
                          'shot_design_sha256': scoped_sha(result, shot['shot_id']),
                          'design_scope': SHOT_DESIGN_SCOPE, 'qc': q})
        except (ValueError, OSError, KeyError, TypeError) as exc:
            incomplete.append({'shot_id': shot['shot_id'], 'reason': str(exc)})
    return {'status': 'blocked' if incomplete else 'ready_for_local_assembly',
            'incomplete': incomplete, 'verified_shots': ready, 'delivered_files': [] if incomplete else [x['file'] for x in ready],
            'total_duration': result['total_duration'], 'engineering_validation': False,
            'published': False, 'note': '仅本地镜头交付门禁；未发布、未代替成片或工程认证。'}


def init(output):
    p = jobs.checked_path(output)
    p.parent.mkdir(parents=True, exist_ok=True)
    template = {'schema_version': 1, 'product_id': 'SYNTHETIC_UNCONFIGURED', 'product_name': '待录入真实产品（此模板未配置）',
                'facts': [], 'claims': [], 'coverage': [], 'shots': [], 'total_duration': 0}
    jobs.save(p, template, create=True)
    return {'status': 'initialized_not_validated', 'file': str(p), 'generation_tasks': 0,
            'note': '空模板不是成功产物；填写真实证据与可选镜头后 validate。'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest='command', required=True)
    sub = subs.add_parser('init'); sub.add_argument('--output', required=True)
    for command in ('validate', 'record-shot', 'qc', 'delivery'):
        sub = subs.add_parser(command); sub.add_argument('--plan', required=True)
        if command in ('record-shot', 'qc'):
            sub.add_argument('--shot-id', required=True)
        if command == 'record-shot':
            sub.add_argument('--state', required=True); sub.add_argument('--file', required=True)
        if command == 'qc':
            sub.add_argument('--decision', required=True, choices=('passed', 'failed'))
            sub.add_argument('--reviewer', required=True); sub.add_argument('--note', required=True)
    args = parser.parse_args()
    if args.command == 'init': result = init(args.output)
    elif args.command == 'validate': result = validate(args.plan)[2]
    elif args.command == 'record-shot': result = record_shot(args.plan, args.shot_id, args.state, args.file)
    elif args.command == 'qc': result = qc(args.plan, args.shot_id, args.decision, args.reviewer, args.note)
    else: result = delivery(args.plan)
    print(json.dumps(result, ensure_ascii=False))
    if result['status'] == 'blocked':
        sys.exit(2)


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, KeyError, TypeError) as exc:
        sys.exit(str(exc))
