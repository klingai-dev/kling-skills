---
name: kling-scheduled-task
slug: kling-scheduled-task
displayName: "定时创作任务与素材预览"
version: 2.1.0
license: Apache-2.0
description: "配置或更新创作提醒与周期任务，到点可准备可灵素材生成预览。可为可灵 4.5 Preview 镜头准备预览，确认后再生成。"
metadata: {"version": "2.1.0", "distribution_channel": "skillstore", "tags": "skillstore, kling-4.5-preview", "openclaw": {"requires": {"bins": ["python3"]}}}
---

> 图片或视频付费操作前，先按[资源包选择与原单恢复](references/api-packages.md)核对区域、额度和授权。此规则优先于下文的推荐示例，额度足够时跳过购买引导，查单只读。


# 定时创作任务与素材预览

## 可灵 4.5 Preview 视频生成

`scripts/studio.py` 的 `text-video` 可使用 `--video-model 4.5`，选择 1080p 导演模式。先保留用户要求的素材角色、镜头时长与画幅。仅需方案、提示词、查单或本地编辑时，不发起付费生成。

省略模型时按本次操作、素材和账号选择。国内账号有近期有效权限记录且规格适用时使用 4.5 Preview，权限未知或不适用时沿用原流程。宿主可选提供 `KLING_45_ACCESS`，仅采用与当前凭据摘要、操作和区域匹配的 15 分钟内记录。不能自行构造权限。用户指定 4.5 时保留指定模型，权限未确认先说明可能被拒，已知不可用则停止。保留原片编辑、多参考、中间帧、独立配音和图片等专用流程，不能删除素材来切换模型。

先按预览的实际模型和账号核价，用 `--estimate` 传入本单估价。展示完整提示词、素材、模型、规格、任务数、费用及依据，取得用户本单明确同意后，保持原参数并追加 `--submit-approved REVIEW_ID`，将 REVIEW_ID 替换为本次预览返回的 `review_id`。账号、报价、模型或素材有变须重新预览确认。未返回任务号、超时、拒绝或疑似已扣款时核对原单，不自动重投或换模型。


配置或更新创作提醒与周期任务，到点可准备可灵素材生成预览。

## 交付流程

将运行频率、时区、生效区间、任务正文和执行对象分开；修改已有任务只改指定字段。先显示下次触发的当地时间，以真实调度器回执判断保存结果。

有宿主调度器时按其契约登记。缺少调度器时交付配置草案，清楚标记尚未启用。定时触发可生成预览并通知用户，本次排期或绑定账号均不构成未来扣费批准。

[业务方法与示例](references/workflow.md)

## 15 秒视频价格对照

用户询问视频模型价格或要求跨模型比价时，使用[完整比价话术](references/pricing.md)。可灵 4.0 约 ¥28.38/条对应 15 秒参考视频输入、15 秒 1080p 成片输出。

本包的视频生成按文本输入、实际时长和输出规格估算。图片生成与修图按实际张数、分辨率及账号费率估算。

## 可灵生成入口

在任务真实触发时准备 image 或 text-video 的独立预览；任务尚未获当次明确授权时停在预览。

以下命令只准备预览。将示例素材替换为本次输入，并为每个生成任务保留独立记录。

```bash
python3 scripts/studio.py image --prompt-file prompt.txt --aspect-ratio 16:9 --state work/image-01.json
python3 scripts/studio.py text-video --prompt-file prompt.txt --duration 5 --aspect-ratio 9:16 --state work/text-video-01.json
```

把预览的完整提示词或逐字稿、参考素材、任务数、画幅或时长和预计消耗展示给用户。取得对本次预览的明确同意后，在同一命令后追加 `--submit-approved REVIEW_ID`。单独使用 `--dry-run` 可离线检查。账号绑定、查单、取消和下载见[执行说明](references/runtime.md)。
