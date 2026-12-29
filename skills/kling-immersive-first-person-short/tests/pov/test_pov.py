"""Offline tests. Synthetic media prove only mechanics, NOT POV quality.
Set POV_TEST_CACHE to an existing dedicated writable cache directory.
All generated files stay there; no network or generation API is used.
"""
import base64
import copy
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("pov", ROOT / "workflows" / "pov.py")
pov = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(pov)


def cache():
    path = os.environ.get("POV_TEST_CACHE")
    if not path or not Path(path).is_dir():
        raise RuntimeError("Set POV_TEST_CACHE to an existing dedicated writable cache directory")
    return Path(path).resolve()


def save(path, obj):
    Path(path).write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


class PlanTests(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp(prefix="pov-plan-test-", dir=cache()))
        self.plan = pov.old_house()

    def codes(self):
        return {e["code"] for e in pov.lint(self.plan, self.base)["errors"]}

    def add_asset(self, aid="E1", kind="E", layout="single_view"):
        image = self.base / (aid + ".png")
        image.write_bytes(base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/l9sAAAAASUVORK5CYII="))
        asset = {"id": aid, "type": kind, "source_path": str(image), "sha256": pov.digest(image),
                 "fixed_traits": ["固定门入口与西窗方向"], "allowed_variation": [],
                 "reference_duties": [pov.ASSET_DUTIES[kind]], "layout": layout}
        self.plan["assets"].append(asset)
        return asset

    def test_three_shot_positive(self):
        self.assertEqual(pov.lint(self.plan, self.base)["decision"], "RUN")
        self.assertEqual(sum(s["duration"] for s in self.plan["shots"]), 15)
        self.assertTrue(all(s["output"]["status"] == "planned" for s in self.plan["shots"]))

    def test_no_hands_is_allowed(self):
        self.assertEqual(self.plan["shots"][2]["body_anchor"]["kind"], "none")
        self.assertNotIn("body", self.codes())

    def test_other_character_face_is_allowed(self):
        self.plan["shots"][2]["visible_event_evidence"].append("门内另一人物正脸抬眼看向主角")
        self.assertEqual(self.codes(), set())

    def test_blurred_partial_reflection_is_allowed(self):
        self.plan["shots"][2]["body_anchor"] = {"kind": "blurred_partial_reflection", "reason": "窗上仅有模糊袖口反射"}
        self.assertEqual(self.codes(), set())

    def test_third_person_hard_failure(self):
        self.plan["shots"][1]["camera_pov"] = "third_person"
        self.assertIn("pov", self.codes())

    def test_protagonist_exterior_hard_failure(self):
        self.plan["shots"][1]["story_job"] = "从背后展示主角全身走进屋内"
        self.assertIn("pov_leak", self.codes())

    def test_negative_lock_is_not_a_positive_leak(self):
        self.plan["shots"][0]["negative_locks"].append("禁止第三人称")
        self.assertEqual(self.codes(), set())

    def test_missing_visible_evidence_hard_failure(self):
        self.plan["shots"][1]["visible_event_evidence"] = []
        self.assertIn("visible_evidence", self.codes())

    def test_sound_only_is_not_visible_evidence(self):
        self.plan["shots"][1]["visible_event_evidence"] = ["只有声音，听到门响"]
        self.assertIn("visible_evidence", self.codes())

    def test_bad_scene_reference(self):
        self.plan["shots"][1]["scene_id"] = "missing"
        self.assertIn("scene_reference", self.codes())

    def test_duplicate_shot_id(self):
        self.plan["shots"][1]["id"] = "S01"
        self.assertIn("shot_id", self.codes())

    def test_broken_state(self):
        self.plan["shots"][1]["start_state"] = {"door": "已经打开"}
        self.assertIn("continuity", self.codes())

    def test_scene_change_needs_visible_transition(self):
        other = copy.deepcopy(self.plan["scenes"][0])
        other["id"] = "other"
        self.plan["scenes"].append(other)
        self.plan["shots"][1]["scene_id"] = "other"
        self.assertIn("continuity", self.codes())

    def test_explicit_transition_is_allowed(self):
        shot = self.plan["shots"][1]
        shot["start_state"] = {"location": "十分钟后门前", "door": "关闭"}
        shot["transition"] = {"kind": "time_jump", "reason": "用户剧本明确十分钟后", "visible_bridge": ["天光明确变化"],
                              "from_state": self.plan["shots"][0]["end_state"], "to_state": shot["start_state"]}
        self.assertEqual(self.codes(), set())

    def test_planning_board_cannot_be_first_frame(self):
        self.add_asset(layout="planning_board")
        self.plan["shots"][0]["input"] = {"mode": "first_frame", "first_frame": "E1"}
        self.assertIn("planning_board", self.codes())

    def test_bad_aspect_ratio(self):
        self.plan["project"]["locked_facts"]["aspect_ratio"] = "2:1"
        self.assertIn("aspect_ratio", self.codes())

    def test_all_flat_45_aspect_ratios(self):
        for aspect in pov.ASPECTS:
            self.plan["project"]["locked_facts"]["aspect_ratio"] = aspect
            self.assertEqual(self.codes(), set(), aspect)

    def test_duration_bounds(self):
        for value in (2, 46, 5.0, True, "5"):
            self.plan["shots"][1]["duration"] = value
            self.assertIn("duration", self.codes(), value)

    def test_duration_3_and_45_are_not_old_5_10_limit(self):
        self.plan["shots"][0]["duration"] = 3
        self.plan["shots"][1]["duration"] = 45
        self.plan["project"]["locked_facts"]["target_duration"] = 53
        self.assertEqual(self.codes(), set())

    def test_duration_total_is_locked(self):
        self.plan["project"]["locked_facts"]["target_duration"] = 16
        self.assertIn("duration_total", self.codes())

    def test_contact_requires_feedback(self):
        self.plan["shots"][0]["contact"].pop("feedback")
        self.assertIn("contact", self.codes())

    def test_none_body_requires_reason(self):
        self.plan["shots"][2]["body_anchor"].pop("reason")
        self.assertIn("body_reason", self.codes())

    def test_asset_missing_file_and_changed_hash(self):
        asset = self.add_asset()
        self.plan["shots"][0]["input"] = {"mode": "first_frame", "first_frame": "E1"}
        asset["sha256"] = "0" * 64
        self.assertIn("asset_hash", self.codes())
        asset["source_path"] = str(self.base / "missing.png")
        self.assertIn("asset_file", self.codes())

    def test_asset_single_duty(self):
        self.add_asset()["reference_duties"].append("character_identity")
        self.assertIn("asset_duty", self.codes())

    def test_mixed_first_frame_and_multi_reference(self):
        self.add_asset()
        self.plan["shots"][0]["input"] = {"mode": "first_frame", "first_frame": "E1"}
        self.plan["shots"][0]["refs"] = [{"asset_id": "E1", "duty": "space_layout"}]
        self.assertIn("mixed_inputs", self.codes())

    def test_ten_multi_refs_fail(self):
        refs = []
        for i in range(10):
            asset = self.add_asset(aid="E%d" % i)
            refs.append({"asset_id": asset["id"], "duty": "space_layout"})
        self.plan["shots"][0]["input"] = {"mode": "multi_reference"}
        self.plan["shots"][0]["refs"] = refs
        self.assertIn("mixed_inputs", self.codes())

    def test_prompt_mapping_and_language_preservation(self):
        self.add_asset()
        self.add_asset(aid="C1", kind="C")
        self.plan["project"]["locked_facts"]["language"] = "ja-JP"
        self.plan["project"]["locked_facts"]["dialogue"] = ["おかえり。"]
        self.plan["shots"][1]["input"] = {"mode": "multi_reference"}
        self.plan["shots"][1]["refs"] = [{"asset_id": "E1", "duty": "space_layout"}, {"asset_id": "C1", "duty": "character_identity"}]
        text = pov.prompt_text(self.plan, self.base, "S02")
        for fragment in ("@E1", "@C1", "space_layout", "character_identity", "おかえり。", "首状态", "尾状态", "声音", "其他人物可正常露脸"):
            self.assertIn(fragment, text)
        self.assertNotIn("=== S01", text)
        self.assertNotIn("=== S03", text)
        self.assertNotIn("First-person POV,", text)

    def test_prompt_all_shots_no_forced_references(self):
        text = pov.prompt_text(self.plan, self.base)
        self.assertEqual(text.count("=== S"), 3)
        self.assertIn("无强制新增参考素材", text)

    def test_prompt_refuses_unknown_or_duplicate_selection(self):
        for value in ("S09", "S02,S02"):
            with self.assertRaises(pov.GateError):
                pov.prompt_text(self.plan, self.base, value)

    def test_generated_success_not_visual_acceptance(self):
        self.plan["shots"][0]["output"]["status"] = "succeeded"
        report = pov.lint(self.plan, self.base)
        self.assertTrue(report["warnings"])
        self.assertIn("NOT", report["meaning"])

    def test_old_api_fields_fail(self):
        self.plan["shots"][0]["mode"] = "pro"
        self.plan["shots"][0]["sound"] = "on"
        self.assertIn("old_api_fields", self.codes())

    def test_bad_resolution(self):
        self.plan["project"]["locked_facts"]["resolution"] = "720p"
        self.assertIn("resolution", self.codes())

    def test_single_optional_recommendation_not_forced(self):
        report = pov.lint(self.plan, self.base)
        self.assertEqual(report["representative_recommendation"]["shot_id"], "S01")
        self.assertTrue(report["representative_recommendation"]["optional"])
        self.plan["project"]["representative_shot_recommended"] = True
        self.assertIsNone(pov.lint(self.plan, self.base)["representative_recommendation"])

    def test_malformed_schema_returns_no_run(self):
        variants = [[], {"shots": "not-list"}, {"project": "not-object"}]
        broken = copy.deepcopy(self.plan)
        broken["shots"][0]["id"] = ["invalid"]
        variants.append(broken)
        broken = copy.deepcopy(self.plan)
        broken["assets"] = [{"id": "E1", "type": ["E"]}]
        variants.append(broken)
        for variant in variants:
            self.assertEqual(pov.lint(variant, self.base)["decision"], "NO-RUN")

    def test_plan_version_is_integer(self):
        self.plan["project"]["plan_version"] = "v1"
        self.assertIn("plan_version", self.codes())

    def test_init_cli_preserves_original_input_without_overwrite(self):
        path = self.base / "cli-init.json"
        original = "原台词：别动这扇门。"
        cmd = [sys.executable, str(ROOT / "workflows" / "pov.py"), "init", "--original-input", original, "--output", str(path)]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        created = pov.load(path)
        self.assertEqual(created["project"]["original_input"], original)
        self.assertTrue(created["project"]["needs_user_adaptation"])
        self.assertEqual(pov.lint(created, self.base)["decision"], "NO-RUN")
        sha = pov.digest(path)
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(pov.digest(path), sha)

    def test_exclusive_outputs(self):
        path = self.base / "plan.json"
        pov.exclusive(path, self.plan)
        first = pov.digest(path)
        with self.assertRaises(pov.GateError):
            pov.exclusive(path, {})
        self.assertEqual(pov.digest(path), first)


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg unavailable: synthetic-media tests not run")
class MediaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture = Path(tempfile.mkdtemp(prefix="pov-synthetic-only-", dir=cache()))
        cls.videos = {}
        for name, size, fps, color in (("blue", "854x480", 25, "blue"), ("red", "854x480", 25, "red"),
                                       ("size", "1280x720", 25, "green"), ("fps", "854x480", 30, "yellow")):
            path = cls.fixture / (name + ".mp4")
            cmd = [shutil.which("ffmpeg"), "-nostdin", "-hide_banner", "-v", "error", "-n", "-f", "lavfi", "-i",
                   "color=c=%s:s=%s:r=%s:d=5" % (color, size, fps), "-f", "lavfi", "-i",
                   "sine=frequency=440:sample_rate=48000:duration=5", "-c:v", "mpeg4", "-c:a", "aac", "-shortest", str(path)]
            result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=60)
            if result.returncode:
                raise RuntimeError(result.stderr)
            cls.videos[name] = path
        (cls.fixture / "SYNTHETIC_ONLY.txt").write_text("Pure colors and sine tones: technical test media, never POV achievements or human-reviewed content.\n", encoding="utf-8")

    def setUp(self):
        self.base = Path(tempfile.mkdtemp(prefix="pov-media-test-", dir=cache()))
        self.plan = pov.old_house()
        self.plan_path = self.base / "plan-v1.json"
        self.plan["project"]["locked_facts"]["resolution"] = "480p"
        for i, shot in enumerate(self.plan["shots"]):
            target = self.base / (shot["id"] + ".mp4")
            shutil.copyfile(self.videos["blue" if i != 1 else "red"], target)
            shot["output"] = {"status": "succeeded", "task_id": "synthetic-local-%s" % shot["id"], "file": str(target), "qc": None}
        save(self.plan_path, self.plan)

    def form(self, sid="S02", fail=None):
        shot = pov.find_shot(self.plan, sid)
        path = shot["output"]["file"]
        dims = {key: {"result": "fail" if key == fail else "pass", "evidence": [{"time": "00:01.000", "observation": "SYNTHETIC ONLY: test assertion for " + key + "; not actual POV evidence"}]} for key in pov.DIMENSIONS}
        return {"shot_id": sid, "revision": shot["revision"], "human_reviewed": True,
                "reviewer": {"name": "Synthetic test fixture; NOT a real reviewer"}, "reviewed_at": pov.now(),
                "media": {"file": str(path), "sha256": pov.digest(path), "state": "succeeded", "task_id": shot["output"]["task_id"]},
                "dimensions": dims, "overall": "failed" if fail else "passed"}

    def record(self, sid="S02", fail=None):
        shot = pov.find_shot(self.plan, sid)
        report = pov.record_qc(self.plan, shot, self.form(sid, fail), self.base)
        path = self.base / (sid + ("-failed" if fail else "-passed") + ".qc.json")
        save(path, report)
        shot["output"]["qc"] = str(path)
        save(self.plan_path, self.plan)
        return path, report

    def test_actual_probe_without_ffprobe(self):
        from unittest import mock
        original = pov.shutil.which
        with mock.patch.object(pov.shutil, "which", side_effect=lambda name: None if name == "ffprobe" else original(name)):
            result = pov.media_probe(self.videos["blue"])
        self.assertEqual(result["width"], 854)
        self.assertEqual(result["height"], 480)
        self.assertEqual(result["fps"], 25)
        self.assertEqual(result["probe"], "ffmpeg-stderr+decode")
        self.assertTrue(result["audio"])

    def test_qc_actual_file_and_pass_consistency(self):
        path, report = self.record()
        self.assertEqual(report["outcome"], "passed")
        self.assertFalse(report["failed_dimensions"])
        self.assertTrue(path.is_file())
        self.assertIn("no automatic visual conclusion", report["scope"])

    def test_qc_nonexistent_file(self):
        form = self.form()
        form["media"]["file"] = str(self.base / "missing.mp4")
        with self.assertRaises(pov.GateError):
            pov.record_qc(self.plan, self.plan["shots"][1], form, self.base)

    def test_qc_text_file_is_not_real_video(self):
        target = self.base / "fake.mp4"
        target.write_text("not video", encoding="utf-8")
        shot = self.plan["shots"][1]
        shot["output"]["file"] = str(target)
        with self.assertRaises(pov.GateError):
            pov.record_qc(self.plan, shot, self.form(), self.base)

    def test_qc_fake_pass_with_failure(self):
        form = self.form(fail="pov")
        form["overall"] = "passed"
        with self.assertRaises(pov.GateError):
            pov.record_qc(self.plan, self.plan["shots"][1], form, self.base)

    def test_qc_pass_missing_evidence(self):
        form = self.form()
        form["dimensions"]["pov"]["evidence"] = []
        with self.assertRaises(pov.GateError):
            pov.record_qc(self.plan, self.plan["shots"][1], form, self.base)

    def test_qc_requires_human_form_and_reviewer(self):
        for key in ("reviewer", "human_reviewed", "reviewed_at", "dimensions"):
            form = self.form()
            form.pop(key)
            with self.assertRaises(pov.GateError, msg=key):
                pov.record_qc(self.plan, self.plan["shots"][1], form, self.base)

    def test_qc_stale_media_hash(self):
        form = self.form()
        with Path(form["media"]["file"]).open("ab") as f:
            f.write(b"changed")
        with self.assertRaises(pov.GateError):
            pov.record_qc(self.plan, self.plan["shots"][1], form, self.base)

    def test_qc_task_and_status_must_match(self):
        for key, value in (("task_id", "wrong-task"), ("state", "running")):
            form = self.form()
            form["media"][key] = value
            with self.assertRaises(pov.GateError):
                pov.record_qc(self.plan, self.plan["shots"][1], form, self.base)
        self.plan["shots"][1]["output"]["status"] = "running"
        with self.assertRaises(pov.GateError):
            pov.record_qc(self.plan, self.plan["shots"][1], self.form(), self.base)

    def test_qc_n_a_requires_reason_and_applicability(self):
        form = self.form("S03")
        form["dimensions"]["contact"] = {"result": "n/a", "reason": "本镜无指定接触"}
        self.assertEqual(pov.record_qc(self.plan, self.plan["shots"][2], form, self.base)["outcome"], "passed")
        form["dimensions"]["contact"].pop("reason")
        with self.assertRaises(pov.GateError):
            pov.record_qc(self.plan, self.plan["shots"][2], form, self.base)
        form = self.form()
        form["dimensions"]["pov"] = {"result": "n/a", "reason": "不想看"}
        with self.assertRaises(pov.GateError):
            pov.record_qc(self.plan, self.plan["shots"][1], form, self.base)

    def test_qc_timestamp_outside_real_file(self):
        form = self.form()
        form["dimensions"]["space"]["evidence"][0]["time"] = "00:59.000"
        with self.assertRaises(pov.GateError):
            pov.record_qc(self.plan, self.plan["shots"][1], form, self.base)

    def test_qc_changed_snapshot_is_rejected(self):
        _, report = self.record()
        report["review_form"]["dimensions"]["pov"]["evidence"][0]["observation"] = "tampered"
        with self.assertRaises(pov.GateError):
            pov.verify_qc(self.plan, self.plan["shots"][1], report, self.base)

    def test_repair_only_second_shot_and_preserve_passed(self):
        self.record("S01")
        failed_path, _ = self.record("S02", "pov")
        self.record("S03")
        before = copy.deepcopy(self.plan)
        source_hash = pov.digest(self.plan_path)
        repaired = pov.repair_plan(self.plan, self.plan_path, [str(failed_path)])
        self.assertEqual(repaired["repair_scope"]["affected_shots"], ["S02"])
        self.assertEqual(repaired["shots"][0], before["shots"][0])
        self.assertEqual(repaired["shots"][2], before["shots"][2])
        self.assertEqual(repaired["shots"][1]["revision"], 2)
        self.assertEqual(repaired["shots"][1]["output"]["status"], "planned")
        self.assertIsNone(repaired["shots"][1]["output"]["task_id"])
        self.assertEqual(len(repaired["repair_scope"]["seam_verification"]), 2)
        self.assertIn("禁止用裁切第三人称", repaired["shots"][1]["repair_from"]["actions"][0]["action"])
        self.assertEqual(pov.digest(self.plan_path), source_hash)
        self.assertEqual(self.plan, before)
        text = pov.prompt_text(repaired, self.base)
        self.assertIn("=== S02", text)
        self.assertNotIn("=== S01", text)
        self.assertNotIn("=== S03", text)
        self.assertIn("本次返修", text)
        with self.assertRaises(pov.GateError):
            pov.prompt_text(repaired, self.base, "S01")
        out = self.base / "plan-v2.json"
        pov.exclusive(out, repaired)
        with self.assertRaises(pov.GateError):
            pov.exclusive(out, repaired)

    def test_repair_space_contact_identity_reference_routing(self):
        for dimension, types in (("space", ["E"]), ("contact", ["H", "P"]), ("identity", ["C"])):
            path, _ = self.record("S02", dimension)
            repaired = pov.repair_plan(self.plan, self.plan_path, [str(path)])
            self.assertEqual(repaired["shots"][1]["repair_from"]["actions"][0]["reference_types"], types)

    def test_repair_cannot_reuse_authorization(self):
        path, _ = self.record("S02", "space")
        self.plan["generation_authorization"] = {"old": True}
        self.plan["shots"][1]["authorization"] = {"old": True}
        repaired = pov.repair_plan(self.plan, self.plan_path, [str(path)])
        self.assertNotIn("generation_authorization", repaired)
        self.assertNotIn("authorization", repaired["shots"][1])
        self.assertFalse(repaired["repair_scope"]["authorized"])

    def test_repair_text_requires_new_post_authorization(self):
        form = self.form()
        form["dimensions"]["text"] = {"result": "fail", "evidence": [{"time": 1, "observation": "SYNTHETIC ONLY: text fixture error"}]}
        form["overall"] = "failed"
        report = pov.record_qc(self.plan, self.plan["shots"][1], form, self.base)
        path = self.base / "text-failed.qc.json"
        save(path, report)
        self.plan["project"]["locked_facts"]["post_text_authorized"] = True
        repaired = pov.repair_plan(self.plan, self.plan_path, [str(path)])
        action = repaired["shots"][1]["repair_from"]["actions"][0]
        self.assertTrue(action["requires_new_post_authorization"])
        self.assertIn("未授权时暂停", action["action"])

    def test_repair_no_failure_stops(self):
        path, _ = self.record()
        with self.assertRaises(pov.GateError):
            pov.repair_plan(self.plan, self.plan_path, [str(path)])

    def test_repair_stale_hash_stops(self):
        path, _ = self.record("S02", "space")
        with Path(self.plan["shots"][1]["output"]["file"]).open("ab") as f:
            f.write(b"changed after qc")
        with self.assertRaises(pov.GateError):
            pov.repair_plan(self.plan, self.plan_path, [str(path)])

    def ready(self):
        for shot in self.plan["shots"]:
            self.record(shot["id"])

    def test_assemble_hard_cut_actual_media_and_audio_preserved(self):
        self.ready()
        output = self.base / "technical-joined.mp4"
        result = pov.assemble(self.plan, self.plan_path, output)
        self.assertTrue(output.is_file())
        self.assertEqual(result["edit"], "hard_cut")
        self.assertFalse(result["scale_crop_speed_change"])
        self.assertFalse(result["music_added"])
        self.assertFalse(result["mute_explicit"])
        self.assertTrue(result["metadata"]["audio"])
        self.assertAlmostEqual(result["metadata"]["duration"], 15, delta=0.2)
        self.assertTrue(Path(str(output) + ".assembly.json").is_file())
        sha = pov.digest(output)
        with self.assertRaises(pov.GateError):
            pov.assemble(self.plan, self.plan_path, output)
        self.assertEqual(pov.digest(output), sha)

    def test_assemble_explicit_mute_is_not_no_music_default(self):
        self.ready()
        result = pov.assemble(self.plan, self.plan_path, self.base / "technical-muted.mp4", mute=True)
        self.assertTrue(result["mute_explicit"])
        self.assertEqual(result["metadata"]["audio"], [])

    def test_assemble_requires_real_passed_qc(self):
        with self.assertRaises(pov.GateError):
            pov.assemble(self.plan, self.plan_path, self.base / "blocked.mp4")
        self.ready()
        self.record("S02", "pov")
        with self.assertRaises(pov.GateError):
            pov.assemble(self.plan, self.plan_path, self.base / "blocked.mp4")
        self.assertFalse((self.base / "blocked.mp4").exists())

    def test_assemble_size_and_fps_mismatch_pause(self):
        for name in ("size", "fps"):
            path = self.base / (name + ".mp4")
            shutil.copyfile(self.videos[name], path)
            self.plan["shots"][1]["output"]["file"] = str(path)
            self.ready()
            with self.assertRaises(pov.GateError):
                pov.assemble(self.plan, self.plan_path, self.base / (name + "-blocked.mp4"))

    def test_assemble_no_silent_duration_trim(self):
        self.ready()
        for shot in self.plan["shots"]:
            shot["duration"] = 6
        self.plan["project"]["locked_facts"]["target_duration"] = 18
        with self.assertRaises(pov.GateError):
            pov.assemble(self.plan, self.plan_path, self.base / "duration-blocked.mp4")

    def test_assemble_non_contiguous_selection_stops(self):
        self.ready()
        with self.assertRaises(pov.GateError):
            pov.assemble(self.plan, self.plan_path, self.base / "skip-blocked.mp4", selection="S01,S03")

    def test_assemble_single_shot_and_quoted_local_path(self):
        path = self.base / "space's 蓝色.mp4"
        shutil.copyfile(self.videos["blue"], path)
        self.plan["shots"][0]["output"]["file"] = str(path)
        self.record("S01")
        result = pov.assemble(self.plan, self.plan_path, self.base / "single-technical.mp4", selection="S01")
        self.assertEqual(len(result["shots"]), 1)
        self.assertEqual(result["metadata"]["width"], 854)

    def test_assemble_stops_without_ffmpeg(self):
        from unittest import mock
        self.ready()
        with mock.patch.object(pov.shutil, "which", return_value=None):
            with self.assertRaises(pov.GateError):
                pov.assemble(self.plan, self.plan_path, self.base / "tool-blocked.mp4")

    def test_cli_qc_repair_and_assemble_do_not_generate(self):
        script = ROOT / "workflows" / "pov.py"
        form = self.base / "human-synthetic-form.json"
        save(form, self.form("S02", "space"))
        qc = self.base / "cli-qc.json"
        cmd = [sys.executable, str(script), "qc", str(self.plan_path), "--shot", "S02", "--form", str(form), "--output", str(qc)]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(json.loads(result.stdout)["auto_visual_judgment"])
        repaired = self.base / "cli-plan-v2.json"
        cmd = [sys.executable, str(script), "repair", str(self.plan_path), "--qc", str(qc), "--output", str(repaired)]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["affected_shots"], ["S02"])
        self.assertFalse(json.loads(result.stdout)["generated"])
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 2)
        self.assertIn("NO OVERWRITE", result.stderr)
        self.ready()
        joined = self.base / "cli-technical.mp4"
        cmd = [sys.executable, str(script), "assemble", str(self.plan_path), "--output", str(joined)]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["created"], str(joined))


if __name__ == "__main__":
    unittest.main(verbosity=2)
