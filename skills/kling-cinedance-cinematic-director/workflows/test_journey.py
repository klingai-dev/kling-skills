"""One project end to end. Only local color cards and synthetic receipts."""
import unittest
from unittest.mock import patch
import cinema as c
import desk
import takes
import timeedit
import assist
import test_cinema as fixture

class Journey(unittest.TestCase):
    def test_pilot_to_delivery(self):
        fixture.MediaFlow.setUpClass()
        self.addCleanup(fixture.MediaFlow.tearDownClass)
        f=fixture.MediaFlow(); f.setUp(); self.addCleanup(f.tearDown)
        p,rt,b,out=f.p,f.rt,f.base,f.dir
        with patch('urllib.request.urlopen',side_effect=AssertionError('no requests')):
            desk.mode_set(p,rt,b,'pilot','S01')
            ids=desk.snapshot(p,rt,b)['queue']; self.assertEqual(ids,['S01'])
            c.prepare(p,rt,b,out/'pilot',ids)
            self.assertEqual(desk.preview_order(out/'pilot','S01')['generation_tasks'],0)
            f.attach('S01'); c.record_qc(p,rt,'S01',b,f.review('S01'))
            self.assertEqual(desk.snapshot(p,rt,b)['queue'],[])
            desk.mode_set(p,rt,b,'step')
            for sid in ('S02','S03'):
                self.assertEqual(desk.snapshot(p,rt,b)['queue'],[sid]); f.attach(sid)
                c.record_qc(p,rt,sid,b,f.review(sid))
            initial={sid:rt['shots'][sid]['attachment']['media_sha256'] for sid in ('S01','S03')}
            c.assemble(p,rt,b,out/'cut1',width=320,height=180)
            initial_cut=c.file_hash(out/'cut1'/'film.mp4')
            hit=timeedit.locate(p,rt,b,'第2秒到第5秒改成特写，其他部分保留',manifest=out/'cut1'/'manifest.json')
            self.assertEqual(hit['shot_ids'],['S01','S02']); self.assertEqual(hit['generation_tasks'],0)
            for k in [2,3]:
                c.revise(p,rt,'S02',{'prompt':p['shots'][1]['prompt']+' 改用近景'+str(k)},'只改第二镜')
                sf,video,ev,_=f.fixture('S02',f.videos[k-2]);c.attach_state(p,rt,'S02',b,sf,video,ev)
                c.record_qc(p,rt,'S02',b,f.review('S02'))
            versions=takes.versions(p,rt,'S02',b,out/'versions')['versions']
            self.assertEqual(len(versions),3)
            restore=takes.restore(p,rt,'S02',b,'V2',versions[1]['take'],True)
            self.assertEqual(restore['generation_tasks'],0)
            self.assertIsNone(rt['shots']['S02']['qc'])
            task=assist.prepare(p,rt,b,'S02',out/'assist')['task']
            obj=assist.load_task(p,rt,b,task)
            report=assist.export_report(obj,assist.blank(obj),out/'report')['report']
            data=desk.add_findings(desk.snapshot(p,rt,b),p,rt,b,[(task,report)])
            page=desk.render(data)
            self.assertIn('尚不能判断',page); self.assertIn('data-jump=',page)
            self.assertEqual(data['rows'][1]['status'],'待审片')
            self.assertIsNone(rt['shots']['S02']['qc'])
            for sid in ('S02','S03'): c.record_qc(p,rt,sid,b,f.review(sid))
            c.assemble(p,rt,b,out/'cut2',width=320,height=180)
            self.assertEqual(desk.snapshot(p,rt,b)['verified'],3)
            self.assertEqual(initial_cut,c.file_hash(out/'cut1'/'film.mp4'))
            self.assertEqual(initial,{sid:rt['shots'][sid]['attachment']['media_sha256'] for sid in ('S01','S03')})
            self.assertEqual([s['revision'] for s in c.read_json(out/'cut2'/'manifest.json')['shots']],[1,2,1])
            with self.assertRaises(ValueError): timeedit.locate(p,rt,b,'第2秒',manifest=out/'cut1'/'manifest.json')

if __name__=='__main__': unittest.main()
