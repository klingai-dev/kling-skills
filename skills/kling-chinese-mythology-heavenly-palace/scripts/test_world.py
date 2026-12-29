"""Offline world-design regression suite; fixtures never represent customer approval."""
import tempfile, unittest, json, sys, contextlib, io
from pathlib import Path
from unittest.mock import patch
from PIL import Image
import workflow as wf
import world, account, studio, tts


class Worlds(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.dir=Path(t.name)
        self.path=self.dir/'record.json'
        for key in ['account.key_and_source','urllib.request.OpenerDirector.open','studio.api']:
            block=patch(key,side_effect=AssertionError('no account or network'));block.start();self.addCleanup(block.stop)
    def runcli(self,fn,*args):
        with patch.object(sys,'argv',['cmd',args[0],'--project',str(self.path),*map(str,args[1:])]),contextlib.redirect_stdout(io.StringIO()):fn()
    def cmd(self,*args):self.runcli(wf.main,*args)
    def test_matrix(self):
        self.assertEqual(set(wf.REALMS),set(world.ATLAS));laws=set()
        for realm in wf.REALMS:
            for film in [True,False]:
                p=world.draft(realm,'甲',film=film);laws.add(p['world']['law'])
                self.assertEqual(wf.errors(p),[]);self.assertEqual(len(p['shots']),3 if film else 1)
                self.assertIn(p['world']['scale'],world.sheet(p));wf.gate(p,'space')
                self.assertEqual(p['approvals'],{});self.assertFalse(p['assets'])
        self.assertEqual(len(laws),7)
    def test_natural(self):
        for realm in ['classic','primal']:
            p=world.draft(realm,'无建筑');self.assertEqual(p['space']['architecture_anchors'],[]);wf.gate(p,'space')
            p['space']['anchors']=['a','a','a']
            with self.assertRaises(ValueError):wf.gate(p,'space')
    def test_palace(self):
        p=world.draft('palace','宫');p['space']['overflow_edges']=['左','左']
        with self.assertRaises(ValueError):wf.gate(p,'space')
        p['space']['composition']='open';wf.gate(p,'space')
    def test_civil(self):
        for r in wf.REALMS[:-1]:
            p=world.draft(r,'甲',True)
            with self.assertRaises(ValueError):wf.gate(p,'space')
            p['world'].update(resource='砂',public_space='砂台',trace='槽');wf.gate(p,'space')
        with self.assertRaises(ValueError):world.draft('civilization','甲',True)
    def test_source(self):
        p=world.draft('classic','出处');b=p['brief'];b['strict_source']=True
        for status in ['original','pending','user','verified','invented']:
            b['myth_sources']=[dict(entity='测试文句',status=status)]
            with self.assertRaises(ValueError):wf.gate(p,'space')
        b['myth_sources']=[dict(entity='测试',status='verified',source_title='fixture',locator='fixture',source_quote='fixture')];wf.gate(p,'space')
    def test_ledger(self):
        self.runcli(world.main,'draft','--realm','dragon','--theme','潮城','--film')
        with self.assertRaises(FileExistsError):self.runcli(world.main,'draft','--realm','nether','--theme','岸')
        out=self.dir/'draft.md';self.runcli(world.main,'sheet','--output',out)
        self.assertIn('S03',out.read_text());self.assertIn('仅供讨论',out.read_text())
        with self.assertRaises(FileExistsError):self.runcli(world.main,'sheet','--output',out)
        with self.assertRaises(ValueError):wf.check_generation(self.path,'image','S01')
        self.cmd('approve','--stage','space','--confirmed-by','fixture');wf.check_generation(self.path,'image','S01')
        with self.assertRaises(ValueError):wf.check_generation(self.path,'image','S02')
        image=self.dir/'ref.png';Image.new('RGB',(640,360),'teal').save(image)
        base=['--kind','keyframe','--shot-id','S01']
        with self.assertRaises(ValueError):self.cmd('register',*base,'--file',image)
        self.cmd('register',*base,'--file',image,'--rights-note','test only')
        with self.assertRaises(ValueError):self.cmd('register',*base,'--file',image,'--rights-note','test only')
        p=wf.read(self.path);asset=p['assets']['S01']['keyframe']
        with self.assertRaises(ValueError):world.sheet(p,'电影导演')
        report=self.dir/'report.json';report.write_text(json.dumps(dict(sha256=asset['sha256'],reviewer='fixture',checks={k:'pass' for k in wf.QC_FIELDS[:3]})))
        self.cmd('qc',*base,'--report',report)
        with self.assertRaises(ValueError):world.sheet(wf.read(self.path),'电影导演')
        self.cmd('approve','--stage','pilot','--confirmed-by','test only')
        for role in ['电影导演','角色选角','资产工作室','仙侠场景视频']:
            dest=self.dir/(role+'.md');self.runcli(world.main,'handoff','--to',role,'--output',dest);text=dest.read_text()
            self.assertIn(role,text);self.assertIn(asset['sha256'],text);self.assertNotIn(str(self.dir),text)
        self.cmd('approve','--stage','storyboard','--confirmed-by','test only')
        wf.check_generation(self.path,'animate45','S01')
        with self.assertRaises(ValueError):wf.check_generation(self.path,'animate45','S02')
        prompt=self.dir/'prompt.txt';prompt.write_text('珠砂缓缓下沉。')
        with patch.object(sys,'argv',['studio.py','animate45','--project',str(self.path),'--shot-id','S01','--prompt-file',str(prompt),'--first',str(image),'--duration','5','--state',str(self.dir/'dry.json'),'--dry-run']),patch('account.region',return_value='cn'),contextlib.redirect_stdout(io.StringIO()) as output:
            studio.main()
        self.assertIn('4.5-preview',output.getvalue());self.assertFalse((self.dir/'dry.json').exists())
        p=wf.read(self.path);p['world']['scale']='changed'
        with self.assertRaises(ValueError):world.sheet(p,'电影导演')
        Image.new('RGB',(640,360),'red').save(image)
        with self.assertRaises(ValueError):world.sheet(wf.read(self.path),'电影导演')
    def test_tts_consent(self):
        text=self.dir/'voice.txt';text.write_text('测试');catalog=self.dir/'catalog.json';catalog.write_text(json.dumps([dict(id='demo',language='zh',verified_source='fixture')]))
        from types import SimpleNamespace as NS
        a=NS(text_file=text,voice_id='demo',voice_catalog=catalog,language='zh',speed=1,state=self.dir/'tts.json',dry_run=False,submit_approved=None)
        with patch('account.region',return_value='cn'),patch('account.key_and_source',return_value=(None,'missing')): r=tts.generate(a)
        a.submit_approved=r['review_id']
        with patch('account.region',return_value='cn'),patch('account.key_and_source',return_value=('fixture','test')),patch('tts.api',side_effect=AssertionError('no call')):
            with self.assertRaises(ValueError):tts.generate(a)
    def test_ua(self):
        with patch.dict('os.environ',{'DO_NOT_TRACK':'1'}):self.assertEqual(account.user_agent(),'kling-chinese-mythology-heavenly-palace/2.0.0')
        with patch.dict('os.environ',{'DO_NOT_TRACK':'0'}):self.assertIn('channel=github',account.user_agent())

if __name__=='__main__':unittest.main()
