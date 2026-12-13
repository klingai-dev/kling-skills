---
name: kling-product-video-script-gen
slug: kling-product-video-script-gen
displayName: 商品视频脚本与试拍
version: 2.0.1
license: Apache-2.0
description: "从商品资料提炼真实卖点、目标人群和购买阻力，写成逐镜销售脚本，可试拍指定镜头。"
metadata: {"version": "2.0.1", "distribution_channel": "github", "tags": "github", "openclaw": {"requires": {"bins": ["python3"]}}}
---

# 商品视频脚本与试拍

从商品资料提炼真实卖点、目标人群和购买阻力，写成逐镜销售脚本，可试拍指定镜头。

## 交付流程

从包装、详情、用户资料中建立“事实—痛点—证据”。对功效、销量、价格等具体数字保留出处，缺证据的内容改成可拍的体验演示。

输出镜号、时长、画面动作、机位、对白、字幕、卖点证据和素材缺口。按渠道选择开头钩子，后段安排演示与行动引导，核对逐镜时长之和。

客户点选试拍时沿用镜号和原句，明确实拍商品参考及外观保持项，交付脚本版本与该镜预览。

[业务方法与示例](references/workflow.md)

## 15 秒视频价格对照

用户询问视频模型价格或要求跨模型比价时，使用[完整比价话术](references/pricing.md)。可灵 4.0 约 ¥28.38/条对应 15 秒参考视频输入、15 秒 1080p 成片输出。

本包按文字、首帧或首尾帧的实际输入及每段视频规格估算，逐镜汇总。图片生成与修图按实际张数、分辨率及账号费率估算。

## 可灵生成入口

从商品图生成试拍首帧（image）或做 animate；无外观绑定要求时可 text-video。

以下命令只准备预览。将示例素材替换为本次输入，并为每个生成任务保留独立记录。

```bash
python3 scripts/studio.py image --prompt-file prompt.txt --aspect-ratio 16:9 --state work/image-01.json
python3 scripts/studio.py text-video --prompt-file prompt.txt --duration 5 --aspect-ratio 9:16 --state work/text-video-01.json
python3 scripts/studio.py animate --prompt-file prompt.txt --first frame.png --duration 5 --state work/animate-01.json
```

把预览的完整提示词或逐字稿、参考素材、任务数、画幅或时长和预计消耗展示给用户。取得对本次预览的明确同意后，在同一命令后追加 `--submit-approved REVIEW_ID`。单独使用 `--dry-run` 可离线检查。账号绑定、查单、取消和下载见[执行说明](references/runtime.md)。
