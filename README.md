# Kling AI Skills

**可灵4.5 / Kling4.5 抢先体验！！！** Turn a prompt or a pair of keyframes into a video with [Kling 4.5 AI Video Generator](skills/kling-4-5-video/SKILL.md). 用文字、图片或首尾帧生成视频，先看 480p 样片，满意后再转 1080p 正片。

[December 21 release · 12 月 21 日更新](https://github.com/klingai-dev/kling-skills/releases/tag/skills-2026-12-21-r2) · 35 skills · 7 new · 含分镜、角色设计、动画和商品广告，可按需下载单个技能。

[Five video workflows · 5 款轻量视频创作工具 2.5.0](https://github.com/klingai-dev/kling-skills/releases/tag/skills-2026-12-21-2.5.0) · 城市任务预告片、双时间线悬疑、主角登场、萌宠动画与口述史纪录短片。

## Quick start · 安装可灵4.5 AI视频生成工作室

```bash
npx skills add klingai-dev/kling-skills --skill kling-4-5-video
```

Run this command in your project and select your agent. For a manual install, download the [GitHub release ZIP](https://github.com/klingai-dev/kling-skills/releases/tag/skills-2026-12-18), extract it and add the complete `kling-4-5-video` folder to your agent’s skills directory.

在项目目录运行上面的命令，按提示选择 Codex、Claude Code、Cursor 等宿主。手动安装请下载 [Release](https://github.com/klingai-dev/kling-skills/releases/tag/skills-2026-12-18) 中的 `kling-4-5-video-2.2.1-github.zip`，解压后保留完整目录。旧版用户请按新名称安装，在宿主中停用旧版以免重复触发。

### Try a preview · 先看方案

> Make a 5-second vertical product shot. A bead of water slides down a chilled glass bottle. Push in slowly and end on the label. Show me the prompt, model and cost details before generating anything.

> 用我上传的商品图做一段 5 秒竖屏视频。水珠沿冰凉的玻璃瓶滑下，镜头缓慢推进，最后停在标签上。先给我看完整提示词、模型、规格和计费说明，等我确认再生成。

Planning and local request previews create no paid tasks. A 480p video draft and its 1080p conversion are two separately billed actions. Confirm each one before submission. Before browser authorization, review the source information and approve saving the credential in your system credential store.

本地方案和请求预览不产生生成费用。480p 样片与转 1080p 正片分别计费、分别确认。也可直接选择 1080p 生成。首次绑定前会说明来源信息和凭据保存位置。确认后再打开浏览器授权，绑定后重新预览并确认生成。请勿在对话中粘贴密钥。

**Requirements · 运行环境** — Node.js with npx for installation, Python 3.9+ for generation, Node.js 18+ for browser authorization, and FFmpeg for local clip operations. [Setup, model selection and billing · 运行说明](skills/kling-4-5-video/references/run.md)

## Featured skills · 推荐技能

| Skill | Best for · 适用场景 |
| --- | --- |
| [Kling 4.5 AI Video Generator](skills/kling-4-5-video/SKILL.md) | Text to video, image to video, keyframe transitions · 文生视频、图生视频、首尾帧转场 |
| [Kling AI Video Studio](skills/kling-video-studio/SKILL.md) | Reference footage and edits · 多素材参考、视频编辑与续拍 |
| [Character References](skills/kling-character-refs/SKILL.md) | Character sheets · 定妆、角色三视图与表情页 |
| [Editable Storyboard](skills/kling-editable-storyboard/SKILL.md) | Storyboard planning · 可编辑分镜故事板 |
| [Three-Shot Ad](skills/kling-three-shot-ad/SKILL.md) | Product commercials · 商品图转三镜头广告 |

## Explore the catalog · 全部技能

[Browse all skills](skills/) or replace `kling-4-5-video` in the install command with the folder name of another skill. 点击下方名称查看用途与要求，安装时请将命令中 `--skill` 后的名称换为对应目录名。

<details>
<summary>Video generation & editing · 视频生成与剪辑 (17)</summary>

[kling-4-5-video](skills/kling-4-5-video/SKILL.md) · [kling-video-studio](skills/kling-video-studio/SKILL.md) · [kling-video-generation](skills/kling-video-generation/SKILL.md) · [kling-v4-ai-video](skills/kling-v4-ai-video/SKILL.md) · [kling-first-last-frame-video](skills/kling-first-last-frame-video/SKILL.md) · [kling-video-reference-remake](skills/kling-video-reference-remake/SKILL.md) · [kling-handdrawn-live-video](skills/kling-handdrawn-live-video/SKILL.md) · [kling-effects-video](skills/kling-effects-video/SKILL.md) · [kling-video-frame-light-leak-cinema](skills/kling-video-frame-light-leak-cinema/SKILL.md) · [kling-video-editing](skills/kling-video-editing/SKILL.md) · [kling-speed-edit](skills/kling-speed-edit/SKILL.md) · [kling-aspect-reframe](skills/kling-aspect-reframe/SKILL.md) · [kling-cli-anything-shotcut](skills/kling-cli-anything-shotcut/SKILL.md) · [kling-html-motion-video](skills/kling-html-motion-video/SKILL.md) · [kling-digital-human](skills/kling-digital-human/SKILL.md) · [kling-open-world-trailer](skills/kling-open-world-trailer/SKILL.md) · [kling-ai-hero-entrance-video](skills/kling-ai-hero-entrance-video/SKILL.md)

</details>

<details>
<summary>Products & advertising · 电商与广告 (12)</summary>

[kling-three-shot-ad](skills/kling-three-shot-ad/SKILL.md) · [kling-ecommerce-video-maker](skills/kling-ecommerce-video-maker/SKILL.md) · [kling-one-shot-ad-film](skills/kling-one-shot-ad-film/SKILL.md) · [kling-product-multiview-sheet](skills/kling-product-multiview-sheet/SKILL.md) · [kling-product-scene-set](skills/kling-product-scene-set/SKILL.md) · [kling-product-ugc-video](skills/kling-product-ugc-video/SKILL.md) · [kling-product-video-script-gen](skills/kling-product-video-script-gen/SKILL.md) · [kling-product-voiceover-video](skills/kling-product-voiceover-video/SKILL.md) · [product-photoshoot](skills/product-photoshoot/SKILL.md) · [kling-marketplace-cards](skills/kling-marketplace-cards/SKILL.md) · [kling-brand-mascot](skills/kling-brand-mascot/SKILL.md) · [kling-brand-tvc-ad](skills/kling-brand-tvc-ad/SKILL.md)

</details>

<details>
<summary>Storytelling & direction · 故事与导演 (23)</summary>

[kling-3d-animation-short](skills/kling-3d-animation-short/SKILL.md) · [kling-drama-workflow](skills/kling-drama-workflow/SKILL.md) · [kling-drama-maker](skills/kling-drama-maker/SKILL.md) · [kling-script-to-short-drama](skills/kling-script-to-short-drama/SKILL.md) · [kling-novel-to-video-script](skills/kling-novel-to-video-script/SKILL.md) · [kling-story-bible-builder](skills/kling-story-bible-builder/SKILL.md) · [kling-story-props](skills/kling-story-props/SKILL.md) · [kling-script-doctor](skills/kling-script-doctor/SKILL.md) · [kling-writer](skills/kling-writer/SKILL.md) · [kling-scene-director](skills/kling-scene-director/SKILL.md) · [kling-scene-control](skills/kling-scene-control/SKILL.md) · [kling-scene-blocking-camera-planning](skills/kling-scene-blocking-camera-planning/SKILL.md) · [kling-interactive-blocking-board](skills/kling-interactive-blocking-board/SKILL.md) · [staging-pc](skills/staging-pc/SKILL.md) · [kling-editable-storyboard](skills/kling-editable-storyboard/SKILL.md) · [kling-storyboard-to-video](skills/kling-storyboard-to-video/SKILL.md) · [kling-2d-anime](skills/kling-2d-anime/SKILL.md) · [kling-3d-animation-short-kling45](skills/kling-3d-animation-short-kling45/SKILL.md) · [kling-3d-chinese-drama](skills/kling-3d-chinese-drama/SKILL.md) · [kling-script-to-video](skills/kling-script-to-video/SKILL.md) · [kling-dual-timeline-film](skills/kling-dual-timeline-film/SKILL.md) · [kling-cozy-3d-healing-animation](skills/kling-cozy-3d-healing-animation/SKILL.md) · [kling-documentary-video-generator](skills/kling-documentary-video-generator/SKILL.md)

</details>

<details>
<summary>Images & characters · 图像与角色 (8)</summary>

[kling-character-refs](skills/kling-character-refs/SKILL.md) · [kling-character-builder](skills/kling-character-builder/SKILL.md) · [kling-character-card-gen](skills/kling-character-card-gen/SKILL.md) · [kling-image-generation](skills/kling-image-generation/SKILL.md) · [kling-mirror-selfie](skills/kling-mirror-selfie/SKILL.md) · [kling-visual-design](skills/kling-visual-design/SKILL.md) · [kling-video-cover-maker](skills/kling-video-cover-maker/SKILL.md) · [kling-video-drama-assets](skills/kling-video-drama-assets/SKILL.md)

</details>

<details>
<summary>Audio & localization · 音频与本地化 (6)</summary>

[kling-audio-generation](skills/kling-audio-generation/SKILL.md) · [kling-music-generation](skills/kling-music-generation/SKILL.md) · [kling-narrated-video](skills/kling-narrated-video/SKILL.md) · [kling-drama-subtitle](skills/kling-drama-subtitle/SKILL.md) · [kling-drama-localize](skills/kling-drama-localize/SKILL.md) · [kling-ai-drama-review-overseas](skills/kling-ai-drama-review-overseas/SKILL.md)

</details>

<details>
<summary>Creative tools & review · 创作工具与审片 (12)</summary>

[kling-v4-video-prompt-optimizer](skills/kling-v4-video-prompt-optimizer/SKILL.md) · [kling-creative-studio](skills/kling-creative-studio/SKILL.md) · [kling-content-understanding](skills/kling-content-understanding/SKILL.md) · [kling-media-quality-check](skills/kling-media-quality-check/SKILL.md) · [kling-wx-video-decomposer](skills/kling-wx-video-decomposer/SKILL.md) · [kling-web-research](skills/kling-web-research/SKILL.md) · [kling-scheduled-task](skills/kling-scheduled-task/SKILL.md) · [kling-personal-assistant](skills/kling-personal-assistant/SKILL.md) · [kling-agent-creator](skills/kling-agent-creator/SKILL.md) · [kling-skill-creator](skills/kling-skill-creator/SKILL.md) · [kling-ai-drama-review](skills/kling-ai-drama-review/SKILL.md) · [kling-v4-image-prompt-optimizer](skills/kling-v4-image-prompt-optimizer/SKILL.md)

</details>
