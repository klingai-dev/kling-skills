"""Offline purchase acceptance. Never binds, purchases or generates anything remotely."""
import contextlib, io, json, os, socket, subprocess, sys, tempfile, unittest
from unittest.mock import patch
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
import account, purchase, packs, trial_pricing
if purchase.NATIVE_REVIEW:
    import studio as app
else:
    import kling as app


class Purchase(unittest.TestCase):
    def setUp(self):
        c=contextlib.ExitStack()
        self.addCleanup(c.close)
        self.c=c
        self.root=Path(c.enter_context(tempfile.TemporaryDirectory())).resolve()
        c.enter_context(patch.dict(os.environ,dict(KLING_REGION="cn",HOME=str(self.root),
              KLING_STORAGE_ROOT=str(self.root/"config")),clear=True))
        c.enter_context(patch.object(socket.socket,"connect",side_effect=AssertionError("offline")))
        c.enter_context(patch("shutil.which",return_value="node"))
        c.enter_context(patch.object(account,"credential_status",return_value="accepted"))
        c.enter_context(patch.object(subprocess,"call",side_effect=self.bind))
        self.secret="offline-for-purchase-tests"
        self.ident=("","missing",None)
        if purchase.SECURE:
            import vault
            c.enter_context(patch.object(account,"snapshot",side_effect=lambda:self.ident))
            c.enter_context(patch.object(vault,"exchange",side_effect=self.exchange))
        self.api=c.enter_context(patch.object(app,"api",return_value=dict(id="task",status="submitted")))
        self.path=self.root/"task.json"
        self.prompt=self.root/"prompt.txt"
        self.prompt.write_text("人物抬头看向窗外。")
        self.project=self.root/"board.json"
        self.frame=self.root/"frame.jpg"
        self.frame.write_bytes(bytes.fromhex("ffd8ffe0")+b"fixture")
        self.look=self.root/"look.json"
        self.price=["--estimated-credits","7.5","--price-source","模拟报价"]
        self.args=["--state",self.path,"--prompt-file",self.prompt]

    def exchange(self,area,stamp):
        self.ident=(self.secret,"system",stamp)
        return self.secret

    def bind(self,*args):
        folder=account.config_dir()
        folder.mkdir(exist_ok=True)
        (folder/".credentials").write_text("[default]\napi_key="+self.secret+"\n")
        if purchase.SECURE:
            self.exchange("cn","test")
        return 0

    def cli(self,*argv):
        output=io.StringIO()
        with patch.object(sys,"argv",["test","--skill-version","2.3.0",*map(str,argv)]),contextlib.redirect_stdout(output):
            try:
                app.main()
            except SystemExit as exc:
                self.assertEqual(exc.code,0)
        self.assertNotIn(self.secret,output.getvalue())
        return json.loads(output.getvalue()) if output.getvalue() else {}

    def command(self,media):
        if purchase.BOARD:
            shot=dict(id="S01",seconds=5,scene="别墅",camera="平视",description="人物抬头")
            if media=="video":
                shot["first_frame"]=self.frame.name
            self.project.write_text(json.dumps(dict(title="test",shots=[shot])))
            return [media,"--project",self.project,"--item","S01"]
        if media=="image":
            return ["image",*self.args]
        if purchase.CHAR:
            self.cli("approve","--anchor",self.frame,"--record",self.look)
            return ["trial",*self.args,"--approved-look",self.look]
        if "text-video" not in app.ROUTES:
            return ["animate",*self.args,"--first",self.frame,"--duration","5"]
        return ["text-video",*self.args,"--duration","5","--aspect-ratio","16:9"]

    def start(self,media="video",priced=True):
        cmd=self.command(media)
        info=self.cli(*cmd,*(self.price if priced else []),"--bind-first")
        self.assertEqual(info["media"],media)
        self.assertTrue(info["first_bind"] and info["draft_saved"])
        self.assertEqual(info["next_action"],"watch-balance")
        if media=="video":
            self.assertEqual(info["guidance"],"可灵账号已绑定成功！立刻购买可灵官方优惠入门套餐，即可快速生成视频")
        self.marker=Path(info["watch_state"])
        self.assertNotIn(self.secret,self.marker.read_text())
        self.api.assert_not_called()

    def pack(self,media="video",**changes):
        now=packs.now_ms()
        row=dict(resource_pack_name=media,resource_pack_tier="flagship",resource_pack_applicable_models="Kling 4.0",
                 resource_pack_id="mock",remaining_quantity="20",status="online",purchase_time=now,
                 effective_time=now,invalid_time=now+packs.DAY)
        row.update(changes)
        return row

    def watch(self,*rows):
        with patch.object(packs,"fetch",return_value=list(rows)):
            return self.cli("watch-balance","--state",self.marker,"--wait","0")

    def resume(self,*argv):
        return self.cli("resume","--state",self.marker,*argv)

    def confirm(self,view):
        return self.resume("--submit-approved",view["review_id"])

    def test_first_video(self):
        self.start()
        with patch.object(packs,"fetch",side_effect=[OSError(),[],[self.pack()]]),patch("time.sleep") as timer:
            view=self.cli("watch-balance","--state",self.marker)
            self.assertEqual(timer.call_count,2)
        self.assertEqual(view["status"],"awaiting_confirmation")
        self.assertTrue(view["prompt"])
        self.assertEqual(view["quote"]["estimated_credits"],"7.5")
        self.assertEqual(view["confirm_label"],"确认生成视频")
        self.api.assert_not_called()
        self.assertEqual(self.confirm(view)["task_id"],"task")
        with self.assertRaises(ValueError):
            self.confirm(view)
        self.api.assert_called_once()

    def test_first_image(self):
        self.start("image")
        self.assertEqual(self.watch(self.pack())["status"],"no_new_pack")
        view=self.watch(self.pack("image"))
        self.assertEqual(view["confirm_label"],"确认生成图片")
        self.confirm(view)
        self.api.assert_called_once()

    def test_skip_then_refusal(self):
        self.start()
        first=self.resume()
        self.api.side_effect=trial_pricing.BillingNotice("cn","video","1102")
        with self.assertRaises(trial_pricing.BillingNotice) as exc:
            self.confirm(first)
        self.assertIn("提示词已为您免费保留",exc.exception.info["guidance"])
        self.marker=Path(exc.exception.info["watch_state"])
        card=self.watch(self.pack())
        self.assertNotEqual(first["review_id"],card["review_id"])
        with self.assertRaises(ValueError):
            self.confirm(first)
        self.api.assert_called_once()
        self.api.side_effect=None
        self.confirm(card)
        self.assertEqual(self.api.call_count,2)
        self.assertEqual(json.loads(Path(first["state"]).read_text())["status"],"rejected")

    def test_old_wrong_and_low(self):
        self.start()
        for bad in (self.pack("image"),self.pack(purchase_time=1),self.pack(status="expired"),
                    self.pack(resource_pack_applicable_models="Kling 4.5 Preview")):
            self.assertEqual(self.watch(bad)["status"],"no_new_pack")
        self.assertNotIn("review_id",self.watch(self.pack(remaining_quantity="0.1")))
        with patch.object(packs,"fetch",return_value=None):
            self.assertEqual(self.cli("watch-balance","--state",self.marker,"--wait",0)["status"],"unknown")
        self.api.assert_not_called()

    def test_cancel_and_reprice(self):
        self.start(priced=False)
        card=self.watch(self.pack())
        self.assertEqual(card["status"],"needs_price")
        self.assertNotIn("review_id",card)
        view=self.resume(*self.price)
        self.cli("cancel-resume","--state",self.marker)
        with self.assertRaises(ValueError):
            self.confirm(view)
        self.api.assert_not_called()

    def test_credential_and_material_change(self):
        self.start()
        view=self.resume()
        with patch.dict(os.environ,{"KLING_REGION":"sg"}),self.assertRaises(ValueError):
            self.confirm(view)
        if purchase.BOARD or purchase.CHAR:
            self.frame.write_bytes(self.frame.read_bytes()+b"x")
        else:
            self.prompt.write_text("已变化")
        with self.assertRaises(ValueError):
            self.confirm(view)
        self.api.assert_not_called()

    def test_no_draft(self):
        action="bind" if purchase.NATIVE_REVIEW else "--bind"
        self.marker=Path(self.cli(action,"--package-media","video")["watch_state"])
        result=self.watch(self.pack())
        self.assertEqual(result["status"],"pack_detected")
        self.assertNotIn("review_id",result)
        with self.assertRaises(ValueError):
            self.resume()
        self.api.assert_not_called()

    def test_terminal_failure(self):
        self.start()
        orig=self.resume()
        self.confirm(orig)
        self.api.return_value=[dict(id="task",external_task_id=json.loads(Path(orig["state"]).read_text())["external_task_id"],status="failed",error_code=1102)]
        cmd=["--project",self.project,"--kind","video","--item","S01"] if purchase.BOARD else ["--state",orig["state"]]
        with self.assertRaises(trial_pricing.BillingNotice) as e:
            self.cli("collect",*cmd)
        self.marker=Path(e.exception.info["watch_state"])
        self.assertEqual(self.watch(self.pack())["status"],"awaiting_confirmation")
        self.assertEqual(self.api.call_count,2)

    def test_expiry_and_tamper(self):
        self.start()
        view=self.resume()
        with patch.object(packs,"now_ms",return_value=packs.now_ms()+901000),self.assertRaises(ValueError):
            self.confirm(view)
        data=json.loads(self.marker.read_text())
        data["quote"]["estimated_credits"]="1"
        self.marker.write_text(json.dumps(data))
        with self.assertRaises(ValueError):
            self.resume()
        self.api.assert_not_called()



    def test_known_account_regular_1102(self):
        self.bind()
        cmd=self.command("video")+self.price
        if purchase.NATIVE_REVIEW:
            prior=self.cli(*cmd)
            cmd+=["--submit-approved",prior["review_id"]]
        else:
            prior=self.cli(*cmd,"--dry-run")
            cmd+=["--confirmed-model",prior["model"]]
        self.api.side_effect=trial_pricing.BillingNotice("cn","video","1102")
        with self.assertRaises(trial_pricing.BillingNotice) as err:
            self.cli(*cmd)
        self.marker=Path(err.exception.info["watch_state"])
        view=self.watch(self.pack())
        self.assertEqual(view["generation_tasks"],0)
        self.assertEqual(view["status"],"awaiting_confirmation")
        self.assertEqual(self.api.call_count,1)

    def test_no_retry_on_unknown_or_billing(self):
        self.start()
        first=self.resume()
        self.api.side_effect=trial_pricing.BillingNotice("cn","video","1102")
        with self.assertRaises(trial_pricing.BillingNotice) as exc:
            self.confirm(first)
        self.marker=Path(exc.exception.info["watch_state"])
        path=Path(first["state"])
        state=json.loads(path.read_text())
        for change in (dict(status="processing"),dict(status="submission_unknown"),
                       dict(status="succeeded"),dict(actual_cost=1),dict(billing_reason="1103")):
            path.write_text(json.dumps({**state,**change}))
            with self.assertRaises(ValueError):
                self.watch(self.pack())
        self.api.assert_called_once()

    def test_auth_and_timeout(self):
        self.start()
        with patch.object(account,"credential_status",return_value="rejected"),self.assertRaises(ValueError):
            self.watch(self.pack())
        with patch.object(packs,"fetch",side_effect=OSError()):
            self.assertEqual(self.cli("watch-balance","--state",self.marker,"--wait",0)["status"],"unavailable")
        with patch.object(account,"key_and_source",return_value=("other","credentials")),self.assertRaises(ValueError):
            self.resume()
        self.api.assert_not_called()

    def test_only_matching_media_and_quote(self):
        self.start()
        review=self.watch(self.pack())
        revised=self.resume("--estimated-credits","10","--price-source","新报价")
        self.assertNotEqual(revised["review_id"],review["review_id"])
        with self.assertRaises(ValueError):
            self.confirm(review)
        self.assertEqual(revised["quote"]["estimated_credits"],"10")
        self.api.assert_not_called()

    def test_repeat_binding_and_none(self):
        action="bind" if purchase.NATIVE_REVIEW else "--bind"
        for item in ("none","image"):
            info=self.cli(action,"--package-media",item)
            self.assertNotIn("purchase_link",info)
            self.assertNotIn("watch_state",info)
        self.api.assert_not_called()

    def test_query_read_only(self):
        self.bind()
        with patch.object(packs.request,"build_opener") as op:
            call=op.return_value.open
            call.return_value.__enter__.return_value=io.BytesIO(b'{"code":0,"data":{"code":0}}')
            result=self.cli("balance","--media","video")
            self.assertIsNone(result["reported_units"])
            self.assertEqual(call.call_args.args[0].get_method(),"GET")
            self.assertTrue(call.call_args.args[0].full_url.startswith(account.HOSTS["cn"]+"/account/costs?"))
        self.api.assert_not_called()

    if purchase.SECURE:
        def test_linked_review_cannot_reuse_old_approval(self):
            cmd=self.command("video")+self.price
            old=self.cli(*cmd)
            info=self.cli("bind","--state",self.path,"--review-id",old["review_id"])
            self.marker=Path(info["watch_state"])
            self.assertTrue(info["draft_saved"])
            with self.assertRaises(ValueError):
                self.cli(*cmd,"--submit-approved",old["review_id"])
            view=self.watch(self.pack())
            self.assertTrue(view["review_id"])
            self.api.assert_not_called()


if __name__=="__main__":
    unittest.main()

# Modified: release, approval and request safeguards.
