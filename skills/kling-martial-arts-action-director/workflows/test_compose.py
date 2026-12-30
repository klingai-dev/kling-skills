"""Offline 2.2 tests. No credentials, remote assets, or provider calls."""
import os,unittest,tempfile
from pathlib import Path
from unittest.mock import patch
import cinema as c, direction as d, compose, sheet, take
try:from PIL import Image
except ImportError:Image=None

class Draft(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory(dir=os.environ.get('CINEMA_TEST_TMP'));self.addCleanup(t.cleanup)
        self.root=Path(t.name);self.src=self.root/'draft.json';self.out=self.root/'v2.json'
        self.ex=Path(__file__).resolve().parents[1]/'examples'
        self.p=c.read_json(self.ex/'action-plan.json')
        guard=patch('socket.socket.connect',side_effect=AssertionError('offline'));guard.start();self.addCleanup(guard.stop)
    def make(self,mode='continuous',**options):
        c.save_new(self.src,self.p)
        return compose.compose(self.src,'S02','wuxia',mode,self.out,**options)
    def test_preserve(self):
        p=self.make(locks=['右侧白灯照向红柱'],reveals=[dict(beat=2,detail='悬铃响起')])
        for line in self.p['shots'][1]['prompt'].splitlines():self.assertIn(line,p['shots'][1]['prompt'])
        self.assertIn('这一拍看清中央悬铃，画面中保留两只袖口之间的留白。',p['shots'][1]['prompt'].splitlines()[3])
        self.assertEqual(self.p,c.read_json(self.src))
        for i in (0,2):self.assertEqual(p['shots'][i],self.p['shots'][i])
        c.prepare(p,c.runtime_for(p,None),self.root,self.root/'board')
        self.assertIn('两只袖口之间的留白',(self.root/'board/handoff.md').read_text())
    def test_reveal(self):
        with self.assertRaisesRegex(ValueError,'过早'):self.make(reveals=[dict(beat=3,detail='悬铃响起')])
    def test_fixed(self):
        with self.assertRaisesRegex(ValueError,'固定机位'):self.make('fixed')
    def test_cut(self):
        self.p['shots'][1]['prompt']+='\n切至近景。'
        with self.assertRaisesRegex(ValueError,'切镜'):self.make()
    def test_lock(self):
        p=self.make(locks=['衣袖跟着停下'])
        patch1=d.replace_one(p['shots'][1],2,'impact','轻轻摆动')
        with self.assertRaisesRegex(ValueError,'锁定'):c.revise(p,c.runtime_for(p,None),'S02',patch1,'test')
    def test_speech(self):
        line='这一局，平手。'
        s=self.p['shots'][1]
        s['dialogue']=self.p['facts']['dialogue']=[line];s['prompt']+='\n青衣说「'+line+'」'
        p=self.make();self.assertIn(line,p['shots'][1]['prompt'])
        p['shots'][1]['prompt']=p['shots'][1]['prompt'].replace(line,'平手。')
        with self.assertRaisesRegex(ValueError,'台词'):c.validate(p)
    def test_frames(self):
        self.p=c.read_json(self.ex/'rain-plan.json')
        with self.assertRaisesRegex(ValueError,'不能覆盖'):self.make(map_file='unused')
    def test_mapping(self):
        for size in sheet.SIZES.values():
            for n in range(1,10):
                panels=sheet.layout([((500+i*50,700),1+i%3,'人物外观') for i in range(n)],*size)
                self.assertEqual(n,len(panels))
                d.sheet_prefix(dict(size=list(size),panels=panels))
    def test_qc(self):
        r=dict(checks={'camera':dict(result='passed')})
        s={'sheet':{'confirmed':True}}
        with self.assertRaises(ValueError):d.check_opening(s,r)
        r['opening']=dict(frames_checked=12,audio_checked=True,clean_from_start=True,note='模拟')
        d.check_opening(s,r)
        r['opening']['clean_from_start']=False
        with self.assertRaises(ValueError):d.check_opening(s,r)
    def board(self):
        if Image is None:self.skipTest('Pillow')
        for name,wh in [('red',(100,200)),('blue',(240,120))]:
            Image.new('RGB',wh,name).save(self.root/(name+'.png'))
        c.save_new(self.root/'manifest.json',dict(ratio='16:9',images=[
            dict(path='red.png',role='朱衣发髻',weight=3),dict(path='blue.png',role='青衣服色')]))
        dest=self.root/'sheet'
        m=sheet.build(self.root/'manifest.json',dest)
        with Image.open(dest/'sheet.png') as pic:
            for panel,col,ratio in zip(m['panels'],[(255,0,0),(0,0,255)],[.5,2]):
                x,y,w,h=panel['xywh']
                self.assertAlmostEqual(w/h,ratio,delta=.01)
                self.assertEqual(pic.getpixel((x+w//2,y+h//2)),col)
        return self.make(map_file=dest/'map.json')
    def test_sheet_preview(self):
        p=self.board();s=p['shots'][1]
        def run(path):return take.run(['--plan',str(path),'--shot','S02','--runtime',str(self.root/'rt.json'),'--dry-run'])
        with self.assertRaisesRegex(ValueError,'设定板待确认'):run(self.out)
        s['sheet']['confirmed']=True;c.save_new(self.root/'ok.json',p)
        result=run(self.root/'ok.json')
        self.assertEqual(result['network_requests'],0);self.assertNotIn('aspect_ratio',result['settings'])
        self.assertEqual([r['type'] for r in s['generation']['references']],['first_frame'])
        self.assertTrue(result['prompt'].startswith('首帧是静默设定板'))
    def test_tamper(self):
        p=self.board();(self.root/'sheet/sheet.png').write_bytes(b'bad')
        with self.assertRaisesRegex(ValueError,'内容已变化'):c.prepare(p,c.runtime_for(p,None),self.root,self.root/'work')
    def test_roles(self):
        p=self.board();p['shots'][1]['sheet']['panels'][0]['role']='服装颜色'
        with self.assertRaisesRegex(ValueError,'设定板职责'):c.validate(p)
    def test_placeholder(self):
        p=self.board();p['shots'][1]['prompt']+='@Red'
        with self.assertRaisesRegex(ValueError,'占位符'):c.validate(p)
    def test_no_last(self):
        p=self.board();s=p['shots'][1]
        s['generation']['references'].append(dict(type='last_frame',id='last',role='尾帧',asset_id='Blue'))
        with self.assertRaisesRegex(ValueError,'仅传'):c.validate(p)
