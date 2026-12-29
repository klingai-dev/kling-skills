"""Offline desk regressions using synthetic task files only."""
import io
import unittest
from contextlib import redirect_stdout, redirect_stderr
from unittest.mock import patch
import test_cinema as fixture
import cinema as c
import desk as d


class Desk(unittest.TestCase):
    setUpClass=classmethod(fixture.MediaFlow.setUpClass.__func__)
    tearDownClass=classmethod(fixture.MediaFlow.tearDownClass.__func__)
    setUp=fixture.MediaFlow.setUp
    tearDown=fixture.MediaFlow.tearDown
    fixture=fixture.MediaFlow.fixture
    def view(self): return d.snapshot(self.p,self.rt,self.base)
    def mode(self,m,s=None): d.mode_set(self.p,self.rt,self.base,m,s)
    def attach(self,s): return __import__('test_cinema').MediaFlow.attach(self,s)
    def review(self,s,edge=True): return __import__('test_cinema').MediaFlow.review(self,s,edge)
    def accept(self,s): c.record_qc(self.p,self.rt,s,self.base,self.review(s))
    def test_planning_only(self):
        with patch('urllib.request.urlopen',side_effect=AssertionError('offline')):
            self.assertEqual(self.view()['queue'],[])
            self.assertEqual(self.view()['suggestion'],'S01')
    def test_missing_assets(self):
        p=fixture.plan(); rt=c.runtime_for(p,None)
        d.mode_set(p,rt,self.base,'pilot','S01')
        view=d.snapshot(p,rt,self.base)
        self.assertFalse(view['queue']); self.assertTrue(view['rows'][0]['notes'])
    def test_pilot_end(self):
        self.mode('pilot','S01'); self.assertEqual(self.view()['queue'],['S01'])
        self.attach('S01'); self.assertEqual(self.view()['queue'],[])
        self.accept('S01'); self.assertIn('试拍已通过',self.view()['note']); self.assertFalse(self.view()['queue'])
    def test_pilot_dep(self):
        self.mode('pilot','S02'); self.assertFalse(self.view()['queue'])
    def test_invalid_mode(self):
        with self.assertRaises(ValueError): self.mode('pilot','UNK')
        with self.assertRaises(ValueError): self.mode('full','S01')
    def test_step_hold(self):
        self.mode('step');self.attach('S01'); self.assertFalse(self.view()['queue'])
        self.accept('S01'); self.assertEqual(self.view()['queue'],['S02'])
    def test_full_independent(self):
        self.p['shots'][2]['requires_accepted_shots']=[]
        self.mode('full'); self.assertEqual(self.view()['queue'],['S01','S03'])
    def test_failure(self):
        self.attach('S01'); q=self.review('S01'); q['checks']['sound']['result']='failed'
        c.record_qc(self.p,self.rt,'S01',self.base,q)
        self.assertEqual(self.view()['rows'][0]['status'],'待返修')
    def test_bill_unknown(self):
        self.assertEqual(d.bill({'quote':{'amount':5},'billing':[],'usage':{'output_duration':3}}),'扣费未知')
    def test_bill_mixed(self):
        self.assertEqual(d.bill({'billing':[{'charge_type':'cash','amount':'1.00','currency':'CNY','cash_type':'reward_balance'}, {'charge_type':'unit','amount':5,'package_type':'video'}]}),'奖励余额 1.00 人民币元 / 5 视频积分')
    def test_mismatch(self):
        sf,_,_,_=self.fixture()
        with self.assertRaises(ValueError): d.track(self.p,self.rt,self.base,'S02',sf)
    def test_unknown_then_resolved(self):
        self.mode('full'); sf,_,_,st=self.fixture();st['status']='submission_unknown';c.save_runtime(sf,st)
        d.track(self.p,self.rt,self.base,'S01',sf)
        self.assertFalse(self.view()['queue']); self.assertEqual(self.view()['rows'][0]['status'],'受理未知')
        st['status']='processing';c.save_runtime(sf,st)
        self.assertEqual(self.view()['rows'][0]['status'],'生成中')
        st['external_task_id']='another';c.save_runtime(sf,st)
        self.assertEqual(self.view()['rows'][0]['status'],'记录待核')
    def test_prior_costs(self):
        self.attach('S01'); c.revise(self.p,self.rt,'S01',{'prompt':self.p['shots'][0]['prompt']+'保留动作，近景。'},'改拍')
        self.assertEqual(self.view()['rows'][0]['charges'],['V1 · 扣费未知'])
    def test_stale(self):
        self.attach('S01');self.accept('S01');self.rt['shots']['S01']['attachment']['media_sha256']='a'*64
        self.assertEqual(self.view()['verified'],0);self.assertIsNone(self.view()['rows'][0]['media'])
    def test_render(self):
        self.attach('S01');data=self.view();data['story']='<script>BAD</script>';out=d.render(data)
        self.assertIn('<video controls',out);self.assertNotIn('<script>BAD',out)
        self.assertNotIn('fixture-ext',out);self.assertIn('待审片',out)
    def test_trial_preview(self):
        c.prepare(self.p,self.rt,self.base,self.dir/'orders',['S01'])
        result=d.preview_order(self.dir/'orders','S01')
        self.assertEqual(result['skillVersion'],'2.2.0'); self.assertEqual(result['settings']['duration'],3)
        self.assertEqual(result['generation_tasks'],0);self.assertEqual(result['network_requests'],0)
    def test_references_and_first_frame(self):
        ref=self.dir/'input.png'
        c.ffmpeg(['-f','lavfi','-i','color=c=blue:s=640x360:r=1:d=1','-frames:v','1','-threads','1','-update','1','-n',str(ref)])
        for a in self.p['assets']: a['source']['path']=str(ref)
        orig=__import__('test_cinema').plan()
        for i in (0,1):
            s=self.p['shots'][i];s['generation']=orig['shots'][i]['generation'];s['requires_accepted_shots']=[]
        rt=c.runtime_for(self.p,None)
        c.prepare(self.p,rt,self.base,self.dir/'orders',['S01','S02'])
        for sid,n in [('S01',3),('S02',1)]:
            data=d.preview_order(self.dir/'orders',sid)
            self.assertEqual(len(data['materials']),n);self.assertEqual(data['generation_tasks'],0)
    def test_workorders(self):
        p=self.dir/'plan.json';rt=self.dir/'r.json'; c.save_new(p,self.p)
        args=['--plan',str(p),'--runtime',str(rt)]
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            self.assertEqual(d.main(['mode','--mode','pilot','--shot','S01']+args),0)
            self.assertEqual(d.main(['next','--out',str(self.dir/'w'),'--shot','S02']+args),2)
            self.assertEqual(d.main(['next','--out',str(self.dir/'w')]+args),0)
            self.assertEqual(d.main(['board','--out',str(self.dir/'ui')]+args),0)
            self.assertEqual(d.main(['board','--out',str(self.dir/'ui')]+args),2)
        self.assertEqual(c.read_json(self.dir/'w'/'manifest.json')['shots'],['S01'])
        self.assertTrue((self.dir/'ui'/'index.html').is_file())

if __name__=='__main__': unittest.main()
