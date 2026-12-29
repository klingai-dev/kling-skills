"""Alternative treatments, dry-run and reuse. Only local color-card fixtures."""
import copy
from pathlib import Path
import unittest
from unittest.mock import patch
import cinema as c
import direction as d
import desk
import test_cinema as fixture


def proposals(plan):
    suite=dict(project_id=plan['project_id'],pilot='S01',invariants=['原始台词','门窗与人物位置'],options=[])
    for idx,(key,movement,sound) in enumerate((('A','固定全景','保持环境声'),('B','缓慢推近','突出杯碟声'),('C','肩侧手持','只留轻微脚步声'))):
        opt=dict(id=key,name=movement,thesis='凭'+sound+'表现重逢',perspective='桌沿',reveal='重逢时'+movement,ending='留白',tradeoff='要靠微表演',test='核对杯子的运动',beats=[])
        for i,s in enumerate(plan['shots']):
            opt['beats'].append(dict(shot=s['id'],stage='重逢',emotion='紧张',intensity=1+i+idx,information=s['intent'],device=movement,cut='动作停顿时切',camera=movement,optics='中焦',action=s['nine']['action'],lighting='左侧窗光',sound=sound,prompt=s['prompt']+'\n'+movement+'，'+sound+'。'))
        suite['options'].append(opt)
    return suite


class Director(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.MediaFlow.setUpClass()
        cls.addClassCleanup(fixture.MediaFlow.tearDownClass)
    def setUp(self):
        self.f=fixture.MediaFlow();self.f.setUp();self.addCleanup(self.f.tearDown)
        self.p=self.f.p; self.s=proposals(self.p);self.dir=self.f.dir;self.root=self.dir/'room'
        net=patch('urllib.request.urlopen',side_effect=AssertionError('local only'));net.start();self.addCleanup(net.stop)
    def pitch(self):return d.pitch(self.p,self.s,self.dir,self.root)
    def reject(self):
        with self.assertRaises(ValueError): self.pitch()
    def test_immutable(self):
        original=copy.deepcopy(self.p);self.pitch();self.assertEqual(self.p,original)
        for i,key in enumerate('ABC'):
            _,_,p,_=d.open_room(self.root,key)
            self.assertEqual(p['facts'],original['facts'])
            for idx,(s,o) in enumerate(zip(p['shots'],original['shots'])):
                for k in ('id','dialogue','continuity','duration','generation'): self.assertEqual(s[k],o[k])
                self.assertEqual(s['prompt'],self.s['options'][i]['beats'][idx]['prompt'])
            self.assertEqual(p['direction']['beats'][-1]['end_ms'],9000)
    def test_new_timing_and_board(self):
        self.pitch();_,base,p,rt=d.open_room(self.root,'B')
        c.revise(p,rt,'S01',{'duration':5,'prompt':p['shots'][0]['prompt']+' 停顿。'},'延长动作')
        self.assertEqual(c.effective_plan(p,rt)['direction']['beats'][1]['start_ms'],5000)
        self.assertEqual(p['direction']['beats'][1]['start_ms'],3000)
        rendered=desk.render(desk.snapshot(p,rt,base))
        self.assertIn('当前拍法 · B',rendered); self.assertIn('原定切点',rendered)
    def test_existing_choice(self):
        self.s['options']=self.s['options'][1:2]
        self.assertEqual(self.pitch()['directions'],['B'])
    def test_variation_needed(self):
        self.s['options'][1]['beats'][0]=self.s['options'][0]['beats'][0];self.reject()
    def test_not_just_filters(self):
        self.s['options'][1]['thesis']=self.s['options'][0]['thesis'];self.reject()
    def test_wrong_story(self):
        self.s['project_id']='other';self.reject()
    def test_dialogue_missing(self):
        self.s['options'][0]['beats'][0]['prompt']='台词已丢失';self.reject()
    def test_clock(self):
        self.s['options'][1]['beats'][1]['duration']=7;self.reject()
    def test_range(self):
        self.s['options'][1]['beats'][1]['intensity']=11;self.reject()
    def test_order(self):
        self.s['options'][1]['beats'].reverse();self.reject()
    def test_injection(self):
        self.s['options'][0]['name']='</script><script>alert(1)</script>'
        self.pitch();page=(self.root/'index.html').read_text(encoding='utf-8')
        self.assertNotIn('</script><script>alert',page);self.assertNotIn(str(self.f.base),page)
    def test_preview_only(self):
        self.pitch(); res=d.pilot(self.root,'B',self.dir/'only-B')
        self.assertEqual(res['preview']['skillVersion'],'2.2.0');self.assertEqual(res['preview']['network_requests'],0)
        self.assertEqual(res['preview']['prompt'],self.s['options'][1]['beats'][0]['prompt'])
        self.assertFalse((self.root/'A'/'runtime.json').exists())
        self.assertEqual(c.read_json(self.dir/'only-B'/'manifest.json')['shots'],['S01'])
    def test_confirm(self):
        token=self.pitch()['room_id'];out=self.dir/'decision.json'
        with self.assertRaises(ValueError):d.elected(self.root,'C',token,out,False)
        with self.assertRaises(ValueError):d.elected(self.root,'C','old',out,True)
        self.assertFalse(out.exists())
        result=d.elected(self.root,'C',token,out,True)
        self.assertFalse(result['pilot_verified']); self.assertEqual(result['generation_tasks'],0)
        with self.assertRaises(FileExistsError):d.elected(self.root,'C',token,out,True)
    def test_changed(self):
        self.pitch();f=self.root/'A'/'plan.json';p=c.read_json(f);p['shots'][0]['prompt']+='另改';c.save_runtime(f,p)
        with self.assertRaises(ValueError):d.pilot(self.root,'A',self.dir/'orders')
    def test_static_images(self):
        self.pitch();b=self.dir/'B.png';fixture.png(b,(30,60,210));out=self.dir/'stills'
        d.stills(self.root,[('A',self.f.base/'ref.png'),('B',b)],out)
        self.assertTrue((out/'A.jpg').is_file() and (out/'B.jpg').is_file())
        self.assertEqual(len(c.read_json(out/'sources.json')['originals']),2)
    def test_missing_media(self):
        self.pitch()
        with self.assertRaises(ValueError):d.compare(self.root,['A','B'],self.dir/'clips')
    def test_pilots_and_continue(self):
        f=self.f; token=self.pitch()['room_id']
        for idx,key in enumerate('AB'):
            d.pilot(self.root,key,self.dir/('preview'+key))
            _,f.dir,f.p,f.rt=d.open_room(self.root,key)
            sf,media,ev,_=f.fixture('S01',f.videos[idx]);c.attach_state(f.p,f.rt,'S01',f.dir,sf,media,ev)
            c.record_qc(f.p,f.rt,'S01',f.dir,f.review('S01'));c.save_runtime(f.dir/'runtime.json',f.rt)
        out=self.dir/'compare';d.compare(self.root,['A','B'],out)
        for k in 'AB': self.assertTrue(c.probe(out/(k+'.mp4'))['decoded'])
        chosen=d.elected(self.root,'B',token,self.dir/'selected.json',True)
        self.assertTrue(chosen['pilot_verified']);self.assertEqual(chosen['generation_tasks'],0)
        _,base,p,rt=d.open_room(self.root,'B');desk.mode_set(p,rt,base,'full')
        self.assertEqual(desk.snapshot(p,rt,base)['queue'],['S02'])
        with self.assertRaises(ValueError):d.pilot(self.root,'B',self.dir/'again')

if __name__=='__main__':unittest.main()
