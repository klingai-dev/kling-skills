"""Mythic world production ledger; approvals bind to content and media hashes."""
import argparse
import copy
import json
import re
import sys
import time
from pathlib import Path

import jobs
import media
import review

STAGES = ['创意／参考', '世界设定与主场景', '主镜试样', '分镜与关键帧', '视频镜头', '连续性检查', '剪辑验收', '指定镜头返修']
QC_FIELDS = ['world_structure', 'composition', 'people', 'motion', 'sound']
CONTINUITY_FIELDS = ['people_costume', 'motion_direction', 'light', 'medium_direction', 'landmarks']


def template():
    return {'schema_version': 2, 'chain': STAGES, 'revision': 1,
            'brief': {'theme': '', 'references': [], 'rendering': 'realistic', 'density': 'elegant',
                      'sound': 'environment', 'spec': {'width': 1920, 'height': 1080, 'fps': 24},
                      'myth_sources': []},
            'world': {'realm':'', 'law':'', 'terrain':'', 'scale':'', 'culture':'', 'motif':'', 'avoid':'', 'overlay':''},
            'space': {'camera_position': '', 'pressure_side': '', 'overflow_edges': [],
                      'architecture_anchors': [], 'rhythm': '', 'anomaly': '', 'people_count': 1,
                      'people_position_action': '', 'negative_space': '', 'anchors': [], 'light_material': ''},
            'pilot_shot': 'S01', 'shots': [{'id': 'S01', 'version': 1, 'facts': {},
             'duration': 5, 'camera_motion': '', 'environment_layers': [], 'references': [],
             'continuity': {k: '' for k in CONTINUITY_FIELDS}}],
            'assets': {}, 'approvals': {}, 'timeline': {'items': [], 'sound': 'environment', 'transition': 'cut'},
            'repairs': [], 'exports': []}


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def token(project, stage):
    if stage == 'space':
        value = [project['brief'],project['world'],project['space'],project['pilot_shot']]
    elif stage == 'pilot':
        shot = project['pilot_shot']
        value = [token(project, 'space'), project['assets'].get(shot, {}).get('keyframe')]
    elif stage == 'storyboard':
        value = [token(project, 'pilot'), project['shots']]
    elif stage == 'continuity':
        value = [token(project, 'storyboard'), project['assets'], project['timeline']]
    else:
        raise ValueError('未知确认阶段。')
    return review.digest(value)


def approved(project, stage):
    receipt = project.get('approvals', {}).get(stage, {})
    return receipt.get('fingerprint') == token(project, stage) and bool(receipt.get('confirmed_by'))


def shot_for(project, identifier):
    found = [s for s in project['shots'] if s['id'] == identifier]
    if len(found) != 1:
        raise ValueError('镜头ID不存在或重复。')
    return found[0]


REALMS = ('palace', 'kunlun', 'dragon', 'nether', 'primal', 'classic', 'civilization')


def filled(x):
    return isinstance(x,str) and bool(x.strip())


def distinct(xs):
    return {x.strip() for x in xs if filled(x)} if isinstance(xs,list) else set()


def world_errors(project):
    w=project.get('world',{})
    found=[]
    if project.get('schema_version')!=2 or w.get('realm') not in REALMS:
        found.append('请建立 v2 世界设定，旧单在原包查询。')
    for key in ('law','terrain','scale','culture','motif','avoid'):
        if not filled(w.get(key)): found.append('世界设定缺少 '+key)
    if w.get('overlay') not in ('','civilization') or (w.get('overlay') and w.get('realm')=='civilization'):
        found.append('仅可在其他主世界叠加文明层。')
    if w.get('realm')=='civilization' or w.get('overlay'):
        for key in ('resource','public_space','trace'):
            if not filled(w.get(key)) or w[key].strip().startswith('待定'): found.append('文明层缺少 '+key)
    sources=project['brief'].get('myth_sources')
    if not isinstance(sources,list) or not sources: return found+['须标注原创、用户设定、待核或已核出处。']
    for ref in sources:
        if not isinstance(ref,dict) or not filled(ref.get('entity')) or ref.get('status') not in ('verified','user','original','pending'):
            found.append('神话条目或状态无效。');continue
        needed={'verified':['source_title','locator','source_quote'], 'user':['locator'], 'original':['original_addition'], 'pending':[]}
        if any(not filled(ref.get(k)) for k in needed[ref['status']]):found.append('出处证据或原创说明不全。')
        if ref['status']=='pending' and project['brief'].get('strict_source'):found.append('严格据典项目须先核实待核条目。')
        if project['brief'].get('strict_source') and (ref['status']!='verified' or ref.get('original_addition')):found.append('严格据典模式不可将补写归入原文。')
    return found


def fact_errors(facts,realm):
    required=('camera_position','rhythm','anomaly','people_position_action','negative_space','light_material')
    errors=[f'场景缺少 {k}' for k in required if not filled(facts.get(k))]
    if len(distinct(facts.get('anchors')))<3:errors.append('须有三个不同的地貌、遗迹、生态或建筑识别点。')
    if realm=='palace' and facts.get('composition','giant')=='giant':
        if not filled(facts.get('pressure_side')) or len(distinct(facts.get('overflow_edges')))<2:errors.append('天宫巨构须写压框侧和两条出框边。')
        if len(distinct(facts.get('architecture_anchors')))<3:errors.append('天宫巨构至少三个中国建筑锚点。')
    if facts.get('composition','giant') not in ('giant','open'):errors.append('构图类型无效。')
    if type(facts.get('people_count')) is not int or not 0<=facts['people_count']<=5:errors.append('前景可辨人物数为0–5；远景人群另记。')
    return errors


def errors(project):
    found = []
    brief = project['brief']
    found.extend(world_errors(project))
    if not filled(brief.get('theme')):
        found.append('缺创意主题。')
    if brief.get('rendering') not in ('realistic', 'guoman') or brief.get('density') not in ('elegant', 'ornate'):
        found.append('写实／国漫和清雅／极繁档位无效。')
    if brief.get('sound') not in ('environment', 'silent', 'original'):
        found.append('本地装配仅支持环境原轨、静音、原声；旁白混音另交宿主。')
    spec = brief.get('spec', {})
    if any(type(spec.get(k)) is not int or spec[k] <= 0 for k in ('width', 'height', 'fps')):
        found.append('交付宽、高、帧率须为正整数。')
    found.extend(fact_errors(project['space'],project.get('world',{}).get('realm')))
    ids = [s.get('id') for s in project['shots']]
    if not ids or len(ids) != len(set(ids)) or any(not re.fullmatch(r'S\d{2,}', s or '') for s in ids):
        found.append('镜头ID须唯一，格式S01等。')
    if project.get('pilot_shot') not in ids:
        found.append('主镜必须存在。')
    for shot in project['shots']:
        found.extend(f'{shot["id"]}: {e}' for e in fact_errors({**project['space'], **shot.get('facts', {})},project.get('world',{}).get('realm')))
        if type(shot.get('duration')) is not int or not 3 <= shot['duration'] <= 45:
            found.append(f'{shot["id"]}: 视频目标时长须为3–45整数秒。')
        if not shot.get('camera_motion') or len(shot.get('environment_layers', [])) > 2:
            found.append(f'{shot["id"]}: 一条运镜及至多两层环境运动。')
        if any(not shot.get('continuity', {}).get(k) for k in CONTINUITY_FIELDS):
            found.append(f'{shot["id"]}: 连戏事实未填写。')
    return found


def asset_ok(asset):
    if not asset or asset.get('qc', {}).get('status') != 'pass':
        return False
    path = Path(asset.get('file', ''))
    return path.is_file() and media.fingerprint(path)['sha256'] == asset.get('sha256')


def gate(project, stage, shot_id=None):
    if stage in ('space', 'pilot'):
        problems = fact_errors(project['space'],project.get('world',{}).get('realm'))
        problems.extend(world_errors(project))
        shot_for(project,project['pilot_shot'])
        if not filled(project['brief'].get('theme')):
            problems.append('缺创意主题。')
        if project['brief'].get('rendering') not in ('realistic', 'guoman') or project['brief'].get('density') not in ('elegant', 'ornate'):
            problems.append('写实／国漫和清雅／极繁档位无效。')
    else:
        problems = errors(project)
    if problems:
        raise ValueError('; '.join(problems))
    if stage == 'space':
        return
    if not approved(project, 'space'):
        raise ValueError('空间事实卡未确认或已变更。')
    if stage == 'pilot':
        asset = project['assets'].get(project['pilot_shot'], {}).get('keyframe')
        if not asset_ok(asset) or asset['qc'].get('space',token(project,'space'))!=token(project,'space'):
            raise ValueError('主镜关键帧未完成真实文件登记和人工验收。')
        return
    if not approved(project, 'pilot'):
        raise ValueError('主镜试样未确认或已变更。')
    gate(project,'pilot')
    if stage == 'storyboard':
        return
    if not approved(project, 'storyboard'):
        raise ValueError('分镜未确认或已变更。')
    if stage == 'video':
        image=project['assets'].get(shot_id, {}).get('keyframe')
        if not asset_ok(image) or image['qc'].get('space',token(project,'space'))!=token(project,'space'):
            raise ValueError('此镜关键帧未通过验收。')
        return
    if stage == 'continuity':
        items = project['timeline'].get('items', [])
        if not items or len({i['shot_id'] for i in items}) != len(items):
            raise ValueError('时间线为空或镜头重复。')
        for item in items:
            identifier = item['shot_id']
            shot_for(project, identifier)
            clip=project['assets'].get(identifier, {}).get('video')
            if not asset_ok(clip) or clip['qc'].get('space',token(project,'space'))!=token(project,'space'):
                raise ValueError(f'{identifier}: 视频未通过逐镜人工验收。')
        return
    if stage == 'assembly':
        gate(project, 'continuity')
        if not approved(project, 'continuity'):
            raise ValueError('连续性未确认或素材／时间线已变更。')
        return
    raise ValueError('未知关卡。')


def check_generation(path, action, shot_id):
    project = read(path)
    shot_for(project, shot_id)
    kind = 'keyframe' if action=='image' else 'video'
    if kind in project['assets'].get(shot_id, {}):raise ValueError('已有登记素材，先核对原单；另做版本须先登记返修。')
    if action == 'image':
        if shot_id == project['pilot_shot'] and not approved(project, 'pilot'):
            gate(project, 'space')
            if not approved(project, 'space'):
                raise ValueError('主镜试样前确认空间事实卡。')
        else:
            gate(project, 'storyboard')
            if not approved(project, 'storyboard'):
                raise ValueError('扩展关键帧前确认分镜。')
    else:
        gate(project, 'video', shot_id)


def mutate(path, operation):
    path = Path(path).resolve()
    with jobs.state_lock(path):
        project = read(path)
        result = operation(project)
        jobs.save(path, project)
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    sub = commands.add_parser('init')
    sub.add_argument('--project', required=True)
    for name in ('validate', 'approve', 'register', 'qc', 'revise', 'gate'):
        sub = commands.add_parser(name)
        sub.add_argument('--project', required=True)
        if name in ('approve', 'gate'):
            sub.add_argument('--stage', required=True)
        if name in ('register', 'qc', 'revise', 'gate'):
            sub.add_argument('--shot-id')
        if name in ('register', 'qc'):
            sub.add_argument('--kind', choices=('keyframe', 'video'), required=True)
        if name == 'register':
            sub.add_argument('--file', required=True)
            sub.add_argument('--state')
            sub.add_argument('--rights-note')
        if name == 'qc':
            sub.add_argument('--report', required=True)
        if name == 'approve':
            sub.add_argument('--confirmed-by', required=True)
            sub.add_argument('--report', help='连续性人工检查JSON')
        if name == 'revise':
            sub.add_argument('--request', required=True)
    args = parser.parse_args()
    path = Path(args.project).resolve()
    if args.command == 'init':
        path.parent.mkdir(parents=True, exist_ok=True)
        jobs.save(path, template(), create=True)
        result = {'status': 'needs_user_brief', 'project': str(path), 'generation_tasks': 0}
    elif args.command == 'validate':
        project = read(path)
        result = {'errors': errors(project), 'chain': STAGES, 'generation_tasks': 0,
                  'fingerprints': {s: token(project, s) for s in ('space', 'pilot', 'storyboard', 'continuity')}}
    elif args.command == 'gate':
        gate(read(path), args.stage, args.shot_id)
        result = {'status': 'gate_pass', 'stage': args.stage}
    else:
        def change(project):
            if args.command == 'approve':
                if not args.confirmed_by.strip():raise ValueError('缺少用户确认证据。')
                gate(project, args.stage)
                evidence = read(args.report) if args.report else None
                if args.stage == 'continuity':
                    if not evidence or not filled(evidence.get('reviewer')) or evidence.get('fingerprint') != token(project, 'continuity'):
                        raise ValueError('连续性报告必须绑定当前fingerprint并记录真人审核人。')
                    if any(evidence.get('checks', {}).get(k) != 'pass' for k in CONTINUITY_FIELDS):
                        raise ValueError('连续性各项未通过。')
                project['approvals'][args.stage] = {'fingerprint': token(project, args.stage),
                    'confirmed_by': args.confirmed_by, 'evidence': evidence, 'at_ms': time.time_ns() // 1_000_000}
            elif args.command == 'register':
                shot_for(project, args.shot_id)
                if args.kind in project['assets'].get(args.shot_id,{}):raise ValueError('该位置已有资产，请先登记返修。')
                check_generation(path, 'image' if args.kind=='keyframe' else 'video', args.shot_id)
                info = media.probe(args.file, decode=True)
                expected = 'image' if args.kind == 'keyframe' else 'video'
                if info['type'] != expected:
                    raise ValueError('媒体类型与登记用途不符。')
                receipt = str(Path(args.state).resolve()) if args.state else None
                if receipt:
                    row = read(receipt)
                    if row.get('shot_id') != args.shot_id or row.get('project') != str(path) or not row.get('task_id'):
                        raise ValueError('任务与当前项目或镜号不匹配；授权复用另走外部素材登记。')
                    if row.get('action') not in (('image',) if expected=='image' else ('text45','animate45','text-video','animate','remix')):
                        raise ValueError('原单与登记媒体类型不符。')
                    if row.get('status') not in ('succeed', 'succeeded') or row.get('download', {}).get('sha256') != info['sha256']:
                        raise ValueError('任务未成功或登记文件与下载记录不符。')
                if not receipt and not (args.rights_note or '').strip():raise ValueError('外部素材必须另记使用权依据。')
                info.update(state=receipt,rights_note=args.rights_note or '',qc={'status':'pending'})
                project['assets'].setdefault(args.shot_id, {})[args.kind] = info
            elif args.command == 'qc':
                asset = project['assets'].get(args.shot_id, {}).get(args.kind)
                report = read(args.report)
                if not asset or report.get('sha256') != asset['sha256'] or not filled(report.get('reviewer')):
                    raise ValueError('QC报告未绑定媒体哈希和真实审核人。')
                if media.fingerprint(asset['file'])['sha256'] != asset['sha256']:
                    raise ValueError('媒体已变更，重新登记和验收。')
                fields = QC_FIELDS if args.kind == 'video' else QC_FIELDS[:3]
                checks = report.get('checks', {})
                if any(checks.get(k) not in ('pass', 'fail', 'pending') for k in fields):
                    raise ValueError('QC检查字段须为pass／fail／pending。')
                status = 'fail' if any(checks[k] == 'fail' for k in fields) else (
                    'pending' if any(checks[k] == 'pending' for k in fields) else 'pass')
                asset['qc'] = {'status': status, 'report': report, 'space':token(project,'space')}
                return {'status': 'qc_' + status + '_recorded', 'generation_tasks': 0}
            else:
                shot = shot_for(project, args.shot_id)
                request = read(args.request)
                if not request.get('keep') or not request.get('change') or not request.get('confirmed_by'):
                    raise ValueError('返修须有保留项、修改项和用户确认。')
                snapshot = copy.deepcopy(project['assets'].get(args.shot_id, {}))
                scope = request.get('scope', 'keyframe_and_video')
                if scope not in ('video', 'keyframe_and_video'):
                    raise ValueError('返修scope须为video或keyframe_and_video。')
                shot['version'] += 1
                project['revision'] += 1
                if scope == 'video':
                    project['assets'].get(args.shot_id, {}).pop('video', None)
                else:
                    project['assets'].pop(args.shot_id, None)
                project['approvals'].pop('storyboard', None)
                project['approvals'].pop('continuity', None)
                if args.shot_id == project['pilot_shot'] and scope != 'video':
                    project['approvals'].pop('pilot', None)
                project['repairs'].append({'shot_id': args.shot_id, 'version': shot['version'],
                                           'request': request, 'previous_assets': snapshot, 'generation_tasks': 0})
            return {'status': args.command + '_recorded', 'generation_tasks': 0}
        result = mutate(path, change)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, KeyError, TypeError) as exc:
        sys.exit(str(exc))
