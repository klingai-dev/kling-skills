"""Offline CLI contract tests. Fake media probes and HTTP, real workflow and receipts."""
import base64
import hashlib
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import jobs
import media
import preflight
import review
import studio
import workflow


class Routes(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        for target in ('socket.getaddrinfo', 'socket.create_connection', 'urllib.request.OpenerDirector.open'):
            self.mock(target, side_effect=AssertionError('network disabled'))
        self.key = self.mock('account.key_and_source', return_value=('offline-only', 'fixture'))
        self.region = self.mock('account.region', return_value='cn')
        self.api = self.mock('studio.api', return_value={'id': 'example', 'status': 'submitted'})
        self.mock('media.probe', side_effect=self.probe)
        self.frame = self.root / 'frame.png'
        self.tail = self.root / 'end.png'
        self.frame.write_bytes(b'fixture-start')
        self.tail.write_bytes(b'fixture-end')
        self.prompt = self.root / 'prompt.txt'
        self.prompt.write_text('  云河向东。\n', encoding='utf-8')
        self.project = self.root / 'production.json'
        self.state = self.root / 'task.json'
        self.plan = workflow.template()
        self.plan['brief'].update(theme='offline', myth_sources=[{'entity': '云河', 'status': 'original',
                                                                  'original_addition': '离线测试设定'}])
        self.plan['world'] = dict(realm='palace', law='floating', terrain='cliff', scale='vast',
                                  culture='jade', motif='gate', avoid='modern objects', overlay='')
        anchors = ['bracket', 'pillar', 'rail']
        self.plan['space'].update(camera_position='under eaves', pressure_side='left', overflow_edges=['top', 'left'],
                                  anchors=anchors, architecture_anchors=anchors, rhythm='rows', anomaly='cloud gate',
                                  people_position_action='walker', cloud_opening='right', negative_space='right',
                                  light_material='jade side light')
        self.plan['shots'][0].update(camera_motion='pan', continuity=dict.fromkeys(workflow.CONTINUITY_FIELDS, 'same'))
        self.plan['assets']['S01'] = {'keyframe': {**self.probe(self.frame), 'qc': {'status': 'pass'}}}
        self.approve_fixture()

    def mock(self, target, **kwargs):
        item = patch(target, **kwargs)
        result = item.start()
        self.addCleanup(item.stop)
        return result

    @staticmethod
    def probe(path, decode=True):
        return {**media.fingerprint(path), 'type': 'image', 'format': 'PNG', 'width': 640, 'height': 360}

    def approve_fixture(self):
        for stage in ('space', 'pilot', 'storyboard'):
            self.plan['approvals'][stage] = {'fingerprint': workflow.token(self.plan, stage),
                                             'confirmed_by': 'offline fixture only'}
        jobs.save(self.project, self.plan)

    def cli(self, action, *options):
        argv = ['studio.py', action, '--state', str(self.state)]
        if action in studio.ROUTES:
            argv.extend(['--project', str(self.project), '--shot-id', 'S01', '--prompt-file', str(self.prompt)])
        out = io.StringIO()
        with patch.object(sys, 'argv', argv + list(map(str, options))), redirect_stdout(out), redirect_stderr(io.StringIO()):
            studio.main()
        return json.loads(out.getvalue())

    def test_text45_single_post_and_durable_snapshot(self):
        p = self.cli('text45')
        self.assertEqual(p['route'], '/text-to-video/kling-4.5-preview')
        self.assertEqual(p['settings'], dict(duration=5, resolution='1080p', prompt_mode='director', aspect_ratio='16:9'))
        self.assertEqual(p['inputs'], ['prompt'])
        self.assertIn('金额未知', p['fee_notice'])
        self.assertFalse(p['billing_known'])
        self.assertEqual(p['generation_tasks'], 0)
        self.api.assert_not_called()
        def post(region, route, key, body):
            receipt = workflow.read(self.state)
            self.assertEqual(receipt['status'], 'submission_unknown')
            self.assertEqual(receipt['route'], route)
            self.assertEqual(receipt['review_id'], p['review_id'])
            self.assertEqual(receipt['request_snapshot'], body)
            self.assertEqual(receipt['external_task_id'], body['options']['external_task_id'])
            self.assertEqual(receipt['payload_sha256'], hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest())
            self.assertEqual(receipt['project_sha256'], review.digest(self.plan))
            self.assertEqual((receipt['project'], receipt['shot_id']), (str(self.project), 'S01'))
            self.assertEqual(set(body), {'prompt', 'settings', 'options'})
            self.assertEqual(body['prompt'], '  云河向东。\n')
            return {'id': 'ok', 'external_id': receipt['external_task_id']}
        self.api.side_effect = post
        flags = ('--submit-approved', p['review_id'])
        result = self.cli('text45', *flags)
        self.assertEqual(result['task_id'], 'ok')
        self.assertNotIn('request_snapshot', result)
        with self.assertRaises(FileExistsError):
            self.cli('text45', *flags)
        self.api.assert_called_once()

    def test_animate45_first_and_optional_last(self):
        flags = ('--first', self.frame, '--resolution', '480p')
        one = self.cli('animate45', *flags, '--dry-run')
        self.assertEqual(one['inputs'], ['prompt', 'first_frame'])
        self.assertFalse(review.preview_path(self.state).exists())
        self.key.assert_not_called()
        flags += ('--last', self.tail)
        two = self.cli('animate45', *flags)
        self.assertEqual(two['route'], '/image-to-video/kling-4.5-preview')
        self.assertEqual(two['settings'], dict(duration=5, resolution='480p', prompt_mode='director'))
        self.cli('animate45', *flags, '--submit-approved', two['review_id'])
        body = self.api.call_args.args[-1]
        self.assertEqual([(x['type'], x.get('id')) for x in body['contents']],
                         [('prompt', None), ('first_frame', 'start'), ('last_frame', 'end')])
        for content, path in zip(body['contents'][1:], [self.frame, self.tail]):
            self.assertEqual(base64.b64decode(content['url']), path.read_bytes())

    def test_duration_edges_and_adaptive(self):
        for duration in (3, 45):
            args = SimpleNamespace(action='text45', duration=duration, prompt_file=self.prompt, aspect_ratio='adaptive')
            self.assertEqual(studio.build(args)['settings']['duration'], duration)
            if self.plan['schema_version'] == 2 or duration <= 30:
                self.plan['shots'][0]['duration'] = duration
                self.approve_fixture()
                p = self.cli('text45', '--duration', duration, '--aspect-ratio', 'adaptive', '--dry-run')
                self.assertEqual((p['duration_seconds'], p['aspect_ratio']), (duration, 'adaptive'))
        self.api.assert_not_called()

    def test_cli_refuses_unsupported_parameters(self):
        cases = [('text45', '--duration', v) for v in ('2', '4.5', '46')]
        cases += [('text45', '--resolution', '720p'), ('text45', '--resolution', '4k'),
                  ('text45', '--prompt-mode', 'precision'), ('text45', '--dynamic-range', 'hdr'),
                  ('text45', '--first', self.frame), ('animate45', '--last', self.tail),
                  ('animate45', '--first', self.frame, '--first', self.tail),
                  ('animate45', '--first', self.frame, '--last', self.tail, '--last', self.tail),
                  ('animate45', '--first', self.frame, '--aspect-ratio', '16:9'),
                  ('animate45', '--first', self.frame, '--middle', self.tail),
                  ('animate45', '--first', self.frame, '--reference', self.tail),
                  ('text-video', '--resolution', '480p'), ('animate', '--first', self.frame, '--duration', '31')]
        for case in cases:
            with self.subTest(case=case), self.assertRaises(SystemExit) as err:
                self.cli(*case)
            self.assertEqual(err.exception.code, 2)
        self.api.assert_not_called()

    def test_gate_and_shot_binding(self):
        for action in ('animate', 'animate45'):
            for path in (self.tail, 'https://example.invalid/frame.png'):
                with self.assertRaises(ValueError):
                    self.cli(action, '--first', path)
        with self.assertRaises(ValueError):
            self.cli('text45', '--duration', 6)
        self.plan['approvals'].pop('storyboard')
        jobs.save(self.project, self.plan)
        with self.assertRaises(ValueError):
            self.cli('text45')
        self.plan['assets']['S01']['keyframe']['qc']['status'] = 'pending'
        self.approve_fixture()
        with self.assertRaises(ValueError):
            self.cli('text45')
        self.api.assert_not_called()

    def test_preview_key_appears_or_changes(self):
        self.key.return_value = ('', 'missing')
        old = self.cli('text45')['review_id']
        self.key.return_value = ('fixture-a', 'test')
        with self.assertRaises(ValueError):
            self.cli('text45', '--submit-approved', old)
        new = self.cli('text45')['review_id']
        self.assertNotEqual(old, new)
        for candidate in ('fixture-b', ''):
            self.key.return_value = (candidate, 'test')
            with self.assertRaises(ValueError):
                self.cli('text45', '--submit-approved', new)
        self.api.assert_not_called()

    def test_ttl_no_sliding_or_cancel_reuse(self):
        now = self.mock('review.time.time', return_value=1000)
        old = self.cli('text45')
        self.assertEqual(old['expires_at_ms'], 1900000)
        now.return_value = 1899
        self.assertEqual(self.cli('text45')['review_id'], old['review_id'])
        now.return_value = 1900
        with self.assertRaises(ValueError):
            self.cli('text45', '--submit-approved', old['review_id'])
        new = self.cli('text45')['review_id']
        self.assertNotEqual(old['review_id'], new)
        self.cli('cancel-review')
        with self.assertRaises(ValueError):
            self.cli('text45', '--submit-approved', new)
        self.api.assert_not_called()

    def test_project_region_and_route_changes(self):
        flags = ('--submit-approved', self.cli('text45')['review_id'])
        with self.assertRaises(ValueError):
            self.cli('text-video', *flags)
        self.region.return_value = 'sg'
        with self.assertRaises(ValueError):
            self.cli('text45', *flags)
        self.region.return_value = 'cn'
        self.plan['revision'] += 1
        jobs.save(self.project, self.plan)
        with self.assertRaises(ValueError):
            self.cli('text45', *flags)
        self.api.assert_not_called()

    def test_prompt_budgets_and_ids(self):
        for action in ('text45', 'animate45'):
            text = 'a' * 26000 + '中' * 11000
            preflight.prompt_check(text, action)
            for invalid in (text + 'a', ' ', '使用@missing', '[Shot 1]'):
                with self.assertRaises(ValueError):
                    preflight.prompt_check(invalid, action)
        preflight.prompt_check('沿@start移动至@end', 'animate45', ids=['start', 'end'])
        with self.assertRaises(ValueError):
            preflight.prompt_check('中' * 11001, 'text-video')
        with self.assertRaises(ValueError):
            preflight.prompt_check('a' * 10001, 'image', 8)

    def test_original_routes(self):
        jobs.save(self.project, dict(self.plan, assets={}, approvals={'space': self.plan['approvals']['space']}))
        image = self.cli('image', '--reference', self.frame, '--dry-run')
        jobs.save(self.project, self.plan)
        self.assertEqual(image['settings'], dict(result_type='single', n=1, resolution='2k', aspect_ratio='1:1'))
        self.assertEqual(image['route'], '/image-generation/kling-4.0')
        text = self.cli('text-video', '--resolution', '4k', '--dynamic-range', 'hdr', '--dry-run')
        self.assertEqual(text['route'], '/text-to-video/kling-4.0')
        self.assertEqual(text['settings']['dynamic_range'], 'hdr')
        with self.assertRaises(ValueError):
            self.cli('text-video', '--resolution', '720p', '--dynamic-range', 'hdr')
        frames = self.cli('animate', '--first', self.frame, '--middle', self.tail, '--last', self.tail, '--dry-run')
        self.assertEqual(frames['route'], '/image-to-video/kling-4.0')
        self.assertEqual(frames['inputs'], ['prompt', 'first_frame', 'middle_frame', 'last_frame'])
        source = 'https://example.invalid/source.mp4?signature=test'
        flags = ('--role', 'feature_video', '--source-url', source, '--reference', self.frame)
        with self.assertRaises(ValueError):
            self.cli('remix', *flags)
        with patch('studio.video_value', return_value=source):
            remix = self.cli('remix', *flags, '--remote-preflight-approved', '--dry-run')
        self.assertEqual(remix['route'], '/omni-video/kling-4.0')
        self.assertEqual(remix['inputs'], ['prompt', 'feature_video', 'refer_image'])
        self.assertNotIn('signature', str(remix))
        self.api.assert_not_called()

    def test_changed_remote_last_frame(self):
        flags = ('--first', self.frame, '--last', 'https://example.invalid/end.png', '--remote-preflight-approved')
        with patch('preflight.remote_file', return_value=self.tail):
            p = self.cli('animate45', *flags)
            self.tail.write_bytes(b'changed')
            with self.assertRaises(ValueError):
                self.cli('animate45', *flags, '--submit-approved', p['review_id'])
        self.api.assert_not_called()

    def test_old_receipt_download_and_unavailable_billing(self):
        jobs.save(self.state, dict(action='animate', region='cn', task_id='old'))
        output = self.root / 'out.mp4'
        url = 'https://example.invalid/out.mp4'
        self.api.return_value = [dict(id='old', status='succeeded', billing=None, outputs=[dict(type='video', url=url)])]
        def fetch(_, target):
            target.write_bytes(b'mock-media')
            return media.fingerprint(target)
        with patch('studio.fetch_output', side_effect=fetch) as download, patch('media.probe', return_value={'type': 'video'}):
            result = self.cli('collect', '--output', output)
        download.assert_called_once_with(url, output)
        self.assertFalse(result['billing_known'])
        self.assertEqual(result['delivery_status'], 'technical_pass_visual_pending')
        self.assertEqual(workflow.read(self.state)['download']['sha256'], media.fingerprint(output)['sha256'])
        self.api.assert_called_once_with('cn', '/tasks?task_ids=old', 'offline-only')

    def test_unknown_recover_collect_and_billing_without_repost(self):
        approved = self.cli('text45')['review_id']
        self.api.side_effect = TimeoutError('mock')
        with self.assertRaisesRegex(ValueError, 'collect'):
            self.cli('text45', '--submit-approved', approved)
        with self.assertRaises(FileExistsError):
            self.cli('text45', '--submit-approved', approved)
        self.api.assert_called_once()
        external = workflow.read(self.state)['external_task_id']
        found = dict(id='found', external_id=external, status='processing', billing=[])
        self.api.side_effect = [[found], [found]]
        self.assertFalse(self.cli('collect')['billing_known'])
        self.assertEqual([c.args[1] for c in self.api.call_args_list[1:]],
                         ['/tasks?external_task_ids=' + external, '/tasks?task_ids=found'])
        bills = [{'currency': 'CNY', 'amount': '1.200'}, {'unit': 'fixture', 'amount': '0.30'}]
        outputs = [{'type': 'video', 'url': 'https://example.invalid/out.mp4', 'duration': 4.96}]
        done = dict(found, status='succeeded', outputs=outputs, usage={'output_duration': 5}, billing=bills)
        self.api.side_effect = [[dict(done, external_id='other')], [done]]
        with self.assertRaises(ValueError):
            self.cli('collect')
        self.assertEqual(self.cli('collect')['billing'], bills)
        saved = workflow.read(self.state)
        self.assertEqual(saved['usage']['output_duration'], 5)
        self.assertEqual(saved['outputs'][0]['duration'], 4.96)
        self.assertEqual(saved['request_snapshot']['options']['external_task_id'], external)
        self.assertTrue(all(len(c.args) == 3 for c in self.api.call_args_list[1:]))


if __name__ == '__main__':
    unittest.main(verbosity=2)
