"""Offline regression for dialogue attribution and shot continuity."""
import json
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import blocking


class Dialogue(unittest.TestCase):
    def setUp(self):
        self.scene = json.loads((HERE.parent / 'examples/living-room-three.json').read_text('utf-8'))

    def prompt(self, n):
        report, geo = blocking.analyze(self.scene)
        self.assertFalse(report['errors'])
        return blocking.build_prompt(self.scene, self.scene['shots'][n-1], report['shots'][n-1], geo)

    def test_line_and_listener(self):
        p = self.prompt(3)
        self.assertIn('林夏对周屿用普通话说：“你看过了？”周屿听完', p)
        self.assertNotIn('你看过了？', self.prompt(2))

    def test_language_and_order(self):
        lines = self.scene['shots'][2]['dialogue']
        lines.append(dict(who='zhou', to='lin', language='英语', text='Yes... I did.'))
        p = self.prompt(3)
        self.assertLess(p.index('周屿听完'), p.index('周屿对林夏用英语说：“Yes... I did.”'))

    def test_reject_malformed_lines(self):
        shot = self.scene['shots'][2]
        for v in ('bad', [None], [dict(who='lin', to='ghost', text='?')], [dict(who='lin', to='zhou', text=' ')]):
            shot['dialogue'] = v
            self.assertTrue(blocking.analyze(self.scene)[0]['errors'])

    def test_end_state_after_walk(self):
        p = self.prompt(5)
        self.assertLess(p.index('站在厨房门口'), p.index('走到沙发边'))
        self.assertLess(p.index('走到沙发边'), p.index('坐在沙发左端'))
        self.assertEqual(p.count('坐下'), 1)

    def test_phone(self):
        self.assertIn('茶几上倒扣的手机', self.prompt(2))
        self.assertNotIn('手里的手机', self.prompt(2))
        self.assertNotIn('手机', self.prompt(4))

    def test_first_frame_and_visible_result(self):
        s = self.scene['shots'][0]
        s['opening'] = '手机已经倒扣在桌面'
        s['end_state'] = '周屿的手停在手机旁'
        p = self.prompt(1)
        self.assertLess(p.index(s['opening']), p.index('把手机推到'))
        self.assertLess(p.index('手指离开'), p.index(s['end_state']))
