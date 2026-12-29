"""Synthetic fixtures only. Network, account, payment and media APIs are mocked."""
import contextlib
import io
import json
import os
from pathlib import Path
import socket
import secrets
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import account, director, studio, preview45, jobs


class Studio(unittest.TestCase):
    def setUp(self):
        c = contextlib.ExitStack()
        self.addCleanup(c.close)
        self.root = Path(c.enter_context(tempfile.TemporaryDirectory())).resolve()
        self.dummy = secrets.token_hex(20)
        c.enter_context(patch.dict(os.environ, {"KLING_REGION":"cn", "HOME":str(self.root),
            "KLING_STORAGE_ROOT": str(self.root/"store"),"KLING_API_KEY":self.dummy},clear=True))
        c.enter_context(patch.object(socket.socket, "connect", side_effect=AssertionError("network")))
        self.api = c.enter_context(patch.object(studio, "api", return_value=dict(id="demo1", status="submitted")))
        self.pic = self.root/"test.png"
        Image.new("RGB",(400,320),"red").save(self.pic)
        self.path = self.root/"task.json"
        self.txt = self.root/"ad.txt"
        self.txt.write_text("@p 人物，@q 道具。@p 伸手接住。")
        self.refs = ["multi-image","--ref","p",self.pic,"--ref","q",self.pic,
            "--duration",12,"--aspect-ratio","9:16","--resolution","480p"]
        self.io = ["--prompt-file",self.txt,"--state",self.path]
        self.fee = ["--estimated-credits","4.8","--price-source","模拟计价 12x0.4"]
        self.command = self.refs+self.io+self.fee
        self.plan = json.loads((ROOT/"examples/handoff.json").read_text())

    def cli(self,*args):
        out = io.StringIO()
        with patch.object(sys,"argv",["studio","--skill-version","2.3.0",*map(str,args)]),contextlib.redirect_stdout(out):
            studio.main()
        self.assertNotIn(self.dummy,out.getvalue())
        return json.loads(out.getvalue())

    def test_director(self):
        plan = director.compile_plan(self.plan)
        self.assertEqual(plan["timeline"][1]["end"],7)
        self.assertEqual(plan["generation_tasks"],0)
        self.assertIn("旅客左手",plan["prompt"])

    def test_continuity(self):
        self.plan["shots"][1]["in"]["船票位置"]="旅客右手"
        with self.assertRaisesRegex(ValueError,"S02"):
            director.compile_plan(self.plan)
        self.plan["shots"][1]["transition"]="次日重来"
        self.assertIn("次日重来",director.compile_plan(self.plan)["prompt"])
        self.plan["style"]="continuous"
        with self.assertRaises(ValueError):
            director.compile_plan(self.plan)

    def test_duration_and_ids(self):
        self.plan["seconds"]=13
        with self.assertRaises(ValueError):
            director.compile_plan(self.plan)
        self.plan["seconds"]=12
        self.plan["shots"][1]["id"]="S01"
        with self.assertRaises(ValueError):
            director.compile_plan(self.plan)

    def test_bounds(self):
        for n in (1,9,10):
            self.txt.write_text(" ".join("@r"+str(i)+" 外观" for i in range(n)))
            refs = sum((["--ref","r"+str(i),self.pic] for i in range(n)),[])
            cmd=["multi-image",*refs,*self.io,"--duration",45,"--dry-run"]
            if n<10:
                view=self.cli(*cmd)
                self.assertEqual(len(view["assets"]),n)
                self.assertEqual(view["price_check"]["snapshot"]["estimated_credits"],"67.5")
            else:
                with self.assertRaises(ValueError): self.cli(*cmd)
        self.api.assert_not_called()

    def test_bad_order(self):
        for content in ("@q 道具 @p 人物","@p 人物","@p @q @z","@p @q @"):
            self.txt.write_text(content)
            with self.assertRaises(ValueError): self.cli(*self.command)
        self.api.assert_not_called()

    def test_bad_images(self):
        for size in [(240,350),(1200,300)]:
            Image.new("RGB",size).save(self.pic)
            with self.assertRaises(ValueError): self.cli(*self.command)
        self.pic.write_bytes(b"invalid")
        with self.assertRaises(ValueError): self.cli(*self.command)

    def test_dry(self):
        v=self.cli(*self.refs,*self.io,"--dry-run")
        self.assertEqual(v["route"],"/image-to-video/kling-4.5-preview")
        self.assertEqual(v["settings"],dict(duration=12,aspect_ratio="9:16",resolution="480p",prompt_mode="director"))
        self.assertEqual(v["status"],"needs_price")
        self.assertNotIn("review_id",v)
        self.assertFalse((self.root/"task.json.review.json").exists())
        self.api.assert_not_called()

    def test_quote(self):
        for extra,expected in [([], "needs_price"), (self.fee+["--max-estimated-units","4"],"over_budget"),
                (["--estimated-credits","1","--price-source","测试"],"price_conflict")]:
            cmd=self.refs+self.io+extra
            v=self.cli(*cmd)
            self.assertNotIn("review_id",v)
            self.assertEqual(v["status"],expected)
            with self.assertRaises(ValueError):self.cli(*cmd,"--submit-approved","dummy")
        self.api.assert_not_called()

    def test_change_cancel(self):
        rid=self.cli(*self.command)["review_id"]
        with self.assertRaises(ValueError):self.cli(*self.command,"--max-estimated-units","5","--submit-approved",rid)
        Image.new("RGB",(400,320),"blue").save(self.pic)
        with self.assertRaises(ValueError):self.cli(*self.command,"--submit-approved",rid)
        self.cli("cancel-review","--state",self.path)
        with self.assertRaises(ValueError):self.cli(*self.command,"--submit-approved",rid)
        self.api.assert_not_called()

    def test_modes(self):
        with self.assertRaises(ValueError):self.cli(*self.command,"--prompt-mode","precision")
        with patch.dict(os.environ,KLING_REGION="sg"),self.assertRaises(ValueError):self.cli(*self.command)
        for length in (2,46):
            with self.assertRaises(ValueError):self.cli(*self.command,"--duration",length)
        with contextlib.redirect_stderr(io.StringIO()),self.assertRaises(SystemExit):
            self.cli(*self.command,"--first",self.pic)
        self.api.assert_not_called()

    def test_frames(self):
        cmd=["frames",*self.io,"--model","4.5","--last",self.pic,"--dry-run"]
        with self.assertRaises(ValueError):self.cli(*cmd)
        v=self.cli(*cmd,"--first",self.pic)
        self.assertEqual(v["inputs"],["prompt","first_frame","last_frame"])
        self.assertNotIn("aspect_ratio",v["settings"])
        self.assertEqual(v["duration_seconds"],5)

    def test_legacy(self):
        for cmd in [["edit","--source-url","https://example.org/mock.mp4"],["reference","--ref","image",self.pic],["frames","--last",self.pic]]:
            v=self.cli(*cmd,*self.io,"--dry-run")
            self.assertEqual(v["model"],"kling-4.0")
        self.api.assert_not_called()

    def test_multi_draft(self):
        rid=self.cli(*self.command)["review_id"]
        self.cli(*self.command,"--submit-approved",rid)
        with self.assertRaises(ValueError):self.cli(*self.command,"--submit-approved",rid)
        self.api.assert_called_once()
        body=self.api.call_args.args[-1]
        self.assertEqual([m.get("id") for m in body["contents"]],[None,"p","q"])
        self.assertEqual([m["type"] for m in body["contents"]],["prompt","refer_image","refer_image"])
        row=dict(id="demo1",external_id=body["options"]["external_task_id"],status="succeeded",
            final_unit_deduction=0,final_balance_deduction="0",usage={"output_duration":12},
            outputs=[dict(type="video",id="clip",resolution="480p",url="https://example.org/file",
                          expires_at=int(time.time()*1000)+500000)])
        self.api.return_value=[row]
        v=self.cli("collect","--state",self.path)
        self.assertEqual(v["draft_id"],"clip")
        self.assertEqual(v["final_unit_deduction"],0)
        self.assertEqual(v["final_balance_deduction"],"0")
        cmd=["draft-to-video","--draft-state",self.path,"--state",self.root/"hd.json"]
        self.assertEqual(self.cli(*cmd)["price_check"]["snapshot"]["estimated_credits"],"18.0")
        cmd+=["--estimated-credits","18","--price-source","模拟转正"]
        hd=self.cli(*cmd)
        self.assertEqual(hd["stage"],"draft_to_final")
        self.api.side_effect=[[row],dict(id="demo2",status="submitted")]
        self.cli(*cmd,"--submit-approved",hd["review_id"])
        self.assertEqual(self.api.call_args.args[-1]["draft_id"],"clip")
        self.assertNotIn("contents",self.api.call_args.args[-1])

    def test_unknown_protection(self):
        rid=self.cli(*self.command)["review_id"]
        self.api.side_effect=TimeoutError()
        with self.assertRaises(ValueError):self.cli(*self.command,"--submit-approved",rid)
        self.assertEqual(json.loads(self.path.read_text())["status"],"submission_unknown")
        cmd=self.command+["--state",self.root/"other.json"]
        new=self.cli(*cmd)
        with self.assertRaises(ValueError):self.cli(*cmd,"--submit-approved",new["review_id"])
        self.api.assert_called_once()
