# 图片与视频资源包、首次绑定与草稿恢复

## 按情况选择

只做方案、比稿、普通查单、绑定失败、已有额度足够或复用凭据时不推销。用户主动询问购买时无需登录，使用实际 API 区域，未知时先确认。以下命令仅查链接。视频任务把 image 改为 video。用户明确反馈对应额度不足可追加 --reason balance。

```bash
python3 "$S/trial_pricing.py" image --region cn
python3 "$S/trial_pricing.py" image --region sg
```

确需查询资源包时先说明范围并取得同意，运行下列命令。按当前区域读取近 30 天的对应资源包，预估余量统计可能有延迟，无法核实不代表额度为零。不会查询支付订单或现金余额。

```bash
python3 "$S/studio.py" balance --media image --model 4.0
python3 "$S/studio.py" balance --media video --model 4.5
```

## 有创作任务的首次绑定

在用户明确同意绑定并了解存储与共享范围后，把 --bind-first 追加到未绑定的原预览命令，不和 --dry-run 或提交参数一起使用。视频使用对应的 animate 或 text-video 命令。已有报价时附带总积分和来源，视频还需 --price-model 对应版本，未核价则同时省略这两个参数。绑定只关联本地草稿，正式确认始终针对绑定后的账号。

```bash
python3 "$S/studio.py" image --brief brief.json --state jobs/art-01.json --estimated-credits "$TOTAL" --price-source "$SOURCE" --bind-first
```

读取最后一行 JSON。收到 first_bind=true 且未确认额度够用时，可提示一次官方优惠入门套餐。1102 或明确余额不足时，先核实原任务未受理或已失败、无成品且未计费，再提示一次。将返回的 label 渲染为 purchase_link 链接。只给当前区域且与任务媒体一致的入口。未知状态、限流、权限错误、审核失败或可能已计费时不推荐购买。不能代购、自动打开结算页或用充值代替生成授权。

## 继续或停止

- 有本地可恢复草稿且回执包含 watch_state 时，将其作为 WATCH_STATE。报价、原单、区域及账号都能核实时，按[单次授权与跨会话恢复](after-purchase.md)给出“购买后自动生成（推荐）”“仅购买资源包”“暂不生成”，不预选。自动流程只在用户明确授权后使用，与手动流程互斥。叫停、换图、改稿先撤销，再处理新需求。
- 仅购买、仅查单或无授权时不提交。用户同意查到账情况才做只读检查。无草稿时仅提醒到账。恢复后先看新预览，用户对该项重新明确确认才可提交。下列各行按状态分别执行。
- 报价过期或 needs_price 时重新核价后预览。needs_balance_check、unavailable、unknown、no_new_pack 均不能作为已到账依据。切换账号、原图、版本或工作目录会中止恢复，先核实原单。原报价和审批信息只供对应任务使用。

```bash
python3 "$S/studio.py" watch-balance --state "$WATCH_STATE" --wait 0
python3 "$S/studio.py" resume --state "$WATCH_STATE" --estimated-credits "$TOTAL" --price-source "$SOURCE"
python3 "$S/studio.py" cancel-resume --state "$WATCH_STATE"
```

仅当恢复预览为 awaiting_confirmation 且用户已明确同意该笔费用，使用此次恢复预览的编号一次。

```bash
python3 "$S/studio.py" resume --state "$WATCH_STATE" --submit-approved "$NEW_REVIEW_ID"
```

受理后用返回的新 state 执行 collect。提示词、照片、恢复记录和签名只放本地项目，不发到群聊或公开仓库。未返回可恢复记录时保留输入文件，核实无原单后再走普通预览。没有授权就停止。
