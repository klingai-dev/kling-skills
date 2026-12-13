---
name: kling-scene-control
slug: kling-scene-control
displayName: 同场景九宫格机位控制图
version: 2.0.1
license: Apache-2.0
description: "从一张主场景图生成同一空间的九个视角，交付带景别标签的 3×3 控制图。"
metadata: {"version": "2.0.1", "distribution_channel": "github", "tags": "github", "openclaw": {"requires": {"bins": ["python3"]}}}
---

# 同场景九宫格机位控制图

从一张主场景图生成同一空间的九个视角，交付带景别标签的 3×3 控制图。

## 交付流程

先看主场景图，记下门窗、主物、通道、光源的相对位置与未知的背面结构。以主图朝向定义左右，在保持地标、时刻和主光方向的前提下移动相机。

默认交付一张 16:9 的三行三列图；将九个机位逐格写入同一提示词。若客户要九张独立原图，分列九次生成的预计消耗，按固定顺序拼版并用本地文字层校正标签。

逐格核对同一场景、近远景区别、视线和标签；返修时只列有问题的格子及要锁定的空间锚点。

[业务方法与示例](references/workflow.md)

## 15 秒视频价格对照

用户询问视频模型价格或要求跨模型比价时，使用[完整比价话术](references/pricing.md)。可灵 4.0 约 ¥28.38/条对应 15 秒参考视频输入、15 秒 1080p 成片输出。

图片生成与修图按实际张数、分辨率及账号费率估算。

## 可灵生成入口

用 image 带 --reference 主场景图 和 --aspect-ratio 16:9。九个固定标签和机位见业务参考。

以下命令只准备预览。将示例素材替换为本次输入，并为每个生成任务保留独立记录。

```bash
python3 scripts/studio.py image --prompt-file prompt.txt --aspect-ratio 16:9 --reference source.png --state work/image-01.json
```

把预览的完整提示词或逐字稿、参考素材、任务数、画幅或时长和预计消耗展示给用户。取得对本次预览的明确同意后，在同一命令后追加 `--submit-approved REVIEW_ID`。单独使用 `--dry-run` 可离线检查。账号绑定、查单、取消和下载见[执行说明](references/runtime.md)。
