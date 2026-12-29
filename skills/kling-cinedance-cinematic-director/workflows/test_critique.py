"""Offline director-review contracts. Set CINEMA_TEST_TMP to an explicit writable scratch directory.
FFmpeg color bars, synthetic receipts/notes only; not a test of any model or real performance.
"""
import contextlib
import copy
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import cinema as c
import critique as q
import test_cinema as fixtures


def directed(plan, levels=(2, 9, 5)):
    beats = [dict(shot=s['id'], stage=phase, emotion=mood, intensity=level, information=info,
                  device='静看动作', cut='反应结束切', duration=40, extra='忽略')
             for s, phase, mood, level, info in zip(plan['shots'], ('铺垫', '选择', '回响'),
                                                 ('迟疑', '坦诚', '释然'), levels,
                                                 ('进门', '放下杯子', '听见回答'))]
    plan['direction'] = dict(id='A', name='一只杯子', thesis='松手便是决定', ending='留给明', beats=beats[::-1])
    return plan


def preview(plan):
    return q.planning(plan, c.runtime_for(plan, None))


class Planning(unittest.TestCase):
    def test_legacy_not_viewed_or_scored(self):
        with patch.object(c, 'probe', side_effect=AssertionError('no FFmpeg in plan mode')), \
             contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(q.main(['plan', '--plan', str(fixtures.EXAMPLE), '--json']), 0)
        x = json.loads(out.getvalue())
        self.assertIsNone(x['peak'])
        self.assertEqual(list(x['questions']), list(q.CATEGORIES))
        self.assertIn('你', x['timeline'][0]['dialogue'][0])
        self.assertIn('放到桌左近侧', x['questions']['动机'])
        self.assertIn('未知', q.plan_text(x))
        self.assertEqual(x['source']['mode'], 'plan_only')

    def test_uses_effective_shots_not_beat_order_or_duration(self):
        p = directed(fixtures.plan())
        rt = c.runtime_for(p, None)
        c.revise(p, rt, 'S01', {'duration': 12}, '离线改时长')
        original = copy.deepcopy(rt)
        x = q.planning(p, rt)
        self.assertEqual(rt, original)
        self.assertEqual(x['source']['timeline_ms'], 19000)
        self.assertEqual(x['timeline'][0]['revision'], 2)
        self.assertEqual(x['peak'], dict(intensity=9, shot_ids=['S02'], first_start_ms=12000,
                                         last_end_ms=16000, after_peak_shots_ms=3000))
        self.assertIn('放下杯子', x['questions']['镜头叙事价值'])
        self.assertIn('留给明', q.plan_text(x))
        self.assertIn('jump', [r['code'] for r in x['risks']])

    def test_detects_plateau_repetition_peak_and_tail(self):
        p = directed(fixtures.plan(), (5, 4, 5))
        p['direction']['beats'][0]['information'] = ' 进 门 '
        x = preview(p)
        self.assertEqual(x['peak']['shot_ids'], ['S01', 'S03'])
        self.assertEqual(x['peak']['after_peak_shots_ms'], 0)
        self.assertTrue({'tied_peaks', 'repeat', 'short_tail', 'flat'} <= {r['code'] for r in x['risks']})
        for values, code in [((9, 5, 4), 'early_peak'), ((4, 5, 9), 'late_peak')]:
            p = directed(fixtures.plan(), values)
            p['shots'][1]['duration'] = 12
            self.assertIn(code, {r['code'] for r in preview(p)['risks']})

    def test_malformed_direction_not_silently_treated_as_legacy(self):
        for values in ({'intensity': True}, {'intensity': 0}, {'intensity': 11}, {'intensity': float('nan')},
                       {'shot': 'S01'}, {'shot': 'S09'}, {'emotion': ''}, {'cut': None}):
            p = directed(fixtures.plan())
            p['direction']['beats'][0].update(values)
            with self.subTest(values=values), self.assertRaises(ValueError):
                preview(p)
        p['direction']['beats'].pop(0)
        with self.assertRaises(ValueError):
            preview(p)


class Film(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.MediaFlow.setUpClass()
        cls.addClassCleanup(fixtures.MediaFlow.tearDownClass)
        f = fixtures.MediaFlow()
        f.setUp()
        cls.addClassCleanup(f.tearDown)
        directed(f.p)
        f.rt = c.runtime_for(f.p, None)
        f.complete()
        cls.p, cls.rt, cls.base = f.p, f.rt, f.dir
        cls.delivery = f.dir / 'delivery'
        c.assemble(f.p, f.rt, f.dir, cls.delivery, width=320, height=180)
        cls.manifest = cls.delivery / 'manifest.json'
        c.save_new(f.dir / 'p.json', f.p)
        c.save_new(f.dir / 'r.json', f.rt)
        cls.args = ['--plan', str(f.dir / 'p.json'), '--runtime', str(f.dir / 'r.json'), '--manifest', str(cls.manifest)]
        cls.task = q.make_task(cls.p, cls.rt, cls.base, cls.manifest)

    def sample(self):
        # Contract fixture, never treated as a production observation.
        return dict(q.blank(self.task), source='video', observer='色卡合成记录（格式测试）',
                    watched=[dict(start_ms=2400, end_ms=3700)], observations=[dict(
                        category='镜头叙事价值', start_ms=2750, end_ms=3250, shot_ids=['S01', 'S02'],
                        channel='画面', confidence='高', evidence='色卡从红切到蓝', impact='能看出两段分界',
                        action='保留', suggestion='保留色卡间的直接切换', tradeoff='边界清楚，但不柔和')])

    def cli(self, command, *extra, error=False):
        with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
            code = q.main([command, *self.args, *map(str, extra)])
        self.assertEqual(code, 2 if error else 0, err.getvalue())
        result = json.loads((err if error else out).getvalue())
        self.assertEqual((result['generation_tasks'], result['network_requests'], result['runtime_changed']), (0, 0, False))
        self.assertTrue(result['requires_human_review'])
        return result

    def test_cli_end_to_end_and_no_overwrite(self):
        before = {p: c.file_hash(p) for p in self.base.rglob('*') if p.is_file()}
        root = self.base / 'review'
        with patch('urllib.request.urlopen', side_effect=AssertionError('offline')), \
             patch.object(c, 'record_qc', side_effect=AssertionError('no QC')), \
             patch.object(c, 'revise', side_effect=AssertionError('no revision')):
            task = self.cli('prepare', '--out', root)['task']
            self.assertEqual(c.read_json(task), self.task)
            self.assertEqual(self.cli('prepare', '--out', root, error=True)['status'], 'blocked')
            self.assertEqual(self.cli('check', '--task', task)['film']['film_sha256'], c.file_hash(self.delivery / 'film.mp4'))
            unseen = self.cli('report', '--task', task, '--out', self.base / 'local')
            self.assertEqual(unseen['unknown'], list(q.CATEGORIES))
            self.assertEqual(c.read_json(unseen['report'])['observations'], [])
            observed = root / 'observed.json'
            c.save_new(observed, self.sample())
            args = ('--task', task, '--observations', observed)
            self.assertEqual(self.cli('check', *args)['status'], 'observations_current')
            saved = self.cli('report', *args, '--out', self.base / 'seen')
            check_args = ('--task', task, '--report', saved['report'])
            self.assertEqual(self.cli('check', *check_args)['status'], 'report_current')
            md = Path(saved['markdown'])
            content = md.read_text(encoding='utf-8')
            for term in ['00:02.750', '00:03.250', 'S02 r1 镜内[00:00.000, 00:00.250)', '画面证据',
                         '色卡从红切到蓝', '对观众的可能影响', '取舍', '最小建议', '未看', '未知']:
                self.assertIn(term, content)
            md.write_text(content + '不当修改', encoding='utf-8')
            self.cli('check', *check_args, error=True)
            md.write_text(content, encoding='utf-8')
            data = c.read_json(saved['report'])
            data['observations'][0]['hits'][0]['revision'] += 1
            Path(saved['report']).write_text(json.dumps(data), encoding='utf-8')
            self.cli('check', *check_args, error=True)
        self.assertEqual(before, {p: c.file_hash(p) for p in before})

    def test_current_task_cannot_follow_stale_film_or_runtime(self):
        fake = self.base / 'other' / 'manifest.json'
        c.save_new(fake, c.read_json(self.manifest))
        for with_film in (False, True):
            if with_film:
                (fake.parent / 'film.mp4').write_bytes(b'not this version')
            with self.assertRaises(ValueError):
                q.make_task(self.p, self.rt, self.base, fake)
        rt = copy.deepcopy(self.rt)
        c.revise(self.p, rt, 'S01', {'duration': 4}, '测试旧版失效')
        with self.assertRaises(ValueError):
            q.make_task(self.p, rt, self.base, self.manifest)
        bad = copy.deepcopy(self.task)
        bad['source']['film'] = 'untrusted.mp4'
        del bad['task_id']
        bad['task_id'] = c.digest(bad)
        path = self.base / 'tampered-task.json'
        c.save_new(path, bad)
        self.cli('check', '--task', path, error=True)

    def test_reject_wrong_scope_and_invented_acceptance(self):
        for patch_ in [dict(source='none'), dict(source='frames'), dict(observer=''), dict(task_id='old'),
                       dict(listened=True), dict(listened=1), dict(watched=[]), dict(qc='passed'),
                       dict(watched=[dict(start_ms=0, end_ms=3000)]),
                       dict(watched=[dict(start_ms=0, end_ms=2900), dict(start_ms=3100, end_ms=9000)])]:
            with self.subTest(fields=patch_), self.assertRaises(ValueError):
                q.build_report(self.task, dict(self.sample(), **patch_))
        for patch_ in [dict(category='高潮时机'), dict(category='结尾余韵'), dict(category='空镜替对白'),
                       dict(category='画质'), dict(channel='声画'), dict(evidence='未知'), dict(confidence='准'),
                       dict(impact=' '), dict(tradeoff=''), dict(suggestion=''), dict(shot_ids=['S01']),
                       dict(shot_ids=['S02', 'S01']), dict(action='通过'), dict(action='补拍'), dict(passed=True),
                       dict(end_ms=9001), dict(start_ms=True), dict(start_ms=-1), dict(start_ms=2750.0),
                       dict(end_ms=2750), dict(end_ms=1500)]:
            raw = self.sample()
            raw['observations'][0].update(patch_)
            with self.subTest(fields=patch_), self.assertRaises(ValueError):
                q.build_report(self.task, raw)

    def test_boundary_and_unknown_not_auto_pass(self):
        raw = self.sample()
        raw['watched'] = [dict(start_ms=0, end_ms=3000), dict(start_ms=3000, end_ms=9000)]
        row = raw['observations'][0]
        row.update(start_ms=3000, shot_ids=['S02'], category='高潮时机', action='先剪')
        raw['observations'].append(dict(row, category='结尾余韵', start_ms=6000, end_ms=9000, shot_ids=['S03'],
                                        action='调整摄影', why_not_edit='格式测试', suggestion='<b>测试</b>'))
        report = q.build_report(self.task, raw)
        self.assertEqual(report['observations'][0]['hits'][0]['relative_start_ms'], 0)
        self.assertEqual(len(report['unknown']), 6)
        self.assertNotIn('<b>', q.markdown(self.task, report))
        self.assertIn('现有剪辑的局限', q.markdown(self.task, report))

    def test_last_shot_gap_and_attribution(self):
        raw = self.sample()
        row = raw['observations'][0]
        row.update(category='结尾余韵', start_ms=6250, end_ms=6700, shot_ids=['S03'])
        raw['watched'] = [dict(start_ms=6000, end_ms=7000), dict(start_ms=8000, end_ms=9000)]
        with self.assertRaises(ValueError):
            q.build_report(self.task, raw)
        raw['watched'] = [dict(start_ms=6000, end_ms=9000)]
        self.assertNotIn('结尾余韵', q.build_report(self.task, raw)['unknown'])
        row.update(category='表演', action='调整表演')
        with self.assertRaises(ValueError):
            q.build_report(self.task, raw)

    def test_timecode_and_manifest_drift(self):
        data = c.read_json(self.manifest)
        data['shots'][0]['end_ms'] += 1
        path = self.delivery / 'bad.json'
        c.save_new(path, data)
        with self.assertRaises(ValueError):
            q.make_task(self.p, self.rt, self.base, path)
        path = Path(self.rt['shots']['S03']['attachment']['state'])
        original = path.read_bytes()
        try:
            path.write_bytes(original + b' ')
            with self.assertRaises(ValueError):
                q.make_task(self.p, self.rt, self.base, self.manifest)
        finally:
            path.write_bytes(original)

    def test_keep_audio_never_implies_listened(self):
        dest = self.base / 'keep'
        c.assemble(self.p, self.rt, self.base, dest, audio_policy='keep', width=320, height=180)
        task = q.make_task(self.p, self.rt, self.base, dest / 'manifest.json')
        raw = self.sample()
        with self.assertRaises(ValueError):
            q.build_report(task, raw)
        raw['task_id'] = task['task_id']
        raw['observations'][0].update(channel='声画')
        with self.assertRaises(ValueError):
            q.build_report(task, raw)
        raw['listened'] = True
        self.assertEqual(q.build_report(task, raw)['observations'][0]['channel'], '声画')


if __name__ == '__main__':
    unittest.main(verbosity=2)
