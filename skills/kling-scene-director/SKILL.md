---
name: kling-scene-director
slug: kling-scene-director
displayName: 场景设计与空间改图
version: 2.0.1
license: Apache-2.0
description: "设计或调整单一场景的空间、布景、材质与光照，生成场景设定图。"
metadata: {"version": "2.0.1", "distribution_channel": "github", "tags": "github", "openclaw": {"requires": {"bins": ["python3"]}}}
---

# 场景设计与空间改图

设计或调整单一场景的空间、布景、材质与光照，生成场景设定图。

## 交付流程

从场景用途、时间和人物活动范围确定尺度、出入口、通道、主次物件和光源。根据用途选择俯视、全景或人物视角。

对已有场景写明保留的建筑结构、原有道具或地标，逐项列新增、移除和改色。核对透视、接地阴影与通行关系，附一条供下一镜复用的场景描述。

[业务方法与示例](references/workflow.md)

## 15 秒视频价格对照

用户询问视频模型价格或要求跨模型比价时，使用[完整比价话术](references/pricing.md)。可灵 4.0 约 ¥28.38/条对应 15 秒参考视频输入、15 秒 1080p 成片输出。

图片生成与修图按实际张数、分辨率及账号费率估算。

## 可灵生成入口

用 image 新建设定图，局部修改时传原场景图。

以下命令只准备预览。将示例素材替换为本次输入，并为每个生成任务保留独立记录。

```bash
python3 scripts/studio.py image --prompt-file prompt.txt --aspect-ratio 16:9 --state work/image-01.json
```

把预览的完整提示词或逐字稿、参考素材、任务数、画幅或时长和预计消耗展示给用户。取得对本次预览的明确同意后，在同一命令后追加 `--submit-approved REVIEW_ID`。单独使用 `--dry-run` 可离线检查。账号绑定、查单、取消和下载见[执行说明](references/runtime.md)。
