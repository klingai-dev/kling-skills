# 可灵 B 端图片执行

从包根目录运行 `python3 scripts/studio.py`，需要 Python 3.9+。所有项目路径用用户工作目录的实际路径，命令示例中的 `work` 可替换为带引号的绝对路径。脚本提供 `auth`、`bind`、`image`、`cancel-review` 和 `collect`。本包只生成图片。

## 离线检查与账号

- 使用 cards.py 制卡、提取原文、嵌入已有插画或导出 PNG 时，不调用生成接口。给 `image` 加 `--dry-run` 可离线检查参数，既不扣费也不签发确认编号。它不能验证成图质量或远端链接可访问性。
- 准备实际生成时用 `python3 scripts/studio.py auth` 查看账号状态和区域。沿用当前用户的 `KLING_API_KEY` 或本机绑定凭据，区域为 `KLING_REGION=cn` 或 `sg`。缺少授权且用户愿意绑定时，使用 `python3 scripts/studio.py bind`，首次浏览器绑定需要 Node.js 18+。不要让用户在对话中粘贴密钥。
- 请求使用本包名称、版本及 `channel=github`。设置 `DO_NOT_TRACK=1` 时仅发送包名和版本。下载渠道与宿主环境分别记录。

## 每张图一份预览

图片入口为 `/image-generation/kling-4.0`，每次输出一张 2K 图。可选画幅有 `16:9`、`9:16`、`1:1`、`3:4`、`4:3`、`21:9`、`3:2`、`2:3`。按素材和交付画幅显式传参。参考图使用可读取的 HTTPS 地址或单张 30 MB 以内的本地 PNG、JPEG。

每张图用一个 `--reference`，最多 10 张，依次对应 `ref1`、`ref2` 等。脚本统一作为图片参考发送，人物、衣服或动作的用途需要写进提示词。不要假设接口会自动区分。若重新排序或省略参考，同时更新提示词里的图号。

```bash
python3 scripts/studio.py image --prompt-file work/C01-oc-v1.txt \
  --reference work/C01-identity.png \
  --reference work/palette.jpg --aspect-ratio 3:4 \
  --state work/tasks/C01-oc-v1.json
```

此例将 ref1 作为人物身份，ref2 只借配色。没有参考时去掉对应参数。首次运行不带提交参数。若有本账号的有效报价，预览时附加 `--estimate` 并写明金额、币种与来源。展示完整计划时把每张的 `review_id` 与提示词、参考顺序和任务记录一一对应。不要把多个任务合并为一次调用。

用户明确批准已展示的整组任务后，可按该范围逐一提交。每张在其原命令后追加 `--submit-approved REVIEW_ID`，替换为对应编号。只批准其中一张就只提交这一张。改变账号、区域、参考图、提示词、画幅或估算时重新预览受影响项并获得同意。若拆解图要沿用新立绘，先核验立绘，再以真实结果预览下一张。

## 查询、下载与计费

```bash
python3 scripts/studio.py collect --state work/tasks/C01-oc-v1.json \
  --wait 60 --output work/art/C01-oc-v1.png
```

- 下载目标使用未占用的路径。确认最终文件的实际格式与保存位置，将对应的相对路径填入人物 JSON 的 image 字段，重新生成一个新版本 HTML。保留原任务记录，超时、结果不明或下载失败时用原记录续查，禁止据此重复提交。原任务号丢失时先由脚本按外部编号恢复，必要时在可灵控制台核实系统任务号，再给 `collect` 附加 `--task-id`。
- 仅作废尚未提交的本地预览时运行 `python3 scripts/studio.py cancel-review --state work/tasks/C01-oc-v1.json`。该操作无法取消已提交的远程任务。
- 交付时按图列出实际能力（文生图或参考图生成）、模型、任务号、规格、状态和文件。按服务返回的 `usage`、`billing`、`final_unit_deduction`、`final_balance_deduction` 报告相应单位，避免重复加总同笔扣量。未返回时写“待账单核对”。预估与实扣分列，未执行的任务注明未提交。
- 计费依据可核对[可灵开放平台计费说明](https://kling.ai/document-api/productBilling/billingMethod)。
