"""Real local FFmpeg edits from test_cinema's synthetic fixtures; no generation or remote calls."""
import contextlib
import copy
import io
import json
from pathlib import Path
import re
import unittest
from unittest.mock import patch

import cinema as c
import recut as r
import test_cinema as fixtures
import timeedit as t


def segment(sid, start=0, end=3000):
    return dict(shot_id=sid, in_ms=start, out_ms=end, reason='测试反应先行', sound_note='检查是否截断呼吸')


def recipe(intent='suspense', policy='keep'):
    return dict(edition='离线色卡-' + intent, intent=intent, tradeoff='先给反应，暂时隐去动因', audio_policy=policy,
                segments=[segment('S03', 125, 750), segment('S01'), segment('S03', 1000, 1500)])


class Recut(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.MediaFlow.setUpClass()
        cls.addClassCleanup(fixtures.MediaFlow.tearDownClass)
        f = fixtures.MediaFlow()
        f.setUp()
        cls.addClassCleanup(f.tearDown)
        f.complete()
        cls.root, cls.p, cls.rt = f.dir, f.p, f.rt
        original = f.dir / 'original'
        c.assemble(f.p, f.rt, f.dir, original, 'keep', width=320, height=180)
        cls.common = f.dir / 'plan.json', f.dir / 'runtime.json', original / 'manifest.json'
        c.save_new(cls.common[0], f.p)
        c.save_new(cls.common[1], f.rt)

    def setUp(self):
        self.base = self.root / self._testMethodName
        self.base.mkdir()
        self.edit, self.out = self.base / 'edit.json', self.base / 'new'
        self.args = (*self.common, self.edit, self.out)
        c.save_new(self.edit, recipe())

    def cli(self, action, *extra, code=0):
        args = [action, '--plan', str(self.common[0]), '--runtime', str(self.common[1]), '--manifest', str(self.common[2])]
        if action != 'locate':
            args.extend(['--edit', str(self.edit), '--out', str(self.out)])
        with contextlib.redirect_stdout(io.StringIO()) as stdout, contextlib.redirect_stderr(io.StringIO()) as stderr:
            status = r.main(args + list(extra))
        self.assertEqual(status, code, stderr.getvalue())
        return json.loads((stderr if code else stdout).getvalue())

    def test_preview_readonly_and_explicit_current_confirmation(self):
        def snapshot():
            return {path: c.file_hash(path) for path in self.root.rglob('*') if path.is_file()}
        before = snapshot()
        with patch('urllib.request.urlopen', side_effect=AssertionError('no network')), \
             patch.object(r, '_encode', side_effect=AssertionError('no encoding')):
            result = self.cli('preview')
            self.assertEqual(result['generation_tasks'], 0)
            self.assertEqual(result['network_requests'], 0)
            self.assertTrue(result['confirmation_required'])
            self.assertEqual(result['proposal']['omitted_shots'][0]['shot_id'], 'S02')
            self.assertTrue(result['proposal']['omitted_shots'][0]['planned_dialogue'])
            self.assertEqual(result['proposal']['timeline'][0]['film_in_ms'], 6125)
            with self.assertRaises(SystemExit):
                self.cli('render')
            self.assertEqual(self.cli('render', '--confirm', '0' * 64, code=2)['status'], 'blocked')
            with self.assertRaises(ValueError):
                r.render(*self.args[:-1], self.base / 'elsewhere', result['proposal_sha256'])
            self.assertEqual(before, snapshot())
            changed = recipe()
            changed['segments'][0]['reason'] = '不同理由也须重新确认'
            self.edit.write_text(json.dumps(changed), encoding='utf-8')
            self.cli('render', '--confirm', result['proposal_sha256'], code=2)
        self.assertFalse(self.out.exists())

    def test_real_two_editions_picture_audio_junctions_and_mapping(self):
        film = self.common[2].parent / 'film.mp4'
        source_hashes = [c.file_hash(path) for path in (*self.common, film)]
        token = self.cli('preview')['proposal_sha256']
        first = self.cli('render', '--confirm', token)
        self.assertEqual(first['status'], 'rendered_pending_review')
        self.assertEqual(first['final_human_review'], 'required')
        self.assertEqual(first['measured']['decoded_frames'], 99)
        self.assertGreaterEqual(first['measured']['decoded_audio_samples'], 4125 * 48)
        self.assertEqual(first['proposal']['duration_ms'], 4125)
        self.assertEqual([j['at_ms'] for j in first['proposal']['junctions']], [625, 3625])
        self.assertTrue(all(j['picture'] == j['sound'] == 'pending' for j in first['proposal']['junctions']))
        self.assertEqual(set(first['proposal']['review'].values()), {'pending'})
        # Inspect actual decoded pixels and tones in the reordered green -> red -> green footage.
        for time, color, hz in [('0.125', 'green', 500), ('1.0', 'red', 300), ('3.750', 'green', 500)]:
            log = c.ffmpeg(['-protocol_whitelist', 'file,pipe', '-ss', time, '-t', '0.25', '-i', first['video'],
                            '-vf', 'showinfo', '-af', 'astats=reset=0', '-f', 'null', '-'])
            v = int(re.search(r'mean:\[\d+ \d+ (\d+)\]', log)[1])
            self.assertEqual('red' if v > 180 else 'green', color)
            rate = float(re.search(r'Zero crossings rate:\s*([0-9.]+)', log)[1])
            self.assertAlmostEqual(rate * 24000, hz, delta=15)
        located = self.cli('locate', '--timeline', first['timeline_file'], '--request', '0.5到0.7秒别截断呼吸')
        self.assertEqual([(x['shot_id'], x['in_ms'], x['out_ms']) for x in located['hits']],
                         [('S03', 625, 750), ('S01', 0, 75)])
        at_cut = r.locate(*self.common, first['timeline_file'], '0.625秒')['hits']
        self.assertEqual((len(at_cut), at_cut[0]['shot_id'], at_cut[0]['in_ms']), (1, 'S01', 0))
        with self.assertRaises(ValueError):
            r.locate(*self.common, first['timeline_file'], '4.125秒')
        with self.assertRaises(ValueError):
            r.locate(*self.common, self.common[2], '1秒')
        with self.assertRaises(ValueError):
            t.locate(self.p, self.rt, self.root, '1秒', manifest=first['timeline_file'])
        with self.assertRaises(ValueError):
            r.render(*self.args, token)
        second_edit = recipe('social', 'mute')
        second_edit['segments'] = [segment('S02', 750, 1250), segment('S01', 125, 1000)]
        c.save_new(self.base / 'social.json', second_edit)
        args = *self.common, self.base / 'social.json', self.base / 'social'
        second = r.render(*args, r.preview(*args)['proposal_sha256'])
        self.assertEqual(second['measured']['decoded_frames'], 33)
        self.assertFalse(c.probe(second['video'])['has_audio'])
        self.assertEqual(second['proposal']['review']['sound'], 'pending')
        self.assertNotEqual(first['measured']['file_sha256'], second['measured']['file_sha256'])
        self.assertEqual(c.file_hash(first['video']), first['measured']['file_sha256'])
        self.assertEqual(source_hashes, [c.file_hash(path) for path in (*self.common, film)])

    def test_real_15s_from_sufficient_mute_material(self):
        f = fixtures.MediaFlow()
        f.setUp()
        self.addCleanup(f.tearDown)
        f.videos = []
        for i, s in enumerate(f.p['shots']):
            s['duration'] = 5
            video = f.dir / ('five%d.mp4' % i)
            c.ffmpeg(['-f', 'lavfi', '-i', f'testsrc2=size=160x90:rate=25:duration=5,hue=h={i * 90}', '-c:v', 'libx264', '-n', str(video)])
            f.videos.append(video)
        f.rt = c.runtime_for(f.p, None)
        f.complete()
        c.assemble(f.p, f.rt, f.dir, f.dir / 'assembly', 'mute', width=160, height=90, fps=25)
        inputs = f.dir / 'plan.json', f.dir / 'runtime.json', f.dir / 'assembly' / 'manifest.json', f.dir / 'edit.json', f.dir / 'cut'
        edit = recipe('trailer15', 'mute')
        edit['segments'] = [segment(sid, 0, 5000) for sid in ['S03', 'S02', 'S01']]
        for path, data in zip((inputs[0], inputs[1], inputs[3]), (f.p, f.rt, edit)):
            c.save_new(path, data)
        result = r.render(*inputs, r.preview(*inputs)['proposal_sha256'])
        self.assertEqual(result['measured']['duration'], 15)
        self.assertEqual(result['measured']['decoded_frames'], 375)
        edit['audio_policy'] = 'keep'
        inputs[3].write_text(json.dumps(edit), encoding='utf-8')
        with self.assertRaisesRegex(ValueError, '无声原版'):
            r.preview(*inputs[:-1], f.dir / 'invalid')

    def test_bounds_dialogue_no_padding_and_intents(self):
        for part in [segment('S01', -1, 500), segment('S03', 0, 3125), segment('S03', 250, 250),
                     segment('S03', 1, 500), segment('S03', False, 500), segment('unknown'),
                     segment('S01', 125, 3000), dict(segment('S02'), sound_note=' '),
                     dict(segment('S02'), reason=''), dict(segment('S03'), review='passed')]:
            with self.subTest(part=part), self.assertRaises(ValueError):
                r._proposal(*self.common, dict(recipe(), segments=[part]), self.out)
        for invalid in [recipe('trailer15'), recipe('director'), recipe('unknown'),
                        dict(recipe(), segments=[segment('S03', 0, 750), segment('S03', 500, 1000)])]:
            with self.assertRaises(ValueError):
                r._proposal(*self.common, invalid, self.out)
        original = dict(recipe('director'), segments=[segment(s) for s in ('S01', 'S02', 'S03')])
        self.assertEqual(r._proposal(*self.common, original, self.out)[0]['duration_ms'], 9000)
        self.assertEqual(r._proposal(*self.common, recipe('emotion'), self.out)[0]['intent_label'], '情绪加强')
        self.assertFalse(self.out.exists())

    def test_stale_revision_and_failed_qc_even_for_unused_shot(self):
        rt = copy.deepcopy(self.rt)
        c.revise(self.p, rt, 'S02', {'duration': 4}, '旧镜测试')
        c.save_new(self.base / 'revised.json', rt)
        with self.assertRaises(ValueError):
            r.preview(self.common[0], self.base / 'revised.json', *self.args[2:])
        for index, checks in enumerate(['sound', 'camera', 'edge']):
            rt = copy.deepcopy(self.rt)
            if checks == 'edge':
                rt['edges']['S01->S02']['checks']['emotion']['result'] = 'failed'
            else:
                rt['shots']['S02']['qc']['checks'][checks]['result'] = 'failed'
            manifest = c.read_json(self.common[2])
            manifest.update(runtime_sha256=c.digest(rt), junctions=rt['edges'])
            runtime_path = self.base / ('rt%d.json' % index)
            mp = self.common[2].parent / ('failed%d.json' % index)
            c.save_new(runtime_path, rt)
            c.save_new(mp, manifest)
            with self.assertRaises(ValueError):
                r.preview(self.common[0], runtime_path, mp, self.edit, self.out)

    def test_no_fake_review_and_no_false_technical_pass(self):
        pre = r.preview(*self.args)
        result = r.render(*self.args, pre['proposal_sha256'])
        path = Path(result['timeline_file'])
        for key in ('picture', 'sound', 'dialogue', 'full_playback'):
            record = c.read_json(self.out / 'timeline.json')
            record['proposal']['review'][key] = 'passed'
            record['proposal_sha256'] = c.digest(record['proposal'])
            forged = self.out / (key + '.json')
            c.save_new(forged, record)
            with self.assertRaises(ValueError):
                r.locate(*self.common, forged, '0秒')
        with self.assertRaises(ValueError):
            r._measure(Path(result['video']), dict(pre['proposal'], duration_ms=4000))
        with self.assertRaises(ValueError):
            r._measure(Path(result['video']), dict(pre['proposal'], edit=recipe('social', 'mute')))
        other = c.read_json(path)
        other['proposal']['edit']['edition'] = '同长其他剪法'
        other['proposal_sha256'] = c.digest(other['proposal'])
        c.save_new(self.out / 'swapped.json', other)
        with self.assertRaisesRegex(ValueError, '未绑定'):
            r.locate(*self.common, self.out / 'swapped.json', '0秒')
        with Path(result['video']).open('ab') as f:
            f.write(b'drift')
        with self.assertRaises(ValueError):
            r.locate(*self.common, path, '0秒')


if __name__ == '__main__':
    unittest.main(verbosity=2)
