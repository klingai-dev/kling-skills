"""Offline regression: all paid HTTP/account checks are fail-closed mocks. No user media."""
import base64
import io
import json
import os
import struct
import sys
import tempfile
import time
import unittest
import zlib
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import account
import api_errors
import contract
import download
import jobs
import ledger
import media
import preflight
import pricing
import review
import studio
import tts


def png(width=300, height=300):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress((b"\0" + b"\x80\x80\x80" * width) * height)) + chunk(b"IEND", b""))


class Runtime(unittest.TestCase):
    def setUp(self):
        cache = Path(os.environ.get("POV_TEST_CACHE", ROOT / "tests/runtime/.tmp"))
        cache.mkdir(parents=True, exist_ok=True)
        self.tmp = tempfile.TemporaryDirectory(dir=cache)
        self.root = Path(self.tmp.name)
        self.prompt = self.root / "prompt.txt"
        self.prompt.write_text("Strict first person POV, reach toward a door.")
        self.state = self.root / "state.json"
        self.environment = patch.dict(os.environ, {"KLING_REGION": "cn", "KLING_API_KEY": "", "KLING_API_BASE": "",
                                                  "KLING_STORAGE_ROOT": str(self.root / "config"), "DO_NOT_TRACK": ""})
        self.environment.start()
        self.guard = patch("urllib.request.build_opener", side_effect=AssertionError("NETWORK FORBIDDEN"))
        self.guard.start()
        self.dns_guard = patch("socket.getaddrinfo", side_effect=AssertionError("DNS FORBIDDEN"))
        self.dns_guard.start()
        self.account_guard = patch.object(account, "credential_status", side_effect=AssertionError("ACCOUNT PROBE FORBIDDEN"))
        self.account_guard.start()

    def tearDown(self):
        self.account_guard.stop()
        self.dns_guard.stop()
        self.guard.stop()
        self.environment.stop()
        self.tmp.cleanup()

    def args(self, action="text-video", **kw):
        d = dict(action=action, prompt_file=str(self.prompt), state=str(self.state), region="cn", duration=5,
                 resolution="1080p", aspect_ratio="1:1" if action == "image" else "16:9", prompt_mode="director",
                 precision_whitelist_file=None, reference=[], reference_id=[], reference_role=[], first=None, last=None,
                 quote_file=None, dry_run=True, submit_approved=None)
        d.update(kw)
        return SimpleNamespace(**d)

    def refargs(self, count=1, **kw):
        ids = [f"r{i}" for i in range(count)]
        self.prompt.write_text("\n".join(f"@{i} role{i}: use for its independent POV responsibility." for i in ids))
        return self.args("reference-video", reference=[f"https://example.com/{i}.png" for i in ids],
                         reference_id=ids, reference_role=[f"role{i}" for i in ids], **kw)

    def real_preview(self, args=None):
        os.environ["KLING_API_KEY"] = "offline-fake-key-not-real"
        args = args or self.args(dry_run=False)
        args.dry_run = False
        return args, studio.submit(args)

    def saved(self):
        return json.loads(self.state.read_text())

    def test_01_text_route_defaults_no_legacy(self):
        p = studio.submit(self.args())
        self.assertEqual(p["route"], "/text-to-video/kling-4.5-preview")
        self.assertEqual(p["model"], "kling-4.5-preview")
        self.assertEqual(p["settings"], dict(duration=5, resolution="1080p", aspect_ratio="16:9", prompt_mode="director"))
        self.assertFalse({"model_name", "mode", "sound", "audio", "image"} & set(studio.build(self.args())))
        self.assertFalse({"model_name", "mode", "sound", "audio"} & set(p["settings"]))

    def test_02_duration_3_valid(self): self.assertEqual(studio.build(self.args(duration=3))["settings"]["duration"], 3)
    def test_03_duration_45_valid(self): self.assertEqual(studio.build(self.args(duration=45))["settings"]["duration"], 45)
    def test_04_duration_2_rejected(self):
        with self.assertRaises(ValueError): studio.build(self.args(duration=2))
    def test_05_duration_46_rejected(self):
        with self.assertRaises(ValueError): studio.build(self.args(duration=46))
    def test_06_duration_float_rejected(self):
        with self.assertRaises(ValueError): studio.build(self.args(duration=3.5))
    def test_07_duration_bool_rejected(self):
        with self.assertRaises(ValueError): studio.build(self.args(duration=True))
    def test_08_resolution_480_adaptive(self):
        p = studio.submit(self.args(resolution="480p", aspect_ratio="adaptive"))
        self.assertEqual(p["settings"]["resolution"], "480p")
        self.assertEqual(p["settings"]["aspect_ratio"], "adaptive")
    def test_09_bad_resolution_rejected(self):
        with self.assertRaises(ValueError): studio.build(self.args(resolution="720p"))
    def test_10_ascii_limit_52000(self): preflight.prompt("a" * 52000, True)
    def test_11_ascii_excess_rejected(self):
        with self.assertRaises(ValueError): preflight.prompt("a" * 52001, True)
    def test_12_nonenglish_22000(self): preflight.prompt("中" * 22000, True)
    def test_13_nonenglish_excess_rejected(self):
        with self.assertRaises(ValueError): preflight.prompt("中" * 22001, True)
    def test_14_mixed_budget(self):
        preflight.prompt("a" * 26000 + "中" * 11000, True)
        with self.assertRaises(ValueError): preflight.prompt("a" * 26000 + "中" * 11001, True)
    def test_15_image_distinct_limit_route(self):
        self.prompt.write_text("a" * 50001)
        with self.assertRaises(ValueError): studio.build(self.args("image"))
        preflight.prompt("a" * 50001, True)  # Video 4.5 has a distinct 52000 budget.
        self.prompt.write_text("a" * 50000)
        p = studio.submit(self.args("image"))
        self.assertEqual(p["route"], "/image-generation/kling-4.0")
        self.assertEqual(p["settings"], dict(result_type="single", n=1, resolution="2k", aspect_ratio="1:1"))
    def test_16_animate_first_required(self):
        with self.assertRaises(ValueError): studio.build(self.args("animate"))
    def test_17_only_last_rejected(self):
        with self.assertRaises(ValueError): studio.build(self.args("animate", last="https://example.com/l.png"))
    def test_18_first_last_order_no_ratio(self):
        b = studio.build(self.args("animate", first="https://example.com/f.png", last="https://example.com/l.png"))
        self.assertEqual([c["type"] for c in b["contents"]], ["prompt", "first_frame", "last_frame"])
        self.assertNotIn("aspect_ratio", b["settings"])
    def test_19_first_plus_reference_rejected(self):
        with self.assertRaises(ValueError): studio.build(self.args("animate", first="https://example.com/f.png", reference=["https://example.com/r.png"]))
    def test_20_reference_plus_frame_rejected(self):
        a = self.refargs(); a.first = "https://example.com/f.png"
        with self.assertRaises(ValueError): studio.build(a)
    def test_21_one_reference_valid(self):
        b = studio.build(self.refargs())
        self.assertEqual(b["contents"][1]["id"], "r0")
        self.assertEqual(b["settings"]["aspect_ratio"], "16:9")
    def test_22_nine_reference_valid(self): self.assertEqual(len(studio.build(self.refargs(9))["contents"]), 10)
    def test_23_ten_reference_rejected(self):
        with self.assertRaises(ValueError): studio.build(self.refargs(10))
    def test_24_empty_reference_rejected(self):
        with self.assertRaises(ValueError): studio.build(self.args("reference-video"))
    def test_25_missing_id_rejected(self):
        a = self.refargs(); a.reference_id = []
        with self.assertRaises(ValueError): studio.build(a)
    def test_26_duplicate_id_rejected(self):
        a = self.refargs(2); a.reference_id = ["r0", "r0"]
        with self.assertRaises(ValueError): studio.build(a)
    def test_27_unknown_reference_rejected(self):
        a = self.refargs(); self.prompt.write_text(self.prompt.read_text() + " @unknown")
        with self.assertRaises(ValueError): studio.build(a)
    def test_28_reference_order_rejected(self):
        a = self.refargs(2); self.prompt.write_text("@r1 roler1\n@r0 roler0")
        with self.assertRaises(ValueError): studio.build(a)
    def test_29_role_missing_rejected(self):
        a = self.refargs(); a.reference_role = []
        with self.assertRaises(ValueError): studio.build(a)
    def test_30_prompt_role_missing_rejected(self):
        a = self.refargs(); self.prompt.write_text("@r0 only vague content")
        with self.assertRaises(ValueError): studio.build(a)
    def test_31_local_png_and_base64_complete_decode(self):
        file = self.root / "f.png"; file.write_bytes(png())
        _, m = contract.image_value(str(file))
        self.assertTrue(m["measured"]["decoded"])
        value, b = contract.image_value("base64:" + base64.b64encode(png()).decode())
        self.assertEqual(m["sha256"], b["sha256"])
        import subprocess
        jpg = subprocess.run([media.exe(), "-hide_banner", "-nostdin", "-f", "lavfi", "-i", "color=c=gray:s=300x300",
                              "-frames:v", "1", "-c:v", "mjpeg", "-f", "image2pipe", "pipe:1"], capture_output=True, timeout=60)
        self.assertEqual(jpg.returncode, 0)
        self.assertTrue(preflight.image_bytes(jpg.stdout)["decoded"])
    def test_32_small_png_rejected(self):
        with self.assertRaises(ValueError): contract.image_value("base64:" + base64.b64encode(png(299, 300)).decode())
    def test_33_truncated_png_rejected(self):
        with self.assertRaises(ValueError): contract.image_value("base64:" + base64.b64encode(png()[:50]).decode())
    def test_34_ratio_rejected(self):
        with self.assertRaises(ValueError): contract.image_value("base64:" + base64.b64encode(png(300, 800)).decode())
    def test_35_private_url_rejected(self):
        for u in ("https://localhost/a.png", "http://example.com/a.png", "https://127.0.0.1/a.png", "https://u:p@example.com/a.png"):
            with self.assertRaises(ValueError): contract.image_value(u)
    def test_36_remix_and_old_model_rejected(self):
        with self.assertRaises(ValueError): studio.build(self.args("remix"))
        with self.assertRaises(ValueError): studio.build(self.args(), route="/v1/videos/text2video")
    def test_37_dry_run_no_snapshot_no_network_no_review(self):
        with patch.object(account, "snapshot", side_effect=AssertionError("SNAPSHOT FORBIDDEN")), patch.object(studio, "api", side_effect=AssertionError("POST FORBIDDEN")):
            p = studio.submit(self.args())
        self.assertEqual(p["network_requests"], 0)
        self.assertEqual(p["generation_tasks"], 0)
        self.assertFalse(self.state.exists()); self.assertFalse(review.preview_path(self.state).exists())
    def test_38_unbound_preview_zero_requests(self):
        p = studio.submit(self.args(dry_run=False))
        self.assertTrue(p["needs_bind"]); self.assertIsNone(p["price"]["amount"])
        self.assertEqual(p["price"]["amount_status"], "unknown")
    def test_39_unbound_to_bound_requires_new_preview(self):
        a = self.args(dry_run=False); p = studio.submit(a)
        os.environ["KLING_API_KEY"] = "offline-fake-key"
        a.submit_approved = p["review_id"]
        with self.assertRaises(ValueError): studio.submit(a)
    def test_40_parameter_change_invalidates(self):
        a, p = self.real_preview(); a.submit_approved = p["review_id"]; a.duration = 6
        with self.assertRaises(ValueError): studio.submit(a)
    def test_41_prompt_change_invalidates(self):
        a, p = self.real_preview(); a.submit_approved = p["review_id"]; self.prompt.write_text("Different POV")
        with self.assertRaises(ValueError): studio.submit(a)
    def test_42_material_change_invalidates(self):
        f = self.root / "f.png"; f.write_bytes(png())
        a, p = self.real_preview(self.args("animate", first=str(f))); a.submit_approved = p["review_id"]
        f.write_bytes(png(301, 300))
        with self.assertRaises(ValueError): studio.submit(a)
    def test_43_account_change_invalidates(self):
        a, p = self.real_preview(); a.submit_approved = p["review_id"]; os.environ["KLING_API_KEY"] = "another-fake-key"
        with self.assertRaises(ValueError): studio.submit(a)
    def test_44_region_change_invalidates(self):
        a, p = self.real_preview(); a.submit_approved = p["review_id"]; os.environ["KLING_REGION"] = "sg"; a.region = "sg"
        with self.assertRaises(ValueError): studio.submit(a)
    def test_45_expiry_invalidates(self):
        a, p = self.real_preview(); a.submit_approved = p["review_id"]
        file = review.preview_path(self.state); s = json.loads(file.read_text()); s["created"] -= review.TTL + 1; jobs.save(file, s)
        with self.assertRaises(ValueError): studio.submit(a)
    def test_46_submit_once_duplicate_blocked(self):
        a, p = self.real_preview(); a.submit_approved = p["review_id"]
        mock = Mock(return_value={"id": "t1", "status": "submitted"})
        with patch.object(studio, "api", mock):
            studio.submit(a)
            with self.assertRaises(FileExistsError): studio.submit(a)
        self.assertEqual(mock.call_count, 1)
        actual = mock.call_args.args[3]
        self.assertEqual(preflight.digest(actual), self.saved()["payload_sha256"])
        self.assertEqual(p["payload_sha256"], self.saved()["payload_sha256"])
        self.assertEqual(self.saved()["external_task_id"], p["external_task_id"])
    def test_47_unknown_preserved_no_repost_recover_original(self):
        a, p = self.real_preview(); a.submit_approved = p["review_id"]
        with patch.object(studio, "api", side_effect=TimeoutError("offline simulation")) as post:
            with self.assertRaises(ValueError): studio.submit(a)
            with self.assertRaises(FileExistsError): studio.submit(a)
        self.assertEqual(post.call_count, 1); s = self.saved(); self.assertEqual(s["status"], "submission_unknown")
        get = Mock(return_value=[{"id": "recovered1", "external_id": s["external_task_id"], "status": "processing"}])
        jobs.recover(get, self.state, os.environ["KLING_API_KEY"], None)
        self.assertIn("external_task_ids=", get.call_args.args[1]); self.assertEqual(self.saved()["task_id"], "recovered1")
    def test_48_rejection_preserved_no_fallback(self):
        a, p = self.real_preview(); a.submit_approved = p["review_id"]
        e = api_errors.ApiRejected("denied"); e.code = "1103"; e.original_response = {"code": 1103, "data": None}
        with patch.object(studio, "api", side_effect=e) as post:
            with self.assertRaises(api_errors.ApiRejected): studio.submit(a)
        self.assertEqual(post.call_count, 1); self.assertEqual(self.saved()["status"], "rejected")
        self.assertEqual(self.saved()["original_response"], e.original_response)
    def collect_state(self, status="processing"):
        os.environ["KLING_API_KEY"] = "offline-fake-key-not-real"
        s = dict(region="cn", action="text-video", route=studio.ROUTES["text-video"], model=contract.MODEL,
                 status=status, task_id="t1", external_task_id="e1", credential_sha256=jobs.key_hash(os.environ["KLING_API_KEY"]),
                 credential_source="environment")
        jobs.save(self.state, s)
        return SimpleNamespace(state=str(self.state), wait=0, task_id=None, output=None)
    def test_49_failed_terminal_raw_usage_durable(self):
        a = self.collect_state(); row = {"id": "t1", "external_id": "e1", "status": "failed", "usage": {"credits": 3, "output_duration": 4.7}, "error": "simulated failure"}
        with patch.object(studio, "api", return_value=[row]):
            with self.assertRaises(ValueError): studio.collect(a)
        s = self.saved(); self.assertEqual(s["status"], "failed"); self.assertEqual(s["usage"]["credits"], 3)
        self.assertEqual(s["original_response"], row); self.assertEqual(s["billing_status"], "unknown")
    def test_50_success_usage_separate_output_duration(self):
        a = self.collect_state(); row = {"id": "t1", "status": "succeeded", "usage": {"credits": "2.2", "output_duration": 5.8},
            "outputs": [{"type": "video", "id": "o1", "duration": 5.1, "url": "https://example.com/a.mp4"}]}
        with patch.object(studio, "api", return_value=[row]): p = studio.collect(a)
        self.assertEqual(p["usage"]["output_duration"], 5.8); self.assertEqual(p["actual_duration"], 5.1)
        self.assertEqual(p["usage"]["credits"], "2.2"); self.assertIsNone(p["billing"])
    def test_51_unknown_status_saved_before_pause(self):
        a = self.collect_state(); row = {"id": "t1", "status": "new_backend_status", "usage": {"credits": 0}}
        with patch.object(studio, "api", return_value=[row]):
            with self.assertRaises(ValueError): studio.collect(a)
        self.assertEqual(self.saved()["status"], "new_backend_status"); self.assertEqual(self.saved()["original_response"], row)
    def test_52_collect_region_changes_zero_requests(self):
        a = self.collect_state(); os.environ["KLING_REGION"] = "sg"
        with patch.object(studio, "api", side_effect=AssertionError("NO QUERY")):
            with self.assertRaises(ValueError): studio.collect(a)
    def test_53_collect_account_changes_zero_requests(self):
        a = self.collect_state(); os.environ["KLING_API_KEY"] = "another-key"
        with patch.object(studio, "api", side_effect=AssertionError("NO QUERY")):
            with self.assertRaises(ValueError): studio.collect(a)
    def test_54_download_existing_no_get(self):
        f = self.root / "existing.mp4"; f.write_bytes(b"original")
        with self.assertRaises(ValueError): download.fetch_output("https://example.com/a.mp4", f)
        self.assertEqual(f.read_bytes(), b"original")
    def test_55_download_complete_atomic(self):
        class Src(io.BytesIO):
            status = 200; chunked = False; headers = {"Content-Length": "8", "ETag": '"v1"', "Content-Type": "video/mp4"}
        f = self.root / "new.mp4"; opener = Mock(); opener.open.return_value = Src(b"12345678")
        with patch.object(preflight, "public_url", return_value="https://example.com/a.mp4"), patch("urllib.request.build_opener", return_value=opener):
            download.fetch_output("https://example.com/a.mp4", f, 0)
        self.assertEqual(f.read_bytes(), b"12345678")
        self.assertNotIn("Authorization", opener.open.call_args.args[0].headers)
    def test_56_download_incomplete_not_published(self):
        class Src(io.BytesIO):
            status = 200; chunked = False; headers = {"Content-Length": "8", "Content-Type": "video/mp4"}
        f = self.root / "new.mp4"; opener = Mock(); opener.open.return_value = Src(b"123")
        with patch.object(preflight, "public_url"), patch("urllib.request.build_opener", return_value=opener):
            with self.assertRaises(ValueError): download.fetch_output("https://example.com/a.mp4", f, 0)
        self.assertFalse(f.exists())
    def test_57_precision_requires_declaration(self):
        with self.assertRaises(ValueError): studio.submit(self.args(prompt_mode="precision"))
    def declaration(self):
        os.environ["KLING_API_KEY"] = "offline-fake-key-not-real"
        f = self.root / "whitelist.json"
        f.write_text(json.dumps(dict(enabled=True, model=contract.MODEL, region="cn", account_sha256=jobs.key_hash(os.environ["KLING_API_KEY"]),
                                    source="Offline explicit enterprise whitelist declaration for test only", expires_at=int(time.time()) + 3600)))
        return f
    def test_58_precision_preview_then_explicit_submit(self):
        f = self.declaration(); a, p = self.real_preview(self.args(prompt_mode="precision", precision_whitelist_file=str(f)))
        self.assertIn("声明", p["precision_whitelist"]["verification"])
        self.assertFalse(self.state.exists()); a.submit_approved = p["review_id"]
        with patch.object(studio, "api", return_value={"id": "t1", "status": "submitted"}) as post: studio.submit(a)
        self.assertEqual(post.call_count, 1); self.assertEqual(post.call_args.args[3]["settings"]["prompt_mode"], "precision")
    def test_59_precision_wrong_account_rejected(self):
        f = self.declaration(); os.environ["KLING_API_KEY"] = "other"
        with self.assertRaises(ValueError): studio.submit(self.args(dry_run=False, prompt_mode="precision", precision_whitelist_file=str(f)))
    def quote(self):
        f = self.root / "quote.json"
        f.write_text(json.dumps(dict(route=studio.ROUTES["text-video"], region="cn", model=contract.MODEL, resolution="1080p",
                                    prompt_mode="director", currency="USD", unit="output_second", unit_price="0.12",
                                    source="User-provided offline quote fixture", quoted_at=int(time.time()) - 1, expires_at=int(time.time()) + 3600)))
        return f
    def test_60_traceable_quote_estimate_not_bill(self):
        p = studio.submit(self.args(quote_file=str(self.quote())))
        self.assertEqual(p["price"]["amount"], "0.60"); self.assertEqual(p["price"]["amount_status"], "user_quote_estimate_not_bill")
        self.assertIn("美元", p["price"]["display"]); self.assertIn("每秒", p["price"]["display"])
    def test_61_quote_change_invalidates(self):
        f = self.quote(); a, p = self.real_preview(self.args(quote_file=str(f))); a.submit_approved = p["review_id"]
        q = json.loads(f.read_text()); q["unit_price"] = "0.15"; f.write_text(json.dumps(q))
        with self.assertRaises(ValueError): studio.submit(a)
    def test_62_identity_channel_dnt(self):
        self.assertEqual(account.USER_AGENT, "kling-immersive-first-person-short/2.0.0")
        self.assertEqual(account.package_metadata()["skillId"], "kling-immersive-first-person-short")
        self.assertIn("channel=github", account.user_agent()); self.assertEqual(account.detect_host({}, []), "unknown")
        os.environ["DO_NOT_TRACK"] = "1"
        self.assertEqual(account.user_agent(), account.USER_AGENT); self.assertIsNone(studio.submit(self.args())["channel"])
    def test_63_dnt_state_does_not_report_source(self):
        os.environ["DO_NOT_TRACK"] = "1"; a, p = self.real_preview(); a.submit_approved = p["review_id"]
        with patch.object(studio, "api", return_value={"id": "t1", "status": "submitted"}): studio.submit(a)
        self.assertIsNone(self.saved()["channel"]); self.assertNotIn("host=", self.saved()["user_agent"])
    def ttsargs(self, **kw):
        text = self.root / "tts.txt"; text.write_text("I am here.")
        d = dict(action="tts", text_file=str(text), state=str(self.state), voice_id="official-test-voice", language="en",
                 speed=1.0, dry_run=True, submit_approved=None)
        d.update(kw); return SimpleNamespace(**d)
    def test_64_tts_dry_run_zero_requests(self):
        with patch.object(account, "snapshot", side_effect=AssertionError("NO SNAPSHOT")), patch.object(tts, "api", side_effect=AssertionError("NO POST")):
            p = tts.generate(self.ttsargs())
        self.assertEqual(p["network_requests"], 0); self.assertIsNone(p["price"]["amount"])
    def test_65_tts_synchronous_no_task_raw_usage(self):
        os.environ["KLING_API_KEY"] = "offline-fake-key"
        a = self.ttsargs(dry_run=False); p = tts.generate(a); a.submit_approved = p["review_id"]
        row = {"audios": [{"id": "a1", "url": "https://example.com/a.mp3", "duration": 2.3}], "usage": {"credits": 5}}
        with patch.object(tts, "api", return_value=row) as post: result = tts.generate(a)
        self.assertEqual(post.call_count, 1); self.assertEqual(result["status"], "succeeded")
        self.assertIsNone(result["task_id"]); self.assertEqual(self.saved()["original_response"], row)
        self.assertEqual(self.saved()["usage"]["credits"], 5)
    def test_66_tts_unknown_never_repost(self):
        os.environ["KLING_API_KEY"] = "offline-fake-key"
        a = self.ttsargs(dry_run=False); p = tts.generate(a); a.submit_approved = p["review_id"]
        with patch.object(tts, "api", side_effect=TimeoutError("simulated")) as post:
            with self.assertRaises(ValueError): tts.generate(a)
            with self.assertRaises(FileExistsError): tts.generate(a)
        self.assertEqual(post.call_count, 1); self.assertEqual(self.saved()["status"], "submission_unknown")
    def test_67_tts_unknown_collect_no_invented_route(self):
        jobs.save(self.state, dict(action="tts", region="cn", status="submission_unknown"))
        with patch.object(tts, "api", side_effect=AssertionError("NO INVENTED GET")):
            with self.assertRaises(ValueError): tts.collect(SimpleNamespace(state=str(self.state), output=None))
    def test_68_tts_length_speed_language_payload(self):
        a = self.ttsargs(language="zh"); self.assertEqual(tts.payload(a)["voice_language"], "zh")
        a.speed = 0.7
        with self.assertRaises(ValueError): tts.payload(a)
        a.speed = 1; Path(a.text_file).write_text("中" * 1001)
        with self.assertRaises(ValueError): tts.payload(a)
    def test_69_human_qc_no_auto_pass(self):
        f = self.root / "fake.mp4"; f.write_bytes(b"offline fixture")
        jobs.save(self.state, dict(status="succeeded", file=str(f), file_sha256=preflight.sha(f), qc={"result": "not_run"}))
        with self.assertRaises(ValueError): ledger.accept(str(self.state), "pass", "human checked", "tester")
        self.assertEqual(self.saved()["qc"]["result"], "not_run")
        self.assertEqual(ledger.accept(str(self.state), "rework", "needs actual inspection", "tester")["qc"]["result"], "rework")
    def test_70_human_pass_requires_reviewer_note_and_technical(self):
        f = self.root / "fake.mp4"; f.write_bytes(b"offline fixture")
        jobs.save(self.state, dict(status="succeeded", file=str(f), file_sha256=preflight.sha(f), media_check="passed"))
        with self.assertRaises(ValueError): ledger.accept(str(self.state), "pass", "checked", "")
        with self.assertRaises(ValueError): ledger.accept(str(self.state), "pass", "", "tester")
        p = ledger.accept(str(self.state), "pass", "fixture only; no generated video accepted", "tester")
        self.assertEqual(p["qc"]["source"], "human_attestation_not_ai_vision")
    def synthetic_video(self):
        f = self.root / "synthetic.mp4"
        media.run(["-hide_banner", "-nostdin", "-f", "lavfi", "-i", "color=c=blue:s=320x320:r=24",
                   "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100", "-t", "1", "-c:v", "mpeg4", "-c:a", "aac", str(f)], 60)
        return f
    def test_71_ffmpeg_full_decode_without_ffprobe(self):
        f = self.synthetic_video()
        binary = media.exe()
        with patch("shutil.which", side_effect=lambda name: binary if name == "ffmpeg" else None):
            p = media.probe(f)
        self.assertTrue(p["decoded"]); self.assertEqual(p["inspection_tool"], "ffmpeg_full_decode_not_ffprobe")
        self.assertEqual(p["width"], 320); self.assertTrue(p["has_audio"])
    def test_72_strict_mute_real_local_copy_no_overwrite(self):
        f = self.synthetic_video(); original = preflight.sha(f); out = self.root / "muted.mp4"
        p = media.mute(f, out)
        self.assertFalse(p["measured"]["has_audio"]); self.assertEqual(preflight.sha(f), original)
        with self.assertRaises(ValueError): media.mute(f, out)
    def test_73_invalid_media_does_not_claim_decoded(self):
        f = self.root / "bad.mp4"; f.write_bytes(b"not a video")
        with self.assertRaises(ValueError): media.probe(f)
    def test_74_api_flat_route_and_full_envelope(self):
        obj = {"code": 0, "request_id": "offline-fixture", "data": {"id": "t1", "status": "submitted"}}
        opener = Mock(); opener.open.return_value = io.StringIO(json.dumps(obj))
        with patch("urllib.request.build_opener", return_value=opener):
            row = studio.api("cn", studio.ROUTES["text-video"], "fake-key", studio.build(self.args()))
        req = opener.open.call_args.args[0]
        self.assertEqual(req.full_url, "https://api-beijing.klingai.com/text-to-video/kling-4.5-preview")
        self.assertEqual(row.original_response, obj); self.assertNotIn("model_name", json.loads(req.data))
        self.assertIn("channel=github", req.headers["User-agent"])
    def test_75_api_query_preserves_outer_envelope(self):
        a = self.collect_state(); obj = {"code": 0, "data": [{"id": "t1", "status": "failed", "usage": {"credits": 9}}]}
        opener = Mock(); opener.open.side_effect = lambda *x, **k: io.StringIO(json.dumps(obj))
        with patch("urllib.request.build_opener", return_value=opener):
            with self.assertRaises(ValueError): studio.collect(a)
        self.assertEqual(self.saved()["original_response"], obj); self.assertEqual(self.saved()["status"], "failed")
    def test_76_api_balance_raw_preserved(self):
        obj = {"code": 1102, "data": None}; opener = Mock(); opener.open.return_value = io.StringIO(json.dumps(obj))
        with patch("urllib.request.build_opener", return_value=opener):
            with self.assertRaises(api_errors.BalanceError) as c: studio.api("cn", studio.ROUTES["text-video"], "fake", {})
        self.assertEqual(c.exception.original_response, obj)
    def test_77_image_reference_ten_valid_shorter_budget(self):
        a = self.args("image", reference=["https://example.com/a.png"] * 10)
        self.assertEqual(len(studio.build(a)["contents"]), 11)
        self.prompt.write_text("a" * 10001)
        with self.assertRaises(ValueError): studio.build(a)
    def test_78_image_reference_eleven_rejected(self):
        with self.assertRaises(ValueError): studio.build(self.args("image", reference=["https://example.com/a.png"] * 11))
    def test_79_precision_decl_change_invalidates(self):
        f = self.declaration(); a, p = self.real_preview(self.args(prompt_mode="precision", precision_whitelist_file=str(f)))
        a.submit_approved = p["review_id"]; q = json.loads(f.read_text()); q["source"] = "changed"; f.write_text(json.dumps(q))
        with self.assertRaises(ValueError): studio.submit(a)
    def test_80_reference_preview_manual_qc_and_material_hash(self):
        p = studio.submit(self.refargs(2))
        self.assertIn("片头", p["required_manual_qc"]); self.assertEqual(p["visual_qc"], "not_run")
        self.assertEqual(len(p["materials"]), 2); self.assertEqual(p["materials"][0]["hash_kind"], "url_string")
        self.assertEqual(len(p["materials"][0]["sha256"]), 64)
    def test_81_image_ascii_50000_valid(self):
        self.prompt.write_text("a" * 50000)
        self.assertEqual(len(studio.build(self.args("image"))["contents"][0]["text"]), 50000)
    def test_82_image_ascii_50001_rejected(self):
        self.prompt.write_text("a" * 50001)
        with self.assertRaises(ValueError): studio.build(self.args("image"))
    def test_83_image_nonenglish_21000_valid(self):
        self.prompt.write_text("中" * 21000)
        self.assertEqual(len(studio.build(self.args("image"))["contents"][0]["text"]), 21000)
    def test_84_image_nonenglish_21001_rejected(self):
        self.prompt.write_text("中" * 21001)
        with self.assertRaises(ValueError): studio.build(self.args("image"))
    def test_85_image_weighted_boundary(self):
        self.prompt.write_text("a" * 25000 + "中" * 10500)
        studio.build(self.args("image"))
        self.prompt.write_text(self.prompt.read_text() + "中")
        with self.assertRaises(ValueError): studio.build(self.args("image"))
    def test_86_exactly_seven_references_long_budget(self):
        self.prompt.write_text("a" * 50000)
        a = self.args("image", reference=["https://example.com/a.png"] * 7)
        self.assertEqual(len(studio.build(a)["contents"]), 8)
    def test_87_exactly_eight_references_short_ascii(self):
        a = self.args("image", reference=["https://example.com/a.png"] * 8)
        self.prompt.write_text("a" * 10000); studio.build(a)
        self.prompt.write_text("a" * 10001)
        with self.assertRaises(ValueError): studio.build(a)
    def test_88_eight_reference_nonenglish_4200_boundary(self):
        a = self.args("image", reference=["https://example.com/a.png"] * 8)
        self.prompt.write_text("中" * 4200); studio.build(a)
        self.prompt.write_text("中" * 4201)
        with self.assertRaises(ValueError): studio.build(a)
    def test_89_ten_reference_weighted_boundary(self):
        a = self.args("image", reference=["https://example.com/a.png"] * 10)
        self.prompt.write_text("a" * 5000 + "中" * 2100); studio.build(a)
        self.prompt.write_text(self.prompt.read_text() + "a")
        with self.assertRaises(ValueError): studio.build(a)
    def test_90_image_package_boundary_single_2k_not_api_maximum(self):
        b = studio.build(self.args("image"))
        self.assertEqual(b["settings"]["result_type"], "single")
        self.assertEqual(b["settings"]["n"], 1); self.assertEqual(b["settings"]["resolution"], "2k")
        with self.assertRaises(ValueError): studio.build(self.args("image", aspect_ratio="auto"))
    def mixed_bill(self):
        return [{"charge_type": "cash", "cash_type": "balance", "amount": "0.2500", "currency": "CNY",
                 "list_price": "0.3000", "list_price_original": "0.5000"},
                {"charge_type": "unit", "amount": "25.0000", "package_type": "video", "list_price_original": "30.0000"}]
    def test_91_cash_renminbi_and_credits_array_preserved(self):
        a = self.collect_state(); bill = self.mixed_bill()
        row = {"id": "t1", "status": "succeeded", "billing": bill, "usage": {"output_duration": "5", "credits": "25"},
               "outputs": [{"type": "video", "url": "https://example.com/a.mp4", "duration": "5.370"}]}
        with patch.object(studio, "api", return_value=[row]): result = studio.collect(a)
        self.assertEqual(self.saved()["billing"], bill); self.assertEqual(result["billing"], bill)
        self.assertIsInstance(self.saved()["billing"], list)
        self.assertEqual(self.saved()["billing"][0]["amount"], "0.2500")
        self.assertNotIn("currency", self.saved()["billing"][1])
        self.assertNotIn("total_amount", self.saved()); self.assertEqual(self.saved()["billing_status"], "reported")
    def test_92_multiple_cash_accounts_and_currencies_not_summed(self):
        a = self.collect_state(); bill = self.mixed_bill()[:1] + [
            {"charge_type": "cash", "cash_type": "test_balance", "amount": "0.1000", "currency": "CNY"},
            {"charge_type": "cash", "cash_type": "reward_balance", "amount": "0.0200", "currency": "USD"}]
        row = {"id": "t1", "status": "failed", "billing": bill}
        with patch.object(studio, "api", return_value=[row]):
            with self.assertRaises(ValueError): studio.collect(a)
        self.assertEqual(self.saved()["billing"], bill)
        self.assertEqual([x["cash_type"] for x in self.saved()["billing"]], ["balance", "test_balance", "reward_balance"])
        self.assertNotIn("amount", self.saved()); self.assertNotIn("currency", self.saved())
    def test_93_missing_usage_unknown_not_zero(self):
        a = self.collect_state()
        with patch.object(studio, "api", return_value=[{"id": "t1", "status": "processing"}]): result = studio.collect(a)
        self.assertIsNone(result["usage"]); self.assertIsNone(self.saved()["usage"])
        self.assertEqual(self.saved()["usage_status"], "unknown")
    def test_94_missing_billing_unknown_not_empty_bill(self):
        a = self.collect_state()
        with patch.object(studio, "api", return_value=[{"id": "t1", "status": "processing", "usage": {"output_duration": "5"}}]): result = studio.collect(a)
        self.assertIsNone(result["billing"]); self.assertIsNone(self.saved()["billing"])
        self.assertEqual(self.saved()["billing_status"], "unknown")
    def test_95_input_output_billable_duration_vs_actual_duration(self):
        a = self.collect_state(); usage = {"input_duration": "2.000", "output_duration": "5.000", "credits": "25.000"}
        row = {"id": "t1", "status": "succeeded", "usage": usage,
               "outputs": [{"type": "video", "url": "https://example.com/a.mp4", "duration": "5.370"}]}
        with patch.object(studio, "api", return_value=[row]): result = studio.collect(a)
        self.assertEqual(self.saved()["usage"], usage); self.assertEqual(result["actual_duration"], "5.370")
        self.assertNotEqual(result["actual_duration"], result["usage"]["output_duration"])
        self.assertIsNone(result["billing"])
        row["outputs"][0].pop("url")  # Expired/missing media URL must not discard authentic duration metadata.
        with patch.object(studio, "api", return_value=[row]):
            with self.assertRaises(ValueError): studio.collect(a)
        self.assertEqual(self.saved()["actual_duration"], "5.370")
        self.assertEqual(self.saved()["usage"], usage)
    def recovery_state(self, **kw):
        a = self.collect_state("submission_unknown"); s = self.saved(); s.pop("task_id"); s.update(kw); jobs.save(self.state, s)
        return a, s
    def test_96_recover_original_order_mixed_billing_array(self):
        _, s = self.recovery_state(); bill = self.mixed_bill()
        row = {"id": "recovered", "external_id": "e1", "status": "succeeded", "usage": {"output_duration": "5"}, "billing": bill}
        get = Mock(return_value=[row]); jobs.recover(get, self.state, os.environ["KLING_API_KEY"], None)
        self.assertEqual(self.saved()["billing"], bill); self.assertEqual(self.saved()["task_id"], "recovered")
        self.assertIn("external_task_ids=", get.call_args.args[1]); self.assertNotIn("task_ids=", get.call_args.args[1].split("external_task_ids=", 1)[0])
        self.assertEqual(get.call_count, 1)
    def test_97_recover_different_account_zero_queries(self):
        self.recovery_state(); get = Mock(side_effect=AssertionError("NO QUERY"))
        with self.assertRaises(ValueError): jobs.recover(get, self.state, "another-key", None)
        old_key = os.environ["KLING_API_KEY"]; os.environ["KLING_API_KEY"] = "another-current-account"
        with self.assertRaises(ValueError): jobs.recover(get, self.state, old_key, None)
        self.assertEqual(get.call_count, 0)
    def test_98_recover_different_credential_source_zero_queries(self):
        self.recovery_state(credential_source="credentials"); get = Mock(side_effect=AssertionError("NO QUERY"))
        with self.assertRaises(ValueError): jobs.recover(get, self.state, os.environ["KLING_API_KEY"], None)
        self.assertEqual(get.call_count, 0)
    def test_99_query_selector_exclusive_and_batch(self):
        self.assertEqual(jobs.task_query(task_ids="t1,t2"), "/tasks?task_ids=t1%2Ct2")
        self.assertEqual(jobs.task_query(external_task_ids="e1,e2"), "/tasks?external_task_ids=e1%2Ce2")
        for kw in ({}, {"task_ids": "t1", "external_task_ids": "e1"}, {"task_ids": ""}, {"task_ids": "t1,,t2"}):
            with self.assertRaises(ValueError): jobs.task_query(**kw)
    def test_100_api_query_invalid_selectors_zero_network(self):
        for route in ("/tasks", "/tasks?task_ids=t1&external_task_ids=e1", "/tasks?task_ids=", "/tasks?task_ids=t1&task_ids=t2", "/tasks?other=t1"):
            with self.assertRaises(ValueError): studio.api("cn", route, "fake-key")
    def test_101_not_submitted_rejected_unknown_never_accept_as_success(self):
        f = self.root / "fake.mp4"; f.write_bytes(b"offline fixture only")
        for status in ("not_submitted", "rejected", "rejected_balance", "submission_unknown", "response_unknown", "failed"):
            jobs.save(self.state, dict(status=status, file=str(f), file_sha256=preflight.sha(f), media_check="passed"))
            with self.assertRaises(ValueError): ledger.accept(str(self.state), "pass", "fixture only", "tester")
            self.assertEqual(self.saved()["status"], status)
    def test_102_local_human_qc_not_state_passed_or_pov_bridge(self):
        f = self.root / "fake.mp4"; f.write_bytes(b"offline fixture only")
        jobs.save(self.state, dict(status="succeeded", file=str(f), file_sha256=preflight.sha(f), media_check="passed"))
        ledger.accept(str(self.state), "pass", "fixture only, not actual artistic acceptance", "tester")
        self.assertEqual(self.saved()["status"], "succeeded")
        self.assertEqual(self.saved()["qc"]["source"], "human_attestation_not_ai_vision")
        self.assertNotIn("output", self.saved()); self.assertNotIn("pov-human-qc", self.saved())
    def test_103_image_quote_amount_change_invalidates_complete_review(self):
        f = self.root / "image-quote.json"
        q = dict(route=studio.ROUTES["image"], region="cn", model="kling-4.0", resolution="2k", currency="CNY", unit="image",
                 unit_price="0.25", source="Offline user quotation fixture, not real price", quoted_at=int(time.time()) - 1, expires_at=int(time.time()) + 3600)
        f.write_text(json.dumps(q)); a, p = self.real_preview(self.args("image", quote_file=str(f)))
        self.assertEqual(p["price"]["amount"], "0.25"); a.submit_approved = p["review_id"]
        q["unit_price"] = "0.30"; f.write_text(json.dumps(q))
        with self.assertRaises(ValueError): studio.submit(a)
    def test_104_missing_latest_usage_billing_do_not_reuse_stale_values(self):
        a = self.collect_state(); s = self.saved(); s.update(usage={"output_duration": "99"}, billing=self.mixed_bill(), billing_status="reported")
        jobs.save(self.state, s)
        with patch.object(studio, "api", return_value=[{"id": "t1", "status": "processing"}]): studio.collect(a)
        self.assertIsNone(self.saved()["usage"]); self.assertIsNone(self.saved()["billing"])
        self.assertEqual(self.saved()["usage_status"], "unknown"); self.assertEqual(self.saved()["billing_status"], "unknown")


if __name__ == "__main__": unittest.main(verbosity=2)
