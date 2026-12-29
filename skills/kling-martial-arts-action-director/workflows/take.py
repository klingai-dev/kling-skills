"""One planned shot → exact Kling B-end preview; no batch or automatic retry."""
import argparse
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import cinema as c
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import account, review, studio, jobs


def run(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    for k in ['plan', 'shot', 'runtime']:
        p.add_argument('--'+k, required=True)
    p.add_argument('--quote-file')
    p.add_argument('--archive-request',action='store_true',help='With explicit consent retain the actual body locally (includes input images; never headers).')
    group = p.add_mutually_exclusive_group()
    group.add_argument('--dry-run',action='store_true')
    group.add_argument('--submit-approved')
    a=p.parse_args(argv)
    plan=c.read_json(a.plan); c.validate(plan)
    runtime=Path(a.runtime).absolute()
    c.require(runtime != Path(a.plan).absolute() and not runtime.is_symlink(), '须独立项目记录')
    rt=c.runtime_for(plan,runtime)
    c.require(not rt['shots'].get(a.shot,{}).get('attachment'), '已有结果；重拍先明确指定修订')
    base=Path(a.plan).absolute().parent
    with TemporaryDirectory() as tmp:
        dest=Path(tmp)/'one'
        c.prepare(plan,rt,base,dest,[a.shot])
        o=c.read_json(dest/(a.shot+'.workorder.json'))
        s=o['settings']; g=c.selected(c.effective_plan(plan,rt),a.shot)['generation']
        blockers=[r for r in o['blocked_reasons'] if not r.startswith('precision账号声明')]
        c.require(not blockers, '；'.join(blockers))
        state=runtime.parent/'takes'/plan['project_id']/(a.shot+'-r'+str(o['revision'])+'.json')
        c.require(not state.exists() and not state.is_symlink(),'该镜该版已有原单，请只查原单')
        capture=state.with_suffix('.request.json')
        args=argparse.Namespace(action=o['action'],prompt_file=str(dest/(a.shot+'.prompt.txt')),region=account.region(),
              state=str(state),dry_run=a.dry_run,submit_approved=a.submit_approved,quote_file=a.quote_file,
              reference=[],reference_id=[],reference_role=[],first=None,last=None,
              precision_whitelist_file=str(base/g['precision_declaration_file']) if s['prompt_mode']=='precision' else None,**s)
        for m in o['materials']:
            if m['type']=='refer_image':
                args.reference.append(m['source']);args.reference_id.append(m['id']);args.reference_role.append(m['responsibility'])
            else:
                setattr(args,m['id'],m['source'])
        mats=[]; body=studio.build(args,mats)
        c.require(body['settings']==s and o['route']==studio.ROUTES[args.action], '规格与执行层不符')
        c.require(len(mats)==len(o['materials']) and all(all(m[k]==t[k] for k in ('type','id','responsibility','sha256','hash_kind')) for m,t in zip(mats,o['materials'])), '素材或职责变更')
        context={'project_id':plan['project_id'],'shot_id':a.shot,'revision':o['revision'],'spec_sha256':o['spec_sha256'],'plan_sha256':c.digest(plan),'archive_request':a.archive_request}
        args.shot_context=context
        def send(region,route,key,actual):
            if a.archive_request:
                with os.fdopen(os.open(capture,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'w',encoding='utf-8') as f:
                    json.dump(actual,f,ensure_ascii=False)
            return studio.api(region,route,key,actual)
        result=review.handle(args,body,mats,o['route'],send)
        return dict(result,shot_context=context,original_state_path=str(state),private_request_file=str(capture) if a.archive_request else None)

if __name__=='__main__':
    try:
        print(json.dumps(run(),ensure_ascii=False,indent=2))
    except (ValueError,OSError,KeyError,TypeError) as e:
        print(json.dumps({'status':'blocked_or_unknown','reason':str(e),'instruction':'如已有原单，只查原单，不重复提交。'},ensure_ascii=False),file=sys.stderr)
        sys.exit(2)
