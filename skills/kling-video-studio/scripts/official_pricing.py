"""Public video-unit estimates. No network, authentication or payment."""
from decimal import Decimal
import re

CHECKED = "2026-12-30"
RATES = {"480p": "0.4", "1080p": "1.5"}
LEGACY = {"720p": "1.0", "1080p": "1.5", "4k": "3.5"}


def reference(preview):
    if preview["region"] != "cn" or preview["action"] == "image":
        return None
    seconds = preview.get("duration_seconds")
    if not re.fullmatch(r"[0-9]{1,3}(?:[.][0-9]{1,6})?", str(seconds)) or Decimal(str(seconds)) <= 0:
        return None
    if {"feature_video", "base_video"}.intersection(preview["inputs"]):
        return None
    rates = RATES if preview["model"] == "kling-4.5-preview" else LEGACY
    rate = rates.get(preview["resolution"])
    if not rate:
        return None
    return dict(checked_on=CHECKED, price_per_output_second=rate, output_seconds=str(seconds),
                estimated_credits=format(Decimal(rate)*Decimal(str(seconds)), "f"),
                stage=preview.get("stage","video"), source="klingai.com/dev/pricing")


def preflight(preview, args):
    """Only a separate, sourced quote can open a review. A snapshot is advisory."""
    quote = preview.get("quote")
    limit = getattr(args, "max_estimated_units", None)
    if limit is not None and (not re.fullmatch(r"[0-9]{1,10}(?:[.][0-9]{1,10})?", limit) or Decimal(limit)<=0):
        raise ValueError("请给出有效的正数积分上限。")
    ref = reference(preview)
    check = preview["price_check"] = dict(region=preview["region"], status="needs_price",
        site=("klingai.com" if preview["region"]=="cn" else "kling.ai")+"/dev/pricing",
        pool="图片" if args.action=="image" else "视频", max_estimated_units=limit,
        snapshot=ref, instruction="请先用官方价格或本账号合同核实本次总积分与来源，再重新预览。")
    if ref and not quote:
        preview["estimate"] = ref["estimated_credits"] + " 视频积分（历史公开价，待核实）"
    if quote:
        amount = Decimal(quote["estimated_credits"])
        differs = ref and amount != Decimal(ref["estimated_credits"])
        check["estimated_credits"] = quote["estimated_credits"]
        if limit and amount > Decimal(limit):
            check.update(status="over_budget", instruction="本次预估超过积分上限，已暂停。")
        elif differs and not re.fullmatch(r"(?:合同价|最新官方价) .{6,}", quote["basis"]):
            check.update(status="price_conflict", instruction="当前报价与公开快照不同，请核对最新官方价格或合同价。")
        elif args.action == "draft-to-video" and not ref:
            check.update(instruction="请先查询样片实际计费时长。")
        else:
            check.update(status="priced", instruction="已录入核价依据，实扣以回执为准。")
            return False
    if getattr(args, "submit_approved", None):
        raise ValueError(check["instruction"])
    preview.update(status=check["status"], generation_tasks=0, requires_new_approval=True)
    return True
