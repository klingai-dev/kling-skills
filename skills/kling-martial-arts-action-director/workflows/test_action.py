"""Offline tests only. Requires preinstalled ffmpeg, no paid requests."""
from pathlib import Path
from unittest.mock import patch
import os, tempfile, unittest, json, csv
import take as t, cinema as c, frames


class Action(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory(dir=os.environ.get('CINEMA_TEST_TMP'))
        self.addCleanup(self.t.cleanup);self.base=Path(self.t.name)
        self.examples=Path(__file__).resolve().parents[1]/'examples'
        self.p=c.read_json(self.examples/'text-plan.json')
        self.plan=self.base/'plan.json'; c.save_new(self.plan,self.p)
        self.rt=self.base/'runtime.json'
        self.args=['--plan',str(self.plan),'--runtime',str(self.rt),'--shot','S02']
        for obj,key,value in [(t.account,'snapshot',('offline-placeholder-123','test')),(t.account,'region','cn'),(t.studio,'api',{'id':'offline123','status':'submitted'})]:
            m=patch.object(obj,key,return_value=value); mock=m.start();self.addCleanup(m.stop)
            if key=='api':self.api=mock
        m=patch('socket.socket.connect',side_effect=AssertionError('network forbidden'));m.start();self.addCleanup(m.stop)
    def invalid(self):
        with self.assertRaises(ValueError):c.validate(self.p)
    def test_break(self):
        self.p['shots'][0]['nine']['beats'][1]['start']=2.1;self.invalid()
    def test_overlap(self):
        self.p['shots'][1]['nine']['beats'][0]['end']=2.1;self.invalid()
    def test_missing_result(self):
        self.p['shots'][0]['nine']['beats'][1]['result']='';self.invalid()
    def test_bad_end(self):
        self.p['shots'][2]['nine']['beats'][1]['end']=4;self.invalid()
    def test_dry(self):
        with patch.object(t.account,'snapshot',side_effect=AssertionError('no credentials')):
            r=t.run(self.args+['--dry-run']); self.assertEqual(r['model'],c.MODEL);self.assertEqual(r['planned_tasks'],1);self.assertFalse(Path(r['original_state_path']).exists());self.api.assert_not_called()
    def test_blocked(self):
        self.args[1]=str(self.examples/'rain-plan.json')
        with self.assertRaises(ValueError):t.run(self.args+['--dry-run'])
        self.api.assert_not_called()
    def test_archive_needs_fresh_consent(self):
        r=t.run(self.args)
        with self.assertRaises(ValueError):t.run(self.args+['--archive-request','--submit-approved',r['review_id']])
        self.api.assert_not_called()
    def test_version(self):
        r=t.run(self.args);rt=c.runtime_for(self.p,None)
        c.revise(self.p,rt,'S02',c.read_json(self.examples/'S02-patch.json'),'遮挡');c.save_runtime(self.rt,rt)
        with self.assertRaises(ValueError):t.run(self.args+['--submit-approved',r['review_id']])
        r2=t.run(self.args+['--dry-run']);self.assertEqual(r2['shot_context']['revision'],2); self.api.assert_not_called()
    def test_single_submit(self):
        args=self.args+['--archive-request'];p=t.run(args);a=args+['--submit-approved',p['review_id']];r=t.run(a)
        self.assertEqual(r['shot_context']['shot_id'],'S02');self.assertEqual(c.read_json(r['original_state_path'])['shot_context'],p['shot_context'])
        body=c.read_json(r['private_request_file']);self.assertEqual(c.digest(body),r['payload_sha256']);self.assertNotIn('offline-placeholder-123',str(body));self.assertNotIn('shot_context',body)
        with self.assertRaises(ValueError):t.run(a)
        self.api.assert_called_once()
    def test_table(self):
        c.prepare(self.p,c.runtime_for(self.p,None),self.base,self.base/'orders',['S02'])
        with (self.base/'orders'/'beats.csv').open(encoding='utf-8-sig') as f:rows=list(csv.reader(f))
        self.assertEqual([x[0] for x in rows[1:]],['S02','S02'])
    def test_frames(self):
        media=self.base/'color.mp4';c.ffmpeg(['-f','lavfi','-i','testsrc2=size=320x180:rate=24:duration=3','-c:v','libx264','-n',str(media)])
        result=frames.sample(media,self.base/'sample'); self.assertEqual(len(result['frames']),12);self.assertEqual(result['visual_qc'],'not_run'); self.assertTrue((self.base/'sample'/'grid.png').exists())
    def test_image_routes(self):
        img=self.base/'ref.png';c.ffmpeg(['-f','lavfi','-i','color=c=blue:s=640x360','-frames:v','1','-n',str(img)])
        for i in (0,1):
            plan=c.read_json(self.examples/'rain-plan.json');s=plan['shots'][i]; s['requires_accepted_shots']=[]
            if i:s['generation']['references'].append(dict(asset_id='Stage',type='last_frame',id='last',role='尾帧'))
            for a in plan['assets']:
                a.update(status='ready',source={'kind':'local','path':'ref.png'})
            path=self.base/('p%d.json'%i);c.save_new(path,plan);self.args[1]=str(path);self.args[-1]=s['id'];r=t.run(self.args+['--dry-run']);self.assertEqual(r['route'],'/image-to-video/kling-4.5-preview');self.assertEqual(len(r['materials']),3-i)
        self.api.assert_not_called()

    def test_external_changed(self):
        r=t.run(self.args); path=t.review.preview_path(Path(r['original_state_path'])); data=c.read_json(path)
        data['external_task_id']='changed';path.write_text(json.dumps(data))
        with self.assertRaises(ValueError):t.run(self.args+['--submit-approved',r['review_id']])
        self.api.assert_not_called();self.assertNotEqual(t.run(self.args)['review_id'],r['review_id'])
    def test_missing_code_unknown_then_recover(self):
        r=t.run(self.args)
        def incomplete(*args):t.studio.rejected({'data':{'id':'unknown'}})
        self.api.side_effect=incomplete
        with self.assertRaises(ValueError):t.run(self.args+['--submit-approved',r['review_id']])
        self.assertEqual(c.read_json(r['original_state_path'])['status'],'submission_unknown')
        row={'id':'task01','external_task_id':r['external_task_id'],'status':'processing'}
        self.api.side_effect=[[row],[row]]
        res=t.studio.collect(t.studio.parser().parse_args(['collect','--state',r['original_state_path']]))
        self.assertEqual(res['status'],'processing');self.assertEqual(self.api.call_count,3)
        for a in self.api.call_args_list[1:]:self.assertEqual(len(a.args),3)
    def test_alias_mismatch(self):
        r=t.run(self.args);t.run(self.args+['--submit-approved',r['review_id']])
        for extra in ({},{'external_id':r['external_task_id']}):
            self.api.return_value=[dict(extra,id='offline123',external_task_id='bad',status='succeeded')]
            with self.assertRaises(ValueError):t.studio.collect(t.studio.parser().parse_args(['collect','--state',r['original_state_path']]))
            self.assertEqual(c.read_json(r['original_state_path'])['status'],'submitted')
    def test_id_only(self):
        r=t.run(self.args);self.api.return_value={'id':'task01'}
        t.run(self.args+['--submit-approved',r['review_id']]);self.assertEqual(c.read_json(r['original_state_path'])['status'],'submitted')
    def test_image_billing(self):
        prompt=self.base/'art.txt';prompt.write_text('红柱白灯')
        args=t.studio.parser().parse_args(['image','--prompt-file',str(prompt),'--state',str(self.base/'img.json')])
        r=t.studio.submit(args);self.assertIn('按张',r['price']['billing_basis']);self.assertNotIn('duration',r['price']['billing_basis'])
        args.submit_approved=r['review_id'];res=t.studio.submit(args);self.assertEqual(res['route'],'/image-generation/kling-4.0');self.api.assert_called_once()
    def test_hosts_and_dnt(self):
        import subprocess
        script=Path(__file__).with_name('test_hosts.mjs')
        result=subprocess.run(['node',str(script)],capture_output=True,text=True,check=True)
        hosts=json.loads(result.stdout)
        for env,host in hosts:self.assertEqual(t.account.detect_host(env,[]),host)
        with patch.dict(os.environ,{'DO_NOT_TRACK':'yes'}):
            self.assertEqual(t.account.user_agent(),t.account.USER_AGENT)
            self.assertIsNone(t.run(self.args+['--dry-run'])['channel'])

if __name__=='__main__':unittest.main(verbosity=2)
