# Added 2026-12-29: offline traceable quotation only; not an API bill or real-time price probe.
import json
import time
from decimal import Decimal, InvalidOperation
from pathlib import Path

import preflight

CURRENCIES = {"CNY": "人民币", "USD": "美元"}


def estimate(args, route, settings):
    unknown = {"amount": None, "amount_status": "unknown", "display": "金额未知；提交前用户须接受未知费用或补充可追溯报价",
               "billing_basis": ("图片按本次一张估算，以真实回执为准" if args.action == "image" else
                                 "视频以查询 usage.output_duration 为准；本地文件时长不是账单")}
    name = getattr(args, "quote_file", None)
    if not name:
        return unknown
    path = Path(name)
    if path.is_symlink():
        raise ValueError("报价文件不可为链接。")
    obj = json.loads(path.read_text(encoding="utf-8-sig"))
    if (obj.get("route") != route or obj.get("region") != args.region or obj.get("model") != route.rsplit("/", 1)[1]
            or obj.get("resolution") != settings.get("resolution")
            or obj.get("currency") not in CURRENCIES or not isinstance(obj.get("source"), str) or not obj["source"].strip()
            or type(obj.get("quoted_at")) is not int or type(obj.get("expires_at")) is not int
            or not obj["quoted_at"] <= time.time() < obj["expires_at"]
            or (args.action != "image" and obj.get("prompt_mode") != settings.get("prompt_mode"))):
        raise ValueError("报价与路由/模型/区域/规格不匹配，或无有效时间/来源。")
    expected_unit = "image" if args.action == "image" else "output_second"
    if obj.get("unit") != expected_unit:
        raise ValueError("报价计费单位须为 image 或 output_second，与本次媒体一致。")
    try:
        price = Decimal(str(obj.get("unit_price")))
        if not price.is_finite() or price < 0:
            raise ValueError()
    except (InvalidOperation, ValueError):
        raise ValueError("报价单价须为非负有限数。") from None
    count = 1 if args.action == "image" else settings["duration"]
    unit = "每张图片" if args.action == "image" else "每秒输出视频"
    planned = f"{count}张图片" if args.action == "image" else f"{count}秒输出视频"
    return {"amount": str(price * count), "amount_status": "user_quote_estimate_not_bill",
            "unit_price": str(price), "currency": obj["currency"], "unit": expected_unit,
            "display": f"单价{price}{CURRENCIES[obj['currency']]}/{unit}；预计金额{price * count}{CURRENCIES[obj['currency']]}/{planned}（非账单）",
            "quote": obj, "quote_sha256": preflight.sha(path), "billing_basis": unknown["billing_basis"]}
