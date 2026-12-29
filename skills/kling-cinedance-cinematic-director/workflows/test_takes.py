"""Offline FFmpeg color bars and synthetic order records; no live account or submission."""
import contextlib
import copy
import io
import json
from pathlib import Path
import shutil
import unittest
from unittest.mock import patch

import cinema as c
import takes as t
import test_cinema as fixtures


class Takes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.MediaFlow.setUpClass()
        cls.addClassCleanup(fixtures.MediaFlow.tearDownClass)

    def setUp(self):
        self.f = fixtures.MediaFlow()
        self.f.setUp()
        self.addCleanup(self.f.tearDown)
        self.d = self.f.dir
        net = patch('urllib.request.urlopen', side_effect=AssertionError('offline only'))
        net.start()
        self.addCleanup(net.stop)

    def revise(self, sid, note, video=None):
        f = self.f
        s = c.selected(c.effective_plan(f.p, f.rt), sid)
        changes = {'prompt': s['prompt'] + '\n' + note, 'nine': dict(s['nine'], camera=note)}
        rev = c.revise(f.p, f.rt, sid, changes, note)['revision']
        if video is not None:
            sf, media, ev, _ = f.fixture(sid, video)
            c.attach_state(f.p, f.rt, sid, f.base, sf, media, ev)
        return rev

    def cli(self, mode, sid, *extra, expected=0):
        args = [mode, '--plan', str(self.d / 'plan.json'), '--runtime', str(self.d / 'runtime.json'),
                '--shot', sid, *map(str, extra)]
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = t.main(args)
        self.assertEqual(rc, expected, err.getvalue() or out.getvalue())
        result = json.loads(err.getvalue() if rc else out.getvalue())
        self.assertEqual((result['network_requests'], result['generation_tasks']), (0, 0))
        return result

    def test_compare_restore_v2_from_v3_and_next_revision(self):
        f = self.f
        f.complete()
        self.revise('S02', '</video><script>不可信输入</script>', f.videos[0])
        c.record_qc(f.p, f.rt, 'S02', f.base, f.review('S02'))
        v2 = copy.deepcopy(f.rt['shots']['S02'])
        self.revise('S02', '慢推近', f.videos[2])
        for sid in ('S02', 'S03'):
            c.record_qc(f.p, f.rt, sid, f.base, f.review(sid))
        c.save_new(self.d / 'plan.json', f.p)
        runtime = self.d / 'runtime.json'
        c.save_new(runtime, f.rt)
        source_hashes = {p: c.file_hash(p) for p in [*f.videos, *self.d.glob('*.state.json'), self.d / 'plan.json']}
        folder = self.d / '并排对比'
        report = self.cli('versions', 'S02', '--out', folder)
        self.assertEqual(c.read_json(runtime), f.rt)
        rows = report['versions']
        self.assertEqual([r['version'] for r in rows], ['V3', 'V2', 'V1'])
        self.assertTrue(rows[0]['current'] and all(r['available'] for r in rows), rows)
        self.assertIn('运镜', rows[1]['changes'])
        page = Path(report['html']).read_text(encoding='utf-8')
        self.assertEqual(page.count('<video controls'), 3)
        self.assertIn("default-src 'none'", page)
        self.assertIn('运镜：慢推近', page)
        for unsafe in ('<script', 'example.invalid', 'fixture-task-', str(f.base), '不可信输入', 'a' * 64):
            self.assertNotIn(unsafe, page)
        for row in rows:
            self.assertIn('src="' + row['preview'] + '"', page)
            self.assertTrue(c.probe(folder / row['preview'])['has_audio'])
        self.cli('versions', 'S02', '--out', folder, expected=2)
        self.assertEqual(page, Path(report['html']).read_text(encoding='utf-8'))
        pick = ['--version', 'V2', '--take', rows[1]['take']]
        self.cli('restore', 'S02', *pick, expected=2)
        self.cli('restore', 'S02', '--version', 'V2', '--take', rows[2]['take'], '--confirm', expected=2)
        self.assertEqual(c.read_json(runtime), f.rt)
        result = self.cli('restore', 'S02', *pick, '--confirm')
        self.assertEqual(result['dependency_review_needed'], ['S03'])
        restored = c.read_json(runtime)
        self.assertEqual(restored['shots']['S01'], f.rt['shots']['S01'])
        self.assertEqual(restored['shots']['S03'], dict(f.rt['shots']['S03'], dependency_review_needed='S02'))
        self.assertEqual(restored['shots']['S02'], dict(v2, qc=None))
        self.assertEqual(restored['history'][:len(f.rt['history'])], f.rt['history'])
        self.assertEqual(restored['history'][len(f.rt['history'])]['previous'], f.rt['shots']['S02'])
        self.assertTrue(all(e['result'] == 'invalidated' for e in restored['edges'].values()))
        self.assertEqual(source_hashes, {p: c.file_hash(p) for p in source_hashes})
        self.cli('restore', 'S02', *pick, '--confirm', expected=2)
        self.assertEqual(c.read_json(runtime), restored)
        f.rt = restored
        with self.assertRaises(ValueError):
            c.assemble(f.p, f.rt, f.base, self.d / 'blocked', width=320, height=180)
        for sid in ('S02', 'S03'):
            c.record_qc(f.p, f.rt, sid, f.base, f.review(sid))
        self.assertEqual(c.assemble(f.p, f.rt, f.base, self.d / 'assembled', width=320, height=180)['status'], 'assembled')
        self.assertEqual(self.revise('S02', '换为固定机位'), 4)

    def test_same_revision_two_originals_no_guess_or_stale_selection(self):
        f = self.f
        f.attach('S01')
        before = copy.deepcopy(f.rt['shots']['S01']['attachment'])
        folder = self.d / 'another'
        folder.mkdir()
        f.dir = folder
        sf, media, ev, _ = f.fixture('S01', f.videos[1])
        c.attach_state(f.p, f.rt, 'S01', f.base, sf, media, ev)
        report = t.versions(f.p, f.rt, 'S01', f.base, self.d / 'same')
        new, old = report['versions']
        self.assertEqual(new['version'], old['version'])
        self.assertNotEqual(new['take'], old['take'])
        self.assertIn('原片不同', old['changes'])
        for wrong in (None, '', new['take'], old['take'][:4]):
            self.blocked('S01', 'V1', wrong)
        f.rt['history'].append({'event': 'other'})
        self.blocked('S01', 'V1', old['take'])
        code = list(t.catalog(f.p, f.rt, 'S01'))[1]
        t.restore(f.p, f.rt, 'S01', f.base, 'V1', code, True)
        self.assertEqual(f.rt['shots']['S01']['attachment'], before)
        self.assertEqual(len(t.catalog(f.p, f.rt, 'S01')), 2)
        self.assertEqual(f.rt['shots']['S03']['dependency_review_needed'], 'S01')
        self.assertEqual(f.rt['edges']['S02->S03']['result'], 'invalidated')

    def blocked(self, sid, version, code):
        f = self.f
        snapshot = copy.deepcopy(f.rt)
        with self.assertRaises(ValueError):
            t.restore(f.p, f.rt, sid, f.base, version, code, True)
        self.assertEqual(f.rt, snapshot)

    def test_rechecks_original_media_materials_spec_and_actual_request(self):
        f = self.f
        ref = self.d / 'ref.png'
        fixtures.png(ref, (40, 70, 120))
        for asset in f.p['assets']:
            asset['source']['path'] = str(ref)
        f.p['shots'][0]['generation'] = fixtures.plan()['shots'][0]['generation']
        f.rt = c.runtime_for(f.p, None)
        media = self.d / 'original.mp4'
        shutil.copyfile(f.videos[0], media)
        sf, _, ev, _ = f.fixture('S01', media)
        c.attach_state(f.p, f.rt, 'S01', f.base, sf, media, ev)
        self.revise('S01', '偏移镜头')
        rows = t.versions(f.p, f.rt, 'S01', f.base, self.d / 'versions')['versions']
        self.assertFalse(rows[0]['available'])
        self.assertTrue(rows[1]['available'])
        for p in (media, ref, sf):
            original = p.read_bytes()
            p.write_bytes(b'changed')
            self.blocked('S01', 'V1', rows[1]['take'])
            p.write_bytes(original)
        archived = f.rt['history'][0]['previous']
        a = archived['attachment']
        for key in ('spec_sha256', 'task_id', 'materials_sha256', 'prompt_sha256', 'output_id'):
            old = a[key]
            a[key] = 'b' * 64
            self.blocked('S01', 'V1', list(t.catalog(f.p, f.rt, 'S01'))[1])
            a[key] = old
        a['bridge_evidence']['actual_body']['contents'][0]['text'] = '伪造的请求'
        self.blocked('S01', 'V1', list(t.catalog(f.p, f.rt, 'S01'))[1])
        rows = t.versions(f.p, f.rt, 'S01', f.base, self.d / 'broken')['versions']
        self.assertFalse(rows[1]['available'])
        self.assertNotIn('preview', rows[1])

    def test_cross_scene_dependency_invalidates_junction_even_outside_scene(self):
        f = self.f
        scene = copy.deepcopy(next(a for a in f.p['assets'] if a['kind'] == 'scene'))
        scene['id'] = 'Elsewhere'
        f.p['assets'].append(scene)
        f.p['shots'][2]['continuity'].update(scene_id='Elsewhere', transition_in='new_scene', transition_reason='离线测试')
        f.rt = c.runtime_for(f.p, None)
        f.complete()
        self.revise('S01', '运镜偏左', f.videos[1])
        self.assertEqual(f.rt['edges']['S02->S03']['result'], 'invalidated')
        for sid in ('S01', 'S02', 'S03'):
            c.record_qc(f.p, f.rt, sid, f.base, f.review(sid))
        self.assertNotIn('dependency_review_needed', f.rt['shots']['S03'])
        self.assertEqual(f.rt['edges']['S02->S03']['result'], 'passed')
        code = list(t.catalog(f.p, f.rt, 'S01'))[1]
        t.restore(f.p, f.rt, 'S01', f.base, 'V1', code, True)
        self.assertEqual(f.rt['edges']['S02->S03']['result'], 'invalidated')
        self.assertEqual(f.rt['shots']['S03']['dependency_review_needed'], 'S01')

    def test_rechecks_transitive_upstream_and_current_continuity(self):
        f = self.f
        f.complete()
        self.revise('S03', '在门外停留')
        f.rt['shots']['S01']['qc'] = None
        self.blocked('S03', 'V1', list(t.catalog(f.p, f.rt, 'S03'))[1])
        c.record_qc(f.p, f.rt, 'S01', f.base, f.review('S01'))
        f.rt['shots']['S02']['dependency_review_needed'] = 'S01'
        self.blocked('S03', 'V1', list(t.catalog(f.p, f.rt, 'S03'))[1])
        c.record_qc(f.p, f.rt, 'S02', f.base, f.review('S02'))
        for sid, point in [('S02', 'end'), ('S03', 'start')]:
            shot = c.selected(f.p, sid)
            continuity = copy.deepcopy(shot['continuity'])
            continuity[point]['layout'] = '新布局'
            f.rt['shots'][sid].setdefault('patch', {})['continuity'] = continuity
        c.effective_plan(f.p, f.rt)
        with self.assertRaisesRegex(ValueError, '连戏'):
            t.restore(f.p, f.rt, 'S03', f.base, 'V1', list(t.catalog(f.p, f.rt, 'S03'))[1], True)


if __name__ == '__main__':
    unittest.main(verbosity=2)
