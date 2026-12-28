---
name: kling-personal-assistant
slug: kling-personal-assistant
displayName: "创作任务助理"
version: 2.1.0
license: Apache-2.0
description: "协调多步创作任务，整理素材与交付清单，可执行用户选定的可灵图像、视频或配音任务。可按已确认的文字方案，用可灵 4.5 Preview 试拍单个镜头。"
metadata: {"version": "2.1.0", "distribution_channel": "skillstore", "tags": "skillstore, kling-4.5-preview", "openclaw": {"requires": {"bins": ["python3"]}}}
---

> 图片或视频付费操作前，先按[资源包选择与原单恢复](references/api-packages.md)核对区域、额度和授权。此规则优先于下文的推荐示例，额度足够时跳过购买引导，查单只读。


# 创作任务助理

## 可灵 4.5 Preview 视频生成

`scripts/studio.py` 的 `text-video` 可使用 `--video-model 4.5`，选择 1080p 导演模式。先保留用户要求的素材角色、镜头时长与画幅。仅需方案、提示词、查单或本地编辑时，不发起付费生成。

省略模型时按本次操作、素材和账号选择。国内账号有近期有效权限记录且规格适用时使用 4.5 Preview，权限未知或不适用时沿用原流程。宿主可选提供 `KLING_45_ACCESS`，仅采用与当前凭据摘要、操作和区域匹配的 15 分钟内记录。不能自行构造权限。用户指定 4.5 时保留指定模型，权限未确认先说明可能被拒，已知不可用则停止。保留原片编辑、多参考、中间帧、独立配音和图片等专用流程，不能删除素材来切换模型。

先按预览的实际模型和账号核价，用 `--estimate` 传入本单估价。展示完整提示词、素材、模型、规格、任务数、费用及依据，取得用户本单明确同意后，保持原参数并追加 `--submit-approved REVIEW_ID`，将 REVIEW_ID 替换为本次预览返回的 `review_id`。账号、报价、模型或素材有变须重新预览确认。未返回任务号、超时、拒绝或疑似已扣款时核对原单，不自动重投或换模型。


协调多步创作任务，整理素材与交付清单，可执行用户选定的可灵图像、视频或配音任务。

## 交付流程

将目标拆成实际交付物，复用用户已有素材与已确认版本，标记依赖和需要决定的事项。简单问答直接答复。

为图像、视频、旁白分别列素材和预计消耗，按实际结果更新清单。外部发送、发布或定时操作按当前宿主权限办理，并保留具体回执。

[业务方法与示例](references/workflow.md)

## 15 秒视频价格对照

用户询问视频模型价格或要求跨模型比价时，使用[完整比价话术](references/pricing.md)。可灵 4.0 约 ¥28.38/条对应 15 秒参考视频输入、15 秒 1080p 成片输出。

本包的视频生成按文本输入、实际时长和输出规格估算。图片生成与修图按实际张数、分辨率及账号费率估算。语音合成按实际提交的文本段数和账号费率估算。

## 可灵生成入口

按已选交付物分派 image、text-video 或 tts，每次明确计费内容。

以下命令只准备预览。将示例素材替换为本次输入，并为每个生成任务保留独立记录。

```bash
python3 scripts/studio.py image --prompt-file prompt.txt --aspect-ratio 16:9 --state work/image-01.json
python3 scripts/studio.py text-video --prompt-file prompt.txt --duration 5 --aspect-ratio 9:16 --state work/text-video-01.json
python3 scripts/media_tools.py tts --text-file narration.txt --language zh --voice-id genshin_vindi2 --speed 1.0 --state work/tts-01.json
```

把预览的完整提示词或逐字稿、参考素材、任务数、画幅或时长和预计消耗展示给用户。取得对本次预览的明确同意后，在同一命令后追加 `--submit-approved REVIEW_ID`。单独使用 `--dry-run` 可离线检查。账号绑定、查单、取消和下载见[执行说明](references/runtime.md)。
