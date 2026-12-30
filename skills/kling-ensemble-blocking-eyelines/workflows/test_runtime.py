"""可灵执行层回归测试：零网络、零真实凭据，只做 dry-run / 预览 / 模拟一次提交。"""
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import account  # noqa: E402
import studio  # noqa: E402

TMP = os.environ.get("KLING_TEST_TMP") or None
IDENTITY = "kling-ensemble-blocking-eyelines/2.0.1"
SH01 = ROOT / "examples" / "living-room-three" / "prompts" / "SH01.txt"


def write_png(path, size=400, rgb=(40, 90, 160)):
    """优先用已预置的 ffmpeg；没有时用 zlib+struct 写一张最小合法 PNG。"""
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg:
        color = "0x%02x%02x%02x" % rgb
        subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-f", "lavfi", "-i",
                        f"color=c={color}:s={size}x{size}", "-frames:v", "1", "-n", str(path)], check=True)
        return path

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    raw = b"".join(b"\x00" + bytes(rgb) * size for _ in range(size))
    data = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))
    Path(path).write_bytes(data)
    return path


def can_decode_images():
    try:
        import PIL  # noqa: F401
        return True
    except ImportError:
        pass
    if shutil.which("ffmpeg"):
        return True
    try:
        import imageio_ffmpeg  # noqa: F401
        return True
    except ImportError:
        return False


class Runtime(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(dir=TMP)
        self.addCleanup(self.t.cleanup)
        self.base = Path(self.t.name)
        env = patch.dict(os.environ, {"KLING_STORAGE_ROOT": str(self.base / "cfg"), "KLING_REGION": "cn"})
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("KLING_API_KEY", None)
        os.environ.pop("KLING_API_BASE", None)
        for obj, key, value in [(account, "snapshot", ("offline-placeholder-123", "test")),
                                (account, "region", "cn"),
                                (studio, "api", {"id": "offline123", "status": "submitted"})]:
            m = patch.object(obj, key, return_value=value)
            mock = m.start()
            self.addCleanup(m.stop)
            if key == "api":
                self.api = mock
        m = patch("socket.socket.connect", side_effect=AssertionError("network forbidden"))
        m.start()
        self.addCleanup(m.stop)
        self.prompt = self.base / "prompt.txt"
        self.prompt.write_text("双人中景，画面左侧是林夏，画面右侧稍远处是周屿；林夏看着周屿。", encoding="utf-8")

    def run_cli(self, argv):
        return studio.submit(studio.parser().parse_args(argv))

    def dry(self, argv, route):
        state = self.base / (argv[0] + ".json")
        with patch.object(account, "snapshot", side_effect=AssertionError("dry-run must not read credentials")):
            r = self.run_cli(argv + ["--state", str(state), "--dry-run"])
        self.assertEqual(r["status"], "dry_run")
        self.assertEqual(r["route"], route)
        self.assertEqual(r["generation_tasks"], 0)
        self.assertEqual(r["network_requests"], 0)
        self.assertFalse(state.exists())
        self.assertFalse(state.with_name(state.name + ".review.json").exists())
        self.api.assert_not_called()
        return r

    def need_images(self):
        if not can_decode_images():
            self.skipTest("本机没有 Pillow 或 FFmpeg，无法本地完整解码参考图")

    # ---------------------------------------------------------- 身份
    def test_identity(self):
        self.assertEqual(account.USER_AGENT, IDENTITY)
        data = json.loads((ROOT / "data.json").read_text(encoding="utf-8"))
        self.assertEqual(f"{data['name']}/{data['version']}", IDENTITY)
        self.assertEqual(f"{data['user_agent_name']}/{data['skillVersion']}", IDENTITY)
        meta = account.package_metadata()
        self.assertEqual((meta["skillId"], meta["skillVersion"]), ("kling-ensemble-blocking-eyelines", "2.0.1"))
        with patch.dict(os.environ, {"DO_NOT_TRACK": "1"}):
            self.assertEqual(account.user_agent(), IDENTITY)

    # ---------------------------------------------------------- dry-run 路由
    def test_dry_text_video(self):
        r = self.dry(["text-video", "--prompt-file", str(self.prompt)], "/text-to-video/kling-4.5-preview")
        self.assertEqual(r["model"], "kling-4.5-preview")
        self.assertEqual(r["settings"]["duration"], 5)

    def test_dry_animate(self):
        self.need_images()
        first = write_png(self.base / "first.png")
        r = self.dry(["animate", "--prompt-file", str(self.prompt), "--first", str(first)],
                     "/image-to-video/kling-4.5-preview")
        self.assertEqual([m["type"] for m in r["materials"]], ["first_frame"])

    def test_dry_reference_video(self):
        self.need_images()
        self.assertTrue(SH01.is_file(), "示例提示词需先由 blocking.py render 生成")
        lin = write_png(self.base / "lin.png", rgb=(228, 87, 46))
        zhou = write_png(self.base / "zhou.png", rgb=(46, 134, 171))
        r = self.dry(["reference-video", "--prompt-file", str(SH01),
                      "--reference", str(lin), "--reference-id", "lin", "--reference-role", "林夏的面容与服装",
                      "--reference", str(zhou), "--reference-id", "zhou", "--reference-role", "周屿的面容与服装"],
                     "/image-to-video/kling-4.5-preview")
        self.assertEqual([m["id"] for m in r["materials"]], ["lin", "zhou"])
        self.assertIn("@lin：林夏的面容与服装", r["prompt"])
        # 职责没写进提示词时必须被拒绝
        bad = self.base / "bad.txt"
        bad.write_text("@lin 和 @zhou 在客厅对话。", encoding="utf-8")
        with self.assertRaises(ValueError):
            self.run_cli(["reference-video", "--prompt-file", str(bad), "--state", str(self.base / "x.json"),
                          "--reference", str(lin), "--reference-id", "lin", "--reference-role", "林夏的面容与服装",
                          "--reference", str(zhou), "--reference-id", "zhou", "--reference-role", "周屿的面容与服装",
                          "--dry-run"])
        self.api.assert_not_called()

    def test_dry_image(self):
        r = self.dry(["image", "--prompt-file", str(self.prompt)], "/image-generation/kling-4.0")
        self.assertIn("每张", r["billing_type"])

    # ---------------------------------------------------------- 预览 → 一次提交
    def test_preview_then_single_submit(self):
        state = self.base / "runs" / "SH01.json"
        argv = ["text-video", "--prompt-file", str(self.prompt), "--state", str(state)]
        preview = self.run_cli(argv)
        self.assertEqual(preview["status"], "awaiting_confirmation")
        self.assertTrue(preview["review_id"])
        self.assertFalse(state.exists())
        self.api.assert_not_called()
        result = self.run_cli(argv + ["--submit-approved", preview["review_id"]])
        self.assertEqual(result["task_id"], "offline123")
        self.assertEqual(result["status"], "submitted")
        saved = json.loads(state.read_text(encoding="utf-8"))
        self.assertEqual(saved["skill_name"], "kling-ensemble-blocking-eyelines")
        self.assertEqual(saved["skill_version"], "2.0.1")
        self.assertNotIn("offline-placeholder-123", state.read_text(encoding="utf-8"))
        self.api.assert_called_once()
        self.assertEqual(self.api.call_args.args[1], "/text-to-video/kling-4.5-preview")
        with self.assertRaises((ValueError, FileExistsError)):
            self.run_cli(argv + ["--submit-approved", preview["review_id"]])
        self.api.assert_called_once()

    def test_wrong_review_id_rejected(self):
        argv = ["text-video", "--prompt-file", str(self.prompt), "--state", str(self.base / "y.json")]
        self.run_cli(argv)
        with self.assertRaises(ValueError):
            self.run_cli(argv + ["--submit-approved", "not-the-review-id"])
        self.api.assert_not_called()

    def test_ledger_title(self):
        import ledger
        out = self.base / "index.md"
        (self.base / "runs").mkdir()
        ledger.build(self.base / "runs", out)
        self.assertTrue(out.read_text(encoding="utf-8").startswith("# 多人戏调度任务执行索引"))

    # ---------------------------------------------------------- Node 端宿主识别
    def test_hosts_mjs(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("本机没有 node")
        script = Path(__file__).with_name("test_hosts.mjs")
        self.assertIn(IDENTITY, script.read_text(encoding="utf-8"))
        result = subprocess.run([node, str(script)], capture_output=True, text=True, check=True, timeout=60)
        for env, host in json.loads(result.stdout):
            self.assertEqual(account.detect_host(env, []), host)


if __name__ == "__main__":
    unittest.main(verbosity=2)
