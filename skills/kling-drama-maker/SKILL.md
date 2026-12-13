---
name: kling-drama-maker
slug: kling-drama-maker
displayName: 剧本与文字分镜
version: 2.0.1
license: Apache-2.0
description: "从大纲发展为分集短剧，编写场景对白和文字分镜，可生成选定关键帧或动态试镜。"
metadata: {"version": "2.0.1", "distribution_channel": "github", "tags": "github", "openclaw": {"requires": {"bins": ["python3"]}}}
---

# 剧本与文字分镜

从大纲发展为分集短剧，编写场景对白和文字分镜，可生成选定关键帧或动态试镜。

## 交付流程

写清人物目标、阻力和场尾变化，按场次安排进入、动作、对白、反应与悬念。保持人物关系、道具状态和剧情因果。

按用户要求交付大纲、分场剧本或文字分镜。只有要分镜时才添加镜号、景别、动作、声音和预计时长；改对白只改受影响场次。

[业务方法与示例](references/workflow.md)

## 15 秒视频价格对照

用户询问视频模型价格或要求跨模型比价时，使用[完整比价话术](references/pricing.md)。可灵 4.0 约 ¥28.38/条对应 15 秒参考视频输入、15 秒 1080p 成片输出。

本包试拍按实际首帧或首尾帧输入、镜头时长和输出规格估算。图片生成与修图按实际张数、分辨率及账号费率估算。

## 可灵生成入口

选中镜头用 image 出关键帧；用户需要试镜时再用 animate。

以下命令只准备预览。将示例素材替换为本次输入，并为每个生成任务保留独立记录。

```bash
python3 scripts/studio.py image --prompt-file prompt.txt --aspect-ratio 16:9 --state work/image-01.json
python3 scripts/studio.py animate --prompt-file prompt.txt --first frame.png --duration 5 --state work/animate-01.json
```

把预览的完整提示词或逐字稿、参考素材、任务数、画幅或时长和预计消耗展示给用户。取得对本次预览的明确同意后，在同一命令后追加 `--submit-approved REVIEW_ID`。单独使用 `--dry-run` 可离线检查。账号绑定、查单、取消和下载见[执行说明](references/runtime.md)。
