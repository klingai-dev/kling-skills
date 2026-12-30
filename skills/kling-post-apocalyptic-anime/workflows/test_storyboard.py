"""Offline regression checks for the two original short chapters. No execution layer."""
import copy
import tempfile
import unittest
from pathlib import Path

import storyboard as board

ROOT = Path(__file__).resolve().parents[1] / 'examples'


class Continuity(unittest.TestCase):
    def setUp(self):
        self.p = board.load(ROOT / 'demo.json')
        self.s = self.p['shots']
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.out = Path(self.tmp.name) / 'take'

    def invalid(self, phrase):
        with self.assertRaisesRegex(ValueError, phrase):
            board.validate(self.p, ROOT, None)

    def test_first_handoff(self):
        args = (self.p, self.s[0], ROOT, self.out, *board.validate(self.p, ROOT, None), None)
        board.export(*args)
        h = board.load(self.out / 'execution-handoff.json')
        p = board.load(self.out / 'project.json')
        self.assertEqual((p['version'], p['project_id']), (h['project_version'], h['project_id']))
        self.assertEqual(len(h['tasks']), 1)
        t = h['tasks'][0]
        self.assertEqual([t[k] for k in ('shot_id', 'shot_version', 'route', 'duration_s', 'mode', 'resolution', 'aspect_ratio')],
                         ['S01', 1, 'text_video', 8, 'director', '1080p', '16:9'])
        self.assertEqual(t['prompt'], (self.out / 'S01.txt').read_text(encoding='utf-8'))
        with self.assertRaises(FileExistsError):
            board.export(*args)

    def test_handoff_carry(self):
        card = board.validate(self.p, ROOT, None)[0]
        self.out.write_text(board.dump(card), encoding='utf-8')
        e2 = board.load(ROOT / 'episode2.json')
        after = board.validate(e2, ROOT, self.out)[0]['closing']
        self.assertIn('Q1', after['paid'])
        self.assertIn('Q2', after['open'])
        for key in ('damage', 'props', 'open'):
            bad = copy.deepcopy(e2)
            if key == 'damage':
                bad['opening'][key]['曲砾'] = []
            else:
                bad['opening'][key].clear()
            with self.assertRaisesRegex(ValueError, '跨集状态'):
                board.validate(bad, ROOT, self.out)
        e2['characters']['白穗']['voice'] = '童音'
        with self.assertRaisesRegex(ValueError, '漂移'):
            board.validate(e2, ROOT, self.out)

    def test_requires_card(self):
        with self.assertRaisesRegex(ValueError, 'previous'):
            board.validate(board.load(ROOT / 'episode2.json'), ROOT, None)

    def test_four_dimensions(self):
        del self.s[1]['cast']['曲砾']['cause']
        self.invalid('cause')

    def test_damage(self):
        self.s[3]['in']['damage']['曲砾'] = []
        self.invalid('不连续 damage')

    def test_owner(self):
        self.s[4]['in']['props']['缺角瓷杯'] = '曲砾左手'
        self.invalid('不连续 props')

    def test_no_resolution_before_setup(self):
        self.s[4]['change']['paid'] = {'Q8': '新问题'}
        self.invalid('未埋先收')

    def test_unresolved_tail(self):
        self.s[-1]['echo'] = []
        self.invalid('末镜未带')

    def test_voice_gap(self):
        self.s[1].update(board.load(ROOT / 'bad-S02.json'))
        self.invalid('500ms')

    def test_between_shots(self):
        self.s[2]['lines'] = [dict(start_ms=5000, end_ms=5900, speaker='旁白', text='静。', idea='抽空')]
        self.s[3]['lines'][0]['start_ms'] = 300
        self.invalid('500ms')

    def test_overdense_voice(self):
        self.s[1]['lines'][0]['end_ms'] = 1000
        self.invalid('每秒3')

    def test_duplicate_idea(self):
        self.s[1]['lines'][0]['idea'] = '交班暗号'
        self.invalid('信息点')

    def test_mixed_routes(self):
        self.s[0]['frame_inputs'] = {'first_id': 'nothing.jpg'}
        self.invalid('纯文生')

    def test_reference_order_and_frame_fields(self):
        # Only planning metadata; deliberately NOT image decoding or an execution test.
        for name in ('room', 'shell'):
            (self.out.parent / (name + '.png')).write_bytes(b'metadata-only')
        s = self.s[0]
        s.update(route='multi_reference', references=[
            dict(id='room', local_path='room.png', role='取左上管壁'),
            dict(id='shell', local_path='shell.png', role='取扇形膜')])
        board.validate(self.p, self.out.parent, None)
        self.assertTrue(board.prompt(self.p, s, True, False).startswith('@room 取左上管壁\n@shell 取扇形膜\n'))
        s.update(route='first_last_frame', references=[], frame_inputs={'first_id': 'room.png'})
        board.validate(self.p, self.out.parent, None)
        self.assertTrue(Path(s['frame_inputs']['first_id']).is_absolute())

    def test_evidence(self):
        del self.s[3]['change']['evidence']
        self.invalid('evidence')

    def test_shot_path(self):
        self.s[0]['id'] = '../S01'
        self.invalid('镜号')

    def test_hook(self):
        self.p['hook']['at_s'] = 4
        self.invalid('前3秒')

    def test_revision(self):
        impact = board.revise(self.p, self.s[2], board.load(ROOT / 'revise-S03.json'))
        self.assertEqual(impact['check_cuts'], ['S02', 'S04'])
        self.assertEqual([x['version'] for x in self.s], [1, 1, 2, 1, 1, 1, 1])
        self.assertIn('S06', impact['check_shared_anchors'])
        self.assertEqual(board.validate(self.p, ROOT, None)[0]['version'], 2)

    def test_duration_changes(self):
        impact = board.revise(self.p, self.s[2], {'duration_s': 7})
        self.assertEqual(impact['retime_audio_subtitles'], ['S04', 'S05', 'S06', 'S07'])
        self.assertEqual(board.validate(self.p, ROOT, None)[1][2]['start_ms'], 28300)


if __name__ == '__main__':
    unittest.main()
