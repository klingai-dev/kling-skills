"""blocking.py 的离线测试：纯本地几何计算，禁止任何网络连接。"""
import contextlib
import copy
import csv
import io
import json
import os
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import blocking  # noqa: E402

ROOT = HERE.parent
EXAMPLE = ROOT / "examples" / "living-room-three.json"
TMP = os.environ.get("KLING_TEST_TMP") or None


def two_person(shots):
    return {
        "schema_version": 1, "scene_id": "T1", "title": "测试",
        "room": {"width": 6.0, "depth": 4.5, "unit": "m", "features": []},
        "characters": [{"id": "a", "name": "阿甲", "color": "#E4572E", "look": "红衣"},
                       {"id": "b", "name": "阿乙", "color": "#2E86AB", "look": "蓝衣"}],
        "beats": [{"id": "B1", "summary": "对话", "positions": {"a": {"x": 2.0, "y": 2.0, "pose": "站"},
                                                              "b": {"x": 4.0, "y": 2.0, "pose": "站"}},
                   "looks": {"a": "b", "b": "a"}, "speaking": "a", "axis": ["a", "b"]}],
        "shots": shots,
    }


def shot(sid, x, y, aim, typ="中景", fov=50, **extra):
    return dict({"id": sid, "beat": "B1", "type": typ, "camera": {"x": x, "y": y, "aim": aim, "fov": fov}}, **extra)


def msgs(result, level):
    return "\n".join(result[level])


class Blocking(unittest.TestCase):
    def setUp(self):
        m = patch("socket.socket.connect", side_effect=AssertionError("network forbidden"))
        m.start()
        self.addCleanup(m.stop)
        self.t = tempfile.TemporaryDirectory(dir=TMP)
        self.addCleanup(self.t.cleanup)
        self.base = Path(self.t.name)

    def write(self, scene, name="scene.json"):
        p = self.base / name
        p.write_text(json.dumps(scene, ensure_ascii=False), encoding="utf-8")
        return p

    def row(self, result, sid):
        return next(r for r in result["shots"] if r["id"] == sid)

    # ---------------------------------------------------------- 示例
    def test_example_clean(self):
        scene = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        r, _ = blocking.analyze(scene)
        self.assertEqual(r["errors"], [])
        self.assertNotIn("越轴——", msgs(r, "warnings"))
        self.assertIn("轴线在 B2 重建", msgs(r, "notes"))
        self.assertIn("已说明越轴：跟随母亲走位，摄影机运动越轴", msgs(r, "notes"))
        self.assertEqual(len(r["shots"]), 7)
        self.assertEqual(self.row(r, "SH05")["axis_side"], "crossed_explained")

    def test_example_cli_check(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = blocking.main(["check", "--scene", str(EXAMPLE)])
        self.assertEqual(code, 0)
        data = json.loads(out.getvalue())
        self.assertEqual(set(data), {"scene_id", "beats", "shots", "errors", "warnings", "notes"})
        self.assertEqual(list(self.base.iterdir()), [])

    # ---------------------------------------------------------- 几何
    def test_left_right_and_depth(self):
        scene = two_person([shot("S1", 2.0, 0.5, "point:3,2", "双人中景", 90)])
        r, _ = blocking.analyze(scene)
        fr = self.row(r, "S1")["in_frame"]
        self.assertEqual([e["id"] for e in fr], ["a", "b"])
        self.assertEqual((fr[0]["screen"], fr[0]["layer"]), ("画左", "前景"))
        self.assertEqual((fr[1]["screen"], fr[1]["layer"]), ("画右", "后景"))
        self.assertEqual(fr[0]["look"], "看向画右")

    def test_out_of_frame(self):
        scene = two_person([shot("S1", 1.2, 1.7, "b", "单人近景", 20)])
        r, _ = blocking.analyze(scene)
        self.assertEqual([e["id"] for e in self.row(r, "S1")["in_frame"]], ["b"])
        self.assertIn("说话人阿甲不在画内", msgs(r, "notes"))

    def test_reverse_shots_eyelines_opposite(self):
        scene = two_person([shot("S1", 1.2, 1.7, "b", "过肩近景"), shot("S2", 4.8, 1.7, "a", "过肩近景")])
        r, geo = blocking.analyze(scene)
        self.assertEqual(r["errors"], [])
        self.assertEqual(r["warnings"], [])
        self.assertEqual(geo["S1"]["looks"]["b"]["lr"], -geo["S2"]["looks"]["a"]["lr"])
        self.assertTrue(all(x["axis_side"] == "ok" for x in r["shots"]))

    def test_cross_axis_warning_then_reason_note(self):
        shots = [shot("S1", 1.2, 1.7, "b", "过肩近景"), shot("S2", 4.8, 2.3, "a", "过肩近景")]
        r, _ = blocking.analyze(two_person(shots))
        self.assertIn("越轴——", msgs(r, "warnings"))
        self.assertIn("移到与 S1 相同的一侧", msgs(r, "warnings"))
        self.assertIn("视线不匹配", msgs(r, "warnings"))
        self.assertEqual(self.row(r, "S2")["axis_side"], "crossed")
        shots[1]["cross_axis"] = {"reason": "刻意越轴表现失控"}
        r, _ = blocking.analyze(two_person(shots))
        self.assertNotIn("越轴——", msgs(r, "warnings"))
        self.assertNotIn("视线不匹配", msgs(r, "warnings"))
        self.assertIn("已说明越轴：刻意越轴表现失控", msgs(r, "notes"))
        self.assertEqual(self.row(r, "S2")["axis_side"], "crossed_explained")

    def test_insert_not_checked(self):
        shots = [shot("S1", 3.0, 0.3, "point:3,2", "双人中景", 70), shot("S2", 3.0, 4.2, "point:3,2", "插入：手部")]
        r, _ = blocking.analyze(two_person(shots))
        self.assertEqual(self.row(r, "S2")["axis_side"], "not_checked")
        self.assertNotIn("越轴——", msgs(r, "warnings"))

    def test_on_axis(self):
        shots = [shot("S1", 3.0, 0.3, "point:3,2", "双人中景", 70), shot("S2", 0.5, 2.05, "b", "中景")]
        r, _ = blocking.analyze(two_person(shots))
        self.assertEqual(self.row(r, "S2")["axis_side"], "on_axis")
        self.assertIn("中性机位", msgs(r, "notes"))
        self.assertNotIn("越轴——", msgs(r, "warnings"))

    def test_left_right_swap(self):
        shots = [shot("S1", 3.0, 0.3, "point:3,2", "双人中景", 70), shot("S2", 3.0, 4.2, "point:3,2", "双人中景", 70)]
        r, _ = blocking.analyze(two_person(shots))
        self.assertIn("左右互换——", msgs(r, "warnings"))
        a1 = [e["id"] for e in self.row(r, "S1")["in_frame"]]
        a2 = [e["id"] for e in self.row(r, "S2")["in_frame"]]
        self.assertEqual(a1, list(reversed(a2)))
        shots[1]["cross_axis"] = {"reason": "绕到背面制造压迫感"}
        r, _ = blocking.analyze(two_person(shots))
        self.assertNotIn("左右互换——", msgs(r, "warnings"))
        self.assertIn("已说明越轴，属于预期", msgs(r, "notes"))

    def test_occlusion(self):
        shots = [shot("S1", 3.0, 0.3, "point:3,2", "双人中景", 70), shot("S2", 0.5, 1.9, "b", "中景", 40)]
        r, _ = blocking.analyze(two_person(shots))
        self.assertIn("可能遮挡：近者挡住远者", msgs(r, "warnings"))

    def test_look_at_camera(self):
        scene = two_person([shot("S1", 3.0, 0.3, "point:3,2", "双人中景", 70)])
        scene["beats"][0]["looks"]["a"] = "camera"
        r, _ = blocking.analyze(scene)
        self.assertIn("直视镜头", msgs(r, "warnings"))

    def test_free_text_look_and_point(self):
        scene = two_person([shot("S1", 3.0, 0.3, "point:3,2", "双人中景", 70)])
        scene["beats"][0]["looks"].update(a="floor", b="point:6,2")
        r, geo = blocking.analyze(scene)
        looks = {e["id"]: e["look"] for e in self.row(r, "S1")["in_frame"]}
        self.assertEqual(looks["a"], "低头看着地面")
        self.assertEqual(looks["b"], "看向画右")

    def test_axis_rebuild_on_flip(self):
        scene = two_person([shot("S1", 3.0, 0.3, "point:3,2", "双人中景", 70), shot("S2", 3.0, 0.3, "point:3,2", "双人中景",
                                                                         beat="B2")])
        b2 = copy.deepcopy(scene["beats"][0])
        b2.update(id="B2", positions={"a": {"x": 4.0, "y": 2.0}, "b": {"x": 2.0, "y": 2.0}})
        scene["beats"].append(b2)
        r, _ = blocking.analyze(scene)
        self.assertIn("轴线在 B2 重建", msgs(r, "notes"))
        same = copy.deepcopy(scene)
        same["beats"][1]["positions"] = copy.deepcopy(scene["beats"][0]["positions"])
        r, _ = blocking.analyze(same)
        self.assertIn("B2：沿用 B1", msgs(r, "notes"))

    def test_close_and_outside_warnings(self):
        scene = two_person([shot("S1", 3.0, 0.3, "point:3,2", "双人中景", 70)])
        scene["beats"][0]["positions"]["a"]["x"] = 6.5
        scene["beats"][0]["positions"]["b"] = {"x": 6.3, "y": 2.1}
        r, _ = blocking.analyze(scene)
        self.assertIn("超出房间范围", msgs(r, "warnings"))
        self.assertIn("几乎重叠", msgs(r, "warnings"))

    # ---------------------------------------------------------- 结构错误
    def broken(self):
        scene = two_person([shot("S1", 3.0, 0.3, "point:3,2", "双人中景", 150), shot("S1", 3.0, 0.3, "ghost")])
        scene["beats"][0]["positions"]["ghost"] = {"x": 1, "y": 1}
        scene["characters"][1]["color"] = "blue"
        return scene

    def test_structure_errors(self):
        r, geo = blocking.analyze(self.broken())
        text = msgs(r, "errors")
        self.assertIsNone(geo)
        for needle in ("不存在的角色「ghost」", "fov「150」", "镜号重复：S1", "#RRGGBB"):
            self.assertIn(needle, text)
        for bad in ({"schema_version": 2}, {"shots": [shot("S9", 1, 1, "a", beat="BX")]},
                    {"beats": [dict(two_person([])["beats"][0], axis=["a", "a"])]}):
            scene = two_person([shot("S1", 3.0, 0.3, "point:3,2")])
            scene.update(bad)
            self.assertTrue(blocking.analyze(scene)[0]["errors"], bad)
        scene = two_person([shot("S1", 3.0, 0.3, "point:3,2")])
        scene["beats"][0]["positions"]["a"]["x"] = "左边"
        self.assertIn("必须是数字", msgs(blocking.analyze(scene)[0], "errors"))

    def test_render_refuses_errors(self):
        p = self.write(self.broken())
        out = self.base / "out"
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = blocking.main(["render", "--scene", str(p), "--out", str(out)])
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(buf.getvalue())["status"], "refused")
        self.assertFalse(out.exists())
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(blocking.main(["check", "--scene", str(p)]), 1)

    # ---------------------------------------------------------- 渲染
    def test_render_outputs(self):
        out = self.base / "out"
        with patch.dict(sys.modules, {"PIL": None}):
            summary, code = blocking.render(EXAMPLE, out, png=True)
        self.assertEqual(code, 0)
        self.assertEqual(summary["png"], "skipped_no_pillow")
        for name in ("blocking_B1.svg", "blocking_B2.svg", "shots.csv", "blocking_report.md", "check.json"):
            self.assertTrue((out / name).is_file(), name)
        self.assertFalse(list(out.glob("*.png")))
        for svg in out.glob("*.svg"):
            root = ET.parse(svg).getroot()
            self.assertTrue(root.tag.endswith("svg"))
            self.assertIn("PingFang SC", root.get("font-family"))
        text = (out / "blocking_B1.svg").read_text(encoding="utf-8")
        self.assertIn("轴线 林夏—周屿", text)
        with (out / "shots.csv").open(encoding="utf-8-sig", newline="") as f:
            rows = list(csv.reader(f))
        self.assertEqual(rows[0], blocking.CSV_HEADER)
        self.assertEqual([x[0] for x in rows[1:]], ["SH0%d" % i for i in range(1, 8)])
        self.assertTrue((out / "shots.csv").read_bytes().startswith(b"\xef\xbb\xbf"))
        prompts = sorted((out / "prompts").glob("*.txt"))
        self.assertEqual(len(prompts), 7)
        for p in prompts:
            t = p.read_text(encoding="utf-8")
            self.assertNotIn("接上一镜", t)
            self.assertNotIn("8K", t)
            self.assertIn("画面", t)
            self.assertNotRegex(t, r"\d+\s*秒")
        sh01 = (out / "prompts" / "SH01.txt").read_text(encoding="utf-8")
        self.assertTrue(sh01.startswith("@lin：林夏的面容与服装，只参考外观\n@zhou："))
        self.assertIn("画面左侧前景是林夏（米色高领毛衣，齐肩黑发）", sh01)
        self.assertIn("画面右侧稍远的后景是周屿", sh01)
        self.assertIn("林夏看着周屿", sh01)
        self.assertIn("她把手机推到他面前", sh01)
        self.assertNotIn("母亲", sh01)
        md = (out / "blocking_report.md").read_text(encoding="utf-8")
        self.assertIn(blocking.DISCLAIMER, md)
        self.assertIn("](blocking_B1.svg)", md)
        self.assertIn("### SH07", md)
        self.assertEqual(json.loads((out / "check.json").read_text(encoding="utf-8"))["errors"], [])

    def test_render_refuses_nonempty_out(self):
        out = self.base / "out"
        out.mkdir()
        (out / "keep.txt").write_text("x", encoding="utf-8")
        summary, code = blocking.render(EXAMPLE, out)
        self.assertEqual((code, summary["status"]), (1, "refused"))
        self.assertEqual([p.name for p in out.iterdir()], ["keep.txt"])
        summary, code = blocking.render(EXAMPLE, out, force=True)
        self.assertEqual(code, 0)
        self.assertTrue((out / "keep.txt").exists() and (out / "blocking_B1.svg").exists())

    def test_svg_marks_unexplained_cross_red(self):
        shots = [shot("S1", 1.2, 1.7, "b", "过肩近景"), shot("S2", 4.8, 2.3, "a", "过肩近景")]
        out = self.base / "red"
        summary, code = blocking.render(self.write(two_person(shots)), out)
        self.assertEqual(code, 0)
        svg = (out / "blocking_B1.svg").read_text(encoding="utf-8")
        self.assertIn(blocking.CAM_COLORS["crossed"], svg)
        ET.fromstring(svg)
        self.assertIn("越轴——", "\n".join(summary["warnings"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
