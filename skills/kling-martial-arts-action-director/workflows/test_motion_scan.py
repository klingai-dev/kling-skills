"""Offline fixtures only. Set TMPDIR to a scratch directory before running."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import cinema as c
import motion_scan as ms


class MotionScanTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory(prefix='motion-scan-')
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name).resolve()
        self.media = self.root / '测试 片.mp4'
        self.out = self.root / 'review'

    def clip(self, source):
        c.ffmpeg(['-f', 'lavfi', '-i', source, '-an', '-c:v', 'mpeg4', '-n', str(self.media)], 20)

    def test_static_cli_cap_and_index(self):
        self.clip('color=black:s=80x48:r=10:d=46')
        sha = c.file_hash(self.media)
        cmd = [sys.executable, '-B', ms.__file__, '--media', str(self.media), '--out', str(self.out)]
        data = json.loads(subprocess.check_output(cmd, timeout=30))
        self.assertEqual(data, c.read_json(self.out / 'scan.json'))
        self.assertEqual((data['media_sha256'], c.file_hash(self.media)), (sha, sha))
        self.assertEqual((data['start'], data['end'], data['sample_count']), (0, 45, 450))
        self.assertEqual(data['low_change'], [{'start': 0, 'end': 44.9}])
        self.assertFalse(data['sudden_changes'] or data['relative_peaks'])
        self.assertEqual((data['visual_qc'], data['network_requests'], data['generation_tasks']), ('not_run', 0, 0))
        self.assertIn('未执行视觉验收', (self.out / 'report.md').read_text(encoding='utf-8'))
        self.assertEqual([x['sample'] for x in data['frames']], list(range(1, 13)))
        png = self.out / data['grid']
        c.ffmpeg(['-protocol_whitelist', 'file', '-i', str(png), '-frames:v', '1', '-f', 'null', '-'], 10)
        # Identical black cells must still have different printed times.
        index = [{'target_seconds': 0}]
        black = [bytes(ms.W * ms.H * 3)]
        self.assertNotEqual(ms.grid_png(black, index, 1), ms.grid_png(black, [{'target_seconds': 60.1}], 1))

    def test_cut_absolute_time(self):
        self.clip(r'color=black:s=90x160:r=20:d=4,negate=enable=gte(t\,2)')
        data = ms.scan(self.media, self.out, start=1, duration=2)
        self.assertEqual((data['start'], data['end'], data['focus']), (1, 3, 2))
        self.assertEqual([x['time'] for x in data['sudden_changes']], [2])
        self.assertEqual(len(data['low_change']), 2)
        self.assertEqual(data['frames'][6]['target_seconds'], 2)

    def test_continuous_motion_explicit_focus(self):
        self.clip('testsrc2=size=160x90:rate=25:duration=4')
        data = ms.scan(self.media, self.out, start=0.33, duration=2.02, focus=2.0)
        self.assertEqual((data['start'], data['end'], data['focus']), (0.33, 2.35, 2.0))
        self.assertFalse(data['low_change'] or data['sudden_changes'])
        self.assertTrue(1 <= len(data['relative_peaks']) <= 5)
        times = [x['target_seconds'] for x in data['frames']]
        self.assertEqual(times, sorted(set(times)))
        self.assertTrue(0.33 <= times[0] < 2 <= times[-1] < 2.35)

    def test_short_window_thresholds(self):
        data = ms.changes([b'\x00', b'\xff'], [9.9, 10])
        self.assertEqual(data['sudden_changes'], [{'time': 10, 'delta': 255}])
        samples = [bytes([i]) for i in range(6)]
        times = [i / 10 for i in range(6)]
        self.assertFalse(ms.changes(samples[:5], times[:5])['low_change'])
        self.assertEqual(ms.changes(samples, times)['low_change'], [{'start': 0, 'end': 0.5}])

    def test_tail_no_overwrite(self):
        self.clip('color=black:s=80x48:r=20:d=2.05')
        data = ms.scan(self.media, self.out, start=2, focus=2.01)
        self.assertEqual(data['end'], 2.05)
        self.assertIn('无法计算帧间差', ms.report(data))
        self.assertEqual(data['frames'], [{'sample': 1, 'target_seconds': 2}])
        self.assertFalse(data['low_change'] or data['sudden_changes'] or data['relative_peaks'])
        with self.assertRaises(ValueError):
            ms.scan(self.media, self.out)
        self.assertEqual(data, c.read_json(self.out / 'scan.json'))

    def test_invalid_ranges(self):
        self.clip('color=gray:s=80x48:r=20:d=2')
        for options in ({'duration': 0}, {'duration': 46}, {'duration': float('nan')},
                        {'start': -1}, {'start': 2}, {'start': float('inf')}, {'focus': 2},
                        {'focus': float('nan')}, {'start': 1, 'focus': .5}, {'duration': 1, 'focus': 1}):
            with self.subTest(options=options), self.assertRaises(ValueError):
                ms.scan(self.media, self.out, **options)
        self.assertFalse(self.out.exists())

    def test_reject_links_and_non_media(self):
        self.media.write_text('#EXTM3U\n#EXT-X-ENDLIST\n', encoding='ascii')
        link = self.root / 'link.mp4'
        link.symlink_to(self.media)
        for src in (link, self.media, 'https://example.invalid/video.mp4'):
            with self.subTest(src=src), self.assertRaises(ValueError):
                ms.scan(src, self.out)
        self.assertFalse(self.out.exists())


if __name__ == '__main__':
    unittest.main()
