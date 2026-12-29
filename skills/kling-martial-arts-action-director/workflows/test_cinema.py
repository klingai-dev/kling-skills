"""Offline contracts and real FFmpeg fixtures. Never sends an API request or reads credentials.
Set CINEMA_TEST_TMP to an explicitly writable scratch directory before running.
"""
import base64
import copy
import contextlib
import io
import json
import os
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
import zlib

import cinema as c

EXAMPLE = Path(__file__).resolve().parent.parent / "examples" / "rain-plan.json"


def plan():
    return c.read_json(EXAMPLE)


def png(filename, rgb):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xffffffff)
    pixels = b"".join(b"\x00" + bytes(rgb) * 320 for _ in range(180))
    Path(filename).write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 320, 180, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(pixels)) + chunk(b"IEND", b""))


def checks(names, duration=3):
    return {k: {"result": "passed", "evidence": [{"time_seconds": min(1, duration), "note": "离线色卡测试人工记录占位，非真实角色视觉验收"}]} for k in names}


class Planning(unittest.TestCase):
    def setUp(self):
        self.p = plan()
        root = os.environ.get("CINEMA_TEST_TMP")
        if not root:
            raise RuntimeError("请明确设置CINEMA_TEST_TMP")
        self.temp = tempfile.TemporaryDirectory(dir=root, prefix="planning-")
        self.base = Path(self.temp.name)
    def tearDown(self):
        self.temp.cleanup()
    def bad(self, p):
        with self.assertRaises(ValueError):
            c.validate(p)
    def test_valid_full_plan(self):
        self.assertEqual(c.validate(self.p)["shots"], 3)
    def test_axis_crossing_blocked(self):
        self.p["shots"][1]["continuity"]["camera_side"] = "B"
        self.bad(self.p)
    def test_action_discontinuity_blocked(self):
        self.p["shots"][1]["continuity"]["start"]["characters"]["Blue"]["action_state"] = "突然停步"
        self.bad(self.p)
    def test_prop_discontinuity_blocked(self):
        self.p["shots"][1]["continuity"]["start"]["characters"]["Blue"]["prop_state"] = {"Bell": "飘带消失"}
        self.bad(self.p)
    def test_location_conflict_blocked(self):
        self.p["shots"][1]["continuity"]["start"]["location"] = "另一条长廊"
        self.bad(self.p)
    def test_layout_conflict_blocked(self):
        self.p["shots"][1]["continuity"]["start"]["layout"] = "窗在右侧"
        self.bad(self.p)
    def test_light_conflict_blocked(self):
        self.p["shots"][1]["continuity"]["start"]["light_direction"] = "右窗光"
        self.bad(self.p)
    def test_body_and_eyeline_are_separate(self):
        del self.p["shots"][0]["continuity"]["start"]["characters"]["Blue"]["gaze"]
        self.bad(self.p)
    def test_screen_direction_conflict_blocked(self):
        self.p["shots"][1]["continuity"]["start"]["characters"]["Blue"]["screen_side"] = "right"
        self.bad(self.p)
    def test_intentional_change_requires_reason(self):
        self.p["shots"][1]["continuity"]["start"]["characters"]["Blue"]["emotion"] = "愤怒"
        self.p["shots"][1]["continuity"]["intentional_changes"] = {"Blue.emotion": ""}
        self.bad(self.p)
    def test_explicit_motivated_axis_passes_structure_only(self):
        for s in self.p["shots"][1:]:
            s["continuity"]["camera_side"] = "B"
        self.p["shots"][1]["continuity"].update(axis_strategy="motivated_crossing", axis_evidence="画内绕柱移动重建，制作后接点仍须人工验收")
        self.assertEqual(c.validate(self.p)["status"], "valid")
    def test_multi_reference_order_blocked(self):
        self.p["shots"][0]["generation"]["references"].reverse()
        self.bad(self.p)
    def test_multi_reference_responsibility_blocked(self):
        self.p["shots"][0]["generation"]["references"][0]["role"] = "只管陌生人的鞋子"
        self.bad(self.p)
    def test_board_first_frame_blocked(self):
        self.p["assets"][-1]["kind"] = "review_board"
        self.bad(self.p)
    def test_first_frame_and_multiref_mixture_blocked(self):
        self.p["shots"][1]["generation"]["references"].append({"asset_id": "Blue", "id": "lin", "role": "林", "type": "refer_image"})
        self.bad(self.p)
    def test_animate_aspect_ratio_blocked(self):
        self.p["shots"][1]["generation"]["aspect_ratio"] = "16:9"
        self.bad(self.p)
    def test_old_model_blocked(self):
        self.p["shots"][0]["generation"]["model"] = "legacy"
        self.bad(self.p)
    def test_float_duration_blocked(self):
        self.p["shots"][0]["duration"] = 5.0
        self.bad(self.p)
    def test_unconfirmed_cast_blocked(self):
        self.p["assets"][0]["status"] = "planned"
        self.bad(self.p)
    def test_dialogue_rewrite_blocked(self):
        self.p["shots"][0]["dialogue"] = ["你终于肯来了。"]
        self.bad(self.p)
    def test_future_dependency_blocked(self):
        self.p["shots"][0]["requires_accepted_shots"] = ["S03"]
        self.bad(self.p)
    def test_prepare_zero_network_and_generation(self):
        with patch("urllib.request.urlopen", side_effect=AssertionError("network forbidden")) as net:
            result = c.prepare(self.p, c.runtime_for(self.p, None), self.base, self.base / "orders")
        self.assertEqual(result["generation_tasks"], 0)
        net.assert_not_called()
        order = c.read_json(self.base / "orders" / "S01.workorder.json")
        self.assertFalse(order["ready_for_generation"])
        self.assertEqual(order["prompt"], self.p["shots"][0]["prompt"])
    def test_representative_prepares_only_one(self):
        result = c.prepare(self.p, c.runtime_for(self.p, None), self.base, self.base / "orders", ["S01"])
        self.assertEqual(result["shots"], ["S01"])
    def test_prepare_no_overwrite(self):
        out = self.base / "orders"
        c.prepare(self.p, c.runtime_for(self.p, None), self.base, out)
        with self.assertRaises(ValueError):
            c.prepare(self.p, c.runtime_for(self.p, None), self.base, out)
    def test_raw_plan_change_invalidates_runtime(self):
        path = self.base / "runtime.json"
        c.save_new(path, c.runtime_for(self.p, None))
        self.p["facts"]["story"] += "改变"
        with self.assertRaises(ValueError):
            c.runtime_for(self.p, path)
    def test_cli_validate_and_prepare(self):
        path = self.base / "plan.json"
        c.save_new(path, self.p)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(c.main(["validate", "--plan", str(path)]), 0)
            self.assertEqual(c.main(["prepare", "--plan", str(path), "--out", str(self.base / "cli"), "--shot", "S01"]), 0)
    def test_missing_nine_dimension_blocked(self):
        del self.p["shots"][0]["nine"]["physics"]
        self.bad(self.p)


class MediaFlow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = os.environ.get("CINEMA_TEST_TMP")
        if not root:
            raise RuntimeError("请明确设置CINEMA_TEST_TMP")
        cls.temp = tempfile.TemporaryDirectory(dir=root, prefix="media-fixtures-")
        cls.base = Path(cls.temp.name)
        c.ffmpeg_exe()  # Missing dependency is a failure, never a silent skip/pass.
        cls.videos = []
        for i, color in enumerate(("red", "blue", "green")):
            path = cls.base / ("source%d.mp4" % i)
            c.ffmpeg(["-f", "lavfi", "-i", "color=c=%s:s=320x180:r=24:d=3" % color,
                      "-f", "lavfi", "-i", "sine=frequency=%d:sample_rate=48000:duration=3" % (300 + i * 100),
                      "-t", "3", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-n", str(path)])
            cls.videos.append(path)
        png(cls.base / "ref.png", (50, 80, 120))
    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()
    def setUp(self):
        self.work = tempfile.TemporaryDirectory(dir=self.base, prefix="case-")
        self.dir = Path(self.work.name)
        self.p = plan()
        self.p["purpose"] = "offline_test"
        for a in self.p["assets"]:
            a["status"] = "ready"
            a["source"] = {"kind": "local", "path": str(self.base / "ref.png")}
        for s in self.p["shots"]:
            s["duration"] = 3
            s["nine"]["beats"] = [dict(s["nine"]["beats"][0],start=0,end=3)]
            s["generation"] = {"action": "text-video", "model": c.MODEL, "resolution": "480p", "prompt_mode": "director", "aspect_ratio": "16:9", "references": []}
        c.validate(self.p)
        self.rt = c.runtime_for(self.p, None)
    def tearDown(self):
        self.work.cleanup()
    def fixture(self, sid="S01", media=None, generation=None):
        current = c.effective_plan(self.p, self.rt)
        s = c.selected(current, sid)
        spec = c.spec_for(current, s, self.base, True)
        media = media or self.videos[[s["id"] for s in current["shots"]].index(sid)]
        body = {"prompt": spec["prompt"], "settings": spec["settings"], "options": {"external_task_id": "fixture-ext-" + sid}}
        if spec["materials"]:
            body.pop("prompt")
            body["contents"] = [{"type": "prompt", "text": spec["prompt"]}] + [{"type": m["type"], "id": m["id"], "url": base64.b64encode(Path(m["source"]).read_bytes()).decode()} for m in spec["materials"]]
        measured = c.probe(media)
        state = {"skill_name":"kling-martial-arts-action-director", "skill_version":c.PACKAGE_VERSION, "status": "succeeded", "action": spec["action"], "route": spec["route"], "model": spec["model"], "settings": spec["settings"],
                 "prompt_sha256": spec["prompt_sha256"], "payload_sha256": c.digest(body), "credential_sha256": "a" * 64,
                 "region": "cn", "task_id": "fixture-task-" + sid, "external_task_id": "fixture-ext-" + sid,
                 "output_id": "fixture-output-" + sid, "materials": [{k: v for k, v in m.items() if k != "asset_id"} for m in spec["materials"]],
                 "file": str(media), "file_sha256": measured["file_sha256"], "media_check": "passed", "measured": measured,
                 "original_response": {"code": 0, "data": {"id": "fixture-task-" + sid, "external_id": "fixture-ext-" + sid, "status": "succeeded", "product_type": "video", "outputs": [{"type": "video", "id": "fixture-output-" + sid, "url": "https://example.invalid/offline-fixture.mp4"}]}}}
        statefile = self.dir / (sid + "-r%d.state.json" % s["revision"])
        c.save_new(statefile, state)
        evidence = {"kind": "manual_account_record", "reviewer": "离线测试员（合成证据）", "reviewed_at": c.now(),
                    "evidence": ["仅本地色卡与合成原单；不是线上任务/真实付费/真实账号认证"], "state_sha256": c.file_hash(statefile),
                    "credential_sha256": state["credential_sha256"], "region": "cn", "task_id": state["task_id"], "external_task_id": state["external_task_id"],
                    "actual_body": body, "media_sha256": state["file_sha256"], "output_id": state["output_id"], "output_url": "https://example.invalid/offline-fixture.mp4"}
        return statefile, media, evidence, state
    def change_state(self, sf, state, evidence):
        sf.write_text(json.dumps(state), encoding="utf-8")
        evidence["state_sha256"] = c.file_hash(sf)
    def attach(self, sid):
        sf, media, ev, state = self.fixture(sid)
        c.attach_state(self.p, self.rt, sid, self.base, sf, media, ev)
    def review(self, sid, edge=True):
        current = c.effective_plan(self.p, self.rt)
        s = c.selected(current, sid)
        a = self.rt["shots"][sid]["attachment"]
        review = {"reviewer": "离线测试员（合成记录）", "reviewed_at": c.now(), "method": "human_view_and_listen", "revision": s["revision"],
                  "media_sha256": a["media_sha256"], "spec_sha256": a["spec_sha256"], "checks": checks(c.QC_DIMENSIONS)}
        index = [x["id"] for x in current["shots"]].index(sid)
        if edge and index:
            prev = current["shots"][index - 1]
            pa = self.rt["shots"][prev["id"]]["attachment"]
            review["junction_before"] = {"from_shot": prev["id"], "to_shot": sid, "from_revision": prev["revision"], "to_revision": s["revision"],
                                          "from_media_sha256": pa["media_sha256"], "to_media_sha256": a["media_sha256"],
                                          "out_time_seconds": 2.9, "in_time_seconds": 0.1, "checks": checks(c.EDGE, 6)}
        return review
    def complete(self):
        for s in self.p["shots"]:
            self.attach(s["id"])
        for s in self.p["shots"]:
            c.record_qc(self.p, self.rt, s["id"], self.base, self.review(s["id"]))
    def test_real_full_decode(self):
        m = c.probe(self.videos[0])
        self.assertTrue(m["decoded"] and m["has_audio"])
        self.assertAlmostEqual(m["duration"], 3, delta=0.1)
    def test_valid_bridge_manual_body(self):
        sf, media, ev, _ = self.fixture()
        result = c.attach_state(self.p, self.rt, "S01", self.base, sf, media, ev)
        self.assertEqual(result["bridge_mode"], "manual_body_evidence")
        self.assertIsNone(self.rt["shots"]["S01"]["qc"])
    def test_captured_body_bridge(self):
        sf, media, ev, state = self.fixture()
        state["request_body"] = ev["actual_body"]
        self.change_state(sf, state, ev)
        ev.pop("actual_body")
        result = c.attach_state(self.p, self.rt, "S01", self.base, sf, media, ev)
        self.assertEqual(result["bridge_mode"], "captured_body")
    def test_unknown_bridge_blocked(self):
        sf, media, ev, state = self.fixture()
        state["status"] = "submission_unknown"
        self.change_state(sf, state, ev)
        with self.assertRaises(ValueError): c.attach_state(self.p, self.rt, "S01", self.base, sf, media, ev)
    def test_rejected_bridge_blocked(self):
        sf, media, ev, state = self.fixture()
        state["status"] = "rejected"
        self.change_state(sf, state, ev)
        with self.assertRaises(ValueError): c.attach_state(self.p, self.rt, "S01", self.base, sf, media, ev)
    def test_wrong_prompt_hash_bridge_blocked(self):
        sf, media, ev, state = self.fixture()
        state["prompt_sha256"] = "b" * 64
        self.change_state(sf, state, ev)
        with self.assertRaises(ValueError): c.attach_state(self.p, self.rt, "S01", self.base, sf, media, ev)
    def test_wrong_actual_body_prompt_blocked(self):
        sf, media, ev, state = self.fixture()
        ev["actual_body"]["prompt"] = "不同镜头"
        with self.assertRaises(ValueError): c.attach_state(self.p, self.rt, "S01", self.base, sf, media, ev)
    def test_missing_actual_body_blocked(self):
        sf, media, ev, state = self.fixture()
        ev.pop("actual_body")
        with self.assertRaises(ValueError): c.attach_state(self.p, self.rt, "S01", self.base, sf, media, ev)
    def test_wrong_media_bridge_blocked(self):
        sf, media, ev, state = self.fixture()
        with self.assertRaises(ValueError): c.attach_state(self.p, self.rt, "S01", self.base, sf, self.videos[1], ev)
    def test_wrong_task_receipt_blocked(self):
        sf, media, ev, state = self.fixture()
        state["original_response"]["data"]["id"] = "other-task"
        self.change_state(sf, state, ev)
        with self.assertRaises(ValueError): c.attach_state(self.p, self.rt, "S01", self.base, sf, media, ev)
    def test_wrong_account_evidence_blocked(self):
        sf, media, ev, state = self.fixture()
        ev["credential_sha256"] = "b" * 64
        with self.assertRaises(ValueError): c.attach_state(self.p, self.rt, "S01", self.base, sf, media, ev)
    def test_wrong_route_blocked(self):
        sf, media, ev, state = self.fixture()
        state["route"] = "/old"
        self.change_state(sf, state, ev)
        with self.assertRaises(ValueError): c.attach_state(self.p, self.rt, "S01", self.base, sf, media, ev)
    def test_multiref_material_byte_bridge(self):
        self.p["shots"][0]["generation"] = plan()["shots"][0]["generation"]
        self.rt = c.runtime_for(self.p, None)
        sf, media, ev, state = self.fixture()
        result = c.attach_state(self.p, self.rt, "S01", self.base, sf, media, ev)
        self.assertEqual(result["status"], "attached")
    def test_wrong_material_fingerprint_blocked(self):
        self.p["shots"][0]["generation"] = plan()["shots"][0]["generation"]
        self.rt = c.runtime_for(self.p, None)
        sf, media, ev, state = self.fixture()
        state["materials"][0]["sha256"] = "b" * 64
        self.change_state(sf, state, ev)
        with self.assertRaises(ValueError): c.attach_state(self.p, self.rt, "S01", self.base, sf, media, ev)
    def test_manual_qc_requires_all_dimensions(self):
        self.attach("S01")
        review = self.review("S01")
        del review["checks"]["physics"]
        with self.assertRaises(ValueError): c.record_qc(self.p, self.rt, "S01", self.base, review)
    def test_qc_time_evidence_blocked(self):
        self.attach("S01")
        review = self.review("S01")
        review["checks"]["physics"]["evidence"][0]["time_seconds"] = 100
        with self.assertRaises(ValueError): c.record_qc(self.p, self.rt, "S01", self.base, review)
    def test_qc_old_media_hash_blocked(self):
        self.attach("S01")
        review = self.review("S01")
        review["media_sha256"] = "b" * 64
        with self.assertRaises(ValueError): c.record_qc(self.p, self.rt, "S01", self.base, review)
    def test_failed_dimension_records_failed(self):
        self.attach("S01")
        review = self.review("S01")
        review["checks"]["sound"]["result"] = "failed"
        result = c.record_qc(self.p, self.rt, "S01", self.base, review)
        self.assertEqual(result["result"], "failed")
        with self.assertRaises(ValueError): c.require_qc(self.p, self.rt, "S01", self.base)
    def test_state_drift_invalidates_qc(self):
        self.attach("S01")
        c.record_qc(self.p, self.rt, "S01", self.base, self.review("S01"))
        Path(self.rt["shots"]["S01"]["attachment"]["state"]).write_text("{}")
        with self.assertRaises(ValueError): c.require_qc(self.p, self.rt, "S01", self.base)
    def test_revision_preserves_other_media_and_invalidates_downstream(self):
        self.complete()
        saved = copy.deepcopy(self.rt["shots"]["S03"])
        result = c.revise(self.p, self.rt, "S02", {"prompt": self.p["shots"][1]["prompt"] + "\n放杯时右手稳定。"}, "仅S02杯手接触失败")
        self.assertEqual(result["revision"], 2)
        self.assertIsNone(self.rt["shots"]["S02"]["attachment"])
        self.assertEqual(self.rt["shots"]["S03"]["attachment"], saved["attachment"])
        self.assertEqual(self.rt["shots"]["S03"]["qc"], saved["qc"])
        self.assertEqual(self.rt["edges"]["S02->S03"]["result"], "invalidated")
        with self.assertRaises(ValueError): c.assemble(self.p, self.rt, self.base, self.dir / "blocked", width=320, height=180)
    def test_old_qc_after_revision_blocked(self):
        self.attach("S01")
        old = self.review("S01")
        c.revise(self.p, self.rt, "S01", {"prompt": self.p["shots"][0]["prompt"] + "\n保持桌沿稳定。"}, "测试")
        self.attach("S01")
        with self.assertRaises(ValueError): c.record_qc(self.p, self.rt, "S01", self.base, old)
    def test_real_mute_assembly_cover_srt(self):
        self.complete()
        srt = self.dir / "words.srt"
        srt.write_text("1\n00:00:00,000 --> 00:00:01,000\n离线测试字幕\n")
        with patch("urllib.request.urlopen", side_effect=AssertionError("network forbidden")) as net:
            result = c.assemble(self.p, self.rt, self.base, self.dir / "delivery", subtitles=str(srt), cover=True, width=320, height=180)
        net.assert_not_called()
        self.assertFalse(result["measured"]["has_audio"])
        self.assertAlmostEqual(result["measured"]["duration"], 9, delta=0.2)
        self.assertTrue((self.dir / "delivery" / "cover.jpg").is_file())
        self.assertTrue((self.dir / "delivery" / "subtitles.srt").is_file())
    def test_real_keep_audio_assembly(self):
        self.complete()
        result = c.assemble(self.p, self.rt, self.base, self.dir / "keep", audio_policy="keep", width=320, height=180)
        self.assertTrue(result["measured"]["has_audio"])
    def test_assembly_existing_target_not_overwritten(self):
        self.complete()
        out = self.dir / "existing"
        out.mkdir()
        marker = out / "marker"
        marker.write_text("original")
        with self.assertRaises(ValueError): c.assemble(self.p, self.rt, self.base, out, width=320, height=180)
        self.assertEqual(marker.read_text(), "original")
    def test_missing_junction_blocks_assembly(self):
        self.complete()
        self.rt["edges"].pop("S01->S02")
        with self.assertRaises(ValueError): c.assemble(self.p, self.rt, self.base, self.dir / "none", width=320, height=180)
        self.assertFalse((self.dir / "none").exists())
    def test_missing_ffmpeg_blocks_without_output(self):
        self.complete()
        with patch.object(c, "ffmpeg_exe", side_effect=ValueError("missing tool")):
            with self.assertRaises(ValueError): c.assemble(self.p, self.rt, self.base, self.dir / "none", width=320, height=180)
        self.assertFalse((self.dir / "none").exists())
    def test_reattach_invalidates_existing_qc_and_junctions(self):
        self.complete()
        a = self.rt["shots"]["S02"]["attachment"]
        c.attach_state(self.p, self.rt, "S02", self.base, a["state"], a["media"], a["bridge_evidence"])
        self.assertIsNone(self.rt["shots"]["S02"]["qc"])
        self.assertEqual(self.rt["edges"]["S02->S03"]["result"], "invalidated")
    def test_cli_bridge_with_cwd_relative_paths(self):
        import shutil
        project = self.dir / "project"
        project.mkdir()
        media = project / "clip.mp4"
        shutil.copyfile(self.videos[0], media)
        sf, media, ev, state = self.fixture(media=media)
        c.save_new(project / "plan.json", self.p)
        c.save_new(self.dir / "evidence.json", ev)
        previous = Path.cwd()
        try:
            os.chdir(self.dir)
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                result = c.main(["attach-state", "--plan", "project/plan.json", "--runtime", "project/runtime.json", "--shot", "S01", "--state", sf.name, "--media", "project/clip.mp4", "--evidence", "evidence.json"])
            self.assertEqual(result, 0)
            self.assertEqual(c.read_json(project / "runtime.json")["shots"]["S01"]["attachment"]["media"], str(media))
        finally:
            os.chdir(previous)
    def test_copied_success_with_failed_raw_receipt_blocked(self):
        sf, media, ev, state = self.fixture()
        state["original_response"]["data"]["status"] = "failed"
        self.change_state(sf, state, ev)
        with self.assertRaises(ValueError): c.attach_state(self.p, self.rt, "S01", self.base, sf, media, ev)
    def test_missing_source_identity_qc_blocked(self):
        self.attach("S01")
        review = self.review("S01")
        del review["checks"]["source_identity"]
        with self.assertRaises(ValueError): c.record_qc(self.p, self.rt, "S01", self.base, review)
    def test_post_qc_media_content_change_blocked(self):
        import shutil
        media = self.dir / "copied.mp4"
        shutil.copyfile(self.videos[0], media)
        sf, media, ev, state = self.fixture(media=media)
        c.attach_state(self.p, self.rt, "S01", self.base, sf, media, ev)
        c.record_qc(self.p, self.rt, "S01", self.base, self.review("S01"))
        media.write_bytes(b"corrupted after human review")
        with self.assertRaises(ValueError): c.require_qc(self.p, self.rt, "S01", self.base)
    def test_body_reference_bytes_not_only_state_hash_blocked(self):
        self.p["shots"][0]["generation"] = plan()["shots"][0]["generation"]
        self.rt = c.runtime_for(self.p, None)
        sf, media, ev, state = self.fixture()
        ev["actual_body"]["contents"][1]["url"] = base64.b64encode(b"wrong bytes").decode()
        state["payload_sha256"] = c.digest(ev["actual_body"])
        self.change_state(sf, state, ev)
        with self.assertRaises(ValueError): c.attach_state(self.p, self.rt, "S01", self.base, sf, media, ev)
    def test_real_mixed_aspect_ratio_padded_not_cropped(self):
        portrait = self.dir / "portrait.mp4"
        c.ffmpeg(["-f", "lavfi", "-i", "color=c=yellow:s=180x320:r=24:d=3", "-t", "3", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-an", "-n", str(portrait)])
        self.p["shots"][0]["generation"]["aspect_ratio"] = "9:16"
        self.rt = c.runtime_for(self.p, None)
        sf, media, ev, state = self.fixture(media=portrait)
        c.attach_state(self.p, self.rt, "S01", self.base, sf, media, ev)
        for sid in ("S02", "S03"): self.attach(sid)
        for sid in ("S01", "S02", "S03"): c.record_qc(self.p, self.rt, sid, self.base, self.review(sid))
        result = c.assemble(self.p, self.rt, self.base, self.dir / "mixed", audio_policy="keep", width=320, height=180)
        self.assertTrue(result["measured"]["has_audio"])
        manifest = c.read_json(self.dir / "mixed" / "manifest.json")
        self.assertIn("无自动裁切", manifest["normalization"])
    def test_revision_then_target_only_reattach_and_reqc(self):
        self.complete()
        untouched = self.rt["shots"]["S03"]["attachment"]["media_sha256"]
        c.revise(self.p, self.rt, "S02", {"prompt": self.p["shots"][1]["prompt"] + "\n杯底稳固接触桌面。"}, "指定返修")
        self.attach("S02")
        c.record_qc(self.p, self.rt, "S02", self.base, self.review("S02"))
        c.record_qc(self.p, self.rt, "S03", self.base, self.review("S03"))
        result = c.assemble(self.p, self.rt, self.base, self.dir / "revised", width=320, height=180)
        self.assertEqual(self.rt["shots"]["S03"]["attachment"]["media_sha256"], untouched)
        self.assertEqual(result["status"], "assembled")


if __name__ == "__main__":
    unittest.main(verbosity=2)
