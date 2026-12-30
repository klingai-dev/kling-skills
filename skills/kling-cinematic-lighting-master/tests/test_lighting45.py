# Added 2026-12-30 (lighting 2.0.0): offline tests for prompt45 and 4.5 request building. No network.
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import contract  # noqa: E402
import prompt45  # noqa: E402

SPEC = json.loads((ROOT / "examples" / "lighting-shot-spec.json").read_text(encoding="utf-8"))


class ComposeTest(unittest.TestCase):
    def test_example_spec_is_clean(self):
        text = prompt45.compose(SPEC)
        report = prompt45.lint(text, "reference-video", ["detective", "office"])
        self.assertEqual(report["errors"], [])
        self.assertEqual(report["warnings"], [])
        self.assertIn("结束画面", text)
        self.assertIn("不作为画面出现", text)

    def test_compose_passes_contract_reference_rules(self):
        text = prompt45.compose(SPEC)
        args = SimpleNamespace(reference=["a.png", "b.png"], reference_id=["detective", "office"],
                               reference_role=["侦探的面容、发型与深色风衣", "老式侦探事务所的布局、百叶窗与台灯位置"])
        items = contract.references(args, text, 9, True)
        self.assertEqual([i[1] for i in items], ["detective", "office"])

    def test_missing_key_light_rejected(self):
        bad = dict(SPEC, lighting={"key": {"type": "侧光"}})
        with self.assertRaises(ValueError):
            prompt45.compose(bad)

    def test_animate_mentions_first_frame(self):
        spec = dict(SPEC, action="animate", references=[])
        text = prompt45.compose(spec)
        self.assertIn("首帧", text)
        self.assertNotIn("@detective：", text)

    def test_image_action_not_composed(self):
        with self.assertRaises(ValueError):
            prompt45.compose(dict(SPEC, action="image"))


class LintTest(unittest.TestCase):
    def test_flags_legacy_and_missing_light(self):
        text = "图1里的女孩走进房间，使用可灵视频4.0 remix，<音效>雨声"
        r = prompt45.lint(text, "text-video")
        self.assertFalse(r["ok_to_preview"])
        joined = " ".join(r["warnings"])
        self.assertIn("旧视频入口", joined)
        self.assertIn("旧式图片占位", joined)
        self.assertIn("旧平台声音标记", joined)

    def test_cct_out_of_range_and_too_many_types(self):
        text = "逆光 6500K 冷白；侧光从左；底光；丁达尔光；柔光。结束画面定格。"
        r = prompt45.lint(text, "text-video")
        joined = " ".join(r["warnings"])
        self.assertIn("逆光写了 6500K", joined)
        self.assertIn("种光型", joined)

    def test_clock_timing_warning(self):
        text = "主光侧光从左，暖琥珀。0-3秒走近，3-6秒停下，6-9秒回头。结束画面定格。"
        r = prompt45.lint(text, "text-video")
        self.assertTrue(any("时间码" in w for w in r["warnings"]))

    def test_doc_before_example_flagged(self):
        text = "电影感，逆光，氛围感拉满，图1的女孩在海边，0-3秒走近，3-6秒回头，4K，<音效>海浪"
        joined = " ".join(prompt45.lint(text, "text-video")["warnings"])
        for key in ("时间码", "旧式图片占位", "旧平台声音标记", "方向", "色温", "结束画面"):
            self.assertIn(key, joined)

    def test_reference_ids_and_roles(self):
        text = "侧光从左，暖琥珀。\n@hero\n@room：房间布局\n结束画面定格。"
        r = prompt45.lint(text, "reference-video", ["room", "hero"])
        self.assertTrue(any("不一致" in e for e in r["errors"]))
        self.assertTrue(any("@hero 所在行" in e for e in r["errors"]))

    def test_animate_ratio_warning(self):
        text = "保持首帧主光侧光从左，暖琥珀，16:9。结束画面定格。"
        r = prompt45.lint(text, "animate")
        self.assertTrue(any("画幅跟随首帧" in w for w in r["warnings"]))

    def test_budget_error(self):
        r = prompt45.lint("侧光" * 12000, "text-video")
        self.assertTrue(any("预算" in e for e in r["errors"]))

    def test_no_false_legacy_on_composition_terms(self):
        r = prompt45.lint("构图1：侧光从左，暖琥珀，光比4:1。结束画面定格。", "text-video")
        self.assertFalse(any("旧式图片占位" in w for w in r["warnings"]))


class IdentityTest(unittest.TestCase):
    def test_skill_and_data_identity(self):
        import account
        self.assertEqual(account.USER_AGENT, "kling-cinematic-lighting-master/2.0.0")
        meta = account.package_metadata()
        self.assertEqual(meta["skillId"], "kling-cinematic-lighting-master")
        self.assertEqual(meta["channel"], "github")

    def test_routes_are_45_and_image40(self):
        self.assertEqual(contract.MODEL, "kling-4.5-preview")
        self.assertTrue(all("4.5-preview" in contract.ROUTES[a] for a in contract.VIDEO_ACTIONS))
        self.assertEqual(contract.ROUTES["image"], "/image-generation/kling-4.0")
        self.assertNotIn("remix", contract.ROUTES)


if __name__ == "__main__":
    unittest.main()
