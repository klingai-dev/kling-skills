# Kling AI Skills

**可灵4.5 / Kling4.5 抢先体验！！！** Turn a prompt or a pair of keyframes into a video with [Kling 4.5 AI Video Generator](skills/kling-4-5-video/SKILL.md). 用文字、图片或首尾帧生成视频，先看 480p 样片，满意后再转 1080p 正片。

[Kling Storyboard Sketch Studio 2.0.0 · 可灵AI九宫格分镜图](https://github.com/klingai-dev/kling-skills/releases/tag/kling-storyboard-sketch-previs-v2.0.0) · [Cinematic Lighting Master 2.0.0 · 电影感布光设计](https://github.com/klingai-dev/kling-skills/releases/tag/kling-cinematic-lighting-master-v2.0.0) · [Kling Storyboard Grid to Video 2.1.0 · 可灵AI多宫格转视频](https://github.com/klingai-dev/kling-skills/releases/tag/kling-storyboard-grid-to-video-v2.1.0) · [Kling Action Previs 2.1.0 · 可灵AI动作分镜](https://github.com/klingai-dev/kling-skills/releases/tag/kling-storyboard-action-previs-v2.1.0) · [Kling Story Film Studio 2.1.0 · 可灵AI故事短片](https://github.com/klingai-dev/kling-skills/releases/tag/kling-story-driven-video-v2.1.0) · [Post-Apocalyptic Anime 2.1.1 · 末日科幻漫剧](https://github.com/klingai-dev/kling-skills/releases/tag/kling-post-apocalyptic-anime-v2.1.1) · [Dialogue Blocking 2.0.1 · 多人对话戏站位与视线](https://github.com/klingai-dev/kling-skills/releases/tag/kling-ensemble-blocking-eyelines-v2.0.1) · [AI Fight Video Generator 2.2.0 · 打斗视频生成](https://github.com/klingai-dev/kling-skills/releases/tag/kling-martial-arts-action-director-v2.2.0) · [Chinese Animation Studio 2.0.0 · 国风动画短片](https://github.com/klingai-dev/kling-skills/releases/tag/kling-chinese-animation-studio-v2.0.0) · [Chinese Cinema 2.1.0 · 张艺谋电影美学](https://github.com/klingai-dev/kling-skills/releases/tag/kling-zhang-yimou-style-film-v2.1.0) · [Cinematic Performance Director 2.0.0 · 电影级表演导演](https://github.com/klingai-dev/kling-skills/releases/tag/kling-cinematic-character-performance-v2.0.0) · [Cinematic Character Designer 2.0.0 · 高颜值角色设计师](https://github.com/klingai-dev/kling-skills/releases/tag/kling-cinematic-character-face-design-v2.0.0) · [Chinese Mythology World Design 2.0.0 · 中国神话世界设计](https://github.com/klingai-dev/kling-skills/releases/tag/kling-chinese-mythology-heavenly-palace-v2.0.0) · [Video Studio 2.3.0 · 多图参考与分镜导演](https://github.com/klingai-dev/kling-skills/releases/tag/kling-video-studio-v2.3.0) · [Xianxia Scenes 2.1.0 · 仙侠场景视频生成](https://github.com/klingai-dev/kling-skills/releases/tag/kling-celestial-palace-tour-v2.1.0) · [AI Film Director 2.2.0 · 可灵AI电影导演](https://github.com/klingai-dev/kling-skills/releases/tag/kling-cinedance-cinematic-director-v2.2.0) · [Cyber Colossus 2.1.0 · 赛博巨物短片](https://github.com/klingai-dev/kling-skills/releases/tag/kling-cyber-colossus-hard-sci-fi-v2.1.0) · [Jia Zhangke Style Short 2.1.0 · 贾樟柯风短片](https://github.com/klingai-dev/kling-skills/releases/tag/kling-jia-zhangke-style-short-v2.1.0) · [First-Person POV Short 2.0.0 · 第一人称POV短片](https://github.com/klingai-dev/kling-skills/releases/tag/kling-immersive-first-person-short-v2.0.0) · [Industrial Product Commercial 2.0.0 · 工业产品宣传片](https://github.com/klingai-dev/kling-skills/releases/tag/kling-industrial-product-commercial-v2.0.0) · [Creative Asset Studio 2.0.1 · 创作资产工作室](https://github.com/klingai-dev/kling-skills/releases/tag/kling-asset-production-master-v2.0.1) · [Symmetrical short films 2.0.0 · 韦斯安德森风对称短片](https://github.com/klingai-dev/kling-skills/releases/tag/kling-wes-anderson-film-v2.0.0) · [Manga 1.4.0 · 八种日漫画风与图生视频](https://github.com/klingai-dev/kling-skills/releases/tag/kling-clamp-manga-v1.4.0) · [Music Video 2.2.0 · 多类型 MV 与歌词视频](https://github.com/klingai-dev/kling-skills/releases/tag/kling-music-video-v2.2.0) · [78 individual ZIPs · 78 款独立安装包](https://github.com/klingai-dev/kling-skills/releases/tag/skills-2026-12-24) · [Download index · 按名称下载](DOWNLOADS.md)

## Quick start · 安装可灵4.5 AI视频生成工作室

```bash
npx skills add klingai-dev/kling-skills --skill kling-4-5-video
```

Run this command in your project and select your agent. For a manual install, use the [release](https://github.com/klingai-dev/kling-skills/releases/tag/skills-2026-12-24) or [download index](DOWNLOADS.md). Extract one complete skill folder. Keep its name and contents together.

### Install with an agent · 给其他 Agent 的安装说明

在项目目录运行命令并选择宿主。把下面的示例名称换成[下载清单](DOWNLOADS.md)里的标识即可。

```bash
npx skills add klingai-dev/kling-skills --skill kling-script-doctor
```

- GitHub uses the repository and the exact skill name. GitHub 来源是 `klingai-dev/kling-skills`，例如 [剧本医生](skills/kling-script-doctor/SKILL.md)。`@kling/…` 是其他渠道的标识。用户指定了其他来源时，请先征得同意再切换。
- Use one revision throughout. 手动安装请从同一次发布下载对应的 `-github.zip`，核对清单中的 SHA-256，解压后将同名目录完整放入宿主的 skills 目录。确保路径为 `<slug>/SKILL.md`，不要再套一层目录。保留 scripts、references 和现有素材。可在包目录运行 `shasum -a 256 -c SHA256SUMS.txt`。
- Never mix file lists across revisions. 从源码安装时固定一个提交，完整复制 `skills/<slug>/`，严格匹配大小写。遇到 404 请检查来源、提交和文件清单，清除本次不完整下载后重新下载整个包。不要按旧缓存补取已下线的价格图片。更新前先备份本地修改，保留原任务记录，重新加载宿主。旧版可灵 4.5 工作室现用 `kling-4-5-video`。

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
| [Kling AI Video Studio](skills/kling-video-studio/SKILL.md) | Multi-image references, shot continuity and edits · 多图参考、分镜衔接、编辑与续拍 |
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
<summary>Products & advertising · 电商与广告 (13)</summary>

[kling-industrial-product-commercial](skills/kling-industrial-product-commercial/SKILL.md) · [kling-three-shot-ad](skills/kling-three-shot-ad/SKILL.md) · [kling-ecommerce-video-maker](skills/kling-ecommerce-video-maker/SKILL.md) · [kling-one-shot-ad-film](skills/kling-one-shot-ad-film/SKILL.md) · [kling-product-multiview-sheet](skills/kling-product-multiview-sheet/SKILL.md) · [kling-product-scene-set](skills/kling-product-scene-set/SKILL.md) · [kling-product-ugc-video](skills/kling-product-ugc-video/SKILL.md) · [kling-product-video-script-gen](skills/kling-product-video-script-gen/SKILL.md) · [kling-product-voiceover-video](skills/kling-product-voiceover-video/SKILL.md) · [product-photoshoot](skills/product-photoshoot/SKILL.md) · [kling-marketplace-cards](skills/kling-marketplace-cards/SKILL.md) · [kling-brand-mascot](skills/kling-brand-mascot/SKILL.md) · [kling-brand-tvc-ad](skills/kling-brand-tvc-ad/SKILL.md)

</details>

<details>
<summary>Storytelling & direction · 故事与导演 (40)</summary>

[kling-storyboard-sketch-previs](skills/kling-storyboard-sketch-previs/SKILL.md) · [kling-cinematic-lighting-master](skills/kling-cinematic-lighting-master/SKILL.md) · [kling-storyboard-grid-to-video](skills/kling-storyboard-grid-to-video/SKILL.md) · [kling-storyboard-action-previs](skills/kling-storyboard-action-previs/SKILL.md) · [kling-story-driven-video](skills/kling-story-driven-video/SKILL.md) · [kling-post-apocalyptic-anime](skills/kling-post-apocalyptic-anime/SKILL.md) · [kling-ensemble-blocking-eyelines](skills/kling-ensemble-blocking-eyelines/SKILL.md) · [kling-chinese-animation-studio](skills/kling-chinese-animation-studio/SKILL.md) · [kling-zhang-yimou-style-film](skills/kling-zhang-yimou-style-film/SKILL.md) · [kling-cinematic-character-performance](skills/kling-cinematic-character-performance/SKILL.md) · [kling-martial-arts-action-director](skills/kling-martial-arts-action-director/SKILL.md) · [kling-celestial-palace-tour](skills/kling-celestial-palace-tour/SKILL.md) · [kling-cinedance-cinematic-director](skills/kling-cinedance-cinematic-director/SKILL.md) · [kling-cyber-colossus-hard-sci-fi](skills/kling-cyber-colossus-hard-sci-fi/SKILL.md) · [kling-jia-zhangke-style-short](skills/kling-jia-zhangke-style-short/SKILL.md) · [kling-immersive-first-person-short](skills/kling-immersive-first-person-short/SKILL.md) · [kling-3d-animation-short](skills/kling-3d-animation-short/SKILL.md) · [kling-drama-workflow](skills/kling-drama-workflow/SKILL.md) · [kling-drama-maker](skills/kling-drama-maker/SKILL.md) · [kling-script-to-short-drama](skills/kling-script-to-short-drama/SKILL.md) · [kling-novel-to-video-script](skills/kling-novel-to-video-script/SKILL.md) · [kling-story-bible-builder](skills/kling-story-bible-builder/SKILL.md) · [kling-story-props](skills/kling-story-props/SKILL.md) · [kling-script-doctor](skills/kling-script-doctor/SKILL.md) · [kling-writer](skills/kling-writer/SKILL.md) · [kling-scene-director](skills/kling-scene-director/SKILL.md) · [kling-scene-control](skills/kling-scene-control/SKILL.md) · [kling-scene-blocking-camera-planning](skills/kling-scene-blocking-camera-planning/SKILL.md) · [kling-interactive-blocking-board](skills/kling-interactive-blocking-board/SKILL.md) · [staging-pc](skills/staging-pc/SKILL.md) · [kling-editable-storyboard](skills/kling-editable-storyboard/SKILL.md) · [kling-storyboard-to-video](skills/kling-storyboard-to-video/SKILL.md) · [kling-2d-anime](skills/kling-2d-anime/SKILL.md) · [kling-3d-animation-short-kling45](skills/kling-3d-animation-short-kling45/SKILL.md) · [kling-3d-chinese-drama](skills/kling-3d-chinese-drama/SKILL.md) · [kling-script-to-video](skills/kling-script-to-video/SKILL.md) · [kling-dual-timeline-film](skills/kling-dual-timeline-film/SKILL.md) · [kling-cozy-3d-healing-animation](skills/kling-cozy-3d-healing-animation/SKILL.md) · [kling-documentary-video-generator](skills/kling-documentary-video-generator/SKILL.md) · [kling-wes-anderson-film](skills/kling-wes-anderson-film/SKILL.md)

</details>

<details>
<summary>Images & characters · 图像与角色 (12)</summary>

[kling-cinematic-character-face-design](skills/kling-cinematic-character-face-design/SKILL.md) · [kling-chinese-mythology-heavenly-palace](skills/kling-chinese-mythology-heavenly-palace/SKILL.md) · [kling-asset-production-master](skills/kling-asset-production-master/SKILL.md) · [kling-clamp-manga](skills/kling-clamp-manga/SKILL.md) · [kling-character-refs](skills/kling-character-refs/SKILL.md) · [kling-character-builder](skills/kling-character-builder/SKILL.md) · [kling-character-card-gen](skills/kling-character-card-gen/SKILL.md) · [kling-image-generation](skills/kling-image-generation/SKILL.md) · [kling-mirror-selfie](skills/kling-mirror-selfie/SKILL.md) · [kling-visual-design](skills/kling-visual-design/SKILL.md) · [kling-video-cover-maker](skills/kling-video-cover-maker/SKILL.md) · [kling-video-drama-assets](skills/kling-video-drama-assets/SKILL.md)

</details>

<details>
<summary>Audio & localization · 音频与本地化 (7)</summary>

[kling-audio-generation](skills/kling-audio-generation/SKILL.md) · [kling-music-generation](skills/kling-music-generation/SKILL.md) · [kling-music-video](skills/kling-music-video/SKILL.md) · [kling-narrated-video](skills/kling-narrated-video/SKILL.md) · [kling-drama-subtitle](skills/kling-drama-subtitle/SKILL.md) · [kling-drama-localize](skills/kling-drama-localize/SKILL.md) · [kling-ai-drama-review-overseas](skills/kling-ai-drama-review-overseas/SKILL.md)

</details>

<details>
<summary>Creative tools & review · 创作工具与审片 (12)</summary>

[kling-v4-video-prompt-optimizer](skills/kling-v4-video-prompt-optimizer/SKILL.md) · [kling-creative-studio](skills/kling-creative-studio/SKILL.md) · [kling-content-understanding](skills/kling-content-understanding/SKILL.md) · [kling-media-quality-check](skills/kling-media-quality-check/SKILL.md) · [kling-wx-video-decomposer](skills/kling-wx-video-decomposer/SKILL.md) · [kling-web-research](skills/kling-web-research/SKILL.md) · [kling-scheduled-task](skills/kling-scheduled-task/SKILL.md) · [kling-personal-assistant](skills/kling-personal-assistant/SKILL.md) · [kling-agent-creator](skills/kling-agent-creator/SKILL.md) · [kling-skill-creator](skills/kling-skill-creator/SKILL.md) · [kling-ai-drama-review](skills/kling-ai-drama-review/SKILL.md) · [kling-v4-image-prompt-optimizer](skills/kling-v4-image-prompt-optimizer/SKILL.md)

</details>


## Release checks · 发布检查

For the standalone Manga 1.4.0 ZIP, verify the archive using the [download index](DOWNLOADS.md) and keep the [eight original sample images](skills/kling-clamp-manga/references/samples.md) in the extracted folder. 日漫转绘与动画 1.4.0 独立发布，解压后请保留内置的八张原创参考图。

For the standalone Music Video 2.2.0 ZIP, compare its SHA-256 with the [download index](DOWNLOADS.md), then run `shasum -a 256 -c SHA256SUMS.txt` inside the extracted `kling-music-video` folder. 音乐视频 2.2.0 单独发布，请先核对下载清单中的 ZIP 校验值，再进入解压目录，按包内清单逐文件校验。

The batch checks below apply to the 78 skills at tag `skills-2026-12-24`. 以下批量检查适用于 78 款技能，请在检出 `skills-2026-12-24` 标签的工作目录中运行。

Run from the repository root with Python 3.9+ and PyYAML. Use an empty output directory. The second command downloads the public assets of a tag and compares them to the matching checkout. For isolated install tests append `--cli /absolute/path/to/skills/bin/cli.mjs` with Node.js and the skills CLI installed.

```bash
python3 tools/release_check.py --build ../dist
python3 tools/release_check.py --published skills-2026-12-24
```
