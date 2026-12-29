"""Offline, synthetic color cards and mock observations only. Set CINEMA_TEST_TMP explicitly."""
import contextlib
import copy
import io
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

import assist
import cinema as c
import test_cinema as fixtures


class Assistance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.MediaFlow.setUpClass()
        cls.addClassCleanup(fixtures.MediaFlow.tearDownClass)
        f = fixtures.MediaFlow()
        f.setUp()
        cls.addClassCleanup(f.tearDown)
        video = f.dir / "black-white.mp4"
        c.ffmpeg(["-f", "lavfi", "-i", r"color=c=black:s=160x90:r=24:d=3,drawbox=color=white:t=fill:enable=gte(t\,1)",
                  "-c:v", "libx264", "-n", str(video)])
        f.attach("S01")
        state, media, ev, _ = f.fixture("S02", video)
        c.attach_state(f.p, f.rt, "S02", f.base, state, media, ev)
        f.attach("S03")
        cls.fx = f
        cls.root = f.dir
        cls.options = ["--plan", str(f.dir / "plan.json"), "--runtime", str(f.dir / "runtime.json")]
        c.save_new(cls.options[1], f.p)
        c.save_new(cls.options[3], f.rt)
        cls.task_path = f.dir / "task" / "task.json"
        with patch("urllib.request.urlopen", side_effect=AssertionError("no network")), contextlib.redirect_stdout(io.StringIO()):
            if assist.main(["prepare", *cls.options, "--shot", "S02", "--out", str(cls.task_path.parent)]):
                raise AssertionError("task preparation failed")
        cls.task = c.read_json(cls.task_path)

    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=self.root)
        self.addCleanup(temp.cleanup)
        self.out = Path(temp.name)
        self.p = self.fx.p
        self.rt = copy.deepcopy(self.fx.rt)
        self.raw = dict(task_id=self.task["task_id"], observer="离线合成测试，非真实视觉模型", source="frames",
                        observations=[dict(category="光线", status="疑点", confidence="高", time_seconds=1,
                                           evidence="合成色卡由黑变白", suggestion="人工复看过渡点")])

    def run_cli(self, command, *args, code=0):
        text, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(text), contextlib.redirect_stderr(err):
            result = assist.main([command, *self.options, "--task", str(self.task_path), *map(str, args)])
        self.assertEqual(code, result, err.getvalue())
        data = json.loads((err if code else text).getvalue())
        self.assertEqual(data["network_requests"], 0)
        self.assertEqual(data["generation_tasks"], 0)
        return data

    def test_detects_real_black_freeze_cut_and_markers(self):
        risks = self.task["technical"]
        self.assertEqual({r["category"] for r in risks}, {"近黑画面", "疑似定帧", "画面突变"})
        self.assertIn(("近黑画面", 0, 1), [(r["category"], r["time_seconds"], r["end_seconds"]) for r in risks])
        self.assertTrue(any(r["category"] == "画面突变" and r["time_seconds"] == 1 for r in risks))
        frames = self.task["frames"]
        self.assertEqual(frames[0]["shot_id"], "S01")
        self.assertEqual(frames[-1]["shot_id"], "S03")
        self.assertEqual(frames[-1]["time_seconds"], 0)
        self.assertAlmostEqual(frames[0]["time_seconds"], 71/24, places=4)
        self.assertEqual(self.task["montage"]["rows"], [[frames[0]["file"], frames[1]["file"]],
                                                        [frames[-2]["file"], frames[-1]["file"]]])
        info = c.ffmpeg(["-i", str(self.task_path.parent / "junctions.jpg"), "-f", "null", "-"])
        self.assertIn("1920x1528", info)

    def test_unknown_report_no_qc_side_effect(self):
        original = c.file_hash(self.options[3])
        result = self.run_cli("report", "--out", self.out / "unknown")
        report = c.read_json(result["report"])
        self.assertEqual(len(report["observations"]), 8)
        self.assertTrue(all(r["status"] == r["confidence"] == "未知" and r["time_seconds"] is None for r in report["observations"]))
        self.assertNotIn("result", report)
        self.assertIn("仅供人工复核", Path(result["markdown"]).read_text(encoding="utf-8"))
        self.run_cli("check", "--report", result["report"])
        self.run_cli("report", "--out", self.out / "unknown", code=2)
        self.assertEqual(original, c.file_hash(self.options[3]))
        with self.assertRaises(ValueError):
            c.record_qc(self.p, self.rt, "S02", self.root, report)
        with self.assertRaises(ValueError):
            c.require_qc(self.p, self.rt, "S02", self.root)

    def test_cli_observation_to_validated_report_and_board(self):
        self.raw["observations"].append(dict(self.raw["observations"][0], time_seconds=0,
            peer={"shot_id": "S01", "time_seconds": self.task["frames"][0]["time_seconds"]},
            evidence="前红后黑，合成测试 ![x](https://example.invalid)"))
        path = self.out / "observations.json"
        c.save_new(path, self.raw)
        self.run_cli("check", "--observations", path)
        result = self.run_cli("report", "--observations", path, "--out", self.out / "result")
        self.run_cli("check", "--report", result["report"])
        report = assist.load_report(self.p, self.rt, self.root, self.task_path, result["report"])
        self.assertEqual({x["category"] for x in report["observations"]}, set(assist.QUESTIONS))
        self.assertEqual([x["category"] for x in report["observations"] if x["status"] == "疑点"], ["光线", "光线"])
        self.assertNotIn("![x]", Path(result["markdown"]).read_text(encoding="utf-8"))
        report["observations"][0]["time_seconds"] = 8
        c.save_new(self.out / "bad.json", report)
        self.run_cli("check", "--report", self.out / "bad.json", code=2)

    def test_finite_times_frame_vs_video_and_invalid_inputs(self):
        for value in (None, -1, 3, True, "1", float("nan"), float("inf"), 0.123):
            self.raw["observations"][0]["time_seconds"] = value
            with self.subTest(value=value), self.assertRaises(ValueError):
                assist.normalize(self.task, self.raw)
        self.raw["source"] = "video"
        assist.normalize(self.task, self.raw)
        for change in ({"status": "passed"}, {"confidence": "自动通过"}, {"category": "自动重拍"},
                       {"evidence": ""}, {"suggestion": " "}, {"result": "passed"},
                       {"peer": {"shot_id": "S03", "time_seconds": 3}}, {"peer": {"shot_id": "S04", "time_seconds": 0}}):
            row = dict(self.raw["observations"][0], **change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                assist.normalize(self.task, dict(self.raw, observations=[row]))
        for change in ({"task_id": "old"}, {"source": "none"}, {"observer": ""}, {"result": "passed"}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                assist.normalize(self.task, dict(self.raw, **change))

    def test_revision_and_neighbor_drift_invalidate_task(self):
        for sid in ("S01", "S02", "S03"):
            rt = copy.deepcopy(self.rt)
            c.revise(self.p, rt, sid, {"prompt": c.selected(self.p, sid)["prompt"] + " 核对停顿"}, "合成测试")
            with self.subTest(sid=sid), self.assertRaises(ValueError):
                assist.load_task(self.p, rt, self.root, self.task_path)
        self.rt["shots"]["S01"]["attachment"]["media_sha256"] = "a" * 64
        with self.assertRaises(ValueError):
            assist.load_task(self.p, self.rt, self.root, self.task_path)

    def test_task_image_and_measurement_drift(self):
        copied = self.out / "copy"
        shutil.copytree(self.task_path.parent, copied)
        (copied / "junctions.jpg").write_bytes(b"not image")
        with self.assertRaises(ValueError):
            assist.load_task(self.p, self.rt, self.root, copied / "task.json")
        self.rt["shots"]["S02"]["attachment"]["measured"]["duration"] = 3.2
        with self.assertRaises(ValueError):
            assist.prepare(self.p, self.rt, self.root, "S02", self.out / "bad")

    def test_irregular_pts_and_planned_cut_not_file_tail(self):
        times = [0, 0.1, 1.123456, 1.4, 2.928, 3, 3.125]
        indices, start, end = assist.sample(times, 3, "current", [])
        self.assertEqual((start, end), (0, 4))
        self.assertIn(6, indices)  # still inspect the full source
        self.assertEqual(assist.sample(times, 3, "previous", [])[0], [4])
        self.assertEqual(assist.sample(times, 3, "next", [])[0], [0])

    def test_separate_human_record_does_not_mutate_assist_or_invalidate_binding(self):
        # Synthetic fixture, not actual visual approval.
        with self.assertRaises(ValueError):
            c.require_qc(self.p, self.rt, "S02", self.root)
        c.record_qc(self.p, self.rt, "S02", self.root, self.fx.review("S02"))
        before = c.digest(self.rt)
        task = assist.load_task(self.p, self.rt, self.root, self.task_path)
        report = assist.build_report(task, self.raw)
        self.assertTrue(report["requires_human_review"])
        self.assertEqual(self.rt["shots"]["S02"]["qc"]["method"], "human_view_and_listen")
        self.assertEqual(c.digest(self.rt), before)

    def test_missing_neighbor_fallback_no_fonts_and_no_current(self):
        self.rt["shots"].pop("S01")
        self.rt["shots"].pop("S03")
        original = c.ffmpeg
        def no_fonts(args, *rest):
            if "drawtext" in str(args):
                raise ValueError("missing drawtext")
            return original(args, *rest)
        with patch.object(c, "ffmpeg", side_effect=no_fonts):
            r = assist.prepare(self.p, self.rt, self.root, "S02", self.out / "single")
        t = assist.load_task(self.p, self.rt, self.root, r["task"])
        self.assertEqual(len(t["montage"]["rows"]), 1)
        self.assertTrue(all(not f["stamped"] and f["role"] == "current" for f in t["frames"]))
        self.assertIn("接点未知", assist.markdown(t, assist.build_report(t, assist.blank(t))))
        with self.assertRaises(ValueError):
            assist.prepare(self.p, self.rt, self.root, "S01", self.out / "missing")
        with self.assertRaises(ValueError):
            assist.load_task(self.p, self.fx.rt, self.root, r["task"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
