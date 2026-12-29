"""2.1 feature tests. Synthetic media and local plans only."""
import csv,copy,os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import cinema as c, direction as d, rework, take

class Cases(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory(dir=os.environ.get('CINEMA_TEST_TMP'));self.addCleanup(t.cleanup);self.base=Path(t.name)
        self.ex=Path(__file__).resolve().parents[1]/'examples';self.plan=self.ex/'action-plan.json';self.rtfile=self.base/'runtime.json'
        self.p=c.read_json(self.plan);self.rt=c.runtime_for(self.p,None);self.s=self.p['shots'][1];self.bs=self.s['nine']['beats']
        self.out=self.base/'out';guard=patch('socket.socket.connect',side_effect=AssertionError('offline'));guard.start();self.addCleanup(guard.stop)
    def propose(self,issue):
        note=c.read_json(self.ex/('fix-'+issue+'.json'))
        res=rework.make(note,self.out,self.plan,self.rtfile);self.assertEqual(res['generation_tasks'],0);self.assertFalse(self.rtfile.exists())
        return c.read_json(self.out/'proposal.json')
    def apply(self,p):
        c.revise(self.p,self.rt,'S02',p,'test only');return c.effective_plan(self.p,self.rt)
    def test_board(self):
        c.prepare(self.p,self.rt,self.ex,self.out)
        with (self.out/'direction.csv').open(encoding='utf-8-sig') as f:self.assertEqual(len(list(csv.reader(f))),8)
        self.assertEqual(len(d.MODES),9);self.assertEqual(len(d.ISSUES),10)
    def test_missing_card(self):
        self.bs[1].pop('direction')
        with self.assertRaises(ValueError):c.validate(self.p)
    def test_double_accent(self):
        self.bs[0]['direction']['accent']='peak'
        with self.assertRaises(ValueError):c.validate(self.p)
    def test_out_of_sync(self):
        self.bs[1]['direction']['pace']='忽然停下'
        with self.assertRaises(ValueError):c.validate(self.p)
    def test_camera_mode(self):
        self.bs[0]['direction']['mode']='other'
        with self.assertRaises(ValueError):c.validate(self.p)
    def test_impact(self):
        proposal=self.propose('impact');r=self.apply(proposal)
        self.assertEqual([s['revision'] for s in r['shots']],[1,2,1])
        for i in [0,2]:self.assertEqual(r['shots'][i],self.p['shots'][i])
        self.assertIn('湿袖仍向前',r['shots'][1]['prompt']);self.assertEqual(r['shots'][1]['nine']['camera'],self.s['nine']['camera'])
    def test_shift_and_preview(self):
        r=self.apply(self.propose('shift'));bs=r['shots'][1]['nine']['beats']
        self.assertEqual([b['end'] for b in bs],[1.1,3.4,5]);self.assertEqual(bs[1]['start'],1.1)
        c.save_runtime(self.rtfile,self.rt)
        a=take.run(['--shot','S02','--plan',str(self.plan),'--runtime',str(self.rtfile),'--dry-run'])
        self.assertEqual(a['settings']['duration'],5);self.assertEqual(a['skillVersion'],'2.1.0');self.assertEqual(a['planned_tasks'],1);self.assertEqual(a['network_requests'],0)
        self.assertEqual(a['prompt'],r['shots'][1]['prompt']);self.assertIn('1.1–3.4秒',a['prompt'])
    def test_wrong_boundary(self):
        for n in [-1,0,3.4,7,1.6,True]:
            with self.assertRaises(ValueError):d.replace_one(self.s,1,'shift',n)
    def test_camera_without_retiming(self):
        r=self.apply(self.propose('blur'))['shots'][1]
        self.assertIn('退半个景别',r['prompt']);self.assertEqual(r['nine']['action'],self.s['nine']['action']);self.assertEqual(r['continuity'],self.s['continuity'])
    def test_stale_revision(self):
        p=self.propose('impact');self.apply(p)
        with self.assertRaises(ValueError):self.apply(p)
    def test_other_shot(self):
        p=self.propose('impact')
        with self.assertRaises(ValueError):c.revise(self.p,self.rt,'S03',p,'wrong')
    def test_modified_proposal(self):
        p=self.propose('impact');p['changes']['duration']=8
        with self.assertRaises(ValueError):self.apply(p)
    def test_changed_attachment(self):
        p=self.propose('impact');self.rt['shots']['S02']={'revision':1,'attachment':{'media_sha256':'a'*64}}
        with self.assertRaises(ValueError):self.apply(p)
    def test_no_media_no_claim(self):
        n=c.read_json(self.ex/'outside.json');r=rework.make(n,self.out)
        self.assertEqual(r['evidence'],'hypothesis');self.assertFalse((self.out/'proposal.json').exists())
        with self.assertRaises(ValueError):rework.make(dict(n,at=1.2),self.base/'fake')
    def test_legacy(self):
        p=c.read_json(self.ex/'text-plan.json');c.validate(p);s=p['shots'][1]
        change=d.replace_one(s,2,'slow','本拍开始即见变化');self.assertIn('本拍开始即见变化',change['prompt'])
    def test_evidence(self):
        q={'checks':{k:{'result':'passed','evidence':[{'time_seconds':2}]} for k in c.QC_DIMENSIONS}}
        d.peak_evidence(self.s,q)
        for k in ('physics','readability','camera','tempo'):
            x=copy.deepcopy(q);x['checks'][k]['evidence'][0]['time_seconds']=3.4
            with self.assertRaises(ValueError):d.peak_evidence(self.s,x)
    def test_scanned_media(self):
        media=self.base/'local.mp4';idx=self.base/'scan.json';c.ffmpeg(['-f','lavfi','-i','testsrc2=size=320x180:rate=24:duration=5','-c:v','libx264','-n',str(media)])
        c.save_new(idx,{'start':0,'end':5,'media_sha256':c.file_hash(media)})
        n=dict(c.read_json(self.ex/'fix-impact.json'),basis='assistant',observation='仅为时间映射单测，不是实际演员观察',at=2.1)
        a=rework.make(n,self.out,self.plan,self.rtfile,idx,media);self.assertEqual(a['visual_qc'],'not_run')
        for at in [0,4,5]:
            with self.assertRaises(ValueError):rework.make(dict(n,at=at),self.base/'bad',self.plan,self.rtfile,idx,media)
        with media.open('ab') as f:f.write(b'changed')
        with self.assertRaises(ValueError):rework.make(n,self.base/'hash',self.plan,self.rtfile,idx,media)
    def test_all_modes_and_issues(self):
        for mode in d.MODES:
            self.bs[1]['direction']['mode']=mode;c.validate(self.p)
        for k in d.ISSUES:
            new=d.replace_one(self.s,2,k,'演员身形先停，衣袖轻摆')
            self.assertNotEqual(self.s['prompt'],new['prompt'])

if __name__=='__main__': unittest.main(verbosity=2)
