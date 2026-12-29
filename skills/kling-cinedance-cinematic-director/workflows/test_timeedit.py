"""Offline timeedit contracts. CINEMA_TEST_TMP must name an explicit scratch directory."""
import contextlib
import copy
import io
import json
from pathlib import Path
import shutil
import unittest
from unittest.mock import patch

import cinema as c
import test_cinema as fixtures
import timeedit as t


REQUEST = '第12秒到第17秒的镜头不满意，改成一个人物特写，其他部分保留'


class Requests(unittest.TestCase):
    def test_range_forms(self):
        for text in (REQUEST, '从第十二秒至第十七秒', '十二到十七秒', '12-17秒',
                     '１２～１７秒', '00:12 — 00:17', '12s~17s', '第12至第17秒', '12 秒 到 17 秒'):
            with self.subTest(text=text):
                s = t.parse_request(text)
                self.assertEqual((s['start_ms'], s['end_ms']), (12000, 17000))
                self.assertEqual(s['request'], text)

    def test_minute_and_fraction_exact(self):
        for text in ('01:02.005到01:06.2', '1分2.005秒至1分6.20秒', '62.005-66.200秒', '1分钟2.005秒至1分钟6.20秒'):
            s = t.parse_request(text)
            self.assertEqual((s['start_ms'], s['end_ms']), (62005, 66200))
        self.assertEqual(t.parse_request('第零秒')['start_ms'], 0)
        self.assertEqual(t.parse_request('看 00：04.001 这里')['start_ms'], 4001)
        self.assertEqual(t.parse_request('第十秒处光线暗')['start_ms'], 10000)

    def test_ambiguous_and_malformed_blocked(self):
        for text in ('', '这里不满意', '12-17', '00:02:03', '00:67', '1:2', '1分70秒',
                     '00:01.2345', '3.9999秒', '12秒到', '第1秒到第2', '到00:04',
                     '-1秒', '负数 - 1秒', '1--3秒', '1到2到3秒', '5秒至2秒', '1秒至1秒',
                     '第3秒或者第5秒', '00:01、00:02', '第1秒到第2秒和第5秒',
                     '第2镜第3秒', '前5秒', '三秒左右', '00:05以后', '第2秒到结尾', '从3秒',
                     '第3秒改成持续5秒的特写', '一二秒', '2秒半', '3帧', '00:02,500', '大概第3秒',
                     '剪成3秒', '新增5秒的特写', '负2秒', '第二个镜头的第3秒', 'S02的第4秒'):
            with self.subTest(text=text), self.assertRaises(ValueError):
                t.parse_request(text)


class Planning(unittest.TestCase):
    def setUp(self):
        self.p = fixtures.plan()
        self.rt = c.runtime_for(self.p, None)

    def preview(self, request):
        return t.locate(self.p, self.rt, fixtures.EXAMPLE.parent, request, plan_only=True)

    def test_requested_case_and_preservation(self):
        for s in self.p['shots']:
            s['duration'] = 8
        self.rt = c.runtime_for(self.p, None)
        original = copy.deepcopy(self.rt)
        with patch.object(c, 'probe', side_effect=AssertionError('no film')):
            result = self.preview(REQUEST)
        self.assertEqual(result['source']['mode'], 'plan_only')
        self.assertIn('改成一个人物特写', result['selection']['intent'])
        self.assertIn('其他部分保留', result['selection']['intent'])
        self.assertEqual(result['shot_ids'], ['S02', 'S03'])
        self.assertTrue(result['cross_shot'])
        self.assertEqual([(h['relative_start_ms'], h['relative_end_ms']) for h in result['hits']], [(4000, 8000), (0, 1000)])
        impact = result['impact_if_all_selected']
        self.assertEqual(impact['retained_shot_ids'], ['S01'])
        self.assertEqual(impact['whole_seconds_if_all_selected'], 16)
        self.assertEqual(impact['whole_tasks_if_all_selected'], 2)
        self.assertIsNone(impact['price'])
        self.assertFalse(impact['partial_regeneration'])
        self.assertEqual(self.rt, original)

    def test_point_and_half_open_boundaries(self):
        for text, sid, offset in [('0秒', 'S01', 0), ('00:04.999', 'S01', 4999), ('第5秒', 'S02', 0), ('第9秒', 'S03', 0)]:
            r = self.preview(text)
            self.assertFalse(r['cross_shot'])
            self.assertEqual(r['shot_ids'], [sid])
            h = r['hits'][0]
            self.assertEqual(h['relative_start_ms'], offset)
            self.assertIsNone(h['relative_end_ms'])
            self.assertFalse(h['full_shot'])
        self.assertEqual(self.preview('00:00到00:05')['shot_ids'], ['S01'])
        self.assertEqual(self.preview('5-9秒')['shot_ids'], ['S02'])
        self.assertTrue(all(h['full_shot'] for h in self.preview('0~12秒')['hits']))

    def test_no_clipping_or_implicit_fallback(self):
        for text in ('00:12', '12.001秒', '11到13秒', REQUEST):
            with self.assertRaises(ValueError):
                self.preview(text)
        with self.assertRaises(ValueError):
            t.locate(self.p, self.rt, '.', '2秒')
        with self.assertRaises(ValueError):
            t.locate(self.p, self.rt, '.', '2秒', manifest='file', plan_only=True)

    def test_revision_shifts_planned_boundaries(self):
        c.revise(self.p, self.rt, 'S01', {'duration': 7}, '离线测试')
        r = self.preview('5秒')
        self.assertEqual((r['hits'][0]['id'], r['hits'][0]['revision']), ('S01', 2))
        self.assertEqual(r['impact_if_all_selected']['dependencies_to_review'], ['S02', 'S03'])
        self.assertEqual(r['impact_if_all_selected']['junctions_to_review'], ['S01->S02', 'S02->S03'])

    def test_cli_does_not_silently_pick_last_request(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exc:
            t.main(['--plan', str(fixtures.EXAMPLE), '--plan-only', '--request', '第5秒', '--text', '第6秒'])
        self.assertEqual(exc.exception.code, 2)

    def test_preview_cli(self):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(t.main(['--plan', str(fixtures.EXAMPLE), '--plan-only', '--request', '第5秒']), 0)
        self.assertIn('计划预演', out.getvalue())
        self.assertIn('S02 r1', out.getvalue())


class Assembly(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Real local FFmpeg color clips + synthetic evidence; no API, no mock assembly.
        fixtures.MediaFlow.setUpClass()
        cls.addClassCleanup(fixtures.MediaFlow.tearDownClass)
        f = fixtures.MediaFlow()
        f.setUp()
        cls.addClassCleanup(f.tearDown)
        f.complete()
        cls.base, cls.p, cls.rt = f.dir, f.p, f.rt
        cls.delivery = f.dir / 'delivery'
        c.assemble(f.p, f.rt, f.dir, cls.delivery, width=320, height=180)
        cls.manifest = cls.delivery / 'manifest.json'
        cls.plan_path, cls.runtime_path = f.dir / 'plan.json', f.dir / 'runtime.json'
        c.save_new(cls.plan_path, f.p)
        c.save_new(cls.runtime_path, f.rt)

    def preview(self, path, rt=None):
        return t.locate(self.p, self.rt if rt is None else rt, self.base, '2.750秒到3.250秒', manifest=path)

    def test_verified_real_assembly_readonly(self):
        def snapshot():
            return {p: c.file_hash(p) for p in self.base.rglob('*') if p.is_file()}
        before = snapshot()
        with patch('urllib.request.urlopen', side_effect=AssertionError('network forbidden')), \
             patch.object(c, 'revise', side_effect=AssertionError('must not revise')), \
             patch.object(c, 'prepare', side_effect=AssertionError('must not prepare')), \
             contextlib.redirect_stdout(io.StringIO()) as out:
            status = t.main(['--plan', str(self.plan_path), '--runtime', str(self.runtime_path),
                             '--manifest', str(self.manifest), '--request', '2.750秒到3.250秒', '--json'])
        self.assertEqual(status, 0)
        result = json.loads(out.getvalue())
        self.assertEqual(result['source']['mode'], 'assembled')
        self.assertEqual(result['source']['film_sha256'], c.file_hash(self.delivery / 'film.mp4'))
        self.assertEqual(result['shot_ids'], ['S01', 'S02'])
        self.assertEqual(result['hits'][1]['relative_end_ms'], 250)
        self.assertEqual(result['generation_tasks'], result['network_requests'])
        self.assertEqual(result['generation_tasks'], 0)
        self.assertTrue(result['confirmation_required'])
        self.assertEqual(before, snapshot())

    def test_wrong_project_hash_specs_and_timeline_blocked(self):
        for section, key, value in [('top', 'project_id', 'other'), ('top', 'runtime_sha256', 'stale'),
                                     ('top', 'plan_sha256', 'stale'), ('top', 'editing', 'unknown'),
                                     ('top', 'junctions', {}), ('top', 'audio_policy', 'keep'),
                                     ('measured', 'width', 322), ('measured', 'file_sha256', 'x'),
                                     ('shot', 'id', 'S01'), ('shot', 'start_ms', 6000.0),
                                     ('shot', 'end_ms', 8999), ('shot', 'revision', True),
                                     ('shot', 'spec_sha256', 'x'), ('shot', 'task_id', 'x'),
                                     ('shot', 'state_sha256', 'x'), ('shot', 'media_sha256', 'x')]:
            with self.subTest(section=section, key=key):
                data = c.read_json(self.manifest)
                obj = {'top': data, 'measured': data['measured'], 'shot': data['shots'][-1]}[section]
                obj[key] = value
                path = self.delivery / (section + '-' + key + '.json')
                c.save_new(path, data)
                with self.assertRaises(ValueError):
                    self.preview(path)

    def test_missing_then_altered_film_blocked(self):
        dst = self.base / 'wrong' / 'manifest.json'
        c.save_new(dst, c.read_json(self.manifest))
        with self.assertRaises(ValueError):
            self.preview(dst)
        shutil.copyfile(self.rt['shots']['S01']['attachment']['media'], dst.parent / 'film.mp4')
        with self.assertRaises(ValueError):
            self.preview(dst)

    def test_non_hit_media_and_state_drift_blocked(self):
        attachment = self.rt['shots']['S03']['attachment']
        for k in ('media', 'state'):
            path = Path(attachment[k])
            original = path.read_bytes()
            try:
                path.write_bytes(original + b'drift')
                with self.assertRaises(ValueError):
                    self.preview(self.manifest)
            finally:
                path.write_bytes(original)

    def test_old_assembly_after_revise_blocked(self):
        rt = copy.deepcopy(self.rt)
        c.revise(self.p, rt, 'S02', {'duration': 4}, '离线旧成片测试')
        with self.assertRaises(ValueError):
            self.preview(self.manifest, rt)

    def test_missing_runtime_never_falls_back(self):
        args = ['--plan', str(self.plan_path), '--manifest', str(self.manifest), '--request', '2秒']
        for extra in ([], ['--runtime', str(self.base / 'missing.json')]):
            with contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(t.main(args + extra), 2)
            self.assertEqual(json.loads(err.getvalue())['status'], 'blocked')


if __name__ == '__main__':
    unittest.main(verbosity=2)
